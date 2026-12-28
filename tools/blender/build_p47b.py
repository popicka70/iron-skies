"""Build the photoreal Republic P-47B Thunderbolt (razorback) exterior from the CC BY 4.0 manilov.ap base mesh.

Reproducible pipeline (3D-model driven — zero third-party textures shipped):
  1. Imports the CC BY 4.0 Republic P-47B base mesh by `manilov.ap`
     (`art/reference-models/p47b-manilov/source/p47.glb`, Sketchfab
     `30002b04d490465b90c7ecbfe01e0f52`), immediately strips ALL 37 third-party
     materials, 21 embedded JPEGs, and the `Group01` Poser pilot placeholder, and
     aligns from `P47.WRL.cleaner.materialmerger.gles` into the Iron Skies Blender
     frame (+Y nose, +X starboard, +Z up, origin at physical CoG):
       - Wingspan = 12.420 m (40 ft 9 in)
       - Length   = 10.670 m (35 ft 0 in — authentic P-47B 8-in shorter nose than C/D)
       - Thrust line Z = 0.000 m, Propeller hub Y = +3.040 m, Hub tip Y = +3.313 m
       - Propeller diameter = 3.710 m (4-blade Curtiss Electric C542S)
       - Main gear ground contacts: Blender (±2.350, +0.640, -2.022), R = 0.425 m
       - Tail gear ground contact:  Blender ( 0.000, -5.619, -0.761), R = 0.172 m
       - 8x .50 M2 wing gun muzzles at exact `Tube05`/`Tube07` blast-tube tips
       - Hero cockpit eye datum: Blender (0.000, -1.020, +1.015)
  2. Preserves authentic P-47B razorback geometry: high razorback turtledeck spine,
     horse-collar cowling with chin oil-cooler/intercooler vanes, exposed 18-cylinder
     Pratt & Whitney R-2800-21 radial engine, elliptical wings with carved Interior
     Green wheel wells (ribs, retract jacks, brass hydraulic lines), metal-covered
     early P-47B elevators and horn-balanced rudder (no dorsal fin fillet), 8x .50 M2
     staggered wing gun blast tubes (no underwing bomb pylons on early P-47B), tall
     dorsal radio mast + wire, port wing L-pitot, articulated main/tail undercarriage,
     and framed birdcage razorback canopy + rear quarter glazing.
  3. Slices `FuselageFront` / `FuselageCenter` / `FuselageRear` with `DATA_TRANSFER`
     boundary normals around the razorback cockpit opening and builds a watertight
     symmetric `Canopy` shell aligned to `p47b_cockpit.glb`, placing all exterior-only
     birdcage framing, exterior cockpit tub, N-3B gunsight, armour bulkhead, and
     seated early-1943 USAAF pilot under `CanopyFrameLegacy`.
  4. Packs all `airframe` surfaces into a single 4K UV atlas, bakes 2K Cycles AO
     and 4K world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`), and synthesizes
     100% original 4K PBR maps (`p47b_paint_albedo.png`, `p47b_camo_normal.png`,
     `p47b_camo_orm.png`, `p47b_camo_ao.png`) via `build_p47b_skin.py`
     (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p47b.py

Fast geometry-only test (skips 4K texture bakes):
    AIRCRAFT_FAST=1 flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_p47b.py

Outputs:
    game/assets/aircraft/p47b/model/p47b_lod0.glb
    art/aircraft/p47b/p47b.blend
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
    uv_unwrap_all,
)
from skin_closure import close_skin  # noqa: E402
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
from hinged_surface import chord_fraction_hinge, rebuild_trailing_surface  # noqa: E402

# ---------------------------------------------------------------------------
# Authoritative P-47B dimensions & frame constants (locked with p47b-fdm-code)
# ---------------------------------------------------------------------------

ID = "p47b"
SPAN = 12.420
LENGTH = 10.670

# Exact alignment from W2IS-aligned p47.glb into Iron Skies Blender frame:
#   Raw W2IS span = 12.40492 m -> 12.420 m
#   Raw W2IS trimmed length (hub tip +3.530 to rudder TE -7.34544 = 10.87544 m) -> 10.670 m
SCALE_X = SPAN / 12.40492
SCALE_Y = LENGTH / 10.87544
SCALE_Z = 1.000
SHIFT_Y = -0.150
SHIFT_Z = -2.025

SPINNER_TIP_Y = 3.313
PROP_Y = 3.040
THRUST_Z = 0.000
PROP_RADIUS = 1.855  # 3.710 m Curtiss Electric C542S 4-blade propeller

# Fuselage slice planes cleanly enclosing the open cockpit bay (`FuselageCenter`) while
# keeping the entire forward cowling & outer nose shoulders beside the windscreen
# (`y >= -0.645`, windscreen main bow) on `FuselageFront` so hero cockpit view sees
# unbroken nose cowling right down to the windscreen sills (no floating cut rim!).
FUSELAGE_CUT_FRONT_Y = -0.645
FUSELAGE_CUT_REAR_Y = -2.180

# Exact landing gear contacts matching aircraft.json (Z_bot = -2.022 main, -0.761 tail)
MAIN_WHEEL_POS = (2.350, 0.640, -1.597)  # R = 0.425 m -> bottom Z = -2.0220 m
MAIN_WHEEL_RADIUS = 0.425
MAIN_WHEEL_WIDTH = 0.285
TAIL_WHEEL_POS = (0.000, -5.619, -0.589)  # R = 0.172 m -> bottom Z = -0.7610 m
TAIL_WHEEL_RADIUS = 0.172
TAIL_WHEEL_WIDTH = 0.115

# Hero razorback cockpit pilot eye datum (Blender frame)
PILOT_EYE_BLENDER = (0.000, -1.020, 1.015)

# Exact 8x .50 M2 Browning wing gun muzzle coordinates (starboard; port is -X)
GUN_MUZZLES_STBD = (
    (2.7369, 1.2318, -0.2777),
    (2.9106, 1.1043, -0.2609),
    (3.0571, 0.9669, -0.2470),
    (3.2030, 0.8002, -0.2304),
)

# P-47B razorback canopy outer profile derived directly from manilov.ap `Line_J_J02-FACES.003`
# (y_blender, half_width, sill_z, crown_z) — smooth symmetric envelope for both exterior & hero cockpit
CANOPY_STATIONS = [
    (-2.005, 0.368, 0.722, 1.108),  # rear quarter glazing aft edge meeting turtledeck spine
    (-1.860, 0.373, 0.726, 1.128),  # rear quarter glazing mid
    (-1.680, 0.378, 0.730, 1.150),  # rear quarter glazing fwd
    (-1.465, 0.382, 0.734, 1.168),  # hinged birdcage rear bow
    (-1.260, 0.386, 0.737, 1.179),  # birdcage aft-mid bay
    (-1.050, 0.388, 0.739, 1.184),  # birdcage mid bow (above pilot eye)
    (-0.850, 0.389, 0.741, 1.186),  # birdcage fwd-mid bay
    (-0.645, 0.384, 0.743, 1.185),  # windscreen main bow arch
    (-0.520, 0.340, 0.768, 1.148),  # windscreen upper slope
    (-0.390, 0.278, 0.798, 1.090),  # windscreen mid slope
    (-0.270, 0.195, 0.824, 0.992),  # windscreen lower slope
    (-0.180, 0.112, 0.842, 0.905),  # windscreen foot flare
    (-0.146, 0.055, 0.848, 0.865),  # windscreen nose tip
]


def _interp_canopy(y: float) -> tuple[float, float, float]:
    """Return (half_width, sill_z, crown_z) along the P-47B razorback canopy."""
    if y <= CANOPY_STATIONS[0][0]:
        return CANOPY_STATIONS[0][1], CANOPY_STATIONS[0][2], CANOPY_STATIONS[0][3]
    if y >= CANOPY_STATIONS[-1][0]:
        return CANOPY_STATIONS[-1][1], CANOPY_STATIONS[-1][2], CANOPY_STATIONS[-1][3]
    for (y0, w0, s0, t0), (y1, w1, s1, t1) in zip(CANOPY_STATIONS, CANOPY_STATIONS[1:]):
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, y1 - y0)
            return w0 + (w1 - w0) * u, s0 + (s1 - s0) * u, t0 + (t1 - t0) * u
    return CANOPY_STATIONS[-1][1], CANOPY_STATIONS[-1][2], CANOPY_STATIONS[-1][3]


def canopy_ring(y: float, count: int = 49, inflate: float = 0.0) -> list[tuple[float, float, float]]:
    """Superelliptic P-47B razorback canopy cross-section (starboard to port, high rounded crown)."""
    w, sill_z, top_z = _interp_canopy(y)
    w = w + inflate
    top_z = top_z + inflate
    # Classic Republic razorback has slightly flatter sides and crisp domed roof (exp ~ 2.35)
    exp = 2.35 if y <= -0.645 else 2.15
    power = 2.0 / exp
    ring = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        c, s = math.cos(theta), math.sin(theta)
        x = w * math.copysign(abs(c) ** power, c)
        z = sill_z + (top_z - sill_z) * (abs(s) ** power)
        ring.append((x, y, z))
    return ring


# ---------------------------------------------------------------------------
# GLB Mesh Extractor (reads manilov.ap p47.glb, strips all materials & pilot)
# ---------------------------------------------------------------------------


def extract_manilov_meshes(glb_path: Path) -> dict[str, dict]:
    """Import p47.glb, extract aligned raw (verts, faces) per mesh object, and drop all textures."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(glb_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Failed to import {glb_path}: {res}")

    gles = bpy.data.objects.get("P47.WRL.cleaner.materialmerger.gles")
    if gles is None:
        raise RuntimeError("Missing P47.WRL.cleaner.materialmerger.gles in p47.glb")
    w2is = Matrix.Rotation(math.pi, 4, "Z") @ gles.matrix_world.inverted()

    # Collect Group01 (Poser pilot placeholder) descendants to strip cleanly
    strip_objs: set[bpy.types.Object] = set()
    g01 = bpy.data.objects.get("Group01")
    if g01 is not None:
        strip_objs.add(g01)
        strip_objs.update(g01.children_recursive)

    def to_p47b(v_world: Vector) -> Vector:
        p = w2is @ v_world
        return Vector((p.x * SCALE_X, p.y * SCALE_Y + SHIFT_Y, p.z * SCALE_Z + SHIFT_Z))

    # Also tag Group58 (R-2800 engine) and Group86 (propeller) ancestry for clean selection
    g58_set: set[bpy.types.Object] = set()
    g58 = bpy.data.objects.get("Group58")
    if g58 is not None:
        g58_set.update(g58.children_recursive)

    extracted: dict[str, dict] = {}
    engine_meshes: list[dict] = []

    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj in strip_objs:
            continue
        mw = obj.matrix_world
        verts = [to_p47b(mw @ v.co) for v in obj.data.vertices]
        faces = [tuple(p.vertices) for p in obj.data.polygons if len(p.vertices) >= 3]
        if not verts or not faces:
            continue
        entry = {"name": obj.name, "verts": verts, "faces": faces}
        if obj in g58_set:
            engine_meshes.append(entry)
        else:
            extracted[obj.name] = entry

    extracted["__R2800_ENGINE__"] = {"parts": engine_meshes}
    return extracted


