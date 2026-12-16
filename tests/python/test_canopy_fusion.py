"""Unit tests for ESA WorldCover + TCD canopy fusion (Spec 0049)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon, box

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_forests as bf  # noqa: E402
import canopy_fusion as cf  # noqa: E402
import structures_common as sc  # noqa: E402
from fetch_canopy_sources import worldcover_tiles_for_bbox  # noqa: E402


class CanopyFusionTests(unittest.TestCase):
    def test_worldcover_tile_selection_for_se_england(self) -> None:
        tags = worldcover_tiles_for_bbox(-1.8, 50.6, 1.6, 51.8)
        self.assertEqual(tags, ["N48E000", "N48W003", "N51E000", "N51W003"])

    def test_classify_fused_tags_includes_orchard_and_scrub(self) -> None:
        self.assertEqual(cf.classify_fused_forest_tags({"natural": "wood"}), (True, False, "wood"))
        self.assertEqual(cf.classify_fused_forest_tags({"landuse": "orchard"}), (True, True, "orchard"))
        self.assertEqual(cf.classify_fused_forest_tags({"natural": "scrub"}), (True, True, "scrub"))
        self.assertEqual(cf.classify_fused_forest_tags({"natural": "grassland"}), (False, False, "none"))

    def test_extract_gap_fill_subtracts_built_water_osm_and_buildings(self) -> None:
        dim = 1000  # real 1000 x 16 m = 16 km production tile
        cell_m = 16
        tile_m = dim * cell_m
        wc = np.full((dim, dim), 30, dtype=np.uint8)  # grassland background

        # Rural copse block at cols 100..112, rows 100..112 (192x192 m = ~140 cells)
        wc[100:112, 100:112] = cf.WC_TREE
        # Urban backyard trees adjacent to built-up (rows 598..602)
        wc[600:604, 600:612] = cf.WC_TREE
        wc[598:602, 598:614] = cf.WC_BUILT
        # Single isolated noisy pixel -> filtered out (< MIN_SAT_PIXELS)
        wc[850, 850] = cf.WC_TREE
        # OSM wood polygon covering a mapped stand
        wc[100:112, 350:362] = cf.WC_TREE
        existing_osm = [box(350 * cell_m, tile_m - 112 * cell_m, 362 * cell_m, tile_m - 100 * cell_m)]
        # Building sitting inside top-right corner of the valid rural copse
        building = [box(109 * cell_m, tile_m - 103 * cell_m, 111 * cell_m, tile_m - 101 * cell_m)]

        polys = cf.extract_tile_gap_fill_polygons(
            wc_grid=wc,
            existing_geoms_local=existing_osm,
            exclusion_geoms_local=[],
            building_geoms_local=building,
            cell_m=cell_m,
            tile_m=tile_m,
        )
        self.assertEqual(len(polys), 1, f"Expected 1 rural copse, got {len(polys)}")
        copse = polys[0]
        # Building footprint inside copse must not be covered, nor existing OSM box
        self.assertFalse(copse.intersects(building[0].buffer(-1.0)))
        self.assertFalse(copse.intersects(existing_osm[0].buffer(-1.0)))

        # Verify ISF1 encode/decode determinism round-trip
        weights = (100, 100, 20, 15, 0, 20)
        rings = [np.asarray(copse.exterior.coords)[:-1]] + [
            np.asarray(r.coords)[:-1] for r in copse.interiors
        ]
        piece = bf.Piece(osm_id=cf.synthetic_osm_id(1, 2, 0, rings[0]),
                         leaf=0, weights=weights, rings=rings, height=160)
        blob = bf.encode_tile([piece], mask_cells=dim)
        decoded = bf.decode_tile(blob)
        self.assertEqual(len(decoded["pieces"]), 1)
        self.assertGreater(int(decoded["coverage"].sum()), 50)

    def test_optional_tcd_gate_filters_sparse_cover(self) -> None:
        dim = 64
        cell_m = 16
        tile_m = dim * cell_m
        wc = np.full((dim, dim), 30, dtype=np.uint8)
        tcd = np.zeros((dim, dim), dtype=np.uint8)
        wc[10:18, 10:18] = cf.WC_TREE
        tcd[10:18, 10:18] = 10  # below 20% HRL TCD threshold
        wc[30:38, 30:38] = cf.WC_TREE
        tcd[30:38, 30:38] = 65  # valid dense copse
        polys = cf.extract_tile_gap_fill_polygons(
            wc_grid=wc, existing_geoms_local=[], exclusion_geoms_local=[],
            building_geoms_local=[], cell_m=cell_m, tile_m=tile_m, tcd_grid=tcd,
        )
        self.assertEqual(len(polys), 1)

    def test_structure_cells_mask_excludes_records_meshes_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cells_dir = Path(tmp)
            rec = sc.Record(
                id=1, east=800.0, north=1200.0, elevation=10.0, yaw=0.0,
                length=40.0, width=20.0, eave=8.0, roof=0, pitch=20,
                archetype=0, variant=0, flags=0,
            )
            mesh = sc.Mesh(
                id=2, archetype=0, variant=0, flags=0, roof=0, eave=10.0, elevation=10.0,
                rings=[[(1500.0, 1500.0), (1560.0, 1500.0), (1560.0, 1560.0), (1500.0, 1560.0)]],
                triangles=[(0, 1, 2), (0, 2, 3)],
            )
            line = sc.Line(kind=0, flags=0, bridge=0, width=10.0, points=[(200.0, 200.0), (400.0, 200.0)])
            (cells_dir / "c_0_0.bin").write_bytes(sc.encode_cell(0, 0, [rec], [mesh], [line]))

            dim = 1000
            mask = cf.rasterize_structure_cells_mask(cells_dir, tx=0, ty=0, tile_m=16000, cell_m=16)
            self.assertIsNotNone(mask)
            assert mask is not None
            self.assertEqual(mask.shape, (dim, dim))
            # Check record center (800 m E, 1200 m N) -> col 50, row (16000-1200)/16 = 925
            self.assertTrue(bool(mask[925, 50]))
            # Check mesh center (1530 m E, 1530 m N) -> col 95, row 904
            self.assertTrue(bool(mask[904, 95]))
            # Check road midpoint (300 m E, 200 m N) -> col 18, row 987
            self.assertTrue(bool(mask[987, 18]))
            # Distant rural point (8000 m E, 8000 m N) stays False
            self.assertFalse(bool(mask[500, 500]))

    def test_fetch_canopy_skips_ocean_404(self) -> None:
        import urllib.error
        from unittest.mock import patch
        import fetch_canopy_sources as fcs

        def fake_urlopen(req, timeout=20):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(fcs.urllib.request, "urlopen", side_effect=fake_urlopen):
                paths_chk = fcs.ensure_worldcover_tiles(["N57W009"], cache_dir=Path(tmp), check_only=True)
                paths_get = fcs.ensure_worldcover_tiles(["N57W009"], cache_dir=Path(tmp), check_only=False)
        self.assertEqual(paths_chk, [])
        self.assertEqual(paths_get, [])


if __name__ == "__main__":
    unittest.main()
