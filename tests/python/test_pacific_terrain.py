"""Unit tests for the shaped sparse Pacific terrain config & builder (Spec 0206)."""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_globe_terrain as bgt  # noqa: E402
import build_pacific_terrain as bpt  # noqa: E402


class PacificTerrainTests(unittest.TestCase):
    def test_config_schema_exclusions_and_must_include_pages(self) -> None:
        cfg = bpt.load_config()
        self.assertEqual(cfg["id"], "pacific-geodetic-1942")
        self.assertEqual(cfg["bounds"], [99, -14, -153, 29])
        self.assertGreaterEqual(len(cfg["excludeBoxes"]), 6)
        self.assertGreaterEqual(len(cfg["mustIncludePages"]), 20)
        self.assertEqual(len(cfg["detailBattlefields"]), 32)

        # Every mustIncludePage lies inside the wrapped Pacific bounds and outside exclusion boxes.
        dense_set = set(bgt.pages(cfg["bounds"]))
        exclude_boxes = [entry["bounds"] for entry in cfg["excludeBoxes"]]
        must_pages = [(bgt.wrap_lon_deg(e["page"][0]), int(e["page"][1])) for e in cfg["mustIncludePages"]]
        for page in must_pages:
            self.assertIn(page, dense_set, f"mustIncludePage {page} outside bounds")
        self.assertEqual(
            set(bgt.filter_exclude_boxes(must_pages, exclude_boxes)),
            set(must_pages),
            "mustIncludePages must not overlap mainland exclusion boxes",
        )

        # Verify mainland Australia and mainland China/Indochina exclusions vs kept islands.
        def page_for(lat: float, lon: float) -> tuple[int, int]:
            return (bgt.wrap_lon_deg(math.floor(lon)), math.floor(lat))

        excluded_points = [
            ("Darwin", -12.46, 130.84),
            ("Arnhem Land", -12.50, 135.50),
            ("Cape York", -10.80, 142.50),
            ("Hong Kong", 22.30, 114.17),
            ("Guangdong", 23.13, 113.26),
            ("Fuzhou", 26.07, 119.30),
            ("Vietnam", 16.05, 108.20),
            ("Thailand", 13.75, 100.50),
        ]
        kept_points = [
            ("Singapore", 1.35, 103.82),
            ("Kota Bharu Malaya", 6.17, 102.29),
            ("Sumatra", 0.50, 101.45),
            ("Java Batavia", -6.15, 106.85),
            ("Timor Kupang", -10.17, 123.67),
            ("Borneo Balikpapan", -1.27, 116.89),
            ("Port Moresby", -9.44, 147.22),
            ("Rabaul", -4.20, 152.17),
            ("Guadalcanal", -9.43, 160.05),
            ("Manila", 14.55, 120.98),
            ("Clark Field", 15.19, 120.56),
            ("Leyte", 11.23, 125.03),
            ("Taiwan", 25.07, 121.55),
            ("Okinawa", 26.35, 127.77),
            ("Iwo Jima", 24.78, 141.32),
            ("Guam", 13.44, 144.79),
            ("Saipan", 15.12, 145.73),
            ("Peleliu", 7.00, 134.23),
            ("Truk", 7.45, 151.84),
            ("Kwajalein", 8.72, 167.73),
            ("Eniwetok", 11.34, 162.33),
            ("Tarawa", 1.36, 172.93),
            ("Wake", 19.28, 166.65),
            ("Midway", 28.21, -177.38),
            ("Johnston", 16.73, -169.53),
            ("Pearl Harbor", 21.35, -157.95),
            ("Kauai", 22.02, -159.78),
            ("Maui", 20.90, -156.43),
            ("Hawaii Big Island", 19.72, -155.05),
        ]
        all_probe = [page_for(lat, lon) for _, lat, lon in excluded_points + kept_points]
        after_excl = set(bgt.filter_exclude_boxes(all_probe, exclude_boxes))
        for name, lat, lon in excluded_points:
            self.assertNotIn(page_for(lat, lon), after_excl, f"{name} should be excluded")
        for name, lat, lon in kept_points:
            self.assertIn(page_for(lat, lon), after_excl, f"{name} should be kept")

    def test_scan_land_pages_geotiff_catches_single_arcmin_atoll(self) -> None:
        # Synthetic 1-arc-min GeoTIFF over [165..168°E, 18..21°N] with a single 1' pixel at Wake (166.65, 19.28).
        with tempfile.TemporaryDirectory() as tmp:
            tif = Path(tmp) / "tiny_atoll.tif"
            w, h = 180, 180  # 3 deg x 3 deg at 60 px/deg
            arr = np.full((h, w), -5000, dtype=np.int16)
            # 166.65° E -> col = round((166.65 - 165) * 60) = 99; 19.28° N -> row = round((21 - 19.28) * 60) = 103
            arr[103, 99] = 6
            with rasterio.open(
                tif, "w", driver="GTiff", height=h, width=w, count=1, dtype="int16",
                crs="EPSG:4326", transform=from_origin(165.0, 21.0, 1.0 / 60.0, 1.0 / 60.0),
            ) as ds:
                ds.write(arr, 1)

            keys = bgt.pages((165, 18, 168, 21))
            kept = bpt.scan_land_pages(keys, tif, min_elevation_m=1.0, buffer_arcmin=0)
            self.assertEqual(kept, [(166, 19)])

    def test_select_pacific_pages_with_bundled_coarse_dem(self) -> None:
        cfg = bpt.load_config()
        keys, stats = bpt.select_pacific_pages(cfg, land_mask_path=bgt.DEFAULT_COARSE_DEM)
        key_set = set(keys)
        self.assertEqual(stats["dense"], 4644)
        self.assertEqual(stats["final"], len(keys))
        self.assertLess(len(keys), 1200)
        # Even with coarse 1/6° DEM, mustIncludePages guarantees every tiny WW2 atoll.
        for must_page in (
            (-178, 28), (166, 19), (173, 1), (172, 1), (167, 8), (162, 11),
            (141, 24), (134, 7), (151, 7), (144, 13), (145, 15), (-170, 16),
            (-158, 21), (-160, 22), (-157, 20), (-156, 19), (103, 1),
            (120, 15), (125, 11), (152, -5), (147, -10),
        ):
            self.assertIn(must_page, key_set, f"missing mustIncludePage {must_page}")
        # Excluded mainland cells stay absent.
        for excl_page in ((130, -13), (142, -11), (114, 22), (108, 16), (100, 13)):
            self.assertNotIn(excl_page, key_set, f"unexpected mainland page {excl_page}")

    def test_select_pacific_pages_with_local_etopo1_if_present(self) -> None:
        if not bpt.DEFAULT_ETOPO1_TIF.is_file():
            self.skipTest("1' ETOPO1 GeoTIFF not cached locally")
        cfg = bpt.load_config()
        keys, stats = bpt.select_pacific_pages(cfg, land_mask_path=bpt.DEFAULT_ETOPO1_TIF)
        self.assertEqual(stats["dense"], 4644)
        self.assertEqual(stats["final"], 994)
        self.assertEqual(stats["afterExclude"], 994)
        self.assertEqual(len(keys), 994)

    def test_safe_intersecting_tiles_wraps_antimeridian_zones(self) -> None:
        # Midway (-178, 28) and Date Line (-180, -14), (179, -11) must not raise EPSG:32600 errors.
        midway = bpt.safe_intersecting_tiles(-178.03, 27.97, -176.97, 29.03, samples=7)
        self.assertTrue(any(t.startswith("01R") for t in midway), midway)
        dateline_w = bpt.safe_intersecting_tiles(-180.0, -14.03, -178.97, -12.97, samples=7)
        self.assertTrue(any(t.startswith("01L") for t in dateline_w), dateline_w)
        self.assertTrue(any(t.startswith("60L") for t in dateline_w), dateline_w)
        dateline_e = bpt.safe_intersecting_tiles(178.97, -11.03, 179.9999, -9.97, samples=7)
        self.assertTrue(any(t.startswith("60L") for t in dateline_e), dateline_e)

    def test_seed_from_existing_pack_copies_only_intersecting_missing_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "solomons"
            dst = Path(tmp) / "pacific"
            layers = [*(f"h{n}" for n in bgt.HEIGHT), *(f"rgb{n}" for n in bgt.PHOTO)]
            for layer in layers:
                (src / layer).mkdir(parents=True)
                (dst / layer).mkdir(parents=True)
                (src / layer / "160_-10.bin").write_bytes(b"sol-guadalcanal")
                (src / layer / "155_-12.bin").write_bytes(b"sol-ocean-only")
            # Pre-existing target file must not be overwritten (cp -n semantics).
            (dst / "h75" / "160_-10.bin").write_bytes(b"already-there")

            seeded = bpt.seed_from_existing_pack(src, dst, [(160, -10), (103, 1)])
            self.assertEqual(seeded, 1)
            self.assertEqual((dst / "h75" / "160_-10.bin").read_bytes(), b"already-there")
            self.assertEqual((dst / "h1200" / "160_-10.bin").read_bytes(), b"sol-guadalcanal")
            self.assertFalse((dst / "h75" / "155_-12.bin").exists())

    def test_detail_battlefield_cells_cover_all_flagships(self) -> None:
        cfg = bpt.load_config()
        cells = set(bpt.collect_detail_cells(cfg, geo_dir=None))
        self.assertEqual(len(cells), 85)
        # Spot-check original flagships + Spec 0211 hubs (Okinawa, Surabaya, Truk, Tarawa, Wake, Big Island).
        for expected in (
            (-355, 56), (-316, 42), (207, 2), (282, 49),
            (255, 52), (225, -15), (303, 14), (345, 2), (333, 38), (-311, 39),
        ):
            self.assertIn(expected, cells)

    def test_no_private_paths_and_generic_user_agent(self) -> None:
        self.assertEqual(
            bpt.USER_AGENT,
            "IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)",
        )
        script_text = (ROOT / "tools" / "build_pacific_terrain.py").read_text(encoding="utf-8")
        self.assertNotIn("/home/", script_text)
        cfg_text = (ROOT / "theatres" / "pacific-1942" / "pacific_pages_config.json").read_text(encoding="utf-8")
        self.assertNotIn("/home/", cfg_text)

    def test_export_presets_exclude_pacific_geodetic_from_minimal_and_server_rgb(self) -> None:
        import fnmatch
        import gen_export_presets as gen

        minimal_excludes = gen.build_minimal_exclude().split(",")
        server_excludes = gen.SERVER_EXCLUDE.split(",")
        full_includes = gen.build_full_include().split(",")
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-1942/catalog.json", p) for p in full_includes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-detail-1942/rgb3600/-355_56.jpg.bin", p) for p in full_includes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-1942/catalog.json", p) for p in minimal_excludes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-detail-1942/catalog.json", p) for p in minimal_excludes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-1942/structures/manifest.json", p) for p in minimal_excludes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-1942/rgb900/103_1.bin", p) for p in server_excludes))
        self.assertTrue(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-detail-1942/catalog.json", p) for p in server_excludes))
        self.assertFalse(any(fnmatch.fnmatchcase("assets/terrain/pacific-geodetic-1942/h1200/103_1.bin", p) for p in server_excludes))


if __name__ == "__main__":
    unittest.main()
