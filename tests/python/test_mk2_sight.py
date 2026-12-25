"""Shape and artwork checks for the shared RAF Mk II* reflector sight (tools/blender/mk2_sight.py)."""

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "blender"))
import mk2_sight as sight  # noqa: E402


def normal(verts, face):
    a, b, c = (verts[i] for i in face[:3])
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


class Mk2SightTests(unittest.TestCase):
    def test_lettering_stands_proud_of_its_casting_and_faces_the_pilot(self):
        for edges in (sight.NECK, sight.RANGE_CONE, sight.BASE_BAND):
            verts, faces, uvs = sight.arc_card(edges, sight.SCALE_HALF_ANGLE)
            for x, y, z in verts:
                radius = next(r for r, edge_z in edges if edge_z == z)
                self.assertAlmostEqual(math.hypot(x, y - sight.AXIS_Y), radius + sight.CARD_GAP)
            self.assertTrue(all(normal(verts, f)[1] < 0 for f in faces))
            self.assertLess(verts[0][0], verts[24][0])  # text runs from port to starboard
            self.assertEqual((uvs[0][0], uvs[24][0]), (0, 1))

    def test_pad_leather_follows_the_rounded_block(self):
        verts, faces, uvs = sight.pad_card()
        half = [s / 2 for s in sight.PAD_SIZE]
        for x, y, z in verts:
            over = [max(0.0, abs(x) - half[0] + sight.PAD_EDGE),
                    max(0.0, abs(z - sight.PAD_CENTRE[2]) - half[2] + sight.PAD_EDGE)]
            back = y - (sight.PAD_CENTRE[1] - half[1] + sight.PAD_EDGE)
            self.assertAlmostEqual(math.hypot(*over, back), sight.PAD_EDGE + sight.CARD_GAP)
        self.assertTrue(all(normal(verts, f)[1] < 0 for f in faces))
        self.assertTrue(all(0 <= u <= 1 and 0 <= v <= 1 for u, v in uvs))

    def test_leather_is_not_stretched(self):
        """Same limit as cockpit_card_audit (10 %), for every face and not only the first bad one."""
        verts, faces, uvs = sight.pad_card()
        aspect = sight.ASPECTS["SightPad"]
        for face in faces:
            for tri in ((face[0], face[1], face[2]), (face[0], face[2], face[3])):
                p, q, r = (verts[i] for i in tri)
                (u0, v0), (u1, v1), (u2, v2) = ((uvs[i][0] * aspect, uvs[i][1]) for i in tri)
                d1, d2 = (u1 - u0, v1 - v0), (u2 - u0, v2 - v0)
                per_u = [(q[i] - p[i]) * d2[1] - (r[i] - p[i]) * d1[1] for i in range(3)]
                per_v = [(r[i] - p[i]) * d1[0] - (q[i] - p[i]) * d2[0] for i in range(3)]
                self.assertLess(abs(math.log(math.hypot(*per_u) / math.hypot(*per_v))), math.log(1.10))

    def test_scale_marks_run_like_the_photo(self):
        half = math.degrees(sight.SCALE_HALF_ANGLE)
        angles = [a for a, _ in sight.RANGE_MARKS] + [sight.RANGE_RED_MARK]
        self.assertEqual(angles, sorted(angles))
        self.assertLess(max(abs(a) for a in angles + [a for a, _ in sight.BASE_MARKS]), half)
        self.assertEqual([t for _, t in sight.RANGE_MARKS if t], ["1.5", "2", "3", "4", "5", "6"])
        self.assertEqual([t for _, t in sight.BASE_MARKS], ["100", "80", "60", "40"])

    def test_leather_is_repeatable_and_has_dark_cracks(self):
        import numpy as np

        a, b = (np.asarray(sight.paint("SightPad", 340, 109, ())).astype(int) for _ in range(2))
        self.assertTrue((a == b).all())
        dark = (a.max(axis=2) < 40).mean()
        self.assertTrue(0.05 < dark < 0.45, dark)


if __name__ == "__main__":
    unittest.main()
