#!/usr/bin/env python3
"""Build the local spec 0021 geographic terrain bundle (W, S, E, N integer bounds)."""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import shutil
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable, Iterable, Sequence

import numpy as np
import rasterio
from PIL import Image
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

import ortho_s2gm as s2

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = (-14, 26, 42, 64)
DEM = "copernicus-glo90"
QUARTER = s2.DEFAULT_QUARTER
HEIGHT = (75, 300, 1200)
PHOTO = (225, 900)
FREE_BYTES = 200 * 1024**3
WGS84 = CRS.from_epsg(4326)
RGB = ("B04", "B03", "B02")
USER_AGENT = "IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)"
DEFAULT_COARSE_DEM = ROOT / "game" / "assets" / "geodesy" / "etopo1-global-coarse.gz"
COARSE_DEM_WIDTH = 2160
COARSE_DEM_HEIGHT = 1081
COARSE_DEM_PPD = 6


def wrap_lon_deg(w: int) -> int:
    """Wrap an integer degree longitude into [-180, 179]."""
    return ((int(w) + 180) % 360 + 360) % 360 - 180


def _validate_bounds(bounds: Sequence[int], allow_polar: bool = False) -> tuple[int, int, int, int]:
    if len(bounds) != 4:
        raise ValueError("bounds must have 4 integer coordinates [W, S, E, N]")
    w, s, e, n = (int(v) for v in bounds)
    s_min, n_max = (-90, 90) if allow_polar else (-80, 84)
    if not (-180 <= w <= 180 and -180 <= e <= 180 and w != e and s_min <= s < n <= n_max):
        raise ValueError(
            f"bounds {list(bounds)} must lie inside WGS84 [-180..180, {s_min}..{n_max}] with W != E and S < N"
        )
    return w, s, e, n


def pages(bounds):
    w, s, e, n = _validate_bounds(bounds, allow_polar=True)
    if w < e:
        xs = list(range(w, e))
    else:
        xs = list(range(w, 180)) + list(range(-180, e))
    return [(x, y) for y in range(s, n) for x in xs]


def catalog_pages(catalog: dict) -> list[tuple[int, int]]:
    """Return canonical sorted (west, south) 1-degree page keys for a v1 or v2 catalog."""
    raw_pages = catalog.get("pages")
    if raw_pages is None:
        return pages(catalog["bounds"])
    normalized = sorted({(wrap_lon_deg(p[0]), int(p[1])) for p in raw_pages})
    return normalized


def build_catalog_metadata(
    bounds,
    selected_pages: Iterable[tuple[int, int]] | None = None,
    force_v2: bool = False,
) -> dict:
    w, s, e, n = _validate_bounds(bounds, allow_polar=force_v2 or selected_pages is not None)
    full_keys = pages((w, s, e, n))
    if selected_pages is not None:
        selected = sorted({(wrap_lon_deg(x), int(y)) for x, y in selected_pages})
        full_set = set(full_keys)
        outside = [p for p in selected if p not in full_set]
        if outside:
            raise ValueError(f"selected page(s) lie outside bounds {[w, s, e, n]}: {outside[:5]}")
        is_sparse = len(selected) != len(full_keys)
    else:
        selected = None
        is_sparse = False

    if not force_v2 and not is_sparse and w < e and -80 <= s < n <= 84:
        return dict(version=1, bounds=[w, s, e, n], quarter=QUARTER,
                    dem=DEM, imagery=s2.S2GM_SOURCE)

    meta = dict(version=2, bounds=[w, s, e, n], quarter=QUARTER,
                dem=DEM, imagery=s2.S2GM_SOURCE)
    if is_sparse and selected is not None:
        meta["pages"] = [[x, y] for x, y in selected]
    return meta


def filter_exclude_boxes(
    keys: Iterable[tuple[int, int]],
    exclude_boxes: Sequence[Sequence[int]],
) -> list[tuple[int, int]]:
    """Exclude any 1-degree page contained in any [W, S, E, N] box (supports W > E wrap)."""
    boxes = [_validate_bounds(box, allow_polar=True) for box in exclude_boxes]
    kept: list[tuple[int, int]] = []
    for raw_x, raw_y in keys:
        x = wrap_lon_deg(raw_x)
        y = int(raw_y)
        dropped = False
        for bw, bs, be, bn in boxes:
            if bs <= y < bn:
                if (bw <= x < be) if bw < be else (x >= bw or x < be):
                    dropped = True
                    break
        if not dropped:
            kept.append((x, y))
    return kept


