"""Adapt 5 forensically vetted CC BY 4.0 Sketchfab train GLBs for Iron Skies.

Inputs (local /home/pavel/Downloads/, never committed):
  1. br_01_german_steam_locomotive.glb           -> loco-br01.glb            (14.5 m, 8k-12k tris, <= 0.8 MB)
  2. liberty_express_no._14_1910_-_train_engine.glb -> loco-allied-pacific.glb (13.5 m, 8k-10k tris, <= 0.8 MB)
  3. mayo_lumber_company_no_3.glb                -> loco-shunter.glb         (11.6 m, 6k-9k tris,  <= 0.7 MB)
  4. 7429a1a517414fe58449f090232805fd.glb        -> coach-passenger.glb      (18.6 m, 3k-5k tris,  <= 0.5 MB)
  5. flatbed_railroad_car.glb                    -> flatbed-car.glb          (11.2 m, 3k-4k tris,  <= 0.4 MB)

Strips ALL embedded images/textures, UVs, color attributes, cameras, lights, empties,
tracks, rails, sleepers, ground slabs, museum bases, separate tenders (on BR 01 so
tender-br52.glb couples behind it), and coach interiors. Applies clean ADR-0015
colour-only Principled BSDF WW2 palettes.

Coordinate convention (matching TrainRenderer.cs and build_ww2_rolling_stock.py):
  - Blender: +X forward (nose/front), +Z up, -Y right, wheel tread bottom Z = 0.0,
             centred at X = 0 (mid-car) and Y = 0 (1.435 m track centreline).
  - glTF Y-up export: +X forward, +Y up, +Z right, railhead at Y = 0.0.

Usage (one Blender subprocess per GLB to stay well within memory):
  flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
      --python tools/blender/vehicles/adapt_ccby_trains.py -- \\
      --only loco-br01 --render-dir /tmp/train-sanity/adapted
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "trains"
DOWNLOADS = Path("/home/pavel/Downloads")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "vehicle#", "hp_bow", "hp_stern", "mp_gm",
    "mp_cm", "_dds", "not my model",
)

# Original ADR-0015 colour-only PBR WW2 railway palettes (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "Anthracite":      ((0.042, 0.045, 0.050), 0.56, 0.36),  # BR 01 boiler / cab
    "SmokeboxSteel":   ((0.068, 0.072, 0.079), 0.44, 0.72),  # Dark steel smokebox / rods
    "RedOxideChassis": ((0.180, 0.024, 0.020), 0.58, 0.28),  # #6E1F1A DRB chassis & wheels
    "SteelTyre":       ((0.280, 0.290, 0.310), 0.32, 0.88),
    "BrassTrim":       ((0.500, 0.350, 0.140), 0.34, 0.84),
    "AlliedOlive":     ((0.065, 0.092, 0.058), 0.64, 0.24),  # Dark British/Allied olive-green
    "AlliedCharcoal":  ((0.036, 0.039, 0.044), 0.60, 0.42),
    "ShunterSoot":     ((0.038, 0.040, 0.044), 0.72, 0.34),  # Weathered charcoal/soot shunter
    "ShunterIron":     ((0.068, 0.070, 0.075), 0.60, 0.56),
    "ShunterRoof":     ((0.026, 0.028, 0.031), 0.82, 0.18),
    "CoachGreen":      ((0.038, 0.078, 0.046), 0.68, 0.18),  # Dark European railway green
    "CoachRoof":       ((0.058, 0.062, 0.068), 0.84, 0.14),  # Dark slate roof
    "CoachGlass":      ((0.016, 0.028, 0.038), 0.16, 0.68),  # Darkened window panes
    "ChassisBlack":    ((0.030, 0.032, 0.036), 0.70, 0.46),
    "DeckTimber":      ((0.165, 0.114, 0.068), 0.88, 0.04),  # Weathered timber flatbed deck
    "LampGlass":       ((0.400, 0.360, 0.260), 0.22, 0.15),
    "CabTimber":       ((0.125, 0.082, 0.048), 0.88, 0.04),
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (target_length_m, min_tris, max_tris, max_bytes)
    "loco-br01":           (14.5, 8000, 12000, 800_000),
    "loco-allied-pacific": (13.5, 8000, 10000, 800_000),
    "loco-shunter":        (11.6, 6000,  9000, 700_000),
    "coach-passenger":     (18.6, 3000,  5000, 500_000),
    "flatbed-car":         (11.2, 3000,  4000, 400_000),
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


def import_clean(path: Path, drop_substrings: tuple[str, ...] = ()) -> list[bpy.types.Object]:
    forensic_check_glb(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))

    # Bake world transforms, detach empties, drop non-meshes & matching names.
    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    drop_set = set()
    for o in meshes:
        wm = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = wm
        nl = o.name.lower()
        if len(o.data.polygons) == 0 or any(s in nl for s in drop_substrings):
            drop_set.add(o)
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

    for col in (bpy.data.images, bpy.data.textures, bpy.data.cameras, bpy.data.lights):
        for item in list(col):
            col.remove(item, do_unlink=True)
    return kept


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


def clean_obj(obj: bpy.types.Object, weld_dist: float = 0.0, dedup_coplanar: bool = False,
              dedup_ignore_sign: bool = False) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld_dist)
    bmesh.ops.dissolve_degenerate(bm, dist=max(weld_dist * 0.5, 1e-6), edges=list(bm.edges))
    if dedup_coplanar:
        bm.faces.ensure_lookup_table()
        seen: dict[tuple[int, ...], bmesh.types.BMFace] = {}
        drop = []
        for f in bm.faces:
            c, n = f.calc_center_median(), f.normal
            if dedup_ignore_sign:
                an = n if (n.x, n.y, n.z) >= (-n.x, -n.y, -n.z) else -n
                key = (round(c.x * 12), round(c.y * 12), round(c.z * 12), round(an.x * 3), round(an.y * 3), round(an.z * 3))
                prev = seen.get(key)
                if prev is None:
                    seen[key] = f
                else:
                    # Keep face pointing outward from Y=0 centreline / Z=0 base.
                    out_cur = n.y * c.y + n.z * (c.z - 1.5)
                    out_prv = prev.normal.y * c.y + prev.normal.z * (c.z - 1.5)
                    if out_cur > out_prv:
                        drop.append(prev)
                        seen[key] = f
                    else:
                        drop.append(f)
            else:
                key = (round(c.x * 20), round(c.y * 20), round(c.z * 20), round(n.x * 4), round(n.y * 4), round(n.z * 4))
                if key in seen:
                    drop.append(f)
                else:
                    seen[key] = f
        if drop:
            bmesh.ops.delete(bm, geom=drop, context="FACES")
    loose_e = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    zero_f = [f for f in bm.faces if f.calc_area() < 1e-8]
    if zero_f:
        bmesh.ops.delete(bm, geom=zero_f, context="FACES")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def delete_faces_pred(obj: bpy.types.Object, pred) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    drop = [f for f in bm.faces if pred(f)]
    n = len(drop)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    loose_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return n


def decimate_to(obj: bpy.types.Object, target_tris: int, min_keep: int = 80) -> None:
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
    clean_obj(obj)


def normalize_align(objs: list[bpy.types.Object], rot_z_deg: float, target_length_m: float) -> float:
    rot = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
    for o in objs:
        o.data.transform(rot)
        o.data.update()
    mn, mx = bounds(objs)
    cx = 0.5 * (mn.x + mx.x)
    cy = 0.5 * (mn.y + mx.y)
    scale = target_length_m / (mx.x - mn.x)
    xf = Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Translation((-cx, -cy, -mn.z))
    for o in objs:
        o.data.transform(xf)
        o.data.update()
    return scale


def assign_materials(obj: bpy.types.Object, mats: dict[str, bpy.types.Material], classifier) -> None:
    used: list[str] = []
    idx_map: dict[str, int] = {}
    roles: list[int] = []
    for p in obj.data.polygons:
        r = classifier(p.center, p.normal, obj.name.lower())
        if r not in idx_map:
            idx_map[r] = len(used)
            used.append(r)
        roles.append(idx_map[r])
    obj.data.materials.clear()
    for r in used:
        obj.data.materials.append(mats[r])
    for p, ri in zip(obj.data.polygons, roles):
        p.material_index = ri


def regroup_by_material(mats: dict[str, bpy.types.Material], smooth_roles: set[str]) -> list[bpy.types.Object]:
    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    split: list[bpy.types.Object] = []
    for o in meshes:
        if len(o.data.polygons) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        if len(o.material_slots) > 1:
            bpy.ops.object.select_all(action="DESELECT")
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.mesh.separate(type="MATERIAL")
            split.extend(bpy.context.selected_objects)
        else:
            split.append(o)

    groups: dict[str, list[bpy.types.Object]] = {}
    for o in split:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else "ChassisBlack"
        groups.setdefault(mname, []).append(o)

    out: list[bpy.types.Object] = []
    for mname, items in groups.items():
        if len(items) == 1:
            res = items[0]
        else:
            bpy.ops.object.select_all(action="DESELECT")
            for it in items:
                it.select_set(True)
            bpy.context.view_layer.objects.active = items[0]
            bpy.ops.object.join()
            res = bpy.context.view_layer.objects.active
        res.name = mname
        res.data.name = mname
        res.data.materials.clear()
        res.data.materials.append(mats[mname])
        smooth = mname in smooth_roles
        for p in res.data.polygons:
            p.material_index = 0
            p.use_smooth = smooth
        res.data.update()
        out.append(res)
    return out


def build_loco_br01() -> None:
    src = DOWNLOADS / "br_01_german_steam_locomotive.glb"
    # Strip track sleepers, rails, ground plane, separate tender, and tender coal.
    objs = import_clean(
        src,
        drop_substrings=("polysurface", "schiene", "booooooden", "boden", "kohletender", "comp4_cole_0"),
    )
    # Clip tender wheels/bogies/frame/drawbar shard/rear lamps (raw X < -1.66 trims stray drawbar).
    for nm in ("comp4_rader_0", "comp4_emission_0"):
        o = bpy.data.objects.get(nm)
        if o:
            removed = delete_faces_pred(o, lambda f: f.calc_center_median().x < -1.66)
            print(f"  [loco-br01] trimmed {removed} tender faces from {nm}")

    # Scale/align first so decimation/classification operate in true metres (+X forward, Z=0 railhead).
    scale = normalize_align(objs, rot_z_deg=0.0, target_length_m=14.5)
    print(f"  [loco-br01] scale={scale:.4f}")

    # Targeted per-part decimation budgets (sum ~11.6k tris <= 12k, smooth deflectors & boiler).
    part_budgets = {
        "comp4_rader_0": 5700,
        "comp4_kessel_0": 3700,
        "comp4_haus_0": 1700,
        "comp4_emission_0": 240,
        "comp4_holz_0": 120,
        "comp4_cole2_0": 60,
        "comp4_glass_0": 46,
    }
    for o in list(objs):
        clean_obj(o, weld_dist=0.002)
        tgt = part_budgets.get(o.name, 200)
        before = tri_count(o)
        decimate_to(o, tgt, min_keep=min(before, 40))
        print(f"  [loco-br01] {o.name:20s}: {before:6d} -> {tri_count(o):5d} tris")

    mats = make_materials()

    def cls(c: Vector, _n: Vector, oname: str) -> str:
        if "rader" in oname:
            # Steam cylinders, smokebox rods & tyre rims dark steel; chassis & spokes red-oxide.
            if abs(c.y) > 0.72 and c.x > 3.6 and c.z < 1.78:
                return "SmokeboxSteel"
            if abs(c.y) > 0.80 and c.z < 1.35:
                return "SmokeboxSteel"
            return "RedOxideChassis"
        if "kessel" in oname:
            # Forward smokebox & chimney & deflectors darker steel, boiler dark anthracite.
            if c.x > 4.5 or c.z > 4.15:
                return "SmokeboxSteel"
            if abs(c.y) > 1.15 and c.x > 3.6:
                return "SmokeboxSteel"
            return "Anthracite"
        if "haus" in oname:
            return "CoachRoof" if c.z > 4.05 else "Anthracite"
        if "glass" in oname:
            return "CoachGlass"
        if "emission" in oname:
            return "LampGlass"
        if "holz" in oname:
            return "CabTimber"
        return "ChassisBlack"

    for o in objs:
        assign_materials(o, mats, cls)
    regroup_by_material(mats, smooth_roles={"Anthracite", "SmokeboxSteel"})


def build_loco_allied_pacific() -> None:
    src = DOWNLOADS / "liberty_express_no._14_1910_-_train_engine.glb"
    objs = import_clean(src)
    # PCA major axis is +54.17 deg with tall smokestack on +X after -54.17 deg rotation.
    scale = normalize_align(objs, rot_z_deg=-54.17, target_length_m=13.5)
    print(f"  [loco-allied-pacific] scale={scale:.4f}")

    # Merge the two scan halves cleanly before targeted decimation to 9,200 tris.
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = "AlliedLoco"
    clean_obj(body, weld_dist=0.001)
    before = tri_count(body)
    decimate_to(body, 9700, min_keep=8000)
    print(f"  [loco-allied-pacific] {before:,} -> {tri_count(body):,} tris")

    mats = make_materials()

    def cls(c: Vector, n: Vector, _oname: str) -> str:
        # Austere WW2 Allied olive-green body + charcoal running gear, smokebox, dome caps & roof.
        if c.z < 1.28:
            return "AlliedCharcoal"
        if c.x > 4.2 and c.z > 2.35:
            return "SmokeboxSteel"
        if c.z > 3.18 and 0.0 < c.x < 3.8 and n.z > 0.35:
            return "AlliedCharcoal"
        if c.z > 2.95 and c.x < -1.0 and n.z > 0.55:
            return "CoachRoof"
        return "AlliedOlive"

    assign_materials(body, mats, cls)
    regroup_by_material(mats, smooth_roles={"AlliedOlive", "SmokeboxSteel"})


def drop_small_islands(obj: bpy.types.Object, min_faces: int = 24) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    visited = set()
    drop = []
    for f in bm.faces:
        if f in visited:
            continue
        stack = [f]
        visited.add(f)
        isl = []
        while stack:
            cur = stack.pop()
            isl.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        if len(isl) < min_faces:
            drop.extend(isl)
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
    loose_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return len(drop)


def bisect_planes(obj: bpy.types.Object, planes: list[tuple[tuple[float, float, float], tuple[float, float, float]]]) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for co, no in planes:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        if geom:
            bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-4, plane_co=co, plane_no=no, clear_inner=False, clear_outer=False)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_loco_shunter() -> None:
    src = DOWNLOADS / "mayo_lumber_company_no_3.glb"
    objs = import_clean(src)
    # Level scan (-1.44 deg PCA) and rotate 180 deg so conical smokestack faces +X!
    rot = Matrix.Rotation(math.radians(181.44), 4, "Z")
    for o in objs:
        o.data.transform(rot)
        o.data.update()

    # Strip museum ground slab, ballast, sleepers, and rails ONLY (never crop locomotive X or small islands!).
    for o in objs:
        removed = delete_faces_pred(
            o,
            lambda f: f.calc_center_median().z < 0.44 or (f.calc_center_median().z < 0.62 and abs(f.calc_center_median().y) > 1.38),
        )
        print(f"  [loco-shunter] stripped {removed} ground/rail faces from {o.name}")

    mn, mx = bounds(objs)
    cy = 0.5 * (mn.y + mx.y)
    # Trim only far-outlying ground remnants outside the locomotive footprint.
    for o in objs:
        delete_faces_pred(o, lambda f: abs(f.calc_center_median().y - cy) > 2.3)
    scale = normalize_align(objs, rot_z_deg=0.0, target_length_m=11.6)
    print(f"  [loco-shunter] scale={scale:.4f}")

    # Join scan chunks cleanly, weld barely (0.001 m), and decimate in a single collapse pass to 8,800 tris
    # so boiler, conical stack, cab, tender, and geared Shay bogies stay completely intact!
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = "ShunterBody"
    # Drop the remaining flat museum rail tongue extending forward past the front beam & ground slivers.
    rm_rail = delete_faces_pred(
        body,
        lambda f: (f.calc_center_median().z < 0.25 and f.calc_center_median().x > 4.65)
        or (f.calc_center_median().z < 0.08 and abs(f.normal.z) > 0.82),
    )
    print(f"  [loco-shunter] trimmed {rm_rail} leftover rail/ground slivers")
    normalize_align([body], rot_z_deg=0.0, target_length_m=11.6)
    clean_obj(body, weld_dist=0.001)
    before = tri_count(body)
    decimate_to(body, 8800, min_keep=7500)
    print(f"  [loco-shunter] {before:,} -> {tri_count(body):,} tris")

    mats = make_materials()

    def cls(c: Vector, n: Vector, _oname: str) -> str:
        if c.z < 1.05:
            return "ShunterIron"
        if -2.5 < c.x < 0.8 and c.z > 2.95 and n.z > 0.55:
            return "ShunterRoof"
        if c.y < -0.95 and 0.6 < c.x < 3.6 and c.z < 2.2:
            return "SmokeboxSteel"
        return "ShunterSoot"

    assign_materials(body, mats, cls)
    regroup_by_material(mats, smooth_roles={"ShunterSoot", "SmokeboxSteel"})


def build_coach_passenger() -> None:
    src = DOWNLOADS / "7429a1a517414fe58449f090232805fd.glb"
    objs = import_clean(src, drop_substrings=("carriage_indoor_0", "indoor_indoor"))
    for o in list(objs):
        if "indoor_0" in o.name.lower() or "carriage_indoor_scene_route-1_railway_carriage_indoor" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    assert len(objs) == 1, f"Expected 1 exterior coach mesh, got {[o.name for o in objs]}"
    body = objs[0]

    scale = normalize_align(objs, rot_z_deg=0.0, target_length_m=18.6)
    print(f"  [coach-passenger] scale={scale:.4f}")

    # Remove duplicate coplanar inner wall faces and any inward-facing side-wall backs.
    clean_obj(body, weld_dist=0.008, dedup_coplanar=True, dedup_ignore_sign=True)
    mn, mx = bounds([body])
    hw = 0.5 * (mx.y - mn.y)
    removed_in = delete_faces_pred(
        body,
        lambda f: (
            abs(f.calc_center_median().y) > hw * 0.72
            and 1.00 < f.calc_center_median().z < 2.90
            and abs(f.normal.y) > 0.65
            and (f.normal.y * f.calc_center_median().y) < 0.0
        ),
    )
    print(f"  [coach-passenger] removed {removed_in} inward-facing side-wall faces")

    before = tri_count(body)
    decimate_to(body, 4150, min_keep=3200)
    print(f"  [coach-passenger] {before:,} -> {tri_count(body):,} tris")

    # Measure exact outer side-wall half-width along the window band so panes sit flush (+0.020 m proud).
    side_ys = [abs(p.center.y) for p in body.data.polygons if abs(p.normal.y) > 0.85 and 1.5 < p.center.z < 2.5 and abs(p.center.x) < 6.0]
    wall_hw = sorted(side_ys)[len(side_ys) // 2] if side_ys else hw * 0.96
    print(f"  [coach-passenger] measured outer wall half-width={wall_hw:.3f} m")

    mats = make_materials()

    def cls(c: Vector, n: Vector, _oname: str) -> str:
        if c.z < 1.02:
            return "ChassisBlack"
        if c.z > 2.86 or (c.z > 2.70 and n.z > 0.45):
            return "CoachRoof"
        if abs(c.x) > 8.65:
            return "ChassisBlack"
        return "CoachGreen"

    assign_materials(body, mats, cls)

    # Remove duplicate overlapping side-wall strip around x=5.5..7.2 (speckle from double-sided vestibule wall).
    bm_c = bmesh.new(); bm_c.from_mesh(body.data)
    dup_strip = [
        f for f in bm_c.faces
        if 5.2 < f.calc_center_median().x < 7.2
        and 1.0 < f.calc_center_median().z < 2.8
        and abs(f.normal.y) > 0.85
        and (f.calc_center_median().y * f.normal.y) < 0.0
    ]
    if dup_strip:
        bmesh.ops.delete(bm_c, geom=dup_strip, context="FACES")
    bm_c.to_mesh(body.data); bm_c.free(); body.data.update()
    # Slight smooth flush overlay panel eliminates residual double-sided speckle on outer coach walls.
    bm_p = bmesh.new()
    for side in (-1.0, 1.0):
        m_pan = Matrix.Translation((0.0, side * (wall_hw + 0.006), 1.94)) @ Matrix.Diagonal((15.4, 0.008, 1.66, 1.0))
        bmesh.ops.create_cube(bm_p, size=1.0, matrix=m_pan)
    pm = bpy.data.meshes.new("CoachPanelAdd"); bm_p.to_mesh(pm); bm_p.free(); pm.materials.append(mats["CoachGreen"])
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("CoachPanelAdd", pm))

    # Add 9 crisp darkened rectangular window panes per side + subtle lower waist stripe (zero diagonal tris!).
    bm_g = bmesh.new()
    bm_f = bmesh.new()
    for side in (-1.0, 1.0):
        yw = side * (wall_hw + 0.022)
        for i in range(9):
            wx = -6.4 + i * 1.6
            # Darkened window pane
            m_win = Matrix.Translation((wx, yw, 2.16)) @ Matrix.Diagonal((1.06, 0.024, 0.68, 1.0))
            bmesh.ops.create_cube(bm_g, size=1.0, matrix=m_win)
            # Subtle dark window frame sill
            m_sill = Matrix.Translation((wx, side * (wall_hw + 0.028), 1.80)) @ Matrix.Diagonal((1.14, 0.04, 0.05, 1.0))
            bmesh.ops.create_cube(bm_f, size=1.0, matrix=m_sill)
    gm = bpy.data.meshes.new("CoachGlassAdd"); bm_g.to_mesh(gm); bm_g.free(); gm.materials.append(mats["CoachGlass"])
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("CoachGlassAdd", gm))
    fm = bpy.data.meshes.new("CoachFrameAdd"); bm_f.to_mesh(fm); bm_f.free(); fm.materials.append(mats["ChassisBlack"])
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("CoachFrameAdd", fm))

    regroup_by_material(mats, smooth_roles={"CoachRoof"})


def build_flatbed_car() -> None:
    src = DOWNLOADS / "flatbed_railroad_car.glb"
    objs = import_clean(src, drop_substrings=("plank ",))
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=11.2)
    print(f"  [flatbed-car] scale={scale:.4f}")

    budgets = {
        "wheels": 360,
        "frame and couplings": 1100,
        "flat bed_train": 800,
        "flat bed_flatbed": 260,
    }
    for o in objs:
        clean_obj(o, weld_dist=0.002)
        # Narrow wide stylized wheelsets slightly along Y so treads sit right on 1.435 m gauge rails!
        if "wheels" in o.name.lower():
            o.data.transform(Matrix.Diagonal((1.0, 0.70, 1.0, 1.0)))
            o.data.update()
        nl = o.name.lower()
        tgt = 300
        for key, val in budgets.items():
            if key in nl:
                tgt = val
                break
        before = tri_count(o)
        decimate_to(o, tgt, min_keep=min(before, 80))
        print(f"  [flatbed-car] {o.name:30s}: {before:5d} -> {tri_count(o):5d} tris")

    mats = make_materials()

    def cls(c: Vector, n: Vector, oname: str) -> str:
        # Timber ONLY on pure horizontal top deck (no diagonal brown split across end apron!).
        if "flat bed_flatbed" in oname and n.z > 0.85 and c.z > 0.72:
            return "DeckTimber"
        if "wheels" in oname:
            return "SteelTyre" if abs(c.y) > 0.62 and n.z < 0.25 else "ChassisBlack"
        return "ChassisBlack"

    for o in objs:
        assign_materials(o, mats, cls)
    regroup_by_material(mats, smooth_roles={"SteelTyre"})


BUILDERS = {
    "loco-br01": build_loco_br01,
    "loco-allied-pacific": build_loco_allied_pacific,
    "loco-shunter": build_loco_shunter,
    "coach-passenger": build_coach_passenger,
    "flatbed-car": build_flatbed_car,
}


def export_and_verify(slug: str, out_glb: Path) -> dict[str, object]:
    target_len, min_tris, max_tris, max_bytes = BUDGETS[slug]
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = bounds(meshes)
    cx, cy = 0.5 * (mn.x + mx.x), 0.5 * (mn.y + mx.y)
    shift = Matrix.Translation((-cx, -cy, -mn.z))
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
    acc = gltf.get("accessors", [])
    tris = sum(acc[pr["indices"]]["count"] // 3 for m in gltf.get("meshes", []) for pr in m.get("primitives", []) if pr.get("mode", 4) == 4)
    pos_accs = [acc[pr["attributes"]["POSITION"]] for m in gltf.get("meshes", []) for pr in m.get("primitives", [])]
    gmin = [round(min(a["min"][i] for a in pos_accs), 3) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 3) for i in range(3)]
    print(f"[{slug}] {tris:,} tris, {n_bytes:,} bytes, imgs={n_imgs}, tex={n_tex}, samp={n_samp}, "
          f"lenX={sz.x:.2f}m (target {target_len:.2f}m), widY={sz.y:.2f}m, hZ={sz.z:.2f}m, "
          f"glTF_min={gmin}, glTF_max={gmax}")
    assert n_imgs == 0 and n_tex == 0 and n_samp == 0, f"{slug}: texture leak!"
    assert n_bytes <= max_bytes, f"{slug}: {n_bytes} > {max_bytes}"
    assert abs(gmin[1]) <= 0.01, f"{slug}: railhead Y={gmin[1]} != 0"
    assert abs(sz.x - target_len) <= 0.25, f"{slug}: length {sz.x:.2f} != {target_len:.2f}"
    assert min_tris <= tris <= max_tris, f"{slug}: tris {tris} outside [{min_tris}, {max_tris}]"
    return {"slug": slug, "tris": tris, "bytes": n_bytes, "images": n_imgs, "gltf_min": gmin, "gltf_max": gmax, "size_xyz": [round(sz.x, 2), round(sz.y, 2), round(sz.z, 2)]}


def render_sanity(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = bounds(meshes)
    sz = mx - mn
    ctr = (mn + mx) * 0.5
    md = max(sz.x, sz.y, sz.z)

    # Railbed slab + 1.435 m gauge rails strictly after export.
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.4, 3.6, 0.08, 1.0)))
    gm = bpy.data.meshes.new("_RailRef"); bm.to_mesh(gm); bm.free()
    gmat = bpy.data.materials.new("_RailRefMat"); gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.34, 0.31, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    gm.materials.append(gmat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("_RailRef", gm))
    for side in (-1.0, 1.0):
        rbm = bmesh.new()
        bmesh.ops.create_cube(rbm, size=1.0, matrix=Matrix.Translation((0.0, side * 0.7175, -0.02)) @ Matrix.Diagonal((md * 1.4, 0.07, 0.04, 1.0)))
        rm = bpy.data.meshes.new(f"_Rail{side}"); rbm.to_mesh(rm); rbm.free()
        rmat = bpy.data.materials.new(f"_RailMat{side}"); rmat.use_nodes = True
        bsdf = rmat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.85
        rm.materials.append(rmat)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(f"_Rail{side}", rm))

    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 16
    scene.cycles.use_denoising, scene.cycles.max_bounces = False, 2
    scene.render.resolution_x, scene.render.resolution_y, scene.render.image_settings.file_format = 960, 540, "PNG"
    scene.world = bpy.data.worlds.new("W"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.76, 0.82, 0.89, 1.0), 1.15
    ld = bpy.data.lights.new("Sun", type="SUN"); ld.energy = 3.2
    lo = bpy.data.objects.new("Sun", ld); lo.rotation_euler = (0.62, 0.25, -0.72)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("Cam"); cd.type = "ORTHO"; cd.clip_start, cd.clip_end = 0.1, md * 8.0
    co = bpy.data.objects.new("Cam", cd); scene.collection.objects.link(co); scene.camera = co
    dist = md * 2.2

    def shoot(name: str, pos: Vector, target: Vector, ortho_scale: float) -> None:
        co.location, cd.ortho_scale = pos, ortho_scale
        co.rotation_euler = (target - pos).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / f"{slug}_{name}.png")
        bpy.ops.render.render(write_still=True)

    shoot("side", ctr + Vector((0.0, -dist, 0.0)), ctr, md * 1.18)          # +X forward on RIGHT
    shoot("front", ctr + Vector((dist, 0.0, 0.0)), ctr, max(sz.y, sz.z) * 1.85)
    shoot("34", ctr + Vector((dist * 0.65, -dist * 0.62, dist * 0.34)), ctr, md * 1.08)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all",) + tuple(BUILDERS.keys()), required=True)
    parser.add_argument("--render-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)

    targets = list(BUILDERS.keys()) if args.only == "all" else [args.only]
    results = []
    for slug in targets:
        print("=" * 72)
        print(f"ADAPTING {slug}")
        BUILDERS[slug]()
        res = export_and_verify(slug, args.out_dir / f"{slug}.glb")
        results.append(res)
        if args.render_dir is not None:
            render_sanity(slug, args.render_dir)
    print("SUMMARY:", json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
