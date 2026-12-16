"""Unit tests for tools/check_ortho_tiles.py single-file and tiled bundle checks."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_ortho_tiles as checker  # noqa: E402


class CheckOrthoTilesTests(unittest.TestCase):
    def test_single_file_bundle_detects_fill_colour_holes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            arr = np.full((128, 128, 3), 72, dtype=np.uint8)
            arr[:32, :32] = np.array([164, 201, 131], dtype=np.uint8)
            Image.fromarray(arr, mode="RGB").save(bundle / "ortho.jpg.bin", format="JPEG", quality=95)
            rc = checker.main([str(bundle), "--max-fill-percent", "0.5"])
            self.assertEqual(rc, 1)

    def test_single_file_bundle_passes_clean_ortho(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp)
            rng = np.random.default_rng(42)
            arr = rng.integers(35, 110, size=(128, 128, 3), dtype=np.uint8)
            Image.fromarray(arr, mode="RGB").save(bundle / "ortho.jpg.bin", format="JPEG", quality=92)
            rc = checker.main([str(bundle), "--max-fill-percent", "0.5"])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
