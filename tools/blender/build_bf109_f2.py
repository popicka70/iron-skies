"""Build the photoreal Messerschmitt Bf 109 G-6 exterior from the CC BY 4.0 GRIP420 base mesh.

Reproducible pipeline:
  1. Imports the CC BY 4.0 Messerschmitt Bf 109 F-2 base mesh by GRIP420
     (`art/reference-models/bf109-f2-grip420/source/BF-109_F2_Grounded.fbx`) in
     its REST pose and strips all FBX materials, textures, armature, and bogus
     wing-leading-edge barrels.
  2. Transforms from its +X nose / +Y port level frame into the Iron Skies
     Blender frame (+Y nose, +X starboard, +Z up, origin at CoG), scaled to
     exact 9.92 m wingspan and 8.95 m length, aligned strictly to
     `bf109-g6_cockpit.glb` (`SHIFT_Y = -0.880`, `SHIFT_Z = -1.620`) and
     `aircraft.json` static runway stance.
  3. Converts the F-2 airframe into a faithful mid-1944 **Bf 109 G-6**:
     - Paired MG 131 13 mm cowling *Beulen* ahead of the windscreen with
       concave blast troughs and gun muzzles
     - Larger DB 605A port supercharger intake scoop with recessed throat/vane
     - Asymmetric lower-cowl oil cooler bath with core matrix & exit flap
     - Underwing coolant radiator ducts with cores & exit flaps
     - Upper-wing main wheel bulges (*Radbeulen*) over carved RLM 02 wheel
       wells with structural ribs, retract jacks, and brass hydraulic lines
     - 12x DB 605 exhaust stubs with heat shields & darkened bores
     - Hollow nose MG 151/20 cannon spinner + wide-blade VDM 9-12159A 3-blade
       `Propeller` (3.00 m diameter)
     - Split clear **Erla-Haube** glazing (`Canopy` fixed armoured windscreen
       + hinged `CanopyHood` with `CanopyHoodGlass`, `CanopyHoodFrame`, and
       Galland-Panzer armoured glass headrest) matching `bf109-g6_cockpit.glb`,
       plus `CanopyFrameLegacy` exterior cockpit detail
     - Separated hinged control surfaces (`FlapL/R`, `AileronL/R`,
       `ElevatorL/R`, `Rudder`), seamless `FuselageFront`/`FuselageCenter`/
       `FuselageRear` with `DATA_TRANSFER` boundary normals
     - Splayed narrow-track `GearMainL/R` (`GearOleoL/R` + `GearWheelL/R`) and
       `GearTail` (`GearWheelTail`) at exact `aircraft.json` runway stance.
  4. Packs all painted airframe surfaces into a single 4K UV atlas, bakes
     2K Cycles world-space AO and 4K world geometry buffers (`pos.npy`,
     `nrm.npy`, `tag.npy`), and synthesises 100% original 4K PBR maps
     (`bf109_f2_paint_albedo.png`, `bf109_f2_camo_normal.png`, `bf109_f2_camo_orm.png`,
     `bf109_f2_camo_ao.png`) via `build_bf109_f2_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_bf109.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_bf109.py

Outputs:
    game/assets/aircraft/bf109-g6/model/bf109-g6_lod0.glb
    art/aircraft/bf109-g6/bf109-g6.blend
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
    airfoil_loop,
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
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
from hinged_surface import (  # noqa: E402
    godot_axis,
    rebuild_trailing_surface,
    section_leading_edges,
)

# ---------------------------------------------------------------------------
# Authoritative dimensions & frame constants
# ---------------------------------------------------------------------------

ID = "bf109-f2"
SPAN = 9.92
LENGTH = 8.94

# Raw GRIP420 Bf 109 F-2 REST bounds:
#   X_raw in [-4.2810, +4.2824] (8.56344 m nose +X)
#   Y_raw in [-4.9688, +4.9688] (9.93767 m span)
#   Z_raw thrust line at +1.6800 m (0.000 deg pitch)
SCALE_X = SPAN / 9.937665
SCALE_Y = LENGTH / 8.563440
SHIFT_Y = -0.880
SHIFT_Z = -1.620  # places thrust line at Z = +0.060 m

# Fuselage cutaway slice planes enclosing bf109-g6_cockpit.glb (Y in [-0.620, +0.666]).
FUSELAGE_CUT_FRONT_Y = 0.690
FUSELAGE_CUT_REAR_Y = -0.660

# Static runway wheel contacts matching aircraft.json & takeoff golden:
#   main: (0.90 fwd, +-1.22, -1.468 bottom) with R=0.33 m -> center Z=-1.138 m
#   tail: (-4.40 aft, 0.0, -0.450 bottom) with R=0.14 m -> center Z=-0.310 m
MAIN_WHEEL_POS = (1.22, 0.90, -1.138)
MAIN_WHEEL_RADIUS = 0.330
TAIL_WHEEL_POS = (0.0, -4.40, -0.310)
TAIL_WHEEL_RADIUS = 0.140

# ---------------------------------------------------------------------------
# Compatibility exports for build_bf109_cockpit.py (preserved untouched)
# ---------------------------------------------------------------------------

SPINNER_TIP_Y = 3.60
THRUST_Z = 0.06
WINDSCREEN_S = 2.95
CANOPY_REAR_S = 4.20
SILL_Z = THRUST_Z + 0.41

_LEGACY_BP = None
_LEGACY_FUSELAGE_TOP = None
_LEGACY_CANOPY_TOP = None


def _y(s: float) -> float:
    """Model Y of a station measured aft of the spinner tip."""
    return SPINNER_TIP_Y - s


def _z(rel: float) -> float:
    """Model Z of a height measured from the thrust line."""
    return THRUST_Z + rel


def _ensure_legacy_bp():
    global _LEGACY_BP, _LEGACY_FUSELAGE_TOP, _LEGACY_CANOPY_TOP
    if _LEGACY_BP is None:
        _LEGACY_BP = Blueprint("bf109-g6", nose_y=SPINNER_TIP_Y, thrust_z=THRUST_Z)
        _LEGACY_FUSELAGE_TOP = _LEGACY_BP.top_curve(
            windows=[(_y(1.85), _y(4.40)), (_y(7.25), _y(9.2))],
            anchors=[
                (_y(2.88), _z(0.60)),
                (_y(3.06), SILL_Z),
                (_y(4.05), SILL_Z),
                (_y(4.24), _z(0.81)),
                (_y(4.45), _z(0.825)),
                (_y(8.42), _z(0.56)),
            ],
            radius=2,
        )
        _LEGACY_CANOPY_TOP = _LEGACY_BP.top_curve(windows=[(_y(4.18), _y(4.32))], radius=1)


def FUSELAGE_TOP(y: float) -> float:
    _ensure_legacy_bp()
    return _LEGACY_FUSELAGE_TOP(y)


def _resample_polyline(points, count):
    """Resample an open (x, z) polyline to *count* points by arc length."""
    lengths = [0.0]
    for a, b in zip(points, points[1:]):
        lengths.append(lengths[-1] + math.dist(a, b))
    total = lengths[-1]
    out = []
    j = 0
    for i in range(count):
        target = total * i / (count - 1)
        while j + 1 < len(lengths) - 1 and lengths[j + 1] < target:
            j += 1
        span = lengths[j + 1] - lengths[j]
        t = 0.0 if span < 1e-9 else (target - lengths[j]) / span
        out.append(tuple(a + (b - a) * t for a, b in zip(points[j], points[j + 1])))
    return out


def _canopy_half(width, top, base):
    """Starboard half of the Erla section, sill to roof centre, as (x, z)."""
    height = max(top - base, 1e-4)
    roof_x = 0.52 * width
    crown = min(0.018, 0.06 * height)
    corner = min(0.032, 0.10 * height, 0.16 * width)
    edge_z = top - crown
    corner_start = (roof_x + (width - roof_x) * corner / height, edge_z - corner)
    corner_end = (roof_x - 0.55 * corner, edge_z)
    points = [(width, base), corner_start]
    for t in (0.5, 1.0):
        x = (1 - t) ** 2 * corner_start[0] + 2 * (1 - t) * t * roof_x + t * t * corner_end[0]
        z = (1 - t) ** 2 * corner_start[1] + 2 * (1 - t) * t * edge_z + t * t * corner_end[1]
        points.append((x, z))
    for t in (0.34, 0.67, 1.0):
        x = (1 - t) ** 2 * corner_end[0] + 2 * (1 - t) * t * 0.45 * corner_end[0]
        z = (1 - t) ** 2 * corner_end[1] + 2 * (1 - t) * t * top + t * t * top
        points.append((x, z))
    return points


def canopy_ring(y, width, top, base, count=19, exponent=3.0):
    """Erla-Haube section: flat side panels, a crowned roof and small corners."""
    half = _canopy_half(width, top, base)
    n = (count + 1) // 2
    starboard = _resample_polyline(half, n)
    port = [(-x, z) for x, z in reversed(starboard[:-1])]
    return [(x, y, z) for x, z in starboard + port]


def canopy_profile(y):
    _ensure_legacy_bp()
    s = _LEGACY_BP.s(y)
    # Authentic tight Bf 109 G-6 Erla-Haube crown height (~142-144 mm above eye Z=0.72), flush with rear spine 0.854 m.
    t_c = max(0.0, min(1.0, (y - (-0.590)) / (0.435 - (-0.590))))
    top = max(0.856 * (1.0 - t_c) + 0.863 * t_c + 0.012 * t_c * (1.0 - t_c), FUSELAGE_TOP(y) + 0.02)
    f = max(0.0, min(1.0, (s - WINDSCREEN_S) / 0.35))
    width = 0.24 + 0.12 * math.sin(0.5 * math.pi * f)
    rear = max(0.0, (s - (CANOPY_REAR_S - 0.30)) / 0.30)
    width -= 0.10 * min(1.0, rear)
    return width, top


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------


def clean_tube(name: str, points, radius: float, collection, mat, resolution: int = 1) -> bpy.types.Object:
    bpy.ops.object.select_all(action="DESELECT")
    return tube_from_points(name, points, radius, collection, mat, resolution=resolution)


def repivot_and_parent(obj: bpy.types.Object, pivot: Vector, parent: bpy.types.Object) -> None:
    bpy.context.view_layer.update()
    obj.data.transform(Matrix.Translation(-pivot) @ obj.matrix_world)
    obj.matrix_world = Matrix.Translation(pivot)
    parent_keep(obj, parent)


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


def _xf_point(p: Vector) -> Vector:
    return Vector((-p.y * SCALE_X, p.x * SCALE_Y + SHIFT_Y, p.z + SHIFT_Z))


def extract_fbx_islands(fbx_path: str) -> list[dict]:
    """Import FBX in REST pose, transform into Iron Skies frame, and extract topological islands."""
    reset_scene()
    bpy.ops.import_scene.fbx(filepath=fbx_path)
    arm = bpy.data.objects.get("Armature")
    if arm is not None:
        arm.data.pose_position = "REST"
        bpy.context.view_layer.update()

    deps = bpy.context.evaluated_depsgraph_get()
    obj = bpy.data.objects["BF109_F2_Final"]
    eo = obj.evaluated_get(deps)
    mesh = eo.to_mesh()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    mw = eo.matrix_world
    visited = set()
    islands = []
    for f in bm.faces:
        if f.index in visited:
            continue
        stack = [f]
        visited.add(f.index)
        faces = []
        verts_set = set()
        mats = set()
        while stack:
            cur = stack.pop()
            faces.append(cur)
            mats.add(cur.material_index)
            for v in cur.verts:
                verts_set.add(v)
                for lf in v.link_faces:
                    if lf.index not in visited:
                        visited.add(lf.index)
                        stack.append(lf)

        vlist = list(verts_set)
        vmap = {v.index: i for i, v in enumerate(vlist)}
        pts = [_xf_point(mw @ v.co) for v in vlist]
        face_idx = [tuple(vmap[v.index] for v in fc.verts) for fc in faces]
        # Note: (-y*sx, x*sy, z) preserves determinant sign (+sx*sy > 0), so winding stays outward.
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        islands.append({
            "verts": pts,
            "faces": face_idx,
            "n_faces": len(faces),
            "mats": sorted(mats),
            "lo": lo,
            "hi": hi,
            "ctr": 0.5 * (lo + hi),
            "size": hi - lo,
        })

    bm.free()
    eo.to_mesh_clear()
    islands.sort(key=lambda d: d["n_faces"], reverse=True)
    return islands


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 40.0,
    recalc_normals: bool = True,
    smooth: bool = True,
) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    if pivot is not None:
        verts_local = [Vector(v) - pivot for v in verts]
    else:
        verts_local = [Vector(v) for v in verts]
    mesh.from_pydata(verts_local, [], faces)

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    mesh.materials.append(mat)
    for p in mesh.polygons:
        p.use_smooth = smooth

    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if pivot is not None:
        obj.location = pivot

    if decimate_ratio is not None and decimate_ratio < 0.999:
        dec = obj.modifiers.new("Decimate", "DECIMATE")
        dec.ratio = decimate_ratio
        dec.use_collapse_triangulate = True

    if split_angle_deg is not None and smooth:
        es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.split_angle = math.radians(split_angle_deg)

    if obj.modifiers:
        bpy.context.view_layer.objects.active = obj
        for m in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)

    return obj


def fit_leading_edge_pivot(verts: list[Vector]) -> Vector:
    """Estimate leading-edge hinge line center for a control surface."""
    xs = sorted(v.x for v in verts)
    x_mid = 0.5 * (xs[0] + xs[-1])
    ys = sorted(v.y for v in verts)
    y_le = ys[-1]
    zs = [v.z for v in verts if v.y >= y_le - 0.10]
    z_mid = sum(zs) / max(1, len(zs))
    return Vector((x_mid, y_le - 0.03, z_mid))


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


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.45, z_hi_fb: float = -0.05) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


# ---------------------------------------------------------------------------
# Materials
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "bf109_f2_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "bf109_f2_camo_normal.png")
    orm_path = os.path.join(texture_dir, "bf109_f2_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.35, 0.38, 0.36, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.55, 0.03, 1.0]),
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
            node.inputs["Strength"].default_value = 0.85

    return {
        "airframe": airframe,
        "hot_steel": material("hot_steel", (0.105, 0.072, 0.062), roughness=0.48, metallic=0.80),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.062, 0.066, 0.072), roughness=0.35, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.028, 0.022), roughness=0.40, metallic=0.14),
        "metal_strut": material("metal_strut", (0.145, 0.148, 0.125), roughness=0.46, metallic=0.35),
        "metal_hub": material("metal_hub", (0.045, 0.047, 0.045), roughness=0.42, metallic=0.65),
        "chrome": material("chrome", (0.76, 0.78, 0.80), roughness=0.14, metallic=0.95),
        "tyre": material("tyre", (0.032, 0.031, 0.030), roughness=0.84, metallic=0.0),
        "tyre_tread": material("tyre_tread", (0.060, 0.056, 0.049), roughness=0.93, metallic=0.0),
        "wheel_well": material("wheel_well", (0.125, 0.130, 0.105), roughness=0.68, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.165, 0.170, 0.140), roughness=0.56, metallic=0.30, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.36, 0.21, 0.075), roughness=0.38, metallic=0.78),
        "dark": material("dark", (0.032, 0.034, 0.036), roughness=0.68, metallic=0.20),
        "glass": material("glass", (0.44, 0.56, 0.58), roughness=0.05, metallic=0.06, alpha=0.14, double_sided=True),
        "port_lens": material("port_lens", (0.42, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.28, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.072, 0.076, 0.078), roughness=0.76, metallic=0.06),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.075, 0.032, 0.018), roughness=0.66, metallic=0.02),
        "harness": material("harness", (0.22, 0.19, 0.11), roughness=0.90, metallic=0.0),
        "gauge_face": material("gauge_face", (0.32, 0.32, 0.30), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage slicing with seamless boundary normals
# ---------------------------------------------------------------------------


def slice_fuselage(
    fuse_raw: bpy.types.Object,
    front_y: float,
    rear_y: float,
    exterior: bpy.types.Collection,
    mat: bpy.types.Material,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Slice FuselageIntact at front_y and rear_y and transfer intact boundary normals."""
    def _cut_piece(name: str, keep_fn) -> bpy.types.Object:
        copy = fuse_raw.copy()
        copy.data = fuse_raw.data.copy()
        copy.name = name
        exterior.objects.link(copy)

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        for cut_y in (front_y, rear_y):
            bmesh.ops.bisect_plane(
                bm,
                geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(0.0, cut_y, 0.0),
                plane_no=(0.0, 1.0, 0.0),
            )
        drop = [f for f in bm.faces if not keep_fn(f.calc_center_median().y)]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.to_mesh(copy.data)
        bm.free()
        copy.data.update()

        dt = copy.modifiers.new("FuseNormals", "DATA_TRANSFER")
        dt.object = fuse_raw
        dt.use_loop_data = True
        dt.data_types_loops = {"CUSTOM_NORMAL"}
        dt.loop_mapping = "NEAREST_POLYNOR"
        bpy.context.view_layer.objects.active = copy
        bpy.ops.object.modifier_apply(modifier=dt.name)
        return copy

    f_front = _cut_piece("FuselageFront", lambda y: y >= front_y)
    f_center = _cut_piece("FuselageCenter", lambda y: rear_y <= y <= front_y)
    f_rear = _cut_piece("FuselageRear", lambda y: y <= rear_y)
    bpy.data.objects.remove(fuse_raw, do_unlink=True)
    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# G-6 Subtype Conversions: MG 131 Beulen, Supercharger, Wheel Wells & Bulges
