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
        self.assertEqual(len(zones), 31)
        cs_text = (ROOT / "src" / "IronSkies.FlightModel" / "World" / "RegionalZoneRegistry.cs").read_text(encoding="utf-8")
        for z in zones:
            zid = z["id"]
            self.assertIn(f'"{zid}"', cs_text, f"missing zone {zid}")
            m = re.search(
                rf'Id:\s*"{re.escape(zid)}".*?Crs:\s*"([^"]+)".*?OriginEasting:\s*([0-9.]+).*?OriginNorthing:\s*([0-9.]+)',
                cs_text,
                re.DOTALL,
            ) or re.search(
                rf'PacificHub\(\s*"{re.escape(zid)}"\s*,\s*"[^"]+"\s*,\s*"([^"]+)"\s*,\s*([0-9.]+)\s*,\s*([0-9.]+)',
                cs_text,
            )
            self.assertIsNotNone(m, zid)
            self.assertEqual(z["crs"], m.group(1), zid)
            self.assertAlmostEqual(float(z["origin_e"]), float(m.group(2)), places=2, msg=zid)
            self.assertAlmostEqual(float(z["origin_n"]), float(m.group(3)), places=2, msg=zid)

    def test_osm_vegetation_fallback_builds_isf1_when_worldcover_missing(self) -> None:
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cache = root / "wc"
            terrain = root / "terrain"
            osm_cache = root / "osm"
            osm_cache.mkdir()
            fake_pbf = osm_cache / "fake.osm.pbf"
            fake_pbf.write_bytes(b"")
            zone = {
                "id": "atoll-test-1942",
                "crs": "EPSG:32601",
                "origin_e": 462709.972,
                "origin_n": 3120523.957,
                "bounds_wgs84": [-177.6, 28.0, -177.1, 28.5],
                "half_extent_m": 16000,
                "include_shrub": True,
            }
            poly = {
                "type": "Polygon",
                "coordinates": [[
                    (462709.972 + 2000.0, 3120523.957 + 2000.0),
                    (462709.972 + 3000.0, 3120523.957 + 2000.0),
                    (462709.972 + 3000.0, 3120523.957 + 3000.0),
                    (462709.972 + 2000.0, 3120523.957 + 3000.0),
                    (462709.972 + 2000.0, 3120523.957 + 2000.0),
                ]],
            }
            with mock.patch.object(bzf.fcs, "ensure_worldcover_tiles", return_value=[]), \
                 mock.patch.object(bzf, "resolve_zone_osm_pbfs", return_value=[fake_pbf]), \
                 mock.patch.object(bzf, "extract_osm_vegetation_geoms", return_value=([(poly, 1)], [])):
                res = bzf.build_zone(zone, cache, terrain, workers=1, osm_cache=osm_cache)
            self.assertEqual(res["source"], "osm")
            self.assertGreaterEqual(res["tiles"], 1)
            self.assertGreaterEqual(res["polygons"], 1)
            manifest = json.loads((terrain / "atoll-test-1942" / "forests" / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn("OpenStreetMap", manifest["attribution"])
            self.assertEqual(len(manifest["tiles"]), res["tiles"])


if __name__ == "__main__":
    unittest.main()
