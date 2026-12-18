"""Shared gunsight parts (tools/blender/gunsight_geometry.py): no Blender required."""

from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "blender"))

from gunsight_geometry import (  # noqa: E402
    K14A_GYRO_DRUM_SIDE,
    K14A_WINGSPAN_KNOB_SIDE,
    DCushion,
    arched_combiner,
    corner_ear,
    ggs_mk2d_assembly,
    glass_frame,
    k14a_assembly,
    n3b_optical_sight,
    paint_no_hand_hold,
    polygon_centroid,
    revi_16b_assembly,
)


def pad() -> DCushion:
    # The P-47D-25 K-14A crash pad.
    return DCushion(0.0, .4555, .306, .330, .354, .048, .016, .003, .006, .008)


def normal(verts, face):
    a, b, c = (verts[i] for i in face[:3])
    u = [b[k] - a[k] for k in range(3)]
    v = [c[k] - a[k] for k in range(3)]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


class CushionTest(unittest.TestCase):
    def test_outline_spans_bottom_to_brow(self):
        cushion = pad()
        xs = [x for x, _ in cushion.outline(64)]
        zs = [z for _, z in cushion.outline(64)]
        self.assertAlmostEqual(min(xs), -.048)
        self.assertAlmostEqual(max(xs), .048)
        self.assertAlmostEqual(min(zs), .306)
        self.assertAlmostEqual(max(zs), .354, places=4)

    def test_mesh_is_closed_and_bulges_toward_pilot(self):
        verts, faces = pad().mesh()
        edges = {}
        for face in faces:
            for k in range(len(face)):
                key = tuple(sorted((face[k], face[(k + 1) % len(face)])))
                edges[key] = edges.get(key, 0) + 1
        self.assertTrue(all(count == 2 for count in edges.values()), "cushion is not watertight")
        ys = [v[1] for v in verts]
        self.assertAlmostEqual(max(ys), .4555)  # back plane / outline
        self.assertAlmostEqual(min(ys), .4555 - .016 - .003)  # crown of the camber
        for face in faces[:-1]:
            self.assertLess(normal(verts, face)[1], 1e-12, "front grid must face the pilot (-y)")

    def test_label_is_proud_of_the_leather_everywhere(self):
        cushion = pad()
        verts, faces, uvs = cushion.label(.060, .030, .327, gap=.0007)
        for x, y, z in verts:
            self.assertAlmostEqual(cushion.front_y(x, z) - y, .0007, places=9)
        for face in faces:
            self.assertLess(normal(verts, face)[1], 0.0)
        self.assertEqual(uvs[0], (0.0, 0.0))
        self.assertEqual(uvs[-1], (1.0, 1.0))

    def test_label_cannot_reach_into_the_edge_roll(self):
        with self.assertRaises(ValueError):
            pad().label(.090, .030, .327)


class CornerEarTest(unittest.TestCase):
    BL, BR, TL = (-.054, .470, .370), (.054, .470, .370), (-.054, .502, .430)

    def test_frame_normal_points_at_the_pilot(self):
        _, _, n, height = glass_frame(self.BL, self.BR, self.TL)
        self.assertLess(n[1], 0.0)
        self.assertAlmostEqual(height, math.hypot(.032, .060))

    def test_ear_wraps_only_the_lower_corner(self):
        e_u, e_v, n, height = glass_frame(self.BL, self.BR, self.TL)
        for side, corner in ((-1, self.BL), (1, self.BR)):
            verts, faces = corner_ear(self.BL, self.BR, self.TL, side, .0036, .0035, .0045,
                                      .011, .019, .004, .0024, .0024)
            self.assertEqual((len(verts), len(faces)), (8, 6))
            local = [tuple(sum((p[k] - corner[k]) * axis[k] for k in range(3)) for axis in (e_u, e_v, n))
                     for p in verts]
            us = [side * u for u, _, _ in local]
            vs = [v for _, v, _ in local]
            ws = [w for _, _, w in local]
            self.assertAlmostEqual(min(us), -.0035)  # overlaps the glass edge
            self.assertAlmostEqual(max(us), .0045)
            self.assertLessEqual(max(vs) / height, .30)  # bare glass above 70 % height
            self.assertLess(min(ws), -.0036)  # sandwiches the glass thickness
            self.assertGreater(max(ws), 0.0)
            inner_top = max(v for (u, v, _) in zip(us, vs, ws) if u < 0)
            self.assertLess(inner_top, max(vs))  # chamfer slopes down inboard

    def test_ear_rejects_bad_side_and_inverted_chamfer(self):
        with self.assertRaises(ValueError):
            corner_ear(self.BL, self.BR, self.TL, 0, .0036, .003, .004, .01, .02, .004, .002, .002)
        with self.assertRaises(ValueError):
            corner_ear(self.BL, self.BR, self.TL, 1, .0036, .003, .004, .02, .01, .004, .002, .002)


