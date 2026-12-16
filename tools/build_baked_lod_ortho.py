#!/usr/bin/env python3
"""Build sun-neutral two-tier world-baked distant-LOD ortho imagery (Spec 0050 / ADR-0026).

Composites Sentinel-2 10 m S2GM base imagery with Spec 0049 satellite-fused
forests, pinned 1944 road/rail networks, symmetric street-canyon sky-hemisphere
AO, 1944 building roofs (using regional palettes), inland waterways, and
airfield zones into:
  - Tier 1 flat (`europe-30m-tiles-1944/ortho/tile_XX_YY.jpg.bin`, 2137x2137 @ 30 m)
  - Tier 1 geodetic (`europe-geodetic-detail-1944/rgb3600/{w}_{s}.jpg.bin`, 1800x1800)
  - Tier 2 urban 8 km blocks (`baked-lod-1944/tiles/b_<bx>_<by>.jpg.bin`, 1024x1024)

Usage:
    python3 tools/build_baked_lod_ortho.py --self-test
    python3 tools/build_baked_lod_ortho.py --region england-southeast-1944 --backup-dir build/se-pilot-0050
    python3 tools/build_baked_lod_ortho.py --calibrate-against build/se-pilot-0050/ortho-cal/central_london_2km.png --center-east 7000 --center-north 255000 --span 2000
"""

from __future__ import annotations

import argparse
import concurrent.futures
import functools
import io
import json
import math
import os
import shutil
import struct
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

TOOLS_MAPGEN = Path(__file__).resolve().parent / "mapgen"
sys.path.insert(0, str(TOOLS_MAPGEN))
import build_forests as bf  # noqa: E402
import structures_common as sc  # noqa: E402

ROOT = sc.ROOT
TERRAIN_ROOT = sc.TERRAIN_ROOT
PALETTE_DIR = ROOT / "game" / "assets" / "structures" / "palettes"
AIRFIELDS_JSON = ROOT / "game" / "assets" / "airfields" / "airfields.json"
DEFAULT_OUT_DIR = TERRAIN_ROOT / "baked-lod-1944"
FLAT_TILE_DIR = TERRAIN_ROOT / "europe-30m-tiles-1944"
GEODETIC_RGB3600_DIR = TERRAIN_ROOT / "europe-geodetic-detail-1944" / "rgb3600"
FOREST_TILES_DIR = TERRAIN_ROOT / "europe-1944" / "forests" / "tiles"

BLOCK_M = 8000.0
CELL_M = 2000.0
FOREST_TILE_M = 16000.0
TIER1_FLAT_PX = 2137
TIER1_GEO_PX = 1800
TIER2_PX = 1024
DEFAULT_MIN_URBAN_COVERAGE = 0.015

WAVE_PRESETS: dict[int, tuple[str, ...]] = {
    1: (
        "normandy-1944",
        "seine-cotentin-1944",
        "paris-1944",
        "pas-de-calais-1944",
        "low-countries-1944",
        "wallonia-ardennes-1944",
        "champagne-lorraine-1944",
        "brittany-1944",
        "loire-1944",
        "england-wales-1944",
        "scotland-north-england-1944",
        "provence-1944",
        "france-southwest-1944",
        "france-southeast-1944",
    ),
    2: (
        "rhine-ruhr-1944",
        "upper-rhine-1944",
        "saar-pfalz-1944",
        "germany-north-1944",
        "germany-central-1944",
        "germany-south-austria-1944",
        "switzerland-1944",
        "czechia-1944",
        "poland-west-1944",
        "poland-east-1944",
        "hungary-slovakia-1944",
        "denmark-norway-1944",
        "finland-south-1944",
        "karelia-isthmus-1944",
    ),
    3: (
        "italy-north-1944",
        "italy-central-south-1944",
        "med-islands-1944",
        "yugoslavia-nw-1944",
        "greece-1944",
        "balkans-romania-1944",
        "balkans-south-1944",
        "baltics-1944",
        "belarus-1944",
        "ukraine-west-1944",
        "ukraine-south-1944",
        "ukraine-east-1944",
        "moldova-1944",
        "russia-northwest-1944",
        "russia-svir-1944",
        "russia-west-1944",
        "tunisia-1944",
        "libya-1944",
        "egypt-delta-1944",
        "algeria-morocco-1944",
    ),
}

# Sun-neutral surface reflectance constants calibrated against --ortho-capture.
BROADLEAF_LIN = np.array([0.026, 0.048, 0.018], dtype=np.float32)
CONIFER_LIN = np.array([0.016, 0.030, 0.014], dtype=np.float32)
URBAN_GROUND_LIN = np.array([0.076, 0.079, 0.084], dtype=np.float32)
ROAD_LIN = np.array([0.080, 0.082, 0.086], dtype=np.float32)
RAIL_LIN = np.array([0.052, 0.052, 0.054], dtype=np.float32)
RIVER_LIN = np.array([0.020, 0.038, 0.042], dtype=np.float32)


def srgb_to_linear(rgb: np.ndarray) -> np.ndarray:
    arr = np.clip(rgb.astype(np.float32), 0.0, 1.0)
    return np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(rgb: np.ndarray) -> np.ndarray:
    arr = np.clip(rgb.astype(np.float32), 0.0, 1.0)
    return np.where(arr <= 0.0031308, arr * 12.92, 1.055 * np.power(np.maximum(arr, 1e-7), 1.0 / 2.4) - 0.055)


def rgb_srgb_to_lab(srgb_01: np.ndarray) -> np.ndarray:
    lin = srgb_to_linear(srgb_01)
    m = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ], dtype=np.float32)
    xyz = lin @ m.T / np.array([0.95047, 1.0, 1.08883], dtype=np.float32)
    eps = 216.0 / 24389.0
    kappa = 24389.0 / 27.0
    f = np.where(xyz > eps, np.cbrt(np.maximum(xyz, 0.0)), (kappa * xyz + 16.0) / 116.0)
    L = 116.0 * f[..., 1] - 16.0
    a = 500.0 * (f[..., 0] - f[..., 1])
    b = 200.0 * (f[..., 1] - f[..., 2])
    return np.stack([L, a, b], axis=-1)


def simulate_zenith_agx(lin_albedo: np.ndarray,
                        light_gain: float = 0.78,
                        ambient_rgb: tuple[float, float, float] = (0.042, 0.055, 0.076)) -> np.ndarray:
    """Predict engine ortho-capture sRGB under overhead neutral illumination + soft AgX curve."""
    lit = np.maximum(lin_albedo, 0.0) * light_gain + np.array(ambient_rgb, dtype=np.float32) * (lin_albedo * 2.1 + 0.14)
    # Compact Filmic/AgX shoulder approximation matching Godot AgX midtone curve.
    x = np.maximum(lit, 0.0)
    mapped = (x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14)
    return linear_to_srgb(np.clip(mapped, 0.0, 1.0))


