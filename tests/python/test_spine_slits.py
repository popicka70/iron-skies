"""Slits in the hull behind the pilot (tools/check_spine_slits.py)."""

from __future__ import annotations

import subprocess
import sys
import tomllib
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_spine_slits  # noqa: E402

EYE = (0.0, 1.0, 0.0)
TEETH_CM2 = 10.0  # 2 mm above the skin: 5; 0.5 mm: 21, seen in the game as dark teeth along the edge


def loose_part(tri: np.ndarray) -> np.ndarray:
    """Number of the loose part of every triangle; vertices are joined by their place."""
    ids = np.unique(np.round(tri.reshape(-1, 3) / 2e-4).astype(int), axis=0, return_inverse=True)[1].reshape(-1, 3)
    low = np.arange(ids.max() + 1)
    while True:
        new = low.copy()
        np.minimum.at(new, ids, low[ids].min(1)[:, None])
        if (new == low).all():
            return low[ids[:, 0]]
        low = new


def skin_over_sheet(tri: np.ndarray, z: tuple[float, float]) -> float:
    """cm2 where the largest part of ``tri`` lies over the loose sheets, seen from above and from 45 degrees left and right, at its worst."""
    part = loose_part(tri)
    main = part == np.bincount(part).argmax()
    normal, area = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), []
    for side in (-1.0, 0.0, 1.0):
        view = np.array((side, 1.0, 0.0)) / np.hypot(side, 1.0)
        px = np.stack([(tri @ np.array((view[1], -view[0], 0.0)) + 1.0) * 1000, (tri[:, :, 2] - z[0]) * 1000], -1)
        skin, sheet = (check_spine_slits.highest(px[m], (tri @ view)[m], int((z[1] - z[0]) * 1000), 2000)
                       for m in (main & (normal @ view > 0), ~main & (normal @ view > 0)))
        area.append((np.isfinite(sheet) & (skin > sheet)).sum() / 100)
    return max(area)


def plate(z0: float, y0: float, z1: float, y1: float) -> np.ndarray:
    """5 m wide sheet from (z0, y0) to (z1, y1); z points to the tail."""
    a, b, c, d = (-2.5, y0, z0), (2.5, y0, z0), (2.5, y1, z1), (-2.5, y1, z1)
    return np.array([(a, b, c), (a, c, d)])


class SpineSlitTests(unittest.TestCase):
    def test_no_aircraft_has_a_slit_behind_the_pilot(self) -> None:
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "check_spine_slits.py")],
                                capture_output=True, text=True, timeout=300, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertGreater(result.stdout.count("ok  "), 25, result.stdout)

    def test_the_skin_does_not_come_through_a_laid_sheet(self) -> None:
        seen = 0
        for spec in sorted((ROOT / "art" / "aircraft").glob("*/gear.toml")):
            for r in tomllib.loads(spec.read_text()).get("lay", ()):
                name = spec.parent.name
                tri, _, names = check_spine_slits.load(check_spine_slits.AIRCRAFT / name / "model" / f"{name}_lod0.glb", skip=(), glass=False)
                edge = -r["y"][0]  # the model's z points to the tail
                with self.subTest(aircraft=name, sheet=r["name"]):
                    self.assertLess(skin_over_sheet(tri[np.array(names) == r["object"]], (edge - 0.16, edge)), TEETH_CM2)
                seen += 1
        self.assertGreater(seen, 0)

    def area(self, fairing_end: float) -> float:
        # The hull falls away behind the eye; a fairing above it comes down to ``fairing_end`` at 2.5 m.
        hull = np.concatenate([plate(0.4, 0.60, 2.5, 0.90), plate(2.5, 0.90, 5.0, 0.60), plate(0.4, 0.0, 5.0, 0.0)])
        skin = np.concatenate([hull, plate(1.0, 1.30, 2.5, fairing_end)])
        return check_spine_slits.slits(skin, skin, EYE)[0]

    def test_a_fairing_that_ends_above_the_hull_is_a_slit(self) -> None:
        self.assertGreater(self.area(0.92), 5.0)

    def test_a_fairing_that_meets_the_hull_is_none(self) -> None:
        self.assertEqual(self.area(0.90), 0.0)

    def test_sky_over_an_open_cockpit_is_no_slit(self) -> None:
        hull = np.concatenate([plate(0.4, 0.60, 5.0, 0.80), plate(0.4, 0.0, 5.0, 0.0)])
        self.assertEqual(check_spine_slits.slits(hull, hull, EYE)[0], 0.0)


if __name__ == "__main__":
    unittest.main()
