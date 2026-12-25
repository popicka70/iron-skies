"""Adapt 2 forensically vetted CC BY 4.0 Sketchfab WW2 train GLBs (Wave 2) for Iron Skies.

Inputs (local /home/pavel/.cache/iron-skies/sketchfab-ground-20261225/, never committed):
  1. artilleriewagen_s.sp.__wwii_armored_draisine.glb -> armored-gun-car.glb (7.00 m, 6k-15k tris, <= 950 KB)
  2. class_a4_sir_nigel_gresley_wartime_black.glb     -> loco-lner-a4.glb    (14.20 m, 6k-15k tris, <= 950 KB)

Strips ALL embedded images/textures, UVs, color attributes, cameras, lights, empties,
separate tenders (on Class A4 so tender-br52.glb couples behind it), invisible cab
interiors, and micro-rivets. Applies original ADR-0015 colour-only Principled BSDF
WW2 railway palettes.

Coordinate convention (matching TrainRenderer.cs and adapt_ccby_trains.py):
  - Blender: +X forward (nose/front), +Z up, -Y right, wheel flange bottom Z = 0.0,
             centred at X = 0 (mid-car) and Y = 0 (1.435 m standard gauge centreline).
  - glTF Y-up export: +X forward, +Y up, +Z right, railhead at Y = 0.0.

Usage:
  flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
      --python tools/blender/vehicles/adapt_ccby_trains_wave2.py -- \\
      --only all --render-dir /path/to/renders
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
DEFAULT_SRC_DIR = Path("/home/pavel/.cache/iron-skies/sketchfab-ground-20261225")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "spintires", "mudrunner", "snowrunner",
    "vehicle#", "hp_bow", "hp_stern", "mp_gm", "mp_cm", "_dds", ".dds",
    "not my model", "skp_camera", "edge_color",
)

# Original ADR-0015 colour-only PBR WW2 railway palettes (linear RGB, Roughness, Metallic).
PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    # Wehrmacht Artilleriewagen s.Sp. armored draisine
    "Dunkelgelb":       ((0.340, 0.282, 0.158), 0.76, 0.16),
    "DunkelgelbDark":   ((0.235, 0.195, 0.112), 0.80, 0.18),
    "Panzergrau":       ((0.110, 0.120, 0.132), 0.68, 0.30),
    "Gunmetal":         ((0.068, 0.074, 0.084), 0.42, 0.84),
    "ChassisBlack":     ((0.030, 0.032, 0.036), 0.70, 0.48),
    "SteelTyre":        ((0.270, 0.280, 0.300), 0.32, 0.88),
    # LNER Class A4 Wartime Black Pacific
    "LnerWartimeBlack": ((0.032, 0.034, 0.039), 0.48, 0.36),
    "LnerSootRoof":     ((0.022, 0.024, 0.027), 0.80, 0.22),
    "LnerChassisIron":  ((0.044, 0.046, 0.052), 0.66, 0.48),
    "LnerBufferRed":    ((0.260, 0.030, 0.024), 0.56, 0.20),
    "LnerSteelRods":    ((0.275, 0.285, 0.305), 0.32, 0.86),
    "LnerBrassTrim":    ((0.460, 0.320, 0.130), 0.36, 0.82),
    "LnerCabGlass":     ((0.018, 0.030, 0.042), 0.16, 0.68),
    "LampWhite":        ((0.720, 0.710, 0.680), 0.42, 0.06),
}

BUDGETS: dict[str, tuple[float, int, int, int]] = {
    # slug: (target_length_m, min_tris, max_tris, max_bytes)
    "armored-gun-car": (7.00,  6000, 15000, 950_000),
    "loco-lner-a4":    (14.20, 6000, 15000, 950_000),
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


def import_clean(
    path: Path,
    drop_parent_substrings: tuple[str, ...] = (),
    drop_name_substrings: tuple[str, ...] = (),
) -> list[tuple[bpy.types.Object, str, str]]:
    """Import GLB, bake transforms, strip non-meshes/UVs/images, preserve (obj, parent_name, orig_mat)."""
    forensic_check_glb(path)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))

    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    meta: dict[bpy.types.Object, tuple[str, str]] = {}
    drop_set: set[bpy.types.Object] = set()
    for o in meshes:
        pname = o.parent.name if o.parent else o.name
        orig_mat = o.data.materials[0].name if (o.data.materials and o.data.materials[0]) else ""
        meta[o] = (pname, orig_mat)
        wm = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = wm
        nl = o.name.lower()
        pl = pname.lower()
        if (
            len(o.data.polygons) == 0
            or any(s in pl for s in drop_parent_substrings)
            or any(s in nl for s in drop_name_substrings)
        ):
            drop_set.add(o)

    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or o in drop_set:
            bpy.data.objects.remove(o, do_unlink=True)

    kept: list[tuple[bpy.types.Object, str, str]] = []
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH":
            continue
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
        o.data.materials.clear()
        pname, orig_mat = meta[o]
        kept.append((o, pname, orig_mat))

    for col in (bpy.data.images, bpy.data.textures, bpy.data.cameras, bpy.data.lights, bpy.data.materials, bpy.data.actions):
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


def clean_obj(obj: bpy.types.Object, weld_dist: float = 0.001) -> None:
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


def decimate_waterfill(
    objs: list[bpy.types.Object],
    total_budget: int,
    protected: set[str] | None = None,
) -> None:
    """Water-fill decimation: cap only the densest meshes so smaller crisp parts stay intact."""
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
        r = classifier(p.center, p.normal)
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
        mname = o.material_slots[0].material.name if (o.material_slots and o.material_slots[0].material) else "ChassisBlack"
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


def build_armored_gun_car(src_dir: Path) -> None:
    src = src_dir / "artilleriewagen_s.sp.__wwii_armored_draisine.glb"
    items = import_clean(src)
    objs = [o for o, _, _ in items]

    # Raw front (-Y, gun & mantlet) rotates +90 deg around Z -> +X forward, -Y right, +Z up.
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=7.00)
    print(f"  [armored-gun-car] scale={scale:.4f}")

    for o in objs:
        clean_obj(o, weld_dist=0.001)

    protected = {
        o.name for o in objs
        if any(tok in o.name.lower() for tok in ("gun_turret", "front_wh", "rear_wh", "door"))
    }
    decimate_waterfill(objs, total_budget=11_500, protected=protected)
    for o in objs:
        print(f"  [armored-gun-car] {o.name:40s}: {tri_count(o):5d} tris")

    mats = make_materials()
    for o, pname, _ in items:
        nl = f"{o.name} {pname}".lower()

        def make_cls(name_l: str):
            def cls(c: Vector, n: Vector) -> str:
                if "gun_turret" in name_l:
                    return "Gunmetal"
                if "mantlet" in name_l:
                    return "Gunmetal" if c.x > 1.28 else "Panzergrau"
                if "front_wh" in name_l or "rear_wh" in name_l:
                    return "SteelTyre" if abs(c.y) > 0.67 else "ChassisBlack"
                if "door" in name_l:
                    return "DunkelgelbDark"
                if "panzer_turret" in name_l:
                    if c.z > 2.84:
                        return "DunkelgelbDark"
                    return "Dunkelgelb"
                # Main hull body
                if c.z < 0.36:
                    return "ChassisBlack"
                if c.z < 0.72 or abs(c.x) > 3.12:
                    return "Panzergrau"
                if c.z > 2.02 and n.z > 0.75:
                    return "DunkelgelbDark"
                return "Dunkelgelb"
            return cls

        assign_materials(o, mats, make_cls(nl))

    regroup_by_material(mats, smooth_roles={"Gunmetal", "SteelTyre"})


def split_sharp_edges(obj: bpy.types.Object, angle_deg: float = 35.0) -> None:
    """Split edges sharper than angle_deg so smooth shading stays silky on curves and crisp on corners."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    thresh = math.radians(angle_deg)
    sharp = [
        e for e in bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh
    ]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def build_loco_lner_a4(src_dir: Path) -> None:
    src = src_dir / "class_a4_sir_nigel_gresley_wartime_black.glb"
    # Strip separate tender, invisible cab interior pipes/clocks/seats, micro-rivets,
    # 3D text meshes, floating rear cab strips, and spiky thin bands/pipes.
    drop_parents = (
        # Tender components
        "coal_", "main body.002", "rear little wheel.001", "rear little wheel.002",
        "rear little wheel.003", "rear little wheel.004", "axel hubs.001", "axel hubs.003",
        "axel hubs.004", "axel hubs.005", "wheels.001", "rivets.001", "rear bogie.001",
        "bits.002", "canopy_", "tender door", "backboard_", "front buffer.001",
        "coupler.002", "coupler.003", "grab rails rear.001", "portholes_", "step.001",
        "plane_98", "handle_99", "handle.001", "lamp holders.002", "sphere_101", "pipes.007",
        # Invisible cab interior & micro-clutter
        "pipes_", "pipes.001", "pipes.002", "pipes.003", "pipes.004", "pipes.005", "pipes.006",
        "taps & pipes", "taps and pipes", "clocks_", "fire door", "console_", "seats_",
        "rivets_", "front rivets", "roof rivets", "side rivets", "more rivets", "centre rivet",
        "text_", "text.001", "text.002", "text.006",
        "wishbone suspension", "copper pipes front", "copper pipe holders", "front hoses",
        "side hatches", "static wheel parts",
        # Floating rear coupling tabs, hidden firebox inner shell, and spiky thin boiler bands/pipes
        "bits_104", "main body.003", "body bands", "side pipe thin", "side pipe think",
    )
    items = import_clean(src, drop_parent_substrings=drop_parents)

    # Trim tender-side headlamp on Cylinder.006_112 and drop tiny 3D silver lettering on NamePlate_129.
    kept_items: list[tuple[bpy.types.Object, str, str]] = []
    for o, pname, orig_mat in items:
        pl = pname.lower()
        if "nameplate" in pl and "silver" in orig_mat.lower():
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        if "cylinder.006" in pl:
            removed = delete_faces_pred(o, lambda f: f.calc_center_median().y > 3.16)
            if removed:
                print(f"  [loco-lner-a4] trimmed {removed} tender-side faces from {pname} ({o.name})")
        if len(o.data.polygons) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        kept_items.append((o, pname, orig_mat))

    objs = [o for o, _, _ in kept_items]
    # Raw front (-Y streamlined wedge nose) rotates +90 deg around Z -> +X forward, -Y right, +Z up.
    scale = normalize_align(objs, rot_z_deg=90.0, target_length_m=14.20)
    print(f"  [loco-lner-a4] scale={scale:.4f}, kept_objs={len(objs)}")

    for o in objs:
        clean_obj(o, weld_dist=0.0015)

    # Two-tier decimation: keep streamlined boiler fairing, window frames & 4-6-2 wheelsets crisp,
    # and water-fill secondary underframe/valve gear.
    hero_caps: dict[str, int] = {
        "chiney_8": 450,
        "window frames": 720,
        "hand rails side": 420,
    }
    protected: set[str] = set()
    by_parent: dict[str, list[bpy.types.Object]] = {}
    for o, pname, _ in kept_items:
        by_parent.setdefault(pname.lower(), []).append(o)

    for pl, plist in by_parent.items():
        total_p = sum(tri_count(x) for x in plist)
        if pl.startswith("main body_13"):
            for x in plist:
                share = max(120, int(4600 * tri_count(x) / max(1, total_p)))
                decimate_to(x, share, min_keep=min(tri_count(x), 80))
                protected.add(x.name)
        elif pl.startswith("big whee"):
            for x in plist:
                share = max(48, int(580 * tri_count(x) / max(1, total_p)))
                decimate_to(x, share, min_keep=min(tri_count(x), 40))
                protected.add(x.name)
        elif pl.startswith("front little wheel") or pl.startswith("rear little wheel"):
            for x in plist:
                share = max(36, int(340 * tri_count(x) / max(1, total_p)))
                decimate_to(x, share, min_keep=min(tri_count(x), 30))
                protected.add(x.name)
        elif pl.startswith("back & forth front") or pl.startswith("cylinder_110") or pl.startswith("axel hubs"):
            for x in plist:
                share = max(24, int(140 * tri_count(x) / max(1, total_p)))
                decimate_to(x, share, min_keep=min(tri_count(x), 20))
        else:
            for key, cap in hero_caps.items():
                if pl.startswith(key):
                    for x in plist:
                        share = max(40, int(cap * tri_count(x) / max(1, total_p)))
                        decimate_to(x, share, min_keep=min(tri_count(x), 32))
                        protected.add(x.name)
                    break

    decimate_waterfill(objs, total_budget=11_500, protected=protected)
    for _ in range(2):
        cur_tot = sum(tri_count(o) for o in objs)
        if cur_tot <= 14_200:
            break
        decimate_waterfill(objs, total_budget=max(8_500, 13_600 - (cur_tot - 13_600)), protected=protected)
    total_after = sum(tri_count(o) for o in objs)
    print(f"  [loco-lner-a4] total after decimation: {total_after:,} tris across {len(objs)} meshes")

    mats = make_materials()
    for o, pname, orig_mat in kept_items:
        pl = pname.lower()
        ml = orig_mat.lower()

        def make_cls(p_l: str, m_l: str):
            def cls(c: Vector, n: Vector) -> str:
                if "window" in p_l:
                    return "LnerCabGlass" if "glass" in m_l else "LnerChassisIron"
                if "cylinder.006" in p_l:
                    if "glass" in m_l:
                        return "LnerCabGlass"
                    if "white" in m_l:
                        return "LampWhite"
                    return "LnerChassisIron"
                if "whislte" in p_l or "whistle" in p_l:
                    return "LnerBrassTrim"
                if "lamp holder" in p_l:
                    return "LnerSteelRods"
                if "nameplate" in p_l:
                    return "LnerBufferRed"
                if "front buffer" in p_l:
                    return "LnerSteelRods" if "silver" in m_l else "LnerChassisIron"
                if "coupler" in p_l:
                    return "LnerSteelRods"
                if "big whee" in p_l or "little wheel" in p_l:
                    return "LnerSteelRods" if "silver" in m_l else "LnerChassisIron"
                if any(k in p_l for k in ("main gear", "gear back", "back & forth", "cylinder.00", "cylinder.01")):
                    return "LnerSteelRods"
                if "cylinder_110" in p_l or "tanks_" in p_l:
                    if "copper" in m_l or "gold" in m_l:
                        return "LnerBrassTrim"
                    return "LnerSteelRods" if "silver" in m_l else "LnerChassisIron"
                if "chiney" in p_l or "roof gutter" in p_l:
                    return "LnerSootRoof"
                if any(k in p_l for k in ("bogie", "undercarriage", "wheels_68", "axel hubs", "front things", "cube_")):
                    return "LnerChassisIron"
                if "main body" in p_l:
                    # Front buffer beam in classic British vermilion red.
                    if c.x > 6.65 and 0.72 < c.z < 1.48 and abs(c.y) < 1.32 and n.x > 0.65:
                        return "LnerBufferRed"
                    if "roof" in m_l or (c.z > 3.72 and n.z > 0.45):
                        return "LnerSootRoof"
                    if c.z < 1.05:
                        return "LnerChassisIron"
                    return "LnerWartimeBlack"
                if "silver" in m_l or "gold" in m_l or "copper" in m_l:
                    return "LnerBrassTrim" if ("copper" in m_l or "gold" in m_l) else "LnerSteelRods"
                if "roof" in m_l:
                    return "LnerSootRoof"
                return "LnerWartimeBlack"
            return cls

        assign_materials(o, mats, make_cls(pl, ml))

    grouped = regroup_by_material(mats, smooth_roles={"LnerWartimeBlack", "LnerSteelRods", "LnerBrassTrim", "LampWhite"})
    for g in grouped:
        if g.name == "LnerWartimeBlack":
            split_sharp_edges(g, angle_deg=35.0)


