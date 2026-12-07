#!/usr/bin/env python3
"""Audit both sides of installed WS01 seams; never modify a pack."""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import struct

import numpy as np
from shapely import LineString, box, union_all

from structures_common import ROOT, TERRAIN_ROOT

TILE = 8000
RIVERS = {"seine": "Seine", "rhine": "Rhine", "thames": "Thames",
          "loire": "Loire", "meuse": "Maas"}


def discover(terrain):
    tiles = {}
    priorities = {}
    manifests = {}
    for path in sorted(terrain.glob("water-*/water/manifest.json")):
        manifest = json.loads(path.read_text())
        manifests[path.parent.parent.name] = manifest.get("connectivity", {})
        owned = {tuple(coord) for coord in manifest.get("ownedTiles", ())}
        for x, y in manifest["tiles"]:
            tile = path.parent / f"{x}_{y}.water"
            prio = 1 if (x, y) in owned else 0
            if prio > priorities.get((x, y), -1) and tile.is_file():
                tiles[(x, y)] = tile
                priorities[(x, y)] = prio
    return tiles, manifests


def read_tile(path):
    data = path.read_bytes()
    magic, vertices, indices = struct.unpack_from("<4sII", data)
    if magic != b"WS01" or len(data) != 12 + vertices * 12 + indices * 4 or indices % 3:
        raise ValueError(f"Invalid WS01 tile: {path}")
    return (np.frombuffer(data, "<f4", count=vertices * 3, offset=12).reshape(-1, 3),
            np.frombuffer(data, "<u4", offset=12 + vertices * 12).reshape(-1, 3))


@lru_cache(maxsize=256)
def edges(path):
    vertices, triangles = read_tile(path)
    pairs = triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    result = {}
    for axis in (0, 1):
        coords = vertices[pairs, axis]
        for side in (0, TILE):
            on_border = pairs[np.all(abs(coords - side) < 0.001, axis=1)]
            segments = vertices[on_border][:, :, [1 - axis, 2]]
            result[axis, side] = sorted(
                (float(a[0]), float(b[0]), float(a[1]), float(b[1]))
                 for aa, bb in segments
                 for a, b in [(aa, bb) if aa[0] <= bb[0] else (bb, aa)]
                 if b[0] > a[0])
    return result


def seam(left, right, clips):
    """Partition a seam at every triangle and clip endpoint."""
    for lo, hi in clips:
        endpoints = sorted({lo, hi} | {t for s in (*left, *right) for t in s[:2] if lo < t < hi})
        cursors = [0, 0]
        for a, b in zip(endpoints, endpoints[1:]):
            mid = (a + b) / 2
            active = []
            for i, segments in enumerate((left, right)):
                while cursors[i] < len(segments) and segments[cursors[i]][1] <= mid:
                    cursors[i] += 1
                k = cursors[i]
                active.append(segments[k] if k < len(segments) and segments[k][0] <= mid else None)
            status = (active[0] is not None, active[1] is not None)
            dz = 0.0
            if all(status):
                def height(t, segment):
                    x, y, h, j = segment
                    return h + (j - h) * (t - x) / (y - x)
                dz = max(abs(height(t, active[0]) - height(t, active[1])) for t in (a, b))
            yield a, b, status, dz


def spans(gaps):
    merged = []
    for a, b in gaps:
        if merged and a <= merged[-1][1] + 1e-4:
            merged[-1] = merged[-1][0], b
        else:
            merged.append((a, b))
    return [b - a for a, b in merged]


