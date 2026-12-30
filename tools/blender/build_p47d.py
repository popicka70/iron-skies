"""Build the photoreal Republic P-47D-25-RE Thunderbolt exterior from the CC BY 4.0 manilov.ap base mesh.

Reproducible pipeline (3D-model driven — adapted from CC BY 4.0 manilov.ap P-47B):
  1. Imports `art/reference-models/p47b-manilov/source/p47.glb` (`manilov.ap`, Sketchfab
     `30002b04d490465b90c7ecbfe01e0f52`, CC BY 4.0), strips ALL 37 third-party materials,
     21 textures, Poser pilot placeholder (`Group01`), and razorback canopy glazing/tub,
     and aligns rigidly into the Iron Skies `p47d-25` datum (+Y nose, +X starboard, +Z up,
     origin at CoG):
       - Exact span `12.42 m` (`X in [-6.21, +6.21]`)
       - Exact length `11.00 m` (`Y in [-6.55, +4.45]`, spinner tip `Y = +4.45`,
         propeller blade plane `Y = +4.09`, thrust line `Z = -0.72`)
       - Exact `aircraft.json` runway ground contact Z (`-2.805 m` main, `-1.600 m` tail).
  2. Transforms the razorback fuselage (`Line_J_J02`) into an authentic P-47D-25-RE
     **cut-down rear fuselage deck** (smooth convex rounded turtledeck tapering cleanly
     into the vertical fin root with NO dorsal fin fillet), sculpts the cockpit opening
     and tapered sill collar around `p47d-25_cockpit.glb`, applies sharp-crease-preserving
     Catmull-Clark subdivision, and slices `FuselageFront` / `FuselageCenter` /
     `FuselageRear` with `DATA_TRANSFER` boundary normals.
  3. Builds the authentic P-47D-25-RE **flat armoured windscreen (`Canopy`) + sleek
     teardrop blown bubble canopy (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)**
     plus `CanopyFrameLegacy` (exterior-only Dull Dark Green tub, K-14/N-3B gunsight,
     sloped seat armour + headrest, seated 1944 USAAF 9th AF fighter pilot) and fallback
     `CockpitInterior` (`CockpitStatic` + 7 `Needle*` contract nodes).
  4. Retains and refines `manilov.ap`'s accurate R-2800 18-cylinder radial engine
     (`Group58`), horse-collar cowling + chin oil-cooler/intercooler duct (`Circle01`),
     4-blade 3.71 m Curtiss Electric paddle propeller (`Group86`), elliptical wings
     (`LineXX11/21`) with watertight sliced `FlapL/R` & `AileronL/R`, carved USAAF
     Interior Green main wheel wells with ribs/retract jacks/hydraulic lines, 8x .50-cal
     M2 Browning wing gun blast tubes (`Tube05/07`), intercooler louvers (`Object15/24`),
     wastegate outlets (`Tube01/06`), ventral GE turbosupercharger shroud (`Cylinder02`),
     horizontal tailplanes & `ElevatorL/R`, fin & horn-balanced `Rudder`, and articulated
     main/tail undercarriage (`GearMainL/R`, `GearOleoL/R`, `GearWheelL/R`, `GearDoorsL/R`,
     `GearTail`, `GearWheelTail`) aligned to `FleetExteriorKinematicsModel.cs`.
  5. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO and 4K
     world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesizes 100%
     original 4K PBR maps (`p47_paint_albedo.png`, `p47_camo_normal.png`,
     `p47_camo_orm.png`, `p47_camo_ao.png`) via `build_p47d_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p47d.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p47d.py
"""

from __future__ import annotations

import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from aircraft_common import (  # noqa: E402
    attach_occlusion,
    box,
    collection_objects,
    cylinder,
    cylinder_between,
    export_glb,
    gauge_needle,
    image_material,
    join_meshes,
    loft,
    material,
    mesh_object,
    new_collection,
    reset_scene,
    tube_from_points,
)
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import atlas_unwrap, bake_atlas_ao, textured_objects  # noqa: E402
from hinged_surface import chord_fraction_hinge, rebuild_trailing_surface, trim_tab_pose  # noqa: E402


# ---------------------------------------------------------------------------
# Authoritative P-47D-25-RE datum & frame constants
# (Blender frame: +Y nose, +X starboard, +Z up, metres, origin at CoG)
# ---------------------------------------------------------------------------

ID = "p47d-25"
SPAN = 12.42
SPAN_HALF = SPAN / 2.0
LENGTH = 11.00

SPINNER_TIP_Y = 4.45
PROP_Y = 4.090       # Matches FleetExhaustAndPropModel.cs hubs[0] = (0, -0.720, -4.090)
PROP_RADIUS = 1.855  # 3.71 m Curtiss Electric C542S paddle propeller
THRUST_Z = -0.720

# Rigid + minimal uniform scale alignment from manilov.ap W2IS -> Iron Skies P-47D-25 datum:
#   Raw W2IS span = 12.40492 m -> 12.420 m (SCALE_X = 1.0012156)
#   Raw W2IS blade-plane (+3.25185) to rudder TE (-7.34544) = 10.59729 m
#     -> target (+4.090 to -6.550 = 10.640 m) => SCALE_Y = 1.0040303
#   SCALE_Z = SCALE_X keeps radial engine, horse-collar cowling, and tyres circular.
SCALE_X = SPAN / 12.40492
SCALE_Y = 10.640 / 10.59729
SCALE_Z = SCALE_X
SHIFT_Y = PROP_Y - 3.25185 * SCALE_Y
SHIFT_Z = THRUST_Z - 2.02485 * SCALE_Z

# Exact aircraft.json runway contact Z values
MAIN_GROUND_Z = -2.805
MAIN_WHEEL_RADIUS = 0.430
MAIN_WHEEL_Z = MAIN_GROUND_Z + MAIN_WHEEL_RADIUS  # -2.375 m -> bottom = -2.8050 m EXACT
TAIL_GROUND_Z = -1.600
TAIL_WHEEL_RADIUS = 0.160
TAIL_WHEEL_Z = TAIL_GROUND_Z + TAIL_WHEEL_RADIUS  # -1.440 m -> bottom = -1.6000 m EXACT

# Fuselage cutaway slice planes enclosing p47d-25_cockpit.glb (Y in [-1.52, +0.843])
FUSELAGE_CUT_FRONT_Y = 0.960
FUSELAGE_CUT_REAR_Y = -1.620

# FleetExteriorKinematicsModel.cs ProfileP47d non-zero local pivots (converted Godot -> Blender):
#   Godot (x, y, z) -> Blender (x, -z, y)
AILERON_L_LOCAL_PIVOT = Vector((0.0, -0.029, +0.049))
AILERON_R_LOCAL_PIVOT = Vector((0.0, -0.029, +0.049))
ELEVATOR_L_LOCAL_PIVOT = Vector((0.0, +0.001, +0.040))
ELEVATOR_R_LOCAL_PIVOT = Vector((0.0, +0.001, +0.040))
WHEEL_L_LOCAL_CENTER = Vector((-2.750, +0.552, -2.375))
WHEEL_R_LOCAL_CENTER = Vector((+2.750, +0.552, -2.375))
WHEEL_TAIL_LOCAL_CENTER = Vector((0.0, -5.330, -1.440))

# ---------------------------------------------------------------------------
# P-47D-25-RE Cut-Down Rear Deck & Sleek Teardrop Bubble Canopy Profile
# ---------------------------------------------------------------------------

WINDSCREEN_FOOT_Y = 0.843
WINDSCREEN_BOW_Y = 0.358
CANOPY_REAR_Y = -1.520
SILL_Z = 0.076

# Authentic P-47D-25-RE flat armoured windscreen plane & horseshoe bow parameters
# Shared 1:1 with build_p47d_cockpit.py: 55.0 deg rake (ArmoredWindscreenOptics.cs & AN 01-65BC-2),
# inward-tapering mullions (0.175 m flush foot -> 0.104 m top), parabolic horseshoe bow (exp=1.85).
WINDSCREEN_RAKE_DEG = 55.0
WINDSCREEN_BOW_EXP = 1.85
WINDSCREEN_HALF_W_FOOT = 0.175
WINDSCREEN_HALF_W_TOP = 0.104
WINDSCREEN_BOW_TOP_Z = 0.435
WINDSCREEN_BOW_SILL_Z = 0.076
WINDSCREEN_BOW_HALF_W = 0.365

# Cut-down P-47D-25-RE rear fuselage elliptical upper arch (Y descending aft from cockpit
# tail to fin root): (y, z_spine, z_mid, half_width).
# Replaces the razorback turtledeck with a smooth, single-ellipse upper section spanning the
# full fuselage beam width from (x=+-half_width, z=z_mid) up to (x=0, z=z_spine), matching
# AN 01-65BC-2 side_profile.toml spine heights & beam widths with zero shoulder step or bump.
_CUTDOWN_SPINE = [
    (-1.05,  0.082, -0.630, 0.686),
    (-1.25,  0.074, -0.625, 0.678),
    (-1.50,  0.068, -0.612, 0.663),
    (-1.80,  0.038, -0.605, 0.644),
    (-2.05,  0.018, -0.600, 0.628),
    (-2.60, -0.028, -0.582, 0.585),
    (-3.20, -0.076, -0.555, 0.525),
    (-3.55, -0.104, -0.540, 0.484),
    (-3.80, -0.124, -0.528, 0.450),
    (-4.40, -0.174, -0.500, 0.366),
    (-4.80, -0.193, -0.490, 0.307),
    (-5.15, -0.212, -0.480, 0.252),
]

# Sleek elongated P-47D-25-RE teardrop bubble canopy profile (Y descending aft, AN 01-65BC-2 & USAF 44-90021)
# Pilot eye is at (0.0, -0.140, +0.305) -> 19.7 cm clear headroom above eye, sleek taper aft to y=-1.520.
_CANOPY_PROFILE_PTS = [
    # (y,      half_w, top_z,  sill_z)
    (0.843,  0.215, 0.105, 0.090),  # flush windscreen foot on forward deck (55.0 deg rake plane)
    (0.600,  0.308, 0.266, 0.082),  # mid armoured windscreen
    (0.358,  0.365, 0.435, 0.076),  # horseshoe windscreen bow arch
    (0.180,  0.380, 0.480, 0.072),  # forward bubble rise
    (-0.080, 0.386, 0.502, 0.068),  # bubble crown peak (above pilot eye datum)
    (-0.350, 0.376, 0.491, 0.066),  # aft of pilot head
    (-0.650, 0.352, 0.442, 0.064),  # mid-rear teardrop sweep
    (-0.950, 0.312, 0.355, 0.064),  # lower-rear teardrop sweep
    (-1.250, 0.246, 0.232, 0.064),  # rear taper into deck
    (-1.520, 0.130, 0.084, 0.064),  # aft teardrop tail meeting cut-down spine
]


def _interp_y_desc(table: list[tuple], y: float) -> tuple[float, ...]:
    """Linearly interpolate a table sorted by descending Y."""
    if y >= table[0][0]:
        return table[0][1:]
    if y <= table[-1][0]:
        return table[-1][1:]
    for row0, row1 in zip(table, table[1:]):
        y0, y1 = row0[0], row1[0]
        if y1 <= y <= y0:
            t = (y0 - y) / max(1e-6, y0 - y1)
            return tuple(a + (b - a) * t for a, b in zip(row0[1:], row1[1:]))
    return table[-1][1:]


def cutdown_deck_params(y: float) -> tuple[float, float, float]:
    """Return (z_spine, z_mid, half_width) for the elliptical P-47D-25 rear fuselage upper arch."""
    return _interp_y_desc(_CUTDOWN_SPINE, y)  # type: ignore[return-value]


def cutdown_ellipse_z(x: float, y: float) -> float:
    """Exact height Z on the smooth elliptical upper arch of the cut-down P-47D-25 rear fuselage."""
    z_sp, z_mid, rx = cutdown_deck_params(y)
    u = min(1.0, abs(x) / max(0.05, rx))
    return z_mid + (z_sp - z_mid) * math.sqrt(max(0.0, 1.0 - u * u))


def _smoothstep(e0: float, e1: float, val: float) -> float:
    span = e1 - e0
    if abs(span) < 1e-6:
        return 1.0 if val >= e1 else 0.0
    t = min(1.0, max(0.0, (val - e0) / span))
    return t * t * (3.0 - 2.0 * t)


def _project_rear_fuselage_to_ellipse(bm: bmesh.types.BMesh) -> None:
    """Radially project upper rear-fuselage vertices (z > z_mid) onto the exact smooth
    elliptical cross-section spanning full half-width `rx(y)` up to `z_spine(y)`.
    Pulls in protruding razorback flanks and pushes out the concave razorback waist
    so cross-sections behind the bubble canopy are continuously elliptical with zero bump.
    """
    for v in bm.verts:
        p = v.co
        if -5.15 < p.y < -0.75:
            z_sp, z_mid, rx = cutdown_deck_params(p.y)
            dz = p.z - z_mid
            if dz > 0.0:
                rz = max(0.08, z_sp - z_mid)
                ax = abs(p.x)
                r_cur = math.hypot(ax, dz)
                if r_cur > 1e-5:
                    ct = ax / r_cur
                    st = dz / r_cur
                    w_aft = _smoothstep(-5.15, -4.65, p.y)
                    w_fwd = _smoothstep(-0.75, -1.48, p.y)
                    w_ang = _smoothstep(0.0, 0.34, st)  # C2 blend across widest beam (0..20 deg)
                    w = w_aft * w_fwd * w_ang
                    if w > 0.0:
                        r_ell = 1.0 / math.hypot(ct / rx, st / rz)
                        r_new = r_cur * (1.0 - w) + r_ell * w
                        sx = 1.0 if p.x >= 0.0 else -1.0
                        p.x = sx * r_new * ct
                        p.z = z_mid + r_new * st


def canopy_station(y: float) -> tuple[float, float, float]:
    """Return (half_width, top_z, sill_z) of the P-47D-25-RE teardrop bubble canopy."""
    return _interp_y_desc(_CANOPY_PROFILE_PTS, y)  # type: ignore[return-value]


def canopy_exponent(y: float) -> float:
    """Super-ellipse exponent: graceful parabolic horseshoe (1.80) at windscreen bow,
    blending smoothly to 2.15 at bubble crown (y <= 0.16) to preserve aft armour clearance."""
    if y >= WINDSCREEN_BOW_Y:
        return WINDSCREEN_BOW_EXP
    if y <= 0.160:
        return 2.15
    t = (WINDSCREEN_BOW_Y - y) / (WINDSCREEN_BOW_Y - 0.160)
    w = t * t * (3.0 - 2.0 * t)
    return WINDSCREEN_BOW_EXP + (2.15 - WINDSCREEN_BOW_EXP) * w


