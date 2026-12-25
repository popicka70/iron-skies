"""Adapt 5 forensically vetted CC BY 4.0 Sketchfab WW2 ground-vehicle GLBs (Wave 2).

Inputs (/home/pavel/.cache/iron-skies/sketchfab-ground-20261225/, never committed):
  1. panzer_iv.glb                -> panzer-iv-h.glb        (6.70 m, 8k-15k tris, <= 950 KB)
  2. tiger_i_pzkpfw_vi_ausf._e.glb -> tiger-i.glb           (8.45 m, 8k-15k tris, <= 950 KB)
  3. sd.kfz._222.glb              -> sdkfz-222.glb          (4.80 m, 6k-14k tris, <= 950 KB)
  4. kv1-e_ww2_tank.glb           -> kv1-e.glb              (6.75 m, 8k-15k tris, <= 950 KB)
  5. free_low_poly_opel_blitz.glb -> opel-blitz-flatbed.glb (6.02 m, 5k-10k tris, <= 950 KB)

Strips ALL embedded images/textures, UVs, color attributes, cameras, lights, and
empties. Applies original ADR-0015 colour-only Principled BSDF WW2 vehicle palettes
(including Soviet 4BO olive-green, Wehrmacht Dunkelgelb and Feldgrau).
Uses water-filling per-object decimation so low-poly hulls/turrets/beds stay intact
while hyper-dense tracks/wheels/bolts are simplified.

Coordinate convention (matching GroundVehicleRenderer.cs and adapt_ccby_ground.py):
  - Blender: +X forward (nose/gun), +Z up, -Y right, tyre/track bottom Z = 0.0,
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
SRC_DIR = Path("/home/pavel/.cache/iron-skies/sketchfab-ground-20261225")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "spintires", "mudrunner", "snowrunner",
    "vehicle#", "hp_bow", "hp_stern", "mp_gm", "mp_cm", "_dds", ".dds",
    "not my model", "edge_color", "skp_camera", "swastika", "hakenkreuz",
)

# Original ADR-0015 colour-only PBR WW2 ground-vehicle palettes (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "Dunkelgelb":     ((0.355, 0.295, 0.165), 0.76, 0.14),  # RAL 7028 Normandy 1944 yellow-ochre
    "DunkelgelbDark": ((0.245, 0.205, 0.118), 0.80, 0.16),  # Shaded panels / fenders / rims
    "CamoGreen":      ((0.125, 0.175, 0.092), 0.78, 0.12),  # RAL 6003 Olivgruen accent
    "Feldgrau":       ((0.145, 0.162, 0.142), 0.76, 0.18),  # Wehrmacht field grey / Panzergrau
    "FeldgrauDark":   ((0.092, 0.104, 0.094), 0.80, 0.20),  # Shaded Feldgrau fittings / rims
    "Soviet4BO":      ((0.128, 0.172, 0.084), 0.78, 0.16),  # Red Army 4BO olive-green armor
    "Soviet4BODark":  ((0.086, 0.118, 0.056), 0.82, 0.18),  # Shaded 4BO applique / stowage / hubs
    "BedTimber":      ((0.195, 0.138, 0.080), 0.88, 0.03),  # Wooden cargo planks
    "RubberTyre":     ((0.024, 0.025, 0.027), 0.88, 0.04),  # Matte rubber tyres
    "TrackSteel":     ((0.068, 0.064, 0.058), 0.64, 0.62),  # Dust-worn steel tracks
    "ChassisBlack":   ((0.032, 0.034, 0.038), 0.72, 0.42),  # Frame rails / vents / suspension
    "IronDark":       ((0.062, 0.066, 0.074), 0.56, 0.66),  # Exhausts / cables / hoops / grilles
    "Gunmetal":       ((0.072, 0.078, 0.088), 0.42, 0.82),  # Cannon / MG barrels / muzzle brake
    "CabGlass":       ((0.022, 0.038, 0.048), 0.16, 0.65),  # Darkened windshield glazing
    "LampGlass":      ((0.460, 0.420, 0.300), 0.20, 0.12),  # Headlights
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (target_length_m, min_tris, max_tris, max_bytes)
    "panzer-iv-h":        (6.70, 6000, 15000, 950_000),
    "tiger-i":            (8.45, 6000, 15000, 950_000),
    "sdkfz-222":          (4.80, 6000, 15000, 950_000),
    "kv1-e":              (6.75, 6000, 15000, 950_000),
    "opel-blitz-flatbed": (6.02, 5000, 10000, 950_000),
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


def planar_decimate(obj: bpy.types.Object, angle_deg: float = 2.0) -> None:
    mod = obj.modifiers.new("Planar", type="DECIMATE")
    mod.decimate_type = "DISSOLVE"
    mod.angle_limit = math.radians(angle_deg)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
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


def remesh_part(objs: list[bpy.types.Object], voxel_size: float, target_tris: int) -> bpy.types.Object:
    """Fuse disconnected track links or multi-bolt wheel assemblies into watertight geometry, then decimate."""
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    part = bpy.context.view_layer.objects.active
    rm = part.modifiers.new("Remesh", type="REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = voxel_size
    bpy.ops.object.modifier_apply(modifier=rm.name)
    decimate_to(part, target_tris, min_keep=min(target_tris, 400))
    return part


def remove_tiny_strays(obj: bpy.types.Object, min_faces: int = 3, min_extent: float = 0.04) -> None:
    """Delete stray floating micro-triangles or tiny rivet/bolt islands smaller than min_extent."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    visited: set[int] = set()
    to_del = []
    for f in bm.faces:
        if f.index in visited:
            continue
        comp = []
        stack = [f]
        visited.add(f.index)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf.index not in visited:
                        visited.add(nf.index)
                        stack.append(nf)
        xs = [v.co.x for fc in comp for v in fc.verts]
        ys = [v.co.y for fc in comp for v in fc.verts]
        zs = [v.co.z for fc in comp for v in fc.verts]
        ext = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
        if ext < min_extent or (len(comp) < min_faces and ext < min_extent * 2.0):
            to_del.extend(comp)
    if to_del:
        bmesh.ops.delete(bm, geom=to_del, context="FACES")
        bm.normal_update()
        bm.to_mesh(obj.data)
        obj.data.update()
    bm.free()


