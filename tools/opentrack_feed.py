#!/usr/bin/env python3
"""Synthetic OpenTrack head-tracking feed for pacing benchmarks (spec 0038).

Sends 48-byte little-endian ``double[6]`` OpenTrack UDP packets (x, y, z cm; yaw, pitch,
roll deg — the layout of ``tools/test_opentrack_udp.py``) at a fixed rate: the head is held
at ``--yaw`` / ``--pitch`` with a slow sinusoidal yaw sweep of ``--sweep-deg`` over
``--sweep-period`` seconds. OpenTrack yaw +90 is the game's ``--look-yaw -1.5708`` (90 deg
right): ``HeadTrackingModel`` negates yaw.

The default port is 5242, not OpenTrack's 4242, so a real OpenTrack running on the
machine is never involved; start the game with ``--head-tracking --opentrack-port 5242``.

    python3 tools/opentrack_feed.py --hz 60 --port 5242 [--seconds 300]
"""

from __future__ import annotations

import argparse
import math
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_opentrack_udp import pack_opentrack_packet  # noqa: E402

DEFAULT_PORT = 5242
OPENTRACK_PORT = 4242


def pose_at(t: float, yaw: float, pitch: float, sweep_deg: float, sweep_period: float
            ) -> tuple[float, float, float, float, float, float]:
    """Head pose (x, y, z cm, yaw, pitch, roll deg) at time t seconds."""
    sweep = sweep_deg * math.sin(2.0 * math.pi * t / sweep_period) if sweep_period > 0 else 0.0
    return (0.0, 0.0, 0.0, yaw + sweep, pitch, 0.0)


def run(host: str, port: int, hz: float, seconds: float, yaw: float, pitch: float,
        sweep_deg: float, sweep_period: float) -> int:
    interval = 1.0 / hz
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent = 0
    start = time.monotonic()
    next_send = start
    try:
        while True:
            now = time.monotonic()
            if seconds > 0 and now - start >= seconds:
                break
            if now < next_send:
                time.sleep(next_send - now)
                continue
            sock.sendto(pack_opentrack_packet(*pose_at(now - start, yaw, pitch, sweep_deg, sweep_period)),
                        (host, port))
            sent += 1
            next_send += interval
            if next_send < now - interval:  # fell behind (suspend): resynchronise, no burst
                next_send = now + interval
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
    return sent


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--hz", type=float, default=60.0)
    parser.add_argument("--seconds", type=float, default=300.0, help="stop after N s (0 = until killed)")
    parser.add_argument("--yaw", type=float, default=90.0, help="OpenTrack yaw deg (+90 = look right)")
    parser.add_argument("--pitch", type=float, default=-10.31, help="pitch deg (-10.31 = --look-pitch -0.18)")
    parser.add_argument("--sweep-deg", type=float, default=10.0)
    parser.add_argument("--sweep-period", type=float, default=10.0)
    parser.add_argument("--allow-opentrack-port", action="store_true",
                        help=f"permit port {OPENTRACK_PORT} (a real OpenTrack may be listening there)")
    args = parser.parse_args(argv)
    if args.port == OPENTRACK_PORT and not args.allow_opentrack_port:
        parser.error(f"port {OPENTRACK_PORT} is OpenTrack's default; use another or --allow-opentrack-port")
    if args.hz <= 0:
        parser.error("--hz must be > 0")
    sent = run(args.host, args.port, args.hz, args.seconds, args.yaw, args.pitch,
               args.sweep_deg, args.sweep_period)
    print(f"[opentrack-feed] sent {sent} packets to {args.host}:{args.port} at {args.hz:g} Hz")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
