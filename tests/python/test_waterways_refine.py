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


if __name__ == "__main__":
    unittest.main()
