#!/usr/bin/env python3
"""Build Solomon Islands ISF1 tropical rainforest tiles & canopy mask from ESA WorldCover 10 m v200.

Generates 16 km ISF1 tiles in EPSG:32757 local metres centered on Henderson Field
(615804.019, 8957654.151) using open ESA WorldCover 10 m v200 (CC BY 4.0) Tree Cover (10)
and Mangrove (95) classes, plus the far canopy mask (canopy.png.bin) and manifest.json.
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import math
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.features import shapes
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
import fetch_canopy_sources as fcs  # noqa: E402

TILE_M = 16000
CELL_M = 16
MASK_SIDE = TILE_M // CELL_M  # 1000
ORIGIN_E = 615804.019
ORIGIN_N = 8957654.151
HALF_EXTENT = 650000.0
CRS_57S = CRS.from_epsg(32757)
BOUNDS_WGS84 = (154.0, -12.0, 163.0, -5.0)
SWAMP_MAGIC = b"SWP1"


def pack_isf1_tile(
    tree_mask: np.ndarray,
    mangrove_mask: np.ndarray,
    tile_x: int,
    tile_y: int,
) -> tuple[bytes, int]:
    """Encode a 1000x1000 north-up boolean forest mask into an ISF1 gzipped tile."""
    # ForestTileData expects row 0 = south edge (y=0) up to row 999 = north edge (y=16000).
    cov_south_up = np.flipud(tree_mask | mangrove_mask)
    swamp_south_up = np.flipud(mangrove_mask)

    # Extract simplified vector polygons on a 4x coarser 64 m grid for fast, compact near-tree placement.
    coarse = cov_south_up.reshape(250, 4, 250, 4).any(axis=(1, 3)).astype(np.uint8)
    coarse_swamp = swamp_south_up.reshape(250, 4, 250, 4).any(axis=(1, 3))
    transform = from_origin(0.0, 0.0, 64.0, -64.0)

    polygons: list[tuple[bool, list[list[tuple[int, int]]]]] = []
    for geom, val in shapes(coarse, mask=coarse > 0, transform=transform):
        if val == 0 or geom.get("type") != "Polygon":
            continue
        rings_out: list[list[tuple[int, int]]] = []
        for ring in geom["coordinates"]:
            pts: list[tuple[int, int]] = []
            for x, y in ring:
                ix = max(0, min(TILE_M, int(round(x))))
                iy = max(0, min(TILE_M, int(round(y))))
                if not pts or pts[-1] != (ix, iy):
                    pts.append((ix, iy))
            if len(pts) >= 4 and len(pts) <= 65000:
                if pts[-1] != pts[0]:
                    pts.append(pts[0])
                rings_out.append(pts)
        if not rings_out:
            continue
        # Classify polygon as coastal mangrove swamp if its centroid lies in mangrove cover.
        outer = rings_out[0]
        cx = sum(p[0] for p in outer) // len(outer)
        cy = sum(p[1] for p in outer) // len(outer)
        is_swamp = bool(coarse_swamp[min(249, cy // 64), min(249, cx // 64)])
        polygons.append((is_swamp, rings_out))

    buf = io.BytesIO()
    buf.write(b"ISF1")
    buf.write(struct.pack("<i", len(polygons)))
    # Species weights (6 bytes): tropical broadleaves (ForestSpeciesCatalog remaps to TropicalPacific).
    weights = bytes([160, 95, 0, 0, 0, 0])
    for idx, (is_swamp, rings_out) in enumerate(polygons):
        buf.write(struct.pack("<IB", idx + 1, 0))  # osmId, leaf=0 (broadleaf)
        buf.write(weights)
        buf.write(struct.pack("<H", len(rings_out)))
        for r_idx, pts in enumerate(rings_out):
            buf.write(struct.pack("<BH", 0 if r_idx == 0 else 1, len(pts)))
            for px, py in pts:
                buf.write(struct.pack("<hh", px, py))

    # Coverage bitset (MSB-first per byte, row-major south-to-north).
    cov_bits = np.packbits(cov_south_up.ravel().astype(np.uint8), bitorder="big").tobytes()
    # Leaf cells (2 bits per cell, all 0 = broadleaf).
    leaf_bytes = bytes((MASK_SIDE * MASK_SIDE + 3) // 4)
    buf.write(struct.pack("<iii", MASK_SIDE, MASK_SIDE, len(cov_bits)))
    buf.write(cov_bits)
    buf.write(struct.pack("<i", len(leaf_bytes)))
    buf.write(leaf_bytes)

    # Optional SWP1 extension when mangroves are present.
    if swamp_south_up.any() and polygons:
        poly_flags = bytearray((len(polygons) + 7) // 8)
        for i, (is_swamp, _) in enumerate(polygons):
            if is_swamp:
                poly_flags[i >> 3] |= 1 << (i & 7)
        swamp_bits = np.packbits(swamp_south_up.ravel().astype(np.uint8), bitorder="big").tobytes()
        buf.write(SWAMP_MAGIC)
        buf.write(struct.pack("<ii", len(poly_flags), len(swamp_bits)))
        buf.write(poly_flags)
        buf.write(swamp_bits)

    return gzip.compress(buf.getvalue(), compresslevel=6, mtime=0), len(polygons)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True, help="ESA WorldCover tile cache dir")
    parser.add_argument("--output", type=Path, required=True, help="output forests/ dir")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    started = time.monotonic()
    tags = fcs.worldcover_tiles_for_bbox(*BOUNDS_WGS84)
    print(f"WorldCover tags for Solomons: {tags}", flush=True)
    args.cache.mkdir(parents=True, exist_ok=True)
    fcs.ensure_worldcover_tiles(tags, args.cache)
    tifs = [fcs.tile_path(args.cache, t) for t in tags if fcs.tile_path(args.cache, t).is_file()]
    print(f"Downloaded/cached {len(tifs)} WorldCover GeoTIFF(s)", flush=True)

    tiles_dir = args.output / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)

    # Determine tile grid covering [-HALF_EXTENT, +HALF_EXTENT]
    tx_min = math.floor(-HALF_EXTENT / TILE_M)
    tx_max = math.ceil(HALF_EXTENT / TILE_M) - 1
    ty_min = math.floor(-HALF_EXTENT / TILE_M)
    ty_max = math.ceil(HALF_EXTENT / TILE_M) - 1
    all_tiles = [(tx, ty) for tx in range(tx_min, tx_max + 1) for ty in range(ty_min, ty_max + 1)]

    # Pre-read GeoTIFF bounds in UTM 57S so sea-only tiles skip instantly.
    tif_infos = []
    for tif in tifs:
        with rasterio.open(tif) as ds:
            b = rasterio.warp.transform_bounds(ds.crs, CRS_57S, *ds.bounds)
            tif_infos.append((tif, b))

    canopy_res = 2048
    canopy_cov = np.zeros((canopy_res, canopy_res), dtype=np.float32)

    def build_one(coord: tuple[int, int]) -> tuple[int, int, str, int, int, np.ndarray | None] | None:
        tx, ty = coord
        w = ORIGIN_E + tx * TILE_M
        s = ORIGIN_N + ty * TILE_M
        e = w + TILE_M
        n = s + TILE_M
        overlapping = [tif for tif, (bw, bs, be, bn) in tif_infos if not (be <= w or bw >= e or bn <= s or bs >= n)]
        if not overlapping:
            return None
        dst = np.zeros((MASK_SIDE, MASK_SIDE), dtype=np.uint8)
        dst_transform = from_origin(w, n, CELL_M, CELL_M)
        for tif in overlapping:
            with rasterio.open(tif) as ds:
                tmp = np.zeros((MASK_SIDE, MASK_SIDE), dtype=np.uint8)
                reproject(
                    source=rasterio.band(ds, 1),
                    destination=tmp,
                    src_transform=ds.transform,
                    src_crs=ds.crs,
                    dst_transform=dst_transform,
                    dst_crs=CRS_57S,
                    src_nodata=0,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                )
                take = (dst == 0) & (tmp > 0)
                dst[take] = tmp[take]
        tree_mask = (dst == 10) | (dst == 20)
        mangrove_mask = dst == 95
        if not (tree_mask.any() or mangrove_mask.any()):
            return None
        gz_bytes, poly_count = pack_isf1_tile(tree_mask, mangrove_mask, tx, ty)
        fname = f"t_{tx}_{ty}.bin.gz"
        (tiles_dir / fname).write_bytes(gz_bytes)
        # Downsample coverage to 32x32 for fast canopy mosaic accumulation.
        small = (tree_mask | mangrove_mask).astype(np.float32).reshape(25, 40, 25, 40).mean(axis=(1, 3))
        return (tx, ty, fname, len(gz_bytes), poly_count, small)

    manifest_tiles = []
    total_polys = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for res in pool.map(build_one, all_tiles):
            if res is None:
                continue
            tx, ty, fname, nbytes, npolys, small = res
            manifest_tiles.append({"x": tx, "y": ty, "file": fname, "bytes": nbytes, "polygons": npolys})
            total_polys += npolys
            # Blit tile coverage into north-up canopy_cov ([-HALF_EXTENT..+HALF_EXTENT])
            x0 = int(round((tx * TILE_M + HALF_EXTENT) / (2.0 * HALF_EXTENT) * canopy_res))
            x1 = int(round(((tx + 1) * TILE_M + HALF_EXTENT) / (2.0 * HALF_EXTENT) * canopy_res))
            y0 = int(round((HALF_EXTENT - (ty + 1) * TILE_M) / (2.0 * HALF_EXTENT) * canopy_res))
            y1 = int(round((HALF_EXTENT - ty * TILE_M) / (2.0 * HALF_EXTENT) * canopy_res))
            cx0, cx1 = max(0, x0), min(canopy_res, x1)
            cy0, cy1 = max(0, y0), min(canopy_res, y1)
            if cx1 > cx0 and cy1 > cy0 and small is not None:
                resized = np.asarray(
                    Image.fromarray((small * 255.0).astype(np.uint8), "L").resize(
                        (max(1, x1 - x0), max(1, y1 - y0)), Image.Resampling.BILINEAR
                    ),
                    dtype=np.float32,
                ) / 255.0
                sx0, sy0 = cx0 - x0, cy0 - y0
                canopy_cov[cy0:cy1, cx0:cx1] = np.maximum(
                    canopy_cov[cy0:cy1, cx0:cx1],
                    resized[sy0:sy0 + (cy1 - cy0), sx0:sx0 + (cx1 - cx0)],
                )

    manifest_tiles.sort(key=lambda t: (t["x"], t["y"]))
    # Write canopy.png.bin: R = coverage, G = canopy height (~24 m normalized / 25 m), B = conifer share (0)
    cov_u8 = np.rint(np.clip(canopy_cov, 0.0, 1.0) * 255.0).astype(np.uint8)
    h_u8 = np.where(cov_u8 > 0, np.uint8(230), np.uint8(0))
    con_u8 = np.zeros_like(cov_u8)
    canopy_rgb = np.dstack((cov_u8, h_u8, con_u8))
    buf = io.BytesIO()
    Image.fromarray(canopy_rgb, "RGB").save(buf, format="PNG", optimize=True)
    (args.output / "canopy.png.bin").write_bytes(buf.getvalue())

    manifest = {
        "attribution": "© ESA WorldCover project 2021 (CC BY 4.0)",
        "canopyFile": "canopy.png.bin",
        "canopyRect": [-HALF_EXTENT, -HALF_EXTENT, 2.0 * HALF_EXTENT, 2.0 * HALF_EXTENT],
        "canopyResolution": canopy_res,
        "counts": {"polygons": total_polys, "tiles": len(manifest_tiles)},
        "tileSizeMeters": TILE_M,
        "tiles": manifest_tiles,
        "tool": 2,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (args.output / "LICENSE-DATA.txt").write_text(
        "ESA WorldCover 10 m v200 (2021): © ESA WorldCover project 2021 / "
        "Contains modified Copernicus Sentinel data (2021) [CC BY 4.0]\n",
        encoding="utf-8",
    )
    print(f"Solomons forests built: {len(manifest_tiles)} tiles, {total_polys} polygons in {time.monotonic() - started:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
