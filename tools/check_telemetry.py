#!/usr/bin/env python3
"""Enforce streaming telemetry budgets from a game log.

The game prints one `[telemetry] {json}` line per second with `--telemetry`.
CI runs the takeoff smoke test with telemetry and this checker fails on a
regression in resident memory, hitch count or worst frame time. The budgets are
deliberately generous so a slow CI runner does not flap; resident-memory limits
are the hard part.

The `structures` profile isolates world structures (spec 0009): resident
geometry instances/triangles, queue drain and streaming cost.

Both profiles also enforce the runtime GC pause budget: worst `gcPauseMs`
sample and pause time per minute of flight, with a second above the hitch peg
counted as a frame hitch. Pauses are global, not a structures regression, but
the game-wide allocations that cause them are audited here (spec 0009 item 8).

    python3 tools/check_telemetry.py /tmp/telemetry.log
    python3 tools/check_telemetry.py /tmp/structures.log --budget structures
    python3 tools/check_telemetry.py /tmp/structures.log --budget structures --agl 150
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _print_checks(checks: list[tuple[str, float, float]], failures: list[str]) -> None:
    for name, value, budget in checks:
        status = "ok" if value <= budget else "FAIL"
        print(f"{status:4} {name:14} {value:9.1f} / {budget:9.1f}")
        if value > budget:
            failures.append(name)


def _print_min_checks(checks: list[tuple[str, float, float]],
                      failures: list[str]) -> None:
    for name, value, floor in checks:
        status = "ok" if value >= floor else "FAIL"
        print(f"{status:4} {name:14} {value:9.1f} / {floor:9.1f}")
        if value < floor:
            failures.append(name)


def _check_gc(args: argparse.Namespace, samples: list[dict],
              failures: list[str]) -> int:
    """Runtime GC pause budget, shared by both profiles (spec 0009 item 8).

    ``gcPauseMs`` is the pause time inside one 1 s sample, so the worst sample is
    the worst single stall and the sum scaled to 60 s is the per-minute cost. A
    sample above the hitch peg counts as a hitch even though the frame-level hitch
    counter cannot see a pause split across frames.
    """
    pauses = [float(sample.get("gcPauseMs", 0.0) or 0.0) for sample in samples]
    worst = max(pauses) if pauses else 0.0
    minutes = max(len(samples), 1) / 60.0
    per_minute = sum(pauses) / minutes
    _print_checks(
        [
            ("gcPauseWorstMs", worst, args.max_gc_worst_ms),
            ("gcPausePerMinMs", per_minute, args.max_gc_total_per_min_ms),
        ],
        failures,
    )
    gc_hitches = sum(1 for pause in pauses if pause > args.gc_hitch_ms)
    if gc_hitches > 0:
        print(f"note: {gc_hitches} second(s) with gcPauseMs > {args.gc_hitch_ms:g} "
              "counted as hitches")
    return gc_hitches


def _check_takeoff(args: argparse.Namespace, samples: list[dict]) -> list[str]:
    max_hitches = max(int(sample.get("hitches", 0)) for sample in samples)
    max_worst = max(float(sample.get("worstFrameMs", 0.0)) for sample in samples)
    max_focus = max(float(sample.get("focusWorstMs", 0.0)) for sample in samples)
    max_detail_mb = max(float(sample.get("detailMb", 0.0)) for sample in samples)
    max_detail_tiles = max(int(sample.get("detailTiles", 0)) for sample in samples)
    max_patches = max(int(sample.get("patches", 0)) for sample in samples)
    max_patch_mb = max(float(sample.get("patchMb", 0.0)) for sample in samples)
    max_osm_mb = max(float(sample.get("osmMb", 0.0)) for sample in samples)
    max_osm_tiles = max(int(sample.get("osmTiles", 0)) for sample in samples)
    max_total_mb = max(float(sample.get("totalMb", 0.0)) for sample in samples)

    failures: list[str] = []
    gc_hitches = _check_gc(args, samples, failures)
    _print_checks(
        [
            ("hitches", max_hitches + gc_hitches, args.max_hitches),
            ("worstFrameMs", max_worst, args.max_worst_frame_ms),
            ("focusWorstMs", max_focus, args.max_focus_ms),
            ("detailTiles", max_detail_tiles, args.max_detail_tiles),
            ("detailMb", max_detail_mb, args.max_detail_mb),
            ("patches", max_patches, args.max_patches),
            ("patchMb", max_patch_mb, args.max_patch_mb),
            ("osmTiles", max_osm_tiles, args.max_osm_tiles),
            ("osmMb", max_osm_mb, args.max_osm_mb),
            ("totalMb", max_total_mb, args.max_total_mb),
        ],
        failures,
    )
    return failures


def _check_structures(args: argparse.Namespace, samples: list[dict],
                      last: dict) -> list[str]:
    max_hitches = max(int(sample.get("hitches", 0)) for sample in samples)
    max_worst = max(float(sample.get("structCommitWorstMs", 0.0)) for sample in samples)
    max_geoms = max(int(sample.get("structGeoms", 0)) for sample in samples)
    max_tris = max(int(sample.get("structTris", 0)) for sample in samples)
    max_cells = max(int(sample.get("structCells", 0)) for sample in samples)
    avg_ms = float(last.get("structCommitAvgMs", 0.0))
    pending = int(last.get("structPending", 0))

    failures: list[str] = []
    gc_hitches = _check_gc(args, samples, failures)
    _print_checks(
        [
            ("hitches", max_hitches + gc_hitches, args.max_hitches),
            ("structCommitWorstMs", max_worst, args.max_struct_worst_ms),
            ("structCommitAvgMs", avg_ms, args.max_struct_avg_ms),
            ("structPending", pending, 0),
            ("structGeoms", max_geoms, args.max_struct_geoms),
            ("structTris", max_tris, args.max_struct_tris),
        ],
        failures,
    )
    if max_cells <= 0:
        print("FAIL no structures loaded")
        failures.append("structures")

    # A scripted structures flight must actually fly at the requested height, not
    # whatever the autopilot chose (spec 0010 P12). The tolerance covers terrain
    # smoothing; 80 % of samples must stay inside it.
    if args.agl is not None:
        within = sum(
            1 for sample in samples
            if abs(float(sample.get("agl", float("inf"))) - args.agl)
            <= args.agl_tolerance
        )
        percent = 100.0 * within / len(samples)
        _print_min_checks(
            [("aglWithin%", percent, 100.0 * args.agl_min_fraction)], failures)
    return failures


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--budget", choices=("takeoff", "structures"), default="takeoff")
    parser.add_argument("--min-samples", type=int, default=5)
    parser.add_argument("--max-hitches", type=int, default=None)
    parser.add_argument("--max-worst-frame-ms", type=float, default=350.0)
    parser.add_argument("--max-focus-ms", type=float, default=250.0)
    parser.add_argument("--max-detail-tiles", type=int, default=16)
    parser.add_argument("--max-detail-mb", type=float, default=160.0)
    parser.add_argument("--max-patches", type=int, default=3)
    parser.add_argument("--max-patch-mb", type=float, default=400.0)
    parser.add_argument("--max-osm-tiles", type=int, default=9)
    parser.add_argument("--max-osm-mb", type=float, default=64.0)
    parser.add_argument("--max-total-mb", type=float, default=600.0)
    parser.add_argument("--max-struct-worst-ms", type=float, default=4.0)
    # Mean over frames that ran structure work: the streamer targets 1.5 ms per work
    # frame and may overshoot by one 32-record chunk, so 1.5 itself would flap.
    parser.add_argument("--max-struct-avg-ms", type=float, default=1.8)
    parser.add_argument("--max-struct-geoms", type=int, default=900)
    parser.add_argument("--max-struct-tris", type=int, default=6_000_000)
    # Runtime GC pauses (spec 0009 remaining work 8), checked by both profiles. The
    # worst single second and the cost per minute of flight are separate: one long
    # stall and many small ones are both regressions. A second above the hitch peg
    # is added to the hitch count because frame hitches miss pauses split across
    # frames. The worst-second budget is the measured 17.8 ms (a rare background
    # pause in the no-structures run) + 25 %; steady streaming is 2.7 ms and the
    # four-path gate 11.3 ms at its teleport bursts. An 8 ms cap was not achievable.
    parser.add_argument("--max-gc-worst-ms", type=float, default=22.0)
    parser.add_argument("--max-gc-total-per-min-ms", type=float, default=20.0)
    parser.add_argument("--gc-hitch-ms", type=float, default=50.0)
    # Scripted fixed-altitude flight (spec 0010 P12): with --agl, the structures
    # profile requires 80 % of samples within +/-25 m of the requested AGL.
    parser.add_argument("--agl", type=float, default=None,
                        help="requested AGL of a --structures-test run; enables the check")
    parser.add_argument("--agl-tolerance", type=float, default=25.0)
    parser.add_argument("--agl-min-fraction", type=float, default=0.8)
    args = parser.parse_args(argv)

    # The default takeoff budget is deliberately generous (6); structures must
    # be hitch-free. An explicit --max-hitches overrides either profile.
    if args.max_hitches is None:
        args.max_hitches = 6 if args.budget == "takeoff" else 0

    samples = []
    if args.log.exists():
        for line in args.log.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.startswith("[telemetry] "):
                continue
            try:
                samples.append(json.loads(line[len("[telemetry] "):]))
            except json.JSONDecodeError:
                continue

    if len(samples) < args.min_samples:
        print(f"FAIL: only {len(samples)} telemetry samples "
              f"(need {args.min_samples})")
        return 1

    last = samples[-1]
    if args.budget == "structures":
        failures = _check_structures(args, samples, last)
    else:
        failures = _check_takeoff(args, samples)

    print(f"Samples: {len(samples)}, last: tick={last.get('tick')} "
          f"fps={last.get('fps')} agl={last.get('agl')} m, "
          f"resident={last.get('totalMb')} MB")
    if failures:
        print("FAIL: " + ", ".join(failures))
        return 1
    print("Telemetry budgets: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
