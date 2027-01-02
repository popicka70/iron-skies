#!/usr/bin/env python3
"""Build the shaped sparse Pacific geodetic terrain & detail ortho packs (Spec 0206).

Reads ``theatres/pacific-1942/pacific_pages_config.json``, scans the full 1-arc-min
NOAA ETOPO1 GeoTIFF (all 60x60 1' pixels per 1° cell so tiny WW2 atolls are never
missed) or a fallback coarse DEM ``.gz``, excludes mainland Australia and mainland
China/Indochina rectangles, unions ``mustIncludePages``, optionally pre-seeds
unchanged intersecting pages from ``solomons-geodetic-1942``, invokes
``build_globe_terrain`` height and Sentinel-2 imagery builders, writes
``catalog.json`` v2 + ``LICENSE-DATA.txt``, and optionally builds 30 m ``rgb3600``
detail ortho over the flagship WW2 Pacific battlefields.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable, Iterator, Sequence

import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import build_globe_detail_ortho as bgdo  # noqa: E402
import build_globe_terrain as bgt  # noqa: E402
import ortho_s2gm as s2  # noqa: E402

USER_AGENT = "IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)"
DEFAULT_CONFIG = ROOT / "theatres" / "pacific-1942" / "pacific_pages_config.json"
DEFAULT_OUTPUT = ROOT / "game" / "assets" / "terrain" / "pacific-geodetic-1942"
DEFAULT_DETAIL_OUTPUT = ROOT / "game" / "assets" / "terrain" / "pacific-geodetic-detail-1942"
DEFAULT_SCRATCH = Path.home() / ".cache" / "iron-skies" / "pacific-1942" / "scratch"
DEFAULT_ETOPO1_TIF = Path.home() / ".cache" / "iron-skies" / "dem" / "ETOPO1_Ice_g_geotiff.tif"


def load_config(path: Path = DEFAULT_CONFIG) -> dict:
    """Load and validate the declarative Pacific sparse terrain configuration."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if "bounds" not in data or len(data["bounds"]) != 4:
        raise ValueError(f"{path}: missing 4-element integer 'bounds'")
    return data


def _extract_exclude_boxes(config: dict) -> list[list[int]]:
    boxes: list[list[int]] = []
    for entry in config.get("excludeBoxes", ()):
        if isinstance(entry, dict):
            boxes.append([int(v) for v in entry["bounds"]])
        else:
            boxes.append([int(v) for v in entry])
    return boxes


def _extract_must_include(config: dict) -> list[tuple[int, int]]:
    pages: list[tuple[int, int]] = []
    for entry in config.get("mustIncludePages", ()):
        raw = entry["page"] if isinstance(entry, dict) else entry
        pages.append((bgt.wrap_lon_deg(int(raw[0])), int(raw[1])))
    return pages


def resolve_land_mask_path(explicit: Path | None = None) -> Path:
    """Resolve the land-mask DEM path: explicit flag -> cached 1' ETOPO1 -> bundled coarse .gz."""
    if explicit is not None:
        if not explicit.is_file():
            raise FileNotFoundError(f"land-mask DEM not found: {explicit}")
        return explicit
    if DEFAULT_ETOPO1_TIF.is_file():
        return DEFAULT_ETOPO1_TIF
    if bgt.DEFAULT_COARSE_DEM.is_file():
        print(
            f"Warning: 1' ETOPO1 GeoTIFF not found at {DEFAULT_ETOPO1_TIF}; "
            f"falling back to {bgt.DEFAULT_COARSE_DEM}",
            file=sys.stderr,
            flush=True,
        )
        return bgt.DEFAULT_COARSE_DEM
    raise FileNotFoundError(
        "No land-mask DEM found (pass --land-mask <ETOPO1_Ice_g_geotiff.tif|etopo1-global-coarse.gz>)"
    )


