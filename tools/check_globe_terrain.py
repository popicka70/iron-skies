#!/usr/bin/env python3
"""Verify a geographic terrain catalog, exact shared height posts, and imagery coverage."""

import argparse
import json
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from build_globe_terrain import HEIGHT, PHOTO, pages


def check(root):
    catalog = json.loads((root / "catalog.json").read_text())
    keys = pages(catalog["bounds"])
    w, s, e, n = catalog["bounds"]
    land = observed = 0
    edges = [0] * len(HEIGHT)
    north_edges = {}
    fine, near = HEIGHT[-1], PHOTO[-1]
    centres = ((np.arange(near) + .5) * fine / near).astype(int)
    for x, y in keys:
        if x == w:
            east_edges = {}
        heights = {
            d: np.frombuffer(zlib.decompress((root / f"h{d}" / f"{x}_{y}.bin").read_bytes()),
                             dtype="<i2").reshape(d + 1, d + 1)
            for d in HEIGHT
        }
        for i, d in enumerate(HEIGHT):
            page = heights[d]
            stride = fine // d
            if not np.array_equal(page, heights[fine][::stride, ::stride]):
                raise ValueError(f"{x},{y} h{d}: not nested on the fine lattice")
            for neighbor, edge in ((east_edges.get(d), page[:, 0]),
                                   (north_edges.get((x, d)), page[-1, :])):
                if neighbor is not None:
                    if not np.array_equal(neighbor, edge):
                        raise ValueError(f"{x},{y} h{d}: mismatched shared edge")
                    edges[i] += 1
            east_edges[d] = page[:, -1].copy()
            north_edges[x, d] = page[0, :].copy()
        for d in PHOTO:
            with Image.open(root / f"rgb{d}" / f"{x}_{y}.bin") as photo:
                if photo.size != (d, d) or photo.mode != "RGBA":
                    raise ValueError(f"{x},{y} rgb{d}: expected {d}×{d} RGBA")
                if d == near:
                    dry = heights[fine][np.ix_(centres, centres)] > 1
                    land += int(dry.sum())
                    observed += int(np.count_nonzero(dry & (np.asarray(photo)[..., 3] != 0)))
                else:
                    photo.verify()
    print(f"bounds={w},{s},{e},{n}; {len(keys)} pages per level; exact shared edges {dict(zip(HEIGHT, edges))}")
    print(f"RGB samples with imagery above +1 m terrain: {observed}/{land}"
          + (f" ({observed / land:.5%})" if land else " (no land)"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    check(parser.parse_args().bundle)
