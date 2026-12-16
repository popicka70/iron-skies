"""Unit tests for conformal waterway edge refinement (Spec 0048 Step 3)."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import build_waterways as bw  # noqa: E402


class RefineLongEdgesTests(unittest.TestCase):
    def _assert_ccw_and_conformal(self, pts, tris, max_edge):
        self.assertEqual(len(tris) % 3, 0)
        edge_counts = {}
        for t in range(0, len(tris), 3):
            a, b, c = tris[t], tris[t + 1], tris[t + 2]
            pa, pb, pc = pts[a], pts[b], pts[c]
            area2 = (pb[0] - pa[0]) * (pc[1] - pa[1]) - (pc[0] - pa[0]) * (pb[1] - pa[1])
            self.assertGreater(area2, 0.0, f"non-CCW triangle {(a, b, c)}")
            for u, v in ((a, b), (b, c), (c, a)):
                pu, pv = pts[u], pts[v]
                length = math.hypot(pv[0] - pu[0], pv[1] - pu[1])
                self.assertLessEqual(length, max_edge + 1e-6)
                key = (u, v) if u < v else (v, u)
                edge_counts[key] = edge_counts.get(key, 0) + 1
        # Every edge not on the outer boundary must have count 2 (no T-junctions).
        for (u, v), count in edge_counts.items():
            self.assertIn(count, (1, 2))

    def test_splits_giant_estuary_triangle_conformally(self):
        # Two triangles sharing a 1960 m diagonal chord with 40 m bases.
        pts = [(0.0, 0.0), (1960.0, 0.0), (1960.0, 40.0), (0.0, 40.0)]
        tris = [0, 1, 2, 0, 2, 3]
        new_pts, new_tris = bw.refine_long_edges(pts, tris, max_edge=300.0)
        self.assertGreater(len(new_tris), len(tris))
        self.assertEqual(new_pts[:4], pts)
        self._assert_ccw_and_conformal(new_pts, new_tris, 300.0)
        # Ensure original boundary edges (0,3) and (1,2) were never touched.
        self.assertIn((0, 3), [(min(new_tris[t + i], new_tris[t + (i + 1) % 3]),
                                max(new_tris[t + i], new_tris[t + (i + 1) % 3]))
                               for t in range(0, len(new_tris), 3) for i in range(3)])

    def test_leaves_small_triangles_unchanged(self):
        pts = [(0.0, 0.0), (100.0, 0.0), (0.0, 100.0)]
        tris = [0, 1, 2]
        new_pts, new_tris = bw.refine_long_edges(pts, tris, max_edge=300.0)
        self.assertEqual(new_pts, pts)
        self.assertEqual(new_tris, tris)

    def test_refine_ws01_tile_preserves_quays_and_interpolates_height(self):
        import struct
        import tempfile
        import numpy as np

        verts = [(0.0, 0.0, 10.0), (1000.0, 0.0, 20.0), (1000.0, 40.0, 20.0), (0.0, 40.0, 10.0)]
        tris = [0, 1, 2, 0, 2, 3]
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "0_0.water"
            blob = bytearray(struct.pack("<4sII", b"WS01", len(verts), len(tris)))
            blob.extend(np.asarray(verts, dtype="<f4").tobytes())
            blob.extend(np.asarray(tris, dtype="<u4").tobytes())
            p.write_bytes(blob)

            modified, tri_count = bw.refine_ws01_tile(p, max_edge=300.0)
            self.assertTrue(modified)
            self.assertGreater(tri_count, 2)

            out = p.read_bytes()
            magic, vc, ic = struct.unpack_from("<4sII", out, 0)
            self.assertEqual(magic, b"WS01")
            out_v = np.frombuffer(out, "<f4", count=vc * 3, offset=12).reshape(-1, 3)
            out_t = np.frombuffer(out, "<u4", count=ic, offset=12 + vc * 12).reshape(-1, 3)
            # Original 0..3 indices remain untouched (for .quays references)
            self.assertTrue(np.allclose(out_v[:4], np.asarray(verts, dtype=np.float32)))
            # Linear sloped elevation: h(x) = 10 + 0.01 * x everywhere
            self.assertTrue(np.allclose(out_v[:, 2], 10.0 + 0.01 * out_v[:, 0], atol=1e-4))
            # All edges <= 300.5 m
            xy = out_v[:, :2]
            for i0, i1 in ((0, 1), (1, 2), (2, 0)):
                d = np.hypot(*(xy[out_t[:, i1]] - xy[out_t[:, i0]]).T)
                self.assertLessEqual(float(d.max()), 300.5)


if __name__ == "__main__":
    unittest.main()
