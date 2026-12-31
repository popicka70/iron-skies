#!/usr/bin/env python3
"""Build the local spec 0021 geographic terrain bundle (W, S, E, N integer bounds)."""

from __future__ import annotations

import argparse
import io
import json
import os
import shutil
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

import ortho_s2gm as s2

BOUNDS = (-14, 26, 42, 64)
DEM = "copernicus-glo90"
QUARTER = s2.DEFAULT_QUARTER
HEIGHT = (75, 300, 1200)
PHOTO = (225, 900)
FREE_BYTES = 200 * 1024**3
WGS84 = CRS.from_epsg(4326)
RGB = ("B04", "B03", "B02")
USER_AGENT = "IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)"


def pages(bounds):
    w, s, e, n = bounds
    return [(x, y) for y in range(s, n) for x in range(w, e)]


def build_catalog_metadata(bounds) -> dict:
    return dict(version=1, bounds=list(bounds), quarter=QUARTER,
                dem=DEM, imagery=s2.S2GM_SOURCE)


def union_contiguous_bounds(existing_bounds, new_bounds) -> list[int]:
    """Return the union of two integer [W, S, E, N] boxes if they form a gap-free rectangle."""
    if len(existing_bounds) != 4 or len(new_bounds) != 4:
        raise ValueError("bounds must have 4 integer coordinates [W, S, E, N]")
    ew, es, ee, en = (int(v) for v in existing_bounds)
    w, s, e, n = (int(v) for v in new_bounds)
    if not (ew < ee and es < en and w < e and s < n):
        raise ValueError("bounds must satisfy west < east and south < north")
    contained = (w >= ew and e <= ee and s >= es and n <= en) or (
        ew >= w and ee <= e and es >= s and en <= n)
    ns_contiguous = (w == ew and e == ee and not (n < es or s > en))
    we_contiguous = (s == es and n == en and not (e < ew or w > ee))
    if not (contained or ns_contiguous or we_contiguous):
        raise ValueError(
            f"bounds {list(new_bounds)} cannot extend {list(existing_bounds)} without leaving a gap"
        )
    return [min(ew, w), min(es, s), max(ee, e), max(en, n)]


def resolve_catalog_metadata(manifest_path: Path, bounds, extend: bool = False) -> dict:
    """Validate or extend an existing catalog.json and return the resulting metadata."""
    desired = build_catalog_metadata(bounds)
    if not manifest_path.exists():
        return desired
    existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not extend:
        if existing != desired:
            raise ValueError("output already contains a different catalog (pass --extend to union bounds)")
        return desired
    for field in ("version", "quarter", "dem", "imagery"):
        if existing.get(field) != desired[field]:
            raise ValueError(f"output catalog {field} mismatch; cannot extend")
    union_bounds = union_contiguous_bounds(existing.get("bounds", ()), bounds)
    return {**desired, "bounds": union_bounds}


def required_free_bytes(page_count: int, extend: bool) -> int:
    if not extend and page_count >= 1000:
        return FREE_BYTES
    return min(FREE_BYTES, max(2 * 1024**3, page_count * 50 * 1024**2))


def atomic(path, data):
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.part")
    tmp.write_bytes(data)
    tmp.replace(path)


def _load_mapgen():
    try:
        from mapgen import mapgen as mod
        return mod
    except ImportError:
        import mapgen as mod
        return mod


