"""Unit tests for tools/check_lod_continuity.py radial ring metrics and poses."""

from __future__ import annotations

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_lod_continuity as clc


class CheckLodContinuityTests(unittest.TestCase):
    def test_high_poses_cover_required_cities_and_pitches(self) -> None:
        cities = {"london", "caen", "rouen", "amsterdam", "lille", "brussels"}
        seen_cities = {name.split("-")[0] for name in clc.HIGH_POSES}
        self.assertEqual(seen_cities, cities)
        self.assertNotIn("paris", seen_cities)
        alts = {pose["alt"] for pose in clc.HIGH_POSES.values()}
        self.assertTrue({1500.0, 3000.0, 5000.0}.issubset(alts))
        for name, pose in clc.HIGH_POSES.items():
            pitch_deg = math.degrees(math.atan2(pose["alt"], pose["look"]))
            self.assertGreaterEqual(pitch_deg, 30.0, name)
            self.assertLessEqual(pitch_deg, 60.0, name)

    def test_ground_radius_grid_matches_center_and_symmetry(self) -> None:
        h, w = 180, 320
        alt, look = 3000.0, 3330.0
        r = clc.ground_radius_grid(h, w, alt, look, fov_deg=70.0)
        self.assertEqual(r.shape, (h, w))
        # Center of image hits the look point on the ground.
        center_r = float(np.mean(r[h // 2 - 1:h // 2 + 1, w // 2 - 1:w // 2 + 1]))
        self.assertAlmostEqual(center_r, look, delta=40.0)
        # Left/right symmetry around the center column.
        self.assertTrue(np.allclose(r[:, :w // 2], r[:, w // 2:][:, ::-1], equal_nan=True))
        # Radius decreases monotonically down the center column (horizon -> nadir).
        col = r[:, w // 2]
        valid = col[np.isfinite(col)]
        self.assertTrue(np.all(np.diff(valid) < 0))

    def test_edge_density_zero_on_flat_and_positive_on_step(self) -> None:
        flat = np.full((32, 32), 50.0)
        self.assertAlmostEqual(float(clc.edge_density_map(flat).max()), 0.0, places=6)
        step = np.zeros((32, 32))
        step[:, 16:] = 40.0
        edges = clc.edge_density_map(step)
        self.assertGreater(float(edges[:, 15:17].mean()), 10.0)
        self.assertAlmostEqual(float(edges[:, 4].mean()), 0.0, places=6)

    def test_radial_ring_detects_brightness_step_and_zero_when_matched(self) -> None:
        h, w = 180, 320
        alt, look = 3000.0, 3330.0
        r = clc.ground_radius_grid(h, w, alt, look)
        near = (r >= 1500.0) & (r < 4000.0)
        merged = (r >= 4000.0) & (r < 8500.0)
        ref_merged = np.zeros((h, w), dtype=bool)

        base_rgb = np.full((h, w, 3), 0.45, dtype=np.float64)
        ref_lab = clc.srgb_to_lab(base_rgb)

        # Matched image -> ring_dE and ring_dL are ~0.
        matched = clc.radial_ring_analysis(
            ref_lab, near, merged, alt, look, ref_lab=ref_lab, ref_merged=ref_merged)
        self.assertAlmostEqual(matched["ring_dE"], 0.0, places=2)
        self.assertAlmostEqual(matched["ring_dL"], 0.0, places=2)
        self.assertAlmostEqual(matched["ring_max_dE"], 0.0, places=2)
        self.assertIn("ring_handover_r_m", matched)
        self.assertAlmostEqual(matched["ring_handover_r_m"][0], 4250.0, delta=500.0)

        # Brighter merged ring -> positive ring_dL and large ring_dE / ring_did_dE.
        bright_rgb = base_rgb.copy()
        bright_rgb[merged] = 0.60
        bright_lab = clc.srgb_to_lab(bright_rgb)
        shifted = clc.radial_ring_analysis(
            bright_lab, near, merged, alt, look, ref_lab=ref_lab, ref_merged=ref_merged)
        self.assertGreater(shifted["ring_dE"], 10.0)
        self.assertGreater(shifted["ring_dL"], 10.0)
        self.assertGreater(shifted["ring_did_dE"], 10.0)
        self.assertGreater(shifted["ring_max_dE"], 10.0)

    def test_analyse_end_to_end_with_meta_sidecar(self) -> None:
        h, w = 120, 200
        alt, look = 3000.0, 3330.0
        r = clc.ground_radius_grid(h, w, alt, look)
        near_mask = (r >= 1500.0) & (r < 4000.0)
        merged_mask = (r >= 4000.0) & (r < 8000.0)

        normal = np.full((h, w, 3), 110, dtype=np.uint8)
        normal[merged_mask] = 140
        tinted = normal.copy()
        tinted[near_mask] = (15, 190, 220)      # cyan
        tinted[merged_mask] = (210, 25, 160)    # magenta

        ref = np.full((h, w, 3), 110, dtype=np.uint8)
        ref_tinted = ref.copy()
        ref_tinted[near_mask | merged_mask] = (15, 190, 220)

        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "custom-pose.png"
            Image.fromarray(normal).save(p)
            Image.fromarray(tinted).save(p.with_name("custom-pose-lod.png"))
            Image.fromarray(ref).save(p.with_name("custom-pose-ref.png"))
            Image.fromarray(ref_tinted).save(p.with_name("custom-pose-ref-lod.png"))
            p.with_name("custom-pose-meta.json").write_text(
                f'{{"alt": {alt}, "look": {look}}}')
            res = clc.analyse(p, include_bins=True)
            self.assertIn("ring_dE", res)
            self.assertGreater(res["ring_dE"], 5.0)
            self.assertGreater(res["ring_dL"], 5.0)
            self.assertGreater(len(res["radial_bins"]), 5)


if __name__ == "__main__":
    unittest.main()
