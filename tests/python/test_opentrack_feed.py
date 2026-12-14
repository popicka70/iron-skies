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

    def test_translation_is_small_and_zero_by_default(self) -> None:
        self.assertEqual(opentrack_feed.pose_at(1.3, 90.0, 0.0, 20.0, 4.0)[:3], (0.0, 0.0, 0.0))
        peaks = [0.0, 0.0, 0.0]
        for i in range(400):
            pose = opentrack_feed.pose_at(i * 0.01, 90.0, 0.0, 20.0, 4.0, translate_cm=3.0)
            for axis in range(3):
                peaks[axis] = max(peaks[axis], abs(pose[axis]))
        self.assertTrue(all(0.5 < p <= 3.0 for p in peaks), peaks)

    def test_jitter_schedule_is_ordered_bounded_and_keeps_the_regular_content_clock(self) -> None:
        import random
        rng = random.Random(7)
        previous, offsets = 0.0, []
        for index in range(2000):
            at = opentrack_feed.send_schedule(index, 60.0, 0.003, rng, previous)
            self.assertGreater(at, previous)
            offsets.append(at - index / 60.0)
            previous = at
        self.assertGreaterEqual(min(offsets), -1e-9)
        self.assertLessEqual(max(offsets), 0.006 + 1e-9)
        self.assertAlmostEqual(sum(offsets) / len(offsets), 0.003, delta=0.0003)
        rng = random.Random(7)
        self.assertEqual(opentrack_feed.send_schedule(5, 60.0, 0.0, rng, 0.0), 5 / 60.0)

    def test_meta_records_the_signal_and_the_send_timing(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", 0))
        port = rx.getsockname()[1]
        meta: dict = {}
        sent = opentrack_feed.run("127.0.0.1", port, 200.0, 0.3, 90.0, -10.0, 20.0, 4.0,
                                  jitter_ms=2.0, translate_cm=2.0, meta=meta)
        rx.close()
        self.assertGreater(sent, 40)
        self.assertEqual(meta["sent"], sent)
        self.assertEqual((meta["hz"], meta["jitter_ms"], meta["sweep_deg"], meta["sweep_period_s"]),
                         (200.0, 2.0, 20.0, 4.0))
        self.assertGreater(meta["start_unix_s"], 1.0e9)
        self.assertLess(meta["send_late_ms_p50"], 2.0)  # p99 is load-sensitive on a busy machine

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
