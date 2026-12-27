"""tools/check_gun_placement.py measures the wing where the gun is, also when the wing has few vertices there."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import check_gun_placement as guns  # noqa: E402


class SectionTests(unittest.TestCase):
    def test_section_of_a_triangle_without_a_vertex_at_the_station(self) -> None:
        tris = np.array([[[1.0, 0.0, 0.2], [1.0, 4.0, 0.6], [-1.0, 0.0, 0.2]]])
        points = guns._section(tris, 2.0)
        self.assertEqual(2, len(points))
        np.testing.assert_allclose(points[:, 1], 2.0)
        self.assertAlmostEqual(0.4, float(points[points[:, 0].argmax()][2]))

    def test_hurricane_guns_lie_in_the_leading_edge(self) -> None:
        # Its wing has almost no vertices at the inner gun, so a band of vertices once saw only the edge of the wheel well.
        _, tris, _ = guns.load_glb_exterior_mesh(guns.REPO_ROOT / "game/assets/aircraft/hurricane-mk2b/model/hurricane-mk2b_lod0.glb")
        band = guns._section(tris, -1.76)
        edge = band[band[:, 0] >= band[:, 0].max() - 0.35][:, 2]
        limit = guns.MUZZLE_SURFACE_TOL_M
        self.assertTrue(edge.min() - limit <= 0.342 <= edge.max() + limit)
        self.assertFalse(edge.min() - limit <= -0.342 <= edge.max() + limit, "a flipped sign must be found")

    def test_a_lowered_wheel_is_not_the_leading_edge(self) -> None:
        # The tyre of the P-51D stands ahead of the wing at the inner gun and once was measured in its place.
        _, tris, _ = guns.load_glb_exterior_mesh(guns.REPO_ROOT / "game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb")
        band = guns._section(tris, 1.88)
        self.assertLess(band[:, 2].max(), 1.2, "the section must not reach down to the tyre")
        edge = band[band[:, 0] >= band[:, 0].max() - 0.35][:, 2]
        limit = guns.MUZZLE_SURFACE_TOL_M
        self.assertTrue(edge.min() - limit <= 0.56 <= edge.max() + limit)


if __name__ == "__main__":
    unittest.main()
