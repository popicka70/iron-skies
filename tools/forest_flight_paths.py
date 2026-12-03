#!/usr/bin/env python3
"""Emit fixed-altitude forest review paths (spec 0017).

Picks the densest forest patch near a named review site from a forest bundle and
writes a straight east-west pass through it, in the format read by
``scenes/Main.tscn -- --forests-test paths.json``.

    python3 tools/forest_flight_paths.py --theatre europe-1944 \
        --sites ardennes,blackforest,normandy --agl 150 > paths.json

The three review sites are fixed in local UTM 30N game metres, matching the
screenshot poses in the spec. ``--sites all`` uses every known site.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
import build_forests as bf  # noqa: E402

TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
SITES = {
    "ardennes": (434000.0, 120000.0),
    "blackforest": (645000.0, -89000.0),
    "normandy": (-12000.0, -9000.0),
}
SEARCH_RADIUS_M = 24000.0
PASS_LENGTH_M = 8000.0


def tile_for(manifest: dict, east: float, north: float) -> dict | None:
    tx = math.floor(east / bf.TILE_M)
    ty = math.floor(north / bf.TILE_M)
    for entry in manifest.get("tiles", []):
        if entry["x"] == tx and entry["y"] == ty:
            return entry
    return None


def densest_centre(directory: Path, manifest: dict, east: float,
                   north: float, half_extent: float) -> tuple[float, float, float] | None:
    """(east, north, coverage fraction) of the densest 2 km block near a site."""
    best: tuple[float, float, float] | None = None
    block = 2000.0
    margin = PASS_LENGTH_M * 0.5 + block
    for entry in manifest.get("tiles", []):
        tile_e = (entry["x"] + 0.5) * bf.TILE_M
        tile_n = (entry["y"] + 0.5) * bf.TILE_M
        if math.hypot(tile_e - east, tile_n - north) > SEARCH_RADIUS_M + bf.TILE_M:
            continue
        data = bf.decode_tile((directory / "tiles" / entry["file"]).read_bytes())
        coverage = data["coverage"]
        cells = bf.TILE_M // bf.MASK_CELL_M
        stride = int(block / bf.MASK_CELL_M)
        sums = coverage.reshape(cells // stride, stride, cells // stride,
                                stride).sum(axis=(1, 3))
        for by in range(sums.shape[0]):
            for bx in range(sums.shape[1]):
                cell_e = entry["x"] * bf.TILE_M + (bx + 0.5) * block
                cell_n = entry["y"] * bf.TILE_M + (by + 0.5) * block
                if math.hypot(cell_e - east, cell_n - north) > SEARCH_RADIUS_M:
                    continue
                if abs(cell_e) > half_extent - margin \
                        or abs(cell_n) > half_extent - margin:
                    continue
                fraction = float(sums[by, bx]) / (stride * stride)
                if best is None or fraction > best[2]:
                    best = (cell_e, cell_n, fraction)
    return best


def plan_paths(directory: Path, manifest: dict, sites: list[str],
               agl_m: float, speed_ms: float, half_extent: float) -> dict:
    paths = []
    for name in sites:
        east, north = SITES[name]
        centre = densest_centre(directory, manifest, east, north, half_extent)
        if centre is None:
            continue
        half = PASS_LENGTH_M * 0.5
        paths.append({
            "name": f"{name}_{int(centre[0])}_{int(centre[1])}",
            "points": [[round(centre[0] - half, 1), round(centre[1], 1)],
                       [round(centre[0] + half, 1), round(centre[1], 1)]],
            "coverage": round(centre[2], 4),
        })
    return {
        "theatre": manifest.get("theatre", ""),
        "agl_m": float(agl_m),
        "speed_ms": float(speed_ms),
        "paths": paths,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theatre", default="europe-1944")
    parser.add_argument("--sites", default="ardennes,blackforest,normandy")
    parser.add_argument("--agl", type=float, default=150.0)
    parser.add_argument("--speed", type=float, default=120.0)
    parser.add_argument("--manifest", type=Path, default=None)
    args = parser.parse_args(argv)
    directory = (args.manifest.parent if args.manifest is not None else
                 TERRAIN_ROOT / args.theatre / "forests")
    manifest_path = args.manifest or directory / "manifest.json"
    if not manifest_path.exists():
        print(f"error: no forest manifest at {manifest_path}", file=sys.stderr)
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sites = list(SITES) if args.sites == "all" else [
        name.strip() for name in args.sites.split(",") if name.strip()]
    unknown = [name for name in sites if name not in SITES]
    if unknown:
        print(f"error: unknown sites {unknown}", file=sys.stderr)
        return 1
    meta_path = directory.parent / "meta.json"
    half_extent = 2_000_000.0
    if meta_path.exists():
        half_extent = float(json.loads(meta_path.read_text())["halfExtentMeters"])
    result = plan_paths(directory, manifest, sites, args.agl, args.speed, half_extent)
    if not result["paths"]:
        print("error: no forest found near the requested sites", file=sys.stderr)
        return 1
    for path in result["paths"]:
        print(f"{path['name']}: coverage {path['coverage']}", file=sys.stderr)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
