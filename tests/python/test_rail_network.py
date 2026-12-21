"""Synthetic OSM fixture tests for build_rail_network.py (Spec 0062, ADR-0032)."""

from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "mapgen"))

import build_rail_network as brn  # noqa: E402


DEFAULT_ERA = {
    "year": 1944,
    "railways": {
        "keep": ["rail", "narrow_gauge", "disused", "abandoned", "preserved"],
        "drop_tags": {"highspeed": "yes"},
    },
    "bridges": {"keep": [], "drop": [], "drop_structures": []},
}


class RailNetworkBuilderTests(unittest.TestCase):
    def test_tunnel_preserved_with_portal_nodes(self) -> None:
        ways = [
            brn.RailWay(1, {"railway": "rail", "usage": "main"}, [(0.0, 0.0), (500.0, 0.0)]),
            brn.RailWay(2, {"railway": "rail", "usage": "main", "tunnel": "yes"}, [(500.0, 0.0), (1200.0, 0.0)]),
            brn.RailWay(3, {"railway": "rail", "usage": "main"}, [(1200.0, 0.0), (1800.0, 0.0)]),
        ]
        graph, stats = brn.build_rail_graph(ways, DEFAULT_ERA)
        self.assertEqual(stats["tunnels"], 1)
        self.assertEqual(len(graph.edges), 3)
        tunnel_edges = [e for e in graph.edges if e.flags & brn.EDGE_FLAG_TUNNEL]
        self.assertEqual(len(tunnel_edges), 1)
        te = tunnel_edges[0]
        self.assertEqual(graph.nodes[te.start_node].kind, brn.NODE_TUNNEL_PORTAL)
        self.assertEqual(graph.nodes[te.end_node].kind, brn.NODE_TUNNEL_PORTAL)

    def test_gauge_break_isolates_nodes(self) -> None:
        ways = [
            brn.RailWay(1, {"railway": "rail", "gauge": "1435"}, [(0.0, 0.0), (1000.0, 0.0)]),
            brn.RailWay(2, {"railway": "rail", "gauge": "1520"}, [(1000.0, 0.0), (2000.0, 0.0)]),
            brn.RailWay(3, {"railway": "rail", "gauge": "1668"}, [(2000.0, 0.0), (3000.0, 0.0)]),
            brn.RailWay(4, {"railway": "narrow_gauge", "gauge": "1000"}, [(0.0, 100.0), (500.0, 100.0)]),
            brn.RailWay(5, {"railway": "narrow_gauge", "gauge": "750"}, [(500.0, 100.0), (900.0, 100.0)]),
        ]
        graph, stats = brn.build_rail_graph(ways, DEFAULT_ERA)
        self.assertEqual(len(graph.edges), 5)
        self.assertEqual(stats["gauges"], {750: 1, 1000: 1, 1435: 1, 1520: 1, 1668: 1})
        # Meeting at (1000, 0) with different gauges MUST produce distinct nodes.
        nodes_at_1000 = [n for n in graph.nodes if abs(n.east_m - 1000.0) < 0.1 and abs(n.north_m) < 0.1]
        self.assertEqual(len(nodes_at_1000), 2)
        self.assertEqual({n.gauge_mm for n in nodes_at_1000}, {1435, 1520})

    def test_border_stitch_within_15m_only(self) -> None:
        ways = [
            brn.RailWay(1, {"railway": "rail"}, [(0.0, 0.0), (1000.0, 0.0)]),
            brn.RailWay(2, {"railway": "rail"}, [(1012.0, 2.0), (2000.0, 0.0)]),  # ~12.17 m -> stitch
            brn.RailWay(3, {"railway": "rail"}, [(2025.0, 0.0), (3000.0, 0.0)]),  # 25 m -> do not stitch
        ]
        graph, _ = brn.build_rail_graph(ways, DEFAULT_ERA)
        stitched = [n for n in graph.nodes if n.kind == brn.NODE_BORDER_STITCH]
        self.assertEqual(len(stitched), 1)
        # 4 nodes total: start(0), stitched(1000), end(2000), start(2025), end(3000) -> 5 nodes
        self.assertEqual(len(graph.nodes), 5)

    def test_era_filter_drops_postwar_highspeed_and_trams(self) -> None:
        ways = [
            brn.RailWay(1, {"railway": "rail", "start_date": "1985"}, [(0.0, 0.0), (500.0, 0.0)]),
            brn.RailWay(2, {"railway": "rail", "highspeed": "yes"}, [(0.0, 10.0), (500.0, 10.0)]),
            brn.RailWay(3, {"railway": "tram"}, [(0.0, 20.0), (500.0, 20.0)]),
            brn.RailWay(4, {"railway": "disused", "end_date": "1955"}, [(0.0, 30.0), (500.0, 30.0)]),
        ]
        graph, stats = brn.build_rail_graph(ways, DEFAULT_ERA)
        self.assertEqual(len(graph.edges), 1)
        self.assertTrue(graph.edges[0].flags & brn.EDGE_FLAG_DISUSED)
        self.assertEqual(graph.edges[0].active_to_ymd, 19551231)
        self.assertEqual(stats["dropped"]["start_date"], 1)
        self.assertEqual(stats["dropped"]["highspeed=yes"], 1)
        self.assertEqual(stats["dropped"]["railway:tram"], 1)

    def test_bridge_structure_id_matches_canonical_formula(self) -> None:
        pts = [(100.0, 200.0), (160.0, 205.0), (220.0, 200.0)]
        ways = [
            brn.RailWay(10, {"railway": "rail", "bridge": "yes", "bridge:structure": "truss"}, pts),
        ]
        graph, stats = brn.build_rail_graph(ways, DEFAULT_ERA)
        self.assertEqual(stats["bridges"], 1)
        e = graph.edges[0]
        self.assertTrue(e.flags & brn.EDGE_FLAG_BRIDGE)
        self.assertEqual(e.bridge_structure_id & brn.CELL_BRIDGE_KEY_MASK, brn.CELL_BRIDGE_KEY_BASE)
        # Verify exact cell-local coordinates for block (0, 0) line kind rail(3), truss(3).
        expected = brn.compute_cell_bridge_id(0, 0, 3, 3, pts)
        self.assertEqual(e.bridge_structure_id, expected)

    def test_simplification_respects_1m_error_and_isrn_round_trip(self) -> None:
        # Deviations of 0.3 m from the two chords (0,0)-(200,5) and (200,5)-(400,0) are dropped.
        pts = [(0.0, 0.0), (100.0, 2.2), (200.0, 5.0), (300.0, 2.8), (400.0, 0.0)]
        simp = brn.simplify_polyline(pts, 1.0)
        self.assertEqual(len(simp), 3)
        self.assertEqual(simp[0], (0.0, 0.0))
        self.assertEqual(simp[1], (200.0, 5.0))
        self.assertEqual(simp[2], (400.0, 0.0))

        ways = [
            brn.RailWay(1, {"railway": "rail", "tracks": "2", "electrified": "contact_line"}, pts),
            brn.RailWay(2, {"railway": "rail", "bridge": "yes"}, [(400.0, 0.0), (480.0, 0.0)]),
        ]
        yards = [
            brn.RailYardInput(east_m=0.0, north_m=0.0, kind=brn.YARD_MARSHALLING, name="Caen Triage",
                              siding_count=8, capacity_cars=120),
        ]
        graph, _ = brn.build_rail_graph(ways, DEFAULT_ERA, yards, source_fingerprint=0x123456789ABCDEF0)
        blob = brn.encode_isrn(graph, compress=True)
        self.assertTrue(blob.startswith(b"ISRN"))
        decoded = brn.decode_isrn(blob)
        self.assertEqual(decoded.source_fingerprint, 0x123456789ABCDEF0)
        self.assertEqual(len(decoded.nodes), len(graph.nodes))
        self.assertEqual(len(decoded.edges), len(graph.edges))
        self.assertEqual(len(decoded.yards), 1)
        self.assertEqual(decoded.yards[0].name, "Caen Triage")
        self.assertEqual(decoded.yards[0].capacity_cars, 120)
        for a, b in zip(graph.edges, decoded.edges):
            self.assertEqual(a.edge_id, b.edge_id)
            self.assertEqual(a.bridge_structure_id, b.bridge_structure_id)
            self.assertEqual(a.flags, b.flags)
            self.assertAlmostEqual(a.length_m, b.length_m, places=6)
            for (ax, ay), (bx, by) in zip(a.points, b.points):
                self.assertLessEqual(math.hypot(ax - bx, ay - by), 0.002)


if __name__ == "__main__":
    unittest.main()
