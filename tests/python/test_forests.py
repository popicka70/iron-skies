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
            # In-square only merge must not emit an east canopy page (absent = off).
            self.assertNotIn("canopyEastFile", merged)
            self.assertFalse((out / "canopy_east.png.bin").exists())

    def test_beyond_square_merge_writes_east_canopy_and_passes_checker(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            reg_dir = cache / "east_reg"
            (reg_dir / "tiles").mkdir(parents=True)
            # Tile (134, 43) is Kyiv (~2,155 km E, 691 km N), beyond x = 125.
            west_piece = bf.Piece(osm_id=1, leaf=0, weights=(255, 0, 0, 0, 0, 0),
                                  rings=[square(1000, 1000, 12000)], height=180)
            east_piece = bf.Piece(osm_id=2, leaf=1, weights=(0, 0, 255, 0, 0, 0),
                                  rings=[square(0, 0, 16000)], height=220)
            b_west = bf.encode_tile([west_piece])
            b_east = bf.encode_tile([east_piece])
            (reg_dir / "tiles" / "t_0_0.bin.gz").write_bytes(b_west)
            (reg_dir / "tiles" / "t_134_43.bin.gz").write_bytes(b_east)
            manifest = {
                "format": 1, "tool": bf.TOOL_VERSION, "theatre": "east_reg",
                "tileSizeMeters": bf.TILE_M, "maskCellMeters": bf.MASK_CELL_M,
                "species": list(bf.SPECIES),
                "tiles": [
                    {"x": 0, "y": 0, "file": "t_0_0.bin.gz", "bytes": len(b_west), "polygons": 1},
                    {"x": 134, "y": 43, "file": "t_134_43.bin.gz", "bytes": len(b_east), "polygons": 1},
                ],
                "counts": {"tiles": 2, "polygons": 2},
            }
            (reg_dir / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            old_cache = bf.REGION_CACHE
            old_px = bf.CANOPY_EUROPE_PX
            try:
                bf.REGION_CACHE = cache
                bf.CANOPY_EUROPE_PX = 128
                out = root / "merged_east"
                merged = bf.merge_europe_streaming(["east_reg"], None, out, force=True)
            finally:
                bf.REGION_CACHE = old_cache
                bf.CANOPY_EUROPE_PX = old_px

            self.assertEqual(merged["canopyEastFile"], "canopy_east.png.bin")
            self.assertEqual(merged["canopyEastResolution"], [64, 128])
            self.assertEqual(merged["canopyEastRect"], list(bf.CANOPY_EAST_RECT))
            east_path = out / "canopy_east.png.bin"
            self.assertTrue(east_path.exists())
            with Image.open(east_path) as im:
                self.assertEqual(im.size, (64, 128))
                arr = np.asarray(im)
                # Tile (134, 43) should paint non-zero red coverage into the east page.
                self.assertGreater(int(arr[..., 0].max()), 0)

            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                self.assertEqual(cf.check(out / "manifest.json", digest=True), 0)
            self.assertIn("digest", out_buf.getvalue())

            # Deleting canopy_east.png.bin when referenced must fail the checker.
            east_path.unlink()
            err_buf = io.StringIO()
            with contextlib.redirect_stdout(err_buf):
                self.assertEqual(cf.check(out / "manifest.json", digest=False), 1)
            self.assertIn("east canopy image missing", err_buf.getvalue())

    def test_canopy_area_averaging_does_not_inflate_small_parks(self) -> None:
        # A 200 m x 200 m urban park inside one 976.6 m canopy pixel covers
        # ~4.2 % of the pixel; area-averaging must keep R near ~11 rather than
        # saturating the whole pixel to 255 as binary polygon rasterizing did.
        cov_acc = np.zeros((4096, 2048), dtype=np.float32)
        h_acc = np.zeros_like(cov_acc)
        c_acc = np.zeros_like(cov_acc)
        park = bf.Piece(osm_id=101, leaf=0, weights=(128, 127, 0, 0, 0, 0),
                        rings=[square(2000, 2000, 200)], height=180)
        decoded = bf.decode_tile(bf.encode_tile([park]))
        east_west, east_south, east_span_w, east_span_h = bf.CANOPY_EAST_RECT
        bf._accumulate_canopy_tile(
            cov_acc, h_acc, c_acc, 134, 43,
            decoded["coverage"], decoded["leaf_cells"],
            east_west, east_south + east_span_h, east_span_w, east_span_h)
        im = bf._finalize_canopy_image(cov_acc, h_acc, c_acc, east_span_w, east_span_h)
        arr = np.asarray(im)
        max_r = int(arr[..., 0].max())
        self.assertGreater(max_r, 0)
        self.assertLessEqual(max_r, 20)
        # Adjacent river/open pixels inside the same tile must remain 0.
        self.assertEqual(int(arr[1340, 159, 0]), 0)

    def test_terrain_shader_canopy_vertex_lift_clears_structure_and_water_range(self) -> None:
        import re

        shader_dir = ROOT / "game" / "assets" / "shaders"
        for name in ("terrain.gdshader", "terrain_lowland.gdshader"):
            shader = (shader_dir / name).read_text(encoding="utf-8")
            shader = re.sub(
                r'#include\s+"([^"]+)"',
                lambda match: (shader_dir / match.group(1)).read_text(encoding="utf-8"),
                shader,
            )
            m = re.search(
                r"if\s*\(\s*canopy_enabled\s*>\s*0\.5\s*\)\s*\{.*?if\s*\(\s*horizontal\s*>\s*([0-9.]+)\s*\)",
                shader, re.S)
            self.assertIsNotNone(m, f"{name}: expected horizontal distance gate on canopy vertex lift")
            gate_m = float(m.group(1))
            # Must stay outside StructureStreamer.FarFadeEnd (21 km) and globe WaterwayStreamer
            # tiles (~20-24 km) so coarse canopy height cannot bury buildings or rivers.
            self.assertGreaterEqual(gate_m, 21000.0)

    def test_swamp_tag_filter_includes_swamp_and_excludes_treeless_wetlands(self) -> None:
        # Included: upland woodland and wooded swamps.
        self.assertEqual(bf.classify_forest_tags({"natural": "wood"}), (True, False))
        self.assertEqual(bf.classify_forest_tags({"landuse": "forest"}), (True, False))
        self.assertEqual(
            bf.classify_forest_tags({"natural": "wetland", "wetland": "swamp"}),
            (True, True))
        # Same-object overlap (wood/forest + wetland=swamp): counted once as upland.
        self.assertEqual(
            bf.classify_forest_tags({"natural": "wood", "wetland": "swamp"}),
            (True, False))
        self.assertEqual(
            bf.classify_forest_tags({"landuse": "forest", "natural": "wetland", "wetland": "swamp"}),
            (True, False))
        # Excluded: treeless wetland classes, untagged wetland, and mangrove.
        for excluded in (
            {"natural": "wetland"},
            {"natural": "wetland", "wetland": "bog"},
            {"natural": "wetland", "wetland": "marsh"},
            {"natural": "wetland", "wetland": "reedbed"},
            {"natural": "wetland", "wetland": "wet_meadow"},
            {"natural": "wetland", "wetland": "fen"},
            {"natural": "wetland", "wetland": "saltmarsh"},
            {"natural": "wetland", "wetland": "mangrove"},
            {"natural": "wetland", "wetland": "tidalflat"},
        ):
            self.assertEqual(bf.classify_forest_tags(excluded), (False, False), msg=str(excluded))

    def test_swamp_leaf_and_species_rules(self) -> None:
        cfg = bf.load_config()
        cont = bf.RegionSpec(None, cfg["climate"]["continental_lowland"],
                             cfg["species_names"], climate_name="continental_lowland",
                             swamp_mix=cfg["swamp"])
        boreal = bf.RegionSpec(None, cfg["climate"]["boreal"],
                               cfg["species_names"], climate_name="boreal",
                               swamp_mix=cfg["swamp"])
        # Untagged lowland swamp -> broadleaved (birch/oak, no beech/fir), never conifer even high.
        self.assertEqual(bf.leaf_from({"natural": "wetland", "wetland": "swamp"}, cont, 140.0, is_swamp=True), 0)
        self.assertEqual(bf.leaf_from({"natural": "wetland", "wetland": "swamp"}, cont, 850.0, is_swamp=True), 2)
        self.assertEqual(bf.leaf_from({"natural": "wetland", "wetland": "swamp"}, boreal, 100.0, is_swamp=True), 2)
        # Conifer swamp only when leaf_type explicitly says needleleaved/coniferous.
        self.assertEqual(
            bf.leaf_from({"natural": "wetland", "wetland": "swamp", "leaf_type": "needleleaved"},
                         cont, 140.0, is_swamp=True), 1)
        w_broad = bf.species_weights({"natural": "wetland", "wetland": "swamp"}, cont, 140.0, is_swamp=True)
        self.assertEqual(w_broad[bf.SPECIES_INDEX["beech"]], 0)
        self.assertEqual(w_broad[bf.SPECIES_INDEX["fir"]], 0)
        self.assertGreater(w_broad[bf.SPECIES_INDEX["birch"]], w_broad[bf.SPECIES_INDEX["oak"]])
        # Swamp canopy height is lower than upland forest of the same species.
        self.assertLess(bf.height_for(w_broad, is_swamp=True), bf.height_for(w_broad, is_swamp=False))

    def test_swamp_spatial_overlap_with_wood_is_subtracted(self) -> None:
        from shapely import STRtree
        from shapely.geometry import box

        wood = box(0, 0, 1000, 1000)       # 1.0 km2 upland wood
        swamp = box(500, 0, 1500, 1000)    # 1.0 km2 swamp, half overlapping wood
        upland = [wood]
        net = bf.subtract_wood_overlap(swamp, upland, STRtree(upland))
        # Only the non-overlapping 0.5 km2 remains as swamp (zero double density).
        self.assertAlmostEqual(net.area, 500_000.0, delta=1.0)
        self.assertTrue(net.intersection(wood).area < 1.0)

        # Fully contained swamp inside wood disappears completely.
        inner_swamp = box(100, 100, 400, 400)
        net_inner = bf.subtract_wood_overlap(inner_swamp, upland, STRtree(upland))
        self.assertTrue(net_inner.is_empty)

    def test_swamp_tile_extension_roundtrip_and_absent_off(self) -> None:
        upland = bf.Piece(osm_id=10, leaf=0, weights=(0, 255, 0, 0, 0, 0),
                          rings=[square(1000, 1000, 1600)], height=190, swamp=False)
        swamp = bf.Piece(osm_id=20, leaf=0, weights=(0, 77, 0, 0, 0, 178),
                         rings=[square(4000, 4000, 1600)], height=105, swamp=True)
        # Upland-only tile emits no SWP1 extension (backward compatible, absent=off).
        upland_blob = bf.encode_tile([upland])
        upland_dec = bf.decode_tile(upland_blob)
        self.assertIsNone(upland_dec["swamp_cells"])
        self.assertFalse(upland_dec["pieces"][0]["swamp"])

        # Mixed upland + swamp tile roundtrips SWP1 flags and swamp cell mask.
        mixed_blob = bf.encode_tile([upland, swamp])
        mixed_dec = bf.decode_tile(mixed_blob)
        self.assertFalse(mixed_dec["pieces"][0]["swamp"])
        self.assertTrue(mixed_dec["pieces"][1]["swamp"])
        self.assertIsNotNone(mixed_dec["swamp_cells"])
        # Cell inside upland is covered & not swamp; cell inside swamp is covered & swamp.
        self.assertEqual(int(mixed_dec["coverage"][100, 100]), 1)
        self.assertEqual(int(mixed_dec["swamp_cells"][100, 100]), 0)
        self.assertEqual(int(mixed_dec["coverage"][300, 300]), 1)
        self.assertEqual(int(mixed_dec["swamp_cells"][300, 300]), 1)

        # Coarse canopy accumulation weights swamp cells at half density & lower height.
        cov_u = np.zeros((4096, 4096), dtype=np.float32)
        h_u = np.zeros_like(cov_u)
        c_u = np.zeros_like(cov_u)
        cov_s = np.zeros((4096, 4096), dtype=np.float32)
        h_s = np.zeros_like(cov_s)
        c_s = np.zeros_like(cov_s)
        swamp_only_dec = bf.decode_tile(bf.encode_tile([swamp]))
        bf._accumulate_canopy_tile(
            cov_u, h_u, c_u, 0, 0, swamp_only_dec["coverage"], swamp_only_dec["leaf_cells"],
            -bf.EUROPE_HALF_M, bf.EUROPE_HALF_M, 2 * bf.EUROPE_HALF_M, 2 * bf.EUROPE_HALF_M,
            swamp_cells=None)
        bf._accumulate_canopy_tile(
            cov_s, h_s, c_s, 0, 0, swamp_only_dec["coverage"], swamp_only_dec["leaf_cells"],
            -bf.EUROPE_HALF_M, bf.EUROPE_HALF_M, 2 * bf.EUROPE_HALF_M, 2 * bf.EUROPE_HALF_M,
            swamp_cells=swamp_only_dec["swamp_cells"])
        self.assertAlmostEqual(float(cov_s.sum()), 0.5 * float(cov_u.sum()), places=2)
        nz = cov_s > 0
        self.assertLess(float((h_s[nz] / cov_s[nz]).mean()), float((h_u[nz] / cov_u[nz]).mean()))


if __name__ == "__main__":
    unittest.main()
