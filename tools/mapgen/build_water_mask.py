#!/usr/bin/env python3
"""Build the sea/water correction mask used for below-sea-level land (spec 0010).

Copernicus GLO-30/GLO-90 ship a Water Body Mask (WBM) next to each DEM tile:
0 = no water, 1 = ocean, 2 = lake, 3 = river.  The WBM is the authoritative
sea/lake/river classification, so it is the right source for the Netherlands
polders and the Fens, where the DEM is negative but the ground is dry land.

The mask stores a correction over a fixed Low Countries box rather than a full
sea mask, so everything outside the box keeps the existing height rule and no
other theatre changes.  Inside the box:

* ``1`` (land)  — WBM says no water.  This includes a polder at -5 m and a
  town whose Copernicus DSM reads 1-10 m above its ground; the runtime keeps
  the real height instead of sinking a negative sample.
* ``2`` (water) — the 1944 water overrides: the parts of the IJsselmeer that
  were drained after June 1944 (Eastern/Southern Flevoland) and the planned
  Markerwaard.  Noordoostpolder (drained 1942) and Wieringermeer (1930) stay
  land, matching the June 1944 shoreline.
* ``0`` (unknown) — fall back to the height rule.  This covers the sea, lakes
  and rivers (which the height rule already renders as water) and all terrain
  outside the box.

The output is a compact JSON file with the grid zlib-compressed and base64
encoded, plus the source tile SHA-256 values so the file can be reproduced.
It is a data asset, not a raster: no generated image is committed.

Usage:
    python3 tools/mapgen/build_water_mask.py \
        --out game/assets/water/polder-mask.json

Requires rasterio, numpy, shapely and network access for the first run.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import sys
import urllib.request
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mapgen  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
TERRAIN_META = ROOT / "game" / "assets" / "terrain" / "europe-1944" / "meta.json"
WBM_CACHE = Path.home() / ".cache" / "iron-skies" / "wbm"

# Low Countries + the English lowlands covered by R04/R05/R06.  The box is in
# lon/lat only so it is independent of the UTM origin; the grid itself is local
# metres so the runtime and the structure tools share one coordinate frame.
DEFAULT_BOUNDS_LONLAT = (-1.5, 50.5, 7.5, 53.6)
DEFAULT_CELL_M = 125.0

# June 1944 water.  The polygon is deliberately approximate: it is an era
# override for terrain, not a cadastral boundary.  Noordoostpolder is north of
# 52.6 N and is therefore excluded; Eastern/Southern Flevoland are water here.
FLEVOLAND_1944 = [
    (5.10, 52.20), (5.15, 52.35), (5.20, 52.50), (5.35, 52.60),
    (5.60, 52.62), (5.80, 52.60), (5.92, 52.52), (5.95, 52.35),
    (5.90, 52.20), (5.70, 52.15), (5.45, 52.15), (5.25, 52.15),
]
# The Markerwaard was never drained.  Most of it is already IJsselmeer in the
# modern WBM; the polygon makes the intent explicit and survives a WBM change.
MARKERWAARD_1944 = [
    (5.05, 52.35), (5.20, 52.42), (5.45, 52.50), (5.50, 52.75),
    (5.20, 52.78), (5.05, 52.65),
]
ERA_WATER = [
    ("Flevoland (1944 water)", FLEVOLAND_1944),
    ("Markerwaard (1944 water)", MARKERWAARD_1944),
]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def wbm_path(lat: int, lon: int) -> Path | None:
    """Download the 30 m WBM, falling back to 90 m; None for open ocean."""
    WBM_CACHE.mkdir(parents=True, exist_ok=True)
    for product, tag in (("copernicus-glo30", "10"), ("copernicus-glo90", "30")):
        name = mapgen.dem_tile_name(lat, lon, product).replace("_DEM", "_WBM")
        target = WBM_CACHE / f"{name}.tif"
        if target.exists() and target.stat().st_size > 1_000:
            return target
        base, _, _ = mapgen.DEM_PRODUCTS[product]
        url = f"{base}/{name.rsplit('_WBM', 1)[0]}_DEM/AUXFILES/{name}.tif"
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                data = response.read()
        except Exception:  # noqa: BLE001 - missing tiles are normal over sea
            continue
        target.write_bytes(data)
        return target
    return None


def local_bounds(meta: dict, bounds_lonlat) -> tuple[float, float, float, float]:
    from rasterio.warp import transform as warp_transform

    west, south, east, north = bounds_lonlat
    step = 100
    lons = np.concatenate([np.linspace(west, east, step),
                           np.full(step, east), np.linspace(east, west, step),
                           np.full(step, west)])
    lats = np.concatenate([np.full(step, south), np.linspace(south, north, step),
                           np.full(step, north), np.linspace(north, south, step)])
    xs, ys = warp_transform("EPSG:4326", "EPSG:32630", lons.tolist(), lats.tolist())
    oe = float(meta["origin"]["easting"])
    on = float(meta["origin"]["northing"])
    return (min(xs) - oe, min(ys) - on, max(xs) - oe, max(ys) - on)


def build(meta: dict, bounds_lonlat, cell: float) -> dict:
    from rasterio.crs import CRS
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform as warp_transform
    from shapely.geometry import Point, Polygon
    from shapely.prepared import prep

    oe = float(meta["origin"]["easting"])
    on = float(meta["origin"]["northing"])
    west, south, east, north = local_bounds(meta, bounds_lonlat)
    west = math.floor(west / cell) * cell
    south = math.floor(south / cell) * cell
    east = math.ceil(east / cell) * cell
    north = math.ceil(north / cell) * cell
    width = int(round((east - west) / cell))
    height = int(round((north - south) / cell))
    print(f"grid {width}×{height} at {cell:g} m over "
          f"local ({west:.0f}, {south:.0f})–({east:.0f}, {north:.0f})",
          file=sys.stderr)

    # Row 0 is the north edge, matching the runtime texture layout.
    grid = np.zeros((height, width), dtype=np.uint8)
    transform = from_origin(oe + west, on + north, cell, cell)

    # Cell centres for the era polygons.
    cy, cx = np.mgrid[0:height, 0:width]
    easting = oe + west + (cx + 0.5) * cell
    northing = on + north - (cy + 0.5) * cell
    lons, lats = warp_transform(
        "EPSG:32630", "EPSG:4326",
        easting.ravel().tolist(), northing.ravel().tolist())
    lons = np.asarray(lons).reshape(height, width)
    lats = np.asarray(lats).reshape(height, width)
    overrides = []
    for name, ring in ERA_WATER:
        polygon = Polygon(ring)
        prepared = prep(polygon)
        inside = np.fromiter(
            (prepared.contains(Point(lo, la)) for lo, la in zip(lons.ravel(), lats.ravel())),
            dtype=bool, count=width * height).reshape(height, width)
        grid[inside] = 2
        local_ring = []
        for lon, lat in ring:
            xs, ys = warp_transform("EPSG:4326", "EPSG:32630", [lon], [lat])
            local_ring.append([round(xs[0] - oe, 2), round(ys[0] - on, 2)])
        overrides.append({
            "kind": "water",
            "name": name,
            "ringLocalMeters": local_ring,
            "ringLonLat": [[lon, lat] for lon, lat in ring],
        })
        print(f"  {name}: {int(inside.sum())} cells", file=sys.stderr)

    wbm_cov = np.zeros((height, width), dtype=bool)
    sources = []
    tiles = 0
    for lat in range(math.floor(bounds_lonlat[1]), math.ceil(bounds_lonlat[3])):
        for lon in range(math.floor(bounds_lonlat[0]), math.ceil(bounds_lonlat[2])):
            path = wbm_path(lat, lon)
            if path is None:
                continue
            with mapgen_rasterio_open(path) as source:
                dst = np.full((height, width), 255, dtype=np.uint8)
                reproject(
                    source=source.read(1), destination=dst,
                    src_transform=source.transform, src_crs=source.crs,
                    dst_transform=transform, dst_crs=CRS.from_epsg(32630),
                    resampling=Resampling.nearest, dst_nodata=255)
            seen = dst != 255
            take = seen & ~wbm_cov
            wbm_cov[take] = True
            # WBM 0 is dry land, including a polder at -5 m and a town whose
            # Copernicus DSM reads 1-10 m above the ground. Mark all of it as
            # land so the runtime keeps the real height. Water classes (ocean,
            # lake, river) stay unknown and keep the height/landcover rule.
            set_land = take & (dst == 0) & (grid == 0)
            grid[set_land] = 1
            tiles += 1
            sources.append({"file": path.name, "sha256": sha256(path)})

    print(f"  sources {tiles} WBM tiles; land {int((grid == 1).sum())} cells, "
          f"water override {int((grid == 2).sum())}, unknown {int((grid == 0).sum())}",
          file=sys.stderr)

    raw = grid.tobytes()
    payload = {
        "id": "low-countries-polders-1944",
        "name": "Polders and 1944 IJsselmeer water",
        "cellSizeMeters": cell,
        "boundsLocalMeters": [west, south, east, north],
        "width": width,
        "height": height,
        "rowOrder": "north-to-south",
        "classes": {"0": "unknown", "1": "land", "2": "water"},
        "encoding": "zlib+base64, row 0 = north edge",
        "data": base64.b64encode(zlib.compress(raw, 9)).decode("ascii"),
        "overrides": overrides,
        "sources": sorted(sources, key=lambda item: item["file"]),
        "attribution": ("Copernicus DEM GLO-30/GLO-90 Water Body Mask; "
                        "© DLR e.V. 2010-2014 and © Airbus DS GmbH 2017-2021"),
        "notes": ("Correction mask only. Unknown cells keep the runtime height "
                  "rule; land keeps negative heights; era water overrides the "
                  "modern WBM for the June 1944 IJsselmeer."),
    }
    return payload


def mapgen_rasterio_open(path: Path):
    import rasterio
    return rasterio.open(path)


def check(payload: dict, bounds_lonlat) -> int:
    import base64
    import zlib
    from rasterio.warp import transform as warp_transform

    meta = json.loads(TERRAIN_META.read_text(encoding="utf-8"))
    oe = float(meta["origin"]["easting"])
    on = float(meta["origin"]["northing"])
    width = int(payload["width"])
    height = int(payload["height"])
    cell = float(payload["cellSizeMeters"])
    west, south, east, north = payload["boundsLocalMeters"]
    grid = np.frombuffer(
        zlib.decompress(base64.b64decode(payload["data"])), dtype=np.uint8
    ).reshape(height, width)
    points = {
        "Haarlemmermeer": (52.30, 4.70, 1),
        "Beemster": (52.55, 4.90, 1),
        "Wieringermeer": (52.85, 5.05, 1),
        "Noordoostpolder": (52.70, 5.75, 1),
        "Zuidplaspolder": (52.00, 4.60, 1),
        "Moeres": (51.03, 2.55, 1),
        "Walcheren": (51.50, 3.60, 1),
        "Nieuwpoort polder": (51.10, 2.62, 1),
        "Diksmuide polder": (51.05, 2.82, 1),
        "Dunkirk polder": (51.00, 2.47, 1),
        "Fens": (52.52, 0.20, 1),
        "Romney Marsh": (50.93, 0.95, 1),
        "Flevoland": (52.45, 5.55, 2),
        "Markerwaard": (52.60, 5.30, 2),
        "NorthSea": (52.80, 3.50, 0),
    }
    bad = 0
    for name, (lat, lon, expected) in points.items():
        xs, ys = warp_transform("EPSG:4326", "EPSG:32630", [lon], [lat])
        x = xs[0] - oe
        y = ys[0] - on
        if not (west <= x < east and south <= y < north):
            got = -1
        else:
            col = int((x - west) // cell)
            row = int((north - y) // cell)
            got = int(grid[row, col])
        status = "ok" if got == expected else "FAIL"
        if got != expected:
            bad += 1
        print(f"  {status:4s} {name:18s} class {got} (expected {expected})")
    return bad


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path,
                        default=ROOT / "game" / "assets" / "water" / "polder-mask.json")
    parser.add_argument("--cell-size", type=float, default=DEFAULT_CELL_M)
    parser.add_argument("--check", action="store_true",
                        help="check only an existing output file")
    args = parser.parse_args()

    if args.check:
        payload = json.loads(args.out.read_text(encoding="utf-8"))
        return 1 if check(payload, DEFAULT_BOUNDS_LONLAT) else 0

    meta = json.loads(TERRAIN_META.read_text(encoding="utf-8"))
    payload = build(meta, DEFAULT_BOUNDS_LONLAT, args.cell_size)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size} bytes)", file=sys.stderr)
    return 1 if check(payload, DEFAULT_BOUNDS_LONLAT) else 0


if __name__ == "__main__":
    raise SystemExit(main())
