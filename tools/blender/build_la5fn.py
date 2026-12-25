"""Build the photoreal Lavochkin La-5FN exterior from the CC BY 4.0 manilov.ap base mesh.

Reproducible pipeline (3D-model driven — zero third-party textures shipped):
  1. Imports the CC BY 4.0 Lavochkin La-5 base mesh by `manilov.ap`
     (`art/reference-models/la5-manilov/la5.glb`, Sketchfab
     `c57d2bcc90bc4184aaebf8d009122a87`), immediately strips ALL 32 third-party
     materials, 21 embedded JPEGs, the `pilot` Poser placeholder, and the
     inward-facing double-walled canopy copy (`KAB_M02`), and aligns from
     `LA5.WRL.cleaner.materialmerger.gles` into the Iron Skies Blender frame
     (+Y nose, +X starboard, +Z up, origin at physical CoG):
       - Wingspan = 9.800 m (published Lavochkin La-5FN)
       - Length   = 8.670 m (published Lavochkin La-5FN)
       - Thrust line Z = 0.000 m, Propeller hub Y = +2.440 m, Spinner tip Y = +2.793 m
       - Propeller diameter = 3.100 m (3-blade VISh-105V)
       - Main gear ground contacts: Blender (±1.380, +0.593, -1.746), R = 0.321 m
       - Tail gear ground contact:  Blender ( 0.000, -4.668, -0.496), R = 0.152 m
       - 2x 20 mm ShVAK synchronized cowl cannon muzzles at Blender (±0.260, +1.926, +0.526)
       - Hero cockpit eye datum: Blender (0.000, -1.160, +0.785)
  2. Preserves and refines authentic Lavochkin La-5FN geometry:
     - Fuselage skin, exhaust flaps, fin fillet and canopy come from `la5fn_refine.py`
       (spec 0118, LA1 to LA5): the donor's own spine and channel, no decimation
     - Cut-down rear fuselage spine with all-round vision teardrop sliding canopy
       (`Canopy` fixed flat armoured windscreen + quarter-panes, `WindscreenFrame`,
       sliding `CanopyHood` -> `CanopyHoodGlass` + `CanopyHoodFrame`, fixed
       `RearCanopyGlass` + `RearCanopyFrame`, and `CanopyFrameLegacy` with VVS pilot)
     - Shvetsov ASh-82FN 14-cylinder twin-row radial engine behind the 32 front
       cowling cooling shutters, dorsal supercharger intake scoop with recessed
       dark throat, one hinged exhaust flap with eight pipes per side, chin oil
       cooler with recessed honeycomb core
       and exit flap, 2x 20 mm ShVAK upper cowling cannons & breech fairings
     - Exact plane-bisected control surfaces via `hinged_surface.py:rebuild_trailing_surface`
       (`AileronL/R`, `FlapL/R`, `ElevatorL/R`) with circular hinge noses, sealed
       wing/stabilizer coves, and zero-pivot straight hinge axes (`Pivot = Vec3F.Zero`),
       plus vertical sternpost-bisected `Rudder` with cylindrical hinge nose
     - Carved A-14 grey-green main wheel wells (ribs, retract jacks, brass lines)
       and articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R`
       and `GearTail`/`GearWheelTail`
     - Dorsal radio mast, fin post, antenna wires + insulators, starboard wing pitot
  3. Packs all `airframe` surfaces into a single 4K non-overlapping UV atlas
     (`UVMap`), bakes 2K Cycles AO and 4K world geometry buffers (`pos.npy`,
     `nrm.npy`, `tag.npy`), and synthesizes 100% original 4K PBR maps
     (`la5fn_paint_albedo.png`, `la5fn_camo_normal.png`, `la5fn_camo_orm.png`,
     `la5fn_camo_ao.png`) via `build_la5fn_skin.py` (Protected ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_la5fn.py

Fast geometry-only test (no bakes, writes only to ~/.cache/iron-skies/vvs/la5fn/):
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/build_la5fn.py -- --fast --shots "side:270,3,11,0,0,0"

Outputs:
    game/assets/aircraft/la5fn/model/la5fn_lod0.glb
    art/aircraft/la5fn/la5fn.blend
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
from aircraft_paint import (  # noqa: E402
    atlas_unwrap,
    bake_atlas_ao,
    textured_objects,
)
from hinged_surface import godot_axis, rebuild_trailing_surface  # noqa: E402
from la5fn_refine import (  # noqa: E402,F401  (canopy names are re-exported to the cockpit builder)
    ARMOUR_HW_BOT,
    ARMOUR_HW_TOP,
    ARMOUR_Y_BOT,
    ARMOUR_Y_TOP,
    ARMOUR_Z_BOT,
    ARMOUR_Z_TOP,
    CANOPY_BOW_Y,
    CANOPY_FOOT_Y,
    CANOPY_MID_ARCH_Y,
    CANOPY_REAR_Y,
    CANOPY_SLIDE_REAR_Y,
    SPINE_Z,
    build_fuselage,
    build_glazing,
    canopy_ring,
    exhaust_group,
    interp_canopy,
    preview,
    rudder_nose,
    seat_fin,
    smooth_skin,
)
from vvs_refine import SCRATCH, parse_args  # noqa: E402

# ---------------------------------------------------------------------------
# Authoritative Lavochkin La-5FN Dimensions & Frame Constants
# ---------------------------------------------------------------------------

ID = "la5fn"
SPAN = 9.800
LENGTH = 8.670

# Exact alignment from W2IS-aligned la5.glb into Iron Skies Blender frame:
#   Raw W2IS span = 9.8995 m -> 9.800 m
#   Raw W2IS trimmed length (spinner tip +4.1975 + 0.010 cap to tail light -4.5172 = 8.7247 m) -> 8.670 m
SCALE_X = SPAN / 9.8995
SCALE_Y = LENGTH / 8.715
SCALE_Z = 0.990
SHIFT_Y = -1.400 * SCALE_Y
SHIFT_Z = -1.8718 * SCALE_Z

SPINNER_TIP_Y = 2.793
PROP_Y = 2.440
THRUST_Z = 0.000
PROP_RADIUS = 1.550  # 3.100 m 3-blade VISh-105V constant-speed propeller

# Fuselage slice planes cleanly enclosing the open cockpit bay (`FuselageCenter`) while
# keeping the forward cowling & outer nose shoulders beside the windscreen (`y >= -0.700`,
# windscreen main bow) intact on `FuselageFront` so hero cockpit view sees unbroken nose
# cowling right down to the windscreen sills.
FUSELAGE_CUT_FRONT_Y = -0.700
FUSELAGE_CUT_REAR_Y = -2.300

# Exact landing gear contacts matching aircraft.json (Z_bot = -1.746 main, -0.496 tail)
MAIN_WHEEL_POS = (1.380, 0.593, -1.425)  # R = 0.321 m -> bottom Z = -1.7460 m
MAIN_WHEEL_RADIUS = 0.321
MAIN_WHEEL_WIDTH = 0.215
TAIL_WHEEL_POS = (0.000, -4.668, -0.344)  # R = 0.152 m -> bottom Z = -0.4960 m
TAIL_WHEEL_RADIUS = 0.152
TAIL_WHEEL_WIDTH = 0.102

# Hero La-5FN cockpit pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
PILOT_EYE_BLENDER = (0.000, -1.160, 0.785)

# Exact 2x 20 mm ShVAK synchronized cowl cannon muzzle coordinates (starboard; port is -X)
GUN_MUZZLE_STBD = (0.260, 1.926, 0.526)

# Canopy envelope and armoured pane: `la5fn_refine.py`, shared with `build_la5fn_cockpit.py`.
_interp_canopy = interp_canopy


# ---------------------------------------------------------------------------
# GLB Mesh Extractor (reads manilov.ap la5.glb, strips all materials & pilot)
# ---------------------------------------------------------------------------


def extract_manilov_meshes(glb_path: Path) -> dict[str, dict]:
    """Import la5.glb, extract aligned raw (verts, faces) per mesh, strip materials/pilot/KAB_M02."""
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(glb_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Failed to import {glb_path}: {res}")

    gles = bpy.data.objects.get("LA5.WRL.cleaner.materialmerger.gles")
    if gles is None:
        raise RuntimeError("Missing LA5.WRL.cleaner.materialmerger.gles in la5.glb")
    w2is = Matrix.Rotation(math.pi, 4, "Z") @ gles.matrix_world.inverted()

    # Strip Poser pilot placeholder (`pilot`) and double-walled canopy (`KAB_M01`, `KAB_M02`)
    strip_objs: set[bpy.types.Object] = set()
    for strip_name in ("pilot", "KAB_M01", "KAB_M02"):
        root_o = bpy.data.objects.get(strip_name)
        if root_o is not None:
            strip_objs.add(root_o)
            strip_objs.update(root_o.children_recursive)

    def to_la5(v_world: Vector) -> Vector:
        p = w2is @ v_world
        return Vector((p.x * SCALE_X, p.y * SCALE_Y + SHIFT_Y, p.z * SCALE_Z + SHIFT_Z))

    # Group ancestor sets for cowl shutters (`Group08`) and exhaust banks (`Group05`, `Group06`)
    def group_members(gname: str) -> set[bpy.types.Object]:
        g = bpy.data.objects.get(gname)
        return set(g.children_recursive) if g is not None else set()

    g05_set = group_members("Group05")
    g06_set = group_members("Group06")
    g08_set = group_members("Group08")

    extracted: dict[str, dict] = {}
    exhaust_l, exhaust_r, shutters = [], [], []

    for obj in bpy.data.objects:
        if obj.type != "MESH" or obj in strip_objs:
            continue
        mw = obj.matrix_world
        verts = [to_la5(mw @ v.co) for v in obj.data.vertices]
        faces = [tuple(p.vertices) for p in obj.data.polygons if len(p.vertices) >= 3]
        if not verts or not faces:
            continue
        entry = {"name": obj.name, "verts": verts, "faces": faces}
        if obj in g05_set:
            exhaust_l.append(entry)
        elif obj in g06_set:
            exhaust_r.append(entry)
        elif obj in g08_set:
            shutters.append(entry)
        else:
            extracted[obj.name] = entry

    extracted["__EXHAUST_L__"] = {"parts": exhaust_l}
    extracted["__EXHAUST_R__"] = {"parts": exhaust_r}
    extracted["__COWL_SHUTTERS__"] = {"parts": shutters}
    return extracted


# ---------------------------------------------------------------------------
# Mesh / Hierarchy Helpers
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
    world = child.matrix_world.copy()
    child.parent = parent
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    child.matrix_world = world
    bpy.context.view_layer.update()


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


def _surface_z(bvh: BVHTree, x: float, y: float, z_lo_fb: float = -0.56, z_hi_fb: float = -0.22) -> tuple[float, float]:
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
    verts_local = [Vector(v) - pivot for v in verts] if pivot is not None else [Vector(v) for v in verts]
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


# ---------------------------------------------------------------------------
# Original Iron Skies Materials (Protected ADR-0015 — zero third-party textures)
# ---------------------------------------------------------------------------


def create_materials(texture_dir: str) -> dict[str, bpy.types.Material]:
    paint_path = os.path.join(texture_dir, "la5fn_paint_albedo.png")
    normal_path = os.path.join(texture_dir, "la5fn_camo_normal.png")
    orm_path = os.path.join(texture_dir, "la5fn_camo_orm.png")

    for path, rgba in (
        (paint_path, [0.18, 0.20, 0.22, 1.0]),
        (normal_path, [0.5, 0.5, 1.0, 1.0]),
        (orm_path, [1.0, 0.54, 0.04, 1.0]),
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
        "engine_grey": material("engine_grey", (0.20, 0.22, 0.24), roughness=0.45, metallic=0.62),
        "engine_iron": material("engine_iron", (0.048, 0.050, 0.054), roughness=0.58, metallic=0.72),
        "hot_steel": material("hot_steel", (0.115, 0.075, 0.062), roughness=0.46, metallic=0.82),
        "exhaust_bore": material("exhaust_bore", (0.008, 0.008, 0.009), roughness=0.95, metallic=0.0),
        "gun_metal": material("gun_metal", (0.050, 0.053, 0.058), roughness=0.35, metallic=0.84),
        "prop_blade": material("prop_blade", (0.022, 0.024, 0.025), roughness=0.38, metallic=0.14),
        "prop_tip": material("prop_tip", (0.58, 0.60, 0.62), roughness=0.34, metallic=0.72),
        "metal_strut": material("metal_strut", (0.20, 0.24, 0.26), roughness=0.44, metallic=0.55),  # Soviet A-14/AMT-7 gear struts
        "metal_hub": material("metal_hub", (0.12, 0.20, 0.12), roughness=0.48, metallic=0.32),      # VVS green painted wheel hubs
        "chrome": material("chrome", (0.78, 0.80, 0.82), roughness=0.12, metallic=0.96),
        "tyre": material("tyre", (0.028, 0.027, 0.027), roughness=0.88, metallic=0.0),
        "wheel_well": material("wheel_well", (0.14, 0.17, 0.18), roughness=0.66, metallic=0.14, double_sided=True),  # VVS A-14 steel grey
        "wheel_well_rib": material("wheel_well_rib", (0.18, 0.21, 0.22), roughness=0.56, metallic=0.28, double_sided=True),
        "hydraulic_brass": material("hydraulic_brass", (0.38, 0.22, 0.075), roughness=0.36, metallic=0.80),
        "dark": material("dark", (0.028, 0.030, 0.032), roughness=0.68, metallic=0.20),
        "frame_amt11": material("frame_amt11", (0.135, 0.165, 0.192), roughness=0.54, metallic=0.08),
        "glass": material("glass", (0.52, 0.64, 0.66), roughness=0.04, metallic=0.04, alpha=0.15, double_sided=False),
        "armour_glass": material("armour_glass", (0.16, 0.36, 0.28), roughness=0.06, metallic=0.04, alpha=0.26, double_sided=True),
        "port_lens": material("port_lens", (0.45, 0.014, 0.010), roughness=0.12, metallic=0.15),
        "starboard_lens": material("starboard_lens", (0.012, 0.30, 0.095), roughness=0.12, metallic=0.15),
        "tail_lens": material("tail_lens", (0.85, 0.84, 0.78), roughness=0.12, metallic=0.10),
        "interior": material("interior", (0.11, 0.135, 0.145), roughness=0.72, metallic=0.08),  # VVS A-14 Steel Grey cockpit
        "cockpit_dark": material("cockpit_dark", (0.020, 0.021, 0.022), roughness=0.76, metallic=0.08),
        "leather": material("leather", (0.068, 0.030, 0.016), roughness=0.64, metallic=0.02),
        "pilot_tunic": material("pilot_tunic", (0.075, 0.082, 0.048), roughness=0.78, metallic=0.0),  # VVS khaki flight tunic
        "pilot_skin": material("pilot_skin", (0.42, 0.27, 0.20), roughness=0.62, metallic=0.0),
        "needle": material("needle", (0.82, 0.82, 0.76), roughness=0.45, metallic=0.10),
    }


# ---------------------------------------------------------------------------
# Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`)
# ---------------------------------------------------------------------------


def build_and_slice_fuselage(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[list[bpy.types.Object], BVHTree, bpy.types.Object, list[bpy.types.Object]]:
    """Donor skin with its own spine (`la5fn_refine.build_fuselage`), scoop, cooler, blisters and exhaust flaps."""
    skirt_parts: list[bpy.types.Object] = []
    # Join dorsal supercharger intake scoop (`Line_G12` — extended forward cleanly to cowl lip Y=+2.29
    # matching authentic La-5FN vs earlier La-5F!), chin oil cooler (`Line__II07`, `Box01`),
    # and twin ShVAK breech blisters (`Sphere03`, `Sphere04`) into intact fuselage BEFORE slicing!
    for nm, tag_nm in (
        ("Line_G12-FACES.001", "DorsalScoop"),
        ("Line__II07-FACES.001", "ChinCooler"),
        ("Box01-FACES.001", "CoolerExitFlap"),
        ("Sphere03-FACES.001", "GunFairingR"),
        ("Sphere04-FACES.001", "GunFairingL"),
    ):
        if nm in extracted:
            sh = extracted[nm]
            verts_use = sh["verts"]
            if nm == "Line_G12-FACES.001":
                # Stretch forward lip cleanly to Y = +2.29 (flush with cowling front ring, iconic La-5FN!)
                y_min_sc = min(v.y for v in verts_use)
                y_max_sc = max(v.y for v in verts_use)
                verts_use = [
                    Vector((
                        v.x,
                        y_min_sc + (v.y - y_min_sc) * ((2.290 - y_min_sc) / max(0.1, y_max_sc - y_min_sc)),
                        v.z,
                    ))
                    for v in verts_use
                ]
            skirt_parts.append(build_mesh_obj(
                tag_nm, verts_use, sh["faces"], exterior, mats["airframe"],
                subsurf_levels=1 if nm.startswith("Line_") else 0,
                crease_angle_deg=34.0,
                decimate_ratio=0.75 if nm.startswith("Line_") else None,
                split_angle_deg=180.0,
            ))

    parts, surface = build_fuselage(
        extracted["Line_R01-FACES.001"], skirt_parts, mats, (FUSELAGE_CUT_FRONT_Y, FUSELAGE_CUT_REAR_Y),
        build_mesh_obj, join_meshes, set_part_tag, exterior,
    )
    flap, pipes = exhaust_group(surface, mats, set_part_tag)
    return parts, surface, flap, pipes


# ---------------------------------------------------------------------------
# Vertical Fin & Rudder (Exact Vertical Sternpost Bisection + Hinge Nose)
# ---------------------------------------------------------------------------


def build_fin_and_rudder(
    extracted: dict[str, dict],
    surface: BVHTree,
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """Subdivide `Circle14`, bisect cleanly along straight vertical sternpost Y=-5.120."""
    hinge_y = -5.120
    src = extracted["Circle14-FACES.001"]
    fin_full = build_mesh_obj(
        "FinFullTmp", src["verts"], src["faces"], exterior, mats["airframe"], split_angle_deg=180.0,
    )
    seat_fin(fin_full, surface)
    smooth_skin(fin_full)

    def _split_part(name: str, keep_aft: bool) -> bpy.types.Object:
        dup = fin_full.copy()
        dup.data = fin_full.data.copy()
        dup.name = name
        exterior.objects.link(dup)
        bm = bmesh.new()
        bm.from_mesh(dup.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
            plane_co=(0.0, hinge_y, 0.0),
            plane_no=(0.0, 1.0, 0.0),
        )
        drop = [f for f in bm.faces if (f.calc_center_median().y < hinge_y) != keep_aft]
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        # Cap cut boundary along Y = hinge_y
        cut_edges = [
            e for e in bm.edges
            if e.is_boundary
            and abs(e.verts[0].co.y - hinge_y) < 0.005
            and abs(e.verts[1].co.y - hinge_y) < 0.005
        ]
        if len(cut_edges) >= 3:
            bmesh.ops.contextual_create(bm, geom=cut_edges)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        bm.to_mesh(dup.data)
        bm.free()
        dup.data.update()
        bpy.ops.object.select_all(action="DESELECT")
        dup.select_set(True)
        bpy.context.view_layer.objects.active = dup
        es = dup.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        return dup

    fin_obj = _split_part("Fin", keep_aft=False)
    rud_surf = _split_part("RudderSurface", keep_aft=True)
    bpy.data.objects.remove(fin_full, do_unlink=True)

    # Add smooth cylindrical hinge-nose fairing on Rudder so deflecting ±25° never opens a slit
    rud_nose = rudder_nose(rud_surf, hinge_y, mats["airframe"])
    rud_surf = join_meshes("RudderSurface", [rud_surf, rud_nose], exterior)
    set_part_tag(fin_obj, 4)
    set_part_tag(rud_surf, 2)

    rud_pivot = Vector((0.0, hinge_y, 0.780))
    rud_empty = empty("Rudder", rud_pivot, exterior)
    repivot_and_parent(rud_surf, rud_pivot, rud_empty)

    # Attach tail navigation light (`Cylinder03`) to `Rudder`
    tail_light_parts = []
    for nm, mkey in (("Cylinder03-FACES.003", "metal_strut"), ("Cylinder03-FACES.001", "tail_lens")):
        if nm in extracted:
            sh = extracted[nm]
            tail_light_parts.append(build_mesh_obj(
                f"TailLight_{nm.split('.')[-1]}", sh["verts"], sh["faces"],
                exterior, mats[mkey], split_angle_deg=44.0,
            ))
    if tail_light_parts:
        tl = join_meshes("NavLightTail", tail_light_parts, exterior)
        repivot_and_parent(tl, rud_pivot, rud_empty)

    return fin_obj, rud_empty


# ---------------------------------------------------------------------------
# Carved A-14 Steel-Grey Main Wheel Wells
# ---------------------------------------------------------------------------


def build_wheel_wells(
    wings: list[bpy.types.Object],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    """Build recessed Soviet A-14 steel-grey main wheel bays + strut troughs under inner wings."""
    well_hw: list[bpy.types.Object] = []
    bvh_w = make_bvh(wings)

    for sign, sfx in ((-1.0, "L"), (1.0, "R")):
        # La-5FN inward-retracting main wheels nest at |X|=0.78, Y=0.45, R=0.33 m
        cx, cy, rad = sign * 0.78, 0.45, 0.33
        zlo_c, zhi_c = _surface_z(bvh_w, cx, cy, -0.58, -0.23)
        bay_roof_z = min(zhi_c - 0.028, zlo_c + 0.14)

        n_seg = 22
        liner_verts, liner_faces, roof_verts = [], [], []
        for i in range(n_seg):
            ang = math.tau * i / n_seg
            px = cx + rad * math.cos(ang)
            py = cy + rad * math.sin(ang)
            zlo, zhi = _surface_z(bvh_w, px, py, -0.58, -0.23)
            z_bot = zlo + 0.004
            z_top = min(zhi - 0.028, max(z_bot + 0.022, zlo + 0.13))
            liner_verts.append((px, py, z_bot))
            liner_verts.append((px, py, z_top))
            roof_verts.append((px, py, z_top))

        for i in range(n_seg):
            ni = (i + 1) % n_seg
            ang_mid = math.tau * (i + 0.5) / n_seg
            px_m = cx + rad * math.cos(ang_mid)
            py_m = cy + rad * math.sin(ang_mid)
            in_gap = (
                (sign > 0 and px_m > cx + 0.18 and 0.30 < py_m < 0.60)
                or (sign < 0 and px_m < cx - 0.18 and 0.30 < py_m < 0.60)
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

        # Outboard strut trough from |X|=1.02 to strut pivot |X|=1.54
        tx0, tx1 = sign * 1.02, sign * 1.54
        ty0, ty1 = 0.32, 0.56
        corners = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
        if sign < 0:
            corners = list(reversed(corners))
        tb_v, tt_v = [], []
        for px, py in corners:
            zlo, zhi = _surface_z(bvh_w, px, py, -0.52, -0.21)
            tb_v.append((px, py, zlo + 0.005))
            tt_v.append((px, py, min(zhi - 0.026, max(zlo + 0.022, zlo + 0.12))))
        t_verts = tb_v + tt_v
        t_faces = [(7, 6, 5, 4), (0, 4, 5, 1), (2, 6, 7, 3)]
        t_faces.append((1, 5, 6, 2) if sign > 0 else (3, 7, 4, 0))
        well_hw.append(mesh_object(f"WheelWellTrough_{sfx}", t_verts, t_faces, exterior, mats["wheel_well"], smooth=False))

        # Structural ribs, hydraulic retract actuator & brass hydraulic lines
        for rx_off in (-0.12, 0.0, 0.12):
            rx = cx + sign * rx_off
            half_rib = math.sqrt(max(0.01, (rad - 0.06) ** 2 - rx_off * rx_off))
            _, zhi_r = _surface_z(bvh_w, rx, cy, -0.58, -0.23)
            well_hw.append(box(
                f"WellRib_{sfx}_{rx_off:+.2f}",
                (rx, cy, zhi_r - 0.055),
                (0.012, half_rib * 1.20, 0.020),
                exterior, mats["wheel_well_rib"],
            ))

        j_a = (sign * 1.48, 0.48, _surface_z(bvh_w, sign * 1.48, 0.48, -0.50, -0.21)[0] + 0.07)
        j_m = (sign * 1.20, 0.46, _surface_z(bvh_w, sign * 1.20, 0.46, -0.53, -0.22)[0] + 0.08)
        j_b = (sign * 0.94, 0.44, _surface_z(bvh_w, sign * 0.94, 0.44, -0.56, -0.23)[0] + 0.08)
        well_hw.append(cylinder_between(f"RetractJackBody_{sfx}", j_a, j_m, 0.018, exterior, mats["wheel_well_rib"], vertices=10))
        well_hw.append(cylinder_between(f"RetractJackRod_{sfx}", j_m, j_b, 0.010, exterior, mats["chrome"], vertices=10))
        hyd_pts = [
            (sign * 1.46, 0.37, _surface_z(bvh_w, sign * 1.46, 0.37, -0.50, -0.21)[0] + 0.07),
            (sign * 1.12, 0.36, _surface_z(bvh_w, sign * 1.12, 0.36, -0.54, -0.22)[0] + 0.08),
            (sign * 0.78, 0.35, _surface_z(bvh_w, sign * 0.78, 0.35, -0.58, -0.23)[0] + 0.08),
        ]
        well_hw.append(clean_tube(f"WellHydLine_{sfx}", hyd_pts, 0.005, exterior, mats["hydraulic_brass"], resolution=1))

    return well_hw


# ---------------------------------------------------------------------------
# Shvetsov ASh-82FN 14-Cylinder Twin-Row Radial, Cowl Gills & Exhaust Banks
# ---------------------------------------------------------------------------


def build_engine_and_cowl_details(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> list[bpy.types.Object]:
    hw_parts: list[bpy.types.Object] = []

    # 1. Front radial cowling cooling shutters (`Group08` — 32 slats around cowl opening)
    shutter_parts = []
    for sh in extracted["__COWL_SHUTTERS__"]["parts"]:
        shutter_parts.append(build_mesh_obj(
            f"Shutter_{sh['name'].split('-')[0]}", sh["verts"], sh["faces"],
            exterior, mats["dark"], split_angle_deg=44.0,
        ))
    if shutter_parts:
        hw_parts.append(join_meshes("CowlFrontShutters", shutter_parts, exterior))

    # Static inner cowl spinner backing dome (`Sphere02` — kept static, never in spinning Propeller!)
    if "Sphere02-FACES.001" in extracted:
        sh = extracted["Sphere02-FACES.001"]
        hw_parts.append(build_mesh_obj("CowlInnerBaffle", sh["verts"], sh["faces"], exterior, mats["exhaust_bore"], split_angle_deg=48.0))

    # 2. Procedural 14-Cylinder Twin-Row Shvetsov ASh-82FN Radial Engine behind shutters
    hw_parts.append(cylinder(
        "ASh82Crankcase", (0.0, 2.02, THRUST_Z), 0.23, 0.38,
        exterior, mats["engine_grey"], axis=(0.0, 1.0, 0.0), vertices=18,
    ))
    hw_parts.append(cylinder(
        "ASh82Baffle", (0.0, 1.62, THRUST_Z), 0.56, 0.03,
        exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=24,
    ))
    # Ignition harness ring
    ring_pts = [(0.26 * math.cos(math.tau * i / 20), 2.13, THRUST_Z + 0.26 * math.sin(math.tau * i / 20)) for i in range(21)]
    hw_parts.append(clean_tube("ASh82IgnitionRing", ring_pts, 0.011, exterior, mats["hydraulic_brass"], resolution=1))

    # Front row (7 cylinders) + rear staggered row (7 cylinders)
    for row_idx, (y_row, phase_deg) in enumerate(((2.06, 0.0), (1.84, 360.0 / 14.0))):
        for k in range(7):
            ang = math.radians(phase_deg + k * (360.0 / 7.0))
            dx, dz = math.cos(ang), math.sin(ang)
            p_base = (0.20 * dx, y_row, THRUST_Z + 0.20 * dz)
            p_head = (0.50 * dx, y_row, THRUST_Z + 0.50 * dz)
            p_rocker = (0.53 * dx, y_row, THRUST_Z + 0.53 * dz)
            hw_parts.append(cylinder_between(f"ASh82Cyl_{row_idx}_{k}", p_base, p_head, 0.064, exterior, mats["engine_iron"], vertices=10))
            hw_parts.append(cylinder_between(f"ASh82Head_{row_idx}_{k}", p_head, p_rocker, 0.056, exterior, mats["engine_grey"], vertices=10))
            # Dual pushrod tubes on front row
            if row_idx == 0:
                for off_a in (-0.08, 0.08):
                    px, pz = math.cos(ang + off_a), math.sin(ang + off_a)
                    hw_parts.append(cylinder_between(
                        f"ASh82Pushrod_{k}_{off_a:+.2f}",
                        (0.22 * px, y_row + 0.055, THRUST_Z + 0.22 * pz),
                        (0.49 * px, y_row + 0.045, THRUST_Z + 0.49 * pz),
                        0.008, exterior, mats["metal_strut"], vertices=6,
                    ))

    # 3. Recessed Dark Throat cleanly tucked inside Dorsal Supercharger Scoop (`Line_G12`) & Chin Oil Cooler (`Line__II07`)
    hw_parts.append(box("DorsalScoopThroat", (0.0, 2.10, 0.583), (0.22, 0.05, 0.078), exterior, mats["exhaust_bore"]))
    hw_parts.append(box("DorsalScoopSplitter", (0.0, 2.15, 0.575), (0.010, 0.05, 0.066), exterior, mats["metal_strut"]))
    hw_parts.append(box("ChinOilCoolerCore", (0.0, 1.30, -0.710), (0.36, 0.05, 0.165), exterior, mats["exhaust_bore"]))
    for zv in (-0.67, -0.71, -0.75):
        hw_parts.append(box(f"OilCoolerVane_{zv:.2f}", (0.0, 1.33, zv), (0.34, 0.07, 0.008), exterior, mats["metal_strut"]))

    return hw_parts


# ---------------------------------------------------------------------------
# 3-Blade VISh-105V Propeller (3.100 m diameter) + Spinner
# ---------------------------------------------------------------------------


def build_propeller(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> tuple[bpy.types.Object, bpy.types.Object]:
    """3-blade VISh-105V propeller (3.100 m dia) with painted spinner (`airframe` tag 6)."""
    prop_pivot = Vector((0.0, PROP_Y, THRUST_Z))
    prop_empty = empty("Propeller", prop_pivot, exterior)

    # 1. VISh-105V Spinner (`Sphere01`) + trimmed flush starter boss (`Cylinder92` clipped to SPINNER_TIP_Y)
    sp_src = extracted["Sphere01-FACES.001"]
    sp_obj = build_mesh_obj(
        "SpinnerCone", sp_src["verts"], sp_src["faces"],
        exterior, mats["airframe"], decimate_ratio=0.65, split_angle_deg=48.0,
    )
    set_part_tag(sp_obj, 6)
    repivot_and_parent(sp_obj, prop_pivot, prop_empty)

    if "Cylinder92-FACES.001" in extracted:
        cap_src = extracted["Cylinder92-FACES.001"]
        cap_verts = [Vector((v.x, min(v.y, SPINNER_TIP_Y), v.z)) for v in cap_src["verts"]]
        cap_obj = build_mesh_obj("SpinnerStarterCap", cap_verts, cap_src["faces"], exterior, mats["metal_hub"], split_angle_deg=44.0)
        repivot_and_parent(cap_obj, prop_pivot, prop_empty)

    # Contract node `PropellerRoot` inside spinner
    prop_root = cylinder(
        "PropellerRoot", prop_pivot, 0.135, 0.20,
        exterior, mats["dark"], axis=(0.0, 1.0, 0.0), vertices=18,
    )
    repivot_and_parent(prop_root, prop_pivot, prop_empty)

    # 2. 3 VISh-105V Blades (`Cylinder77`, `Cylinder93`, `Cylinder94`) scaled radially to exact R = 1.550 m
    blade_names = ("Cylinder77-FACES.001", "Cylinder93-FACES.001", "Cylinder94-FACES.001")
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
        t_obj.data.materials.append(mats["prop_tip"])

        for obj_p, keep_tip in ((b_obj, False), (t_obj, True)):
            bm_b = bmesh.new()
            bm_b.from_mesh(obj_p.data)
            drop = []
            for f in bm_b.faces:
                c = f.calc_center_median()
                rad = math.hypot(c.x - prop_pivot.x, c.z - prop_pivot.z)
                if (rad >= PROP_RADIUS - 0.075) != keep_tip:
                    drop.append(f)
            if drop:
                bmesh.ops.delete(bm_b, geom=drop, context="FACES")
            bmesh.ops.delete(bm_b, geom=[v for v in bm_b.verts if not v.link_faces], context="VERTS")
            bm_b.to_mesh(obj_p.data)
            bm_b.free()
            obj_p.data.update()

        blade_parts.append(b_obj)
        tip_parts.append(t_obj)

    blades = join_meshes("PropellerBlades", blade_parts, exterior)
    repivot_and_parent(blades, prop_pivot, prop_empty)
    tips = join_meshes("PropellerBladesTips", tip_parts, exterior)
    repivot_and_parent(tips, prop_pivot, prop_empty)

    return prop_empty, sp_obj


# ---------------------------------------------------------------------------
# Articulated Main & Tail Undercarriage (Exact Ground Contacts -1.746 / -0.496)
# ---------------------------------------------------------------------------


def build_landing_gear(
    extracted: dict[str, dict],
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Build articulated La-5FN main & tail undercarriage seated at exact aircraft.json contacts."""
    main_configs = (
        ("L", -1.0, {
            "strut": "Cylinder106-FACES.001",
            "brace": "Cylinder108-FACES.001",
            "oleo": "Cylinder104-FACES.001",
            "axle": "Cylinder107-FACES.001",
            "scissors": ("Box05-FACES.001", "Box06-FACES.001", "Cylinder109-FACES.001"),
            "hub": "Cylinder105-FACES.001",
            "tyre": "Torus04-FACES.001",
            "door": "Object05-FACES.001",
        }),
        ("R", 1.0, {
            "strut": "Cylinder99-FACES.001",
            "brace": "Cylinder101-FACES.001",
            "oleo": "Cylinder97-FACES.001",
            "axle": "Cylinder100-FACES.001",
            "scissors": ("Box03-FACES.001", "Box04-FACES.001", "Cylinder103-FACES.001"),
            "hub": "Cylinder98-FACES.001",
            "tyre": "Torus02-FACES.001",
            "door": "Object03-FACES.001",
        }),
    )

    for sfx, side, cfg in main_configs:
        pivot = Vector((side * 1.545, 0.455, -0.340))
        gear_empty = empty(f"GearMain{sfx}", pivot, exterior)
        wheel_center = Vector((side * MAIN_WHEEL_POS[0], MAIN_WHEEL_POS[1], MAIN_WHEEL_POS[2]))

        # Upper strut + side retract brace + torque scissors (`GearAssemblyL/R`)
        upper_parts = []
        for nm_key in ("strut", "brace"):
            sh = extracted[cfg[nm_key]]
            upper_parts.append(build_mesh_obj(f"Gear_{nm_key}_{sfx}", sh["verts"], sh["faces"], exterior, mats["metal_strut"], split_angle_deg=44.0))
        for sc_nm in cfg["scissors"]:
            if sc_nm in extracted:
                sh_sc = extracted[sc_nm]
                upper_parts.append(build_mesh_obj(f"GearScissor_{sfx}_{sc_nm.split('-')[0]}", sh_sc["verts"], sh_sc["faces"], exterior, mats["metal_strut"], split_angle_deg=42.0))
        upper_parts.append(clean_tube(
            f"BrakeLine_{sfx}",
            [(side * 1.53, 0.44, -0.44), (side * 1.56, 0.50, -0.96), (side * 1.54, 0.56, -1.36)],
            0.006, exterior, mats["dark"], resolution=1,
        ))
        assembly = join_meshes(f"GearAssembly{sfx}", upper_parts, exterior)
        repivot_and_parent(assembly, pivot, gear_empty)

        # Lower telescoping oleo piston + axle (`GearOleoL/R`)
        oleo_empty = empty(f"GearOleo{sfx}", wheel_center, exterior)
        parent_keep(oleo_empty, gear_empty)
        oleo_parts = []
        sh_ol = extracted[cfg["oleo"]]
        oleo_parts.append(build_mesh_obj(f"OleoLower_{sfx}", sh_ol["verts"], sh_ol["faces"], exterior, mats["chrome"], split_angle_deg=45.0))
        sh_ax = extracted[cfg["axle"]]
        oleo_parts.append(build_mesh_obj(f"GearAxle_{sfx}", sh_ax["verts"], sh_ax["faces"], exterior, mats["metal_strut"], split_angle_deg=45.0))
        oleo_mesh = join_meshes(f"GearOleoPiston{sfx}", oleo_parts, exterior)
        repivot_and_parent(oleo_mesh, wheel_center, oleo_empty)

        # Concentric main wheel tyre + VVS green hub (`GearWheelL/R`) at exact Z_bot = -1.7460 m!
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
            Vector(((v.x - tc.x) * sx_w + wheel_center.x, (v.y - tc.y) * sr_w + wheel_center.y, (v.z - tc.z) * sr_w + wheel_center.z))
            for v in tv
        ]
        tyre_obj = build_mesh_obj(f"GearTyre_{sfx}", tyre_verts, sh_t["faces"], exterior, mats["tyre"], split_angle_deg=54.0)

        sh_h = extracted[cfg["hub"]]
        hub_verts = [
            Vector(((v.x - tc.x) * sx_w + wheel_center.x, (v.y - tc.y) * sr_w + wheel_center.y, (v.z - tc.z) * sr_w + wheel_center.z))
            for v in sh_h["verts"]
        ]
        hub_obj = build_mesh_obj(f"GearHub_{sfx}", hub_verts, sh_h["faces"], exterior, mats["metal_hub"], split_angle_deg=45.0)
        wheel_mesh = join_meshes(f"GearTyreHub{sfx}", [tyre_obj, hub_obj], exterior)
        repivot_and_parent(wheel_mesh, wheel_center, wheel_empty)

        # Painted AMT-7 outer landing-gear fairing door (`GearDoorsL/R`, tag 7)
        sh_d = extracted[cfg["door"]]
        door_obj = build_mesh_obj(f"GearDoors{sfx}", sh_d["verts"], sh_d["faces"], exterior, mats["airframe"], split_angle_deg=38.0)
        set_part_tag(door_obj, 7)
        repivot_and_parent(door_obj, pivot, gear_empty)

    # Tail Landing Gear (`GearTail` -> `GearAssemblyTail` + `GearWheelTail`)
    tail_pivot = Vector((0.0, -4.430, -0.020))
    tail_empty = empty("GearTail", tail_pivot, exterior)
    tail_wheel_center = Vector(TAIL_WHEEL_POS)

    tail_parts = []
    for nm, mkey in (
        ("Cylinder02_0-FACES.001", "metal_strut"),
        ("Cylinder20-FACES.001", "metal_strut"),
        ("Cylinder84-FACES.001", "metal_strut"),
        ("Cylinder21-FACES.001", "chrome"),
    ):
        if nm in extracted:
            sh = extracted[nm]
            tail_parts.append(build_mesh_obj(f"TailGear_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats[mkey], split_angle_deg=44.0))
    for nm in ("Object02-FACES.001", "Object06-FACES.001"):
        if nm in extracted:
            sh = extracted[nm]
            td = build_mesh_obj(f"TailDoor_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats["airframe"], split_angle_deg=38.0)
            set_part_tag(td, 7)
            tail_parts.append(td)
    tail_assembly = join_meshes("GearAssemblyTail", tail_parts, exterior)
    repivot_and_parent(tail_assembly, tail_pivot, tail_empty)

    tail_wheel_empty = empty("GearWheelTail", tail_wheel_center, exterior)
    parent_keep(tail_wheel_empty, tail_empty)

    sh_tw = extracted["Torus03-FACES.001"]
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
        Vector(((v.x - twc.x) * tsx + tail_wheel_center.x, (v.y - twc.y) * tsr + tail_wheel_center.y, (v.z - twc.z) * tsr + tail_wheel_center.z))
        for v in twv
    ]
    tw_obj = build_mesh_obj("TailTyre", tw_verts, sh_tw["faces"], exterior, mats["tyre"], split_angle_deg=54.0)
    sh_th = extracted["Cylinder16-FACES.001"]
    th_verts = [
        Vector(((v.x - twc.x) * tsx + tail_wheel_center.x, (v.y - twc.y) * tsr + tail_wheel_center.y, (v.z - twc.z) * tsr + tail_wheel_center.z))
        for v in sh_th["verts"]
    ]
    th_obj = build_mesh_obj("TailHub", th_verts, sh_th["faces"], exterior, mats["metal_hub"], split_angle_deg=45.0)
    tail_wheel_mesh = join_meshes("GearTyreHubTail", [tw_obj, th_obj], exterior)
    repivot_and_parent(tail_wheel_mesh, tail_wheel_center, tail_wheel_empty)


# ---------------------------------------------------------------------------
# La-5FN Teardrop Sliding Canopy + Armoured Windscreen + VVS Legacy Pilot
# ---------------------------------------------------------------------------


def build_teardrop_canopy_and_legacy(
    mats: dict[str, bpy.types.Material],
    exterior: bpy.types.Collection,
) -> None:
    """Glazing and frames (`la5fn_refine.build_glazing`) and the exterior-only `CanopyFrameLegacy` (tub,
    PBP-1A sight, rear armoured glass, VVS pilot). All of it is hidden while the hero cockpit is active.
    """
    build_glazing(mats, empty, repivot_and_parent, parent_keep, exterior)

    # Exterior-only `CanopyFrameLegacy`: interior tub, PBP-1A sight, rear 55 mm armoured glass & VVS pilot
    legacy = empty("CanopyFrameLegacy", (0.0, 0.0, 0.0), exterior)
    tub_parts = [
        box("ExtTubFloor", (0.0, -1.16, 0.08), (0.58, 1.48, 0.04), exterior, mats["interior"]),
        box("ExtTubWallL", (-0.314, -1.15, 0.28), (0.03, 0.94, 0.44), exterior, mats["interior"]),
        box("ExtTubWallR", (0.314, -1.15, 0.28), (0.03, 0.94, 0.44), exterior, mats["interior"]),
        box("ExtTubFront", (0.0, -0.64, 0.28), (0.60, 0.03, 0.44), exterior, mats["interior"]),
        box("ExtTubRear", (0.0, -1.60, 0.31), (0.60, 0.04, 0.42), exterior, mats["interior"]),
        box("ExtGlareShield", (0.0, -0.51, 0.625), (0.34, 0.20, 0.03), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtInstPanel", (0.0, -0.60, 0.46), (0.44, 0.04, 0.30), exterior, mats["cockpit_dark"]),
        box("ExtPBP1ABody", (0.0, -0.57, 0.70), (0.075, 0.12, 0.055), exterior, mats["cockpit_dark"]),
        box("ExtPBP1AGlass", (0.0, -0.59, 0.765), (0.082, 0.008, 0.076), exterior, mats["glass"], rotation=(math.radians(-45.0), 0.0, 0.0)),
        # Iconic La-5FN rear armoured backrest plate + transparent 55 mm rear armoured glass!
        box("ExtRearSteelPlate", (0.0, -1.50, 0.52), (0.36, 0.025, 0.34), exterior, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("ExtRearArmourGlass", (0.0, -1.52, 0.765), (0.26, 0.036, 0.185), exterior, mats["armour_glass"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        cylinder_between("ExtStick", (0.0, -0.88, 0.12), (0.0, -0.90, 0.52), 0.016, exterior, mats["cockpit_dark"], vertices=8),
    ]
    # Seated 1944 VVS RKKA Fighter Pilot (khaki tunic, brown leather shlemofon helmet & goggles)
    py = -1.24
    sz = 0.24
    pilot_parts = [
        box("ExtPilotTorso", (0.0, py - 0.03, sz + 0.19), (0.32, 0.18, 0.32), exterior, mats["pilot_tunic"], rotation=(math.radians(-10.0), 0.0, 0.0)),
        cylinder_between("ExtPilotArmL", (-0.17, py - 0.02, sz + 0.27), (-0.21, py + 0.22, sz + 0.16), 0.045, exterior, mats["pilot_tunic"], vertices=10),
        cylinder_between("ExtPilotArmR", (0.17, py - 0.02, sz + 0.27), (0.06, py + 0.26, sz + 0.16), 0.045, exterior, mats["pilot_tunic"], vertices=10),
        cylinder("ExtPilotNeck", (0.0, py - 0.01, sz + 0.38), 0.052, 0.07, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=12),
        cylinder("ExtPilotFace", (0.0, py + 0.015, sz + 0.47), 0.074, 0.105, exterior, mats["pilot_skin"], axis=(0, 0, 1), vertices=14),
        box("ExtPilotGoggles", (0.0, py + 0.095, sz + 0.500), (0.100, 0.022, 0.034), exterior, mats["cockpit_dark"]),
    ]
    head_rings = [
        [(rx * math.cos(a), py + 0.005 + ry * math.sin(a), sz + dz) for a in (math.tau * i / 14 for i in range(14))]
        for dz, rx, ry in (
            (0.415, 0.060, 0.070),
            (0.470, 0.088, 0.098),
            (0.525, 0.082, 0.090),
            (0.562, 0.040, 0.046),
        )
    ]
    pilot_parts.append(loft("ExtPilotShlemofon", head_rings, exterior, mats["leather"], cap_start=True, cap_end=True, split_angle_deg=45.0))
    legacy_joined = join_meshes("ExtCanopyAndPilot", tub_parts + pilot_parts, exterior)
    parent_keep(legacy_joined, legacy)


def build_fallback_cockpit(cockpit: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> None:
    """Minimal fallback `CockpitInterior` + 7 `Needle*` contract nodes."""
    root = empty("CockpitInterior", (0.0, 0.0, 0.0), cockpit)
    parts = [
        box("FallbackFloor", (0.0, -1.16, 0.08), (0.58, 1.36, 0.04), cockpit, mats["interior"]),
        box("FallbackPanel", (0.0, -0.60, 0.48), (0.46, 0.04, 0.32), cockpit, mats["cockpit_dark"], rotation=(math.radians(-8.0), 0.0, 0.0)),
        box("FallbackSeat", (0.0, -1.36, 0.42), (0.36, 0.32, 0.38), cockpit, mats["interior"]),
    ]
    static_mesh = join_meshes("CockpitStatic", parts, cockpit)
    parent_keep(static_mesh, root)

    needle_names = (
        "NeedleAirspeed", "NeedleAltimeter", "NeedleRpm",
        "NeedleManifold", "NeedleCoolant", "NeedleFuel", "NeedleOil",
    )
    for idx, name in enumerate(needle_names):
        x = (-1.5 + (idx % 4)) * 0.095
        z = 0.58 - (idx // 4) * 0.105
        n_obj = gauge_needle(name, (x, -0.62, z), 0.032, cockpit, mats["needle"])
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

        # Ensure unified UVMap layer name
        while len(copy.data.uv_layers) > 1:
            copy.data.uv_layers.remove(copy.data.uv_layers[-1])
        if copy.data.uv_layers:
            copy.data.uv_layers[0].name = "UVMap"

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
        print(f"[la5fn] baked {out_npy} ({arr.shape})")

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
# Main Build Pipeline
# ---------------------------------------------------------------------------


def report_triangles(objects: list[bpy.types.Object]) -> int:
    counts = {o.name: sum(len(p.vertices) - 2 for p in o.data.polygons) for o in objects if o.type == "MESH"}
    print("[la5fn] triangles " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda i: -i[1])[:12]))
    print(f"[la5fn] total {sum(counts.values())}")
    return sum(counts.values())


def main() -> None:
    args = parse_args()
    fast = args.fast or os.environ.get("AIRCRAFT_FAST", "0") == "1"
    root = Path(__file__).resolve().parents[2]
    glb_src = root / "art" / "reference-models" / "la5-manilov" / "la5.glb"
    model_dir = root / "game" / "assets" / "aircraft" / ID / "model"
    source_dir = root / "art" / "aircraft" / ID
    texture_dir = model_dir / "textures"
    texture_dir.mkdir(parents=True, exist_ok=True)
    source_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract verified CC BY 4.0 manilov.ap La-5 meshes (strip all materials, pilot & inner canopy)
    extracted = extract_manilov_meshes(glb_src)

    # 2. Clean Iron Skies scene
    reset_scene()
    exterior = new_collection("EXTERIOR")
    cockpit = new_collection("COCKPIT")
    mats = create_materials(str(texture_dir))

    # --- Fuselage (`FuselageFront`, `FuselageCenter`, `FuselageRear`) ---
    _, surface, flap, pipes = build_and_slice_fuselage(extracted, mats, exterior)

    # --- Main Wings (`LineC04` port, `LineC05` stbd) + Exact Plane-Bisected Flaps & Ailerons ---
    wing_l = build_mesh_obj(
        "WingL", extracted["LineC04-FACES.001"]["verts"], extracted["LineC04-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.52, split_angle_deg=180.0,
    )
    wing_r = build_mesh_obj(
        "WingR", extracted["LineC05-FACES.001"]["verts"], extracted["LineC05-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.52, split_angle_deg=180.0,
    )

    # Keep uncut wing copies as envelope reference while rebuilding trailing surfaces
    env_l = wing_l.copy()
    env_l.data = wing_l.data.copy()
    env_r = wing_r.copy()
    env_r.data = wing_r.data.copy()
    exterior.objects.link(env_l)
    exterior.objects.link(env_r)

    cove_objs: list[bpy.types.Object] = []

    # Ailerons (`|X| = 2.55..4.55 m`, straight ~74% chord hinge Y = -0.775 -> -0.355)
    ail_l_res = rebuild_trailing_surface(
        "AileronL", -1.0, 2.550, 4.550, -0.775, -0.355,
        static_objs=[wing_l], envelope_objs=[env_l],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    ail_r_res = rebuild_trailing_surface(
        "AileronR", +1.0, 2.550, 4.550, -0.775, -0.355,
        static_objs=[wing_r], envelope_objs=[env_r],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=18, n_chord=10,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    set_part_tag(ail_l_res.obj, 5)
    set_part_tag(ail_r_res.obj, 5)
    set_part_tag(ail_l_res.cove, 1)
    set_part_tag(ail_r_res.cove, 1)
    cove_objs.extend([ail_l_res.cove, ail_r_res.cove])

    # Split Flaps (`|X| = 0.65..2.50 m`, straight ~74% chord hinge Y = -1.040 -> -0.785)
    flp_l_res = rebuild_trailing_surface(
        "FlapL", -1.0, 0.650, 2.500, -1.040, -0.785,
        static_objs=[wing_l], envelope_objs=[env_l],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        nose_scale=0.94, line_is_axis=False, envelope_min_nz=0.30,
    )
    flp_r_res = rebuild_trailing_surface(
        "FlapR", +1.0, 0.650, 2.500, -1.040, -0.785,
        static_objs=[wing_r], envelope_objs=[env_r],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.012, n_span=16, n_chord=10,
        nose_scale=0.94, line_is_axis=False, envelope_min_nz=0.30,
    )
    set_part_tag(flp_l_res.obj, 8)
    set_part_tag(flp_r_res.obj, 8)
    set_part_tag(flp_l_res.cove, 1)
    set_part_tag(flp_r_res.cove, 1)
    cove_objs.extend([flp_l_res.cove, flp_r_res.cove])

    bpy.data.objects.remove(env_l, do_unlink=True)
    bpy.data.objects.remove(env_r, do_unlink=True)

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

    # --- Horizontal Tailplanes (`Circle12`/`Circle15`) + Exact Plane-Bisected Elevators ---
    tp_l = build_mesh_obj(
        "TailplaneL", extracted["Circle12-FACES.001"]["verts"], extracted["Circle12-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.52, split_angle_deg=180.0,
    )
    tp_r = build_mesh_obj(
        "TailplaneR", extracted["Circle15-FACES.001"]["verts"], extracted["Circle15-FACES.001"]["faces"],
        exterior, mats["airframe"], subsurf_levels=1, crease_angle_deg=34.0, decimate_ratio=0.52, split_angle_deg=180.0,
    )
    env_tpl = tp_l.copy()
    env_tpl.data = tp_l.data.copy()
    env_tpr = tp_r.copy()
    env_tpr.data = tp_r.data.copy()
    exterior.objects.link(env_tpl)
    exterior.objects.link(env_tpr)

    elev_l_res = rebuild_trailing_surface(
        "ElevatorL", -1.0, 0.115, 1.4475, -4.830, -4.830,
        static_objs=[tp_l], envelope_objs=[env_tpl],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=15, n_chord=8,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    elev_r_res = rebuild_trailing_surface(
        "ElevatorR", +1.0, 0.115, 1.4475, -4.830, -4.830,
        static_objs=[tp_r], envelope_objs=[env_tpr],
        collection=exterior, mat=mats["airframe"],
        gap=0.008, end_gap=0.010, n_span=15, n_chord=8,
        nose_scale=0.95, line_is_axis=False, envelope_min_nz=0.30,
    )
    bpy.data.objects.remove(env_tpl, do_unlink=True)
    bpy.data.objects.remove(env_tpr, do_unlink=True)
    set_part_tag(elev_l_res.obj, 5)
    set_part_tag(elev_r_res.obj, 5)
    set_part_tag(elev_l_res.cove, 3)
    set_part_tag(elev_r_res.cove, 3)
    cove_objs.extend([elev_l_res.cove, elev_r_res.cove])

    for tp in (tp_l, tp_r):
        bpy.ops.object.select_all(action="DESELECT")
        tp.select_set(True)
        bpy.context.view_layer.objects.active = tp
        es = tp.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        es.use_edge_angle = True
        es.split_angle = math.radians(36.0)
        bpy.ops.object.modifier_apply(modifier=es.name)
        set_part_tag(tp, 3)

    print(
        f"[la5fn] HINGES Godot Left: "
        f"AileronL={godot_axis(ail_l_res.axis)} piv={tuple(round(v, 4) for v in ail_l_res.pivot)} | "
        f"FlapL={godot_axis(flp_l_res.axis)} piv={tuple(round(v, 4) for v in flp_l_res.pivot)} | "
        f"ElevatorL={godot_axis(elev_l_res.axis)} piv={tuple(round(v, 4) for v in elev_l_res.pivot)}"
    )

    # --- Vertical Fin & Rudder ---
    fin_obj, _ = build_fin_and_rudder(extracted, surface, mats, exterior)

    # --- Shvetsov ASh-82FN 14-Cylinder Radial Engine, Shutters, Gills & Exhausts ---
    cowl_hw = build_engine_and_cowl_details(extracted, mats, exterior)

    # --- 3-Blade VISh-105V Propeller ---
    build_propeller(extracted, mats, exterior)

    # --- 2x 20 mm ShVAK Cowl Cannons, Radio Mast/Wires, Pitot & Wingtip Nav Lights ---
    extra_hw: list[bpy.types.Object] = []
    for nm in ("Object_431", "Object_277"):
        if nm in extracted:
            sh = extracted[nm]
            extra_hw.append(build_mesh_obj(f"ShVAK_{nm}", sh["verts"], sh["faces"], exterior, mats["gun_metal"], split_angle_deg=42.0))
    for side in (-1.0, 1.0):
        extra_hw.append(cylinder(
            f"ShVAKBore_{side:+.0f}",
            (side * GUN_MUZZLE_STBD[0], GUN_MUZZLE_STBD[1] + 0.002, GUN_MUZZLE_STBD[2]),
            0.011, 0.016, exterior, mats["exhaust_bore"], axis=(0.0, 1.0, 0.0), vertices=10,
        ))

    # Dorsal radio mast on the spine right behind the glazing, top at 1.54 m (drawings 1.50 and 1.57),
    # fin aerial post, twin wires + insulators, and starboard wing pitot (`Line03`)
    extra_hw.append(cylinder_between("RadioMast", (0.0, -2.40, SPINE_Z - 0.03), (0.0, -2.22, 1.54), 0.013, exterior, mats["frame_amt11"], vertices=10))
    extra_hw.append(cylinder_between("FinAerialPost", (0.0, -4.82, 1.38), (0.0, -4.84, 1.62), 0.010, exterior, mats["frame_amt11"], vertices=8))
    extra_hw.append(cylinder_between("AerialWireTop", (0.0, -2.22, 1.53), (0.0, -4.84, 1.60), 0.003, exterior, mats["dark"], vertices=6))
    extra_hw.append(cylinder_between("AerialLeadIn", (0.0, -2.42, 1.535), (0.0, -2.55, SPINE_Z - 0.02), 0.0025, exterior, mats["dark"], vertices=6))
    for nm, mkey in (
        ("Line03-FACES.001", "chrome"),
    ):
        if nm in extracted:
            sh = extracted[nm]
            extra_hw.append(build_mesh_obj(f"Detail_{nm.split('-')[0]}", sh["verts"], sh["faces"], exterior, mats[mkey], split_angle_deg=42.0))

    # Wingtip navigation lights & flush wing fuel filler caps
    extra_hw.append(cylinder("NavLightL", (-4.88, 0.02, -0.065), 0.018, 0.038, exterior, mats["port_lens"], axis=(0.0, 1.0, 0.0), vertices=10))
    extra_hw.append(cylinder("NavLightR", (+4.88, 0.02, -0.065), 0.018, 0.038, exterior, mats["starboard_lens"], axis=(0.0, 1.0, 0.0), vertices=10))

    # --- Consolidate Static Airframe & Hardware (applying identity transforms cleanly) ---
    ext_static = join_meshes("ExteriorStatic", [wing_l, wing_r, tp_l, tp_r, fin_obj, flap] + cove_objs, exterior)
    ext_hw = join_meshes("ExteriorHardware", well_hw + cowl_hw + pipes + extra_hw, exterior)
    for o in (ext_static, ext_hw):
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # --- Teardrop Sliding Canopy, Armoured Windscreen, Legacy Pilot & Fallback Cockpit ---
    build_teardrop_canopy_and_legacy(mats, exterior)
    build_fallback_cockpit(cockpit, mats)

    # --- Articulated Main & Tail Undercarriage ---
    build_landing_gear(extracted, mats, exterior)

    # --- Contract Empties ---
    empty("DamageSmokeAnchor", (0.0, 1.85, 0.02), exterior)

    if fast:  # geometry only, scratch output: the shipped model keeps its baked UVs
        out = os.path.join(SCRATCH, ID)
        os.makedirs(out, exist_ok=True)
        for obj in textured_objects(collection_objects(exterior), "airframe"):
            if not obj.data.uv_layers:
                obj.data.uv_layers.new(name="UVMap")
        objects = collection_objects(exterior) + collection_objects(cockpit)
        report_triangles(objects)
        export_glb(os.path.join(out, "fast.glb"), objects)
        if args.shots:
            preview(args.shots)
        return

    # 3. Unified `UVMap` 4K non-overlapping UV atlas for all `airframe` meshes + UVs for hardware
    painted = textured_objects(collection_objects(exterior), "airframe")
    for obj in painted:
        while len(obj.data.uv_layers) > 1:
            obj.data.uv_layers.remove(obj.data.uv_layers[-1])
        if obj.data.uv_layers:
            obj.data.uv_layers[0].name = "UVMap"
        else:
            obj.data.uv_layers.new(name="UVMap")
    atlas_unwrap(painted, margin=0.0045)
    others = [
        obj for obj in collection_objects(exterior) + collection_objects(cockpit)
        if obj.type == "MESH" and obj not in painted
    ]
    uv_unwrap_all(others)

    # 4. Bake 2K Cycles AO + 4K world geometry buffers, then synthesize 4K VVS PBR maps
    ao_path = str(texture_dir / "la5fn_camo_ao.png")
    cache_dir = os.path.expanduser("~/.cache/iron-skies/la5fn/skin_bake")
    os.makedirs(cache_dir, exist_ok=True)
    glass = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render
             and any(m and "glass" in m.name for m in o.data.materials)]
    for o in glass:  # glass is opaque to occlusion rays and would blacken the deck under it
        o.hide_render = True
    bake_atlas_ao(painted, ao_path, size=2048)
    for o in glass:
        o.hide_render = False
    shutil.copyfile(ao_path, os.path.join(cache_dir, "ao_raw.png"))
    bake_geometry_buffers(painted, cache_dir, size=4096)

    subprocess.run(
        [
            "python3",
            str(Path(__file__).resolve().parent / "build_la5fn_skin.py"),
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
    scene["display_name"] = "Lavochkin La-5FN"
    scene["frame"] = "Blender +Y nose, +Z up, metres, origin at CoG"
    scene["model_variant"] = "Lavochkin La-5FN (1944 VVS GvIAP White 14, AMT-11/AMT-12/AMT-7, CC BY 4.0 manilov.ap base)"

    bpy.context.preferences.filepaths.save_version = 0
    blend_path = str(source_dir / f"{ID}.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)

    glb_path = str(model_dir / f"{ID}_lod0.glb")
    objects = collection_objects(exterior) + collection_objects(cockpit)
    export_glb(glb_path, objects)

    print(f"Wrote {glb_path} ({report_triangles(objects)} tris)")
    print(f"Wrote {blend_path}")


if __name__ == "__main__":
    main()
