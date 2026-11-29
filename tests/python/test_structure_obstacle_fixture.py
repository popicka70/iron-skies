"""The committed obstacle fixture matches the Python codec byte for byte.

``tests/data/structures/obstacle-fixture.bin`` is decoded by the C# test
``StructureObstacleTests.Decoder_MatchesPythonCodec``; this test keeps the two
sides honest by regenerating the bytes from the codec.

Run: python3 -m unittest discover -s tests/python
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tests" / "data" / "structures"))

import make_obstacle_fixture as fixture  # noqa: E402
import structures_common as sc  # noqa: E402


class ObstacleFixtureTests(unittest.TestCase):
    def test_fixture_is_byte_identical_to_the_codec(self) -> None:
        self.assertTrue(fixture.FIXTURE.exists(), fixture.FIXTURE)
        self.assertEqual(fixture.FIXTURE.read_bytes(), fixture.build())

    def test_fixture_round_trips_through_the_python_decoder(self) -> None:
        x, y, records, meshes, lines = sc.decode_cell_full(fixture.FIXTURE.read_bytes())
        self.assertEqual((x, y), (3, -4))
        self.assertEqual(len(records), 1)
        self.assertAlmostEqual(records[0].yaw, 0.5, places=4)
        self.assertEqual(records[0].length, 20.0)
        self.assertEqual(records[0].width, 10.0)
        self.assertEqual(records[0].eave, 8.0)
        self.assertEqual(records[0].roof, sc.ROOF_ID["gable"])
        self.assertEqual(len(meshes), 1)
        self.assertEqual(meshes[0].rings[0][2], (30.0, 10.0))
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0].bridge, sc.BRIDGE_ID["stone_arch"])


if __name__ == "__main__":
    unittest.main()
