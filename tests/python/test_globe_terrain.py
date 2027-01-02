"""Unit tests for build_globe_terrain.py bounds union and catalog extension (spec 0025)."""

from __future__ import annotations

import gzip
import hashlib
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_globe_base_dem as bgbd  # noqa: E402
import build_globe_geoid as bgg  # noqa: E402
import build_globe_terrain as bgt  # noqa: E402
import check_globe_terrain as cgt  # noqa: E402


class GlobeTerrainTests(unittest.TestCase):
    def test_union_contiguous_bounds_merges_south_extension(self) -> None:
        self.assertEqual(
            bgt.union_contiguous_bounds([-14, 32, 42, 64], [-14, 26, 42, 32]),
            [-14, 26, 42, 64],
        )
        self.assertEqual(
            bgt.union_contiguous_bounds([-14, 32, 42, 64], [-14, 26, 42, 64]),
            [-14, 26, 42, 64],
        )
        self.assertEqual(
            bgt.union_contiguous_bounds([-14, 26, 42, 64], [-14, 29, 42, 32]),
            [-14, 26, 42, 64],
        )

    def test_union_contiguous_bounds_rejects_gaps(self) -> None:
        with self.assertRaises(ValueError):
            bgt.union_contiguous_bounds([-14, 32, 42, 64], [-14, 26, 42, 30])
        with self.assertRaises(ValueError):
            bgt.union_contiguous_bounds([-14, 32, 42, 64], [-10, 26, 42, 32])

    def test_resolve_catalog_metadata_extends_and_preserves_matching_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "catalog.json"
            initial = bgt.build_catalog_metadata([-14, 32, 42, 64])
            manifest.write_text(json.dumps(initial, indent=2) + "\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                bgt.resolve_catalog_metadata(manifest, [-14, 26, 42, 32], extend=False)

            extended = bgt.resolve_catalog_metadata(manifest, [-14, 26, 42, 32], extend=True)
            self.assertEqual(extended["bounds"], [-14, 26, 42, 64])
            self.assertEqual(extended["version"], initial["version"])
            self.assertEqual(extended["quarter"], initial["quarter"])
            self.assertEqual(extended["dem"], initial["dem"])
            self.assertEqual(extended["imagery"], initial["imagery"])

    def test_resolve_catalog_metadata_rejects_metadata_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "catalog.json"
            for field, bad_value in (
                ("version", 2),
                ("quarter", "2024/Q2"),
                ("dem", "copernicus-glo30"),
                ("imagery", {**bgt.s2.S2GM_SOURCE, "id": "other"}),
            ):
                bad = bgt.build_catalog_metadata([-14, 32, 42, 64])
                bad[field] = bad_value
                manifest.write_text(json.dumps(bad), encoding="utf-8")
                with self.assertRaises(ValueError):
                    bgt.resolve_catalog_metadata(manifest, [-14, 26, 42, 32], extend=True)

    def test_pages_count_for_north_africa_corridor(self) -> None:
        corridor = bgt.pages((-14, 26, 42, 32))
        self.assertEqual(len(corridor), 56 * 6)
        self.assertIn((-8, 31), corridor)
        self.assertIn((31, 30), corridor)
        self.assertNotIn((31, 32), corridor)

    def test_mgrs_tile_crs_handles_northern_and_southern_hemispheres(self) -> None:
        self.assertEqual(bgt.mgrs_tile_crs("32ULB").to_epsg(), 32632)
        self.assertEqual(bgt.mgrs_tile_crs("36RTU").to_epsg(), 32636)
        self.assertEqual(bgt.mgrs_tile_crs("57MXP").to_epsg(), 32757)
        self.assertEqual(bgt.mgrs_tile_crs("57LXN").to_epsg(), 32757)
        self.assertEqual(bgt.mgrs_tile_crs("56MRA").to_epsg(), 32756)

    def test_wrap_lon_and_antimeridian_bounds_pages(self) -> None:
        self.assertEqual(bgt.wrap_lon_deg(180), -180)
        self.assertEqual(bgt.wrap_lon_deg(-181), 179)
        self.assertEqual(bgt.wrap_lon_deg(179), 179)
        wrapped = bgt.pages((178, -2, -178, 1))
        self.assertEqual(len(wrapped), 4 * 3)
        self.assertIn((179, -1), wrapped)
        self.assertIn((-180, -1), wrapped)
        self.assertIn((-179, 0), wrapped)
        self.assertNotIn((177, 0), wrapped)
        self.assertNotIn((-178, 0), wrapped)

        meta = bgt.build_catalog_metadata((178, -2, -178, 1))
        self.assertEqual(meta["version"], 2)
        self.assertNotIn("pages", meta)
        self.assertEqual(set(bgt.catalog_pages(meta)), set(wrapped))

    def test_sparse_v2_exclude_box_mask_land_and_polygon(self) -> None:
        keys = bgt.pages((178, -1, -178, 1))  # 4 x 2 = 8 pages
        # Exclude box wrapping across +/-180 removes 179 and -180 on row y=-1.
        excluded = bgt.filter_exclude_boxes(keys, [(179, -1, -179, 0)])
        self.assertNotIn((179, -1), excluded)
        self.assertNotIn((-180, -1), excluded)
        self.assertIn((178, -1), excluded)
        self.assertIn((-179, -1), excluded)
        self.assertIn((179, 0), excluded)

        sparse_meta = bgt.build_catalog_metadata((178, -1, -178, 1), selected_pages=excluded)
        self.assertEqual(sparse_meta["version"], 2)
        self.assertEqual(bgt.catalog_pages(sparse_meta), sorted(excluded))

        # Dense default remains v1 without "pages".
        dense_v1 = bgt.build_catalog_metadata((-14, 26, 42, 64))
        self.assertEqual(dense_v1["version"], 1)
        self.assertNotIn("pages", dense_v1)

        # Synthetic land sampler keeps only (179, 0), clear of neighboring 0.25° buffers.
        land_keys = bgt.filter_land_pages(
            keys,
            lambda lat, lon: 50.0 if (179.35 <= lon <= 179.65 and 0.35 <= lat <= 0.65) else -100.0,
        )
        self.assertEqual(land_keys, [(179, 0)])

        # GeoJSON polygon crossing +180 keeps 179 and -180 on row 0.
        with tempfile.TemporaryDirectory() as tmp:
            poly = Path(tmp) / "mask.geojson"
            poly.write_text(
                json.dumps(
                    {
                        "type": "Polygon",
                        "coordinates": [
                            [[179.2, 0.2], [180.8, 0.2], [180.8, 0.8], [179.2, 0.8], [179.2, 0.2]]
                        ],
                    }
                ),
                encoding="utf-8",
            )
            poly_keys = bgt.filter_polygon_pages(keys, poly)
            self.assertEqual(sorted(poly_keys), [(-180, 0), (179, 0)])

    def test_check_globe_terrain_accepts_sparse_antimeridian_v2_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            selected = [(179, 0), (-180, 0), (-180, 1)]
            meta = bgt.build_catalog_metadata((179, 0, -179, 2), selected_pages=selected)
            (root / "catalog.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
            for level in bgt.HEIGHT:
                (root / f"h{level}").mkdir()
            for level in bgt.PHOTO:
                (root / f"rgb{level}").mkdir()
            fine = bgt.HEIGHT[-1]
            # Constant 12 m grid guarantees exact nested levels and shared edges across 179 -> -180 and y=0 -> y=1.
            page = np.full((fine + 1, fine + 1), 12, dtype="<i2")
            for x, y in selected:
                for level in bgt.HEIGHT:
                    stride = fine // level
                    (root / f"h{level}" / f"{x}_{y}.bin").write_bytes(
                        zlib.compress(page[::stride, ::stride].tobytes(), 1)
                    )
                for level in bgt.PHOTO:
                    img = Image.new("RGBA", (level, level), (80, 120, 60, 255))
                    img.save(root / f"rgb{level}" / f"{x}_{y}.bin", "PNG")
            cgt.check(root)

    def test_build_globe_base_dem_round_trip_and_real_asset(self) -> None:
        sample = np.array([[-5000.0, -50.0, 0.0, 420.0], [10.0, 1500.0, -250.0, 30.0]])
        encoded = bgbd.encode_base_dem(sample, min_ocean_m=-100)
        decoded = bgbd.decode_base_dem(encoded, width=4, height=2)
        expected = np.array([[-100, -50, 0, 420], [10, 1500, -100, 30]], dtype="<i2")
        self.assertTrue(np.array_equal(decoded, expected))

        dem_path = ROOT / "game" / "assets" / "geodesy" / "etopo1-global-coarse.gz"
        self.assertTrue(dem_path.is_file(), f"missing {dem_path}")
        payload = gzip.decompress(dem_path.read_bytes())
        self.assertEqual(
            hashlib.sha256(payload).hexdigest(),
            "132540e3952810579e9c8a84af82c356f723965720dafda99e5fd14c8f54aa22",
        )
        grid = bgbd.decode_base_dem(payload)
        self.assertEqual(grid.shape, (bgbd.HEIGHT, bgbd.WIDTH))
        self.assertEqual(int(grid.min()), -100)
        # Land mask sanity using real bundled ETOPO1 asset: Everest cell kept, deep Pacific dropped.
        sampler = bgt.load_coarse_dem_sampler(dem_path)
        self.assertGreater(sampler(27.988, 86.925), 4000.0)
        self.assertEqual(sampler(0.0, -160.0), -100.0)
        kept = bgt.filter_land_pages([(86, 27), (-160, 0)], sampler)
        self.assertEqual(kept, [(86, 27)])

    def test_egm2008_global_matches_europe_and_solomons_crops_bit_for_bit(self) -> None:
        geodesy = ROOT / "game" / "assets" / "geodesy"
        global_payload = gzip.decompress((geodesy / "egm2008-global.gz").read_bytes())
        self.assertEqual(
            hashlib.sha256(global_payload).hexdigest(),
            "9c340b340f7bd8c4c4eda682ff2b35a85dd7fc663932d5815b04c72f5fda0ea4",
        )
        g_grid = bgg.decode_global_2d_cross_i8(global_payload)
        self.assertEqual(g_grid.shape, (bgg.GLOBAL_HEIGHT, bgg.GLOBAL_WIDTH))

        for name, width, height, west_deg, north_deg in (
            ("egm2008-europe.gz", 2403, 1131, -50, 72),
            ("egm2008-solomons.gz", 387, 315, 150, -2),
        ):
            raw = gzip.decompress((geodesy / name).read_bytes())
            enc = np.frombuffer(raw, dtype="<i2").reshape(height, width)
            crop = np.cumsum(enc, axis=1, dtype=np.int32).astype("<i2")
            col0 = (west_deg + 180) * 24 - 1
            row0 = (90 - north_deg) * 24 - 1
            cols = np.arange(col0, col0 + width) % bgg.GLOBAL_WIDTH
            rows = np.clip(np.arange(row0, row0 + height), 0, bgg.GLOBAL_HEIGHT - 1)
            global_slice = g_grid[np.ix_(rows, cols)]
            self.assertTrue(
                np.array_equal(crop, global_slice),
                f"{name} differs from egm2008-global.gz (max diff {int(np.max(np.abs(crop.astype(np.int32) - global_slice.astype(np.int32))))} cm)",
            )

        # Combined size stays within coordinator-approved Option A ceiling (10.15 MiB <= 11 MiB).
        combined = (geodesy / "egm2008-global.gz").stat().st_size + (
            geodesy / "etopo1-global-coarse.gz"
        ).stat().st_size
        self.assertLessEqual(combined, 11 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
