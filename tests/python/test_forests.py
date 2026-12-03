"""Forest bundle encode/decode and checker tests (spec 0017).

Run: python3 -m unittest discover -s tests/python
Synthetic tiles only; no terrain data or PBFs.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_forests as bf  # noqa: E402
import check_forests as cf  # noqa: E402


def square(x: float, y: float, size: float) -> np.ndarray:
    return np.asarray([[x, y], [x + size, y], [x + size, y + size], [x, y + size]],
                      dtype="float64")


class ForestTileTests(unittest.TestCase):
    def piece(self) -> bf.Piece:
        hole = square(1600, 1600, 400)[::-1]
        return bf.Piece(osm_id=42, leaf=1, weights=(10, 20, 30, 40, 50, 60),
                        rings=[square(1000, 1000, 1600), hole], height=200)

    def test_roundtrip_keeps_polygons_and_grids(self) -> None:
        blob = bf.encode_tile([self.piece()])
        decoded = bf.decode_tile(blob)
        self.assertEqual(len(decoded["pieces"]), 1)
        piece = decoded["pieces"][0]
        self.assertEqual(piece["osm_id"], 42)
        self.assertEqual(piece["leaf"], 1)
        self.assertEqual(tuple(piece["weights"]), (10, 20, 30, 40, 50, 60))
        self.assertEqual(len(piece["rings"]), 2)
        self.assertEqual(piece["rings"][0][0].tolist(), [1000, 1000])
        # The coverage grid is 1000 x 1000 at 16 m; the outer square covers
        # 100 x 100 cells and the 400 m hole removes 25 x 25 cells.
        self.assertGreater(int(decoded["coverage"].sum()), 9000)
        self.assertEqual(int(decoded["leaf_cells"][70, 70]), 1)
        self.assertEqual(int(decoded["leaf_cells"][110, 110]), 3)

    def test_encoding_is_byte_deterministic(self) -> None:
        first = bf.encode_tile([self.piece()])
        second = bf.encode_tile([self.piece()])
        self.assertEqual(first, second)

    def test_checker_accepts_a_synthetic_bundle(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tiles").mkdir()
            blob = bf.encode_tile([self.piece()])
            (root / "tiles" / "t_0_0.bin.gz").write_bytes(blob)
            Image.new("RGB", (64, 64), (255, 32, 0)).save(
                root / "canopy.png.bin", format="PNG")
            manifest = {
                "format": 1,
                "theatre": "fixture",
                "tileSizeMeters": bf.TILE_M,
                "maskCellMeters": bf.MASK_CELL_M,
                "species": list(bf.SPECIES),
                "canopyFile": "canopy.png.bin",
                "canopyResolution": 64,
                "tiles": [{"x": 0, "y": 0, "file": "t_0_0.bin.gz",
                           "bytes": len(blob), "polygons": 1}],
            }
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cf.check(path, digest=True), 0)
            self.assertIn("digest", out.getvalue())

    def test_checker_rejects_an_out_of_tile_ring(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "tiles").mkdir()
            piece = bf.Piece(osm_id=7, leaf=0, weights=(255, 0, 0, 0, 0, 0),
                             rings=[square(15000, 15000, 2000)])
            blob = bf.encode_tile([piece])
            (root / "tiles" / "t_0_0.bin.gz").write_bytes(blob)
            from PIL import Image

            Image.new("RGB", (32, 32), (255, 0, 0)).save(
                root / "canopy.png.bin", format="PNG")
            manifest = {
                "format": 1, "tileSizeMeters": bf.TILE_M,
                "species": list(bf.SPECIES), "canopyFile": "canopy.png.bin",
                "canopyResolution": 32,
                "tiles": [{"x": 0, "y": 0, "file": "t_0_0.bin.gz",
                           "bytes": len(blob), "polygons": 1}],
            }
            path = root / "manifest.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cf.check(path, digest=False), 1)
            self.assertIn("outside the tile", out.getvalue())


if __name__ == "__main__":
    unittest.main()