def build_heights(out, scratch, keys, workers):
    mapgen = _load_mapgen()
    n = HEIGHT[-1]
    step = 1 / n
    core = scratch / "height-core"
    core.mkdir(exist_ok=True)
    pinned_cache = mapgen.DEM_CACHE
    mapgen.DEM_CACHE = scratch / "dem"
    for level in HEIGHT:
        (out / f"h{level}").mkdir(exist_ok=True)
    todo = [(x, y) for x, y in keys if not all(
        (out / f"h{level}" / f"{x}_{y}.bin").exists() for level in HEIGHT)]
    if not todo:
        print("Heights: all requested pages already exist", flush=True)
        return
    required = sorted({(x + dx, y - dy) for x, y in todo for dx in (0, 1) for dy in (0, 1)})

    def normalize(key):
        x, y = key
        path = core / f"{x}_{y}.bin"
        if path.exists():
            return
        name = mapgen.dem_tile_name(y, x, DEM)
        source = pinned_cache / f"{name}.tif"
        if not source.is_file():
            source = mapgen.fetch_tile(name, DEM)
        if source is None:
            atomic(path, b"")
            return
        data = np.full((n, n), -10, dtype=np.float32)
        with rasterio.open(source) as dem:
            # GLO-90 is point-registered. At the latitude-width transition
            # extend the easternmost coarse post to the final half interval.
            src = dem.read(1, masked=True).filled(np.nan)
            src = np.pad(src, ((1, 1), (1, 1)), mode="edge")
            reproject(src, data, src_crs=dem.crs, dst_crs=WGS84,
                      src_transform=dem.transform * rasterio.Affine.translation(-1, -1),
                      dst_transform=from_origin(x - step / 2, y + 1 + step / 2, step, step),
                      src_nodata=np.nan, dst_nodata=-10, resampling=Resampling.bilinear)
        atomic(path, zlib.compress(np.rint(data).astype("<i2").tobytes(), 1))

    def read(x, y):
        blob = (core / f"{x}_{y}.bin").read_bytes()
        return (np.frombuffer(zlib.decompress(blob), dtype="<i2").reshape(n, n)
                if blob else np.full((n, n), -10, dtype="<i2"))

    def pack(key):
        x, y = key
        posts = np.empty((n + 1, n + 1), dtype="<i2")
        posts[:-1, :-1] = read(x, y)
        posts[:-1, -1] = read(x + 1, y)[:, 0]
        posts[-1, :-1] = read(x, y - 1)[0, :]
        posts[-1, -1] = read(x + 1, y - 1)[0, 0]
        for level in HEIGHT:
            stride = n // level
            atomic(out / f"h{level}" / f"{x}_{y}.bin",
                   zlib.compress(posts[::stride, ::stride].tobytes(), 6))

    try:
        with ThreadPoolExecutor(workers) as pool:
            for _ in pool.map(normalize, required):
                pass
            for _ in pool.map(pack, todo):
                pass
    finally:
        mapgen.DEM_CACHE = pinned_cache


def mgrs_tile_crs(tile: str) -> CRS:
    """Return the WGS84 UTM CRS for an MGRS tile id (UTM South 327xx for bands C-M)."""
    zone = int(tile[:2])
    band = tile[2].upper()
    epsg = (32700 if band < "N" else 32600) + zone
    return CRS.from_epsg(epsg)


