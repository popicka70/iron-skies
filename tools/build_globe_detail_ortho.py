#!/usr/bin/env python3
"""Build optional 0.5° geodetic detail ortho pages (3,600 px/deg, ~31 m N-S).

Uses the same Copernicus Sentinel-2 quarterly cloudless mosaic (S2MSI_L3__MCQ,
2024/Q3) as ``build_globe_terrain.py`` and ``ortho_s2gm.py`` (no new dataset or
licence). Writes 1800x1800 JPEG pages into ``<out>/rgb3600/<w2>_<s2>.jpg.bin``
where ``w2 = floor(lon * 2)`` and ``s2 = floor(lat * 2)``.

The globe runtime (``GeodeticImagery``) stitches the nearest 2x2 half-degree
window (1 deg x 1 deg = 3600x3600 px) when pages are present, feathering absent
pages back to ``rgb900``. When no pages are installed, the tier stays off.

Usage:
    python3 tools/build_globe_detail_ortho.py --bounds 29.5 45.5 31.5 47.5 \
        --out ~/.cache/iron-skies/agy-forests/europe-geodetic-detail-1944 \
        --workers 4
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import Affine, from_origin
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import Window, from_bounds

ROOT = Path(__file__).resolve().parents[1]
TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
sys.path.insert(0, str(ROOT / "tools"))
import ortho_s2gm as s2  # noqa: E402

SUBDIV = 2
PAGE_PX = 1800
DEG_SPAN = 1.0 / SUBDIV
QUARTER = s2.DEFAULT_QUARTER
RGB_BANDS = ("B04", "B03", "B02")
WGS84 = CRS.from_epsg(4326)
USER_AGENT = "IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)"


def half_deg_cells(west: float, south: float, east: float, north: float) -> list[tuple[int, int]]:
    """Return sorted (w2, s2) half-degree cells intersecting [west, south, east, north]."""
    w0 = math.floor(west * SUBDIV)
    w1 = math.ceil(east * SUBDIV)
    s0 = math.floor(south * SUBDIV)
    s1 = math.ceil(north * SUBDIV)
    return [(w2, s2_i) for s2_i in range(s0, s1) for w2 in range(w0, w1)]


def cell_bounds(w2: int, s2_i: int) -> tuple[float, float, float, float]:
    w = w2 * DEG_SPAN
    s = s2_i * DEG_SPAN
    return (w, s, w + DEG_SPAN, s + DEG_SPAN)


def cell_has_land(w2: int, s2_i: int, geo_dir: Path | None) -> bool:
    """Return True if the 0.5° cell has land (> 0 m) in europe-geodetic-1944/h75."""
    if geo_dir is None:
        return True
    deg_x = math.floor(w2 / SUBDIV)
    deg_y = math.floor(s2_i / SUBDIV)
    h_path = geo_dir / "h75" / f"{deg_x}_{deg_y}.bin"
    if not h_path.is_file():
        return True
    grid = np.frombuffer(zlib.decompress(h_path.read_bytes()), dtype="<i2").reshape(76, 76)
    sub_x = w2 - deg_x * SUBDIV  # 0 = west half, 1 = east half
    sub_y = s2_i - deg_y * SUBDIV  # 0 = south half, 1 = north half
    col0 = 0 if sub_x == 0 else 37
    col1 = 39 if sub_x == 0 else 76
    # h75 row 0 is north edge, row 75 is south edge
    row0 = 37 if sub_y == 0 else 0
    row1 = 76 if sub_y == 0 else 39
    return bool((grid[row0:row1, col0:col1] > 0).any())


def _read_s2gm_band(
    url: str,
    left: float, bottom: float, right: float, top: float,
    target_res_m: float, size: int, dst_transform: Affine,
) -> tuple[np.ndarray, np.ndarray] | None:
    try:
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            GDAL_HTTP_USERAGENT=USER_AGENT,
            GDAL_HTTP_MAX_RETRY=3,
            GDAL_HTTP_TIMEOUT=60,
            VSI_CACHE="TRUE",
        ):
            with rasterio.open(url) as ds:
                src_crs = ds.crs
                src_bounds = transform_bounds(WGS84, src_crs, left, bottom, right, top)
                window = from_bounds(*src_bounds, transform=ds.transform)
                col0 = max(0, int(math.floor(window.col_off)) - 2)
                row0 = max(0, int(math.floor(window.row_off)) - 2)
                col1 = min(ds.width, int(math.ceil(window.col_off + window.width)) + 2)
                row1 = min(ds.height, int(math.ceil(window.row_off + window.height)) + 2)
                if col1 <= col0 or row1 <= row0:
                    return None
                window = Window(col0, row0, col1 - col0, row1 - row0)
                out_w = max(1, int(round(window.width * ds.transform.a / target_res_m)))
                out_h = max(1, int(round(window.height * abs(ds.transform.e) / target_res_m)))
                data = ds.read(
                    1, window=window, out_shape=(out_h, out_w),
                    resampling=Resampling.bilinear,
                )
                src_transform = ds.window_transform(window) * Affine.scale(
                    window.width / out_w, window.height / out_h)
                nodata = ds.nodata
                valid = np.ones(data.shape, dtype=bool) if nodata is None else (data != nodata)
    except rasterio.errors.RasterioIOError as error:
        if "404" not in str(error):
            print(f"  s2gm: {url}: {error}", file=sys.stderr)
        return None

    destination = np.zeros((size, size), dtype=np.float32)
    reproject(
        source=data, destination=destination,
        src_transform=src_transform, src_crs=src_crs,
        dst_transform=dst_transform, dst_crs=WGS84,
        src_nodata=nodata, dst_nodata=0.0,
        resampling=Resampling.bilinear,
    )
    mask = np.zeros((size, size), dtype=np.uint8)
    reproject(
        source=valid.astype(np.uint8), destination=mask,
        src_transform=src_transform, src_crs=src_crs,
        dst_transform=dst_transform, dst_crs=WGS84,
        src_nodata=0, dst_nodata=0,
        resampling=Resampling.nearest,
    )
    return destination, mask > 0


def build_cell(
    w2: int, s2_i: int, out_dir: Path, quarter: str = QUARTER,
    quality: int = 88, refresh: bool = False,
) -> dict:
    path = out_dir / f"{w2}_{s2_i}.jpg.bin"
    if path.exists() and not refresh:
        return {"cell": [w2, s2_i], "status": "cached", "bytes": path.stat().st_size, "seconds": 0.0}

    started = time.time()
    w, s, e, n = cell_bounds(w2, s2_i)
    step = DEG_SPAN / PAGE_PX
    dst_transform = from_origin(w, n, step, step)
    # Use ~20 m source read resolution (oversampling the 30 m N-S / 21 m E-W grid).
    target_res_m = max(15.0, min(30.0, 111_320.0 * math.cos(math.radians((s + n) * 0.5)) * step))
    tiles = s2.intersecting_tiles(w - 0.02, s - 0.02, e + 0.02, n + 0.02, samples=7)
    mosaic = {b: np.zeros((PAGE_PX, PAGE_PX), dtype=np.float32) for b in RGB_BANDS}
    covered = np.zeros((PAGE_PX, PAGE_PX), dtype=bool)

    for tile in tiles:
        tile_take = np.zeros((PAGE_PX, PAGE_PX), dtype=bool)
        band_results = {}
        ok = True
        for band in RGB_BANDS:
            res = _read_s2gm_band(
                s2._band_url(quarter, tile, band),
                w, s, e, n, target_res_m, PAGE_PX, dst_transform,
            )
            if res is None:
                ok = False
                break
            band_results[band] = res
        if not ok:
            continue
        for band, (data, valid) in band_results.items():
            take = valid & ~covered
            mosaic[band][take] = data[take]
            tile_take |= take
        covered |= tile_take
        if covered.all():
            break

    if not covered.any():
        return {"cell": [w2, s2_i], "status": "empty", "bytes": 0, "seconds": round(time.time() - started, 1)}

    # Fill any small sea/edge no-data gaps smoothly (never black bands).
    if not covered.all():
        from rasterio.fill import fillnodata

        mask = covered.astype(np.uint8)
        for band in RGB_BANDS:
            mosaic[band] = fillnodata(
                mosaic[band].astype(np.float32), mask=mask,
                max_search_distance=512.0, smoothing_iterations=1,
            )
        still_empty = (mosaic["B04"] == 0.0) & (mosaic["B03"] == 0.0) & (mosaic["B02"] == 0.0)
        if still_empty.any():
            for band in RGB_BANDS:
                vals = mosaic[band][~still_empty]
                mosaic[band][still_empty] = float(np.median(vals)) if vals.size else s2.SEA_REFLECTANCE[band] * 10000.0

    rgb = np.stack([mosaic["B04"], mosaic["B03"], mosaic["B02"]], axis=0) / 10_000.0
    rgb = s2._tone_map(rgb)
    image = Image.fromarray((rgb.transpose(1, 2, 0) * 255.0).astype(np.uint8), "RGB")
    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=quality, optimize=True)
    payload = buf.getvalue()
    tmp = path.with_suffix(f".{os.getpid()}.part")
    tmp.write_bytes(payload)
    tmp.replace(path)
    return {
        "cell": [w2, s2_i],
        "status": "ok",
        "bytes": len(payload),
        "coverage": round(float(covered.mean()) * 100.0, 2),
        "seconds": round(time.time() - started, 1),
    }


def write_license(out_root: Path, quarter: str) -> None:
    (out_root / "LICENSE-DATA.txt").write_text(
        f"Sentinel-2 Global Mosaic {quarter}: {s2.S2GM_SOURCE['attribution']} "
        f"({s2.S2GM_SOURCE['licence']}).\n",
        encoding="utf-8",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bounds", type=float, nargs=4, required=True,
                        metavar=("WEST", "SOUTH", "EAST", "NORTH"),
                        help="WGS84 bounding box in decimal degrees")
    parser.add_argument("--out", type=Path, required=True,
                        help="output root (writes <out>/rgb3600/<w2>_<s2>.jpg.bin)")
    parser.add_argument("--quarter", default=QUARTER)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--quality", type=int, default=88)
    parser.add_argument("--geo-dir", type=Path, default=None,
                        help="geodetic DEM directory containing h75/ for land filtering (defaults to europe-geodetic-1944)")
    parser.add_argument("--include-sea", action="store_true",
                        help="do not skip ocean-only cells")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    w, s, e, n = args.bounds
    all_cells = half_deg_cells(w, s, e, n)
    geo_dir = args.geo_dir if args.geo_dir is not None else (TERRAIN_ROOT / "europe-geodetic-1944")
    if not geo_dir.is_dir() or args.include_sea:
        geo_dir = None
    cells = [c for c in all_cells if cell_has_land(c[0], c[1], geo_dir)]
    print(f"Geodetic detail ortho ({args.quarter}, 3600 px/deg = {PAGE_PX}² per 0.5°): "
          f"{len(cells)} land/coastal cell(s) of {len(all_cells)} in [{w}, {s}, {e}, {n}]",
          flush=True)
    if args.dry_run:
        return 0

    rgb_dir = args.out / "rgb3600"
    rgb_dir.mkdir(parents=True, exist_ok=True)
    write_license(args.out, args.quarter)
    started = time.time()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        results = list(pool.map(
            lambda c: build_cell(c[0], c[1], rgb_dir, args.quarter, args.quality, args.refresh),
            cells,
        ))
    built = [r for r in results if r["status"] == "ok"]
    cached = [r for r in results if r["status"] == "cached"]
    empty = [r for r in results if r["status"] == "empty"]
    total_bytes = sum(r["bytes"] for r in results)
    for r in results:
        if r["status"] == "ok":
            print(f"  cell {r['cell'][0]},{r['cell'][1]}: {r['bytes']/1024:.1f} KiB, "
                  f"cov {r.get('coverage', 0):.1f}%, {r['seconds']:.1f} s", flush=True)
    print(f"Done: {len(built)} built, {len(cached)} cached, {len(empty)} empty, "
          f"{total_bytes/1048576:.2f} MiB in {time.time() - started:.1f} s", flush=True)
    meta = {
        "version": 1,
        "subdivisionsPerDegree": SUBDIV,
        "pagePixels": PAGE_PX,
        "quarter": args.quarter,
        "source": s2.S2GM_SOURCE,
    }
    (args.out / "catalog.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
