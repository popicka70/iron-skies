"""Unit tests for build_globe_detail_ortho.py half-degree grid helpers (spec 0021)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_globe_detail_ortho as bgd  # noqa: E402


class GlobeDetailOrthoTests(unittest.TestCase):
    def test_half_degree_cells_and_bounds(self) -> None:
        cells = bgd.half_deg_cells(30.0, 46.0, 31.0, 47.0)
        self.assertEqual(cells, [(60, 92), (61, 92), (60, 93), (61, 93)])
        self.assertEqual(bgd.cell_bounds(61, 92), (30.5, 46.0, 31.0, 46.5))

    def test_negative_longitude_cells(self) -> None:
        cells = bgd.half_deg_cells(-1.0, 49.0, 0.0, 49.5)
        self.assertEqual(cells, [(-2, 98), (-1, 98)])
        self.assertEqual(bgd.cell_bounds(-1, 98), (-0.5, 49.0, 0.0, 49.5))


if __name__ == "__main__":
    unittest.main()
