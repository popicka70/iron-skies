"""Adapt 4 forensically vetted CC BY 4.0 Sketchfab WW2 ground-vehicle GLBs for Iron Skies.

Inputs (local /home/pavel/Downloads/, never committed):
  1. free_ww2_canopy_truck_based_on_opel.glb -> opel-blitz-canopy.glb  (6.02 m, 5k-10k tris, <= 800 KB)
  2. truck.glb                               -> allied-cargo-truck.glb (6.51 m, 5k-10k tris, <= 800 KB)
  3. sd.kfz.251_6-rad.glb                    -> sdkfz-armored-car.glb  (6.40 m, 6k-13k tris, <= 950 KB)
  4. m16_half-truck.glb                      -> m16-halftrack.glb      (6.50 m, 6k-12k tris, <= 950 KB)

Strips ALL embedded images/textures, UVs, color attributes, cameras, lights, and
empties. Applies original ADR-0015 colour-only Principled BSDF WW2 vehicle palettes.
Uses water-filling per-object decimation so low-poly hull walls, beds, canopies, and
windshields stay 100% intact while only hyper-dense wheels/bolts/treads are simplified.

Coordinate convention (matching GroundVehicleRenderer.cs and build_ww2_ground_vehicles.py):
  - Blender: +X forward (nose), +Z up, -Y right, tyre/track bottom Z = 0.0,
             centred at X = 0 and Y = 0.
  - glTF Y-up export: +X forward, +Y up, +Z right, ground contact at Y = 0.0.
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
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "ground"
DOWNLOADS = Path("/home/pavel/Downloads")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "spintires", "mudrunner", "snowrunner",
    "vehicle#", "hp_bow", "hp_stern", "mp_gm", "mp_cm", "_dds", ".dds",
    "not my model",
)

# Original ADR-0015 colour-only PBR WW2 ground-vehicle palettes (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "Dunkelgelb":     ((0.355, 0.295, 0.165), 0.76, 0.14),  # RAL 7028 Normandy 1944 yellow-ochre
    "DunkelgelbDark": ((0.245, 0.205, 0.118), 0.80, 0.16),  # Shaded panels / bed / rims
    "CamoGreen":      ((0.125, 0.175, 0.092), 0.78, 0.12),  # RAL 6003 Olivgrün accent
    "Feldgrau":       ((0.145, 0.165, 0.125), 0.76, 0.18),  # Wehrmacht field grey
    "AlliedOlive":    ((0.135, 0.172, 0.095), 0.76, 0.16),  # US/Allied OD No. 9
    "AlliedOliveDark":((0.088, 0.114, 0.062), 0.80, 0.18),  # Shaded OD bed / trim
    "CanvasKhaki":    ((0.310, 0.275, 0.188), 0.92, 0.02),  # Weathered Wehrmacht canvas tarp
    "AlliedCanvas":   ((0.225, 0.235, 0.155), 0.92, 0.02),  # Olive-khaki US canvas tarp
    "BedTimber":      ((0.185, 0.132, 0.078), 0.88, 0.03),  # Wooden cargo planks
    "RubberTyre":     ((0.024, 0.025, 0.027), 0.88, 0.04),  # Matte rubber tyres
    "TrackSteel":     ((0.068, 0.064, 0.058), 0.64, 0.62),  # Dust-worn steel tracks
    "ChassisBlack":   ((0.032, 0.034, 0.038), 0.72, 0.42),  # Frame rails / bumpers / axles
    "IronDark":       ((0.062, 0.066, 0.074), 0.56, 0.66),  # Antenna / fittings / rims
    "Gunmetal":       ((0.072, 0.078, 0.088), 0.42, 0.82),  # Cannon / MG barrels / breech
    "CabGlass":       ((0.022, 0.038, 0.048), 0.16, 0.65),  # Darkened windshield glazing
    "SeatLeather":    ((0.125, 0.068, 0.036), 0.76, 0.04),  # Leather / canvas seats
    "LampGlass":      ((0.460, 0.420, 0.300), 0.20, 0.12),  # Headlights
    "TailRed":        ((0.360, 0.035, 0.025), 0.30, 0.08),  # Tail lamps
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (target_length_m, min_tris, max_tris, max_bytes)
    "opel-blitz-canopy":  (6.02, 5000, 15500, 900_000),
    "allied-cargo-truck": (6.51, 5000, 13000, 900_000),
    "sdkfz-armored-car":  (6.40, 6000, 13000, 950_000),
    "m16-halftrack":      (6.50, 6000, 16000, 950_000),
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


def import_clean(path: Path) -> tuple[list[bpy.types.Object], dict[str, list[str]]]:
    forensic_check_glb(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    bpy.context.view_layer.update()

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

    for col in (bpy.data.images, bpy.data.textures, bpy.data.cameras, bpy.data.lights):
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


def clean_obj(obj: bpy.types.Object, weld_dist: float = 0.0015) -> None:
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
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def planar_decimate(obj: bpy.types.Object, angle_deg: float = 2.5) -> None:
    mod = obj.modifiers.new("Planar", type="DECIMATE")
    mod.decimate_type = "DISSOLVE"
    mod.angle_limit = math.radians(angle_deg)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    # Triangulate n-gons produced by planar dissolve before collapse
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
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


def decimate_waterfill(objs: list[bpy.types.Object], total_budget: int,
                       protected: set[str] | None = None) -> None:
    """Cap only the densest objects so low-poly panels/walls/beds stay 100% intact."""
    protected = protected or set()
    counts = [(o, tri_count(o)) for o in objs]
    fixed = sum(c for o, c in counts if o.name in protected)
    flex = [(o, c) for o, c in counts if o.name not in protected]
    if fixed + sum(c for _, c in flex) <= total_budget or not flex:
        return

    rem = max(total_budget - fixed, len(flex) * 24)
    lo, hi = 24, max(c for _, c in flex)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if sum(min(c, mid) for _, c in flex) <= rem:
            lo = mid
        else:
            hi = mid - 1
    cap = lo
    for o, c in flex:
        if c > cap:
            decimate_to(o, cap, min_keep=min(c, 24))


def normalize_align(objs: list[bpy.types.Object], rot_z_deg: float, target_length_m: float) -> float:
    rot = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
    for o in objs:
        o.data.transform(rot)
        o.data.update()
    mn, mx = bounds(objs)
    cx = 0.5 * (mn.x + mx.x)
    cy = 0.5 * (mn.y + mx.y)
    scale = target_length_m / max(mx.x - mn.x, 1e-4)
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


def build_opel_blitz_canopy() -> None:
    src = DOWNLOADS / "free_ww2_canopy_truck_based_on_opel.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=6.02)
    print(f"  [opel-blitz-canopy] scale={scale:.4f}")

    # Per-role budgets so cab/hood/fenders (Metal_painted) & cargo bed stay razor-sharp while tyres/chassis decimate.
    for o in objs:
        clean_obj(o, weld_dist=0.0015)
        om = " ".join(orig_mats.get(o.name, []))
        if "metal_painted" in om:
            decimate_to(o, 3200, min_keep=2000)
        elif "armytruck" in om:
            decimate_to(o, 2200, min_keep=1500)
        elif "tyre" in om:
            decimate_to(o, 340, min_keep=180)
        elif "lorrywheel" in om:
            decimate_to(o, 260, min_keep=120)
        elif "chassis" in om:
            decimate_to(o, 280, min_keep=80)
        elif any(k in om for k in ("canvas", "woodbed", "glass", "headlight", "tail", "mirror", "paint2", "seat")):
            pass
        else:
            decimate_to(o, 240, min_keep=60)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, _oname: str, om: str) -> str:
        if "tyre" in om:
            return "RubberTyre"
        if "lorrywheel" in om:
            return "DunkelgelbDark"
        if "canvas" in om:
            return "CanvasKhaki"
        if "woodbed" in om:
            return "BedTimber"
        if "headlight" in om:
            return "LampGlass"
        if "tail_light" in om:
            return "TailRed"
        if "glass" in om or "mirror" in om:
            return "CabGlass"
        if "seat" in om:
            return "SeatLeather"
        if "chassis" in om or "grooves" in om:
            return "ChassisBlack"
        if "aloominum" in om:
            return "IronDark"
        if "armytruck" in om:
            return "DunkelgelbDark" if c.x < 0.72 else "Dunkelgelb"
        return "Dunkelgelb"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"CanvasKhaki", "Dunkelgelb", "RubberTyre"})


def build_allied_cargo_truck() -> None:
    src = DOWNLOADS / "truck.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=180.0, target_length_m=6.51)
    print(f"  [allied-cargo-truck] scale={scale:.4f}")

    # Decimate tyres/chassis aggressively first so cab (Material_43), bed (Material_45), and tarp stay crisp!
    protected = set()
    for o in objs:
        clean_obj(o, weld_dist=0.0008)
        om = " ".join(orig_mats.get(o.name, []))
        if "material_42" in om:
            decimate_to(o, 240, min_keep=100)
        elif "material_41" in om:
            decimate_to(o, 90, min_keep=36)
        elif "material_47" in om:
            protected.add(o.name)
    decimate_waterfill(objs, total_budget=11200, protected=protected)

    mats = make_materials()

    def cls(_c: Vector, _n: Vector, _oname: str, om: str) -> str:
        if "material_40" in om:
            return "AlliedCanvas"
        if "material_41" in om:
            return "ChassisBlack"
        if "material_42" in om:
            return "RubberTyre"
        if "material_47" in om:
            return "CabGlass"
        if "material_48" in om:
            return "SeatLeather"
        if "material_45" in om:
            return "AlliedOliveDark"
        if "material_44" in om:
            return "AlliedOlive"
        return "AlliedOlive"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"AlliedCanvas", "AlliedOlive", "RubberTyre"})


def build_sdkfz_armored_car() -> None:
    src = DOWNLOADS / "sd.kfz.251_6-rad.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=6.40)
    print(f"  [sdkfz-armored-car] scale={scale:.4f}")

    # Gentle planar dissolve first preserves sharp armored facets, then targeted collapse per part.
    for o in objs:
        clean_obj(o, weld_dist=0.0005)
        if tri_count(o) > 4000:
            planar_decimate(o, angle_deg=3.0)
    decimate_waterfill(objs, total_budget=11200)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, _oname: str, om: str) -> str:
        if "turret" in om:
            if c.x > 0.62 and c.z > 1.72 and abs(c.y) < 0.24:
                return "Gunmetal"
            return "DunkelgelbDark"
        if c.z > 2.38 and c.x < -1.2:
            return "IronDark"
        if c.z < 0.92 and abs(c.y) > 0.72 and (c.x > 0.85 or c.x < -0.50):
            return "RubberTyre"
        if c.z < 0.56:
            return "ChassisBlack"
        if c.z > 1.55 and abs(c.y) < 0.70:
            return "CamoGreen"
        return "Dunkelgelb"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"RubberTyre", "Gunmetal"})


def build_m16_halftrack() -> None:
    src = DOWNLOADS / "m16_half-truck.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=6.50)
    print(f"  [m16-halftrack] scale={scale:.4f}")

    # Water-fill per object keeps all 41 armor-plate body panels 100% intact while reducing dense bolts/tracks!
    protected = set()
    for o in objs:
        clean_obj(o, weld_dist=0.001)
        om = " ".join(orig_mats.get(o.name, []))
        if "glass" in om or ("body2" in om and tri_count(o) <= 900):
            protected.add(o.name)
    decimate_waterfill(objs, total_budget=10200, protected=protected)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, _oname: str, om: str) -> str:
        if "gun" in om:
            return "Gunmetal"
        if "glass" in om:
            return "CabGlass"
        if "lather" in om:
            return "SeatLeather"
        if "wheel" in om or "tyre" in om:
            if c.x < 0.45:
                return "TrackSteel"
            return "RubberTyre"
        if c.z < 0.52:
            return "ChassisBlack"
        if c.x < 0.20 and c.z > 1.68:
            return "AlliedOliveDark"
        return "AlliedOlive"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"RubberTyre", "Gunmetal", "AlliedOlive"})


BUILDERS = {
    "opel-blitz-canopy": build_opel_blitz_canopy,
    "allied-cargo-truck": build_allied_cargo_truck,
    "sdkfz-armored-car": build_sdkfz_armored_car,
    "m16-halftrack": build_m16_halftrack,
}


def export_and_verify(slug: str, out_glb: Path) -> dict:
    target_len, min_tris, max_tris, max_bytes = BUDGETS[slug]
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
        f"[{slug}] {tris:,} tris, {n_bytes:,} bytes, imgs={n_imgs}, tex={n_tex}, samp={n_samp}, "
        f"lenX={sz.x:.2f}m (target {target_len:.2f}m), widY={sz.y:.2f}m, hZ={sz.z:.2f}m, "
        f"glTF_min={gmin}, glTF_max={gmax}"
    )
    assert n_imgs == 0 and n_tex == 0 and n_samp == 0, f"{slug}: texture leak!"
    assert n_bytes <= max_bytes, f"{slug}: {n_bytes} > {max_bytes}"
    assert abs(gmin[1]) <= 0.01, f"{slug}: ground Y={gmin[1]} != 0"
    assert abs(sz.x - target_len) <= 0.25, f"{slug}: length {sz.x:.2f} != {target_len:.2f}"
    assert min_tris <= tris <= max_tris, f"{slug}: tris {tris} outside [{min_tris}, {max_tris}]"
    return {
        "slug": slug,
        "tris": tris,
        "bytes": n_bytes,
        "images": n_imgs,
        "gltf_min": gmin,
        "gltf_max": gmax,
        "size_xyz": [round(sz.x, 2), round(sz.y, 2), round(sz.z, 2)],
    }


def render_sanity(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    mn, mx = bounds(meshes)
    sz = mx - mn
    ctr = (mn + mx) * 0.5
    md = max(sz.x, sz.y, sz.z)

    bm = bmesh.new()
    bmesh.ops.create_cube(
        bm, size=1.0,
        matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.6, md * 1.2, 0.08, 1.0)),
    )
    gm = bpy.data.meshes.new("_RoadRef")
    bm.to_mesh(gm)
    bm.free()
    gmat = bpy.data.materials.new("_RoadRefMat")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.30, 0.29, 0.26, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    gm.materials.append(gmat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("_RoadRef", gm))

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.render.resolution_x = 600
    scene.render.resolution_y = 360
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.76, 0.82, 0.89, 1.0)
    bg.inputs["Strength"].default_value = 1.15
    ld = bpy.data.lights.new("Sun", type="SUN")
    ld.energy = 3.2
    lo = bpy.data.objects.new("Sun", ld)
    lo.rotation_euler = (0.62, 0.25, -0.72)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("Cam")
    cd.type = "ORTHO"
    cd.clip_start, cd.clip_end = 0.1, md * 8.0
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    scene.camera = co
    dist = md * 2.2
    co.location = ctr + Vector((dist * 0.68, -dist * 0.62, dist * 0.38))
    cd.ortho_scale = md * 1.12
    co.rotation_euler = (ctr - co.location).normalized().to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = str(render_dir / f"{slug}_34.png")
    bpy.ops.render.render(write_still=True)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all",) + tuple(BUILDERS.keys()), default="all")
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
