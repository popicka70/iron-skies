"""Byte lock of the structures fixture bundle, for hosts that cannot write the reference bytes.

The two digests in ``test_structures_fixture.py`` come from the reference toolchain (spec 0010: Fedora,
GEOS 3.14.1). GEOS 3.13 of Debian 13 starts the rings of merged block prisms at another corner, so the
same shapes give other bytes. Such a host compares the decoded bundle with ``fixture_content.json``
instead. Every host that ``OTHER_BYTES`` does not list keeps the strict comparison.

After a deliberate change of the builder output, pin the digests on the reference host and renew the
content on any host: ``python3 tests/python/structures_fixture_content.py --write``
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import shapely

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import structures_common as sc  # noqa: E402

CONTENT = ROOT / "tests" / "data" / "structures" / "fixture_content.json"
OTHER_BYTES = {(3, 13)}      # GEOS major.minor known to write other bytes for the same shapes
TOLERANCE_M = 0.001
YAW_TOLERANCE = 1.5 * math.pi / 65535.0    # yaw is stored in 65,535 steps of half a turn


def _area(points) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) / 2.0


def _ring(points) -> list[list[float]]:
    """The same ring, started at its south-west corner."""
    points = [list(p) for p in points]
    start = min(range(len(points)), key=lambda i: (round(points[i][0] + points[i][1], 1), points[i][0]))
    return points[start:] + points[:start]


def _mesh(mesh) -> dict:
    """A prism without its vertex order; the triangles count by the area that they cover."""
    vertices = [p for ring in mesh.rings for p in ring]
    return {"id": mesh.id, "archetype": mesh.archetype, "variant": mesh.variant, "flags": mesh.flags,
            "roof": mesh.roof, "eave": mesh.eave, "elevation": mesh.elevation,
            "rings": [_ring(ring) for ring in mesh.rings], "triangles": len(mesh.triangles),
            "triangleArea": sum(abs(_area([vertices[i] for i in t])) for t in mesh.triangles)}


def content(manifest_path: Path) -> dict:
    """Everything the bundle says, without file sizes and vertex order."""
    manifest = json.loads(manifest_path.read_text())
    counts = manifest["counts"]
    del counts["bytes"], counts["blockBytes"]
    cells = {}
    for entry in manifest["cells"] + manifest["blocks"]:
        del entry["bytes"]
        _, _, records, meshes, lines = sc.decode_cell_full((manifest_path.parent / entry["file"]).read_bytes())
        cells[entry["file"]] = {"records": [vars(r) for r in records], "meshes": [_mesh(m) for m in meshes],
                                "lines": [vars(line) for line in lines]}
    landmarks = json.loads((manifest_path.parent / "landmarks.json").read_text())
    return json.loads(json.dumps({"manifest": manifest, "cells": cells, "landmarks": landmarks}))


def differences(got, want, where: str = "") -> list[str]:
    """Paths at which two contents differ by more than the tolerances."""
    if isinstance(want, dict) and isinstance(got, dict):
        if got.keys() != want.keys():
            return [f"{where}: keys {sorted(got.keys() ^ want.keys())}"]
        return [d for key in want for d in differences(got[key], want[key], f"{where}/{key}")]
    if isinstance(want, list) and isinstance(got, list):
        if len(got) != len(want):
            return [f"{where}: {len(got)} items, expected {len(want)}"]
        return [d for i, pair in enumerate(zip(got, want)) for d in differences(*pair, f"{where}/{i}")]
    if isinstance(want, float) and isinstance(got, (int, float)):
        if where.endswith("/yaw"):
            same = abs(math.remainder(got - want, math.pi)) <= YAW_TOLERANCE
        else:
            same = abs(got - want) <= (0.1 if where.endswith("/triangleArea") else TOLERANCE_M)
    else:
        same = got == want
    return [] if same else [f"{where}: {got!r}, expected {want!r}"]


def assert_reference_bytes(case, manifest_path: Path, digest: str, reference: str,
                           geos: tuple[int, ...] = shapely.geos_version) -> None:
    """The bundle is the reference bundle: byte for byte, or by content on a host of ``OTHER_BYTES``."""
    if digest == reference:
        return
    if tuple(geos[:2]) not in OTHER_BYTES:
        case.assertEqual(digest, reference)
    found = differences(content(manifest_path), json.loads(CONTENT.read_text()))
    case.assertEqual(found, [], "the bundle content differs from tests/data/structures/fixture_content.json")


if __name__ == "__main__":
    if sys.argv[1:] != ["--write"]:
        sys.exit(__doc__)
    import test_structures_fixture as fixture

    fixture.FixtureBuildTests.setUpClass()
    CONTENT.write_text(json.dumps(content(fixture.FixtureBuildTests.manifest_path), indent=1) + "\n")
    fixture.FixtureBuildTests.doClassCleanups()
    print(f"wrote {CONTENT.relative_to(ROOT)}")
