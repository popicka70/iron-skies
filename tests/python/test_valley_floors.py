"""Spec 0086: the map of valley floors for fog."""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_valley_floors as floors  # noqa: E402


class ValleyFloors(unittest.TestCase):
    def test_a_narrow_valley_keeps_its_floor(self):
        heights = np.full((81, 81), 1800, np.int16)
        heights[:, 39:42] = 600  # 1.5 km wide
        grid = floors.floors(heights) * floors.STEP_M
        self.assertLess(abs(int(grid[10, 10]) - 600), 100)
        self.assertEqual(int(grid[10, 2]), 1800)

    def test_the_sea_is_zero_and_the_file_reads_back(self):
        rng = np.random.default_rng(3)
        grid = rng.integers(0, 900, (7, 11)).astype(np.int16)
        read, spacing, west, south = floors.decode(floors.encode(grid, 2000.0, -5.0, 7.0))
        self.assertTrue(np.array_equal(read, grid * floors.STEP_M))
        self.assertEqual((spacing, west, south), (2000.0, -5.0, 7.0))
        self.assertEqual(int(floors.floors(np.full((9, 9), -60, np.int16)).max()), 0)

    def test_the_shipped_file_covers_europe(self):
        grid, spacing, _, _ = floors.decode(floors.OUT.read_bytes())
        self.assertEqual((grid.shape, spacing), ((2001, 2001), 2000.0))
        self.assertGreater(int(grid.max()), 2000)


if __name__ == "__main__":
    unittest.main()
