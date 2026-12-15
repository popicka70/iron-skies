import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_airfield_ortho as bao  # noqa: E402


class TestBuildAirfieldOrtho(unittest.TestCase):
    def test_licence_whitelist_and_rejection(self) -> None:
        bao.validate_licence("Etalab Open Licence 2.0")
        bao.validate_licence("dl-de/by-2-0")
        bao.validate_licence("Copernicus Sentinel data")
        for forbidden in ("CC BY-NC-SA 4.0", "CC BY-SA 4.0", "All Rights Reserved"):
            with self.assertRaises(ValueError):
                bao.validate_licence(forbidden)

    def test_utm30n_and_source_routing(self) -> None:
        east, north = bao.wgs84_to_utm30n(49.1733, -0.45)
        self.assertGreater(east, 650000.0)
        self.assertLess(east, 720000.0)
        self.assertGreater(north, 5440000.0)
        self.assertLess(north, 5460000.0)

        self.assertEqual(bao.select_source(49.17, -0.45, "auto").source_id, "ign-bdortho")
        self.assertEqual(bao.select_source(51.4, 7.2, "auto").source_id, "nrw-dop")
        self.assertEqual(bao.select_source(51.5, -0.1, "auto").source_id, "s2gm")

    def test_wms_url_and_user_agent(self) -> None:
        self.assertIn("IronSkies-", bao.USER_AGENT)
        self.assertNotIn("@", bao.USER_AGENT)
        src = bao.SOURCES["ign-bdortho"]
        url = bao.build_wms_url(src, 49.1733, -0.45, 4096.0, 1024)
        self.assertIn("ORTHOIMAGERY.ORTHOPHOTOS", url)
        self.assertIn("CRS=CRS%3A84", url)
        self.assertIn("WIDTH=1024", url)

    def test_write_patch_and_manifest_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "airfield-ortho-1944"
            img = Image.new("RGB", (128, 128), (96, 112, 80))
            af = {"id": "airfield-carpiquet"}
            src = bao.SOURCES["ign-bdortho"]
            entry = bao.write_airfield_patch(
                out_dir, af, img, src, 5120.0, -3400.0, 4096.0, 4.0)
            manifest = bao.write_manifest(out_dir, "europe-1944", {entry["id"]: entry})
            parsed = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(parsed["airfields"][0]["id"], "airfield-carpiquet")
            data = (out_dir / parsed["airfields"][0]["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])


if __name__ == "__main__":
    unittest.main()
