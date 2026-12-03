#!/usr/bin/env python3
"""Compare legacy centrelines and generated water footprints over installed ortho."""
import argparse
import json
import math
from pathlib import Path
import struct

import numpy as np
from PIL import Image, ImageDraw
from shapely import LineString, Point, box

from build_waterways import TILE, project
from review_water import SITES
from structures_common import TERRAIN_ROOT, ROOT

SIDE = 760
SPAN = 6200


def background(area):
    w, s, e, n = area
    result = Image.new("RGB", (SIDE, SIDE))
    for tid in ("europe-30m-tiles-1944", "europe-90m-tiles-1944", "europe-1944"):
        directory = TERRAIN_ROOT / tid
        if tid == "europe-1944":
            path = directory / "ortho.jpg.bin"
            half = 2_000_000
            entries = [(path, -half, -half, 2 * half)]
        else:
            path = directory / "catalog.json"
            if not path.exists():
                continue
            cfg = json.loads(path.read_text())
            half, size = cfg["halfExtent"], cfg["tileExtentMeters"]
            entries = [(directory / "ortho" / f"tile_{x:02d}_{y:02d}.jpg.bin",
                        x * size - half, half - (y + 1) * size, size)
                       for x in range(math.floor((w + half) / size), math.ceil((e + half) / size))
                       for y in range(math.floor((half - n) / size), math.ceil((half - s) / size))]
        if not entries or not all(p.is_file() for p, *_ in entries):
            continue
        for path, left, bottom, size in entries:
            clip = max(w, left), max(s, bottom), min(e, left + size), min(n, bottom + size)
            a, b, c, d = clip
            x0, y0 = round((a - w) * SIDE / SPAN), round((n - d) * SIDE / SPAN)
            x1, y1 = round((c - w) * SIDE / SPAN), round((n - b) * SIDE / SPAN)
            with Image.open(path) as image:
                scale = image.width / size
                top = bottom + size
                pixels = ((a - left) * scale, (top - d) * scale,
                          (c - left) * scale, (top - b) * scale)
                result.paste(image.resize((x1 - x0, y1 - y0), Image.Resampling.BICUBIC,
                                          box=pixels), (x0, y0))
        return result, tid
    raise FileNotFoundError("no ortho available for review")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pack", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    legacy = json.loads((ROOT / "game/assets/water/europe-rivers.json").read_text())["rivers"]
    for site, coordinates in SITES.items():
        east, north = project([coordinates])[0]
        w, s, e, n = east - SPAN / 2, north - SPAN / 2, east + SPAN / 2, north + SPAN / 2
        image, imagery = background((w, s, e, n))
        clip = box(w, s, e, n)
        layer = Image.new("RGBA", (SIDE, SIDE))
        draw = ImageDraw.Draw(layer)

        def pixel(x, y):
            return (x - w) * SIDE / SPAN, (n - y) * SIDE / SPAN

        tile_count = 0
        for x in range(math.floor(w / TILE), math.ceil(e / TILE)):
            for y in range(math.floor(s / TILE), math.ceil(n / TILE)):
                for directory in args.pack:
                    path = directory / f"{x}_{y}.water"
                    if not path.is_file():
                        continue
                    blob = path.read_bytes()
                    _, vertices, indices = struct.unpack_from("<4sII", blob)
                    xy = np.frombuffer(blob, "<f4", count=vertices * 3, offset=12).reshape(-1, 3)
                    triangles = np.frombuffer(blob, "<u4", count=indices,
                                              offset=12 + 12 * vertices).reshape(-1, 3)
                    for tri in triangles:
                        draw.polygon([pixel(x * TILE + float(a), y * TILE + float(b))
                                      for a, b, _ in xy[tri]], fill=(40, 240, 255, 142))
                    tile_count += 1
                    break
        distances = []
        for river in legacy:
            line = LineString(river["points"]).intersection(clip)
            for geometry in getattr(line, "geoms", (line,)):
                if geometry.geom_type == "LineString" and not geometry.is_empty:
                    draw.line([pixel(*point) for point in geometry.coords],
                              fill=(255, 62, 42, 255), width=3)
                    distances.append((geometry.distance(Point(east, north)), river["name"]))
        output = Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")
        legend = ImageDraw.Draw(output)
        legend.rectangle((0, SIDE - 26, SIDE, SIDE), fill="black")
        legend.text((10, SIDE - 19), f"{site}: red=Natural Earth centreline; cyan=OSM water", fill="white")
        output.save(args.output / f"{site}.jpg", quality=86)
        print(f"{site}: {imagery}, {tile_count} water tiles; nearest legacy: "
              + (f"{min(distances)[1]} {min(distances)[0]:.1f} m" if distances else "none in crop"))


if __name__ == "__main__":
    main()
