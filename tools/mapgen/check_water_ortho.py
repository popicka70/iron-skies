#!/usr/bin/env python3
"""Compare installed bank and native Sentinel-2 dark-band centres on fixed transects."""
import argparse
from functools import lru_cache
import json
import math

import numpy as np
from PIL import Image
from shapely import LineString, line_merge, polygons, union_all

from build_waterways import project
from check_water_seams import TILE, discover, read_tile
from structures_common import TERRAIN_ROOT

# Choose single, relatively broad reaches with land at both ends of each transect.
TRANSECTS = {
    "seine-rouen": ((1.091, 49.422), (1.091, 49.442)),
    "rhine-cologne": ((6.952, 50.938), (6.992, 50.938)),
    "thames-london": ((-0.076, 51.495), (-0.076, 51.519)),
    "loire-tours": ((0.696, 47.384), (0.696, 47.417)),
    "meuse-givet": ((4.79, 50.16), (4.88, 50.16)),
}
MEUSE_BORDER = {f"meuse-{lat}": ((4.83, lat), (4.97, lat))
                for lat in (50.22, 50.244, 50.25, 50.26, 50.27)}


@lru_cache(maxsize=8)
def open_ortho(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def ortho_band(path, line, left, right, half, size):
    # Sample through the native nearest pixel, not the upsampled comparison sheet.
    # A dilated bank interval admits photo/vector disagreement, without allowing
    # an unrelated dark strip on the other side of a town to win.
    distances = np.linspace(max(0, left - 420), min(line.length, right + 420),
                            math.ceil((right - left + 840) / 5))
    colors, spacing = [], []
    for metre in distances:
        p = line.interpolate(metre)
        i, j = math.floor((p.x + half) / size), math.floor((half - p.y) / size)
        im = open_ortho(path / f"tile_{i:02d}_{j:02d}.jpg.bin")
        u, v = (p.x + half) / size - i, (half - p.y) / size - j
        h, w, _ = im.shape
        colors.append(im[int(v*h), int(u*w)])
        spacing.append(size / w)
    colors = np.asarray(colors)
    luma = colors @ [0.299, 0.587, 0.114]
    flank = np.median(luma[(distances < left - 120) | (distances > right + 120)])
    base = np.min(luma)
    if not flank - base >= 12:
        return {"nativePixelM": round(max(spacing), 1), "result": "no reliable dark band"}
    dark = luma <= base + 0.35 * (flank - base)
    groups = np.split(np.flatnonzero(dark), np.where(np.diff(np.flatnonzero(dark)) > 1)[0] + 1)
    group = max(groups, key=len)
    photo = (distances[group[0]] + distances[group[-1]]) / 2
    return {"nativePixelM": round(max(spacing), 1), "photoCentreM": round(photo, 1),
            "photoMinusVectorM": round(photo - (left + right) / 2, 1),
            "lumaContrast": round(flank - base, 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meuse-border", action="store_true",
                        help="inspect the cross-border pack overlap downstream of Givet")
    args = parser.parse_args()
    tiles, _ = discover(TERRAIN_ROOT)
    detail = TERRAIN_ROOT / "europe-30m-tiles-1944"
    cfg = json.loads((detail / "catalog.json").read_text())
    for name, points in (MEUSE_BORDER if args.meuse_border else TRANSECTS).items():
        line = LineString(project(points))
        w, s, e, n = line.bounds
        wet = []
        for x in range(math.floor(w / TILE), math.floor(e / TILE) + 1):
            for y in range(math.floor(s / TILE), math.floor(n / TILE) + 1):
                path = tiles.get((x, y))
                if path is None:
                    continue
                v, tri = read_tile(path)
                xy = v[tri, :2].astype(float) + [x * TILE, y * TILE]
                low, high = xy.min(axis=1), xy.max(axis=1)
                overlaps = (high[:, 0] >= w) & (low[:, 0] <= e) & (high[:, 1] >= s) & (low[:, 1] <= n)
                wet.extend(poly.intersection(line) for poly in polygons(xy[overlaps]))
        footprint = union_all(wet)
        parts = [g for g in getattr(footprint, "geoms", (footprint,))
                 if g.geom_type == "LineString" and not g.is_empty]
        if not parts:
            print(json.dumps({"site": name, "result": "no vector water on transect"}))
            continue
        # Merge triangle subsegments before choosing the main continuous band.
        merged = line_merge(union_all(parts))
        main_band = max(getattr(merged, "geoms", (merged,)), key=lambda g: g.length)
        a, b = sorted(line.project(main_band.interpolate(k, normalized=True)) for k in (0, 1))
        print(json.dumps({"site": name, "vectorWidthM": round(b - a, 1),
                          "vectorCentreM": round((a + b) / 2, 1),
                          **ortho_band(detail / "ortho", line, a, b,
                                       cfg["halfExtent"], cfg["tileExtentMeters"])}))


if __name__ == "__main__":
    main()