# ---------------------------------------------------------------------------
# Mesh / hierarchy helpers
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


def clean_tube(
    name: str,
    points,
    radius: float,
    collection: bpy.types.Collection,
    mat,
    resolution: int = 1,
) -> bpy.types.Object:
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
        tris.extend(
            (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
            for t in obj.data.loop_triangles
        )
    return BVHTree.FromPolygons(verts, tris, all_triangles=True)


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.60, z_hi_fb: float = -0.20) -> tuple[float, float]:
    h_lo, _, _, _ = bvh.ray_cast(Vector((x, y, -2.0)), Vector((0.0, 0.0, 1.0)), 4.0)
    h_hi, _, _, _ = bvh.ray_cast(Vector((x, y, 2.0)), Vector((0.0, 0.0, -1.0)), 4.0)
    return (h_lo.z if h_lo is not None else z_lo_fb, h_hi.z if h_hi is not None else z_hi_fb)


def build_mesh_obj(
    name: str,
    verts: list[Vector] | list[tuple[float, float, float]],
    faces: list[tuple[int, ...]],
    collection: bpy.types.Collection,
    mat: bpy.types.Material,
    pivot: Vector | None = None,
    subsurf_levels: int = 0,
    crease_angle_deg: float = 36.0,
    decimate_ratio: float | None = None,
    split_angle_deg: float = 38.0,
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
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0004)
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
    if pivot is not None:
        obj.location = pivot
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


def fit_leading_edge_pivot(obj: bpy.types.Object) -> Vector:
    verts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    xs = sorted(v.x for v in verts)
    x_mid = 0.5 * (xs[0] + xs[-1])
    # Sample leading edge at mid-span band to stay strictly on the straight hinge axis
    mid_band = [v for v in verts if abs(v.x - x_mid) < max(0.18, 0.15 * (xs[-1] - xs[0]))]
    if not mid_band:
        mid_band = verts
    y_le = max(v.y for v in mid_band)
    nose = [v for v in mid_band if v.y >= y_le - 0.08]
    z_mid = sum(v.z for v in nose) / max(1, len(nose))
    return Vector((x_mid, y_le - 0.025, z_mid))