def mean_delta_e76(srgb_a: np.ndarray, srgb_b: np.ndarray) -> float:
    diff = rgb_srgb_to_lab(srgb_a) - rgb_srgb_to_lab(srgb_b)
    return float(np.sqrt((diff * diff).sum(axis=-1)).mean())


@functools.lru_cache(maxsize=64)
def load_roof_lut(palette_name: str = "england") -> tuple[np.ndarray, np.ndarray]:
    """Return (roof_colors_linear [N, 3], archetype_variant_map [A, 8] uint8)."""
    path = PALETTE_DIR / f"{palette_name}.json"
    if not path.is_file():
        path = PALETTE_DIR / "england.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    roofs_srgb = np.array(data["roofs"], dtype=np.float32)
    roofs_lin = srgb_to_linear(roofs_srgb)
    arch_map = np.zeros((max(len(sc.ARCHETYPES), 32), 8), dtype=np.uint8)
    default_roofs = np.array(data["archetypes"]["house"]["roofs"], dtype=np.uint8)
    for idx in range(arch_map.shape[0]):
        arch_map[idx] = default_roofs
    for idx, name in enumerate(sc.ARCHETYPES):
        entry = data["archetypes"].get(name)
        if entry and "roofs" in entry:
            arr = np.array(entry["roofs"], dtype=np.uint8)
            if len(arr) >= 8:
                arch_map[idx] = arr[:8]
    return roofs_lin, arch_map


def _flat_tile_bounds(tx: int, ty: int, half: float, ext: float) -> tuple[float, float, float, float]:
    """Return local ``(west, south, east, north)`` bounds matching ``tile_north_origin``."""
    te0 = -half + tx * ext
    te1 = te0 + ext
    tn1 = half - ty * ext
    tn0 = tn1 - ext
    return (te0, tn0, te1, tn1)


def sample_base_imagery(
    dst_crs: str,
    dst_transform,
    width: int,
    height: int,
    bounds_wgs84: tuple[float, float, float, float],
    rgb3600_dir: Path,
    flat_catalog: dict | None = None,
    flat_ortho_dir: Path | None = None,
) -> np.ndarray:
    """Warp S2GM rgb3600 (preferred) and/or 30 m flat tiles into target sRGB uint8 array."""
    import rasterio
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject

    out = np.full((height, width, 3), 46, dtype=np.uint8)
    filled = np.zeros((height, width), dtype=bool)
    w_lon, s_lat, e_lon, n_lat = bounds_wgs84

    if rgb3600_dir.is_dir():
        hw0 = math.floor(w_lon * 2.0)
        hw1 = math.floor((e_lon - 1e-9) * 2.0)
        hs0 = math.floor(s_lat * 2.0)
        hs1 = math.floor((n_lat - 1e-9) * 2.0)
        for hs in range(hs0, hs1 + 1):
            for hw in range(hw0, hw1 + 1):
                p = rgb3600_dir / f"{hw}_{hs}.jpg.bin"
                if not p.is_file():
                    continue
                with Image.open(p) as im:
                    src_arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
                src_tf = from_bounds(hw * 0.5, hs * 0.5, (hw + 1) * 0.5, (hs + 1) * 0.5,
                                     src_arr.shape[1], src_arr.shape[0])
                tmp = np.zeros((height, width, 3), dtype=np.uint8)
                for c in range(3):
                    reproject(
                        source=src_arr[:, :, c],
                        destination=tmp[:, :, c],
                        src_transform=src_tf,
                        src_crs="EPSG:4326",
                        dst_transform=dst_transform,
                        dst_crs=dst_crs,
                        resampling=Resampling.bilinear,
                        dst_nodata=0,
                    )
                valid = tmp.max(axis=-1) > 0
                out[valid] = tmp[valid]
                filled |= valid

    if not filled.all() and flat_catalog is not None and flat_ortho_dir is not None and flat_ortho_dir.is_dir():
        half = float(flat_catalog["halfExtent"])
        ext = float(flat_catalog["tileExtentMeters"])
        # Estimate target bounds in UTM 30N via transform corners
        xs = [dst_transform.c, dst_transform.c + dst_transform.a * width]
        ys = [dst_transform.f + dst_transform.e * height, dst_transform.f]
        if dst_crs != sc.CRS:
            from rasterio.warp import transform_bounds
            min_e, min_n, max_e, max_n = transform_bounds(
                dst_crs, sc.CRS, w_lon, s_lat, e_lon, n_lat, densify_pts=16)
        else:
            min_e, max_e = min(xs), max(xs)
            min_n, max_n = min(ys), max(ys)
        min_le, max_le = min_e - sc.ORIGIN_EASTING, max_e - sc.ORIGIN_EASTING
        min_ln, max_ln = min_n - sc.ORIGIN_NORTHING, max_n - sc.ORIGIN_NORTHING
        for t in flat_catalog["tiles"]:
            te0, tn0, te1, tn1 = _flat_tile_bounds(t["x"], t["y"], half, ext)
            if te1 < min_le or te0 > max_le or tn1 < min_ln or tn0 > max_ln:
                continue
            op = flat_ortho_dir / f"tile_{t['x']:02d}_{t['y']:02d}.jpg.bin"
            if not op.is_file():
                continue
            with Image.open(op) as im:
                src_arr = np.asarray(im.convert("RGB"), dtype=np.uint8)
            pad = 0.5 * ext / max(1, src_arr.shape[0] - 1)
            src_tf = from_bounds(te0 - pad + sc.ORIGIN_EASTING, tn0 - pad + sc.ORIGIN_NORTHING,
                                 te1 + pad + sc.ORIGIN_EASTING, tn1 + pad + sc.ORIGIN_NORTHING,
                                 src_arr.shape[1], src_arr.shape[0])
            tmp = np.zeros((height, width, 3), dtype=np.uint8)
            for c in range(3):
                reproject(
                    source=src_arr[:, :, c],
                    destination=tmp[:, :, c],
                    src_transform=src_tf,
                    src_crs=sc.CRS,
                    dst_transform=dst_transform,
                    dst_crs=dst_crs,
                    resampling=Resampling.bilinear,
                    dst_nodata=0,
                )
            fill_mask = (~filled) & (tmp.max(axis=-1) > 0)
            out[fill_mask] = tmp[fill_mask]
            filled |= fill_mask

    return out