def decimate_waterfill(
    objs: list[bpy.types.Object],
    total_budget: int,
    protected: set[str] | None = None,
) -> None:
    """Cap only the densest objects so low-poly hulls/turrets/beds stay 100% intact."""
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


def assign_materials(
    obj: bpy.types.Object,
    mats: dict[str, bpy.types.Material],
    orig_mat_names: list[str],
    classifier,
) -> None:
    used: list[str] = []
    idx_map: dict[str, int] = {}
    roles: list[int] = []
    for p in obj.data.polygons:
        om = orig_mat_names[p.material_index] if 0 <= p.material_index < len(orig_mat_names) else ""
        r = classifier(p.center, p.normal, p.area, obj.name.lower(), om)
        if r not in idx_map:
            idx_map[r] = len(used)
            used.append(r)
        roles.append(idx_map[r])
    obj.data.materials.clear()
    for r in used:
        obj.data.materials.append(mats[r])
    for p, ri in zip(obj.data.polygons, roles):
        p.material_index = ri


def regroup_by_material(
    mats: dict[str, bpy.types.Material],
    smooth_roles: set[str],
) -> list[bpy.types.Object]:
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
        mname = (
            o.material_slots[0].material.name
            if o.material_slots and o.material_slots[0].material
            else "ChassisBlack"
        )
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


