"""Build the photoreal North American P-51D-25 Mustang exterior from the CC BY 3.0 lp41 mesh.

Reproducible pipeline:
  1. Imports the CC BY 3.0 P-51D Mustang base mesh by `lp41` (Pat Leroux,
     Blend Swap blend 19450: `art/reference-models/p51d-lp41/p51d-lp41.blend`).
  2. Strips all third-party/pilot/scene-helper objects (`000.*`, `Pilot`,
     `Plane`, `Cylinder*`, `Circle*`, `*.Handle`), rotates from `-Y` nose into
     the Iron Skies Blender frame (`+Y` nose, `+X` starboard, `+Z` up, origin
     at CoG), scales span to 11.28 m and length to 9.83 m, and aligns cleanly
     to `p51d-25_cockpit.glb` (`SHIFT_Y = +0.250`, `SHIFT_Z = -0.100`).
  3. Separates every moving control surface (`FlapL/R`, `AileronL/R`,
     `ElevatorL/R`, `Rudder`) with exact 3D hinge pivots, slices the fuselage
     cleanly into `FuselageFront` / `FuselageCenter` / `FuselageRear` with
     seamless transferred normals (`DATA_TRANSFER`), splits clear glazing into
     fixed windscreen `Canopy` + sliding bubble `CanopyHood` (`CanopyHoodGlass`
     + `CanopyHoodFrame`), builds exterior cockpit details in `CanopyFrameLegacy`,
     seals recessed zinc-chromate main & tail wheel wells with spars/ribs/jacks/
     hydraulic lines, adds 12x V-1650 Packard Merlin exhaust stubs + channels,
     6x .50 cal Browning M2 wing gun ports/barrels, chin carburettor scoop,
     ventral radiator intake matrix & exit flap, pitot L-mast, dorsal antenna,
     navigation lights, 4-blade Hamilton Standard `Propeller`, and articulated
     `GearMainL/R` (`GearOleoL/R` + `GearWheelL/R`) and `GearTail` (`GearWheelTail`)
     at runway static spring squat.
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     2K Cycles world-space AO and 4K world geometry buffers (`pos.npy`,
     `nrm.npy`, `tag.npy`), and synthesises 100% original 4K PBR maps
     (`p51d_paint_albedo.png`, `p51d_camo_normal.png`, `p51d_camo_orm.png`,
     `p51d_camo_ao.png`) via `build_p51d_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p51d.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p51d.py

Re-export the saved source scene with the hood skirt trim (keeps the shipped 4K
atlas UVs and textures; the lp41 atlas unwrap is not run-to-run reproducible):
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p51d.py -- --trim-hood-skirt-from-blend

Outputs:
    game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb
    art/aircraft/p51d-25/p51d-25.blend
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

from aircraft_blueprint import Blueprint  # noqa: E402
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
    material,
    mesh_object,
    new_collection,
    reset_scene,
    tube_from_points,
    uv_unwrap_all,
)
from hinged_surface import rebuild_trailing_surface, section_leading_edges  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

ID = "p51d-25"
SPAN = 11.28
SPAN_HALF = SPAN / 2.0
LENGTH = 9.83

# lp41 P-51D source orientation: faces -Y with +Z up, wingspan 11.2944 m,
# length 9.8284 m. Rotate 180 deg about Z, scale X slightly to exact 11.28 m,
# and translate (+0.250 Y, -0.100 Z) so nose/tail match [-5.117, +4.712] and
# canopy/coaming align seamlessly around p51d-25_cockpit.glb.
SCALE_X = SPAN / 11.2944
SHIFT_Y = 0.250
SHIFT_Z = -0.100

# Fuselage cutaway slice planes (Blender Y) enclosing p51d-25_cockpit.glb [-0.911, +1.425].
FUSELAGE_CUT_FRONT_Y = 1.460
FUSELAGE_CUT_REAR_Y = -0.960

# Sliding-hood lower frame (spec 0016 remaining work item 4). The lp41
# `cockpit.Frame` carries a deep opaque skirt from the sill up to the bubble's
# lower glass edge (z ~ 0.47-0.63 m, 13-15 cm tall). The real hood is glazed down
# to a slim lower frame, and the hero cockpit's `HoodPane` already runs to the sill
# + HOOD_FRAME_SILL_RISE. Every frame face between that height and the glass edge,
# along the glazed span, moves into `CanopyHoodGlass`; the front bow, the rear
# fairing tip and the slim lower frame stay opaque. Keep these in step with
# `build_p51d_cockpit.py` (`HOOD_SILL_RISE`, `sill_z_curve`).
HOOD_FRAME_SILL_RISE = 0.034
HOOD_SKIRT_Y_RANGE = (-0.56, 0.92)   # glazed span: aft of the front bow, ahead of the tail tip
HOOD_SKIRT_GLASS_LIP = 0.020         # frame lip overlapping the glass edge goes with the skirt
HOOD_SKIRT_MIN_ABS_X = 0.08          # side faces only

# Static oleo squat (m) so both main tyres (Y≈+1.64, Z_min≈-1.838) and
# tailwheel (Y≈-3.11, Z_min≈-0.965) sit flush on the runway under aircraft.json
# 10.4 deg tail-down spring equilibrium and cleanly on the Gallery apron.
MAIN_GEAR_STATIC_SQUAT_M = 0.115
TAIL_GEAR_STATIC_SQUAT_M = 0.240

# ---------------------------------------------------------------------------
# Compatibility exports for build_p51d_cockpit.py (preserved untouched)
# ---------------------------------------------------------------------------

SPINNER_TIP_Y = 4.72
THRUST_Z = 0.0
WINDSCREEN_S = 3.30
HOOD_FRONT_S = 3.80
HOOD_REAR_S = 5.70
CANOPY_END_S = 5.95

CANOPY_WIDTH = [
    (3.30, 0.22), (3.45, 0.30), (3.59, 0.34), (3.76, 0.38), (4.08, 0.41),
    (4.41, 0.40), (4.74, 0.38), (5.07, 0.35), (5.23, 0.32), (5.40, 0.29),
    (5.56, 0.25), (5.73, 0.19), (5.89, 0.07), (5.95, 0.03),
]

_LEGACY_BP = None
_LEGACY_FUSELAGE_TOP = None
_LEGACY_CANOPY_TOP = None


def _y(s: float) -> float:
    return SPINNER_TIP_Y - s


def _ensure_legacy_bp():
    global _LEGACY_BP, _LEGACY_FUSELAGE_TOP, _LEGACY_CANOPY_TOP
    if _LEGACY_BP is None:
        _LEGACY_BP = Blueprint("p51d-25", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
        sill = [(WINDSCREEN_S, THRUST_Z + 0.60), (HOOD_FRONT_S, THRUST_Z + 0.33),
                (HOOD_REAR_S, THRUST_Z + 0.62)]
        _LEGACY_FUSELAGE_TOP = _LEGACY_BP.top_curve(
            windows=[(_y(WINDSCREEN_S - 0.05), _y(HOOD_REAR_S + 0.08)),
                     (_y(6.58), _y(6.78)),
                     (_y(7.55), _y(10.0))],
            anchors=[(_y(s), z) for s, z in sill] + [(_y(9.28), THRUST_Z + 0.40)],
            radius=2,
        )
        _LEGACY_CANOPY_TOP = _LEGACY_BP.top_curve(windows=[(_y(6.58), _y(6.78))], radius=1)


def sill_z(y: float) -> float:
    _ensure_legacy_bp()
    return _LEGACY_FUSELAGE_TOP(y)


def canopy_ring(y, width, top, base=0.60, count=21, exponent=2.4):
    """Half-superellipse canopy section used by build_p51d_cockpit.py."""
    power = 2.0 / exponent
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c = math.cos(theta)
        s = math.sin(theta)
        x = width * math.copysign(abs(c) ** power, c)
        z = base + (top - base) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


def canopy_profile(y: float) -> tuple[float, float]:
    _ensure_legacy_bp()
    s = _LEGACY_BP.s(y)
    width = CANOPY_WIDTH[-1][1]
    for (s0, w0), (s1, w1) in zip(CANOPY_WIDTH, CANOPY_WIDTH[1:]):
        if s0 <= s <= s1:
            width = w0 + (w1 - w0) * (s - s0) / (s1 - s0)
            break
    else:
        if s < CANOPY_WIDTH[0][0]:
            width = CANOPY_WIDTH[0][1]
    return width, max(_LEGACY_CANOPY_TOP(y), sill_z(y) + 0.02)


# ---------------------------------------------------------------------------
# Helper utilities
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


def lp41_to_iron_skies_matrix() -> Matrix:
    """World transform from raw lp41 frame (-Y nose) to Iron Skies (+Y nose)."""
    m_rot = Matrix.Rotation(math.pi, 4, "Z")
    m_scale = Matrix.Diagonal((SCALE_X, 1.0, 1.0, 1.0))
    m_shift = Matrix.Translation(Vector((0.0, SHIFT_Y, SHIFT_Z)))
    return m_shift @ m_scale @ m_rot


def bake_evaluated_mesh(
    src_obj: bpy.types.Object,
    xf: Matrix,
    depsgraph,
    subsurf_level: int | None = None,
    disable_solidify: bool = False,
) -> tuple[list[Vector], list[tuple[int, ...]]]:
    """Evaluate modifiers of *src_obj* into world-space vertices & face index lists."""
    for mod in src_obj.modifiers:
        if mod.type == "SOLIDIFY" and disable_solidify:
            mod.show_viewport = False
            mod.show_render = False
        elif mod.type == "SUBSURF" and subsurf_level is not None:
            mod.levels = subsurf_level
            mod.render_levels = subsurf_level
    depsgraph.update()
    eo = src_obj.evaluated_get(depsgraph)
    me = eo.to_mesh()
    full_xf = xf @ src_obj.matrix_world
    verts = [full_xf @ v.co for v in me.vertices]
    faces = [tuple(p.vertices) for p in me.polygons if len(p.vertices) >= 3]
    eo.to_mesh_clear()
    return verts, faces


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material | None,
    pivot: Vector = Vector((0.0, 0.0, 0.0)),
    decimate_ratio: float = 1.0,
    smooth: bool = True,
    split_angle_deg: float = 38.0,
    weld_dist: float = 0.0001,
) -> bpy.types.Object:
    """Build a clean Blender mesh object from vertex/face lists around *pivot*."""
    local_verts = [(v[0] - pivot.x, v[1] - pivot.y, v[2] - pivot.z) for v in verts]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(local_verts, [], faces)
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld_dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.location = pivot
    if mat is not None:
        obj.data.materials.append(mat)

    if smooth:
        for poly in obj.data.polygons:
            poly.use_smooth = True

    if decimate_ratio < 0.999:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("Decimate", "DECIMATE")
        mod.decimate_type = "COLLAPSE"
        mod.ratio = decimate_ratio
        mod.use_collapse_triangulate = False
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if split_angle_deg is not None and split_angle_deg < 179.0:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(split_angle_deg)
        es.use_edge_sharp = False
        bpy.ops.object.modifier_apply(modifier=es.name)

    return obj


def hood_sill_z(y: float) -> float:
    """Cockpit sill height along Y (same curve as build_p51d_cockpit.sill_z_curve)."""
    t = max(0.0, min(1.0, (y + 0.65) / 1.60))
    return 0.495 - 0.163 * (t ** 0.85)


def trim_hood_frame_skirt(frame: bpy.types.Object, glass: bpy.types.Object) -> int:
    """Move the deep lp41 hood skirt from `CanopyHoodFrame` into `CanopyHoodGlass`.

    The frame is bisected along sill + HOOD_FRAME_SILL_RISE (piecewise planes) so the
    slim lower frame keeps a clean top edge. Faces above that cut and below the local
    glass edge (+ lip) move to the glass object with its glass material; the hood
    glass is itself an ~11 mm solid shell, so the 15 mm skirt shell stays consistent.
    Idempotent: a trimmed frame has no faces left in that band. Returns faces moved.
    """
    y0, y1 = HOOD_SKIRT_Y_RANGE
    to_world = frame.matrix_world.copy()
    glass_inv = glass.matrix_world.inverted()
    glass_pts = [glass.matrix_world @ v.co for v in glass.data.vertices]

    def glass_bottom(y: float, side: float) -> float | None:
        zs = [p.z for p in glass_pts if abs(p.y - y) < 0.04 and p.x * side > 0.05]
        return min(zs) if zs else None

    bm = bmesh.new()
    bm.from_mesh(frame.data)
    bm.transform(to_world)
    ys = [y0 + (y1 - y0) * i / 8 for i in range(9)]
    for a, b in zip(ys, ys[1:]):
        za, zb = hood_sill_z(a) + HOOD_FRAME_SILL_RISE, hood_sill_z(b) + HOOD_FRAME_SILL_RISE
        normal = Vector((0.0, -(zb - za), b - a)).normalized()
        # Cut only the side faces in this slab, so the bows and the tail tip keep their topology.
        slab = [f for f in bm.faces
                if any(a - 0.02 <= v.co.y <= b + 0.02 and abs(v.co.x) >= HOOD_SKIRT_MIN_ABS_X for v in f.verts)]
        if not slab:
            continue
        geom = list({e for f in slab for e in f.edges}) + list({v for f in slab for v in f.verts}) + slab
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=Vector((0.0, a, za)), plane_no=normal, dist=1e-5)
    skirt = []
    for face in bm.faces:
        c = face.calc_center_median()
        if not (y0 <= c.y <= y1) or abs(c.x) < HOOD_SKIRT_MIN_ABS_X:
            continue
        zg = glass_bottom(c.y, 1.0 if c.x > 0 else -1.0)
        if zg is not None and hood_sill_z(c.y) + HOOD_FRAME_SILL_RISE + 1e-4 < c.z < zg + HOOD_SKIRT_GLASS_LIP:
            skirt.append(face)
    if not skirt:
        bm.free()
        return 0

    # Skirt faces -> glass mesh (glass-local space, glass material slot 0).
    skirt_set = set(skirt)
    bm.faces.index_update()
    keep_idx = {f.index for f in skirt}
    moved = bm.copy()  # same element order as bm
    moved.faces.index_update()
    bmesh.ops.delete(moved, geom=[f for f in moved.faces if f.index not in keep_idx], context="FACES")
    bmesh.ops.delete(moved, geom=[v for v in moved.verts if not v.link_faces], context="VERTS")
    for f in moved.faces:
        f.material_index = 0
        f.smooth = True
    moved.transform(glass_inv)
    tmp = bpy.data.meshes.new("CanopyHoodSkirtGlass")
    moved.to_mesh(tmp)
    moved.free()
    gbm = bmesh.new()
    gbm.from_mesh(glass.data)
    gbm.from_mesh(tmp)
    gbm.to_mesh(glass.data)
    gbm.free()
    bpy.data.meshes.remove(tmp)

    bmesh.ops.delete(bm, geom=list(skirt_set), context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.transform(to_world.inverted())
    bm.to_mesh(frame.data)
    bm.free()
    frame.data.update()
    glass.data.update()
    return len(skirt)


def split_LR_faces(
    verts: list[Vector], faces: list[tuple[int, ...]]
) -> tuple[tuple[list[Vector], list[tuple[int, ...]]], tuple[list[Vector], list[tuple[int, ...]]]]:
    """Split a symmetric evaluated mesh into port (-X) and starboard (+X) halves."""
    l_faces, r_faces = [], []
    for f in faces:
        cx = sum(verts[i].x for i in f) / len(f)
        if cx < 0.0:
            l_faces.append(f)
        else:
            r_faces.append(f)

    def compact(sub_faces):
        used = {}
        new_v = []
        new_f = []
        for f in sub_faces:
            nf = []
            for idx in f:
                if idx not in used:
                    used[idx] = len(new_v)
                    new_v.append(verts[idx].copy())
                nf.append(used[idx])
            new_f.append(tuple(nf))
        return new_v, new_f

    return compact(l_faces), compact(r_faces)


def mirror_x_geom(verts: list[Vector], faces: list[tuple[int, ...]]) -> tuple[list[Vector], list[tuple[int, ...]]]:
    """Mirror geometry across X=0 with reversed face winding."""
    mv = [Vector((-v.x, v.y, v.z)) for v in verts]
    mf = [tuple(reversed(f)) for f in faces]
    return mv, mf


def _bisect_segment(
    src_obj: bpy.types.Object,
    donor_obj: bpy.types.Object | None,
    seg_name: str,
    y_lo: float | None,
    y_hi: float | None,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector = Vector((0.0, 0.0, 0.0)),
    cap_holes: bool = False,
) -> bpy.types.Object:
    bm = bmesh.new()
    bm.from_mesh(src_obj.data)
    if y_hi is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, plane_co=(0.0, y_hi, 0.0), plane_no=(0.0, 1.0, 0.0),
            clear_outer=True, clear_inner=False,
        )
    if y_lo is not None:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm, geom=geom, plane_co=(0.0, y_lo, 0.0), plane_no=(0.0, -1.0, 0.0),
            clear_outer=True, clear_inner=False,
        )
    if cap_holes:
        boundary = [e for e in bm.edges if e.is_boundary]
        if boundary:
            bmesh.ops.holes_fill(bm, edges=boundary, sides=0)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for v in bm.verts:
        v.co -= pivot
    mesh = bpy.data.meshes.new(seg_name)
    bm.to_mesh(mesh)
    bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    seg = bpy.data.objects.new(seg_name, mesh)
    collection.objects.link(seg)
    seg.location = pivot
    if mat is not None:
        seg.data.materials.append(mat)
    if donor_obj is not None:
        bpy.ops.object.select_all(action="DESELECT")
        seg.select_set(True)
        bpy.context.view_layer.objects.active = seg
        dt = seg.modifiers.new("SeamlessNormals", "DATA_TRANSFER")
        dt.object = donor_obj
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "POLYINTERP_NEAREST"
        bpy.ops.object.modifier_apply(modifier=dt.name)
    return seg


def slice_fuselage(
    fuselage_obj: bpy.types.Object,
    y_front: float,
    y_rear: float,
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
):
    """Bisect *fuselage_obj* at y_front and y_rear with seamless transferred normals."""
    donor = fuselage_obj.copy()
    donor.data = fuselage_obj.data.copy()
    donor.name = "FuselageNormalDonor"
    collection.objects.link(donor)

    front = _bisect_segment(fuselage_obj, donor, "FuselageFront", y_front, None, collection, mat)
    center = _bisect_segment(fuselage_obj, donor, "FuselageCenter", y_rear, y_front, collection, mat)
    rear = _bisect_segment(fuselage_obj, donor, "FuselageRear", None, y_rear, collection, mat)

    bpy.data.objects.remove(donor, do_unlink=True)
    bpy.data.objects.remove(fuselage_obj, do_unlink=True)
    return front, center, rear


def fit_leading_edge_pivot(verts: list[Vector]) -> Vector:
    """Find the midpoint along the leading edge of a horizontal wing/tail control surface."""
    xs = [p.x for p in verts]
    x0, x1 = min(xs), max(xs)
    endpoints: list[Vector] = []
    for frac in (0.12, 0.88):
        xt = x0 + frac * (x1 - x0)
        band = [p for p in verts if abs(p.x - xt) < 0.08]
        if not band:
            band = sorted(verts, key=lambda p: abs(p.x - xt))[:12]
        max_y = max(p.y for p in band)
        le = [p for p in band if p.y > max_y - 0.015]
        endpoints.append(Vector((
            sum(p.x for p in le) / len(le),
            sum(p.y for p in le) / len(le),
            sum(p.z for p in le) / len(le),
        )))
    return 0.5 * (endpoints[0] + endpoints[1])


# ---------------------------------------------------------------------------
# Materials (100% original procedural PBR — Protected ADR-0015)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "p51d_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "p51d_camo_normal.png")
    orm_path = os.path.join(texture_dir, "p51d_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.68, 0.70, 0.72, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.38, 0.80, 1.0]),
    ):
        if not os.path.exists(path):
            img = bpy.data.images.new(os.path.basename(path), 8, 8)
            img.pixels = rgba * 64
            img.filepath_raw = path
            img.file_format = "PNG"
            img.save()

    airframe = image_material(
        "airframe",
        paint_path,
        normal_path,
        roughness=1.0,
        metallic=1.0,
        uv_scale=1.0,
        orm_path=orm_path,
    )
    for node in airframe.node_tree.nodes:
        if node.type == "NORMAL_MAP":
            # Bare Alclad reads cleanest at 0.70 without foil aliasing.
            node.inputs["Strength"].default_value = 0.70

    return {
        "airframe": airframe,
        "prop_blade": material("prop_blade", (0.022, 0.024, 0.024), roughness=0.38, metallic=0.10),
        "prop_tip": material("prop_tip", (0.78, 0.54, 0.03), roughness=0.45, metallic=0.04),
        "hot_steel": material("hot_steel", (0.105, 0.070, 0.056), roughness=0.48, metallic=0.80),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.055, 0.058, 0.064), roughness=0.36, metallic=0.84),
        "metal_strut": material("metal_strut", (0.48, 0.50, 0.52), roughness=0.32, metallic=0.85),
        "metal_hub": material("metal_hub", (0.44, 0.46, 0.48), roughness=0.36, metallic=0.82),
        "chrome": material("chrome", (0.80, 0.82, 0.84), roughness=0.12, metallic=0.96),
        "tyre": material("tyre", (0.030, 0.029, 0.028), roughness=0.84, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.055, 0.051, 0.046), roughness=0.92, metallic=0.0),
        # USAAF Zinc Chromate Yellow-Green wheel-well primer
        "wheel_well": material("wheel_well", (0.24, 0.28, 0.065), roughness=0.62, metallic=0.12, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.29, 0.33, 0.085), roughness=0.52, metallic=0.26, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80),
        "dark": material("dark", (0.028, 0.030, 0.030), roughness=0.72, metallic=0.16),
        "glass": material("glass", (0.44, 0.56, 0.58), roughness=0.04, metallic=0.06, alpha=0.14, double_sided=True),
        "port_lens": material("port_lens", (0.44, 0.015, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        # USAAF Interior Green (ANA 611)
        "interior": material("interior", (0.095, 0.145, 0.062), roughness=0.72, metallic=0.05),
        "cockpit_dark": material("cockpit_dark", (0.022, 0.024, 0.022), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.095, 0.042, 0.020), roughness=0.68, metallic=0.02),
        "gauge_face": material("gauge_face", (0.35, 0.35, 0.33), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Recessed Zinc-Chromate Main & Tail Wheel Wells + P-51D Hardware Details
# ---------------------------------------------------------------------------


def build_wing_wheel_wells(
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Seal the P-51D main wheel-well cutout in *wing_obj* with a watertight
    Zinc Chromate bay wall + curved upper roof + main spar + ribs + retract jacks."""
    wing_obj.data.calc_loop_triangles()
    w_verts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]
    w_tris = [tuple(t.vertices) for t in wing_obj.data.loop_triangles]
    bvh_w = BVHTree.FromPolygons(w_verts, w_tris, all_triangles=True)

    def wing_upper_z(x: float, y: float) -> float:
        hit, _, _, _ = bvh_w.ray_cast(Vector((x, y, 1.5)), Vector((0.0, 0.0, -1.0)), 3.0)
        return hit.z if hit is not None else -0.45

    def wing_lower_z(x: float, y: float) -> float:
        hit, _, _, _ = bvh_w.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
        return hit.z if hit is not None else -0.82

    # Trace boundary edges of Wing inside the central cutout (|X|<1.75, Y in [1.1, 2.2])
    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.edges.ensure_lookup_table()
    bay_edges = [
        e for e in bm.edges
        if e.is_boundary
        and all(abs(v.co.x) < 1.75 and 1.15 < v.co.y < 2.15 for v in e.verts)
    ]

    def clamped_roof_z(x: float, y: float, floor_z: float) -> float:
        z_up = wing_upper_z(x, y)
        ceiling = z_up - 0.018
        desired = min(ceiling, floor_z + 0.18)
        return max(floor_z + 0.002, desired)

    well_parts: list[bpy.types.Object] = []
    if bay_edges:
        wall_verts: list[Vector] = []
        wall_faces: list[tuple[int, ...]] = []
        v_map: dict[int, tuple[int, int]] = {}
        for e in bay_edges:
            for v in e.verts:
                if v.index not in v_map:
                    p_bot = v.co.copy()
                    z_roof = clamped_roof_z(p_bot.x, p_bot.y, p_bot.z)
                    p_top = Vector((p_bot.x, p_bot.y, z_roof))
                    i0 = len(wall_verts)
                    wall_verts.append(p_bot - Vector((0.0, 0.0, 0.004)))
                    wall_verts.append(p_top)
                    v_map[v.index] = (i0, i0 + 1)
            a0, a1 = v_map[e.verts[0].index]
            b0, b1 = v_map[e.verts[1].index]
            wall_faces.append((a0, a1, b1, b0))

        # Add curved Zinc Chromate roof sheets strictly inside the wing envelope
        # (well behind the swept leading edge so nothing ever pokes through).
        nx_r, ny_r = 16, 8
        x_lo, x_hi = -1.52, 1.52
        roof_base = len(wall_verts)
        grid_ok = [[False] * (ny_r + 1) for _ in range(nx_r + 1)]
        for ix in range(nx_r + 1):
            px = x_lo + (x_hi - x_lo) * ix / nx_r
            y_lo = 1.28
            y_hi = 1.84 - 0.13 * max(0.0, abs(px) - 0.45)
            for iy in range(ny_r + 1):
                py = y_lo + (y_hi - y_lo) * iy / ny_r
                hu, _, _, _ = bvh_w.ray_cast(Vector((px, py, 1.5)), Vector((0.0, 0.0, -1.0)), 3.0)
                hl, _, _, _ = bvh_w.ray_cast(Vector((px, py, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
                if hu is not None and hl is not None and (hu.z - hl.z) > 0.06:
                    grid_ok[ix][iy] = True
                    z_r = min(hu.z - 0.022, hl.z + 0.18)
                    z_r = max(z_r, hl.z + 0.014)
                else:
                    z_r = -0.64
                wall_verts.append(Vector((px, py, z_r)))
        for ix in range(nx_r):
            for iy in range(ny_r):
                if grid_ok[ix][iy] and grid_ok[ix][iy + 1] and grid_ok[ix + 1][iy + 1] and grid_ok[ix + 1][iy]:
                    a = roof_base + ix * (ny_r + 1) + iy
                    b = a + 1
                    c = a + (ny_r + 1) + 1
                    d = a + (ny_r + 1)
                    wall_faces.append((a, d, c, b))

        well_parts.append(
            build_mesh_obj(
                "MainWheelWellBay", wall_verts, wall_faces, exterior, mats["wheel_well"],
                smooth=True, split_angle_deg=45.0, weld_dist=0.001,
            )
        )
    bm.free()

    # Swept 30%-chord main wing spar beams, chordwise bay ribs, retract jacks & hydraulic lines
    # (every point measured against wing upper/lower BVH so zero hardware pokes through the skin)
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        sa = Vector((sign * 0.38, 1.72, 0.5 * (wing_upper_z(sign * 0.38, 1.72) + wing_lower_z(sign * 0.38, 1.72))))
        sb = Vector((sign * 1.44, 1.56, 0.5 * (wing_upper_z(sign * 1.44, 1.56) + wing_lower_z(sign * 1.44, 1.56))))
        well_parts.append(cylinder_between(f"MainSparBeam_{sfx}", sa, sb, 0.042, exterior, mats["wheel_well_rib"], vertices=8))

        for rx in (0.64, 0.96, 1.24, 1.44):
            px = sign * rx
            y_rib = 1.50 - 0.05 * max(0.0, rx - 0.50)
            z_up = wing_upper_z(px, y_rib)
            z_lo = wing_lower_z(px, y_rib)
            if (z_up - z_lo) > 0.08:
                z_r = min(z_up - 0.036, max(z_lo + 0.045, 0.5 * (z_up + z_lo)))
                well_parts.append(
                    box(f"WellRib_{sfx}_{rx:.2f}", (px, y_rib, z_r), (0.016, 0.34, 0.036), exterior, mats["wheel_well_rib"])
                )
        # Hydraulic retract jack + chrome piston + brass lines inside each bay
        def mid_z(x: float, y: float, offset: float = 0.0) -> float:
            return min(wing_upper_z(x, y) - 0.035, max(wing_lower_z(x, y) + 0.035, 0.5 * (wing_upper_z(x, y) + wing_lower_z(x, y)) + offset))

        ja = Vector((sign * 0.56, 1.52, mid_z(sign * 0.56, 1.52, -0.02)))
        jm = Vector((sign * 1.06, 1.50, mid_z(sign * 1.06, 1.50, -0.01)))
        jb = Vector((sign * 1.46, 1.46, mid_z(sign * 1.46, 1.46, 0.0)))
        well_parts.append(cylinder_between(f"RetractJackBody_{sfx}", ja, jm, 0.018, exterior, mats["wheel_well_rib"], vertices=10))
        well_parts.append(cylinder_between(f"RetractJackRod_{sfx}", jm, jb, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 0.52, 1.66, mid_z(sign * 0.52, 1.66, 0.01)),
            (sign * 0.92, 1.62, mid_z(sign * 0.92, 1.62, 0.01)),
            (sign * 1.38, 1.52, mid_z(sign * 1.38, 1.52, 0.01)),
        ]
        well_parts.append(tube_from_points(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    return well_parts


def build_p51d_exterior_details(
    fuselage_front: bpy.types.Object,
    fuselage_rear: bpy.types.Object,
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build P-51D-25 specific details missing from lp41:
      - 12x V-1650 Packard Merlin exhaust stubs + shrouds + dark bores
      - 6x .50 cal Browning M2 wing gun ports + gun-metal barrels
      - Nose chin carburettor scoop + dark screen
      - Ventral radiator core matrix + splitter lip + rear exit flap
      - Starboard wing L-pitot mast/tube, dorsal antenna mast, tailwheel well liner
      - Wingtip & rudder navigation light lenses
    """
    parts: list[bpy.types.Object] = []

    # BVH of fuselage_front for exact surface anchoring
    fuselage_front.data.calc_loop_triangles()
    ff_verts = [fuselage_front.matrix_world @ v.co for v in fuselage_front.data.vertices]
    ff_tris = [tuple(t.vertices) for t in fuselage_front.data.loop_triangles]
    bvh_ff = BVHTree.FromPolygons(ff_verts, ff_tris, all_triangles=True)

    # BVH of wing_obj for exact leading-edge gun & pitot anchoring
    wing_obj.data.calc_loop_triangles()
    w_verts = [wing_obj.matrix_world @ v.co for v in wing_obj.data.vertices]
    w_tris = [tuple(t.vertices) for t in wing_obj.data.loop_triangles]
    bvh_w = BVHTree.FromPolygons(w_verts, w_tris, all_triangles=True)

    # 1. 12x Packard Merlin V-1650-7 exhaust stacks (6 per bank) + shroud plates
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # Longitudinal exhaust shroud backing channel
        shroud_pts = []
        for k in range(7):
            sy = 2.40 + k * 0.21
            hit, _, _, _ = bvh_ff.ray_cast(Vector((sign * 1.5, sy, 0.01)), Vector((-sign, 0.0, 0.0)), 2.5)
            sx = hit.x if hit else sign * 0.42
            shroud_pts.append((sx + sign * 0.004, sy, 0.015))
        parts.append(tube_from_points(f"ExhaustShroud_{sfx}", shroud_pts, 0.024, exterior, mats["dark"], resolution=1))

        for i in range(6):
            ey = 3.55 - i * 0.205
            ez = 0.018 - i * 0.002
            hit, _, _, _ = bvh_ff.ray_cast(Vector((sign * 1.5, ey, ez)), Vector((-sign, 0.0, 0.0)), 2.5)
            sx = hit.x if hit else sign * 0.42
            p0 = Vector((sx - sign * 0.025, ey + 0.025, ez + 0.004))
            p1 = Vector((sx + sign * 0.068, ey - 0.088, ez - 0.010))
            parts.append(cylinder_between(f"ExhaustStub_{sfx}_{i}", p0, p1, 0.026, exterior, mats["hot_steel"], vertices=12))
            p_bore = p1 + (p1 - p0).normalized() * 0.003
            parts.append(cylinder_between(f"ExhaustBore_{sfx}_{i}", p1.lerp(p0, 0.22), p_bore, 0.019, exterior, mats["exhaust_bore"], vertices=10))

    # 2. Nose chin carburettor intake scoop (Y = 3.48 .. 3.92, X = 0, Z ≈ -0.60)
    parts.append(box("ChinScoopHousing", (0.0, 3.74, -0.605), (0.19, 0.40, 0.065), exterior, mats["airframe"]))
    parts.append(box("ChinScoopMouth", (0.0, 3.93, -0.605), (0.16, 0.04, 0.046), exterior, mats["exhaust_bore"]))

    # 3. 6x .50 cal Browning M2 wing gun ports & barrels (3 per wing, staggered slightly,
    #    all outboard of the 1.70 m propeller disc radius — Spec 0091 / ADR-0045 Pillar A)
    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        for idx, (gx, prog) in enumerate(((1.88, 0.068), (2.12, 0.052), (2.35, 0.042))):
            px = sign * gx
            # Raycast backward from ahead of LE to find exact leading-edge nose point
            hits = []
            for z_try in (-0.64, -0.60, -0.56, -0.52, -0.48, -0.44, -0.40):
                h, _, _, _ = bvh_w.ray_cast(Vector((px, 3.0, z_try)), Vector((0.0, -1.0, 0.0)), 2.5)
                if h is not None:
                    hits.append(h)
            if hits:
                le_pt = max(hits, key=lambda p: p.y)
            else:
                le_pt = Vector((px, 1.88, -0.54))
            p_in = Vector((px, le_pt.y - 0.10, le_pt.z))
            p_out = Vector((px, le_pt.y + prog, le_pt.z))
            parts.append(cylinder_between(f"GunShroud_{sfx}_{idx}", p_in, Vector((px, le_pt.y + 0.014, le_pt.z)), 0.029, exterior, mats["exhaust_bore"], vertices=12))
            parts.append(cylinder_between(f"GunBarrel_{sfx}_{idx}", p_in, p_out, 0.017, exterior, mats["gun_metal"], vertices=12))

    # 4. Ventral radiator scoop internals (core matrix + boundary-layer splitter + rear exit door)
    parts.append(box("RadiatorCore", (0.0, 0.40, -1.095), (0.66, 0.09, 0.21), exterior, mats["exhaust_bore"]))
    parts.append(box("RadiatorSplitter", (0.0, 0.47, -0.965), (0.64, 0.14, 0.014), exterior, mats["metal_strut"]))
    parts.append(box("RadiatorExitCavity", (0.0, -1.62, -0.94), (0.34, 0.20, 0.12), exterior, mats["exhaust_bore"]))
    parts.append(
        box("RadiatorExitFlap", (0.0, -1.72, -0.98), (0.36, 0.24, 0.016), exterior, mats["airframe"],
            rotation=(math.radians(-24.0), 0.0, 0.0))
    )

    # 5. Starboard wing L-shaped Pitot tube (under wing at X=+3.60 m)
    h_pit, _, _, _ = bvh_w.ray_cast(Vector((3.60, 1.45, -2.0)), Vector((0.0, 0.0, 1.0)), 3.0)
    pz = h_pit.z if h_pit else -0.50
    parts.append(cylinder_between("PitotMast", (3.60, 1.45, pz + 0.02), (3.60, 1.45, pz - 0.14), 0.011, exterior, mats["metal_strut"], vertices=10))
    parts.append(cylinder_between("PitotTube", (3.60, 1.44, pz - 0.14), (3.60, 2.08, pz - 0.14), 0.008, exterior, mats["chrome"], vertices=10))

    # 6. Dorsal VHF whip mast behind canopy (Y = -1.02 m)
    fuselage_rear.data.calc_loop_triangles()
    fr_verts = [fuselage_rear.matrix_world @ v.co for v in fuselage_rear.data.vertices]
    fr_tris = [tuple(t.vertices) for t in fuselage_rear.data.loop_triangles]
    bvh_fr = BVHTree.FromPolygons(fr_verts, fr_tris, all_triangles=True)
    h_ant, _, _, _ = bvh_fr.ray_cast(Vector((0.0, -1.04, 2.0)), Vector((0.0, 0.0, -1.0)), 3.0)
    az = h_ant.z if h_ant else 0.50
    parts.append(cylinder_between("AntennaMast", (0.0, -1.04, az - 0.02), (0.0, -1.24, az + 0.42), 0.009, exterior, mats["dark"], vertices=8))

    # 7. Tailwheel well bay liner
    parts.append(box("TailWheelWellLiner", (0.0, -3.12, -0.55), (0.20, 0.88, 0.22), exterior, mats["wheel_well"]))

    # 8. Wingtip navigation lights & rudder tail light
    for sign, name, mat_k in ((-1.0, "NavRed", "port_lens"), (1.0, "NavGreen", "starboard_lens")):
        hx = sign * 5.625
        h_n, _, _, _ = bvh_w.ray_cast(Vector((hx, 1.35, 1.0)), Vector((0.0, 0.0, -1.0)), 2.5)
        nz = h_n.z - 0.02 if h_n else -0.22
        parts.append(box(name, (hx, 1.36, nz), (0.032, 0.075, 0.028), exterior, mats[mat_k]))
    parts.append(box("NavTail", (0.0, -5.09, 0.10), (0.022, 0.045, 0.036), exterior, mats["tail_lens"]))

    return parts


def build_exterior_cockpit_legacy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build exterior-visible cockpit interior & fixed windscreen frames (hidden in hero cockpit view)."""
    parts = [
        box("ExtCockpitFloor", (0.0, 0.14, -0.05), (0.48, 1.08, 0.04), exterior, mats["interior"]),
        box("ExtCockpitWallL", (-0.24, 0.14, 0.14), (0.03, 1.04, 0.34), exterior, mats["interior"]),
        box("ExtCockpitWallR", (0.24, 0.14, 0.14), (0.03, 1.04, 0.34), exterior, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.42, 0.22), (0.34, 0.04, 0.40), exterior, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.72, 0.20), (0.44, 0.04, 0.44), exterior, mats["interior"]),
        box("ExtCockpitDash", (0.0, 0.68, 0.41), (0.44, 0.06, 0.30), exterior, mats["cockpit_dark"]),
        box("ExtCoaming", (0.0, 0.78, 0.56), (0.44, 0.14, 0.05), exterior, mats["leather"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtGunsight", (0.0, 0.72, 0.65), (0.11, 0.13, 0.07), exterior, mats["cockpit_dark"]),
        box("ExtSeatPan", (0.0, -0.16, 0.06), (0.36, 0.36, 0.06), exterior, mats["leather"]),
        box("ExtSeatBack", (0.0, -0.34, 0.32), (0.32, 0.06, 0.44), exterior, mats["interior"]),
        box("ExtArmourPlate", (0.0, -0.38, 0.36), (0.28, 0.03, 0.50), exterior, mats["cockpit_dark"]),
        box("ExtHeadrest", (0.0, -0.36, 0.64), (0.16, 0.08, 0.11), exterior, mats["leather"]),
        cylinder_between("ExtControlStick", (0.0, 0.34, -0.02), (0.0, 0.28, 0.35), 0.018, exterior, mats["cockpit_dark"], vertices=10),
    ]
    return parts


def build_fallback_cockpit(cockpit_col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Lightweight fallback cockpit + 7 live needles for --legacy-cockpit."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit_col)
    parts = [
        box("LegacyFloor", (0.0, 0.10, -0.06), (0.60, 1.30, 0.04), cockpit_col, mats["interior"]),
        box("LegacyPanel", (0.0, 0.65, 0.43), (0.50, 0.04, 0.34), cockpit_col, mats["cockpit_dark"]),
        box("LegacySeat", (0.0, -0.32, 0.24), (0.38, 0.06, 0.44), cockpit_col, mats["leather"]),
    ]
    static = join_meshes("CockpitStatic", parts, cockpit_col)
    parent_keep(static, root)
    needles = [
        ("NeedleAirspeed", (-0.17, 0.625, 0.50), 0.030),
        ("NeedleAltimeter", (-0.06, 0.625, 0.50), 0.030),
        ("NeedleRpm", (0.06, 0.625, 0.50), 0.030),
        ("NeedleManifold", (0.17, 0.625, 0.50), 0.030),
        ("NeedleCoolant", (-0.17, 0.625, 0.38), 0.030),
        ("NeedleFuel", (-0.06, 0.625, 0.38), 0.030),
        ("NeedleOil", (0.06, 0.625, 0.38), 0.030),
    ]
    for nname, pos, length in needles:
        nd = gauge_needle(nname, pos, length, cockpit_col, mats["needle"])
        parent_keep(nd, root)
    return root


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    lp41_blend = os.path.join(root, "art", "reference-models", "p51d-lp41", "p51d-lp41.blend")
    model_dir = os.path.join(root, "game", "assets", "aircraft", ID, "model")
    source_dir = os.path.join(root, "art", "aircraft", ID)
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    # 1. Open CC BY 3.0 lp41 source scene & evaluate clean world-space geometry.
    bpy.ops.wm.open_mainfile(filepath=lp41_blend)
    xf = lp41_to_iron_skies_matrix()
    depsgraph = bpy.context.evaluated_depsgraph_get()

    src = {}
    # Airframe & control surfaces (SUBSURF level 2 for crisp curvature, then selective decimate)
    src["fuselage"] = bake_evaluated_mesh(bpy.data.objects["fuselage"], xf, depsgraph, subsurf_level=2, disable_solidify=True)
    src["wings"] = bake_evaluated_mesh(bpy.data.objects["Wings"], xf, depsgraph, subsurf_level=2)
    src["wing_fillets"] = bake_evaluated_mesh(bpy.data.objects["wings.renfort"], xf, depsgraph, subsurf_level=2)
    src["flaps"] = bake_evaluated_mesh(bpy.data.objects["Wings.volets"], xf, depsgraph, subsurf_level=2)
    src["aileron_l"] = bake_evaluated_mesh(bpy.data.objects["wings.aileron.L"], xf, depsgraph, subsurf_level=2)
    src["aileron_r"] = bake_evaluated_mesh(bpy.data.objects["wings.aileron.R"], xf, depsgraph, subsurf_level=2)
    src["tailplane"] = bake_evaluated_mesh(bpy.data.objects["Stabiliser"], xf, depsgraph, subsurf_level=2)
    src["tail_fillets"] = bake_evaluated_mesh(bpy.data.objects["renfStab"], xf, depsgraph, subsurf_level=2)
    src["elevators"] = bake_evaluated_mesh(bpy.data.objects["stabiliser.aileron"], xf, depsgraph, subsurf_level=2)
    src["rudder"] = bake_evaluated_mesh(bpy.data.objects["derive"], xf, depsgraph, subsurf_level=2)
    src["rudder_axis"] = bake_evaluated_mesh(bpy.data.objects["derive.axe"], xf, depsgraph)
    src["spinner"] = bake_evaluated_mesh(bpy.data.objects["cone.helice"], xf, depsgraph, subsurf_level=2)
    src["prop"] = bake_evaluated_mesh(bpy.data.objects["helice"], xf, depsgraph)

    # Canopy glass & framing
    src["hood_glass"] = bake_evaluated_mesh(bpy.data.objects["Cockpit.Glass"], xf, depsgraph, subsurf_level=2)
    src["hood_frame"] = bake_evaluated_mesh(bpy.data.objects["cockpit.Frame"], xf, depsgraph, subsurf_level=2)
    src["wind_front"] = bake_evaluated_mesh(bpy.data.objects["cockpit.vitreAV"], xf, depsgraph, subsurf_level=2)
    src["wind_sides"] = bake_evaluated_mesh(bpy.data.objects["Cockpit.VitresLaterales"], xf, depsgraph, subsurf_level=2)

    # Landing gear (SUBSURF level 1 keeps detailed hardware lean)
    for key, obj_name, lvl in (
        ("lg_support", "LG.support", 1),
        ("lg_damper", "LG.corps_damper", 1),
        ("lg_piston", "LG.piston", 1),
        ("lg_scissor_a", "LG.brasA", 1),
        ("lg_scissor_b", "LG.brasB", 1),
        ("lg_hub", "LG.roue", 1),
        ("lg_tyre", "LG.pneu", 1),
        ("lg_door_out", "LG.Volet", 1),
        ("lg_door_in", "LG.GdVolet", 1),
        ("lg_door_link", "LG.tirantsVolet", 1),
        ("rlg_corps", "RLG.corps", 1),
        ("rlg_fork", "RLG.AxeRoue", 1),
        ("rlg_hub", "RLG.roue", 1),
        ("rlg_tyre", "RLG.pneu", 1),
        ("rlg_jack_body", "RLG.corpsVerin", 1),
        ("rlg_jack_rod", "RLG.tigeVerin", 1),
        ("rlg_doors", "LG.voletsAR", 1),
    ):
        src[key] = bake_evaluated_mesh(bpy.data.objects[obj_name], xf, depsgraph, subsurf_level=lvl)

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes.
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(texture_dir)

    # --- Fuselage (decimate intact hull first, then bisect seamlessly) ---
    fuse_raw = build_mesh_obj(
        "FuselageIntact", *src["fuselage"], exterior, mats["airframe"],
        decimate_ratio=0.44, split_angle_deg=48.0,
    )
    fuselage_front, fuselage_center, fuselage_rear = slice_fuselage(
        fuse_raw, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"]
    )

    # --- Wings, Fillets, Tailplane, Spinner (centered on nose cowl axis) ---
    wing_obj = build_mesh_obj("Wing", *src["wings"], exterior, mats["airframe"], decimate_ratio=0.95, split_angle_deg=32.0)
    wing_fillets = build_mesh_obj("WingFillets", *src["wing_fillets"], exterior, mats["airframe"], decimate_ratio=0.32, split_angle_deg=35.0)
    tailplane_obj = build_mesh_obj("Tailplane", *src["tailplane"], exterior, mats["airframe"], decimate_ratio=0.28, split_angle_deg=32.0)
    tail_fillets = build_mesh_obj("TailFillets", *src["tail_fillets"], exterior, mats["airframe"], decimate_ratio=0.30, split_angle_deg=35.0)

    # Spinner: recenter perfectly onto nose cowl axis (0.0, Y, -0.057) so spin has zero wobble
    sp_verts, sp_faces = src["spinner"]
    sp_cx = 0.5 * (min(v.x for v in sp_verts) + max(v.x for v in sp_verts))
    sp_cz = 0.5 * (min(v.z for v in sp_verts) + max(v.z for v in sp_verts))
    nose_cowl_z = -0.057
    sp_verts = [Vector((v.x - sp_cx, v.y, v.z + (nose_cowl_z - sp_cz))) for v in sp_verts]
    spinner_obj = build_mesh_obj("Spinner", sp_verts, sp_faces, exterior, mats["airframe"], decimate_ratio=1.0, split_angle_deg=45.0)

    # --- Control surfaces with exact 3D leading-edge / rudder-post hinge pivots ---
    (fl_v, fl_f), (fr_v, fr_f) = split_LR_faces(*src["flaps"])
    (el_v, el_f), (er_v, er_f) = split_LR_faces(*src["elevators"])
    # Note: after 180 Z rotation, wings.aileron.L is -X (port) and wings.aileron.R is +X (starboard)
    al_v, al_f = src["aileron_l"]
    ar_v, ar_f = src["aileron_r"]

    build_mesh_obj("FlapL", fl_v, fl_f, exterior, mats["airframe"], pivot=fit_leading_edge_pivot(fl_v), split_angle_deg=30.0)
    build_mesh_obj("FlapR", fr_v, fr_f, exterior, mats["airframe"], pivot=fit_leading_edge_pivot(fr_v), split_angle_deg=30.0)
    build_mesh_obj("ElevatorL", el_v, el_f, exterior, mats["airframe"], pivot=fit_leading_edge_pivot(el_v), decimate_ratio=0.65, split_angle_deg=30.0)
    build_mesh_obj("ElevatorR", er_v, er_f, exterior, mats["airframe"], pivot=fit_leading_edge_pivot(er_v), decimate_ratio=0.65, split_angle_deg=30.0)

    rax_v, _ = src["rudder_axis"]
    rudder_pivot = Vector((
        0.0,
        sum(v.y for v in rax_v) / len(rax_v),
        0.5 * (min(v.z for v in rax_v) + max(v.z for v in rax_v)),
    ))
    build_mesh_obj("Rudder", *src["rudder"], exterior, mats["airframe"], pivot=rudder_pivot, decimate_ratio=0.35, split_angle_deg=32.0)

    # --- Recessed Main Wheel Wells + ExteriorStatic ---
    well_hw_parts = build_wing_wheel_wells(wing_obj, mats, exterior)

    # Ailerons: lp41's are plain slabs whose flat, slanted front face mates a flat cut in
    # the wing, so any deflection opened a V-gap or pushed the slab through the skin, and
    # its subsurf (level 2) rounds the open slab's trailing-edge corners. Re-loft them from
    # the wing + old-aileron envelope around a straight hinge on the old upper gap line,
    # with a round nose turning inside a closed cove and the straight trailing edge fitted
    # clear of the rounded corners.
    aileron_coves = []
    for sfx, side, (av, af) in (("L", -1.0, (al_v, al_f)), ("R", 1.0, (ar_v, ar_f))):
        old_ail = build_mesh_obj(f"AileronSrc{sfx}", av, af, exterior, mats["airframe"], split_angle_deg=180.0)
        xs_abs = [abs(v.x) for v in av]
        x_root, x_tip = min(xs_abs), max(xs_abs)
        s0, s1 = x_root + 0.04 * (x_tip - x_root), x_root + 0.96 * (x_tip - x_root)
        gap0, gap1 = section_leading_edges([old_ail], [side * s0, side * s1])
        slope = (gap1 - gap0) / (s1 - s0)
        res = rebuild_trailing_surface(
            f"Aileron{sfx}", side, x_root, x_tip,
            gap0 + slope * (x_root - s0), gap0 + slope * (x_tip - s0),
            [wing_obj], [wing_obj, old_ail], exterior, mats["airframe"],
            cove_name=f"WingCove{sfx}", n_span=16, n_chord=10,
            line_is_axis=True, envelope_min_nz=0.6, te_fit_degree=1,
        )
        aileron_coves.append(res.cove)
        bpy.data.objects.remove(old_ail, do_unlink=True)
    join_meshes("ExteriorStatic", [wing_obj, *aileron_coves, wing_fillets, tailplane_obj, tail_fillets, spinner_obj], exterior)

    # --- ExteriorHardware (Exhausts, 6x .50 M2s, Scoops, Pitot, Antenna, Nav lights, Wells) ---
    ext_details = build_p51d_exterior_details(fuselage_front, fuselage_rear, wing_obj, mats, exterior)
    join_meshes("ExteriorHardware", well_hw_parts + ext_details, exterior)

    # --- 4-Blade Hamilton Standard Propeller (centered on thrust axis, 3.40 m diameter) ---
    pr_v, pr_f = src["prop"]
    pr_cx = 0.5 * (min(v.x for v in pr_v) + max(v.x for v in pr_v))
    pr_cy = 0.5 * (min(v.y for v in pr_v) + max(v.y for v in pr_v))
    pr_cz = 0.5 * (min(v.z for v in pr_v) + max(v.z for v in pr_v))
    pr_rad_scale = 1.70 / max(abs(v.x - pr_cx) for v in pr_v)
    pr_v_scaled = [
        Vector(((v.x - pr_cx) * pr_rad_scale, v.y - pr_cy, (v.z - pr_cz) * pr_rad_scale))
        for v in pr_v
    ]
    prop_pivot = Vector((0.0, pr_cy, nose_cowl_z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    prop_blades = build_mesh_obj(
        "PropellerBlades", pr_v_scaled, pr_f, exterior, mats["prop_blade"],
        pivot=Vector((0.0, 0.0, 0.0)), split_angle_deg=36.0,
    )
    # Assign yellow Hamilton Standard warning tips on outer 13 cm (r > 1.56 m)
    prop_blades.data.materials.append(mats["prop_tip"])
    for poly in prop_blades.data.polygons:
        c = poly.center
        if math.hypot(c.x, c.z) > 1.56:
            poly.material_index = 1
    prop_blades.location = prop_pivot
    parent_keep(prop_blades, prop_empty)

    prop_root = cylinder(
        "PropellerRoot", prop_pivot, 0.16, 0.20, exterior, mats["dark"],
        axis=(0.0, 1.0, 0.0), vertices=20,
    )
    parent_keep(prop_root, prop_empty)

    # --- Clear Split Canopy Glazing (`Canopy` windscreen + `CanopyHood` bubble) ---
    wf_v, wf_f = src["wind_front"]
    ws_v, ws_f = src["wind_sides"]
    wind_front = build_mesh_obj("WindFront", wf_v, wf_f, exterior, mats["glass"], decimate_ratio=0.35, split_angle_deg=60.0)
    wind_sides = build_mesh_obj("WindSides", ws_v, ws_f, exterior, mats["glass"], decimate_ratio=0.35, split_angle_deg=60.0)
    canopy_fixed = join_meshes("Canopy", [wind_front, wind_sides], exterior)

    canopy_hood_empty = empty("CanopyHood", (0.0, 0.0, 0.0), exterior)
    parent_keep(canopy_hood_empty, canopy_fixed)
    hood_glass = build_mesh_obj(
        "CanopyHoodGlass", *src["hood_glass"], exterior, mats["glass"],
        decimate_ratio=0.40, split_angle_deg=60.0,
    )
    parent_keep(hood_glass, canopy_hood_empty)
    hood_frame = build_mesh_obj(
        "CanopyHoodFrame", *src["hood_frame"], exterior, mats["airframe"],
        decimate_ratio=0.45, split_angle_deg=42.0,
    )
    parent_keep(hood_frame, canopy_hood_empty)

    # Exterior cockpit tub & frames hidden automatically in hero cockpit view
    ext_cockpit_parts = build_exterior_cockpit_legacy(mats, exterior)
    join_meshes("CanopyFrameLegacy", ext_cockpit_parts, exterior)

    # --- Main Landing Gear (`GearMainL/R` -> `GearAssemblyL/R` + `GearOleoL/R` + `GearWheelL/R`) ---
    # Split mirrored lp41 gear parts into L (-X) / R (+X)
    lg_splits = {
        k: split_LR_faces(*src[k])
        for k in ("lg_support", "lg_damper", "lg_piston", "lg_scissor_a", "lg_scissor_b",
                  "lg_hub", "lg_tyre", "lg_door_out", "lg_door_in")
    }
    # Mirror single-sided LG.tirantsVolet (+X) to port (-X)
    dl_r_v, dl_r_f = src["lg_door_link"]
    dl_l_v, dl_l_f = mirror_x_geom(dl_r_v, dl_r_f)
    door_links = {"L": (dl_l_v, dl_l_f), "R": (dl_r_v, dl_r_f)}

    squat = MAIN_GEAR_STATIC_SQUAT_M
    for side_idx, sfx in ((0, "L"), (1, "R")):
        sup_v, sup_f = lg_splits["lg_support"][side_idx]
        dmp_v, dmp_f = lg_splits["lg_damper"][side_idx]
        pst_v, pst_f = lg_splits["lg_piston"][side_idx]
        sa_v, sa_f = lg_splits["lg_scissor_a"][side_idx]
        sb_v, sb_f = lg_splits["lg_scissor_b"][side_idx]
        hub_v, hub_f = lg_splits["lg_hub"][side_idx]
        tyr_v, tyr_f = lg_splits["lg_tyre"][side_idx]
        do_v, do_f = lg_splits["lg_door_out"][side_idx]
        di_v, di_f = lg_splits["lg_door_in"][side_idx]
        dl_v, dl_f = door_links[sfx]

        pivot = Vector((
            0.5 * (min(v.x for v in sup_v) + max(v.x for v in sup_v)),
            0.5 * (min(v.y for v in sup_v) + max(v.y for v in sup_v)),
            max(v.z for v in sup_v) - 0.04,
        ))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)

        wheel_center = Vector((
            0.5 * (min(v.x for v in tyr_v) + max(v.x for v in tyr_v)),
            0.5 * (min(v.y for v in tyr_v) + max(v.y for v in tyr_v)),
            0.5 * (min(v.z for v in tyr_v) + max(v.z for v in tyr_v)) + squat,
        ))

        upper_parts = [
            build_mesh_obj(f"GearSup_{sfx}", sup_v, sup_f, exterior, mats["wheel_well_rib"], decimate_ratio=0.18, split_angle_deg=42.0),
            build_mesh_obj(f"GearDmp_{sfx}", dmp_v, dmp_f, exterior, mats["metal_strut"], decimate_ratio=0.15, split_angle_deg=42.0),
            build_mesh_obj(f"GearScA_{sfx}", sa_v, sa_f, exterior, mats["metal_strut"], decimate_ratio=0.12, split_angle_deg=42.0),
            build_mesh_obj(f"GearDoor_{sfx}", do_v, do_f, exterior, mats["airframe"], decimate_ratio=0.85, split_angle_deg=42.0),
            build_mesh_obj(f"GearInnerDoor_{sfx}", di_v, di_f, exterior, mats["airframe"], decimate_ratio=0.35, split_angle_deg=42.0),
            build_mesh_obj(f"GearDoorLink_{sfx}", dl_v, dl_f, exterior, mats["wheel_well_rib"], decimate_ratio=0.25, split_angle_deg=42.0),
        ]
        assembly = join_meshes(f"GearAssembly{sfx}", upper_parts, exterior)
        bpy.context.view_layer.update()
        assembly.data.transform(Matrix.Translation(-pivot) @ assembly.matrix_world)
        assembly.matrix_world = Matrix.Translation(pivot)
        parent_keep(assembly, gear_empty)

        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        pst_shifted = [Vector((v.x, v.y, v.z + squat)) for v in pst_v]
        sb_shifted = [Vector((v.x, v.y, v.z + squat)) for v in sb_v]
        oleo_lower = [
            build_mesh_obj(f"GearPist_{sfx}", pst_shifted, pst_f, exterior, mats["chrome"], decimate_ratio=0.14, split_angle_deg=42.0),
            build_mesh_obj(f"GearScB_{sfx}", sb_shifted, sb_f, exterior, mats["metal_strut"], decimate_ratio=0.12, split_angle_deg=42.0),
        ]
        oleo_piston = join_meshes(f"GearOleoPiston{sfx}", oleo_lower, exterior)
        bpy.context.view_layer.update()
        oleo_piston.data.transform(Matrix.Translation(-wheel_center) @ oleo_piston.matrix_world)
        oleo_piston.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(oleo_piston, oleo_empty)

        wheel_empty = empty(f"GearWheel{sfx}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        tyr_shifted = [Vector((v.x, v.y, v.z + squat)) for v in tyr_v]
        hub_shifted = [Vector((v.x, v.y, v.z + squat)) for v in hub_v]
        wheel_parts = [
            build_mesh_obj(f"GearTyre_{sfx}", tyr_shifted, tyr_f, exterior, mats["tyre"], decimate_ratio=0.11, split_angle_deg=48.0),
            build_mesh_obj(f"GearHub_{sfx}", hub_shifted, hub_f, exterior, mats["metal_hub"], decimate_ratio=0.26, split_angle_deg=42.0),
        ]
        wheel_mesh = join_meshes(f"GearTyreHub{sfx}", wheel_parts, exterior)
        bpy.context.view_layer.update()
        wheel_mesh.data.transform(Matrix.Translation(-wheel_center) @ wheel_mesh.matrix_world)
        wheel_mesh.matrix_world = Matrix.Translation(wheel_center)
        parent_keep(wheel_mesh, wheel_empty)

    # --- Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail` -> `GearTyreHubTail`) ---
    tsquat = TAIL_GEAR_STATIC_SQUAT_M
    rc_v, rc_f = src["rlg_corps"]
    rf_v, rf_f = src["rlg_fork"]
    rt_v, rt_f = src["rlg_tyre"]
    rh_v, rh_f = src["rlg_hub"]
    rj_v, rj_f = src["rlg_jack_body"]
    rr_v, rr_f = src["rlg_jack_rod"]
    rd_v, rd_f = src["rlg_doors"]

    tail_pivot = Vector((
        0.0,
        0.5 * (min(v.y for v in rc_v) + max(v.y for v in rc_v)),
        max(v.z for v in rc_v),
    ))
    tail_empty = empty("GearTail", tail_pivot, exterior)

    tail_wheel_center = Vector((
        0.0,
        0.5 * (min(v.y for v in rt_v) + max(v.y for v in rt_v)),
        0.5 * (min(v.z for v in rt_v) + max(v.z for v in rt_v)) + tsquat,
    ))

    tail_upper_parts = [
        build_mesh_obj("TailCorps", rc_v, rc_f, exterior, mats["wheel_well_rib"], decimate_ratio=0.18, split_angle_deg=42.0),
        build_mesh_obj("TailFork", [Vector((v.x, v.y, v.z + tsquat * 0.7)) for v in rf_v], rf_f, exterior, mats["metal_strut"], decimate_ratio=0.06, split_angle_deg=42.0),
        build_mesh_obj("TailJackB", rj_v, rj_f, exterior, mats["wheel_well_rib"], decimate_ratio=0.40, split_angle_deg=42.0),
        build_mesh_obj("TailJackR", rr_v, rr_f, exterior, mats["chrome"], decimate_ratio=0.60, split_angle_deg=42.0),
        build_mesh_obj("TailDoors", rd_v, rd_f, exterior, mats["airframe"], decimate_ratio=0.80, split_angle_deg=42.0),
    ]
    tail_assembly = join_meshes("GearAssemblyTail", tail_upper_parts, exterior)
    bpy.context.view_layer.update()
    tail_assembly.data.transform(Matrix.Translation(-tail_pivot) @ tail_assembly.matrix_world)
    tail_assembly.matrix_world = Matrix.Translation(tail_pivot)
    parent_keep(tail_assembly, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    # Center tail tyre/hub cleanly on X=0
    rt_cx = 0.5 * (min(v.x for v in rt_v) + max(v.x for v in rt_v))
    tail_wheel_parts = [
        build_mesh_obj("TailTyre", [Vector((v.x - rt_cx, v.y, v.z + tsquat)) for v in rt_v], rt_f, exterior, mats["tyre"], decimate_ratio=0.15, split_angle_deg=48.0),
        build_mesh_obj("TailHub", [Vector((v.x - rt_cx, v.y, v.z + tsquat)) for v in rh_v], rh_f, exterior, mats["metal_hub"], decimate_ratio=0.35, split_angle_deg=42.0),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tail_wheel_parts, exterior)
    bpy.context.view_layer.update()
    tail_wheel_mesh.data.transform(Matrix.Translation(-tail_wheel_center) @ tail_wheel_mesh.matrix_world)
    tail_wheel_mesh.matrix_world = Matrix.Translation(tail_wheel_center)
    parent_keep(tail_wheel_mesh, tail_wheel_empty)

    # --- Fallback cockpit + DamageSmokeAnchor ---
    build_fallback_cockpit(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.85, 0.05), exterior)

    # 3. Shared 4K UV atlas for every airframe-painted mesh + standard UVs for hardware.
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K world-space AO + 4K geometry buffers, then synthesize 4K photoreal PBR maps!
    ao_path = os.path.join(texture_dir, "p51d_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-p51d/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_p51d_skin.py"),
                cache_dir,
                texture_dir,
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

    # Slim the sliding hood's lower frame after the atlas unwrap/bake (the moved faces
    # take the glass material; the remaining frame keeps its atlas UVs), then strip
    # the lp41 inner solidify walls/rims from Canopy & CanopyHoodGlass so interior
    # BVH raycasts have odd parity (`canopy_tree.inside(eye) == True`).
    moved = trim_hood_frame_skirt(hood_frame, hood_glass)
    print(f"CanopyHoodFrame skirt trim: {moved} faces moved to CanopyHoodGlass")
    for glass_obj in (canopy_fixed, hood_glass):
        dropped = strip_solidified_inner_shell(glass_obj)
        print(f"{glass_obj.name} single-shell strip: {dropped} faces removed")

    # 5. Scene metadata, save .blend, and export LOD0 GLB.
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "North American P-51D-25 Mustang"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "P-51D-25-NA (352nd FG / 328th FS PE-H, 473108, CC BY 3.0 lp41 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = os.path.join(model_dir, f"{ID}_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    total_tris = 0
    for obj in objects:
        if obj.type == "MESH":
            obj.data.calc_loop_triangles()
            total_tris += len(obj.data.loop_triangles)
    print(f"Wrote {glb_path} ({total_tris} tris)")
    print(f"Wrote {blend_path}")


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
    import numpy as np

    collection = objects[0].users_collection[0]
    copies = []
    for obj in objects:
        airframe_slots = {
            i for i, m in enumerate(obj.data.materials) if m and m.name == "airframe"
        }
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

        # Tags: 0=fuselage, 1=wing/fillet, 2=fin/tailplane,
        #       3=spinner, 4=canopy_frame, 5=control_surfaces, 6=gear_door
        name = obj.name
        if name.startswith("Fuselage"):
            base_tag = 0
        elif name in ("Rudder", "ElevatorL", "ElevatorR", "FlapL", "FlapR", "AileronL", "AileronR"):
            base_tag = 5
        elif name.startswith("Canopy"):
            base_tag = 4
        elif name.startswith(("Gear", "TailDoors", "RadiatorExitFlap")):
            base_tag = 6
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = base_tag
            if base_tag == 1:
                if ctr.y > 4.05:
                    t = 3
                elif ctr.y < -3.0:
                    t = 2
            elif base_tag == 0 and ctr.y < -3.60 and ctr.z > 0.35:
                t = 2
            val = (t / 10.0, 1.0, 0.0, 1.0)
            for li in poly.loop_indices:
                col_attr.data[li].color = val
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
    scene.render.bake.margin = 16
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
        print(f"[p51d] baked {out_npy} ({arr.shape})")

    def setup_pos(nodes, links, emit):
        geom = nodes.new("ShaderNodeNewGeometry")
        add = nodes.new("ShaderNodeVectorMath")
        add.operation = "ADD"
        add.inputs[1].default_value = (10.0, 10.0, 10.0)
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


def strip_solidified_inner_shell(
    obj: bpy.types.Object,
    min_island_area: float = 0.05,
) -> int:
    """Remove inner solidified glass shells and thin solidify rim caps from `obj`.

    The lp41 glass meshes were modeled with ~11 mm thickness; after EdgeSplit each
    outer surface, inner surface, and perimeter rim strip is its own connected
    island. Keeping only large outward-facing islands leaves a single-surface shell
    with clean odd ray-hit parity (`canopy_tree.inside(eye) == True`) while keeping
    the double-sided glass material intact. Idempotent. Returns removed face count.
    """
    to_world = obj.matrix_world.copy()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(to_world)
    bm.faces.ensure_lookup_table()
    bm.normal_update()

    is_windscreen = obj.name == "Canopy"
    seen: set[bmesh.types.BMFace] = set()
    drop: list[bmesh.types.BMFace] = []
    for start in bm.faces:
        if start in seen:
            continue
        stack = [start]
        seen.add(start)
        comp: list[bmesh.types.BMFace] = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for edge in cur.edges:
                for lf in edge.link_faces:
                    if lf not in seen:
                        seen.add(lf)
                        stack.append(lf)
        area = sum(f.calc_area() for f in comp)
        dots: list[float] = []
        for f in comp:
            c = f.calc_center_median()
            ref_y = c.y - (c.y - 1.05) * 0.6 if is_windscreen else c.y
            radial = Vector((c.x, c.y - ref_y, c.z - 0.45))
            if radial.length_squared > 1e-10:
                dots.append(f.normal.dot(radial.normalized()))
        mean_dot = sum(dots) / len(dots) if dots else 0.0
        if area < min_island_area or mean_dot <= 0.0:
            drop.extend(comp)

    if not drop:
        bm.free()
        return 0

    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.transform(to_world.inverted())
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(drop)


def _update_saved_blend(fn) -> None:
    """Open `art/aircraft/p51d-25/p51d-25.blend`, run `fn()`, save blend, and re-export LOD0."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    blend_path = os.path.join(root, "art", "aircraft", ID, f"{ID}.blend")
    glb_path = os.path.join(root, "game", "assets", "aircraft", ID, "model", f"{ID}_lod0.glb")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    fn()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    objects = (collection_objects(bpy.data.collections["EXTERIOR"])
               + collection_objects(bpy.data.collections["COCKPIT"]))
    export_glb(glb_path, objects)
    print(f"Wrote {glb_path}")
    print(f"Wrote {blend_path}")


def trim_hood_skirt_from_blend() -> None:
    """Apply `trim_hood_frame_skirt` to the saved source scene and re-export LOD0."""
    def _apply() -> None:
        moved = trim_hood_frame_skirt(bpy.data.objects["CanopyHoodFrame"], bpy.data.objects["CanopyHoodGlass"])
        print(f"CanopyHoodFrame skirt trim: {moved} faces moved to CanopyHoodGlass")

    _update_saved_blend(_apply)


def fix_canopy_from_blend() -> None:
    """Strip inner solidify shells from `Canopy` and `CanopyHoodGlass` and re-export LOD0."""
    def _apply() -> None:
        for name in ("Canopy", "CanopyHoodGlass"):
            dropped = strip_solidified_inner_shell(bpy.data.objects[name])
            print(f"{name} single-shell strip: {dropped} faces removed")

    _update_saved_blend(_apply)


def shift_gun_ports_from_blend() -> None:
    """Shift the 6 .50 M2 wing barrels/shrouds in `ExteriorHardware` outboard of R_prop (1.70 m)."""
    def _apply() -> None:
        es = bpy.data.objects["ExteriorStatic"]
        es.data.calc_loop_triangles()
        verts = [es.matrix_world @ v.co for v in es.data.vertices]
        tris = [tuple(t.vertices) for t in es.data.loop_triangles]
        bvh_w = BVHTree.FromPolygons(verts, tris, all_triangles=True)

        hw = bpy.data.objects["ExteriorHardware"]
        bm = bmesh.new()
        bm.from_mesh(hw.data)
        bm.verts.ensure_lookup_table()
        seen: set[bmesh.types.BMVert] = set()
        # Map old stations (1.25, 1.70, 2.15) -> new outboard stations (1.88, 2.12, 2.35).
        station_map = (
            (1.25, 1.88, 0.068),
            (1.70, 2.12, 0.052),
            (2.15, 2.35, 0.042),
        )
        moved = 0
        for v in bm.verts:
            if v in seen:
                continue
            stack = [v]
            seen.add(v)
            comp: list[bmesh.types.BMVert] = []
            while stack:
                cur = stack.pop()
                comp.append(cur)
                for e in cur.link_edges:
                    other = e.other_vert(cur)
                    if other not in seen:
                        seen.add(other)
                        stack.append(other)
            if len(comp) != 24:
                continue
            xs = [p.co.x for p in comp]
            ys = [p.co.y for p in comp]
            zs = [p.co.z for p in comp]
            cx = 0.5 * (min(xs) + max(xs))
            cy_min, cy_max = min(ys), max(ys)
            cz = 0.5 * (min(zs) + max(zs))
            if not (1.70 < cy_max < 2.20 and -0.68 < cz < -0.45):
                continue
            sign = -1.0 if cx < 0.0 else 1.0
            for old_gx, new_gx, prog in station_map:
                if abs(abs(cx) - old_gx) < 0.05:
                    px = sign * new_gx
                    hits = []
                    for z_i in range(-70, -35, 2):
                        h, _, _, _ = bvh_w.ray_cast(Vector((px, 3.5, z_i / 100.0)), Vector((0.0, -1.0, 0.0)), 3.0)
                        if h is not None:
                            hits.append(h)
                    le_pt = max(hits, key=lambda p: p.y)
                    # Determine whether this island is a barrel (longer) or shroud (wider/shorter).
                    is_shroud = (max(xs) - min(xs)) > 0.045
                    target_y_max = le_pt.y + (0.014 if is_shroud else prog)
                    delta = Vector((px - cx, target_y_max - cy_max, le_pt.z - cz))
                    for p in comp:
                        p.co += delta
                    moved += 1
                    if not is_shroud:
                        print(
                            f"[p51d] barrel {('L' if sign < 0 else 'R')} |X|={new_gx:.2f} -> "
                            f"tip Body=({target_y_max:.3f}, {px:.3f}, {-le_pt.z:.3f})"
                        )
                    break

        assert moved == 12, f"Expected 12 gun barrel/shroud islands, moved {moved}"
        bm.to_mesh(hw.data)
        bm.free()
        hw.data.update()

    _update_saved_blend(_apply)


if __name__ == "__main__":
    cli_args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--trim-hood-skirt-from-blend" in cli_args:
        trim_hood_skirt_from_blend()
    elif "--fix-canopy-from-blend" in cli_args:
        fix_canopy_from_blend()
    elif "--shift-gun-ports-from-blend" in cli_args:
        shift_gun_ports_from_blend()
    else:
        main()