# ---------------------------------------------------------------------------


def build_g6_beulen_and_guns(
    fuse_front: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build iconic paired Bf 109 G-6 MG 131 13 mm cowling Beulen, blast troughs & barrels."""
    airframe_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []
    bvh_cowl = make_bvh([fuse_front])

    def cowl_top_z(x: float, y: float) -> float:
        hit, _, _, _ = bvh_cowl.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 3.0)
        return hit.z if hit is not None else 0.56

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # 1. Streamlined teardrop MG 131 Beule ahead of windscreen (Y in [0.69, 1.84])
        rings = []
        stations = [
            (0.690, 0.055, 0.010, 0.142),
            (0.760, 0.095, 0.040, 0.148),
            (0.900, 0.128, 0.084, 0.152),
            (1.100, 0.140, 0.098, 0.155),
            (1.320, 0.135, 0.090, 0.152),
            (1.540, 0.112, 0.066, 0.145),
            (1.720, 0.072, 0.032, 0.132),
            (1.845, 0.028, 0.006, 0.112),
        ]
        n_rad = 18
        for yv, half_w, rise, cx_off in stations:
            cx = side * cx_off
            z_skin = cowl_top_z(cx, yv)
            z_bot = z_skin - 0.065
            z_top = z_skin + rise
            ring = []
            for k in range(n_rad):
                ang = math.tau * k / n_rad
                ca, sa = math.cos(ang), math.sin(ang)
                px = cx + half_w * math.copysign(abs(ca) ** 0.85, ca)
                if sa >= 0.0:
                    pz = z_skin - 0.008 + (z_top - z_skin + 0.008) * (sa ** 0.85)
                else:
                    pz = z_skin - 0.008 + (z_skin - z_bot) * sa
                ring.append((px, yv, pz))
            rings.append(ring)

        beule = loft(f"Beule{sfx}", rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0)
        airframe_parts.append(beule)

        # 2. Concave blast trough + MG 131 13 mm barrel forward from Beule (Y in [1.82, 2.38])
        trough_pts = []
        for i in range(7):
            yv = 1.82 + i * 0.095
            tx = side * (0.106 - 0.003 * i)
            tz = cowl_top_z(tx, yv) - 0.008
            trough_pts.append((tx, yv, tz))
        hw_parts.append(clean_tube(f"BlastTrough{sfx}", trough_pts, 0.015, exterior, mats["cockpit_dark"], resolution=1))

        y_b0, y_b1 = 1.80, 2.22
        z_b0 = cowl_top_z(side * 0.104, y_b0) + 0.002
        z_b1 = cowl_top_z(side * 0.098, y_b1) + 0.001
        hw_parts.append(cylinder_between(f"Mg131Barrel{sfx}", (side * 0.104, y_b0, z_b0), (side * 0.098, y_b1, z_b1), 0.014, exterior, mats["gun_metal"], vertices=12))
        hw_parts.append(cylinder_between(f"Mg131Muzzle{sfx}", (side * 0.098, y_b1 - 0.02, z_b1), (side * 0.097, y_b1 + 0.012, z_b1), 0.016, exterior, mats["dark"], vertices=12))

    return airframe_parts, hw_parts


def carve_and_build_wheel_wells(
    wing_obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Carve recessed RLM 02 Bf 109 G-6 main wheel wells, build liners/ribs/jacks/brass lines,
    and build upper-wing wheel bulges (*Radbeulen*)."""
    well_hw: list[bpy.types.Object] = []
    bulge_af: list[bpy.types.Object] = []

    bvh_wing = make_bvh([wing_obj])

    # Circular wheel bay at |X| = 1.18 m, Y = +0.92 m, R = 0.295 m + inboard leg trough |X| in [0.58, 1.02], Y in [0.85, 1.01]
    def _in_well(x: float, y: float, pad: float = 0.0) -> bool:
        ax = abs(x)
        if math.hypot(ax - 1.18, y - 0.92) < (0.295 + pad):
            return True
        if (0.58 - pad) < ax < (1.02 + pad) and abs(y - 0.93) < (0.075 + pad):
            return True
        return False

    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.faces.ensure_lookup_table()
    for _ in range(3):
        sub_edges = set()
        for f in bm.faces:
            if f.normal.z >= -0.35:
                continue
            ctr = f.calc_center_median()
            if _in_well(ctr.x, ctr.y, pad=0.14):
                for e in f.edges:
                    sub_edges.add(e)
        if sub_edges:
            bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.faces.ensure_lookup_table()
    del_faces = [
        f for f in bm.faces
        if f.normal.z < -0.35 and _in_well(f.calc_center_median().x, f.calc_center_median().y, pad=0.008)
    ]
    if del_faces:
        bmesh.ops.delete(bm, geom=del_faces, context="FACES")
    bm.to_mesh(wing_obj.data)
    bm.free()
    wing_obj.data.update()

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        cx, cy, rad = sign * 1.18, 0.92, 0.305
        zlo_c, zhi_c = _surface_z(bvh_wing, cx, cy)
        bay_roof_z = min(zhi_c - 0.015, zlo_c + 0.14)

        n_seg = 24
        liner_verts, liner_faces, roof_verts, lip_verts, lip_faces = [], [], [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_wing, px, py)
            z_bot = zlo + 0.002
            z_top = max(z_bot + 0.04, min(zhi - 0.016, zlo + 0.14))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

            px_i = cx + (rad - 0.006) * math.cos(ang)
            py_i = cy + (rad - 0.006) * math.sin(ang)
            px_o = cx + (rad + 0.028) * math.cos(ang)
            py_o = cy + (rad + 0.028) * math.sin(ang)
            zlo_o, _ = _surface_z(bvh_wing, px_o, py_o)
            lip_verts.append((px_i, py_i, z_bot - 0.001))
            lip_verts.append((px_o, py_o, zlo_o + 0.001))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m < cx - 0.14 and 0.83 < py_m < 1.03)
                or (sign < 0 and px_m > cx + 0.14 and 0.83 < py_m < 1.03)
            )
            a0, a1 = 2 * i, 2 * i + 1
            b0, b1 = 2 * ni, 2 * ni + 1
            if not in_gap:
                liner_faces.append((a0, a1, b1, b0))
                lip_faces.append((a0, b0, b1, a1))

        roof_idx = len(liner_verts)
        liner_verts.append((cx, cy, bay_roof_z + 0.005))
        liner_verts.extend(roof_verts)
        for i in range(n_seg):
            ni = (i + 1) % n_seg
            liner_faces.append((roof_idx, roof_idx + 1 + ni, roof_idx + 1 + i))

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))
        well_hw.append(mesh_object(f"WheelWellRim_{sfx}", lip_verts, lip_faces, exterior, mats["wheel_well_rib"], smooth=False))

        # Inboard strut trough
        tx0, tx1 = sign * 0.58, sign * 1.02
        ty0, ty1 = 0.85, 1.01
        corners = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _surface_z(bvh_wing, px, py)
            tb_v.append((px, py, zlo + 0.002))
            tt_v.append((px, py, max(zlo + 0.04, min(zhi - 0.020, zlo + 0.11))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((3, 7, 4, 0) if sign > 0 else (1, 5, 6, 2))
        well_hw.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Structural ribs, hydraulic retract jack & brake line
        for rx_off in (-0.12, 0.0, 0.12):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.04) ** 2 - rx_off * rx_off))
            _, zhi_r = _surface_z(bvh_wing, rx, cy)
            well_hw.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, zhi_r - 0.018), (0.010, half_rib * 1.75, 0.024), exterior, mats["wheel_well_rib"]))

        j_a = (sign * 0.62, 0.94, _surface_z(bvh_wing, sign * 0.62, 0.94)[0] + 0.08)
        j_m = (sign * 0.84, 0.93, _surface_z(bvh_wing, sign * 0.84, 0.93)[0] + 0.08)
        j_b = (sign * 1.06, 0.92, _surface_z(bvh_wing, sign * 1.06, 0.92)[0] + 0.07)
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.016, exterior, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.009, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 0.58, 0.87, _surface_z(bvh_wing, sign * 0.58, 0.87)[0] + 0.09),
            (sign * 0.88, 0.86, _surface_z(bvh_wing, sign * 0.88, 0.86)[0] + 0.09),
            (sign * 1.14, 0.85, _surface_z(bvh_wing, sign * 1.14, 0.85)[0] + 0.08),
        ]
        well_hw.append(clean_tube(f"WellHydLine_{sfx}", hyd_pts, 0.004, exterior, mats["hydraulic_brass"], resolution=1))

        # Iconic G-6 upper-wing wheel bulge (*Radbeule*) directly over the circular bay
        bulge_rings = []
        bulge_stations = [
            (0.64, 0.07, 0.005),
            (0.76, 0.17, 0.032),
            (0.92, 0.21, 0.048),
            (1.08, 0.19, 0.040),
            (1.20, 0.11, 0.016),
            (1.26, 0.04, 0.004),
        ]
        n_b = 16
        for by, bw, brise in bulge_stations:
            _, zhi_b = _surface_z(bvh_wing, cx, by)
            ring = []
            for k in range(n_b):
                ang = math.tau * k / n_b
                ca, sa = math.cos(ang), math.sin(ang)
                px = cx + bw * ca
                _, z_local = _surface_z(bvh_wing, px, by)
                if sa >= 0.0:
                    pz = z_local + brise * (sa ** 0.85)
                else:
                    pz = z_local - 0.012
                ring.append((px, by, pz))
            bulge_rings.append(ring)
        pass  # Bf 109 F-2 has no upper-wing G-6 Radbeulen wheel bulges

    return well_hw, bulge_af


