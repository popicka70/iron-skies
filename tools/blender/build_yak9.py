"""Build the Yakovlev Yak-9D (`yak9`) photoreal exterior from the CC BY 4.0 Starpovich GLB.

Adapts `art/reference-models/yak9-starpovich/yak-9.glb` (Sketchfab `08ea8d09a2b943bead5814e1aa712684`,
CC BY 4.0) into the Iron Skies Wave 3 contract (+Y nose, +X starboard, +Z up, origin at CoG,
9.74 m span x 8.55 m length):
- Strips all third-party Sketchfab materials, embedded PNG textures, UVs, and empty nodes.
- Resets the root `Sketchfab_model` grounded pose transform and applies the exact right-handed
  rotation `(-x, -z, -y)` (det = +1, exact 0.0000 X symmetry, level flight datum), scaling to
  exact 9.74 m wingspan x 8.55 m length with CoG at `S_COG = 3.20 m` aft of spinner tip and
  thrust line at `THRUST_Z = +0.120 m`.
- Subdivides and refines the coarse 3.2k-face base airframe smoothly while keeping crisp panel
  edges, bisects seamless `FuselageFront`/`FuselageCenter`/`FuselageRear` with `DATA_TRANSFER`
  custom normals, and separates the pointed `Spinner` (`PropellerRoot`) + scaled 3.00 m
  VISh-105SV 3-blade `PropellerBlades` with hollow 20 mm ShVAK nose cannon muzzle.
- Builds exact plane-bisected `AileronL/R` and split `FlapL/R` via `hinged_surface.py`
  (`Pivot = Vec3F.Zero`, sealed wing coves, circular hinge noses) plus refined `ElevatorL/R`
  and slanted-sternpost `Rudder` with cylindrical hinge-nose fairings.
- Replaces raw low-poly canopy/cockpit shards with a clean, single-surface outward-normal
  Yak-9D framed canopy (`Canopy` fixed flat 64 mm armoured windscreen + quarter panes,
  sliding `CanopyHood` = `CanopyHoodGlass` + `CanopyHoodFrame`, fixed `RearCanopyGlass` +
  `RearCanopyFrame`) synced to `yak9_cockpit.glb`, plus `CanopyFrameLegacy` exterior VVS pilot.
- Refines the 12x Klimov M-105PF exhaust stubs, port cowling 12.7 mm UBS machine gun trough &
  muzzle, chin oil cooler & ventral water radiator grilles + articulated `RadiatorFlap`,
  circularized main wheels (`R = 0.325 m`, contact `z = -1.860 m`) + chrome oleos + `GearDoorsL/R`,
  and circularized tailwheel (`R = 0.150 m`, contact `z = -0.660 m`).
- Packs all painted airframe surfaces into a shared 4K UV atlas, bakes world pos/nrm/tag +
  Cycles AO, synthesizes 100% original 1944 VVS AMT-11/AMT-12/AMT-7 4K PBR textures via
  `build_yak9_skin.py` (Protected, ADR-0015), and exports `yak9_lod0.glb`.

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_yak9.py

Fast geometry-only test (skips 4K skin bake):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_yak9.py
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
SRC_GLB = os.path.join(ROOT, "art/reference-models/yak9-starpovich/yak-9.glb")
OUT_GLB = os.path.join(ROOT, "game/assets/aircraft/yak9/model/yak9_lod0.glb")
OUT_BLEND = os.path.join(ROOT, "art/aircraft/yak9/yak9.blend")
TEX_DIR = os.path.join(ROOT, "game/assets/aircraft/yak9/model/textures")
CACHE_DIR = os.path.expanduser("~/.cache/iron-skies/agy-yak9/skin_bake")
SKIN_SCRIPT = os.path.join(ROOT, "tools/blender/build_yak9_skin.py")

# ---------------------------------------------------------------------------
# Authoritative Yak-9D dimensions & shared exterior/cockpit frame constants
# ---------------------------------------------------------------------------
SPAN = 9.740
LENGTH = 8.550
S_COG = 3.200         # Spinner tip sits at Y = +3.200 m; rudder TE at Y = -5.350 m
THRUST_Z = 0.120      # Engine thrust axis / spinner centerline Z in Blender frame
SPINNER_SPLIT_Y = 2.695
PROP_RADIUS_M = 1.500 # VISh-105SV 3.00 m diameter 3-blade propeller

# Fuselage slice planes enclosing the entire cockpit opening cleanly
FUSELAGE_CUT_FRONT_Y = 0.275
FUSELAGE_CUT_REAR_Y = -1.345

# Static runway wheel contacts (must match game/assets/aircraft/yak9/aircraft.json!)
# Main wheel: R = 0.325 m (650 mm dia), bottom Z = -1.860 m -> center Z = -1.535 m
# Tail wheel: R = 0.150 m (300 mm dia), bottom Z = -0.660 m -> center Z = -0.510 m
MAIN_WHEEL_RADIUS = 0.325
MAIN_WHEEL_GROUND_Z = -1.860
TAIL_WHEEL_RADIUS = 0.150
TAIL_WHEEL_GROUND_Z = -0.660

# Tail control surface hinge lines (measured in canonical frame)
ELEV_HINGE_Y = -4.505
ELEV_HINGE_Z = 0.340

# Canopy geometry contract (shared verbatim with build_yak9_cockpit.py!)
# Pilot eye datum: Blender (0.0, -0.400, +0.720) -> Godot (0.0, 0.720, +0.400)
# Single full-height flat raked 64 mm armoured windscreen from cowl crown up to front bow:
#   bottom: y = +0.265, z = +0.548, x = +-0.180
#   top   : y = -0.040, z = +0.855, x = +-0.140  -> rake = atan2(0.305, 0.307) = 44.8 deg!
CANOPY_WS_FOOT_Y = 0.265
CANOPY_WS_BOW_Y = -0.040
CANOPY_HOOD_REAR_Y = -0.700
CANOPY_REAR_END_Y = -1.320
CANOPY_SILL_Z_FRONT = 0.548
CANOPY_SILL_Z_MID = 0.518
CANOPY_SILL_Z_REAR = 0.558
CANOPY_ARMOUR_BOT_X = 0.180
CANOPY_ARMOUR_TOP_X = 0.140
CANOPY_ARMOUR_BOT_Z = 0.548
CANOPY_ARMOUR_TOP_Z = 0.855
CANOPY_CROWN_Z = 0.865


def canopy_sill_z(y: float) -> float:
    """Smooth Yak-9D cockpit sill height Z along Y in [-1.320, +0.265]."""
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_FRONT - CANOPY_SILL_Z_MID) * (t * t)
    if y >= CANOPY_HOOD_REAR_Y:
        return CANOPY_SILL_Z_MID
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return CANOPY_SILL_Z_MID + (CANOPY_SILL_Z_REAR - CANOPY_SILL_Z_MID) * (t * t)


def canopy_half_width(y: float) -> float:
    """Yak-9D canopy sill half-width X along Y in [-1.320, +0.265]."""
    if y >= CANOPY_WS_BOW_Y:
        t = max(0.0, min(1.0, (y - CANOPY_WS_BOW_Y) / (CANOPY_WS_FOOT_Y - CANOPY_WS_BOW_Y)))
        return 0.342 - 0.042 * (t ** 1.6)
    if y >= CANOPY_HOOD_REAR_Y:
        t = (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)
        return 0.342 + 0.008 * math.sin(math.pi * t) - 0.006 * t
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    return 0.336 * (1.0 - 0.45 * (t ** 1.45))


def canopy_crown_z(y: float) -> float:
    """Yak-9D canopy roof crown height Z along Y in [-1.320, -0.040]."""
    if y >= CANOPY_HOOD_REAR_Y:
        t = max(0.0, min(1.0, (CANOPY_WS_BOW_Y - y) / (CANOPY_WS_BOW_Y - CANOPY_HOOD_REAR_Y)))
        return CANOPY_ARMOUR_TOP_Z + (CANOPY_CROWN_Z - CANOPY_ARMOUR_TOP_Z) * math.sin(math.pi * t)
    t = max(0.0, min(1.0, (CANOPY_HOOD_REAR_Y - y) / (CANOPY_HOOD_REAR_Y - CANOPY_REAR_END_Y)))
    # Smooth teardrop taper into cut-down Yak-9D rear deck (z=0.592 at y=-1.320)
    return CANOPY_ARMOUR_TOP_Z - (CANOPY_ARMOUR_TOP_Z - 0.592) * (t ** 1.55)


def canopy_arch_points(y: float, n_pts: int = 19) -> list[Vector]:
    """Open arch polyline from port sill (-X) over roof crown to starboard sill (+X).

    Flat sloped cheeks transitioning via rounded upper shoulders into a gently arched crown,
    matching the iconic Yak-9D blown/tapered glasshouse cross-section.
    """
    hw = canopy_half_width(y)
    z0 = canopy_sill_z(y)
    zt = canopy_crown_z(y)
    h = max(0.04, zt - z0)
    # Taper top shoulder inward so front windscreen top (x=+-0.140) matches the bow smoothly!
    top_ratio = CANOPY_ARMOUR_TOP_X / 0.342 if y >= CANOPY_HOOD_REAR_Y else (CANOPY_ARMOUR_TOP_X / 0.342) * 0.96
    pts: list[Vector] = []
    for i in range(n_pts):
        u = -1.0 + 2.0 * i / (n_pts - 1)  # -1 = port sill, 0 = crown, +1 = stbd sill
        au = abs(u)
        if au <= 0.40:
            # Crown arc
            s = u / 0.40
            x = s * (hw * top_ratio)
            z = zt - 0.014 * (s * s) * (h / 0.34)
        else:
            # Side cheek from shoulder (au=0.40) down to sill (au=1.0)
            s = (au - 0.40) / 0.60  # 0 at shoulder, 1 at sill
            # Smooth rounded shoulder blending into slightly convex side glass
            x_sh = hw * top_ratio
            z_sh = zt - 0.014 * (h / 0.34)
            cx = x_sh + (hw - x_sh) * (s ** 0.72)
            cz = z_sh - (z_sh - z0) * (s ** 1.35)
            x = math.copysign(cx, u)
            z = cz
        pts.append(Vector((x, y, z)))
    return pts


# ---------------------------------------------------------------------------
# Mesh & geometry helpers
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


def ensure_outward_normals(o: bpy.types.Object) -> None:
    """Enforce consistent outward winding on a closed or nearly-closed mesh."""
    if o.type != "MESH" or len(o.data.polygons) < 4:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def crease_and_subsurf(o: bpy.types.Object, levels: int = 1, angle_deg: float = 38.0) -> None:
    if len(o.data.polygons) < 4:
        return
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    crease_layer = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    thresh = math.radians(angle_deg)
    for e in bm.edges:
        if e.is_boundary or len(e.link_faces) != 2:
            e[crease_layer] = 1.0
        elif e.calc_face_angle(0.0) > thresh:
            e[crease_layer] = 1.0
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()
    mod = o.modifiers.new("Subsurf", "SUBSURF")
    mod.levels = levels
    mod.render_levels = levels
    mod.use_limit_surface = False
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=mod.name)
    set_smooth_shading(o)


def triangulate_ngons(obj: bpy.types.Object) -> None:
    """Triangulate only faces with >4 vertices so glTF MikkTSpace tangents export with zero warnings."""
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


def bisect_plane_keep(
    src: bpy.types.Object,
    name: str,
    planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    collection: bpy.types.Collection,
    keep_normals_from: bpy.types.Object | None = None,
    fill_cut: bool = False,
) -> bpy.types.Object:
    """Exact geometric plane bisection keeping the positive half-space of every (co, no) plane."""
    dup = duplicate_mesh(src, name, collection)
    mw = dup.matrix_world.copy()
    mwi = mw.inverted()
    bm = bmesh.new()
    bm.from_mesh(dup.data)
    bm.transform(mw)
    for pco, pno in planes:
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=pco,
            plane_no=pno,
            clear_inner=True,
            use_snap_center=False,
        )
        if fill_cut:
            bedges = [e for e in bm.edges if e.is_boundary]
            if bedges:
                bmesh.ops.holes_fill(bm, edges=bedges, sides=0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    ngons = [f for f in bm.faces if len(f.verts) > 4]
    if ngons:
        bmesh.ops.triangulate(bm, faces=ngons)
    bm.transform(mwi)
    bm.to_mesh(dup.data)
    bm.free()
    dup.data.update()
    if keep_normals_from is not None and len(dup.data.polygons) > 0:
        mod = dup.modifiers.new("SmoothSeam", "DATA_TRANSFER")
        mod.object = keep_normals_from
        mod.use_loop_data = True
        mod.data_types_loops = {"CUSTOM_NORMAL"}
        mod.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return dup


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
    """Append a capped circular cylinder along [p0, p1] so tail hinges never gap when deflected."""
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
    """Build a single-surface open quad grid with verified outward face normals (never closed loft)."""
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


def build_yak_wheel(
    suffix: str,
    sign: float,
    center: Vector,
    r_outer: float,
    half_w: float,
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Build procedural Yak-9D rubber tyre (650x200 mm) and stamped Soviet dished wheel hub."""
    r_rim = r_outer * 0.495
    tread_g = 0.0055
    prof = [
        (-half_w * 0.72, r_rim),
        (-half_w * 0.90, r_rim + 0.018),
        (-half_w * 0.99, r_rim + 0.060),
        (-half_w * 0.96, r_outer - 0.042),
        (-half_w * 0.76, r_outer - 0.012),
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
        (half_w * 0.76, r_outer - 0.012),
        (half_w * 0.96, r_outer - 0.042),
        (half_w * 0.99, r_rim + 0.060),
        (half_w * 0.90, r_rim + 0.018),
        (half_w * 0.72, r_rim),
    ]
    n_rad = 32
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

    # Soviet green-painted stamped hub disc + recessed brake drum + central axle nut + 6 lug bolts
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
                 r_rim * 0.28, 0.036, collection, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=16)
    )
    for k in range(6):
        a = math.tau * k / 6.0
        p0 = center + Vector((sign * (half_w * 0.55), r_rim * 0.52 * math.cos(a), r_rim * 0.52 * math.sin(a)))
        hub_parts.append(cylinder(f"GearLug_{suffix}_{k}", p0, 0.011, 0.018, collection, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=8))
    hub_obj = join_objects(hub_parts, f"GearHubMesh{suffix}", collection)
    return tyre_obj, hub_obj