# ---------------------------------------------------------------------------
# Original Iron Skies Materials (Protected ADR-0015 — zero third-party textures)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "p47b_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "p47b_camo_normal.png")
    orm_path = os.path.join(texture_dir, "p47b_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.22, 0.21, 0.13, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.62, 0.04, 1.0]),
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
        "engine_grey": material("engine_grey", (0.21, 0.23, 0.25), roughness=0.44, metallic=0.62),
        "engine_iron": material("engine_iron", (0.045, 0.047, 0.050), roughness=0.58, metallic=0.72),
        "hot_steel": material("hot_steel", (0.115, 0.078, 0.066), roughness=0.46, metallic=0.82),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.052, 0.055, 0.060), roughness=0.35, metallic=0.84),
        "prop_blade": material("prop_blade", (0.020, 0.022, 0.022), roughness=0.36, metallic=0.14),
        "yellow_tip": material("yellow_tip", (0.78, 0.60, 0.12), roughness=0.42, metallic=0.04),
        "metal_strut": material("metal_strut", (0.28, 0.30, 0.31), roughness=0.38, metallic=0.72),
        "metal_hub": material("metal_hub", (0.36, 0.38, 0.40), roughness=0.32, metallic=0.82),
        "chrome": material("chrome", (0.78, 0.80, 0.82), roughness=0.12, metallic=0.96),
        "tyre": material("tyre", (0.028, 0.027, 0.027), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.105, 0.140, 0.062), roughness=0.66, metallic=0.14, double_sided=True),
        "wheel_well_rib": material("wheel_well_rib", (0.145, 0.185, 0.085), roughness=0.56, metallic=0.28, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80),
        "dark": material("dark", (0.028, 0.030, 0.032), roughness=0.68, metallic=0.20),
        "frame_od": material("frame_od", (0.088, 0.082, 0.036), roughness=0.62, metallic=0.06),
        "glass": material("glass", (0.48, 0.60, 0.62), roughness=0.05, metallic=0.06, alpha=0.15, double_sided=True),
        "armour_glass": material("armour_glass", (0.14, 0.34, 0.24), roughness=0.06, metallic=0.04, alpha=0.28, double_sided=True),
        "port_lens": material("port_lens", (0.45, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.30, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.042, 0.064, 0.038), roughness=0.74, metallic=0.08),
        "cockpit_dark": material("cockpit_dark", (0.018, 0.019, 0.018), roughness=0.78, metallic=0.08),
        "leather": material("leather", (0.068, 0.030, 0.016), roughness=0.64, metallic=0.02),
        "harness": material("harness", (0.24, 0.21, 0.12), roughness=0.90, metallic=0.0),
        "pilot_jacket": material("pilot_jacket", (0.072, 0.034, 0.018), roughness=0.62, metallic=0.02),
        "pilot_mae_west": material("pilot_mae_west", (0.64, 0.48, 0.10), roughness=0.74, metallic=0.0),
        "pilot_skin": material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0),
        "gauge_face": material("gauge_face", (0.32, 0.32, 0.30), roughness=0.55, metallic=0.05),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) with Razorback Spine
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    """Refine manilov.ap's P-47B razorback fuselage, open cockpit neatly, subdivide, and slice."""
    fuse_src = extracted["Line_J_J02-FACES.001"]
    raw_obj = build_mesh_obj(
        "FuselageRaw", fuse_src["verts"], fuse_src["faces"],
        exterior, mats["airframe"], subsurf_levels=0, split_angle_deg=180.0,
    )

    # Remove manilov.ap's thin birdcage canopy frame bars inside the canopy dome
    # (y in [-1.98, -0.15], z > sill + 0.015) so the cockpit opening stays cleanly
    # outside the windscreen & canopy sills while keeping the solid razorback spine aft of -1.98!
    bm = bmesh.new()
    bm.from_mesh(raw_obj.data)
    bm.faces.ensure_lookup_table()
    drop_canopy_bars = []
    for f in bm.faces:
        c = f.calc_center_median()
        if -1.96 <= c.y <= -0.145:
            w_can, sill_z, _ = _interp_canopy(c.y)
            if c.z > sill_z + 0.015 and abs(c.x) < w_can + 0.045:
                drop_canopy_bars.append(f)
    if drop_canopy_bars:
        bmesh.ops.delete(bm, geom=drop_canopy_bars, context="FACES")

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    crease_layer = bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        mid = 0.5 * (e.verts[0].co + e.verts[1].co)
        # Keep sharp creases along the horse-collar cowling lip, cockpit sill, and tail cone
        if (
            not e.is_manifold
            or e.calc_face_angle(0.0) > math.radians(36.0)
            or mid.y > 2.60
            or mid.y < -5.80
        ):
            e[crease_layer] = 0.92
    bm.to_mesh(raw_obj.data)
    bm.free()
    raw_obj.data.update()

    # Smooth Catmull-Clark Subsurf (level 1) with decimation to keep crisp ~7k-tri fuselage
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
    dec.ratio = 0.50
    dec.use_collapse_triangulate = False
    bpy.ops.object.modifier_apply(modifier=dec.name)

    # Close cockpit sill lip + front nose deck bridge + rear razorback arch bridge so the
    # hull + Canopy envelope is 100% watertight from every exterior viewpoint (0 light leaks!)
    bvh_fus = make_bvh([raw_obj])
    skirt_parts = []
    for side in (-1.0, 1.0):
        pts_in = []
        pts_out = []
        for k in range(25):
            yk = -2.010 + (-0.140 - (-2.010)) * k / 24.0
            wk, sk, _ = _interp_canopy(yk)
            hit, _, _, _ = bvh_fus.ray_cast(Vector((side * (wk + 0.08), yk, sk + 0.15)), Vector((-side * 0.5, 0.0, -0.866)).normalized(), 0.45)
            if hit is not None and hit.z > 0.45:
                xo, zo = hit.x, hit.z
            else:
                xo, zo = side * (wk + 0.04), sk - 0.015
            # Keep sill skirt tucked cleanly below the windscreen sill rail & glare shield
            # while overlapping slightly past `Canopy` sill for a 100% watertight exterior hull.
            in_off = 0.016 if yk < -0.640 else 0.010
            z_off = 0.008 if yk < -0.640 else 0.012
            pts_in.append((side * max(0.02, wk - in_off), yk, sk - z_off))
            pts_out.append((xo + side * 0.008, yk, min(zo, sk - z_off)))
        sv = pts_in + pts_out
        nk = len(pts_in)
        sf = []
        for k in range(nk - 1):
            q = (k, k + 1, nk + k + 1, nk + k)
            sf.append(q if side > 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    # Flush aft razorback arch bridge sealing y in [-2.06, -1.97] onto the solid turtledeck
    aft_bridge_rings = [
        canopy_ring(-2.055, count=25, inflate=0.004),
        canopy_ring(-2.005, count=25, inflate=0.003),
        canopy_ring(-1.970, count=25, inflate=0.000),
    ]
    skirt_parts.append(loft("RearRazorbackBridge", aft_bridge_rings, exterior, mats["airframe"], cap_start=True, cap_end=False, split_angle_deg=42.0))
    # Flush forward cowling deck lip sealing y in [-0.165, -0.110] ahead of windscreen foot
    fwd_bridge_rings = [
        canopy_ring(-0.165, count=17, inflate=0.000),
        [(x * 1.15, -0.110, min(z, 0.842)) for x, _, z in canopy_ring(-0.146, count=17, inflate=0.002)],
    ]
    skirt_parts.append(loft("FwdWindscreenBridge", fwd_bridge_rings, exterior, mats["airframe"], cap_start=False, cap_end=True, split_angle_deg=42.0))

    raw_obj = join_meshes("FuselageIntact", [raw_obj] + skirt_parts, exterior)
    bpy.ops.object.select_all(action="DESELECT")
    raw_obj.select_set(True)
    bpy.context.view_layer.objects.active = raw_obj
    es = raw_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(40.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    set_part_tag(raw_obj, 0)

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
    return f_front, f_center, f_rear


# ---------------------------------------------------------------------------
# Bisect helper for cleanly sliced flaps
# ---------------------------------------------------------------------------


def _bisect_split(
    source_obj: bpy.types.Object,
    plane_co: Vector,
    plane_no: Vector,
    x_min: float,
    x_max: float,
    name: str,
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """Slice trailing control surface out of source_obj along hinge plane and cap cuts."""
    surf_obj = source_obj.copy()
    surf_obj.data = source_obj.data.copy()
    surf_obj.name = name
    exterior.objects.link(surf_obj)

    for obj, keep_aft in ((source_obj, False), (surf_obj, True)):
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        res_h = bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=plane_co,
            plane_no=plane_no,
        )
        for x_bound in (x_min, x_max):
            bmesh.ops.bisect_plane(
                bm,
                geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
                plane_co=(x_bound, 0.0, 0.0),
                plane_no=(1.0, 0.0, 0.0),
            )
        bm.faces.ensure_lookup_table()
        drop = []
        for f in bm.faces:
            c = f.calc_center_median()
            in_band = x_min <= c.x <= x_max
            aft_of_hinge = (c - plane_co).dot(plane_no) < 0.0
            if keep_aft:
                if not (in_band and aft_of_hinge):
                    drop.append(f)
            else:
                if in_band and aft_of_hinge:
                    drop.append(f)
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")

        # Cap ONLY edges lying on the 3 cut planes (never bridge across the deleted trailing edge!)
        def _on_plane(v: bmesh.types.BMVert) -> bool:
            if abs((v.co - plane_co).dot(plane_no)) < 0.004:
                return True
            if abs(v.co.x - x_min) < 0.004 or abs(v.co.x - x_max) < 0.004:
                return True
            return False

        # Group boundary edges by which cut plane they lie on and cap each planar loop cleanly!
        planes = [
            (plane_co, plane_no),
            (Vector((x_min, 0.0, 0.0)), Vector((1.0, 0.0, 0.0))),
            (Vector((x_max, 0.0, 0.0)), Vector((1.0, 0.0, 0.0))),
        ]
        for p_co, p_no in planes:
            p_edges = [
                e for e in bm.edges
                if e.is_boundary
                and abs((e.verts[0].co - p_co).dot(p_no)) < 0.004
                and abs((e.verts[1].co - p_co).dot(p_no)) < 0.004
            ]
            if len(p_edges) >= 3:
                bmesh.ops.contextual_create(bm, geom=p_edges)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

    for poly in surf_obj.data.polygons:
        poly.use_smooth = True
    bpy.ops.object.select_all(action="DESELECT")
    surf_obj.select_set(True)
    bpy.context.view_layer.objects.active = surf_obj
    es = surf_obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    es.use_edge_angle = True
    es.split_angle = math.radians(34.0)
    bpy.ops.object.modifier_apply(modifier=es.name)
    return surf_obj


# ---------------------------------------------------------------------------
# Carved Interior Green Main Wheel Wells (ribs, retract jacks, brass lines)
# ---------------------------------------------------------------------------


def build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Detail the carved P-47B main wheel bays with Interior Green liners, ribs, jacks & brass lines."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # Wheel bay circular recess around |X|=1.26, Y=0.38, R=0.44 + leg trough to |X|=2.35
        cx, cy, rad = sign * 1.26, 0.36, 0.44
        zlo_c, zhi_c = _surface_z(bvh_w, cx, cy, -0.56, -0.22)
        bay_roof_z = min(zhi_c - 0.032, zlo_c + 0.16)

        n_seg = 24
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py, -0.56, -0.22)
            z_bot = zlo + 0.005
            z_top = min(zhi - 0.030, max(z_bot + 0.025, zlo + 0.15))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.22 and 0.22 < py_m < 0.58)
                or (sign < 0 and px_m < cx - 0.22 and 0.22 < py_m < 0.58)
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

        well_hw.append(mesh_object(f"WheelWellLiner_{sfx}", liner_verts, liner_faces, exterior, mats["wheel_well"], smooth=True))

        # Outboard leg trough liner connecting wheel bay to main strut hinge (|X|=1.58..2.32)
        tx0, tx1 = sign * 1.58, sign * 2.32
        ty0, ty1 = 0.24, 0.56
        corners = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _surface_z(bvh_w, px, py, -0.48, -0.20)
            tb_v.append((px, py, zlo + 0.006))
            tt_v.append((px, py, min(zhi - 0.030, max(zlo + 0.025, zlo + 0.14))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_hw.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Structural wing-spar ribs, hydraulic retract jack & brass hydraulic lines inside well
        for rx_off in (-0.18, 0.0, 0.18):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.07) ** 2 - rx_off * rx_off))
            _, zhi_r = _surface_z(bvh_w, rx, cy, -0.56, -0.22)
            well_hw.append(box(
                f"WellRib_{sfx}_{rx_off:+.2f}",
                (rx, cy, zhi_r - 0.062),
                (0.014, half_rib * 1.25, 0.024),
                exterior, mats["wheel_well_rib"],
            ))

        j_a = (sign * 2.24, 0.44, _surface_z(bvh_w, sign * 2.24, 0.44, -0.45, -0.18)[0] + 0.08)
        j_m = (sign * 1.88, 0.41, _surface_z(bvh_w, sign * 1.88, 0.41, -0.50, -0.20)[0] + 0.09)
        j_b = (sign * 1.54, 0.38, _surface_z(bvh_w, sign * 1.54, 0.38, -0.54, -0.22)[0] + 0.09)
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.020, exterior, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.011, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 2.20, 0.31, _surface_z(bvh_w, sign * 2.20, 0.31, -0.45, -0.18)[0] + 0.08),
            (sign * 1.75, 0.29, _surface_z(bvh_w, sign * 1.75, 0.29, -0.50, -0.20)[0] + 0.09),
            (sign * 1.26, 0.27, _surface_z(bvh_w, sign * 1.26, 0.27, -0.55, -0.22)[0] + 0.09),
        ]
        well_hw.append(clean_tube(f"WellHydLine_{sfx}", hyd_pts, 0.0055, exterior, mats["hydraulic_brass"], resolution=1))

    return well_hw


