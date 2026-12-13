#!/usr/bin/env python3
"""Tests for build-time waterborne structure filtering (england.toml / build_structures)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[2]
MAPGEN_DIR = ROOT / "tools" / "mapgen"
if str(MAPGEN_DIR) not in sys.path:
    sys.path.insert(0, str(MAPGEN_DIR))

import build_structures  # noqa: E402
import structures_common  # noqa: E402


def _make_fp(way_id: int, tags: dict, area_m2: float = 200.0) -> build_structures.Footprint:
    side = area_m2 ** 0.5
    poly = box(0.0, 0.0, side, side)
    area_id = way_id << 1
    return build_structures.Footprint(
        id=area_id << 3,
        tags=tags,
        polygon=poly,
        ghsl=1.0,
    )


class TestWaterBuildingFilter(unittest.TestCase):
    def setUp(self) -> None:
        self.england = structures_common.load_era("england")
        self.normandy = structures_common.load_era("normandy")

    def test_drops_waterborne_and_floating_structures_in_england(self) -> None:
        hms_belfast = _make_fp(
            5006061,
            {
                "building": "ship",
                "historic": "ship",
                "man_made": "ship",
                "height": "41",
                "name": "HMS Belfast",
            },
            area_m2=148.5 * 21.8,
        )
        self.assertIsNotNone(build_structures.drop_reason(hms_belfast, self.england))

        houseboat = _make_fp(
            202433668,
            {"building": "houseboat", "name": "The Harpy Houseboat"},
            area_m2=24.5 * 9.0,
        )
        self.assertEqual(build_structures.drop_reason(houseboat, self.england), "drop_building:houseboat")

        pier_bridge = _make_fp(203711143, {"building": "bridge", "building:levels": "1"}, area_m2=180.0)
        self.assertEqual(build_structures.drop_reason(pier_bridge, self.england), "drop_building:bridge")

        floating_pier = _make_fp(999001, {"building": "yes", "floating": "yes"}, area_m2=150.0)
        self.assertEqual(build_structures.drop_reason(floating_pier, self.england), "drop_floating")

        man_made_pier = _make_fp(999002, {"building": "yes", "man_made": "pier"}, area_m2=250.0)
        self.assertEqual(build_structures.drop_reason(man_made_pier, self.england), "drop_man_made:pier")

    def test_keeps_legitimate_historic_land_buildings_and_leaves_normandy_untouched(self) -> None:
        cathedral = _make_fp(
            1001,
            {"building": "cathedral", "historic": "monument", "name": "St Paul's Cathedral"},
            area_m2=3000.0,
        )
        self.assertIsNone(build_structures.drop_reason(cathedral, self.england))

        lighthouse = _make_fp(1002, {"building": "yes", "man_made": "lighthouse"}, area_m2=120.0)
        self.assertIsNone(build_structures.drop_reason(lighthouse, self.england))

        # Regions without the opt-in waterborne [drop] lists keep previous behavior.
        houseboat = _make_fp(202433668, {"building": "houseboat"}, area_m2=220.0)
        self.assertIsNone(build_structures.drop_reason(houseboat, self.normandy))


if __name__ == "__main__":
    unittest.main()