def build_panzer_iv_h() -> None:
    src = SRC_DIR / "panzer_iv.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=6.70)
    print(f"  [panzer-iv-h] scale={scale:.4f}")

    # Fuse hyper-dense track links (161k) and 32 paired road-wheel discs (13k) into clean watertight meshes.
    track_belts = [o for o in objs if "track_001" in o.name.lower()]
    if track_belts:
        belt_mats = orig_mats.get(track_belts[0].name, ["track"])
        for tb in track_belts:
            objs.remove(tb)
        belt = remesh_part(track_belts, voxel_size=0.044, target_tris=1500)
        belt.name = "track_001_belt"
        orig_mats[belt.name] = belt_mats
        objs.append(belt)

    wheel_objs = [o for o in objs if "wheel_001" in o.name.lower()]
    if wheel_objs:
        w_mats = orig_mats.get(wheel_objs[0].name, ["drivetrain"])
        for wo in wheel_objs:
            objs.remove(wo)
        wheels = remesh_part(wheel_objs, voxel_size=0.024, target_tris=2400)
        wheels.name = "wheel_001_solid"
        orig_mats[wheels.name] = w_mats
        objs.append(wheels)

    protected = set()
    for o in objs:
        on = o.name.lower()
        om = " ".join(orig_mats.get(o.name, []))
        if on in ("track_001_belt", "wheel_001_solid"):
            protected.add(o.name)
            continue
        clean_obj(o, weld_dist=0.0012)
        if "track_002" in on or "track_003" in on:
            decimate_to(o, 180, min_keep=60)
        elif "suspension" in on:
            decimate_to(o, 320, min_keep=140)
        elif "rearidler" in on or "drivesprocket" in on:
            decimate_to(o, 320, min_keep=150)
        elif "muffler" in on:
            decimate_to(o, 220, min_keep=100)
        elif "fender_low" in on:
            decimate_to(o, 1500, min_keep=900)
        elif "hatch_002" in on or "cupola" in on:
            decimate_to(o, 550, min_keep=300)
        elif any(k in on for k in ("turret_low", "hull_low", "barrel", "muzzle")):
            protected.add(o.name)
        elif "turret" in om and tri_count(o) <= 450:
            protected.add(o.name)
    decimate_waterfill(objs, total_budget=11400, protected=protected)
    normalize_align(objs, rot_z_deg=0.0, target_length_m=6.70)

    mats = make_materials()

    def cls(_c: Vector, _n: Vector, _a: float, on: str, om: str) -> str:
        if "track" in om and "trackholder" not in on:
            return "TrackSteel"
        if any(k in on for k in ("barrel", "muzzle", "gun_002", "machinegun")):
            return "Gunmetal"
        if any(k in on for k in ("window", "sidevent", "suspension", "returnroller_mount")):
            return "ChassisBlack"
        if any(k in on for k in ("muffler", "drivesprocket", "rearidler", "towbracket", "trackholder",
                                 "hinge", "handlebracket", "fenderstop", "rearframe")):
            return "IronDark"
        if "roller" in on:
            return "RubberTyre"
        if "wheel" in on:
            return "DunkelgelbDark"
        if any(k in on for k in ("fender", "fueldoor", "hatch", "mount_low")):
            return "DunkelgelbDark"
        return "Dunkelgelb"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"Gunmetal", "RubberTyre"})


def build_tiger_i() -> None:
    src = SRC_DIR / "tiger_i_pzkpfw_vi_ausf._e.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=8.45)
    print(f"  [tiger-i] scale={scale:.4f}")

    # Remesh tracks (.001, 34k) and interleaved road-wheel assembly (_0, 46k) for round wheels & solid tracks.
    new_objs: list[bpy.types.Object] = []
    protected = set()
    for o in list(objs):
        om = " ".join(orig_mats.get(o.name, []))
        m_list = orig_mats.get(o.name, [])
        if "chassis" in om:
            if ".001" in o.name:
                part = remesh_part([o], voxel_size=0.045, target_tris=1500)
                part.name = "tiger_tracks"
            else:
                part = remesh_part([o], voxel_size=0.032, target_tris=2400)
                part.name = "tiger_wheels"
            orig_mats[part.name] = m_list
            protected.add(part.name)
            new_objs.append(part)
        elif "turret" in om:
            clean_obj(o, weld_dist=0.0012)
            planar_decimate(o, angle_deg=1.2)
            decimate_to(o, 2900, min_keep=1800)
            new_objs.append(o)
        else:
            clean_obj(o, weld_dist=0.0012)
            planar_decimate(o, angle_deg=1.0)
            decimate_to(o, 3500, min_keep=2200)
            new_objs.append(o)
    objs = new_objs
    decimate_waterfill(objs, total_budget=11200, protected=protected)
    normalize_align(objs, rot_z_deg=0.0, target_length_m=8.45)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, area: float, on: str, om: str) -> str:
        if "turret" in om:
            if c.x > 1.32 and abs(c.y) < 0.36 and 1.90 < c.z < 2.60:
                return "Gunmetal"
            if abs(c.y) > 1.08 and -1.55 < c.x < 0.25 and 1.95 < c.z < 2.65 and area < 0.05:
                return "TrackSteel"
            if c.z > 2.68:
                return "DunkelgelbDark"
            return "Dunkelgelb"
        if "tiger_tracks" in on:
            return "TrackSteel"
        if "tiger_wheels" in on:
            if c.z > 1.32 or c.z < 0.14:
                return "TrackSteel"
            if abs(c.y) < 1.05:
                return "ChassisBlack"
            return "DunkelgelbDark"
        # Hull body
        if c.z > 2.85:
            return "IronDark"  # Radio whip antenna
        if c.x < -3.72 and c.z > 1.50 and abs(c.y) < 0.95 and area < 0.08:
            return "IronDark"  # Rear Feifel / exhaust shrouds
        if c.x > 1.82 and c.z < 1.18:
            return "TrackSteel"  # Bow spare track links
        if c.z < 0.72:
            return "ChassisBlack"
        if abs(c.y) > 1.44 and c.z < 1.52:
            return "DunkelgelbDark"  # Side mudguards / skirts
        return "Dunkelgelb"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"Gunmetal"})


