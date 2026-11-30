"""Unit tests for the shared polder/water mask (spec 0010).

Run: python3 -m unittest discover -s tests/python
The committed mask is checked at the 1944 reference points; a tiny synthetic
mask exercises the HeightSource integration without any terrain data.
"""

from __future__ import annotations

import base64
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tests" / "python"))

import height_source as hs  # noqa: E402
import water_mask  # noqa: E402
from test_height_source import write_tileset  # noqa: E402

MASK = ROOT / "game" / "assets" / "water" / "polder-mask.json"


def write_mask(path: Path, cells: list[list[int]], *, overrides=None) -> None:
    values = np.asarray(cells, dtype=np.uint8)
    payload = {
        "id": "synthetic",
        "cellSizeMeters": 250.0,
        "boundsLocalMeters": [-250.0, -250.0, 250.0, 250.0],
        "width": int(values.shape[1]),
        "height": int(values.shape[0]),
        "rowOrder": "north-to-south",
        "data": base64.b64encode(zlib.compress(values.tobytes(), 9)).decode(),
        "overrides": overrides or [],
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


class CommittedMaskTests(unittest.TestCase):
    def setUp(self):
        self.mask = water_mask.WaterMask.load(MASK)

    def class_at(self, lat: float, lon: float) -> int:
        from rasterio.warp import transform

        easting, northing = transform("EPSG:4326", "EPSG:32630", [lon], [lat])
        meta = json.loads(
            (ROOT / "game" / "assets" / "terrain" / "europe-1944" / "meta.json")
            .read_text(encoding="utf-8"))
        return self.mask.class_at(
            easting[0] - meta["origin"]["easting"],
            northing[0] - meta["origin"]["northing"])

    def test_1944_land_is_land(self):
        for name, lat, lon in (
            ("Haarlemmermeer", 52.30, 4.70),
            ("Beemster", 52.55, 4.90),
            ("Wieringermeer", 52.85, 5.05),
            ("Noordoostpolder", 52.70, 5.75),
            ("Zuidplaspolder", 52.00, 4.60),
            ("Moeres", 51.03, 2.55),
            ("Walcheren", 51.50, 3.60),
            ("Nieuwpoort polder", 51.10, 2.62),
            ("Diksmuide polder", 51.05, 2.82),
            ("Dunkirk polder", 51.00, 2.47),
            ("Fens", 52.52, 0.20),
            ("Romney Marsh", 50.93, 0.95),
        ):
            self.assertEqual(self.class_at(lat, lon), water_mask.WaterClass.LAND, name)

    def test_1944_water_is_water(self):
        for name, lat, lon in (
            ("Flevoland", 52.45, 5.55),
            ("Markerwaard", 52.60, 5.30),
        ):
            self.assertEqual(self.class_at(lat, lon), water_mask.WaterClass.WATER, name)

    def test_open_sea_falls_back_to_height(self):
        self.assertEqual(
            self.class_at(52.80, 3.50), water_mask.WaterClass.UNKNOWN)
        self.assertTrue(self.mask.is_water(300000.0, 350000.0, -25.0))

    def test_land_below_sea_level_keeps_height(self):
        from rasterio.warp import transform

        easting, northing = transform("EPSG:4326", "EPSG:32630", [4.70], [52.30])
        meta = json.loads(
            (ROOT / "game" / "assets" / "terrain" / "europe-1944" / "meta.json")
            .read_text(encoding="utf-8"))
        east = easting[0] - meta["origin"]["easting"]
        north = northing[0] - meta["origin"]["northing"]
        self.assertFalse(self.mask.is_water(east, north, -4.0))


class HeightSourceMaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        tiles = {
            (0, 0): [[-5, -5, -5], [-5, -5, -5], [-5, -5, -5]],
            (1, 0): [[-100, -100, -100], [-100, -100, -100], [-100, -100, -100]],
            (0, 1): [[-5, -5, -5], [-5, -5, -5], [-5, -5, -5]],
            (1, 1): [[-5, -5, -5], [-5, -5, -5], [-5, -5, -5]],
        }
        write_tileset(self.root, "europe-30m-tiles-1944", tiles, compressed=True)
        # Row 0 north: [land, water; unknown, land].
        self.mask_path = self.root / "mask.json"
        write_mask(self.mask_path, [
            [water_mask.WaterClass.LAND, water_mask.WaterClass.WATER],
            [water_mask.WaterClass.UNKNOWN, water_mask.WaterClass.LAND],
        ])
        self.source = hs.HeightSource(
            "no-terrain-region", self.root, water_mask_path=self.mask_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_polder_keeps_negative_height(self):
        self.assertEqual(self.source(-150.0, 150.0), -5.0)
        self.assertGreaterEqual(self.source(-150.0, 150.0), -100.0)

    def test_water_returns_sea_level(self):
        self.assertEqual(self.source(150.0, 150.0), 0.0)

    def test_unknown_low_ground_uses_height_rule(self):
        self.assertEqual(self.source(-150.0, -150.0), 0.0)
        self.assertEqual(self.source(150.0, -150.0), -5.0)

    def test_describe_names_the_mask(self):
        self.assertIn("synthetic", self.source.describe())

    def test_era_override_wins_inside_land_cell(self):
        write_mask(self.mask_path, [
            [water_mask.WaterClass.LAND, water_mask.WaterClass.LAND],
            [water_mask.WaterClass.LAND, water_mask.WaterClass.LAND],
        ], overrides=[{
            "kind": "water",
            "name": "Flevoland",
            "ringLocalMeters": [[0, 0], [250, 0], [250, 250], [0, 250]],
        }])
        source = hs.HeightSource(
            "no-terrain-region", self.root, water_mask_path=self.mask_path)
        self.assertEqual(source(150.0, 150.0), 0.0)
        self.assertEqual(source(-150.0, 150.0), -5.0)


if __name__ == "__main__":
    unittest.main()
