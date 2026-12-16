#!/usr/bin/env python3
"""Rebuild a single-file regional ortho image from clean 30 m Sentinel-2 tiles.

Composites all overlapping ``europe-30m-tiles-1944/ortho/tile_XX_YY.jpg.bin`` tiles
at full 30 m resolution, downsamples with Lanczos resampling to the bundle's target
``orthoSize`` with exact sub-pixel world alignment, and fills any ocean-only tiles
absent from the 30 m catalog from existing non-hole pixels or the continental
``europe-1944/ortho.jpg.bin`` fallback. Writes both ``ortho.jpg.bin`` and ``ortho.jpg``
byte-identically.

Usage:
    python3 tools/rebuild_regional_ortho.py --bundle game/assets/terrain/france-northwest-1944
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TILES_BUNDLE = ROOT / "game" / "assets" / "terrain" / "europe-30m-tiles-1944"
DEFAULT_BASE_BUNDLE = ROOT / "game" / "assets" / "terrain" / "europe-1944"
FILL_COLOUR = np.array([164, 201, 131], dtype=np.int16)


def rebuild_bundle_ortho(
    bundle_dir: Path,
    tiles_bundle: Path = DEFAULT_TILES_BUNDLE,
    base_bundle: Path = DEFAULT_BASE_BUNDLE,
    quality: int = 92,
) -> Path:
    """Rebuild ``ortho.jpg.bin`` (and ``ortho.jpg``) for a regional bundle."""
    meta_path = bundle_dir / "meta.json"
    if not meta_path.is_file():
        raise FileNotFoundError(f"Missing bundle meta.json: {meta_path}")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    base_meta_path = base_bundle / "meta.json"
    base_meta = json.loads(base_meta_path.read_text(encoding="utf-8"))

    cat_path = tiles_bundle / "catalog.json"
    if not cat_path.is_file():
        raise FileNotFoundError(f"Missing 30m tile catalog: {cat_path}")
    catalog = json.loads(cat_path.read_text(encoding="utf-8"))

    reg_origin_e = float(meta["origin"]["easting"])
    reg_origin_n = float(meta["origin"]["northing"])
    base_origin_e = float(base_meta["origin"]["easting"])
    base_origin_n = float(base_meta["origin"]["northing"])
    offset_e = reg_origin_e - base_origin_e
    offset_n = reg_origin_n - base_origin_n

    half = float(meta["halfExtentMeters"])
    ortho_size = int(meta.get("orthoSize", 4096))
    ortho_file = str(meta.get("orthoFile", "ortho.jpg.bin"))

    west_e = offset_e - half
    east_e = offset_e + half
    south_n = offset_n - half
    north_n = offset_n + half
    span_m = 2.0 * half

    cat_half = float(catalog["halfExtent"])
    spacing = float(catalog["spacing"])
    tile_stride = int(catalog["tileStride"])
    tile_size = int(catalog["tileSize"])
    tile_extent = tile_stride * spacing

    tx0 = math.floor((west_e + cat_half) / tile_extent)
    tx1 = math.floor((east_e - 1e-6 + cat_half) / tile_extent)
    ty0 = math.floor((cat_half - north_n) / tile_extent)
    ty1 = math.floor((cat_half - (south_n + 1e-6)) / tile_extent)

    canvas_px = math.ceil(span_m / spacing) + 1
    canvas = np.zeros((canvas_px, canvas_px, 3), dtype=np.uint8)
    covered_30m = np.zeros((canvas_px, canvas_px), dtype=bool)

    ortho_dir = tiles_bundle / "ortho"
    used_tiles = 0
    for ty in range(ty0, ty1 + 1):
        tile_north = cat_half - ty * tile_extent
        for tx in range(tx0, tx1 + 1):
            tile_path = ortho_dir / f"tile_{tx:02d}_{ty:02d}.jpg.bin"
            if not tile_path.is_file():
                continue
            tile_west = -cat_half + tx * tile_extent
            with Image.open(tile_path) as im:
                arr = np.asarray(im.convert("RGB"), dtype=np.uint8)

            # Map tile samples into [0, canvas_px)
            dx = round((tile_west - west_e) / spacing)
            dy = round((north_n - tile_north) / spacing)

            sx0 = max(0, -dx)
            sy0 = max(0, -dy)
            sx1 = min(arr.shape[1], canvas_px - dx)
            sy1 = min(arr.shape[0], canvas_px - dy)
            if sx0 >= sx1 or sy0 >= sy1:
                continue

            cx0 = dx + sx0
            cy0 = dy + sy0
            cx1 = dx + sx1
            cy1 = dy + sy1
            canvas[cy0:cy1, cx0:cx1] = arr[sy0:sy1, sx0:sx1]
            covered_30m[cy0:cy1, cx0:cx1] = True
            used_tiles += 1

    if used_tiles == 0:
        raise RuntimeError(f"No overlapping 30m ortho tiles found in {ortho_dir}")

    exact_box = (0.0, 0.0, span_m / spacing, span_m / spacing)
    out_img = Image.fromarray(canvas, mode="RGB").resize(
        (ortho_size, ortho_size),
        resample=Image.Resampling.LANCZOS,
        box=exact_box,
    )
    out_arr = np.asarray(out_img, dtype=np.uint8).copy()

    # Downsample coverage conservatively so boundary pixels without 30m tiles use fallback.
    cov_img = Image.fromarray(covered_30m.astype(np.uint8) * 255, mode="L").resize(
        (ortho_size, ortho_size),
        resample=Image.Resampling.BILINEAR,
        box=exact_box,
    )
    covered_out = np.asarray(cov_img) >= 250

    if not covered_out.all():
        # Build continental fallback cropped to the regional bounds
        base_ortho_path = base_bundle / str(base_meta.get("orthoFile", "ortho.jpg.bin"))
        base_half = float(base_meta["halfExtentMeters"])
        with Image.open(base_ortho_path) as base_im:
            base_rgb = base_im.convert("RGB")
            bw, bh = base_rgb.size
            bx0 = (west_e + base_half) / (2.0 * base_half) * bw
            bx1 = (east_e + base_half) / (2.0 * base_half) * bw
            by0 = (base_half - north_n) / (2.0 * base_half) * bh
            by1 = (base_half - south_n) / (2.0 * base_half) * bh
            fallback_img = base_rgb.resize(
                (ortho_size, ortho_size),
                resample=Image.Resampling.BICUBIC,
                box=(bx0, by0, bx1, by1),
            )
            fallback_arr = np.asarray(fallback_img, dtype=np.uint8)

        out_path = bundle_dir / ortho_file
        if out_path.is_file():
            with Image.open(out_path) as old_im:
                old_arr = np.asarray(
                    old_im.convert("RGB").resize((ortho_size, ortho_size), Image.Resampling.BILINEAR),
                    dtype=np.uint8,
                )
            old_fill = np.abs(old_arr.astype(np.int16) - FILL_COLOUR).max(axis=2) <= 12
            keep_old = (~covered_out) & (~old_fill)
            use_base = (~covered_out) & old_fill
            out_arr[keep_old] = old_arr[keep_old]
            out_arr[use_base] = fallback_arr[use_base]
        else:
            out_arr[~covered_out] = fallback_arr[~covered_out]

    out_path = bundle_dir / ortho_file
    tmp_path = out_path.with_name(out_path.name + ".tmp")
    Image.fromarray(out_arr, mode="RGB").save(
        tmp_path, format="JPEG", quality=quality, subsampling=0, optimize=True
    )
    tmp_path.replace(out_path)

    if ortho_file.endswith(".jpg.bin"):
        sibling = bundle_dir / ortho_file[:-4]
        shutil.copy2(out_path, sibling)

    print(
        f"Rebuilt {out_path} ({ortho_size}x{ortho_size}) from {used_tiles} 30m tiles "
        f"(30m coverage={covered_out.mean() * 100:.2f}%)"
    )
    return out_path


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--tiles-bundle", type=Path, default=DEFAULT_TILES_BUNDLE)
    parser.add_argument("--base-bundle", type=Path, default=DEFAULT_BASE_BUNDLE)
    parser.add_argument("--quality", type=int, default=92)
    args = parser.parse_args(argv)
    rebuild_bundle_ortho(args.bundle, args.tiles_bundle, args.base_bundle, args.quality)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
