"""Unit tests for the offline height source (spec 0010 P5).

Run: python3 -m unittest discover -s tests/python
Builds tiny synthetic tile catalogs under a temporary terrain root; no real
terrain data, network or PBF is needed.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import height_source as hs  # noqa: E402
from structures_common import projected_region_bounds  # noqa: E402

# 2×2 tiles, 3×3 samples, stride 2 × 100 m = 200 m; half extent 200 m.
# Tile (0,0) spans east −200…0 and north 0…200; row 0 is the north edge.
TILES = {
    (0, 0): [[10, 20, 30], [40, 50, 60], [70, 80, 90]],
    (1, 0): [[30, 35, 40], [60, 65, 70], [90, 95, 100]],
    (0, 1): [[70, 80, 90], [110, 120, 130], [140, 150, 160]],
    (1, 1): [[90, 95, 100], [130, 135, 140], [170, 175, 180]],
}


class GeodeticHeightSourceTests(unittest.TestCase):
    def test_eastern_region_uses_geodetic_heights_in_the_shared_projected_grid(self):
        from rasterio.warp import transform

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            region = root / "future-east"
            region.mkdir()
            (region / "structures.toml").write_text('[region]\nheight_source = "geodetic"\n')
            bundle = root / "europe-geodetic-1944"
            (bundle / "h2").mkdir(parents=True)
            (bundle / "catalog.json").write_text(json.dumps({
                "version": 1, "dem": "copernicus-glo90", "bounds": [35, 44, 37, 45],
            }))
            for x, a in [(35, 0), (36, 20)]:
                grid = np.array([[10, 20, 30], [40, 50, 60], [70, 80, 90]], dtype="<i2") + a
                (bundle / "h2" / f"{x}_44.bin").write_bytes(zlib.compress(grid.tobytes()))

            def at(lon, lat):
                east, north = transform("EPSG:4326", hs.CRS, [lon], [lat])
                return height(east[0] - hs.ORIGIN_EASTING, north[0] - hs.ORIGIN_NORTHING)

            with patch.object(hs, "THEATRES", root), patch.object(hs._GeodeticSet, "density", 2):
                height = hs.HeightSource("future-east", root)
                self.assertAlmostEqual(at(35.25, 44.75), 30)
                self.assertAlmostEqual(at(36 - 1e-8, 44.75), at(36 + 1e-8, 44.75), places=5)
                with self.assertRaisesRegex(ValueError, "outside geodetic coverage"):
                    at(37.25, 44.75)

    def test_geodetic_raw_sample_preserves_negative_depression_while_floor_clamps(self):
        from rasterio.warp import transform

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            region = root / "egypt-dep"
            region.mkdir()
            (region / "structures.toml").write_text('[region]\nheight_source = "geodetic"\n')
            bundle = root / "europe-geodetic-1944"
            (bundle / "h2").mkdir(parents=True)
            (bundle / "catalog.json").write_text(json.dumps({
                "version": 1, "dem": "copernicus-glo90", "bounds": [30, 29, 31, 30],
            }))
            grid = np.full((3, 3), -44, dtype="<i2")
            (bundle / "h2" / "30_29.bin").write_bytes(zlib.compress(grid.tobytes()))
            east, north = transform("EPSG:4326", hs.CRS, [30.5], [29.5])
            x, y = east[0] - hs.ORIGIN_EASTING, north[0] - hs.ORIGIN_NORTHING
            with patch.object(hs, "THEATRES", root), patch.object(hs._GeodeticSet, "density", 2):
                height = hs.HeightSource("egypt-dep", root, sea_level_floor=True)
                self.assertEqual(height(x, y), 0.0)
                self.assertAlmostEqual(height.raw_sample(x, y), -44.0)

    def test_region_rectangle_snaps_outward_beyond_the_old_square(self):
        self.assertEqual(projected_region_bounds(35, 44, 36, 45),
                         (2784000, 168000, 2928000, 328000))

    def test_north_africa_southern_latitude_clamp_allows_25N(self):
        # Spec 0025 Phase 3: southern latitude clamp lifted from 34 N to 25 N.
        bounds = projected_region_bounds(24.5, 25.0, 34.5, 32.0)
        self.assertEqual(len(bounds), 4)
        self.assertTrue(all(v % 8000 == 0 for v in bounds))
        self.assertLess(bounds[0], bounds[2])
        self.assertLess(bounds[1], bounds[3])
        # Tunisia / Maghreb corridor fits on the shared 8 km grid.
        tunisia = projected_region_bounds(7.5, 30.0, 12.0, 37.5)
        self.assertTrue(all(v % 8000 == 0 for v in tunisia))
        self.assertLess(tunisia[1], -1_184_000)
        # Below 25 N or outside [-12, 40] E raises ValueError.
        with self.assertRaises(ValueError):
            projected_region_bounds(24.5, 24.9, 34.5, 32.0)
        with self.assertRaises(ValueError):
            projected_region_bounds(-12.5, 28.0, 0.0, 35.0)

    def test_sparse_v2_pacific_geodetic_returns_zero_on_missing_pages_and_disables_polder_mask(self):
        from rasterio.warp import transform

        crs = "EPSG:32648"
        origin_e, origin_n = 368722.413, 149247.692
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            region = root / "singapore-test"
            region.mkdir()
            (region / "structures.toml").write_text(
                '[region]\n'
                f'crs = "{crs}"\n'
                f'origin_e = {origin_e}\n'
                f'origin_n = {origin_n}\n'
                'height_source = "geodetic"\n'
                'height_pack = "pacific-geodetic-1942"\n'
            )
            bundle = root / "pacific-geodetic-1942"
            (bundle / "h2").mkdir(parents=True)
            (bundle / "catalog.json").write_text(json.dumps({
                "version": 2,
                "dem": "copernicus-glo90",
                "bounds": [99, -14, -153, 29],
                "pages": [[103, 1]],
            }))
            grid = np.array([[10, 20, 30], [40, 50, 60], [70, 80, 90]], dtype="<i2")
            (bundle / "h2" / "103_1.bin").write_bytes(zlib.compress(grid.tobytes()))

            def to_local(lon, lat):
                east, north = transform("EPSG:4326", crs, [lon], [lat])
                return east[0] - origin_e, north[0] - origin_n

            with patch.object(hs, "THEATRES", root), patch.object(hs._GeodeticSet, "density", 2):
                height = hs.HeightSource("singapore-test", root)
                self.assertIsNone(height.mask)
                self.assertEqual(height.found, ["pacific-geodetic-1942 GLO-90"])
                lx, ly = to_local(103.5, 1.5)
                self.assertAlmostEqual(height(lx, ly), 50.0)
                # Absent page over open sea returns 0.0 instead of raising.
                ox, oy = to_local(104.5, 1.5)
                self.assertEqual(height(ox, oy), 0.0)

    def test_v1_solomons_southern_hemisphere_geodetic_source(self):
        from rasterio.warp import transform

        crs = "EPSG:32757"
        origin_e, origin_n = 615804.019, 8957654.151
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            region = root / "solomons-test"
            region.mkdir()
            (region / "structures.toml").write_text(
                '[region]\n'
                f'crs = "{crs}"\n'
                f'origin_e = {origin_e}\n'
                f'origin_n = {origin_n}\n'
                'height_source = "geodetic"\n'
                'height_pack = "solomons-geodetic-1942"\n'
            )
            bundle = root / "solomons-geodetic-1942"
            (bundle / "h2").mkdir(parents=True)
            (bundle / "catalog.json").write_text(json.dumps({
                "version": 1,
                "dem": "copernicus-glo90",
                "bounds": [154, -12, 163, -5],
            }))
            grid = np.full((3, 3), 123, dtype="<i2")
            (bundle / "h2" / "159_-10.bin").write_bytes(zlib.compress(grid.tobytes()))
            east, north = transform("EPSG:4326", crs, [159.5], [-9.5])
            with patch.object(hs, "THEATRES", root), patch.object(hs._GeodeticSet, "density", 2):
                height = hs.HeightSource("solomons-test", root)
                self.assertIsNone(height.mask)
                self.assertAlmostEqual(height(east[0] - origin_e, north[0] - origin_n), 123.0)
                east_out, north_out = transform("EPSG:4326", crs, [164.0], [-9.5])
                with self.assertRaisesRegex(ValueError, "outside geodetic coverage"):
                    height(east_out[0] - origin_e, north_out[0] - origin_n)


def shifted(tiles, offset):
    return {key: [[value + offset for value in row] for row in rows]
            for key, rows in tiles.items()}


def write_tileset(root: Path, name: str, tiles: dict, compressed: bool,
                  skip: tuple = ()) -> None:
    directory = root / name
    (directory / "tiles").mkdir(parents=True, exist_ok=True)
    entries = []
    for (x, y), rows in sorted(tiles.items()):
        if (x, y) in skip:
            continue
        values = np.asarray(rows, dtype="<i2")
        suffix = ".r16z" if compressed else ".r16"
        filename = f"tiles/tile_{x}_{y}{suffix}"
        data = values.tobytes()
        if compressed:
            (directory / filename).write_bytes(zlib.compress(data, 6))
        else:
            (directory / filename).write_bytes(data)
        entries.append({"x": x, "y": y, "file": filename,
                        "compressed": compressed,
                        "minHeight": int(values.min()),
                        "maxHeight": int(values.max())})
    catalog = {
        "id": name,
        "spacing": 100.0,
        "halfExtent": 200.0,
        "tileSize": 3,
        "tileStride": 2,
        "tilesPerAxis": 2,
        "tileExtentMeters": 200.0,
        "heightRangeMeters": [0, 500],
        "tiles": entries,
    }
    (directory / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")


def write_layer(root: Path, name: str, rows: list[list[int]], spacing: float,
                half: float) -> None:
    directory = root / name
    directory.mkdir(parents=True)
    values = np.asarray(rows, dtype="<i2")
    values.tofile(directory / "heightmap.r16")
    meta = {
        "heightmapFile": "heightmap.r16",
        "width": int(values.shape[1]),
        "height": int(values.shape[0]),
        "spacingMeters": spacing,
        "halfExtentMeters": half,
        "rowOrder": "south-to-north",
    }
    (directory / "meta.json").write_text(json.dumps(meta), encoding="utf-8")


class TileSourceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_tileset(self.root, "europe-30m-tiles-1944", TILES, compressed=True)
        write_tileset(self.root, "europe-90m-tiles-1944", shifted(TILES, 1000),
                      compressed=False)
        self.source = hs.HeightSource("no-terrain-region", self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_both_tile_sets(self):
        self.assertEqual(len(self.source.found), 2)
        self.assertIn("europe-30m-tiles-1944", self.source.found[0])
        self.assertIn("(4 tiles)", self.source.found[0])

    def test_bilinear_inside_a_tile(self):
        # Tile (0,0), fx = fy = 0.5 between samples 10/20 and 40/50.
        self.assertAlmostEqual(self.source(-150.0, 150.0), 30.0)

    def test_rows_run_north_to_south(self):
        # Near the north edge the value must come from row 0, not row 2.
        self.assertAlmostEqual(self.source(-190.0, 199.0), 11.3)

    def test_tile_seam_reads_the_same_from_either_side(self):
        west = self.source(-0.001, 150.0)
        east = self.source(0.001, 150.0)
        self.assertAlmostEqual(west, 45.0, delta=0.01)
        self.assertAlmostEqual(east, 45.0, delta=0.01)
        self.assertAlmostEqual(west, east, delta=0.01)

    def test_finest_tile_set_wins(self):
        self.assertAlmostEqual(self.source(150.0, -150.0), 157.5)

    def test_far_edge_clamps_like_the_runtime(self):
        # x = +half indexes tile 2, clamped to the last tile as the runtime does.
        self.assertAlmostEqual(self.source(200.0, 200.0), 40.0)

    def test_ocean_sample_falls_through_to_the_next_source(self):
        ocean = {key: [row[:] for row in rows] for key, rows in TILES.items()}
        ocean[(0, 0)][0][0] = -100
        write_tileset(self.root, "europe-30m-tiles-1944", ocean, compressed=True)
        source = hs.HeightSource("no-terrain-region", self.root)
        self.assertAlmostEqual(source(-200.0, 200.0), 1010.0)

    def test_sea_level_floor_returns_zero_instead_of_coarse_fallback(self):
        ocean = {key: [row[:] for row in rows] for key, rows in TILES.items()}
        ocean[(0, 0)][0][0] = -100
        write_tileset(self.root, "europe-30m-tiles-1944", ocean, compressed=True)
        source = hs.HeightSource("no-terrain-region", self.root, sea_level_floor=True)
        self.assertEqual(source(-200.0, 200.0), 0.0)

    def test_missing_tile_falls_through_to_the_next_source(self):
        write_tileset(self.root, "europe-30m-tiles-1944", TILES, compressed=True,
                      skip=((1, 1),))
        source = hs.HeightSource("no-terrain-region", self.root)
        self.assertAlmostEqual(source(150.0, 0.0), 1097.5)

    def test_nothing_installed_is_sea_level(self):
        with tempfile.TemporaryDirectory() as empty:
            source = hs.HeightSource("no-terrain-region", Path(empty))
            self.assertEqual(source.found, [])
            self.assertEqual(source(123.0, 456.0), 0.0)


class RegionLayerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        write_layer(self.root, "test-region", [[1, 2, 3], [4, 5, 6], [7, 8, 9]],
                    spacing=100.0, half=100.0)
        write_tileset(self.root, "europe-30m-tiles-1944", TILES, compressed=True)
        self.source = hs.HeightSource("test-region", self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_region_layer_is_first_and_uses_north_rows_last(self):
        self.assertIn("test-region 100 m", self.source.found[0])
        self.assertEqual(self.source(0.0, 0.0), 5.0)
        self.assertEqual(self.source(-100.0, 0.0), 4.0)
        self.assertEqual(self.source(100.0, 100.0), 9.0)

    def test_region_layer_is_bilinear(self):
        self.assertAlmostEqual(self.source(30.0, -20.0), 4.7, places=5)

    def test_outside_the_region_extent_tiles_take_over(self):
        # No clamped edge: the 30 m tile at (150, 0) reads 97.5, not the edge 6.
        self.assertAlmostEqual(self.source(150.0, 0.0), 97.5)
        self.assertAlmostEqual(self.source(0.0, 150.0), 45.0)


class SingleFileLayerTests(unittest.TestCase):
    def test_coarse_layer_is_used_when_tiles_are_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = [[10, 20, 30], [40, 50, 60], [70, 80, 90]]
            write_layer(root, "europe-250m-1944", rows, spacing=100.0, half=100.0)
            source = hs.HeightSource("no-terrain-region", root)
            self.assertEqual(source.found, ["europe-250m-1944 100 m"])
            self.assertEqual(source(0.0, 0.0), 50.0)
            self.assertEqual(source(1000.0, 1000.0), 0.0)


if __name__ == "__main__":
    unittest.main()
