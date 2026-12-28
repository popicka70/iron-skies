"""Side outline of a finished model (tools/check_side_profile.py) and the map that shapes the P-51D to it (spec 0140)."""

import sys
import tomllib
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/blender")]
import build_p51d_shape as shape_pass  # noqa: E402
import check_side_profile as profile  # noqa: E402
import p51d_lower_body as low  # noqa: E402

SPEC = tomllib.loads((ROOT / "art/aircraft/p51d-25/side_profile.toml").read_text(encoding="utf-8"))


def slab(y0: float, y1: float, z0: float, z1: float) -> np.ndarray:
    """Upright rectangle in the glTF frame of the tool (x right, y up, z aft)."""
    a, b, c, d = (0, z0, -y0), (0, z0, -y1), (0, z1, -y1), (0, z1, -y0)
    return np.array([[a, b, c], [a, c, d]], float)


class SideProfileTests(unittest.TestCase):
    SPEC = {"tolerance_m": 0.02, "top": [[0.0, 0.5]], "bottom": [[0.0, -0.5]],
            "edge": [{"name": "nose", "node": ["Body"], "edge": "front", "z": 0.0, "y": 1.0}],
            "level": [{"name": "sill", "node": ["Body"], "side": "low", "window": [-0.5, 0.5], "z": -0.5}]}

    def test_a_body_on_its_lines_passes(self):
        rows = profile.measure(slab(-1, 1, -0.5, 0.5), np.array(["Body"] * 2), self.SPEC)
        self.assertEqual((len(rows), [r["name"] for r in rows if not r["ok"]]), (4, []), rows)

    def test_a_body_too_high_is_reported_with_the_distance(self):
        rows = profile.measure(slab(-1, 1, -0.5, 0.6), np.array(["Body"] * 2), self.SPEC)
        off = [r for r in rows if not r["ok"]]
        self.assertEqual([r["name"] for r in off], ["top y +0.00"])
        self.assertAlmostEqual(off[0]["error"], 0.1, places=3)

    def test_a_width_is_measured_across(self):
        flat = np.array([[(-0.4, 0, -1), (0.4, 0, -1), (0.4, 0, 1)], [(-0.4, 0, -1), (0.4, 0, 1), (-0.4, 0, 1)]], float)
        rows = profile.measure(flat, np.array(["Hood"] * 2), {"tolerance_m": 0.02, "width": [
            {"name": "right", "node": ["Hood"], "y": 0.2, "x": 0.4}, {"name": "too wide", "node": ["Hood"], "y": 0.2, "x": 0.35}]})
        self.assertEqual([(r["ok"], r["error"]) for r in rows], [(True, 0.0), (False, 0.05)])

    def test_a_part_outside_the_outline_is_measured_alone(self):
        tri = np.concatenate([slab(-1, 1, -0.5, 0.5), slab(0.2, 0.4, -0.9, -0.7)])
        names = np.array(["Body"] * 2 + ["GearWheelR"] * 2)
        spec = {"tolerance_m": 0.02, "bottom": [[0.3, -0.5, 0.001]], "part": [
            {"name": "wheel", "node": ["GearWheelR"], "at_y": {"middle": 0.3, "front": 0.45}, "at_z": {"low": -0.9}}]}
        rows = profile.measure(tri, names, spec)
        self.assertEqual([(r["name"], r["ok"]) for r in rows], [
            ("bottom y +0.30", True), ("wheel, middle y", True), ("wheel, front y", False), ("wheel, low z", True)], rows)

    def test_a_missing_part_is_not_ok(self):
        rows = profile.measure(slab(-1, 1, -0.5, 0.5), np.array(["Other"] * 2), self.SPEC)
        self.assertEqual([r["ok"] for r in rows], [True, True, False, False])

    def test_every_flyable_aircraft_has_a_side_profile(self):
        flyable = sorted(p.parent.name for p in (ROOT / "game/assets/aircraft").glob("*/aircraft.json"))
        cockpit_dirs = sorted(p.parent.name for p in (ROOT / "art/aircraft").glob("*/cockpit_geometry.toml"))
        self.assertGreaterEqual(len(flyable), 47)
        self.assertEqual(cockpit_dirs, flyable)

        profile_paths = {p.parent.name: p for p in (ROOT / "art/aircraft").glob("*/side_profile.toml")}
        missing = [aircraft for aircraft in flyable if aircraft not in profile_paths]
        self.assertEqual(missing, [], f"Flyable aircraft missing side_profile.toml: {missing}")

        for aircraft in flyable:
            spec = tomllib.loads(profile_paths[aircraft].read_text(encoding="utf-8"))
            self.assertIn("tolerance_m", spec, aircraft)
            self.assertGreater(len(spec.get("top", ())), 0, aircraft)
            self.assertGreater(len(spec.get("bottom", ())), 0, aircraft)


class ShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A plain body: cowl, hood, spine and fin of the base mesh as an outline.
        cls.top = np.array([[-5.0, 1.60], [-4.3, 1.845], [-3.7, 0.80], [-3.3, 0.391], [-0.75, 0.53], [0.4, 0.99],
                            [1.05, 0.84], [1.56, 0.59], [2.9, 0.44], [4.6, 0.30]])
        cls.shape = shape_pass.Shape(SPEC, cls.top)

    def test_the_outline_lands_on_the_measured_line(self):
        y = np.linspace(-0.7, 1.5, 200)
        moved = self.shape.skin(np.c_[np.zeros_like(y), y, np.interp(y, *self.top.T)])
        want = np.interp(moved[:, 1], *np.array(sorted(map(tuple, SPEC["top"]))).T)
        self.assertLess(np.abs(moved[:, 2] - want).max(), SPEC["tolerance_m"])

    def test_the_pass_of_the_canopy_leaves_the_belly_and_the_wing(self):
        points = np.array([[0.0, 0.5, -0.8], [0.3, -2.0, -0.4], [0.4, 3.5, 0.02], [0.0, 4.5, 0.1], [5.0, 1.2, -0.17], [1.5, 0.3, 0.2]])
        np.testing.assert_allclose(self.shape.skin(points), points, atol=1e-6)

    def test_the_body_keeps_its_width_at_every_height(self):
        # Walls that lean in by 30 cm per metre, from the outline down. Before, the lowered sill cut a dent of 2.5 cm.
        y = np.arange(-3.0, 2.85, 0.05)
        top = np.interp(y, *self.top.T)
        rim = np.stack([np.stack([0.45 - 0.3 * (z + 0.4), y, z], -1) for z in (np.full_like(y, -0.4), top)], 1)
        wall = np.concatenate([np.stack([rim[:-1, 0], rim[1:, 0], rim[1:, 1]], 1), np.stack([rim[:-1, 0], rim[1:, 1], rim[:-1, 1]], 1)])
        shape = shape_pass.Shape(SPEC, self.top, wall)
        y, part = map(np.ravel, np.meshgrid(np.arange(-0.4, 1.4, 0.05), np.arange(0.2, 0.95, 0.05)))
        low, sill = shape_pass.at(shape.fixed, y), shape_pass.at(shape.sill, y)
        z = low + part * (sill - 0.05 - low)
        moved = shape.bend(np.c_[0.45 - 0.3 * (z + 0.4), y, z])
        self.assertGreater((z - moved[:, 2]).max(), 0.1)
        np.testing.assert_allclose(moved[:, 0], 0.45 - 0.3 * (moved[:, 2] + 0.4), atol=0.004)
        # Beside the windscreen the skin reaches 5 to 10 cm above the sill line: it cut a dent of 2 cm there.
        for y, over in ((1.10, 0.09), (1.15, 0.075), (1.20, 0.06), (1.25, 0.05), (1.30, 0.045)):
            z = shape_pass.at(shape.sill, np.array([y])) + over
            moved = shape.bend(np.c_[0.45 - 0.3 * (z + 0.4), [y], z])[0]
            self.assertAlmostEqual(moved[0], 0.45 - 0.3 * (moved[2] + 0.4), delta=0.004, msg=f"y {y}")

    def test_a_long_edge_has_no_gaps_in_the_outline(self):
        crown, below = [(0, -1.0, 0.50), (0, 0.0, 0.50), (0.2, 0.0, 0.40)], [(0, -1.0, 0.45), (0, 0.0, 0.45), (0.2, 0.0, 0.40)]
        line = shape_pass.outline(np.array([crown, below], float))
        self.assertGreater(len(line), 195)
        np.testing.assert_allclose(line[:, 1], 0.50, atol=1e-6)

    def test_the_crown_gets_no_ripples(self):
        # A round top measured with 1 mm of noise: the width is useless near the crown and drew streaks on the spine
        # (0.24 to 0.61 mm by this measure; now 0.02).
        a = np.linspace(0.0, 0.5 * np.pi, 25)
        y = np.arange(-3.0, 2.85, 0.05)
        top = np.interp(y, *self.top.T)
        rng = np.random.default_rng(3)
        p = np.stack([0.45 * np.cos(a)[None] * np.ones((len(y), 1)), np.repeat(y[:, None], 25, 1),
                      top[:, None] - 0.8 + 0.8 * np.sin(a)[None]], -1)
        p[..., 0] += rng.normal(0.0, 0.001, p.shape[:2])
        quad = p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]
        wall = np.concatenate([np.stack([quad[i] for i in k], 2).reshape(-1, 3, 3) for k in ((0, 1, 2), (0, 2, 3))])
        shape = shape_pass.Shape(SPEC, self.top, wall)
        line = np.arange(-2.9, -1.1, 0.02)
        for deep in (0.02, 0.05, 0.10):
            grow = shape.bend(np.c_[np.full_like(line, 0.2), line, np.interp(line, *self.top.T) - deep])[:, 0]
            self.assertLess(np.abs(np.diff(grow, 2)).max(), 0.0001)

    def test_a_windscreen_post_stays_straight(self):
        t = np.linspace(0, 1, 30)[:, None]
        line = self.shape.skin(shape_pass.POST[0] + t * (shape_pass.POST[1] - shape_pass.POST[0]))
        np.testing.assert_allclose(line, line[0] + t * (line[-1] - line[0]), atol=1e-6)

    def test_nothing_folds(self):
        y, z = np.meshgrid(np.arange(-4.9, 4.0, 0.02), np.arange(-0.6, 1.8, 0.02), indexing="ij")
        inside = z < np.interp(y, *self.top.T)
        q = self.shape.skin(np.c_[np.zeros(y.size), y.ravel(), z.ravel()]).reshape(*y.shape, 3)
        dy, dz = np.diff(q, axis=0)[:, :-1] / 0.02, np.diff(q, axis=1)[:-1] / 0.02
        area = dy[..., 1] * dz[..., 2] - dy[..., 2] * dz[..., 1]
        self.assertGreater(area[inside[:-1, :-1] & inside[1:, 1:]].min(), 0.3)

    def test_the_tailplane_stays_stiff(self):
        p = np.random.default_rng(0).random((50, 3)) * [1.8, 1.2, 0.1] + [0.6, -4.4, 0.2]
        q = self.shape.tail(p)
        np.testing.assert_allclose(np.linalg.norm(q[1:] - q[:-1], axis=1), np.linalg.norm(p[1:] - p[:-1], axis=1), atol=1e-9)

    def test_a_corner_normal_of_another_face_is_replaced(self):
        # Two faces of a side share an edge; one corner carries the normal of the closing strip.
        p = np.array([[0, 0, 0], [0, 1, 0], [0, 1, 1], [0, 0, 0], [0, 1, 1], [0, 0, 1]], float)
        corner = np.tile([1.0, 0.0, 0.0], (6, 1))
        corner[2] = [0.0, -1.0, 0.0]
        fixed = shape_pass.repair_normals(p, np.repeat([0, 1], 3), np.tile([1.0, 0, 0], (2, 1)), np.full(2, 0.5), corner)
        np.testing.assert_allclose(fixed, np.tile([1.0, 0, 0], (6, 1)), atol=1e-9)