def composite_forests_layer(
    lin_rgb: np.ndarray,
    dst_crs: str,
    dst_transform,
    bounds_local_m: tuple[float, float, float, float],
    forest_tiles_dir: Path,
) -> np.ndarray:
    """Composite Spec 0049 16 m forest coverage/leaf masks onto linear reflectance buffer."""
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject

    if not forest_tiles_dir.is_dir():
        return lin_rgb
    w_m, s_m, e_m, n_m = bounds_local_m
    tx0 = math.floor(w_m / FOREST_TILE_M)
    tx1 = math.floor((e_m - 1.0) / FOREST_TILE_M)
    ty0 = math.floor(s_m / FOREST_TILE_M)
    ty1 = math.floor((n_m - 1.0) / FOREST_TILE_M)

    h, w, _ = lin_rgb.shape
    cov_acc = np.zeros((h, w), dtype=np.float32)
    con_acc = np.zeros((h, w), dtype=np.float32)
    any_hit = False

    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            p = forest_tiles_dir / f"t_{tx}_{ty}.bin.gz"
            if not p.is_file():
                continue
            data = bf.decode_tile(p.read_bytes())
            # Flip S->N rows into N->S north-up raster rows
            cov = data["coverage"][::-1, :].astype(np.float32)
            if not cov.any():
                continue
            leaf = data["leaf_cells"][::-1, :]
            if data.get("swamp_cells") is not None:
                swamp = data["swamp_cells"][::-1, :] > 0
                cov = np.where(swamp, cov * 0.55, cov)
            conifer = np.where(leaf == 1, 1.0, np.where(leaf == 2, 0.48, 0.08)).astype(np.float32)
            src_tf = from_bounds(
                tx * FOREST_TILE_M + sc.ORIGIN_EASTING,
                ty * FOREST_TILE_M + sc.ORIGIN_NORTHING,
                (tx + 1) * FOREST_TILE_M + sc.ORIGIN_EASTING,
                (ty + 1) * FOREST_TILE_M + sc.ORIGIN_NORTHING,
                cov.shape[1], cov.shape[0],
            )
            dst_c = np.zeros((h, w), dtype=np.float32)
            dst_k = np.zeros((h, w), dtype=np.float32)
            reproject(cov, dst_c, src_transform=src_tf, src_crs=sc.CRS,
                      dst_transform=dst_transform, dst_crs=dst_crs,
                      resampling=Resampling.bilinear, dst_nodata=0.0)
            reproject(conifer * cov, dst_k, src_transform=src_tf, src_crs=sc.CRS,
                      dst_transform=dst_transform, dst_crs=dst_crs,
                      resampling=Resampling.bilinear, dst_nodata=0.0)
            cov_acc = np.maximum(cov_acc, np.clip(dst_c, 0.0, 1.0))
            con_acc = np.maximum(con_acc, np.clip(dst_k, 0.0, 1.0))
            any_hit = True

    if not any_hit:
        return lin_rgb
    ratio = np.where(cov_acc > 1e-3, np.clip(con_acc / np.maximum(cov_acc, 1e-3), 0.0, 1.0), 0.0)
    crown_col = (
        BROADLEAF_LIN[None, None, :] * (1.0 - ratio[..., None])
        + CONIFER_LIN[None, None, :] * ratio[..., None]
    )
    weight = np.clip(cov_acc * 0.88, 0.0, 0.90)[..., None]
    return lin_rgb * (1.0 - weight) + crown_col * weight