def build_yak9_canopy(
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Build clean single-surface Yak-9D exterior canopy glass & framing aligned to yak9_cockpit.glb.

    Returns (canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame).
    """
    outward_ref = Vector((0.0, -0.40, 0.42))

    # 1. Fixed front windscreen glazing (`Canopy`):
    #    - Flat raked 64 mm front armoured glass pane (bottom y=+0.265 z=0.548 -> top y=-0.040 z=0.855)
    #    - Smooth curved left & right quarter panes wrapping from armour posts back to front bow
    bow_pts = canopy_arch_points(CANOPY_WS_BOW_Y, 19)
    # Bow points 0..5 = port side (sill -> upper port corner), 6..12 = crown, 13..18 = stbd side
    # Wait: compute exact armour top corners on bow_pts (x = +-CANOPY_ARMOUR_TOP_X)
    # In canopy_arch_points(19): i=0 (-1.0) -> i=6 (-0.333), i=9 (0.0), i=12 (+0.333) -> i=18 (+1.0)
    # Indices i=5 (u=-0.444) and i=13 (u=+0.444) sit right near the shoulder!
    # Let us use exact flat trapezoid corners for the armoured windscreen so interior ArmourPane
    # matches exterior Canopy to < 0.5 mm!
    arm_bl = Vector((-CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_br = Vector((+CANOPY_ARMOUR_BOT_X, CANOPY_WS_FOOT_Y, CANOPY_ARMOUR_BOT_Z))
    arm_tl = Vector((-CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))
    arm_tr = Vector((+CANOPY_ARMOUR_TOP_X, CANOPY_WS_BOW_Y, CANOPY_ARMOUR_TOP_Z))

    # Flat armoured front pane (verified outward normal (+Y, +Z))
    ws_verts = [tuple(arm_bl), tuple(arm_br), tuple(arm_tr), tuple(arm_tl)]
    n_arm = (arm_br - arm_bl).cross(arm_tr - arm_bl)
    ws_faces = [(0, 1, 2, 3)] if n_arm.y > 0 else [(0, 3, 2, 1)]
    ws_front = mesh_object("WsArmourFront", ws_verts, ws_faces, collection, mats["glass"], smooth=False)

    # Curved port & starboard quarter panes connecting front armour post -> front bow side
    # Quarter sill runs from (sign * 0.180, +0.265, 0.548) out to (sign * 0.342, -0.040, 0.518)
    quarter_objs: list[bpy.types.Object] = [ws_front]
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        n_v = 7
        n_h = 5
        grid: list[list[Vector]] = []
        for ih in range(n_h):
            th = ih / (n_h - 1)  # 0 = armour post, 1 = front bow
            # Sill curve from armour bottom corner to bow sill corner
            sill_x = sign * (CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * (th ** 0.70))
            sill_y = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sill_z = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            # Top edge runs from armour top corner along slight curve to bow shoulder
            top_x = sign * CANOPY_ARMOUR_TOP_X
            top_y = CANOPY_WS_BOW_Y
            top_z = CANOPY_ARMOUR_TOP_Z
            # Along the armour post (th=0), line goes straight from arm_b to arm_t
            # Along the front bow (th=1), curve follows the side arch from sill to shoulder
            col_pts: list[Vector] = []
            for iv in range(n_v):
                tv = iv / (n_v - 1)  # 0 = sill, 1 = top
                # Straight post at th=0, bowed side at th=1
                bulge = math.sin(math.pi * tv) * 0.024 * th
                px = sill_x + (top_x - sill_x) * (tv ** 1.25) + sign * bulge
                py = sill_y + (top_y - sill_y) * tv
                pz = sill_z + (top_z - sill_z) * tv
                col_pts.append(Vector((px, py, pz)))
            grid.append(col_pts)
        quarter_objs.append(
            open_surface_grid(f"WsQuarter{sfx}", grid, collection, mats["glass"], outward_ref, smooth=True)
        )
    canopy_ws_glass = join_objects(quarter_objs, "Canopy", collection)

    # 2. Sliding hood glass (`CanopyHoodGlass`, y in [-0.700, -0.040], single-surface outward)
    hood_ys = [CANOPY_WS_BOW_Y + (CANOPY_HOOD_REAR_Y - CANOPY_WS_BOW_Y) * k / 10.0 for k in range(11)]
    hood_rings = [canopy_arch_points(y, 19) for y in hood_ys]
    hood_glass = open_surface_grid("CanopyHoodGlass", hood_rings, collection, mats["glass"], outward_ref, smooth=True)

    # 3. Fixed rear teardrop glazing (`RearCanopyGlass`, y in [-1.320, -0.700], single-surface outward)
    rear_ys = [CANOPY_HOOD_REAR_Y + (CANOPY_REAR_END_Y - CANOPY_HOOD_REAR_Y) * k / 10.0 for k in range(11)]
    rear_rings = [canopy_arch_points(y, 19) for y in rear_ys]
    rear_glass = open_surface_grid("RearCanopyGlass", rear_rings, collection, mats["glass"], outward_ref, smooth=True)

    # 4. Crisp exterior canopy frame bars (painted airframe camo, tag == 4)
    ws_frame_parts: list[bpy.types.Object] = []
    # Front windscreen bow arch
    ws_frame_parts.append(tube_from_points("WsBowArch", [tuple(p) for p in bow_pts], 0.013, collection, mats["airframe"], resolution=2))
    # Armour pane perimeter posts (left, right, top, bottom)
    ws_frame_parts.append(cylinder_between("WsArmPostL", arm_bl, arm_tl, 0.013, collection, mats["airframe"], vertices=10))
    ws_frame_parts.append(cylinder_between("WsArmPostR", arm_br, arm_tr, 0.013, collection, mats["airframe"], vertices=10))
    ws_frame_parts.append(cylinder_between("WsArmTop", arm_tl, arm_tr, 0.012, collection, mats["airframe"], vertices=10))
    ws_frame_parts.append(cylinder_between("WsArmBot", arm_bl, arm_br, 0.014, collection, mats["airframe"], vertices=10))
    # Quarter sill rails (left & right)
    for sign, sfx in ((-1.0, "L"), (+1.0, "R")):
        sill_pts = []
        for k in range(7):
            th = k / 6.0
            sx = sign * (CANOPY_ARMOUR_BOT_X + (0.342 - CANOPY_ARMOUR_BOT_X) * (th ** 0.70))
            sy = CANOPY_WS_FOOT_Y + (CANOPY_WS_BOW_Y - CANOPY_WS_FOOT_Y) * th
            sz = CANOPY_ARMOUR_BOT_Z + (CANOPY_SILL_Z_MID - CANOPY_ARMOUR_BOT_Z) * (th ** 0.85)
            sill_pts.append((sx, sy, sz))
        ws_frame_parts.append(tube_from_points(f"WsQuarterSill{sfx}", sill_pts, 0.014, collection, mats["airframe"], resolution=2))
    ws_frame = join_objects(ws_frame_parts, "WindscreenFrame", collection)

    # Sliding hood frame: front arch, rear arch, sill slide rails, upper side stringers (authentic Yak-9D!)
    hood_frame_parts: list[bpy.types.Object] = []
    hood_frame_parts.append(tube_from_points("HoodArchFront", [tuple(p) for p in canopy_arch_points(CANOPY_WS_BOW_Y - 0.008, 19)], 0.012, collection, mats["airframe"], resolution=2))
    hood_frame_parts.append(tube_from_points("HoodArchRear", [tuple(p) for p in canopy_arch_points(CANOPY_HOOD_REAR_Y, 19)], 0.013, collection, mats["airframe"], resolution=2))
    for idx_s, sfx in ((0, "SillL"), (18, "SillR"), (5, "UpperL"), (13, "UpperR")):
        rad = 0.013 if "Sill" in sfx else 0.0085
        pts_rail = [tuple(r[idx_s]) for r in hood_rings]
        hood_frame_parts.append(tube_from_points(f"HoodRail{sfx}", pts_rail, rad, collection, mats["airframe"], resolution=2))
    hood_frame = join_objects(hood_frame_parts, "CanopyHoodFrame", collection)

    # Fixed rear canopy frame: front seam arch, aft teardrop perimeter collar, upper side stringers
    rear_frame_parts: list[bpy.types.Object] = []
    rear_frame_parts.append(tube_from_points("RearArchMid", [tuple(p) for p in canopy_arch_points(-1.010, 19)], 0.010, collection, mats["airframe"], resolution=2))
    rear_frame_parts.append(tube_from_points("RearArchEnd", [tuple(p) for p in canopy_arch_points(CANOPY_REAR_END_Y, 19)], 0.012, collection, mats["airframe"], resolution=2))
    for idx_s, sfx in ((0, "SillL"), (18, "SillR"), (5, "UpperL"), (13, "UpperR")):
        rad = 0.013 if "Sill" in sfx else 0.008
        pts_rail = [tuple(r[idx_s]) for r in rear_rings]
        rear_frame_parts.append(tube_from_points(f"RearRail{sfx}", pts_rail, rad, collection, mats["airframe"], resolution=2))
    rear_frame = join_objects(rear_frame_parts, "RearCanopyFrame", collection)

    return canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    collection: bpy.types.Collection,
) -> bpy.types.Object:
    """Exterior-visible Yak-9D cockpit tub, armoured seat, 64 mm rear armour glass, PBP-1A sight & VVS pilot."""
    parts = [
        # Interior tub tucked strictly inside FuselageCenter (|X| <= 0.27, Y in [-1.20, +0.20], Z <= 0.50)
        box("ExtCockpitFloor", (0.0, -0.35, 0.02), (0.46, 1.10, 0.03), collection, mats["interior"]),
        box("ExtCockpitWallL", (-0.25, -0.35, 0.27), (0.03, 1.10, 0.48), collection, mats["interior"]),
        box("ExtCockpitWallR", (0.25, -0.35, 0.27), (0.03, 1.10, 0.48), collection, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.78, 0.30), (0.46, 0.04, 0.54), collection, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.18, 0.28), (0.46, 0.04, 0.46), collection, mats["interior"]),
        box("ExtCoaming", (0.0, 0.14, 0.52), (0.40, 0.16, 0.04), collection, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtPanel", (0.0, 0.08, 0.38), (0.42, 0.04, 0.28), collection, mats["cockpit_dark"],
            rotation=(math.radians(-6.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.45, 0.14), (0.34, 0.30, 0.04), collection, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.60, 0.38), (0.34, 0.035, 0.44), collection, mats["interior"],
            rotation=(math.radians(8.0), 0.0, 0.0)),
        # Iconic Yak-9D 8 mm steel backplate + 64 mm rear bulletproof headrest glass block
        box("ExtSeatArmour", (0.0, -0.64, 0.46), (0.34, 0.020, 0.44), collection, mats["cockpit_dark"]),
        box("ExtRearArmourGlass", (0.0, -0.66, 0.72), (0.26, 0.055, 0.17), collection, mats["glass"],
            rotation=(math.radians(-12.0), 0.0, 0.0)),
        # PBP-1A reflector sight
        box("ExtSightBase", (0.0, 0.05, 0.59), (0.07, 0.09, 0.055), collection, mats["cockpit_dark"]),
        box("ExtSightGlass", (0.0, 0.02, 0.66), (0.075, 0.008, 0.068), collection, mats["glass"],
            rotation=(math.radians(40.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.10, 0.04), (0.0, -0.14, 0.36), 0.016, collection, mats["cockpit_dark"], vertices=10),
    ]
    # Seated 1944 VVS fighter pilot (helmet crown Z=0.790 safely below hood roof 0.865)
    parts.append(tube_from_points("PilotTorso", [
        (0.0, -0.46, 0.18), (0.0, -0.47, 0.36), (0.0, -0.48, 0.52),
    ], 0.115, collection, mats["pilot_suit"], resolution=1))
    parts.append(box("PilotShoulders", (0.0, -0.48, 0.51), (0.30, 0.13, 0.09), collection, mats["pilot_suit"]))
    for s in (-1.0, 1.0):
        parts.append(box(f"PilotHarness_{s:+.0f}", (s * 0.072, -0.39, 0.41),
                         (0.028, 0.018, 0.25), collection, mats["harness"], rotation=(math.radians(-6.0), 0.0, 0.0)))
        parts.append(cylinder_between(f"PilotThigh_{s:+.0f}", (s * 0.084, -0.42, 0.18),
                                      (s * 0.090, -0.18, 0.16), 0.050, collection, mats["pilot_suit"], vertices=10))
        parts.append(cylinder_between(f"PilotShin_{s:+.0f}", (s * 0.090, -0.18, 0.16),
                                      (s * 0.090, 0.04, 0.08), 0.040, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Up", (0.14, -0.46, 0.50), (0.12, -0.30, 0.36), 0.036, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmR_Lo", (0.12, -0.30, 0.36), (0.02, -0.14, 0.36), 0.030, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Up", (-0.14, -0.46, 0.50), (-0.19, -0.28, 0.37), 0.036, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder_between("PilotArmL_Lo", (-0.19, -0.28, 0.37), (-0.19, -0.06, 0.40), 0.030, collection, mats["pilot_suit"], vertices=10))
    parts.append(cylinder("PilotNeck", (0.0, -0.46, 0.60), 0.044, 0.050, collection, mats["pilot_skin"], axis=(0.0, 0.0, 1.0), vertices=12))
    head_rings = []
    for hz, rx, ry in (
        (0.618, 0.062, 0.072), (0.658, 0.084, 0.094), (0.704, 0.088, 0.100),
        (0.748, 0.078, 0.090), (0.778, 0.048, 0.058), (0.790, 0.016, 0.020),
    ):
        head_rings.append([(rx * math.cos(a), -0.42 + ry * math.sin(a), hz)
                           for a in (math.tau * i / 16 for i in range(16))])
    parts.append(loft("PilotHelmet", head_rings, collection, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    for s in (-1.0, 1.0):
        parts.append(cylinder(f"PilotGoggle_{s:+.0f}", (s * 0.026, -0.33, 0.720),
                              0.018, 0.018, collection, mats["cockpit_dark"], axis=(0.0, 1.0, 0.0), vertices=12))
    out = join_objects(parts, "CanopyFrameLegacy", collection)
    uv_unwrap_all([out])
    return out


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST") == "1"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # 1. Strip ALL third-party materials, images, textures, UVs, and empty nodes (ADR-0015)
    raw_meshes = [o for o in list(bpy.data.objects) if o.type == "MESH"]
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img)

    glass_raw: list[bpy.types.Object] = []
    solid_raw: list[bpy.types.Object] = []
    for o in raw_meshes:
        mnames = {m.name.upper() for m in o.data.materials if m}
        o.data.materials.clear()
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[-1])
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
        if any("GLASS" in m for m in mnames):
            glass_raw.append(o)
        else:
            solid_raw.append(o)
    for m in list(bpy.data.materials):
        bpy.data.materials.remove(m)

    # 2. Pure right-handed rotation from Starpovich raw mesh space into Iron Skies frame:
    #    raw (x, y, z) -> (-x, -z, -y) [det = +1.0, 0.0000 X symmetry, level flight datum]
    ROT = Matrix((
        (-1.0,  0.0,  0.0, 0.0),
        ( 0.0,  0.0, -1.0, 0.0),
        ( 0.0, -1.0,  0.0, 0.0),
        ( 0.0,  0.0,  0.0, 1.0),
    ))
    all_rot = [ROT @ v.co for o in raw_meshes for v in o.data.vertices]
    mn_r = Vector((min(p.x for p in all_rot), min(p.y for p in all_rot), min(p.z for p in all_rot)))
    mx_r = Vector((max(p.x for p in all_rot), max(p.y for p in all_rot), max(p.z for p in all_rot)))
    sx = SPAN / (mx_r.x - mn_r.x)
    sy = LENGTH / (mx_r.y - mn_r.y)
    sz = sx
    # Nose tip (mx_r.y) -> Y = +S_COG (+3.200 m), thrust axis (z=0 in raw) -> Z = +THRUST_Z (+0.120 m)
    xform = (
        Matrix.Translation((0.0, S_COG, THRUST_Z))
        @ Matrix.Diagonal((sx, sy, sz, 1.0))
        @ Matrix.Translation((0.0, -mx_r.y, 0.0))
        @ ROT
    )
    for o in raw_meshes:
        o.data.transform(xform)
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        set_smooth_shading(o)

    # 3. Separate into loose islands for exact part classification
    for o in glass_raw + solid_raw:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.mesh.separate(type="LOOSE")

    all_glass_isl = [o for o in bpy.data.objects if o.type == "MESH" and (o in glass_raw or o.name.startswith("Object_2"))]
    all_solid_isl = [o for o in bpy.data.objects if o.type == "MESH" and o not in all_glass_isl]

    scene = bpy.context.scene
    col_ext = bpy.data.collections.new("Exterior")
    col_cock = bpy.data.collections.new("Cockpit")
    scene.collection.children.link(col_ext)
    scene.collection.children.link(col_cock)

    mats = create_common_materials(TEX_DIR, "yak9", load_airframe=False)
    mats["hub_green"] = material("hub_green", (0.065, 0.115, 0.055), roughness=0.46, metallic=0.22)
    mats["tip_white"] = material("tip_white", (0.76, 0.76, 0.72), roughness=0.45, metallic=0.05)
    mats["interior"] = material("interior", (0.14, 0.165, 0.185), roughness=0.72, metallic=0.10)  # Soviet A-14 grey-blue interior
    mats["leather"] = material("leather", (0.072, 0.032, 0.018), roughness=0.64, metallic=0.02)
    mats["harness"] = material("harness", (0.24, 0.21, 0.13), roughness=0.88, metallic=0.0)
    mats["pilot_suit"] = material("pilot_suit", (0.125, 0.115, 0.068), roughness=0.86, metallic=0.0)  # VVS khaki tunic
    mats["pilot_skin"] = material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0)
    # Realistic dark glossy ruby/emerald glass wingtip nav lenses (not bright neon matte blobs)
    mats["port_lens"] = material("port_lens", (0.34, 0.025, 0.020), roughness=0.14, metallic=0.05)
    mats["starboard_lens"] = material("starboard_lens", (0.020, 0.24, 0.065), roughness=0.14, metallic=0.05)

    # Separate wingtip nav lenses from discarded raw canopy glass
    nav_lens_l: list[bpy.types.Object] = []
    nav_lens_r: list[bpy.types.Object] = []
    for o in all_glass_isl:
        c = obj_center(o)
        if c.x < -4.0:
            nav_lens_l.append(o)
        elif c.x > 4.0:
            nav_lens_r.append(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)

    # Classify every solid loose island
    main_body = max(all_solid_isl, key=lambda o: len(o.data.polygons))

    blade_parts: list[bpy.types.Object] = []
    exhaust_parts: list[bpy.types.Object] = []
    wheel_l, wheel_r = [], []
    door_outer_l, door_outer_r = [], []
    door_inner_l, door_inner_r = [], []
    strut_l, strut_r = [], []
    tailwheel_parts, tailfork_parts, taildoor_parts = [], [], []
    rudder_parts: list[bpy.types.Object] = []
    tail_lens_parts: list[bpy.types.Object] = []
    elev_l_parts, elev_r_parts = [], []
    radiator_flap_parts: list[bpy.types.Object] = []
    rad_core_parts: list[bpy.types.Object] = []
    pitot_parts: list[bpy.types.Object] = []
    mast_parts: list[bpy.types.Object] = []
    ubs_parts: list[bpy.types.Object] = []
    shvak_parts: list[bpy.types.Object] = []
    misc_airframe: list[bpy.types.Object] = []
    dropped_cockpit = 0
    dropped_ail_horns = 0

    for o in all_solid_isl:
        if o is main_body:
            continue
        mn, mx = obj_bbox(o)
        c = (mn + mx) * 0.5
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        nf = len(o.data.polygons)

        # 1. ShVAK nose cannon tip muzzle (y > 3.10)
        if mn.y > 3.10 and abs(c.x) < 0.06:
            shvak_parts.append(o)

        # 2. 3x VISh-105SV propeller blades (y in [2.65, 3.05], radial extent > 0.45 m)
        elif 2.65 < c.y < 3.05 and (dx > 0.40 or dz > 0.40):
            blade_parts.append(o)

        # 3. 12x Klimov M-105PF exhaust stubs (6 per side)
        elif 0.34 < abs(c.x) < 0.56 and 0.95 < c.y < 2.05 and 0.06 < c.z < 0.24 and dy < 0.25 and dx < 0.25:
            exhaust_parts.append(o)

        # 4. Port 12.7 mm UBS cowling gun muzzle
        elif -0.22 < c.x < -0.10 and 1.80 < c.y < 2.15 and 0.38 < c.z < 0.52 and dx < 0.08:
            ubs_parts.append(o)

        # 5. Rudder & tail navigation light
        elif abs(c.x) < 0.12 and mn.y < -4.85 and dz > 0.80:
            rudder_parts.append(o)
        elif abs(c.x) < 0.06 and c.y < -5.20 and 0.10 < c.z < 0.45 and dz < 0.15:
            tail_lens_parts.append(o)

        # 6. Elevators L/R
        elif abs(c.x) > 0.04 and -5.05 < mn.y and mx.y < -4.35 and 0.20 < c.z < 0.50 and dx > 0.80:
            (elev_l_parts if c.x < 0 else elev_r_parts).append(o)

        # 7. Tailwheel tyre, fork, strut, and tailwheel bay doors
        elif abs(c.x) < 0.16 and -4.75 < c.y < -3.70 and mx.z < -0.05:
            if -4.28 < mn.y and mx.y < -3.82 and dz > 0.24 and dy > 0.24:
                tailwheel_parts.append(o)
            elif abs(c.x) > 0.04 and dy > 0.30 and dz < 0.20:
                taildoor_parts.append(o)
            else:
                tailfork_parts.append(o)

        # 8. Main landing gear: wheels, outer fairing doors, inner wheel-well doors, struts/linkages
        elif 0.25 < abs(c.x) < 1.85 and 0.10 < c.y < 1.15 and mx.z < -0.30:
            is_wheel = (1.32 < abs(c.x) < 1.66 and mn.z < -1.70 and dy > 0.40 and dz > 0.40)
            is_outer_door = (abs(c.x) > 1.64 and dz > 0.70 and dy > 0.40)
            is_inner_door = (0.30 < abs(c.x) < 0.56 and dz > 0.25 and dy > 0.40)
            if is_wheel:
                (wheel_l if c.x < 0 else wheel_r).append(o)
            elif is_outer_door:
                (door_outer_l if c.x < 0 else door_outer_r).append(o)
            elif is_inner_door:
                (door_inner_l if c.x < 0 else door_inner_r).append(o)
            else:
                (strut_l if c.x < 0 else strut_r).append(o)

        # 9. Ventral water radiator exit flap & radiator honeycomb cores
        elif abs(c.x) < 0.35 and -1.25 < c.y < -0.85 and mx.z < -0.62 and dy > 0.15:
            radiator_flap_parts.append(o)
        elif abs(c.x) < 0.36 and (
            (-0.92 < c.y < -0.05 and mx.z < -0.58 and dy < 0.10)
            or (1.50 < c.y < 2.25 and mx.z < -0.40 and dy < 0.10)
        ):
            rad_core_parts.append(o)

        # 10. Port wing pitot tube
        elif c.x < -3.20 and 0.50 < c.y < 1.50 and dz < 0.20:
            pitot_parts.append(o)

        # 11. Slanted dorsal radio mast & antenna base
        elif abs(c.x) < 0.06 and -3.20 < c.y < -2.55 and mn.z > 0.45:
            mast_parts.append(o)

        # 12. Raw aileron hinge balance stubs (replaced cleanly on AileronL/R after hinged_surface)
        elif abs(c.x) > 2.75 and -0.90 < c.y < -0.15 and mx.z < -0.08 and dx < 0.15:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_ail_horns += 1

        # 13. STRIP ALL raw third-party cockpit interior & canopy frame islands!
        elif abs(mn.x) < 0.42 and abs(mx.x) < 0.42 and -1.55 < mn.y and mx.y < 0.38 and mn.z > -0.10:
            bpy.data.objects.remove(o, do_unlink=True)
            dropped_cockpit += 1

        else:
            misc_airframe.append(o)

    print(
        f"[yak9] classified: blades={len(blade_parts)} exh={len(exhaust_parts)} "
        f"whL={len(wheel_l)} whR={len(wheel_r)} doorOut={len(door_outer_l)}/{len(door_outer_r)} "
        f"doorIn={len(door_inner_l)}/{len(door_inner_r)} strut={len(strut_l)}/{len(strut_r)} "
        f"tw={len(tailwheel_parts)}/{len(tailfork_parts)}/{len(taildoor_parts)} "
        f"rud={len(rudder_parts)} elev={len(elev_l_parts)}/{len(elev_r_parts)} "
        f"radFlap={len(radiator_flap_parts)} radCore={len(rad_core_parts)} "
        f"pitot={len(pitot_parts)} mast={len(mast_parts)} ubs={len(ubs_parts)} "
        f"shvak={len(shvak_parts)} misc={len(misc_airframe)} "
        f"dropped_cockpit={dropped_cockpit} dropped_ail_horns={dropped_ail_horns}"
    )

    # 4. Refine main airframe body smoothly & split into Spinner, FuselageFront/Center/Rear, Fin, Wings
    main_body.name = "MainBodyTmp"
    for c in list(main_body.users_collection):
        c.objects.unlink(main_body)
    col_ext.objects.link(main_body)
    crease_and_subsurf(main_body, levels=1, angle_deg=38.0)

    # Exact Spinner separation at SPINNER_SPLIT_Y (2.695 m) with clean backplate cap
    spinner = bisect_plane_keep(
        main_body, "Spinner",
        [((0.0, SPINNER_SPLIT_Y, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=main_body, fill_cut=True,
    )
    airframe_aft = bisect_plane_keep(
        main_body, "AirframeAftTmp",
        [((0.0, SPINNER_SPLIT_Y, 0.0), (0.0, -1.0, 0.0))],
        col_ext, keep_normals_from=main_body, fill_cut=True,
    )
    bpy.data.objects.remove(main_body, do_unlink=True)

    # Split wings from fuselage at |x| = 0.54 m so port & starboard wings stay strictly separate
    # during hinged_surface.rebuild_trailing_surface() (Wave 3B invariant!)
    WING_ROOT_X = 0.540
    wing_l = bisect_plane_keep(
        airframe_aft, "WingL",
        [((-WING_ROOT_X, 0.0, 0.0), (-1.0, 0.0, 0.0)), ((0.0, -2.50, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    wing_r = bisect_plane_keep(
        airframe_aft, "WingR",
        [((+WING_ROOT_X, 0.0, 0.0), (+1.0, 0.0, 0.0)), ((0.0, -2.50, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    # Horizontal tailplane stabilizers strictly aft of y = -3.40 (matching fuse_all trim so ZERO overlap on FuselageRear!)
    stab_l = bisect_plane_keep(
        airframe_aft, "StabL",
        [((-0.14, 0.0, 0.0), (-1.0, 0.0, 0.0)), ((0.0, -3.40, 0.0), (0.0, -1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    stab_r = bisect_plane_keep(
        airframe_aft, "StabR",
        [((+0.14, 0.0, 0.0), (+1.0, 0.0, 0.0)), ((0.0, -3.40, 0.0), (0.0, -1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    fuse_all = bisect_plane_keep(
        airframe_aft, "FuseAllTmp",
        [((-WING_ROOT_X, 0.0, 0.0), (+1.0, 0.0, 0.0)), ((+WING_ROOT_X, 0.0, 0.0), (-1.0, 0.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    # Trim tailplane stubs from fuse_all aft of y = -3.40 (outside |x| > 0.14)
    bm_fa = bmesh.new()
    bm_fa.from_mesh(fuse_all.data)
    bmesh.ops.bisect_plane(bm_fa, geom=bm_fa.verts[:] + bm_fa.edges[:] + bm_fa.faces[:],
                           plane_co=(0.0, -3.40, 0.0), plane_no=(0.0, 1.0, 0.0))
    for sign_s in (-1.0, 1.0):
        aft_g = [f for f in bm_fa.faces if f.calc_center_median().y < -3.40]
        if aft_g:
            verts_a = list({v for f in aft_g for v in f.verts})
            edges_a = list({e for f in aft_g for e in f.edges})
            bmesh.ops.bisect_plane(bm_fa, geom=verts_a + edges_a + aft_g,
                                   plane_co=(sign_s * 0.14, 0.0, 0.0), plane_no=(sign_s, 0.0, 0.0))
    drop_stab = [f for f in bm_fa.faces if f.calc_center_median().y < -3.40 and abs(f.calc_center_median().x) > 0.14]
    if drop_stab:
        bmesh.ops.delete(bm_fa, geom=drop_stab, context="FACES")
    bmesh.ops.delete(bm_fa, geom=[v for v in bm_fa.verts if not v.link_faces], context="VERTS")
    bm_fa.to_mesh(fuse_all.data)
    bm_fa.free()
    fuse_all.data.update()

    # Exact plane bisection of fuselage into FuselageFront / FuselageCenter / FuselageRear + Fin
    f_front = bisect_plane_keep(
        fuse_all, "FuselageFront",
        [((0.0, FUSELAGE_CUT_FRONT_Y, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    f_center = bisect_plane_keep(
        fuse_all, "FuselageCenter",
        [((0.0, FUSELAGE_CUT_FRONT_Y, 0.0), (0.0, -1.0, 0.0)),
         ((0.0, FUSELAGE_CUT_REAR_Y, 0.0), (0.0, 1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    f_rear_full = bisect_plane_keep(
        fuse_all, "FuselageRearFull",
        [((0.0, FUSELAGE_CUT_REAR_Y, 0.0), (0.0, -1.0, 0.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    # Split vertical Fin above z = +0.52 m aft of y = -3.60 m so fin red star paints cleanly (tag == 7)
    fin_obj = bisect_plane_keep(
        f_rear_full, "Fin",
        [((0.0, -3.55, 0.0), (0.0, -1.0, 0.0)), ((0.0, 0.0, 0.52), (0.0, 0.0, 1.0))],
        col_ext, keep_normals_from=airframe_aft,
    )
    f_rear = duplicate_mesh(f_rear_full, "FuselageRear", col_ext)
    bm_fr = bmesh.new()
    bm_fr.from_mesh(f_rear.data)
    bmesh.ops.bisect_plane(bm_fr, geom=bm_fr.verts[:] + bm_fr.edges[:] + bm_fr.faces[:],
                           plane_co=(0.0, -3.55, 0.0), plane_no=(0.0, -1.0, 0.0))
    aft_fr = [f for f in bm_fr.faces if f.calc_center_median().y < -3.55]
    if aft_fr:
        v_a = list({v for f in aft_fr for v in f.verts})
        e_a = list({e for f in aft_fr for e in f.edges})
        bmesh.ops.bisect_plane(bm_fr, geom=v_a + e_a + aft_fr,
                               plane_co=(0.0, 0.0, 0.52), plane_no=(0.0, 0.0, 1.0))
    drop_fin = [f for f in bm_fr.faces if f.calc_center_median().y < -3.55 and f.calc_center_median().z > 0.52]
    if drop_fin:
        bmesh.ops.delete(bm_fr, geom=drop_fin, context="FACES")
    bmesh.ops.delete(bm_fr, geom=[v for v in bm_fr.verts if not v.link_faces], context="VERTS")
    bm_fr.to_mesh(f_rear.data)
    bm_fr.free()
    f_rear.data.update()
    mod_fr = f_rear.modifiers.new("SmoothSeam", "DATA_TRANSFER")
    mod_fr.object = airframe_aft
    mod_fr.use_loop_data = True
    mod_fr.data_types_loops = {"CUSTOM_NORMAL"}
    mod_fr.loop_mapping = "POLYINTERP_NEAREST"
    bpy.ops.object.select_all(action="DESELECT")
    f_rear.select_set(True)
    bpy.context.view_layer.objects.active = f_rear
    bpy.ops.object.modifier_apply(modifier=mod_fr.name)

    bpy.data.objects.remove(f_rear_full, do_unlink=True)
    bpy.data.objects.remove(fuse_all, do_unlink=True)
    bpy.data.objects.remove(airframe_aft, do_unlink=True)

    # 5. Exact geometric rebuild of Frise Ailerons & Split Flaps via hinged_surface.py
    #    Keep port & starboard wings strictly separate during bisection!
    #    Yak-9D wing planform (measured):
    #      |x|=0.60: y_te=-1.290, |x|=2.50: y_te=-0.840, |x|=4.50: y_te=-0.250
    #    Flaps:    |x| in [0.580, 2.520], straight hinge y = -0.820 (inboard) -> -0.520 (outboard)
    #    Ailerons: |x| in [2.560, 4.460], straight hinge y = -0.510 (inboard) -> -0.055 (outboard)
    wing_l_env = duplicate_mesh(wing_l, "WingLEnvTmp", col_ext)
    wing_r_env = duplicate_mesh(wing_r, "WingREnvTmp", col_ext)
    cove_objs: list[bpy.types.Object] = []
    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 2.560, 4.360, -0.420, -0.045,
        static_objs=[wing_l], envelope_objs=[wing_l_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fit_degree=None, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 2.560, 4.360, -0.420, -0.045,
        static_objs=[wing_r], envelope_objs=[wing_r_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=20, n_chord=10,
        te_fit_degree=None, nose_scale=0.95, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    ail_l, ail_r = ail_l_res.obj, ail_r_res.obj
    cove_objs.extend([ail_l_res.cove, ail_r_res.cove])

    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.600, 2.520, -0.780, -0.440,
        static_objs=[wing_l], envelope_objs=[wing_l_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.600, 2.520, -0.780, -0.440,
        static_objs=[wing_r], envelope_objs=[wing_r_env],
        collection=col_ext, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        te_fit_degree=None, nose_scale=0.94, line_is_axis=False,
        envelope_min_nz=0.35,
    )
    flp_l, flp_r = flp_l_res.obj, flp_r_res.obj
    cove_objs.extend([flp_l_res.cove, flp_r_res.cove])
    bpy.data.objects.remove(wing_l_env, do_unlink=True)
    bpy.data.objects.remove(wing_r_env, do_unlink=True)

    # 6. Refine Rudder (slanted sternpost hinge) & Elevators (straight hinge)
    rudder = join_objects(rudder_parts, "Rudder", col_ext)
    crease_and_subsurf(rudder, levels=1, angle_deg=38.0)
    # Measure exact slanted sternpost hinge axis on rudder LE
    rud_pts = [v.co for v in rudder.data.vertices]
    rud_z_lo = min(p.z for p in rud_pts) + 0.14
    rud_z_hi = max(p.z for p in rud_pts) - 0.18
    y_lo = max(p.y for p in rud_pts if abs(p.z - rud_z_lo) < 0.12)
    y_hi = max(p.y for p in rud_pts if abs(p.z - rud_z_hi) < 0.12)
    rud_p0 = Vector((0.0, y_lo - 0.025, rud_z_lo))
    rud_p1 = Vector((0.0, y_hi - 0.025, rud_z_hi))
    rud_axis_bl = (rud_p1 - rud_p0).normalized()
    rud_piv = 0.5 * (rud_p0 + rud_p1)
    add_hinge_nose_fairing(rudder, rud_p0, rud_p1, radius=0.044, segments=16)

    elev_l = join_objects(elev_l_parts, "ElevatorL", col_ext)
    elev_r = join_objects(elev_r_parts, "ElevatorR", col_ext)
    crease_and_subsurf(elev_l, levels=1, angle_deg=38.0)
    crease_and_subsurf(elev_r, levels=1, angle_deg=38.0)
    el_mn, el_mx = obj_bbox(elev_l)
    er_mn, er_mx = obj_bbox(elev_r)
    elev_z = 0.5 * (el_mn.z + el_mx.z)
    elev_y = max(el_mx.y, er_mx.y) - 0.028
    add_hinge_nose_fairing(elev_l, Vector((el_mn.x + 0.06, elev_y, elev_z)), Vector((el_mx.x - 0.02, elev_y, elev_z)), radius=0.042, segments=14)
    add_hinge_nose_fairing(elev_r, Vector((er_mn.x + 0.02, elev_y, elev_z)), Vector((er_mx.x - 0.06, elev_y, elev_z)), radius=0.042, segments=14)

    # 7. Articulated Ventral Water Radiator Exit Flap (`RadiatorFlap`)
    rf_plate = box("RadiatorFlapPlate", (0.0, -1.03, -0.755), (0.49, 0.27, 0.022), col_ext, mats["airframe"],
                   rotation=(math.radians(8.0), 0.0, 0.0))
    rad_flap = join_objects(radiator_flap_parts + [rf_plate], "RadiatorFlap", col_ext)
    rf_piv = Vector((0.0, -0.895, -0.735))

    # 8. Clean framed Yak-9D canopy (`Canopy` + `WindscreenFrame` + `CanopyHood` + `RearCanopy*`)
    canopy_ws_glass, ws_frame, hood_glass, hood_frame, rear_glass, rear_frame = build_yak9_canopy(mats, col_ext)

    # 9. Merge static painted airframe (`ExteriorStatic`) & non-camo hardware (`ExteriorHardware`)
    misc_painted_list = [wing_l, wing_r, *cove_objs, stab_l, stab_r]
    if mast_parts:
        mast_obj = join_objects(mast_parts, "RadioMast", col_ext)
        misc_painted_list.append(mast_obj)
    if misc_airframe:
        misc_obj = join_objects(misc_airframe, "ExtMisc", col_ext)
        crease_and_subsurf(misc_obj, levels=1, angle_deg=40.0)
        misc_painted_list.append(misc_obj)
    if taildoor_parts:
        td_obj = join_objects(taildoor_parts, "TailWheelDoors", col_ext)
        misc_painted_list.append(td_obj)
    ext_static = join_objects(misc_painted_list, "ExteriorStatic", col_ext)

    # Painted main landing gear doors (outer fairing doors + inner wheel-well doors, tag == 6)
    door_l_obj = join_objects(door_outer_l + door_inner_l, "GearDoorsL", col_ext)
    door_r_obj = join_objects(door_outer_r + door_inner_r, "GearDoorsR", col_ext)

    # 10. Hardware details: 12x Klimov M-105PF exhaust stubs, port 12.7 mm UBS gun trough/barrel,
    #     chin/ventral radiator cores, pitot probe, wingtip nav light lenses
    hw_parts: list[bpy.types.Object] = []
    if exhaust_parts:
        ex_obj = join_objects(exhaust_parts, "ExhaustStacks", col_ext)
        apply_material(ex_obj, mats["hot_steel"])
        hw_parts.append(ex_obj)
    if rad_core_parts:
        rc_obj = join_objects(rad_core_parts, "RadiatorCores", col_ext)
        apply_material(rc_obj, mats["dark"])
        hw_parts.append(rc_obj)
    if pitot_parts:
        pt_obj = join_objects(pitot_parts, "PitotProbe", col_ext)
        apply_material(pt_obj, mats["metal_strut"])
        hw_parts.append(pt_obj)
    if nav_lens_l:
        nl = join_objects(nav_lens_l, "NavLensL", col_ext)
        apply_material(nl, mats["port_lens"])
        hw_parts.append(nl)
    if nav_lens_r:
        nr = join_objects(nav_lens_r, "NavLensR", col_ext)
        apply_material(nr, mats["starboard_lens"])
        hw_parts.append(nr)

    # Port cowling 12.7 mm UBS machine gun: refine trough + protruding barrel + muzzle
    ubs_muzzle_bl = Vector((-0.160, 1.985, 0.448))
    if ubs_parts:
        u_raw = join_objects(ubs_parts, "UbsRawTmp", col_ext)
        uc = obj_center(u_raw)
        ubs_muzzle_bl = Vector((uc.x, uc.y + 0.040, uc.z))
        bpy.data.objects.remove(u_raw, do_unlink=True)
    ubs_trough = cylinder_between(
        "UbsBlastTrough",
        (ubs_muzzle_bl.x, ubs_muzzle_bl.y - 0.14, ubs_muzzle_bl.z - 0.004),
        (ubs_muzzle_bl.x, ubs_muzzle_bl.y + 0.24, ubs_muzzle_bl.z - 0.010),
        0.017, col_ext, mats["cockpit_dark"], vertices=12,
    )
    ubs_barrel = cylinder_between(
        "UbsBarrel",
        (ubs_muzzle_bl.x, ubs_muzzle_bl.y - 0.16, ubs_muzzle_bl.z),
        (ubs_muzzle_bl.x, ubs_muzzle_bl.y, ubs_muzzle_bl.z),
        0.013, col_ext, mats["gun_metal"], vertices=12,
    )
    hw_parts.extend([ubs_trough, ubs_barrel])

    # 20 mm ShVAK stationary motor-cannon barrel protruding through hollow spinner hub
    # (fixed to engine crankcase, does NOT rotate with Propeller; static so gun-placement gate measures 0.000 m!)
    shvak_muzzle_bl = Vector((0.0, S_COG + 0.025, THRUST_Z))
    if shvak_parts:
        for sp_p in shvak_parts:
            bpy.data.objects.remove(sp_p, do_unlink=True)
    shvak_ring = cylinder_between(
        "ShvakMuzzleRing",
        (0.0, S_COG - 0.040, THRUST_Z),
        (0.0, S_COG + 0.025, THRUST_Z),
        0.018, col_ext, mats["gun_metal"], vertices=14,
    )
    shvak_bore = cylinder_between(
        "ShvakBore",
        (0.0, S_COG - 0.030, THRUST_Z),
        (0.0, S_COG + 0.027, THRUST_Z),
        0.011, col_ext, mats["exhaust_bore"], vertices=12,
    )
    hw_parts.extend([shvak_ring, shvak_bore])

    ext_hw = join_objects(hw_parts, "ExteriorHardware", col_ext) if hw_parts else None

    # 11. Tag & pack shared 4K UV atlas across ALL painted airframe meshes
    #     tag 0 = forward metal nose/cowling fuselage, 1 = plywood wings/flaps/coves/tailplane/mast,
    #     2 = fabric control surfaces (ailerons/elevators/rudder), 3 = spinner,
    #     4 = canopy frames, 5 = rear fabric-covered fuselage, 6 = underside gear doors & rad flap, 7 = fin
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
        bake_buffers_and_ao(painted, CACHE_DIR, TEX_DIR, "yak9", size=2048, ao_size=1024, ao_samples=32)
        subprocess.check_call(["python3", SKIN_SCRIPT, CACHE_DIR, TEX_DIR])
        mats_new = create_common_materials(TEX_DIR, "yak9", load_airframe=True)
        mats["airframe"] = mats_new["airframe"]

    for o in painted:
        apply_material(o, mats["airframe"])

    # Attach tail nav light lens to Rudder AFTER atlas bake so it keeps bright white emission
    if tail_lens_parts:
        tl_obj = join_objects(tail_lens_parts, "TailNavLens", col_ext)
        apply_material(tl_obj, mats["tail_lens"])
        uv_unwrap_all([tl_obj])
        rudder = join_objects([rudder, tl_obj], "Rudder", col_ext)

    # 12. Propeller: scale 3 blades radially to exact 3.00 m diameter (R = 1.500 m) about thrust axis
    prop_blades = join_objects(blade_parts, "PropellerBlades", col_ext)
    crease_and_subsurf(prop_blades, levels=1, angle_deg=40.0)
    sp_mn, sp_mx = obj_bbox(spinner)
    prop_pivot = Vector((0.0, 0.5 * (sp_mn.y + sp_mx.y) - 0.08, THRUST_Z))
    raw_r_max = max(math.hypot(v.co.x, v.co.z - THRUST_Z) for v in prop_blades.data.vertices)
    r_scale = PROP_RADIUS_M / max(raw_r_max, 1e-4)
    for v in prop_blades.data.vertices:
        v.co.x *= r_scale
        v.co.z = THRUST_Z + (v.co.z - THRUST_Z) * r_scale
    prop_blades.data.update()
    apply_material(prop_blades, mats["prop_blade"])

    # 13. Landing Gear: circular procedural tyres & Soviet hubs + enhanced chrome oleos
    raw_wl = join_objects(wheel_l, "RawWL", col_ext)
    raw_wr = join_objects(wheel_r, "RawWR", col_ext)
    c_wl = obj_center(raw_wl)
    c_wr = obj_center(raw_wr)
    bpy.data.objects.remove(raw_wl, do_unlink=True)
    bpy.data.objects.remove(raw_wr, do_unlink=True)
    wx_sym = 0.5 * (abs(c_wl.x) + abs(c_wr.x))
    wy_sym = 0.5 * (c_wl.y + c_wr.y)
    wh_piv_l = Vector((-wx_sym, wy_sym, MAIN_WHEEL_GROUND_Z + MAIN_WHEEL_RADIUS))
    wh_piv_r = Vector((+wx_sym, wy_sym, MAIN_WHEEL_GROUND_Z + MAIN_WHEEL_RADIUS))
    tyre_l_obj, hub_l_obj = build_yak_wheel("L", -1.0, wh_piv_l, MAIN_WHEEL_RADIUS, 0.095, mats, col_ext)
    tyre_r_obj, hub_r_obj = build_yak_wheel("R", +1.0, wh_piv_r, MAIN_WHEEL_RADIUS, 0.095, mats, col_ext)

    for sign, sfx, s_list, wh_piv in ((-1.0, "L", strut_l, wh_piv_l), (+1.0, "R", strut_r, wh_piv_r)):
        for o in s_list:
            if not o.data.materials:
                apply_material(o, mats["metal_strut"])
        sx_leg = sign * (wx_sym + 0.145)
        sy_leg = wh_piv.y
        s_list.append(cylinder_between(f"OleoGland_{sfx}", (sx_leg, sy_leg, -1.02), (sx_leg, sy_leg, -1.10), 0.044, col_ext, mats["dark"], vertices=14))
        s_list.append(cylinder_between(f"OleoChrome_{sfx}", (sx_leg, sy_leg, -1.10), (sx_leg, sy_leg, wh_piv.z), 0.032, col_ext, mats["chrome"], vertices=14))
        s_list.append(cylinder_between(f"GearAxle_{sfx}", (sx_leg, sy_leg, wh_piv.z), (wh_piv.x, sy_leg, wh_piv.z), 0.030, col_ext, mats["metal_strut"], vertices=12))
    strut_l_obj = join_objects(strut_l, "GearStrutMeshL", col_ext)
    strut_r_obj = join_objects(strut_r, "GearStrutMeshR", col_ext)

    raw_tw = join_objects(tailwheel_parts, "RawTW", col_ext)
    c_tw = obj_center(raw_tw)
    bpy.data.objects.remove(raw_tw, do_unlink=True)
    tw_piv = Vector((0.0, c_tw.y, TAIL_WHEEL_GROUND_Z + TAIL_WHEEL_RADIUS))
    tw_tyre, tw_hub_m = build_yak_wheel("Tail", 1.0, tw_piv, TAIL_WHEEL_RADIUS, 0.055, mats, col_ext)
    tailwheel_obj = join_objects([tw_tyre, tw_hub_m], "GearTailMesh", col_ext)
    if tailfork_parts:
        for o in tailfork_parts:
            apply_material(o, mats["metal_strut"])
        tailfork_obj = join_objects(tailfork_parts, "GearTailForkMesh", col_ext)
    else:
        tailfork_obj = cylinder_between("GearTailForkMesh", (0.0, tw_piv.y, -0.22), (0.0, tw_piv.y, tw_piv.z), 0.024, col_ext, mats["metal_strut"], vertices=12)

    # Apply glass & unwrap all non-atlas meshes so validate_aircraft.py sees 100% UV coverage
    for gl in (canopy_ws_glass, hood_glass, rear_glass):
        apply_material(gl, mats["glass"])
    uv_unwrap_all([
        o for o in (
            canopy_ws_glass, hood_glass, rear_glass, prop_blades, ext_hw,
            tyre_l_obj, hub_l_obj, strut_l_obj,
            tyre_r_obj, hub_r_obj, strut_r_obj, tailwheel_obj, tailfork_obj,
        ) if o is not None
    ])

    # 14. Assemble Contract Hierarchies (exact origins & zero-pivot hinges!)
    # Propeller
    prop_empty = empty_node("Propeller", prop_pivot, col_ext)
    spinner.name = "PropellerRoot"
    repivot_and_parent(spinner, prop_pivot, prop_empty)
    repivot_and_parent(prop_blades, prop_pivot, prop_empty)
    # Subtle VVS silver-white safety tip stripes on outer 8 cm of VISh-105SV blades
    prop_blades.data.materials.append(mats["tip_white"])
    for poly in prop_blades.data.polygons:
        if math.hypot(poly.center.x, poly.center.z) > PROP_RADIUS_M - 0.085:
            poly.material_index = 1

    # Tail control surfaces & ventral radiator flap
    repivot_world(elev_l, Vector((0.5 * (el_mn.x + el_mx.x), elev_y, elev_z)))
    repivot_world(elev_r, Vector((0.5 * (er_mn.x + er_mx.x), elev_y, elev_z)))
    repivot_world(rudder, rud_piv)
    repivot_world(rad_flap, rf_piv)

    # Canopy hierarchy: WindscreenFrame, CanopyHood, RearCanopyGlass, RearCanopyFrame all under Canopy
    # so hero cockpit view cleanly hides every exterior canopy glass & frame node!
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
    for side, tyre, hub, strut, door, wh_piv in (
        ("L", tyre_l_obj, hub_l_obj, strut_l_obj, door_l_obj, wh_piv_l),
        ("R", tyre_r_obj, hub_r_obj, strut_r_obj, door_r_obj, wh_piv_r),
    ):
        smn, smx = obj_bbox(strut)
        top_piv = Vector((wh_piv.x, wh_piv.y, -0.500))
        asm = empty_node(f"GearAssembly{side}", top_piv, col_ext)
        main_g = empty_node(f"GearMain{side}", top_piv, col_ext, parent=asm)
        oleo = empty_node(f"GearOleo{side}", top_piv, col_ext, parent=main_g)
        piston = empty_node(f"GearOleoPiston{side}", wh_piv, col_ext, parent=oleo)
        wheel = empty_node(f"GearWheel{side}", wh_piv, col_ext, parent=piston)
        tyre_hub = empty_node(f"GearTyreHub{side}", wh_piv, col_ext, parent=wheel)
        repivot_and_parent(strut, top_piv, main_g)
        repivot_and_parent(door, top_piv, main_g)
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
    empty_node("DamageSmokeAnchor", (0.0, 1.85, 0.18), col_ext)
    fb_floor = add_fallback_floor(col_cock, mats, center=(0.0, -0.35, 0.02), size=(0.46, 0.90, 0.03))
    parent_keep(fb_floor, cock_root)
    add_needle_stubs(col_cock, mats, origin=(0.0, 0.08, 0.38))
    for o in list(col_cock.objects):
        if o.name.startswith("Needle"):
            parent_keep(o, cock_root)

    # Triangulate any remaining n-gons (e.g. cylinder caps on hardware/gear/legacy pilot)
    # so glTF exports clean MikkTSpace tangents on 100% of meshes with zero warnings.
    for o in bpy.data.objects:
        if o.type == "MESH":
            triangulate_ngons(o)

    # Save .blend and export LOD0 GLB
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
        f"[yak9] tris={tris} min={tuple(round(x, 4) for x in mn_all)} "
        f"max={tuple(round(x, 4) for x in mx_all)} "
        f"size={tuple(round(mx_all[i] - mn_all[i], 4) for i in range(3))}"
    )
    print(
        f"[yak9] HINGES Godot: AileronL={godot_axis(ail_l_res.axis)} | "
        f"FlapL={godot_axis(flp_l_res.axis)} | "
        f"Rudder={rud_axis_godot}"
    )
    print(
        f"[yak9] GEAR contacts (sim +X fwd, +Y right, +Z down): "
        f"MainL=[{wh_piv_l.y:.4f}, {wh_piv_l.x:.4f}, {-MAIN_WHEEL_GROUND_Z:.4f}] "
        f"MainR=[{wh_piv_r.y:.4f}, {wh_piv_r.x:.4f}, {-MAIN_WHEEL_GROUND_Z:.4f}] "
        f"Tail=[{tw_piv.y:.4f}, 0.0000, {-TAIL_WHEEL_GROUND_Z:.4f}]"
    )
    fin_mn, fin_mx = obj_bbox(fin_obj)
    print(f"[yak9] FIN bbox: min={tuple(round(v, 3) for v in fin_mn)} max={tuple(round(v, 3) for v in fin_mx)}")
    print(
        f"[yak9] MUZZLES (sim +X fwd, +Y right, +Z down): "
        f"ShVAK=[{shvak_muzzle_bl.y:.4f}, {shvak_muzzle_bl.x:.4f}, {-shvak_muzzle_bl.z:.4f}] "
        f"UBS=[{ubs_muzzle_bl.y:.4f}, {ubs_muzzle_bl.x:.4f}, {-ubs_muzzle_bl.z:.4f}]"
    )


if __name__ == "__main__":
    main()
