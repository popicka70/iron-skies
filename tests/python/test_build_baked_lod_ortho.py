"""Unit tests for Spec 0050 offline world baker (`tools/build_baked_lod_ortho.py`)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_baked_lod_ortho as bk  # noqa: E402
import structures_common as sc  # noqa: E402


class BakedLodOrthoTests(unittest.TestCase):
    def test_self_test_and_srgb_roundtrip(self) -> None:
        self.assertEqual(bk.run_self_test(), 0)
        rng = np.linspace(0.0, 1.0, 64, dtype=np.float32).reshape(8, 8, 1)
        rgb = np.repeat(rng, 3, axis=-1)
        roundtrip = bk.linear_to_srgb(bk.srgb_to_linear(rgb))
        self.assertLess(float(np.abs(roundtrip - rgb).max()), 1e-5)

    def test_composite_structures_zero_directional_bias_and_deterministic(self) -> None:
        roofs_lin, arch_map = bk.load_roof_lut("england")
        with tempfile.TemporaryDirectory() as tmp:
            cells_dir = Path(tmp) / "cells"
            cells_dir.mkdir()
            # Centered building in a 2000 m cell (1000, 1000) -> N/S/E/W symmetric AO
            rec = sc.Record(
                id=1, east=1000.0, north=1000.0, elevation=10.0, yaw=0.0,
                length=80.0, width=80.0, eave=10.0, roof=0, pitch=20,
                archetype=0, variant=2, flags=0,
            )
            (cells_dir / "c_0_0.bin").write_bytes(sc.encode_cell(0, 0, [rec], [], []))

            base = np.full((256, 256, 3), 0.06, dtype=np.float32)
            out1, frac1 = bk.composite_structures_and_water(
                base.copy(), (0.0, 0.0, 2000.0, 2000.0), [cells_dir], [], roofs_lin, arch_map,
            )
            out2, frac2 = bk.composite_structures_and_water(
                base.copy(), (0.0, 0.0, 2000.0, 2000.0), [cells_dir], [], roofs_lin, arch_map,
            )
            np.testing.assert_array_equal(out1, out2)
            self.assertAlmostEqual(frac1, frac2)
            self.assertGreater(frac1, 0.0)
            # Symmetric AO around center (row 128, col 128): 12 px N vs 12 px S & W vs E
            # (ignoring tiny roof grain inside building; test street outside building!)
            self.assertLess(abs(float(out1[116, 128].mean()) - float(out1[140, 128].mean())), 0.005)
            self.assertLess(abs(float(out1[128, 116].mean()) - float(out1[128, 140].mean())), 0.005)

    def test_delta_e76_zero_on_identical_arrays(self) -> None:
        arr = np.full((16, 16, 3), 0.35, dtype=np.float32)
        self.assertAlmostEqual(bk.mean_delta_e76(arr, arr), 0.0, places=4)

    def test_multi_region_palette_lookup_and_manifest_merge(self) -> None:
        import json

        # Paris, Rotterdam (low countries), Normandy, Birmingham (englisch), Edinburgh, Marseille
        expected = [
            ((210000.0, -50000.0, 218000.0, -42000.0), ("paris-1944",), "paris"),
            ((350000.0, 320000.0, 358000.0, 328000.0), ("low-countries-1944",), "lowcountries"),
            ((0.0, 0.0, 8000.0, 8000.0), ("normandy-1944",), "normandy"),
            ((-100000.0, 300000.0, -92000.0, 308000.0), ("england-wales-1944",), "englisch"),
            ((-160000.0, 720000.0, -152000.0, 728000.0), ("scotland-north-england-1944",), "schottisch"),
            ((520000.0, -580000.0, 528000.0, -572000.0), ("provence-1944",), "provencal"),
            ((520000.0, 260000.0, 528000.0, 268000.0), ("rhine-ruhr-1944",), "rheinland"),
            ((720000.0, 480000.0, 728000.0, 488000.0), ("germany-north-1944",), "norddeutsch"),
            ((920000.0, 380000.0, 928000.0, 388000.0), ("germany-central-1944",), "mitteldeutsch"),
            ((860000.0, -100000.0, 868000.0, -92000.0), ("germany-south-austria-1944",), "sueddeutsch"),
            ((1040000.0, 140000.0, 1048000.0, 148000.0), ("czechia-1944",), "czech"),
            ((1200000.0, 380000.0, 1208000.0, 388000.0), ("poland-west-1944",), "polishwest"),
            ((700000.0, 720000.0, 708000.0, 728000.0), ("denmark-norway-1944",), "nordisk"),
            ((1340000.0, 1520000.0, 1348000.0, 1528000.0), ("finland-south-1944",), "suomi"),
            ((848000.0, -352000.0, 856000.0, -344000.0), ("italy-north-1944",), "padano"),
            ((1216000.0, -720000.0, 1224000.0, -712000.0), ("italy-central-south-1944",), "romano"),
            ((1112000.0, -976000.0, 1120000.0, -968000.0), ("med-islands-1944",), "insulare"),
            ((1368000.0, -320000.0, 1376000.0, -312000.0), ("yugoslavia-nw-1944",), "ilirski"),
            ((2192000.0, -848000.0, 2200000.0, -840000.0), ("greece-1944",), "elliniko"),
            ((1904000.0, -112000.0, 1912000.0, -104000.0), ("balkans-romania-1944",), "valah"),
            ((2032000.0, -440000.0, 2040000.0, -432000.0), ("balkans-south-1944",), "balkanski"),
            ((1480000.0, 1184000.0, 1488000.0, 1192000.0), ("baltics-1944",), "baltic"),
            ((1840000.0, 960000.0, 1848000.0, 968000.0), ("belarus-1944",), "ruthenian"),
            ((2480000.0, 224000.0, 2488000.0, 232000.0), ("ukraine-south-1944",), "pontic"),
            ((1824000.0, 1496000.0, 1832000.0, 1504000.0), ("russia-northwest-1944",), "ingrian"),
            ((2336000.0, 1088000.0, 2344000.0, 1096000.0), ("russia-west-1944",), "centralrussian"),
            ((1000000.0, -1640000.0, 1008000.0, -1632000.0), ("tunisia-1944",), "northafrica"),
        ]
        for bounds_m, pref, want_pal in expected:
            pal, cells_dirs, _ = bk.resolve_palette_and_sources(bounds_m, pref)
            self.assertEqual(pal, want_pal, f"Expected {want_pal} for {bounds_m}, got {pal}")
            self.assertGreaterEqual(len(cells_dirs), 1)
            roofs_lin, _ = bk.load_roof_lut(pal)
            self.assertGreaterEqual(len(roofs_lin), 8)
        self.assertEqual(len(bk.WAVE_PRESETS[3]), 20)

        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            seed = {
                "version": 1,
                "tiles": [{"bx": 0, "by": 31, "file": "tiles/b_0_31.jpg.bin", "bytes": 1000}],
            }
            (td / "manifest.json").write_text(json.dumps(seed), encoding="utf-8")
            merged = bk.merge_tier2_manifest(
                td, [{"bx": 26, "by": -7, "file": "tiles/b_26_-7.jpg.bin", "bytes": 2000}], "europe-wave1-1944"
            )
            self.assertEqual(merged["counts"]["tiles"], 2)
            self.assertEqual(merged["counts"]["bytes"], 3000)
            self.assertTrue((td / "LICENSE-DATA.txt").is_file())

    def test_flat_tile_bounds_matches_north_to_south_index_and_seams(self) -> None:
        # London (0 E, 252000 N) sits inside tile_31_27 (tile_north_origin y=27).
        w, s, e, n = bk._flat_tile_bounds(31, 27, 2000000.0, 64080.0)
        self.assertTrue(w <= 0.0 <= e, f"expected 0 E in [{w}, {e}]")
        self.assertTrue(s <= 252000.0 <= n, f"expected 252000 N in [{s}, {n}]")
        # South edge of tile (31, 27) must equal north edge of tile (31, 28).
        _, s27, _, _ = bk._flat_tile_bounds(31, 27, 2000000.0, 64080.0)
        _, _, _, n28 = bk._flat_tile_bounds(31, 28, 2000000.0, 64080.0)
        self.assertEqual(s27, n28)


if __name__ == "__main__":
    unittest.main()