class LowerBodyTests(unittest.TestCase):
    """The part below the canopy (tools/blender/p51d_lower_body.py, spec 0141)."""

    def test_the_bottom_lands_on_the_measured_line(self):
        for y, z, tolerance in (p for p in SPEC["bottom"] if len(p) == 3 and not -0.9 < p[0] < 0.7):
            p = np.array([[0.0, y, shape_pass.at(low.BOTTOM, np.array([y]))[0]]])
            self.assertAlmostEqual((p + low.lower(p))[0, 2], z, delta=tolerance, msg=f"y {y}")

    def test_the_lips_of_the_scoop_are_one_raked_line(self):
        z = np.linspace(-0.957, -1.223, 40)
        p = np.c_[np.zeros(40), np.full(40, 0.608), z]
        q = p + low.lower(p)
        self.assertAlmostEqual(q[0, 1] - q[-1, 1], 0.145, delta=0.005)
        line = np.interp(q[:, 2], low.LIP_Z[::-1], (0.608 + low.LIP_DY[1], 0.608 + low.LIP_DY[0]))
        np.testing.assert_allclose(q[:, 1], line, atol=0.002)

    def test_the_outer_wing_and_the_upper_body_stay(self):
        p = np.array([[1.2, 1.2, -0.7], [1.7, 1.7, -0.65], [0.4, 3.2, 0.05], [0.3, -2.0, 0.1], [0.0, 0.26, -0.925], [0.1, -4.0, -0.3]])
        np.testing.assert_allclose(low.lower(p), 0.0, atol=1e-6)

    def test_nothing_folds_below(self):
        y, z = np.meshgrid(np.arange(-4.0, 4.3, 0.01), np.arange(-1.25, 0.3, 0.01), indexing="ij")
        p = np.c_[np.zeros(y.size), y.ravel(), z.ravel()]
        q = (p + low.lower(p)).reshape(*y.shape, 3)
        dy, dz = np.diff(q, axis=0)[:, :-1] / 0.01, np.diff(q, axis=1)[:-1] / 0.01
        self.assertGreater((dy[..., 1] * dz[..., 2] - dy[..., 2] * dz[..., 1]).min(), 0.3)

    def test_the_edge_of_the_side_pane_is_round(self):
        # Degrees of turn per metre: a circle of this size has 300, the V of the base mesh had 590 at its lowest point.
        def sharpest(line):
            d = np.diff(line[1:-1], axis=0)
            return np.degrees(np.abs(np.diff(np.unwrap(np.arctan2(d[:, 1], d[:, 0])))) / (0.5 * np.hypot(*(d[1:] + d[:-1]).T))).max()

        p = np.c_[np.full(len(low.PANE), 0.38), low.PANE]
        np.testing.assert_allclose(low.pane(p)[:, 1:], low.ROUND, atol=1e-9)
        self.assertGreater(sharpest(low.PANE), 550)
        self.assertLess(sharpest(low.ROUND), 400)
        far = np.array([[0.353, 0.891, 0.373], [0.4, 1.1, 0.10], [0.3, 1.1, 0.40], [0.05, 1.29, 0.45]])
        np.testing.assert_allclose(low.pane(far), far, atol=1e-9)

    def test_the_rim_runs_from_the_bow_into_the_front_post_without_a_corner(self):
        opening = np.array([[0.378, 0.929, 0.322], [0.384, 0.971, 0.291], [0.388, 1.017, 0.268], [0.389, 1.058, 0.256], [0.389, 1.097, 0.254],
                            [0.386, 1.130, 0.258], [0.380, 1.160, 0.271], [0.368, 1.193, 0.292], [0.355, 1.222, 0.314], [0.335, 1.249, 0.341],
                            [0.309, 1.268, 0.374], [0.278, 1.282, 0.407], [0.253, 1.288, 0.436], [0.238, 1.284, 0.458]])
        rings = low.pane_rail(opening)
        path = np.array([r.mean(0) for r in rings])
        np.testing.assert_allclose(path[0], low.RAIL_ENDS[0][0], atol=1e-6)
        np.testing.assert_allclose(path[-1], low.RAIL_ENDS[1][-1], atol=1e-6)
        d = np.diff(path, axis=0)
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        self.assertGreater((d[1:] * d[:-1]).sum(1).min(), np.cos(np.radians(25)))


if __name__ == "__main__":
    unittest.main()