def build_sdkfz_222() -> None:
    src = SRC_DIR / "sd.kfz._222.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=180.0, target_length_m=4.80)
    print(f"  [sdkfz-222] scale={scale:.4f}")

    new_objs: list[bpy.types.Object] = []
    protected = set()
    for o in list(objs):
        om = " ".join(orig_mats.get(o.name, []))
        m_list = orig_mats.get(o.name, [])
        if "body" in om or "grille" in om:
            clean_obj(o, weld_dist=0.001)
            protected.add(o.name)
            new_objs.append(o)
        elif "wheel" in om:
            # Tyre shell is open on the inner bead — collapse-decimate directly (do not voxel remesh).
            clean_obj(o, weld_dist=0.001)
            decimate_to(o, 1800, min_keep=1000)
            protected.add(o.name)
            new_objs.append(o)
        elif "rim-n-susp" in om:
            part = remesh_part([o], voxel_size=0.026, target_tris=1500)
            orig_mats[part.name] = m_list
            protected.add(part.name)
            new_objs.append(part)
        elif "misc2" in om:
            clean_obj(o, weld_dist=0.001)
            remove_tiny_strays(o, min_faces=10, min_extent=0.055)
            decimate_to(o, 1200, min_keep=600)
            remove_tiny_strays(o, min_faces=4, min_extent=0.045)
            new_objs.append(o)
        elif "turret-n-misc" in om:
            clean_obj(o, weld_dist=0.001)
            remove_tiny_strays(o, min_faces=12, min_extent=0.055)
            planar_decimate(o, angle_deg=1.5)
            decimate_to(o, 2500 if ".001" not in o.name else 1700, min_keep=1000)
            remove_tiny_strays(o, min_faces=4, min_extent=0.045)
            new_objs.append(o)
        else:
            new_objs.append(o)
    objs = new_objs
    decimate_waterfill(objs, total_budget=11000, protected=protected)
    normalize_align(objs, rot_z_deg=0.0, target_length_m=4.80)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, _a: float, _on: str, om: str) -> str:
        if "wheel" in om:
            return "RubberTyre"
        if "grille" in om:
            return "IronDark"
        if "rim-n-susp" in om:
            return "FeldgrauDark" if abs(c.y) > 0.62 else "ChassisBlack"
        if "misc2" in om:
            if c.z < 0.58:
                return "ChassisBlack"
            if c.x < -1.75:
                return "IronDark"
            return "FeldgrauDark"
        if "turret-n-misc" in om:
            if c.z > 1.94:
                return "IronDark"  # Radio aerial
            if c.x > 0.45 and c.z > 1.48 and abs(c.y) < 0.36:
                return "Gunmetal"  # 20 mm KwK 30 + MG 34 barrel
            if c.z < 1.25:
                return "FeldgrauDark"
            return "Feldgrau"
        return "Feldgrau"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"RubberTyre", "Gunmetal"})