# ---------------------------------------------------------------------------
# Pratt & Whitney R-2800-21 Radial Engine, Horse-Collar Ducts & 4-Blade Prop
# ---------------------------------------------------------------------------


def build_engine_and_cowl_details(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], list[bpy.types.Object]]:
    af_parts: list[bpy.types.Object] = []
    hw_parts: list[bpy.types.Object] = []

    # 1. Chin oil-cooler/intercooler intake duct (`Circle01`), side intercooler gills (`Object15`/`Object24`),
    #    and ventral GE C-1 turbosupercharger shroud (`Cylinder02`) as airframe-skinned static parts
    for nm, tag in (
        ("Circle01-FACES.001", 0),
        ("Object15-FACES.001", 0),
        ("Object24-FACES.001", 0),
        ("Cylinder02-FACES.001", 0),
    ):
        if nm in extracted:
            sh = extracted[nm]
            obj = build_mesh_obj(
                f"CowlDetail_{nm.split('-')[0]}", sh["verts"], sh["faces"],
                exterior, mats["airframe"], subsurf_levels=0, split_angle_deg=42.0,
            )
            set_part_tag(obj, tag)
            af_parts.append(obj)

    # Side wastegate exhaust outlets (`Tube01`/`Tube06`) in hot_steel + dark exhaust bores
    for nm in ("Tube01-FACES.001", "Tube06-FACES.001"):
        if nm in extracted:
            sh = extracted[nm]
            hw_parts.append(build_mesh_obj(
                f"Wastegate_{nm.split('-')[0]}", sh["verts"], sh["faces"],
                exterior, mats["hot_steel"], split_angle_deg=44.0,
            ))

    # Dark engine baffle bulkhead behind rear R-2800 cylinder bank (prevents daylight through cowl)
    hw_parts.append(cylinder(
        "CowlEngineBaffle", (0.0, 2.02, -0.05), 0.56, 0.04,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=28,
    ))
    # Chin oil-cooler & intercooler splitter vanes inside horse-collar lower scoop (`Circle01`)
    hw_parts.append(box("ChinCoolerCore", (0.0, 2.38, -0.52), (0.64, 0.05, 0.36), exterior, mats["exhaust_bore"]))
    for zv in (-0.42, -0.52, -0.62):
        hw_parts.append(box(f"ChinVaneH_{zv:.2f}", (0.0, 2.54, zv), (0.60, 0.18, 0.012), exterior, mats["metal_strut"]))
    for xv in (-0.18, 0.0, 0.18):
        hw_parts.append(box(f"ChinVaneV_{xv:+.2f}", (xv, 2.54, -0.52), (0.012, 0.18, 0.34), exterior, mats["metal_strut"]))
    # Dark ventral GE C-1 turbosupercharger discharge bore
    hw_parts.append(cylinder(
        "TurboWasteBore", (0.0, -3.96, -0.66), 0.105, 0.04,
        exterior, mats["exhaust_bore"], axis=(0.0, 0.0, 1.0), vertices=16,
    ))

    # 2. Complete 18-cylinder Pratt & Whitney R-2800-21 Double Wasp radial from `Group58`
    crank_parts = []
    cyl_parts = []
    head_parts = []
    for part in extracted["__R2800_ENGINE__"]["parts"]:
        nm = part["name"]
        verts = part["verts"]
        faces = part["faces"]
        if nm.startswith("Cylinder10"):
            crank_parts.append(build_mesh_obj(f"R2800_{nm}", verts, faces, exterior, mats["engine_grey"], split_angle_deg=44.0))
        elif nm.startswith("Box"):
            head_parts.append(build_mesh_obj(f"R2800_{nm}", verts, faces, exterior, mats["metal_strut"], split_angle_deg=44.0))
        else:
            cyl_parts.append(build_mesh_obj(f"R2800_{nm}", verts, faces, exterior, mats["engine_iron"], split_angle_deg=44.0))

    if crank_parts:
        hw_parts.append(join_meshes("R2800Crankcase", crank_parts, exterior))
    if head_parts:
        hw_parts.append(join_meshes("R2800RockerHeads", head_parts, exterior))
    if cyl_parts:
        cyl_joined = join_meshes("R2800Cylinders", cyl_parts, exterior)
        # Mild collapse decimate on finned barrels (preserves full 18-cyl silhouette at clean tri budget)
        bpy.ops.object.select_all(action="DESELECT")
        cyl_joined.select_set(True)
        bpy.context.view_layer.objects.active = cyl_joined
        dec = cyl_joined.modifiers.new("Decimate", "DECIMATE")
        dec.decimate_type = "COLLAPSE"
        dec.ratio = 0.50
        bpy.ops.object.modifier_apply(modifier=dec.name)
        hw_parts.append(cyl_joined)

    return af_parts, hw_parts