def filter_polygon_pages(
    keys: Iterable[tuple[int, int]],
    polygon_path: Path,
) -> list[tuple[int, int]]:
    """Keep 1-degree pages intersecting a GeoJSON geometry or JSON ring list."""
    from shapely.geometry import MultiPolygon, Polygon, box, shape
    from shapely.ops import unary_union

    raw = json.loads(polygon_path.read_text(encoding="utf-8"))
    geoms = []
    if isinstance(raw, dict):
        gtype = raw.get("type")
        if gtype == "FeatureCollection":
            for feat in raw.get("features", ()):
                if feat.get("geometry"):
                    geoms.append(shape(feat["geometry"]))
        elif gtype == "Feature":
            if raw.get("geometry"):
                geoms.append(shape(raw["geometry"]))
        elif gtype in ("Polygon", "MultiPolygon"):
            geoms.append(shape(raw))
        else:
            raise ValueError(f"unsupported GeoJSON type: {gtype}")
    elif isinstance(raw, list) and raw:
        if isinstance(raw[0][0], (int, float)):
            geoms.append(Polygon(raw))
        else:
            geoms.append(MultiPolygon([Polygon(ring) for ring in raw]))
    else:
        raise ValueError(f"unsupported polygon JSON in {polygon_path}")
    if not geoms:
        return []
    merged = unary_union(geoms)
    kept: list[tuple[int, int]] = []
    for raw_x, raw_y in keys:
        x = wrap_lon_deg(raw_x)
        y = int(raw_y)
        if (merged.intersects(box(x, y, x + 1, y + 1))
                or merged.intersects(box(x - 360, y, x - 359, y + 1))
                or merged.intersects(box(x + 360, y, x + 361, y + 1))):
            kept.append((x, y))
    return kept


