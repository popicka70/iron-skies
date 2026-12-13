"""Unit tests for the synthetic OpenTrack feed (spec 0038).

Run: python3 -m unittest tests/python/test_opentrack_feed.py
Loopback UDP on an ephemeral port only.
"""

from __future__ import annotations

import io
import socket
import struct
import sys
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import opentrack_feed  # noqa: E402


class OpenTrackFeedTests(unittest.TestCase):
    def test_pose_holds_yaw_with_sweep(self) -> None:
        self.assertEqual(opentrack_feed.pose_at(0.0, 90.0, -10.0, 10.0, 8.0), (0.0, 0.0, 0.0, 90.0, -10.0, 0.0))
        self.assertAlmostEqual(opentrack_feed.pose_at(2.0, 90.0, -10.0, 10.0, 8.0)[3], 100.0)
        self.assertAlmostEqual(opentrack_feed.pose_at(6.0, 90.0, -10.0, 10.0, 8.0)[3], 80.0)

    def test_refuses_opentrack_default_port(self) -> None:
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            opentrack_feed.main(["--port", "4242", "--seconds", "0.01"])

    def test_sends_48_byte_packets_at_rate(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        rx.settimeout(1.0)
        port = rx.getsockname()[1]
        result = {}
        sender = threading.Thread(target=lambda: result.update(
            sent=opentrack_feed.run("127.0.0.1", port, 100.0, 0.5, 90.0, -10.0, 10.0, 10.0)))
        sender.start()
        packets = []
        try:
            while True:
                data, _ = rx.recvfrom(128)
                packets.append(data)
                if len(packets) >= 40:
                    break
        except socket.timeout:
            pass
        finally:
            sender.join()
            rx.close()
        self.assertGreaterEqual(result["sent"], 40)
        self.assertLessEqual(result["sent"], 52)
        self.assertTrue(all(len(p) == 48 for p in packets))
        yaw = struct.unpack("<6d", packets[0])[3]
        self.assertAlmostEqual(yaw, 90.0, delta=1.0)


if __name__ == "__main__":
    unittest.main()
