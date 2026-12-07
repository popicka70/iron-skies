#!/usr/bin/env python3
"""Validate a forest bundle (spec 0017).

Checks the manifest, every tile's polygon/ring bounds, the 16 m coverage and leaf
grids, the canopy image, and (with ``--digest``) prints a SHA-256 over the whole
bundle. The builder is deterministic, so two runs on the same inputs produce the
same digest.

    python3 tools/check_forests.py <theatre>/forests/manifest.json
    python3 tools/check_forests.py <theatre>/forests/manifest.json --digest
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
import build_forests as bf  # noqa: E402

TILE_TOLERANCE_M = 2.0


def digest_bundle(directory: Path, manifest: dict) -> str:
    digest = hashlib.sha256()
    digest.update(json.dumps(manifest, sort_keys=True).encode())
    for entry in manifest.get("tiles", []):
        digest.update((directory / "tiles" / entry["file"]).read_bytes())
    canopy = directory / manifest.get("canopyFile", "canopy.png.bin")
    if canopy.exists():
        digest.update(canopy.read_bytes())
    east_file = manifest.get("canopyEastFile")
    if east_file:
        east_path = directory / east_file
        if east_path.exists():
            digest.update(east_path.read_bytes())
    return digest.hexdigest()


def check(manifest_path: Path, digest: bool) -> int:
    directory = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    problems: list[str] = []
    if manifest.get("format") != 1:
        problems.append(f"unknown format {manifest.get('format')!r}")
    if int(manifest.get("tileSizeMeters", 0)) != bf.TILE_M:
        problems.append("tileSizeMeters must be 16000")
    if list(manifest.get("species", [])) != list(bf.SPECIES):
        problems.append("species table differs from the runtime order")

    tiles = manifest.get("tiles", [])
    if not tiles:
        problems.append("no tiles")
    polygons = 0
    swamp_polygons = 0
    forest_cells = 0
    swamp_cells_total = 0
    for entry in tiles:
        path = directory / "tiles" / entry["file"]
        if not path.exists():
            problems.append(f"missing tile {entry['file']}")
            continue
        if path.stat().st_size != int(entry["bytes"]):
            problems.append(f"{entry['file']}: size {path.stat().st_size} "
                            f"!= manifest {entry['bytes']}")
        try:
            data = bf.decode_tile(path.read_bytes())
        except Exception as error:  # noqa: BLE001
            problems.append(f"{entry['file']}: {error}")
            continue

        pieces = data["pieces"]
        if len(pieces) != int(entry.get("polygons", -1)):
            problems.append(f"{entry['file']}: {len(pieces)} polygons "
                            f"!= manifest {entry.get('polygons')}")
        mask_w, mask_h = data["mask"]
        if mask_w != bf.TILE_M // bf.MASK_CELL_M or mask_h != mask_w:
            problems.append(f"{entry['file']}: mask {mask_w}x{mask_h}")
        for piece in pieces:
            polygons += 1
            if piece.get("swamp"):
                swamp_polygons += 1
            if piece["leaf"] not in (0, 1, 2):
                problems.append(f"{entry['file']}: bad leaf {piece['leaf']}")
            if not any(piece["weights"]):
                problems.append(f"{entry['file']}: all-zero species weights")
            if not piece["rings"]:
                problems.append(f"{entry['file']}: polygon without rings")
                continue
            for ring_index, ring in enumerate(piece["rings"]):
                if len(ring) < 3:
                    problems.append(f"{entry['file']}: ring with {len(ring)} points")
                    continue
                if ring[:, 0].min() < -TILE_TOLERANCE_M \
                        or ring[:, 0].max() > bf.TILE_M + TILE_TOLERANCE_M \
                        or ring[:, 1].min() < -TILE_TOLERANCE_M \
                        or ring[:, 1].max() > bf.TILE_M + TILE_TOLERANCE_M:
                    problems.append(
                        f"{entry['file']}: ring outside the tile "
                        f"({ring[:, 0].min()}, {ring[:, 1].min()}).."
                        f"({ring[:, 0].max()}, {ring[:, 1].max()})")
        if data.get("coverage") is not None:
            forest_cells += int(data["coverage"].sum())
        if data.get("swamp_cells") is not None:
            sc = data["swamp_cells"]
            if sc.shape != (mask_w, mask_h):
                problems.append(f"{entry['file']}: swamp mask {sc.shape} != {(mask_w, mask_h)}")
            else:
                swamp_cells_total += int(sc.sum())

    canopy = directory / manifest.get("canopyFile", "canopy.png.bin")
    if not canopy.exists():
        problems.append("canopy image missing")
    else:
        from PIL import Image

        with Image.open(canopy) as image:
            resolution = int(manifest.get("canopyResolution", 0))
            if resolution and image.size != (resolution, resolution):
                problems.append(f"canopy {image.size} != {resolution}x{resolution}")
            if image.mode != "RGB":
                problems.append(f"canopy mode {image.mode}, expected RGB")

    east_file = manifest.get("canopyEastFile")
    if east_file:
        east_path = directory / east_file
        if not east_path.exists():
            problems.append(f"east canopy image missing: {east_file}")
        else:
            from PIL import Image

            with Image.open(east_path) as east_image:
                east_res = manifest.get("canopyEastResolution")
                if isinstance(east_res, list) and len(east_res) == 2:
                    expected_size = (int(east_res[0]), int(east_res[1]))
                    if east_image.size != expected_size:
                        problems.append(
                            f"east canopy {east_image.size} != {expected_size}")
                if east_image.mode != "RGB":
                    problems.append(
                        f"east canopy mode {east_image.mode}, expected RGB")
        east_rect = manifest.get("canopyEastRect")
        if not (isinstance(east_rect, list) and len(east_rect) == 4
                and float(east_rect[2]) > 0 and float(east_rect[3]) > 0):
            problems.append(f"invalid canopyEastRect: {east_rect!r}")

    if problems:
        print(f"FAIL {manifest_path}: {len(problems)} problem(s)")
        for problem in problems[:40]:
            print(f"  - {problem}")
        return 1

    print(f"OK {manifest_path}")
    swamp_note = (f", swamp {swamp_polygons} polygons / "
                  f"{swamp_cells_total / 1_000_000.0:.2f}M cells"
                  if swamp_polygons or swamp_cells_total else "")
    print(f"  tiles {len(tiles)}, polygons {polygons}, "
          f"forest cells {forest_cells / 1_000_000.0:.2f}M{swamp_note}, "
          f"canopy {manifest.get('canopyResolution')} px")
    if digest:
        print(f"  digest {digest_bundle(directory, manifest)}")
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--digest", action="store_true")
    args = parser.parse_args(argv)
    return check(args.manifest, args.digest)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
