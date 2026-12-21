"""Adapt 9 clean CC BY 4.0 Sketchfab boat/ship GLBs into Iron Skies maritime vessels.

Inputs (local /home/pavel/Downloads/, never committed):
  - liberty_ship (1).glb                    -> freighter-liberty.glb    (134.6 m LOA)
  - ss_norrtelje_lowpoly.glb                -> coastal-steamer.glb      ( 55.0 m LOA)
  - swedish_2nd_class_torpedo_boat_1908.glb -> torpedo-boat.glb         ( 38.0 m LOA)
  - fishing_boat_03.glb                     -> fishing-trawler.glb      ( 26.0 m LOA)
  - fishing_boat_rita.glb                   -> trawler-rita.glb         ( 28.0 m LOA)
  - boat_ii.glb                             -> merchant-coaster-ii.glb  ( 42.0 m LOA)
  - boat_hh.glb                             -> merchant-coaster-hh.glb  ( 48.0 m LOA)
  - boat_aaa.glb                            -> harbour-boat-aaa.glb     ( 22.0 m LOA)
  - boat_uuu.glb                            -> merchant-boat-uuu.glb    ( 36.0 m LOA)

Conventions (matching build_destroyer_v_class.py and adapt_ccby_ships.py):
  - Blender: +Y bow, +X starboard, +Z up, waterline Z = 0.0, midships near (0, 0).
  - glTF Y-up export: -Z bow, +X starboard, +Y up, waterline Y = 0.0, 1:1 true metres.
  - Zero embedded images/textures/samplers, POSITION+NORMAL only, colour-only PBR
    Principled BSDF materials (low saturation, roughness 0.55-0.85, zero emissive).

Run one boat per Blender subprocess to prevent OOM on multi-million-tri museum scans:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python tools/blender/vehicles/adapt_ccby_boats.py -- \\
        --only freighter-liberty --render-dir /path/to/sanity
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "game" / "assets" / "vehicles" / "vessels"
DOWNLOADS = Path("/home/pavel/Downloads")

FORBIDDEN_TOKENS = (
    "warthunder", "war_thunder", "dagor", "wows", "wargaming", "ninjaripper",
    "flightgear", "helijah", "vehicle#", "hp_bow", "hp_stern", "mp_gm",
    "mp_cm", "bsd014", "bgm080", "bgt038", "_dds", "not my model",
)

# Grounded WW2 colour-only PBR palette (linear RGB, roughness strictly in [0.55, 0.85]).
# Base hues stay low-saturation; per-vessel overrides refine merchant/trawler character.
BASE_PALETTE: dict[str, tuple[tuple[float, float, float], float, float]] = {
    "HullUpperGrey": ((0.27, 0.30, 0.32), 0.76, 0.22),
    "HullDark": ((0.095, 0.105, 0.115), 0.74, 0.20),
    "HullNavy": ((0.09, 0.125, 0.165), 0.74, 0.22),
    "HullGreen": ((0.14, 0.21, 0.16), 0.76, 0.16),
    "HullSlate": ((0.22, 0.26, 0.28), 0.76, 0.22),
    "HullRust": ((0.25, 0.14, 0.10), 0.82, 0.18),
    "HullBootTop": ((0.07, 0.065, 0.068), 0.68, 0.16),
    "HullLowerRed": ((0.30, 0.085, 0.065), 0.80, 0.10),
    "DeckDark": ((0.14, 0.145, 0.155), 0.84, 0.12),
    "DeckWood": ((0.28, 0.21, 0.14), 0.85, 0.04),
    "SuperGrey": ((0.36, 0.38, 0.40), 0.74, 0.18),
    "SuperBuff": ((0.46, 0.41, 0.32), 0.78, 0.08),
    "SuperCream": ((0.58, 0.56, 0.49), 0.74, 0.06),
    "FunnelBuff": ((0.44, 0.35, 0.20), 0.72, 0.14),
    "FunnelCap": ((0.06, 0.062, 0.066), 0.84, 0.18),
    "OchreTrim": ((0.48, 0.36, 0.15), 0.70, 0.16),
    "Gunmetal": ((0.13, 0.14, 0.155), 0.56, 0.72),
    "Bronze": ((0.52, 0.38, 0.16), 0.55, 0.82),
    "MastSteel": ((0.22, 0.24, 0.26), 0.68, 0.42),
    "Canvas": ((0.44, 0.41, 0.33), 0.85, 0.02),
    "BridgeGlass": ((0.07, 0.10, 0.13), 0.55, 0.42),
    "Lifebuoy": ((0.46, 0.16, 0.12), 0.76, 0.04),
}


@dataclass(frozen=True)
class BoatSpec:
    slug: str
    filename: str
    target_loa: float
    rot_z_deg: float
    waterline_raw_z: float
    boot_low_m: float
    boot_high_m: float
    min_tris: int
    max_tris: int
    target_tris: int
    max_bytes: int
    use_pca_align: bool = False
    drop_mats: tuple[str, ...] = ()
    drop_objs: tuple[str, ...] = ()
    tiny_drop_m: float = 0.0
    thin_drop_m: float = 0.0
    smooth_roles: tuple[str, ...] = ("HullLowerRed", "HullBootTop", "HullUpperGrey", "HullDark",
                                     "HullNavy", "HullGreen", "HullSlate", "HullRust", "Bronze")


SPECS: dict[str, BoatSpec] = {
    "freighter-liberty": BoatSpec("freighter-liberty", "liberty_ship (1).glb", 134.6, 180.0, 0.0075, -0.70, 0.65, 10_000, 14_000, 10_600, 1_000_000),
    "coastal-steamer": BoatSpec("coastal-steamer", "ss_norrtelje_lowpoly.glb", 55.0, 180.0, 0.0, -0.45, 0.40, 5_000, 8_000, 7_200, 600_000),
    "torpedo-boat": BoatSpec("torpedo-boat", "swedish_2nd_class_torpedo_boat_1908.glb", 38.0, 0.0, -9.62, -0.30, 0.22, 6_000, 9_000, 7_200, 600_000, use_pca_align=True),
    "fishing-trawler": BoatSpec("fishing-trawler", "fishing_boat_03.glb", 26.0, -90.0, -0.84, -0.28, 0.22, 4_000, 7_000, 5_400, 500_000, drop_mats=("acmat_12",), tiny_drop_m=0.45),
    "trawler-rita": BoatSpec("trawler-rita", "fishing_boat_rita.glb", 28.0, 90.0, -2.20, -0.30, 0.28, 4_000, 7_000, 5_600, 500_000, drop_mats=("acmat_3", "acmat_5", "acmat_1"), tiny_drop_m=0.45),
    "merchant-coaster-ii": BoatSpec("merchant-coaster-ii", "boat_ii.glb", 42.0, 90.0, 0.52, -0.42, 0.38, 5_000, 8_000, 5_500, 600_000, drop_objs=("Object_43", "Object_44", "Object_46", "Object_52"), tiny_drop_m=0.45),
    "merchant-coaster-hh": BoatSpec("merchant-coaster-hh", "boat_hh.glb", 48.0, 90.0, 2.28, -0.45, 0.40, 5_000, 8_000, 5_800, 600_000, tiny_drop_m=0.45),
    "harbour-boat-aaa": BoatSpec("harbour-boat-aaa", "boat_aaa.glb", 22.0, -90.0, -0.11, -0.24, 0.22, 4_000, 7_000, 5_000, 500_000, tiny_drop_m=0.42),
    "merchant-boat-uuu": BoatSpec("merchant-boat-uuu", "boat_uuu.glb", 36.0, 90.0, 0.30, -0.34, 0.32, 5_000, 8_000, 6_400, 600_000, drop_mats=("acmat_13.007", "acmat_12.007", "acmat_6.008", "acmat_8.007"), tiny_drop_m=0.42),
}


def parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Adapt CC BY 4.0 Sketchfab boat GLBs.")
    parser.add_argument("--only", choices=("all", *SPECS.keys()), default="all")
    parser.add_argument("--render-dir", type=Path, default=None)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    return parser.parse_args(argv)


def forensic_check_glb(path: Path) -> None:
    with path.open("rb") as fp:
        magic, version, _ = struct.unpack("<4sII", fp.read(12))
        assert magic == b"glTF" and version == 2, f"Not glTF 2.0 GLB: {path}"
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    parts: list[str] = []
    for key in ("nodes", "meshes", "materials", "images"):
        parts.extend(item.get("name", "") for item in gltf.get(key, []))
    blob = " ".join(parts).lower()
    hits = [tok for tok in FORBIDDEN_TOKENS if tok in blob]
    if hits:
        raise RuntimeError(f"Forensic check FAILED for {path.name}: {hits}")


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_palette_materials() -> dict[str, bpy.types.Material]:
    mats: dict[str, bpy.types.Material] = {}
    for name, (rgb, rough, metal) in BASE_PALETTE.items():
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (rgb[0], rgb[1], rgb[2], 1.0)
        bsdf.inputs["Roughness"].default_value = max(0.55, min(0.85, rough))
        bsdf.inputs["Metallic"].default_value = metal
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        mats[name] = mat
    return mats


def mesh_bounds(obj: bpy.types.Object) -> tuple[Vector, Vector]:
    if not obj.data.vertices:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    coords = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
    obj.data.vertices.foreach_get("co", coords)
    coords = coords.reshape((-1, 3))
    mn = coords.min(axis=0)
    mx = coords.max(axis=0)
    return Vector((float(mn[0]), float(mn[1]), float(mn[2]))), Vector((float(mx[0]), float(mx[1]), float(mx[2])))


def scene_bounds(objs: list[bpy.types.Object]) -> tuple[Vector, Vector]:
    mins = Vector((1e18, 1e18, 1e18))
    maxs = Vector((-1e18, -1e18, -1e18))
    for o in objs:
        if not o.data.vertices:
            continue
        mn, mx = mesh_bounds(o)
        mins.x, mins.y, mins.z = min(mins.x, mn.x), min(mins.y, mn.y), min(mins.z, mn.z)
        maxs.x, maxs.y, maxs.z = max(maxs.x, mx.x), max(maxs.y, mx.y), max(maxs.z, mx.z)
    return mins, maxs


def tri_count(obj: bpy.types.Object) -> int:
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def prepare_imported_meshes(keep_uvs: bool = False) -> list[bpy.types.Object]:
    meshes = [o for o in list(bpy.context.scene.objects) if o.type == "MESH"]
    to_drop = []
    for o in meshes:
        wm = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = wm
        if len(o.data.polygons) == 0:
            to_drop.append(o)
    for o in list(bpy.context.scene.objects):
        if o.type != "MESH" or o in to_drop:
            bpy.data.objects.remove(o, do_unlink=True)
    kept = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in kept:
        if o.data.users > 1:
            o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        if not keep_uvs:
            while len(o.data.uv_layers) > 0:
                o.data.uv_layers.remove(o.data.uv_layers[0])
        while len(o.data.color_attributes) > 0:
            o.data.color_attributes.remove(o.data.color_attributes[0])
    for cam in list(bpy.data.cameras):
        bpy.data.cameras.remove(cam, do_unlink=True)
    for lgt in list(bpy.data.lights):
        bpy.data.lights.remove(lgt, do_unlink=True)
    return kept


def purge_images_and_uvs() -> None:
    for o in [ob for ob in bpy.context.scene.objects if ob.type == "MESH"]:
        while len(o.data.uv_layers) > 0:
            o.data.uv_layers.remove(o.data.uv_layers[0])
        while len(o.data.color_attributes) > 0:
            o.data.color_attributes.remove(o.data.color_attributes[0])
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)
    for tex in list(bpy.data.textures):
        bpy.data.textures.remove(tex, do_unlink=True)


def compute_pca_yaw_deg(objs: list[bpy.types.Object], approx_rot_z_deg: float) -> float:
    """Refine yaw so the hull major axis aligns dead straight with +Y (keeping bow at +Y)."""
    rot_m = Matrix.Rotation(math.radians(approx_rot_z_deg), 4, "Z")
    pts = []
    for o in objs:
        n = len(o.data.vertices)
        if n == 0:
            continue
        coords = np.empty(n * 3, dtype=np.float32)
        o.data.vertices.foreach_get("co", coords)
        coords = coords.reshape((-1, 3))
        step = max(1, n // 3000)
        for p in coords[::step]:
            co = rot_m @ Vector((float(p[0]), float(p[1]), float(p[2])))
            pts.append((co.x, co.y))
    arr = np.asarray(pts, dtype=np.float64)
    arr -= arr.mean(axis=0)
    evals, evecs = np.linalg.eigh(np.cov(arr.T))
    major = evecs[:, int(np.argmax(evals))]
    if major[1] < 0.0:
        major = -major
    corr_deg = 90.0 - math.degrees(math.atan2(major[1], major[0]))
    return approx_rot_z_deg + corr_deg


def align_and_scale(spec: BoatSpec, objs: list[bpy.types.Object]) -> float:
    rot_deg = compute_pca_yaw_deg(objs, spec.rot_z_deg) if spec.use_pca_align else spec.rot_z_deg
    if spec.use_pca_align:
        print(f"  [{spec.slug}] PCA yaw aligned: rot_z={rot_deg:.3f} deg")
    rot_m = Matrix.Rotation(math.radians(rot_deg), 4, "Z")
    for o in objs:
        o.data.transform(rot_m)
    mn, mx = scene_bounds(objs)
    cx = 0.5 * (mn.x + mx.x)
    cy = 0.5 * (mn.y + mx.y)
    raw_loa = max(1e-6, mx.y - mn.y)
    scale = spec.target_loa / raw_loa
    xf = Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Translation((-cx, -cy, -spec.waterline_raw_z))
    for o in objs:
        o.data.transform(xf)
        o.data.update()
    return scale


def drop_matching_objects(objs: list[bpy.types.Object], spec: BoatSpec) -> list[bpy.types.Object]:
    kept: list[bpy.types.Object] = []
    for o in objs:
        mnames = [s.material.name if s.material else "" for s in o.material_slots]
        mn, mx = mesh_bounds(o)
        dims = sorted((mx.x - mn.x, mx.y - mn.y, mx.z - mn.z))
        is_drop_mat = any(dm == mn_ for dm in spec.drop_mats for mn_ in mnames)
        is_drop_obj = o.name in spec.drop_objs
        # Never accidentally drop a submerged bronze propeller even if tiny.
        is_prop = mx.z < -0.15 and dims[2] < 3.0 and (mx.y < -0.25 * spec.target_loa)
        is_tiny = (not is_prop) and spec.tiny_drop_m > 0.0 and dims[2] < spec.tiny_drop_m and tri_count(o) > 400
        if is_drop_mat or is_drop_obj or is_tiny:
            print(f"  [{spec.slug}] drop {o.name} ({','.join(mnames)}) tris={tri_count(o)} sz={[round(d,2) for d in dims]}")
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            kept.append(o)
    return kept


def clean_bmesh(obj: bpy.types.Object, weld_dist: float = 0.01, keep_uvs: bool = False) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if weld_dist > 0.0 and not keep_uvs:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=weld_dist)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=list(bm.edges))
    loose_e = [e for e in bm.edges if len(e.link_faces) == 0]
    if loose_e:
        bmesh.ops.delete(bm, geom=loose_e, context="EDGES")
    loose_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if loose_v:
        bmesh.ops.delete(bm, geom=loose_v, context="VERTS")
    zero_f = [f for f in bm.faces if f.calc_area() < 1e-6]
    if zero_f:
        bmesh.ops.delete(bm, geom=zero_f, context="FACES")
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    if obj.data.has_custom_normals:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
        except Exception:
            pass
    obj.data.validate(verbose=False)
    obj.data.update()


def remove_islands_matching(obj: bpy.types.Object, predicate: Callable[[Vector, Vector, Vector], bool]) -> int:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    visited: set[bmesh.types.BMFace] = set()
    drop: list[bmesh.types.BMFace] = []
    removed_islands = 0
    for f in bm.faces:
        if f in visited:
            continue
        stack = [f]
        visited.add(f)
        isl = []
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
        if predicate(mn, mx, 0.5 * (mn + mx)):
            drop.extend(isl)
            removed_islands += 1
    if drop:
        bmesh.ops.delete(bm, geom=drop, context="FACES")
        bm.normal_update()
        bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return removed_islands


def apply_decimate(obj: bpy.types.Object, target_tris: int, min_keep: int = 24,
                   planar_deg: float = 0.0, keep_uvs: bool = False) -> None:
    cur = tri_count(obj)
    if cur <= target_tris or cur <= min_keep:
        return
    if planar_deg > 0.0 and cur > 200:
        mod_p = obj.modifiers.new(name="Planar", type="DECIMATE")
        mod_p.decimate_type = "DISSOLVE"
        mod_p.angle_limit = math.radians(planar_deg)
        mod_p.delimit = {"NORMAL", "UV"} if keep_uvs else {"NORMAL"}
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.modifier_apply(modifier=mod_p.name)
        except Exception as exc:
            print(f"  [warn] planar dissolve skipped on {obj.name}: {exc}")
            obj.modifiers.remove(mod_p)
        cur = tri_count(obj)
        if cur <= target_tris or cur <= min_keep:
            return
    mn_pre, mx_pre = mesh_bounds(obj)
    backup = obj.data.copy()
    ratio = max(min_keep / max(1, cur), min(1.0, target_tris / max(1, cur)))
    mod = obj.modifiers.new(name="Collapse", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except Exception as exc:
        print(f"  [warn] collapse decimate failed on {obj.name}: {exc}, welding fallback")
        obj.modifiers.remove(mod)
        bpy.data.meshes.remove(backup)
        clean_bmesh(obj, weld_dist=0.10, keep_uvs=keep_uvs)
        return
    mn_post, mx_post = mesh_bounds(obj)
    pad = max(0.35, 0.04 * max(mx_pre.x - mn_pre.x, mx_pre.y - mn_pre.y, mx_pre.z - mn_pre.z))
    exploded = (
        mn_post.x < mn_pre.x - pad or mx_post.x > mx_pre.x + pad
        or mn_post.y < mn_pre.y - pad or mx_post.y > mx_pre.y + pad
        or mn_post.z < mn_pre.z - pad or mx_post.z > mx_pre.z + pad
    )
    if exploded and not keep_uvs:
        print(f"  [warn] bbox exploded on {obj.name} ({round(mn_pre.y,2)}..{round(mx_pre.y,2)} -> {round(mn_post.y,2)}..{round(mx_post.y,2)}), using safe weld fallback")
        old_data = obj.data
        obj.data = backup
        bpy.data.meshes.remove(old_data)
        for wd in (0.04, 0.09, 0.16, 0.28):
            clean_bmesh(obj, weld_dist=wd, keep_uvs=False)
            if tri_count(obj) <= target_tris:
                break
        # Try gentle collapse after welding (still guarded).
        cur2 = tri_count(obj)
        if cur2 > target_tris and cur2 > min_keep:
            mn2, mx2 = mesh_bounds(obj)
            mod2 = obj.modifiers.new(name="CollapseSafe", type="DECIMATE")
            mod2.decimate_type = "COLLAPSE"
            mod2.ratio = max(min_keep / cur2, target_tris / cur2)
            mod2.use_collapse_triangulate = True
            bpy.ops.object.select_all(action="DESELECT")
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            try:
                bpy.ops.object.modifier_apply(modifier=mod2.name)
            except Exception:
                obj.modifiers.remove(mod2)
            # Clamp any stray outlier vertex back into pre-collapse bbox as last resort.
            if obj.data.vertices:
                coords = np.empty(len(obj.data.vertices) * 3, dtype=np.float32)
                obj.data.vertices.foreach_get("co", coords)
                coords = coords.reshape((-1, 3))
                coords[:, 0] = np.clip(coords[:, 0], mn2.x, mx2.x)
                coords[:, 1] = np.clip(coords[:, 1], mn2.y, mx2.y)
                coords[:, 2] = np.clip(coords[:, 2], mn2.z, mx2.z)
                obj.data.vertices.foreach_set("co", coords.ravel())
                obj.data.update()
    else:
        bpy.data.meshes.remove(backup)
    clean_bmesh(obj, weld_dist=0.0, keep_uvs=keep_uvs)


def bisect_at_z(obj: bpy.types.Object, z_planes: tuple[float, ...]) -> None:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    for z in z_planes:
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        if not geom:
            break
        bmesh.ops.bisect_plane(
            bm, geom=geom, dist=1e-4,
            plane_co=(0.0, 0.0, z), plane_no=(0.0, 0.0, 1.0),
            clear_inner=False, clear_outer=False,
        )
    bm.normal_update()
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def extract_material_rgb_array(mat: bpy.types.Material | None) -> tuple[np.ndarray | None, int, int, tuple[float, float, float]]:
    """Extract numpy RGB array from base color texture strictly in memory before purge."""
    if mat is None or not mat.use_nodes or mat.node_tree is None:
        return None, 0, 0, (0.35, 0.35, 0.35)
    img = None
    fallback = (0.35, 0.35, 0.35)
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf:
        inp = bsdf.inputs["Base Color"]
        if inp.is_linked and inp.links[0].from_node.type == "TEX_IMAGE":
            img = inp.links[0].from_node.image
        else:
            dv = inp.default_value
            fallback = (float(dv[0]), float(dv[1]), float(dv[2]))
    if img is None:
        tex_n = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image is not None), None)
        if tex_n:
            img = tex_n.image
    if img is not None and img.size[0] > 0 and img.size[1] > 0:
        w, h = img.size[0], img.size[1]
        arr = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(arr)
        arr = arr.reshape((h, w, 4))[:, :, :3].copy()
        mean_rgb = arr.mean(axis=(0, 1))
        return arr, w, h, (float(mean_rgb[0]), float(mean_rgb[1]), float(mean_rgb[2]))
    return None, 0, 0, fallback


def sample_face_rgbs(obj: bpy.types.Object, img_arr: np.ndarray, w: int, h: int) -> np.ndarray:
    uv_layer = obj.data.uv_layers.active
    n_polys = len(obj.data.polygons)
    if uv_layer is None or n_polys == 0:
        return np.full((n_polys, 3), 0.35, dtype=np.float32)
    uv_data = uv_layer.data
    res = np.empty((n_polys, 3), dtype=np.float32)
    for i, p in enumerate(obj.data.polygons):
        cnt = len(p.loop_indices)
        u = sum(uv_data[li].uv.x for li in p.loop_indices) / cnt
        v = sum(uv_data[li].uv.y for li in p.loop_indices) / cnt
        px = int((u % 1.0) * (w - 1))
        py = int((v % 1.0) * (h - 1))
        res[i] = img_arr[py, px]
    return res


def assign_roles(obj: bpy.types.Object, mats: dict[str, bpy.types.Material],
                 role_fn: Callable[[int, Vector, Vector, str], str]) -> None:
    orig_mats = [s.material.name if s.material else "" for s in obj.material_slots]
    used: list[str] = []
    idx_map: dict[str, int] = {}
    assigns: list[int] = []
    for i, p in enumerate(obj.data.polygons):
        om = orig_mats[p.material_index] if p.material_index < len(orig_mats) else ""
        r = role_fn(i, p.center, p.normal, om)
        idx = idx_map.get(r)
        if idx is None:
            idx = len(used)
            idx_map[r] = idx
            used.append(r)
        assigns.append(idx)
    obj.data.materials.clear()
    for r in used:
        obj.data.materials.append(mats[r])
    obj.data.polygons.foreach_set("material_index", assigns)
    obj.data.update()


def split_by_material(obj: bpy.types.Object) -> list[bpy.types.Object]:
    if len(obj.material_slots) <= 1:
        return [obj]
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type="MATERIAL")
    return list(bpy.context.selected_objects)


def join_objs(objs: list[bpy.types.Object], name: str) -> bpy.types.Object:
    valid = [o for o in objs if o is not None and o.name in bpy.data.objects and len(o.data.polygons) > 0]
    assert valid, f"No valid objects to join for {name}"
    if len(valid) == 1:
        valid[0].name = name
        valid[0].data.name = name
        return valid[0]
    bpy.ops.object.select_all(action="DESELECT")
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    bpy.ops.object.join()
    res = bpy.context.view_layer.objects.active
    res.name = name
    res.data.name = name
    return res


def regroup_and_shade(mats: dict[str, bpy.types.Material], smooth_roles: set[str]) -> list[bpy.types.Object]:
    parts: list[bpy.types.Object] = []
    for o in [ob for ob in list(bpy.context.scene.objects) if ob.type == "MESH"]:
        if len(o.data.polygons) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
            continue
        parts.extend(split_by_material(o))
    buckets: dict[str, list[bpy.types.Object]] = {}
    for p in parts:
        m = p.material_slots[0].material if p.material_slots else None
        key = m.name if m and m.name in mats else "HullUpperGrey"
        buckets.setdefault(key, []).append(p)
    out: list[bpy.types.Object] = []
    for role, grp in sorted(buckets.items()):
        j = join_objs(grp, role)
        j.data.materials.clear()
        j.data.materials.append(mats[role])
        j.data.polygons.foreach_set("material_index", [0] * len(j.data.polygons))
        smooth = role in smooth_roles
        j.data.polygons.foreach_set("use_smooth", [smooth] * len(j.data.polygons))
        j.data.validate(verbose=False)
        j.data.update()
        out.append(j)
    keep = set(mats.values())
    for m in list(bpy.data.materials):
        if m not in keep:
            bpy.data.materials.remove(m, do_unlink=True)
    return out


def orient_hull_outward(objs: list[bpy.types.Object], mid_z_fn: Callable[[float], float]) -> None:
    for obj in objs:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bm.normal_update()
        out_cnt = sum(
            1 for f in bm.faces
            if f.normal.dot(f.calc_center_median() - Vector((0.0, f.calc_center_median().y, mid_z_fn(f.calc_center_median().z)))) > 0.0
        )
        tot = len(bm.faces)
        if tot > 0 and out_cnt < tot * 0.30:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            bm.normal_update()
            print(f"  [normals] flipped {obj.name} ({out_cnt}/{tot} were outward)")
        else:
            print(f"  [normals] {obj.name}: {out_cnt}/{tot} outward")
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()


def rgb_luminance(rgb: np.ndarray | tuple[float, float, float]) -> float:
    return float(0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2])


def build_liberty(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    o = prepare_imported_meshes(keep_uvs=True)[0]
    scale = align_and_scale(spec, [o])
    print(f"  [{spec.slug}] scale={scale:.3f}")
    # Strip the stern US flag island (verified ctr=(0.1,-38.7,22.6), sz=(1.41,6.12,3.68))
    # and any tiny disconnected pulley/rigging specks floating high above the booms.
    n_rem = remove_islands_matching(
        o,
        lambda mn, mx, c: (
            (c.y < -32.0 and c.z > 19.5 and (mx.x - mn.x) < 2.4 and (mx.y - mn.y) > 3.5 and (mx.z - mn.z) > 2.0)
            or (c.z > 15.0 and max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z) < 1.3)
        ),
    )
    print(f"  [{spec.slug}] removed {n_rem} stern flag island(s)")
    # Sample image before stripping! Note: decimate & bisect keep UVs intact.
    img_arr, w, h, _ = extract_material_rgb_array(o.data.materials[0] if o.data.materials else None)
    apply_decimate(o, spec.target_tris, min_keep=1000, planar_deg=1.5, keep_uvs=True)
    bisect_at_z(o, (spec.boot_low_m, spec.boot_high_m, 5.2, 16.0))
    rgbs = sample_face_rgbs(o, img_arr, w, h) if img_arr is not None else np.full((len(o.data.polygons), 3), 0.35)
    purge_images_and_uvs()

    def cls(i: int, c: Vector, n: Vector, _om: str) -> str:
        r, g, b = float(rgbs[i, 0]), float(rgbs[i, 1]), float(rgbs[i, 2])
        if c.z < spec.boot_low_m:
            return "Bronze" if (c.y < -58.0 and abs(c.x) < 2.5 and r > 0.35 and g > 0.25) else "HullLowerRed"
        if c.z <= spec.boot_high_m:
            return "HullBootTop"
        if r > 0.45 and g > 0.30 and b < 0.22 and c.z > 9.0:
            return "FunnelBuff"
        if c.z > 17.5 and abs(c.x) < 4.5 and -8.0 < c.y < 8.0:
            return "FunnelCap" if c.z > 19.3 else "FunnelBuff"
        if c.z < 6.0 and abs(n.z) < 0.55:
            return "HullUpperGrey"
        if abs(n.z) > 0.72 and c.z < 9.5:
            return "DeckDark" if (r < 0.25 or abs(c.x) < 5.5) else "HullUpperGrey"
        if c.z > 8.5 and r > 0.42 and g > 0.38:
            return "SuperBuff" if c.z < 14.0 else "SuperGrey"
        if r > 0.45 and g > 0.32 and b < 0.28:
            return "FunnelBuff"
        if c.z > 16.0 and abs(n.z) < 0.45:
            return "MastSteel"
        if rgb_luminance((r, g, b)) < 0.16:
            return "HullDark"
        return "SuperGrey" if c.z >= 6.0 else "HullUpperGrey"

    assign_roles(o, mats, cls)
    objs = regroup_and_shade(mats, set(spec.smooth_roles))
    orient_hull_outward([x for x in objs if x.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
                        lambda z: -3.0 if z < 0.0 else 3.0)


def build_steamer(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    o = prepare_imported_meshes(keep_uvs=True)[0]
    scale = align_and_scale(spec, [o])
    print(f"  [{spec.slug}] scale={scale:.3f}, raw tris={tri_count(o)}")
    img_arr, w, h, _ = extract_material_rgb_array(o.data.materials[0] if o.data.materials else None)
    apply_decimate(o, spec.target_tris, min_keep=4000, planar_deg=0.0, keep_uvs=True)
    bisect_at_z(o, (spec.boot_low_m, spec.boot_high_m, 10.5))
    rgbs = sample_face_rgbs(o, img_arr, w, h) if img_arr is not None else np.full((len(o.data.polygons), 3), 0.35)
    purge_images_and_uvs()

    def cls(i: int, c: Vector, n: Vector, _om: str) -> str:
        r, g, b = float(rgbs[i, 0]), float(rgbs[i, 1]), float(rgbs[i, 2])
        if c.z < spec.boot_low_m:
            return "Bronze" if (c.y < -20.0 and abs(c.x) < 1.8 and r > 0.25 and g > 0.20 and b < 0.15) else "HullLowerRed"
        if c.z <= spec.boot_high_m:
            return "HullBootTop"
        # Tall amidships funnel -> buff base, black top.
        if c.z > 8.6 and abs(c.x) < 2.3 and -4.5 < c.y < 3.5:
            return "FunnelCap" if c.z > 10.5 else "FunnelBuff"
        if c.z > 13.5:
            return "MastSteel"
        if abs(n.z) > 0.72 and c.z < 8.5:
            return "DeckWood" if (r > g * 1.15 and g > b) else "DeckDark"
        if c.z < 2.4 and abs(n.z) < 0.6:
            return "HullDark"
        lum = rgb_luminance((r, g, b))
        if lum < 0.18:
            return "BridgeGlass" if (2.6 < c.z < 7.2) else "HullDark"
        if r > g * 1.2 and g > b * 1.2 and lum < 0.45:
            return "DeckWood"
        return "SuperBuff" if c.z >= 2.2 else "HullDark"

    assign_roles(o, mats, cls)
    objs = regroup_and_shade(mats, set(spec.smooth_roles))
    orient_hull_outward([x for x in objs if x.name in ("HullLowerRed", "HullBootTop", "HullDark")],
                        lambda z: -1.5 if z < 0.0 else 1.5)


def build_torpedo_boat(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    objs = prepare_imported_meshes(keep_uvs=False)
    purge_images_and_uvs()
    scale = align_and_scale(spec, objs)
    print(f"  [{spec.slug}] scale={scale:.3f}, meshes={len(objs)}")
    # Decimate each of the 38 photogrammetry chunks independently so RAM stays tiny.
    # Decimate each photogrammetry chunk lightly, join, weld seams, then VOXEL remesh
    # to eliminate cracks/confetti before collapsing cleanly to the 7.2k-tri budget.
    for o in objs:
        apply_decimate(o, 4_000, min_keep=400, planar_deg=0.0, keep_uvs=False)
    joined = join_objs(objs, "torpedo_merged")
    clean_bmesh(joined, weld_dist=0.04)
    mod_r = joined.modifiers.new(name="Voxel", type="REMESH")
    mod_r.mode = "VOXEL"
    mod_r.voxel_size = 0.14
    mod_r.use_smooth_shade = True
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True)
    bpy.context.view_layer.objects.active = joined
    bpy.ops.object.modifier_apply(modifier=mod_r.name)
    print(f"  [{spec.slug}] post-voxel: {tri_count(joined):,} tris")
    apply_decimate(joined, spec.target_tris - 250, min_keep=4000, planar_deg=0.0)
    bisect_at_z(joined, (spec.boot_low_m, spec.boot_high_m, 1.35, 5.2))

    def cls(_i: int, c: Vector, n: Vector, _om: str) -> str:
        if c.z < spec.boot_low_m:
            return "Bronze" if (c.y < -15.5 and c.z < -0.5 and abs(c.x) < 1.2 and abs(n.x) < 0.6) else "HullLowerRed"
        if c.z <= spec.boot_high_m:
            return "HullBootTop"
        if c.z > 5.0 and -2.0 < c.y < 3.5 and abs(c.x) < 1.5:
            return "FunnelCap" if c.z > 5.45 else "HullUpperGrey"
        if c.z > 6.2:
            return "MastSteel"
        if abs(n.z) > 0.72 and 1.15 < c.z < 2.15:
            return "DeckWood"
        if c.z > 1.7 and abs(c.x) < 1.5 and (c.y < -4.0 or c.y > 7.0):
            return "Gunmetal"
        return "HullUpperGrey"

    assign_roles(joined, mats, cls)
    out = regroup_and_shade(mats, set(spec.smooth_roles))
    orient_hull_outward([x for x in out if x.name in ("HullLowerRed", "HullBootTop", "HullUpperGrey")],
                        lambda z: -1.0 if z < 0.0 else 1.0)


def build_gogiart_boat(spec: BoatSpec, mats: dict[str, bpy.types.Material],
                       role_map_fn: Callable[[str, Vector, Vector, tuple[float, float, float]], str],
                       final_z_fn: Callable[[str, Vector, Vector], str],
                       bisect_planes: tuple[float, ...]) -> None:
    objs = prepare_imported_meshes(keep_uvs=False)
    mat_rgbs: dict[str, tuple[float, float, float]] = {}
    for m in bpy.data.materials:
        _, _, _, avg = extract_material_rgb_array(m)
        mat_rgbs[m.name] = avg
    purge_images_and_uvs()
    scale = align_and_scale(spec, objs)
    objs = drop_matching_objects(objs, spec)
    print(f"  [{spec.slug}] scale={scale:.3f}, kept={len(objs)} meshes, raw={sum(tri_count(o) for o in objs):,} tris")

    for o in objs:
        mname = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""
        avg = mat_rgbs.get(mname, (0.35, 0.35, 0.35))
        mn, mx = mesh_bounds(o)
        o["boat_role"] = role_map_fn(mname, mn, mx, avg)

    kept_objs: list[bpy.types.Object] = []
    min_isl_m = max(0.58, spec.target_loa * 0.025)
    for o in objs:
        role = str(o.get("boat_role", "HullUpperGrey"))
        if role == "Bronze":
            clean_bmesh(o, weld_dist=0.004, keep_uvs=False)
            kept_objs.append(o)
            continue
        clean_bmesh(o, weld_dist=0.003, keep_uvs=False)
        remove_islands_matching(
            o,
            lambda mn, mx, _c, ml=min_isl_m: (
                sorted((mx.x - mn.x, mx.y - mn.y, mx.z - mn.z))[2] < ml
                or (sorted((mx.x - mn.x, mx.y - mn.y, mx.z - mn.z))[1] < 0.09 and (mx.z - mn.z) < 4.5)
            ),
        )
        if len(o.data.polygons) == 0:
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            kept_objs.append(o)
    objs = kept_objs
    print(f"  [{spec.slug}] after island strip: {len(objs)} meshes, {sum(tri_count(o) for o in objs):,} tris (min_isl={min_isl_m:.2f}m)")

    def obj_ext(o: bpy.types.Object) -> float:
        mn, mx = mesh_bounds(o)
        return max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z)

    def obj_weight(o: bpy.types.Object) -> float:
        mn, mx = mesh_bounds(o)
        dx, dy, dz = mx.x - mn.x, mx.y - mn.y, mx.z - mn.z
        role = str(o.get("boat_role", ""))
        area = 2.0 * (dx * dy + dy * dz + dx * dz)
        boost = 4.5 if role in ("HullDark", "HullLowerRed", "HullNavy", "HullGreen", "HullSlate", "HullUpperGrey") else (2.0 if role in ("SuperCream", "SuperGrey", "SuperBuff", "DeckWood", "DeckDark") else 1.0)
        return max(0.5, area * boost)

    target_left = spec.target_tris - 250
    for o in objs:
        if str(o.get("boat_role", "")) == "Bronze":
            apply_decimate(o, 140, min_keep=36)
            target_left -= tri_count(o)
    preserve = [o for o in objs if str(o.get("boat_role", "")) != "Bronze" and tri_count(o) <= 220 and obj_ext(o) > spec.target_loa * 0.22]
    for o in preserve:
        target_left -= tri_count(o)
    heavy = [o for o in objs if o not in preserve and str(o.get("boat_role", "")) != "Bronze"]
    if heavy:
        rem_budget = max(800, target_left)
        remaining = list(heavy)
        while remaining:
            ws = {o.name: obj_weight(o) for o in remaining}
            w_tot = max(1e-6, sum(ws.values()))
            locked_any = False
            next_rem = []
            for o in remaining:
                nt = tri_count(o)
                share = max(36, int(rem_budget * ws[o.name] / w_tot))
                if nt <= share:
                    rem_budget -= nt
                    locked_any = True
                else:
                    next_rem.append(o)
            if not locked_any:
                for o in remaining:
                    apply_decimate(o, max(24, int(rem_budget * ws[o.name] / w_tot)), min_keep=18)
                break
            remaining = next_rem

    # Hard budget guard: trim non-hull ultra-dense trim objects if disconnected islands stalled Collapse.
    ceiling = spec.max_tris - 450
    for _pass in range(3):
        cur = sum(tri_count(o) for o in objs)
        if cur <= ceiling:
            break
        scale_down = max(0.15, (spec.target_tris - 200) / max(1, cur))
        for o in sorted(objs, key=lambda x: -(tri_count(x) / max(1.0, obj_ext(x)))):
            if str(o.get("boat_role", "")) == "Bronze" or o in preserve:
                continue
            nt = tri_count(o)
            if nt <= 120:
                continue
            # Drop small non-hull fittings that stay disproportionately heavy after Collapse.
            if _pass >= 1 and obj_ext(o) < spec.target_loa * 0.16 and nt > 250:
                print(f"  [{spec.slug}] trim-drop {o.name} ({o.get('boat_role')}) tris={nt} ext={obj_ext(o):.2f}m")
                bpy.data.objects.remove(o, do_unlink=True)
                objs.remove(o)
            else:
                apply_decimate(o, max(16, int(nt * scale_down)), min_keep=12)
            if sum(tri_count(x) for x in objs) <= ceiling:
                break
    # Final safety pass: drop heaviest non-hull objects with smallest span if still > ceiling.
    if sum(tri_count(o) for o in objs) > ceiling:
        for o in sorted(list(objs), key=lambda x: -(tri_count(x) / max(0.5, obj_weight(x)))):
            if str(o.get("boat_role", "")) in ("Bronze",) or obj_ext(o) > spec.target_loa * 0.65:
                continue
            nt = tri_count(o)
            if nt > 120:
                print(f"  [{spec.slug}] final-drop {o.name} ({o.get('boat_role')}) tris={nt} ext={obj_ext(o):.2f}m")
                bpy.data.objects.remove(o, do_unlink=True)
                objs.remove(o)
            if sum(tri_count(x) for x in objs) <= ceiling:
                break

    top_str = ", ".join(f"{o.name}:{tri_count(o)}" for o in sorted(objs, key=lambda x: -tri_count(x))[:5])
    print(f"  [{spec.slug}] post-decimate: {sum(tri_count(o) for o in objs):,} tris (target {spec.target_tris:,}) top=[{top_str}]")

    for o in objs:
        r = str(o.get("boat_role", "HullUpperGrey"))
        o.data.materials.clear()
        o.data.materials.append(mats[r])
        o.data.polygons.foreach_set("material_index", [0] * len(o.data.polygons))
        mn, mx = mesh_bounds(o)
        if mn.z < spec.boot_high_m and mx.z > spec.boot_low_m and max(mx.x - mn.x, mx.y - mn.y) > spec.target_loa * 0.25:
            bisect_at_z(o, bisect_planes)
        assign_roles(o, mats, lambda _i, c, n, _om, br=r: final_z_fn(br, c, n))

    out = regroup_and_shade(mats, set(spec.smooth_roles))
    orient_hull_outward(
        [x for x in out if x.name in ("HullLowerRed", "HullBootTop", "HullNavy", "HullDark",
                                      "HullGreen", "HullSlate", "HullRust", "HullUpperGrey")],
        lambda z: -1.5 if z < 0.0 else 1.5,
    )


def _make_gogiart_fin(spec: BoatSpec, wood_deck_z: float | None = None,
                      funnel_box: tuple[float, float, float, float] | None = None,
                      hull_fallback: str = "HullUpperGrey",
                      extra_fn: Callable[[str, Vector, Vector], str | None] | None = None):
    def fin(br: str, c: Vector, n: Vector) -> str:
        if br == "Bronze":
            return "Bronze"
        if c.z < spec.boot_low_m:
            return "HullLowerRed"
        if c.z <= spec.boot_high_m:
            return "HullBootTop"
        if funnel_box and c.z > funnel_box[0] and abs(c.x) < funnel_box[1] and funnel_box[2] < c.y < funnel_box[3]:
            return "FunnelCap"
        if extra_fn:
            hit = extra_fn(br, c, n)
            if hit:
                return hit
        if br == "HullLowerRed":
            return hull_fallback
        if wood_deck_z is not None and abs(n.z) > 0.72 and c.z < wood_deck_z:
            return "DeckDark" if wood_deck_z >= 4.0 else "DeckWood"
        return br
    return fin


def _map_by_dict(table: dict[str, str], default: str = "MastSteel"):
    return lambda mn, _lo, _hi, _avg: table.get(mn, default)


def build_fishing_trawler(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    tbl = {
        "acmat_2": "Bronze", "acmat_20": "HullLowerRed", "acmat_0": "HullNavy", "acmat_17": "HullNavy",
        "acmat_8": "HullRust", "acmat_7": "HullRust", "acmat_11": "HullRust", "acmat_19": "BridgeGlass",
        "acmat_3": "Lifebuoy", "acmat_9": "Lifebuoy", "acmat_5": "SuperCream", "acmat_6": "SuperCream",
        "acmat_1": "SuperCream", "acmat_4": "SuperCream", "acmat_15": "SuperCream", "acmat_18": "SuperCream",
        "acmat_12": "MastSteel", "acmat_13": "MastSteel", "acmat_14": "MastSteel", "acmat_21": "SuperGrey",
        "acmat_10": "SuperGrey", "acmat_16": "SuperGrey",
    }
    build_gogiart_boat(spec, mats, _map_by_dict(tbl, "HullNavy"),
                       _make_gogiart_fin(spec, wood_deck_z=3.0, hull_fallback="HullNavy"), (spec.boot_low_m, spec.boot_high_m))


def build_trawler_rita(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    tbl = {
        "acmat_20": "Bronze", "acmat_21": "HullLowerRed", "acmat_9": "HullGreen", "acmat_23": "HullGreen",
        "acmat_14": "HullRust", "acmat_22": "HullRust", "acmat_24": "HullRust", "acmat_19": "HullRust",
        "acmat_0": "DeckWood", "acmat_4": "DeckWood", "acmat_13": "DeckWood", "acmat_17": "DeckWood",
        "acmat_15": "DeckWood", "acmat_26": "Canvas", "acmat_11": "SuperCream", "acmat_16": "SuperCream",
        "acmat_12": "SuperCream", "acmat_1": "Gunmetal", "acmat_6": "Gunmetal", "acmat_18": "Gunmetal", "acmat_10": "Gunmetal",
    }
    def extra(br: str, c: Vector, n: Vector) -> str | None:
        if c.z < 3.4 and abs(n.z) < 0.55 and br == "HullRust":
            return "HullGreen"
        if 3.2 <= c.z < 6.8 and -8.5 < c.y < 5.5 and abs(n.z) < 0.65 and br == "DeckWood":
            return "SuperCream"
        return None
    build_gogiart_boat(spec, mats, _map_by_dict(tbl, "MastSteel"),
                       _make_gogiart_fin(spec, hull_fallback="HullGreen", extra_fn=extra), (spec.boot_low_m, spec.boot_high_m))


def build_coaster_ii(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    tbl = {
        "acmat_3": "HullLowerRed", "acmat_4": "HullUpperGrey", "acmat_7": "HullUpperGrey",
        "acmat_1": "HullDark", "acmat_10": "HullDark", "acmat_13": "HullDark", "acmat_16": "HullDark",
        "acmat_20": "HullDark", "acmat_8": "DeckWood", "acmat_11": "SuperBuff", "acmat_9": "SuperBuff",
        "acmat_17": "SuperBuff", "acmat_18": "SuperBuff", "acmat_12": "Lifebuoy", "acmat_2": "Lifebuoy",
        "acmat_15": "BridgeGlass", "acmat_5": "BridgeGlass",
    }
    build_gogiart_boat(spec, mats, _map_by_dict(tbl, "Gunmetal"),
                       _make_gogiart_fin(spec, wood_deck_z=5.0, funnel_box=(9.5, 1.8, -3.5, 1.5), hull_fallback="HullUpperGrey"),
                       (spec.boot_low_m, spec.boot_high_m))


def build_coaster_hh(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    tbl = {
        "acmat_7": "Bronze", "acmat_10": "HullLowerRed", "acmat_21": "HullLowerRed",
        "acmat_15": "HullSlate", "acmat_20": "HullSlate", "acmat_26": "HullSlate",
        "acmat_2": "SuperGrey", "acmat_12": "SuperGrey", "acmat_8": "SuperGrey", "acmat_22": "SuperGrey",
        "acmat_9": "DeckWood", "acmat_11": "DeckWood", "acmat_17": "DeckWood",
        "acmat_1": "SuperCream", "acmat_14": "SuperCream", "acmat_16": "SuperCream",
        "acmat_25": "OchreTrim", "acmat_3": "BridgeGlass", "acmat_23": "BridgeGlass", "acmat_5": "Lifebuoy",
        "acmat_0": "MastSteel", "acmat_13": "MastSteel", "acmat_18": "MastSteel",
    }
    build_gogiart_boat(spec, mats, _map_by_dict(tbl, "FunnelCap"),
                       _make_gogiart_fin(spec, wood_deck_z=6.0, funnel_box=(10.5, 2.2, -2.5, 3.5), hull_fallback="HullSlate"),
                       (spec.boot_low_m, spec.boot_high_m))


def build_harbour_aaa(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    tbl = {
        "acmat_1": "Bronze", "acmat_33": "HullLowerRed", "acmat_32": "HullLowerRed",
        "acmat_31": "HullDark", "acmat_27": "HullDark", "acmat_13": "HullDark",
        "acmat_4": "OchreTrim", "acmat_21": "OchreTrim", "acmat_22": "OchreTrim",
        "acmat_6": "SuperCream", "acmat_8": "SuperCream", "acmat_10": "SuperCream", "acmat_23": "SuperCream",
        "acmat_26": "BridgeGlass", "acmat_11": "BridgeGlass",
        "acmat_0": "FunnelCap", "acmat_18": "FunnelCap", "acmat_20": "FunnelCap", "acmat_28": "FunnelCap",
    }
    build_gogiart_boat(spec, mats, _map_by_dict(tbl, "MastSteel"),
                       _make_gogiart_fin(spec, wood_deck_z=2.5, hull_fallback="HullDark"), (spec.boot_low_m, spec.boot_high_m))


def build_boat_uuu(spec: BoatSpec, mats: dict[str, bpy.types.Material]) -> None:
    prefixes = (
        ("acmat_44", "Bronze"), ("acmat_4.", "HullLowerRed"), ("acmat_1.", "HullDark"),
        ("acmat_0.", "HullDark"), ("acmat_9.", "HullDark"), ("acmat_37", "HullDark"),
        ("acmat_12", "OchreTrim"), ("acmat_48", "OchreTrim"), ("acmat_6.", "Lifebuoy"), ("acmat_11", "Lifebuoy"),
        ("acmat_24", "HullSlate"), ("acmat_2.", "HullSlate"), ("acmat_38", "HullSlate"), ("acmat_19", "HullSlate"),
        ("acmat_5.", "SuperGrey"), ("acmat_30", "SuperGrey"), ("acmat_31", "SuperGrey"), ("acmat_36", "SuperGrey"),
        ("acmat_7.", "SuperGrey"), ("acmat_47", "FunnelBuff"), ("acmat_25", "FunnelCap"), ("acmat_8.", "FunnelCap"),
    )
    def mapper(mn: str, _lo: Vector, _hi: Vector, _avg: tuple[float, float, float]) -> str:
        return next((r for p, r in prefixes if mn.startswith(p)), "MastSteel")
    build_gogiart_boat(spec, mats, mapper,
                       _make_gogiart_fin(spec, wood_deck_z=4.5, hull_fallback="HullDark"), (spec.boot_low_m, spec.boot_high_m))


BUILDERS: dict[str, Callable[[BoatSpec, dict[str, bpy.types.Material]], None]] = {
    "freighter-liberty": build_liberty,
    "coastal-steamer": build_steamer,
    "torpedo-boat": build_torpedo_boat,
    "fishing-trawler": build_fishing_trawler,
    "trawler-rita": build_trawler_rita,
    "merchant-coaster-ii": build_coaster_ii,
    "merchant-coaster-hh": build_coaster_hh,
    "harbour-boat-aaa": build_harbour_aaa,
    "merchant-boat-uuu": build_boat_uuu,
}


def verify_and_export(spec: BoatSpec, out_glb: Path) -> dict[str, object]:
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    total_tris = sum(tri_count(o) for o in meshes)
    mins, maxs = scene_bounds(meshes)
    size = maxs - mins
    print(
        f"[{spec.slug}] pre-export: {len(meshes)} meshes, {total_tris:,} tris, "
        f"X={size.x:.2f}m, Y={size.y:.2f}m [{mins.y:.2f},{maxs.y:.2f}], Z={size.z:.2f}m [{mins.z:.2f},{maxs.z:.2f}]"
    )
    for o in meshes:
        o.data.validate(verbose=False)
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(out_glb), export_format="GLB", export_yup=True,
        export_apply=True, export_normals=True, export_texcoords=False, export_materials="EXPORT",
    )

    n_bytes = out_glb.stat().st_size
    with out_glb.open("rb") as fp:
        magic, version, _ = struct.unpack("<4sII", fp.read(12))
        clen, _ = struct.unpack("<II", fp.read(8))
        gltf = json.loads(fp.read(clen).decode("utf-8"))
    assert magic == b"glTF" and version == 2
    n_img, n_tex, n_smp = len(gltf.get("images", [])), len(gltf.get("textures", [])), len(gltf.get("samplers", []))
    acc = gltf.get("accessors", [])
    glb_tris = sum(acc[pr["indices"]]["count"] // 3 for m in gltf.get("meshes", []) for pr in m.get("primitives", []) if pr.get("mode", 4) == 4)
    pos_accs = [acc[pr["attributes"]["POSITION"]] for m in gltf.get("meshes", []) for pr in m.get("primitives", [])]
    gmin = [round(min(a["min"][i] for a in pos_accs), 2) for i in range(3)]
    gmax = [round(max(a["max"][i] for a in pos_accs), 2) for i in range(3)]
    print(f"[{spec.slug}] GLB: {n_bytes:,} B ({n_bytes / 1e6:.2f} MB), {glb_tris:,} tris, imgs={n_img} tex={n_tex} smp={n_smp}, glTF_min={gmin}, glTF_max={gmax}")
    assert n_img == 0 and n_tex == 0 and n_smp == 0, f"{spec.slug}: texture leak!"
    assert n_bytes <= spec.max_bytes, f"{spec.slug}: {n_bytes} B > {spec.max_bytes} B!"
    assert spec.min_tris <= glb_tris <= spec.max_tris, f"{spec.slug}: {glb_tris} tris outside [{spec.min_tris}, {spec.max_tris}]!"
    return {"slug": spec.slug, "bytes": n_bytes, "tris": glb_tris, "images": n_img, "gltf_min": gmin, "gltf_max": gmax, "blender_size": (round(size.x, 2), round(size.y, 2), round(size.z, 2))}


def render_sanity_views(slug: str, render_dir: Path) -> None:
    render_dir.mkdir(parents=True, exist_ok=True)
    mins, maxs = scene_bounds([o for o in bpy.context.scene.objects if o.type == "MESH"])
    size, center = maxs - mins, (mins + maxs) * 0.5
    max_dim = max(size.x, size.y, size.z)

    wl_bm = bmesh.new()
    bmesh.ops.create_grid(wl_bm, x_segments=1, y_segments=1, size=max_dim * 0.65)
    wl_mesh = bpy.data.meshes.new("_WaterlineRef")
    wl_bm.to_mesh(wl_mesh)
    wl_bm.free()
    wl_mat = bpy.data.materials.new("_WaterlineRefMat")
    wl_mat.use_nodes = True
    bsdf = wl_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.05, 0.22, 0.36, 1.0)
    bsdf.inputs["Alpha"].default_value = 0.42
    bsdf.inputs["Roughness"].default_value = 0.30
    wl_mesh.materials.append(wl_mat)
    wl_obj = bpy.data.objects.new("_WaterlineRef", wl_mesh)
    bpy.context.scene.collection.objects.link(wl_obj)

    scene = bpy.context.scene
    scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", 16
    scene.cycles.use_denoising, scene.cycles.max_bounces = False, 2
    scene.render.resolution_x, scene.render.resolution_y = 960, 540
    scene.render.image_settings.file_format = "PNG"
    scene.world = bpy.data.worlds.new("SanityWorld")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.72, 0.80, 0.89, 1.0)
    bg.inputs["Strength"].default_value = 1.1
    ld = bpy.data.lights.new("SunKey", type="SUN")
    ld.energy = 3.0
    lo = bpy.data.objects.new("SunKey", ld)
    lo.rotation_euler = (0.65, 0.25, -0.75)
    scene.collection.objects.link(lo)
    cd = bpy.data.cameras.new("SanityCam")
    cd.type = "ORTHO"
    cd.clip_start, cd.clip_end = 0.5, max_dim * 8.0
    co = bpy.data.objects.new("SanityCam", cd)
    scene.collection.objects.link(co)
    scene.camera = co
    dist = max_dim * 2.2

    def shoot(name: str, pos: Vector, target: Vector, ortho_scale: float) -> None:
        co.location, cd.ortho_scale = pos, ortho_scale
        co.rotation_euler = (target - pos).normalized().to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = str(render_dir / f"{slug}_{name}.png")
        bpy.ops.render.render(write_still=True)

    wl_obj.hide_render = True
    shoot("side", center + Vector((dist, 0.0, 0.0)), center, max(size.y * 1.12, size.z * 1.95))  # +Y bow RIGHT
    shoot("top", center + Vector((0.0, 0.0, dist)), center, max(size.y * 1.95, size.x * 2.5))   # +Y bow UP
    wl_obj.hide_render = False
    shoot("bow34", Vector((dist * 0.55, dist * 0.65, dist * 0.30)), Vector((0.0, 0.0, center.z * 0.45)), max_dim * 1.05)


def main() -> None:
    args = parse_args()
    targets = list(SPECS.keys()) if args.only == "all" else [args.only]
    results = []
    failed: list[str] = []
    for slug in targets:
        spec = SPECS[slug]
        src = DOWNLOADS / spec.filename
        print("=" * 72)
        print(f"ADAPTING {slug} <- {src.name}")
        forensic_check_glb(src)
        reset_scene()
        bpy.ops.import_scene.gltf(filepath=str(src))
        mats = make_palette_materials()
        BUILDERS[slug](spec, mats)
        if args.render_dir is not None:
            render_sanity_views(slug, args.render_dir)
            wl_ref = bpy.data.objects.get("_WaterlineRef")
            if wl_ref:
                bpy.data.objects.remove(wl_ref, do_unlink=True)
        try:
            res = verify_and_export(spec, args.out_dir / f"{slug}.glb")
            results.append(res)
        except AssertionError as exc:
            print(f"[FAIL] {exc}")
            failed.append(str(exc))
    print("=" * 72)
    print("SUMMARY JSON:")
    print(json.dumps(results, indent=2))
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
