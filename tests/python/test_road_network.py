"""Unit tests for tools/mapgen/build_road_network.py (ISRD v1 codec)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "mapgen"))

import build_road_network as brn  # noqa: E402


class TestRoadNetwork(unittest.TestCase):
    def test_isrd_roundtrip_compressed_and_raw(self) -> None:
        bridge_id = brn.compute_cell_bridge_id(1, -2, 0, 1, [(500.0, 10.0), (620.0, 10.0)])
        self.assertEqual(bridge_id & brn.CELL_BRIDGE_KEY_MASK, brn.CELL_BRIDGE_KEY_BASE)
        ways = [
            brn.RoadWayInput(1, [(0.0, 10.0), (500.0, 10.0)], "primary", 7.5),
            brn.RoadWayInput(
                2,
                [(500.0, 10.0), (620.0, 10.0)],
                "primary",
                7.5,
                is_bridge=True,
                bridge_structure_id=bridge_id,
            ),
            brn.RoadWayInput(3, [(620.0, 10.0), (1200.0, 10.0)], "secondary", 6.5),
        ]
        for compress in (True, False):
            blob = brn.encode_isrd(ways, compress=compress)
            decoded = brn.decode_isrd(blob)
            self.assertEqual(len(decoded["nodes"]), 4)
            self.assertEqual(len(decoded["edges"]), 3)
            self.assertEqual(decoded["bridge_links"], 1)
            self.assertEqual(decoded["edges"][1]["bridge_structure_id"], bridge_id)
            self.assertEqual(decoded["csr_offsets"][-1], 3)

    def test_isrd_rejects_corrupted_crc_and_bad_magic(self) -> None:
        blob = bytearray(brn.encode_isrd([brn.RoadWayInput(1, [(0.0, 0.0), (100.0, 0.0)])], compress=False))
        blob[-1] ^= 0xFF
        with self.assertRaises(ValueError):
            brn.decode_isrd(bytes(blob))

        bad_magic = bytearray(brn.encode_isrd([brn.RoadWayInput(1, [(0.0, 0.0), (100.0, 0.0)])]))
        bad_magic[0] = 0x00
        with self.assertRaises(ValueError):
            brn.decode_isrd(bytes(bad_magic))

    def test_cli_self_test_writes_valid_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "fixture.isrd"
            rc = brn.main(["--self-test", "--output", str(out)])
            self.assertEqual(rc, 0)
            decoded = brn.decode_isrd(out.read_bytes())
            self.assertEqual(len(decoded["edges"]), 3)
            self.assertEqual(decoded["bridge_links"], 1)


if __name__ == "__main__":
    unittest.main()
