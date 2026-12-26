"""Holes and inside-out skin on the aircraft that tools/check_airframe_skin.py holds to a limit (spec 0119)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from check_airframe_skin import find_patches  # noqa: E402


def sheet(y: float, up: bool) -> np.ndarray:
    """Two triangles of a 1 m square at height ``y`` that face up or down."""
    a, b, c, d = (0.0, y, 0.0), (0.0, y, 1.0), (1.0, y, 1.0), (1.0, y, 0.0)
    tri = np.array([(a, b, c), (a, c, d)])
    return tri if up else tri[:, ::-1]


class AirframeSkinTests(unittest.TestCase):
    def test_reviewed_aircraft_have_closed_outward_skin(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_airframe_skin.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def seen_from_above(self, *sheets: np.ndarray) -> list[str]:
        tri = np.concatenate(sheets)
        found = find_patches(tri, np.ones(len(tri), bool), np.full(len(tri), "Skin", dtype=object), "above")
        return [kind for kind, *_ in found]

    def test_skin_that_faces_away_is_a_patch(self) -> None:
        self.assertEqual(self.seen_from_above(sheet(0.0, True)), [])
        self.assertEqual(self.seen_from_above(sheet(0.0, False)), ["inside-out"])

    def test_coincident_twin_closes_the_patch_in_either_order(self) -> None:
        up, down = sheet(0.0, True), sheet(0.0, False)
        self.assertEqual(self.seen_from_above(up, down), [])
        self.assertEqual(self.seen_from_above(down, up), [])

    def test_skin_below_does_not_excuse_a_patch(self) -> None:
        self.assertEqual(self.seen_from_above(sheet(0.0, True), sheet(0.01, False)), ["inside-out"])


if __name__ == "__main__":
    unittest.main()
