"""Build the Yakovlev Yak-1 (`yak1`) photoreal exterior from the CC BY 4.0 manilov.ap GLB.

Reproducible pipeline (3D-model driven — zero third-party textures shipped):
  1. Imports the forensically vetted CC BY 4.0 Yakovlev Yak-1 base mesh by `manilov.ap`
     (Sketchfab `fa960d51684f4b70acb5e4cb414941df`, SHA-256 `e1c38f397c455920`),
     immediately strips ALL bundled materials, embedded images, UVs, Poser `pilot`
     meshes, and raw low-poly canopy/cockpit shards, resets the `-56.6°` `Sketchfab_model`
     root yaw transform via `Yak1.WRL.cleaner.gles`, and scales cleanly into the Iron Skies
     Blender datum (+Y nose, +X starboard, +Z up, origin at CoG):
       - Wingspan = 10.000 m (published early Yak-1 M-105PA)
       - Length   =  8.480 m (spinner tip +3.120 m to rudder TE -5.360 m; +0.045 m ShVAK hub tip)
       - Thrust line Z = +0.100 m, Propeller hub Y = +2.773 m, Diameter = 3.000 m (VISh-61P)
       - Main gear ground contacts: Blender (±1.6410, +0.7600, -1.7600), R = 0.300 m (600x180 mm)
       - Tail gear ground contact:  Blender ( 0.0000, -4.4320, -0.7100), R = 0.150 m (300x125 mm)
       - Armament: 1x 20 mm ShVAK hub cannon (0.000, +3.165, +0.100) +
                   2x 7.62 mm ShKAS nose MGs (±0.2735, +1.9640, +0.4060)
       - Hero pilot eye datum: Blender (0.000, -0.520, +0.720) -> Godot (0.000, +0.720, +0.520)
  2. Preserves authentic 1941-42 early Yak-1 razorback geometry:
       - High faired rear fuselage razorback spine seamlessly meeting the framed
         sliding greenhouse `Canopy`/`CanopyHood`/`RearCanopyGlass` (synced 1:1 with
         `yak1_cockpit.glb`) plus `CanopyFrameLegacy` seated 1941 VVS pilot.
       - Klimov M-105PA liquid-cooled V-12 cowling with 6x streamlined ejector exhaust
         stubs per side (12 total), chin oil cooler scoop with recessed honeycomb core
         & vanes, twin wing-root carburetor intakes, and deep ventral mid-fuselage
         water radiator bath with recessed core & articulated `RadiatorFlap`.
       - Exact plane-bisected zero-pivot control surfaces via `hinged_surface.py`
         (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Pivot = Vec3F.Zero`, sealed coves
         and circular hinge noses) + slanted-sternpost `Rudder` with cylindrical nose.
       - Carved Soviet A-14 steel-grey main wheel wells (ribs, retract jacks, brass
         hydraulic lines), articulated extended main & tail gear (`GearMainL/R`,
         `GearOleoL/R`, `GearWheelL/R`, `GearDoorsL/R`, `GearTail`, `GearWheelTail`),
         and wingtop mechanical gear-down indicator pins.
       - Dorsal radio mast, antenna wire, port wing pitot tube, ruby/emerald/white nav lenses.
  3. Packs all painted airframe meshes into a shared 4K UV atlas (`UVMap`), bakes 4K
     world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and 2K Cycles AO, synthesizes
     100% original 1941-42 Battle of Moscow / Stalingrad AMT-4 Green / AMT-6 Black over
     AMT-7 Light Blue 4K PBR textures via `build_yak1_skin.py` (Protected, ADR-0015), and
     exports `yak1_lod0.glb` + `yak1.blend`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_yak1.py

Fast geometry-only test (skips 4K skin bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_yak1.py
"""

from __future__ import annotations

import math
import os
import subprocess
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from aircraft_common import (  # noqa: E402
    box,
    cylinder,
    cylinder_between,
    loft,
    material,
    mesh_object,
    tube_from_points,
    uv_unwrap_all,
)
from hinged_surface import godot_axis, rebuild_trailing_surface  # noqa: E402
from wave3_builder_lib import (  # noqa: E402
    add_fallback_floor,
    add_needle_stubs,
    apply_material,
    bake_buffers_and_ao,
    create_common_materials,
    duplicate_mesh,
    empty_node,
    export_aircraft_glb,
    join_objects,
    pack_shared_uv_atlas,
    parent_keep,
    repivot_and_parent,
    set_smooth_shading,
    set_tag_attribute,
)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_SRC_GLB = os.path.expanduser(
    "~/.cache/iron-skies/sketchfab-eastern-front-20261225/yak1.glb"
)
SRC_GLB = os.environ.get("YAK1_SRC_GLB", DEFAULT_SRC_GLB)
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/yak1/model/yak1_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/yak1/yak1.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/yak1/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-yak1/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_yak1_skin.py")

# ---------------------------------------------------------------------------
# Authoritative Yak-1 (1941-42 M-105PA) Dimensions & Shared Frame Constants
# ---------------------------------------------------------------------------

SPAN = 10.000
LENGTH = 8.480
S_COG = 3.120         # Spinner tip sits at Y = +3.120 m; rudder TE at Y = -5.360 m
THRUST_Z = 0.100      # Klimov M-105PA thrust axis Z in Blender frame
PROP_Y = 2.773        # Propeller hub plane Y
PROP_RADIUS_M = 1.500 # VISh-61P 3.00 m diameter 3-blade metal propeller

# Scale & shift from W2IS-aligned yak1.glb into Iron Skies Blender frame
SCALE_X = SPAN / 10.0211
SCALE_Y = LENGTH / 8.2762
SCALE_Z = SCALE_X
SHIFT_Y = S_COG - 3.2336 * SCALE_Y
SHIFT_Z = THRUST_Z - 1.8935 * SCALE_Z

# Fuselage slice planes enclosing the cockpit bay while extending FuselageFront aft to
# the windscreen main bow arch so cockpit view never sees a floating cut rim forward.
FUSELAGE_CUT_FRONT_Y = -0.025
FUSELAGE_CUT_REAR_Y = -1.300

# Static runway wheel contacts (must match game/assets/aircraft/yak1/aircraft.json to 1 mm!)
# Main wheel: 600x180 mm (R = 0.300 m), bottom Z = -1.7600 m -> center Z = -1.4600 m
# Tail wheel: 300x125 mm (R = 0.150 m), bottom Z = -0.7100 m -> center Z = -0.5600 m
MAIN_WHEEL_X = 1.6410
MAIN_WHEEL_Y = 0.7600
MAIN_WHEEL_RADIUS = 0.300
MAIN_WHEEL_HALF_W = 0.090
MAIN_WHEEL_GROUND_Z = -1.7600

TAIL_WHEEL_Y = -4.4320
TAIL_WHEEL_RADIUS = 0.150
TAIL_WHEEL_HALF_W = 0.060
TAIL_WHEEL_GROUND_Z = -0.7100

# Weapon muzzle coordinates in Blender frame (+X stbd, +Y fwd, +Z up)
SHVAK_MUZZLE_BL = Vector((0.0000, 3.1650, THRUST_Z))
SHKAS_MUZZLE_STBD_BL = Vector((0.2735, 1.9640, 0.4060))

# Authoritative Hero Pilot Eye Datum (shared verbatim with build_yak1_cockpit.py!)
# Blender (0.0, -0.520, +0.720) -> Godot (0.0, +0.720, +0.520)
PILOT_EYE_BLENDER = (0.000, -0.520, 0.720)

# Early Yak-1 Razorback Canopy Geometry Contract (shared verbatim with build_yak1_cockpit.py!)
# Flat raked 64 mm bullet-resistant armoured windscreen (Integral):
#   bottom: y = +0.355, z = +0.562, x = +-0.165
#   top   : y = -0.025, z = +0.850, x = +-0.132  -> rake = atan2(0.380, 0.288) = 52.84 deg!
CANOPY_WS_FOOT_Y = 0.355
CANOPY_WS_BOW_Y = -0.025
CANOPY_HOOD_MID_Y = -0.400
CANOPY_HOOD_REAR_Y = -0.780
CANOPY_REAR_END_Y = -1.280

CANOPY_SILL_Z_FRONT = 0.562
CANOPY_SILL_Z_MID = 0.495
CANOPY_SILL_Z_REAR = 0.505

CANOPY_ARMOUR_BOT_X = 0.165
CANOPY_ARMOUR_TOP_X = 0.132
CANOPY_ARMOUR_BOT_Z = 0.562
CANOPY_ARMOUR_TOP_Z = 0.850
CANOPY_CROWN_Z = 0.858
CANOPY_REAR_CROWN_Z = 0.838  # meets high faired Yak-1 razorback dorsal spine cleanly!


def canopy_sill_z(y: float) -> float:
    """Smooth early Yak-1 cockpit sill height Z along Y in [-1.280, +0.355]."""
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_FRONT - CANOPY_SILL_Z_MID) * (t ** 1.6)
    if y >= CANOPY_HOOD_REAR_Y:
        return CANOPY_SILL_Z_MID
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_REAR - CANOPY_SILL_Z_MID) * (t * t)


def canopy_half_width(y: float) -> float:
    """Early Yak-1 canopy sill half-width X along Y in [-1.280, +0.355]."""
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return 0.348 - 0.048 * (t ** 1.5)
    if y >= CANOPY_HOOD_REAR_Y:
        t = (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)
        return 0.348 + 0.006 * math.sin(math.pi * t) - 0.006 * t
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    # Razorback rear greenhouse stays broad to blend straight into the faired wooden/fabric spine
    return 0.342 - 0.036 * (t ** 1.25)


