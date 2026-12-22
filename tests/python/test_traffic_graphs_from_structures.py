"""Unit tests for tools/mapgen/build_traffic_graphs_from_structures.py."""

from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

TOOLS_MAPGEN = Path(__file__).resolve().parents[2] / "tools" / "mapgen"
sys.path.insert(0, str(TOOLS_MAPGEN))

import build_rail_network as brn  # noqa: E402
import build_road_network as brd  # noqa: E402
import build_traffic_graphs_from_structures as btg  # noqa: E402


def _encode_isst_cell(
    cx: int,
    cy: int,
    records: list[tuple[float, float, int]],
    lines: list[tuple[int, int, int, float, list[tuple[float, float]]]],
) -> bytes:
    """Build a valid compressed ISST v2 binary cell for tests."""
    buf = bytearray()
    buf += struct.pack("<4sHHiiIIII", b"ISST", 2, 0, cx, cy, len(records), 0, len(lines), 0)
    for idx, (re, rn, arch) in enumerate(records):
        buf += struct.pack(
            "<QfffHHHBBBBBB",
            idx + 1,
            float(re),
            float(rn),
            10.0,
            0,
            200,
            100,
            12,
            1,
            30,
            arch,
            0,
            0,
        )
    for kind, flags, bridge, width, pts in lines:
        buf += struct.pack("<BBBBfHH", kind, flags, bridge, 0, float(width), len(pts), 0)
        for px, py in pts:
            buf += struct.pack("<ff", float(px), float(py))
    return zlib.compress(bytes(buf), level=6)


def _decode_isrn_summary(blob: bytes) -> dict:
    assert blob[:4] == b"ISRN"
    ver, flags, uncomp_len = struct.unpack_from("<HHI", blob, 4)
    assert ver == 1
    payload = zlib.decompress(blob[12:]) if (flags & 1) else blob[12:]
    assert len(payload) == uncomp_len
    n_nodes, n_edges, n_verts, n_yards, csr_off_n, csr_ref_n, fp = struct.unpack_from("<IIIIIIQ", payload, 0)
    off = 32 + n_nodes * 36
    bridge_ids = []
    for _ in range(n_edges):
        eid, sn, en, fv, vc, tc, ef, g, mg, length_m, mcr, bid, af, at = struct.unpack_from("<QIIIHBBHHddQii", payload, off)
        off += 60
        if bid != 0:
            bridge_ids.append(bid)
    return {
        "nodes": n_nodes,
        "edges": n_edges,
        "verts": n_verts,
        "yards": n_yards,
        "bridge_ids": bridge_ids,
        "fingerprint": fp,
    }


class TestTrafficGraphsFromStructures(unittest.TestCase):
    def test_synthetic_region_extracts_isrd_isrn_bridges_and_stations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            region = "test-region-1944"
            sdir = root / region / "structures"
            (sdir / "blocks").mkdir(parents=True)
            (sdir / "cells").mkdir(parents=True)
            (sdir / "manifest.json").write_text(
                json.dumps({"version": 2, "blockSizeMeters": 8000.0, "cellSizeMeters": 2000.0}),
                encoding="utf-8",
            )

            road_bridge_pts = [(4000.0, 1000.0), (4120.0, 1000.0)]
            rail_bridge_pts = [(3000.0, 2000.0), (3140.0, 2000.0)]
            expected_road_bridge_id = brd.compute_cell_bridge_id(0, 0, btg.KIND_PRIMARY, 1, road_bridge_pts)
            expected_rail_bridge_id = brd.compute_cell_bridge_id(0, 0, btg.KIND_RAIL, 3, rail_bridge_pts)

            block0 = _encode_isst_cell(
                0,
                0,
                records=[],
                lines=[
                    # Primary road split into 2 contiguous chunks + bridge + continuation into block (1,0)
                    (btg.KIND_PRIMARY, 0, 0, 8.0, [(1000.0, 1000.0), (2500.0, 1000.0)]),
                    (btg.KIND_PRIMARY, 0, 0, 8.0, [(2500.0, 1000.0), (4000.0, 1000.0)]),
                    (btg.KIND_PRIMARY, btg.LINE_FLAG_BRIDGE, 1, 8.0, road_bridge_pts),
                    (btg.KIND_PRIMARY, 0, 0, 8.0, [(4120.0, 1000.0), (8000.0, 1000.0)]),
                    # Mainline rail with bridge
                    (btg.KIND_RAIL, 0, 0, 3.2, [(500.0, 2000.0), (3000.0, 2000.0)]),
                    (btg.KIND_RAIL, btg.LINE_FLAG_BRIDGE, 3, 3.2, rail_bridge_pts),
                    (btg.KIND_RAIL, 0, 0, 3.2, [(3140.0, 2000.0), (8000.0, 2000.0)]),
                ],
            )
            block1 = _encode_isst_cell(
                1,
                0,
                records=[],
                lines=[
                    (btg.KIND_PRIMARY, 0, 0, 8.0, [(0.0, 1000.0), (3500.0, 1000.0)]),
                    (btg.KIND_RAIL, 0, 0, 3.2, [(0.0, 2000.0), (4000.0, 2000.0)]),
                ],
            )
            (sdir / "blocks" / "b_0_0.bin").write_bytes(block0)
            (sdir / "blocks" / "b_1_0.bin").write_bytes(block1)

            # Detail cell (0, 1) covers E=[0..2000], N=[2000..4000]: place station + siding near (500, 2000)
            cell01 = _encode_isst_cell(
                0,
                1,
                records=[(520.0, 40.0, btg.ARCH_STATION), (550.0, 45.0, btg.ARCH_STATION)],
                lines=[
                    (btg.KIND_RAIL_SERVICE, 0, 0, 2.8, [(500.0, 0.0), (900.0, 12.0)]),
                ],
            )
            (sdir / "cells" / "c_0_1.bin").write_bytes(cell01)

            out_dir = root / "out"
            stats = btg.build_region(root, region, out_dir)
            self.assertGreaterEqual(stats["road_edges"], 3)
            self.assertEqual(stats["road_bridges"], 1)
            self.assertGreaterEqual(stats["rail_edges"], 3)
            self.assertEqual(stats["rail_bridges"], 1)
            self.assertEqual(stats["rail_yards"], 1)

            isrd = brd.decode_isrd((out_dir / region / "roads.isrd").read_bytes())
            self.assertEqual(isrd["bridge_links"], 1)
            road_bids = [e["bridge_structure_id"] for e in isrd["edges"] if e["bridge_structure_id"] != 0]
            self.assertEqual(road_bids, [expected_road_bridge_id])

            isrn = _decode_isrn_summary((out_dir / region / "rail.isrn").read_bytes())
            self.assertEqual(isrn["yards"], 1)
            self.assertEqual(isrn["bridge_ids"], [expected_rail_bridge_id])


if __name__ == "__main__":
    unittest.main()
