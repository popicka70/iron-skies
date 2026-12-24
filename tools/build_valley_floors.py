#!/usr/bin/env python3
"""Build the map of valley floors for fog (spec 0086, step 6).

    python3 tools/build_valley_floors.py [--source DIR] [--out FILE] [--check]

Fog lies on the lowest ground of the surroundings, not at one height above the sea. The server, the AI and
the picture need the same answer, so the map ships with the game instead of being taken from the terrain
packs, which differ between installations. Source: the 500 m heights of theatre europe-500m-1944
(Copernicus DEM GLO-90). Each point gets the lowest height within 1.5 km east-west and north-south,
smoothed over 1 km, on a grid of 2 km.

File (gzip, little endian): magic "ISVF", u16 version, u16 width, u16 height, u16 height step in metres,
f64 spacing, f64 west, f64 south in metres of the game grid (EPSG:32630), then rows from south to north
of i16 differences to the point before; each row starts at 0.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "game/assets/terrain/europe-500m-1944"
OUT = ROOT / "game/assets/weather/catalog/valley-floors.gz"
MAGIC, VERSION, STEP_M = b"ISVF", 1, 4
REACH = 3      # source points on each side: 1.5 km
SIGMA = 2.0    # source points: 1 km
THIN = 4       # 500 m -> 2 km
HEADER = "<4sHHHHddd"


def shifted(a: np.ndarray, by: int, axis: int) -> np.ndarray:
    index = np.clip(np.arange(a.shape[axis]) + by, 0, a.shape[axis] - 1)
    return np.take(a, index, axis)


def lowest_around(a: np.ndarray, reach: int) -> np.ndarray:
    for axis in (0, 1):
        result = a
        for by in range(-reach, reach + 1):
            result = np.minimum(result, shifted(a, by, axis))
        a = result
    return a


def smoothed(a: np.ndarray, sigma: float) -> np.ndarray:
    for axis in (0, 1):
        total, weights = np.zeros_like(a), 0.0
        for by in range(-int(3 * sigma), int(3 * sigma) + 1):
            weight = math.exp(-by * by / (2.0 * sigma * sigma))
            total += weight * shifted(a, by, axis)
            weights += weight
        a = total / weights
    return a


def floors(heights: np.ndarray) -> np.ndarray:
    """Valley floors in steps of STEP_M; the sea and land below it are 0."""
    low = smoothed(lowest_around(heights.astype(np.float32), REACH), SIGMA)[::THIN, ::THIN]
    return np.maximum(np.round(low / STEP_M), 0).astype(np.int16)


def encode(grid: np.ndarray, spacing: float, west: float, south: float) -> bytes:
    head = struct.pack(HEADER, MAGIC, VERSION, grid.shape[1], grid.shape[0], STEP_M, spacing, west, south)
    rows = np.diff(grid, axis=1, prepend=np.int16(0)).astype("<i2").tobytes()
    return gzip.compress(head + rows, 9, mtime=0)


def decode(data: bytes) -> tuple[np.ndarray, float, float, float]:
    raw = gzip.decompress(data)
    magic, version, width, height, step, spacing, west, south = struct.unpack_from(HEADER, raw)
    if magic != MAGIC or version != VERSION:
        raise ValueError("not a map of valley floors")
    rows = np.frombuffer(raw, "<i2", width * height, struct.calcsize(HEADER)).reshape(height, width)
    return np.cumsum(rows, axis=1) * step, spacing, west, south


def build(source: Path) -> bytes:
    meta = json.loads((source / "meta.json").read_text())
    heights = np.fromfile(source / meta["heightmapFile"], "<i2").reshape(meta["height"], meta["width"])
    half = meta["halfExtentMeters"]
    return encode(floors(heights), meta["spacingMeters"] * THIN,
                  meta["origin"]["easting"] - half, meta["origin"]["northing"] - half)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="only read the shipped file")
    args = parser.parse_args()
    if not args.check:
        args.out.write_bytes(build(args.source))
    grid, spacing, west, south = decode(args.out.read_bytes())
    print(f"{args.out.name}: {args.out.stat().st_size} bytes, {grid.shape[1]}x{grid.shape[0]} points of "
          f"{spacing:.0f} m from {west:.0f}, {south:.0f}; highest floor {grid.max()} m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
