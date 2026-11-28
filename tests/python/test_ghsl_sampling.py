"""Extent-invariant GHSL sampling tests (spec 0010 P2).

Writes a tiny ESRI:54009 GeoTIFF in a temp directory with known pixel values
and samples it through ``build_structures.ghsl_fraction``: no downloads, no
real GHSL tiles, no OSM data.

Run: python3 -m unittest discover -s tests/python
"""

from __future__ import annotations

import math
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from rasterio.transform import from_origin  # noqa: E402
from rasterio.warp import transform  # noqa: E402

import build_structures as bs  # noqa: E402
import structures_common as sc  # noqa: E402

NORMANDY_CONFIG = ROOT / "theatres" / "normandy-1944" / "structures.toml"
WIDTH = HEIGHT = 60          # 6 km of 100 m cells around the shared origin
RESOLUTION = bs.GHSL_RESOLUTION_M


def make_theatre(bounds: tuple[float, float, float, float], lock_dir: Path) -> sc.Theatre:
    """A structures-only theatre (no lock file or terrain meta.json needed)."""
    config = tomllib.loads(NORMANDY_CONFIG.read_text())
    config.update({
        "era": "normandy",
        "cell_size_m": 2000,
        "block_size_m": 8000,
        "region": {"bounds_m": list(bounds), "tier": "A"},
    })
    return sc.Theatre(
        id="ghsl-test",
        crs=sc.CRS,
        origin_e=sc.ORIGIN_EASTING,
        origin_n=sc.ORIGIN_NORTHING,
        bounds_m=bounds,
        tier="A",
        config=config,
        lock_path=lock_dir / "structures.lock.json",
    )


class GhslSamplingTests(unittest.TestCase):
    """Sample a hand-written raster through two differently sized regions."""

    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="iron-skies-ghsl-")
        cls.addClassCleanup(cls._temp.cleanup)
        root = Path(cls._temp.name)
        cls.tile = root / "ghsl.tif"

        ox, oy = transform(sc.CRS, bs.GHSL_CRS, [sc.ORIGIN_EASTING],
                           [sc.ORIGIN_NORTHING])
        # Raster top-left on the 100 m grid, ~3 km west/north of the origin.
        left = math.floor((ox[0] - 3_000.0) / RESOLUTION) * RESOLUTION
        top = math.ceil((oy[0] + 3_000.0) / RESOLUTION) * RESOLUTION
        cls.transform = from_origin(left, top, RESOLUTION, RESOLUTION)

        data = np.zeros((HEIGHT, WIDTH), dtype=np.uint16)
        # Known values, the 3×3 rule and a nodata cell.
        data[20, 20] = 10_000          # fully built-up cell
        data[20, 25] = 2_500           # quarter built-up, neighbours empty
        data[29, 30] = 3_000           # 0.3 in the cell north of the sample
        data[40, 40] = bs.GHSL_NODATA  # nodata → 0
        profile = {
            "driver": "GTiff", "width": WIDTH, "height": HEIGHT, "count": 1,
            "dtype": "uint16", "crs": bs.GHSL_CRS, "transform": cls.transform,
            "nodata": bs.GHSL_NODATA,
        }
        with rasterio.open(cls.tile, "w", **profile) as dst:
            dst.write(data, 1)

        cls.small = make_theatre((-8_000.0, -8_000.0, 8_000.0, 8_000.0), root)
        cls.large = make_theatre((-16_000.0, -16_000.0, 16_000.0, 16_000.0), root)

        # Sample points are the centres of chosen raster cells, expressed in
        # local UTM metres so both theatres see exactly the same coordinates.
        cls.pixel_points = [(20, 20), (20, 25), (30, 30), (30, 32), (40, 40)]
        xs, ys = [], []
        for row, col in cls.pixel_points:
            mx = left + (col + 0.5) * RESOLUTION
            my = top - (row + 0.5) * RESOLUTION
            ex, ny = transform(bs.GHSL_CRS, sc.CRS, [mx], [my])
            xs.append(ex[0] - sc.ORIGIN_EASTING)
            ys.append(ny[0] - sc.ORIGIN_NORTHING)
        cls.xs, cls.ys = xs, ys

    def sample(self, theatre: sc.Theatre) -> np.ndarray:
        return bs.ghsl_fraction(theatre, [self.tile], self.xs, self.ys)

    def test_known_values(self):
        fractions = self.sample(self.small)
        self.assertAlmostEqual(fractions[0], 1.0)      # 10,000 m²
        self.assertAlmostEqual(fractions[1], 0.25)     # 2,500 m²

    def test_3x3_max_rule(self):
        fractions = self.sample(self.small)
        # Own pixel is empty; the cell to its north holds 3,000 m².
        self.assertAlmostEqual(fractions[2], 0.3)
        # Two cells away the same 3,000 m² cell is outside the 3×3 window.
        self.assertAlmostEqual(fractions[3], 0.0)
        # A nodata cell reads as 0.
        self.assertAlmostEqual(fractions[4], 0.0)

    def test_extent_invariance(self):
        small = self.sample(self.small)
        large = self.sample(self.large)
        np.testing.assert_array_equal(small, large)

    def test_empty_tile_list_is_all_zeros(self):
        fractions = bs.ghsl_fraction(self.small, [], self.xs, self.ys)
        np.testing.assert_array_equal(fractions, np.zeros(len(self.xs)))


if __name__ == "__main__":
    unittest.main()
