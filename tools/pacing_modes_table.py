#!/usr/bin/env python3
"""One row per ``--pacing-trace`` CSV for the VSync / frame-cap / fullscreen comparison (spec 0038, L4).

    python3 tools/pacing_modes_table.py <trace.csv>... [--markdown] [--json out.json]

Columns: frame rate, frame-interval p50/p95/p99 (the cap limiter's own spread shows up here), the modelled
on-screen cadence of ``pacing_report.py`` (share of displayed frames per number of refreshes, share off the
modal duration, frames never shown), the CPU-side share within +-1 refresh multiple of the median (it
cannot fail with VSync on, kept for the acceptance wording) and the share of frames within +-1 ms of the
median interval. ``judder fixed`` is the RMS of (time the drawn pose advanced - time it stays on screen)
under the fixed-refresh model; with variable refresh the on-screen time is the frame interval, so there the
``judder VRR`` column (``pacing_report.py``'s judder RMS), the interval spread and the last share replace the
modelled cadence, which assumes a fixed refresh.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pacing_report as pr  # noqa: E402


def onscreen_judder_rms(t_ms: np.ndarray, shown_ms: np.ndarray, refresh_hz: float, phases: int = 16) -> float:
    """RMS of (simulated time the drawn pose advanced) - (time it stays on screen), fixed refresh model.

    Each refresh shows the newest finished frame (``pacing_report.display_model``); between two
    consecutive displayed frames the pose advances by the summed ``shown_ms`` of the frames in
    between (dropped frames still move the aircraft) while the screen shows the older pose for
    ``refreshes x refresh_ms``. Averaged (in the mean square) over ``phases`` vblank phases.
    With variable refresh the on-screen time is the frame interval, so the number to read there is
    the plain ``judder`` RMS of ``pacing_report.py``.
    """
    refresh_ms = 1000.0 / refresh_hz
    motion = np.cumsum(shown_ms)
    total, count = 0.0, 0
    for p in range(phases):
        k = np.ceil((t_ms + p * refresh_ms / phases) / refresh_ms).astype(np.int64)
        # the displayed frame of every refresh bucket is the last one that finished in it
        last = np.flatnonzero(np.diff(k, append=k[-1] + 1) > 0)
        if last.size < 3:
            continue
        err = (np.diff(motion[last]) - np.diff(k[last]) * refresh_ms)
        total += float(np.sum(err * err))
        count += err.size
    return float(np.sqrt(total / count)) if count else float("nan")


def row(path: Path) -> dict:
    trace = pr.load_trace(path)
    r = pr.analyse(trace, None, 0.10, 1.0)
    frame = trace["frame_ms"]
    p50 = r["p50_ms"]
    shown = r["display_model"]["displayed"]
    cadence = " ".join(f"{k}x:{100 * v:.0f}%" for k, v in shown.items() if v >= 0.005) or "-"
    return {
        "name": path.stem,
        "vsync": trace.meta.get("vsync"),
        "max_fps": trace.meta.get("max_fps"),
        "window_mode": trace.meta.get("window_mode", "Windowed"),
        "size": trace.meta.get("render_size") or trace.meta.get("size"),
        "refresh_hz": trace.meta.get("refresh_hz"),
        "fps": r["fps"],
        "p50": p50,
        "p95": r["p95_ms"],
        "p99": r["p99_ms"],
        "max": r["max_ms"],
        "cadence": cadence,
        "modal": r["display_model"]["modal"],
        "off_modal_pct": 100 * r["display_model"]["off_modal_share"],
        "never_shown_pct": 100 * r["display_model"]["never_shown_share"],
        "within1_multiple_pct": 100 * r["refresh"]["within_1_multiple"],
        "within_1ms_pct": 100 * float(np.mean(np.abs(frame - p50) <= 1.0)),
        "onscreen_judder_ms": onscreen_judder_rms(
            trace["t_ms"], trace["shown_ms"], float(trace.meta.get("refresh_hz") or 160.0)),
        "judder_vrr_ms": r["judder_rms_ms"],
        "interval_std_ms": float(np.std(frame)),
        "gpu_p50": r["gpu_p50_ms"],
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("traces", nargs="+", type=Path)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    rows = [row(p) for p in args.traces]
    head = ["run", "vsync", "cap", "mode", "fps", "p50", "p95", "p99", "std", "on-screen cadence (refreshes per frame)",
            "off-modal %", "never shown %", "±1 mult %", "±1 ms %", "judder fixed", "judder VRR"]
    table = []
    for x in rows:
        table.append([x["name"], x["vsync"], x["max_fps"], x["window_mode"].replace("Fullscreen", "FS"),
                      f"{x['fps']:.1f}", f"{x['p50']:.2f}", f"{x['p95']:.2f}", f"{x['p99']:.2f}",
                      f"{x['interval_std_ms']:.2f}", x["cadence"], f"{x['off_modal_pct']:.1f}",
                      f"{x['never_shown_pct']:.1f}", f"{x['within1_multiple_pct']:.1f}", f"{x['within_1ms_pct']:.1f}",
                      f"{x['onscreen_judder_ms']:.2f}", f"{x['judder_vrr_ms']:.2f}"])
    if args.markdown:
        print("| " + " | ".join(head) + " |")
        print("|" + "|".join("---" for _ in head) + "|")
        for t in table:
            print("| " + " | ".join(str(c) for c in t) + " |")
    else:
        widths = [max(len(str(c)) for c in col) for col in zip(head, *table)]
        print("  ".join(h.ljust(w) for h, w in zip(head, widths)))
        for t in table:
            print("  ".join(str(c).ljust(w) for c, w in zip(t, widths)))
    if args.json:
        args.json.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
