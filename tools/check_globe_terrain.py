#!/usr/bin/env python3
"""Verify a geographic terrain catalog, exact shared height posts, and imagery coverage."""

import argparse
import json
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

from build_globe_terrain import HEIGHT, PHOTO, catalog_pages, wrap_lon_deg


def check(root):
    catalog = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    version = catalog.get("version", 1)
    if version not in (1, 2):
        raise ValueError(f"unsupported catalog version: {version}")
    w, s, e, n = catalog["bounds"]
    keys = catalog_pages(catalog)
    key_set = set(keys)
    land = observed = 0
    edges = [0] * len(HEIGHT)
    pending_east = {}
    pending_west = {}
    pending_north = {}
    pending_south = {}
    fine, near = HEIGHT[-1], PHOTO[-1]
    centres = ((np.arange(near) + .5) * fine / near).astype(int)
    for x, y in keys:
        west_x = wrap_lon_deg(x - 1)
        east_x = wrap_lon_deg(x + 1)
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
            left = page[:, 0]
            right = page[:, -1]
            top = page[0, :]
            bottom = page[-1, :]
            if (west_x, y, d) in pending_east:
                if not np.array_equal(pending_east.pop((west_x, y, d)), left):
                    raise ValueError(f"{x},{y} h{d}: mismatched shared west edge with {west_x},{y}")
                edges[i] += 1
            elif (west_x, y) in key_set:
                pending_west[(x, y, d)] = left.copy()
            if (east_x, y, d) in pending_west:
                if not np.array_equal(pending_west.pop((east_x, y, d)), right):
                    raise ValueError(f"{x},{y} h{d}: mismatched shared east edge with {east_x},{y}")
                edges[i] += 1
            elif (east_x, y) in key_set:
                pending_east[(x, y, d)] = right.copy()
            if (x, y - 1, d) in pending_north:
                if not np.array_equal(pending_north.pop((x, y - 1, d)), bottom):
                    raise ValueError(f"{x},{y} h{d}: mismatched shared south edge with {x},{y - 1}")
                edges[i] += 1
            elif (x, y - 1) in key_set:
                pending_south[(x, y, d)] = bottom.copy()
            if (x, y + 1, d) in pending_south:
                if not np.array_equal(pending_south.pop((x, y + 1, d)), top):
                    raise ValueError(f"{x},{y} h{d}: mismatched shared north edge with {x},{y + 1}")
                edges[i] += 1
            elif (x, y + 1) in key_set:
                pending_north[(x, y, d)] = top.copy()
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
    mode = "sparse" if "pages" in catalog else "dense"
    print(f"version={version} ({mode}) bounds={w},{s},{e},{n}; {len(keys)} pages per level; "
          f"exact shared edges {dict(zip(HEIGHT, edges))}")
    print(f"RGB samples with imagery above +1 m terrain: {observed}/{land}"
          + (f" ({observed / land:.5%})" if land else " (no land)"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    check(parser.parse_args().bundle)
