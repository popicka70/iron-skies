"""Holes and inside-out skin on the aircraft that tools/check_airframe_skin.py holds to a limit (spec 0119)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_airframe_skin  # noqa: E402
import check_cockpit_parts  # noqa: E402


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
        found = check_airframe_skin.find_patches(tri, np.ones(len(tri), bool), np.full(len(tri), "Skin", dtype=object), "above")
        return [kind for kind, *_ in found]

    def test_regions_join_by_sides_not_corners(self) -> None:
        mask = np.array([[1, 0, 1, 0], [1, 1, 1, 0], [0, 0, 0, 1]], bool)
        region = check_airframe_skin._regions(mask)
        self.assertEqual(len(np.unique(region[:2][mask[:2]])), 1)  # a U joins in its lower row
        self.assertNotIn(region[2, 3], region[:2])
        self.assertTrue((region[~mask] == 0).all())

    def test_skin_that_faces_away_is_a_patch(self) -> None:
        self.assertEqual(self.seen_from_above(sheet(0.0, True)), [])
        self.assertEqual(self.seen_from_above(sheet(0.0, False)), ["inside-out"])

    def test_coincident_twin_closes_the_patch_in_either_order(self) -> None:
        up, down = sheet(0.0, True), sheet(0.0, False)
        self.assertEqual(self.seen_from_above(up, down), [])
        self.assertEqual(self.seen_from_above(down, up), [])

    def test_skin_below_does_not_excuse_a_patch(self) -> None:
        self.assertEqual(self.seen_from_above(sheet(0.0, True), sheet(0.01, False)), ["inside-out"])

    def test_a_file_that_is_not_a_glb_is_named(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            glb = Path(tmp) / "a.glb"
            glb.write_text("version https://git-lfs.github.com/spec/v1\noid sha256:0\nsize 9\n")
            for read in (check_airframe_skin.load, check_cockpit_parts.geometry_hash):
                with self.assertRaisesRegex(ValueError, "git lfs pull"):
                    read(glb)


if __name__ == "__main__":
    unittest.main()
