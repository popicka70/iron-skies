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


if __name__ == "__main__":
    unittest.main()