def build_imagery(out, scratch, keys, workers):
    # Read each 100 km source once at a fixed overview scale. Windowing and
    # rescaling per destination page would change the sampling phase at edges.
    cache = scratch / "s2gm"
    cache.mkdir(exist_ok=True)
    size = PHOTO[-1]
    step = 1 / size
    for level in PHOTO:
        (out / f"rgb{level}").mkdir(exist_ok=True)

    @lru_cache(maxsize=32)
    def source(tile):
        path = cache / f"{tile}.npz"
        if path.exists():
            with np.load(path, allow_pickle=False) as saved:
                if not saved.files:
                    return None
                return saved["rgb"], rasterio.Affine(*saved["transform"]), mgrs_tile_crs(tile)
        raise FileNotFoundError(path)

    def fetch(tile):
        path = cache / f"{tile}.npz"
        if path.exists():
            return
        result = {}
        bands = []
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                          CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                          GDAL_HTTP_USERAGENT=USER_AGENT,
                          GDAL_HTTP_MAX_RETRY=3, GDAL_HTTP_TIMEOUT=60):
            for band in RGB:
                url = s2._band_url(QUARTER, tile, band)
                try:
                    ds = rasterio.open(url)
                except rasterio.errors.RasterioIOError as error:
                    if "404" not in str(error):
                        raise
                    break
                with ds:
                    # The 8x overview preserves bandwidth for the 900 px/degree grid.
                    w, h = (ds.width + 7) // 8, (ds.height + 7) // 8
                    transform = ds.transform * rasterio.Affine.scale(ds.width / w, ds.height / h)
                    bands.append(ds.read(1, out_shape=(h, w), resampling=Resampling.average,
                                         masked=True).astype(np.int16).filled(0))
            if len(bands) == len(RGB):
                result = {"rgb": np.stack(bands), "transform": tuple(transform)[:6]}
        tmp = path.with_suffix(f".{os.getpid()}.part")
        with tmp.open("wb") as stream:
            np.savez_compressed(stream, **result)
        tmp.replace(path)

    todo = [(x, y) for x, y in keys if not all(
        (out / f"rgb{level}" / f"{x}_{y}.bin").exists() for level in PHOTO)]
    if not todo:
        print("Sentinel-2: all requested imagery pages already exist", flush=True)
        return
    candidates = {(x, y): s2.intersecting_tiles(x - .03, y - .03, x + 1.03, y + 1.03, samples=7)
                  for x, y in todo}
    tiles = sorted({tile for ids in candidates.values() for tile in ids})
    print(f"Sentinel-2: {len(tiles)} candidate MGRS tiles for {len(todo)} geographic pages", flush=True)

    def pack(key):
        x, y = key
        rgb = np.zeros((3, size, size), dtype=np.float32)
        dst = from_origin(x, y + 1, step, step)
        for tile in candidates[key]:
            asset = source(tile)
            if asset is None:
                continue
            pixels, transform, crs = asset
            patch = np.zeros_like(rgb)
            reproject(pixels, patch, src_transform=transform, src_crs=crs,
                      dst_transform=dst, dst_crs=WGS84, src_nodata=0, dst_nodata=0,
                      resampling=Resampling.bilinear, ERROR_THRESHOLD=0)
            take = np.all(patch > 0, axis=0) & ~np.any(rgb > 0, axis=0)
            rgb[:, take] = patch[:, take]
        valid = np.any(rgb > 0, axis=0)
        # An absent source pixel is not silently promoted to imagery.
        mapped = (s2._tone_map(rgb / 10000).transpose(1, 2, 0) * 255).astype(np.uint8)
        rgba = np.dstack((mapped, valid.astype(np.uint8) * 255))
        image = Image.fromarray(rgba).convert("RGBa")
        for level in PHOTO:
            payload = io.BytesIO()
            image.resize((level, level), Image.Resampling.BOX).convert("RGBA").save(payload, "PNG")
            atomic(out / f"rgb{level}" / f"{x}_{y}.bin", payload.getvalue())
        return int(valid.sum())

    with ThreadPoolExecutor(workers) as pool:
        for _ in pool.map(fetch, tiles):
            pass
        covered = sum(pool.map(pack, todo))
    print(f"Sentinel-2 valid pixels in newly built pages: {covered}/{len(todo) * size**2}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bounds", type=int, nargs=4, default=BOUNDS)
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--extend", action="store_true",
                        help="extend an existing catalog with matching metadata by taking the contiguous bounds union")
    args = parser.parse_args()
    w, s, e, n = args.bounds
    if not (-180 <= w < e <= 180 and -80 <= s < n <= 84 and args.workers > 0):
        parser.error("bounds must lie inside WGS84 [-180..180, -80..84] and workers must be positive")
    keys = pages(args.bounds)
    min_free = required_free_bytes(len(keys), args.extend)
    for path in (args.scratch, args.output):
        path.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(path).free < min_free:
            parser.error(f"{path}: less than {min_free / 1024**3:.1f} GiB free")
    manifest = args.output / "catalog.json"
    try:
        metadata = resolve_catalog_metadata(manifest, args.bounds, extend=args.extend)
    except ValueError as err:
        parser.error(str(err))
    start = time.monotonic()
    build_heights(args.output, args.scratch, keys, args.workers)
    print(f"Height pages finished after {time.monotonic() - start:.1f} s", flush=True)
    build_imagery(args.output, args.scratch, keys, args.workers)
    atomic(args.output / "LICENSE-DATA.txt", (
        "Copernicus DEM GLO-90 (EGM2008): © DLR e.V. 2010-2014 "
        "and © Airbus DS GmbH 2017-2021 (Copernicus terms).\n"
        f"Sentinel-2 Global Mosaic {QUARTER}: {s2.S2GM_SOURCE['attribution']} "
        f"({s2.S2GM_SOURCE['licence']}).\n"
    ).encode())
    atomic(manifest, (json.dumps(metadata, indent=2) + "\n").encode())
    summary_keys = pages(metadata["bounds"])
    for layer in [*(f"h{n}" for n in HEIGHT), *(f"rgb{n}" for n in PHOTO)]:
        print(f"{layer}: {len(summary_keys)} total pages ({len(keys)} requested), "
              f"{sum((args.output / layer / f'{x}_{y}.bin').stat().st_size for x, y in summary_keys)} bytes")
    print(f"Total elapsed: {time.monotonic() - start:.1f} s")


if __name__ == "__main__":
    main()
