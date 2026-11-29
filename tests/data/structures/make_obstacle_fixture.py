"""Builds the tiny v2 cell fixture used by the engine-free obstacle tests.

The same bytes are decoded by C# (StructureCell) and Python
(structures_common.decode_cell_full); ``test_structure_obstacle_fixture.py``
regenerates them and asserts the committed file is identical. Run directly to
refresh the fixture:

    python3 tests/data/structures/make_obstacle_fixture.py
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import structures_common as sc  # noqa: E402

FIXTURE = HERE / "obstacle-fixture.bin"


def build() -> bytes:
    records = [
        sc.Record(
            id=42,
            east=100.0,
            north=200.0,
            elevation=30.0,
            yaw=0.5,
            length=20.0,
            width=10.0,
            eave=8.0,
            roof=sc.ROOF_ID["gable"],
            pitch=40,
            archetype=sc.ARCHETYPE_ID["church"],
            variant=3,
            flags=sc.FLAG_LANDMARK,
        )
    ]
    meshes = [
        sc.Mesh(
            id=43,
            archetype=sc.ARCHETYPE_ID["house"],
            variant=2,
            flags=sc.FLAG_EXTRUDED,
            roof=sc.ROOF_ID["flat"],
            eave=6.0,
            elevation=30.0,
            rings=[[(0.0, 0.0), (30.0, 0.0), (30.0, 10.0), (0.0, 10.0)]],
            triangles=[(0, 1, 2), (0, 2, 3)],
        )
    ]
    lines = [
        sc.Line(
            kind=sc.LINE_KIND_ID["tertiary"],
            flags=sc.LINE_BRIDGE,
            bridge=sc.BRIDGE_ID["stone_arch"],
            width=6.0,
            points=[(0.0, 0.0), (40.0, 0.0), (80.0, 10.0)],
        )
    ]
    return sc.encode_cell(3, -4, records, meshes, lines)


if __name__ == "__main__":
    FIXTURE.write_bytes(build())
    print(f"wrote {FIXTURE} ({FIXTURE.stat().st_size} bytes)")