def scan_land_pages(
    keys: Iterable[tuple[int, int]],
    land_mask_path: Path,
    min_elevation_m: float = 1.0,
    buffer_arcmin: int = 0,
) -> list[tuple[int, int]]:
    """Keep 1° pages containing any DEM sample >= min_elevation_m.

    For GeoTIFFs (such as 1-arc-min ``ETOPO1_Ice_g_geotiff.tif``), scans EVERY raster
    pixel inside each 1°×1° footprint (all 60×60 1' pixels for ETOPO1) so tiny coral
    atolls are never skipped by subsampling. For ``.gz`` coarse DEMs, evaluates the
    1/6° grid posts across each cell.
    """
    key_list = [(bgt.wrap_lon_deg(x), int(y)) for x, y in keys]
    buf_deg = buffer_arcmin / 60.0

    if land_mask_path.suffix.lower() == ".gz":
        sampler = bgt.load_coarse_dem_sampler(land_mask_path)
        return bgt.filter_land_pages(
            key_list,
            sampler,
            buffer_deg=buf_deg,
            min_elevation_m=min_elevation_m,
            steps=max(6, int(round((1.0 + 2.0 * buf_deg) * bgt.COARSE_DEM_PPD))),
        )

    with rasterio.open(land_mask_path) as ds:
        data = ds.read(1)
        transform = ds.transform
        inv = ~transform
        h, w = data.shape
        dx_deg = abs(float(transform.a))
        global_lon = w * dx_deg >= 359.5
        period = int(round(360.0 / dx_deg)) if global_lon and dx_deg > 0 else 0

    kept: list[tuple[int, int]] = []
    for x, y in key_list:
        c_left, r_top = inv * (x - buf_deg, y + 1.0 + buf_deg)
        c_right, r_bot = inv * (x + 1.0 + buf_deg, y - buf_deg)
        # Pixel center (c, r) sits at transform * (c + 0.5, r + 0.5), so a
        # center lies inside [x, x+1] x [y, y+1] iff idx in [lo - 0.5, hi - 0.5].
        r0 = max(0, int(math.ceil(min(r_top, r_bot) - 0.5 - 1e-6)))
        r1 = min(h - 1, int(math.floor(max(r_top, r_bot) - 0.5 + 1e-6)))
        if r1 < r0:
            continue

        c0 = int(math.ceil(min(c_left, c_right) - 0.5 - 1e-6))
        c1 = int(math.floor(max(c_left, c_right) - 0.5 + 1e-6))
        if c1 < c0:
            continue
        if global_lon and period > 0:
            cols = np.arange(c0, c1 + 1, dtype=np.int64) % period
            patch = data[r0 : r1 + 1, cols]
        else:
            cc0 = max(0, c0)
            cc1 = min(w - 1, c1)
            if cc1 < cc0:
                continue
            patch = data[r0 : r1 + 1, cc0 : cc1 + 1]

        if patch.size > 0 and float(patch.max()) >= min_elevation_m:
            kept.append((x, y))
    return kept


def select_pacific_pages(
    config: dict,
    land_mask_path: Path | None = None,
) -> tuple[list[tuple[int, int]], dict[str, int]]:
    """Compute canonical sorted 1°×1° pages from config + ETOPO1 mask + exclusions + must-include."""
    bounds = tuple(int(v) for v in config["bounds"])
    dense_keys = bgt.pages(bounds)
    dense_set = set(dense_keys)

    mask_cfg = config.get("landMask", {})
    min_elev = float(mask_cfg.get("minElevationMeters", 1.0))
    buf_arcmin = int(mask_cfg.get("bufferArcMin", 0))

    resolved_mask = resolve_land_mask_path(land_mask_path)
    land_keys = scan_land_pages(
        dense_keys,
        resolved_mask,
        min_elevation_m=min_elev,
        buffer_arcmin=buf_arcmin,
    )

    exclude_boxes = _extract_exclude_boxes(config)
    filtered_keys = bgt.filter_exclude_boxes(land_keys, exclude_boxes) if exclude_boxes else land_keys

    must_include = _extract_must_include(config)
    outside = [p for p in must_include if p not in dense_set]
    if outside:
        raise ValueError(f"mustIncludePages outside bounds {list(bounds)}: {outside[:5]}")

    final_keys = sorted(set(filtered_keys) | set(must_include))
    stats = {
        "dense": len(dense_keys),
        "land": len(land_keys),
        "afterExclude": len(filtered_keys),
        "mustInclude": len(set(must_include)),
        "final": len(final_keys),
    }
    return final_keys, stats