def windscreen_bow_z(x: float) -> float:
    """Exact height Z on the horseshoe windscreen bow arch at lateral coordinate x."""
    u = min(1.0, abs(x) / WINDSCREEN_BOW_HALF_W)
    return WINDSCREEN_BOW_SILL_Z + (WINDSCREEN_BOW_TOP_Z - WINDSCREEN_BOW_SILL_Z) * (
        max(0.0, 1.0 - (u ** WINDSCREEN_BOW_EXP)) ** (1.0 / WINDSCREEN_BOW_EXP)
    )


def windscreen_plane_y(z: float) -> float:
    """Exact Y on the 100% flat 41.9-deg armoured windscreen plane for height z."""
    return WINDSCREEN_BOW_Y + (WINDSCREEN_BOW_TOP_Z - z) * math.tan(math.radians(WINDSCREEN_RAKE_DEG))


def windscreen_plane_z(y: float) -> float:
    """Exact Z on the 100% flat 41.9-deg armoured windscreen plane for coordinate y."""
    return WINDSCREEN_BOW_TOP_Z - (y - WINDSCREEN_BOW_Y) / math.tan(math.radians(WINDSCREEN_RAKE_DEG))


def canopy_ring(y: float, count: int = 49, exponent: float | None = None) -> list[tuple[float, float, float]]:
    """Super-elliptical P-47D bubble canopy cross-section ring from +X to -X."""
    width, top, base = canopy_station(y)
    exp_val = canopy_exponent(y) if exponent is None else exponent
    power = 2.0 / exp_val
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


# ---------------------------------------------------------------------------
# Reference GLB extractor (strips all third-party materials/textures/pilot)
# ---------------------------------------------------------------------------


def _to_p47d(v: Vector) -> Vector:
    return Vector((v.x * SCALE_X, v.y * SCALE_Y + SHIFT_Y, v.z * SCALE_Z + SHIFT_Z))


def extract_manilov_shapes(glb_path: str) -> dict[str, list[dict]]:
    """Import p47.glb, extract transformed raw mesh arrays by part name, and discard all third-party assets."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    res = bpy.ops.import_scene.gltf(filepath=glb_path)
    if "FINISHED" not in res:
        raise RuntimeError(f"Failed to import {glb_path}: {res}")

    gles = bpy.data.objects.get("P47.WRL.cleaner.materialmerger.gles")
    if gles is None:
        raise RuntimeError("Expected node 'P47.WRL.cleaner.materialmerger.gles' in p47.glb")
    w2is = Matrix.Rotation(math.pi, 4, "Z") @ gles.matrix_world.inverted()

    shapes: dict[str, list[dict]] = {}

    def collect_meshes(node: bpy.types.Object, key: str) -> None:
        if node.type == "MESH" and node.data and len(node.data.polygons) > 0:
            mw = w2is @ node.matrix_world
            verts = [_to_p47d(mw @ v.co) for v in node.data.vertices]
            faces = [tuple(p.vertices) for p in node.data.polygons]
            shapes.setdefault(key, []).append({
                "mesh_name": node.name,
                "verts": verts,
                "faces": faces,
            })
        for ch in node.children:
            collect_meshes(ch, key)

    # Top-level parts under gles (skip Group01 Poser pilot & kabina01 razorback tub!)
    skip_top = {"Group01", "kabina01"}
    for child in gles.children:
        if child.name in skip_top:
            continue
        if child.name == "Group89":
            # Recurse into engine (Group58 -> Cylinder10, Group16, Group17) and propeller (Group86 -> Cylinder17..23)
            for sub in child.children_recursive:
                if sub.name in ("Cylinder10", "Group16", "Group17",
                                "Cylinder17", "Cylinder18", "Cylinder19", "Cylinder20",
                                "Cylinder21", "Cylinder22", "Cylinder23"):
                    collect_meshes(sub, sub.name)
        else:
            collect_meshes(child, child.name)

    return shapes


def merge_shape_list(shape_list: list[dict]) -> tuple[list[Vector], list[tuple[int, ...]]]:
    verts: list[Vector] = []
    faces: list[tuple[int, ...]] = []
    for sh in shape_list:
        off = len(verts)
        verts.extend(sh["verts"])
        faces.extend(tuple(idx + off for idx in f) for f in sh["faces"])
    return verts, faces


# ---------------------------------------------------------------------------
# Mesh & hierarchy utilities
# ---------------------------------------------------------------------------


def empty(name: str, location, collection: bpy.types.Collection) -> bpy.types.Object:
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.18
    obj.location = location
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()


def repivot_and_parent(obj: bpy.types.Object, pivot: Vector, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(Matrix.Translation(-pivot) @ obj.matrix_world)
    obj.matrix_world = Matrix.Translation(pivot)
    parent_keep(obj, parent)


def set_origin_world(obj: bpy.types.Object, origin_world: Vector) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(Matrix.Translation(-origin_world) @ obj.matrix_world)
    obj.matrix_world = Matrix.Translation(origin_world)


def clean_tube(name: str, points, radius: float, collection: bpy.types.Collection, mat, resolution: int = 1):
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def set_part_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Tag every loop corner with `part_tag` (R = tag_id/10, G = 1) for 4K skin synthesis."""
    attr = obj.data.color_attributes.get("part_tag")
    if attr is None:
        attr = obj.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
    val = tag_id / 10.0
    n = len(attr.data)
    attr.data.foreach_set("color", [val, 1.0, 0.0, 1.0] * n)


def make_bvh(objs: list[bpy.types.Object]) -> BVHTree:
    verts: list[Vector] = []
    tris: list[tuple[int, int, int]] = []
    for obj in objs:
        obj.data.calc_loop_triangles()
        off = len(verts)
        mw = obj.matrix_world
        verts.extend(mw @ v.co for v in obj.data.vertices)
        tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off) for t in obj.data.loop_triangles)
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -1.15, z_hi_fb: float = -0.75) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -3.0)), Vector((0.0, 0.0, 1.0)), 6.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 6.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    subsurf_levels: int = 0,
    crease_angle_deg: float = 36.0,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 38.0,
    recalc_normals: bool = True,
    smooth: bool = True,
    weld_dist: float = 0.0004,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([Vector(v) for v in verts], [], faces)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if subsurf_levels > 0:
        crease_layer = bm.edges.layers.float.new("crease_edge")
        thresh = math.radians(crease_angle_deg)
        for e in bm.edges:
            if not e.is_manifold or e.calc_face_angle(0.0) > thresh:
                e[crease_layer] = 0.90
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if mat is not None:
        obj.data.materials.append(mat)
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True

    if subsurf_levels > 0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        sub = obj.modifiers.new("Subsurf", "SUBSURF")
        sub.levels = subsurf_levels
        sub.render_levels = subsurf_levels
        sub.use_creases = True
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