class ArchedCombinerTest(unittest.TestCase):
    def outline(self):
        # The Spitfire F Mk XIVe G.G.S. Mk IID glass.
        return arched_combiner(.049, .052, .086, .012)

    def test_outline_is_convex_and_counter_clockwise(self):
        pts = self.outline()
        turns = []
        for a, b, c in zip(pts, pts[1:] + pts[:1], pts[2:] + pts[:2]):
            turns.append((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]))
        self.assertTrue(all(t >= -1e-12 for t in turns), "outline must be convex and CCW")

    def test_flared_sides_and_crowned_top(self):
        pts = self.outline()
        self.assertAlmostEqual(min(u for u, _ in pts), -.052)
        self.assertAlmostEqual(max(u for u, _ in pts), .052)
        self.assertAlmostEqual(max(s for _, s in pts), .086 + .012)
        self.assertAlmostEqual(pts[0][0], -.049)  # bottom corners narrower than the top

    def test_vertex_mean_tracks_area_centroid(self):
        pts = self.outline()
        mean_s = sum(s for _, s in pts) / len(pts)
        self.assertAlmostEqual(sum(u for u, _ in pts) / len(pts), 0.0, places=12)
        self.assertLess(abs(mean_s - polygon_centroid(pts)[1]), .002)


class SightAssembliesTest(unittest.TestCase):
    def _assert_valid_assembly(self, parts):
        self.assertGreater(len(parts), 3)
        for name, (verts, faces) in parts.items():
            with self.subTest(part=name):
                self.assertGreater(len(verts), 3)
                self.assertGreater(len(faces), 1)
                for face in faces:
                    self.assertGreaterEqual(len(face), 3)
                    self.assertTrue(all(0 <= idx < len(verts) for idx in face))

    def test_paint_no_hand_hold_uses_subdued_dark_matte_ink(self):
        from PIL import ImageFont

        img = paint_no_hand_hold(lambda _px: ImageFont.load_default(), side=256)
        self.assertEqual(img.size, (256, 256))
        rgba = list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())
        alphas = [a for _, _, _, a in rgba]
        self.assertGreater(max(alphas), 0)
        self.assertLessEqual(max(alphas), 185)
        r0, g0, b0, _ = rgba[0]
        self.assertLessEqual(max(r0, g0, b0), 140)

    def test_k14a_assembly_has_port_gyro_drum_and_starboard_knob(self):
        self.assertEqual(K14A_GYRO_DRUM_SIDE, -1)
        self.assertEqual(K14A_WINGSPAN_KNOB_SIDE, 1)
        parts = k14a_assembly(0.0, 0.50, 0.72)
        self._assert_valid_assembly(parts)
        drum_x = sum(v[0] for v in parts["gyro_drum"][0]) / len(parts["gyro_drum"][0])
        knob_x = sum(v[0] for v in parts["wingspan_knob"][0]) / len(parts["wingspan_knob"][0])
        self.assertLess(drum_x, -0.02)
        self.assertGreater(knob_x, 0.02)

    def test_ggs_mk2d_revi_16b_and_n3b_assemblies(self):
        mk2d = ggs_mk2d_assembly(0.0, 0.48, 0.75)
        revi = revi_16b_assembly(0.0, 0.46, 0.72, offset_x=0.035)
        n3b = n3b_optical_sight(-0.27, 3.05, 1.135)
        self._assert_valid_assembly(mk2d)
        self._assert_valid_assembly(revi)
        self._assert_valid_assembly(n3b)
        revi_x = sum(v[0] for v in revi["square_base"][0]) / len(revi["square_base"][0])
        self.assertAlmostEqual(revi_x, 0.035, places=6)


if __name__ == "__main__":
    unittest.main()
