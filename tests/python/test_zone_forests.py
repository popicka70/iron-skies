import gzip
import json
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build_solomons_forests as bsf  # noqa: E402
import build_zone_forests as bzf  # noqa: E402


class ZoneForestsTests(unittest.TestCase):
    def test_pack_isf1_tile_emits_header_and_swamp_extension(self) -> None:
        tree = np.zeros((1000, 1000), dtype=bool)
        mangrove = np.zeros((1000, 1000), dtype=bool)
        tree[100:220, 100:220] = True
        mangrove[300:380, 300:380] = True
        gz, polys = bsf.pack_isf1_tile(tree, mangrove, 0, 0)
        raw = gzip.decompress(gz)
        self.assertTrue(raw.startswith(b"ISF1"))
        self.assertIn(b"SWP1", raw)
        self.assertGreaterEqual(polys, 2)

    def test_forest_zones_match_regional_zone_registry_origins(self) -> None:
        zones = bzf.load_zones()
        self.assertEqual(len(zones), 9)
        cs_text = (ROOT / "src" / "IronSkies.FlightModel" / "World" / "RegionalZoneRegistry.cs").read_text(encoding="utf-8")
        for z in zones:
            zid = z["id"]
            self.assertIn(f'Id: "{zid}"', cs_text, f"missing zone {zid}")
            m = re.search(
                rf'Id:\s*"{re.escape(zid)}".*?Crs:\s*"([^"]+)".*?OriginEasting:\s*([0-9.]+).*?OriginNorthing:\s*([0-9.]+)',
                cs_text,
                re.DOTALL,
            )
            self.assertIsNotNone(m, zid)
            self.assertEqual(z["crs"], m.group(1), zid)
            self.assertAlmostEqual(float(z["origin_e"]), float(m.group(2)), places=2, msg=zid)
            self.assertAlmostEqual(float(z["origin_n"]), float(m.group(3)), places=2, msg=zid)


if __name__ == "__main__":
    unittest.main()