def canopy_crown_z(y: float) -> float:
    """Early Yak-1 razorback canopy roof crown Z along Y in [-1.280, -0.025]."""
    if y >= CANOPY_HOOD_REAR_Y:
        t = max(0.0, min(1.0, (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)))
        return CANOPY_ARMOUR_TOP_Z + (CANOPY_CROWN_Z - CANOPY_ARMOUR_TOP_Z) * math.sin(math.pi * t)
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    # Gentle straight razorback dorsal slope matching the high faired rear fuselage spine
    return CANOPY_ARMOUR_TOP_Z - (CANOPY_ARMOUR_TOP_Z - CANOPY_REAR_CROWN_Z) * t


def canopy_arch_points(y: float, n_pts: int = 19) -> list[Vector]:
    """Open arch polyline from port sill (-X) over roof crown to starboard sill (+X).

    Flat-sided Yak-1 greenhouse cheeks transitioning through crisp rounded shoulders
    into a gently arched crown, matching early Yak-1 series 1-69 razorback canopy frames.
    """
    hw = canopy_half_width(y)
    z0 = canopy_sill_z(y)
    zt = canopy_crown_z(y)
    h = max(0.05, zt - z0)
    top_ratio = CANOPY_ARMOUR_TOP_X / 0.348
    if y < CANOPY_HOOD_REAR_Y:
        t_r = min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y))
        top_ratio *= (1.0 - 0.14 * t_r)
    pts: list[Vector] = []
    for i in range(n_pts):
        u = -1.0 + 2.0 * i / (n_pts - 1)  # -1 = port sill, 0 = crown, +1 = stbd sill
        au = abs(u)
        if au <= 0.40:
            s = u / 0.40
            x = s * (hw * top_ratio)
            z = zt - 0.015 * (s * s) * (h / 0.35)
        else:
            s = (au - 0.40) / 0.60
            x_sh = hw * top_ratio
            z_sh = zt - 0.015 * (h / 0.35)
            cx = x_sh + (hw - x_sh) * (s ** 0.76)
            cz = z_sh - (z_sh - z0) * (s ** 1.28)
            x = math.copysign(cx, u)
            z = cz
        pts.append(Vector((x, y, z)))
    return pts


# ---------------------------------------------------------------------------
# Geometry & Mesh Helpers
# ---------------------------------------------------------------------------


def obj_bbox(o: bpy.types.Object) -> tuple[Vector, Vector]:
    pts = [o.matrix_world @ v.co for v in o.data.vertices]
    if not pts:
        return Vector((0.0, 0.0, 0.0)), Vector((0.0, 0.0, 0.0))
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def obj_center(o: bpy.types.Object) -> Vector:
    mn, mx = obj_bbox(o)
    return (mn + mx) * 0.5


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in obj.data.vertices)
        tris.extend(
            (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
            for t in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.58, z_hi_fb: float = -0.22) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


def ensure_outward_normals(o: bpy.types.Object) -> None:
    if o.type != "MESH" or len(o.data.polygons) < 4:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    subsurf_levels: int = 0,
    crease_angle_deg: float = 36.0,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 40.0,
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([Vector(v) for v in verts], [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if subsurf_levels > 0:
        crease_layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
        thresh = math.radians(crease_angle_deg)
        for e in bm.edges:
            if e.is_boundary or len(e.link_faces) != 2 or e.calc_face_angle(0.0) > thresh:
                e[crease_layer] = 0.92
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        set_smooth_shading(obj)

    if subsurf_levels > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels
        sub.use_creases = True
        sub.use_limit_surface = False
        bpy.ops.object.modifier_apply(modifier=sub.name)

    if decimate_ratio is not None and decimate_ratio < 0.999:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if smooth and split_angle_deg < 179.0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    return obj


def triangulate_ngons(obj: bpy.types.Object) -> None:
    if obj.type != "MESH" or len(obj.data.polygons) == 0:
        return
    if not any(len(p.vertices) > 4 for p in obj.data.polygons):
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def repivot_world(obj: bpy.types.Object, pivot: Vector) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.data.transform(Matrix.Translation(-pivot))
    obj.data.update()
    obj.parent = None
    obj.matrix_world = Matrix.Translation(pivot)


def add_hinge_nose_fairing(
    obj: bpy.types.Object,
    p0: Vector,
    p1: Vector,
    radius: float,
    segments: int = 16,
) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    axis = p1 - p0
    if axis.length < 1e-4:
        bm.free()
        return
    u_ax = axis.normalized()
    ref = Vector((0.0, 1.0, 0.0)) if abs(u_ax.y) < 0.9 else Vector((1.0, 0.0, 0.0))
    t1 = u_ax.cross(ref).normalized()
    t2 = u_ax.cross(t1).normalized()
    ring0, ring1 = [], []
    for i in range(segments):
        a = math.tau * i / segments
        off = (t1 * math.cos(a) + t2 * math.sin(a)) * radius
        ring0.append(bm.verts.new(p0 + off))
        ring1.append(bm.verts.new(p1 + off))
    for i in range(segments):
        j = (i + 1) % segments
        f = bm.faces.new((ring0[i], ring0[j], ring1[j], ring1[i]))
        f.smooth = True
    bm.faces.new(tuple(reversed(ring0)))
    bm.faces.new(tuple(ring1))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def open_surface_grid(
    name: str,
    rings: list[list[Vector]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    outward_ref: Vector,
    smooth: bool = True,
) -> bpy.types.Object:
    """Single-surface open quad grid with verified outward face normals."""
    n_r = len(rings)
    n_p = len(rings[0])
    verts = [tuple(p) for ring in rings for p in ring]
    faces = []
    for r in range(n_r - 1):
        for i in range(n_p - 1):
            a = r * n_p + i
            b = r * n_p + i + 1
            c = (r + 1) * n_p + i + 1
            d = (r + 1) * n_p + i
            p0, p1, p2, p3 = Vector(verts[a]), Vector(verts[b]), Vector(verts[c]), Vector(verts[d])
            nrm = (p1 - p0).cross(p2 - p0)
            ctr = 0.25 * (p0 + p1 + p2 + p3)
            if nrm.dot(ctr - outward_ref) < 0.0:
                faces.append((a, d, c, b))
            else:
                faces.append((a, b, c, d))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = smooth
    me.materials.append(mat)
    me.update()
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# GLB Mesh Extractor (reads manilov.ap yak1.glb, strips all materials & pilot)
# ---------------------------------------------------------------------------


def extract_manilov_yak1(glb_path: str) -> dict[str, dict]:
    """Import yak1.glb, align via Yak1.WRL.cleaner.gles, strip all materials/UVs/pilot."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = bpy.ops.import_scene.gltf(filepath=os.path.abspath(glb_path))
    if "FINISHED" not in res:
        raise RuntimeError(f"Failed to import {glb_path}: {res}")

    gles = bpy.data.objects.get("Yak1.WRL.cleaner.gles")
    if gles is None:
        raise RuntimeError("Missing Yak1.WRL.cleaner.gles in yak1.glb")
    w2is = Matrix.Rotation(math.pi, 4, "Z") @ gles.matrix_world.inverted()

    # Strip Poser pilot placeholder (`pilot`), raw low-poly canopy/cockpit shards, and coarse 4-pipe exhausts
    strip_roots = ("pilot", "kabina", "Line01", "Line07", "Box01", "Box02", "Tube04", "Tube05")
    strip_objs: set[bpy.types.Object] = set()
    for sname in strip_roots:
        ro = bpy.data.objects.get(sname)
        if ro is not None:
            strip_objs.add(ro)
            strip_objs.update(ro.children_recursive)

    def to_yak1(v_world: Vector) -> Vector:
        p = w2is @ v_world
        return Vector((p.x * SCALE_X, p.y * SCALE_Y + SHIFT_Y, p.z * SCALE_Z + SHIFT_Z))

    extracted: dict[str, dict] = {}
    for obj in list(bpy.data.objects):
        if obj.type != "MESH" or obj in strip_objs:
            continue
        if obj.name == "fuz_L02-FACES.003":
            # Raw double-walled canopy glass on fuselage — replaced cleanly by single-surface canopy
            continue
        mw = obj.matrix_world
        verts = [to_yak1(mw @ v.co) for v in obj.data.vertices]
        faces = [tuple(p.vertices) for p in obj.data.polygons if len(p.vertices) >= 3]
        if not verts or not faces:
            continue
        extracted[obj.name] = {"name": obj.name, "verts": verts, "faces": faces}

    # Wipe scene completely so zero third-party materials/images/UVs/empties survive
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return extracted


# ---------------------------------------------------------------------------
# Procedural Yak-1 Components: Wheels, Wheel Wells, Exhausts, Canopy, Legacy Pilot
# ---------------------------------------------------------------------------


def build_yak_wheel(
    suffix: str,
    sign: float,
    center: Vector,
    r_outer: float,
    half_w: float,
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build procedural Yak-1 rubber tyre (600x180 / 300x125 mm) and Soviet green stamped wheel hub."""
    r_rim = r_outer * 0.495
    tread_g = 0.0050
    prof = [
        (-half_w * 0.72, r_rim),
        (-half_w * 0.90, r_rim + 0.016),
        (-half_w * 0.99, r_rim + 0.054),
        (-half_w * 0.96, r_outer - 0.038),
        (-half_w * 0.76, r_outer - 0.010),
        (-half_w * 0.56, r_outer - 0.003),
        (-half_w * 0.50, r_outer - tread_g),
        (-half_w * 0.44, r_outer - 0.002),
        (-half_w * 0.22, r_outer),
        (-half_w * 0.16, r_outer - tread_g),
        (-half_w * 0.10, r_outer),
        (half_w * 0.10, r_outer),
        (half_w * 0.16, r_outer - tread_g),
        (half_w * 0.22, r_outer),
        (half_w * 0.44, r_outer - 0.002),
        (half_w * 0.50, r_outer - tread_g),
        (half_w * 0.56, r_outer - 0.003),
        (half_w * 0.76, r_outer - 0.010),
        (half_w * 0.96, r_outer - 0.038),
        (half_w * 0.99, r_rim + 0.054),
        (half_w * 0.90, r_rim + 0.016),
        (half_w * 0.72, r_rim),
    ]
    n_rad = 24
    n_p = len(prof)
    verts = []
    for i in range(n_rad):
        ang = math.tau * i / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        for xo, r in prof:
            verts.append((center.x + xo, center.y + r * ca, center.z + r * sa))
    faces = []
    for i in range(n_rad):
        ni = (i + 1) % n_rad
        for j in range(n_p - 1):
            faces.append((i * n_p + j, i * n_p + j + 1, ni * n_p + j + 1, ni * n_p + j))
    tyre_obj = mesh_object(f"GearTyreMesh{suffix}", verts, faces, collection, mats["tyre"], smooth=True, split_angle_deg=55.0)
    bpy.context.view_layer.objects.active = tyre_obj
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")

    hub_parts: list[bpy.types.Object] = []
    out_x = center.x + sign * (half_w * 0.56)
    hub_parts.append(
        cylinder(f"GearRim_{suffix}", center, r_rim + 0.006, half_w * 1.30,
                 collection, mats["hub_green"], axis=(1.0, 0.0, 0.0), vertices=24)
    )
    hub_parts.append(
        cylinder(f"GearHubRecess_{suffix}", (out_x - sign * 0.010, center.y, center.z),
                 r_rim * 0.76, 0.016, collection, mats["dark"], axis=(1.0, 0.0, 0.0), vertices=20)
    )
    hub_parts.append(
        cylinder(f"GearAxleCap_{suffix}", (out_x + sign * 0.008, center.y, center.z),
                 r_rim * 0.28, 0.032, collection, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=16)
    )
    for k in range(6):
        a = math.tau * k / 6.0
        p0 = center + Vector((sign * (half_w * 0.55), r_rim * 0.52 * math.cos(a), r_rim * 0.52 * math.sin(a)))
        hub_parts.append(cylinder(f"GearLug_{suffix}_{k}", p0, 0.009, 0.016, collection, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=8))
    hub_obj = join_objects(hub_parts, f"GearHubMesh{suffix}", collection)
    return tyre_obj, hub_obj


def build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build recessed Soviet A-14 steel-grey main wheel wells, ribs, retract jacks & brass lines."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # Yak-1 inward-retracting main wheels stow at |X| = 0.80, Y = 0.74, R = 0.32 m
        cx, cy, rad = sign * 0.80, 0.74, 0.32
        zlo_c, zhi_c = _surface_z(bvh_w, cx, cy, -0.58, -0.26)
        bay_roof_z = min(zhi_c - 0.032, zlo_c + 0.12)

        n_seg = 22
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py, -0.58, -0.26)
            z_bot = zlo + 0.004
            z_top = min(zhi - 0.030, max(z_bot + 0.020, zlo + 0.11))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.16 and 0.58 < py_m < 0.88)
                or (sign < 0 and px_m < cx - 0.16 and 0.58 < py_m < 0.88)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_gap:
                liner_faces.append((a0, a1, b1, b0))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, collection, mats["wheel_well"], smooth=True))

        # Outboard strut trough from |X|=1.06 to strut pivot |X|=1.64
        tx0, tx1 = sign * 1.06, sign * 1.64
        ty0, ty1 = 0.58, 0.86
        corners = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _surface_z(bvh_w, px, py, -0.52, -0.24)
            tb_v.append((px, py, zlo + 0.005))
            tt_v.append((px, py, min(zhi - 0.028, max(zlo + 0.020, zlo + 0.10))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_hw.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, collection, mats["wheel_well"], smooth=False))

        # Structural wing ribs, pneumatic retract actuator & brass hydraulic/air lines
        for rx_off in (-0.11, 0.0, 0.11):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.06) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _surface_z(bvh_w, rx, cy, -0.58, -0.26)
            rib_z = min(zhi_r - 0.050, zlo_r + 0.065)
            well_hw.append(box(
                f"WellRib_{sfx}_{rx_off:+.2f}",
                (rx, cy, rib_z),
                (0.012, half_rib * 1.15, 0.018),
                collection, mats["wheel_well_rib"],
            ))

        def _mid_well_z(x_q: float, y_q: float) -> float:
            zl, zh = _surface_z(bvh_w, x_q, y_q, -0.54, -0.26)
            return min(zh - 0.045, zl + 0.060)

        j_a = (sign * 1.56, 0.76, _mid_well_z(sign * 1.56, 0.76))
        j_m = (sign * 1.28, 0.74, _mid_well_z(sign * 1.28, 0.74))
        j_b = (sign * 1.00, 0.72, _mid_well_z(sign * 1.00, 0.72))
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.017, collection, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.009, collection, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 1.52, 0.65, _mid_well_z(sign * 1.52, 0.65)),
            (sign * 1.18, 0.64, _mid_well_z(sign * 1.18, 0.64)),
            (sign * 0.82, 0.63, _mid_well_z(sign * 0.82, 0.63)),
        ]
        well_hw.append(tube_from_points(f"WellHydLine_{sfx}", hyd_pts, 0.0048, collection, mats["hydraulic_brass"], resolution=1))

    return well_hw


