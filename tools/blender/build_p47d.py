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

# Fuselage cutaway slice planes enclosing p47d-25_cockpit.glb (Y in [-1.24, +0.90])
FUSELAGE_CUT_FRONT_Y = 1.120
FUSELAGE_CUT_REAR_Y = -1.340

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

WINDSCREEN_FOOT_Y = 0.890
WINDSCREEN_BOW_Y = 0.580
CANOPY_REAR_Y = -1.240
SILL_Z = 0.088

# Cut-down P-47D-25-RE rear spine crown (Y descending aft from cockpit sill to fin root)
# Replaces the razorback turtledeck (+0.37 at Y=-1.26) with the authentic D-25 cut-down deck.
_CUTDOWN_SPINE = [
    (-1.05, 0.090, -0.140, 0.480),
    (-1.25, 0.080, -0.155, 0.470),
    (-1.60, 0.056, -0.185, 0.455),
    (-2.20, 0.008, -0.235, 0.425),
    (-2.85, -0.046, -0.285, 0.385),
    (-3.55, -0.104, -0.330, 0.330),
    (-4.20, -0.154, -0.365, 0.265),
    (-4.83, -0.191, -0.395, 0.195),
]

# Sleek elongated P-47D-25-RE teardrop bubble canopy profile (Y descending aft)
# Pilot eye is at (0.0, -0.06, +0.455) -> 24.5 cm clear headroom above eye, sleek taper aft.
_CANOPY_PROFILE_PTS = [
    # (y,     half_w, top_z,  sill_z)
    (0.890, 0.215, 0.145, 0.095),  # windscreen foot on forward deck
    (0.750, 0.310, 0.370, 0.088),  # mid armoured windscreen
    (0.580, 0.365, 0.578, 0.082),  # windscreen bow arch
    (0.400, 0.380, 0.654, 0.078),  # forward bubble rise
    (0.160, 0.386, 0.700, 0.074),  # bubble crown peak (ahead of pilot head)
    (-0.060, 0.384, 0.696, 0.070),  # above pilot eye datum (24.1 cm headroom)
    (-0.320, 0.372, 0.652, 0.067),  # aft of pilot head
    (-0.580, 0.346, 0.570, 0.065),  # mid-rear teardrop sweep
    (-0.840, 0.302, 0.445, 0.064),  # lower-rear teardrop sweep
    (-1.060, 0.236, 0.285, 0.066),  # rear taper into deck
    (-1.240, 0.135, 0.098, 0.070),  # aft teardrop tail meeting cut-down spine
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
    """Return (z_spine, z_shoulder, w_shoulder) for the cut-down rear deck."""
    return _interp_y_desc(_CUTDOWN_SPINE, y)  # type: ignore[return-value]


def canopy_station(y: float) -> tuple[float, float, float]:
    """Return (half_width, top_z, sill_z) of the P-47D-25-RE teardrop bubble canopy."""
    return _interp_y_desc(_CANOPY_PROFILE_PTS, y)  # type: ignore[return-value]


def canopy_ring(y: float, count: int = 49, exponent: float = 2.15) -> list[tuple[float, float, float]]:
    """Super-elliptical P-47D bubble canopy cross-section ring from +X to -X."""
    width, top, base = canopy_station(y)
    power = 2.0 / exponent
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

    # 1. Remove ALL razorback birdcage canopy frames & interior canopy wall faces in Y in [-1.20, +0.87]
    drop_razor = []
    for f in bm.faces:
        c = f.calc_center_median()
        # Razorback birdcage greenhouse above sill
        if -1.18 <= c.y <= 0.87 and abs(c.x) < 0.45 and c.z > 0.015:
            drop_razor.append(f)
        # Front windscreen arch frame rising above forward nose crown
        elif 0.20 <= c.y <= 0.90 and abs(c.x) < 0.44 and c.z > 0.085:
            drop_razor.append(f)
        # Any inner bulkhead/sill lips protruding inside the cockpit cutout
        elif -1.06 <= c.y <= 0.84 and abs(c.x) < 0.40 and c.z > -0.18:
            drop_razor.append(f)
    if drop_razor:
        bmesh.ops.delete(bm, geom=drop_razor, context="FACES")

    # Also remove any loose/isolated verts left behind
    loose_v = [v for v in bm.verts if not v.link_faces]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")

    # 2. Sculpt the P-47D-25-RE cut-down rear fuselage turtledeck (Y in [-4.83, -1.00]):
    #    Lowers the razorback dorsal ridge smoothly onto a broad convex rounded arch
    #    matching the real P-47D-25-RE cut-down spine, blending 100% seamlessly into
    #    the original fuselage at Y = -4.83 (fin root, NO dorsal fin fillet!).
    for v in bm.verts:
        p = v.co
        if -4.83 < p.y < -1.02:
            z_spine, z_sh, w_sh = cutdown_deck_params(p.y)
            if p.z > z_sh - 0.08:
                # Smooth fade weight near Y = -4.83 so fin root stays untouched
                t_fade = min(1.0, max(0.0, (p.y - (-4.83)) / 0.60))
                w_fade = t_fade * t_fade * (3.0 - 2.0 * t_fade)
                # Smooth vertical blend across shoulder so zero horizontal flank crease forms
                t_z = min(1.0, max(0.0, (p.z - (z_sh - 0.08)) / 0.12))
                w_z = t_z * t_z * (3.0 - 2.0 * t_z)
                u_x = min(1.0, abs(p.x) / max(0.05, w_sh))
                # Convex semi-elliptical cut-down deck crown
                z_dome = z_sh + (z_spine - z_sh) * ((max(0.0, 1.0 - u_x * u_x)) ** 0.52)
                if p.z > z_dome:
                    w_eff = w_fade * w_z
                    p.z = p.z * (1.0 - w_eff) + z_dome * w_eff
        # Smooth forward crown right ahead of windscreen foot so it never blocks pilot view
        if 0.82 <= p.y <= 1.35 and p.z > 0.08:
            t_f = max(0.0, min(1.0, (1.35 - p.y) / 0.53))
            z_cap = 0.118 - 0.014 * t_f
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
    bmesh.ops.recalc_face_normals(bm3, faces=bm3.faces)
    bm3.to_mesh(raw_obj.data)
    bm3.free()
    raw_obj.data.update()

    # 5. Build seamless flush upper-deck collar: CowlUpperBridge (Y in [0.85, 1.15]),
    #    SillSkirt_L/R (Y in [-1.14, 0.89]) and RearDeckBridge (Y in [-1.36, -1.12])
    bvh_fus = make_bvh([raw_obj])

    def flank_xz(side_s: float, y_q: float) -> tuple[float, float]:
        cw = cut_half_width(y_q)
        # Cast downward slightly outboard of the cut opening to find exact hull skin edge
        for dx in (0.04, 0.09, 0.14, 0.20):
            hit, _, _, _ = bvh_fus.ray_cast(Vector((side_s * (cw + dx), y_q, 0.80)), Vector((0.0, 0.0, -1.0)), 1.6)
            if hit is not None and hit.z > -0.35:
                return hit.x, hit.z
        loc, _, _, _ = bvh_fus.find_nearest(Vector((side_s * (cw + 0.08), y_q, 0.02)), 0.45)
        if loc is not None:
            return loc.x, loc.z
        return side_s * (cw + 0.12), -0.02

    def top_z_at(x_q: float, y_q: float, fallback: float) -> float:
        hit, _, _, _ = bvh_fus.ray_cast(Vector((x_q, y_q, 0.80)), Vector((0.0, 0.0, -1.0)), 1.6)
        if hit is not None and hit.z > -0.35:
            return hit.z
        return fallback

    skirt_parts: list[bpy.types.Object] = []

    # Forward upper deck bridge seamlessly blending windscreen foot (Y=0.78) into forward fuselage (Y=1.18)
    cowl_rings = []
    for k in range(6):
        tc = k / 5.0
        yk = 0.78 + (1.16 - 0.78) * tc
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        z_top_nom = 0.100 + 0.015 * tc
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
        for k in range(19):
            yk = CANOPY_REAR_Y + (WINDSCREEN_FOOT_Y - CANOPY_REAR_Y) * k / 18.0
            wk, _, zk_sill = canopy_station(yk)
            x_in = side * max(0.130, wk - 0.018)
            x_out, z_out = flank_xz(side, min(max(yk, -1.12), 0.86))
            # Ensure outer edge stays smoothly outboard of inner edge
            if abs(x_out) < abs(x_in) + 0.04:
                x_out = side * (abs(x_in) + 0.14)
                z_out = top_z_at(x_out, yk, zk_sill - 0.08)
            # 4-point convex curved shoulder from canopy rail out to fuselage flank
            row = []
            for j in range(4):
                u = j / 3.0
                xj = x_in + (x_out - x_in) * u
                # Gentle convex crown so the shoulder looks rolled, not flat
                zj = zk_sill * (1.0 - u) + (z_out - 0.002) * u + 0.016 * math.sin(math.pi * u)
                row.append((xj, yk, zj))
            s_rings.append(row)
        sv = [v for r in s_rings for v in r]
        sf = []
        for i in range(len(s_rings) - 1):
            for j in range(3):
                q = (i * 4 + j, (i + 1) * 4 + j, (i + 1) * 4 + j + 1, i * 4 + j + 1)
                sf.append(q if side < 0 else q[::-1])
        skirt_parts.append(mesh_object(f"SillSkirt_{side:+.0f}", sv, sf, exterior, mats["airframe"], smooth=True))

    # Seamless rear turtledeck bridge connecting canopy tail (Y=-1.22) onto the cut-down rear spine (Y=-1.56)
    rear_rings = []
    for k in range(6):
        tr = k / 5.0
        yk = (CANOPY_REAR_Y + 0.02) - 0.34 * tr
        z_sp, z_sh, _ = cutdown_deck_params(yk)
        xl, zl = flank_xz(-1.0, yk)
        xr, zr = flank_xz(1.0, yk)
        ring = []
        for j in range(13):
            u = -1.0 + 2.0 * j / 12.0
            x_j = xl + (xr - xl) * (j / 12.0)
            z_edge = (zl if u < 0 else zr) - 0.002
            z_nom = z_edge + (z_sp - z_edge) * ((max(0.0, 1.0 - u * u)) ** 0.56)
            if k >= 3:
                z_raw = top_z_at(x_j, yk, z_nom)
                blend = 1.0 if k == 5 else (0.65 if k == 4 else 0.35)
                z_j = z_nom * (1.0 - blend) + z_raw * blend
            else:
                z_j = z_nom
            ring.append((x_j, yk, z_j))
        rear_rings.append(ring)
    r_verts = [v for r in rear_rings for v in r]
    r_faces = [
        (i * 13 + j, i * 13 + j + 1, (i + 1) * 13 + j + 1, (i + 1) * 13 + j)
        for i in range(len(rear_rings) - 1) for j in range(12)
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
    fv, ff = merge_shape_list(shapes["Circle10"])
    fin_obj = build_mesh_obj(
        "Fin", fv, ff, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.45, split_angle_deg=34.0,
    )
    set_part_tag(fin_obj, 4)
    af_static.append(fin_obj)

    rv, rf = merge_shape_list(shapes["Object01"])
    rud_obj = build_mesh_obj(
        "RudderSurface", rv, rf, exterior, mats["airframe"],
        subsurf_levels=1, crease_angle_deg=35.0, decimate_ratio=0.45, split_angle_deg=34.0,
    )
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
    """Build authentic P-47D-25-RE flat armoured windscreen (`Canopy`), blown teardrop
    bubble hood (`CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`), and exterior
    pilot/tub (`CanopyFrameLegacy`, auto-hidden in hero cockpit view).
    """
    count = 49
    bow_ring = canopy_ring(WINDSCREEN_BOW_Y, count=count)
    front_ring = canopy_ring(WINDSCREEN_FOOT_Y, count=count)

    def _near_x(ring, x_target):
        return min(ring, key=lambda p: abs(p[0] - x_target))

    # Flat armoured front windscreen pane corners
    fl = _near_x(front_ring, -0.155)
    fr = _near_x(front_ring, +0.155)
    bl = _near_x(bow_ring, -0.148)
    br = _near_x(bow_ring, +0.148)

    wind_verts = [fl, fr, br, bl]
    wind_faces = [(0, 1, 2, 3)]

    # Seal curved eyebrow crescent between flat pane top edge (bl..br) and bow_ring arch so hull is 100% watertight
    bow_top_arc = [p for p in bow_ring if bl[0] - 1e-4 <= p[0] <= br[0] + 1e-4]
    bow_top_arc.sort(key=lambda p: p[0])  # left (-X) to right (+X)
    if len(bow_top_arc) >= 3:
        arc_base = len(wind_verts)
        wind_verts.extend(bow_top_arc)
        # Stitch straight chord (bl -> br) up to bow_top_arc
        mid_chord_idx = len(wind_verts)
        wind_verts.append((0.5 * (bl[0] + br[0]), 0.5 * (bl[1] + br[1]), 0.5 * (bl[2] + br[2])))
        for i in range(len(bow_top_arc) - 1):
            wind_faces.append((mid_chord_idx, arc_base + i + 1, arc_base + i))
        wind_faces.append((3, mid_chord_idx, arc_base))
        wind_faces.append((mid_chord_idx, 2, arc_base + len(bow_top_arc) - 1))

    # Seal lower front apron under windscreen foot (fl..fr down 4 cm into forward deck)
    apron_base = len(wind_verts)
    wind_verts.extend([(fl[0], fl[1], fl[2] - 0.045), (fr[0], fr[1], fr[2] - 0.045)])
    wind_faces.append((0, apron_base, apron_base + 1, 1))

    # Curved side quarter panes between front windscreen foot and bow arch
    for s in (-1.0, 1.0):
        top_pt = Vector(br if s > 0 else bl)
        foot_pt = Vector(fr if s > 0 else fl)
        ribs = []
        for k in range(13):
            t = k / 12.0
            y_k = foot_pt.y + (top_pt.y - foot_pt.y) * t
            w_k, c_k, b_k = canopy_station(y_k)
            edge_x = foot_pt.x + (top_pt.x - foot_pt.x) * t
            shoulder = math.acos(min(1.0, (abs(edge_x) / max(0.05, w_k)) ** (2.15 / 2.0)))
            start = shoulder if s > 0 else math.pi - shoulder
            end = 0.0 if s > 0 else math.pi
            power = 2.0 / 2.15
            row = []
            for i in range(17):
                ang = start + (end - start) * i / 16.0
                row.append((
                    w_k * math.copysign(abs(math.cos(ang)) ** power, math.cos(ang)),
                    y_k,
                    b_k + (c_k - b_k) * (abs(math.sin(ang)) ** power),
                ))
            ribs.append(row)
        base_idx = len(wind_verts)
        nr, nc = len(ribs), len(ribs[0])
        for row in ribs:
            wind_verts.extend(row)
        for i in range(nr - 1):
            for j in range(nc - 1):
                q = (base_idx + i * nc + j, base_idx + i * nc + j + 1,
                     base_idx + (i + 1) * nc + j + 1, base_idx + (i + 1) * nc + j)
                wind_faces.append(q if s > 0 else q[::-1])

    canopy_obj = mesh_object("Canopy", wind_verts, wind_faces, exterior, mats["glass"], smooth=True, split_angle_deg=44.0)

    # Windscreen structural framing (parented to Canopy -> auto-hidden in cockpit view!)
    wf_parts = []
    wf_corners = [fl, fr, br, bl]
    for i in range(4):
        wf_parts.append(cylinder_between(
            f"WindArmourFrame_{i}", wf_corners[i], wf_corners[(i + 1) % 4],
            0.015, exterior, mats["airframe"], vertices=10,
        ))
    for s in (-1.0, 1.0):
        foot_pt = fr if s > 0 else fl
        sill_bow = bow_ring[0] if s > 0 else bow_ring[-1]
        sh_pt = br if s > 0 else bl
        wf_parts.append(cylinder_between(f"WindQuarterSill_{s:+.0f}", foot_pt, sill_bow, 0.015, exterior, mats["airframe"], vertices=10))
        wf_parts.append(cylinder_between(f"WindQuarterArch_{s:+.0f}", sill_bow, sh_pt, 0.014, exterior, mats["airframe"], vertices=10))
    # Rear-view mirror blister on top of windscreen bow
    _, bow_top, _ = canopy_station(WINDSCREEN_BOW_Y)
    wf_parts.append(box(
        "WindscreenMirror", (0.0, WINDSCREEN_BOW_Y - 0.01, bow_top + 0.012),
        (0.095, 0.048, 0.034), exterior, mats["airframe"], rotation=(math.radians(-10.0), 0.0, 0.0),
    ))
    wind_frame = join_meshes("WindscreenFrame", wf_parts, exterior)
    set_part_tag(wind_frame, 4)
    repivot_and_parent(wind_frame, Vector((0.0, 0.0, 0.0)), canopy_obj)

    # 2. Sleek Blown Teardrop Bubble Canopy (`CanopyHood` parented to `Canopy`)
    hood_pivot = Vector((0.0, WINDSCREEN_BOW_Y, 0.085))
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
        clean_tube("HoodFrontBow", canopy_ring(WINDSCREEN_BOW_Y, count=33), 0.015, exterior, mats["airframe"], resolution=1),
        clean_tube("HoodRearRim", canopy_ring(CANOPY_REAR_Y, count=21), 0.014, exterior, mats["airframe"], resolution=1),
    ]
    for s in (-1.0, 1.0):
        idx = 0 if s > 0 else -1
        pts = [r[idx] for r in hood_rings]
        hf_parts.append(clean_tube(f"HoodSlideRail_{s:+.0f}", pts, 0.016, exterior, mats["airframe"], resolution=1))
    # Rear solid metal teardrop tail cap blending hood smoothly into cut-down rear deck
    r0 = canopy_ring(CANOPY_REAR_Y + 0.02, count=21)
    r1 = [(x * 0.55, CANOPY_REAR_Y - 0.14, min(z, 0.080)) for x, _, z in r0]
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
        box("ExtTubFloor", (0.0, -0.08, -0.34), (0.64, 1.56, 0.04), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.33, -0.08, -0.14), (0.04, 1.52, 0.42), exterior, mats["interior"]),
        box("ExtTubWallR", (0.33, -0.08, -0.14), (0.04, 1.52, 0.42), exterior, mats["interior"]),
        box("ExtRearDeck", (0.0, -0.78, -0.06), (0.54, 0.46, 0.05), exterior, mats["interior"]),
        box("ExtRadioBox", (0.0, -0.84, 0.04), (0.34, 0.24, 0.16), exterior, mats["cockpit_dark"]),
    ])
    parts_by_mat["ExtCockpitDark"].extend([
        box("ExtGlareShield", (0.0, 0.65, 0.14), (0.50, 0.30, 0.05), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
        box("ExtInstPanel", (0.0, 0.56, -0.02), (0.48, 0.06, 0.32), exterior, mats["cockpit_dark"]),
        box("ExtGunsightBase", (0.0, 0.54, 0.21), (0.11, 0.14, 0.07), exterior, mats["cockpit_dark"]),
        box("ExtGunsightShade", (0.0, 0.50, 0.32), (0.13, 0.06, 0.016), exterior, mats["cockpit_dark"]),
        # Sloped rear seat armour plate & pylon behind pilot's shoulders/head
        box("ExtSeatArmour", (0.0, -0.46, 0.12), (0.40, 0.04, 0.48), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-12.0), 0.0, 0.0)),
        box("ExtHeadArmour", (0.0, -0.52, 0.39), (0.26, 0.032, 0.24), exterior, mats["cockpit_dark"],
            rotation=(math.radians(-10.0), 0.0, 0.0)),
    ])
    parts_by_mat["ExtCockpitMetal"].append(
        box("ExtGunsightMount", (0.0, 0.53, 0.25), (0.036, 0.04, 0.06), exterior, mats["metal_strut"])
    )
    parts_by_mat["ExtGunsightGlass"].append(
        box("ExtGunsightGlass", (0.0, 0.52, 0.29), (0.11, 0.008, 0.095), exterior, mats["glass_clear"],
            rotation=(math.radians(-42.0), 0.0, 0.0))
    )
    parts_by_mat["ExtCockpitLeather"].append(
        box("ExtHeadrestPad", (0.0, -0.47, 0.41), (0.15, 0.070, 0.105), exterior, mats["leather"])
    )

    # Seated 1944 USAAF 9th AF Fighter Pilot (head/eyes centered around Y=-0.18, Z=+0.45 inside bubble!)
    py = -0.20
    sz = -0.04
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
        box("FallbackFloor", (0.0, -0.05, -0.35), (0.64, 1.45, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, 0.62, 0.12), (0.50, 0.05, 0.36), cockpit, mats["cockpit_dark"],
            rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -0.35, -0.05), (0.38, 0.34, 0.38), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.10
        z = 0.22 - (idx // 4) * 0.11
        n_obj = gauge_needle(name, (x, 0.59, z), 0.036, cockpit, mats["needle"])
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

    # 4. Dorsal VHF blade radio mast mounted cleanly onto the cut-down rear spine (Y = -1.95)
    mast_y = -1.95
    _, mast_base_z = _surface_z(fuse_bvh, 0.0, mast_y, z_hi_fb=0.02)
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

    # 5. Flush Machined Spine Fuel Filler Caps on cut-down rear deck (Y = -1.55, -2.35)
    for y_cap, rad in ((-1.55, 0.064), (-2.35, 0.050)):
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
