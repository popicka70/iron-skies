"""Bf 109 F to K: glazed windscreen roof and sharp bow corners (owner reports 2026-12-27)."""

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
BOW_Y = 0.330  # bf109_windscreen.Datums.bow_y; z = -BOW_Y in the game frame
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

    def test_upper_corners_of_the_bow_are_sharp(self):
        """Both photos show an outer radius of about 1 cm; a chamfer or a wide curve stays far from the corner."""
        for aircraft in AIRCRAFT:
            for model, node in (("lod0", "CanopyHoodGlass"), ("cockpit", "HoodPane")):
                with self.subTest(f"{aircraft} {model}"):
                    path = ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_{model}.glb"
                    points = np.concatenate([p.tris.reshape(-1, 3) for p in primitives(*load_glb(path)) if p.node == node])
                    front = np.unique(points[np.abs(points[:, 2] + BOW_Y) < 0.002][:, :2].round(5), axis=0)
                    self.assertGreater(len(front), 20)
                    for sign in (1, -1):
                        half = front * (sign, 1)
                        side = half[(half[:, 0] > 0.1) & (half[:, 1] < 0.78)]
                        roof = half[(half[:, 0] > 0.06) & (half[:, 0] < 0.15) & (half[:, 1] > 0.78)]
                        k, m = np.polyfit(side[:, 1], side[:, 0], 1)  # x = k y + m
                        r, q = np.polyfit(roof[:, 0], roof[:, 1], 1)  # y = r x + q
                        y = (r * m + q) / (1.0 - r * k)
                        gap = np.min(np.hypot(half[:, 0] - (k * y + m), half[:, 1] - y))
                        self.assertLess(gap, 0.005)

    def test_hood_sill_and_roof_width_match_3view(self):
        """G-5/K-4 3-views (~404 px/m) put the hood sill at ~0.59 m and roof at ~0.33-0.36 m (not 0.72 m)."""
        for aircraft in AIRCRAFT:
            for model, node in (("lod0", "CanopyHoodGlass"), ("cockpit", "HoodPane")):
                with self.subTest(f"{aircraft} {model}"):
                    path = ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_{model}.glb"
                    points = np.concatenate([p.tris.reshape(-1, 3) for p in primitives(*load_glb(path)) if p.node == node])
                    front = points[np.abs(points[:, 2] + BOW_Y) < 0.015]
                    self.assertGreater(len(front), 20)
                    sill_pts = front[front[:, 1] <= front[:, 1].min() + 0.02]
                    roof_pts = front[front[:, 1] >= front[:, 1].max() - 0.025]
                    sill_w = float(2.0 * np.abs(sill_pts[:, 0]).max())
                    roof_w = float(2.0 * np.abs(roof_pts[:, 0]).max())
                    self.assertGreaterEqual(sill_w, 0.57, f"{aircraft} {model} sill too narrow: {sill_w:.4f} m")
                    self.assertLessEqual(sill_w, 0.61, f"{aircraft} {model} sill too wide: {sill_w:.4f} m")
                    self.assertGreaterEqual(roof_w, 0.33, f"{aircraft} {model} roof too narrow: {roof_w:.4f} m")
                    self.assertLessEqual(roof_w, 0.37, f"{aircraft} {model} roof too wide: {roof_w:.4f} m")


if __name__ == "__main__":
    unittest.main()
