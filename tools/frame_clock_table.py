#!/usr/bin/env python3
"""Game-clock rate and drawn-motion error per ``--pacing-trace`` CSV (spec 0038, lane L8).

    python3 tools/frame_clock_table.py <trace.csv>... [--markdown] [--json out.json]

Columns:

``sim rate``      simulated seconds per real second: physics ticks x tick period over the summed
                  wall-clock frame intervals (``sim_ms`` / ``frame_ms``). Real time is ``1.0000``;
                  the tick quantisation at the two window ends limits it to +-1 tick per window
                  (+-0.03 % over 15 s).
``engine rate``   the same for the engine frame clock (Godot's process delta, trace column
                  ``engine_ms``, added in L8); ``-`` for older traces.
``drawn rate``    the drawn pose's advance (``shown_ms``) over wall time.
``motion-engine`` RMS of ``shown_ms`` - ``engine_ms``: does the drawn motion follow the engine clock?
``held``          ``pacing_report.py`` "judder vs refresh" (RMS of ``shown_ms`` - refresh period) for
                  VSync runs that hold the refresh rate; ``-`` otherwise.
``on-screen``     ``pacing_modes_table.py`` on-screen judder (fixed-refresh model) and off-modal share.
``smooth``        share of frames with Godot's delta smoothing on (trace column ``smoothing``).
``quantised``     share of frames whose engine delta is a whole multiple of the most common one (to 2 us):
                  the frames Godot's smoother actually advanced by its estimated period.
``clock sw``      smoothing on/off changes of the frame-clock policy in the run's ``.log`` next to the CSV
                  (``[display] frame clock``; overrides not counted), when that log exists.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pacing_modes_table as pmt  # noqa: E402
import pacing_report as pr  # noqa: E402


def rate(numerator: np.ndarray, wall: np.ndarray) -> float:
    total = float(np.nansum(wall))
    return float(np.nansum(numerator)) / total if total > 0 else math.nan


def quantised_share(engine: np.ndarray) -> float:
    e = engine[np.isfinite(engine) & (engine > 0)]
    if e.size == 0:
        return math.nan
    values, counts = np.unique(np.round(e, 3), return_counts=True)
    period = float(values[np.argmax(counts)])
    k = np.rint(e / period)
    return float(np.mean((k >= 1) & (np.abs(e - k * period) < 0.002)))


def clock_switches(csv_path: Path) -> int | None:
    log = csv_path.with_suffix(".log")
    if not log.exists():
        return None
    count = 0
    state = "off"  # the policy starts with smoothing off
    with log.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            # Policy state changes only (not --frame-delta-smoothing overrides, not repeated states).
            if not line.startswith("[display] frame clock smoothing=") or " reason=" not in line:
                continue
            new = line.split("smoothing=", 1)[1].split()[0]
            if new != state:
                count += 1
                state = new
    return count


def row(path: Path) -> dict:
    trace = pr.load_trace(path)
    r = pr.analyse(trace, None, 0.10, 1.0)
    frame = trace["frame_ms"]
    hz = float(trace.meta.get("refresh_hz") or 160.0)
    engine = trace["engine_ms"] if "engine_ms" in trace else None
    held = r.get("refresh_judder") or {}
    return {
        "name": path.stem,
        "vsync": trace.meta.get("vsync"),
        "max_fps": trace.meta.get("max_fps"),
        "window_mode": trace.meta.get("window_mode", "Windowed"),
        "fps": r["fps"],
        "seconds": r["seconds"],
        "sim_rate": rate(trace["sim_ms"], frame),
        "engine_rate": rate(engine, frame) if engine is not None else math.nan,
        "drawn_rate": rate(trace["shown_ms"], frame),
        "motion_vs_engine_ms": pr.rms(trace["shown_ms"] - engine) if engine is not None else math.nan,
        "held_rms_ms": held.get("rms_ms", math.nan),
        "onscreen_judder_ms": pmt.onscreen_judder_rms(trace["t_ms"], trace["shown_ms"], hz),
        "off_modal_pct": 100 * r["display_model"]["off_modal_share"],
        "judder_vrr_ms": r["judder_rms_ms"],
        "smoothing_share": float(np.nanmean(trace["smoothing"])) if "smoothing" in trace else math.nan,
        "quantised_share": quantised_share(engine) if engine is not None else math.nan,
        "clock_switches": clock_switches(path),
    }


def fmt(v: float | None, digits: int) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "-"
    return f"{v:.{digits}f}"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("traces", nargs="+", type=Path)
    parser.add_argument("--markdown", action="store_true")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    rows = [row(p) for p in args.traces]
    head = ["run", "vsync", "cap", "mode", "fps", "sim rate", "engine rate", "drawn rate", "motion-engine",
            "held", "on-screen", "off-modal %", "judder VRR", "smooth", "quantised", "clock sw"]
    table = []
    for x in rows:
        table.append([x["name"], x["vsync"], x["max_fps"], str(x["window_mode"]).replace("Fullscreen", "FS"),
                      fmt(x["fps"], 1), fmt(x["sim_rate"], 4), fmt(x["engine_rate"], 4), fmt(x["drawn_rate"], 4),
                      fmt(x["motion_vs_engine_ms"], 3), fmt(x["held_rms_ms"], 3), fmt(x["onscreen_judder_ms"], 2),
                      fmt(x["off_modal_pct"], 1), fmt(x["judder_vrr_ms"], 2), fmt(x["smoothing_share"], 2),
                      fmt(x["quantised_share"], 2),
                      "-" if x["clock_switches"] is None else str(x["clock_switches"])])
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
