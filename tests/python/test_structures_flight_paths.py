"""Unit tests for the scripted structures flight-path generator (spec 0010 P12).

Run: python3 -m unittest discover -s tests/python
Synthetic manifest only; no bundle or terrain data.
"""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import structures_flight_paths as fp  # noqa: E402


def synthetic_manifest() -> dict:
    return {
        "theatre": "test-1944",
        "cellSizeMeters": 2000.0,
        "cells": [
            {"x": 0, "y": 0, "records": 100},
            {"x": 1, "y": 0, "records": 95},   # adjacent: excluded
            {"x": 2, "y": 0, "records": 90},   # 4 km away: excluded
            {"x": 3, "y": 0, "records": 85},   # exactly 6 km away: kept
            {"x": 0, "y": 3, "records": 80},   # 6 km away: kept
            {"x": 5, "y": 5, "records": 70},
        ],
    }


class SelectCellTests(unittest.TestCase):
    def test_densest_cells_are_at_least_six_km_apart(self) -> None:
        cells = fp.select_cells(synthetic_manifest(), 3)
        self.assertEqual([(cell["x"], cell["y"]) for cell in cells],
                         [(0, 0), (3, 0), (0, 3)])
        centres = [fp.cell_centre(cell, 2000.0) for cell in cells]
        for index, centre in enumerate(centres):
            for other in centres[index + 1:]:
                self.assertGreaterEqual(
                    math.hypot(centre[0] - other[0], centre[1] - other[1]),
                    fp.MIN_SEPARATION_M,
                )

    def test_ties_break_on_the_grid_position(self) -> None:
        manifest = {
            "cellSizeMeters": 2000.0,
            "cells": [
                {"x": 4, "y": 1, "records": 10},
                {"x": 2, "y": 9, "records": 10},
            ],
        }
        cells = fp.select_cells(manifest, 1)
        self.assertEqual((cells[0]["x"], cells[0]["y"]), (2, 9))


class PlanPathTests(unittest.TestCase):
    def test_each_dense_cell_gets_a_sixteen_km_pass_through_its_centre(self) -> None:
        result = fp.plan_paths(synthetic_manifest(), count=3, agl_m=150.0, speed_ms=120.0)
        self.assertEqual(result["theatre"], "test-1944")
        self.assertEqual(result["agl_m"], 150.0)
        self.assertEqual(result["speed_ms"], 120.0)
        passes = result["paths"][:-1]
        self.assertEqual(len(passes), 3)

        centres = [(1000.0, 1000.0), (7000.0, 1000.0), (1000.0, 7000.0)]
        for path, centre in zip(passes, centres):
            self.assertEqual(len(path["points"]), 2)
            start, end = path["points"]
            length = math.hypot(end[0] - start[0], end[1] - start[1])
            self.assertAlmostEqual(length, 16000.0, places=2)
            self.assertAlmostEqual((start[0] + end[0]) * 0.5, centre[0], places=2)
            self.assertAlmostEqual((start[1] + end[1]) * 0.5, centre[1], places=2)

        # The first pass heads through the next-densest centre (east).
        self.assertLess(passes[0]["points"][0][0], passes[0]["points"][1][0])
        self.assertAlmostEqual(passes[0]["points"][0][1],
                               passes[0]["points"][1][1], places=2)

    def test_one_path_chains_every_centre(self) -> None:
        result = fp.plan_paths(synthetic_manifest(), count=3)
        chain = result["paths"][-1]
        self.assertEqual(chain["name"], "chain")
        self.assertEqual(chain["points"],
                         [[1000.0, 1000.0], [7000.0, 1000.0], [1000.0, 7000.0]])

    def test_single_cell_pass_heads_east(self) -> None:
        result = fp.plan_paths(synthetic_manifest(), count=1)
        self.assertEqual(len(result["paths"]), 1)
        start, end = result["paths"][0]["points"]
        self.assertAlmostEqual(start[0] + 8000.0, end[0] - 8000.0, places=2)
        self.assertAlmostEqual(start[1], end[1], places=2)

    def test_plan_is_deterministic(self) -> None:
        manifest = synthetic_manifest()
        self.assertEqual(
            fp.plan_paths(manifest, count=3),
            fp.plan_paths(manifest, count=3),
        )


if __name__ == "__main__":
    unittest.main()
