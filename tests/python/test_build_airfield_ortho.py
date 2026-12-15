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

    def test_utm30n_center_and_source_routing(self) -> None:
        east, north = bao.wgs84_to_utm30n(49.1733, -0.45)
        self.assertGreater(east, 650000.0)
        self.assertLess(east, 720000.0)
        self.assertGreater(north, 5440000.0)
        self.assertLess(north, 5460000.0)

        ce, cn, ue, un = bao.compute_airfield_center(
            {"lat": 49.27, "lon": -0.35, "exactLocalEast": 700.0, "exactLocalNorth": 5900.0},
            691506.364, 5455241.9)
        self.assertEqual((ce, cn), (700.0, 5900.0))
        self.assertAlmostEqual(ue, 692206.364, places=3)
        self.assertAlmostEqual(un, 5461141.9, places=3)

        self.assertEqual(bao.select_source(49.17, -0.45, "auto", "France").source_id, "ign-bdortho")
        self.assertEqual(bao.select_source(50.68, 3.07, "auto", "France").source_id, "ign-bdortho")
        self.assertEqual(bao.select_source(51.4, 7.2, "auto", "Germany").source_id, "nrw-dop")
        self.assertEqual(bao.select_source(51.5, -0.1, "auto", "United Kingdom").source_id, "s2gm")

    def test_wms_url_warp_and_user_agent(self) -> None:
        self.assertIn("IronSkies-", bao.USER_AGENT)
        self.assertNotIn("@", bao.USER_AGENT)
        src = bao.SOURCES["ign-bdortho"]
        bbox = bao.compute_wms_bbox_wgs84(49.1733, -0.45, 4096.0)
        url = bao.build_wms_url(src, bbox, 1024)
        self.assertIn("ORTHOIMAGERY.ORTHOPHOTOS", url)
        self.assertIn("CRS=CRS%3A84", url)
        self.assertIn("WIDTH=1024", url)

        e_caen, n_caen = bao.wgs84_to_utm30n(49.1733, -0.45)
        warped = bao.reproject_wgs84_to_utm30n(
            Image.new("RGB", (64, 64), (110, 138, 115)),
            bbox, e_caen, n_caen, 4096.0, 64)
        self.assertEqual(warped.size, (64, 64))
        px = bao.calibrate_wms_tone(Image.new("RGB", (8, 8), (130, 150, 140))).getpixel((0, 0))
        self.assertLess(px[2], px[1])

    def test_write_patch_and_manifest_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "airfield-ortho-1944"
            img = Image.new("RGB", (128, 128), (96, 112, 80))
            af = {"id": "airfield-carpiquet"}
            src = bao.SOURCES["ign-bdortho"]
            entry = bao.write_airfield_patch(
                out_dir, af, img, src, 5120.0, -3400.0, 4096.0, 4.0)
            manifest = bao.write_manifest(out_dir, "europe-1944", {entry["id"]: entry})
            self.assertTrue((out_dir / "LICENSE-DATA.txt").is_file())
            parsed = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(parsed["airfields"][0]["id"], "airfield-carpiquet")
            data = (out_dir / parsed["airfields"][0]["file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), entry["sha256"])


if __name__ == "__main__":
    unittest.main()