def build_propeller(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> bpy.types.Object:
    """4-blade Curtiss Electric C542S propeller (3.710 m dia) with trimmed authentic hub dome (Y <= 3.313 m)."""
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    # 1. Curtiss Electric hub dome (`Cylinder18`) trimmed cleanly to SPINNER_TIP_Y = +3.313 m
    hub_src = extracted["Cylinder18-FACES.001"]
    hub_raw_max_y = max(v.y for v in hub_src["verts"])
    hub_raw_min_y = min(v.y for v in hub_src["verts"])
    # Compress forward portion ahead of PROP_Y so dome reaches exact SPINNER_TIP_Y = 3.313 m
    hub_verts = []
    for v in hub_src["verts"]:
        if v.y > PROP_Y:
            t = (v.y - PROP_Y) / max(1e-5, hub_raw_max_y - PROP_Y)
            new_y = PROP_Y + (SPINNER_TIP_Y - PROP_Y) * t
            hub_verts.append(Vector((v.x, new_y, v.z)))
        else:
            hub_verts.append(v.copy())
    hub_dome = build_mesh_obj(
        "PropellerHubDome", hub_verts, hub_src["faces"], exterior, mats["metal_hub"],
        subsurf_levels=0, split_angle_deg=45.0,
    )
    repivot_and_parent(hub_dome, prop_pivot, prop_empty)

    # Contract node `PropellerRoot` inside hub
    prop_root = cylinder(
        "PropellerRoot", prop_pivot, 0.155, 0.22,
        exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=20,
    )
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    # 2. Blade root pitch-change clamps (`Cylinder19`, `Cylinder20`)
    cuff_parts = []
    for nm in ("Cylinder19-FACES.001", "Cylinder20-FACES.001"):
        if nm in extracted:
            sh = extracted[nm]
            cuff_parts.append(build_mesh_obj(
                f"PropCuff_{nm.split('-')[0]}", sh["verts"], sh["faces"],
                exterior, mats["metal_hub"], split_angle_deg=44.0,
            ))
    if cuff_parts:
        cuffs = join_meshes("PropellerBladesCuffs", cuff_parts, exterior)
        repivot_and_parent(cuffs, prop_pivot, prop_empty)

    # 3. 4 Curtiss Electric propeller blades (`Cylinder17`, `Cylinder21`, `Cylinder22`, `Cylinder23`)
    #    Scaled radially to exact diameter 3.710 m (R = 1.855 m) with yellow 10 cm warning tips!
    blade_names = ("Cylinder17-FACES.001", "Cylinder21-FACES.001", "Cylinder22-FACES.001", "Cylinder23-FACES.001")
    max_r_raw = 0.0
    for nm in blade_names:
        for v in extracted[nm]["verts"]:
            r = math.hypot(v.x - prop_pivot.x, v.z - prop_pivot.z)
            if r > max_r_raw:
                max_r_raw = r
    r_scale = PROP_RADIUS / max(max_r_raw, 1.0)

    blade_parts = []
    tip_parts = []
    for idx, nm in enumerate(blade_names):
        sh = extracted[nm]
        scaled_verts = [
            Vector((
                prop_pivot.x + (v.x - prop_pivot.x) * r_scale,
                v.y,
                prop_pivot.z + (v.z - prop_pivot.z) * r_scale,
            ))
            for v in sh["verts"]
        ]
        b_obj = build_mesh_obj(
            f"PropBladeBody_{idx}", scaled_verts, sh["faces"],
            exterior, mats["prop_blade"], split_angle_deg=42.0,
        )
        t_obj = b_obj.copy()
        t_obj.data = b_obj.data.copy()
        t_obj.name = f"PropBladeTip_{idx}"
        exterior.objects.link(t_obj)
        t_obj.data.materials.clear()
        t_obj.data.materials.append(mats["yellow_tip"])

        for obj_p, keep_tip in ((b_obj, False), (t_obj, True)):
            bm_b = bmesh.new()
            bm_b.from_mesh(obj_p.data)
            drop = []
            for f in bm_b.faces:
                c = f.calc_center_median()
                rad = math.hypot(c.x - prop_pivot.x, c.z - prop_pivot.z)
                if (rad >= PROP_RADIUS - 0.115) != keep_tip:
                    drop.append(f)
            if drop:
                bmesh.ops.delete(bm_b, geom=drop, context="FACES")
            bm_b.to_mesh(obj_p.data)
            bm_b.free()
            obj_p.data.update()

        blade_parts.append(b_obj)
        tip_parts.append(t_obj)

    blades = join_meshes("PropellerBlades", blade_parts, exterior)
    repivot_and_parent(blades, prop_pivot, prop_empty)
    tips = join_meshes("PropellerBladesTips", tip_parts, exterior)
    repivot_and_parent(tips, prop_pivot, prop_empty)

    return prop_empty


# ---------------------------------------------------------------------------
# Articulated Main & Tail Undercarriage (Exact Ground Contacts -2.022 / -0.761)
# ---------------------------------------------------------------------------


def build_landing_gear(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build articulated P-47B main & tail undercarriage at exact aircraft.json ground contacts."""
    main_configs = (
        ("L", -1.0, {
            "strut": "Cylinder45-FACES.001",
            "oleo": "Cylinder43-FACES.001",
            "scissors": ("Box39-FACES.001", "Box40-FACES.001", "Cylinder44-FACES.001"),
            "axle": "Cylinder47-FACES.001",
            "hub": "Cylinder46-FACES.001",
            "tyre": "Torus07-FACES.001",
            "doors": ("Object12-FACES.001", "Object13-FACES.001", "Object21-FACES.001"),
        }),
        ("R", 1.0, {
            "strut": "Cylinder36-FACES.001",
            "oleo": "Cylinder31-FACES.001",
            "scissors": ("Box05_0-FACES.001", "Box06_0-FACES.001", "Cylinder35-FACES.001"),
            "axle": "Cylinder33-FACES.001",
            "hub": "Cylinder34-FACES.001",
            "tyre": "Torus05-FACES.001",
            "doors": ("Object23-FACES.001", "Object22-FACES.001", "Object05-FACES.001"),
        }),
    )

    for sfx, side, cfg in main_configs:
        pivot = Vector((side * 2.38, 0.48, -0.22))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)
        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))

        # Upper strut + torque scissor links + axle/brake drum (`GearAssemblyL/R`)
        upper_parts = []
        sh_st = extracted[cfg["strut"]]
        upper_parts.append(build_mesh_obj(f"GearStrut_{sfx}", sh_st["verts"], sh_st["faces"], exterior, mats["metal_strut"], split_angle_deg=44.0))
        for sc_nm in cfg["scissors"]:
            if sc_nm in extracted:
                sh_sc = extracted[sc_nm]
                upper_parts.append(build_mesh_obj(f"GearScissor_{sfx}_{sc_nm.split('-')[0]}", sh_sc["verts"], sh_sc["faces"], exterior, mats["metal_strut"], split_angle_deg=42.0))
        # Hydraulic brake hose running down strut
        upper_parts.append(clean_tube(
            f"BrakeHose_{sfx}",
            [(side * 2.34, 0.44, -0.32), (side * 2.40, 0.50, -0.96), (side * 2.46, 0.56, -1.52)],
            0.007, exterior, mats["dark"], resolution=1,
        ))
        assembly = join_meshes(f"GearAssembly{sfx}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        # Lower telescoping oleo piston + axle/brake drum (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_parts = []
        sh_ol = extracted[cfg["oleo"]]
        oleo_parts.append(build_mesh_obj(f"OleoLower_{sfx}", sh_ol["verts"], sh_ol["faces"], exterior, mats["chrome"], split_angle_deg=45.0))
        sh_ax = extracted[cfg["axle"]]
        oleo_parts.append(build_mesh_obj(f"GearAxle_{sfx}", sh_ax["verts"], sh_ax["faces"], exterior, mats["metal_hub"], split_angle_deg=45.0))
        oleo_mesh = join_meshes(f"GearOleoPiston{sfx}", oleo_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Main wheel tire + hub (`GearWheelL/R`), calibrated to exact R=0.425 m, Z_bot=-2.0220 m!
        wheel_empty = empty(f"GearWheel{sfx}", wheel_center, exterior)
        parent_keep(wheel_empty, oleo_empty)

        sh_t = extracted[cfg["tyre"]]
        tv = sh_t["verts"]
        tc = Vector((
            0.5 * (min(v.x for v in tv) + max(v.x for v in tv)),
            0.5 * (min(v.y for v in tv) + max(v.y for v in tv)),
            0.5 * (min(v.z for v in tv) + max(v.z for v in tv)),
        ))
        r_raw = max(0.05, 0.5 * (max(v.z for v in tv) - min(v.z for v in tv)))
        w_raw = max(0.05, max(v.x for v in tv) - min(v.x for v in tv))
        sx_w = MAIN_WHEEL_WIDTH / w_raw
        sr_w = MAIN_WHEEL_RADIUS / r_raw
        tyre_verts = [
            Vector((
                (v.x - tc.x) * sx_w + wheel_center.x,
                (v.y - tc.y) * sr_w + wheel_center.y,
                (v.z - tc.z) * sr_w + wheel_center.z,
            ))
            for v in tv
        ]
        tyre_obj = build_mesh_obj(f"GearTyre_{sfx}", tyre_verts, sh_t["faces"], exterior, mats["tyre"], split_angle_deg=52.0)

        sh_h = extracted[cfg["hub"]]
        hub_verts = [
            Vector((
                (v.x - tc.x) * sx_w + wheel_center.x,
                (v.y - tc.y) * sr_w + wheel_center.y,
                (v.z - tc.z) * sr_w + wheel_center.z,
            ))
            for v in sh_h["verts"]
        ]
        hub_obj = build_mesh_obj(f"GearHub_{sfx}", hub_verts, sh_h["faces"], exterior, mats["metal_hub"], split_angle_deg=45.0)
        wheel_mesh = join_meshes(f"GearTyreHub{sfx}", [tyre_obj, hub_obj], exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

        # Articulated outer strut/wheel fairing doors + inner root bay door (`GearDoorsL/R`)
        door_parts = []
        for d_nm in cfg["doors"]:
            sh_d = extracted[d_nm]
            d_obj = build_mesh_obj(f"GearDoor_{sfx}_{d_nm.split('-')[0]}", sh_d["verts"], sh_d["faces"], exterior, mats["airframe"], split_angle_deg=38.0)
            door_parts.append(d_obj)
        doors_joined = join_meshes(f"GearDoors{sfx}", door_parts, exterior)
        set_part_tag(doors_joined, 7)
        repivot_and_parent(doors_joined, pivot, gear_empty)

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`)
    tail_pivot = Vector((0.0, -5.26, -0.02))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector(TAIL_WHEEL_POS)

    tail_parts = []
    for nm, mkey in (
        ("Cylinder37-FACES.001", "metal_strut"),
        ("Box38-FACES.001", "metal_strut"),
        ("Cylinder42-FACES.001", "metal_hub"),
        ("Cylinder38-FACES.001", "metal_strut"),
        ("Cylinder40-FACES.001", "metal_hub"),
    ):
        sh = extracted[nm]
        tail_parts.append(build_mesh_obj(f"TailGear_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats[mkey], split_angle_deg=44.0))
    for nm in ("Object09-FACES.001", "Object20-FACES.001"):
        sh = extracted[nm]
        td = build_mesh_obj(f"TailDoor_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats["airframe"], split_angle_deg=38.0)
        set_part_tag(td, 7)
        tail_parts.append(td)
    tail_assembly = join_meshes("GearAssemblyTail", tail_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)

    sh_tw = extracted["Torus06-FACES.001"]
    twv = sh_tw["verts"]
    twc = Vector((
        0.5 * (min(v.x for v in twv) + max(v.x for v in twv)),
        0.5 * (min(v.y for v in twv) + max(v.y for v in twv)),
        0.5 * (min(v.z for v in twv) + max(v.z for v in twv)),
    ))
    tr_raw = max(0.04, 0.5 * (max(v.z for v in twv) - min(v.z for v in twv)))
    tw_raw = max(0.03, max(v.x for v in twv) - min(v.x for v in twv))
    tsx = TAIL_WHEEL_WIDTH / tw_raw
    tsr = TAIL_WHEEL_RADIUS / tr_raw
    tw_verts = [
        Vector((
            (v.x - twc.x) * tsx + tail_wheel_center.x,
            (v.y - twc.y) * tsr + tail_wheel_center.y,
            (v.z - twc.z) * tsr + tail_wheel_center.z,
        ))
        for v in twv
    ]
    tw_obj = build_mesh_obj("TailTyre", tw_verts, sh_tw["faces"], exterior, mats["tyre"], split_angle_deg=54.0)
    sh_th = extracted["Cylinder41-FACES.001"]
    th_verts = [
        Vector((
            (v.x - twc.x) * tsx + tail_wheel_center.x,
            (v.y - twc.y) * tsr + tail_wheel_center.y,
            (v.z - twc.z) * tsr + tail_wheel_center.z,
        ))
        for v in sh_th["verts"]
    ]
    th_obj = build_mesh_obj("TailHub", th_verts, sh_th["faces"], exterior, mats["metal_hub"], split_angle_deg=45.0)
    tail_wheel_mesh = join_meshes("GearTyreHubTail", [tw_obj, th_obj], exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# P-47B Razorback Birdcage Canopy (`Canopy`, `CanopyHood`, `CanopyFrameLegacy`)
# ---------------------------------------------------------------------------


def build_razorback_canopy_and_legacy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build watertight symmetric P-47B razorback `Canopy` glazing envelope + exterior-only
    birdcage framing, razorback spine cap, N-3B gunsight, tub, armour & early-1943 USAAF pilot
    under `CanopyFrameLegacy` (auto-hidden when hero cockpit `p47b_cockpit.glb` is active).
    """
    count = 49
    ys_can = [-2.005 + (-0.146 - (-2.005)) * i / 24.0 for i in range(25)]
    can_rings = [canopy_ring(y, count=count) for y in ys_can]
    can_verts = [v for r in can_rings for v in r]
    can_faces = [
        (i * count + j, i * count + j + 1, (i + 1) * count + j + 1, (i + 1) * count + j)
        for i in range(len(can_rings) - 1)
        for j in range(count - 1)
    ]
    canopy_obj = mesh_object(
        "Canopy", can_verts, can_faces, exterior, mats["glass"], smooth=True, split_angle_deg=55.0,
    )

    # Nested `CanopyHood` contract empty (early P-47B had a starboard-hinged birdcage hood;
    # keep sliding travel 0.0 in FleetExteriorKinematicsModel)
    hood_pivot = Vector((0.0, -0.645, 0.743))
    canopy_hood = empty("CanopyHood", hood_pivot, exterior)
    parent_keep(canopy_hood, canopy_obj)

    # All exterior-only birdcage framing, razorback dorsal spine fairing over rear quarter windows,
    # interior tub, N-3B reflector sight, rear armour bulkhead & early-1943 USAAF pilot go in
    # `CanopyFrameLegacy` so hero cockpit view hides them cleanly!
    legacy = empty("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)
    frame_parts: list[bpy.types.Object] = []

    # 1. Authentic P-47B Razorback Birdcage Framing (OD 41 exterior frames)
    #    - Windscreen foot sill rim (-0.155), windscreen main horseshoe bow (-0.645),
    #      mid hinged birdcage bow (-1.050), rear hinged birdcage bow (-1.465),
    #      and rear quarter glazing aft frame (-1.985).
    #    Flush sheet-metal channel thickness (inflate=-0.004, rad=0.009..0.011) keeps
    #    exterior framing proud of Canopy glass by ~5-7 mm without bloating the side
    #    outline crown above the AN 01-65BC-2 razorback profile (spec 0140).
    for nm, y_b, rad in (
        ("WindFootBow", -0.155, 0.011),
        ("WindMainBow", -0.645, 0.011),
        ("HoodMidBow", -1.050, 0.010),
        ("HoodRearBow", -1.465, 0.010),
        ("RearQtrBow", -1.985, 0.011),
    ):
        frame_parts.append(clean_tube(nm, canopy_ring(y_b, count=33, inflate=-0.004), rad, exterior, mats["frame_od"], resolution=1))

    # Authentic Republic P-47B wrap-around outer windscreen upper curved brow / transom arch
    # Planar oblique cut across upper outer windscreen (y=-0.645, z=1.138 -> y=-0.445, z=1.114)
    # matching 1942 NACA P-47B 41-5897 & NMUSAF Razorback (ZERO exterior vertical side mullions!)
    def _brow_pt(side_sign: float, u: float, inflate: float = -0.003) -> Vector:
        y0, y1 = -0.645, -0.445
        z0, z1 = 1.138, 1.114
        y_b = y0 + (y1 - y0) * (1.0 - (1.0 - u) ** 1.6)
        z_tgt = z0 + (z1 - z0) * ((y_b - y0) / (y1 - y0))
        w, sill_z, top_z = _interp_canopy(y_b)
        exp = 2.35 if y_b <= -0.645 else 2.15
        frac = max(0.0, min(1.0, (z_tgt - sill_z) / max(1e-6, top_z - sill_z)))
        theta = math.pi * 0.5 if u >= 0.999 else math.asin(min(1.0, frac ** (exp * 0.5)))
        w += inflate
        top_z += inflate
        pwr = 2.0 / exp
        c, s = math.cos(theta), math.sin(theta)
        return Vector((side_sign * w * (abs(c) ** pwr), y_b, sill_z + (top_z - sill_z) * (abs(s) ** pwr)))

    brow_full = [tuple(_brow_pt(-1.0, k / 10.0, inflate=-0.003)) for k in range(10)] + [
        tuple(_brow_pt(1.0, (10 - k) / 10.0, inflate=-0.003)) for k in range(11)
    ]
    frame_parts.append(clean_tube("WindBrowArch", brow_full, 0.011, exterior, mats["frame_od"], resolution=1))

    # Longitudinal birdcage framing bars (NO mid-window horizontal rail on real P-47B!)
    r_bow = canopy_ring(-0.645, count=33, inflate=-0.004)
    r_mid = canopy_ring(-1.050, count=33, inflate=-0.004)
    r_rear = canopy_ring(-1.465, count=33, inflate=-0.004)
    r_aft = canopy_ring(-1.985, count=33, inflate=-0.004)

    for side in (-1.0, 1.0):
        # Upper birdcage horizontal greenhouse longeron bars (classic P-47B birdcage!)
        idx_hi = 10 if side > 0 else 22
        frame_parts.append(clean_tube(
            f"BirdcageUpperRail_{side:+.0f}",
            [r_bow[idx_hi], r_mid[idx_hi], r_rear[idx_hi]],
            0.011, exterior, mats["frame_od"], resolution=1,
        ))
        # Lower cockpit sill rail running full canopy length
        idx_lo = 0 if side > 0 else 32
        sill_pts = [canopy_ring(y, count=33, inflate=0.002)[idx_lo] for y in ys_can[::2]]
        frame_parts.append(clean_tube(f"CanopySillRail_{side:+.0f}", sill_pts, 0.013, exterior, mats["frame_od"], resolution=1))
        # Rear quarter glazing diagonal window sill/spine frame
        frame_parts.append(cylinder_between(
            f"RearQtrDiag_{side:+.0f}", r_rear[idx_hi], r_aft[idx_lo], 0.011, exterior, mats["frame_od"], vertices=8,
        ))

    # Internal flat bulletproof armored glass slab standing INSIDE the curved outer windscreen,
    # reaching cleanly up under WindBrowArch (exact match to hero cockpit ArmourPane & NACA P-47B 41-5897!)
    arm_hw_bot, arm_hw_top = 0.132, 0.096
    arm_bl = Vector((-arm_hw_bot, -0.295, 0.852))
    arm_br = Vector((+arm_hw_bot, -0.295, 0.852))
    arm_tr = Vector((+arm_hw_top, -0.470, 1.088))
    arm_tl = Vector((-arm_hw_top, -0.470, 1.088))
    arm_n = (arm_br - arm_bl).cross(arm_tl - arm_bl).normalized()
    if arm_n.y > 0:
        arm_n = -arm_n  # points aft-down into cockpit
    arm_front = [arm_bl, arm_br, arm_tr, arm_tl]
    arm_back = [p + arm_n * 0.018 for p in arm_front]
    arm_slab_verts = [tuple(p) for p in (*arm_front, *arm_back)]
    arm_slab_faces = [
        (0, 1, 2, 3), (7, 6, 5, 4),
        (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0),
    ]
    frame_parts.append(mesh_object("ExtArmourGlass", arm_slab_verts, arm_slab_faces, exterior, mats["armour_glass"], smooth=False))
    arm_corners = [arm_bl, arm_br, arm_tr, arm_tl]
    for ei in range(4):
        pa = arm_corners[ei] + arm_n * 0.008
        pb = arm_corners[(ei + 1) % 4] + arm_n * 0.008
        d_e = (pb - pa).normalized()
        frame_parts.append(cylinder_between(
            f"ExtArmourFrame_{ei}", pa - d_e * 0.004, pb + d_e * 0.004, 0.007, exterior, mats["cockpit_dark"], vertices=8,
        ))
    # Bottom coaming mounting feet + compact top-center splice tying internal armored glass right into WindBrowArch
    for side in (-1.0, 1.0):
        frame_parts.append(cylinder_between(
            f"ExtArmourFoot_{side:+.0f}",
            (side * 0.108, -0.295, 0.852), (side * 0.108, -0.300, 0.818),
            0.008, exterior, mats["cockpit_dark"], vertices=8,
        ))
    brow_apex = _brow_pt(1.0, 1.0, inflate=0.0)
    frame_parts.append(cylinder_between(
        "ExtArmourTopBrace",
        (0.0, -0.470, 1.088), (0.0, brow_apex.y, brow_apex.z - 0.006),
        0.007, exterior, mats["cockpit_dark"], vertices=8,
    ))

    # Central dorsal birdcage spine bar along canopy crown (-0.645 to -1.465)
    frame_parts.append(clean_tube(
        "BirdcageDorsalBar",
        [r_bow[16], r_mid[16], r_rear[16]],
        0.010, exterior, mats["frame_od"], resolution=1,
    ))
    # Solid opaque OD 41 razorback turtledeck spine roof capping rear quarter bay (-2.005 to -1.465)
    # so the exterior shows the iconic triangular rear quarter windows tucked under the solid razorback spine!
    spine_rings = []
    for k in range(7):
        yk = -2.005 + (-1.465 - (-2.005)) * k / 6.0
        ring_k = canopy_ring(yk, count=33, inflate=0.002)
        # Keep upper crown arc (indices 10..22 at rear bow, widening down to full sill at y=-2.005!)
        t_sp = k / 6.0  # 0 at aft (-2.005), 1 at rear bow (-1.465)
        span_half_idx = int(round(16 * (1.0 - 0.62 * t_sp)))  # 16 (full arch) at aft -> 6 (upper spine) at rear bow
        i0 = 16 - span_half_idx
        i1 = 16 + span_half_idx
        # Resample 13 points smoothly across ring_k[i0..i1]
        sub = []
        for j in range(13):
            u = i0 + (i1 - i0) * j / 12.0
            a = min(31, int(math.floor(u)))
            frac = u - a
            pa = Vector(ring_k[a])
            pb = Vector(ring_k[a + 1])
            sub.append(tuple(pa.lerp(pb, frac)))
        spine_rings.append(sub)
    sp_v = [v for r in spine_rings for v in r]
    sp_f = [
        (i * 13 + j, i * 13 + j + 1, (i + 1) * 13 + j + 1, (i + 1) * 13 + j)
        for i in range(len(spine_rings) - 1)
        for j in range(12)
    ]
    frame_parts.append(mesh_object("RazorbackSpineRoof", sp_v, sp_f, exterior, mats["frame_od"], smooth=True))

    # 2. Exterior-Only Cockpit Tub, Glare Shield, N-3B Gunsight, Armour Bulkhead & Seated 1943 USAAF Pilot
    tub_parts = [
        box("ExtTubFloor", (0.0, -1.00, 0.20), (0.64, 1.48, 0.04), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.33, -1.00, 0.48), (0.04, 1.46, 0.54), exterior, mats["interior"]),
        box("ExtTubWallR", (0.33, -1.00, 0.48), (0.04, 1.46, 0.54), exterior, mats["interior"]),
        box("ExtTubFront", (0.0, -0.34, 0.50), (0.62, 0.05, 0.56), exterior, mats["interior"]),
        box("ExtTubRear", (0.0, -1.52, 0.56), (0.60, 0.05, 0.68), exterior, mats["interior"]),
        box("ExtGlareShield", (0.0, -0.34, 0.80), (0.50, 0.28, 0.05), exterior, mats["cockpit_dark"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtInstPanel", (0.0, -0.45, 0.62), (0.50, 0.05, 0.34), exterior, mats["cockpit_dark"]),
        box("ExtN3BBody", (0.0, -0.46, 0.88), (0.09, 0.14, 0.06), exterior, mats["cockpit_dark"]),
        box("ExtN3BGlass", (0.0, -0.48, 0.96), (0.10, 0.008, 0.09), exterior, mats["glass"], rotation=(math.radians(-42.0), 0.0, 0.0)),
        box("ExtArmourPlate", (0.0, -1.44, 0.78), (0.40, 0.032, 0.58), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtHeadrest", (0.0, -1.40, 1.01), (0.16, 0.065, 0.10), exterior, mats["leather"]),
        cylinder_between("ExtStick", (0.0, -0.76, 0.24), (0.0, -0.78, 0.64), 0.018, exterior, mats["cockpit_dark"], vertices=8),
    ]
    # Seated 1943 USAAF 8th AF Fighter Pilot (A-2 leather flight jacket, yellow B-4 Mae West, A-11 helmet)
    py = -1.12
    sz = 0.44
    pilot_parts = [
        box("ExtPilotTorso", (0.0, py - 0.04, sz + 0.19), (0.34, 0.20, 0.34), exterior, mats["pilot_jacket"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        cylinder_between("ExtPilotArmL", (-0.18, py - 0.03, sz + 0.28), (-0.22, py + 0.22, sz + 0.16), 0.048, exterior, mats["pilot_jacket"], vertices=10),
        cylinder_between("ExtPilotArmR", (0.18, py - 0.03, sz + 0.28), (0.08, py + 0.26, sz + 0.16), 0.048, exterior, mats["pilot_jacket"], vertices=10),
        box("ExtMaeWestL", (-0.095, py + 0.05, sz + 0.24), (0.105, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        box("ExtMaeWestR", (0.095, py + 0.05, sz + 0.24), (0.105, 0.06, 0.22), exterior, mats["pilot_mae_west"]),
        cylinder("ExtMaeWestCollar", (0.0, py - 0.02, sz + 0.36), 0.108, 0.05, exterior, mats["pilot_mae_west"], axis=(0, 0, 1), vertices=14),
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.39), 0.056, 0.075, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.015, sz + 0.48), 0.078, 0.11, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
        box("ExtPilotGoggles", (0.0, py + 0.100, sz + 0.505), (0.105, 0.024, 0.036), exterior, mats["cockpit_dark"]),
        box("ExtPilotO2Mask", (0.0, py + 0.092, sz + 0.445), (0.070, 0.052, 0.062), exterior, mats["cockpit_dark"]),
    ]
    head_rings = [
        [(rx * math.cos(a), py + 0.005 + ry * math.sin(a), sz + dz) for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.425, 0.064, 0.074),
            (0.480, 0.092, 0.104),
            (0.535, 0.086, 0.096),
            (0.576, 0.042, 0.048),
        )
    ]
    pilot_parts.append(loft("ExtPilotHelmet", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))

    legacy_joined = join_meshes("ExtCanopyAndPilot", frame_parts + tub_parts + pilot_parts, exterior)
    parent_keep(legacy_joined, legacy)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback `CockpitInterior` + 7 `Needle*` contract nodes."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -1.00, 0.22), (0.64, 1.40, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, -0.45, 0.64), (0.50, 0.04, 0.36), cockpit, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -1.25, 0.56), (0.38, 0.34, 0.42), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.72 - (idx // 4) * 0.115
        n_obj = gauge_needle(name, (x, -0.48, z), 0.036, cockpit, mats["needle"])
        parent_keep(n_obj, root)


# ---------------------------------------------------------------------------
# 4K Geometry Buffer Baking (Position, Normal, PartTag)
# ---------------------------------------------------------------------------


def bake_geometry_buffers(objects: list[bpy.types.Object], out_dir: str, size: int = 4096) -> None:
    """Bake 4K UV-space world Position, Normal, and PartTag buffers via Cycles EMIT."""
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
        print(f"[p47b] baked {out_npy} ({arr.shape})")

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
    glb_src = root / "art" / "reference-models" / "p47b-manilov" / "source" / "p47.glb"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract verified CC BY 4.0 manilov.ap P-47B meshes (all third-party materials/pilot stripped!)
    extracted = extract_manilov_meshes(glb_src)

    # 2. Clean Iron Skies scene
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    build_and_slice_fuselage(extracted, mats, exterior)

    # --- Elliptical Wings + Sliced Hinged Flaps + Separated Ailerons + Carved Wheel Wells ---
    wing_l = build_mesh_obj(
        "WingL", extracted["LineXX11-FACES.001"]["verts"], extracted["LineXX11-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=180.0,
    )
    wing_r = build_mesh_obj(
        "WingR", extracted["LineXX21-FACES.001"]["verts"], extracted["LineXX21-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=180.0,
    )

    # Slice inboard slotted flaps (`|X| in [0.78, 3.24]`, straight 78%-chord hinge line;
    # TE sweeps forward outboard so left forward normal is (+0.18, +1, 0), right (-0.18, +1, 0))
    flap_l = _bisect_split(
        wing_l, Vector((-2.00, -1.26, -0.42)), Vector((0.18, 1.0, 0.0)).normalized(),
        -3.24, -0.78, "FlapSurfL", exterior,
    )
    flap_r = _bisect_split(
        wing_r, Vector((2.00, -1.26, -0.42)), Vector((-0.18, 1.0, 0.0)).normalized(),
        0.78, 3.24, "FlapSurfR", exterior,
    )

    for w in (wing_l, wing_r):
        bpy.ops.object.select_all(action="DESELECT")
        w.select_set(True)
        bpy.context.view_layer.objects.active = w
        es = w.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(w, 1)

    well_hw = build_wheel_wells([wing_l, wing_r], mats, exterior)

    for sfx, fl_obj in (("L", flap_l), ("R", flap_r)):
        set_part_tag(fl_obj, 5)
        piv = fit_leading_edge_pivot(fl_obj)
        fl_empty = empty(f"Flap{sfx}", piv, exterior)
        repivot_and_parent(fl_obj, piv, fl_empty)

    # Separated Ailerons (`Object17` port, `Object19` starboard) — already cleanly cut out in p47.glb!
    for sfx, src_nm in (("L", "Object17-FACES.001"), ("R", "Object19-FACES.001")):
        sh = extracted[src_nm]
        ail_obj = build_mesh_obj(
            f"AileronSurf{sfx}", sh["verts"], sh["faces"],
            exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=36.0,
        )
        set_part_tag(ail_obj, 5)
        piv = fit_leading_edge_pivot(ail_obj)
        ail_empty = empty(f"Aileron{sfx}", piv, exterior)
        repivot_and_parent(ail_obj, piv, ail_empty)

    # --- Horizontal Stabilizers (`LineXX13`/`LineXX20`) & Metal-Covered Early P-47B Elevators (`Object06`/`Object18`) ---
    tp_l = build_mesh_obj(
        "TailplaneL", extracted["LineXX13-FACES.001"]["verts"], extracted["LineXX13-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=35.0,
    )
    tp_r = build_mesh_obj(
        "TailplaneR", extracted["LineXX20-FACES.001"]["verts"], extracted["LineXX20-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=35.0,
    )
    set_part_tag(tp_l, 3)
    set_part_tag(tp_r, 3)

    for sfx, src_nm in (("L", "Object06-FACES.001"), ("R", "Object18-FACES.001")):
        sh = extracted[src_nm]
        el_obj = build_mesh_obj(
            f"ElevatorSurf{sfx}", sh["verts"], sh["faces"],
            exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.42, split_angle_deg=35.0,
        )
        # Early P-47B had metal-covered elevators & rudder (tag 5 = metal control surface)
        set_part_tag(el_obj, 5)
        piv = fit_leading_edge_pivot(el_obj)
        el_empty = empty(f"Elevator{sfx}", piv, exterior)
        repivot_and_parent(el_obj, piv, el_empty)

    # --- Vertical Fin (`Circle10`, no dorsal fillet!) & Metal-Covered Horn-Balanced Rudder (`Object01`) ---
    # Smoothly reshape vertical fin + rudder around fixed vertical rudder hinge plane (y = -6.715)
    # to match USAAF AN 01-65BC-2 p.3: 6'-10 1/32" (2.084 m) crown height, authentic swept fin LE,
    # and full upper horn-balanced rudder TE while preserving fin/rudder crest continuity (spec 0140).
    def _pw_interp(x_val: float, xs: tuple[float, ...], ys: tuple[float, ...]) -> float:
        if x_val <= xs[0]:
            return ys[0]
        if x_val >= xs[-1]:
            return ys[-1]
        for x0, y0, x1, y1 in zip(xs, ys, xs[1:], ys[1:]):
            if x0 <= x_val <= x1:
                t = (x_val - x0) / max(1e-6, x1 - x0)
                return y0 + (y1 - y0) * t
        return ys[-1]

    def reshape_p47b_fin_rudder(obj: bpy.types.Object, y_max_gate: float = 0.0) -> None:
        z_knots = (0.42, 0.80, 1.20, 1.60, 1.85, 2.06, 2.17)
        dz_knots = (0.000, 0.004, 0.012, 0.028, 0.044, 0.056, 0.072)
        kf_knots = (0.000, 0.082, 0.100, 0.130, 0.165, 0.215, 0.230)
        kr_knots = (0.000, 0.020, 0.185, 0.255, 0.350, 0.440, 0.470)
        y_hinge = -6.715
        for v in obj.data.vertices:
            if v.co.y > y_max_gate:
                continue
            zr = v.co.z - THRUST_Z
            if zr <= z_knots[0]:
                continue
            v.co.z -= _pw_interp(zr, z_knots, dz_knots)
            zr2 = v.co.z - THRUST_Z
            if v.co.y > y_hinge:
                kf = _pw_interp(zr2, z_knots, kf_knots)
                v.co.y = y_hinge + (v.co.y - y_hinge) * (1.0 - kf)
            elif v.co.y < y_hinge:
                kr = _pw_interp(zr2, z_knots, kr_knots)
                v.co.y = y_hinge + (v.co.y - y_hinge) * (1.0 + kr)
        obj.data.update()

    fin_obj = build_mesh_obj(
        "Fin", extracted["Circle10-FACES.001"]["verts"], extracted["Circle10-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.44, split_angle_deg=35.0,
    )
    reshape_p47b_fin_rudder(fin_obj)
    set_part_tag(fin_obj, 4)

    rud_src = extracted["Object01-FACES.001"]
    rud_obj = build_mesh_obj(
        "RudderSurface", rud_src["verts"], rud_src["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.44, split_angle_deg=35.0,
    )
    reshape_p47b_fin_rudder(rud_obj)
    set_part_tag(rud_obj, 5)
    rud_pivot = Vector((0.0, -6.715, 0.920))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    repivot_and_parent(rud_obj, rud_pivot, rud_empty)
    tail_nav = cylinder("NavLightTail", (0.0, -7.350, 0.25), 0.018, 0.032, exterior, mats["tail_lens"], axis=(0.0, 1.0, 0.0), vertices=10)
    repivot_and_parent(tail_nav, rud_pivot, rud_empty)

    # --- R-2800-21 Radial Engine, Horse-Collar Chin Duct, Intercooler Gills & Wastegates ---
    cowl_af, cowl_hw = build_engine_and_cowl_details(extracted, mats, exterior)

    # --- 4-Blade Curtiss Electric Propeller (3.710 m dia) ---
    build_propeller(extracted, mats, exterior)

    # --- 8x .50 M2 Browning Wing Guns, Port Pitot, Dorsal Radio Mast + Wire & Nav Lights ---
    extra_hw: list[bpy.types.Object] = []
    for nm in ("Tube05-FACES.001", "Tube07-FACES.001"):
        sh = extracted[nm]
        extra_hw.append(build_mesh_obj(f"WingGuns_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    # Dark recessed hollow muzzle bores at exact 8x .50 cal tips
    for side in (-1.0, 1.0):
        for gi, (gx, gy, gz) in enumerate(GUN_MUZZLES_STBD):
            extra_hw.append(cylinder(
                f"GunBore_{side:+.0f}_{gi}", (side * gx, gy + 0.002, gz),
                0.013, 0.016, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=8,
            ))

    # Port wing L-shaped Pitot tube (`Line02`), tall early P-47B dorsal mast (`Cylinder01`) & wire (`Line01`)
    for nm, mkey in (
        ("Line02-FACES.001", "chrome"),
        ("Cylinder01-FACES.001", "dark"),
        ("Line01-FACES.001", "dark"),
    ):
        if nm in extracted:
            sh = extracted[nm]
            det_obj = build_mesh_obj(f"Detail_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats[mkey], split_angle_deg=42.0)
            if nm == "Line01-FACES.001":
                # Keep aft wire anchor seated cleanly on reshaped fin leading edge
                reshape_p47b_fin_rudder(det_obj, y_max_gate=-5.20)
            extra_hw.append(det_obj)

    # Wingtip navigation lights & flush dorsal fuel filler cap
    extra_hw.append(cylinder("NavLightL", (-6.19, 0.25, 0.03), 0.022, 0.045, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (6.19, 0.25, 0.03), 0.022, 0.045, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("FuelCap", (0.0, -2.35, 1.06), 0.058, 0.014, exterior, mats["metal_hub"], axis=(0.0, 0.0, 1.0), vertices=16))

    # --- Consolidate Static Airframe & Hardware ---
    static_af = [wing_l, wing_r, tp_l, tp_r, fin_obj] + cowl_af
    join_meshes("ExteriorStatic", static_af, exterior)
    join_meshes("ExteriorHardware", well_hw + cowl_hw + extra_hw, exterior)

    # --- Razorback Canopy, Exterior Birdcage/Pilot Legacy & Fallback Cockpit ---
    build_razorback_canopy_and_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Articulated Main & Tail Undercarriage ---
    build_landing_gear(extracted, mats, exterior)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, 2.20, 0.05), exterior)

    # 3. Single 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K PBR maps
    ao_path = str(texture_dir / "p47b_camo_ao.png")
    if not fast:
        cache_dir = os.path.expanduser("~/.cache/iron-skies/p47b/skin_bake")
        os.makedirs(cache_dir, exist_ok=True)
        bake_atlas_ao(painted, ao_path, size=2048)
        shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
        bake_geometry_buffers(painted, cache_dir, size=4096)

        subprocess.run(
            [
                "python3",
                str(Path(__file__).resolve().parent / "build_p47b_skin.py"),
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

    for obj in collection_objects(exterior):
        if obj.type == "MESH" and (attr := obj.data.color_attributes.get("part_tag")):
            obj.data.color_attributes.remove(attr)

    # 5. Scene metadata, save .blend, and export LOD0 GLB
    scene = bpy.context.scene
    scene["aircraft_id"] = ID
    scene["display_name"] = "Republic P-47B Thunderbolt"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "P-47B-RE Razorback (56th FG / 61st FS HV-M 41-5938, early 1943, CC BY 4.0 manilov.ap base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    close_skin()  # spec 0119: nothing see-through where the game culls back faces
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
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
