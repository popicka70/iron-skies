#!/usr/bin/env python3
"""Synthetic OpenTrack 48-byte IEEE-754 UDP sender and self-test helper.

Packet layout (little-endian double[6], 48 bytes total):
  X (cm), Y (cm), Z (cm), Yaw (deg), Pitch (deg), Roll (deg)
"""

from __future__ import annotations

import argparse
import socket
import struct
import sys
import time
import unittest

PACKET_FORMAT = "<6d"
PACKET_BYTES = 48
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 4242


def pack_opentrack_packet(
    x_cm: float,
    y_cm: float,
    z_cm: float,
    yaw_deg: float,
    pitch_deg: float,
    roll_deg: float,
) -> bytes:
    """Pack a 6-DOF pose into OpenTrack's 48-byte little-endian IEEE-754 format."""
    data = struct.pack(PACKET_FORMAT, x_cm, y_cm, z_cm, yaw_deg, pitch_deg, roll_deg)
    assert len(data) == PACKET_BYTES
    return data


def unpack_opentrack_packet(data: bytes) -> tuple[float, float, float, float, float, float]:
    """Unpack a 48-byte OpenTrack UDP datagram into (x_cm, y_cm, z_cm, yaw_deg, pitch_deg, roll_deg)."""
    if len(data) != PACKET_BYTES:
        raise ValueError(f"Expected {PACKET_BYTES} bytes, got {len(data)}")
    return struct.unpack(PACKET_FORMAT, data)


class OpenTrackUdpTests(unittest.TestCase):
    def test_pack_and_unpack_exact_ieee754_little_endian(self) -> None:
        pose = (-12.5, 4.25, -10.75, 45.0, 10.0, 12.0)
        packet = pack_opentrack_packet(*pose)
        self.assertEqual(len(packet), 48)
        decoded = unpack_opentrack_packet(packet)
        self.assertEqual(decoded, pose)

        # Verify byte 0..7 is little-endian IEEE-754 for -12.5
        self.assertEqual(packet[:8], struct.pack("<d", -12.5))
        # Verify byte 40..47 is little-endian IEEE-754 for 12.0
        self.assertEqual(packet[40:48], struct.pack("<d", 12.0))

    def test_rejects_wrong_packet_length(self) -> None:
        with self.assertRaises(ValueError):
            unpack_opentrack_packet(b"\x00" * 47)
        with self.assertRaises(ValueError):
            unpack_opentrack_packet(b"\x00" * 49)

    def test_loopback_udp_roundtrip(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.settimeout(1.0)
        rx.bind((DEFAULT_HOST, 0))
        port = rx.getsockname()[1]
        try:
            pose = (10.0, 8.0, -15.0, -135.0, 8.0, 0.0)
            payload = pack_opentrack_packet(*pose)
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sent = tx.sendto(payload, (DEFAULT_HOST, port))
                self.assertEqual(sent, PACKET_BYTES)
            finally:
                tx.close()

            data, addr = rx.recvfrom(128)
            self.assertEqual(addr[0], DEFAULT_HOST)
            self.assertEqual(len(data), PACKET_BYTES)
            self.assertEqual(unpack_opentrack_packet(data), pose)
        finally:
            rx.close()

    def test_wildcard_bind_receives_loopback_udp(self) -> None:
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.settimeout(1.0)
        rx.bind(("0.0.0.0", 0))
        port = rx.getsockname()[1]
        try:
            pose = (-6.0, 3.0, -8.0, 22.5, -4.5, 1.5)
            payload = pack_opentrack_packet(*pose)
            tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sent = tx.sendto(payload, (DEFAULT_HOST, port))
                self.assertEqual(sent, PACKET_BYTES)
            finally:
                tx.close()

            data, _addr = rx.recvfrom(128)
            self.assertEqual(len(data), PACKET_BYTES)
            self.assertEqual(unpack_opentrack_packet(data), pose)
        finally:
            rx.close()


def stream_pose(
    host: str,
    port: int,
    pose: tuple[float, float, float, float, float, float],
    rate_hz: float,
    duration_s: float,
) -> int:
    payload = pack_opentrack_packet(*pose)
    interval = 1.0 / max(rate_hz, 1.0)
    deadline = time.monotonic() + max(duration_s, 0.1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent_count = 0
    try:
        while time.monotonic() < deadline:
            sock.sendto(payload, (host, port))
            sent_count += 1
            time.sleep(interval)
    finally:
        sock.close()
    return sent_count


def parse_pose(spec: str) -> tuple[float, float, float, float, float, float]:
    parts = [float(p.strip()) for p in spec.split(",")]
    if len(parts) != 6:
        raise argparse.ArgumentTypeError("pose must be 6 comma-separated floats: x,y,z,yaw,pitch,roll")
    return (parts[0], parts[1], parts[2], parts[3], parts[4], parts[5])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenTrack 48-byte UDP sender & self-test helper")
    parser.add_argument("--self-test", action="store_true", help="Run protocol and loopback self-tests")
    parser.add_argument("--host", default=DEFAULT_HOST, help="Target IPv4 host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Target UDP port (default: 4242)")
    parser.add_argument(
        "--pose",
        type=parse_pose,
        default=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
        help="Pose as x_cm,y_cm,z_cm,yaw_deg,pitch_deg,roll_deg",
    )
    parser.add_argument("--rate", type=float, default=60.0, help="Send rate in Hz (default: 60)")
    parser.add_argument("--duration", type=float, default=5.0, help="Stream duration in seconds (default: 5)")
    args = parser.parse_args(argv)

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(OpenTrackUdpTests)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1

    count = stream_pose(args.host, args.port, args.pose, args.rate, args.duration)
    print(f"Sent {count} OpenTrack 48-byte UDP packets to {args.host}:{args.port}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