def safe_intersecting_tiles(
    west: float, south: float, east: float, north: float, samples: int = 33
) -> list[str]:
    """Antimeridian-safe MGRS 100 km tile discovery wrapping UTM zones 1 <-> 60."""
    tiles: set[str] = set()
    for j in range(samples):
        lat = south + (north - south) * j / (samples - 1)
        for i in range(samples):
            lon = west + (east - west) * i / (samples - 1)
            lon_w = ((lon + 180.0) % 360.0 + 360.0) % 360.0 - 180.0
            zone = s2._zone_for(lon_w, lat)
            zones = {zone}
            meridian = s2._central_meridian(zone)
            if lon_w < meridian - 1.0:
                zones.add(((zone - 2) % 60) + 1)
            elif lon_w > meridian + 1.0:
                zones.add((zone % 60) + 1)
            for candidate in zones:
                tile = s2.mgrs_tile_id(lon_w, lat, candidate)
                if tile is not None:
                    tiles.add(tile)
    return sorted(tiles)


@contextlib.contextmanager
def antimeridian_safe_s2() -> Iterator[None]:
    """Temporarily patch ortho_s2gm.intersecting_tiles for UTM zone 1/60 wrap."""
    original = s2.intersecting_tiles
    s2.intersecting_tiles = safe_intersecting_tiles
    try:
        yield
    finally:
        s2.intersecting_tiles = original


def seed_from_existing_pack(
    src_dir: Path,
    dst_dir: Path,
    keys: Iterable[tuple[int, int]],
) -> int:
    """Copy already-built intersecting pages (copy-if-missing, atomic) from ``src_dir``."""
    if not src_dir.is_dir():
        return 0
    layers = [*(f"h{n}" for n in bgt.HEIGHT), *(f"rgb{n}" for n in bgt.PHOTO)]
    for layer in layers:
        (dst_dir / layer).mkdir(parents=True, exist_ok=True)

    seeded_pages = 0
    for x, y in keys:
        filename = f"{x}_{y}.bin"
        copied_any = False
        for layer in layers:
            src = src_dir / layer / filename
            dst = dst_dir / layer / filename
            if src.is_file() and not dst.exists():
                tmp = dst.with_suffix(dst.suffix + f".{os.getpid()}.part")
                shutil.copy2(src, tmp)
                tmp.replace(dst)
                copied_any = True
        if copied_any:
            seeded_pages += 1
    return seeded_pages


def collect_detail_cells(
    config: dict,
    geo_dir: Path | None = None,
) -> list[tuple[int, int]]:
    """Return sorted unique land-bearing 0.5° detail ortho cells for flagship battlefields."""
    cells: set[tuple[int, int]] = set()
    for bf in config.get("detailBattlefields", ()):
        w, s, e, n = (float(v) for v in bf["bounds"])
        for cell in bgdo.half_deg_cells(w, s, e, n):
            if bgdo.cell_has_land(cell[0], cell[1], geo_dir):
                cells.add(cell)
    return sorted(cells)


def write_pack_license(output_dir: Path) -> None:
    bgt.atomic(
        output_dir / "LICENSE-DATA.txt",
        (
            "Copernicus DEM GLO-90 (EGM2008): © DLR e.V. 2010-2014 "
            "and © Airbus DS GmbH 2017-2021 (Copernicus terms).\n"
            f"Sentinel-2 Global Mosaic {bgt.QUARTER}: {s2.S2GM_SOURCE['attribution']} "
            f"({s2.S2GM_SOURCE['licence']}).\n"
        ).encode("utf-8"),
    )


