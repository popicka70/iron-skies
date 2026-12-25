"""Adapt 4 forensically vetted CC BY 4.0 WW2 airfield & AAA assets for Iron Skies.

Inputs (local /home/pavel/.cache/iron-skies/sketchfab-ground-20261225/, never committed):
  1. anti-aircraft_gun_8.8_cm_flak_18.glb -> game/assets/combat/models/flak-88-18.glb
     (7.60 m length, 4k-10k tris, <= 750 KB, Dunkelgelb/Panzergrau + Gunmetal barrel)
  2. j_type_hanger.glb                    -> game/assets/airfields/models/raf-j-hangar.glb
     (76.0 m length, 4k-10k tris, <= 750 KB, RAF camo corrugated steel + brick + concrete)
  3. bunker_o323a-160_z.glb               -> game/assets/airfields/models/casemate-bunker.glb
     (9.60 m width, 5k-12k tris, <= 800 KB, trimmed photogrammetry concrete + earth camo)
  4. french-house-ww2.zip (FBX)           -> game/assets/airfields/models/french-house-ww2.glb
     (8.30 m width, 5k-12k tris, <= 800 KB, Norman limestone/plaster/slate/shutters)

Note: t2_hangar.glb (668 tris, 1 material bare box) was inspected against existing
game/assets/airfields/models/raf-t2-hangar.glb (922 tris, 5 materials with brick annexes,
clerestory glazing, pilasters, open sliding doors, interior trusses, and footing) and
retained unchanged because the existing authored T2 hangar is higher geometric fidelity.

Strips ALL embedded images, textures, UVs, color attributes, cameras, lights, empties,
and custom split normals. Applies original ADR-0015 colour-only Principled BSDF palettes.
Exports one clean multi-material mesh per GLB (<= 6 material surfaces) so Airfield.cs
FindFirstMesh and VertexColorModelLoader both capture every surface identically.

Coordinate convention (matching AaaSiteRenderer.cs and tools/blender/airfields/):
  - Blender: +Y forward (barrel / front doors / embrasure / facade), +Z up, +X right,
             ground contact at Z = 0.0, centred in X/Y.
  - glTF Y-up export: -Z forward, +Y up, +X right, ground contact at Y = 0.0.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
import zipfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
RAW_DIR = Path("/home/pavel/.cache/iron-skies/sketchfab-ground-20261225")
SCRATCH_DIR = Path("/home/pavel/.cache/iron-skies/airfields-aaa")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "spintires", "mudrunner", "snowrunner",
    "vehicle#", "hp_bow", "hp_stern", "mp_gm", "mp_cm", "_dds", ".dds",
    "not my model", "edge_color", "skp_camera", "swastika", "hakenkreuz",
)

# Original ADR-0015 colour-only PBR palettes (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    # 8.8 cm Flak 18 Wehrmacht palette
    "FlakDunkelgelb":     ((0.355, 0.295, 0.165), 0.76, 0.16),  # RAL 7028 yellow-ochre shield/outriggers
    "FlakDunkelgelbDark": ((0.235, 0.195, 0.112), 0.80, 0.20),  # Pedestal / cradle lower mount
    "FlakPanzergrau":     ((0.095, 0.105, 0.112), 0.68, 0.34),  # RAL 7021 recuperator / breech housing
    "FlakGunmetal":       ((0.068, 0.074, 0.084), 0.40, 0.84),  # 88 mm barrel / muzzle / rails
    "FlakIronDark":       ((0.042, 0.044, 0.048), 0.64, 0.58),  # Ground spades / jacks / handwheels

    # RAF Type J Hangar palette
    "RafCamoSlate":       ((0.105, 0.118, 0.102), 0.78, 0.26),  # Dark RAF olive-slate corrugated roof
    "RafDoorGreen":       ((0.082, 0.098, 0.078), 0.74, 0.30),  # Sliding hangar doors / upper fascia
    "RafSteelDark":       ((0.065, 0.068, 0.070), 0.62, 0.48),  # Door gantry trusses & roof buttresses
    "RafBrick":           ((0.205, 0.092, 0.064), 0.90, 0.00),  # Weathered British red-brown brick annexes
    "ConcreteApron":      ((0.215, 0.208, 0.190), 0.88, 0.00),  # Concrete apron plinth & lower wall band

    # Concrete Casemate Bunker palette
    "BunkerConcrete":     ((0.265, 0.258, 0.235), 0.90, 0.00),  # Weathered reinforced concrete walls
    "BunkerConcreteDark": ((0.125, 0.122, 0.110), 0.92, 0.00),  # Embrasure recesses & entrance interior
    "BunkerRoofCamo":     ((0.175, 0.182, 0.135), 0.92, 0.00),  # Mossy weathered concrete blast roof
    "BunkerEarth":        ((0.115, 0.128, 0.072), 0.95, 0.00),  # Earthen turf camouflage skirt bank

    # Norman / French WW2 Farmhouse palette
    "NormanPlaster":      ((0.445, 0.395, 0.315), 0.90, 0.00),  # Aged warm limestone-cream stucco walls
    "NormanStone":        ((0.305, 0.280, 0.230), 0.92, 0.00),  # Caen limestone corner quoins & lintels
    "NormanSlate":        ((0.105, 0.112, 0.128), 0.80, 0.06),  # Weathered dark Normandy slate roof tiles
    "ShutterWood":        ((0.145, 0.175, 0.195), 0.84, 0.02),  # Faded French blue-grey wooden shutters/doors
    "TimberBeam":         ((0.135, 0.092, 0.056), 0.88, 0.00),  # Aged oak rafters & roof planking
    "InteriorDark":       ((0.062, 0.058, 0.052), 0.95, 0.00),  # Shadowed interior floor / ceiling
}

# slug: (out_rel_path, axis_check_idx_0X_1Y, target_dim_m, tol_m, min_tris, max_tris, max_bytes)
SPECS: dict[str, tuple[str, int, float, float, int, int, int]] = {
    "flak-88-18":       ("game/assets/combat/models/flak-88-18.glb",         1,  7.60, 0.25, 4000, 10000, 750_000),
    "raf-j-hangar":     ("game/assets/airfields/models/raf-j-hangar.glb",    1, 76.00, 0.50, 4000, 10000, 750_000),
    "casemate-bunker":  ("game/assets/airfields/models/casemate-bunker.glb", 0,  9.60, 0.45, 5000, 12000, 800_000),
    "french-house-ww2": ("game/assets/airfields/models/french-house-ww2.glb",0,  8.30, 0.30, 5000, 12000, 800_000),
}


def forensic_check_glb(path: Path) -> None:
    with path.open("rb") as fp:
        magic, ver, _ = struct.unpack("<4sII", fp.read(12))
        assert magic == b"glTF" and ver == 2, f"Not glTF 2.0 GLB: {path}"
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    parts = (
        [n.get("name", "") for n in gltf.get("nodes", [])]
        + [m.get("name", "") for m in gltf.get("meshes", [])]
        + [m.get("name", "") for m in gltf.get("materials", [])]
        + [i.get("name", "") for i in gltf.get("images", [])]
    )
    blob = " ".join(parts).lower()
    hits = [tok for tok in FORBIDDEN_TOKENS if tok in blob]
    if hits:
        raise RuntimeError(f"Forensic check FAILED for {path.name}: {hits}")


def forensic_check_scene(label: str) -> None:
    parts = (
        [o.name for o in bpy.context.scene.objects]
        + [m.name for m in bpy.data.materials]
        + [i.name for i in bpy.data.images]
    )
    blob = " ".join(parts).lower()
    hits = [tok for tok in FORBIDDEN_TOKENS if tok in blob]
    if hits:
        raise RuntimeError(f"Forensic scene check FAILED for {label}: {hits}")


def make_materials() -> dict[str, bpy.types.Material]:
    mats = {}
    for name, (rgb, rough, metal) in PALETTE.items():
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metal
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        mats[name] = mat
    return mats


def import_clean(path: Path, is_fbx: bool = False) -> tuple[list[bpy.types.Object], dict[str, list[str]]]:
    if not is_fbx:
        forensic_check_glb(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if is_fbx:
        bpy.ops.import_scene.fbx(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()
    forensic_check_scene(path.name)

    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    drop_set = set()
    orig_mats: dict[str, list[str]] = {}
    for o in meshes:
        wm = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = wm
        if len(o.data.polygons) == 0:
            drop_set.add(o)
        else:
            orig_mats[o.name] = [m.name.lower() if m else "" for m in o.data.materials]

    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or o in drop_set:
            bpy.data.objects.remove(o, do_unlink=True)

    kept = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in kept:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        while o.data.uv_layers:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        while o.data.color_attributes:
            o.data.color_attributes.remove(o.data.color_attributes[0])
        if hasattr(o.data, "has_custom_normals") and o.data.has_custom_normals:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            try:
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
            except Exception:
                pass

    for col in (bpy.data.images, bpy.data.textures, bpy.data.cameras, bpy.data.lights, bpy.data.actions):
        for item in list(col):
            col.remove(item, do_unlink=True)
    return kept, orig_mats


def bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    mn = Vector((1e18, 1e18, 1e18))
    mx = Vector((-1e18, -1e18, -1e18))
    for o in objs:
        for v in o.data.vertices:
            c = v.co
            mn.x, mn.y, mn.z = min(mn.x, c.x), min(mn.y, c.y), min(mn.z, c.z)
            mx.x, mx.y, mx.z = max(mx.x, c.x), max(mx.y, c.y), max(mx.z, c.z)
    return mn, mx


def tri_count(obj: bpy.types.Object) -> int:
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def clean_obj(obj: bpy.types.Object, weld_dist: float = 0.001, recalc_normals: bool = False) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld_dist)
    bmesh.ops.dissolve_degenerate(bm, dist=max(weld_dist * 0.5, 1e-6), edges=list(bm.edges))
    loose_e = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    zero_f = [f for f in bm.faces if f.calc_area() < 1e-8]
    if zero_f:
        bmesh.ops.delete(bm, geom=zero_f, context="FACES")
    if recalc_normals and bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def decimate_to(obj: bpy.types.Object, target_tris: int, min_keep: int = 36) -> None:
    cur = tri_count(obj)
    if cur <= target_tris or cur <= min_keep:
        return
    mod = obj.modifiers.new("Dec", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = max(min_keep / cur, min(1.0, target_tris / cur))
    mod.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    clean_obj(obj, weld_dist=0.0005)


def normalize_align(objs: list[bpy.types.Object], rot_z_deg: float, axis_idx: int, target_m: float) -> float:
    rot = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
    for o in objs:
        o.data.transform(rot)
        o.data.update()
    mn, mx = bounds(objs)
    cx = 0.5 * (mn.x + mx.x)
    cy = 0.5 * (mn.y + mx.y)
    span = max(mx[axis_idx] - mn[axis_idx], 1e-4)
    scale = target_m / span
    xf = Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Translation((-cx, -cy, -mn.z))
    for o in objs:
        o.data.transform(xf)
        o.data.update()
    return scale


def assign_materials(obj: bpy.types.Object, mats: dict[str, bpy.types.Material],
                     orig_mat_names: list[str], classifier) -> None:
    used: list[str] = []
    idx_map: dict[str, int] = {}
    roles: list[int] = []
    for p in obj.data.polygons:
        om = orig_mat_names[p.material_index] if 0 <= p.material_index < len(orig_mat_names) else ""
        r = classifier(p.center, p.normal, obj.name.lower(), om)
        if r not in idx_map:
            idx_map[r] = len(used)
            used.append(r)
        roles.append(idx_map[r])
    obj.data.materials.clear()
    for r in used:
        obj.data.materials.append(mats[r])
    for p, ri in zip(obj.data.polygons, roles):
        p.material_index = ri


def join_single_model(name: str, smooth_roles: set[str]) -> bpy.types.Object:
    """Join all scene meshes into ONE multi-material object so Airfield.cs FindFirstMesh captures all slots."""
    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH" and len(o.data.polygons) > 0]
    for o in list(bpy.context.scene.objects):
        if o not in meshes:
            bpy.data.objects.remove(o, do_unlink=True)
    assert meshes, f"{name}: no meshes left to join!"
    if len(meshes) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in meshes:
            o.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active if len(meshes) > 1 else meshes[0]
    res.name = name
    res.data.name = name
    # Remove any unused material slots
    used_indices = sorted({p.material_index for p in res.data.polygons})
    if len(used_indices) < len(res.data.materials):
        old_mats = [res.data.materials[i] for i in used_indices]
        remap = {old_i: new_i for new_i, old_i in enumerate(used_indices)}
        for p in res.data.polygons:
            p.material_index = remap[p.material_index]
        res.data.materials.clear()
        for m in old_mats:
            res.data.materials.append(m)
    for p in res.data.polygons:
        m = res.data.materials[p.material_index] if 0 <= p.material_index < len(res.data.materials) else None
        p.use_smooth = (m is not None and m.name in smooth_roles)
    # Remove orphaned unused materials
    active_mats = set(res.data.materials)
    for m in list(bpy.data.materials):
        if m not in active_mats:
            bpy.data.materials.remove(m, do_unlink=True)
    res.data.update()
    return res


def build_flak_88_18() -> None:
    """8.8 cm Flak 18 heavy AA gun on cruciform carriage (+Y forward in Blender -> -Z in Godot)."""
    src = RAW_DIR / "anti-aircraft_gun_8.8_cm_flak_18.glb"
    objs, orig_mats = import_clean(src)
    # Barrel points +X in raw GLB -> rotate +90 deg around Z so barrel points +Y (-Z in glTF/Godot).
    scale = normalize_align(objs, rot_z_deg=90.0, axis_idx=1, target_m=7.60)
    print(f"  [flak-88-18] scale={scale:.4f}")

    for o in objs:
        clean_obj(o, weld_dist=0.001)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, oname: str, _om: str) -> str:
        if "gun_01_" in oname:
            return "FlakGunmetal"
        if "gun_02_" in oname:
            return "FlakPanzergrau" if c.z > 1.85 else "FlakGunmetal"
        if "gun_07_" in oname:
            return "FlakIronDark"
        if "gun_08_" in oname:
            return "FlakDunkelgelb"
        if "gun_04_" in oname:
            return "FlakDunkelgelbDark"
        if "gun_03_" in oname:
            if c.z < 0.72:
                return "FlakDunkelgelbDark"
            if abs(c.x) > 0.65:
                return "FlakIronDark"
            return "FlakPanzergrau" if c.y < -0.55 else "FlakDunkelgelbDark"
        if "gun_05_" in oname or "gun_06_" in oname:
            return "FlakIronDark" if c.z < 0.30 and (abs(c.x) > 2.3 or abs(c.y) > 2.3) else "FlakDunkelgelb"
        return "FlakDunkelgelb"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    join_single_model("Flak88_18", smooth_roles={"FlakGunmetal", "FlakPanzergrau"})


def build_raf_j_hangar() -> None:
    """RAF Type J Bomber Hangar (76.0 m length x 52.3 m width x 14.0 m height, doors on +Y/-Y)."""
    src = RAW_DIR / "j_type_hanger.glb"
    objs, orig_mats = import_clean(src)

    # Clip the Wings 3D underground skirt cleanly at Z = 0.0 so doors sit flush on ground Y = 0.
    for o in objs:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=1e-4,
            plane_co=(0.0, 0.0, 0.0),
            plane_no=(0.0, 0.0, 1.0),
            clear_inner=True,
            clear_outer=False,
        )
        bm.normal_update()
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        clean_obj(o, weld_dist=0.005)

    scale = normalize_align(objs, rot_z_deg=0.0, axis_idx=1, target_m=76.0)
    mn, mx = bounds(objs)
    sz = mx - mn
    print(f"  [raf-j-hangar] scale={scale:.4f}, size={[round(v, 2) for v in sz]}")

    mats = make_materials()
    hx = 0.5 * sz.x
    hy = 0.5 * sz.y

    def cls(c: Vector, n: Vector, _oname: str, _om: str) -> str:
        # Door-pocket outrigger steel gantries outside the main flanks or above annex eaves
        if abs(c.y) > hy - 1.2 and abs(c.x) > hx - 5.0:
            return "RafSteelDark"
        # Side brick workshop/office annexes along both flanks (lower side bays outside main hangar span)
        if abs(c.x) > hx - 6.8 and c.z < 5.6:
            return "RafBrick"
        # Exposed roof truss buttresses above side annexes
        if abs(c.x) > hx - 7.8 and 5.4 <= c.z <= 10.6 and abs(n.z) < 0.72:
            return "RafSteelDark"
        # End sliding hangar doors & overhead door track header
        if abs(c.y) > hy - 2.6:
            if c.z > 8.6 and abs(n.z) < 0.5:
                return "RafSteelDark"
            if c.z <= 8.6:
                return "RafDoorGreen"
        # Arched Belfast-truss corrugated roof
        if c.z > 8.8 or n.z > 0.45:
            return "RafCamoSlate"
        return "RafDoorGreen"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    # Add a thin concrete apron plinth slab flush at Z = 0.0..0.10 m under the hangar footprint
    bm_pad = bmesh.new()
    bmesh.ops.create_cube(
        bm_pad,
        size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, 0.05)) @ Matrix.Diagonal((sz.x, sz.y, 0.10, 1.0)),
    )
    pad_mesh = bpy.data.meshes.new("_ConcreteApron")
    bm_pad.to_mesh(pad_mesh)
    bm_pad.free()
    pad_mesh.materials.append(mats["ConcreteApron"])
    pad_obj = bpy.data.objects.new("_ConcreteApron", pad_mesh)
    bpy.context.scene.collection.objects.link(pad_obj)

    join_single_model("RafTypeJHangar", smooth_roles={"RafCamoSlate"})


def build_casemate_bunker() -> None:
    """WW2 concrete casemate bunker (photogrammetry scan cleaned, skirt-trimmed, grounded Y=0)."""
    src = RAW_DIR / "bunker_o323a-160_z.glb"
    objs, _ = import_clean(src)

    # Drop tiny stray 2-tri material0 fragment from scene and join scan chunks into one mesh
    kept_objs = []
    for o in objs:
        if tri_count(o) <= 20:
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            kept_objs.append(o)
    objs = kept_objs
    if len(objs) > 1:
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active if len(objs) > 1 else objs[0]

    # Center around the concrete bunker roof centroid and rotate -3.3 deg so front blast wall faces +Y.
    zs = sorted(v.co.z for v in obj.data.vertices)
    z_floor_est = zs[len(zs) // 5]  # p20 ~= ground level around bunker base
    roof_pts = [v.co for v in obj.data.vertices if v.co.z > z_floor_est + 1.8]
    rcx = sum(p.x for p in roof_pts) / len(roof_pts)
    rcy = sum(p.y for p in roof_pts) / len(roof_pts)
    xf_pre = Matrix.Rotation(math.radians(-3.3), 4, "Z") @ Matrix.Translation((-rcx, -rcy, -z_floor_est))
    obj.data.transform(xf_pre)
    obj.data.update()

    # Cleanly clip away jagged outer photogrammetry ground skirt using 8-sided chamfered boundary
    # plus bottom plane at Z = 0.0 so zero floating scan edges remain!
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    clip_planes = [
        # (point, inward_normal) -- clear_inner=True removes everything on the -normal side!
        (( 4.55,  0.00, 0.0), (-1.0,  0.0, 0.0)),  # +X outer limit
        ((-4.55,  0.00, 0.0), ( 1.0,  0.0, 0.0)),  # -X outer limit
        (( 0.00,  2.65, 0.0), ( 0.0, -1.0, 0.0)),  # +Y front blast berm limit
        (( 0.00, -4.15, 0.0), ( 0.0,  1.0, 0.0)),  # -Y rear chicane entry limit
        (( 3.70,  2.20, 0.0), (-0.707, -0.707, 0.0)),  # chamfered NE corner
        ((-3.70,  2.20, 0.0), ( 0.707, -0.707, 0.0)),  # chamfered NW corner
        (( 3.75, -3.35, 0.0), (-0.707,  0.707, 0.0)),  # chamfered SE corner
        ((-3.75, -3.35, 0.0), ( 0.707,  0.707, 0.0)),  # chamfered SW corner
        (( 0.00,  0.00, 0.0), ( 0.0,  0.0, 1.0)),  # ground cut Z = 0
    ]
    for co, no in clip_planes:
        bmesh.ops.bisect_plane(
            bm,
            geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=1e-4,
            plane_co=co,
            plane_no=no,
            clear_inner=True,
            clear_outer=False,
        )

    # Pull boundary verts close to ground cleanly down to Z = 0.0 and close underside with solid skirt walls
    boundary_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    for e in boundary_edges:
        for v in e.verts:
            if v.co.z < 0.75 and (abs(v.co.x) > 4.2 or v.co.y > 2.4 or v.co.y < -3.6):
                v.co.z = 0.0

    # Extrude any remaining elevated outer boundary down to Z = 0.0 so the bunker has zero floating rim
    elevated_be = [
        e for e in bm.edges
        if len(e.link_faces) == 1
        and (e.verts[0].co.z > 0.02 or e.verts[1].co.z > 0.02)
        and (abs(e.verts[0].co.x) > 3.6 or abs(e.verts[0].co.y) > 2.2)
    ]
    if elevated_be:
        ret = bmesh.ops.extrude_edge_only(bm, edges=elevated_be)
        new_verts = [g for g in ret["geom"] if isinstance(g, bmesh.types.BMVert)]
        for v in new_verts:
            v.co.z = 0.0

    # Weld chunk seams and clear materials before solidify + voxel remesh
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=0.02)
    bmesh.ops.dissolve_degenerate(bm, dist=0.005, edges=list(bm.edges))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Clear materials before remesh/decimation so scan chunk seams never block collapse
    obj.data.materials.clear()

    # Give the open single-sided photogrammetry shell real thickness (0.35 m inward) so
    # voxel remesh preserves 100% of the bunker roof, blast ears, embrasures, and chicane!
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    sol = obj.modifiers.new("Solidify", type="SOLIDIFY")
    sol.thickness = 0.35
    sol.offset = -1.0
    bpy.ops.object.modifier_apply(modifier=sol.name)

    rm = obj.modifiers.new("VoxelRemesh", type="REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = 0.08
    rm.use_smooth_shade = False
    bpy.ops.object.modifier_apply(modifier=rm.name)

    # Clip bottom dead-flat at Z = 0.12 (removing bottom solidify/voxel overhang) and shift to Z = 0.0
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        dist=1e-4,
        plane_co=(0.0, 0.0, 0.12),
        plane_no=(0.0, 0.0, 1.0),
        clear_inner=True,
        clear_outer=False,
    )
    bot_edges = [e for e in bm.edges if len(e.link_faces) == 1]
    if bot_edges:
        bmesh.ops.contextual_create(bm, geom=bot_edges)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Keep only the largest connected component BEFORE decimation (drops inner solidify shell & pebbles)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    visited = set()
    islands: list[list[bmesh.types.BMVert]] = []
    for v in bm.verts:
        if v.index in visited:
            continue
        stack = [v]
        comp = []
        visited.add(v.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.link_edges:
                nb = e.other_vert(cur)
                if nb.index not in visited:
                    visited.add(nb.index)
                    stack.append(nb)
        islands.append(comp)
    islands.sort(key=len, reverse=True)
    if len(islands) > 1:
        drop_v = [v for comp in islands[1:] for v in comp]
        bmesh.ops.delete(bm, geom=drop_v, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

    # Collapse decimate watertight remeshed outer bunker cleanly to ~8,400 tris
    decimate_to(obj, 8400, min_keep=5800)
    clean_obj(obj, weld_dist=0.004, recalc_normals=True)

    scale = normalize_align([obj], rot_z_deg=0.0, axis_idx=0, target_m=9.60)
    mn, mx = bounds([obj])
    sz = mx - mn
    print(f"  [casemate-bunker] scale={scale:.4f}, size={[round(v, 2) for v in sz]}, tris={tri_count(obj):,}")

    mats = make_materials()

    def cls(c: Vector, n: Vector, _oname: str, _om: str) -> str:
        # Low sloped earthen camouflage berm around concrete base (never climbing vertical walls)
        if c.z < 0.44 and (n.z > 0.30 or abs(c.x) > 3.95 or c.y > 1.95 or c.y < -2.65):
            return "BunkerEarth"
        # Dark recessed flank embrasure slots & rear chicane doorway
        if 0.85 <= c.z <= 1.85 and (
            (c.y < -1.35 and abs(c.x) < 1.15 and abs(n.z) < 0.4)
            or (2.85 < abs(c.x) < 3.65 and -0.45 < c.y < 1.15 and abs(n.x) > 0.55)
        ):
            return "BunkerConcreteDark"
        # Mossy/camouflaged concrete blast roof top
        if c.z > sz.z - 0.52 and n.z > 0.68:
            return "BunkerRoofCamo"
        return "BunkerConcrete"

    assign_materials(obj, mats, [], cls)
    join_single_model("CasemateBunker", smooth_roles={"BunkerConcrete", "BunkerRoofCamo", "BunkerEarth"})


def build_french_house_ww2() -> None:
    """Battle-damaged 1944 Norman 2-storey stone/plaster farmhouse (+Y front facade in Blender)."""
    fbx_path = SCRATCH_DIR / "french-house-ww2" / "source" / "French House.fbx"
    if not fbx_path.exists():
        fbx_path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(RAW_DIR / "french-house-ww2.zip") as zf:
            zf.extract("source/French House.fbx", SCRATCH_DIR / "french-house-ww2")

    objs, orig_mats = import_clean(fbx_path, is_fbx=True)

    # Remove stray loose wood debris lying far in front of house (y < -3.05 before 180-deg rotate)
    for o in objs:
        if "wood" in o.name.lower():
            bm = bmesh.new()
            bm.from_mesh(o.data)
            drop_f = [f for f in bm.faces if f.calc_center_median().y < -3.05]
            if drop_f:
                bmesh.ops.delete(bm, geom=drop_f, context="FACES")
            bm.normal_update()
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()

    # Rotate 180 deg around Z so the main front facade (arched doors + shutters) faces +Y (-Z in Godot).
    scale = normalize_align(objs, rot_z_deg=180.0, axis_idx=0, target_m=8.30)
    print(f"  [french-house-ww2] scale={scale:.4f}")

    # Targeted per-object decimation: keep walls (house_Baked), beams, floors 100% intact;
    # simplify only hyper-dense shutters (23k) and individual roof tiles (20k) cleanly!
    for o in objs:
        clean_obj(o, weld_dist=0.002)
        nm = o.name.lower()
        if "wood" in nm:
            decimate_to(o, 4400, min_keep=3200)
        elif "roof" in nm:
            decimate_to(o, 3000, min_keep=2000)
        elif "stones" in nm:
            decimate_to(o, 1800, min_keep=1000)
        elif "planks" in nm:
            decimate_to(o, 850, min_keep=400)

    mats = make_materials()

    def cls(_c: Vector, _n: Vector, oname: str, _om: str) -> str:
        if "stones" in oname:
            return "NormanStone"
        if "roof" in oname:
            return "NormanSlate"
        if "wood" in oname:
            return "ShutterWood"
        if "beams" in oname or "planks" in oname:
            return "TimberBeam"
        if "first_floor" in oname or "ceiling" in oname or "pavement" in oname:
            return "InteriorDark"
        return "NormanPlaster"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    join_single_model("FrenchHouseWW2", smooth_roles=set())


BUILDERS = {
    "flak-88-18": build_flak_88_18,
    "raf-j-hangar": build_raf_j_hangar,
    "casemate-bunker": build_casemate_bunker,
    "french-house-ww2": build_french_house_ww2,
}


def export_and_verify(slug: str) -> dict:
    out_rel, axis_idx, target_m, tol_m, min_tris, max_tris, max_bytes = SPECS[slug]
    out_glb = ROOT / out_rel
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = bounds(meshes)
    shift = Matrix.Translation((-0.5 * (mn.x + mx.x), -0.5 * (mn.y + mx.y), -mn.z))
    for o in meshes:
        o.data.transform(shift)
        o.data.update()
        o.data.validate(verbose=False)
    mn, mx = bounds(meshes)
    sz = mx - mn

    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
        export_animations=False,
        export_cameras=False,
        export_lights=False,
    )

    n_bytes = out_glb.stat().st_size
    with out_glb.open("rb") as fp:
        magic, ver, _ = struct.unpack("<4sII", fp.read(12))
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    assert magic == b"glTF" and ver == 2
    n_imgs = len(gltf.get("images", []))
    n_tex = len(gltf.get("textures", []))
    n_samp = len(gltf.get("samplers", []))
    n_meshes = len(gltf.get("meshes", []))
    n_mats = len(gltf.get("materials", []))
    acc = gltf.get("accessors", [])
    tris = sum(
        acc[pr["indices"]]["count"] // 3
        for m in gltf.get("meshes", [])
        for pr in m.get("primitives", [])
        if pr.get("mode", 4) == 4
    )
    pos_accs = [
        acc[pr["attributes"]["POSITION"]]
        for m in gltf.get("meshes", [])
        for pr in m.get("primitives", [])
    ]
    gmin = [round(min(a["min"][i] for a in pos_accs), 3) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 3) for i in range(3)]
    print(
        f"[{slug}] {tris:,} tris, {n_bytes:,} B, meshes={n_meshes}, mats={n_mats}, "
        f"imgs={n_imgs}, tex={n_tex}, samp={n_samp}, "
        f"sizeX={sz.x:.2f}m, sizeY={sz.y:.2f}m, sizeZ={sz.z:.2f}m, "
        f"glTF_min={gmin}, glTF_max={gmax}"
    )
    assert n_imgs == 0 and n_tex == 0 and n_samp == 0, f"{slug}: texture leak!"
    assert n_meshes == 1, f"{slug}: expected 1 joined mesh, got {n_meshes}"
    assert 1 <= n_mats <= 6, f"{slug}: mats {n_mats} outside [1, 6]"
    assert n_bytes <= max_bytes, f"{slug}: {n_bytes} > {max_bytes}"
    assert abs(gmin[1]) <= 0.01, f"{slug}: ground Y={gmin[1]} != 0"
    assert abs(sz[axis_idx] - target_m) <= tol_m, f"{slug}: dim[{axis_idx}]={sz[axis_idx]:.2f} != {target_m:.2f}"
    assert min_tris <= tris <= max_tris, f"{slug}: tris {tris} outside [{min_tris}, {max_tris}]"
    return {
        "slug": slug,
        "path": out_rel,
        "tris": tris,
        "bytes": n_bytes,
        "mats": n_mats,
        "images": n_imgs,
        "gltf_min": gmin,
        "gltf_max": gmax,
        "size_xyz_blender": [round(sz.x, 2), round(sz.y, 2), round(sz.z, 2)],
    }


def render_sanity(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = bounds(meshes)
    sz = mx - mn
    ctr = (mn + mx) * 0.5
    md = max(sz.x, sz.y, sz.z)

    # Neutral ground reference slab at Z = 0.0 to verify zero floating / zero underground clipping
    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.7, md * 1.7, 0.08, 1.0)),
    )
    gm = bpy.data.meshes.new("_GroundRef")
    bm.to_mesh(gm)
    bm.free()
    gmat = bpy.data.materials.new("_GroundRefMat")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.24, 0.26, 0.19, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.94
    gm.materials.append(gmat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("_GroundRef", gm))

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.render.resolution_x = 800
    scene.render.resolution_y = 480
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.74, 0.81, 0.89, 1.0)
    bg.inputs["Strength"].default_value = 1.10
    ld = bpy.data.lights.new("Sun", type="SUN")
    ld.energy = 3.2
    lo = bpy.data.objects.new("Sun", ld)
    lo.rotation_euler = (0.62, 0.25, -0.72)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("Cam")
    cd.type = "ORTHO"
    cd.clip_start, cd.clip_end = max(0.05, md * 0.002), md * 10.0
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    scene.camera = co
    dist = md * 2.2
    # 3/4 front-right view (+X, +Y in Blender, since +Y is forward!)
    co.location = ctr + Vector((dist * 0.65, dist * 0.65, dist * 0.42))
    # Frame both horizontal span and vertical height comfortably inside 800x480 (1.667:1) ortho viewport
    cd.ortho_scale = max(md * 1.25, sz.z * 2.25)
    co.rotation_euler = (ctr - co.location).normalized().to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(render_dir / f"{slug}_34.png")
    bpy.ops.render.render(write_still=True)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all",) + tuple(BUILDERS.keys()), default="all")
    parser.add_argument("--render-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    targets = list(BUILDERS.keys()) if args.only == "all" else [args.only]
    results = []
    for slug in targets:
        print("=" * 72)
        print(f"ADAPTING {slug}")
        BUILDERS[slug]()
        res = export_and_verify(slug)
        results.append(res)
        if args.render_dir is not None:
            render_sanity(slug, args.render_dir)
    print("SUMMARY:", json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
