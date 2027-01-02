"""Unit tests for Pacific multi-CRS structures, eras, palettes & configs (Spec 0210)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_structures as bs  # noqa: E402
import check_structures as cs  # noqa: E402
import fetch_structure_sources as fss  # noqa: E402
import structures_common as sc  # noqa: E402


class PacificMultiCrsTests(unittest.TestCase):
    """Spec 0210: multi-CRS zone bounds, load_theatre, frame-filtered registry."""

    def test_projected_zone_bounds_snaps_non_europe_utm(self):
        bounds = sc.projected_zone_bounds(
            "EPSG:32648", 368722.413, 149247.692, 103.4, 0.9, 104.6, 1.8)
        self.assertEqual(len(bounds), 4)
        self.assertTrue(all(v % 8000 == 0 for v in bounds))
        self.assertLess(bounds[0], 0.0)
        self.assertGreater(bounds[2], 0.0)
        self.assertLess(bounds[1], 0.0)
        self.assertGreater(bounds[3], 0.0)

    def test_load_theatre_reads_optional_crs_origin_and_registry(self):
        with tempfile.TemporaryDirectory() as tmp:
            theatres = Path(tmp) / "theatres"
            terrain = Path(tmp) / "terrain"
            rdir = theatres / "sg-test"
            tdir = terrain / "sg-test"
            rdir.mkdir(parents=True)
            tdir.mkdir(parents=True)
            (rdir / "structures.toml").write_text(
                'era = "pacific_colonial_1942"\n'
                '[region]\n'
                'crs = "EPSG:32648"\n'
                'origin_e = 368722.413\n'
                'origin_n = 149247.692\n'
                'bounds_m = [-48000, -56000, 88000, 56000]\n'
                'tier = "A"\n'
                'registry = "pacific-structures-regions.toml"\n'
                '[osm]\n'
                'provider = "geofabrik"\n'
                'extracts = ["asia/malaysia-singapore-brunei"]\n'
                'licence = "ODbL 1.0"\n'
                'attribution = "© OpenStreetMap contributors"\n'
            )
            (tdir / "meta.json").write_text(json.dumps({
                "crs": "EPSG:32648",
                "origin": {"easting": 368722.413, "northing": 149247.692},
            }))
            with mock.patch.object(sc, "THEATRES", theatres), \
                 mock.patch.object(sc, "TERRAIN_ROOT", terrain):
                theatre = sc.load_theatre("sg-test")
                self.assertEqual(theatre.crs, "EPSG:32648")
                self.assertAlmostEqual(theatre.origin_e, 368722.413)
                self.assertAlmostEqual(theatre.origin_n, 149247.692)
                self.assertEqual(theatre.registry_path,
                                 theatres / "pacific-structures-regions.toml")

    def test_region_entries_filters_to_matching_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            theatres = Path(tmp) / "theatres"
            terrain = Path(tmp) / "terrain"
            theatres.mkdir()
            terrain.mkdir()
            specs = {
                "zone-a": ("EPSG:32651", 263105.982, 1626299.610),
                "zone-b": ("EPSG:32651", 718529.113, 1216707.409),
                "zone-c": ("EPSG:32648", 368722.413, 149247.692),
            }
            for zid, (crs, oe, on) in specs.items():
                d = theatres / zid
                d.mkdir()
                (d / "structures.toml").write_text(
                    '[region]\n'
                    f'crs = "{crs}"\n'
                    f'origin_e = {oe}\n'
                    f'origin_n = {on}\n'
                    'bounds_m = [-16000, -16000, 16000, 16000]\n'
                    'tier = "A"\n'
                    '[osm]\n'
                    'provider = "geofabrik"\n'
                    'extracts = ["asia/philippines"]\n'
                )
            with mock.patch.object(sc, "THEATRES", theatres), \
                 mock.patch.object(sc, "TERRAIN_ROOT", terrain):
                zone_c = sc.load_theatre("zone-c")
                entries = bs.region_entries(zone_c, ["zone-a", "zone-b", "zone-c"])
                self.assertEqual([e.id for e in entries], ["zone-c"])

    def test_registry_cross_check_groups_shared_cells_by_frame(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rid, crs, origin, obj_id in (
                ("sg", "EPSG:32648", {"easting": 368722.413, "northing": 149247.692}, 101),
                ("ph", "EPSG:32651", {"easting": 263105.982, "northing": 1626299.610}, 202),
            ):
                bdir = root / rid / "structures"
                (bdir / "cells").mkdir(parents=True)
                blob = sc.encode_cell(0, 0, [
                    sc.Record(obj_id, 100.0, 100.0, 5.0, 0.0, 10.0, 8.0, 4.0,
                              1, 20, 0, 0, 0),
                ], [], [])
                (bdir / "cells" / "c_0_0.bin").write_bytes(blob)
                (bdir / "manifest.json").write_text(json.dumps({
                    "version": sc.FORMAT_VERSION,
                    "crs": crs,
                    "origin": origin,
                    "cellSizeMeters": 2000.0,
                    "archetypes": list(sc.ARCHETYPES),
                    "roofs": list(sc.ROOFS),
                    "attribution": ["© OpenStreetMap contributors"],
                    "cells": [{"x": 0, "y": 0, "file": "cells/c_0_0.bin",
                               "records": 1, "meshes": 0, "lines": 0,
                               "bytes": len(blob)}],
                    "counts": {"records": 1, "meshes": 0},
                }))
            reg = root / "reg.toml"
            reg.write_text('regions = ["sg", "ph"]\n')
            issues, stats = cs.registry_cross_check(reg, root)
            self.assertEqual(issues, [])
            self.assertEqual(stats["sharedCells"], 0)
            self.assertEqual(stats["sharedBlocks"], 0)

    def test_pacific_eras_palettes_and_region_configs_are_complete(self):
        era_palette_pairs = (
            ("pacific_colonial_1942", "tropical_colonial", 1942),
            ("pacific_island_1942", "pacific_island", 1942),
            ("hawaii_1941", "hawaii_1941", 1941),
        )
        bindings = json.loads(
            (ROOT / "game/assets/structures/kits/palette_bindings.json").read_text())
        for era_name, palette_name, year in era_palette_pairs:
            with self.subTest(era=era_name):
                era = sc.load_era(era_name)
                self.assertEqual(era["region"], era_name)
                self.assertEqual(era["palette"], palette_name)
                self.assertEqual(era["year"], year)
                self.assertEqual(sorted(era["archetypes"]), sorted(sc.ARCHETYPES))

                palette = json.loads(
                    (ROOT / f"game/assets/structures/palettes/{palette_name}.json").read_text())
                self.assertEqual(sorted(palette["archetypes"]), sorted(sc.ARCHETYPES))
                self.assertEqual(len(palette["walls"]), 12)
                self.assertEqual(len(palette["roofs"]), 8)
                for archetype, entry in palette["archetypes"].items():
                    self.assertEqual(len(entry["walls"]), 8, archetype)
                    self.assertEqual(len(entry["roofs"]), 8, archetype)
                    self.assertTrue(all(0 <= i < 12 for i in entry["walls"]), archetype)
                    self.assertTrue(all(0 <= i < 8 for i in entry["roofs"]), archetype)
                    self.assertIn(entry["style"], range(8), archetype)
                self.assertIn(palette_name, bindings)
                self.assertEqual(len(bindings[palette_name]["wallMaterials"]), 12)
                self.assertEqual(len(bindings[palette_name]["roofMaterials"]), 8)

        pacific_reg = sc.load_registry(sc.THEATRES / "pacific-structures-regions.toml")
        self.assertEqual(len(pacific_reg), 32)
        from rasterio.warp import transform_bounds
        wgs_boxes = []
        for region_id in pacific_reg:
            theatre = sc.load_theatre(region_id)
            self.assertEqual(theatre.registry_path,
                             sc.THEATRES / "pacific-structures-regions.toml")
            self.assertEqual(theatre.config["region"]["height_source"], "geodetic")
            w, s, e, n = theatre.bounds_m
            gw, gs, ge, gn = transform_bounds(
                theatre.crs, "EPSG:4326",
                theatre.origin_e + w, theatre.origin_n + s,
                theatre.origin_e + e, theatre.origin_n + n,
            )
            wgs_boxes.append((region_id, gw, gs, ge, gn))
        for i in range(len(wgs_boxes)):
            id1, w1, s1, e1, n1 = wgs_boxes[i]
            for j in range(i + 1, len(wgs_boxes)):
                id2, w2, s2, e2, n2 = wgs_boxes[j]
                self.assertFalse(
                    w1 < e2 and w2 < e1 and s1 < n2 and s2 < n1,
                    f"Snapped bounds_m of {id1} and {id2} overlap in WGS84",
                )

    def test_ghsl_zip_validator_and_cog_extractor(self):
        import zipfile
        import numpy as np
        import rasterio
        from rasterio.transform import from_origin

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            html_fake = root / "fake.zip"
            html_fake.write_bytes(b"<!DOCTYPE html><html>maintenance</html>")
            self.assertFalse(fss._is_valid_ghsl_zip(html_fake))

            no_tif = root / "not_tif.zip"
            with zipfile.ZipFile(no_tif, "w") as zf:
                zf.writestr("readme.txt", "hello")
            self.assertFalse(fss._is_valid_ghsl_zip(no_tif))

            src_tif = root / "src.tif"
            arr = np.arange(1024, dtype=np.uint16).reshape(32, 32)
            with rasterio.open(
                src_tif, "w", driver="GTiff", width=32, height=32, count=1,
                dtype="uint16", crs="ESRI:54009",
                transform=from_origin(-18_041_000.0, 9_000_000.0, 100.0, 100.0),
                nodata=65535,
            ) as dst:
                dst.write(arr, 1)

            out_zip = root / "R1_C1.zip"
            fss.extract_ghsl_tile_from_cog(
                str(src_tif), "GHS_BUILT_S_E1975_GLOBE_R2023A_54009_100",
                "V1-0", "R1_C1", out_zip, tile_px=16,
            )
            self.assertTrue(fss._is_valid_ghsl_zip(out_zip))
            tif_name = "GHS_BUILT_S_E1975_GLOBE_R2023A_54009_100_V1_0_R1_C1.tif"
            with rasterio.open(f"/vsizip/{out_zip}/{tif_name}") as check:
                self.assertEqual((check.width, check.height), (16, 16))
                self.assertEqual(check.nodata, 65535)
                self.assertTrue(np.array_equal(check.read(1), arr[:16, :16]))
            self.assertEqual(
                fss._ghsl_s3_cog_url("GHS_BUILT_S_E1975_GLOBE_R2023A_54009_100", "V1-0"),
                "https://jrc-ghsl.s3.amazonaws.com/ghs-built-s/r2023a/54009/100m/1975/"
                "GHS_BUILT_S_E1975_GLOBE_R2023A_54009_100_V1_0.tif",
            )


if __name__ == "__main__":
    unittest.main()
