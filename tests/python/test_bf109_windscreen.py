"""Bf 109 F to K: glass, not sheet metal, joins the armour pane to the bow (owner report 2026-12-27)."""

import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from measure_windscreen_geometry import load_glb, primitives  # noqa: E402

AIRCRAFT = ("bf109-f2", "bf109-g6", "bf109-k4")
# Straight up from below the roof, in the game frame (x starboard, y up, z aft), between cross-bar and bow.
START_Y = 0.79
XS, ZS = np.linspace(-0.12, 0.12, 9), np.linspace(-0.44, -0.37, 5)


def parts_above(prims, x: float, z: float) -> set[str]:
    """Nodes that a line from (x, START_Y, z) straight up goes through."""
    hit = set()
    for prim in prims:
        a, b, c = (prim.tris[:, i] - (x, START_Y, z) for i in range(3))
        area = [p[:, 0] * q[:, 2] - p[:, 2] * q[:, 0] for p, q in ((b, c), (c, a), (a, b))]
        total = sum(area)
        inside = np.abs(total) > 1e-12
        weights = [np.divide(w, total, out=np.full_like(w, -1.0), where=inside) for w in area]
        height = sum(w * p[:, 1] for w, p in zip(weights, (a, b, c)))
        if np.any(inside & (np.min(weights, axis=0) >= 0.0) & (height > 0.0)):
            hit.add(prim.node)
    return hit


class WindscreenRoofTests(unittest.TestCase):
    def check(self, aircraft: str, model: str, glass: str):
        path = ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_{model}.glb"
        prims = [p for p in primitives(*load_glb(path)) if not p.node.startswith("CabinShadow")]
        for x in XS:
            for z in ZS:
                self.assertEqual(parts_above(prims, x, z), {glass}, f"{path.name} at x {x:.2f}, z {z:.2f}")

    def test_roof_of_the_cockpit_is_glass(self):
        for aircraft in AIRCRAFT:
            with self.subTest(aircraft):
                self.check(aircraft, "cockpit", "QuarterPanes")

    def test_roof_of_the_exterior_is_glass(self):
        for aircraft in AIRCRAFT:
            with self.subTest(aircraft):
                self.check(aircraft, "lod0", "Canopy")


if __name__ == "__main__":
    unittest.main()