def build_m105pa_exhausts(
    fuse_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build authentic Klimov M-105PA 6x individual ejector exhaust stubs per side (12 total)."""
    parts: list[bpy.types.Object] = []
    ys = [2.16 - i * 0.200 for i in range(6)]  # 6 evenly spaced cylinders per bank (2.16 .. 1.16)
    z_ex = 0.125

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # Thin heat-shield backing channel seated flush on the cowling flank
        ch_pts = []
        for y in (2.26, 1.96, 1.66, 1.36, 1.06):
            hit, _, _, _ = fuse_bvh.ray_cast(Vector((sign * 1.2, y, z_ex)), Vector((-sign, 0.0, 0.0)), 1.5)
            hx = hit.x if hit is not None else sign * 0.455
            ch_pts.append((hx + sign * 0.004, y, z_ex))
        parts.append(tube_from_points(f"ExhShield_{sfx}", ch_pts, 0.028, collection, mats["dark"], resolution=1))

        for k, y_st in enumerate(ys):
            hit, _, _, _ = fuse_bvh.ray_cast(Vector((sign * 1.2, y_st, z_ex)), Vector((-sign, 0.0, 0.0)), 1.5)
            hx = hit.x if hit is not None else sign * 0.455
            p_root = Vector((hx - sign * 0.015, y_st + 0.020, z_ex))
            p_tip = Vector((hx + sign * 0.068, y_st - 0.058, z_ex - 0.006))
            parts.append(cylinder_between(f"ExhStub_{sfx}_{k}", p_root, p_tip, 0.020, collection, mats["hot_steel"], vertices=10))
            parts.append(cylinder_between(
                f"ExhBore_{sfx}_{k}",
                p_tip - (p_tip - p_root).normalized() * 0.015,
                p_tip + (p_tip - p_root).normalized() * 0.004,
                0.014, collection, mats["exhaust_bore"], vertices=8,
            ))
    return parts


def build_yak1_canopy(
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build clean single-surface early Yak-1 razorback greenhouse canopy synced to yak1_cockpit.glb.

    Returns (canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame).
    """
    outward_ref = Vector((0.0, -0.52, 0.40))

    # 1. Fixed front windscreen glazing (`Canopy`):
    #    - Flat raked 64 mm front armoured glass pane (52.84 deg)
    #    - Curved port & starboard quarter panes connecting armour posts to main windscreen bow
    arm_bl = Vector((-CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_br = Vector((+CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_tl = Vector((-CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_tr = Vector((+CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))

    ws_verts = [tuple(arm_bl), tuple(arm_br), tuple(arm_tr), tuple(arm_tl)]
    n_arm = (arm_br - arm_bl).cross(arm_tr - arm_bl)
    ws_faces = [(0, 1, 2, 3)] if n_arm.y > 0 else [(0, 3, 2, 1)]
    ws_front = mesh_object("WsArmourFront", ws_verts, ws_faces, collection, mats["glass"], smooth=False)

    quarter_objs: list[bpy.types.Object] = [ws_front]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        n_v, n_h = 7, 5
        grid: list[list[Vector]] = []
        for ih in range(n_h):
            th = ih / (n_h - 1)
            sill_x = sign * (CANOPY_ARMOUR_BOT_X + (0.348 - CANOPY_ARMOUR_BOT_X) * (th ** 0.72))
            sill_y = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sill_z = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            top_x = sign * CANOPY_ARMOUR_TOP_X
            top_y = CANOPY_WS_BOW_Y
            top_z = CANOPY_ARMOUR_TOP_Z
            col_pts: list[Vector] = []
            for iv in range(n_v):
                tv = iv / (n_v - 1)
                bulge = math.sin(math.pi * tv) * 0.022 * th
                px = sill_x + (top_x - sill_x) * (tv ** 1.22) + sign * bulge
                py = sill_y + (top_y - sill_y) * tv
                pz = sill_z + (top_z - sill_z) * tv
                col_pts.append(Vector((px, py, pz)))
            grid.append(col_pts)
        quarter_objs.append(
            open_surface_grid(f"WsQuarter{sfx}", grid, collection, mats["glass"], outward_ref, smooth=True)
        )
    canopy_ws_glass = join_objects(quarter_objs, "Canopy", collection)

    # 2. Sliding framed greenhouse hood (`CanopyHoodGlass`, y in [-0.780, -0.025], single-surface)
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 10.0 for k in range(11)]
    hood_rings = [canopy_arch_points(y, 19) for y in hood_ys]
    hood_glass = open_surface_grid("CanopyHoodGlass", hood_rings, collection, mats["glass"], outward_ref, smooth=True)

    # 3. Fixed aft razorback quarter glazing (`RearCanopyGlass`, y in [-1.280, -0.780], single-surface)
    rear_ys = [CANOPY_HOOD_REAR_Y + (CANOPY_REAR_END_Y - CANOPY_HOOD_REAR_Y) * k / 8.0 for k in range(9)]
    rear_rings = [canopy_arch_points(y, 19) for y in rear_ys]
    rear_glass = open_surface_grid("RearCanopyGlass", rear_rings, collection, mats["glass"], outward_ref, smooth=True)

    # 4. Authentic early Yak-1 exterior metal canopy frames (painted airframe camo, tag == 4)
    bow_pts = canopy_arch_points(CANOPY_WS_BOW_Y, 19)
    ws_frame_parts: list[bpy.types.Object] = [
        tube_from_points("WsBowArch", [tuple(p) for p in bow_pts], 0.013, collection, mats["airframe"], resolution=1),
        cylinder_between("WsArmPostL", arm_bl, arm_tl, 0.013, collection, mats["airframe"], vertices=8),
        cylinder_between("WsArmPostR", arm_br, arm_tr, 0.013, collection, mats["airframe"], vertices=8),
        cylinder_between("WsArmTop", arm_tl, arm_tr, 0.012, collection, mats["airframe"], vertices=8),
        cylinder_between("WsArmBot", arm_bl, arm_br, 0.014, collection, mats["airframe"], vertices=8),
    ]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        sill_pts = []
        for k in range(7):
            th = k / 6.0
            sx = sign * (CANOPY_ARMOUR_BOT_X + (0.348 - CANOPY_ARMOUR_BOT_X) * (th ** 0.72))
            sy = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sz = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            sill_pts.append((sx, sy, sz))
        ws_frame_parts.append(tube_from_points(f"WsQuarterSill{sfx}", sill_pts, 0.014, collection, mats["airframe"], resolution=1))
    ws_frame = join_objects(ws_frame_parts, "WindscreenFrame", collection)

    # Early Yak-1 sliding greenhouse framing: front arch, mid transverse bow, rear arch, sill & upper rails
    hood_frame_parts: list[bpy.types.Object] = [
        tube_from_points("HoodArchFront", [tuple(p) for p in canopy_arch_points(CANOPY_WS_BOW_Y - 0.008, 19)], 0.012, collection, mats["airframe"], resolution=1),
        tube_from_points("HoodArchMid", [tuple(p) for p in canopy_arch_points(CANOPY_HOOD_MID_Y, 19)], 0.010, collection, mats["airframe"], resolution=1),
        tube_from_points("HoodArchRear", [tuple(p) for p in canopy_arch_points(CANOPY_HOOD_REAR_Y, 19)], 0.013, collection, mats["airframe"], resolution=1),
    ]
    for idx_s, sfx in ((0, "SillL"), (18, "SillR"), (5, "UpperL"), (13, "UpperR")):
        rad = 0.013 if "Sill" in sfx else 0.0085
        pts_rail = [tuple(r[idx_s]) for r in hood_rings]
        hood_frame_parts.append(tube_from_points(f"HoodRail{sfx}", pts_rail, rad, collection, mats["airframe"], resolution=1))
    hood_frame = join_objects(hood_frame_parts, "CanopyHoodFrame", collection)

    # Fixed aft razorback greenhouse framing meeting the high turtledeck collar at y = -1.280
    rear_frame_parts: list[bpy.types.Object] = [
        tube_from_points("RearArchMid", [tuple(p) for p in canopy_arch_points(-1.030, 19)], 0.010, collection, mats["airframe"], resolution=1),
        tube_from_points("RearArchEnd", [tuple(p) for p in canopy_arch_points(CANOPY_REAR_END_Y, 19)], 0.014, collection, mats["airframe"], resolution=1),
    ]
    for idx_s, sfx in ((0, "SillL"), (18, "SillR"), (5, "UpperL"), (13, "UpperR")):
        rad = 0.013 if "Sill" in sfx else 0.0085
        pts_rail = [tuple(r[idx_s]) for r in rear_rings]
        rear_frame_parts.append(tube_from_points(f"RearRail{sfx}", pts_rail, rad, collection, mats["airframe"], resolution=1))
    rear_frame = join_objects(rear_frame_parts, "RearCanopyFrame", collection)

    return canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior-visible 1941-42 Yak-1 cockpit tub, steel seat armour, PBP-1 sight & VVS pilot."""
    parts = [
        box("ExtCockpitFloor", (0.0, -0.45, 0.00), (0.46, 1.15, 0.03), collection, mats["interior"]),
        box("ExtCockpitWallL", (-0.25, -0.45, 0.25), (0.03, 1.15, 0.46), collection, mats["interior"]),
        box("ExtCockpitWallR", (0.25, -0.45, 0.25), (0.03, 1.15, 0.46), collection, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.84, 0.30), (0.46, 0.04, 0.54), collection, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.22, 0.28), (0.46, 0.04, 0.46), collection, mats["interior"]),
        box("ExtCoaming", (0.0, 0.16, 0.51), (0.40, 0.18, 0.04), collection, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, 0.12, 0.37), (0.42, 0.04, 0.28), collection, mats["cockpit_dark"],
            rotation=(math.radians(-6.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.56, 0.13), (0.34, 0.30, 0.04), collection, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.71, 0.37), (0.34, 0.035, 0.44), collection, mats["interior"],
            rotation=(math.radians(8.0), 0.0, 0.0)),
        # Early Yak-1 8 mm solid steel backplate + leather headrest pad (faired into razorback deck)
        box("ExtSeatArmour", (0.0, -0.75, 0.49), (0.32, 0.022, 0.54), collection, mats["cockpit_dark"]),
        box("ExtHeadrestPad", (0.0, -0.72, 0.68), (0.19, 0.055, 0.12), collection, mats["leather"]),
        # Solid faired razorback rear headrest deck behind seat armour
        box("ExtRazorbackDeck", (0.0, -1.04, 0.66), (0.24, 0.48, 0.24), collection, mats["interior"]),
        # PBP-1 reflector sight
        box("ExtSightBase", (0.0, 0.04, 0.59), (0.068, 0.088, 0.052), collection, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, 0.02, 0.68), (0.074, 0.008, 0.066), collection, mats["glass"],
            rotation=(math.radians(42.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.22, 0.03), (0.0, -0.25, 0.36), 0.016, collection, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1941-42 VVS fighter pilot (helmet crown Z=0.785 safely below hood crown 0.858)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -0.58, 0.17), (0.0, -0.59, 0.35), (0.0, -0.60, 0.51),
    ], 0.115, collection, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.60, 0.50), (0.30, 0.13, 0.09), collection, mats["pilot_suit"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.072, -0.51, 0.40),
                         (0.028, 0.018, 0.25), collection, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.084, -0.54, 0.17),
                                      (s * 0.090, -0.30, 0.15), 0.050, collection, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.090, -0.30, 0.15),
                                      (s * 0.090, -0.06, 0.08), 0.040, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Up", (0.14, -0.58, 0.49), (0.12, -0.42, 0.35), 0.036, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Lo", (0.12, -0.42, 0.35), (0.02, -0.25, 0.35), 0.030, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.14, -0.58, 0.49), (-0.19, -0.40, 0.36), 0.036, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Lo", (-0.19, -0.40, 0.36), (-0.19, -0.18, 0.39), 0.030, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotNeck", (0.0, -0.58, 0.59), 0.044, 0.050, collection, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.612, 0.062, 0.072), (0.652, 0.084, 0.094), (0.698, 0.088, 0.100),
        (0.742, 0.078, 0.090), (0.772, 0.048, 0.058), (0.784, 0.016, 0.020),
    ):
        head_rings.append([(rx * math.cos(a), -0.54 + ry * math.sin(a), hz)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, collection, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggle_{s:+.0f}", (s * 0.026, -0.45, 0.714),
                              0.018, 0.018, collection, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    out = join_objects(parts, "CanopyFrameLegacy", collection)
    uv_unwrap_all([out])
    return out


# ---------------------------------------------------------------------------
# Fuselage Refinement & Slicing (`FuselageFront`, `FuselageCenter`, `FuselageRear`)
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Refine manilov.ap Yak-1 razorback fuselage, seal cockpit sills, subdivide, and slice."""
    fsrc = extracted["fuz_L02-FACES.001"]
    raw_obj = build_mesh_obj(
        "FuselageRaw", fsrc["verts"], fsrc["faces"],
        collection, mats["airframe"], subsurf_levels=0, split_angle_deg=180.0,
    )

    bm = bmesh.new()
    bm.from_mesh(raw_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Remove raw low-poly canopy framing/roof faces strictly inside the cockpit bay
    #    while preserving the solid high razorback spine aft of CANOPY_REAR_END_Y (-1.280)
    #    and forward nose cowling ahead of CANOPY_WS_FOOT_Y (+0.355).
    drop_canopy = []
    for f in bm.faces:
        c = f.calc_center_median()
        if CANOPY_REAR_END_Y + 0.01 <= c.y <= CANOPY_WS_FOOT_Y - 0.01:
            sill = canopy_sill_z(c.y)
            hw = canopy_half_width(c.y)
            max_z = max(v.co.z for v in f.verts)
            if (c.z > sill + 0.012 or max_z > sill + 0.025) and abs(c.x) < hw + 0.055:
                drop_canopy.append(f)
    if drop_canopy:
        bmesh.ops.delete(bm, geom=drop_canopy, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    for v in bm.verts:
        if CANOPY_REAR_END_Y + 0.02 <= v.co.y <= CANOPY_WS_FOOT_Y - 0.02:
            sill = canopy_sill_z(v.co.y)
            hw = canopy_half_width(v.co.y)
            if abs(v.co.x) < hw + 0.04 and v.co.z > sill:
                v.co.z = sill - 0.004

    # 2. Gently blend the high razorback turtledeck spine aft of y = -1.22 so its crest
    #    meets CANOPY_REAR_CROWN_Z (+0.838 m at y = -1.280) with a dead-flush aerodynamic
    #    razorback taper down into the vertical fin fillet at y = -3.70.
    for v in bm.verts:
        p = v.co
        if -3.70 < p.y < -1.15 and p.z > 0.45:
            ty = max(0.0, min(1.0, (p.y - (-3.70)) / (-1.28 - (-3.70))))
            wy = ty * ty * (3.0 - 2.0 * ty)
            tz = max(0.0, min(1.0, (p.z - 0.45) / 0.25))
            wz = tz * tz * (3.0 - 2.0 * tz)
            wx = max(0.0, 1.0 - (abs(p.x) / 0.38) ** 2)
            p.z += 0.062 * wy * wz * (0.45 + 0.55 * wx)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    crease_layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        mid = 0.5 * (e.verts[0].co + e.verts[1].co)
        if (
            e.is_boundary
            or len(e.link_faces) != 2
            or e.calc_face_angle(0.0) > math.radians(36.0)
            or mid.y > 2.55
            or mid.y < -4.55
        ):
            e[crease_layer] = 0.92
    bm.to_mesh(raw_obj.data)
    bm.free()
    raw_obj.data.update()

    # Smooth Catmull-Clark Subsurf (level 1 -> crisp organic Yak-1 Klimov nose & razorback spine)
    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    sub = raw_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    sub.use_creases = True
    sub.use_limit_surface = False
    bpy.ops.object.modifier_apply(modifier=sub.name)

    # 3. Watertight cockpit sill skirts + forward windscreen deck lip + aft razorback arch bridge
    bvh_fus = make_bvh([raw_obj])
    skirt_parts: list[bpy.types.Object] = []
    for side in (-1.0, 1.0):
        pts_in, pts_out = [], []
        for k in range(25):
            yk = CANOPY_REAR_END_Y + (CANOPY_WS_FOOT_Y - CANOPY_REAR_END_Y) * k / 24.0
            wk = canopy_half_width(yk)
            sk = canopy_sill_z(yk)
            hit, _, _, _ = bvh_fus.ray_cast(
                Vector((side * (wk + 0.14), yk, sk + 0.12)),
                Vector((-side * 0.65, 0.0, -0.76)).normalized(),
                0.50,
            )
            if hit is not None and hit.z > 0.25:
                xo, zo = hit.x, hit.z
            else:
                xo, zo = side * (wk + 0.055), sk - 0.025
            pts_in.append((side * max(0.02, wk - 0.012), yk, sk - 0.008))
            pts_out.append((xo + side * 0.004, yk, min(zo, sk - 0.010)))
        sv = pts_in + pts_out
        nk = len(pts_in)
        sf = []
        for k in range(nk - 1):
            q = (k, k + 1, nk + k + 1, nk + k)
            sf.append(q if side > 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, collection, mats["airframe"], smooth=True))

    # Forward cowling lip sealing windscreen foot cleanly onto upper nose skin
    fwd_r0 = [(p.x, CANOPY_WS_FOOT_Y - 0.015, p.z) for p in canopy_arch_points(CANOPY_WS_BOW_Y, 17)]
    # Clamp forward deck height cleanly to windscreen foot
    fwd_r0 = [(x * 0.56, CANOPY_WS_FOOT_Y - 0.012, min(z, CANOPY_ARMOUR_BOT_Z)) for x, _, z in fwd_r0]
    fwd_r1 = [(x * 1.16, CANOPY_WS_FOOT_Y + 0.055, min(z, CANOPY_ARMOUR_BOT_Z - 0.006)) for x, _, z in fwd_r0]
    skirt_parts.append(loft("FwdWindscreenBridge", [fwd_r0, fwd_r1], collection, mats["airframe"], cap_start=False, cap_end=True, split_angle_deg=42.0))

    # Flush aft razorback arch bridge sealing RearCanopyGlass end collar onto the high turtledeck
    aft_r0 = [tuple(p + Vector((0.0, -0.065, -0.004))) for p in canopy_arch_points(CANOPY_REAR_END_Y, 19)]
    aft_r1 = [tuple(p) for p in canopy_arch_points(CANOPY_REAR_END_Y, 19)]
    skirt_parts.append(loft("RearRazorbackBridge", [aft_r0, aft_r1], collection, mats["airframe"], cap_start=True, cap_end=False, split_angle_deg=42.0))

    raw_obj = join_objects([raw_obj] + skirt_parts, "FuselageIntact", collection)
    ensure_outward_normals(raw_obj)
    set_smooth_shading(raw_obj)

    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = duplicate_mesh(raw_obj, name, collection)
        bm_c = bmesh.new()
        bm_c.from_mesh(copy.data)
        for cut_y in (FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y):
            bmesh.ops.bisect_plane(
                bm_c,
                geom=bm_c.verts[:] + bm_c.edges[:] + bm_c.faces[:],
                plane_co=(0.0, cut_y, 0.0),
                plane_no=(0.0, 1.0, 0.0),
            )
        drop = [f for f in bm_c.faces if not keep_fn(f.calc_center_median().y)]
        if drop:
            bmesh.ops.delete(bm_c, geom=drop, context="FACES")
        bmesh.ops.delete(bm_c, geom=[v for v in bm_c.verts if not v.link_faces], context="VERTS")
        bm_c.to_mesh(copy.data)
        bm_c.free()
        copy.data.update()

        dt = copy.modifiers.new("SmoothSeam", "DATA_TRANSFER")
        dt.object = raw_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.select_all(action="DESELECT")
        copy.select_set(True)
        bpy.context.view_layer.objects.active = copy
        bpy.ops.object.modifier_apply(modifier=dt.name)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= FUSELAGE_CUT_FRONT_Y)
    f_center = _cut_piece("FuselageCenter", lambda y: FUSELAGE_CUT_REAR_Y <= y <= FUSELAGE_CUT_FRONT_Y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= FUSELAGE_CUT_REAR_Y)
    bpy.data.objects.remove(raw_obj, do_unlink=True)
    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Main Build Pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    if not os.path.exists(SRC_GLB):
        raise FileNotFoundError(f"Missing vetted source GLB: {SRC_GLB}")

    extracted = extract_manilov_yak1(SRC_GLB)
    print(f"[yak1] extracted {len(extracted)} clean geometry parts from manilov.ap yak1.glb")

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "yak1", load_airframe=False)
    mats["hub_green"] = material("hub_green", (0.062, 0.112, 0.052), roughness=0.46, metallic=0.22)
    mats["tip_white"] = material("tip_white", (0.78, 0.78, 0.74), roughness=0.45, metallic=0.05)
    mats["wheel_well"] = material("wheel_well", (0.14, 0.165, 0.180), roughness=0.66, metallic=0.14, double_sided=True)
    mats["wheel_well_rib"] = material("wheel_well_rib", (0.18, 0.210, 0.225), roughness=0.56, metallic=0.28, double_sided=True)
    mats["hydraulic_brass"] = material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80)
    mats["indicator_red"] = material("indicator_red", (0.62, 0.045, 0.032), roughness=0.42, metallic=0.08)
    mats["interior"] = material("interior", (0.14, 0.165, 0.185), roughness=0.72, metallic=0.10)  # VVS A-14 steel-grey
    mats["leather"] = material("leather", (0.072, 0.032, 0.018), roughness=0.64, metallic=0.02)
    mats["harness"] = material("harness", (0.24, 0.21, 0.13), roughness=0.88, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.125, 0.115, 0.068), roughness=0.86, metallic=0.0)
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    mats["port_lens"] = material("port_lens", (0.34, 0.025, 0.020), roughness=0.14, metallic=0.05)
    mats["starboard_lens"] = material("starboard_lens", (0.020, 0.24, 0.065), roughness=0.14, metallic=0.05)

    # 1. Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`)
    f_front, f_center, f_rear = build_and_slice_fuselage(extracted, mats, col_ext)
    fuse_bvh = make_bvh([f_front, f_center, f_rear])

    # 2. Wings (`WingL`, `WingR`), Horizontal Tailplanes (`StabL`, `StabR`), Vertical `Fin` & `Rudder`
    wing_l = build_mesh_obj(
        "WingL", extracted["LineMM06-FACES.001"]["verts"], extracted["LineMM06-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )
    wing_r = build_mesh_obj(
        "WingR", extracted["LineMM07-FACES.001"]["verts"], extracted["LineMM07-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )
    stab_l = build_mesh_obj(
        "StabL", extracted["LineTT10-FACES.001"]["verts"], extracted["LineTT10-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )
    stab_r = build_mesh_obj(
        "StabR", extracted["LineTT11-FACES.001"]["verts"], extracted["LineTT11-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=180.0,
    )
    fin_obj = build_mesh_obj(
        "Fin", extracted["Object02-FACES.001"]["verts"], extracted["Object02-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=42.0,
    )
    rudder = build_mesh_obj(
        "Rudder", extracted["Object01-FACES.001"]["verts"], extracted["Object01-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, split_angle_deg=42.0,
    )

    # Ventral mid-fuselage water radiator bath (`Line06`) + symmetrical wing-root carburetor intake scoops
    rad_bath = build_mesh_obj(
        "VentralRadiatorBath", extracted["Line06-FACES.001"]["verts"], extracted["Line06-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=0, crease_angle_deg=36.0, split_angle_deg=42.0,
    )
    intake_objs: list[bpy.types.Object] = []
    if "LineMM06-FACES.003" in extracted:
        sh_in = extracted["LineMM06-FACES.003"]
        intake_objs.append(build_mesh_obj("WingRootIntakeL", sh_in["verts"], sh_in["faces"], col_ext, mats["airframe"], split_angle_deg=42.0))
        mir_verts = [Vector((-v.x, v.y, v.z)) for v in sh_in["verts"]]
        mir_faces = [tuple(reversed(f)) for f in sh_in["faces"]]
        intake_objs.append(build_mesh_obj("WingRootIntakeR", mir_verts, mir_faces, col_ext, mats["airframe"], split_angle_deg=42.0))

    # Dorsal radio mast (`Cylinder01`, painted upper camo)
    mast_obj = build_mesh_obj(
        "RadioMast", extracted["Cylinder01-FACES.001"]["verts"], extracted["Cylinder01-FACES.001"]["faces"],
        col_ext, mats["airframe"], split_angle_deg=42.0,
    )

    # 3. Exact plane-bisected Control Surfaces via hinged_surface.py (`Pivot = Vec3F.Zero`!)
    #    Keep port & starboard wings and tailplanes strictly separate during bisection!
    wing_l_env = duplicate_mesh(wing_l, "WingLEnvTmp", col_ext)
    wing_r_env = duplicate_mesh(wing_r, "WingREnvTmp", col_ext)
    stab_l_env = duplicate_mesh(stab_l, "StabLEnvTmp", col_ext)
    stab_r_env = duplicate_mesh(stab_r, "StabREnvTmp", col_ext)
    cove_objs: list[bpy.types.Object] = []

    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 2.580, 4.520, -0.660, -0.190,
        static_objs=[wing_l], envelope_objs=[wing_l_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fit_degree=None, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 2.580, 4.520, -0.660, -0.190,
        static_objs=[wing_r], envelope_objs=[wing_r_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fit_degree=None, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_l, ail_r = ail_l_res.obj, ail_r_res.obj
    cove_objs.extend([ail_l_res.cove, ail_r_res.cove])

    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.560, 2.520, -1.040, -0.680,
        static_objs=[wing_l], envelope_objs=[wing_l_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.560, 2.520, -1.040, -0.680,
        static_objs=[wing_r], envelope_objs=[wing_r_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_l, flp_r = flp_l_res.obj, flp_r_res.obj
    cove_objs.extend([flp_l_res.cove, flp_r_res.cove])

    stab_l_mn, _ = obj_bbox(stab_l)
    _, stab_r_mx = obj_bbox(stab_r)
    stab_tip_x = round(min(abs(stab_l_mn.x), abs(stab_r_mx.x)) - 0.06, 3)
    print(f"[yak1] stab_tip_x={stab_tip_x:.3f} (L={stab_l_mn.x:.3f}, R={stab_r_mx.x:.3f})")

    elev_l_res = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.140, stab_tip_x, -4.620, -4.620,
        static_objs=[stab_l], envelope_objs=[stab_l_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.007, end_gap=0.010, n_span=14, n_chord=9,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    elev_r_res = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.140, stab_tip_x, -4.620, -4.620,
        static_objs=[stab_r], envelope_objs=[stab_r_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.007, end_gap=0.010, n_span=14, n_chord=9,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    elev_l, elev_r = elev_l_res.obj, elev_r_res.obj
    cove_objs.extend([elev_l_res.cove, elev_r_res.cove])

    for tmp_e in (wing_l_env, wing_r_env, stab_l_env, stab_r_env):
        bpy.data.objects.remove(tmp_e, do_unlink=True)

    # Measure exact slanted sternpost hinge axis on Rudder LE & add cylindrical nose fairing
    rud_pts = [v.co for v in rudder.data.vertices]
    rud_z_lo = min(p.z for p in rud_pts) + 0.14
    rud_z_hi = max(p.z for p in rud_pts) - 0.16
    y_lo = max(p.y for p in rud_pts if abs(p.z - rud_z_lo) < 0.12)
    y_hi = max(p.y for p in rud_pts if abs(p.z - rud_z_hi) < 0.12)
    rud_p0 = Vector((0.0, y_lo - 0.024, rud_z_lo))
    rud_p1 = Vector((0.0, y_hi - 0.024, rud_z_hi))
    rud_axis_bl = (rud_p1 - rud_p0).normalized()
    rud_piv = 0.5 * (rud_p0 + rud_p1)
    add_hinge_nose_fairing(rudder, rud_p0, rud_p1, radius=0.040, segments=16)

    # 4. Articulated Ventral Water Radiator Exit Flap (`RadiatorFlap`, tag == 6)
    #    Flush inside the sloped aft exit lip of `rad_bath` (y=-1.68 z=-0.766 -> y=-1.90 z=-0.694).
    rad_flap = box(
        "RadiatorFlap", (0.0, -1.79, -0.730), (0.46, 0.22, 0.020),
        col_ext, mats["airframe"], rotation=(math.radians(-19.0), 0.0, 0.0),
    )
    rf_piv = Vector((0.0, -1.68, -0.766))

    # 5. Spinner (`Sphere01`) & 3-Blade 3.00 m VISh-61P Propeller
    spinner = build_mesh_obj(
        "Spinner", extracted["Sphere01-FACES.001"]["verts"], extracted["Sphere01-FACES.001"]["faces"],
        col_ext, mats["airframe"], subsurf_levels=0, crease_angle_deg=42.0, split_angle_deg=45.0,
    )
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    blade_objs = []
    for idx, bname in enumerate(("Line05-FACES.001", "Line16-FACES.001", "Line17-FACES.001")):
        sh = extracted[bname]
        b_obj = build_mesh_obj(
            f"PropBlade_{idx}", sh["verts"], sh["faces"],
            col_ext, mats["prop_blade"], subsurf_levels=0, split_angle_deg=44.0,
        )
        blade_objs.append(b_obj)
    prop_blades = join_objects(blade_objs, "PropellerBlades", col_ext)
    raw_r_max = max(math.hypot(v.co.x, v.co.z - THRUST_Z) for v in prop_blades.data.vertices)
    r_scale = PROP_RADIUS_M / max(raw_r_max, 1e-4)
    for v in prop_blades.data.vertices:
        v.co.x *= r_scale
        v.co.z = THRUST_Z + (v.co.z - THRUST_Z) * r_scale
    prop_blades.data.update()
    apply_material(prop_blades, mats["prop_blade"])

    # 6. Early Yak-1 Framed Razorback Greenhouse Canopy (`Canopy`, `CanopyHood`, `RearCanopy*`)
    canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame = build_yak1_canopy(mats, col_ext)

    # 7. Carved Soviet A-14 Main Wheel Wells & Articulated Extended Main + Tail Landing Gear
    well_hw = build_wheel_wells([wing_l, wing_r], mats, col_ext)

    # Painted main gear fairing doors (`stv_gl03`+`stv_gl04` port, `stv_gl1`+`stv_gl2` stbd + inner bay doors)
    door_l_parts = [
        build_mesh_obj("MainDoorUpL", extracted["stv_gl03-FACES.001"]["verts"], extracted["stv_gl03-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
        build_mesh_obj("MainDoorLoL", extracted["stv_gl04-FACES.001"]["verts"], extracted["stv_gl04-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
        box("MainInnerDoorL", (-0.50, 0.74, -0.78), (0.020, 0.56, 0.34), col_ext, mats["airframe"], rotation=(0.0, math.radians(10.0), 0.0)),
    ]
    door_r_parts = [
        build_mesh_obj("MainDoorUpR", extracted["stv_gl1-FACES.001"]["verts"], extracted["stv_gl1-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
        build_mesh_obj("MainDoorLoR", extracted["stv_gl2-FACES.001"]["verts"], extracted["stv_gl2-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
        box("MainInnerDoorR", (+0.50, 0.74, -0.78), (0.020, 0.56, 0.34), col_ext, mats["airframe"], rotation=(0.0, math.radians(-10.0), 0.0)),
    ]
    door_l_obj = join_objects(door_l_parts, "GearDoorsL", col_ext)
    door_r_obj = join_objects(door_r_parts, "GearDoorsR", col_ext)

    # Tailwheel doors (`stv_xv1`, `stv_xv02`, painted underside AMT-7 on static tail bay)
    taildoor_objs = [
        build_mesh_obj("TailDoorL", extracted["stv_xv1-FACES.001"]["verts"], extracted["stv_xv1-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
        build_mesh_obj("TailDoorR", extracted["stv_xv02-FACES.001"]["verts"], extracted["stv_xv02-FACES.001"]["faces"], col_ext, mats["airframe"], split_angle_deg=40.0),
    ]

    # Static painted airframe (`ExteriorStatic`)
    ext_static = join_objects(
        [wing_l, wing_r, *cove_objs, stab_l, stab_r, rad_bath, *intake_objs, mast_obj, *taildoor_objs],
        "ExteriorStatic",
        col_ext,
    )

    # 8. Hardware Details (`ExteriorHardware`):
    #    12x M-105PA exhaust stubs, chin oil cooler & ventral water radiator honeycomb cores + vanes,
    #    stationary 20 mm ShVAK hub barrel, twin 7.62 mm ShKAS upper-nose troughs & barrels,
    #    port wing pitot probe, antenna wire, wingtip nav lenses, wingtop gear indicator pins, carved wheel wells
    hw_parts: list[bpy.types.Object] = []
    hw_parts.extend(well_hw)
    hw_parts.extend(build_m105pa_exhausts(fuse_bvh, mats, col_ext))

    # Chin oil cooler recessed core & splitter vanes (inside nose chin scoop y ~ +2.26, z ~ -0.50)
    hw_parts.append(box("ChinOilCore", (0.0, 2.22, -0.505), (0.28, 0.05, 0.145), col_ext, mats["exhaust_bore"]))
    for zv in (-0.465, -0.505, -0.545):
        hw_parts.append(box(f"ChinOilVane_{zv:.3f}", (0.0, 2.25, zv), (0.26, 0.07, 0.008), col_ext, mats["metal_strut"]))

    # Ventral water radiator forward honeycomb core & horizontal splitter vanes (inside Line06 mouth)
    hw_parts.append(box("VentralRadCore", (0.0, -0.74, -0.765), (0.58, 0.05, 0.22), col_ext, mats["exhaust_bore"]))
    for zv in (-0.70, -0.75, -0.80, -0.85):
        hw_parts.append(box(f"VentralRadVane_{zv:.2f}", (0.0, -0.71, zv), (0.56, 0.08, 0.009), col_ext, mats["metal_strut"]))

    # Wing-root carburetor intake dark throats
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        hw_parts.append(box(f"WingRootThroat_{sfx}", (sign * 0.30, 1.30, -0.595), (0.16, 0.04, 0.085), col_ext, mats["exhaust_bore"]))

    # Stationary 20 mm ShVAK hub cannon barrel protruding through hollow spinner tip (0.000 m gun check!)
    hw_parts.append(cylinder_between(
        "ShvakMuzzleRing",
        (0.0, S_COG - 0.045, THRUST_Z),
        tuple(SHVAK_MUZZLE_BL),
        0.018, col_ext, mats["gun_metal"], vertices=14,
    ))
    hw_parts.append(cylinder_between(
        "ShvakBore",
        (0.0, S_COG - 0.030, THRUST_Z),
        (0.0, SHVAK_MUZZLE_BL.y + 0.002, THRUST_Z),
        0.011, col_ext, mats["exhaust_bore"], vertices=12,
    ))

    # Twin synchronized 7.62 mm ShKAS upper-nose blast troughs + steel gun barrels (exact muzzle coords!)
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        mx = sign * SHKAS_MUZZLE_STBD_BL.x
        my = SHKAS_MUZZLE_STBD_BL.y
        mz = SHKAS_MUZZLE_STBD_BL.z
        hw_parts.append(cylinder_between(
            f"ShkasTrough_{sfx}",
            (mx, my - 0.22, mz - 0.004),
            (mx, my + 0.20, mz - 0.010),
            0.015, col_ext, mats["cockpit_dark"], vertices=12,
        ))
        hw_parts.append(cylinder_between(
            f"ShkasBarrel_{sfx}",
            (mx, my - 0.24, mz),
            (mx, my, mz),
            0.010, col_ext, mats["gun_metal"], vertices=12,
        ))
        hw_parts.append(cylinder_between(
            f"ShkasBore_{sfx}",
            (mx, my - 0.02, mz),
            (mx, my + 0.002, mz),
            0.0055, col_ext, mats["exhaust_bore"], vertices=8,
        ))

    # Port wing pitot tube (`Tube07`), dorsal antenna wire (`Line28`), wingtop gear indicator pins (`Line29`/`Line30`)
    hw_parts.append(build_mesh_obj(
        "PitotProbe", extracted["Tube07-FACES.001"]["verts"], extracted["Tube07-FACES.001"]["faces"],
        col_ext, mats["metal_strut"], split_angle_deg=44.0,
    ))
    hw_parts.append(build_mesh_obj(
        "AntennaWire", extracted["Line28-FACES.001"]["verts"], extracted["Line28-FACES.001"]["faces"],
        col_ext, mats["dark"], split_angle_deg=44.0,
    ))
    for nm, sfx in (("Line29-FACES.001", "L"), ("Line30-FACES.001", "R")):
        if nm in extracted:
            hw_parts.append(build_mesh_obj(
                f"GearIndPin_{sfx}", extracted[nm]["verts"], extracted[nm]["faces"],
                col_ext, mats["indicator_red"], split_angle_deg=44.0,
            ))

    # Wingtip navigation lenses (ruby port, emerald starboard)
    hw_parts.append(box("NavLensL", (-4.97, 0.24, -0.095), (0.045, 0.095, 0.032), col_ext, mats["port_lens"]))
    hw_parts.append(box("NavLensR", (+4.97, 0.24, -0.095), (0.045, 0.095, 0.032), col_ext, mats["starboard_lens"]))

    ext_hw = join_objects(hw_parts, "ExteriorHardware", col_ext)

    # 9. Tag & pack shared 4K UV atlas across ALL painted airframe meshes
    #    tag 0 = forward metal nose/cowling & cockpit fuselage,
    #    1 = plywood/fabric wings, flaps, coves, tailplane, rad bath, mast,
    #    2 = fabric control surfaces (ailerons, elevators, rudder),
    #    3 = spinner, 4 = canopy frames, 5 = rear razorback fabric fuselage,
    #    6 = underside gear doors & ventral radiator flap, 7 = vertical tail fin
    for o, t in (
        (f_front, 0), (f_center, 0), (f_rear, 5),
        (ext_static, 1), (flp_l, 1), (flp_r, 1),
        (ail_l, 2), (ail_r, 2), (elev_l, 2), (elev_r, 2), (rudder, 2),
        (spinner, 3), (ws_frame, 4), (hood_frame, 4), (rear_frame, 4),
        (door_l_obj, 6), (door_r_obj, 6), (rad_flap, 6), (fin_obj, 7),
    ):
        set_tag_attribute(o, t)

    painted = [
        f_front, f_center, f_rear, ext_static, fin_obj,
        ail_l, ail_r, flp_l, flp_r, elev_l, elev_r, rudder,
        spinner, ws_frame, hood_frame, rear_frame,
        door_l_obj, door_r_obj, rad_flap,
    ]
    for o in painted:
        triangulate_ngons(o)
    pack_shared_uv_atlas(painted, margin=0.0025)

    if not fast:
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "yak1", size=4096, ao_size=2048, ao_samples=24)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_new = create_common_materials(TEX_DIR, "yak1", load_airframe=True)
        mats["airframe"] = mats_new["airframe"]

    for o in painted:
        apply_material(o, mats["airframe"])

    # Attach white tail navigation light to Rudder AFTER atlas bake so it keeps bright white material
    tail_lens = box("TailNavLens", (0.0, -5.345, 0.340), (0.030, 0.045, 0.045), col_ext, mats["tail_lens"])
    uv_unwrap_all([tail_lens])
    rudder = join_objects([rudder, tail_lens], "Rudder", col_ext)

    # 10. Articulated Landing Gear Meshes (exact ground contacts -1.7600 / -0.7100 m!)
    wh_piv_l = Vector((-MAIN_WHEEL_X, MAIN_WHEEL_Y, MAIN_WHEEL_GROUND_Z + MAIN_WHEEL_RADIUS))
    wh_piv_r = Vector((+MAIN_WHEEL_X, MAIN_WHEEL_Y, MAIN_WHEEL_GROUND_Z + MAIN_WHEEL_RADIUS))
    tyre_l_obj, hub_l_obj = build_yak_wheel("L", -1.0, wh_piv_l, MAIN_WHEEL_RADIUS, MAIN_WHEEL_HALF_W, mats, col_ext)
    tyre_r_obj, hub_r_obj = build_yak_wheel("R", +1.0, wh_piv_r, MAIN_WHEEL_RADIUS, MAIN_WHEEL_HALF_W, mats, col_ext)

    strut_configs = (
        ("L", -1.0, wh_piv_l, ("Line21-FACES.001", "Line23-FACES.001", "Line25-FACES.001", "Line26-FACES.001", "Line27-FACES.001"), ("Line22-FACES.001", "Line24-FACES.001")),
        ("R", +1.0, wh_piv_r, ("Line02-FACES.001", "Line04-FACES.001", "Line03-FACES.001", "Line09-FACES.001", "Line08-FACES.001"), ("Line19-FACES.001", "Line20-FACES.001")),
    )
    strut_objs: dict[str, bpy.types.Object] = {}
    oleo_objs: dict[str, bpy.types.Object] = {}
    for sfx, sign, wh_piv, up_names, lo_names in strut_configs:
        up_list = [
            build_mesh_obj(f"GearUp_{sfx}_{i}", extracted[nm]["verts"], extracted[nm]["faces"], col_ext, mats["metal_strut"], split_angle_deg=44.0)
            for i, nm in enumerate(up_names) if nm in extracted
        ]
        sx_leg = sign * (MAIN_WHEEL_X + 0.015)
        sy_leg = wh_piv.y - 0.08
        up_list.append(cylinder_between(f"OleoGland_{sfx}", (sx_leg, sy_leg, -1.05), (sx_leg, sy_leg, -1.14), 0.042, col_ext, mats["dark"], vertices=14))
        up_list.append(tube_from_points(
            f"BrakeLine_{sfx}",
            [(sx_leg - sign * 0.02, sy_leg - 0.03, -0.46), (sx_leg - sign * 0.03, sy_leg + 0.01, -0.96), (sx_leg - sign * 0.02, wh_piv.y - 0.02, wh_piv.z + 0.08)],
            0.0055, col_ext, mats["dark"], resolution=1,
        ))
        strut_objs[sfx] = join_objects(up_list, f"GearStrutMesh{sfx}", col_ext)

        lo_list = [
            build_mesh_obj(f"GearLo_{sfx}_{i}", extracted[nm]["verts"], extracted[nm]["faces"], col_ext, mats["metal_strut"], split_angle_deg=44.0)
            for i, nm in enumerate(lo_names) if nm in extracted
        ]
        lo_list.append(cylinder_between(f"OleoChrome_{sfx}", (sx_leg, sy_leg, -1.12), (sx_leg, wh_piv.y, wh_piv.z), 0.030, col_ext, mats["chrome"], vertices=14))
        lo_list.append(cylinder_between(f"GearAxle_{sfx}", (sx_leg, wh_piv.y, wh_piv.z), (wh_piv.x, wh_piv.y, wh_piv.z), 0.028, col_ext, mats["metal_strut"], vertices=12))
        oleo_objs[sfx] = join_objects(lo_list, f"GearOleoMesh{sfx}", col_ext)

    tw_piv = Vector((0.0, TAIL_WHEEL_Y, TAIL_WHEEL_GROUND_Z + TAIL_WHEEL_RADIUS))
    tw_tyre, tw_hub_m = build_yak_wheel("Tail", 1.0, tw_piv, TAIL_WHEEL_RADIUS, TAIL_WHEEL_HALF_W, mats, col_ext)
    tailwheel_obj = join_objects([tw_tyre, tw_hub_m], "GearTailMesh", col_ext)
    tf_parts = []
    for nm, mkey in (
        ("Cylinder29-FACES.001", "metal_strut"),
        ("Box03-FACES.001", "metal_strut"),
        ("Box04-FACES.001", "metal_strut"),
        ("Box05-FACES.001", "chrome"),
        ("Object_47", "metal_strut"),
    ):
        if nm in extracted:
            tf_parts.append(build_mesh_obj(f"TailFork_{nm}", extracted[nm]["verts"], extracted[nm]["faces"], col_ext, mats[mkey], split_angle_deg=44.0))
    tf_parts.append(cylinder_between("TailAxle", (-0.08, tw_piv.y, tw_piv.z), (0.08, tw_piv.y, tw_piv.z), 0.016, col_ext, mats["metal_strut"], vertices=10))
    tailfork_obj = join_objects(tf_parts, "GearTailForkMesh", col_ext)

    # Apply glass & unwrap all non-atlas meshes so validate_aircraft.py sees 100% UV coverage
    for gl in (canopy_ws_glass, hood_glass, rear_glass):
        apply_material(gl, mats["glass"])
    uv_unwrap_all([
        canopy_ws_glass, hood_glass, rear_glass, prop_blades, ext_hw,
        tyre_l_obj, hub_l_obj, strut_objs["L"], oleo_objs["L"],
        tyre_r_obj, hub_r_obj, strut_objs["R"], oleo_objs["R"],
        tailwheel_obj, tailfork_obj,
    ])

    # 11. Assemble Contract Hierarchies (exact origins & zero-pivot hinges!)
    # Propeller
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)
    # Crisp VVS silver-white safety tip stripes on outer 8 cm of VISh-61P blades
    prop_blades.data.materials.append(mats["tip_white"])
    for poly in prop_blades.data.polygons:
        if math.hypot(poly.center.x, poly.center.z) > PROP_RADIUS_M - 0.085:
            poly.material_index = 1

    # Rudder & RadiatorFlap (AileronL/R, FlapL/R, ElevatorL/R already pivoted on straight axes by hinged_surface!)
    repivot_world(rudder, rud_piv)
    repivot_world(rad_flap, rf_piv)

    # Canopy hierarchy: WindscreenFrame, CanopyHood, RearCanopyGlass, RearCanopyFrame under Canopy
    # so hero cockpit view hides every exterior canopy glass & frame node cleanly!
    repivot_and_parent(ws_frame, Vector((0.0, 0.0, 0.0)), canopy_ws_glass)
    repivot_and_parent(rear_glass, Vector((0.0, 0.0, 0.0)), canopy_ws_glass)
    repivot_and_parent(rear_frame, Vector((0.0, 0.0, 0.0)), canopy_ws_glass)
    hood_piv = obj_center(hood_glass)
    canopy_hood = empty_node("CanopyHood", hood_piv, col_ext, parent=canopy_ws_glass)
    repivot_and_parent(hood_frame, hood_piv, canopy_hood)
    repivot_and_parent(hood_glass, hood_piv, canopy_hood)

    # Exterior legacy pilot & cockpit interior
    build_exterior_cockpit_legacy(mats, col_ext)

    # Landing gear hierarchy
    for side, tyre, hub, strut, oleo_m, door, wh_piv in (
        ("L", tyre_l_obj, hub_l_obj, strut_objs["L"], oleo_objs["L"], door_l_obj, wh_piv_l),
        ("R", tyre_r_obj, hub_r_obj, strut_objs["R"], oleo_objs["R"], door_r_obj, wh_piv_r),
    ):
        top_piv = Vector((wh_piv.x, wh_piv.y - 0.08, -0.450))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        main_g = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        oleo = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=main_g)
        piston = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=oleo)
        wheel = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=piston)
        tyre_hub = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wheel)
        repivot_and_parent(strut, top_piv, main_g)
        repivot_and_parent(door, top_piv, main_g)
        repivot_and_parent(oleo_m, wh_piv, piston)
        repivot_and_parent(tyre, wh_piv, tyre_hub)
        repivot_and_parent(hub, wh_piv, tyre_hub)

    tf_mn, tf_mx = obj_bbox(tailfork_obj)
    tw_top = Vector((0.0, tw_piv.y, tf_mx.z))
    tw_asm = empty_node("GearAssemblyTail", tw_top, col_ext)
    tw_main = empty_node("GearTail", tw_top, col_ext, parent=tw_asm)
    tw_wheel = empty_node("GearWheelTail", tw_piv, col_ext, parent=tw_main)
    tw_hub = empty_node("GearTyreHubTail", tw_piv, col_ext, parent=tw_wheel)
    repivot_and_parent(tailfork_obj, tw_top, tw_main)
    repivot_and_parent(tailwheel_obj, tw_piv, tw_hub)

    # Cockpit contract stubs & DamageSmokeAnchor
    cock_root = empty_node("CockpitInterior", (0.0, 0.0, 0.0), col_cock)
    empty_node("CockpitStatic", (0.0, 0.0, 0.0), col_cock, parent=cock_root)
    empty_node("DamageSmokeAnchor", (0.0, 1.80, 0.16), col_ext)
    fb_floor = add_fallback_floor(col_cock, mats, center=(0.0, -0.45, 0.00), size=(0.46, 0.90, 0.03))
    parent_keep(fb_floor, cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.12, 0.37))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            parent_keep(o, cock_root)

    # Triangulate any remaining n-gons so glTF MikkTSpace tangents export with zero warnings
    for o in bpy.data.objects:
        if o.type == "MESH":
            triangulate_ngons(o)

    os.makedirs(os.path.dirname(OUT_BLEND), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND)
    export_aircraft_glb(OUT_GLB)

    # Print authoritative measured numbers for FleetExteriorKinematicsModel & aircraft.json!
    mn_all = Vector((1e9, 1e9, 1e9))
    mx_all = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for o in bpy.data.objects:
        if o.type == "MESH" and len(o.data.vertices) > 0:
            o.data.calc_loop_triangles()
            tris += len(o.data.loop_triangles)
            mn, mx = obj_bbox(o)
            for i in range(3):
                mn_all[i] = min(mn_all[i], mn[i])
                mx_all[i] = max(mx_all[i], mx[i])
    rud_axis_godot = (round(rud_axis_bl.x, 4), round(rud_axis_bl.z, 4), round(-rud_axis_bl.y, 4))
    print(
        f"[yak1] tris={tris} min={tuple(round(x, 4) for x in mn_all)} "
        f"max={tuple(round(x, 4) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 4) for i in range(3))}"
    )
    print(
        f"[yak1] HINGES Godot: AileronL={godot_axis(ail_l_res.axis)} | "
        f"FlapL={godot_axis(flp_l_res.axis)} | "
        f"ElevatorL={godot_axis(elev_l_res.axis)} | "
        f"Rudder={rud_axis_godot}"
    )
    print(
        f"[yak1] GEAR contacts (sim +X fwd, +Y right, +Z down): "
        f"MainL=[{wh_piv_l.y:.4f}, {wh_piv_l.x:.4f}, {-MAIN_WHEEL_GROUND_Z:.4f}] "
        f"MainR=[{wh_piv_r.y:.4f}, {wh_piv_r.x:.4f}, {-MAIN_WHEEL_GROUND_Z:.4f}] "
        f"Tail=[{tw_piv.y:.4f}, 0.0000, {-TAIL_WHEEL_GROUND_Z:.4f}]"
    )
    fin_mn, fin_mx = obj_bbox(fin_obj)
    print(f"[yak1] FIN bbox: min={tuple(round(v, 3) for v in fin_mn)} max={tuple(round(v, 3) for v in fin_mx)}")
    print(
        f"[yak1] MUZZLES (sim +X fwd, +Y right, +Z down): "
        f"ShVAK=[{SHVAK_MUZZLE_BL.y:.4f}, {SHVAK_MUZZLE_BL.x:.4f}, {-SHVAK_MUZZLE_BL.z:.4f}] "
        f"ShKAS_L=[{SHKAS_MUZZLE_STBD_BL.y:.4f}, {-SHKAS_MUZZLE_STBD_BL.x:.4f}, {-SHKAS_MUZZLE_STBD_BL.z:.4f}] "
        f"ShKAS_R=[{SHKAS_MUZZLE_STBD_BL.y:.4f}, {SHKAS_MUZZLE_STBD_BL.x:.4f}, {-SHKAS_MUZZLE_STBD_BL.z:.4f}]"
    )


if __name__ == "__main__":
    main()