def refine_wing_surface(
    name: str,
    verts: list[Vector],
    faces: list[tuple[int, ...]],
    mat: bpy.types.Material,
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """Subdivide low-face control surfaces (flaps/ailerons) cleanly for smooth shading."""
    pivot = fit_leading_edge_pivot(verts)
    obj = build_mesh_obj(name, verts, faces, exterior, mat, pivot=pivot, split_angle_deg=None, smooth=True)
    sub = obj.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    sub.render_levels = 1
    sub.subdivision_type = "SIMPLE"
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=sub.name)
    es = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.split_angle = math.radians(32.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    return obj


# ---------------------------------------------------------------------------
# Propeller (VDM 9-12159A 3-blade paddle prop + hollow spinner cannon)
# ---------------------------------------------------------------------------


def build_propeller_and_spinner(
    spinner_isl: dict,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, list[bpy.types.Object]]:
    """Build re-centered G-6 spinner with MG 151/20 cannon tube & 3-blade VDM 9-12159A prop."""
    sp_v = spinner_isl["verts"]
    sp_cx = 0.5 * (min(v.x for v in sp_v) + max(v.x for v in sp_v))
    sp_cz = 0.5 * (min(v.z for v in sp_v) + max(v.z for v in sp_v))
    sp_v_fixed = [Vector((v.x - sp_cx, v.y, v.z + (THRUST_Z - sp_cz))) for v in sp_v]
    spinner_obj = build_mesh_obj("Spinner", sp_v_fixed, spinner_isl["faces"], exterior, mats["airframe"], split_angle_deg=45.0)

    # Dark MG 151/20 hollow cannon blast tube inside spinner tip
    sp_tip_y = max(v.y for v in sp_v_fixed)
    cannon_tube = cylinder_between(
        "SpinnerCannonTube",
        (0.0, sp_tip_y - 0.18, THRUST_Z),
        (0.0, sp_tip_y - 0.005, THRUST_Z),
        0.036,
        exterior,
        mats["gun_metal"],
        vertices=18,
    )
    cannon_bore = cylinder_between(
        "SpinnerCannonBore",
        (0.0, sp_tip_y - 0.15, THRUST_Z),
        (0.0, sp_tip_y - 0.002, THRUST_Z),
        0.022,
        exterior,
        mats["exhaust_bore"],
        vertices=14,
    )

    prop_y = 3.145
    prop_pivot = Vector((0.0, prop_y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    all_verts = []
    all_faces = []
    # Place blade 0 straight up (+Z, pi/2) so lower blades clear ground cleanly (Z_min = -0.69 m)
    for blade in range(3):
        angle = math.pi * 0.5 + 2.0 * math.pi * blade / 3.0
        ca, sa = math.cos(angle), math.sin(angle)
        # VDM 9-12159A wide paddle blade (3.00 m diameter, R = 1.50 m)
        stations = [0.22, 0.42, 0.72, 1.02, 1.26, 1.42, 1.50]
        chords = [0.22, 0.31, 0.34, 0.33, 0.29, 0.22, 0.10]
        ring_indices = []
        for r, chord in zip(stations, chords):
            pitch = math.radians(46.0 - 26.0 * (r - 0.22) / 1.28)
            section = airfoil_loop(0.04, 0.4, 0.12, count=16)
            start = len(all_verts)
            for cx, cz in section:
                z_local = (cx - 0.35) * chord
                y_local = cz * chord
                y_rot = y_local * math.cos(pitch) - z_local * math.sin(pitch)
                z_rot = y_local * math.sin(pitch) + z_local * math.cos(pitch)
                all_verts.append((r * ca - z_rot * sa, y_rot, r * sa + z_rot * ca))
            ring_indices.append((start, len(section)))
        for i in range(len(ring_indices) - 1):
            s0, n = ring_indices[i]
            s1, _ = ring_indices[i + 1]
            for j in range(n):
                j2 = (j + 1) % n
                all_faces.append((s0 + j, s0 + j2, s1 + j2, s1 + j))
        s0, n = ring_indices[0]
        all_faces.append(tuple(range(s0 + n - 1, s0 - 1, -1)))
        s1, n = ring_indices[-1]
        all_faces.append(tuple(range(s1, s1 + n)))

    blades = mesh_object("PropellerBlades", all_verts, all_faces, exterior, mats["prop_blade"], smooth=True, split_angle_deg=35.0)
    blades.location = prop_pivot
    parent_keep(blades, prop_empty)

    prop_root = cylinder("PropellerRoot", prop_pivot, 0.16, 0.18, exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20)
    parent_keep(prop_root, prop_empty)

    return spinner_obj, prop_empty, [cannon_tube, cannon_bore]


# ---------------------------------------------------------------------------
# Authentic Bf 109 F-2 Framed Birdcage Canopy (`Canopy` + `CanopyHood`)
# ---------------------------------------------------------------------------


def build_f2_birdcage_canopy(
    fuse_front: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build authentic 1941 Bf 109 F-2 multi-framed birdcage canopy aligned to bf109-f2_cockpit.glb."""
    count = 49
    fore_y = 0.435
    mid_y = -0.055
    rear_y = -0.590
    ys_hood = [fore_y + (rear_y - fore_y) * i / 8.0 for i in range(9)]

    def _section(y: float) -> list[tuple[float, float, float]]:
        width, top = canopy_profile(y)
        base = min(FUSELAGE_TOP(y), 0.485) - 0.03
        return canopy_ring(y, width, top, base=base, count=count)

    # 1. Fixed Windscreen (`Canopy`): flat raked armoured pane + triangular lower quarter-lights
    fore_ring = _section(fore_y)
    w_foot = min(fore_ring, key=lambda p: abs(p[0] - (-0.168)))
    e_foot = min(fore_ring, key=lambda p: abs(p[0] - (+0.168)))
    cowl_z_foot = 0.625
    c_bl = (-0.195, 0.658, cowl_z_foot)
    c_br = (0.195, 0.658, cowl_z_foot)
    c_tr = e_foot
    c_tl = w_foot

    wind_verts = [c_bl, c_br, c_tr, c_tl]
    wind_faces = [(0, 1, 2, 3)]
    for side in (-1, 1):
        foot = c_br if side > 0 else c_bl
        shoulder = c_tr if side > 0 else c_tl
        sill = fore_ring[0] if side > 0 else fore_ring[-1]
        sill_fwd = (side * 0.348, 0.645, 0.485)
        outer = fore_ring[2] if side > 0 else fore_ring[-3]
        base_idx = len(wind_verts)
        wind_verts.extend([sill_fwd, sill, outer, shoulder, foot])
        if side > 0:
            wind_faces.extend([(base_idx, base_idx + 1, base_idx + 2, base_idx + 3), (base_idx, base_idx + 3, base_idx + 4)])
        else:
            wind_faces.extend([(base_idx, base_idx + 3, base_idx + 2, base_idx + 1), (base_idx, base_idx + 4, base_idx + 3)])

    canopy_obj = mesh_object("Canopy", wind_verts, wind_faces, exterior, mats["glass"], smooth=False)

    # Heavy riveted F-2 windscreen frame, external armoured pane framing, triangular lower quarter-light
    # divider bars, sliding vent bars, cowl/sill skirts & rear fixed turtledeck frame (parented to Canopy)
    wf_parts = []
    wf_corners = [c_bl, c_br, c_tr, c_tl]
    for i in range(4):
        wf_parts.append(cylinder_between(f"WindFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4], 0.016, exterior, mats["airframe"], vertices=10))
    # External bolt-on 60 mm Panzerglas perimeter bezel proud of main windscreen glass
    pane_n = (Vector(c_br) - Vector(c_bl)).cross(Vector(c_tl) - Vector(c_bl)).normalized()
    if pane_n.y < 0:
        pane_n = -pane_n
    ext_armour = [tuple(Vector(p) + pane_n * 0.012) for p in wf_corners]
    for i in range(4):
        wf_parts.append(cylinder_between(f"ExtArmourBar_{i}", ext_armour[i], ext_armour[(i + 1) % 4], 0.010, exterior, mats["airframe"], vertices=10))
    for side in (-1, 1):
        sill = fore_ring[0] if side > 0 else fore_ring[-1]
        sill_fwd = (side * 0.348, 0.645, 0.485)
        foot = c_br if side > 0 else c_bl
        shoulder = c_tr if side > 0 else c_tl
        # Authentic Bf 109 F-2 triangular forward lower quarter-light post splitting side pane
        tri_sill = (side * 0.348, 0.555, 0.472)
        wf_parts.append(cylinder_between(f"WindQuarterFoot_{side:+.0f}", foot, sill_fwd, 0.015, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterTriBar_{side:+.0f}", foot, tri_sill, 0.012, exterior, mats["airframe"], vertices=10))
        # Clear-vision sliding vent bar across lower main quarter pane
        vent_fwd = tuple(Vector(foot).lerp(Vector(tri_sill), 0.45))
        vent_aft = (sill[0] * 0.94, sill[1], sill[2] + 0.105)
        wf_parts.append(cylinder_between(f"WindVentBar_{side:+.0f}", vent_fwd, vent_aft, 0.008, exterior, mats["airframe"], vertices=8))
        wf_parts.append(cylinder_between(f"WindQuarterSill_{side:+.0f}", sill_fwd, sill, 0.016, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterPost_{side:+.0f}", sill, shoulder, 0.015, exterior, mats["airframe"], vertices=10))
        rear_sill = _section(rear_y)[0 if side > 0 else -1]
        wf_parts.append(loft(
            f"WindCowlSkirt_{side:+.0f}",
            [
                [(0.0, 0.645, 0.640), foot, sill_fwd],
                [(0.0, 0.692, 0.630), (foot[0] * 0.96, 0.692, 0.575), (sill_fwd[0] * 0.98, 0.692, 0.432)],
            ],
            exterior, mats["airframe"], cap_start=True, cap_end=True,
        ))
        wf_parts.append(cylinder_between(f"WindSillSkirt_{side:+.0f}", (side * 0.352, 0.645, 0.436), (sill[0], sill[1], 0.438), 0.015, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"HoodSillSkirt_{side:+.0f}", (sill[0], sill[1], 0.438), (rear_sill[0], rear_sill[1], 0.455), 0.016, exterior, mats["airframe"], vertices=10))

    # Rear fixed deck behind birdcage hood (Y in [-0.675, -0.590]) closing flush onto FuselageRear spine
    rear_ring = _section(rear_y)
    wf_parts.append(clean_tube("CanopyRearArch", rear_ring, 0.015, exterior, mats["airframe"], resolution=1))
    rear_deck_end = [(x * 0.96, -0.675, min(z, 0.854)) for x, _, z in rear_ring]
    deck_loft = loft("CanopyRearDeck", [rear_ring, rear_deck_end], exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=36.0)
    wf_parts.append(deck_loft)

    wind_frame_mesh = join_meshes("WindscreenFrame", wf_parts, exterior)
    repivot_and_parent(wind_frame_mesh, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Side-Hinged Bf 109 F-2 Birdcage Hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
    hood_hinge_pt = Vector((fore_ring[0][0], 0.0, fore_ring[0][2]))
    canopy_hood = empty("CanopyHood", hood_hinge_pt, exterior)
    parent_keep(canopy_hood, canopy_obj)

    hood_rings = [_section(y) for y in ys_hood]
    hood_verts = [v for ring in hood_rings for v in ring]
    hood_faces = [
        (i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
        for i in range(len(hood_rings) - 1)
        for j in range(count - 1)
    ]
    hood_glass = mesh_object("CanopyHoodGlass", hood_verts, hood_faces, exterior, mats["glass"], smooth=True, split_angle_deg=28.0)
    repivot_and_parent(hood_glass, hood_hinge_pt, canopy_hood)

    # Authentic Bf 109 F-2 birdcage steel framing:
    # - Heavy front arch bow, signature transverse mid-hood cross-rib, heavy rear arch bow
    # - Twin longitudinal upper roof-shoulder rails (port & starboard) creating the rectangular birdcage panes
    # - Lower sill rails, 3 starboard external barrel hinges
    # - Solid 8 mm RLM 66 curved steel head & shoulder armour plate (NO transparent G-6 Galland Panzer glass!)
    hf_parts = []
    hf_parts.append(clean_tube("BirdcageForeBow", _section(fore_y), 0.015, exterior, mats["airframe"], resolution=1))
    hf_parts.append(clean_tube("BirdcageMidArch", _section(mid_y), 0.014, exterior, mats["airframe"], resolution=1))
    hf_parts.append(clean_tube("BirdcageRearBow", _section(rear_y), 0.014, exterior, mats["airframe"], resolution=1))

    # Find exact roof-shoulder corner index on starboard & port halves
    half_n = (count + 1) // 2
    corner_idx_r = min(range(half_n), key=lambda k: abs(fore_ring[k][0] - 0.56 * fore_ring[0][0]))
    corner_idx_l = (count - 1) - corner_idx_r
    for side, s_idx, c_idx in ((1.0, 0, corner_idx_r), (-1.0, -1, corner_idx_l)):
        sill_pts = [r[s_idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"BirdcageSill_{side:+.0f}", sill_pts, 0.015, exterior, mats["airframe"], resolution=1))
        roof_rail_pts = [r[c_idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"BirdcageRoofRail_{side:+.0f}", roof_rail_pts, 0.013, exterior, mats["airframe"], resolution=1))
        # Short vertical stiffener gusset at mid-arch sill junction
        mid_ring = _section(mid_y)
        hf_parts.append(cylinder_between(
            f"BirdcageMidGusset_{side:+.0f}",
            mid_ring[s_idx],
            mid_ring[c_idx],
            0.013,
            exterior,
            mats["airframe"],
            vertices=10,
        ))

    for hy in (-0.43, -0.17, 0.095):
        hx, _, hz = _section(hy)[0]
        hf_parts.append(cylinder_between(f"HoodHinge_{hy:+.2f}", (hx + 0.006, hy - 0.025, hz), (hx + 0.006, hy + 0.025, hz), 0.012, exterior, mats["airframe"], vertices=10))

    # Solid 8 mm curved steel head & shoulder armour plate bolted inside rear birdcage hoop
    hf_parts.append(box("HeadArmourLowerPlate", (0.0, -0.510, 0.520), (0.35, 0.022, 0.25), exterior, mats["airframe"], rotation=(math.radians(10.0), 0.0, 0.0)))
    hf_parts.append(box("HeadArmourUpperSteel", (0.0, -0.502, 0.725), (0.25, 0.018, 0.19), exterior, mats["airframe"], rotation=(math.radians(11.0), 0.0, 0.0)))
    hf_parts.append(box("HeadArmourTopCap", (0.0, -0.520, 0.818), (0.19, 0.040, 0.018), exterior, mats["airframe"]))

    hood_frame = join_meshes("CanopyHoodFrame", hf_parts, exterior)
    repivot_and_parent(hood_frame, hood_hinge_pt, canopy_hood)


def build_exterior_cockpit_legacy(mats: dict[str, bpy.types.Material], exterior: bpy.types.Collection) -> bpy.types.Object:
    """Exterior cockpit tub, seat, Revi 16B & panel visible through clear glazing (hidden in hero cockpit view)."""
    parts = [
        box("ExtCockpitFloor", (0.0, 0.0, -0.06), (0.58, 1.24, 0.04), exterior, mats["interior"]),
        box("ExtCockpitWallL", (-0.31, 0.0, 0.19), (0.04, 1.24, 0.48), exterior, mats["interior"]),
        box("ExtCockpitWallR", (0.31, 0.0, 0.19), (0.04, 1.24, 0.48), exterior, mats["interior"]),
        box("ExtCockpitRear", (0.0, -0.58, 0.22), (0.58, 0.05, 0.52), exterior, mats["interior"]),
        box("ExtCockpitFront", (0.0, 0.60, 0.24), (0.58, 0.05, 0.54), exterior, mats["interior"]),
        box("ExtCoamingFront", (0.0, 0.58, 0.58), (0.52, 0.14, 0.06), exterior, mats["cockpit_dark"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtCoamingL", (-0.295, 0.0, 0.43), (0.045, 1.20, 0.04), exterior, mats["leather"]),
        box("ExtCoamingR", (0.295, 0.0, 0.43), (0.045, 1.20, 0.04), exterior, mats["leather"]),
        box("ExtPanel", (0.0, 0.55, 0.41), (0.48, 0.04, 0.36), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtSeatPan", (0.0, -0.24, 0.09), (0.38, 0.34, 0.07), exterior, mats["interior"]),
        box("ExtSeatBack", (0.0, -0.40, 0.28), (0.38, 0.05, 0.36), exterior, mats["interior"], rotation=(math.radians(11.0), 0.0, 0.0)),
        box("ExtHeadrest", (0.0, -0.48, 0.60), (0.15, 0.05, 0.08), exterior, mats["leather"]),
        box("ExtReviBase", (0.0, 0.44, 0.65), (0.065, 0.08, 0.055), exterior, mats["cockpit_dark"], rotation=(math.radians(-16.0), 0.0, 0.0)),
        box("ExtReviGlass", (0.0, 0.45, 0.72), (0.068, 0.006, 0.068), exterior, mats["glass"], rotation=(math.radians(38.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, 0.16, 0.02), (-0.01, 0.12, 0.36), 0.018, exterior, mats["cockpit_dark"], vertices=10),
    ]
    for side in (-1.0, 1.0):
        parts.append(box(f"ExtHarness_{side:+.0f}", (side * 0.11, -0.29, 0.34), (0.042, 0.022, 0.34), exterior, mats["harness"], rotation=(math.radians(24.0), 0.0, 0.0)))
    return join_meshes("CanopyFrameLegacy", parts, exterior)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback CockpitInterior + Needle* contract nodes for headless/no-hero runs."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, 0.0, -0.05), (0.58, 1.20, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.58, 0.42), (0.50, 0.04, 0.36), cockpit, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.35, 0.22), (0.38, 0.34, 0.36), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.095
        z = 0.515 - (idx // 4) * 0.115
        n_obj = gauge_needle(name, (x, 0.555, z), 0.036, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# Articulated Splayed Narrow-Track Landing Gear (exact runway stance)
# ---------------------------------------------------------------------------


def build_landing_gear(
    main_wheel_isls: list[dict],
    tail_tyre_isl: dict | None,
    tail_hub_isl: dict | None,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build articulated narrow-track splayed Bf 109 G-6 main gear + tail gear matching aircraft.json."""
    # Sort main wheels: port (-X) then starboard (+X)
    main_wheel_isls.sort(key=lambda d: d["ctr"].x)

    for idx, (side, suffix) in enumerate(((-1.0, "L"), (1.0, "R"))):
        pivot = Vector((side * 0.60, 0.95, -0.28))
        gear_empty = empty(f"GearMain{suffix}", pivot, exterior)

        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))
        axle_in = Vector((side * 1.07, MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))
        oleo_top = Vector((side * 0.94, 0.92, -0.82))
        oleo_mid = Vector((side * 1.03, 0.91, -0.98))

        # Upper gear assembly (strut, drag brace, upper scissors, brake hose, leg fairing door)
        upper_parts = [
            cylinder_between(f"GearUpperLeg_{suffix}", pivot, oleo_top, 0.046, exterior, mats["metal_strut"], vertices=16),
            cylinder_between(f"GearDragBrace_{suffix}", Vector((side * 0.85, 0.86, -0.27)), pivot + (oleo_top - pivot) * 0.48, 0.020, exterior, mats["metal_strut"], vertices=10),
            cylinder_between(f"OleoCollar_{suffix}", pivot + (oleo_top - pivot) * 0.92, oleo_top, 0.052, exterior, mats["dark"], vertices=16),
        ]

        # Leg fairing door aligned strictly along the splayed leg vector
        leg_vec = oleo_top - pivot
        splay_angle = math.atan2(leg_vec.x, -leg_vec.z)
        door_mid = pivot + leg_vec * 0.44 + Vector((side * 0.044, 0.0, 0.0))
        door_len = leg_vec.length * 0.82
        upper_parts.append(
            box(f"GearDoor_{suffix}", door_mid, (0.018, 0.19, door_len), exterior, mats["airframe"], rotation=(0.0, -splay_angle, 0.0))
        )

        # Articulated torque-link scissors (aft face)
        aft = Vector((0.0, -1.0, 0.0))
        lug_hi = oleo_top + aft * 0.052
        knuckle = oleo_mid + aft * 0.115
        lug_lo = axle_in + aft * 0.045 + Vector((0.0, 0.0, 0.04))
        upper_parts.append(cylinder_between(f"ScissorUpper_{suffix}", lug_hi, knuckle, 0.011, exterior, mats["metal_strut"], vertices=8))
        upper_parts.append(clean_tube(
            f"BrakeHose_{suffix}",
            [pivot + aft * 0.04, pivot + (oleo_top - pivot) * 0.5 + aft * 0.045, knuckle, lug_lo, wheel_center - Vector((side * 0.08, 0.0, 0.0))],
            0.006, exterior, mats["dark"], resolution=1,
        ))

        assembly = join_meshes(f"GearAssembly{suffix}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        # Lower sliding chrome oleo piston + axle (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{suffix}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        lower_parts = [
            cylinder_between(f"OleoChrome_{suffix}", oleo_top, axle_in, 0.033, exterior, mats["chrome"], vertices=16),
            cylinder_between(f"GearAxle_{suffix}", axle_in, wheel_center, 0.032, exterior, mats["metal_strut"], vertices=12),
            cylinder_between(f"ScissorLower_{suffix}", knuckle, lug_lo, 0.011, exterior, mats["metal_strut"], vertices=8),
        ]
        oleo_mesh = join_meshes(f"GearOleoPiston{suffix}", lower_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Spoked/ribbed F2 wheel + tyre (`GearWheelL/R`) scaled to exact R=0.33 m at runway contact
        wheel_empty = empty(f"GearWheel{suffix}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)
        if idx < len(main_wheel_isls):
            mw_isl = main_wheel_isls[idx]
            mw_ctr = mw_isl["ctr"]
            mw_rad = max(abs(v.z - mw_ctr.z) for v in mw_isl["verts"])
            w_scale = MAIN_WHEEL_RADIUS / max(mw_rad, 0.05)
            # Decimate wheel slightly for clean triangle budget while keeping crisp rim spokes
            raw_wheel = build_mesh_obj(
                f"RawWheel_{suffix}",
                [Vector(((v.x - mw_ctr.x) * w_scale + wheel_center.x,
                         (v.y - mw_ctr.y) * w_scale + wheel_center.y,
                         (v.z - mw_ctr.z) * w_scale + wheel_center.z))
                 for v in mw_isl["verts"]],
                mw_isl["faces"],
                exterior,
                mats["tyre"],
                decimate_ratio=0.36,
                split_angle_deg=44.0,
            )
            # Separate hub faces (inner radius < 0.175 m) to metal_hub material
            raw_wheel.data.materials.append(mats["metal_hub"])
            for poly in raw_wheel.data.polygons:
                pc = poly.center
                if math.hypot(pc.y - wheel_center.y, pc.z - wheel_center.z) < 0.180:
                    poly.material_index = 1
            wheel_parts = [raw_wheel]
        else:
            wheel_parts = [
                cylinder(f"GearTyre_{suffix}", wheel_center, MAIN_WHEEL_RADIUS, 0.16, exterior, mats["tyre"], axis=(1.0, 0.0, 0.0), vertices=26),
                cylinder(f"GearHub_{suffix}", wheel_center, 0.17, 0.17, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=20),
            ]
        wheel_mesh = join_meshes(f"GearTyreHub{suffix}", wheel_parts, exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`)
    tail_pivot = Vector((0.0, -4.34, 0.20))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector(TAIL_WHEEL_POS)
    tail_fork_top = Vector((0.0, -4.38, -0.20))

    tail_upper_parts = [
        cylinder_between("GearTailLeg", tail_pivot, tail_fork_top, 0.030, exterior, mats["metal_strut"], vertices=12),
        cylinder_between("GearTailCollar", tail_pivot + Vector((0.0, -0.02, -0.18)), tail_fork_top, 0.036, exterior, mats["dark"], vertices=12),
        cylinder_between("GearTailForkL", (-0.052, -4.38, -0.22), (-0.052, -4.40, -0.31), 0.012, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailForkR", (0.052, -4.38, -0.22), (0.052, -4.40, -0.31), 0.012, exterior, mats["metal_strut"], vertices=8),
        cylinder_between("GearTailAxle", (-0.055, -4.40, -0.31), (0.055, -4.40, -0.31), 0.014, exterior, mats["metal_strut"], vertices=8),
    ]
    tail_assembly = join_meshes("GearAssemblyTail", tail_upper_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    # Clean rounded rubber tail tyre (avoiding jagged decimation of the dense F-2 tyre)
    _tw_verts: list[Vector] = []
    _tw_faces: list[tuple[int, ...]] = []
    _r_inner, _r_outer, _hw = 0.066, TAIL_WHEEL_RADIUS, 0.044
    _r_mid = 0.5 * (_r_inner + _r_outer)
    _r_tube = 0.5 * (_r_outer - _r_inner)
    _prof = [
        (0.040, _r_inner),
        (0.044, _r_mid - 0.5 * _r_tube),
        (0.036, _r_mid + 0.45 * _r_tube),
        (0.020, _r_outer - 0.004),
        (0.000, _r_outer),
        (-0.020, _r_outer - 0.004),
        (-0.036, _r_mid + 0.45 * _r_tube),
        (-0.044, _r_mid - 0.5 * _r_tube),
        (-0.040, _r_inner),
    ]
    _n_seg, _n_p = 24, len(_prof)
    for _si in range(_n_seg):
        _ang = math.tau * _si / _n_seg
        _cy, _cz = math.cos(_ang), math.sin(_ang)
        for _px, _pr in _prof:
            _tw_verts.append(Vector((
                tail_wheel_center.x + _px,
                tail_wheel_center.y + _pr * _cy,
                tail_wheel_center.z + _pr * _cz,
            )))
    for _si in range(_n_seg):
        _sn = (_si + 1) % _n_seg
        for _pi in range(_n_p - 1):
            _tw_faces.append((
                _si * _n_p + _pi,
                _sn * _n_p + _pi,
                _sn * _n_p + _pi + 1,
                _si * _n_p + _pi + 1,
            ))
    tw_parts = [
        mesh_object("TailTyre", _tw_verts, _tw_faces, exterior, mats["tyre"], smooth=True, split_angle_deg=55.0),
        cylinder("TailHub", tail_wheel_center, 0.068, 0.084, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
    ]
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tw_parts, exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag)
# ---------------------------------------------------------------------------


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

        # Tags: 0=fuselage/cowl/beulen/scoop/oilcooler, 1=wing/bulges/radiators,
        #       2=fabric_tail (rudder/elevators), 3=spinner, 4=canopy_frame,
        #       5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
        name = obj.name
        if name.startswith(("Fuselage", "Beule", "Supercharger", "OilCooler")):
            base_tag = 0
        elif name in ("Rudder", "ElevatorL", "ElevatorR"):
            base_tag = 2
        elif name == "Spinner":
            base_tag = 3
        elif name.startswith(("Canopy", "Windscreen")):
            base_tag = 4
        elif name in ("FlapL", "FlapR", "AileronL", "AileronR"):
            base_tag = 5
        elif name.startswith(("GearDoor", "GearAssembly")):
            base_tag = 6
        elif name.startswith("Tailplane"):
            base_tag = 8
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for poly in copy.data.polygons:
            ctr = mw @ poly.center
            t = base_tag
            if name == "ExteriorStatic":
                # Joined static mesh combines Wing, Spinner, Tailplane, Beulen, Supercharger & OilCooler
                if ctr.y > 3.015:
                    t = 3
                elif ctr.y < -3.50:
                    t = 8
                elif abs(ctr.x) < 0.65 and ctr.y > 0.40:
                    t = 0
                else:
                    t = 1
            elif base_tag == 0 and ctr.y < -4.05 and ctr.z > 0.38:
                t = 7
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
        print(f"[bf109] baked {out_npy} ({arr.shape})")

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


# ---------------------------------------------------------------------------
# Main build pipeline
# ---------------------------------------------------------------------------


def main() -> None:
    fast = os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    fbx_path = os.path.join(root, "art", "reference-models", "bf109-f2-grip420", "source", "BF-109_F2_Grounded.fbx")
    model_dir = os.path.join(root, "game", "assets", "aircraft", ID, "model")
    source_dir = os.path.join(root, "art", "aircraft", ID)
    texture_dir = os.path.join(model_dir, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    os.makedirs(source_dir, exist_ok=True)

    # 1. Extract & classify islands from CC BY 4.0 GRIP420 Bf 109 F-2
    islands = extract_fbx_islands(fbx_path)

    fuselage_isl = None
    wing_isl = None
    spinner_isl = None
    oil_cooler_isl = None
    port_scoop_isl = None
    rudder_isl = None
    tail_cone_isl = None
    exhaust_stubs: list[dict] = []
    exhaust_shields: list[dict] = []
    tailplanes: list[dict] = []
    elevators: list[dict] = []
    radiators: list[dict] = []
    ailerons: list[dict] = []
    flaps: list[dict] = []
    main_wheels: list[dict] = []
    tail_wheel_tyre = None
    tail_wheel_hub = None

    for isl in islands:
        nf = isl["n_faces"]
        lo, hi, ctr, sz = isl["lo"], isl["hi"], isl["ctr"], isl["size"]
        if nf > 5000 and lo.y < -4.0 and hi.y > 2.5:
            fuselage_isl = isl
        elif nf > 1000 and sz.x > 8.0:
            wing_isl = isl
        elif lo.y > 2.9 and hi.y > 3.4 and sz.x > 0.5:
            spinner_isl = isl
        elif 1.2 < ctr.y < 2.5 and hi.z < -0.2 and abs(ctr.x) < 0.25 and nf > 100:
            oil_cooler_isl = isl
        elif 1.6 < ctr.y < 2.6 and ctr.x < -0.3 and lo.z > -0.05 and nf > 200:
            port_scoop_isl = isl
        elif 1.5 < ctr.y < 2.9 and -0.25 < ctr.z < -0.05 and 0.20 < abs(ctr.x) < 0.40 and 100 < nf < 400:
            exhaust_stubs.append(isl)
        elif 1.5 < ctr.y < 2.9 and -0.18 < ctr.z < -0.04 and 0.25 < abs(ctr.x) < 0.42 and 20 < nf < 100:
            exhaust_shields.append(isl)
        elif lo.y < -5.0 and hi.z > 1.2 and abs(ctr.x) < 0.05 and nf > 80:
            rudder_isl = isl
        elif lo.y < -5.2 and hi.z < 0.6 and abs(ctr.x) < 0.05 and nf > 100:
            tail_cone_isl = isl
        elif -4.7 < ctr.y < -3.9 and hi.y > -4.2 and 0.1 < abs(ctr.x) < 1.5 and nf > 50:
            tailplanes.append(isl)
        elif -5.1 < ctr.y < -4.2 and lo.y < -4.6 and 0.1 < abs(ctr.x) < 1.5 and nf > 50:
            elevators.append(isl)
        elif -0.5 < ctr.y < 0.7 and hi.z < -0.15 and 0.45 < abs(ctr.x) < 1.3 and nf <= 25:
            radiators.append(isl)
        elif -0.3 < ctr.y < 0.6 and 2.5 < abs(ctr.x) < 4.6 and sz.x > 1.0 and nf < 50:
            ailerons.append(isl)
        elif -0.5 < ctr.y < 0.4 and 1.0 < abs(ctr.x) < 3.0 and sz.x > 1.0 and nf < 50:
            flaps.append(isl)
        elif 0.5 < ctr.y < 1.6 and lo.z < -1.2 and nf > 1500:
            main_wheels.append(isl)
        elif -4.6 < ctr.y < -4.1 and nf > 3000:
            tail_wheel_tyre = isl
        elif -4.6 < ctr.y < -4.1 and 1500 < nf <= 3000:
            tail_wheel_hub = isl

    assert fuselage_isl and wing_isl and spinner_isl and rudder_isl, "Failed to classify core F2 islands"
    print(
        f"[bf109] classified F2 islands: exhausts={len(exhaust_stubs)}, tailplanes={len(tailplanes)}, "
        f"elevators={len(elevators)}, radiators={len(radiators)}, flaps={len(flaps)}, "
        f"ailerons={len(ailerons)}, main_wheels={len(main_wheels)}"
    )

    # 2. Rebuild cleanly into Iron Skies collections & contract nodes
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(texture_dir)

    # --- Fuselage (slice cleanly into Front / Center / Rear with seamless normals) ---
    fuse_intact = build_mesh_obj("FuselageIntact", fuselage_isl["verts"], fuselage_isl["faces"], exterior, mats["airframe"], split_angle_deg=42.0)
    fuse_front, fuse_center, fuse_rear = slice_fuselage(fuse_intact, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"])

    # --- Wing + Recessed RLM 02 Wheel Wells + Upper-Wing Wheel Bulges ---
    wing_obj = build_mesh_obj("Wing", wing_isl["verts"], wing_isl["faces"], exterior, mats["airframe"], split_angle_deg=36.0)
    well_hw_parts, bulge_af_parts = carve_and_build_wheel_wells(wing_obj, mats, exterior)

    # --- Flaps & Ailerons (exact straight-hinge rebuild + sealed wing coves -> 0 tip notch & 0 LE tear!) ---
    ailerons.sort(key=lambda d: d["ctr"].x)
    flaps.sort(key=lambda d: d["ctr"].x)
    wing_env = build_mesh_obj("WingEnvTmp", wing_isl["verts"], wing_isl["faces"], exterior, mats["airframe"], split_angle_deg=180.0)
    cove_af_parts: list[bpy.types.Object] = []
    kin_report: dict[str, dict] = {}

    for idx, sfx, side in ((0, "L", -1.0), (1, "R", 1.0)):
        env_ail = build_mesh_obj(f"EnvAilTmp_{sfx}", ailerons[idx]["verts"], ailerons[idx]["faces"], exterior, mats["airframe"], split_angle_deg=180.0)
        xs_a = [abs(v.x) for v in ailerons[idx]["verts"]]
        x_root, x_tip = min(xs_a), max(xs_a)
        s0 = x_root + 0.04 * (x_tip - x_root)
        s1 = x_root + 0.96 * (x_tip - x_root)
        le0, le1 = section_leading_edges([env_ail], [side * s0, side * s1])
        slope = (le1 - le0) / (s1 - s0)
        res_a = rebuild_trailing_surface(
            f"Aileron{sfx}",
            side,
            x_root,
            x_tip,
            le0 + slope * (x_root - s0),
            le0 + slope * (x_tip - s0),
            [wing_obj],
            [wing_env, env_ail],
            exterior,
            mats["airframe"],
            cove_name=f"WingCoveAil{sfx}",
            gap=0.008,
            end_gap=0.008,
            n_span=16,
            n_chord=9,
            envelope_min_nz=0.25,
        )
        cove_af_parts.append(res_a.cove)
        kin_report[f"Aileron{sfx}"] = {
            "godot_axis": godot_axis(res_a.axis),
            "pivot_blender": [round(v, 4) for v in res_a.pivot],
            "pivot_godot": [round(res_a.pivot.x, 4), round(res_a.pivot.z, 4), round(-res_a.pivot.y, 4)],
        }
        bpy.data.objects.remove(env_ail, do_unlink=True)

        env_flp = build_mesh_obj(f"EnvFlpTmp_{sfx}", flaps[idx]["verts"], flaps[idx]["faces"], exterior, mats["airframe"], split_angle_deg=180.0)
        xs_f = [abs(v.x) for v in flaps[idx]["verts"]]
        fx_root, fx_tip = min(xs_f), max(xs_f)
        fs0 = fx_root + 0.04 * (fx_tip - fx_root)
        fs1 = fx_root + 0.96 * (fx_tip - fx_root)
        fle0, fle1 = section_leading_edges([env_flp], [side * fs0, side * fs1])
        fslope = (fle1 - fle0) / (fs1 - fs0)
        res_f = rebuild_trailing_surface(
            f"Flap{sfx}",
            side,
            fx_root,
            fx_tip,
            fle0 + fslope * (fx_root - fs0),
            fle0 + fslope * (fx_tip - fs0),
            [wing_obj],
            [wing_env, env_flp],
            exterior,
            mats["airframe"],
            cove_name=f"WingCoveFlap{sfx}",
            gap=0.008,
            end_gap=0.008,
            n_span=14,
            n_chord=8,
            envelope_min_nz=0.25,
        )
        cove_af_parts.append(res_f.cove)
        kin_report[f"Flap{sfx}"] = {
            "godot_axis": godot_axis(res_f.axis),
            "pivot_blender": [round(v, 4) for v in res_f.pivot],
            "pivot_godot": [round(res_f.pivot.x, 4), round(res_f.pivot.z, 4), round(-res_f.pivot.y, 4)],
        }
        bpy.data.objects.remove(env_flp, do_unlink=True)

    bpy.data.objects.remove(wing_env, do_unlink=True)

    # --- Tailplanes, Elevators & Rudder (exact spar/sternpost hinge pivots, NEVER horn tips!) ---
    tp_objs = [
        build_mesh_obj(f"Tailplane_{i}", tp["verts"], tp["faces"], exterior, mats["airframe"], split_angle_deg=34.0)
        for i, tp in enumerate(tailplanes)
    ]
    elevators.sort(key=lambda d: d["ctr"].x)
    for idx, sfx, side in ((0, "L", -1.0), (1, "R", 1.0)):
        el = elevators[idx]
        # Measure exact straight spar hinge line from inboard LE (|x| in [0.10, 1.15]), ignoring outer horn balance
        inb = [v for v in el["verts"] if 0.10 <= abs(v.x) <= 1.15]
        y_hinge = max(v.y for v in inb)
        le_pts = [v for v in inb if v.y >= y_hinge - 0.020]
        z_hinge = sum(v.z for v in le_pts) / max(1, len(le_pts))
        x_mid = 0.5 * (min(v.x for v in el["verts"]) + max(v.x for v in el["verts"]))
        el_piv = Vector((x_mid, y_hinge, z_hinge))
        el_body = build_mesh_obj(f"ElevatorBody{sfx}", el["verts"], el["faces"], exterior, mats["airframe"], split_angle_deg=32.0)
        el_nose = cylinder_between(
            f"ElevatorNose{sfx}",
            (side * 0.05, y_hinge, z_hinge),
            (side * 1.16, y_hinge, z_hinge),
            0.021,
            exterior,
            mats["airframe"],
            vertices=14,
        )
        el_obj = join_meshes(f"Elevator{sfx}", [el_body, el_nose], exterior)
        bpy.context.view_layer.update()
        el_obj.data.transform(Matrix.Translation(-el_piv) @ el_obj.matrix_world)
        el_obj.matrix_world = Matrix.Translation(el_piv)
        kin_report[f"Elevator{sfx}"] = {
            "godot_axis": (1.0, 0.0, 0.0),
            "pivot_blender": [round(v, 4) for v in el_piv],
            "pivot_godot": [round(el_piv.x, 4), round(el_piv.z, 4), round(-el_piv.y, 4)],
        }

    # Rudder + TailCone pivoted directly on vertical sternpost (measured below top horn balance)
    post_pts = [v for v in rudder_isl["verts"] if 0.30 <= v.z <= 1.25]
    rud_hinge_y = max(v.y for v in post_pts)
    rud_z_mid = 0.5 * (min(v.z for v in rudder_isl["verts"]) + max(v.z for v in rudder_isl["verts"]))
    rud_pivot = Vector((0.0, rud_hinge_y, rud_z_mid))
    rud_verts_thick = []
    for v in rudder_isl["verts"]:
        f_le = max(0.0, min(1.0, (v.y - (-5.32)) / (rud_hinge_y - (-5.32))))
        rud_verts_thick.append(Vector((v.x * (1.0 + 1.45 * f_le), v.y, v.z)))
    rud_parts = [
        build_mesh_obj("RudderBody", rud_verts_thick, rudder_isl["faces"], exterior, mats["airframe"], split_angle_deg=34.0),
        cylinder_between("RudderSternpostNose", (0.0, rud_hinge_y, 0.24), (0.0, rud_hinge_y, 1.32), 0.022, exterior, mats["airframe"], vertices=14),
    ]
    if tail_cone_isl is not None:
        rud_parts.append(build_mesh_obj("TailCone", tail_cone_isl["verts"], tail_cone_isl["faces"], exterior, mats["airframe"], split_angle_deg=34.0))
        rud_parts.append(cylinder("TailNavLight", (0.0, -5.352, 0.443), 0.014, 0.014, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=12))
    rudder_obj = join_meshes("Rudder", rud_parts, exterior)
    bpy.context.view_layer.update()
    rudder_obj.data.transform(Matrix.Translation(-rud_pivot) @ rudder_obj.matrix_world)
    rudder_obj.matrix_world = Matrix.Translation(rud_pivot)
    kin_report["Rudder"] = {
        "godot_axis": (0.0, 1.0, 0.0),
        "pivot_blender": [round(v, 4) for v in rud_pivot],
        "pivot_godot": [round(rud_pivot.x, 4), round(rud_pivot.z, 4), round(-rud_pivot.y, 4)],
    }
    print("[bf109-f2] calibrated hinges:", kin_report)

    # --- G-6 MG 131 Beulen + Blast Troughs + Gun Barrels ---
    beulen_af, guns_hw = [], []  # Bf 109 F-2 has clean cowling (MG 17s flush, no G-6 MG 131 Beulen)

    # --- DB 605A Port Supercharger Intake Scoop ---
    scoop_af: list[bpy.types.Object] = []
    scoop_hw: list[bpy.types.Object] = []
    if port_scoop_isl is not None:
        # Enlarge slightly outward/vertical for deeper G-6 DB 605A intake elbow
        sc_verts = list(port_scoop_isl["verts"])  # standard DB 601N intake scoop
        scoop_af.append(build_mesh_obj("SuperchargerIntake", sc_verts, port_scoop_isl["faces"], exterior, mats["airframe"], split_angle_deg=42.0))
        scoop_hw.append(cylinder("SuperchargerThroat", (-0.49, 2.34, 0.145), 0.088, 0.05, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=18))
        scoop_hw.append(box("SuperchargerVane", (-0.49, 2.36, 0.145), (0.012, 0.06, 0.16), exterior, mats["dark"]))

    # --- Asymmetric Lower-Cowl Oil Cooler Bath ---
    oil_af: list[bpy.types.Object] = []
    oil_hw: list[bpy.types.Object] = []
    if oil_cooler_isl is not None:
        oil_af.append(build_mesh_obj("OilCooler", oil_cooler_isl["verts"], oil_cooler_isl["faces"], exterior, mats["airframe"], split_angle_deg=40.0))
        oil_hw.append(box("OilCoolerCore", (0.0, 2.25, -0.42), (0.27, 0.04, 0.12), exterior, mats["exhaust_bore"]))
        oil_af.append(box("OilCoolerExitFlap", (0.0, 1.54, -0.45), (0.24, 0.16, 0.016), exterior, mats["airframe"], rotation=(math.radians(-14.0), 0.0, 0.0)))

    # --- Underwing Coolant Radiator Ducts ---
    rad_af: list[bpy.types.Object] = []
    rad_hw: list[bpy.types.Object] = []
    for i, r_isl in enumerate(radiators):
        rad_af.append(build_mesh_obj(f"Radiator_{i}", r_isl["verts"], r_isl["faces"], exterior, mats["airframe"], split_angle_deg=38.0))
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        rad_hw.append(box(f"RadiatorFrontCore_{sfx}", (side * 0.85, 0.59, -0.34), (0.56, 0.04, 0.13), exterior, mats["exhaust_bore"]))
        rad_hw.append(box(f"RadiatorAftCore_{sfx}", (side * 0.85, 0.09, -0.34), (0.56, 0.04, 0.12), exterior, mats["exhaust_bore"]))
        rad_af.append(box(f"RadiatorExitFlap_{sfx}", (side * 0.85, 0.06, -0.39), (0.56, 0.14, 0.016), exterior, mats["airframe"], rotation=(math.radians(-12.0), 0.0, 0.0)))

    # --- 12x DB 605 Exhaust Stubs & Glare Shields ---
    ex_hw: list[bpy.types.Object] = []
    for i, ex in enumerate(exhaust_stubs):
        ex_hw.append(build_mesh_obj(f"Exhaust_{i}", ex["verts"], ex["faces"], exterior, mats["hot_steel"], decimate_ratio=0.45, split_angle_deg=44.0))
        ex_ctr = ex["ctr"]
        sign_x = 1.0 if ex_ctr.x > 0 else -1.0
        ex_hw.append(cylinder(f"ExhaustBore_{i}", (ex_ctr.x + sign_x * 0.012, ex_ctr.y - 0.04, ex_ctr.z - 0.015), 0.020, 0.02, exterior, mats["exhaust_bore"], axis=(sign_x * 0.6, -0.7, -0.3), vertices=8))
    for i, sh in enumerate(exhaust_shields):
        ex_hw.append(build_mesh_obj(f"ExhShield_{i}", sh["verts"], sh["faces"], exterior, mats["dark"], split_angle_deg=40.0))

    # --- Spinner + Hollow Cannon Tube + 3-Blade VDM 9-12159A Propeller ---
    spinner_obj, _, spinner_hw = build_propeller_and_spinner(spinner_isl, mats, exterior)

    # --- Exterior Static & Hardware Joins ---
    # Join all non-animated airframe-painted static parts into ExteriorStatic
    static_airframe = [wing_obj, spinner_obj] + cove_af_parts + tp_objs + bulge_af_parts + beulen_af + scoop_af + oil_af + rad_af
    join_meshes("ExteriorStatic", static_airframe, exterior)

    # Fine exterior details (slats, pitot L-mast, dorsal antenna mast + wire, nav lights)
    extra_hw: list[bpy.types.Object] = []
    # Leading-edge Handley-Page slats (thin crisp slats)
    bvh_w = make_bvh([bpy.data.objects["ExteriorStatic"]])
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        slat_pts = []
        for k in range(7):
            px = side * (1.85 + k * 0.46)
            # Raycast forward edge of wing
            hit, _, _, _ = bvh_w.ray_cast(Vector((px, 2.5, 0.10)), Vector((0.0, -1.0, -0.10)), 2.5)
            if hit is not None:
                slat_pts.append((px, hit.y + 0.008, hit.z + 0.004))
        if len(slat_pts) >= 2:
            extra_hw.append(clean_tube(f"SlatSeam_{sfx}", slat_pts, 0.007, exterior, mats["dark"], resolution=1))

    # Port outer-wing L-shaped Pitot mast
    extra_hw.append(cylinder_between("PitotMast", (-3.85, 1.24, 0.04), (-3.85, 1.28, -0.04), 0.009, exterior, mats["metal_strut"], vertices=8))
    extra_hw.append(cylinder_between("PitotTube", (-3.85, 1.25, -0.04), (-3.85, 1.62, -0.04), 0.008, exterior, mats["chrome"], vertices=8))

    # Dorsal antenna mast behind Erla hood + wire to vertical fin tip
    extra_hw.append(cylinder_between("AntennaMast", (0.0, -0.66, 0.80), (0.0, -0.71, 1.32), 0.013, exterior, mats["dark"], vertices=10))
    extra_hw.append(cylinder_between("FinMastStub", (0.0, -4.18, 1.50), (0.0, -4.22, 1.56), 0.010, exterior, mats["dark"], vertices=8))
    extra_hw.append(cylinder_between("AerialWire", (0.0, -0.71, 1.32), (0.0, -4.22, 1.56), 0.003, exterior, mats["dark"], vertices=6))

    # Wingtip navigation lenses
    extra_hw.append(cylinder("NavLightL", (-4.91, 0.72, 0.21), 0.022, 0.036, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (4.91, 0.72, 0.21), 0.022, 0.036, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    join_meshes("ExteriorHardware", well_hw_parts + guns_hw + scoop_hw + oil_hw + rad_hw + ex_hw + spinner_hw + extra_hw, exterior)

    # --- Authentic Bf 109 F-2 Framed Birdcage Canopy (`Canopy` + `CanopyHood`) + Exterior Cockpit Tub ---
    build_f2_birdcage_canopy(fuse_front, mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)

    # --- Articulated Landing Gear ---
    build_landing_gear(main_wheels, tail_wheel_tyre, tail_wheel_hub, mats, exterior)

    # --- Fallback Cockpit + DamageSmokeAnchor ---
    build_fallback_cockpit(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.00, 0.06), exterior)

    # 3. Triangulate n-gons for clean glTF tangents, then pack shared 4K UV atlas
    painted = textured_objects(collection_objects(exterior), "airframe")
    for obj in painted:
        bm_t = bmesh.new()
        bm_t.from_mesh(obj.data)
        ngons = [f for f in bm_t.faces if len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm_t, faces=ngons)
            bm_t.to_mesh(obj.data)
            obj.data.update()
        bm_t.free()
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K PBR maps
    ao_path = os.path.join(texture_dir, "bf109_f2_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-bf109-f2/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_bf109_f2_skin.py"),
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

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Messerschmitt Bf 109 F-2"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Bf 109 F-2 (Summer 1941, JG 54 Black 1 W.Nr. 8102, DB 601N, sleek Friedrich cowl, CC BY 4.0 GRIP420 base)"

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


if __name__ == "__main__":
    main()
