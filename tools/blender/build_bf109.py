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
     (`bf109_paint_albedo.png`, `bf109_camo_normal.png`, `bf109_camo_orm.png`,
     `bf109_camo_ao.png`) via `build_bf109_skin.py` (Protected ADR-0015).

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
    naca_offset,
    new_collection,
    reset_scene,
    superellipse,
    tube_from_points,
    uv_unwrap_all,
)
from skin_closure import close_skin  # noqa: E402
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

ID = "bf109-g6"
SPAN = 9.92
LENGTH = 8.95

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
#   tail: (-4.40 aft, 0.0, -0.450 bottom) with R=0.175 m (350x135 mm G-6 tyre) -> center Z=-0.275 m
MAIN_WHEEL_POS = (1.22, 0.90, -1.138)
MAIN_WHEEL_RADIUS = 0.330
TAIL_WHEEL_POS = (0.0, -4.400, -0.275)
TAIL_WHEEL_RADIUS = 0.175
TAIL_WHEEL_HALF_WIDTH = 0.0675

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
    paint_path = os.path.join(texture_dir, "bf109_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "bf109_camo_normal.png")
    orm_path = os.path.join(texture_dir, "bf109_camo_orm.png")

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


def stamp_skin_tag(obj: bpy.types.Object, tag_id: int) -> None:
    """Stamp an integer skin-zone tag onto every face of obj so joined ExteriorStatic
    preserves exact Fuselage / Wing / Fin / Tailplane / GearDoor paint classification."""
    attr = obj.data.attributes.get("skin_tag")
    if attr is None:
        attr = obj.data.attributes.new(name="skin_tag", type="INT", domain="FACE")
    for i in range(len(obj.data.polygons)):
        attr.data[i].value = tag_id


def prepare_bf109_fuselage(
    fuse_raw: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    carve_k4_tail_bay: bool = False,
    strip_donor_tub: bool = False,
    strip_inner_firewall: bool = True,
) -> tuple[bpy.types.Object, BVHTree]:
    """Prepare the donor fuselage for continuous airfoil fin/rudder lofting:
    - Returns an uncarved BVHTree of the ventral tailcone for flush stowed tail doors.
    - Optionally strips internal donor cockpit tub (K-4) or enclosed forward firewall.
    - Cleanly clips the coarse paper-thin FBX dorsal fin above the tailcone spine behind Y=-3.72.
    - Optionally carves the K-4 retractable tailwheel bay (or seals the F-2/G-6 tailwheel recess).
    - Caps the clipped dorsal spine cleanly with consistent outward winding."""
    bvh_uncarved = make_bvh([fuse_raw])

    bm = bmesh.new()
    bm.from_mesh(fuse_raw.data)
    bm.faces.ensure_lookup_table()

    if strip_donor_tub:
        skin = BVHTree.FromBMesh(bm)
        inner = []
        for f in bm.faces:
            c = f.calc_center_median()
            if not -0.66 < c.y < 0.668 or c.z < -0.12:
                continue
            side = Vector((1.0 if c.x >= 0.0 else -1.0, 0.0, 0.0))
            hit, _, _, _ = skin.ray_cast(c + side * 0.004, side, 0.5)
            lip = 0.40 < c.z < 0.45 and abs(c.x) < 0.325 and -0.45 < c.y < 0.655
            deck = -0.66 < c.y < -0.36 and c.z > 0.38 and abs(f.normal.y) > 0.35
            if hit is not None or lip or deck:
                inner.append(f)
        if inner:
            bmesh.ops.delete(bm, geom=inner, context="FACES")
            bm.faces.ensure_lookup_table()

    if strip_inner_firewall:
        bvh_fw = BVHTree.FromBMesh(bm)
        inner_fw = []
        for f in bm.faces:
            c = f.calc_center_median()
            if not (0.68 <= c.y <= 1.25 and -0.04 <= c.z <= 0.36 and abs(c.x) <= 0.33):
                continue
            side_v = Vector((1.0 if c.x >= 0.0 else -1.0, 0.0, 0.0))
            hit_s, _, _, _ = bvh_fw.ray_cast(c + side_v * 0.004, side_v, 0.45)
            hit_u, _, _, _ = bvh_fw.ray_cast(c + Vector((0.0, 0.0, 0.004)), Vector((0.0, 0.0, 1.0)), 0.55)
            if hit_s is not None and hit_u is not None:
                inner_fw.append(f)
        if inner_fw:
            bmesh.ops.delete(bm, geom=inner_fw, context="FACES")
            bm.faces.ensure_lookup_table()

    # Clip coarse paper-thin FBX dorsal fin above the dorsal tailcone spine behind Y = -3.72
    def _spine_cut_z(y: float) -> float:
        t = max(0.0, min(1.0, (-3.72 - y) / (-3.72 - (-4.705))))
        return 0.675 - 0.110 * t

    bmesh.ops.bisect_plane(
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        plane_co=(0.0, -3.72, 0.0),
        plane_no=(0.0, 1.0, 0.0),
    )
    bm.faces.ensure_lookup_table()
    drop_fin = [
        f for f in bm.faces
        if f.calc_center_median().y < -3.72 and f.calc_center_median().z > _spine_cut_z(f.calc_center_median().y)
    ]
    if drop_fin:
        bmesh.ops.delete(bm, geom=drop_fin, context="FACES")

    if carve_k4_tail_bay:
        for cut_y in (-4.16, -3.76):
            bmesh.ops.bisect_plane(
                bm,
                geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(0.0, cut_y, 0.0),
                plane_no=(0.0, 1.0, 0.0),
            )
        bm.faces.ensure_lookup_table()
        drop_bay = [
            f for f in bm.faces
            if -4.16 < f.calc_center_median().y < -3.76
            and abs(f.calc_center_median().x) < 0.052
            and f.calc_center_median().z < 0.17
        ]
        if drop_bay:
            bmesh.ops.delete(bm, geom=drop_bay, context="FACES")

    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(fuse_raw.data)
    bm.free()
    fuse_raw.data.update()

    # Cap the clipped dorsal tailcone spine cleanly with an upward-facing ridge strip
    spine_rings = []
    for i in range(11):
        t = i / 10.0
        yv = -3.72 - t * (4.705 - 3.72)
        zc = _spine_cut_z(yv)
        hw = 0.110 * (1.0 - 0.80 * (t ** 1.15))
        spine_rings.append([(-hw, yv, zc - 0.020), (0.0, yv, zc + 0.002), (hw, yv, zc - 0.020)])
    cap_verts = [v for r in spine_rings for v in r]
    cap_faces = []
    for i in range(len(spine_rings) - 1):
        b0 = i * 3
        b1 = (i + 1) * 3
        cap_faces.append((b0, b1, b1 + 1, b0 + 1))
        cap_faces.append((b0 + 1, b1 + 1, b1 + 2, b0 + 2))
    spine_cap = mesh_object("TailSpineCap", cap_verts, cap_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
    spine_cap.modifiers.clear()
    bm_sc = bmesh.new()
    bm_sc.from_mesh(spine_cap.data)
    bmesh.ops.recalc_face_normals(bm_sc, faces=bm_sc.faces)
    if sum(f.normal.z for f in bm_sc.faces) < 0.0:
        bmesh.ops.reverse_faces(bm_sc, faces=bm_sc.faces)
    bm_sc.to_mesh(spine_cap.data)
    bm_sc.free()
    spine_cap.data.update()

    join_list = [fuse_raw, spine_cap]

    # Close the recessed donor FBX ventral tailwheel slot (y in [-4.16, -4.65]) cleanly on ALL
    # three variants with a curved U-section keel plug whose upper flanks tuck strictly inside
    # the narrow tailcone walls (zero floating lip, zero side overhang, zero aft hole on K-4).
    seal_rings = []
    for i in range(8):
        t = i / 7.0
        yv = -4.16 - t * 0.49  # -4.16 .. -4.65
        zc = 0.132 + t * 0.077  # exact keel curve: 0.132 @ -4.16 -> 0.209 @ -4.65
        hw = 0.048 * (1.0 - 0.62 * t)
        seal_rings.append([
            (-hw, yv, zc + 0.085),
            (-hw * 0.72, yv, zc + 0.024),
            (0.0, yv, zc),
            (hw * 0.72, yv, zc + 0.024),
            (hw, yv, zc + 0.085),
        ])
    sv = [v for r in seal_rings for v in r]
    sf = []
    n_sp = 5
    for i in range(len(seal_rings) - 1):
        b0 = i * n_sp
        b1 = (i + 1) * n_sp
        for j in range(n_sp - 1):
            sf.append((b0 + j, b0 + j + 1, b1 + j + 1, b1 + j))
    belly_seal = mesh_object("TailBellySeal", sv, sf, exterior, mats["airframe"], smooth=True, split_angle_deg=180.0)
    belly_seal.modifiers.clear()
    bm_bs = bmesh.new()
    bm_bs.from_mesh(belly_seal.data)
    bmesh.ops.recalc_face_normals(bm_bs, faces=bm_bs.faces)
    if sum(f.normal.z for f in bm_bs.faces) > 0.0:
        bmesh.ops.reverse_faces(bm_bs, faces=bm_bs.faces)
    bm_bs.to_mesh(belly_seal.data)
    bm_bs.free()
    belly_seal.data.update()
    join_list.append(belly_seal)

    joined = join_meshes("FuselageIntact", join_list, exterior)
    bm_j = bmesh.new()
    bm_j.from_mesh(joined.data)
    bmesh.ops.remove_doubles(bm_j, verts=bm_j.verts, dist=0.0005)
    bmesh.ops.recalc_face_normals(bm_j, faces=bm_j.faces)
    flank_dot = sum(
        f.normal.x * (1.0 if f.calc_center_median().x >= 0.0 else -1.0)
        for f in bm_j.faces
        if abs(f.calc_center_median().x) > 0.15 and abs(f.normal.x) > 0.5
    )
    if flank_dot < 0.0:
        bmesh.ops.reverse_faces(bm_j, faces=bm_j.faces)
    bm_j.to_mesh(joined.data)
    bm_j.free()
    joined.data.update()
    return joined, bvh_uncarved


def _bf109_smooth_wing_lo_z(ax: float, y: float) -> float:
    """Smooth un-indented outer wing lower-surface Z across |X| in [0.55, 1.90], Y in [0.50, 1.45]."""
    return -0.358 + 0.119 * (ax - 0.60) + 0.045 * ((y - 1.15) ** 2)


def heal_fbx_wing_underside(wing_obj: bpy.types.Object) -> None:
    """Flatten the donor FBX's shallow polygonal wheel-bay / leg-trough indent on the wing
    underside (|X| in [0.55, 1.78], Y in [0.72, 1.32]) smoothly onto the true airfoil lower
    skin so subsequent circular wheel-well carving and stowed gear doors have zero stray
    diagonal walls, sawtooth edges, or dimples."""
    bvh_pre = make_bvh([wing_obj])
    bm = bmesh.new()
    bm.from_mesh(wing_obj.data)
    bm.verts.ensure_lookup_table()
    moved = 0
    for v in bm.verts:
        ax = abs(v.co.x)
        y = v.co.y
        if 0.54 <= ax <= 1.78 and 0.70 <= y <= 1.34:
            _, z_hi = _surface_z(bvh_pre, v.co.x, y, -0.35, -0.05)
            z_smooth = _bf109_smooth_wing_lo_z(ax, y)
            # Only touch lower-skin and indented FBX bay vertices (stay >= 4.5 cm below upper skin)
            if v.co.z < z_hi - 0.040 and v.co.z > z_smooth + 0.010:
                v.co.z = z_smooth
                moved += 1
    if moved:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(wing_obj.data)
        wing_obj.data.update()
    bm.free()


def _interp_curve(knots: list[tuple[float, float]], x: float) -> float:
    """Smooth piecewise-linear / Catmull-Rom interpolation clamped at endpoints."""
    if x <= knots[0][0]:
        return knots[0][1]
    if x >= knots[-1][0]:
        return knots[-1][1]
    for i in range(len(knots) - 1):
        x0, y0 = knots[i]
        x1, y1 = knots[i + 1]
        if x0 <= x <= x1:
            t = (x - x0) / max(1e-9, x1 - x0)
            # Smoothstep blend between local tangents (monotone-safe Hermite)
            p_prev = knots[max(0, i - 1)]
            p_next = knots[min(len(knots) - 1, i + 2)]
            m0 = (y1 - p_prev[1]) / max(1e-9, x1 - p_prev[0]) if i > 0 else (y1 - y0) / max(1e-9, x1 - x0)
            m1 = (p_next[1] - y0) / max(1e-9, p_next[0] - x0) if i + 1 < len(knots) - 1 else (y1 - y0) / max(1e-9, x1 - x0)
            dx = x1 - x0
            s = (y1 - y0) / max(1e-9, dx)
            # Clamp tangents (Fritsch-Carlson style) to eliminate any overshoot
            if m0 * s < 0.0:
                m0 = 0.0
            else:
                m0 = math.copysign(min(abs(m0), 2.2 * abs(s)), s)
            if m1 * s < 0.0:
                m1 = 0.0
            else:
                m1 = math.copysign(min(abs(m1), 2.2 * abs(s)), s)
            h00 = 2 * t ** 3 - 3 * t ** 2 + 1
            h10 = t ** 3 - 2 * t ** 2 + t
            h01 = -2 * t ** 3 + 3 * t ** 2
            h11 = t ** 3 - t ** 2
            return h00 * y0 + h10 * dx * m0 + h01 * y1 + h11 * dx * m1
    return knots[-1][1]


def build_bf109_tail(
    variant: str,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, list[bpy.types.Object], bpy.types.Object, list[bpy.types.Object], Vector, dict]:
    """Build continuous NACA 0010 vertical Fin + Rudder and cantilevered Horizontal
    Stabilizers + Elevators matched to the Bf 109 F-2 / G-6 / K-4 blueprints.

    Eliminates paper-thin FBX slabs, hinge daylight slits, notched lower rudders,
    protruding boxy Flettner tabs, and horn-tip elevator pivots.
    """
    is_k4 = variant == "k4"
    hinge_y = -4.705
    z_top = 1.695 if is_k4 else 1.560

    # --- 1. Continuous Vertical Fin & Rudder Profile ---
    if is_k4:
        # Tall broad wooden K-4 fin & large rudder (matched to bf109-k4/profiles.json)
        le_knots = [
            (0.48, -3.72), (0.62, -3.79), (0.80, -3.90),
            (1.02, -4.05), (1.24, -4.20), (1.44, -4.34), (1.56, -4.44),
            (1.64, -4.54), (1.682, -4.63), (1.695, -4.700),
        ]
        te_knots = [
            (0.22, -4.73), (0.26, -4.96), (0.33, -5.24), (0.43, -5.390),
            (0.54, -5.412), (0.76, -5.406), (1.02, -5.366), (1.26, -5.300),
            (1.44, -5.218), (1.56, -5.118), (1.64, -4.990), (1.682, -4.862),
            (1.695, -4.745),
        ]
    else:
        # Standard rounded Bf 109 F-2 / G-6 vertical fin & rudder (matched to bf109-g6/profiles.json)
        le_knots = [
            (0.48, -3.74), (0.62, -3.81), (0.80, -3.91),
            (1.00, -4.04), (1.20, -4.17), (1.36, -4.28), (1.46, -4.38),
            (1.525, -4.49), (1.552, -4.60), (1.560, -4.695),
        ]
        te_knots = [
            (0.22, -4.73), (0.26, -4.95), (0.33, -5.22), (0.43, -5.350),
            (0.54, -5.365), (0.74, -5.355), (0.96, -5.315), (1.18, -5.245),
            (1.36, -5.145), (1.46, -5.045), (1.525, -4.930), (1.552, -4.825),
            (1.560, -4.735),
        ]

    def _fuse_spine_half_w(y: float) -> float:
        """Measured FuselageRear half-width near the dorsal spine (y in [-3.72, -4.75])."""
        t = max(0.0, min(1.0, (-3.72 - y) / (-3.72 - (-4.75))))
        return 0.115 * (1.0 - 0.82 * (t ** 1.05))

    def _fin_half_t(z: float, u: float, c_total: float, yv: float = -4.50) -> float:
        """Continuous symmetric NACA 0010 half-thickness across full fin+rudder chord,
        clamped smoothly inside the slender tailcone spine below Z=0.66 so zero shelf protrudes."""
        t_tip = max(0.0, min(1.0, (z - (z_top - 0.22)) / 0.22))
        tc = 0.092 * (1.0 - 0.28 * (t_tip ** 1.4))
        base = naca_offset(0.0, 0.4, tc, max(0.0, min(1.0, u)))[1] * c_total
        # Smooth crest cap taper over the top 3.5 cm
        crest_scale = math.sqrt(max(0.02, 1.0 - max(0.0, (z - (z_top - 0.045)) / 0.046) ** 2))
        hw = max(0.0022, base * crest_scale)
        # Below Z=0.68, taper smoothly to stay strictly within FuselageRear spine width (0 side shelf!)
        if z < 0.68:
            t_lo = max(0.0, min(1.0, (0.68 - z) / 0.20))
            spine_lim = _fuse_spine_half_w(yv) * (0.90 - 0.28 * t_lo)
            hw = min(hw, max(0.008, spine_lim))
        return hw

    # 22 cosine-clustered vertical stations for Fin (Z in [0.50, z_top - 0.001]) — roots sit cleanly
    # inside TailSpineCap (Z=0.56..0.67) and NEVER poke out the narrow lower fuselage flanks!
    z_fin_lo = 0.50
    z_fin_hi = z_top - 0.001
    n_zf = 22
    fin_zs = [
        z_fin_lo + (z_fin_hi - z_fin_lo) * (1.0 - math.cos(0.5 * math.pi * i / (n_zf - 1)))
        for i in range(n_zf)
    ]
    fin_rings = []
    n_cf = 10
    for z in fin_zs:
        y_le = _interp_curve(le_knots, z)
        y_te = _interp_curve(te_knots, z)
        y_fin_aft = hinge_y + 0.003
        if y_le < y_fin_aft + 0.014:
            y_le = y_fin_aft + 0.014
        c_total = max(0.08, y_le - y_te)
        c_fin = y_le - y_fin_aft
        u_h = max(0.10, min(0.90, c_fin / c_total))
        hw_h = _fin_half_t(z, u_h, c_total, y_fin_aft)

        ring = []
        # Starboard side: LE -> aft lip
        for k in range(n_cf):
            f_c = 0.5 * (1.0 - math.cos(math.pi * k / (n_cf - 1)))
            yv = y_le - f_c * c_fin
            u = (y_le - yv) / c_total
            hw = 0.0 if k == 0 else _fin_half_t(z, u, c_total, yv)
            ring.append((hw, yv, z))
        # Subtle concave fin cove at sternpost
        cove_depth = min(hw_h * 0.42, c_fin * 0.35)
        ring.append((hw_h * 0.55, y_fin_aft + cove_depth * 0.65, z))
        ring.append((0.0, y_fin_aft + cove_depth, z))
        ring.append((-hw_h * 0.55, y_fin_aft + cove_depth * 0.65, z))
        # Port side: aft lip -> LE
        for k in range(n_cf - 1, 0, -1):
            f_c = 0.5 * (1.0 - math.cos(math.pi * k / (n_cf - 1)))
            yv = y_le - f_c * c_fin
            u = (y_le - yv) / c_total
            hw = _fin_half_t(z, u, c_total, yv)
            ring.append((-hw, yv, z))
        fin_rings.append(ring)

    fin_obj = loft("Fin", fin_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0)
    stamp_skin_tag(fin_obj, 7)

    # 24 cosine-clustered vertical stations for Rudder (Z in [0.22, z_top])
    z_rud_lo = 0.220
    n_zr = 24
    rud_zs = []
    for i in range(n_zr):
        s = 0.5 * (1.0 - math.cos(math.pi * i / (n_zr - 1)))
        rud_zs.append(z_rud_lo + (z_top - z_rud_lo) * s)

    rud_rings = []
    n_nose = 4  # semi-cylinder nose points per side
    n_aft = 7   # smooth NACA aft curve points per side
    for z in rud_zs:
        y_le = _interp_curve(le_knots, z)
        y_te = _interp_curve(te_knots, z)
        c_total = max(0.08, y_le - y_te)
        u_h = max(0.15, min(0.85, (y_le - hinge_y) / c_total))
        hw_h = _fin_half_t(z, u_h, c_total, hinge_y) * 0.96
        if z < 0.52:
            # Blend lower rudder hinge thickness smoothly to fuselage tailpost width (~0.020 m)
            bot_t = max(0.0, min(1.0, (0.52 - z) / 0.30))
            hw_h = min(hw_h, 0.032 * (1.0 - 0.42 * bot_t))
        if z < 0.32:
            bot_s = max(0.28, (z - 0.22) / 0.10)
            hw_h *= (0.48 + 0.52 * math.sqrt(bot_s))
        c_rud = max(0.032, hinge_y - y_te)
        r_nose = min(hw_h, c_rud * 0.40)

        ring = []
        for k in range(n_nose):
            ang = 0.5 * math.pi * k / (n_nose - 1)
            ring.append((r_nose * math.sin(ang), hinge_y + r_nose * math.cos(ang), z))
        for k in range(1, n_aft):
            fr = k / (n_aft - 1)
            yv = hinge_y - fr * c_rud
            hw = hw_h * ((1.0 - fr) ** 0.85) + 0.0020 * fr
            if k == n_aft - 1:
                hw = 0.0020
            ring.append((hw, yv, z))
        for k in range(n_aft - 1, 0, -1):
            fr = k / (n_aft - 1)
            yv = hinge_y - fr * c_rud
            hw = hw_h * ((1.0 - fr) ** 0.85) + 0.0020 * fr
            if k == n_aft - 1:
                hw = 0.0020
            ring.append((-hw, yv, z))
        for k in range(n_nose - 1, 0, -1):
            ang = 0.5 * math.pi * k / (n_nose - 1)
            ring.append((-r_nose * math.sin(ang), hinge_y + r_nose * math.cos(ang), z))
        rud_rings.append(ring)

    rud_body = loft("RudderBody", rud_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0)
    rud_parts = [rud_body]

    # Subtle flush-integrated trailing-edge trim / Flettner tabs (thin wedge flush with TE, 0 step!)
    tab_specs = (
        (("FlettnerTabLower", 0.58, 0.90), ("FlettnerTabUpper", 1.04, 1.34))
        if is_k4
        else (("RudderTrimTab", 0.64, 0.94),)
    )
    for tab_name, z0, z1 in tab_specs:
        t_rings = []
        for tz in (z0, 0.5 * (z0 + z1), z1):
            yt = _interp_curve(te_knots, tz)
            t_rings.append([
                (0.0040, yt + 0.042, tz),
                (0.0022, yt - 0.002, tz),
                (-0.0022, yt - 0.002, tz),
                (-0.0040, yt + 0.042, tz),
            ])
        rud_parts.append(loft(tab_name, t_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0))

    nav_y = _interp_curve(te_knots, 0.455) - 0.002
    rud_parts.append(cylinder("TailNavLight", (0.0, nav_y, 0.455), 0.013, 0.014, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=12))

    rud_pivot = Vector((0.0, hinge_y, 0.880))
    rudder_obj = join_meshes("Rudder", rud_parts, exterior)
    stamp_skin_tag(rudder_obj, 2)
    bpy.context.view_layer.update()
    rudder_obj.data.transform(Matrix.Translation(-rud_pivot) @ rudder_obj.matrix_world)
    rudder_obj.matrix_world = Matrix.Translation(rud_pivot)

    # Exact crest anchor point on Fin leading edge for FinMastStub (never floating!)
    z_mast = 1.620 if is_k4 else 1.485
    y_mast = _interp_curve(le_knots, z_mast)
    fin_crest_pt = Vector((0.0, y_mast, z_mast))

    # --- 2. Continuous Airfoil Cantilevered Horizontal Stabilizers & Elevators ---
    # Blueprint-aligned span |X| in [0.020, 1.415] (total 2.83 m), straight hinge at Y = -4.665, Z = +0.800
    z_tail = 0.800
    tp_hinge_y = -4.665
    x_tip = 1.415
    x_round_start = 1.185

    def _tp_le_te(ax: float) -> tuple[float, float]:
        if ax <= x_round_start:
            t = max(0.0, (ax - 0.02) / (x_round_start - 0.02))
            y_le = -4.060 + t * (-4.215 - (-4.060))
            y_te = -5.045 + t * (-4.940 - (-5.045))
            return y_le, y_te
        # Smooth elliptical rounded Bf 109 horizontal tail tip
        u = min(1.0, (ax - x_round_start) / (x_tip - x_round_start))
        s = math.sqrt(max(0.0, 1.0 - u * u))
        y_mid = -4.578
        half_c_start = 0.5 * (-4.215 - (-4.940))
        return y_mid + half_c_start * s, y_mid - half_c_start * s

    def _tp_half_z(ax: float, u: float, c_total: float) -> float:
        tip_fade = math.sqrt(max(0.02, 1.0 - max(0.0, (ax - 1.24) / (x_tip - 1.24 + 0.005)) ** 2))
        tc = 0.102 * (1.0 - 0.14 * min(1.0, ax / x_tip))
        return max(0.0020, naca_offset(0.0, 0.4, tc, max(0.0, min(1.0, u)))[1] * c_total * tip_fade)

    tp_objs: list[bpy.types.Object] = []
    elev_objs: list[bpy.types.Object] = []
    kin_tail: dict[str, dict] = {
        "Rudder": {
            "godot_axis": (0.0, 1.0, 0.0),
            "pivot_blender": [round(v, 4) for v in rud_pivot],
            "pivot_godot": [round(rud_pivot.x, 4), round(rud_pivot.z, 4), round(-rud_pivot.y, 4)],
        }
    }

    # Spanwise stations: linear across straight section + cosine-clustered around rounded tip
    base_xs = [0.025 + i * (x_round_start - 0.025) / 8.0 for i in range(9)]
    tip_xs = [
        x_round_start + (x_tip - x_round_start) * math.sin(0.5 * math.pi * k / 8.0)
        for k in range(1, 9)
    ]
    all_xs = base_xs + tip_xs

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # A. Fixed Tailplane (from y_le back to tp_hinge_y + 0.004 with concave cove)
        tp_rings = []
        for ax in all_xs:
            y_le, y_te = _tp_le_te(ax)
            y_aft = max(y_te + 0.006, tp_hinge_y + 0.004)
            if y_le <= y_aft + 0.012:
                continue
            c_total = max(0.06, y_le - y_te)
            c_tp = y_le - y_aft
            u_h = max(0.10, min(0.95, c_tp / c_total))
            hz_h = _tp_half_z(ax, u_h, c_total)
            cove_d = min(hz_h * 0.40, c_tp * 0.30)

            ring = []
            # Upper contour LE -> aft lip
            for k in range(10):
                fc = 0.5 * (1.0 - math.cos(math.pi * k / 9.0))
                yv = y_le - fc * c_tp
                u = (y_le - yv) / c_total
                hz = 0.0 if k == 0 else _tp_half_z(ax, u, c_total)
                ring.append((side * ax, yv, z_tail + hz))
            # Concave cove at hinge
            ring.append((side * ax, y_aft + cove_d * 0.65, z_tail + hz_h * 0.55))
            ring.append((side * ax, y_aft + cove_d, z_tail))
            ring.append((side * ax, y_aft + cove_d * 0.65, z_tail - hz_h * 0.55))
            # Lower contour aft lip -> LE
            for k in range(9, 0, -1):
                fc = 0.5 * (1.0 - math.cos(math.pi * k / 9.0))
                yv = y_le - fc * c_tp
                u = (y_le - yv) / c_total
                hz = _tp_half_z(ax, u, c_total)
                ring.append((side * ax, yv, z_tail - hz))
            tp_rings.append(ring)

        if side < 0:
            tp_rings.reverse()
        tp_mesh = loft(f"Tailplane_{sfx}", tp_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0)
        stamp_skin_tag(tp_mesh, 8)
        tp_objs.append(tp_mesh)

        # Small streamlined root fairing fillet where horizontal tailplane meets vertical fin
        rf_rings = []
        for k in range(7):
            t = k / 6.0
            yv = -4.02 - t * 0.63
            s_bell = math.sin(math.pi * t) ** 0.7
            hw_r = 0.024 + 0.058 * s_bell
            hz_r = 0.014 + 0.048 * s_bell
            rf_rings.append([
                (side * 0.015, yv, z_tail + hz_r),
                (side * hw_r, yv, z_tail + hz_r * 0.55),
                (side * (hw_r + 0.025 * s_bell), yv, z_tail),
                (side * hw_r, yv, z_tail - hz_r * 0.55),
                (side * 0.015, yv, z_tail - hz_r),
            ])
        if side < 0:
            rf_rings = [list(reversed(r)) for r in rf_rings]
        rf_obj = loft(f"TailplaneFairing_{sfx}", rf_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0)
        stamp_skin_tag(rf_obj, 8)
        tp_objs.append(rf_obj)

        # B. Articulated Elevator (from |X| = 0.055 out to rounded tip, rounded LE nose on tp_hinge_y)
        el_xs = [0.055 + i * (x_round_start - 0.055) / 8.0 for i in range(9)] + tip_xs[:-1]
        el_rings = []
        for ax in el_xs:
            y_le, y_te = _tp_le_te(ax)
            c_total = max(0.06, y_le - y_te)
            c_el = tp_hinge_y - y_te
            if c_el < 0.028:
                continue
            u_h = max(0.15, min(0.85, (y_le - tp_hinge_y) / c_total))
            hz_h = _tp_half_z(ax, u_h, c_total) * 0.96
            r_nose = min(hz_h, c_el * 0.42)

            ring = []
            # Rounded cylindrical leading-edge nose centered at tp_hinge_y
            for k in range(5):
                ang = 0.5 * math.pi * k / 4.0
                ring.append((side * ax, tp_hinge_y + r_nose * math.cos(ang), z_tail + r_nose * math.sin(ang)))
            # Upper aft contour -> TE
            for k in range(1, 8):
                fr = k / 7.0
                yv = tp_hinge_y - fr * c_el
                u = (y_le - yv) / c_total
                hz_naca = _tp_half_z(ax, u, c_total) * 0.96
                hz = hz_naca * (1.0 - fr) + max(0.0020, hz_naca * 0.35) * fr
                if k == 7:
                    hz = 0.0020
                ring.append((side * ax, yv, z_tail + hz))
            # Lower aft contour TE -> hinge
            for k in range(7, 0, -1):
                fr = k / 7.0
                yv = tp_hinge_y - fr * c_el
                u = (y_le - yv) / c_total
                hz_naca = _tp_half_z(ax, u, c_total) * 0.96
                hz = hz_naca * (1.0 - fr) + max(0.0020, hz_naca * 0.35) * fr
                if k == 7:
                    hz = 0.0020
                ring.append((side * ax, yv, z_tail - hz))
            # Lower nose back to front apex
            for k in range(4, 0, -1):
                ang = 0.5 * math.pi * k / 4.0
                ring.append((side * ax, tp_hinge_y + r_nose * math.cos(ang), z_tail - r_nose * math.sin(ang)))
            el_rings.append(ring)

        if side < 0:
            el_rings.reverse()
        el_body = loft(f"ElevatorBody{sfx}", el_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0)

        # Subtle flush inboard elevator trim tab (|X| in [0.16, 0.54], flush with TE thickness)
        et_rings = []
        for ax in (0.16, 0.35, 0.54):
            _, yte = _tp_le_te(ax)
            et_rings.append([
                (side * ax, yte + 0.036, z_tail + 0.0034),
                (side * ax, yte - 0.002, z_tail + 0.0020),
                (side * ax, yte - 0.002, z_tail - 0.0020),
                (side * ax, yte + 0.036, z_tail - 0.0034),
            ])
        if side < 0:
            et_rings.reverse()
        el_tab = loft(f"ElevatorTrimTab{sfx}", et_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)

        el_piv = Vector((side * 0.750, tp_hinge_y, z_tail))
        el_obj = join_meshes(f"Elevator{sfx}", [el_body, el_tab], exterior)
        stamp_skin_tag(el_obj, 2)
        bpy.context.view_layer.update()
        el_obj.data.transform(Matrix.Translation(-el_piv) @ el_obj.matrix_world)
        el_obj.matrix_world = Matrix.Translation(el_piv)
        elev_objs.append(el_obj)
        kin_tail[f"Elevator{sfx}"] = {
            "godot_axis": (1.0, 0.0, 0.0),
            "pivot_blender": [round(v, 4) for v in el_piv],
            "pivot_godot": [round(el_piv.x, 4), round(el_piv.z, 4), round(-el_piv.y, 4)],
        }

    return fin_obj, tp_objs, rudder_obj, elev_objs, fin_crest_pt, kin_tail


def build_bf109_radiators(
    wing_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object], list[bpy.types.Object], dict]:
    """Build sleek, flush, dihedral-following under-wing Bf 109 F/G/K coolant radiator ducts,
    flush upper trailing-edge wing skins, strictly recessed honeycomb cores, and clean
    leading-edge-pivoted RadiatorFlapL/R exit flaps. Zero protruding bars or clipping boxes."""
    rad_af: list[bpy.types.Object] = []
    rad_hw: list[bpy.types.Object] = []
    rad_flaps: list[bpy.types.Object] = []
    kin_rad: dict[str, dict] = {}

    x_in_wing = 0.514
    x_out_wing = 1.182
    x_in_bath = 0.524
    x_out_bath = 1.172
    y_front = 0.460
    y_core = 0.350
    y_hinge = -0.140

    def _te_yz(ax: float) -> tuple[float, float]:
        t = max(0.0, min(1.0, (ax - x_in_wing) / (x_out_wing - x_in_wing)))
        return (-0.512 + t * (-0.390 - (-0.512)), -0.286 + t * (-0.249 - (-0.286)))

    def _wing_lo_hi(side: float, ax: float, y: float) -> tuple[float, float]:
        """Smoothly sample local uncarved wing lower/upper Z; extrapolates cleanly aft of Y=+0.05."""
        if y >= 0.060:
            zlo, zhi = _surface_z(wing_bvh, side * ax, y, -0.32, -0.15)
            # Guard fallback rays near wing cutout edges
            if zlo > -0.43 and zhi < -0.06:
                return zlo, zhi
        # Interpolate linearly from Y=+0.08 wing section to trailing edge
        zlo0, zhi0 = _surface_z(wing_bvh, side * ax, 0.095, -0.25, -0.21)
        y_te, z_te = _te_yz(ax)
        t = max(0.0, min(1.0, (0.095 - y) / max(0.05, 0.095 - y_te)))
        return zlo0 + t * (z_te - 0.008 - zlo0), zhi0 + t * (z_te + 0.004 - zhi0)

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        # 1. Flush upper wing trailing-edge bridge closing the radiator bay cutout seamlessly
        # Overlap +/-1.6 cm in X and forward to Y=+0.120 into the solid wing so ZERO hairline slot exists!
        up_rings = []
        n_x = 9
        x_u0 = x_in_wing - 0.016
        x_u1 = x_out_wing + 0.016
        for k in range(n_x):
            ax = x_u0 + (x_u1 - x_u0) * k / (n_x - 1)
            y_te, z_te = _te_yz(max(x_in_wing, min(x_out_wing, ax)))
            zlo_f, zhi_f = _wing_lo_hi(side, ax, 0.120)
            zlo_m, zhi_m = _wing_lo_hi(side, ax, 0.5 * (0.120 + y_te))
            ring = [
                (side * ax, 0.120, zhi_f + 0.001),
                (side * ax, 0.5 * (0.120 + y_te), zhi_m + 0.001),
                (side * ax, y_te, z_te + 0.003),
                (side * ax, y_te, z_te - 0.008),
                (side * ax, 0.5 * (0.120 + y_te), zlo_m - 0.001),
                (side * ax, 0.120, zlo_f - 0.001),
            ]
            up_rings.append(ring)
        if side < 0:
            up_rings.reverse()
        up_obj = loft(f"RadUpperWing_{sfx}", up_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=34.0)
        stamp_skin_tag(up_obj, 1)
        rad_af.append(up_obj)

        # 2. Sleek low-drag trapezoidal chamfered-corner under-wing radiator bath (Y in [y_hinge, y_front])
        # Follows exact 6.5 deg wing dihedral along x_in_bath..x_out_bath; hollowed front intake!
        bath_stations = [
            # (y, depth_below_wing, side_inset)
            (y_front, 0.084, 0.006),
            (y_front - 0.025, 0.095, 0.002),
            (0.320, 0.102, 0.000),
            (0.160, 0.098, 0.000),
            (0.000, 0.088, 0.002),
            (y_hinge, 0.076, 0.004),
        ]
        # Build hollow duct shell (outer skin + rolled intake lip + recessed dark throat)
        outer_rings = []
        inner_rings = []
        chamfer = 0.018
        wall_t = 0.010
        for yv, depth, sinset in bath_stations:
            ax0 = x_in_bath + sinset
            ax1 = x_out_bath - sinset
            z0_lo, _ = _wing_lo_hi(side, ax0, yv)
            z1_lo, _ = _wing_lo_hi(side, ax1, yv)
            # Tuck top edge +1.8 cm into wing lower skin so there is ZERO gap
            z0_top = z0_lo + 0.018
            z1_top = z1_lo + 0.018
            z0_bot = z0_lo - depth
            z1_bot = z1_lo - depth

            pts_o = [
                (side * ax0, yv, z0_top),
                (side * ax0, yv, z0_bot + chamfer),
                (side * (ax0 + chamfer), yv, z0_bot),
                (side * (ax1 - chamfer), yv, z1_bot),
                (side * ax1, yv, z1_bot + chamfer),
                (side * ax1, yv, z1_top),
            ]
            if side < 0:
                pts_o.reverse()
            outer_rings.append(pts_o)

            ax0_i = ax0 + wall_t
            ax1_i = ax1 - wall_t
            z0_i_top = z0_lo - 0.008
            z1_i_top = z1_lo - 0.008
            z0_i_bot = z0_bot + wall_t
            z1_i_bot = z1_bot + wall_t
            pts_i = [
                (side * ax0_i, yv, z0_i_top),
                (side * ax0_i, yv, z0_i_bot + chamfer * 0.6),
                (side * (ax0_i + chamfer * 0.6), yv, z0_i_bot),
                (side * (ax1_i - chamfer * 0.6), yv, z1_i_bot),
                (side * ax1_i, yv, z1_i_bot + chamfer * 0.6),
                (side * ax1_i, yv, z1_i_top),
            ]
            if side < 0:
                pts_i.reverse()
            inner_rings.append(pts_i)

        n_r = len(outer_rings)
        n_p = len(outer_rings[0])
        verts_b = []
        faces_b = []
        for r in outer_rings:
            verts_b.extend(r)
        for r in inner_rings:
            verts_b.extend(r)
        for i in range(n_r - 1):
            for j in range(n_p):
                jn = (j + 1) % n_p
                a0, a1 = i * n_p + j, i * n_p + jn
                b0, b1 = (i + 1) * n_p + j, (i + 1) * n_p + jn
                faces_b.append((a0, b0, b1, a1))
                ia0, ia1 = (n_r + i) * n_p + j, (n_r + i) * n_p + jn
                ib0, ib1 = (n_r + i + 1) * n_p + j, (n_r + i + 1) * n_p + jn
                faces_b.append((ia0, ia1, ib1, ib0))
        for j in range(n_p):
            jn = (j + 1) % n_p
            faces_b.append((j, jn, n_r * n_p + jn, n_r * n_p + j))
        o_end = (n_r - 1) * n_p
        i_end = (2 * n_r - 1) * n_p
        for j in range(n_p):
            jn = (j + 1) % n_p
            faces_b.append((o_end + j, i_end + j, i_end + jn, o_end + jn))

        bath_obj = mesh_object(f"RadBath_{sfx}", verts_b, faces_b, exterior, mats["airframe"], smooth=True, split_angle_deg=34.0)
        stamp_skin_tag(bath_obj, 1)
        rad_af.append(bath_obj)

        # Tapered aft side cheeks closing the triangle between RadBath rear wall and RadiatorFlap trailing edge
        for cheek_ax, cheek_lbl in ((x_in_bath + 0.006, "In"), (x_out_bath - 0.006, "Out")):
            y_te_c, z_te_c = _te_yz(cheek_ax)
            zh_lo_c, _ = _wing_lo_hi(side, cheek_ax, y_hinge)
            hw_c = 0.006
            c_rings = [
                [
                    (side * (cheek_ax - hw_c), y_hinge + 0.004, zh_lo_c + 0.010),
                    (side * (cheek_ax + hw_c), y_hinge + 0.004, zh_lo_c + 0.010),
                    (side * (cheek_ax + hw_c), y_hinge + 0.004, zh_lo_c - 0.072),
                    (side * (cheek_ax - hw_c), y_hinge + 0.004, zh_lo_c - 0.072),
                ],
                [
                    (side * (cheek_ax - hw_c), y_te_c + 0.018, z_te_c + 0.002),
                    (side * (cheek_ax + hw_c), y_te_c + 0.018, z_te_c + 0.002),
                    (side * (cheek_ax + hw_c), y_te_c + 0.018, z_te_c - 0.018),
                    (side * (cheek_ax - hw_c), y_te_c + 0.018, z_te_c - 0.018),
                ],
            ]
            ck_obj = loft(f"RadCheek_{sfx}_{cheek_lbl}", c_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=30.0)
            stamp_skin_tag(ck_obj, 1)
            rad_af.append(ck_obj)

        # 3. Strictly recessed radiator core matrix inside intake throat (Y = y_core) + subtle internal splitter vanes
        ax0_c = x_in_bath + 0.020
        ax1_c = x_out_bath - 0.020
        zc0_lo, _ = _wing_lo_hi(side, ax0_c, y_core)
        zc1_lo, _ = _wing_lo_hi(side, ax1_c, y_core)
        zc0_bk, _ = _wing_lo_hi(side, ax0_c, y_core - 0.12)
        zc1_bk, _ = _wing_lo_hi(side, ax1_c, y_core - 0.12)
        core_d = 0.072
        c_front = [
            (side * ax0_c, y_core, zc0_lo - 0.010),
            (side * ax0_c, y_core, zc0_lo - core_d),
            (side * ax1_c, y_core, zc1_lo - core_d),
            (side * ax1_c, y_core, zc1_lo - 0.010),
        ]
        c_back = [
            (side * ax0_c, y_core - 0.12, zc0_bk - 0.010),
            (side * ax0_c, y_core - 0.12, zc0_bk - (core_d - 0.008)),
            (side * ax1_c, y_core - 0.12, zc1_bk - (core_d - 0.008)),
            (side * ax1_c, y_core - 0.12, zc1_bk - 0.010),
        ]
        if side < 0:
            c_front.reverse()
            c_back.reverse()
        rad_hw.append(loft(f"RadCore_{sfx}", [c_front, c_back], exterior, mats["exhaust_bore"], cap_start=True, cap_end=True, split_angle_deg=30.0))

        # 2 crisp internal vertical splitter vanes strictly recessed inside the intake throat (never protruding!)
        for frac in (0.33, 0.67):
            ax_v = ax0_c + frac * (ax1_c - ax0_c)
            zv_lo, _ = _wing_lo_hi(side, ax_v, y_core + 0.04)
            v_pts = [
                (side * (ax_v - 0.003), y_core + 0.06, zv_lo - 0.014),
                (side * (ax_v + 0.003), y_core + 0.06, zv_lo - 0.014),
                (side * (ax_v + 0.003), y_core + 0.06, zv_lo - 0.070),
                (side * (ax_v - 0.003), y_core + 0.06, zv_lo - 0.070),
            ]
            v_back = [(p[0], y_core - 0.01, p[2] + 0.004) for p in v_pts]
            rad_hw.append(loft(f"RadVane_{sfx}_{int(frac*100)}", [v_pts, v_back], exterior, mats["dark"], cap_start=True, cap_end=True, split_angle_deg=30.0))

        # 4. Clean flush hinged trailing-edge exit flap (`RadiatorFlapL/R`, tag 1) nested cleanly inside side cheeks
        ax0_f = x_in_bath + 0.013
        ax1_f = x_out_bath - 0.013
        z_h0 = _wing_lo_hi(side, ax0_f, y_hinge)[0] - 0.072
        z_h1 = _wing_lo_hi(side, ax1_f, y_hinge)[0] - 0.072
        p_h0 = Vector((side * ax0_f, y_hinge, z_h0))
        p_h1 = Vector((side * ax1_f, y_hinge, z_h1))
        flap_piv = 0.5 * (p_h0 + p_h1)
        hinge_vec = (p_h1 - p_h0).normalized() if side > 0 else (p_h0 - p_h1).normalized()

        flap_rings = []
        for k in range(5):
            t = k / 4.0
            ax = ax0_f + t * (ax1_f - ax0_f)
            zh = z_h0 + t * (z_h1 - z_h0)
            y_te, z_te = _te_yz(ax)
            z_aft = z_te - 0.018
            ring = [
                (side * ax, y_hinge + 0.006, zh + 0.007),
                (side * ax, y_te + 0.012, z_aft + 0.005),
                (side * ax, y_te + 0.012, z_aft - 0.005),
                (side * ax, y_hinge + 0.006, zh - 0.006),
            ]
            flap_rings.append(ring)
        if side < 0:
            flap_rings.reverse()
        flap_obj = loft(f"RadiatorFlap{sfx}", flap_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=34.0)
        stamp_skin_tag(flap_obj, 1)
        bpy.context.view_layer.update()
        flap_obj.data.transform(Matrix.Translation(-flap_piv) @ flap_obj.matrix_world)
        flap_obj.matrix_world = Matrix.Translation(flap_piv)
        rad_flaps.append(flap_obj)
        kin_rad[f"RadiatorFlap{sfx}"] = {
            "godot_axis": godot_axis(hinge_vec),
            "pivot_blender": [round(v, 4) for v in flap_piv],
            "pivot_godot": [round(flap_piv.x, 4), round(flap_piv.z, 4), round(-flap_piv.y, 4)],
        }

    return rad_af, rad_hw, rad_flaps, kin_rad


def build_bf109_stowed_gear(
    variant: str,
    wing_bvh: BVHTree,
    fuse_bvh: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build GearStowedL, GearStowedR (and GearStowedTail for K-4) Empty parents with
    single-material children matching AircraftVisual LOD0/1/2 material reuse contract:
    - F-2 / G-6: flush leg-trough fairing + retracted circular tyre, spoked hub, and
      inner axle strut cleanly nestled inside the open circular wheel well (0 upper poke-through!).
    - K-4: flush closed leg-trough + outer circular wheel-well doors, plus flush closed
      ventral clamshell tailwheel doors under GearStowedTail."""
    is_k4 = variant == "k4"
    bay_y = 0.94 if is_k4 else 0.92
    bay_rad = 0.320 if is_k4 else 0.305

    def _smooth_lo(px: float, py: float) -> float:
        zlo_b, _ = _surface_z(wing_bvh, px, py, -0.34, -0.10)
        return min(zlo_b, _bf109_smooth_wing_lo_z(abs(px), py))

    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        cx = side * 1.18
        zlo_c = _smooth_lo(cx, bay_y)
        _, zhi_c = _surface_z(wing_bvh, cx, bay_y, -0.285, -0.096)
        stowed_empty = empty(f"GearStowed{sfx}", (cx, bay_y, zlo_c + 0.04), exterior)

        if not is_k4:
            # --- F-2 / G-6: 1. Flush leg-trough fairing door (single-material airframe, tag=6) ---
            door_rings = []
            tx0, tx1 = 0.555, 0.990
            ty0, ty1 = 0.815, 1.045
            for k in range(6):
                ax = tx0 + (tx1 - tx0) * k / 5.0
                z0 = _smooth_lo(side * ax, ty0)
                z1 = _smooth_lo(side * ax, ty1)
                ring = [
                    (side * ax, ty0, z0 - 0.003),
                    (side * ax, ty1, z1 - 0.003),
                    (side * ax, ty1, z1 + 0.014),
                    (side * ax, ty0, z0 + 0.014),
                ]
                door_rings.append(ring)
            if side < 0:
                door_rings.reverse()
            st_door = loft(f"GearStowedDoor{sfx}", door_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)
            stamp_skin_tag(st_door, 6)
            repivot_and_parent(st_door, stowed_empty.location, stowed_empty)

            # --- F-2 / G-6: 2. Retracted circular tyre nestled inside open circular bay (0 upper poke-through!) ---
            dihedral_rad = math.radians(6.5)
            r_tyre = bay_rad - 0.014  # crisp 1.4 cm recessed shadow gap inside R=0.305 bay rim
            r_hub = 0.145
            z_bot_c = zlo_c + 0.010
            z_top_c = min(zhi_c - 0.028, z_bot_c + 0.110)
            z_mid_c = 0.5 * (z_bot_c + z_top_c)
            half_thick = max(0.030, 0.5 * (z_top_c - z_bot_c))

            n_seg = 22
            r_mid = 0.5 * (r_hub + r_tyre)
            r_tube = 0.5 * (r_tyre - r_hub)
            prof_angles = [math.tau * j / 10.0 for j in range(10)]
            tyre_verts = []
            tyre_faces = []
            cos_d, sin_d = math.cos(dihedral_rad), math.sin(dihedral_rad)
            for si in range(n_seg):
                ang = math.tau * si / n_seg
                ca, sa = math.cos(ang), math.sin(ang)
                for pa in prof_angles:
                    rr = r_mid + r_tube * math.cos(pa)
                    zz_local = half_thick * math.sin(pa)
                    dx = rr * ca
                    dy = rr * sa
                    wx = cx + dx * cos_d - side * zz_local * sin_d
                    wz = z_mid_c + side * dx * sin_d + zz_local * cos_d
                    # Clamp strictly >= 2.2 cm below upper wing skin -> guaranteed 0.0 mm upper poke-through!
                    _, z_hi_pt = _surface_z(wing_bvh, wx, bay_y + dy, -0.30, -0.08)
                    wz = min(wz, z_hi_pt - 0.022)
                    tyre_verts.append((wx, bay_y + dy, wz))
            n_p = len(prof_angles)
            for si in range(n_seg):
                sn = (si + 1) % n_seg
                for pi in range(n_p):
                    pn = (pi + 1) % n_p
                    tyre_faces.append((si * n_p + pi, sn * n_p + pi, sn * n_p + pn, si * n_p + pn))
            st_tyre = mesh_object(f"GearStowedTyre{sfx}", tyre_verts, tyre_faces, exterior, mats["tyre"], smooth=True, split_angle_deg=55.0)
            repivot_and_parent(st_tyre, stowed_empty.location, stowed_empty)

            # --- F-2 / G-6: 3. Dished Bf 109 wheel hub + axle cap (single-material metal_hub) ---
            n_axis = Vector((-side * sin_d, 0.0, cos_d)).normalized()
            hub_center = Vector((cx, bay_y, z_mid_c - 0.004))
            hub_parts = [
                cylinder(f"StHubDisk_{sfx}", hub_center, r_hub + 0.008, half_thick * 1.05, exterior, mats["metal_hub"], axis=tuple(n_axis), vertices=20),
                cylinder(f"StHubBoss_{sfx}", hub_center - n_axis * (half_thick * 0.44), 0.048, 0.026, exterior, mats["metal_hub"], axis=tuple(n_axis), vertices=14),
            ]
            for k in range(6):
                a = math.tau * k / 6.0
                p0 = hub_center - n_axis * (half_thick * 0.46) + Vector((math.cos(a) * 0.042 * cos_d, math.sin(a) * 0.042, side * math.cos(a) * 0.042 * sin_d))
                p1 = hub_center - n_axis * (half_thick * 0.42) + Vector((math.cos(a) * (r_hub - 0.012) * cos_d, math.sin(a) * (r_hub - 0.012), side * math.cos(a) * (r_hub - 0.012) * sin_d))
                hub_parts.append(cylinder_between(f"StHubRib_{sfx}_{k}", p0, p1, 0.008, exterior, mats["metal_hub"], vertices=6))
            st_hub = join_meshes(f"GearStowedHub{sfx}", hub_parts, exterior)
            repivot_and_parent(st_hub, stowed_empty.location, stowed_empty)

            # --- F-2 / G-6: 4. Inner strut arm reaching from trough edge into wheel hub (single-material metal_strut) ---
            p_in = Vector((side * 0.90, bay_y + 0.01, _smooth_lo(side * 0.90, bay_y) + 0.042))
            p_out = hub_center - n_axis * (half_thick * 0.54)
            st_strut = cylinder_between(f"GearStowedStrut{sfx}", p_in, p_out, 0.024, exterior, mats["metal_strut"], vertices=10)
            repivot_and_parent(st_strut, stowed_empty.location, stowed_empty)
        else:
            # --- K-4: Flush closed leg-trough fairing + smooth concentric circular outer wheel-well door ---
            door_rings = []
            tx0, tx1 = 0.555, 0.990
            ty0, ty1 = 0.815, 1.055
            for k in range(6):
                ax = tx0 + (tx1 - tx0) * k / 5.0
                z0 = _smooth_lo(side * ax, ty0)
                z1 = _smooth_lo(side * ax, ty1)
                ring = [
                    (side * ax, ty0, z0 - 0.003),
                    (side * ax, ty1, z1 - 0.003),
                    (side * ax, ty1, z1 + 0.014),
                    (side * ax, ty0, z0 + 0.014),
                ]
                door_rings.append(ring)
            if side < 0:
                door_rings.reverse()
            trough_cover = loft(f"K4StowedTrough_{sfx}", door_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=35.0)

            # Smooth 2-ring concentric flush outer wheel-well cover contoured strictly to smooth wing lower skin
            r_cov = bay_rad + 0.024
            r_mid_c = r_cov * 0.52
            n_c = 24
            c_verts = [(cx, bay_y, zlo_c - 0.003), (cx, bay_y, zlo_c + 0.014)]
            c_faces = []
            for r_ring in (r_mid_c, r_cov):
                for i in range(n_c):
                    ang = math.tau * i / n_c
                    px = cx + r_ring * math.cos(ang)
                    py = bay_y + r_ring * math.sin(ang)
                    zp = _smooth_lo(px, py)
                    c_verts.append((px, py, zp - 0.003))
                    c_verts.append((px, py, zp + 0.014))
            # Center fan -> mid ring (base=2)
            for i in range(n_c):
                ni = (i + 1) % n_c
                mb0, mt0 = 2 + 2 * i, 3 + 2 * i
                mb1, mt1 = 2 + 2 * ni, 3 + 2 * ni
                ob0, ot0 = 2 + 2 * n_c + 2 * i, 3 + 2 * n_c + 2 * i
                ob1, ot1 = 2 + 2 * n_c + 2 * ni, 3 + 2 * n_c + 2 * ni
                c_faces.append((0, mb1, mb0))
                c_faces.append((1, mt0, mt1))
                c_faces.append((mb0, mb1, ob1, ob0))
                c_faces.append((mt0, ot0, ot1, mt1))
                c_faces.append((ob0, ob1, ot1, ot0))
            wheel_cover = mesh_object(f"K4StowedWheelCover_{sfx}", c_verts, c_faces, exterior, mats["airframe"], smooth=True, split_angle_deg=38.0)

            st_door = join_meshes(f"GearStowedDoor{sfx}", [trough_cover, wheel_cover], exterior)
            stamp_skin_tag(st_door, 6)
            repivot_and_parent(st_door, stowed_empty.location, stowed_empty)

    # --- K-4: Closed ventral clamshell tailwheel doors (`GearStowedTail` -> `GearStowedTailDoors`) ---
    # Sample directly from uncarved fuselage belly over y in [-3.75, -4.16] -> 100% flush with hull!
    if is_k4:
        st_tail_empty = empty("GearStowedTail", (0.0, -3.96, 0.12), exterior)
        door_parts = []
        y_sts = [-3.75, -3.85, -3.96, -4.06, -4.16]
        for ds, dlbl in ((-1.0, "L"), (1.0, "R")):
            d_rings = []
            for yv in y_sts:
                zc_k = 0.027 + (-3.70 - yv) * 0.200
                xs = [0.001, 0.018, 0.036, 0.054]
                outer_pts = []
                inner_pts = []
                for ax in xs:
                    zlo_f, _ = _surface_z(fuse_bvh, ds * ax, yv, zc_k, 0.65)
                    outer_pts.append((ds * ax, yv, zlo_f - 0.002))
                    inner_pts.append((ds * ax, yv, zlo_f + 0.010))
                ring = outer_pts + list(reversed(inner_pts))
                if ds < 0:
                    ring.reverse()
                d_rings.append(ring)
            door_parts.append(loft(f"K4ClosedTailDoor_{dlbl}", d_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=38.0))
        st_tail_doors = join_meshes("GearStowedTailDoors", door_parts, exterior)
        stamp_skin_tag(st_tail_doors, 6)
        repivot_and_parent(st_tail_doors, st_tail_empty.location, st_tail_empty)


def build_bf109_trailing_fork_and_wheel(
    p_yoke: Vector,
    u_strut: Vector,
    tw_ctr: Vector,
    tail_wheel_radius: float,
    tyre_half_width: float,
    yoke_radius: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    """Build sculpted cast-steel trailing caster fork (aligned to raked strut yoke and
    sweeping aft-and-down to the axle) plus full-profile circular Bf 109 tail tyre and
    detailed recessed hub. Shared across F-2, G-6, and K-4."""
    u_s = u_strut.normalized()
    v_fork = tw_ctr - p_yoke
    u_fork = v_fork.normalized()
    # In-plane normal pointing up-and-aft perpendicular to u_fork
    n_fork = Vector((0.0, -u_fork.z, u_fork.y)).normalized()

    fork_x = tyre_half_width + 0.013
    fork_parts: list[bpy.types.Object] = [
        # Machined caster knuckle / yoke aligned along the raked oleo strut axis
        cylinder(
            "GearTailYoke",
            p_yoke,
            yoke_radius,
            0.044,
            exterior,
            mats["metal_strut"],
            axis=u_s,
            vertices=16,
        ),
        cylinder(
            "GearTailYokeCollar",
            p_yoke - 0.020 * u_s,
            yoke_radius * 1.10,
            0.014,
            exterior,
            mats["dark"],
            axis=u_s,
            vertices=16,
        ),
    ]

    # Tapered cast trailing fork arms sweeping smoothly outward around tyre front and aft to axle
    arm_stations = [
        # (t_along_v_fork, x_frac, arch_offset_n, half_h_n, half_t_x)
        (0.00, 0.15, 0.004, 0.023, 0.011),
        (0.12, 0.68, 0.014, 0.022, 0.010),
        (0.26, 1.00, 0.012, 0.021, 0.0095),
        (0.50, 1.00, 0.007, 0.019, 0.0085),
        (0.78, 1.00, 0.002, 0.0165, 0.008),
        (1.00, 1.00, 0.000, 0.0145, 0.0075),
    ]
    n_sec = 10
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        arm_rings = []
        for t_s, xf, arch_n, hh, ht in arm_stations:
            ctr = p_yoke + t_s * v_fork + arch_n * n_fork + Vector((side * fork_x * xf, 0.0, 0.0))
            ring = []
            for k in range(n_sec):
                ang = math.tau * k / n_sec
                ca, sa = math.cos(ang), math.sin(ang)
                # Slightly flattened oval / chamfered cast blade section
                dx = ht * math.copysign(abs(ca) ** 0.80, ca)
                dn = hh * math.copysign(abs(sa) ** 0.80, sa)
                pt = ctr + Vector((dx, 0.0, 0.0)) + dn * n_fork
                ring.append((pt.x, pt.y, pt.z))
            arm_rings.append(ring)
        fork_parts.append(
            loft(
                f"GearTailFork{sfx}",
                arm_rings,
                exterior,
                mats["metal_strut"],
                cap_start=True,
                cap_end=True,
                split_angle_deg=42.0,
            )
        )
        # Cast axle boss & outer nut cap flanking the wheel hub
        fork_parts.append(
            cylinder(
                f"GearTailAxleBoss{sfx}",
                (side * fork_x, tw_ctr.y, tw_ctr.z),
                0.019,
                0.018,
                exterior,
                mats["metal_strut"],
                axis=(1.0, 0.0, 0.0),
                vertices=14,
            )
        )
        fork_parts.append(
            cylinder(
                f"GearTailAxleNut{sfx}",
                (side * (fork_x + 0.011), tw_ctr.y, tw_ctr.z),
                0.010,
                0.008,
                exterior,
                mats["dark"],
                axis=(1.0, 0.0, 0.0),
                vertices=8,
            )
        )

    # Transverse fork crown bridge & through-axle shaft
    fork_parts.append(
        cylinder_between(
            "GearTailForkBridge",
            p_yoke + 0.12 * v_fork + 0.013 * n_fork + Vector((-fork_x * 0.68, 0.0, 0.0)),
            p_yoke + 0.12 * v_fork + 0.013 * n_fork + Vector((fork_x * 0.68, 0.0, 0.0)),
            0.015,
            exterior,
            mats["metal_strut"],
            vertices=10,
        )
    )
    fork_parts.append(
        cylinder_between(
            "GearTailAxle",
            (-fork_x - 0.008, tw_ctr.y, tw_ctr.z),
            (fork_x + 0.008, tw_ctr.y, tw_ctr.z),
            0.012,
            exterior,
            mats["metal_strut"],
            vertices=12,
        )
    )

    # Full-profile circular balloon tailwheel tyre (bottom tangent EXACTLY at tw_ctr.z - tail_wheel_radius)
    r_outer = tail_wheel_radius
    r_rim = round(r_outer * 0.415, 4)
    wall = r_outer - r_rim
    hw = tyre_half_width
    prof = [
        (hw * 0.72, r_rim),
        (hw * 0.94, r_rim + 0.22 * wall),
        (hw * 1.00, r_rim + 0.48 * wall),
        (hw * 0.92, r_rim + 0.76 * wall),
        (hw * 0.62, r_outer - 0.005),
        (0.000, r_outer),
        (-hw * 0.62, r_outer - 0.005),
        (-hw * 0.92, r_rim + 0.76 * wall),
        (-hw * 1.00, r_rim + 0.48 * wall),
        (-hw * 0.94, r_rim + 0.22 * wall),
        (-hw * 0.72, r_rim),
    ]
    tw_verts: list[Vector] = []
    tw_faces: list[tuple[int, ...]] = []
    n_seg, n_p = 28, len(prof)
    for si in range(n_seg):
        ang = math.tau * si / n_seg
        cy, cz = math.cos(ang), math.sin(ang)
        for px, pr in prof:
            tw_verts.append(Vector((tw_ctr.x + px, tw_ctr.y + pr * cy, tw_ctr.z + pr * cz)))
    for si in range(n_seg):
        sn = (si + 1) % n_seg
        for pi in range(n_p - 1):
            tw_faces.append((
                si * n_p + pi,
                sn * n_p + pi,
                sn * n_p + pi + 1,
                si * n_p + pi + 1,
            ))

    wheel_parts = [
        mesh_object("TailTyre", tw_verts, tw_faces, exterior, mats["tyre"], smooth=True, split_angle_deg=55.0),
        cylinder("TailHubDrum", tw_ctr, r_rim + 0.004, hw * 1.46, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
        cylinder("TailHubFlangeL", (tw_ctr.x - hw * 0.70, tw_ctr.y, tw_ctr.z), r_rim + 0.006, 0.009, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
        cylinder("TailHubFlangeR", (tw_ctr.x + hw * 0.70, tw_ctr.y, tw_ctr.z), r_rim + 0.006, 0.009, exterior, mats["metal_hub"], axis=(1.0, 0.0, 0.0), vertices=24),
        cylinder("TailHubCap", tw_ctr, r_rim * 0.44, hw * 1.56, exterior, mats["metal_strut"], axis=(1.0, 0.0, 0.0), vertices=18),
    ]
    return fork_parts, wheel_parts


def build_bf109_fixed_tail_gear(
    tail_wheel_pos: tuple[float, float, float],
    tail_wheel_radius: float,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
    tyre_half_width: float = 0.0675,
) -> None:
    """Build authentic Bf 109 F-2 / G-6 fixed trailing tailwheel (`GearTail` -> `GearAssemblyTail`
    + `GearWheelTail`): forward ventral socket collar beneath the horizontal tailplane LE
    (Y=-4.025), ~37 deg aft-raked pleated leather/canvas dust boot + exposed chrome oleo,
    ~54-55 deg aft-swept cast trailing caster fork, and plump circular tail tyre seated
    strictly on aircraft.json contact Z=-0.450 m."""
    tw_ctr = Vector(tail_wheel_pos)
    is_large = tail_wheel_radius >= 0.160  # G-6 350x135 mm vs F-2 290x110 mm

    # Place caster yoke ahead-and-above the tyre at ~54-55 deg trailing fork angle with ~3.5 cm tyre clearance
    fork_angle_rad = math.radians(55.0 if is_large else 54.0)
    yoke_dist = tail_wheel_radius + (0.068 if is_large else 0.065)
    p_yoke = Vector((
        0.0,
        tw_ctr.y + yoke_dist * math.sin(fork_angle_rad),
        tw_ctr.z + yoke_dist * math.cos(fork_angle_rad),
    ))

    # Forward fuselage belly exit directly beneath horizontal stab LE (keel Z(-4.025) = +0.094 m)
    p_exit = Vector((0.0, -4.025, 0.094))
    strut_vec = p_yoke - p_exit
    strut_len = strut_vec.length
    u_strut = strut_vec / strut_len  # ~37 deg aft from vertical
    # Local orthogonal frame around u_strut: X=(1,0,0), N_strut in YZ plane
    n_strut = Vector((0.0, -u_strut.z, u_strut.y)).normalized()

    # Attachment pivot embedded cleanly inside tailcone keel above p_exit
    tail_pivot = p_exit - 0.060 * u_strut
    tail_empty = empty("GearTail", tail_pivot, exterior)

    # Streamlined ventral mounting collar hugging the sloped tailcone keel (half_w_bot = 0.075 m -> 0 overhang)
    r_boot_top = 0.054 if is_large else 0.049
    r_boot_bot = 0.037 if is_large else 0.033
    n_rad = 16
    collar_top = []
    collar_mid = []
    collar_bot = []
    for j in range(n_rad):
        ang = math.tau * j / n_rad
        ca, sa = math.cos(ang), math.sin(ang)
        # Upper collar sits cleanly embedded inside the sloped ventral keel (slope ~12.5 deg)
        y_off_top = 0.088 * sa
        z_keel_local = 0.094 + (-y_off_top) * 0.22
        collar_top.append((0.052 * ca, p_exit.y + y_off_top, z_keel_local + 0.042))
        collar_mid.append((0.052 * ca, p_exit.y + 0.074 * sa, z_keel_local - 0.004))
        p_cb = p_exit + 0.032 * u_strut + Vector((r_boot_top * 0.98 * ca, 0.0, 0.0)) + (r_boot_top * 1.12 * sa) * n_strut
        collar_bot.append((p_cb.x, p_cb.y, p_cb.z))
    collar_mesh = loft(
        "GearTailBellyCollar",
        [collar_top, collar_mid, collar_bot],
        exterior,
        mats["dark"],
        cap_start=True,
        cap_end=True,
        split_angle_deg=42.0,
    )

    # Stout aft-raked pleated leather/canvas dust gaiter lofted strictly perpendicular to u_strut
    s_boot_end = strut_len * 0.67
    boot_rings = []
    n_b_rings = 15
    for i in range(n_b_rings):
        t = i / (n_b_rings - 1)
        s = -0.015 + t * (s_boot_end + 0.015)
        ctr = p_exit + s * u_strut
        base_r = r_boot_top * (1.0 - t) + r_boot_bot * t
        pleat = 0.0032 * math.sin(t * math.pi * 5.0) * math.sin(t * math.pi)
        rr = base_r + pleat
        ring = []
        for j in range(n_rad):
            ang = math.tau * j / n_rad
            ca, sa = math.cos(ang), math.sin(ang)
            pt = ctr + Vector((rr * ca, 0.0, 0.0)) + (rr * 1.10 * sa) * n_strut
            ring.append((pt.x, pt.y, pt.z))
        boot_rings.append(ring)
    boot_mesh = loft(
        "GearTailLeatherBoot",
        boot_rings,
        exterior,
        mats["leather"],
        cap_start=True,
        cap_end=True,
        split_angle_deg=50.0,
    )

    p_boot_end = p_exit + s_boot_end * u_strut
    yoke_r = 0.032 if is_large else 0.029
    oleo_r = 0.023 if is_large else 0.021

    fork_parts, tw_parts = build_bf109_trailing_fork_and_wheel(
        p_yoke, u_strut, tw_ctr, tail_wheel_radius, tyre_half_width, yoke_r, mats, exterior
    )

    tail_upper_parts = [
        collar_mesh,
        boot_mesh,
        cylinder("GearTailBootClamp", p_boot_end, r_boot_bot * 1.08, 0.014, exterior, mats["dark"], axis=u_strut, vertices=16),
        cylinder_between("GearTailOleo", p_boot_end - 0.008 * u_strut, p_yoke, oleo_r, exterior, mats["chrome"], vertices=16),
    ] + fork_parts
    tail_assembly = join_meshes("GearAssemblyTail", tail_upper_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tw_ctr, exterior)
    parent_keep(tail_wheel_empty, tail_empty)
    tail_wheel_mesh = join_meshes("GearTyreHubTail", tw_parts, exterior)
    repivot_and_parent(tail_wheel_mesh, tw_ctr, tail_wheel_empty)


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
            ctr = f.calc_center_median()
            if _in_well(ctr.x, ctr.y, pad=0.14):
                _, z_hi_f = _surface_z(bvh_wing, ctr.x, ctr.y, -0.35, -0.05)
                if ctr.z < z_hi_f - 0.035:
                    for e in f.edges:
                        sub_edges.add(e)
        if sub_edges:
            bmesh.ops.subdivide_edges(bm, edges=list(sub_edges), cuts=1, use_grid_fill=True)
            bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.faces.ensure_lookup_table()
    del_faces = []
    for f in bm.faces:
        ctr = f.calc_center_median()
        if _in_well(ctr.x, ctr.y, pad=0.010):
            _, z_hi_f = _surface_z(bvh_wing, ctr.x, ctr.y, -0.35, -0.05)
            if ctr.z < z_hi_f - 0.035:
                del_faces.append(f)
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
            z_top = max(z_bot + 0.04, min(zhi - 0.024, zlo + 0.135))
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
            well_hw.append(box(f"WellRib_{sfx}_{rx_off:+.2f}", (rx, cy, zhi_r - 0.028), (0.010, half_rib * 1.75, 0.020), exterior, mats["wheel_well_rib"]))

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
        bulge_af.append(loft(f"WheelBulge{sfx}", bulge_rings, exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=42.0))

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
# Erla-Haube Split Canopy (`Canopy` + `CanopyHood` + `CanopyFrameLegacy`)
# ---------------------------------------------------------------------------


def build_erla_canopy(
    fuse_front: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build split clear Erla-Haube canopy aligned to bf109-g6_cockpit.glb."""
    count = 49
    # Tight Erla-Haube aligned cleanly to eye (0, -0.05, 0.72) & rear spine (0.854 m)
    fore_y = 0.435
    rear_y = -0.590
    ys_hood = [fore_y + (rear_y - fore_y) * i / 8.0 for i in range(9)]

    def _section(y: float) -> list[tuple[float, float, float]]:
        width, top = canopy_profile(y)
        base = min(FUSELAGE_TOP(y), 0.485) - 0.03
        return canopy_ring(y, width, top, base=base, count=count)

    # 1. Fixed Windscreen (`Canopy`): wider raked armoured pane (~48 deg) + raised quarter-lights + cowl skirts
    fore_ring = _section(fore_y)
    w_foot = min(fore_ring, key=lambda p: abs(p[0] - (-0.168)))
    e_foot = min(fore_ring, key=lambda p: abs(p[0] - (+0.168)))
    # Lower foot seated onto FuselageFront cowl arch (Z = 0.625 at Y = 0.658 -> ~48 deg rake to Z = 0.858)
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

    # Windscreen frame bars & cowl/sill sealing skirts (parented to Canopy so hidden in cockpit view)
    wf_parts = []
    wf_corners = [c_bl, c_br, c_tr, c_tl]
    for i in range(4):
        wf_parts.append(cylinder_between(f"WindFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4], 0.014, exterior, mats["airframe"], vertices=10))
    for side in (-1, 1):
        sill = fore_ring[0] if side > 0 else fore_ring[-1]
        sill_fwd = (side * 0.348, 0.645, 0.485)
        foot = c_br if side > 0 else c_bl
        shoulder = c_tr if side > 0 else c_tl
        wf_parts.append(cylinder_between(f"WindQuarterFoot_{side:+.0f}", foot, sill_fwd, 0.014, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterSill_{side:+.0f}", sill_fwd, sill, 0.015, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterPost_{side:+.0f}", sill, shoulder, 0.013, exterior, mats["airframe"], vertices=10))
        rear_sill = _section(rear_y)[0 if side > 0 else -1]
        wf_parts.append(loft(
            f"WindCowlSkirt_{side:+.0f}",
            [
                [(0.0, 0.645, 0.640), foot, sill_fwd],
                [(0.0, 0.692, 0.630), (foot[0] * 0.96, 0.692, 0.575), (sill_fwd[0] * 0.98, 0.692, 0.432)],
            ],
            exterior, mats["airframe"], cap_start=True, cap_end=True,
        ))
        wf_parts.append(cylinder_between(f"WindSillSkirt_{side:+.0f}", (side * 0.352, 0.645, 0.436), (sill[0], sill[1], 0.438), 0.014, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"HoodSillSkirt_{side:+.0f}", (sill[0], sill[1], 0.438), (rear_sill[0], rear_sill[1], 0.455), 0.016, exterior, mats["airframe"], vertices=10))
    # Rear fixed deck behind Erla hood (Y in [-0.675, -0.590]) closing flush onto FuselageRear spine (0.854 m)
    rear_ring = _section(rear_y)
    wf_parts.append(clean_tube("CanopyRearArch", rear_ring, 0.014, exterior, mats["airframe"], resolution=1))
    rear_deck_end = [(x * 0.96, -0.675, min(z, 0.854)) for x, _, z in rear_ring]
    deck_loft = loft("CanopyRearDeck", [rear_ring, rear_deck_end], exterior, mats["airframe"], cap_start=True, cap_end=True, split_angle_deg=36.0)
    wf_parts.append(deck_loft)

    wind_frame_mesh = join_meshes("WindscreenFrame", wf_parts, exterior)
    repivot_and_parent(wind_frame_mesh, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Hinged Erla-Haube Canopy Hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`)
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

    # Armored glass headrest ("Galland-Panzer") inside hood
    galland_corners = [(-0.125, -0.486, 0.637), (0.125, -0.486, 0.637), (0.098, -0.523, 0.817), (-0.098, -0.523, 0.817)]
    galland_pane = mesh_object("ArmourHeadGlass", galland_corners, [(0, 1, 2, 3)], exterior, mats["glass"], smooth=False)
    hood_glass_joined = join_meshes("CanopyHoodGlass", [hood_glass, galland_pane], exterior)
    repivot_and_parent(hood_glass_joined, hood_hinge_pt, canopy_hood)

    # Erla hood framing: straight front bow, rear bow, sill rails, starboard hinge bearings, Galland-Panzer carrier + armour head-plate
    hf_parts = []
    hf_parts.append(clean_tube("ErlaForeBow", _section(fore_y), 0.014, exterior, mats["airframe"], resolution=1))
    hf_parts.append(clean_tube("ErlaRearBow", _section(rear_y), 0.011, exterior, mats["airframe"], resolution=1))
    for side in (-1.0, 1.0):
        idx = 0 if side > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"ErlaSill_{side:+.0f}", pts, 0.014, exterior, mats["airframe"], resolution=1))
    for hy in (-0.43, -0.17, 0.095):
        hx, _, hz = _section(hy)[0]
        hf_parts.append(cylinder_between(f"HoodHinge_{hy:+.2f}", (hx + 0.006, hy - 0.025, hz), (hx + 0.006, hy + 0.025, hz), 0.012, exterior, mats["airframe"], vertices=10))
    for i in range(4):
        hf_parts.append(cylinder_between(f"GallandFrame_{i}", galland_corners[i], galland_corners[(i + 1) % 4], 0.013, exterior, mats["airframe"], vertices=10))
    hf_parts.append(box("HeadArmourPlate", (0.0, -0.515, 0.51), (0.34, 0.025, 0.26), exterior, mats["airframe"], rotation=(math.radians(10.0), 0.0, 0.0)))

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

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`) with aft-raked leather boot & trailing fork
    build_bf109_fixed_tail_gear(TAIL_WHEEL_POS, TAIL_WHEEL_RADIUS, mats, exterior, tyre_half_width=TAIL_WHEEL_HALF_WIDTH)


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

        skin_attr = copy.data.attributes.get("skin_tag")
        poly_tags = [skin_attr.data[i].value for i in range(len(copy.data.polygons))] if skin_attr else None

        bm = bmesh.new()
        bm.from_mesh(copy.data)
        bm.faces.ensure_lookup_table()
        kept_tags = []
        drop = []
        for idx_f, f in enumerate(bm.faces):
            if f.material_index not in airframe_slots:
                drop.append(f)
            elif poly_tags is not None:
                kept_tags.append(poly_tags[idx_f])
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
        elif name.startswith(("GearDoor", "GearAssembly", "GearStowed")):
            base_tag = 6
        elif name == "Fin":
            base_tag = 7
        elif name.startswith("Tailplane"):
            base_tag = 8
        else:
            base_tag = 1

        col_attr = copy.data.color_attributes.new(name="part_tag", type="FLOAT_COLOR", domain="CORNER")
        mw = copy.matrix_world
        for idx_p, poly in enumerate(copy.data.polygons):
            if poly_tags is not None and idx_p < len(kept_tags):
                t = kept_tags[idx_p]
            else:
                ctr = mw @ poly.center
                t = base_tag
                if name == "ExteriorStatic":
                    if ctr.y > 3.015:
                        t = 3
                    elif ctr.y < -3.50:
                        t = 7 if (abs(ctr.x) < 0.14 and ctr.z > 0.42) else 8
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

    # --- Fuselage (clip coarse FBX dorsal fin, seal tail recess, strip internal firewall, slice cleanly) ---
    fuse_raw = build_mesh_obj("FuselageRaw", fuselage_isl["verts"], fuselage_isl["faces"], exterior, mats["airframe"], split_angle_deg=42.0)
    fuse_intact, bvh_fuse_uncarved = prepare_bf109_fuselage(
        fuse_raw, mats, exterior, carve_k4_tail_bay=False, strip_donor_tub=False, strip_inner_firewall=True,
    )
    fuse_front, fuse_center, fuse_rear = slice_fuselage(fuse_intact, FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y, exterior, mats["airframe"])
    for f_part in (fuse_front, fuse_center, fuse_rear):
        stamp_skin_tag(f_part, 0)

    # --- Wing + Heal FBX Underside Indent + Uncarved BVH + Recessed RLM 02 Wheel Wells + Radbeulen ---
    wing_obj = build_mesh_obj("Wing", wing_isl["verts"], wing_isl["faces"], exterior, mats["airframe"], split_angle_deg=36.0)
    stamp_skin_tag(wing_obj, 1)
    heal_fbx_wing_underside(wing_obj)
    bvh_wing_uncarved = make_bvh([wing_obj])
    well_hw_parts, bulge_af_parts = carve_and_build_wheel_wells(wing_obj, mats, exterior)
    for bo in bulge_af_parts:
        stamp_skin_tag(bo, 1)

    # --- Flaps & Ailerons (exact straight-hinge rebuild + sealed wing coves matching F-2!) ---
    ailerons.sort(key=lambda d: d["ctr"].x)
    flaps.sort(key=lambda d: d["ctr"].x)
    wing_env = build_mesh_obj("WingEnvTmp", wing_isl["verts"], wing_isl["faces"], exterior, mats["airframe"], split_angle_deg=180.0)
    cove_af_parts: list[bpy.types.Object] = []
    kin_report: dict[str, dict] = {}
    for idx, sfx, side in ((0, "L", -1.0), (1, "R", 1.0)):
        env_ail = build_mesh_obj(f"EnvAilTmp_{sfx}", ailerons[idx]["verts"], ailerons[idx]["faces"], exterior, mats["airframe"], split_angle_deg=180.0)
        xs_a = [abs(v.x) for v in ailerons[idx]["verts"]]
        x_root, x_tip = min(xs_a), max(xs_a)
        s0, s1 = x_root + 0.04 * (x_tip - x_root), x_root + 0.96 * (x_tip - x_root)
        le0, le1 = section_leading_edges([env_ail], [side * s0, side * s1])
        slope = (le1 - le0) / (s1 - s0)
        res_a = rebuild_trailing_surface(
            f"Aileron{sfx}", side, x_root, x_tip,
            le0 + slope * (x_root - s0), le0 + slope * (x_tip - s0),
            [wing_obj], [wing_env, env_ail], exterior, mats["airframe"],
            cove_name=f"WingCoveAil{sfx}", gap=0.008, end_gap=0.008,
            n_span=16, n_chord=9, envelope_min_nz=0.25,
        )
        stamp_skin_tag(res_a.obj, 5)
        stamp_skin_tag(res_a.cove, 1)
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
        fs0, fs1 = fx_root + 0.04 * (fx_tip - fx_root), fx_root + 0.96 * (fx_tip - fx_root)
        fle0, fle1 = section_leading_edges([env_flp], [side * fs0, side * fs1])
        fslope = (fle1 - fle0) / (fs1 - fs0)
        res_f = rebuild_trailing_surface(
            f"Flap{sfx}", side, fx_root, fx_tip,
            fle0 + fslope * (fx_root - fs0), fle0 + fslope * (fx_tip - fs0),
            [wing_obj], [wing_env, env_flp], exterior, mats["airframe"],
            cove_name=f"WingCoveFlap{sfx}", gap=0.008, end_gap=0.008,
            n_span=14, n_chord=8, envelope_min_nz=0.25,
        )
        stamp_skin_tag(res_f.obj, 5)
        stamp_skin_tag(res_f.cove, 1)
        cove_af_parts.append(res_f.cove)
        kin_report[f"Flap{sfx}"] = {
            "godot_axis": godot_axis(res_f.axis),
            "pivot_blender": [round(v, 4) for v in res_f.pivot],
            "pivot_godot": [round(res_f.pivot.x, 4), round(res_f.pivot.z, 4), round(-res_f.pivot.y, 4)],
        }
        bpy.data.objects.remove(env_flp, do_unlink=True)
    bpy.data.objects.remove(wing_env, do_unlink=True)

    # --- Continuous NACA 0010 Tail Surfaces (Fin + Rudder + Cantilevered Tailplane + ElevatorL/R) ---
    fin_obj, tp_objs, _, _, fin_crest_pt, kin_tail = build_bf109_tail("g6", mats, exterior)
    kin_report.update(kin_tail)

    # --- G-6 MG 131 Beulen + Blast Troughs + Gun Barrels ---
    beulen_af, guns_hw = build_g6_beulen_and_guns(fuse_front, mats, exterior)
    for b_obj in beulen_af:
        stamp_skin_tag(b_obj, 0)

    # --- DB 605A Port Supercharger Intake Scoop ---
    scoop_af: list[bpy.types.Object] = []
    scoop_hw: list[bpy.types.Object] = []
    if port_scoop_isl is not None:
        # Enlarge slightly outward/vertical for deeper G-6 DB 605A intake elbow
        sc_verts = [
            Vector((v.x - 0.032 * max(0.0, (-0.34 - v.x) / 0.22), v.y, v.z + (v.z - 0.14) * 0.14))
            for v in port_scoop_isl["verts"]
        ]
        sc_obj = build_mesh_obj("SuperchargerIntake", sc_verts, port_scoop_isl["faces"], exterior, mats["airframe"], split_angle_deg=42.0)
        stamp_skin_tag(sc_obj, 0)
        scoop_af.append(sc_obj)
        scoop_hw.append(cylinder("SuperchargerThroat", (-0.49, 2.34, 0.145), 0.088, 0.05, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=18))
        scoop_hw.append(box("SuperchargerVane", (-0.49, 2.36, 0.145), (0.012, 0.06, 0.16), exterior, mats["dark"]))

    # --- Asymmetric Lower-Cowl Oil Cooler Bath ---
    oil_af: list[bpy.types.Object] = []
    oil_hw: list[bpy.types.Object] = []
    if oil_cooler_isl is not None:
        oc_obj = build_mesh_obj("OilCooler", oil_cooler_isl["verts"], oil_cooler_isl["faces"], exterior, mats["airframe"], split_angle_deg=40.0)
        stamp_skin_tag(oc_obj, 0)
        oil_af.append(oc_obj)
        oil_hw.append(box("OilCoolerCore", (0.0, 2.25, -0.42), (0.27, 0.04, 0.12), exterior, mats["exhaust_bore"]))
        oc_flap = box("OilCoolerExitFlap", (0.0, 1.54, -0.45), (0.24, 0.16, 0.016), exterior, mats["airframe"], rotation=(math.radians(-14.0), 0.0, 0.0))
        stamp_skin_tag(oc_flap, 0)
        oil_af.append(oc_flap)

    # --- Clean Flush Dihedral-Following Underwing Coolant Radiator Ducts + RadiatorFlapL/R ---
    rad_af, rad_hw, _, kin_rad = build_bf109_radiators(bvh_wing_uncarved, mats, exterior)
    kin_report.update(kin_rad)
    print("[bf109-g6] calibrated hinges:", kin_report)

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
    stamp_skin_tag(spinner_obj, 3)

    # --- Exterior Static & Hardware Joins ---
    static_airframe = [wing_obj, spinner_obj, fin_obj] + cove_af_parts + tp_objs + bulge_af_parts + beulen_af + scoop_af + oil_af + rad_af
    join_meshes("ExteriorStatic", static_airframe, exterior)

    # Fine exterior details (slats, pitot L-mast, dorsal antenna mast + anchored fin stub + wire, nav lights)
    extra_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh([bpy.data.objects["ExteriorStatic"]])
    for side, sfx in ((-1.0, "L"), (1.0, "R")):
        slat_pts = []
        for k in range(7):
            px = side * (1.85 + k * 0.46)
            hit, _, _, _ = bvh_w.ray_cast(Vector((px, 2.5, 0.10)), Vector((0.0, -1.0, -0.10)), 2.5)
            if hit is not None:
                slat_pts.append((px, hit.y + 0.008, hit.z + 0.004))
        if len(slat_pts) >= 2:
            extra_hw.append(clean_tube(f"SlatSeam_{sfx}", slat_pts, 0.007, exterior, mats["dark"], resolution=1))

    # Port outer-wing L-shaped Pitot mast
    extra_hw.append(cylinder_between("PitotMast", (-3.85, 1.24, 0.04), (-3.85, 1.28, -0.04), 0.009, exterior, mats["metal_strut"], vertices=8))
    extra_hw.append(cylinder_between("PitotTube", (-3.85, 1.25, -0.04), (-3.85, 1.62, -0.04), 0.008, exterior, mats["chrome"], vertices=8))

    # Dorsal antenna mast behind Erla hood (base seated cleanly on dorsal spine at Y=-0.72, Z=0.845,
    # never poking into the rear cockpit fairing!) + wire anchored strictly into real Fin crest
    fin_stub_base = fin_crest_pt + Vector((0.0, -0.015, -0.030))
    fin_stub_tip = fin_crest_pt + Vector((0.0, -0.045, +0.055))
    extra_hw.append(cylinder_between("AntennaMast", (0.0, -0.72, 0.845), (0.0, -0.77, 1.32), 0.013, exterior, mats["dark"], vertices=10))
    extra_hw.append(cylinder_between("FinMastStub", fin_stub_base, fin_stub_tip, 0.010, exterior, mats["dark"], vertices=8))
    extra_hw.append(cylinder_between("AerialWire", (0.0, -0.77, 1.32), fin_stub_tip, 0.003, exterior, mats["dark"], vertices=6))

    # Wingtip navigation lenses
    extra_hw.append(cylinder("NavLightL", (-4.91, 0.72, 0.21), 0.022, 0.036, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (4.91, 0.72, 0.21), 0.022, 0.036, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    join_meshes("ExteriorHardware", well_hw_parts + guns_hw + scoop_hw + oil_hw + rad_hw + ex_hw + spinner_hw + extra_hw, exterior)

    # --- Erla-Haube Split Canopy (`Canopy` + `CanopyHood`) + Exterior Cockpit Tub (`CanopyFrameLegacy`) ---
    build_erla_canopy(fuse_front, mats, exterior)
    build_exterior_cockpit_legacy(mats, exterior)

    # --- Articulated Landing Gear + Stowed Gear (`GearStowedL/R` nestled in open circular bays!) ---
    build_landing_gear(main_wheels, tail_wheel_tyre, tail_wheel_hub, mats, exterior)
    build_bf109_stowed_gear("g6", bvh_wing_uncarved, bvh_fuse_uncarved, mats, exterior)

    # --- Fallback Cockpit + DamageSmokeAnchor ---
    build_fallback_cockpit(cockpit, mats)
    empty("DamageSmokeAnchor", (0.0, 2.00, 0.06), exterior)

    # 3. Shared 4K UV atlas for all airframe-painted meshes + standard UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K PBR maps
    ao_path = os.path.join(texture_dir, "bf109_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/agy-bf109/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        import shutil
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))

        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                os.path.join(os.path.dirname(__file__), "build_bf109_skin.py"),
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
    scene["display_name"] = "Messerschmitt Bf 109 G-6"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Bf 109 G-6 (II./JG 3 Yellow 7 W.Nr. 412358, Erla-Haube, MG 131 Beulen, CC BY 4.0 GRIP420 base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = os.path.join(source_dir, f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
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