def build_detail_pack(
    config: dict,
    geo_dir: Path,
    detail_output: Path,
    workers: int,
    quality: int = 88,
    refresh: bool = False,
) -> dict[str, int]:
    """Build 30 m rgb3600 detail ortho cells for all configured flagship battlefields."""
    cells = collect_detail_cells(config, geo_dir=geo_dir if geo_dir.is_dir() else None)
    rgb_dir = detail_output / "rgb3600"
    rgb_dir.mkdir(parents=True, exist_ok=True)
    bgdo.write_license(detail_output, bgdo.QUARTER)
    started = time.monotonic()
    print(
        f"Detail ortho ({bgdo.QUARTER}, 3600 px/deg): {len(cells)} cells across "
        f"{len(config.get('detailBattlefields', ()))} flagship battlefields -> {detail_output}",
        flush=True,
    )
    with antimeridian_safe_s2():
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            results = list(
                pool.map(
                    lambda c: bgdo.build_cell(
                        c[0], c[1], rgb_dir, bgdo.QUARTER, quality, refresh
                    ),
                    cells,
                )
            )

    built = sum(1 for r in results if r["status"] == "ok")
    cached = sum(1 for r in results if r["status"] == "cached")
    empty = sum(1 for r in results if r["status"] == "empty")
    total_bytes = sum(int(r["bytes"]) for r in results)
    for r in results:
        if r["status"] == "ok":
            print(
                f"  detail {r['cell'][0]},{r['cell'][1]}: {r['bytes'] / 1024:.1f} KiB, "
                f"cov {r.get('coverage', 0):.1f}%, {r['seconds']:.1f} s",
                flush=True,
            )
    meta = {
        "version": 1,
        "subdivisionsPerDegree": bgdo.SUBDIV,
        "pagePixels": bgdo.PAGE_PX,
        "quarter": bgdo.QUARTER,
        "source": s2.S2GM_SOURCE,
    }
    bgt.atomic(detail_output / "catalog.json", (json.dumps(meta, indent=2) + "\n").encode("utf-8"))
    print(
        f"Detail ortho done: {built} built, {cached} cached, {empty} empty, "
        f"{total_bytes / 1048576:.2f} MiB in {time.monotonic() - started:.1f} s",
        flush=True,
    )
    return {"total": len(cells), "built": built, "cached": cached, "empty": empty, "bytes": total_bytes}


