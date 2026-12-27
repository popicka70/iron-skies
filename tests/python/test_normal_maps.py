"""Sign of the relief in the exterior normal maps (tools/check_normal_maps.py)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_normal_maps  # noqa: E402

SIZE = 512


def skin(shift: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Height of a skin with panel lines and rivets, and paint that is dark where the skin is low, moved by ``shift`` pixels."""
    y, x = np.mgrid[:SIZE, :SIZE]
    line = np.minimum(np.abs(x % 64 - 32), np.abs(y % 64 - 32))
    rivet = np.hypot(x % 16 - 8, y % 16 - 8)
    height = -np.exp(-(line / 1.5) ** 2) - 0.6 * np.exp(-(rivet / 1.5) ** 2)
    return height, np.roll(150 + 40 * height, (shift, shift), (0, 1))


def measure(red: int = 1, green: int = 1, shift: int = 0) -> check_normal_maps.Relief:
    height, paint = skin(shift)
    down, right = np.gradient(height)
    # Right for glTF: the normal leans against the slope, and green points up while the rows run down.
    normal = np.stack([-right * red, down * green, np.ones_like(height)], -1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return check_normal_maps.measure(Image.fromarray(((normal * 0.5 + 0.5) * 255).round().astype(np.uint8)),
                                     Image.fromarray(paint.astype(np.uint8)))


class NormalMapTests(unittest.TestCase):
    def test_no_aircraft_has_an_inverted_normal_map(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_normal_maps.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreaterEqual(result.stdout.count("ok  "), 47, result.stdout)

    def test_grooves_are_right(self) -> None:
        r = measure()
        self.assertEqual(r.problems, [])
        self.assertGreater(min(r.curl, r.u, r.v), 0.9)

    def test_inverted_green_is_found(self) -> None:
        r = measure(green=-1)
        self.assertLess(r.curl, -0.9)
        self.assertGreater(r.u, 0.9)
        self.assertLess(r.v, -0.9)
        self.assertEqual(len(r.problems), 2)

    def test_inverted_green_is_found_without_the_help_of_the_paint(self) -> None:
        r = measure(green=-1, shift=5)
        self.assertFalse(check_normal_maps.clear(r.u) or check_normal_maps.clear(r.v), r)
        self.assertEqual(r.problems, ["one texture axis is inverted against the other"])

    def test_both_axes_inverted_is_found_by_the_paint(self) -> None:
        r = measure(red=-1, green=-1)
        self.assertGreater(r.curl, 0.9)
        self.assertEqual(r.problems, ["lines across u are ridges", "lines across v are ridges"])

    def test_paint_that_does_not_follow_the_relief_decides_nothing(self) -> None:
        r = measure(shift=5)
        self.assertFalse(check_normal_maps.clear(r.u) or check_normal_maps.clear(r.v), r)
        self.assertEqual(r.problems, [])

    def test_a_flat_map_is_reported(self) -> None:
        flat = Image.new("RGB", (SIZE, SIZE), (128, 128, 255))
        self.assertEqual(check_normal_maps.measure(flat, flat).problems, ["too little relief to measure"])


if __name__ == "__main__":
    unittest.main()