def load_coarse_dem_sampler(path: Path | None = None) -> Callable[[float, float], float]:
    """Load a callable (lat_deg, lon_deg) -> elevation_m from a .gz coarse DEM or GeoTIFF."""
    source = path if path is not None else DEFAULT_COARSE_DEM
    if not source.is_file():
        raise FileNotFoundError(
            f"land-mask DEM not found: {source} (pass --land-mask <path>)"
        )
    if source.suffix == ".gz":
        payload = gzip.decompress(source.read_bytes())
        expected_len = COARSE_DEM_WIDTH * COARSE_DEM_HEIGHT * 2
        if len(payload) != expected_len:
            raise ValueError(
                f"unexpected coarse DEM payload size {len(payload)} (expected {expected_len})"
            )
        deltas = np.frombuffer(payload, dtype="<i2").reshape(COARSE_DEM_HEIGHT, COARSE_DEM_WIDTH)
        grid = np.cumsum(deltas, axis=1, dtype=np.int32).astype(np.int16)

        def sample_gz(lat_deg: float, lon_deg: float) -> float:
            wrapped = ((lon_deg + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
            gx = (wrapped + 180.0) * COARSE_DEM_PPD
            gy = max(0.0, min(COARSE_DEM_HEIGHT - 1.0, (90.0 - lat_deg) * COARSE_DEM_PPD))
            ix = int(np.floor(gx)) % COARSE_DEM_WIDTH
            ix1 = (ix + 1) % COARSE_DEM_WIDTH
            iy = min(int(np.floor(gy)), COARSE_DEM_HEIGHT - 2)
            fx = gx - np.floor(gx)
            fy = gy - iy
            top = grid[iy, ix] * (1.0 - fx) + grid[iy, ix1] * fx
            bot = grid[iy + 1, ix] * (1.0 - fx) + grid[iy + 1, ix1] * fx
            return float(top * (1.0 - fy) + bot * fy)

        return sample_gz

    with rasterio.open(source) as ds:
        data = ds.read(1)
        transform = ds.transform
        inv = ~transform
        h, w = data.shape

    def sample_tif(lat_deg: float, lon_deg: float) -> float:
        col, row = inv * (lon_deg, lat_deg)
        c = max(0, min(w - 1, int(round(col))))
        r = max(0, min(h - 1, int(round(row))))
        return float(data[r, c])

    return sample_tif


def filter_land_pages(
    keys: Iterable[tuple[int, int]],
    dem_sampler: Callable[[float, float], float],
    buffer_deg: float = 0.25,
    min_elevation_m: float = -20.0,
    steps: int = 8,
) -> list[tuple[int, int]]:
    """Keep 1-degree pages whose buffered footprint contains any DEM sample >= min_elevation_m."""
    kept: list[tuple[int, int]] = []
    for raw_x, raw_y in keys:
        x = wrap_lon_deg(raw_x)
        y = int(raw_y)
        is_land = False
        for j in range(steps + 1):
            lat = max(-90.0, min(90.0, y - buffer_deg + (1.0 + 2.0 * buffer_deg) * j / steps))
            for i in range(steps + 1):
                lon = x - buffer_deg + (1.0 + 2.0 * buffer_deg) * i / steps
                if dem_sampler(lat, lon) >= min_elevation_m:
                    is_land = True
                    break
            if is_land:
                break
        if is_land:
            kept.append((x, y))
    return kept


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


def resolve_catalog_metadata(
    manifest_path: Path,
    bounds,
    extend: bool = False,
    selected_pages: Iterable[tuple[int, int]] | None = None,
    force_v2: bool = False,
) -> dict:
    """Validate or extend an existing catalog.json and return the resulting metadata."""
    desired = build_catalog_metadata(bounds, selected_pages=selected_pages, force_v2=force_v2)
    if not manifest_path.exists():
        return desired
    existing = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not extend:
        if existing != desired:
            raise ValueError("output already contains a different catalog (pass --extend to union bounds)")
        return desired
    if existing.get("version") not in (1, 2) or desired["version"] not in (1, 2):
        raise ValueError("output catalog version mismatch; cannot extend")
    if existing.get("version") != desired["version"]:
        raise ValueError("output catalog version mismatch; cannot extend")
    if existing.get("version") == 1 and desired["version"] == 1:
        for field in ("version", "quarter", "dem", "imagery"):
            if existing.get(field) != desired[field]:
                raise ValueError(f"output catalog {field} mismatch; cannot extend")
        union_bounds = union_contiguous_bounds(existing.get("bounds", ()), bounds)
        return {**desired, "bounds": union_bounds}
    for field in ("quarter", "dem", "imagery"):
        if existing.get(field) != desired[field]:
            raise ValueError(f"output catalog {field} mismatch; cannot extend")
    ew, es, ee, en = existing["bounds"]
    w, s, e, n = desired["bounds"]
    if existing.get("version") == 2 and desired["version"] == 1 and "pages" not in existing and ew < ee:
        union_bounds = union_contiguous_bounds(existing["bounds"], bounds)
        return {**desired, "version": 2, "bounds": union_bounds}
    merged_keys = sorted(set(catalog_pages(existing)) | set(catalog_pages(desired)))
    merged_bounds = (
        [min(ew, w), min(es, s), max(ee, e), max(en, n)]
        if (ew < ee and w < e)
        else list(existing["bounds"] if ew > ee else desired["bounds"])
    )
    return build_catalog_metadata(merged_bounds, selected_pages=merged_keys, force_v2=True)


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
    required = sorted({(wrap_lon_deg(x + dx), y - dy) for x, y in todo for dx in (0, 1) for dy in (0, 1)})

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
        x = wrap_lon_deg(x)
        blob = (core / f"{x}_{y}.bin").read_bytes()
        return (np.frombuffer(zlib.decompress(blob), dtype="<i2").reshape(n, n)
                if blob else np.full((n, n), -10, dtype="<i2"))

    def pack(key):
        x, y = key
        east_x = wrap_lon_deg(x + 1)
        posts = np.empty((n + 1, n + 1), dtype="<i2")
        posts[:-1, :-1] = read(x, y)
        posts[:-1, -1] = read(east_x, y)[:, 0]
        posts[-1, :-1] = read(x, y - 1)[0, :]
        posts[-1, -1] = read(east_x, y - 1)[0, 0]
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
    def candidate_tiles_for_page(x: int, y: int) -> list[str]:
        south = max(-80.0, y - 0.03)
        north = min(83.99, y + 1.03)
        west = x - 0.03
        east = x + 1.03
        spans: list[tuple[float, float]] = []
        if west < -180.0:
            spans.append((west + 360.0, 179.9999))
            spans.append((-180.0, east))
        elif east > 180.0:
            spans.append((west, 179.9999))
            spans.append((-180.0, east - 360.0))
        else:
            spans.append((west, east))
        found: set[str] = set()
        for sw, se in spans:
            found.update(s2.intersecting_tiles(sw, south, se, north, samples=7))
        return sorted(found)

    candidates = {(x, y): candidate_tiles_for_page(x, y) for x, y in todo}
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
    parser.add_argument("--bounds", type=int, nargs=4, default=BOUNDS,
                        metavar=("W", "S", "E", "N"),
                        help="integer WGS84 bounds; W > E wraps across the ±180° antimeridian")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--extend", action="store_true",
                        help="extend an existing catalog with matching metadata by taking the union")
    parser.add_argument("--mask-land", action="store_true",
                        help="keep only pages intersecting land/coastal buffer (emits catalog.json v2)")
    parser.add_argument("--land-mask", type=Path, default=None,
                        help="optional coarse DEM (.gz) or GeoTIFF used by --mask-land")
    parser.add_argument("--land-buffer-deg", type=float, default=0.25,
                        help="coastal buffer around each 1° page for --mask-land (default: 0.25°)")
    parser.add_argument("--land-min-elevation", type=float, default=-20.0,
                        help="minimum DEM elevation in metres treated as coastal/land for --mask-land")
    parser.add_argument("--exclude-box", type=int, nargs=4, action="append", default=[],
                        metavar=("W", "S", "E", "N"),
                        help="exclude 1° pages inside [W, S, E, N] (repeatable; W > E wraps ±180°)")
    parser.add_argument("--polygon", type=Path, default=None,
                        help="optional GeoJSON/JSON polygon file restricting pages (emits catalog.json v2)")
    args = parser.parse_args()
    sparse_requested = bool(args.mask_land or args.exclude_box or args.polygon is not None)
    try:
        w, s, e, n = _validate_bounds(args.bounds, allow_polar=sparse_requested)
    except ValueError as err:
        parser.error(str(err))
    if args.workers <= 0:
        parser.error("workers must be positive")
    keys = pages((w, s, e, n))
    if args.polygon is not None:
        try:
            keys = filter_polygon_pages(keys, args.polygon)
        except Exception as err:
            parser.error(f"--polygon failed: {err}")
    if args.mask_land:
        try:
            sampler = load_coarse_dem_sampler(args.land_mask)
            keys = filter_land_pages(
                keys, sampler,
                buffer_deg=args.land_buffer_deg,
                min_elevation_m=args.land_min_elevation,
            )
        except Exception as err:
            parser.error(f"--mask-land failed: {err}")
    if args.exclude_box:
        try:
            keys = filter_exclude_boxes(keys, args.exclude_box)
        except ValueError as err:
            parser.error(f"--exclude-box failed: {err}")
    if not keys:
        parser.error("page selection is empty after applying sparse filters")
    min_free = required_free_bytes(len(keys), args.extend)
    for path in (args.scratch, args.output):
        path.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(path).free < min_free:
            parser.error(f"{path}: less than {min_free / 1024**3:.1f} GiB free")
    manifest = args.output / "catalog.json"
    selected = keys if sparse_requested else None
    try:
        metadata = resolve_catalog_metadata(
            manifest, (w, s, e, n), extend=args.extend,
            selected_pages=selected, force_v2=sparse_requested or w > e,
        )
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
    summary_keys = catalog_pages(metadata)
    for layer in [*(f"h{n}" for n in HEIGHT), *(f"rgb{n}" for n in PHOTO)]:
        print(f"{layer}: {len(summary_keys)} total pages ({len(keys)} requested), "
              f"{sum((args.output / layer / f'{x}_{y}.bin').stat().st_size for x, y in summary_keys)} bytes")
    print(f"Total elapsed: {time.monotonic() - start:.1f} s")


if __name__ == "__main__":
    main()