BUILDERS = {
    "armored-gun-car": build_armored_gun_car,
    "loco-lner-a4": build_loco_lner_a4,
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
        export_animations=False,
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
    assert abs(gmin[1]) <= 0.01, f"{slug}: railhead Y={gmin[1]} != 0"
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

    # Railbed slab + 1.435 m standard-gauge reference rails added strictly after export.
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.0, 0.0, -0.04)) @ Matrix.Diagonal((md * 1.4, 3.6, 0.08, 1.0)))
    gm = bpy.data.meshes.new("_RailRef")
    bm.to_mesh(gm)
    bm.free()
    gmat = bpy.data.materials.new("_RailRefMat")
    gmat.use_nodes = True
    gmat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.34, 0.31, 1.0)
    gmat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92
    gm.materials.append(gmat)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("_RailRef", gm))
    for side in (-1.0, 1.0):
        rbm = bmesh.new()
        bmesh.ops.create_cube(
            rbm,
            size=1.0,
            matrix=Matrix.Translation((0.0, side * 0.7175, -0.02)) @ Matrix.Diagonal((md * 1.4, 0.07, 0.04, 1.0)),
        )
        rm = bpy.data.meshes.new(f"_Rail{side}")
        rbm.to_mesh(rm)
        rbm.free()
        rmat = bpy.data.materials.new(f"_RailMat{side}")
        rmat.use_nodes = True
        bsdf = rmat.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (0.55, 0.56, 0.58, 1.0)
        bsdf.inputs["Metallic"].default_value = 0.85
        rm.materials.append(rmat)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new(f"_Rail{side}", rm))

    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 16
    scene.cycles.use_denoising, scene.cycles.max_bounces = False, 2
    scene.render.resolution_x, scene.render.resolution_y, scene.render.image_settings.file_format = 800, 480, "PNG"
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.76, 0.82, 0.89, 1.0), 1.15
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

    def shoot(name: str, pos: Vector, target: Vector, ortho_scale: float) -> None:
        co.location, cd.ortho_scale = pos, ortho_scale
        co.rotation_euler = (target - pos).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / f"{slug}_{name}.png")
        bpy.ops.render.render(write_still=True)

    shoot("side", ctr + Vector((0.0, -dist, 0.0)), ctr, md * 1.18)
    shoot("front", ctr + Vector((dist, 0.0, 0.0)), ctr, max(sz.y, sz.z) * 1.85)
    shoot("34", ctr + Vector((dist * 0.65, -dist * 0.62, dist * 0.34)), ctr, md * 1.08)


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=("all",) + tuple(BUILDERS.keys()), required=True)
    parser.add_argument("--src-dir", type=Path, default=DEFAULT_SRC_DIR)
    parser.add_argument("--render-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    targets = list(BUILDERS.keys()) if args.only == "all" else [args.only]
    results = []
    for slug in targets:
        BUILDERS[slug](args.src_dir)
        res = export_and_verify(slug, OUT_DIR / f"{slug}.glb")
        results.append(res)
        if args.render_dir is not None:
            render_sanity(slug, args.render_dir)
    print("SUMMARY:", json.dumps(results))


if __name__ == "__main__":
    main()