def assign_fast_uvs(objects) -> None:
    """Instant box-projected UVs for untextured solid-colour hardware meshes."""
    for obj in objects:
        if obj.type != "MESH" or not obj.data.polygons:
            continue
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
        uv_layer = obj.data.uv_layers.active.data
        verts = obj.data.vertices
        loops = obj.data.loops
        for poly in obj.data.polygons:
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = verts[loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_layer[li].uv = (v.x * 0.1 + 0.5, v.y * 0.1 + 0.5)
                elif ax >= ay:
                    uv_layer[li].uv = (v.y * 0.1 + 0.5, v.z * 0.1 + 0.5)
                else:
                    uv_layer[li].uv = (v.x * 0.1 + 0.5, v.z * 0.1 + 0.5)


# ---------------------------------------------------------------------------
# Materials (100% original Iron Skies procedural PBR — zero third-party textures)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: Path, fast: bool) -> dict[str, bpy.types.Material]:
    paint_path = str(texture_dir / "p47_paint_albedo.png")
    normal_path = str(texture_dir / "p47_camo_normal.png")
    orm_path = str(texture_dir / "p47_camo_orm.png")

    if not fast:
        for path, rgba in (
            (paint_path, [0.32, 0.31, 0.20, 1.0]),
            (normal_path, [0.5, 0.5, 1.0, 1.0]),
            (orm_path, [1.0, 0.66, 0.04, 1.0]),
        ):
            if not os.path.exists(path):
                img = bpy.data.images.new(os.path.basename(path), 8, 8)
                img.pixels = rgba * 64
                img.filepath_raw = path
                img.file_format = "PNG"
                img.save()

    skin_mat = (
        material("airframe", (0.32, 0.31, 0.20), roughness=0.65, metallic=0.04)
        if fast
        else image_material(
            "airframe",
            paint_path,
            normal_path,
            roughness=1.0,
            metallic=1.0,
            uv_scale=1.0,
            orm_path=orm_path,
        )
    )
    if not fast:
        for node in skin_mat.node_tree.nodes:
            if node.type == "NORMAL_MAP":
                node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": skin_mat,
        "glass": material("glass", (0.42, 0.54, 0.58), roughness=0.05, metallic=0.08, alpha=0.18, double_sided=True),
        "glass_clear": material("optical_glass", (0.38, 0.52, 0.56), roughness=0.05, metallic=0.08, alpha=0.22, double_sided=True),
        "frame_ext": material("frame_ext", (0.072, 0.074, 0.052), roughness=0.56, metallic=0.24),
        "dark_ext": material("dark_ext", (0.022, 0.023, 0.024), roughness=0.78, metallic=0.14),
        "spinner": material("spinner", (0.078, 0.078, 0.056), roughness=0.46, metallic=0.22),
        "prop_blade": material("prop_blade", (0.022, 0.023, 0.024), roughness=0.40, metallic=0.18),
        "yellow_tip": material("yellow_tip", (0.84, 0.64, 0.10), roughness=0.42, metallic=0.04),
        "cowl_flap": material("cowl_flap", (0.088, 0.084, 0.052), roughness=0.64, metallic=0.08),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.44, metallic=0.66),
        "metal_hub": material("metal_hub", (0.58, 0.60, 0.62), roughness=0.25, metallic=0.86),
        "chrome": material("chrome", (0.84, 0.86, 0.88), roughness=0.10, metallic=0.96),
        "engine_grey": material("engine_grey", (0.24, 0.26, 0.28), roughness=0.52, metallic=0.34),
        "engine_iron": material("engine_iron", (0.066, 0.068, 0.070), roughness=0.55, metallic=0.72),
        "hot_steel": material("hot_steel", (0.14, 0.10, 0.082), roughness=0.48, metallic=0.78),
        "exhaust": material("exhaust", (0.094, 0.065, 0.048), roughness=0.66, metallic=0.48),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.045, 0.048, 0.052), roughness=0.44, metallic=0.82),
        "tyre": material("tyre", (0.026, 0.026, 0.028), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.18, 0.23, 0.072), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.22, 0.27, 0.095), roughness=0.56, metallic=0.28, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "interior": material("interior", (0.082, 0.118, 0.056), roughness=0.74, metallic=0.08, double_sided=True),
        "cockpit_dark": material("cockpit_dark", (0.016, 0.017, 0.018), roughness=0.82, metallic=0.06, double_sided=True),
        "leather": material("leather", (0.105, 0.048, 0.025), roughness=0.62, metallic=0.02),
        "harness": material("harness", (0.24, 0.21, 0.12), roughness=0.92, metallic=0.0),
        "needle": material("needle", (0.84, 0.84, 0.78), roughness=0.45, metallic=0.10),
        "gauge_face": material("gauge_face", (0.045, 0.055, 0.045), roughness=0.55, metallic=0.05),
        "pilot_jacket": material("pilot_jacket", (0.115, 0.058, 0.032), roughness=0.70, metallic=0.0),
        "pilot_mae_west": material("pilot_mae_west", (0.66, 0.48, 0.10), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.46, 0.29, 0.20), roughness=0.62, metallic=0.0),
        "port_lens": material("port_lens", (0.48, 0.015, 0.012), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.014, 0.34, 0.10), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.86, 0.85, 0.78), roughness=0.12, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage: Transform Razorback into P-47D-25-RE Cut-Down Deck + Slice
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Sculpt manilov.ap's fuselage into the P-47D-25-RE cut-down rear deck,
    open & collar the cockpit cleanly around `p47d-25_cockpit.glb`, subdivide
    smoothly, and slice `FuselageFront` / `FuselageCenter` / `FuselageRear`.
    """
    # Select the main body mesh (`Line_J_J02-FACES.001`, 3058 tris), discarding `.003` razorback glass
    body_shapes = [sh for sh in shapes["Line_J_J02"] if len(sh["faces"]) > 500]
    verts, faces = merge_shape_list(body_shapes)
    raw_obj = build_mesh_obj(
        "FuselageRaw", verts, faces, exterior, mats["airframe"],
        subsurf_levels=0, split_angle_deg=180.0, weld_dist=0.0005,
    )

    bm = bmesh.new()
    bm.from_mesh(raw_obj.data)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # 1. Remove ALL razorback birdcage canopy frames & interior canopy wall faces in Y in [-1.52, +0.87]
    drop_razor = []
    for f in bm.faces:
        c = f.calc_center_median()
        # Razorback birdcage greenhouse above sill
        if -1.52 <= c.y <= 0.87 and abs(c.x) < 0.45 and c.z > 0.015:
            drop_razor.append(f)
        # Front windscreen arch frame rising above forward nose crown
        elif 0.20 <= c.y <= 0.90 and abs(c.x) < 0.44 and c.z > 0.085:
            drop_razor.append(f)
        # Any inner bulkhead/sill lips protruding inside the cockpit cutout
        elif -1.46 <= c.y <= 0.80 and abs(c.x) < 0.40 and c.z > -0.18:
            drop_razor.append(f)
    if drop_razor:
        bmesh.ops.delete(bm, geom=drop_razor, context="FACES")

    # Also remove any loose/isolated verts left behind
    loose_v = [v for v in bm.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")

    # 2. Sculpt the P-47D-25-RE cut-down rear fuselage (Y in [-5.15, -0.75]):
    #    Radially projects the razorback upper hull onto the true smooth full-width
    #    elliptical cross-section from widest beam (z_mid, +-rx) up to the cut-down
    #    dorsal spine (z_spine), blending seamlessly into the cockpit flanks forward
    #    and the round tailcone/fin root aft (NO shoulder notch or dorsal bump).
    _project_rear_fuselage_to_ellipse(bm)
    for v in bm.verts:
        p = v.co
        # Smooth forward crown right ahead of windscreen foot so it never blocks pilot view
        if 0.70 <= p.y <= 1.35 and p.z > 0.07:
            t_f = max(0.0, min(1.0, (1.35 - p.y) / 0.65))
            z_cap = 0.104 - 0.008 * t_f
            if p.z > z_cap:
                p.z = z_cap

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(raw_obj.data)
    bm.free()
    raw_obj.data.update()

    # 3. Sharp-crease-preserving Catmull-Clark subdivision (level 1)
    bm2 = bmesh.new()
    bm2.from_mesh(raw_obj.data)
    crease_layer = bm2.edges.layers.float.new("crease_edge")
    for e in bm2.edges:
        mid = 0.5 * (e.verts[0].co + e.verts[1].co)
        # Preserve crisp cowl front lip, open cockpit rim, and tailcone edge
        if not e.is_manifold or e.calc_face_angle(0.0) > math.radians(40.0) or mid.y > 3.70 or mid.y < -5.20:
            e[crease_layer] = 0.90
    bm2.to_mesh(raw_obj.data)
    bm2.free()

    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    sub = raw_obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    sub.use_creases = True
    bpy.ops.object.modifier_apply(modifier=sub.name)

    dec = raw_obj.modifiers.new("Decimate", "DECIMATE")
    dec.decimate_type = "COLLAPSE"
    dec.ratio = 0.62
    dec.use_collapse_triangulate = False
    bpy.ops.object.modifier_apply(modifier=dec.name)

    # 4. Cleanly bisect cockpit opening along tapered sill lines (Y in [-1.24, +0.90])
    def cut_half_width(yq: float) -> float:
        w, _, _ = canopy_station(yq)
        return max(0.145, w - 0.015)

    bm3 = bmesh.new()
    bm3.from_mesh(raw_obj.data)
    for y_p in (CANOPY_REAR_Y, WINDSCREEN_FOOT_Y):
        c_geom = [f for f in bm3.faces if abs(f.calc_center_median().y - y_p) < 0.45 and f.calc_center_median().z > -0.20]
        if c_geom:
            sv = list({v for f in c_geom for v in f.verts})
            se = list({e for f in c_geom for e in f.edges})
            bmesh.ops.bisect_plane(bm3, geom=sv + se + c_geom, plane_co=(0.0, y_p, 0.0), plane_no=(0.0, 1.0, 0.0))

    bm3.faces.ensure_lookup_table()
    open_faces = [
        f for f in bm3.faces
        if CANOPY_REAR_Y <= f.calc_center_median().y <= WINDSCREEN_FOOT_Y
        and abs(f.calc_center_median().x) < cut_half_width(f.calc_center_median().y)
        and f.calc_center_median().z > -0.15
    ]
    if open_faces:
        bmesh.ops.delete(bm3, geom=open_faces, context="FACES")
    # Re-project subdivided/decimated rear upper fuselage onto the exact smooth ellipse so
    # decimation leaves zero facets or shoulder ripples behind the bubble canopy.
    _project_rear_fuselage_to_ellipse(bm3)
    bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces)
    bm3.to_mesh(raw_obj.data)
    bm3.free()
    raw_obj.data.update()

    # 5. Build seamless flush upper-deck collar: CowlUpperBridge (Y in [0.85, 1.15]),
    #    SillSkirt_L/R (Y in [-1.14, 0.89]) and RearDeckBridge (Y in [-1.36, -1.12])
    bvh_fus = make_bvh([raw_obj])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        cw = cut_half_width(y_q)
        # In the cockpit cutout zone (Y in [-1.55, 0.88]), drop_razor cleared |x| < 0.40,
        # so always scan out onto the intact fuselage flank (|x| >= 0.415) so SillSkirt
        # never pulls inward and tears a hole near the tapered rear canopy tail.
        min_x = 0.415 if -1.55 <= y_q <= 0.88 else (cw + 0.04)
        for dx in (0.00, 0.04, 0.08, 0.13, 0.19, 0.26):
            xq = max(cw + 0.04 + dx, min_x + dx)
            hit, _, _, _ = bvh_fus.ray_cast(Vector((side_s * xq, y_q, 0.80)), Vector((0.0, 0.0, -1.0)), 1.6)
            if hit is not None and hit.z > -0.35:
                return hit.x, hit.z
        loc, _, _, _ = bvh_fus.find_nearest(Vector((side_s * max(cw + 0.08, min_x), y_q, 0.02)), 0.45)
        if loc is not None:
            return loc.x, loc.z
        return side_s * max(cw + 0.12, min_x), -0.02

    def top_z_at(x_q: float, y_q: float, fallback: float) -> float:
        hit, _, _, _ = bvh_fus.ray_cast(Vector((x_q, y_q, 0.80)), Vector((0.0, 0.0, -1.0)), 1.6)
        if hit is not None and hit.z > -0.35:
            return hit.z
        return fallback

    skirt_parts: list[bpy.types.Object] = []

    # Forward upper deck bridge seamlessly blending windscreen foot (Y=0.68) into forward fuselage (Y=1.16)
    cowl_rings = []
    for k in range(6):
        tc = k / 5.0
        yk = 0.68 + (1.16 - 0.68) * tc
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        z_top_nom = 0.094 + 0.008 * tc
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = zl if u < 0 else zr
            z_nom = z_edge + (z_top_nom - z_edge) * ((max(0.0, 1.0 - u * u)) ** 0.72)
            if k >= 3:
                z_raw = top_z_at(x_j, yk, z_nom)
                blend = 1.0 if k == 5 else (0.65 if k == 4 else 0.35)
                z_j = z_nom * (1.0 - blend) + z_raw * blend
            else:
                z_j = z_nom
            ring.append((x_j, yk, z_j))
        cowl_rings.append(ring)
    c_verts = [v for r in cowl_rings for v in r]
    c_faces = [
        (i * 13 + j, (i + 1) * 13 + j, (i + 1) * 13 + j + 1, i * 13 + j + 1)
        for i in range(len(cowl_rings) - 1) for j in range(12)
    ]
    skirt_parts.append(mesh_object("CowlUpperBridge", c_verts, c_faces, exterior, mats["airframe"], smooth=True))

    # Port & starboard cockpit sill shoulder fairings (smooth curved deck from fuselage flank up to canopy rail!)
    for side in (-1.0, 1.0):
        s_rings = []
        y_start = CANOPY_REAR_Y - 0.03
        y_end = WINDSCREEN_FOOT_Y + 0.02
        for k in range(25):
            yk = y_start + (y_end - y_start) * k / 24.0
            wk, _, zk_sill = canopy_station(min(max(yk, CANOPY_REAR_Y), WINDSCREEN_FOOT_Y))
            x_in = side * max(0.125, wk - 0.020)
            x_out, z_out = flank_xz(side, min(max(yk, CANOPY_REAR_Y - 0.02), WINDSCREEN_FOOT_Y - 0.02))
            # Ensure outer edge stays smoothly outboard of inner edge
            if abs(x_out) < abs(x_in) + 0.06:
                x_out = side * max(abs(x_in) + 0.14, 0.43)
                z_out = top_z_at(x_out, yk, zk_sill - 0.08)
            # 6-point smooth curved shoulder from canopy rail out to fuselage flank;
            # aft of mid-cockpit (y < -0.50), blend smoothly onto the exact rear fuselage
            # ellipse with C1 Hermite tangency so zero ridge or step appears behind cabin!
            w_ell = _smoothstep(-0.50, -1.35, yk)
            z_ell_in = cutdown_ellipse_z(x_in, yk)
            dz_rail = zk_sill - z_ell_in
            row = []
            for j in range(6):
                u = j / 5.0
                xj = x_in + (x_out - x_in) * u
                zj_fwd = zk_sill * (1.0 - u) + (z_out - 0.002) * u + 0.016 * math.sin(math.pi * u)
                h00 = (1.0 - u) * (1.0 - u) * (1.0 + 2.0 * u)
                zj_aft = cutdown_ellipse_z(xj, yk) + dz_rail * h00
                zj = zj_fwd * (1.0 - w_ell) + zj_aft * w_ell
                row.append((xj, yk, zj))
            s_rings.append(row)
        sv = [v for r in s_rings for v in r]
        sf = []
        for i in range(len(s_rings) - 1):
            for j in range(5):
                q = (i * 6 + j, (i + 1) * 6 + j, (i + 1) * 6 + j + 1, i * 6 + j + 1)
                sf.append(q if side < 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    # Seamless rear elliptical deck bridge sealing canopy tail (Y=-1.50) onto rear fuselage (Y=-1.86)
    rear_rings = []
    n_rear_u = 17
    for k in range(7):
        tr = k / 6.0
        yk = (CANOPY_REAR_Y + 0.02) - 0.36 * tr
        xl, _ = flank_xz(-1.0, yk)
        xr, _ = flank_xz(1.0, yk)
        ring = []
        for j in range(n_rear_u):
            x_j = xl + (xr - xl) * (j / (n_rear_u - 1))
            z_nom = cutdown_ellipse_z(x_j, yk)
            if k >= 4:
                z_raw = top_z_at(x_j, yk, z_nom)
                blend = 1.0 if k == 6 else (0.65 if k == 5 else 0.35)
                z_j = z_nom * (1.0 - blend) + z_raw * blend
            else:
                z_j = z_nom
            ring.append((x_j, yk, z_j))
        rear_rings.append(ring)
    r_verts = [v for r in rear_rings for v in r]
    r_faces = [
        (i * n_rear_u + j, i * n_rear_u + j + 1, (i + 1) * n_rear_u + j + 1, (i + 1) * n_rear_u + j)
        for i in range(len(rear_rings) - 1) for j in range(n_rear_u - 1)
    ]
    skirt_parts.append(mesh_object("RearDeckBridge", r_verts, r_faces, exterior, mats["airframe"], smooth=True))

    raw_obj = join_meshes("FuselageIntact", [raw_obj] + skirt_parts, exterior)
    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    es = raw_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(42.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_part_tag(raw_obj, 0)

    # Keep a temporary BVH reference of intact fuselage for mounting cowl flaps, masts & louvers
    fuse_ref = raw_obj.copy()
    fuse_ref.data = raw_obj.data.copy()
    fuse_ref.name = "FuselageRefTmp"
    exterior.objects.link(fuse_ref)

    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = raw_obj.copy()
        copy.data = raw_obj.data.copy()
        copy.name = name
        exterior.objects.link(copy)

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
        bm_c.to_mesh(copy.data)
        bm_c.free()
        copy.data.update()

        dt = copy.modifiers.new("FuseNormals", "DATA_TRANSFER")
        dt.object = raw_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "NEAREST_POLYNOR"
        bpy.context.view_layer.objects.active = copy
        bpy.ops.object.modifier_apply(modifier=dt.name)
        set_part_tag(copy, 0)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= FUSELAGE_CUT_FRONT_Y)
    f_center = _cut_piece("FuselageCenter", lambda y: FUSELAGE_CUT_REAR_Y <= y <= FUSELAGE_CUT_FRONT_Y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= FUSELAGE_CUT_REAR_Y)
    bpy.data.objects.remove(raw_obj, do_unlink=True)
    return f_front, f_center, f_rear, fuse_ref


# ---------------------------------------------------------------------------
# R-2800-59 Double Wasp Radial Engine, Horse-Collar Cowling, Cowl Flaps & Turbo
# ---------------------------------------------------------------------------


def build_engine_and_cowling(
    shapes: dict[str, list[dict]],
    fuse_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build manilov.ap's 18-cylinder R-2800 radial engine, horse-collar chin duct,
    clean flush cowl flaps, intercooler louvers, wastegate outlets & ventral turbo shroud.
    """
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    # 1. Pratt & Whitney R-2800-59 Double Wasp 18-cylinder radial (`Cylinder10`, `Group16`, `Group17`)
    #    Decimate slightly if needed to keep LOD0 comfortably ~45k tris while preserving crisp fins & pushrods.
    c10_v, c10_f = merge_shape_list(shapes["Cylinder10"])
    hw_parts.append(build_mesh_obj("R2800Crankcase", c10_v, c10_f, exterior, mats["engine_grey"], split_angle_deg=44.0))

    # Front & rear 9-cylinder banks: split cylinder barrels/fins (`engine_iron`) vs pushrods/heads (`metal_strut`)
    iron_parts = []
    alloy_parts = []
    for gname in ("Group16", "Group17"):
        for sh in shapes[gname]:
            mname = sh["mesh_name"]
            # In manilov.ap's P-47, Cylinder* are finned barrels, Box* are rocker heads, Line* are pushrod tubes
            if mname.startswith("Line") or mname.startswith("Box"):
                alloy_parts.append(sh)
            else:
                iron_parts.append(sh)

    if iron_parts:
        iv, ifc = merge_shape_list(iron_parts)
        hw_parts.append(build_mesh_obj(
            "R2800Cylinders", iv, ifc, exterior, mats["engine_iron"],
            decimate_ratio=0.52, split_angle_deg=48.0,
        ))
    if alloy_parts:
        av, afc = merge_shape_list(alloy_parts)
        hw_parts.append(build_mesh_obj(
            "R2800HeadsAndPushrods", av, afc, exterior, mats["metal_strut"],
            decimate_ratio=0.60, split_angle_deg=48.0,
        ))

    # Ignition harness ring in front of crankcase + dark baffle wall behind rear bank
    ign_pts = [
        (0.22 * math.cos(math.tau * i / 24.0), 3.74, THRUST_Z + 0.22 * math.sin(math.tau * i / 24.0))
        for i in range(25)
    ]
    hw_parts.append(clean_tube("R2800IgnitionRing", ign_pts, 0.012, exterior, mats["chrome"], resolution=1))
    hw_parts.append(cylinder(
        "CowlEngineBaffle", (0.0, 2.94, THRUST_Z - 0.08), 0.56, 0.04,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=28,
    ))

    # 2. Lower Chin Oil-Cooler & Intercooler Intake Duct (`Circle01`) + recessed internal radiator vanes
    if "Circle01" in shapes:
        cv, cf = merge_shape_list(shapes["Circle01"])
        chin_duct = build_mesh_obj(
            "ChinIntakeDuct", cv, cf, exterior, mats["airframe"],
            subsurf_levels=1, crease_angle_deg=36.0, decimate_ratio=0.65, split_angle_deg=42.0,
        )
        set_part_tag(chin_duct, 2)
        af_parts.append(chin_duct)

    # Recessed dark chin intake throat + horizontal/vertical cooling vanes inside horse-collar lower lip
    hw_parts.append(box("ChinRadiatorCore", (0.0, 3.40, -1.32), (0.64, 0.05, 0.30), exterior, mats["exhaust_bore"]))
    for vi, zv in enumerate((-1.21, -1.28, -1.35, -1.42)):
        hw_parts.append(box(f"ChinVaneH_{vi}", (0.0, 3.58, zv), (0.58, 0.14, 0.010), exterior, mats["metal_strut"]))
    for xi in (-0.22, -0.075, 0.075, 0.22):
        hw_parts.append(box(f"ChinVaneV_{xi:+.2f}", (xi, 3.55, -1.32), (0.010, 0.14, 0.28), exterior, mats["metal_strut"]))

    # 3. Clean, Sleek Flared Cooling Cowl Flaps hugging the real cowling skin at Y = 2.48..2.74
    #    (Ray-cast directly onto `fuse_bvh` so flaps hug the hull cleanly with a subtle 1.4 cm flare!)
    y_cf0, y_cf1 = 2.74, 2.48
    n_flaps = 14
    for fi in range(n_flaps):
        ang = math.tau * fi / n_flaps + math.pi / n_flaps
        # Skip bottom centerline where ventral chin duct continues smoothly
        if math.sin(ang) < -0.82:
            continue
        d_ang = math.tau / n_flaps * 0.42
        pts_out = []
        pts_in = []
        ok = True
        for y_st, flare in ((y_cf0, 0.004), (y_cf1, 0.018)):
            for a_p in (ang - d_ang, ang + d_ang) if y_st == y_cf0 else (ang + d_ang, ang - d_ang):
                ray_dir = Vector((math.cos(a_p), 0.0, math.sin(a_p)))
                origin = Vector((0.0, y_st, THRUST_Z - 0.08)) + ray_dir * 1.4
                hit, nrm, _, _ = fuse_bvh.ray_cast(origin, -ray_dir, 1.4)
                if hit is None:
                    ok = False
                    break
                pts_out.append(tuple(hit + ray_dir * flare))
                pts_in.append(tuple(hit + ray_dir * (flare - 0.008)))
            if not ok:
                break
        if ok and len(pts_out) == 4:
            cf_obj = mesh_object(
                f"CowlFlap_{fi}",
                pts_out + pts_in,
                [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                exterior, mats["airframe"], smooth=False,
            )
            set_part_tag(cf_obj, 2)
            af_parts.append(cf_obj)

    # 4. Side Intercooler Louver Gills (`Object15` L, `Object24` R) & Wastegate Exhaust Outlets (`Tube01` L, `Tube06` R)
    for kname in ("Object15", "Object24"):
        if kname in shapes:
            lv, lf = merge_shape_list(shapes[kname])
            louver = build_mesh_obj(f"IntercoolerGill_{kname}", lv, lf, exterior, mats["airframe"], split_angle_deg=44.0)
            set_part_tag(louver, 0)
            af_parts.append(louver)

    for kname in ("Tube01", "Tube06"):
        if kname in shapes:
            tv, tf = merge_shape_list(shapes[kname])
            hw_parts.append(build_mesh_obj(f"WastegateExhaust_{kname}", tv, tf, exterior, mats["hot_steel"], split_angle_deg=44.0))

    # 5. Ventral GE Turbosupercharger Exhaust Shroud (`Cylinder02`)
    if "Cylinder02" in shapes:
        sv, sf = merge_shape_list(shapes["Cylinder02"])
        hw_parts.append(build_mesh_obj("TurboSuperchargerShroud", sv, sf, exterior, mats["hot_steel"], split_angle_deg=44.0))
        hw_parts.append(cylinder(
            "TurboWasteBore", (0.0, -3.05, -1.46), 0.11, 0.03,
            exterior, mats["exhaust_bore"], axis=(0.0, 0.0, 1.0), vertices=16,
        ))

    return af_parts, hw_parts


# ---------------------------------------------------------------------------
# Propeller: 4-Blade 3.71 m Curtiss Electric Paddle Prop (`Group86`)
# ---------------------------------------------------------------------------


def build_propeller(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build 4-blade 3.71 m Curtiss Electric propeller from manilov.ap Group86
    at exact hub (0.0, +4.090, -0.720) and spinner tip Y = +4.450 m.
    """
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    # 1. Trimmed Curtiss Electric hub dome (`Cylinder18`): compress forward length cleanly
    #    so nose tip reaches EXACT Y = SPINNER_TIP_Y = +4.450 m (total length = 11.000 m!)
    hub_v_raw, hub_f = merge_shape_list(shapes["Cylinder18"])
    max_y_raw = max(v.y for v in hub_v_raw)
    # Only rescale the portion protruding ahead of PROP_Y so back seats flush into engine shaft
    hub_v = []
    for v in hub_v_raw:
        if v.y > PROP_Y:
            t = (v.y - PROP_Y) / max(1e-5, max_y_raw - PROP_Y)
            new_y = PROP_Y + t * (SPINNER_TIP_Y - PROP_Y)
            hub_v.append(Vector((v.x, new_y, v.z)))
        else:
            hub_v.append(v.copy())
    hub_dome = build_mesh_obj("PropellerHubDome", hub_v, hub_f, exterior, mats["metal_hub"], split_angle_deg=44.0)
    repivot_and_parent(hub_dome, prop_pivot, prop_empty)

    # 2. Contract node `PropellerRoot` inside hub + blade root clamps (`Cylinder19`, `Cylinder20`)
    prop_root = cylinder(
        "PropellerRoot", prop_pivot, 0.145, 0.22, exterior, mats["dark_ext"],
        axis=(0.0, 1.0, 0.0), vertices=20,
    )
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    cuff_v, cuff_f = merge_shape_list(shapes["Cylinder19"] + shapes["Cylinder20"])
    cuffs_obj = build_mesh_obj("PropellerBladesCuffs", cuff_v, cuff_f, exterior, mats["metal_hub"], split_angle_deg=44.0)
    repivot_and_parent(cuffs_obj, prop_pivot, prop_empty)

    # 3. Four broad-chord Curtiss Electric blades (`Cylinder17`, `Cylinder21`, `Cylinder22`, `Cylinder23`),
    #    scaled radially to exact R = 1.855 m (3.71 m diameter) and split at R = 1.74 m for yellow tips!
    blade_keys = ("Cylinder17", "Cylinder21", "Cylinder22", "Cylinder23")
    raw_max_r = max(
        math.hypot(v.x, v.z - THRUST_Z)
        for bk in blade_keys for sh in shapes[bk] for v in sh["verts"]
    )
    r_scale = PROP_RADIUS / max(0.5, raw_max_r)

    blade_bodies = []
    blade_tips = []
    for bi, bk in enumerate(blade_keys):
        bv_raw, bf = merge_shape_list(shapes[bk])
        bv = [
            Vector((v.x * r_scale, v.y, THRUST_Z + (v.z - THRUST_Z) * r_scale))
            for v in bv_raw
        ]
        b_obj = build_mesh_obj(f"PropBlade_{bi}", bv, bf, exterior, mats["prop_blade"], split_angle_deg=42.0)

        t_obj = b_obj.copy()
        t_obj.data = b_obj.data.copy()
        t_obj.name = f"PropTip_{bi}"
        exterior.objects.link(t_obj)
        t_obj.data.materials.clear()
        t_obj.data.materials.append(mats["yellow_tip"])

        for part_obj, keep_tip in ((b_obj, False), (t_obj, True)):
            bm = bmesh.new()
            bm.from_mesh(part_obj.data)
            drop = []
            for f in bm.faces:
                c = f.calc_center_median()
                rad = math.hypot(c.x, c.z - THRUST_Z)
                if (rad >= PROP_RADIUS - 0.115) != keep_tip:
                    drop.append(f)
            if drop:
                bmesh.ops.delete(bm, geom=drop, context="FACES")
            bm.to_mesh(part_obj.data)
            bm.free()
            part_obj.data.update()

        blade_bodies.append(b_obj)
        blade_tips.append(t_obj)

    # Names MUST contain "Blades" so render_silhouette.py --hide-blades hides them cleanly!
    blades = join_meshes("PropellerBlades", blade_bodies, exterior)
    repivot_and_parent(blades, prop_pivot, prop_empty)
    tips = join_meshes("PropellerBladesTips", blade_tips, exterior)
    repivot_and_parent(tips, prop_pivot, prop_empty)


# ---------------------------------------------------------------------------
# Wings, Sliced Flaps, Ailerons, Carved Wheel Wells & Empennage
# ---------------------------------------------------------------------------


def build_wings_and_empennage(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build smooth subdivided wings, sliced watertight FlapL/R, AileronL/R,
    carved Interior Green main wheel wells, TailplaneL/R, ElevatorL/R, Fin & Rudder.
    """
    af_static: list[bpy.types.Object] = []
    hw_static: list[bpy.types.Object] = []

    # 1. Port & Starboard Elliptical Wings (`LineXX11` L, `LineXX21` R)
    wl_v, wl_f = merge_shape_list(shapes["LineXX11"])
    wr_v, wr_f = merge_shape_list(shapes["LineXX21"])
    wing_l = build_mesh_obj(
        "WingL", wl_v, wl_f, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.40, split_angle_deg=180.0,
    )
    wing_r = build_mesh_obj(
        "WingR", wr_v, wr_f, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.40, split_angle_deg=180.0,
    )

    # 2. Slice watertight Flaps (`FlapL`, `FlapR`) from inboard wing TE (|X| in [0.76, 3.28])
    for sfx, wing, side in (("L", wing_l, -1.0), ("R", wing_r, 1.0)):
        y_root, y_tip = chord_fraction_hinge([wing], side, 0.76, 3.28, 0.75, y_probe=0.35)
        res = rebuild_trailing_surface(
            f"FlapSurf{sfx}", side, 0.76, 3.28, y_root, y_tip, [wing], [wing],
            exterior, mats["airframe"], cove_name=f"FlapCove{sfx}", n_span=14, n_chord=7,
        )
        wing = join_meshes(wing.name, [wing, res.cove], exterior)
        if sfx == "L":
            wing_l = wing
        else:
            wing_r = wing
        flap_obj = res.obj
        set_part_tag(flap_obj, 5)
        fl_empty = empty(f"Flap{sfx}", res.pivot.copy(), exterior)
        repivot_and_parent(flap_obj, res.pivot.copy(), fl_empty)

    for w in (wing_l, wing_r):
        bpy.ops.object.select_all(action="DESELECT")
        w.select_set(True)
        bpy.context.view_layer.objects.active = w
        es = w.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(w, 1)
    af_static.extend([wing_l, wing_r])

    # 3. Recessed Interior Green Main Wheel Well Details (ribs, retract jacks, brass lines)
    #    manilov.ap's wings already carve the wheel-well bays (`|X| in [0.85, 1.55], Y in [0.65, 1.55]`,
    #    leg trough `|X| in [1.55, 2.45], Y in [1.15, 1.40]`). Every vertex is ray-clamped strictly
    #    inside the recessed cavity below `zhi - 0.04` so ZERO poke-through occurs on the upper wing!
    bvh_w = make_bvh([wing_l, wing_r])
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = side * 1.18, 1.08, 0.34
        # Build airfoil-conforming ceiling disc strictly inside cavity
        n_seg = 20
        c_zlo, c_zhi = _surface_z(bvh_w, cx, cy)
        c_z = min(c_zhi - 0.042, c_zlo + 0.008)
        disc_v = [(cx, cy, c_z)]
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py)
            disc_v.append((px, py, min(zhi - 0.042, zlo + 0.008)))
        disc_f = [(0, i + 1, (i + 1) % n_seg + 1) for i in range(n_seg)]
        hw_static.append(mesh_object(f"WheelWellCeiling_{sfx}", disc_v, disc_f, exterior, mats["wheel_well"], smooth=True))

        for rx_off in (-0.15, 0.0, 0.15):
            rx = cx + side * rx_off
            half_r = math.sqrt(max(0.01, (rad - 0.06) ** 2 - rx_off * rx_off))
            zlo_r, zhi_r = _surface_z(bvh_w, rx, cy)
            rz = min(zhi_r - 0.052, zlo_r - 0.005)
            hw_static.append(box(
                f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, rz),
                (0.014, half_r * 1.35, 0.018), exterior, mats["wheel_well_rib"],
            ))
        # Retract jack & brass hydraulic lines inside leg trough (`Y ~ 1.28`)
        def _trough_z(xq: float, yq: float) -> float:
            zlo_t, zhi_t = _surface_z(bvh_w, xq, yq)
            return min(zhi_t - 0.055, zlo_t + 0.015)

        j_a = (side * 2.25, 1.30, _trough_z(side * 2.25, 1.30))
        j_m = (side * 1.85, 1.28, _trough_z(side * 1.85, 1.28))
        j_b = (side * 1.45, 1.24, _trough_z(side * 1.45, 1.24))
        hw_static.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.018, exterior, mats["wheel_well_rib"], vertices=10))
        hw_static.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (side * 2.20, 1.22, _trough_z(side * 2.20, 1.22)),
            (side * 1.75, 1.18, _trough_z(side * 1.75, 1.18)),
            (side * 1.28, 1.14, _trough_z(side * 1.28, 1.14)),
        ]
        hw_static.append(clean_tube(f"WellHydLine_{sfx}", hyd_pts, 0.0055, exterior, mats["hydraulic_brass"], resolution=1))

    # 4. Ailerons (`Object17` L, `Object19` R) aligned cleanly to `ProfileP47d` local pivot offset!
    for sfx, key, side, local_piv in (
        ("L", "Object17", -1.0, AILERON_L_LOCAL_PIVOT),
        ("R", "Object19", 1.0, AILERON_R_LOCAL_PIVOT),
    ):
        av, af = merge_shape_list(shapes[key])
        ail_obj = build_mesh_obj(f"AileronSurf{sfx}", av, af, exterior, mats["airframe"], split_angle_deg=34.0)
        set_part_tag(ail_obj, 5)
        # Compute leading-edge nose midpoint along span
        apts = [v.co for v in ail_obj.data.vertices]
        x_mid = 0.5 * (min(p.x for p in apts) + max(p.x for p in apts))
        mid_band = [p for p in apts if abs(p.x - x_mid) < 0.25]
        y_le = max(p.y for p in mid_band)
        nose_pts = [p for p in mid_band if p.y >= y_le - 0.08]
        z_nose = 0.5 * (min(p.z for p in nose_pts) + max(p.z for p in nose_pts))
        hinge_world = Vector((x_mid, y_le - 0.045, z_nose))

        # Add flush aileron trim tab on port aileron (authentic P-47D left-only trim tab!)
        if sfx == "L":
            tab_ctr, tab_yaw = trim_tab_pose(ail_obj, side, 3.60, 4.35)
            trim = box(
                "AileronTrimL", tuple(tab_ctr), (0.72, 0.055, 0.008),
                exterior, mats["airframe"], rotation=(0.0, side * math.radians(-5.5), tab_yaw),
            )
            set_part_tag(trim, 5)
            ail_obj = join_meshes(f"AileronMesh{sfx}", [ail_obj, trim], exterior)

        # Node origin = hinge_world - local_piv so ProfileP47d rotates right around hinge_world!
        node_origin = hinge_world - local_piv
        ail_empty = empty(f"Aileron{sfx}", node_origin, exterior)
        repivot_and_parent(ail_obj, node_origin, ail_empty)

    # 5. Horizontal Tailplanes (`LineXX13` L, `LineXX20` R) & Elevators (`Object06` L, `Object18` R)
    for sfx, key in (("L", "LineXX13"), ("R", "LineXX20")):
        tv, tf = merge_shape_list(shapes[key])
        tp = build_mesh_obj(
            f"Tailplane{sfx}", tv, tf, exterior, mats["airframe"],
            subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.45, split_angle_deg=34.0,
        )
        set_part_tag(tp, 3)
        af_static.append(tp)

    for sfx, key, side, local_piv in (
        ("L", "Object06", -1.0, ELEVATOR_L_LOCAL_PIVOT),
        ("R", "Object18", 1.0, ELEVATOR_R_LOCAL_PIVOT),
    ):
        ev, ef = merge_shape_list(shapes[key])
        el_obj = build_mesh_obj(f"ElevatorSurf{sfx}", ev, ef, exterior, mats["airframe"], split_angle_deg=34.0)
        set_part_tag(el_obj, 6)  # Fabric-covered elevator
        epts = [v.co for v in el_obj.data.vertices]
        x_mid = 0.5 * (min(p.x for p in epts) + max(p.x for p in epts))
        y_le = max(p.y for p in epts if abs(p.x - x_mid) < 0.35)
        z_mid = 0.5 * (min(p.z for p in epts) + max(p.z for p in epts))
        hinge_world = Vector((x_mid, y_le - 0.030, z_mid))

        node_origin = hinge_world - local_piv
        el_empty = empty(f"Elevator{sfx}", node_origin, exterior)
        repivot_and_parent(el_obj, node_origin, el_empty)

    # 6. Vertical Fin (`Circle10`, NO dorsal fillet on P-47D-25!) & Horn-Balanced Rudder (`Object01`)
    # Smoothly reshape vertical fin + rudder around fixed vertical rudder hinge plane (y = -5.890)
    # to match USAAF AN 01-65BC-2: 6'-10" (+2.083 m above thrust -> z = +1.363 m) crown height,
    # authentic swept fin LE, and full upper horn-balanced rudder TE while preserving crest continuity.
    def _pw_interp_fin(x_val: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
        if x_val <= xs[0]:
            return ys[0]
        if x_val >= xs[-1]:
            return ys[-1]
        for x0, y0, x1, y1 in zip(xs, ys, xs[1:], ys[1:]):
            if x0 <= x_val <= x1:
                t = (x_val - x0) / max(1e-6, x1 - x0)
                return y0 + (y1 - y0) * t
        return ys[-1]

    def reshape_p47d_fin_rudder(obj: bpy.types.Object) -> None:
        z_knots = (0.42, 0.80, 1.20, 1.60, 1.85, 2.06, 2.17)
        dz_knots = (0.000, 0.004, 0.012, 0.028, 0.045, 0.058, 0.076)
        kf_knots = (0.000, 0.058, 0.078, 0.112, 0.150, 0.195, 0.210)
        kr_knots = (0.000, 0.015, 0.150, 0.180, 0.235, 0.320, 0.350)
        y_hinge = -5.890
        for v in obj.data.vertices:
            zr = v.co.z - THRUST_Z
            if zr <= z_knots[0]:
                continue
            v.co.z -= _pw_interp_fin(zr, z_knots, dz_knots)
            zr2 = v.co.z - THRUST_Z
            if v.co.y > y_hinge:
                kf = _pw_interp_fin(zr2, z_knots, kf_knots)
                v.co.y = y_hinge + (v.co.y - y_hinge) * (1.0 - kf)
            elif v.co.y < y_hinge:
                kr = _pw_interp_fin(zr2, z_knots, kr_knots)
                v.co.y = y_hinge + (v.co.y - y_hinge) * (1.0 + kr)
        obj.data.update()

    fv, ff = merge_shape_list(shapes["Circle10"])
    fin_obj = build_mesh_obj(
        "Fin", fv, ff, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.45, split_angle_deg=34.0,
    )
    reshape_p47d_fin_rudder(fin_obj)
    set_part_tag(fin_obj, 4)
    af_static.append(fin_obj)

    rv, rf = merge_shape_list(shapes["Object01"])
    rud_obj = build_mesh_obj(
        "RudderSurface", rv, rf, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.45, split_angle_deg=34.0,
    )
    reshape_p47d_fin_rudder(rud_obj)
    set_part_tag(rud_obj, 6)  # Fabric-covered rudder
    rpts = [v.co for v in rud_obj.data.vertices]
    rud_hinge_y = max(p.y for p in rpts if -0.50 < p.z < 1.00) - 0.025
    rud_pivot = Vector((0.0, rud_hinge_y, 0.5 * (min(p.z for p in rpts) + max(p.z for p in rpts))))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    repivot_and_parent(rud_obj, rud_pivot, rud_empty)

    # Tail rudder trailing-edge white navigation light (moves with rudder!)
    te_y = min(p.y for p in rpts)
    tail_nav = cylinder(
        "TailLight", (0.0, te_y + 0.02, -0.36), 0.018, 0.032,
        exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10,
    )
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    return af_static, hw_static


# ---------------------------------------------------------------------------
# Articulated Undercarriage (Exact Ground Contact Z = -2.805 m / -1.600 m)
# ---------------------------------------------------------------------------


def build_landing_gear(
    shapes: dict[str, list[dict]],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build manilov.ap's multi-part P-47 undercarriage aligned to exact `aircraft.json`
    runway Z heights (`-2.805 m` main, `-1.600 m` tail) and `ProfileP47d` wheel spin pivots.
    """
    # Main undercarriage specs per side (Port L / Starboard R)
    main_specs = [
        ("L", -1.0, "Cylinder45", "Cylinder43", ("Box39", "Box40", "Cylinder44"),
         "Cylinder47", "Cylinder46", "Torus07", ("Object12", "Object13", "Object21"),
         WHEEL_L_LOCAL_CENTER),
        ("R", 1.0, "Cylinder36", "Cylinder31", ("Box05_0", "Box06_0", "Cylinder35"),
         "Cylinder33", "Cylinder34", "Torus05", ("Object23", "Object22", "Object05"),
         WHEEL_R_LOCAL_CENTER),
    ]

    for sfx, side, upper_k, lower_k, scissor_ks, axle_k, hub_k, tyre_k, door_ks, spin_local_ctr in main_specs:
        # Measure raw tyre center & vertical drop needed to reach EXACT Z_bottom = -2.8050 m
        tv_raw, tf = merge_shape_list(shapes[tyre_k])
        t_cx = 0.5 * (min(v.x for v in tv_raw) + max(v.x for v in tv_raw))
        t_cy = 0.5 * (min(v.y for v in tv_raw) + max(v.y for v in tv_raw))
        t_cz_raw = 0.5 * (min(v.z for v in tv_raw) + max(v.z for v in tv_raw))
        r_raw = 0.5 * (max(v.z for v in tv_raw) - min(v.z for v in tv_raw))
        r_scale = MAIN_WHEEL_RADIUS / max(0.1, r_raw)
        wheel_center = Vector((t_cx, t_cy, MAIN_WHEEL_Z))  # bottom = -2.8050 m EXACT!
        dz_drop = MAIN_WHEEL_Z - t_cz_raw  # ~ -0.056 m oleo extension to match aircraft.json

        # Wing trunnion pivot at top of upper strut
        uv_raw, uf = merge_shape_list(shapes[upper_k])
        pivot = Vector((
            0.5 * (min(v.x for v in uv_raw) + max(v.x for v in uv_raw)),
            0.5 * (min(v.y for v in uv_raw) + max(v.y for v in uv_raw)),
            max(v.z for v in uv_raw) - 0.04,
        ))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)

        # Upper strut + scissor torque links (`GearLegL/R`)
        leg_parts = [build_mesh_obj(f"GearStrutUpper{sfx}", uv_raw, uf, exterior, mats["metal_strut"], split_angle_deg=44.0)]
        for sk in scissor_ks:
            sv, sf = merge_shape_list(shapes[sk])
            leg_parts.append(build_mesh_obj(f"GearScissor_{sk}", sv, sf, exterior, mats["metal_strut"], split_angle_deg=44.0))
        leg_obj = join_meshes(f"GearLeg{sfx}", leg_parts, exterior)
        repivot_and_parent(leg_obj, pivot, gear_empty)

        # Outer fairing doors + open inner wheel-well root door (`GearDoorsL/R`, airframe NG 43!)
        door_objs = []
        for dk in door_ks:
            dv_raw, df = merge_shape_list(shapes[dk])
            # Lower wheel fairing door (`Object13`/`Object22`) drops slightly with the wheel
            dz_d = dz_drop * 0.75 if dk in ("Object13", "Object22") else 0.0
            dv = [Vector((v.x, v.y, v.z + dz_d)) for v in dv_raw]
            d_obj = build_mesh_obj(f"GearDoor_{dk}", dv, df, exterior, mats["airframe"], split_angle_deg=42.0)
            set_part_tag(d_obj, 7)
            door_objs.append(d_obj)
        doors_obj = join_meshes(f"GearDoors{sfx}", door_objs, exterior)
        repivot_and_parent(doors_obj, pivot, gear_empty)

        # Lower sliding chrome oleo fork + axle/brake drum (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)

        lv_raw, lf = merge_shape_list(shapes[lower_k])
        # Stretch top of lower oleo smoothly into upper cylinder while bottom drops by dz_drop
        z_l_max = max(v.z for v in lv_raw)
        z_l_min = min(v.z for v in lv_raw)
        lv = [
            Vector((v.x, v.y, v.z + dz_drop * ((z_l_max - v.z) / max(0.05, z_l_max - z_l_min))))
            for v in lv_raw
        ]
        axv_raw, axf = merge_shape_list(shapes[axle_k])
        axv = [Vector((v.x, v.y, v.z + dz_drop)) for v in axv_raw]
        oleo_parts = [
            build_mesh_obj(f"GearOleoChrome_{sfx}", lv, lf, exterior, mats["chrome"], split_angle_deg=44.0),
            build_mesh_obj(f"GearAxle_{sfx}", axv, axf, exterior, mats["metal_strut"], split_angle_deg=44.0),
        ]
        oleo_mesh = join_meshes(f"GearOleoPiston{sfx}", oleo_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Main tyre + bolted aluminum hub (`GearWheelL/R`)
        # IMPORTANT: set GearWheel object origin = wheel_center - spin_local_ctr so
        # FleetExteriorKinematicsModel.cs `ProfileP47d.MainWheel*.LocalCenter` rotates
        # the wheel around its EXACT geometric hub center with ZERO wobble!
        tyre_verts = [
            Vector((
                t_cx + (v.x - t_cx),
                t_cy + (v.y - t_cy) * r_scale,
                MAIN_WHEEL_Z + (v.z - t_cz_raw) * r_scale,
            ))
            for v in tv_raw
        ]
        tyre_obj = build_mesh_obj(f"GearTyre_{sfx}", tyre_verts, tf, exterior, mats["tyre"], split_angle_deg=52.0)

        hv_raw, hf = merge_shape_list(shapes[hub_k])
        hv = [
            Vector((
                t_cx + (v.x - t_cx),
                t_cy + (v.y - t_cy) * r_scale,
                MAIN_WHEEL_Z + (v.z - t_cz_raw) * r_scale,
            ))
            for v in hv_raw
        ]
        hub_obj = build_mesh_obj(f"GearHub_{sfx}", hv, hf, exterior, mats["metal_hub"], split_angle_deg=44.0)
        wheel_mesh = join_meshes(f"GearWheel{sfx}", [tyre_obj, hub_obj], exterior)
        wheel_origin = wheel_center - spin_local_ctr
        set_origin_world(wheel_mesh, wheel_origin)
        parent_keep(wheel_mesh, oleo_empty)

    # --- Articulated Tail Undercarriage (`GearTail` + `GearWheelTail`, exact bottom Z = -1.6000 m) ---
    tw_raw, twf = merge_shape_list(shapes["Torus06"])
    tw_cx = 0.5 * (min(v.x for v in tw_raw) + max(v.x for v in tw_raw))
    tw_cy = 0.5 * (min(v.y for v in tw_raw) + max(v.y for v in tw_raw))
    tw_cz_raw = 0.5 * (min(v.z for v in tw_raw) + max(v.z for v in tw_raw))
    tw_r_raw = 0.5 * (max(v.z for v in tw_raw) - min(v.z for v in tw_raw))
    tw_scale = TAIL_WHEEL_RADIUS / max(0.05, tw_r_raw)
    tail_wheel_center = Vector((tw_cx, tw_cy, TAIL_WHEEL_Z))  # bottom = -1.6000 m EXACT!
    dz_tail = TAIL_WHEEL_Z - tw_cz_raw  # ~ -0.130 m extension to match aircraft.json

    tstrut_v, tstrut_f = merge_shape_list(shapes["Cylinder37"])
    tail_pivot = Vector((0.0, 0.5 * (min(v.y for v in tstrut_v) + max(v.y for v in tstrut_v)), max(v.z for v in tstrut_v) - 0.03))
    tail_empty = empty("GearTail", tail_pivot, exterior)

    tail_parts = []
    # Clamshell bay doors (`Object09`, `Object20`) painted airframe NG 43
    for dk in ("Object09", "Object20"):
        dv, df = merge_shape_list(shapes[dk])
        d_obj = build_mesh_obj(f"GearTailDoor_{dk}", dv, df, exterior, mats["airframe"], split_angle_deg=42.0)
        set_part_tag(d_obj, 7)
        tail_parts.append(d_obj)

    # Upper strut & drag link stretched gently down to meet lowered caster yoke
    z_ts_max = max(v.z for v in tstrut_v)
    z_ts_min = min(v.z for v in tstrut_v)
    tstrut_ext = [
        Vector((v.x, v.y, v.z + dz_tail * 0.55 * ((z_ts_max - v.z) / max(0.05, z_ts_max - z_ts_min))))
        for v in tstrut_v
    ]
    tail_parts.append(build_mesh_obj("GearTailStrut", tstrut_ext, tstrut_f, exterior, mats["metal_strut"], split_angle_deg=44.0))

    drag_v, drag_f = merge_shape_list(shapes["Box38"])
    tail_parts.append(build_mesh_obj("GearTailDrag", drag_v, drag_f, exterior, mats["metal_strut"], split_angle_deg=44.0))

    # Caster yoke (`Cylinder42`), half-fork (`Cylinder38`), axle (`Cylinder40`) shifted cleanly down with tailwheel
    for tk, mat_key, dz_f in (("Cylinder42", "metal_strut", 0.55), ("Cylinder38", "chrome", 1.0), ("Cylinder40", "metal_hub", 1.0)):
        tv_k, tf_k = merge_shape_list(shapes[tk])
        tv_s = [Vector((v.x, v.y, v.z + dz_tail * dz_f)) for v in tv_k]
        tail_parts.append(build_mesh_obj(f"GearTail_{tk}", tv_s, tf_k, exterior, mats[mat_key], split_angle_deg=44.0))
    # Bridge chrome piston cleanly between lowered strut and yoke
    tail_parts.append(cylinder_between(
        "GearTailPistonBridge",
        (0.0, tw_cy + 0.16, tw_cz_raw + 0.24 + dz_tail * 0.45),
        (0.0, tw_cy + 0.12, tw_cz_raw + 0.18 + dz_tail),
        0.022, exterior, mats["chrome"], vertices=10,
    ))

    tail_asm = join_meshes("GearTailAssembly", tail_parts, exterior)
    repivot_and_parent(tail_asm, tail_pivot, tail_empty)

    # Tailwheel tyre + hub (`GearWheelTail`) with exact ProfileP47d spin local-center alignment!
    tw_verts = [
        Vector((
            tw_cx + (v.x - tw_cx),
            tw_cy + (v.y - tw_cy) * tw_scale,
            TAIL_WHEEL_Z + (v.z - tw_cz_raw) * tw_scale,
        ))
        for v in tw_raw
    ]
    tw_tyre = build_mesh_obj("TailTyre", tw_verts, twf, exterior, mats["tyre"], split_angle_deg=52.0)
    th_raw, thf = merge_shape_list(shapes["Cylinder41"])
    th_verts = [
        Vector((
            tw_cx + (v.x - tw_cx),
            tw_cy + (v.y - tw_cy) * tw_scale,
            TAIL_WHEEL_Z + (v.z - tw_cz_raw) * tw_scale,
        ))
        for v in th_raw
    ]
    tw_hub = build_mesh_obj("TailHub", th_verts, thf, exterior, mats["metal_hub"], split_angle_deg=44.0)
    tail_wheel = join_meshes("GearWheelTail", [tw_tyre, tw_hub], exterior)
    set_origin_world(tail_wheel, tail_wheel_center - WHEEL_TAIL_LOCAL_CENTER)
    parent_keep(tail_wheel, tail_empty)


# ---------------------------------------------------------------------------
# P-47D-25-RE Teardrop Bubble Canopy (`Canopy`, `CanopyHood`, `CanopyFrameLegacy`)
# ---------------------------------------------------------------------------


def build_p47d_canopy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build authentic P-47D-25-RE 3-panel arch-topped flat armoured windscreen (`Canopy`),
    contoured horseshoe bow & tapered mullions (`WindscreenFrame`), blown teardrop bubble
    hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`), and exterior pilot/tub
    (`CanopyFrameLegacy`, auto-hidden in hero cockpit view).
    """
    count = 49
    bow_ring = canopy_ring(WINDSCREEN_BOW_Y, count=count)
    sin_a = math.sin(math.radians(WINDSCREEN_RAKE_DEG))
    cos_a = math.cos(math.radians(WINDSCREEN_RAKE_DEG))
    plane_out_n = Vector((0.0, cos_a, sin_a)).normalized()

    foot_z_center = windscreen_plane_z(WINDSCREEN_FOOT_Y)
    foot_drop = 0.014  # gentle curve hugging rounded forward deck flush with side sill (z~0.101)
    z_mull_top = windscreen_bow_z(WINDSCREEN_HALF_W_TOP)
    y_mull_top = windscreen_plane_y(z_mull_top)
    z_mull_bot = foot_z_center - foot_drop
    y_mull_bot = windscreen_plane_y(z_mull_bot)

    # 1. 100% FLAT arch-topped armoured front windscreen pane on exact 41.9 deg plane
    #    Tapering INWARD from WINDSCREEN_HALF_W_FOOT (0.168 m) at bottom to
    #    WINDSCREEN_HALF_W_TOP (0.104 m) at upper horseshoe arch.
    n_u = 17
    n_v = 9
    front_grid: list[list[tuple[float, float, float]]] = []
    for k in range(n_v):
        tv = k / (n_v - 1)
        row = []
        for i in range(n_u):
            u = -1.0 + 2.0 * i / (n_u - 1)
            x_bot = u * WINDSCREEN_HALF_W_FOOT
            z_bot = foot_z_center - foot_drop * (u * u)
            y_bot = windscreen_plane_y(z_bot)
            x_top = u * WINDSCREEN_HALF_W_TOP
            z_top = windscreen_bow_z(x_top)
            y_top = windscreen_plane_y(z_top)
            row.append((
                x_bot + (x_top - x_bot) * tv,
                y_bot + (y_top - y_bot) * tv,
                z_bot + (z_top - z_bot) * tv,
            ))
        front_grid.append(row)

    wind_verts: list[tuple[float, float, float]] = [p for row in front_grid for p in row]
    wind_faces: list[tuple[int, ...]] = [
        (i * n_u + j, i * n_u + j + 1, (i + 1) * n_u + j + 1, (i + 1) * n_u + j)
        for i in range(n_v - 1) for j in range(n_u - 1)
    ]

    # Smooth watertight arched brow ribbon bridging flat pane top arch (y=0.580..0.607)
    # back to horseshoe bow_ring (y=0.580), completely enclosed by WindBowArch fairing!
    brow_rows = []
    for kb in range(3):
        tb = kb / 2.0
        row = []
        for i in range(n_u):
            x_t, y_t, z_t = front_grid[-1][i]
            row.append((x_t, y_t + (WINDSCREEN_BOW_Y - y_t) * tb, z_t))
        brow_rows.append(row)
    brow_base = len(wind_verts)
    wind_verts.extend(p for row in brow_rows for p in row)
    for i in range(2):
        for j in range(n_u - 1):
            wind_faces.append((
                brow_base + i * n_u + j, brow_base + i * n_u + j + 1,
                brow_base + (i + 1) * n_u + j + 1, brow_base + (i + 1) * n_u + j,
            ))

    # Seal lower front apron tucked cleanly into CowlUpperBridge forward deck
    apron_base = len(wind_verts)
    wind_verts.extend([(x, y, z - 0.060) for x, y, z in front_grid[0]])
    for j in range(n_u - 1):
        wind_faces.append((j, apron_base + j, apron_base + j + 1, j + 1))

    # Curved wrap-around side quarter panes sweeping cleanly from straight inward-tapering
    # side mullions back to horseshoe bow_ring (0.0 mm gap to both flat pane & CanopyHood!).
    exp_ws = WINDSCREEN_BOW_EXP
    power_ws = 2.0 / exp_ws
    quarter_sill_pts: dict[float, list[tuple[float, float, float]]] = {}
    for s in (-1.0, 1.0):
        ribs = []
        # 13 stations along the straight mullion (foot -> mullion top) + 3 brow stations to bow_y
        ys_mull = [y_mull_bot + (y_mull_top - y_mull_bot) * k / 12.0 for k in range(13)]
        ys_brow = [y_mull_top + (WINDSCREEN_BOW_Y - y_mull_top) * k / 3.0 for k in range(1, 4)]
        ys_all = ys_mull + ys_brow
        for y_k in ys_all:
            w_k, _, b_k = canopy_station(min(y_k, WINDSCREEN_FOOT_Y))
            if y_k >= y_mull_top:
                tm = (y_mull_bot - y_k) / max(1e-6, y_mull_bot - y_mull_top)
                xm = WINDSCREEN_HALF_W_FOOT + (WINDSCREEN_HALF_W_TOP - WINDSCREEN_HALF_W_FOOT) * tm
                zm = z_mull_bot + (z_mull_top - z_mull_bot) * tm
            else:
                xm = WINDSCREEN_HALF_W_TOP
                zm = z_mull_top
            w_eff = max(w_k, xm + 0.045)
            u_m = min(0.96, xm / w_eff)
            s_fac = max(0.15, (1.0 - (u_m ** exp_ws)) ** (1.0 / exp_ws))
            c_eff = b_k + (zm - b_k) / s_fac
            shoulder = math.acos(min(1.0, u_m ** (exp_ws * 0.5)))
            start = shoulder if s > 0 else math.pi - shoulder
            end = 0.0 if s > 0 else math.pi
            row = []
            for j in range(17):
                ang = start + (end - start) * j / 16.0
                cx = w_eff * math.copysign(abs(math.cos(ang)) ** power_ws, math.cos(ang))
                cz = b_k + (c_eff - b_k) * (abs(math.sin(ang)) ** power_ws)
                if j == 0:
                    cx, cz = s * xm, zm
                row.append((cx, y_k, cz))
            ribs.append(row)
        quarter_sill_pts[s] = [r[-1] for r in ribs]
        base_idx = len(wind_verts)
        nr, nc = len(ribs), len(ribs[0])
        wind_verts.extend(p for row in ribs for p in row)
        for i in range(nr - 1):
            for j in range(nc - 1):
                q = (base_idx + i * nc + j, base_idx + i * nc + j + 1,
                     base_idx + (i + 1) * nc + j + 1, base_idx + (i + 1) * nc + j)
                wind_faces.append(q if s > 0 else q[::-1])

    canopy_obj = mesh_object("Canopy", wind_verts, wind_faces, exterior, mats["glass"], smooth=True, split_angle_deg=44.0)

    # Windscreen structural framing (parented to Canopy -> auto-hidden in cockpit view!)
    # Matches real P-47D-25 bubble-top: continuous contoured horseshoe bow arch + inward-tapering
    # mullions with smooth rounded upper-corner fillets + curved lower sill collar + compact oval mirror.
    wf_parts: list[bpy.types.Object] = []

    def _swept_strip(name: str, pts, prof_2d, out_fn, mat, split_deg: float = 42.0):
        vs_p = [Vector(p) for p in pts]
        n_p = len(vs_p)
        n_k = len(prof_2d)
        verts_s = []
        prev_v = None
        for idx, pt in enumerate(vs_p):
            if idx == 0:
                t_v = (vs_p[1] - vs_p[0]).normalized()
            elif idx == n_p - 1:
                t_v = (vs_p[-1] - vs_p[-2]).normalized()
            else:
                t_v = (vs_p[idx + 1] - vs_p[idx - 1]).normalized()
            raw_v = Vector(out_fn(pt)).normalized()
            v_v = raw_v - t_v * raw_v.dot(t_v)
            if v_v.length_squared < 1e-8:
                v_v = prev_v if prev_v is not None else Vector((0.0, 0.0, 1.0))
            else:
                v_v.normalize()
            if prev_v is not None and v_v.dot(prev_v) < 0.0:
                v_v = -v_v
            prev_v = v_v
            u_v = t_v.cross(v_v).normalized()
            v_v = u_v.cross(t_v).normalized()
            for pu, pv in prof_2d:
                verts_s.append(tuple(pt + u_v * pu + v_v * pv))
        faces_s = [
            (i * n_k + j, i * n_k + (j + 1) % n_k,
             (i + 1) * n_k + (j + 1) % n_k, (i + 1) * n_k + j)
            for i in range(n_p - 1) for j in range(n_k)
        ]
        faces_s.append(tuple(range(n_k - 1, -1, -1)))
        faces_s.append(tuple((n_p - 1) * n_k + j for j in range(n_k)))
        return mesh_object(name, verts_s, faces_s, exterior, mat, smooth=True, split_angle_deg=split_deg)

    # 1a. Smooth continuous 49-pt contoured horseshoe main bow fairing (covers bow + brow seam!)
    bow_ctr = Vector((0.0, WINDSCREEN_BOW_Y, WINDSCREEN_BOW_SILL_Z))
    bow_rings_ext = []
    # 8-point rounded-crown sheet-metal channel cross-section swept along 49-pt horseshoe arch
    for pt in bow_ring:
        p_v = Vector(pt)
        rad_out = Vector((p_v.x, 0.0, p_v.z - WINDSCREEN_BOW_SILL_Z))
        if rad_out.length_squared < 1e-8:
            rad_out = Vector((0.0, 0.0, 1.0))
        rad_out.normalize()
        # Fore-aft lip widens smoothly near upper arch (|x| <= 0.14) to cover brow seam cleanly,
        # sloping gently downward along the windscreen rake so the profile has zero crown step!
        ax = abs(p_v.x)
        w_arch = max(0.0, 1.0 - (ax / 0.155) ** 2)
        y_fwd = 0.012 + 0.018 * w_arch  # extends 12..30 mm forward of bow_y
        y_aft = -0.010                  # 10 mm aft of bow_y (meets CanopyHood front rim)
        # Slope forward lip smoothly along windscreen tangent near top arch
        z_slope = -0.45 * w_arch
        sec = [
            (y_aft, -0.008, 0.0), (y_aft, 0.0025, 0.0), (y_aft + 0.004, 0.0060, 0.0),
            (0.002, 0.0070, 0.0),
            (y_fwd - 0.004, 0.0055, z_slope * (y_fwd - 0.004)),
            (y_fwd, 0.0015, z_slope * y_fwd),
            (y_fwd, -0.008, z_slope * y_fwd),
            (0.5 * (y_aft + y_fwd), -0.010, z_slope * 0.5 * y_fwd),
        ]
        bow_rings_ext.append([tuple(p_v + Vector((0.0, dy, dz)) + rad_out * dr) for dy, dr, dz in sec])
    wf_parts.append(loft("WindBowArch", bow_rings_ext, exterior, mats["airframe"],
                         cap_start=True, cap_end=True, split_angle_deg=44.0))

    # 1b. Continuous arch-topped front armoured glass frame: straight inward-tapering side mullions
    #     blending via smooth rounded upper-corner fillets (R ~ 36 mm) into the curved upper arch!
    s_bot_m = (WINDSCREEN_BOW_TOP_Z - z_mull_bot) / cos_a
    s_top_m = (WINDSCREEN_BOW_TOP_Z - z_mull_top) / cos_a
    dx_ds_m = (WINDSCREEN_HALF_W_FOOT - WINDSCREEN_HALF_W_TOP) / max(1e-6, s_bot_m - s_top_m)
    s_arch_crown = 0.022  # sits seamlessly under crown of WindBowArch
    arch_drop_ext = 0.078
    s_tan_ext = s_arch_crown + arch_drop_ext
    x_tan_ext = WINDSCREEN_HALF_W_TOP + dx_ds_m * (s_tan_ext - s_top_m)
    L1_ext = arch_drop_ext * 0.65
    L2_ext = x_tan_ext * 0.48
    P0_e = (x_tan_ext, s_tan_ext)
    P1_e = (x_tan_ext - dx_ds_m * L1_ext, s_tan_ext - L1_ext)
    P2_e = (L2_ext, s_arch_crown)
    P3_e = (0.0, s_arch_crown)

    def _bez_e(t_b: float) -> tuple[float, float]:
        mt = 1.0 - t_b
        return (
            mt**3 * P0_e[0] + 3 * mt**2 * t_b * P1_e[0] + 3 * mt * t_b**2 * P2_e[0] + t_b**3 * P3_e[0],
            mt**3 * P0_e[1] + 3 * mt**2 * t_b * P1_e[1] + 3 * mt * t_b**2 * P2_e[1] + t_b**3 * P3_e[1],
        )

    u_arch_xs: list[tuple[float, float]] = []
    for k in range(11):
        t_k = k / 10.0
        sk = s_bot_m + (s_tan_ext - s_bot_m) * t_k
        u_arch_xs.append((WINDSCREEN_HALF_W_TOP + dx_ds_m * (sk - s_top_m), sk))
    for k in range(1, 13):
        u_arch_xs.append(_bez_e(k / 12.0))
    for k in range(1, 13):
        bx, bs = _bez_e(1.0 - k / 12.0)
        u_arch_xs.append((-bx, bs))
    for k in range(1, 11):
        t_k = k / 10.0
        sk = s_tan_ext + (s_bot_m - s_tan_ext) * t_k
        u_arch_xs.append((-(WINDSCREEN_HALF_W_TOP + dx_ds_m * (sk - s_top_m)), sk))

    mullion_arch_pts = [(x, WINDSCREEN_BOW_Y + s * sin_a, WINDSCREEN_BOW_TOP_Z - s * cos_a) for x, s in u_arch_xs]
    mull_prof = [
        (-0.0095, -0.005), (0.0095, -0.005),
        (0.0100, 0.002), (0.0075, 0.0065),
        (0.0000, 0.0080), (-0.0075, 0.0065),
        (-0.0100, 0.002),
    ]
    wf_parts.append(_swept_strip(
        "WindMullionArch", mullion_arch_pts, mull_prof,
        lambda _p: plane_out_n, mats["airframe"], split_deg=42.0,
    ))

    # Sleek rounded upper-corner gusset fills closing the curved triangle between the R~36mm
    # arch fillet and the outer horseshoe bow (authentic P-47D stamped windscreen header!)
    for side in (-1.0, 1.0):
        g_in_pts = []
        g_out_pts = []
        for k in range(13):
            bx, bs = _bez_e(k / 12.0)
            p_in = Vector((side * bx, WINDSCREEN_BOW_Y + bs * sin_a, WINDSCREEN_BOW_TOP_Z - bs * cos_a))
            # Outer point sits along the straight mullion line up to bow arch
            x_outer = min(WINDSCREEN_HALF_W_TOP + dx_ds_m * max(0.0, bs - s_top_m) + 0.006,
                          abs(bx) + 0.032)
            z_outer = min(windscreen_bow_z(x_outer), WINDSCREEN_BOW_TOP_Z - bs * cos_a + 0.030)
            y_outer = windscreen_plane_y(z_outer)
            p_out = Vector((side * x_outer, y_outer, z_outer))
            g_in_pts.append(p_in)
            g_out_pts.append(p_out)
        # Extrude a thin 9 mm curved gusset shell flush with the windscreen frame
        g_verts = []
        for p_i, p_o in zip(g_in_pts, g_out_pts):
            g_verts.extend([
                tuple(p_i - plane_out_n * 0.004),
                tuple(p_o - plane_out_n * 0.004),
                tuple(p_o + plane_out_n * 0.0055),
                tuple(p_i + plane_out_n * 0.0055),
            ])
        g_faces = []
        for i in range(len(g_in_pts) - 1):
            b0, b1 = i * 4, (i + 1) * 4
            for j in range(4):
                jn = (j + 1) % 4
                q = (b0 + j, b0 + jn, b1 + jn, b1 + j)
                g_faces.append(q if side > 0 else q[::-1])
        wf_parts.append(mesh_object(f"WindCornerGusset_{side:+.0f}", g_verts, g_faces,
                                    exterior, mats["airframe"], smooth=True, split_angle_deg=42.0))

    # 1c. Smooth continuous curved lower windscreen sill collar (port bow sill -> front base -> starboard bow sill)
    sill_collar_pts = (
        list(reversed(quarter_sill_pts[-1.0]))
        + list(front_grid[0])
        + list(quarter_sill_pts[1.0])
    )
    collar_prof = [
        (-0.011, -0.018), (0.011, -0.018),
        (0.012, 0.004), (0.007, 0.010),
        (-0.007, 0.010), (-0.012, 0.004),
    ]
    wf_parts.append(_swept_strip(
        "WindSillCollar", sill_collar_pts, collar_prof,
        lambda p: Vector((p.x * 0.35, 0.25, 1.0)).normalized(), mats["airframe"], split_deg=44.0,
    ))

    # 1d. Compact authentic rounded oval rear-view mirror fairing on streamlined crown pedestal
    mirror_z = WINDSCREEN_BOW_TOP_Z + 0.011
    mirror_y = WINDSCREEN_BOW_Y + 0.008
    stalk_rings = [
        [(0.007 * math.cos(a), mirror_y + 0.012 * math.sin(a), WINDSCREEN_BOW_TOP_Z - 0.003)
         for a in (math.tau * i / 12 for i in range(12))],
        [(0.005 * math.cos(a), mirror_y + 0.010 * math.sin(a), mirror_z - 0.002)
         for a in (math.tau * i / 12 for i in range(12))],
    ]
    wf_parts.append(loft("WindscreenMirrorStalk", stalk_rings, exterior, mats["airframe"],
                         cap_start=True, cap_end=True, split_angle_deg=48.0))
    mirror_rings = []
    for k in range(7):
        tk = k / 6.0  # 0 = rear glass face, 1 = streamlined rounded nose
        yk = mirror_y - 0.012 + 0.036 * tk
        rad_scale = math.sqrt(max(0.04, 1.0 - max(0.0, (tk - 0.15) / 0.85) ** 2))
        rx = 0.032 * rad_scale
        rz = 0.012 * rad_scale
        mirror_rings.append([
            (rx * math.cos(a), yk, mirror_z + rz * math.sin(a))
            for a in (math.tau * i / 16 for i in range(16))
        ])
    wf_parts.append(loft("WindscreenMirror", mirror_rings, exterior, mats["airframe"],
                         cap_start=True, cap_end=True, split_angle_deg=52.0))

    wind_frame = join_meshes("WindscreenFrame", wf_parts, exterior)
    set_part_tag(wind_frame, 4)
    repivot_and_parent(wind_frame, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Sleek Blown Teardrop Bubble Canopy (`CanopyHood` parented to `Canopy`)
    hood_pivot = Vector((0.0, WINDSCREEN_BOW_Y, 0.076))
    canopy_hood = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(canopy_hood, canopy_obj)

    ys_hood = [CANOPY_REAR_Y + (WINDSCREEN_BOW_Y - CANOPY_REAR_Y) * i / 18.0 for i in range(19)]
    hood_rings = [canopy_ring(y, count=count) for y in ys_hood]
    hood_verts = [v for ring in hood_rings for v in ring]
    hood_faces = [
        (i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
        for i in range(len(hood_rings) - 1) for j in range(count - 1)
    ]
    hood_glass = mesh_object("CanopyHoodGlass", hood_verts, hood_faces, exterior, mats["glass"], smooth=True, split_angle_deg=58.0)
    repivot_and_parent(hood_glass, hood_pivot, canopy_hood)

    # Frameless blown bubble canopy hardware: slim front bow + bottom sliding rail skirt + aft teardrop fairing
    hf_parts = [
        clean_tube("HoodFrontBow", canopy_ring(WINDSCREEN_BOW_Y, count=33), 0.009, exterior, mats["airframe"], resolution=1),
        clean_tube("HoodRearRim", canopy_ring(CANOPY_REAR_Y, count=21), 0.008, exterior, mats["airframe"], resolution=1),
    ]
    for s in (-1.0, 1.0):
        idx = 0 if s > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"HoodSlideRail_{s:+.0f}", pts, 0.013, exterior, mats["airframe"], resolution=1))
    # Rear solid metal teardrop tail cap blending hood smoothly into cut-down rear deck
    r0 = canopy_ring(CANOPY_REAR_Y + 0.02, count=21)
    r1 = [(x * 0.55, CANOPY_REAR_Y - 0.12, min(z, 0.066)) for x, _, z in r0]
    hf_parts.append(loft("CanopyRearTailCap", [r0, r1], exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0))

    hood_frame = join_meshes("CanopyHoodFrame", hf_parts, exterior)
    set_part_tag(hood_frame, 4)
    repivot_and_parent(hood_frame, hood_pivot, canopy_hood)

    # 3. Exterior-Only Cockpit Tub, Coaming, K-14/N-3B Gunsight, Armour & Seated USAAF 9th AF Pilot
    legacy = empty("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)
    parts_by_mat: dict[str, list[bpy.types.Object]] = {
        "ExtCockpitInterior": [],
        "ExtCockpitDark": [],
        "ExtCockpitLeather": [],
        "ExtPilotJacket": [],
        "ExtPilotMaeWest": [],
        "ExtPilotSkin": [],
        "ExtCockpitMetal": [],
        "ExtGunsightGlass": [],
        "ExtHarness": [],
    }

    parts_by_mat["ExtCockpitInterior"].extend([
        box("ExtTubFloor", (0.0, -0.18, -0.46), (0.64, 1.56, 0.04), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.33, -0.18, -0.24), (0.04, 1.52, 0.42), exterior, mats["interior"]),
        box("ExtTubWallR", (0.33, -0.18, -0.24), (0.04, 1.52, 0.42), exterior, mats["interior"]),
        box("ExtRearDeck", (0.0, -0.92, -0.14), (0.50, 0.56, 0.05), exterior, mats["interior"]),
        box("ExtRadioBox", (0.0, -0.96, -0.05), (0.32, 0.24, 0.14), exterior, mats["cockpit_dark"]),
    ])
    parts_by_mat["ExtCockpitDark"].extend([
        box("ExtGlareShield", (0.0, 0.50, 0.03), (0.48, 0.30, 0.05), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtInstPanel", (0.0, 0.42, -0.12), (0.48, 0.06, 0.32), exterior, mats["cockpit_dark"]),
        box("ExtGunsightBase", (0.0, 0.40, 0.10), (0.11, 0.14, 0.07), exterior, mats["cockpit_dark"]),
        box("ExtGunsightShade", (0.0, 0.36, 0.21), (0.13, 0.06, 0.016), exterior, mats["cockpit_dark"]),
        # Sloped rear seat armour plate & pylon behind pilot's shoulders/head
        box("ExtSeatArmour", (0.0, -0.52, 0.01), (0.38, 0.04, 0.46), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-12.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.58, 0.25), (0.24, 0.032, 0.22), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
    ])
    parts_by_mat["ExtCockpitMetal"].append(
        box("ExtGunsightMount", (0.0, 0.39, 0.14), (0.036, 0.04, 0.06), exterior, mats["metal_strut"])
    )
    parts_by_mat["ExtGunsightGlass"].append(
        box("ExtGunsightGlass", (0.0, 0.38, 0.18), (0.10, 0.008, 0.090), exterior, mats["glass_clear"],
            rotation=(math.radians(-42.0), 0.0, 0.0))
    )
    parts_by_mat["ExtCockpitLeather"].append(
        box("ExtHeadrestPad", (0.0, -0.53, 0.27), (0.15, 0.065, 0.095), exterior, mats["leather"])
    )

    # Seated 1944 USAAF 9th AF Fighter Pilot (headrest front is at Y=-0.50; helmet sits at Y=-0.44..-0.24 behind hero eye Y=-0.140!)
    py = -0.34
    sz = -0.185
    parts_by_mat["ExtPilotJacket"].extend([
        box("ExtPilotTorso", (0.0, py - 0.03, sz + 0.19), (0.34, 0.21, 0.32), exterior, mats["pilot_jacket"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        cylinder_between("ExtPilotArmL", (-0.18, py - 0.02, sz + 0.28), (-0.18, py + 0.20, sz + 0.14),
                         0.050, exterior, mats["pilot_jacket"], vertices=10),
        cylinder_between("ExtPilotArmR", (0.18, py - 0.02, sz + 0.28), (0.08, py + 0.24, sz + 0.14),
                         0.050, exterior, mats["pilot_jacket"], vertices=10),
    ])
    parts_by_mat["ExtPilotMaeWest"].extend([
        box("ExtMaeWestL", (-0.092, py + 0.05, sz + 0.24), (0.105, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        box("ExtMaeWestR", (0.092, py + 0.05, sz + 0.24), (0.105, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        cylinder("ExtMaeWestCollar", (0.0, py - 0.02, sz + 0.36), 0.105, 0.05,
                 exterior, mats["pilot_mae_west"], axis=(0, 0, 1), vertices=14),
    ])
    for s in (-1.0, 1.0):
        parts_by_mat["ExtHarness"].append(
            box(f"ExtPilotHarness_{s:+.0f}", (s * 0.09, py + 0.08, sz + 0.24), (0.032, 0.020, 0.28),
                exterior, mats["harness"], rotation=(math.radians(-8.0), 0.0, 0.0))
        )
    parts_by_mat["ExtPilotSkin"].extend([
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.39), 0.055, 0.072,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.015, sz + 0.475), 0.076, 0.105,
                 exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
    ])
    head_rings = [
        [(rx * math.cos(a), py + 0.005 + ry * math.sin(a), sz + dz)
         for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.42, 0.060, 0.070),
            (0.475, 0.090, 0.100),
            (0.530, 0.084, 0.092),
            (0.570, 0.042, 0.046),
        )
    ]
    parts_by_mat["ExtCockpitLeather"].append(
        loft("ExtPilotHelmet", head_rings, exterior, mats["leather"],
             cap_start=True, cap_end=True, split_angle_deg=45.0)
    )
    parts_by_mat["ExtCockpitDark"].extend([
        box("ExtPilotGoggles", (0.0, py + 0.100, sz + 0.500), (0.102, 0.024, 0.035), exterior, mats["cockpit_dark"]),
        box("ExtPilotO2Mask", (0.0, py + 0.092, sz + 0.440), (0.070, 0.050, 0.062), exterior, mats["cockpit_dark"]),
        clean_tube("ExtPilotO2Hose", [(0.0, py + 0.11, sz + 0.42), (0.04, py + 0.10, sz + 0.30), (0.06, py + 0.06, sz + 0.20)],
                   0.010, exterior, mats["cockpit_dark"], resolution=1),
    ])

    for group_name, parts in parts_by_mat.items():
        if len(parts) == 1:
            parts[0].name = group_name
            parent_keep(parts[0], legacy)
        elif len(parts) > 1:
            parent_keep(join_meshes(group_name, parts, exterior), legacy)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Fallback `CockpitInterior` (`CockpitStatic` + 7 `Needle*` contract nodes)."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -0.15, -0.46), (0.64, 1.45, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.46, -0.02), (0.48, 0.05, 0.34), cockpit, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.42, -0.18), (0.38, 0.34, 0.36), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.08 - (idx // 4) * 0.11
        n_obj = gauge_needle(name, (x, 0.43, z), 0.036, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# 8x .50-Cal M2 Browning Wing Guns, Pylons, Aerials, Pitot & Nav Lights
# ---------------------------------------------------------------------------


def build_weapons_and_details(
    shapes: dict[str, list[dict]],
    wing_bvh: BVHTree,
    fuse_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build 8x .50-cal M2 Browning wing barrels (`Tube05/07`), streamlined underwing
    pylon shackles, Pitot tube (`Line02`), dorsal VHF mast & whips on cut-down deck,
    spine fuel caps, landing light, and wingtip nav lights.
    """
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    # 1. 8x .50-cal M2 Browning stepped wing blast tubes (`Tube05` L, `Tube07` R) + dark bores
    for key in ("Tube05", "Tube07"):
        if key in shapes:
            gv, gf = merge_shape_list(shapes[key])
            hw_parts.append(build_mesh_obj(f"WingGuns_{key}", gv, gf, exterior, mats["gun_metal"], split_angle_deg=44.0))

    # 2. Streamlined D-25 underwing bomb / drop-tank pylon shackles at |X| = 1.78 m
    for side in (-1.0, 1.0):
        px = side * 1.78
        py_mid = 0.88
        zlo, _ = _surface_z(wing_bvh, px, py_mid)
        pylon_rings = [
            [(px + rx * math.cos(math.tau * k / 12), py_mid + dy, zlo - dz + rz * math.sin(math.tau * k / 12))
             for k in range(12)]
            for dy, rx, rz, dz in (
                (0.32, 0.014, 0.022, 0.03),
                (0.18, 0.042, 0.072, 0.065),
                (-0.18, 0.042, 0.072, 0.065),
                (-0.34, 0.014, 0.022, 0.03),
            )
        ]
        pf = loft(f"PylonFairing{side:+.0f}", pylon_rings, exterior, mats["airframe"],
                  cap_start=True, cap_end=True, split_angle_deg=44.0)
        set_part_tag(pf, 7)
        af_parts.append(pf)
        for sy in (-0.12, 0.12):
            hw_parts.append(cylinder(
                f"PylonLug{side:+.0f}_{sy:+.2f}", (px, py_mid + sy, zlo - 0.135),
                0.012, 0.048, exterior, mats["metal_strut"], axis=(1, 0, 0), vertices=8,
            ))
            for sw in (-1.0, 1.0):
                hw_parts.append(cylinder_between(
                    f"PylonSway{side:+.0f}_{sy:+.2f}_{sw:+.0f}",
                    (px + sw * 0.035, py_mid + sy, zlo - 0.08),
                    (px + sw * 0.115, py_mid + sy, zlo - 0.145),
                    0.009, exterior, mats["metal_strut"], vertices=8,
                ))

    # 3. Port outer-wing L-shaped Pitot tube (`Line02`)
    if "Line02" in shapes:
        pv, pf = merge_shape_list(shapes["Line02"])
        hw_parts.append(build_mesh_obj("PitotTube", pv, pf, exterior, mats["chrome"], split_angle_deg=40.0))

    # 4. Dorsal VHF blade radio mast mounted cleanly onto the cut-down rear spine (Y = -2.18,
    #    matching AN 01-65BC-2 and clearing the 0.50 m open sliding bubble canopy tail!)
    mast_y = -2.18
    _, mast_base_z = _surface_z(fuse_bvh, 0.0, mast_y, z_hi_fb=0.01)
    mast_rings = [
        [(0.011 * math.cos(a), mast_y + 0.048 * math.sin(a), mast_base_z - 0.02)
         for a in (math.tau * k / 12 for k in range(12))],
        [(0.009 * math.cos(a), mast_y - 0.015 + 0.040 * math.sin(a), mast_base_z + 0.18)
         for a in (math.tau * k / 12 for k in range(12))],
        [(0.006 * math.cos(a), mast_y - 0.032 + 0.026 * math.sin(a), mast_base_z + 0.36)
         for a in (math.tau * k / 12 for k in range(12))],
    ]
    hw_parts.append(loft("AntennaMast", mast_rings, exterior, mats["dark_ext"], cap_start=True, cap_end=True, split_angle_deg=44.0))
    hw_parts.append(cylinder("AntennaMastFoot", (0.0, mast_y, mast_base_z + 0.004), 0.042, 0.016,
                             exterior, mats["metal_strut"], axis=(0, 0, 1), vertices=12))
    # Aft dorsal IFF whip aerial (Y = -3.05) + ventral IFF whip under rear belly (Y = -3.85)
    _, wz = _surface_z(fuse_bvh, 0.0, -3.05, z_hi_fb=-0.06)
    hw_parts.append(cylinder_between("DorsalWhip", (0.0, -3.05, wz - 0.01), (0.0, -3.14, wz + 0.24),
                                     0.0045, exterior, mats["chrome"], vertices=6))
    vz, _ = _surface_z(fuse_bvh, 0.0, -3.85, z_lo_fb=-1.22)
    hw_parts.append(cylinder_between("VentralWhip", (0.0, -3.85, vz + 0.01), (0.0, -3.92, vz - 0.22),
                                     0.0045, exterior, mats["chrome"], vertices=6))

    # 5. Flush Machined Spine Fuel Filler Caps on cut-down rear deck (Y = -1.72, -2.42)
    for y_cap, rad in ((-1.72, 0.064), (-2.42, 0.050)):
        _, z_cap = _surface_z(fuse_bvh, 0.0, y_cap, z_hi_fb=0.04)
        hw_parts.append(cylinder(f"FuelCap_{y_cap:.2f}", (0.0, y_cap, z_cap + 0.003), rad, 0.010,
                                 exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=16))

    # 6. Port Outer Wing Retractable Landing Light + Wingtip Navigation Lights
    lz_l, _ = _surface_z(wing_bvh, -4.25, 1.05)
    hw_parts.append(cylinder("LandingLightBezel", (-4.25, 1.05, lz_l - 0.005), 0.095, 0.016,
                             exterior, mats["metal_hub"], axis=(0, 0, 1), vertices=16))
    hw_parts.append(cylinder("LandingLightLens", (-4.25, 1.05, lz_l - 0.010), 0.082, 0.010,
                             exterior, mats["glass_clear"], axis=(0, 0, 1), vertices=16))

    for side, sfx, lmat in ((-1.0, "L", mats["port_lens"]), (1.0, "R", mats["starboard_lens"])):
        tx = side * (SPAN_HALF - 0.045)
        ty = 1.24
        zlo, zhi = _surface_z(wing_bvh, side * (SPAN_HALF - 0.14), ty, z_lo_fb=-0.76, z_hi_fb=-0.68)
        tz = 0.5 * (zlo + zhi)
        hw_parts.append(cylinder(f"NavLightBezel{sfx}", (tx - side * 0.015, ty, tz), 0.024, 0.028,
                                 exterior, mats["metal_hub"], axis=(0, 1, 0), vertices=10))
        hw_parts.append(cylinder(f"NavLight{sfx}", (tx, ty + 0.01, tz), 0.021, 0.042,
                                 exterior, lmat, axis=(0, 1, 0), vertices=10))

    return af_parts, hw_parts


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag) via Cycles EMIT
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position (+20 m offset), Normal, and PartTag via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"}
        if not airframe_slots:
            continue
        copy = obj.copy()
        copy.data = obj.data.copy()
        copy.parent = None
        copy.matrix_world = obj.matrix_world.copy()
        copy.hide_render = False
        collection.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        drop = [f for f in bm.faces if f.material_index not in airframe_slots]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()

        if not copy.data.color_attributes.get("part_tag"):
            set_part_tag(copy, 1)
        copies.append(copy)

    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    proxy = bpy.context.view_layer.objects.active
    proxy.name = "SkinBakeProxy"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    scene = bpy.context.scene
    prev_engine = scene.render.engine
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.render.bake.margin = 14
    scene.render.bake.margin_type = "EXTEND"
    scene.render.bake.use_clear = True

    hidden_state = [(o, o.hide_render) for o in bpy.data.objects if o is not proxy]
    for o, _ in hidden_state:
        o.hide_render = True
    proxy.hide_render = False

    def run_emit_bake(mat_name: str, setup_fn, out_npy: str, channels: int = 3):
        mat = bpy.data.materials.new(mat_name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out_node = nodes.new("ShaderNodeOutputMaterial")
        emit = nodes.new("ShaderNodeEmission")
        links.new(emit.outputs["Emission"], out_node.inputs["Surface"])
        setup_fn(nodes, links, emit)

        img = bpy.data.images.new(f"Bake_{mat_name}", width=size, height=size, alpha=False, float_buffer=True)
        img.colorspace_settings.name = "Non-Color"
        tex_node = nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nodes.active = tex_node

        proxy.data.materials.clear()
        proxy.data.materials.append(mat)
        bpy.ops.object.select_all(action="DESELECT")
        proxy.select_set(True)
        bpy.context.view_layer.objects.active = proxy
        bpy.ops.object.bake(type="EMIT")

        buf = np.empty(size * size * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        arr = buf.reshape((size, size, 4))[::-1, :, :channels].copy()
        np.save(out_npy, arr)
        bpy.data.images.remove(img)
        bpy.data.materials.remove(mat)
        print(f"[p47d] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (20.0, 20.0, 20.0)
        links.new(geom.outputs["Position"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_nrm(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        scale = nodes.new("ShaderNodeVectorMath")
        scale.operation = "SCALE"
        scale.inputs["Scale"].default_value = 0.5
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (0.5, 0.5, 0.5)
        links.new(geom.outputs["Normal"], scale.inputs[0])
        links.new(scale.outputs["Vector"], add.inputs[0])
        links.new(add.outputs["Vector"], emit.inputs["Color"])

    def setup_tag(nodes, links, emit):
        attr = nodes.new("ShaderNodeAttribute")
        attr.attribute_name = "part_tag"
        links.new(attr.outputs["Color"], emit.inputs["Color"])

    run_emit_bake("BakePos", setup_pos, os.path.join(out_dir, "pos.npy"), channels=3)
    run_emit_bake("BakeNrm", setup_nrm, os.path.join(out_dir, "nrm.npy"), channels=3)
    run_emit_bake("BakeTag", setup_tag, os.path.join(out_dir, "tag.npy"), channels=2)

    for o, prev in hidden_state:
        o.hide_render = prev
    bpy.data.objects.remove(proxy, do_unlink=True)
    scene.render.engine = prev_engine


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = Path(__file__).resolve().parents[2]
    ref_glb = root / "art" / "reference-models" / "p47b-manilov" / "source" / "p47.glb"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract verified CC BY 4.0 manilov.ap geometry (zero third-party textures/materials)
    shapes = extract_manilov_shapes(str(ref_glb))

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(texture_dir, fast)

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    _, _, _, fuse_ref = build_and_slice_fuselage(shapes, mats, exterior)
    fuse_bvh = make_bvh([fuse_ref])

    # --- Wings, Flaps, Ailerons, Wheel Wells, Tailplanes, Elevators, Fin & Rudder ---
    wing_af, wing_hw = build_wings_and_empennage(shapes, mats, exterior)
    wing_bvh = make_bvh([o for o in wing_af if o.name.startswith("Wing")])

    # --- R-2800-59 18-cyl Radial Engine, Horse-Collar Cowling, Cowl Flaps & Turbo ---
    cowl_af, cowl_hw = build_engine_and_cowling(shapes, fuse_bvh, mats, exterior)

    # --- 4-Blade 3.71 m Curtiss Electric Paddle Propeller ---
    build_propeller(shapes, mats, exterior)

    # --- 8x .50-Cal M2 Browning Wing Guns, Pylons, Aerials, Pitot & Nav Lights ---
    det_af, det_hw = build_weapons_and_details(shapes, wing_bvh, fuse_bvh, mats, exterior)

    # Remove temporary fuselage reference
    bpy.data.objects.remove(fuse_ref, do_unlink=True)

    # --- Consolidate static airframe & hardware (strictly outside cockpit intrusion_box!) ---
    join_meshes("ExteriorStatic", wing_af + cowl_af + det_af, exterior)
    join_meshes("ExteriorHardware", wing_hw + cowl_hw + det_hw, exterior)

    # --- P-47D-25-RE Teardrop Bubble Canopy, Exterior Pilot & Fallback Cockpit ---
    build_p47d_canopy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Articulated Wide-Track Landing Gear ---
    build_landing_gear(shapes, mats, exterior)

    # --- Contract Empty ---
    empty("DamageSmokeAnchor", (0.0, 3.10, -0.62), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + fast UVs for hardware
    ext_objects = collection_objects(exterior)
    all_objects = ext_objects + collection_objects(cockpit)
    painted = textured_objects(ext_objects, "airframe")

    if not fast:
        for obj in painted:
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            ngons = [f for f in bm.faces if len(f.verts) > 4]
            if ngons:
                bmesh.ops.triangulate(bm, faces=ngons)
                bm.to_mesh(obj.data)
            bm.free()

        atlas_unwrap(painted, margin=0.0040)
        others = [obj for obj in all_objects if obj.type == "MESH" and obj not in painted]
        assign_fast_uvs(others)

        ao_path = str(texture_dir / "p47_camo_ao.png")
        cache_dir = os.path.expanduser("~/.cache/iron-skies/p47d-25-exterior-pbr/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)

        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_p47d_skin.py"),
                cache_dir,
                str(texture_dir),
            ],
            check=True,
        )

        if os.path.exists(ao_path):
            attach_occlusion(mats["airframe"], ao_path)
        for img in list(bpy.data.images):
            if img.filepath and os.path.exists(bpy.path.abspath(img.filepath)):
                try:
                    img.unpack(method="REMOVE")
                except RuntimeError:
                    pass
                img.reload()
                img.pack()
    else:
        assign_fast_uvs([obj for obj in all_objects if obj.type == "MESH"])

    for obj in all_objects:
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 4. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Republic P-47D-25-RE Thunderbolt"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = (
        "P-47D-25-RE 42-26641 (A8-K, 391st FS / 366th FG, 9th AF, Normandy, June 1944; "
        "CC BY 4.0 manilov.ap base mesh + Protected ADR-0015 skin)"
    )

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
    export_glb(glb_path, all_objects)

    total_tris = 0
    for obj in all_objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris:,} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