def build_kv1_e() -> None:
    src = SRC_DIR / "kv1-e_ww2_tank.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=180.0, target_length_m=6.75)
    print(f"  [kv1-e] scale={scale:.4f}")

    # Fuse hyper-dense track links (91k) and 12 road wheels (42k) into solid watertight meshes.
    track_objs = [o for o in objs if "track" in " ".join(orig_mats.get(o.name, []))]
    for tb in track_objs:
        t_mats = orig_mats.get(tb.name, ["track.002"])
        objs.remove(tb)
        belt = remesh_part([tb], voxel_size=0.044, target_tris=900)
        orig_mats[belt.name] = t_mats
        objs.append(belt)

    road_wheels = [o for o in objs if "katoksa" in o.name.lower()]
    if road_wheels:
        rw_mats = orig_mats.get(road_wheels[0].name, ["xodovaya.002"])
        for rw in road_wheels:
            objs.remove(rw)
        solid_rw = remesh_part(road_wheels, voxel_size=0.026, target_tris=2100)
        solid_rw.name = "katoksa_solid"
        orig_mats[solid_rw.name] = rw_mats
        objs.append(solid_rw)

    protected = set()
    for o in objs:
        on = o.name.lower()
        om = " ".join(orig_mats.get(o.name, []))
        if "track" in om or "katoksa_solid" in on:
            protected.add(o.name)
            continue
        clean_obj(o, weld_dist=0.0012)
        if any(k in on for k in ("lenivets", "opora", "zvezda", "suka")):
            decimate_to(o, 260, min_keep=120)
        elif any(k in on for k in ("peripheral_low", "peripheral_head", "manythings")):
            decimate_to(o, 700, min_keep=350)
        elif any(k in on for k in ("rope", "endlebed", "startlebed", "xyitas")):
            decimate_to(o, 120, min_keep=50)
        else:
            # Keep hull, turret, bolted applique armor plates, gun, MGs, storage boxes, lamp intact.
            protected.add(o.name)
    decimate_waterfill(objs, total_budget=11400, protected=protected)
    normalize_align(objs, rot_z_deg=0.0, target_length_m=6.75)

    mats = make_materials()

    def cls(c: Vector, _n: Vector, _a: float, on: str, om: str) -> str:
        if "track" in om:
            return "TrackSteel"
        if "lighttransparent" in om:
            return "LampGlass"
        if "mg42" in om:
            return "Gunmetal"
        if "blackbody" in om or "cage" in om:
            return "ChassisBlack"
        if "gun_low" in on:
            return "Gunmetal" if c.x > 1.65 else "Soviet4BODark"
        if any(k in on for k in ("rope", "endlebed", "startlebed", "zvezda", "opora")):
            return "IronDark"
        if any(k in on for k in ("suka", "lenivets")):
            return "ChassisBlack"
        if any(k in on for k in ("defence", "korobas", "katoksa", "xyitas")):
            return "Soviet4BODark"
        return "Soviet4BO"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"Gunmetal"})


def build_opel_blitz_flatbed() -> None:
    src = SRC_DIR / "free_low_poly_opel_blitz.glb"
    objs, orig_mats = import_clean(src)
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=6.02)
    print(f"  [opel-blitz-flatbed] scale={scale:.4f}")

    # Source is already 5,241 clean low-poly tris — weld/clean only, no lossy decimation needed.
    for o in objs:
        clean_obj(o, weld_dist=0.0008)

    mats = make_materials()

    def cls(c: Vector, n: Vector, _a: float, _on: str, om: str) -> str:
        if "window" in om:
            return "CabGlass"
        if "suspension" in om:
            if abs(c.y) > 0.56 and (c.x > 0.90 or c.x < -0.70):
                return "RubberTyre"
            return "ChassisBlack"
        # Hull + cab + open wooden bed + steel canopy bows
        if c.x <= 0.32:
            if c.z > 1.86:
                return "IronDark"  # Steel cargo tarp hoops
            if c.z < 1.12:
                return "FeldgrauDark"  # Under-bed stowage box & rear mudguards
            return "BedTimber"  # Wooden flatbed cargo planks & drop-sides
        if c.x > 2.74 and c.z < 0.88:
            return "ChassisBlack"  # Front bumper
        if n.x > 0.55 and c.x > 2.50 and 1.02 < c.z < 1.24 and 0.52 < abs(c.y) < 0.82:
            return "LampGlass"  # Forward-facing headlight lenses only
        return "Feldgrau"

    for o in objs:
        assign_materials(o, mats, orig_mats.get(o.name, []), cls)

    regroup_by_material(mats, smooth_roles={"Feldgrau", "RubberTyre"})


BUILDERS = {
    "panzer-iv-h": build_panzer_iv_h,
    "tiger-i": build_tiger_i,
    "sdkfz-222": build_sdkfz_222,
    "kv1-e": build_kv1_e,
    "opel-blitz-flatbed": build_opel_blitz_flatbed,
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
        "textures": n_tex,
        "samplers": n_samp,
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
        bm,
        size=1.0,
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
    scene.render.resolution_x = 800
    scene.render.resolution_y = 480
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
    # Front-right 3/4 view looking toward +X forward nose from (+X, -Y, +Z).
    co.location = ctr + Vector((dist * 0.68, -dist * 0.62, dist * 0.38))
    cd.ortho_scale = md * 1.26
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
