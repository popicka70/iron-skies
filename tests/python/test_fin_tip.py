"""Side outline of the fin tip (tools/check_fin_tip.py)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_fin_tip  # noqa: E402


def wall(points: list[tuple[float, float]]) -> np.ndarray:
    """Upright sheet below the line through ``points`` (z, y); z points to the tail."""
    out = []
    for (z0, y0), (z1, y1) in zip(points, points[1:]):
        a, b, c, d = (0.0, 0.0, z0), (0.0, y0, z0), (0.0, y1, z1), (0.0, 0.0, z1)
        out += [(a, b, c), (a, c, d)]
    return np.array(out)


class FinTipTests(unittest.TestCase):
    def test_authored_tips_have_no_notch_in_any_lod(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_fin_tip.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for lod in range(3):
            self.assertIn(f"ok   la7_lod{lod}", result.stdout)

    def depth(self, fin: list[tuple[float, float]], rudder: list[tuple[float, float]]) -> float:
        parts = [wall(fin), wall(rudder)]
        found = check_fin_tip.notch(np.concatenate(parts), np.array(["Fin"] * len(parts[0]) + ["Rudder"] * len(parts[1])))
        assert found is not None
        return found[0]

    def test_a_round_tip_passes_and_a_step_at_the_hinge_does_not(self) -> None:
        rudder = [(5.0, 1.50), (5.1, 1.50), (5.3, 1.40), (5.6, 1.0)]
        self.assertLess(self.depth([(4.0, 0.7), (4.9, 1.46), (5.0, 1.50)], rudder), 1.0)
        self.assertLess(self.depth([(4.0, 0.7), (4.9, 1.46), (4.997, 1.499)], rudder), 2.0)  # 3 mm hinge gap
        self.assertGreater(self.depth([(4.0, 0.7), (4.95, 1.42), (4.951, 1.50), (5.0, 1.50)], rudder), 30.0)

    def test_twin_fins_are_skipped(self) -> None:
        tri = wall([(5.0, 1.5), (5.5, 1.0)]) + np.array((2.0, 0.0, 0.0))
        self.assertIsNone(check_fin_tip.notch(tri, np.array(["Rudder"] * len(tri))))


if __name__ == "__main__":
    unittest.main()
