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

    def test_bbox_overlaps_catches_ring_crossing_bounds(self) -> None:
        bounds = (10.0, 50.0, 12.0, 52.0)
        # First vertex is outside bounds, but the polygon spans into bounds.
        crossing = [(9.5, 49.5), (10.5, 49.5), (10.5, 50.5), (9.5, 50.5)]
        outside = [(8.0, 48.0), (9.0, 48.0), (9.0, 49.0), (8.0, 49.0)]
        self.assertTrue(bf._bbox_overlaps(bounds, crossing))
        self.assertFalse(bf._bbox_overlaps(bounds, outside))

    def test_per_tile_dedupe_keeps_identical_full_tile_squares_in_adjacent_tiles(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            reg_dir = cache / "r1"
            (reg_dir / "tiles").mkdir(parents=True)
            full_sq = bf.Piece(osm_id=999, leaf=1, weights=(0, 0, 255, 0, 0, 0),
                               rings=[square(0, 0, bf.TILE_M)], height=220)
            blob = bf.encode_tile([full_sq])
            (reg_dir / "tiles" / "t_0_0.bin.gz").write_bytes(blob)
            (reg_dir / "tiles" / "t_1_0.bin.gz").write_bytes(blob)
            manifest = {
                "format": 1, "tool": bf.TOOL_VERSION, "theatre": "r1",
                "tileSizeMeters": bf.TILE_M, "maskCellMeters": bf.MASK_CELL_M,
                "species": list(bf.SPECIES),
                "tiles": [
                    {"x": 0, "y": 0, "file": "t_0_0.bin.gz", "bytes": len(blob), "polygons": 1},
                    {"x": 1, "y": 0, "file": "t_1_0.bin.gz", "bytes": len(blob), "polygons": 1},
                ],
                "counts": {"tiles": 2, "polygons": 2},
            }
            (reg_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            old_cache = bf.REGION_CACHE
            old_px = bf.CANOPY_EUROPE_PX
            try:
                bf.REGION_CACHE = cache
                bf.CANOPY_EUROPE_PX = 64
                out = root / "merged"
                merged = bf.merge_europe_streaming(["r1"], None, out, force=True)
            finally:
                bf.REGION_CACHE = old_cache
                bf.CANOPY_EUROPE_PX = old_px
            self.assertEqual(merged["counts"]["tiles"], 2)
            self.assertEqual(merged["counts"]["polygons"], 2)
            self.assertEqual([t["polygons"] for t in merged["tiles"]], [1, 1])


if __name__ == "__main__":
    unittest.main()