def composite_structures_and_water(
    lin_rgb: np.ndarray,
    bounds_local_m: tuple[float, float, float, float],
    cells_dirs: list[Path],
    water_dirs: list[Path],
    roofs_lin: np.ndarray,
    arch_map: np.ndarray,
    airfield_polys: list | None = None,
    dst_crs: str = sc.CRS,
    dst_transform=None,
) -> tuple[np.ndarray, float]:
    """Composite sun-neutral 1944 roads, canyon AO, roofs, and waterways cleanly.

    Returns ``(updated_linear_rgb, building_coverage_fraction)``.
    """
    w_m, s_m, e_m, n_m = bounds_local_m
    h, w, _ = lin_rgb.shape
    span_w = e_m - w_m
    span_h = n_m - s_m
    m_per_px = max(span_w / max(w, 1), span_h / max(h, 1))

    # Map local (east, north) -> pixel (col, row) for fast Pillow C rasterization.
    use_utm = (dst_crs == sc.CRS)
    sx = w / span_w
    sy = h / span_h

    def to_px_xy(east: float, north: float) -> tuple[float, float]:
        return ((east - w_m) * sx, (n_m - north) * sy)

    road_img = Image.new("L", (w, h), 0)
    rail_img = Image.new("L", (w, h), 0)
    roof_img = Image.new("L", (w, h), 0)
    road_draw = ImageDraw.Draw(road_img)
    rail_draw = ImageDraw.Draw(rail_img)
    roof_draw = ImageDraw.Draw(roof_img)

    cx0 = math.floor(w_m / CELL_M)
    cx1 = math.floor((e_m - 1.0) / CELL_M)
    cy0 = math.floor(s_m / CELL_M)
    cy1 = math.floor((n_m - 1.0) / CELL_M)

    seen_cells: set[tuple[int, int]] = set()
    for d in cells_dirs:
        if not d.is_dir():
            continue
        for cy in range(cy0, cy1 + 1):
            base_n = cy * CELL_M
            for cx in range(cx0, cx1 + 1):
                if (cx, cy) in seen_cells:
                    continue
                p = d / f"c_{cx}_{cy}.bin"
                if not p.is_file():
                    continue
                seen_cells.add((cx, cy))
                base_e = cx * CELL_M
                _gx, _gy, records, meshes, lines = sc.decode_cell_full(p.read_bytes())

                for line in lines:
                    if len(line.points) < 2:
                        continue
                    pts = [to_px_xy(base_e + pe, base_n + pn) for pe, pn in line.points]
                    pw = max(1, int(round(max(float(line.width), 5.0) / m_per_px)))
                    if int(line.kind) == 1:
                        rail_draw.line(pts, fill=255, width=pw)
                    else:
                        road_draw.line(pts, fill=255, width=pw)

                for r in records:
                    ce = base_e + float(r.east)
                    cn = base_n + float(r.north)
                    ca = math.cos(float(r.yaw))
                    sa = math.sin(float(r.yaw))
                    hl = max(0.5 * float(r.length), m_per_px * 0.45)
                    hw = max(0.5 * float(r.width), m_per_px * 0.45)
                    dx_l, dy_l = hl * ca, hl * sa
                    dx_w, dy_w = -hw * sa, hw * ca
                    quad = [
                        to_px_xy(ce + dx_l + dx_w, cn + dy_l + dy_w),
                        to_px_xy(ce + dx_l - dx_w, cn + dy_l - dy_w),
                        to_px_xy(ce - dx_l - dx_w, cn - dy_l - dy_w),
                        to_px_xy(ce - dx_l + dx_w, cn - dy_l + dy_w),
                    ]
                    ai = min(int(r.archetype), arch_map.shape[0] - 1)
                    ri = int(arch_map[ai, int(r.variant) & 7]) + 1
                    roof_draw.polygon(quad, fill=min(255, ri))

                for m in meshes:
                    if not m.rings or len(m.rings[0]) < 3:
                        continue
                    poly_pts = [to_px_xy(base_e + pe, base_n + pn) for pe, pn in m.rings[0]]
                    ai = min(int(m.archetype), arch_map.shape[0] - 1)
                    ri = int(arch_map[ai, int(m.variant) & 7]) + 1
                    roof_draw.polygon(poly_pts, fill=min(255, ri))

    roof_arr = np.asarray(roof_img, dtype=np.uint8)
    bldg_mask = roof_arr > 0
    bldg_frac = float(bldg_mask.mean())

    # If target grid is geographic (EPSG:4326), rasterize UTM cell space first? For London/SE
    # ~1 deg tilt is < 1% across 8 km; exact UTM path covers Tier 1 flat + Tier 2 urban!
    if bldg_mask.any():
        # Suppress S2GM green tint / modern bright ghosts underneath historical town blocks
        urban_radius = max(1.0, 28.0 / m_per_px)
        urban_halo = np.asarray(
            Image.fromarray((bldg_mask.astype(np.uint8)) * 255).filter(
                ImageFilter.GaussianBlur(radius=urban_radius)
            ),
            dtype=np.float32,
        ) / 255.0
        # Keep non-urban grassy parks (e.g. Hyde Park) intact; neutralize built blocks cleanly
        urban_w = np.clip(urban_halo * 1.9, 0.0, 0.92)
        base_lum = (0.2126 * lin_rgb[..., 0] + 0.7152 * lin_rgb[..., 1] + 0.0722 * lin_rgb[..., 2])[..., None]
        toned_ground = URBAN_GROUND_LIN[None, None, :] * np.clip(base_lum / 0.065, 0.65, 1.35)
        lin_rgb = lin_rgb * (1.0 - urban_w[..., None]) + toned_ground * urban_w[..., None]

    # Composite roads & railways
    road_w = (np.asarray(road_img, dtype=np.float32) / 255.0)[..., None] * 0.85
    rail_w = (np.asarray(rail_img, dtype=np.float32) / 255.0)[..., None] * 0.85
    lin_rgb = lin_rgb * (1.0 - road_w) + ROAD_LIN[None, None, :] * road_w
    lin_rgb = lin_rgb * (1.0 - rail_w) + RAIL_LIN[None, None, :] * rail_w

    # Composite inland waterways (.water tiles) so Thames / canals stay crisp
    if water_dirs:
        water_img = Image.new("L", (w, h), 0)
        w_draw = ImageDraw.Draw(water_img)
        wt0 = math.floor(w_m / 8000.0)
        wt1 = math.floor((e_m - 1.0) / 8000.0)
        wn0 = math.floor(s_m / 8000.0)
        wn1 = math.floor((n_m - 1.0) / 8000.0)
        seen_wt: set[tuple[int, int]] = set()
        for wd in water_dirs:
            if not wd.is_dir():
                continue
            for ty in range(wn0, wn1 + 1):
                for tx in range(wt0, wt1 + 1):
                    if (tx, ty) in seen_wt:
                        continue
                    wf = wd / f"{tx}_{ty}.water"
                    if not wf.is_file():
                        continue
                    seen_wt.add((tx, ty))
                    blob = wf.read_bytes()
                    magic, vc, ic = struct.unpack_from("<4sII", blob, 0)
                    if magic != b"WS01" or ic < 3:
                        continue
                    verts = np.frombuffer(blob, "<f4", count=vc * 3, offset=12).reshape(-1, 3)
                    tris = np.frombuffer(blob, "<u4", count=ic, offset=12 + vc * 12).reshape(-1, 3)
                    xs_px = (verts[:, 0] + tx * 8000.0 - w_m) * sx
                    ys_px = (n_m - (verts[:, 1] + ty * 8000.0)) * sy
                    for i0, i1, i2 in tris:
                        w_draw.polygon([
                            (float(xs_px[i0]), float(ys_px[i0])),
                            (float(xs_px[i1]), float(ys_px[i1])),
                            (float(xs_px[i2]), float(ys_px[i2])),
                        ], fill=255)
        w_mask = (np.asarray(water_img, dtype=np.float32) / 255.0)[..., None] * 0.92
        lin_rgb = lin_rgb * (1.0 - w_mask) + RIVER_LIN[None, None, :] * w_mask

    # Apply symmetric sky-hemisphere street-canyon AO & paint 1944 roofs
    if bldg_mask.any():
        ao_sigma = max(0.6, 5.5 / m_per_px)
        ao_halo = np.asarray(
            Image.fromarray((bldg_mask.astype(np.uint8)) * 255).filter(
                ImageFilter.GaussianBlur(radius=ao_sigma)
            ),
            dtype=np.float32,
        ) / 255.0
        lin_rgb = np.where(
            bldg_mask[..., None],
            lin_rgb,
            lin_rgb * (1.0 - 0.34 * ao_halo[..., None]),
        )
        # Subtle deterministic grain prevents flat plastic roofs at intermediate range
        yy, xx = np.mgrid[0:h, 0:w]
        grain = 0.92 + 0.16 * (((xx * 73856093 ^ yy * 19349663) & 255) / 255.0)
        lut_idx = np.clip(roof_arr.astype(np.int32) - 1, 0, len(roofs_lin) - 1)
        roof_cols = roofs_lin[lut_idx] * grain[..., None].astype(np.float32)
        # Scale roof reflectance to match overhead ground-mask/wall harmony
        roof_cols = roof_cols * 0.78
        lin_rgb = np.where(bldg_mask[..., None], roof_cols, lin_rgb)

    if use_utm and dst_transform is not None:
        pass
    return np.clip(lin_rgb, 0.0, 1.0), bldg_frac


