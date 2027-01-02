#!/usr/bin/env python3
"""Build ESA WorldCover 10 m v200 ISF1 forest bundles for regional scenery zones.

Reuses ``pack_isf1_tile`` from ``tools/build_solomons_forests.py`` and downloads/caches
open ESA WorldCover 10 m v200 GeoTIFFs (CC BY 4.0) via ``tools/mapgen/fetch_canopy_sources.py``.
Outputs git-ignored local packs under ``<terrain-root>/<zone-id>/forests/``.

Usage:
    python3 tools/build_zone_forests.py --all --cache ~/.cache/iron-skies/worldcover \
        --terrain-root /path/to/iron-skies/game/assets/terrain
    python3 tools/build_zone_forests.py --zone singapore-1942 --cache ~/.cache/iron-skies/worldcover
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject, transform_bounds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_solomons_forests as bsf  # noqa: E402
import fetch_canopy_sources as fcs  # noqa: E402

CONFIG_PATH = ROOT / "theatres" / "pacific-1942" / "forest_zones.json"
TILE_M = bsf.TILE_M
CELL_M = bsf.CELL_M
MASK_SIDE = bsf.MASK_SIDE


def load_zones(config_path: Path = CONFIG_PATH) -> list[dict]:
    doc = json.loads(config_path.read_text(encoding="utf-8"))
    return list(doc["zones"])


def build_zone(zone: dict, cache_dir: Path, terrain_root: Path, workers: int) -> dict:
    started = time.monotonic()
    zid = zone["id"]
    crs = CRS.from_string(zone["crs"])
    origin_e = float(zone["origin_e"])
    origin_n = float(zone["origin_n"])
    half_extent = float(zone["half_extent_m"])
    bounds_wgs84 = tuple(float(v) for v in zone["bounds_wgs84"])
    include_shrub = bool(zone.get("include_shrub", False))
    output = terrain_root / zid / "forests"
    tiles_dir = output / "tiles"
    tiles_dir.mkdir(parents=True, exist_ok=True)

    tags = fcs.worldcover_tiles_for_bbox(*bounds_wgs84)
    print(f"[{zid}] WorldCover tags={tags} shrub={include_shrub}", flush=True)
    cache_dir.mkdir(parents=True, exist_ok=True)
    fcs.ensure_worldcover_tiles(tags, cache_dir)
    tifs = [fcs.tile_path(cache_dir, t) for t in tags if fcs.tile_path(cache_dir, t).is_file()]
    if not tifs:
        print(f"[{zid}] no WorldCover GeoTIFFs found; writing empty manifest", flush=True)

    tif_infos = []
    for tif in tifs:
        with rasterio.open(tif) as ds:
            b = transform_bounds(ds.crs, crs, *ds.bounds)
            tif_infos.append((tif, b))

    tx_min = math.floor(-half_extent / TILE_M)
    tx_max = math.ceil(half_extent / TILE_M) - 1
    ty_min = math.floor(-half_extent / TILE_M)
    ty_max = math.ceil(half_extent / TILE_M) - 1
    all_tiles = [(tx, ty) for tx in range(tx_min, tx_max + 1) for ty in range(ty_min, ty_max + 1)]

    canopy_res = 1024 if half_extent <= 160000.0 else 2048
    canopy_cov = np.zeros((canopy_res, canopy_res), dtype=np.float32)

    def build_one(coord: tuple[int, int]):
        tx, ty = coord
        w = origin_e + tx * TILE_M
        s = origin_n + ty * TILE_M
        e = w + TILE_M
        n = s + TILE_M
        overlapping = [
            tif for tif, (bw, bs, be, bn) in tif_infos
            if not (be <= w or bw >= e or bn <= s or bs >= n)
        ]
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
                    dst_crs=crs,
                    src_nodata=0,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                )
                take = (dst == 0) & (tmp > 0)
                dst[take] = tmp[take]
        tree_mask = (dst == 10) | (dst == 20) if include_shrub else (dst == 10)
        mangrove_mask = dst == 95
        if not (tree_mask.any() or mangrove_mask.any()):
            return None
        gz_bytes, poly_count = bsf.pack_isf1_tile(tree_mask, mangrove_mask, tx, ty)
        fname = f"t_{tx}_{ty}.bin.gz"
        (tiles_dir / fname).write_bytes(gz_bytes)
        small = (tree_mask | mangrove_mask).astype(np.float32).reshape(25, 40, 25, 40).mean(axis=(1, 3))
        return (tx, ty, fname, len(gz_bytes), poly_count, small)

    # Remove stale tiles from any previous run so manifests stay exact.
    manifest_tiles = []
    total_polys = 0
    total_bytes = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(build_one, all_tiles):
            if res is None:
                continue
            tx, ty, fname, nbytes, npolys, small = res
            manifest_tiles.append({"x": tx, "y": ty, "file": fname, "bytes": nbytes, "polygons": npolys})
            total_polys += npolys
            total_bytes += nbytes
            x0 = int(round((tx * TILE_M + half_extent) / (2.0 * half_extent) * canopy_res))
            x1 = int(round(((tx + 1) * TILE_M + half_extent) / (2.0 * half_extent) * canopy_res))
            y0 = int(round((half_extent - (ty + 1) * TILE_M) / (2.0 * half_extent) * canopy_res))
            y1 = int(round((half_extent - ty * TILE_M) / (2.0 * half_extent) * canopy_res))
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
    cov_u8 = np.rint(np.clip(canopy_cov, 0.0, 1.0) * 255.0).astype(np.uint8)
    h_u8 = np.where(cov_u8 > 0, np.uint8(230), np.uint8(0))
    con_u8 = np.zeros_like(cov_u8)
    canopy_rgb = np.dstack((cov_u8, h_u8, con_u8))
    buf = io.BytesIO()
    Image.fromarray(canopy_rgb, "RGB").save(buf, format="PNG", optimize=True)
    (output / "canopy.png.bin").write_bytes(buf.getvalue())

    manifest = {
        "attribution": "© ESA WorldCover project 2021 (CC BY 4.0)",
        "canopyFile": "canopy.png.bin",
        "canopyRect": [-half_extent, -half_extent, 2.0 * half_extent, 2.0 * half_extent],
        "canopyResolution": canopy_res,
        "counts": {"polygons": total_polys, "tiles": len(manifest_tiles)},
        "crs": zone["crs"],
        "tileSizeMeters": TILE_M,
        "tiles": manifest_tiles,
        "tool": 2,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (output / "LICENSE-DATA.txt").write_text(
        "ESA WorldCover 10 m v200 (2021): © ESA WorldCover project 2021 / "
        "Contains modified Copernicus Sentinel data (2021) [CC BY 4.0]\n",
        encoding="utf-8",
    )
    elapsed = time.monotonic() - started
    print(
        f"[{zid}] built {len(manifest_tiles)} tiles, {total_polys} polys, "
        f"{total_bytes / 1_048_576:.2f} MiB in {elapsed:.1f} s -> {output}",
        flush=True,
    )
    return {"id": zid, "tiles": len(manifest_tiles), "polygons": total_polys, "bytes": total_bytes}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=CONFIG_PATH)
    parser.add_argument("--zone", help="Single zone id to build")
    parser.add_argument("--all", action="store_true", help="Build every zone in forest_zones.json")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "iron-skies" / "worldcover")
    parser.add_argument("--terrain-root", type=Path, default=ROOT / "game" / "assets" / "terrain")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    zones = load_zones(args.config)
    if args.zone:
        selected = [z for z in zones if z["id"] == args.zone]
        if not selected:
            raise SystemExit(f"Unknown zone '{args.zone}'")
    elif args.all:
        selected = zones
    else:
        raise SystemExit("Pass --zone <id> or --all")

    for zone in selected:
        build_zone(zone, args.cache, args.terrain_root, args.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