def _run_with_retries(label: str, fn, attempts: int = 3, delay_s: float = 10.0) -> None:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            fn()
            return
        except Exception as err:  # noqa: BLE001 - retry transient remote COG/S3 failures
            last_error = err
            if attempt >= attempts:
                raise
            print(
                f"{label}: attempt {attempt}/{attempts} failed ({err}); "
                f"retrying in {delay_s:.0f}s (cached scratch preserved)...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay_s)
    if last_error is not None:
        raise last_error


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--detail-output", type=Path, default=None)
    parser.add_argument("--scratch", type=Path, default=DEFAULT_SCRATCH)
    parser.add_argument("--land-mask", type=Path, default=None,
                        help="path to 1' ETOPO1_Ice_g_geotiff.tif or coarse etopo1-global-coarse.gz")
    parser.add_argument("--seed-from", type=Path, action="append", default=[],
                        help="existing geodetic pack directory to pre-seed unchanged intersecting pages")
    parser.add_argument("--no-seed", action="store_true",
                        help="disable automatic sibling pack pre-seeding")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--detail", action="store_true",
                        help="also build 30 m rgb3600 detail ortho for flagship battlefields")
    parser.add_argument("--detail-only", action="store_true",
                        help="build only 30 m rgb3600 detail ortho cells (skip base height/imagery)")
    parser.add_argument("--detail-quality", type=int, default=88)
    parser.add_argument("--heights-only", action="store_true",
                        help="stop after GLO-90 height pages (skip Sentinel-2 imagery)")
    parser.add_argument("--dry-run", action="store_true",
                        help="compute sparse page selection and print summary without building")
    parser.add_argument("--dump-pages", type=Path, default=None,
                        help="optional JSON path to dump computed [west, south] page list")
    args = parser.parse_args(argv)

    if args.workers <= 0:
        parser.error("--workers must be positive")

    config = load_config(args.config)
    detail_output = args.detail_output
    if detail_output is None:
        detail_id = config.get("detailId") or DEFAULT_DETAIL_OUTPUT.name
        detail_output = args.output.parent / detail_id

    if args.detail_only:
        if args.dry_run:
            detail_cells = collect_detail_cells(config, geo_dir=args.output if args.output.is_dir() else None)
            print(
                f"Dry run (--detail-only): detail_cells={len(detail_cells)} across "
                f"{len(config.get('detailBattlefields', ()))} battlefields -> {detail_output}",
                flush=True,
            )
            return 0
        build_detail_pack(
            config,
            geo_dir=args.output,
            detail_output=detail_output,
            workers=args.workers,
            quality=args.detail_quality,
        )
        return 0

    bounds = tuple(int(v) for v in config["bounds"])
    keys, stats = select_pacific_pages(config, land_mask_path=args.land_mask)
    reduction_pct = (1.0 - stats["final"] / stats["dense"]) * 100.0 if stats["dense"] else 0.0

    seed_dirs: list[Path] = list(args.seed_from)
    if not args.no_seed:
        for pack_name in config.get("seedFromPacks", ()):
            candidate = args.output.parent / pack_name
            if candidate.is_dir() and candidate.resolve() != args.output.resolve():
                if candidate not in seed_dirs:
                    seed_dirs.append(candidate)

    print(
        f"Pacific sparse terrain ({config.get('id', 'pacific-geodetic-1942')}): "
        f"bounds={list(bounds)}, dense={stats['dense']}, land={stats['land']}, "
        f"after_exclude={stats['afterExclude']}, final={stats['final']} pages "
        f"({reduction_pct:.1f}% reduction)",
        flush=True,
    )
    if args.dump_pages is not None:
        args.dump_pages.write_text(
            json.dumps([[x, y] for x, y in keys], indent=2) + "\n", encoding="utf-8"
        )

    if args.dry_run:
        detail_cells = collect_detail_cells(config, geo_dir=args.output if args.output.is_dir() else None)
        print(
            f"Dry run: seed_dirs={[str(p) for p in seed_dirs]}, "
            f"detail_cells={len(detail_cells)} -> {detail_output}",
            flush=True,
        )
        return 0

    min_free = bgt.required_free_bytes(len(keys), extend=False)
    for path in (args.scratch, args.output):
        path.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(path).free < min_free:
            parser.error(f"{path}: less than {min_free / 1024**3:.1f} GiB free")

    metadata = bgt.build_catalog_metadata(bounds, selected_pages=keys, force_v2=True)
    started = time.monotonic()

    for src in seed_dirs:
        seeded = seed_from_existing_pack(src, args.output, keys)
        if seeded:
            print(f"Pre-seeded {seeded} intersecting page(s) from {src}", flush=True)

    _run_with_retries(
        "GLO-90 heights",
        lambda: bgt.build_heights(args.output, args.scratch, keys, args.workers),
    )
    heights_elapsed = time.monotonic() - started
    write_pack_license(args.output)
    bgt.atomic(
        args.output / "catalog.json",
        (json.dumps(metadata, indent=2) + "\n").encode("utf-8"),
    )
    print(f"HEIGHTS_READY: {len(keys)} pages in {heights_elapsed:.1f} s", flush=True)

    if not args.heights_only:
        with antimeridian_safe_s2():
            _run_with_retries(
                "Sentinel-2 imagery",
                lambda: bgt.build_imagery(args.output, args.scratch, keys, args.workers),
            )
        write_pack_license(args.output)
        bgt.atomic(
            args.output / "catalog.json",
            (json.dumps(metadata, indent=2) + "\n").encode("utf-8"),
        )
        for layer in [*(f"h{n}" for n in bgt.HEIGHT), *(f"rgb{n}" for n in bgt.PHOTO)]:
            layer_bytes = sum((args.output / layer / f"{x}_{y}.bin").stat().st_size for x, y in keys)
            print(f"{layer}: {len(keys)} pages, {layer_bytes} bytes ({layer_bytes / 1048576:.2f} MiB)", flush=True)

    if args.detail:
        build_detail_pack(
            config,
            geo_dir=args.output,
            detail_output=detail_output,
            workers=args.workers,
            quality=args.detail_quality,
        )

    print(f"Pacific terrain build completed in {time.monotonic() - started:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
