#!/usr/bin/env python3
"""Synthetic OpenTrack head-tracking feed for pacing benchmarks (spec 0038).

Sends 48-byte little-endian ``double[6]`` OpenTrack UDP packets (x, y, z cm; yaw, pitch,
roll deg — the layout of ``tools/test_opentrack_udp.py``) at a fixed rate: the head is held
at ``--yaw`` / ``--pitch`` with a slow sinusoidal yaw sweep of ``--sweep-deg`` over
``--sweep-period`` seconds. OpenTrack yaw +90 is the game's ``--look-yaw -1.5708`` (90 deg
right): ``HeadTrackingModel`` negates yaw.

Spec 0038 L7 options: ``--translate-cm`` adds small x/y/z sinusoids (6-DOF); ``--jitter-ms J``
models a tracker pipeline: every packet is sampled on the regular ``1/hz`` clock and delivered
``J`` ms late, give or take ``J`` ms (uniform, never reordered), so the arrival times jitter
while the content stays regular; ``--meta file.json`` writes the signal definition, the wall-clock
time of signal t = 0 and the feed's own send timing, which ``tools/pacing_report.py`` uses to
measure how far the drawn yaw trails the fed signal.

The default port is 5242, not OpenTrack's 4242, so a real OpenTrack running on the
machine is never involved; start the game with ``--head-tracking --opentrack-port 5242``.

    python3 tools/opentrack_feed.py --hz 60 --port 5242 [--seconds 300]
"""

from __future__ import annotations

import argparse
import json
import math
import random
import signal
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_opentrack_udp import pack_opentrack_packet  # noqa: E402

DEFAULT_PORT = 5242
OPENTRACK_PORT = 4242


def pose_at(t: float, yaw: float, pitch: float, sweep_deg: float, sweep_period: float,
            translate_cm: float = 0.0) -> tuple[float, float, float, float, float, float]:
    """Head pose (x, y, z cm, yaw, pitch, roll deg) at time t seconds."""
    sweep = sweep_deg * math.sin(2.0 * math.pi * t / sweep_period) if sweep_period > 0 else 0.0
    x = y = z = 0.0
    if translate_cm and sweep_period > 0:
        w = 2.0 * math.pi / sweep_period
        x = translate_cm * math.sin(w * t)
        y = 0.6 * translate_cm * math.sin(1.3 * w * t + 1.0)
        z = 0.8 * translate_cm * math.sin(0.7 * w * t + 2.0)
    return (x, y, z, yaw + sweep, pitch, 0.0)


def send_schedule(index: int, hz: float, jitter_s: float, rng: random.Random, previous: float) -> float:
    """Send time (seconds after the start) of packet ``index``: sampled on the regular clock,
    delivered ``jitter_s`` late +- ``jitter_s``, never before the previous packet."""
    nominal = index / hz
    if jitter_s <= 0:
        return nominal
    return max(nominal + jitter_s + rng.uniform(-jitter_s, jitter_s), previous + 5e-5)


def run(host: str, port: int, hz: float, seconds: float, yaw: float, pitch: float,
        sweep_deg: float, sweep_period: float, jitter_ms: float = 0.0, translate_cm: float = 0.0,
        meta: dict | None = None, seed: int = 1) -> int:
    interval = 1.0 / hz
    jitter_s = jitter_ms / 1000.0
    rng = random.Random(seed)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sent = skipped = 0
    late: list[float] = []
    start_unix = time.time()
    start = time.monotonic()
    index = 0
    send_at = send_schedule(0, hz, jitter_s, rng, 0.0)
    try:
        while True:
            now = time.monotonic() - start
            if seconds > 0 and now >= seconds:
                break
            wait = send_at - now
            if wait > 0.0007:
                time.sleep(wait - 0.0005)  # the last 0.5 ms spins: sleep granularity
                continue
            while time.monotonic() - start < send_at:
                pass
            actual = time.monotonic() - start
            if actual - send_at > 2.0 * interval:  # fell behind (suspend): resynchronise, no burst
                skip = int((actual - send_at) / interval)
                index += skip
                skipped += skip
                send_at = send_schedule(index, hz, jitter_s, rng, actual)
                continue
            sock.sendto(pack_opentrack_packet(*pose_at(index * interval, yaw, pitch, sweep_deg,
                                                       sweep_period, translate_cm)), (host, port))
            late.append(actual - send_at)
            sent += 1
            index += 1
            send_at = send_schedule(index, hz, jitter_s, rng, send_at)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
    if meta is not None:
        lateness = sorted(late) or [0.0]
        meta.update({
            "start_unix_s": start_unix, "hz": hz, "jitter_ms": jitter_ms, "yaw_deg": yaw, "pitch_deg": pitch,
            "sweep_deg": sweep_deg, "sweep_period_s": sweep_period, "translate_cm": translate_cm,
            "sent": sent, "skipped": skipped,
            "send_late_ms_p50": 1000.0 * lateness[len(lateness) // 2],
            "send_late_ms_p99": 1000.0 * lateness[min(len(lateness) - 1, int(0.99 * len(lateness)))],
            "send_late_ms_max": 1000.0 * lateness[-1],
        })
    return sent


def _raise_interrupt(*_: object) -> None:
    raise KeyboardInterrupt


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
    parser.add_argument("--jitter-ms", type=float, default=0.0,
                        help="delivery delay jitter: each packet is sent J ms late +- J ms (default 0)")
    parser.add_argument("--translate-cm", type=float, default=0.0,
                        help="amplitude of small x/y/z head translation sinusoids (default 0)")
    parser.add_argument("--meta", type=Path, help="write the feed definition and timing as JSON on exit")
    parser.add_argument("--allow-opentrack-port", action="store_true",
                        help=f"permit port {OPENTRACK_PORT} (a real OpenTrack may be listening there)")
    args = parser.parse_args(argv)
    if args.port == OPENTRACK_PORT and not args.allow_opentrack_port:
        parser.error(f"port {OPENTRACK_PORT} is OpenTrack's default; use another or --allow-opentrack-port")
    if args.hz <= 0:
        parser.error("--hz must be > 0")
    meta: dict = {}
    # SIGTERM (the bench stops the feed with kill) ends the run like Ctrl-C, so the metadata is written.
    signal.signal(signal.SIGTERM, _raise_interrupt)
    sent = run(args.host, args.port, args.hz, args.seconds, args.yaw, args.pitch,
               args.sweep_deg, args.sweep_period, args.jitter_ms, args.translate_cm, meta)
    if args.meta:
        args.meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print(f"[opentrack-feed] sent {sent} packets to {args.host}:{args.port} at {args.hz:g} Hz")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