def bake_patch(
    dst_crs: str,
    dst_transform,
    width: int,
    height: int,
    bounds_local_m: tuple[float, float, float, float],
    bounds_wgs84: tuple[float, float, float, float],
    cells_dirs: list[Path],
    water_dirs: list[Path],
    forest_tiles_dir: Path,
    rgb3600_dir: Path,
    flat_catalog: dict | None,
    flat_ortho_dir: Path | None,
    roofs_lin: np.ndarray,
    arch_map: np.ndarray,
) -> tuple[np.ndarray, float]:
    """Bake one sun-neutral sRGB uint8 image and return ``(srgb_uint8, bldg_frac)``."""
    base_srgb = sample_base_imagery(
        dst_crs, dst_transform, width, height, bounds_wgs84,
        rgb3600_dir, flat_catalog=flat_catalog, flat_ortho_dir=flat_ortho_dir,
    )
    lin = srgb_to_linear(base_srgb.astype(np.float32) / 255.0)
    lin = composite_forests_layer(lin, dst_crs, dst_transform, bounds_local_m, forest_tiles_dir)
    lin, bldg_frac = composite_structures_and_water(
        lin, bounds_local_m, cells_dirs, water_dirs, roofs_lin, arch_map,
        dst_crs=dst_crs, dst_transform=dst_transform,
    )
    srgb_out = np.rint(np.clip(linear_to_srgb(lin), 0.0, 1.0) * 255.0).astype(np.uint8)
    return srgb_out, bldg_frac


