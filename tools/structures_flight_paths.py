#!/usr/bin/env python3
"""Emit fixed-altitude flight paths over the densest parts of a structures region.

The performance review used to fly with ``--air-start``, whose autopilot climbs
to roughly 800 m, so an intended "150 m over Caen" run never happened and the
result depended on the autopilot. This tool reads a region's
``structures/manifest.json``, picks the ``count`` densest 2 km cells by record
count (at least 6 km apart, so the passes do not overlap), and writes one
straight 16 km pass through each cell centre plus one path chaining all
centres. ``scenes/Main.tscn -- --structures-test paths.json`` flies them
kinematically at the requested speed and height above ground (spec 0010 P12,
spec 0009 step 16b).

    python3 tools/structures_flight_paths.py --theatre normandy-1944 > paths.json
    python3 tools/structures_flight_paths.py --theatre normandy-1944 --count 2 \
        --agl 150 --speed 120
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MIN_SEPARATION_M = 6000.0
PASS_LENGTH_M = 16000.0


def manifest_path(theatre: str) -> Path:
    return ROOT / "game" / "assets" / "terrain" / theatre / "structures" / "manifest.json"


def load_manifest(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data.get("cells"):
        raise ValueError(f"{path}: manifest has no cells")
    return data


def cell_centre(cell: dict, cell_size: float) -> tuple[float, float]:
    """Centre of a 2 km cell on the global grid, in local eastings/northings."""
    return ((cell["x"] + 0.5) * cell_size, (cell["y"] + 0.5) * cell_size)


def select_cells(manifest: dict, count: int) -> list[dict]:
    """Return the ``count`` densest cells, at least 6 km apart and deterministic.

    Density is the manifest record count. Ties break on the cell grid position so
    the same bundle always yields the same paths.
    """
    cell_size = float(manifest["cellSizeMeters"])
    candidates = sorted(
        manifest["cells"],
        key=lambda cell: (-int(cell["records"]), int(cell["x"]), int(cell["y"])),
    )
    selected: list[dict] = []
    centres: list[tuple[float, float]] = []
    for cell in candidates:
        centre = cell_centre(cell, cell_size)
        if all(
            math.hypot(centre[0] - other[0], centre[1] - other[1])
            >= MIN_SEPARATION_M
            for other in centres
        ):
            selected.append(cell)
            centres.append(centre)
        if len(selected) == count:
            break
    return selected


def _unit(dx: float, dy: float) -> tuple[float, float]:
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return (1.0, 0.0)
    return (dx / length, dy / length)


def _round_point(point: tuple[float, float]) -> list[float]:
    return [round(point[0], 3), round(point[1], 3)]


def plan_paths(
    manifest: dict,
    count: int = 3,
    agl_m: float = 150.0,
    speed_ms: float = 130.0,
) -> dict:
    """Build the path JSON for a manifest (pure; unit-tested with synthetic data)."""
    cell_size = float(manifest["cellSizeMeters"])
    cells = select_cells(manifest, count)
    centres = [cell_centre(cell, cell_size) for cell in cells]
    paths: list[dict] = []
    for index, centre in enumerate(centres):
        if len(centres) == 1:
            direction = (1.0, 0.0)
        elif index + 1 < len(centres):
            following = centres[index + 1]
            direction = _unit(following[0] - centre[0], following[1] - centre[1])
        else:
            previous = centres[index - 1]
            direction = _unit(centre[0] - previous[0], centre[1] - previous[1])
        half = PASS_LENGTH_M * 0.5
        start = (centre[0] - direction[0] * half, centre[1] - direction[1] * half)
        end = (centre[0] + direction[0] * half, centre[1] + direction[1] * half)
        paths.append(
            {
                "name": f"cell_{int(cells[index]['x'])}_{int(cells[index]['y'])}",
                "points": [_round_point(start), _round_point(end)],
            }
        )

    if len(centres) >= 2:
        paths.append(
            {
                "name": "chain",
                "points": [_round_point(centre) for centre in centres],
            }
        )

    return {
        "theatre": manifest.get("theatre", ""),
        "agl_m": float(agl_m),
        "speed_ms": float(speed_ms),
        "paths": paths,
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--theatre", required=True,
                        help="region id, e.g. normandy-1944")
    parser.add_argument("--count", type=int, default=3,
                        help="number of densest cells to fly (default 3)")
    parser.add_argument("--agl", type=float, default=150.0,
                        help="height above ground in metres (default 150)")
    parser.add_argument("--speed", type=float, default=130.0,
                        help="true airspeed in m/s (default 130; the full default "
                             "3-pass + chain run is 613 s at 120 m/s, over the 600 s gate)")
    parser.add_argument("--manifest", type=Path, default=None,
                        help="override the bundle manifest path (tests/debug)")
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count must be at least 1")

    path = args.manifest or manifest_path(args.theatre)
    try:
        manifest = load_manifest(path)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    result = plan_paths(manifest, args.count, args.agl, args.speed)
    if not result["paths"]:
        print("error: no cells selected", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
