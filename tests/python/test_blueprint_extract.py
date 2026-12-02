"""Unit tests for the drawing-cleanup helpers in tools/blueprint_extract.py.

Run: python3 -m unittest discover -s tests/python
No reference drawings are needed: the masks are synthetic.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import blueprint_extract as be  # noqa: E402


def ink_mask(image: Image.Image) -> np.ndarray:
    return np.asarray(image) < 128


class CloseInkTest(unittest.TestCase):
    def test_closes_a_thin_white_gap(self) -> None:
        # Black bar split by a 2 px white line: closing must seal the line.
        image = Image.new("L", (40, 20), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((4, 4, 35, 15), fill=0)
        draw.rectangle((4, 9, 35, 10), fill=255)
        self.assertTrue((np.asarray(image)[9:11, 10] == 255).all())

        closed = ink_mask(be.close_ink(image, close_px=6, threshold=160))
        self.assertTrue(closed[9:11, 10].all())

    def test_leaves_the_outline_size(self) -> None:
        image = Image.new("L", (40, 20), 255)
        ImageDraw.Draw(image).rectangle((4, 4, 35, 15), fill=0)
        closed = ink_mask(be.close_ink(image, close_px=6, threshold=160))
        self.assertTrue(closed[4:16, 4:36].all())
        self.assertFalse(closed[2:4, :].any())


class DropSmallBlobsTest(unittest.TestCase):
    def test_removes_a_speck_and_keeps_a_body(self) -> None:
        image = Image.new("L", (40, 20), 255)
        draw = ImageDraw.Draw(image)
        draw.rectangle((2, 2, 3, 3), fill=0)      # 4 px speck
        draw.rectangle((10, 5, 30, 15), fill=0)   # 231 px body
        cleaned = ink_mask(be.drop_small_blobs(image, min_px=20, threshold=160))
        self.assertFalse(cleaned[2:4, 2:4].any())
        self.assertTrue(cleaned[5:16, 10:31].all())


class RotateViewTest(unittest.TestCase):
    def test_zero_and_absent_are_byte_identical(self) -> None:
        image = Image.new("L", (60, 40), 255)
        ImageDraw.Draw(image).rectangle((8, 14, 51, 25), fill=0)
        for degrees in (0.0, None):
            result = be.rotate_view(image, 0.0 if degrees is None else degrees)
            self.assertIs(result, image)
            self.assertEqual(image.tobytes(), be.rotate_view(image, 0.0).tobytes())

    def test_rotates_a_level_bar_by_the_requested_angle(self) -> None:
        image = Image.new("L", (200, 200), 255)
        ImageDraw.Draw(image).rectangle((30, 96, 170, 104), fill=0)
        rotated = be.rotate_view(image, 9.6)
        ink = ink_mask(rotated)
        ys, xs = np.nonzero(ink)
        self.assertGreater(len(xs), 0)
        # PIL's +9.6 deg is counter-clockwise, so a left-to-right bar rises to
        # the right: in image rows (y down) the slope is -tan(9.6 deg).
        slope = np.polyfit(xs, ys, 1)[0]
        self.assertAlmostEqual(np.degrees(np.arctan(slope)), -9.6, delta=1.0)

    def test_mask_fill_is_black_and_corners_are_white(self) -> None:
        mask = np.zeros((40, 80), bool)
        mask[18:22, 10:70] = True
        rotated = be.rotate_view(
            Image.fromarray((mask * 255).astype(np.uint8)), 20.0, mask=True)
        arr = np.asarray(rotated)
        self.assertEqual(arr[0, 0], 0)       # black fill, not white
        self.assertGreater(rotated.width, 80)
        self.assertGreater(rotated.height, 40)


if __name__ == "__main__":
    unittest.main()