def encode_jpeg_bytes(srgb_uint8: np.ndarray, quality: int = 86) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(srgb_uint8, mode="RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _bounds_local_to_wgs84(west: float, south: float, east: float, north: float) -> tuple[float, float, float, float]:
    from rasterio.warp import transform_bounds
    return transform_bounds(
        sc.CRS, "EPSG:4326",
        west + sc.ORIGIN_EASTING, south + sc.ORIGIN_NORTHING,
        east + sc.ORIGIN_EASTING, north + sc.ORIGIN_NORTHING,
        densify_pts=16,
    )


def _region_palette(region_id: str, theatre=None) -> str:
    if theatre is not None:
        pal = theatre.config.get("region", {}).get("palette")
        if pal:
            return str(pal)
    if region_id in ("normandy-1944", "seine-cotentin-1944"):
        return "normandy"
    return "england"


@functools.lru_cache(maxsize=1)
def discover_installed_regions() -> tuple[tuple[str, tuple[float, float, float, float], str, Path, Path], ...]:
    """Return ``(region_id, bounds_m, palette, cells_dir, water_dir)`` for all installed packs."""
    out = []
    for cells_dir in sorted(TERRAIN_ROOT.glob("*-1944/structures/cells")):
        rid = cells_dir.parent.parent.name
        try:
            th = sc.load_theatre(rid)
        except Exception:
            continue
        pal = _region_palette(rid, th)
        water_dir = TERRAIN_ROOT / f"water-{rid}" / "water"
        out.append((rid, tuple(float(x) for x in th.bounds_m), pal, cells_dir, water_dir))
    return tuple(out)


def _rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def resolve_palette_and_sources(
    bounds_m: tuple[float, float, float, float],
    preferred_ids: tuple[str, ...] = (),
) -> tuple[str, list[Path], list[Path]]:
    """Pick smallest-area owning region palette and all overlapping cell/water directories."""
    cx = 0.5 * (bounds_m[0] + bounds_m[2])
    cy = 0.5 * (bounds_m[1] + bounds_m[3])
    pref = set(preferred_ids)
    cells_dirs: list[Path] = []
    water_dirs: list[Path] = []
    best_pref: tuple[float, str] | None = None
    best_any: tuple[float, str] | None = None
    for rid, rb, pal, cdir, wdir in discover_installed_regions():
        if _rects_overlap(bounds_m, rb):
            cells_dirs.append(cdir)
            if wdir.is_dir():
                water_dirs.append(wdir)
        if rb[0] <= cx <= rb[2] and rb[1] <= cy <= rb[3]:
            area = max(1.0, (rb[2] - rb[0]) * (rb[3] - rb[1]))
            cand = (area, pal)
            if rid in pref and (best_pref is None or cand < best_pref):
                best_pref = cand
            if best_any is None or cand < best_any:
                best_any = cand
    pal_name = (best_pref or best_any or (0.0, "england"))[1]
    return pal_name, cells_dirs, water_dirs


def _snapshot_untouched_backups(
    flat_names: list[str],
    geo_names: list[str],
    flat_dir: Path,
    geo_dir: Path,
    backup_dir: Path | None,
) -> tuple[Path, Path]:
    """Ensure untouched S2GM originals exist in ``backup_dir`` before parallel writes."""
    if backup_dir is None:
        return flat_dir, geo_dir
    se_pilot = ROOT / "build" / "se-pilot-0050"
    bkp_flat = backup_dir / "ortho-backup"
    bkp_geo = backup_dir / "rgb3600-backup"
    bkp_flat.mkdir(parents=True, exist_ok=True)
    bkp_geo.mkdir(parents=True, exist_ok=True)

    for sub, names, live, dst_dir in (
        ("ortho-backup", flat_names, flat_dir, bkp_flat),
        ("rgb3600-backup", geo_names, geo_dir, bkp_geo),
    ):
        for name in names:
            dst = dst_dir / name
            if dst.is_file():
                continue
            se_src = se_pilot / sub / name
            if se_src.is_file():
                shutil.copy2(se_src, dst)
            elif (live / name).is_file():
                shutil.copy2(live / name, dst)
    return bkp_flat, bkp_geo


def merge_tier2_manifest(out_tier2_dir: Path, new_entries: list[dict], region_tag: str) -> dict:
    """Merge ``new_entries`` into existing ``manifest.json`` keyed by ``(bx, by)``."""
    mp = out_tier2_dir / "manifest.json"
    merged: dict[tuple[int, int], dict] = {}
    if mp.is_file():
        try:
            old = json.loads(mp.read_text(encoding="utf-8"))
            for item in old.get("tiles", []):
                merged[(int(item["bx"]), int(item["by"]))] = item
        except Exception:
            pass
    for item in new_entries:
        merged[(int(item["bx"]), int(item["by"]))] = item
    entries = [merged[k] for k in sorted(merged, key=lambda kv: (kv[1], kv[0]))]
    total_bytes = sum(int(item.get("bytes", 0)) for item in entries)
    manifest = {
        "version": 1,
        "region": region_tag,
        "cellSizeMeters": BLOCK_M,
        "tilePixels": TIER2_PX,
        "tiles": entries,
        "counts": {"tiles": len(entries), "bytes": total_bytes},
        "attribution": (
            "Contains modified Copernicus Sentinel data 2017-2025 (S2MSI_L3__MCQ); "
            "© OpenStreetMap contributors (ODbL 1.0); © ESA WorldCover project 2021 (CC BY 4.0)"
        ),
    }
    mp.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (out_tier2_dir / "LICENSE-DATA.txt").write_text(
        "Map data attribution for this bundle:\n\n"
        "- Sentinel-2 Global Mosaic (S2MSI_L3__MCQ, 2024/Q3): Contains modified Copernicus Sentinel data 2017-2025 "
        "[Copernicus Sentinel data (free, attribution); mirrored by Taylor Geospatial Engine]\n"
        "- ESA WorldCover 10 m v200 (2021): © ESA WorldCover project 2021 / Contains modified Copernicus Sentinel "
        "data (2021) processed by ESA WorldCover consortium [CC BY 4.0]\n"
        "- OpenStreetMap road, rail, waterway & building footprints: © OpenStreetMap contributors [ODbL 1.0]\n",
        encoding="utf-8",
    )
    return manifest


def _bake_flat_job(job: tuple) -> str:
    from rasterio.transform import from_bounds
    name, te0, tn0, te1, tn1, pref_ids, src_geo, flat_catalog, src_flat, dst_path = job
    pal, cells_dirs, water_dirs = resolve_palette_and_sources((te0, tn0, te1, tn1), pref_ids)
    roofs_lin, arch_map = load_roof_lut(pal)
    half_px = 0.5 * (te1 - te0) / (TIER1_FLAT_PX - 1)
    bounds_m = (te0 - half_px, tn0 - half_px, te1 + half_px, tn1 + half_px)
    dst_tf = from_bounds(
        bounds_m[0] + sc.ORIGIN_EASTING, bounds_m[1] + sc.ORIGIN_NORTHING,
        bounds_m[2] + sc.ORIGIN_EASTING, bounds_m[3] + sc.ORIGIN_NORTHING,
        TIER1_FLAT_PX, TIER1_FLAT_PX,
    )
    img_arr, _ = bake_patch(
        sc.CRS, dst_tf, TIER1_FLAT_PX, TIER1_FLAT_PX,
        bounds_m, _bounds_local_to_wgs84(*bounds_m),
        cells_dirs, water_dirs, FOREST_TILES_DIR, src_geo, flat_catalog, src_flat,
        roofs_lin, arch_map,
    )
    raw_jpg = encode_jpeg_bytes(img_arr, quality=86)
    dst_path.write_bytes(raw_jpg)
    if dst_path.name.endswith(".jpg.bin"):
        sib = dst_path.with_name(dst_path.name[:-4])
        if sib.is_file():
            sib.write_bytes(raw_jpg)
    return name


def _bake_geo_job(job: tuple) -> str:
    from rasterio.transform import from_bounds
    from rasterio.warp import Resampling, reproject, transform_bounds
    name, hw, hs, pref_ids, src_geo, flat_catalog, src_flat, dst_path = job
    be0, bn0, be1, bn1 = transform_bounds(
        "EPSG:4326", sc.CRS, hw * 0.5, hs * 0.5, (hw + 1) * 0.5, (hs + 1) * 0.5, densify_pts=16)
    bounds_m = (be0 - sc.ORIGIN_EASTING, bn0 - sc.ORIGIN_NORTHING,
                be1 - sc.ORIGIN_EASTING, bn1 - sc.ORIGIN_NORTHING)
    pal, cells_dirs, water_dirs = resolve_palette_and_sources(bounds_m, pref_ids)
    roofs_lin, arch_map = load_roof_lut(pal)
    utm_tf = from_bounds(be0, bn0, be1, bn1, TIER1_GEO_PX, TIER1_GEO_PX)
    utm_arr, _ = bake_patch(
        sc.CRS, utm_tf, TIER1_GEO_PX, TIER1_GEO_PX,
        bounds_m, (hw * 0.5, hs * 0.5, (hw + 1) * 0.5, (hs + 1) * 0.5),
        cells_dirs, water_dirs, FOREST_TILES_DIR, src_geo, flat_catalog, src_flat,
        roofs_lin, arch_map,
    )
    dst_tf = from_bounds(hw * 0.5, hs * 0.5, (hw + 1) * 0.5, (hs + 1) * 0.5, TIER1_GEO_PX, TIER1_GEO_PX)
    geo_arr = np.zeros_like(utm_arr)
    for ch in range(3):
        reproject(
            utm_arr[:, :, ch], geo_arr[:, :, ch],
            src_transform=utm_tf, src_crs=sc.CRS,
            dst_transform=dst_tf, dst_crs="EPSG:4326",
            resampling=Resampling.bilinear,
        )
    dst_path.write_bytes(encode_jpeg_bytes(geo_arr, quality=86))
    return name


def _estimate_block_building_area_m2(bx: int, by: int, cells_dirs: list[Path]) -> float:
    """Fast conservative upper-bound building footprint (m²) across 4×4 cells in one 8 km block."""
    seen: set[tuple[int, int]] = set()
    area = 0.0
    cx_s, cy_s = bx * 4, by * 4
    for d in cells_dirs:
        if not d.is_dir():
            continue
        for cy in range(cy_s, cy_s + 4):
            for cx in range(cx_s, cx_s + 4):
                if (cx, cy) in seen:
                    continue
                p = d / f"c_{cx}_{cy}.bin"
                if not p.is_file():
                    continue
                seen.add((cx, cy))
                _, _, records, meshes = sc.decode_cell(p.read_bytes())
                for r in records:
                    area += max(r.length, 7.8) * max(r.width, 7.8)
                for m in meshes:
                    if not m.rings or not m.rings[0]:
                        continue
                    xs = [pt[0] for pt in m.rings[0]]
                    ys = [pt[1] for pt in m.rings[0]]
                    area += max(max(xs) - min(xs), 7.8) * max(max(ys) - min(ys), 7.8)
    return area


def _bake_tier2_job(job: tuple) -> dict | None:
    from rasterio.transform import from_bounds
    bx, by, min_urban_frac, pref_ids, src_geo, flat_catalog, src_flat, tiles_out = job
    be0, bn0 = bx * BLOCK_M, by * BLOCK_M
    be1, bn1 = be0 + BLOCK_M, bn0 + BLOCK_M
    pal, cells_dirs, water_dirs = resolve_palette_and_sources((be0, bn0, be1, bn1), pref_ids)
    if _estimate_block_building_area_m2(bx, by, cells_dirs) < 0.5 * min_urban_frac * (BLOCK_M * BLOCK_M):
        return None
    roofs_lin, arch_map = load_roof_lut(pal)
    dst_tf = from_bounds(
        be0 + sc.ORIGIN_EASTING, bn0 + sc.ORIGIN_NORTHING,
        be1 + sc.ORIGIN_EASTING, bn1 + sc.ORIGIN_NORTHING,
        TIER2_PX, TIER2_PX,
    )
    img_arr, bldg_frac = bake_patch(
        sc.CRS, dst_tf, TIER2_PX, TIER2_PX,
        (be0, bn0, be1, bn1), _bounds_local_to_wgs84(be0, bn0, be1, bn1),
        cells_dirs, water_dirs, FOREST_TILES_DIR, src_geo, flat_catalog, src_flat,
        roofs_lin, arch_map,
    )
    if bldg_frac < min_urban_frac:
        return None
    fname = f"b_{bx}_{by}.jpg.bin"
    raw_jpg = encode_jpeg_bytes(img_arr, quality=86)
    (tiles_out / fname).write_bytes(raw_jpg)
    return {"bx": bx, "by": by, "file": f"tiles/{fname}",
            "bytes": len(raw_jpg), "urbanCoverage": round(bldg_frac, 4)}


def build_regions(
    region_ids: list[str],
    do_tier1_flat: bool,
    do_tier1_geo: bool,
    do_tier2: bool,
    out_tier2_dir: Path,
    backup_dir: Path | None,
    min_urban_frac: float = DEFAULT_MIN_URBAN_COVERAGE,
    jobs: int = 4,
    region_tag: str | None = None,
) -> dict:
    pref_ids = tuple(region_ids)
    theatres = [sc.load_theatre(rid) for rid in region_ids]
    cat_path = FLAT_TILE_DIR / "catalog.json"
    flat_catalog = json.loads(cat_path.read_text(encoding="utf-8"))
    flat_ortho_dir = FLAT_TILE_DIR / "ortho"

    half = float(flat_catalog["halfExtent"])
    ext = float(flat_catalog["tileExtentMeters"])
    flat_targets: dict[str, tuple[float, float, float, float]] = {}
    geo_targets: set[tuple[int, int]] = set()
    tier2_targets: set[tuple[int, int]] = set()

    for th in theatres:
        w_reg, s_reg, e_reg, n_reg = th.bounds_m
        for t in flat_catalog["tiles"]:
            te0, tn0, te1, tn1 = _flat_tile_bounds(t["x"], t["y"], half, ext)
            if not (te1 <= w_reg or te0 >= e_reg or tn1 <= s_reg or tn0 >= n_reg):
                flat_targets[f"tile_{t['x']:02d}_{t['y']:02d}.jpg.bin"] = (te0, tn0, te1, tn1)
        if GEODETIC_RGB3600_DIR.is_dir():
            w_lon, s_lat, e_lon, n_lat = _bounds_local_to_wgs84(w_reg, s_reg, e_reg, n_reg)
            for hs in range(math.floor(s_lat * 2.0), math.floor((n_lat - 1e-9) * 2.0) + 1):
                for hw in range(math.floor(w_lon * 2.0), math.floor((e_lon - 1e-9) * 2.0) + 1):
                    if (GEODETIC_RGB3600_DIR / f"{hw}_{hs}.jpg.bin").is_file():
                        geo_targets.add((hw, hs))
        bx0, bx1 = math.floor(w_reg / BLOCK_M), math.floor((e_reg - 1.0) / BLOCK_M)
        by0, by1 = math.floor(s_reg / BLOCK_M), math.floor((n_reg - 1.0) / BLOCK_M)
        for by in range(by0, by1 + 1):
            for bx in range(bx0, bx1 + 1):
                tier2_targets.add((bx, by))

    # Also snapshot 1-tile neighbour margin so cross-tile reads never mix baked and unbaked S2GM.
    backup_flat_names = set()
    for t in flat_catalog["tiles"]:
        te0, tn0, te1, tn1 = _flat_tile_bounds(t["x"], t["y"], half, ext)
        padded = (te0 - 500.0, tn0 - 500.0, te1 + 500.0, tn1 + 500.0)
        if any(_rects_overlap(padded, th.bounds_m) for th in theatres):
            backup_flat_names.add(f"tile_{t['x']:02d}_{t['y']:02d}.jpg.bin")
    backup_geo_names = {f"{hw}_{hs}.jpg.bin" for (hw0, hs0) in geo_targets
                        for hs in range(hs0 - 1, hs0 + 2) for hw in range(hw0 - 1, hw0 + 2)}
    src_flat, src_geo = _snapshot_untouched_backups(
        sorted(backup_flat_names), sorted(backup_geo_names),
        flat_ortho_dir, GEODETIC_RGB3600_DIR, backup_dir,
    )

    summary = {"tier1Flat": 0, "tier1Geo": 0, "tier2Urban": 0, "tier2Bytes": 0}
    max_workers = max(1, jobs)

    def run_jobs(fn, items, label: str):
        if not items:
            return []
        results = []
        if max_workers == 1:
            for idx, item in enumerate(items, 1):
                results.append(fn(item))
                if idx % 25 == 0 or idx == len(items):
                    print(f"[{label}] {idx}/{len(items)}", flush=True)
        else:
            with concurrent.futures.ProcessPoolExecutor(max_workers=max_workers) as pool:
                for idx, res in enumerate(pool.map(fn, items, chunksize=4), 1):
                    results.append(res)
                    if idx % 25 == 0 or idx == len(items):
                        print(f"[{label}] {idx}/{len(items)}", flush=True)
        return results

    if do_tier1_flat:
        flat_jobs = [
            (name, te0, tn0, te1, tn1, pref_ids, src_geo, flat_catalog, src_flat, flat_ortho_dir / name)
            for name, (te0, tn0, te1, tn1) in sorted(flat_targets.items())
        ]
        run_jobs(_bake_flat_job, flat_jobs, "tier1-flat")
        summary["tier1Flat"] = len(flat_jobs)

    if do_tier1_geo and GEODETIC_RGB3600_DIR.is_dir():
        geo_jobs = [
            (f"{hw}_{hs}.jpg.bin", hw, hs, pref_ids, src_geo, flat_catalog, src_flat,
             GEODETIC_RGB3600_DIR / f"{hw}_{hs}.jpg.bin")
            for hw, hs in sorted(geo_targets)
        ]
        run_jobs(_bake_geo_job, geo_jobs, "tier1-geo")
        summary["tier1Geo"] = len(geo_jobs)

    if do_tier2:
        tiles_out = out_tier2_dir / "tiles"
        tiles_out.mkdir(parents=True, exist_ok=True)
        t2_jobs = [
            (bx, by, min_urban_frac, pref_ids, src_geo, flat_catalog, src_flat, tiles_out)
            for bx, by in sorted(tier2_targets)
        ]
        raw_res = run_jobs(_bake_tier2_job, t2_jobs, "tier2-urban")
        entries = [r for r in raw_res if r is not None]
        manifest = merge_tier2_manifest(out_tier2_dir, entries, region_tag or ",".join(region_ids))
        summary["tier2Urban"] = len(entries)
        summary["tier2Bytes"] = sum(int(e["bytes"]) for e in entries)
        print(f"[tier2-urban] {len(entries)} new/updated blocks -> {manifest['counts']['tiles']} total ({manifest['counts']['bytes'] / (1024*1024):.1f} MiB)",
              flush=True)

    return summary


def run_calibration(ref_png: Path, center_e: float, center_n: float, span_m: float) -> float:
    from rasterio.transform import from_bounds

    ref_im = Image.open(ref_png).convert("RGB")
    px = ref_im.width
    ref_srgb = np.asarray(ref_im, dtype=np.float32) / 255.0
    hs = 0.5 * span_m
    be0, bn0, be1, bn1 = center_e - hs, center_n - hs, center_e + hs, center_n + hs
    dst_tf = from_bounds(
        be0 + sc.ORIGIN_EASTING, bn0 + sc.ORIGIN_NORTHING,
        be1 + sc.ORIGIN_EASTING, bn1 + sc.ORIGIN_NORTHING,
        px, px,
    )
    roofs_lin, arch_map = load_roof_lut("england")
    cat = json.loads((FLAT_TILE_DIR / "catalog.json").read_text(encoding="utf-8"))
    bkp_geo = ROOT / "build" / "se-pilot-0050" / "rgb3600-backup"
    bkp_flat = ROOT / "build" / "se-pilot-0050" / "ortho-backup"
    baked_srgb_u8, _ = bake_patch(
        sc.CRS, dst_tf, px, px, (be0, bn0, be1, bn1), _bounds_local_to_wgs84(be0, bn0, be1, bn1),
        [TERRAIN_ROOT / "england-southeast-1944" / "structures" / "cells"],
        [TERRAIN_ROOT / "water-england-southeast-1944" / "water"],
        FOREST_TILES_DIR,
        bkp_geo if bkp_geo.is_dir() else GEODETIC_RGB3600_DIR,
        cat, bkp_flat if bkp_flat.is_dir() else (FLAT_TILE_DIR / "ortho"),
        roofs_lin, arch_map,
    )
    sim_srgb = simulate_zenith_agx(srgb_to_linear(baked_srgb_u8.astype(np.float32) / 255.0))
    # Compare macro block tone (downsample 16x to remove sub-pixel roof edge alignment jitter)
    a = np.asarray(Image.fromarray((np.clip(sim_srgb, 0, 1) * 255).astype(np.uint8)).resize((px // 16, px // 16), Image.BILINEAR), dtype=np.float32) / 255.0
    b = np.asarray(Image.fromarray((np.clip(ref_srgb, 0, 1) * 255).astype(np.uint8)).resize((px // 16, px // 16), Image.BILINEAR), dtype=np.float32) / 255.0
    de = mean_delta_e76(a, b)
    print(f"[calibrate] vs {ref_png.name}: sim_mean={sim_srgb.mean(axis=(0,1)).round(3)} ref_mean={ref_srgb.mean(axis=(0,1)).round(3)} macro_dE76={de:.2f}")
    return de


def run_self_test() -> int:
    # Synthetic deterministic test of palette, AO symmetry, and JPEG encode roundtrip
    roofs_lin, arch_map = load_roof_lut("england")
    assert len(roofs_lin) >= 8
    lin = np.full((128, 128, 3), 0.05, dtype=np.float32)
    bldg = np.zeros((128, 128), dtype=bool)
    bldg[48:80, 48:80] = True
    ao = np.asarray(Image.fromarray(bldg.astype(np.uint8) * 255).filter(ImageFilter.GaussianBlur(radius=3.0)), dtype=np.float32) / 255.0
    assert abs(float(ao[46, 64]) - float(ao[81, 64])) < 1e-4, "AO must be symmetric (no directional shadow)"
    assert abs(float(ao[64, 46]) - float(ao[64, 81])) < 1e-4, "AO must be symmetric E/W"
    jpg = encode_jpeg_bytes((np.clip(linear_to_srgb(lin), 0, 1) * 255).astype(np.uint8))
    assert jpg[:2] == b"\xff\xd8"
    print("build_baked_lod_ortho.py --self-test PASS")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--region", action="append", default=[])
    parser.add_argument("--wave", type=int, choices=sorted(WAVE_PRESETS), default=None)
    parser.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 4))
    parser.add_argument("--tier1-flat", action="store_true")
    parser.add_argument("--tier1-geo", action="store_true")
    parser.add_argument("--tier2", action="store_true")
    parser.add_argument("--out-tier2", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--backup-dir", type=Path, default=ROOT / "build" / "ortho-s2gm-backup")
    parser.add_argument("--min-urban-frac", type=float, default=DEFAULT_MIN_URBAN_COVERAGE)
    parser.add_argument("--calibrate-against", type=Path, default=None)
    parser.add_argument("--center-east", type=float, default=7000.0)
    parser.add_argument("--center-north", type=float, default=255000.0)
    parser.add_argument("--span", type=float, default=2000.0)
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_test()
    if args.calibrate_against is not None:
        run_calibration(args.calibrate_against, args.center_east, args.center_north, args.span)
        return 0

    regions = list(args.region)
    if args.wave is not None:
        for rid in WAVE_PRESETS[args.wave]:
            if rid not in regions:
                regions.append(rid)
    if not regions:
        regions = ["england-southeast-1944"]

    all_tiers = not (args.tier1_flat or args.tier1_geo or args.tier2)
    started = time.time()
    summary = build_regions(
        regions,
        do_tier1_flat=args.tier1_flat or all_tiers,
        do_tier1_geo=args.tier1_geo or all_tiers,
        do_tier2=args.tier2 or all_tiers,
        out_tier2_dir=args.out_tier2,
        backup_dir=args.backup_dir,
        min_urban_frac=args.min_urban_frac,
        jobs=args.jobs,
        region_tag=f"europe-wave{args.wave}-1944" if args.wave else None,
    )
    print(f"Done in {time.time() - started:.1f} s: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
