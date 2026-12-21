"""Adapt 4 forensically vetted CC BY 4.0 Sketchfab ship GLBs into Iron Skies vessels.

Inputs (local Downloads, never committed):
  - hms_tiger_1913.glb     (gogiart / agt14032013, Sketchfab b4ec106edd744a6c862e6b6945a5d8af)
  - hms_revenge_1915.glb   (martyn169, Sketchfab b1f0e6871c814cccac69d5fa515f1273)
  - battleship.glb         (Ma Ruey-Cherng / Zmars3D, Sketchfab c2e7bbfb952e4ba8b2736aa16ee0d28d)
  - uss_nc_battleship.glb  (h1ggs, Sketchfab 1565aa9d76784fffb0659e4a246a15aa)

All third-party textures/images, UVs, SketchUp edge-line meshes, camera empties, and
non-mesh nodes are stripped. Original Iron Skies ADR-0015 colour-only Principled BSDF
naval palettes (RN Admiralty AP 507A/507B/507C and USN Measure 22) are assigned, with
horizontal plane bisection along the waterline boot-top so every ship displays crisp
oxide-red anti-fouling below Z=0 and a black boot-top straddling Z=0.

Conventions (matching build_destroyer_v_class.py and MaritimeVesselRenderer.ModelLoader.cs):
  - Blender: +Y bow, +X starboard, +Z up, waterline Z = 0.0, midships near (0, 0).
  - glTF Y-up export: -Z bow, +X starboard, +Y up, waterline Y = 0.0, 1:1 true metres.
  - Zero embedded images/textures/samplers, POSITION+NORMAL only, <= 2.0 MB, ~15k-30k tris.

Run all 4 ships + sanity renders:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/adapt_ccby_ships.py -- \\
        --render-dir ~/.cache/iron-skies/ship-adapters

Run a single ship:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/adapt_ccby_ships.py -- \\
        --ship hms-revenge --render-dir ~/.cache/iron-skies/ship-adapters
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
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "vessels"
DOWNLOADS = Path("/home/pavel/Downloads")

# Forensic guardrail: reject any hidden ripped-game / GPL signatures immediately.
FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "vehicle#", "hp_bow", "hp_stern", "mp_gm",
    "mp_cm", "bsd014", "bgm080", "bgt038", "_dds", "not my model",
)

# Original ADR-0015 colour-only PBR naval palettes (linear values matching build_destroyer_v_class.py).
RN_PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "HullUpperGrey": ((0.34, 0.37, 0.40), 0.74, 0.24),       # AP 507B Home Fleet medium grey
    "HullSheerDark": ((0.27, 0.30, 0.33), 0.78, 0.26),       # AP 507A weathered dark grey
    "HullBootTop": ((0.065, 0.072, 0.082), 0.62, 0.16),      # Black waterline boot-top
    "HullLowerRed": ((0.35, 0.095, 0.078), 0.78, 0.10),      # Admiralty oxide anti-fouling red
    "DeckCorticine": ((0.165, 0.18, 0.19), 0.86, 0.12),      # Dark non-slip corticine deck
    "DeckWood": ((0.34, 0.27, 0.19), 0.88, 0.04),            # Weathered teak planking
    "SuperMid": ((0.38, 0.41, 0.44), 0.72, 0.24),            # Mid-grey deckhouses & casings
    "SuperLight": ((0.46, 0.49, 0.52), 0.68, 0.24),          # AP 507C light grey bridge & turrets
    "FunnelCap": ((0.062, 0.065, 0.072), 0.85, 0.20),        # Soot-black funnel caps & roofs
    "Gunmetal": ((0.14, 0.155, 0.175), 0.44, 0.80),          # Oiled steel barrels & fittings
    "Bronze": ((0.66, 0.47, 0.18), 0.30, 0.90),              # Manganese bronze propellers
    "BoatWhite": ((0.74, 0.73, 0.69), 0.72, 0.05),           # Off-white clinker boats
    "BridgeGlass": ((0.08, 0.13, 0.18), 0.14, 0.68),         # Tinted bridge glazing
    "Canvas": ((0.55, 0.52, 0.44), 0.92, 0.02),              # Khaki canvas covers / cordage
    "MastSteel": ((0.26, 0.29, 0.32), 0.64, 0.48),           # Painted steel masts & rigging
}

# USN Measure 22 (1942-1944 Atlantic/Pacific): 5-N Navy Blue hull, 5-H Haze Gray superstructure,
# 5-O Ocean Gray turrets, 20-B Deck Blue horizontal decks, black boot-top, oxide-red keel.
USN_PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "HullUpperGrey": ((0.11, 0.15, 0.22), 0.74, 0.22),       # Navy Blue 5-N lower hull side
    "HullSheerDark": ((0.15, 0.20, 0.27), 0.76, 0.24),       # Dark blue-grey trim / shadows
    "HullBootTop": ((0.055, 0.062, 0.072), 0.60, 0.16),      # Black waterline boot-top
    "HullLowerRed": ((0.33, 0.085, 0.070), 0.78, 0.10),      # Anti-fouling oxide red
    "DeckCorticine": ((0.095, 0.125, 0.175), 0.86, 0.10),    # Deck Blue 20-B steel deck
    "DeckWood": ((0.105, 0.135, 0.185), 0.86, 0.06),         # Stained Deck Blue 20-B planked deck
    "SuperMid": ((0.24, 0.29, 0.35), 0.70, 0.24),            # Ocean Gray 5-O upper hull / turrets
    "SuperLight": ((0.39, 0.44, 0.50), 0.68, 0.24),          # Haze Gray 5-H superstructure
    "FunnelCap": ((0.060, 0.064, 0.072), 0.85, 0.20),        # Soot-black funnel caps
    "Gunmetal": ((0.13, 0.15, 0.175), 0.42, 0.82),           # Dark gunmetal barrels
    "Bronze": ((0.64, 0.46, 0.18), 0.30, 0.90),              # Bronze propellers
    "BoatWhite": ((0.68, 0.70, 0.72), 0.72, 0.06),           # Light grey launches
    "BridgeGlass": ((0.07, 0.12, 0.17), 0.14, 0.68),         # Bridge glazing
    "Canvas": ((0.50, 0.49, 0.44), 0.92, 0.02),              # Canvas covers
    "MastSteel": ((0.28, 0.33, 0.39), 0.64, 0.46),           # Haze/Ocean grey masts
}

MAX_GLB_BYTES = 2_000_000
MIN_TRIS = 15_000
MAX_TRIS = 30_000


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Adapt CC BY 4.0 Sketchfab ship GLBs.")
    parser.add_argument(
        "--ship",
        choices=("all", "hms-tiger", "hms-revenge", "allied-battleship", "uss-nc-battleship"),
        default="all",
    )
    parser.add_argument("--render-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    return parser.parse_args(argv)


def forensic_check_glb_header(path: Path) -> None:
    with path.open("rb") as fp:
        magic, version, _length = struct.unpack("<4sII", fp.read(12))
        assert magic == b"glTF" and version == 2, f"Not a glTF 2.0 GLB: {path}"
        chunk_len, _chunk_type = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(chunk_len).decode("utf-8"))

    strings: list[str] = []
    strings.extend(n.get("name", "") for n in gltf.get("nodes", []))
    strings.extend(m.get("name", "") for m in gltf.get("meshes", []))
    strings.extend(m.get("name", "") for m in gltf.get("materials", []))
    strings.extend(i.get("name", "") for i in gltf.get("images", []))
    blob = " ".join(strings).lower()
    hits = [tok for tok in FORBIDDEN_TOKENS if tok in blob]
    if hits:
        raise RuntimeError(f"Forensic check FAILED for {path.name}: forbidden tokens {hits}")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_palette_materials(palette: dict[str, tuple[tuple[float, float, float], float, float]]) -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}
    for name, (rgb, rough, metal) in palette.items():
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


def purge_images_textures_and_non_meshes(drop_edge_color: bool = False, drop_name_substrings: tuple[str, ...] = ()) -> None:
    # Remove any non-mesh objects after baking world transforms onto mesh objects.
    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    to_remove: list[bpy.types.Object] = []

    for o in meshes:
        world_mat = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world_mat
        mnames = [s.material.name.lower() if s.material else "" for s in o.material_slots]
        name_l = o.name.lower()
        should_drop = (
            len(o.data.polygons) == 0
            or (drop_edge_color and any("edge_color" in mn for mn in mnames))
            or any(sub in name_l for sub in drop_name_substrings)
        )
        if should_drop:
            to_remove.append(o)

    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or o in to_remove:
            bpy.data.objects.remove(o, do_unlink=True)

    # Make mesh data single-user, apply transforms into vertices, clear UV & color layers.
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        while len(o.data.uv_layers) > 0:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        while len(o.data.color_attributes) > 0:
            o.data.color_attributes.remove(o.data.color_attributes[0])

    # Purge all original images, textures, cameras, lights.
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for tex in list(bpy.data.textures):
        bpy.data.textures.remove(tex, do_unlink=True)
    for cam in list(bpy.data.cameras):
        bpy.data.cameras.remove(cam, do_unlink=True)
    for lgt in list(bpy.data.lights):
        bpy.data.lights.remove(lgt, do_unlink=True)


def get_scene_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    mins = Vector((1e18, 1e18, 1e18))
    maxs = Vector((-1e18, -1e18, -1e18))
    for o in objs:
        for v in o.data.vertices:
            co = v.co
            mins.x, mins.y, mins.z = min(mins.x, co.x), min(mins.y, co.y), min(mins.z, co.z)
            maxs.x, maxs.y, maxs.z = max(maxs.x, co.x), max(maxs.y, co.y), max(maxs.z, co.z)
    return mins, maxs


def transform_all_meshes(rot_z_deg: float, waterline_raw_z: float, target_loa: float,
                         center_objs: list[bpy.types.Object] | None = None) -> float:
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    rot_m = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
    for o in meshes:
        o.data.transform(rot_m)

    ref_objs = center_objs if center_objs else meshes
    ref_min, ref_max = get_scene_bounds(ref_objs)
    all_min, all_max = get_scene_bounds(meshes)

    cx = 0.5 * (ref_min.x + ref_max.x)
    cy = 0.5 * (all_min.y + all_max.y)
    raw_loa = all_max.y - all_min.y
    scale = target_loa / raw_loa

    xform = Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Translation((-cx, -cy, -waterline_raw_z))
    for o in meshes:
        o.data.transform(xform)
        o.data.update()
    return scale


def split_obj_by_material(obj: bpy.types.Object) -> list[bpy.types.Object]:
    """Ensure each object carries at most one material (for clean per-role decimation)."""
    if len(obj.material_slots) <= 1:
        return [obj]
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type="MATERIAL")
    return list(bpy.context.selected_objects)


def collect_islands(bm: bmesh.types.BMesh) -> list[tuple[list[bmesh.types.BMFace], Vector, Vector]]:
    """Return connected face islands with their axis-aligned bounding boxes."""
    visited: set[bmesh.types.BMFace] = set()
    islands: list[tuple[list[bmesh.types.BMFace], Vector, Vector]] = []
    for f in bm.faces:
        if f in visited:
            continue
        stack = [f]
        visited.add(f)
        isl: list[bmesh.types.BMFace] = []
        mn, mx = Vector((1e18, 1e18, 1e18)), Vector((-1e18, -1e18, -1e18))
        while stack:
            cur = stack.pop()
            isl.append(cur)
            for v in cur.verts:
                co = v.co
                mn.x, mn.y, mn.z = min(mn.x, co.x), min(mn.y, co.y), min(mn.z, co.z)
                mx.x, mx.y, mx.z = max(mx.x, co.x), max(mx.y, co.y), max(mx.z, co.z)
            for e in cur.edges:
                for nf in e.link_faces:
                    if nf not in visited:
                        visited.add(nf)
                        stack.append(nf)
        islands.append((isl, mn, mx))
    return islands


def clean_bmesh(obj: bpy.types.Object, weld_dist: float, remove_coplanar: bool = False,
                dedup_ignore_sign: bool = False, drop_tiny_islands_m: float = 0.0,
                dedup_islands: bool = False) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld_dist)
    bmesh.ops.dissolve_degenerate(bm, dist=max(weld_dist * 0.5, 1e-5), edges=list(bm.edges))
    loose_edges = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_edges:
        bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")
    loose_verts = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    if drop_tiny_islands_m > 0.0 or dedup_islands:
        drop_faces: list[bmesh.types.BMFace] = []
        seen_islands: dict[tuple[int, ...], tuple[float, list[bmesh.types.BMFace]]] = {}
        for island, mn, mx in collect_islands(bm):
            if drop_tiny_islands_m > 0.0 and max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z) < drop_tiny_islands_m:
                drop_faces.extend(island)
                continue
            if dedup_islands and len(island) >= 12:
                # SketchUp glTF exports duplicate inner/outer shells with identical bbox & face counts.
                key = (round(mn.x * 2), round(mn.y * 2), round(mn.z * 2), round(mx.x * 2), round(mx.y * 2), round(mx.z * 2))
                center = (mn + mx) * 0.5
                out_score = sum(1.0 if ff.normal.dot(ff.calc_center_median() - center) > 0.0 else -1.0 for ff in island)
                prev = seen_islands.get(key)
                if prev is None:
                    seen_islands[key] = (out_score, island)
                elif len(island) >= int(len(prev[1]) * 0.8) and len(prev[1]) >= int(len(island) * 0.8):
                    if out_score > prev[0]:
                        drop_faces.extend(prev[1])
                        seen_islands[key] = (out_score, island)
                    else:
                        drop_faces.extend(island)
        if drop_faces:
            bmesh.ops.delete(bm, geom=drop_faces, context="FACES")

    if remove_coplanar:
        bm.faces.ensure_lookup_table()
        seen: dict[tuple[int, int, int, int, int, int], bmesh.types.BMFace] = {}
        dup_faces = []
        for f in bm.faces:
            c, n = f.calc_center_median(), f.normal
            if dedup_ignore_sign:
                an = n if (n.x, n.y, n.z) >= (-n.x, -n.y, -n.z) else -n
                key = (round(c.x * 12), round(c.y * 12), round(c.z * 12), round(an.x * 3), round(an.y * 3), round(an.z * 3))
                prev = seen.get(key)
                if prev is None:
                    seen[key] = f
                else:
                    ref = Vector((0.0, c.y, 6.0 if c.z > 0.0 else -2.0))
                    sc_cur = n.z if abs(n.z) > 0.7 else n.dot(c - ref)
                    sc_prv = prev.normal.z if abs(prev.normal.z) > 0.7 else prev.normal.dot(c - ref)
                    if sc_cur > sc_prv:
                        dup_faces.append(prev)
                        seen[key] = f
                    else:
                        dup_faces.append(f)
            else:
                key = (round(c.x * 20), round(c.y * 20), round(c.z * 20), round(n.x * 4), round(n.y * 4), round(n.z * 4))
                if key in seen:
                    dup_faces.append(f)
                else:
                    seen[key] = f
        if dup_faces:
            bmesh.ops.delete(bm, geom=dup_faces, context="FACES")

    zero_faces = [f for f in bm.faces if f.calc_area() < 1e-7]
    if zero_faces:
        bmesh.ops.delete(bm, geom=zero_faces, context="FACES")

    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    # Clear stale custom split normals from third-party exports so shading follows clean geometry.
    if hasattr(obj.data, "has_custom_normals") and obj.data.has_custom_normals:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        except Exception:
            pass
    obj.data.validate(verbose=False)
    obj.data.update()


def bisect_object_at_z_planes(obj: bpy.types.Object, z_planes: tuple[float, ...]) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for z in z_planes:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        if not geom:
            break
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            dist=1e-4,
            plane_co=(0.0, 0.0, z),
            plane_no=(0.0, 0.0, 1.0),
            clear_inner=False,
            clear_outer=False,
        )
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def join_objects(objs: list[bpy.types.Object], name: str) -> bpy.types.Object:
    objs = [o for o in objs if o is not None and o.name in bpy.data.objects and len(o.data.polygons) > 0]
    assert objs, f"Cannot join empty list for {name}"
    if len(objs) == 1:
        objs[0].name = name
        objs[0].data.name = name
        return objs[0]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active
    res.name = name
    res.data.name = name
    return res


def poly_tri_count(obj: bpy.types.Object) -> int:
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def apply_decimate(obj: bpy.types.Object, name: str, dec_type: str,
                   ratio: float = 1.0, angle_deg: float = 0.0) -> None:
    mod = obj.modifiers.new(name=name, type="DECIMATE")
    mod.decimate_type = dec_type
    if dec_type == "DISSOLVE":
        mod.angle_limit = math.radians(angle_deg)
        mod.delimit = {"NORMAL"}
    else:
        mod.ratio = ratio
        mod.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def decimate_object_to_target(obj: bpy.types.Object, target_tris: int, min_keep: int = 80,
                              planar_deg: float = 0.0, aggressive_weld: bool = False) -> None:
    if planar_deg > 0.0:
        apply_decimate(obj, "Planar", "DISSOLVE", angle_deg=planar_deg)
    cur = poly_tri_count(obj)
    if cur <= target_tris or cur <= min_keep:
        return
    apply_decimate(obj, "Decimate", "COLLAPSE", ratio=max(min_keep / cur, min(1.0, target_tris / cur)))
    clean_bmesh(obj, weld_dist=0.0, remove_coplanar=False)
    if aggressive_weld:  # Only for isolated micro-ornament clutter (never main hulls/turrets).
        for wdist in (0.08, 0.16, 0.30):
            if poly_tri_count(obj) <= int(target_tris * 1.25):
                break
            clean_bmesh(obj, weld_dist=wdist, remove_coplanar=True, drop_tiny_islands_m=wdist * 3.0)
            cur = poly_tri_count(obj)
            if cur <= target_tris:
                break
            apply_decimate(obj, "Decimate2", "COLLAPSE", ratio=max(min_keep / cur, min(1.0, target_tris / cur)))
            clean_bmesh(obj, weld_dist=0.0, remove_coplanar=False)


def replace_with_single_material(obj: bpy.types.Object, mat: bpy.types.Material) -> None:
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.material_index = 0


def assign_role_faces_by_predicate(obj: bpy.types.Object, role_mats: dict[str, bpy.types.Material],
                                   classifier) -> None:
    """Assign each polygon a palette material using classifier(poly_center, poly_normal, orig_mat)."""
    orig_mats = [s.material.name if s.material else "" for s in obj.material_slots]
    used_roles: list[str] = []
    role_to_idx: dict[str, int] = {}
    assignments: list[int] = []

    for p in obj.data.polygons:
        orig_name = orig_mats[p.material_index] if p.material_index < len(orig_mats) else ""
        role = classifier(p.center, p.normal, orig_name)
        idx = role_to_idx.get(role)
        if idx is None:
            idx = len(used_roles)
            role_to_idx[role] = idx
            used_roles.append(role)
        assignments.append(idx)

    obj.data.materials.clear()
    for r in used_roles:
        obj.data.materials.append(role_mats[r])
    obj.data.polygons.foreach_set("material_index", assignments)
    obj.data.update()


def regroup_by_final_material(role_mats: dict[str, bpy.types.Material], smooth_roles: set[str]) -> list[bpy.types.Object]:
    """Split multi-material meshes and join into one clean object per palette material."""
    parts: list[bpy.types.Object] = []
    for o in [ob for ob in list(bpy.context.scene.objects) if ob.type == "MESH"]:
        if len(o.data.polygons) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        parts.extend(split_obj_by_material(o))

    buckets: dict[str, list[bpy.types.Object]] = {}
    for p in parts:
        m = p.material_slots[0].material if p.material_slots else None
        key = m.name if m else "HullUpperGrey"
        buckets.setdefault(key, []).append(p)

    # Remove all old materials except palette materials before exporting.
    out_objs: list[bpy.types.Object] = []
    for role, objs in sorted(buckets.items()):
        joined = join_objects(objs, role)
        if role in role_mats:
            replace_with_single_material(joined, role_mats[role])
        use_smooth = role in smooth_roles
        for poly in joined.data.polygons:
            poly.use_smooth = use_smooth
        joined.data.validate(verbose=False)
        joined.data.update()
        out_objs.append(joined)

    # Purge any leftover orphan materials.
    keep = set(role_mats.values())
    for m in list(bpy.data.materials):
        if m not in keep:
            bpy.data.materials.remove(m, do_unlink=True)
    return out_objs


def orient_hull_normals_outward(hull_objs: list[bpy.types.Object], mid_z_fn) -> None:
    """Flip any hull face whose normal points inward toward the centerline at its Y station."""
    for obj in hull_objs:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.normal_update()
        out_count = 0
        total = len(bm.faces)
        for f in bm.faces:
            c = f.calc_center_median()
            ref = Vector((0.0, c.y, mid_z_fn(c.z)))
            if f.normal.dot(c - ref) > 0.0:
                out_count += 1
        if total > 0 and out_count < total * 0.5:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            bm.normal_update()
            print(f"  [normals] reversed inverted hull mesh {obj.name} ({out_count}/{total} were outward)")
        else:
            print(f"  [normals] {obj.name}: {out_count}/{total} outward ({100.0 * out_count / max(1, total):.1f}%)")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()


def build_hms_tiger() -> tuple[dict[str, bpy.types.Material], float]:
    source = DOWNLOADS / "hms_tiger_1913.glb"
    forensic_check_glb_header(source)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(source))
    purge_images_textures_and_non_meshes(drop_edge_color=False)

    # Raw bow is -Y, stern is +Y -> rotate 180 deg around Z.
    # Waterline is exact seam at raw Z = 7.81 (red lower hull acmat_1 ends at 7.81).
    scale = transform_all_meshes(rot_z_deg=180.0, waterline_raw_z=7.81, target_loa=214.6)
    print(f"[hms-tiger] scale={scale:.5f}")

    # Pre-clean and decimate per original mesh/material before joining.
    # Object_2..5 (acmat_3) = 383k tris in a 10x2x1.5m bow ornament/anchor-chain cluster;
    # weld aggressively and collapse to keep silhouette weight modest.
    budgets_by_mat = {
        "acmat_3": 300,
        "acmat_4": 650,     # bronze propellers (51k -> 650)
        "acmat_1": 2800,    # lower hull (101k -> 2800)
        "acmat_2": 1400,    # casemate/deck details (2.5k -> 1400)
        "acmat_5": 1900,    # white trim/boats/rigging (29k -> 1900)
        "acmat_6": 800,     # boats/canvas
        "acmat_7": 150,     # dark funnel/gun trim
        "acmat_8": 80,      # masts/cables
    }
    mat_counts_0: dict[str, int] = {}
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        if mname == "acmat_0":
            mat_counts_0[o.name] = poly_tri_count(o)

    total_acmat0 = max(1, sum(mat_counts_0.values()))
    acmat0_budget = 12_500

    # Group non-acmat_0 counts so each object gets a proportional share of its material budget.
    mat_totals: dict[str, int] = {}
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        mat_totals[mname] = mat_totals.get(mname, 0) + poly_tri_count(o)

    for o in [ob for ob in list(bpy.context.scene.objects) if ob.type == "MESH"]:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        orig_tris = poly_tri_count(o)
        if mname in ("acmat_0", "acmat_1", "acmat_2"):
            # Tight weld + opposite-normal coplanar dedup eliminates z-fighting without hull flares.
            clean_bmesh(o, weld_dist=0.015, remove_coplanar=True, dedup_ignore_sign=True)
        elif mname == "acmat_3":
            clean_bmesh(o, weld_dist=0.18, remove_coplanar=True, dedup_ignore_sign=True)
        elif mname == "acmat_4":
            # High-poly bronze propellers (25.6k each); moderate weld lets decimation reach ~350 tris.
            clean_bmesh(o, weld_dist=0.06, remove_coplanar=True, dedup_ignore_sign=True)
        else:
            clean_bmesh(o, weld_dist=0.015, remove_coplanar=True, dedup_ignore_sign=True)

        if mname == "acmat_0":
            share = max(200, int(acmat0_budget * orig_tris / total_acmat0))
            decimate_object_to_target(o, share, min_keep=100, planar_deg=3.0)
        elif mname in budgets_by_mat:
            share = max(80, int(budgets_by_mat[mname] * orig_tris / max(1, mat_totals[mname])))
            decimate_object_to_target(
                o,
                share,
                min_keep=60,
                planar_deg=(3.0 if o.name == "Object_19" else 0.0),
                aggressive_weld=(mname == "acmat_3"),
            )
        print(f"  [hms-tiger] {o.name:10s} ({mname}): {orig_tris:6d} -> {poly_tri_count(o):5d} tris")

    # Bisect hull objects near waterline boot-top Z = -0.75, +0.65 m.
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        if mname in ("acmat_1", "acmat_0"):
            bisect_object_at_z_planes(o, (-0.75, 0.65))

    mats = make_palette_materials(RN_PALETTE)

    def classify(center: Vector, normal: Vector, orig_mat: str) -> str:
        z = center.z
        nz = normal.z
        if orig_mat == "acmat_4":
            return "Bronze"
        if orig_mat == "acmat_1":
            if z > -0.75:
                return "HullBootTop"
            return "HullLowerRed"
        if orig_mat == "acmat_3":
            return "Gunmetal"
        if orig_mat == "acmat_6":
            # Funnel cap discs sit at raw z=[21.2, 26.9] -> shifted [13.4, 19.1], amidships.
            return "FunnelCap"
        if orig_mat == "acmat_7":
            return "FunnelCap"
        if orig_mat == "acmat_8":
            return "MastSteel"
        if orig_mat == "acmat_5":
            return "BoatWhite" if z < 15.0 else "MastSteel"
        if orig_mat == "acmat_2":
            return "DeckWood" if abs(nz) > 0.65 else "HullSheerDark"
        # acmat_0: upper hull, decks, turrets, funnels, superstructure, masts
        if z < -0.75:
            return "HullLowerRed"
        if z <= 0.65:
            return "HullBootTop"
        if abs(nz) > 0.72 and z < 12.6:
            return "DeckWood"
        if abs(nz) > 0.72 and 12.6 <= z < 26.5:
            return "DeckCorticine"
        if z >= 25.0 and abs(center.x) < 6.5 and -25.0 < center.y < 30.0:
            return "FunnelCap" if z < 36.5 else "MastSteel"
        if z < 8.5:
            return "HullUpperGrey"
        if z < 15.5:
            return "SuperMid"
        return "SuperLight"

    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        assign_role_faces_by_predicate(o, mats, classify)

    objs = regroup_by_final_material(mats, smooth_roles={"HullLowerRed", "HullBootTop", "HullUpperGrey", "Bronze"})
    orient_hull_normals_outward(
        [o for o in objs if o.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
        mid_z_fn=lambda z: -2.0 if z < -0.75 else (0.0 if z <= 0.65 else 4.0),
    )
    return mats, scale


def decimate_revenge_superlight_preserving_hull(merged: bpy.types.Object, target_tris: int) -> None:
    """Keep the 189 m hull shell silky smooth while compressing dense turrets/casemates."""
    bm = bmesh.new()
    bm.from_mesh(merged.data)
    hull_faces: list[bmesh.types.BMFace] = []
    other_faces: list[bmesh.types.BMFace] = []
    for isl, mn, mx in collect_islands(bm):
        (hull_faces if max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z) > 60.0 else other_faces).extend(isl)
    if not hull_faces or not other_faces:
        bm.free()
        decimate_object_to_target(merged, target_tris, min_keep=80)
        return

    bm_hull = bm.copy()
    bm_hull.faces.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    hull_idx = {f.index for f in hull_faces}
    bmesh.ops.delete(bm_hull, geom=[f for f in bm_hull.faces if f.index not in hull_idx], context="FACES")
    bmesh.ops.delete(bm, geom=hull_faces, context="FACES")
    hull_mesh = bpy.data.meshes.new("tmp_rev_hull")
    bm_hull.to_mesh(hull_mesh)
    bm_hull.free()
    hull_obj = bpy.data.objects.new("tmp_rev_hull", hull_mesh)
    bpy.context.scene.collection.objects.link(hull_obj)
    bm.to_mesh(merged.data)
    bm.free()
    merged.data.update()

    hull_budget = min(poly_tri_count(hull_obj), int(target_tris * 0.40))
    other_budget = max(2000, target_tris - hull_budget)
    print(f"  [hms-revenge] split hull={poly_tri_count(hull_obj)}->{hull_budget}, super={poly_tri_count(merged)}->{other_budget}")
    decimate_object_to_target(hull_obj, hull_budget, min_keep=1800)
    clean_bmesh(merged, weld_dist=0.02, remove_coplanar=True, dedup_ignore_sign=True, drop_tiny_islands_m=4.2, dedup_islands=True)
    decimate_object_to_target(merged, other_budget, min_keep=1200)
    if poly_tri_count(merged) > int(other_budget * 1.4):
        clean_bmesh(merged, weld_dist=0.03, remove_coplanar=True, dedup_ignore_sign=True, drop_tiny_islands_m=6.0, dedup_islands=True)
        decimate_object_to_target(merged, other_budget, min_keep=1200)
    print(f"  [hms-revenge] post-split hull={poly_tri_count(hull_obj)}, super={poly_tri_count(merged)}")
    mat_keep = merged.material_slots[0].material if merged.material_slots else None
    join_objects([hull_obj, merged], "raw_SuperLight")
    if mat_keep:
        replace_with_single_material(bpy.data.objects["raw_SuperLight"], mat_keep)


def build_hms_revenge() -> tuple[dict[str, bpy.types.Material], float]:
    source = DOWNLOADS / "hms_revenge_1915.glb"
    forensic_check_glb_header(source)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(source))
    purge_images_textures_and_non_meshes(drop_edge_color=True)

    # Raw bow is -X, stern is +X -> rotate -90 deg around Z.
    # Waterline is around raw Z = -58.0 (0022_Maroon ends at -64.32, 0132_LightGray starts at -52.77).
    scale = transform_all_meshes(rot_z_deg=-90.0, waterline_raw_z=-58.0, target_loa=189.1)
    print(f"[hms-revenge] scale={scale:.5f}")

    # Map SketchUp material names directly to ADR-0015 role buckets BEFORE joining/decimating
    # so tiny materials don't collapse away while 817k-poly 0132_LightGray is compressed cleanly.
    revenge_role_map = {
        "0022_Maroon": "HullLowerRed",
        "Color_A07": "HullLowerRed",
        "0045_Goldenrod": "Bronze",
        "0046_Gold": "Bronze",
        "Wood_Deck__medium_Whither": "DeckWood",
        "0043_SaddleBrown": "DeckWood",
        "BrownSquares": "DeckWood",
        "0137_Black": "FunnelCap",
        "Color_M09": "FunnelCap",
        "Color_M08": "FunnelCap",
        "0136_Charcoal": "Gunmetal",
        "0135_DarkGray": "HullSheerDark",
        "Color_M06": "HullSheerDark",
        "0134_DimGray": "SuperMid",
        "Above_Water": "HullUpperGrey",
        "0132_LightGray": "SuperLight",
        "Color_M04": "SuperLight",
        "Color_M02": "SuperLight",
        "Navel_Grey__Generic": "SuperLight",
        "material": "SuperMid",
        "0010_Snow": "BoatWhite",
        "Color_M00": "BoatWhite",
        "Color_D01": "BoatWhite",
        "0007_MistyRose": "BoatWhite",
        "Rope": "Canvas",
        "0087_Cyan": "BridgeGlass",
        "material_2": "BridgeGlass",
    }

    role_budgets = {
        "HullLowerRed": 2400,
        "HullUpperGrey": 1200,
        "HullSheerDark": 2200,
        "SuperLight": 11500,    # carries hull sides + turrets + superstructure + masts!
        "SuperMid": 1600,
        "DeckWood": 1400,
        "FunnelCap": 1100,
        "Gunmetal": 1800,
        "Bronze": 650,
        "BoatWhite": 1000,
        "Canvas": 600,
        "BridgeGlass": 350,
    }

    # Split multi-material SketchUp objects and weld SketchUp triangle soups gently.
    split_parts: list[bpy.types.Object] = []
    for o in [ob for ob in list(bpy.context.scene.objects) if ob.type == "MESH"]:
        split_parts.extend(split_obj_by_material(o))

    buckets: dict[str, list[bpy.types.Object]] = {}
    for o in split_parts:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        role = revenge_role_map.get(mname, "SuperLight")
        buckets.setdefault(role, []).append(o)

    for role, objs in buckets.items():
        merged = join_objects(objs, f"raw_{role}")
        # Drop tiny sub-metre SketchUp fittings AND duplicate inner turret/casemate shells
        # so collapse decimation preserves razor-sharp hulls, turrets, and barrels cleanly.
        weld = 0.015
        drop_map = {
            "SuperLight": 2.40,
            "HullSheerDark": 1.40,
            "Gunmetal": 0.90,
            "FunnelCap": 0.70,
        }
        drop_m = drop_map.get(role, 0.0)
        clean_bmesh(
            merged,
            weld_dist=weld,
            remove_coplanar=True,
            dedup_ignore_sign=True,
            drop_tiny_islands_m=drop_m,
            dedup_islands=(role in ("SuperLight", "HullSheerDark", "Gunmetal", "FunnelCap")),
        )
        budget = role_budgets.get(role, 1200)
        before_tris = poly_tri_count(merged)
        if role == "SuperLight":
            decimate_revenge_superlight_preserving_hull(merged, budget)
            merged = bpy.data.objects["raw_SuperLight"]
        else:
            decimate_object_to_target(
                merged,
                budget,
                min_keep=80,
                planar_deg=0.0,
                aggressive_weld=False,
            )
            # Ensure Gunmetal/HullSheerDark also stay tight on budget.
            if role in ("Gunmetal", "HullSheerDark") and poly_tri_count(merged) > int(budget * 1.4):
                clean_bmesh(merged, weld_dist=0.02, remove_coplanar=True, dedup_ignore_sign=True, drop_tiny_islands_m=2.0, dedup_islands=True)
                decimate_object_to_target(merged, budget, min_keep=80, planar_deg=0.0, aggressive_weld=False)
        print(f"  [hms-revenge] {role:16s}: {before_tris:7d} -> {poly_tri_count(merged):5d} (target {budget})")

    # Bisect hull & lower superstructure along boot-top planes Z = -0.65, +0.65 m.
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        if o.name in ("raw_HullLowerRed", "raw_SuperLight", "raw_SuperMid", "raw_HullUpperGrey"):
            bisect_object_at_z_planes(o, (-0.65, 0.65))

    mats = make_palette_materials(RN_PALETTE)

    def make_classifier(base_role: str):
        def _cls(center: Vector, normal: Vector, _orig: str) -> str:
            z = center.z
            if base_role == "HullLowerRed":
                return "HullBootTop" if z > -0.65 else "HullLowerRed"
            if base_role == "SuperLight":
                if z < -0.65:
                    return "HullLowerRed"
                if z <= 0.65:
                    return "HullBootTop"
                if z < 8.6 and abs(normal.z) < 0.65:
                    return "HullUpperGrey"
            if base_role == "HullUpperGrey":
                if z < -0.65:
                    return "HullLowerRed"
                if z <= 0.65:
                    return "HullBootTop"
            return base_role
        return _cls

    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        base_role = o.name.removeprefix("raw_")
        assign_role_faces_by_predicate(o, mats, make_classifier(base_role))

    objs = regroup_by_final_material(mats, smooth_roles={"HullLowerRed", "HullBootTop", "HullUpperGrey", "Bronze"})
    orient_hull_normals_outward(
        [o for o in objs if o.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
        mid_z_fn=lambda z: -3.0 if z < -0.65 else (0.0 if z <= 0.65 else 4.0),
    )
    return mats, scale


def build_allied_battleship() -> tuple[dict[str, bpy.types.Material], float]:
    source = DOWNLOADS / "battleship.glb"
    forensic_check_glb_header(source)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(source))
    purge_images_textures_and_non_meshes(drop_edge_color=False)

    # Compute exact hull major axis using battleship_object01_1 vertices,
    # then add 180 deg because raw aligned bow pointed -Y (propellers at +Y).
    hull_objs = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and any(
            s.material and "object01" in s.material.name for s in o.material_slots
        ):
            hull_objs.append(o)

    import numpy as np
    pts = []
    for o in hull_objs:
        for v in o.data.vertices:
            pts.append((v.co.x, v.co.y))
    arr = np.array(pts, dtype=np.float64)
    arr -= arr.mean(axis=0)
    evals, evecs = np.linalg.eigh(np.cov(arr.T))
    major = evecs[:, np.argmax(evals)]
    ang_deg = math.degrees(math.atan2(major[1], major[0]))
    rot_z_deg = 270.0 - ang_deg  # aligns major axis to +Y with bow at +Y

    # Verify bow vs stern sign after rotating: propellers (Object259*) must sit at Y < 0 (stern)!
    rot_m = Matrix.Rotation(math.radians(rot_z_deg), 4, "Z")
    prop_ys = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and "object259" in o.name.lower():
            for v in o.data.vertices:
                prop_ys.append((rot_m @ v.co).y)
    if prop_ys and (sum(prop_ys) / len(prop_ys)) > 0.0:
        rot_z_deg += 180.0
    print(f"[allied-battleship] hull PCA angle={ang_deg:.3f} deg -> rot_z={rot_z_deg:.3f} deg")

    # Waterline right on sharp hull belt crease at raw Z = -1.55.
    scale = transform_all_meshes(
        rot_z_deg=rot_z_deg,
        waterline_raw_z=-1.55,
        target_loa=225.0,
        center_objs=hull_objs,
    )
    print(f"[allied-battleship] scale={scale:.5f}")

    # Group into logical buckets before decimating so turrets & hull stay crisp while
    # 111k-poly railing/door/detail soup (batlleship_object04) compresses gracefully.
    buckets: dict[str, list[bpy.types.Object]] = {
        "Hull": [],
        "Props": [],
        "SuperMid": [],
        "SuperLight": [],
        "TurretsAndDetails": [],
        "MicroDetails": [],
        "BoatWhite": [],
    }
    for o in [ob for ob in list(bpy.context.scene.objects) if ob.type == "MESH"]:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        nm = o.name.lower()
        if "object259" in nm:
            buckets["Props"].append(o)
        elif "object01" in mname:
            buckets["Hull"].append(o)
        elif "object02" in mname:
            buckets["SuperMid"].append(o)
        elif "object03" in mname:
            buckets["SuperLight"].append(o)
        elif "material" == mname:
            buckets["BoatWhite"].append(o)
        elif "object240" in nm or "object241" in nm or "object242" in nm or "object243" in nm:
            buckets["TurretsAndDetails"].append(o)
        elif any(tag in nm for tag in ("object245", "object246", "object249", "object252")):
            # Wire railing fences collapse into protruding triangular sails at low poly budgets.
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            buckets["MicroDetails"].append(o)

    budgets = {
        "Hull": 4200,
        "Props": 700,
        "SuperMid": 2200,
        "SuperLight": 3400,
        "TurretsAndDetails": 9200,
        "MicroDetails": 3200,
        "BoatWhite": 100,
    }
    for key, grp in buckets.items():
        if not grp:
            continue
        merged = join_objects(grp, f"grp_{key}")
        # Strip sub-metre railing/hardware micro-shards so deck edges stay clean (no spiky triangles).
        drop_m = 1.10 if key == "MicroDetails" else 0.0
        clean_bmesh(merged, weld_dist=0.02, remove_coplanar=True, drop_tiny_islands_m=drop_m)
        before_tris = poly_tri_count(merged)
        decimate_object_to_target(
            merged,
            budgets[key],
            min_keep=16 if key == "BoatWhite" else 120,
            planar_deg=(3.0 if key in ("Hull", "SuperMid", "SuperLight") else 0.0),
            aggressive_weld=False,
        )
        print(f"  [allied-battleship] {key:18s}: {before_tris:7d} -> {poly_tri_count(merged):5d} (target {budgets[key]})")

    hull_obj = bpy.data.objects.get("grp_Hull")
    if hull_obj:
        bisect_object_at_z_planes(hull_obj, (-0.75, 0.75))

    mats = make_palette_materials(RN_PALETTE)

    def make_cls(grp_name: str):
        def _cls(center: Vector, normal: Vector, _orig: str) -> str:
            z, nz = center.z, normal.z
            if grp_name == "Props":
                return "Bronze"
            if grp_name == "BoatWhite":
                return "BoatWhite"
            if grp_name == "Hull":
                if z < -0.75:
                    return "HullLowerRed"
                if z <= 0.75:
                    return "HullBootTop"
                if nz > 0.70 and z > 15.0:
                    return "DeckWood"
                return "HullUpperGrey"
            if grp_name == "SuperMid":
                if nz > 0.72:
                    return "DeckCorticine"
                return "SuperMid"
            if grp_name == "SuperLight":
                if z > 54.0:
                    return "MastSteel"
                if z > 46.0 and nz > 0.45 and -20.0 < center.y < 18.0:
                    return "FunnelCap"
                if nz > 0.75:
                    return "DeckCorticine"
                return "SuperLight"
            if grp_name == "TurretsAndDetails":
                return "Gunmetal" if nz < 0.25 and z < 35.0 else "SuperLight"
            # MicroDetails (railings, doors, hatches, ladders)
            return "HullSheerDark" if nz < 0.35 else "Gunmetal"
        return _cls

    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        grp_name = o.name.removeprefix("grp_")
        assign_role_faces_by_predicate(o, mats, make_cls(grp_name))

    objs = regroup_by_final_material(mats, smooth_roles={"HullLowerRed", "HullBootTop", "HullUpperGrey", "Bronze"})
    orient_hull_normals_outward(
        [o for o in objs if o.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
        mid_z_fn=lambda z: -8.0 if z < -0.75 else (0.0 if z <= 0.75 else 8.0),
    )
    return mats, scale


def build_uss_nc_battleship() -> tuple[dict[str, bpy.types.Material], float]:
    source = DOWNLOADS / "uss_nc_battleship.glb"
    forensic_check_glb_header(source)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=str(source))
    # Drop 2-poly flat textured USA_Flag quad (without texture it becomes a solid metal sheet).
    purge_images_textures_and_non_meshes(drop_edge_color=False, drop_name_substrings=("usa_flag",))

    hull_objs = [o for o in bpy.context.scene.objects if o.type == "MESH" and "basehull" in o.name.lower()]
    # Raw bow is +X, stern is -X -> rotate +90 deg around Z.
    # Full BB-55 hull depth is 18.30 m (deck at Z=0.0, keel at Z=-18.30).
    # Shifting waterline from raw Z = -8.2 yields 10.1 m draft / 8.2 m freeboard (exact historical!).
    scale = transform_all_meshes(
        rot_z_deg=90.0,
        waterline_raw_z=-8.2,
        target_loa=222.1,
        center_objs=hull_objs,
    )
    print(f"[uss-nc-battleship] scale={scale:.5f} (full ~18.7k tris retained)")

    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        clean_bmesh(o, weld_dist=0.005, remove_coplanar=False)
        if "basehull" in o.name.lower():
            bisect_object_at_z_planes(o, (-0.60, 0.85))

    mats = make_palette_materials(USN_PALETTE)

    def classify(center: Vector, normal: Vector, orig_mat: str) -> str:
        z, nz = center.z, normal.z
        if orig_mat == "basehull1":
            if z < -0.60:
                return "HullLowerRed"
            if z <= 0.85:
                return "HullBootTop"
            if nz > 0.65:
                return "DeckWood"
            return "HullUpperGrey"
        if orig_mat in ("biggunbarrel", "smallgunbarrel"):
            return "Gunmetal"
        if orig_mat == "biggunbody":
            return "DeckCorticine" if nz > 0.72 else "SuperMid"
        if orig_mat == "smallgunbody":
            return "SuperMid"
        # ship (polySurface4 superstructure, funnels, masts)
        if z > 28.0:
            return "MastSteel"
        if z > 23.0 and nz > 0.55 and -25.0 < center.y < 15.0:
            return "FunnelCap"
        if nz > 0.65:
            return "DeckCorticine"
        return "SuperLight"

    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        assign_role_faces_by_predicate(o, mats, classify)

    objs = regroup_by_final_material(mats, smooth_roles={"HullLowerRed", "HullBootTop", "HullUpperGrey", "Gunmetal"})
    orient_hull_normals_outward(
        [o for o in objs if o.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
        mid_z_fn=lambda z: -5.0 if z < -0.60 else (0.0 if z <= 0.85 else 4.0),
    )
    return mats, scale


BUILDERS = {
    "hms-tiger": build_hms_tiger,
    "hms-revenge": build_hms_revenge,
    "allied-battleship": build_allied_battleship,
    "uss-nc-battleship": build_uss_nc_battleship,
}


def verify_and_export(slug: str, out_glb: Path) -> dict[str, object]:
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    total_tris = sum(poly_tri_count(o) for o in meshes)
    mins, maxs = get_scene_bounds(meshes)
    size = maxs - mins
    print(
        f"[{slug}] Blender pre-export: {len(meshes)} meshes, {total_tris:,} tris, "
        f"X={size.x:.2f}m (beam), Y={size.y:.2f}m (LOA, [{mins.y:.2f},{maxs.y:.2f}]), "
        f"Z={size.z:.2f}m ([{mins.z:.2f},{maxs.z:.2f}])"
    )
    for o in sorted(meshes, key=lambda x: -poly_tri_count(x)):
        print(f"    [mesh] {o.name:18s}: {poly_tri_count(o):6d} tris")

    for o in meshes:
        o.data.validate(verbose=False)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb), export_format="GLB", export_yup=True,
        export_apply=True, export_normals=True, export_texcoords=False, export_materials="EXPORT",
    )

    size_bytes = out_glb.stat().st_size
    with out_glb.open("rb") as fp:
        magic, version, _ = struct.unpack("<4sII", fp.read(12))
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    assert magic == b"glTF" and version == 2
    n_images, n_textures, n_samplers = len(gltf.get("images", [])), len(gltf.get("textures", [])), len(gltf.get("samplers", []))
    acc = gltf.get("accessors", [])
    glb_tris = sum(acc[pr["indices"]]["count"] // 3 for m in gltf.get("meshes", []) for pr in m.get("primitives", []) if pr.get("mode", 4) == 4)
    pos_accs = [acc[pr["attributes"]["POSITION"]] for m in gltf.get("meshes", []) for pr in m.get("primitives", [])]
    gmin = [round(min(a["min"][i] for a in pos_accs), 2) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 2) for i in range(3)]
    print(f"[{slug}] GLB verified: {size_bytes:,} bytes ({size_bytes / 1e6:.2f} MB), {glb_tris:,} tris, images={n_images}, textures={n_textures}, samplers={n_samplers}, glTF_min={gmin}, glTF_max={gmax}")
    assert n_images == 0 and n_textures == 0 and n_samplers == 0, f"{slug}: embedded texture leak!"
    assert size_bytes <= MAX_GLB_BYTES, f"{slug}: size {size_bytes} exceeds {MAX_GLB_BYTES}!"
    assert MIN_TRIS <= glb_tris <= MAX_TRIS, f"{slug}: tris {glb_tris} outside [{MIN_TRIS}, {MAX_TRIS}]!"
    return {"slug": slug, "bytes": size_bytes, "tris": glb_tris, "images": n_images, "gltf_min": gmin, "gltf_max": gmax, "blender_size": (round(size.x, 2), round(size.y, 2), round(size.z, 2)), "blender_z": (round(mins.z, 2), round(maxs.z, 2))}


def render_sanity_views(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    mins, maxs = get_scene_bounds([o for o in bpy.context.scene.objects if o.type == "MESH"])
    size, center = maxs - mins, (mins + maxs) * 0.5
    max_dim = max(size.x, size.y, size.z)

    # Translucent waterline plane at Z=0.0 (added strictly after GLB export).
    wl_bm = bmesh.new()
    bmesh.ops.create_grid(wl_bm, x_segments=1, y_segments=1, size=max_dim * 0.65)
    wl_mesh = bpy.data.meshes.new("_WaterlineRef")
    wl_bm.to_mesh(wl_mesh); wl_bm.free()
    wl_mat = bpy.data.materials.new("_WaterlineRefMat"); wl_mat.use_nodes = True
    bsdf = wl_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.06, 0.22, 0.38, 1.0)
    bsdf.inputs["Alpha"].default_value = 0.42
    bsdf.inputs["Roughness"].default_value = 0.25
    wl_mesh.materials.append(wl_mat)
    wl_obj = bpy.data.objects.new("_WaterlineRef", wl_mesh)
    bpy.context.scene.collection.objects.link(wl_obj)

    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 16
    scene.cycles.use_denoising, scene.cycles.max_bounces = False, 2
    scene.render.resolution_x, scene.render.resolution_y, scene.render.image_settings.file_format = 960, 540, "PNG"
    scene.world = bpy.data.worlds.new("SanityWorld"); scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.72, 0.80, 0.89, 1.0), 1.1
    ld = bpy.data.lights.new("SunKey", type="SUN"); ld.energy = 3.0
    lo = bpy.data.objects.new("SunKey", ld); lo.rotation_euler = (0.65, 0.25, -0.75)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("SanityCam"); cd.type = "ORTHO"; cd.clip_start, cd.clip_end = 0.5, max_dim * 8.0
    co = bpy.data.objects.new("SanityCam", cd); scene.collection.objects.link(co); scene.camera = co
    dist = max_dim * 2.2

    def shoot(name: str, pos: Vector, target: Vector, ortho_scale: float) -> None:
        co.location, cd.ortho_scale = pos, ortho_scale
        co.rotation_euler = (target - pos).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / f"adapted_{slug}_{name}.png")
        bpy.ops.render.render(write_still=True)

    wl_obj.hide_render = True
    shoot("side", center + Vector((dist, 0.0, 0.0)), center, max_dim * 1.15)  # +Y bow on RIGHT
    shoot("top", center + Vector((0.0, 0.0, dist)), center, max_dim * 1.95)   # +Y bow UP (16:9 ortho)
    wl_obj.hide_render = False
    shoot("bow34", Vector((dist * 0.55, dist * 0.65, dist * 0.30)), Vector((0.0, 0.0, center.z * 0.5)), max_dim * 1.05)


def main() -> None:
    args = parse_args()
    targets = list(BUILDERS.keys()) if args.ship == "all" else [args.ship]
    results = []
    for slug in targets:
        print("=" * 80)
        print(f"ADAPTING {slug}")
        BUILDERS[slug]()
        res = verify_and_export(slug, args.out_dir / f"{slug}.glb")
        results.append(res)
        if args.render_dir is not None:
            render_sanity_views(slug, args.render_dir)
    print("=" * 80)
    print("SUMMARY JSON:")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