def audit(tiles, corridor, *, include_crossings=False):
    w, s, e, n = corridor.bounds
    counts = {"wetSeams": 0, "crossProviderSeams": 0, "widthMismatchCountOver1m": 0,
              "maxWidthMismatchM": 0.0, "heightMismatchSeamsOver1m": 0,
              "maxHeightMismatchM": 0.0, "openSeamsWithoutNeighbour": 0}
    if include_crossings:
        counts["crossings"] = []
    for x in range(math.floor(w / TILE), math.floor(e / TILE) + 1):
        for y in range(math.floor(s / TILE), math.floor(n / TILE) + 1):
            path = tiles.get((x, y))
            for axis, key in enumerate(((x + 1, y), (x, y + 1))):
                other = tiles.get(key)
                if path is None and other is None:
                    continue
                baseline = (y if axis == 0 else x) * TILE
                a = ((x + 1) * TILE, baseline) if axis == 0 else (baseline, (y + 1) * TILE)
                b = (a[0], a[1] + TILE) if axis == 0 else (a[0] + TILE, a[1])
                intersected = corridor.intersection(LineString([a, b]))
                clips = [(g.bounds[1-axis] - baseline, g.bounds[3-axis] - baseline)
                         for g in getattr(intersected, "geoms", (intersected,))
                         if g.geom_type == "LineString" and not g.is_empty]
                if not clips:
                    continue
                left = edges(path)[axis, TILE] if path else []
                right = edges(other)[axis, 0] if other else []
                sections = list(seam(left, right, sorted(clips)))
                if not any(any(status) for _, _, status, _ in sections):
                    continue
                if not (path and other):
                    counts["openSeamsWithoutNeighbour"] += 1
                    continue
                counts["wetSeams"] += 1
                counts["crossProviderSeams"] += path.parent != other.parent
                gaps = spans((a, b) for a, b, status, _ in sections if status[0] != status[1])
                if include_crossings:
                    widths = spans((a, b) for a, b, status, _ in sections if all(status))
                    counts["crossings"].append({
                        "tiles": [[x, y], list(key)],
                        "sharedWetSpansM": [round(width, 3) for width in widths],
                    })
                counts["widthMismatchCountOver1m"] += sum(gap > 1 for gap in gaps)
                widest = max(gaps, default=0.0)
                if widest > counts["maxWidthMismatchM"]:
                    counts["maxWidthMismatchM"] = widest
                    counts["maxWidthMismatchAt"] = [[x, y], list(key),
                        path.parent.parent.name, other.parent.parent.name]
                vertical = max(dz for _, _, _, dz in sections)
                counts["heightMismatchSeamsOver1m"] += vertical > 1
                if vertical > counts["maxHeightMismatchM"]:
                    counts["maxHeightMismatchM"] = vertical
                    counts["maxHeightMismatchAt"] = [[x, y], list(key),
                        path.parent.parent.name, other.parent.parent.name]
    return counts


def legacy_bleed(tiles, lines):
    count, max_depth = 0, 0.0
    for river in lines:
        half = max(2, river["width"] / 2)
        for a, b in zip(river["points"], river["points"][1:]):
            if math.dist(a, b) < 1:
                continue
            line = LineString((a, b))
            w, s, e, n = line.bounds
            for x in range(math.floor(w / TILE), math.ceil(e / TILE)):
                for y in range(math.floor(s / TILE), math.ceil(n / TILE)):
                    if (x, y) in tiles:
                        continue
                    piece = line.intersection(box(x * TILE, y * TILE, (x+1) * TILE, (y+1) * TILE))
                    for part in getattr(piece, "geoms", (piece,)):
                        if part.geom_type != "LineString" or part.is_empty:
                            continue
                        ribbon = part.buffer(half, cap_style="flat")
                        for u in range(x-1, x+2):
                            for v in range(y-1, y+2):
                                if (u, v) not in tiles:
                                    continue
                                covered = box(u*TILE, v*TILE, (u+1)*TILE, (v+1)*TILE)
                                spill = ribbon.intersection(covered)
                                if spill.area > 1:
                                    count += 1
                                    max_depth = max(max_depth, spill.hausdorff_distance(
                                        spill.intersection(covered.boundary)))
    return {"ribbonTileSpillCountOver1m2": count, "maxSpillDepthM": round(max_depth, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--terrain", type=Path, default=TERRAIN_ROOT)
    parser.add_argument("--corridor-km", type=float, default=6)
    parser.add_argument("--line", metavar="E,N;E,N;...",
                        help="audit a local-metre polyline instead of the continental rivers")
    args = parser.parse_args()
    if not math.isfinite(args.corridor_km) or args.corridor_km <= 0:
        parser.error("--corridor-km must be positive and finite")
    tiles, topology = discover(args.terrain)
    if not tiles:
        parser.error("no installed water tiles")
    if args.line is not None:
        try:
            points = [tuple(map(float, item.split(","))) for item in args.line.split(";")]
            if (len(set(points)) < 2 or any(len(p) != 2 or not all(map(math.isfinite, p))
                                            for p in points)):
                raise ValueError
        except ValueError:
            parser.error("--line requires at least two distinct finite E,N pairs")
        print(json.dumps(audit(tiles, LineString(points).buffer(args.corridor_km * 1000),
                               include_crossings=True)))
        return
    rivers = json.loads((ROOT / "game/assets/water/europe-rivers.json").read_text())["rivers"]
    for name, label in RIVERS.items():
        lines = [r for r in rivers if r["name"] == label]
        corridor = union_all([LineString(r["points"]).buffer(args.corridor_km * 1000)
                              for r in lines])
        report = {"river": name, **audit(tiles, corridor), **legacy_bleed(tiles, lines)}
        report["sourceTopology"] = {
            pack: {alias: row for alias, row in measurements.items()
                   if label.casefold() in alias.casefold().split("|")
                   or name.casefold() in alias.casefold().split("|")}
            for pack, measurements in topology.items()
            if any(label.casefold() in alias.casefold().split("|")
                   or name.casefold() in alias.casefold().split("|") for alias in measurements)
        }
        print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
