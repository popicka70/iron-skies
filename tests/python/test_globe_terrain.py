"""Unit tests for build_globe_terrain.py bounds union and catalog extension (spec 0025)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_globe_terrain as bgt  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
