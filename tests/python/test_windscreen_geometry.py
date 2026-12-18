"""Synthetic unit tests for hardened windscreen boreline & cutaway checks (no Blender required)."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import measure_windscreen_geometry as mwg  # noqa: E402


def _quad_tris(points):
    pts = np.asarray(points, dtype=np.float64)
    return np.array([[pts[0], pts[1], pts[2]], [pts[0], pts[2], pts[3]]], dtype=np.float64)


class WindscreenGeometryHardeningTests(unittest.TestCase):
    def test_reflector_armour_clearance_detects_penetration(self):
        # Sloped ArmourPane in Godot coords (+Y up, -Z forward): bottom z=-0.55, top z=-0.22
        armour_tris = _quad_tris([
            (-0.2, 0.65, -0.55), (0.2, 0.65, -0.55),
            (0.2, 0.90, -0.22), (-0.2, 0.90, -0.22),
        ])
        behind_refl = np.array([[0.0, 0.78, -0.30], [0.0, 0.80, -0.28]])
        poking_refl = np.array([[0.0, 0.81, -0.42], [0.0, 0.81, -0.30]])
        self.assertGreater(mwg._forward_z_clearance_mm(behind_refl, armour_tris), 50.0)
        pen = mwg._forward_z_clearance_mm(poking_refl, armour_tris)
        self.assertIsNotNone(pen)
        self.assertLess(pen, -1.5)

    def test_failures_catch_missing_zero_deg_hits_centerline_gap_and_skin_block(self):
        base_ok = {
            "id": "test-fighter",
            "armored_windscreen": True,
            "armour_hit_level_m": 0.55,
            "exterior_glass_hit_level_m": 0.56,
            "centerline_glass_gap": False,
            "exterior_skin_blocks_level": False,
            "over_nose_shifted_deg": -1.8,
            "weight_level": 1.0,
            "weight_m2": 1.0,
            "reticle_on_glass": True,
            "reflector_armour_clearance_mm": 18.0,
            "interior_blocks_level": None,
            "interior_below_deg": -2.0,
            "interior_above_deg": 4.0,
        }
        self.assertEqual(mwg.failures(base_ok), [])
        self.assertTrue(any("ArmourPane" in m for m in mwg.failures({**base_ok, "armour_hit_level_m": None})))
        self.assertTrue(any("exterior windscreen" in m for m in mwg.failures({**base_ok, "exterior_glass_hit_level_m": None})))
        self.assertTrue(any("centerline" in m for m in mwg.failures({**base_ok, "centerline_glass_gap": True})))
        self.assertTrue(any("exterior skin" in m for m in mwg.failures({**base_ok, "exterior_skin_blocks_level": True})))
        self.assertTrue(any("ReflectorPane penetrates" in m for m in mwg.failures({**base_ok, "reflector_armour_clearance_mm": -62.2})))

    def test_intrusion_box_misses_skin_count_catches_nose_dome_ahead_of_box(self):
        # ArmourPane foot in Blender Y = +5.52 (Godot Z = -5.52)
        armour_pts = np.array([
            [-0.4, 1.15, -5.52],
            [0.4, 1.15, -5.52],
            [0.4, 1.40, -4.80],
            [-0.4, 1.40, -4.80],
        ])
        # ExteriorSkin vertex at Blender (0.0, 5.40, 1.28) -> Godot (0.0, 1.28, -5.40)
        skin_tris = _quad_tris([
            (-0.1, 1.28, -5.42), (0.1, 1.28, -5.42),
            (0.1, 1.28, -5.36), (-0.1, 1.28, -5.36),
        ])
        eprim = mwg.Primitive("ExteriorSkin", skin_tris, False, None)
        eye = np.array([-0.34, 1.22, -4.48])
        short_box = {"min_m": [-0.64, 4.18, 0.55], "max_m": [0.64, 5.26, 1.38]}
        full_box = {"min_m": [-0.64, 4.18, 0.55], "max_m": [0.64, 5.55, 1.38]}
        self.assertEqual(mwg._count_intrusion_box_misses([eprim], ["ExteriorSkin"], short_box, armour_pts, eye), 6)
        self.assertEqual(mwg._count_intrusion_box_misses([eprim], ["ExteriorSkin"], full_box, armour_pts, eye), 0)


if __name__ == "__main__":
    unittest.main()
