#!/usr/bin/env python3
"""Frame-pacing metrics for ``--pacing-trace`` CSVs (spec 0038).

Each CSV row is one presented frame (see ``game/scripts/World/PacingTraceModel.cs``):
``frame_ms`` is the wall-clock interval between two ends of Godot's idle pass, ``ticks``
the physics steps run in that interval and ``shown_ms`` the simulated time the drawn
aircraft pose advanced (displacement along the velocity divided by the speed).

Per trace:

``p50/p95/p99/max``  frame-interval percentiles (nearest rank, as ``[globe-profile]``).
``spike``            p95 - p50, and the share of frames longer than 1.5 x the median.
``spike frames``     frames longer than median + max(1 ms, 10 % of the median); their
                     dominant period (median gap, spectral peak, autocorrelation) and, for every
                     other column, the mean in spike frames and in the one and two frames
                     before a spike versus normal frames (attribution: work requested in
                     frame k is often paid one or two frames later).
``judder``           RMS and p99 of shown_ms - frame_ms (motion shown per frame versus real
                     time per frame); also for sim_ms and the camera. frame_ms is CPU-side (end
                     of the idle pass), not the display cadence. ``judder vs refresh``: for VSync
                     runs that hold the refresh rate every frame is on screen for one refresh, so
                     shown_ms is scored against the refresh period itself (spec 0038 L1).
``ticks``            how often 0/1/2/3/... physics steps ran per frame.
``view motion``      for a turning view (head tracking): per-frame yaw step error against the
                     smoothed rate, and the share of frames that repeat the previous head pose.
``head sweep``       for a sinusoidal head-tracking sweep (``tools/opentrack_feed.py``; spec 0038 L7): the
                     per-frame yaw step against the step of the smooth sinusoid fitted to the same
                     trace (RMS error in degrees and as a share of the ideal step, the share of
                     moving frames whose view did not move at all), the same against the held refresh
                     for VSync runs that hold it, and, with the feed's metadata (``<trace>.feed.json``
                     or ``--feed-meta``), the phase lag and gain of the drawn yaw against the fed signal.
``refresh``          frame intervals in multiples of the display refresh: histogram, the
                     share at the median multiple and within +-1 multiple of it; and a
                     modelled on-screen cadence (each refresh shows the newest finished
                     frame): displayed intervals in refreshes and frames never shown.
                     Printed for VSync runs (or with --refresh-hz).

    python3 tools/pacing_report.py <trace.csv>... [--refresh-hz 160] [--json out.json]
    python3 tools/pacing_report.py --compare a.csv b.csv
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

SKIP_ATTRIBUTION = {"frame", "t_ms", "frame_ms", "origin_epoch", "view_yaw_deg", "view_pitch_deg",
                    "speed_mps", "shown_ms", "shown_cam_ms", "sim_ms", "felt_marker"}
STREAM_COLUMNS = ("st_terrain_ms", "st_far_ms", "st_struct_ms", "st_osm_ms", "st_forest_ms",
                  "st_water_ms", "st_aircraft_ms")
KEY_ATTRIBUTION = ("subviewports", "draw_calls", "ticks", "physics_ms", "phys_sim_ms", "phys_ai_ms",
                   "phys_vis_ms", "process_ms", "other_ms", "cpu_wait_ms", "cpu_queue_ms", "gpu_ms", "render_cpu_ms",
                   "render_setup_ms", "stream_ms", "obs_loads", "obs_load_ms", "gc0", "gc1",
                   "gc_pause_ms", "jit_ms", "jit_methods", "alloc_kb", "alloc_total_kb", "ht_packets")
HITCH_CAUSES = ("gc", "jit", "obstacle", "streaming", "physics", "gpu", "cpu_queue", "unattributed")


class Trace:
    def __init__(self, path: Path, meta: dict, columns: dict[str, np.ndarray]):
        self.path = path
        self.meta = meta
        self.columns = columns

    @property
    def name(self) -> str:
        return self.path.stem

    def __getitem__(self, key: str) -> np.ndarray:
        return self.columns[key]

    def __contains__(self, key: str) -> bool:
        return key in self.columns


def load_trace(path: Path) -> Trace:
    meta: dict = {}
    header: list[str] | None = None
    rows: list[list[float]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                try:
                    meta = json.loads(line[1:].strip())
                except json.JSONDecodeError:
                    meta = {}
                continue
            if header is None:
                header = line.split(",")
                continue
            rows.append([float(v) if v not in ("", "nan") else math.nan for v in line.split(",")])
    if header is None:
        raise ValueError(f"{path}: no CSV header")
    data = np.array(rows, dtype=np.float64).reshape(len(rows), len(header))
    columns = {name: data[:, i] for i, name in enumerate(header)}
    stream = [columns[c] for c in STREAM_COLUMNS if c in columns]
    if stream:
        columns["stream_ms"] = np.sum(stream, axis=0)
    return Trace(path, meta, columns)


def pct(values: np.ndarray, p: float) -> float:
    """Nearest-rank percentile (values[ceil(n p) - 1] of the sorted array)."""
    v = np.sort(values[np.isfinite(values)])
    if v.size == 0:
        return math.nan
    return float(v[max(0, min(v.size - 1, math.ceil(v.size * p) - 1))])


def rms(values: np.ndarray) -> float:
    v = values[np.isfinite(values)]
    return float(np.sqrt(np.mean(v * v))) if v.size else math.nan


def refresh_judder(shown_ms: np.ndarray, frame_ms: np.ndarray, refresh_hz: float, vsync_on: bool) -> dict:
    """Judder against the display itself, for VSync runs that hold the refresh rate.

    At one frame per refresh every frame is on screen for exactly one refresh period, so the
    motion it should show is that period, whatever the CPU-side frame_ms says. Frames more than
    half a period off (a missed refresh) are counted, not scored. Empty when VSync is off or the
    frame rate is more than 1 % from the refresh rate.
    """
    seconds = float(np.nansum(frame_ms)) / 1000.0
    if not vsync_on or seconds <= 0 or refresh_hz <= 0 \
            or abs(frame_ms.size / seconds - refresh_hz) > 0.01 * refresh_hz:
        return {}
    period = 1000.0 / refresh_hz
    err = shown_ms - period
    finite = np.isfinite(err)
    missed = finite & (np.abs(err) > 0.5 * period)
    scored = err[finite & ~missed]
    return {"refresh_hz": refresh_hz, "rms_ms": rms(scored), "p99_ms": pct(np.abs(scored), 0.99),
            "missed_share": float(np.mean(missed[finite])) if finite.any() else math.nan}


def spike_mask(frame_ms: np.ndarray, rel_excess: float, min_excess_ms: float) -> tuple[np.ndarray, float]:
    median = pct(frame_ms, 0.5)
    threshold = median + max(min_excess_ms, rel_excess * median)
    return frame_ms > threshold, threshold


def periodicity(t_ms: np.ndarray, frame_ms: np.ndarray, spikes: np.ndarray,
                max_lag_ms: float = 1000.0, grid_ms: float = 0.5,
                window_start_unix_ms: float | None = None) -> dict:
    """Dominant period of the spike train: median gap and autocorrelation peak.

    With the window's wall-clock start, also the circular mean of the spikes' phase within
    the wall-clock second and its concentration R (0 random .. 1 locked): spikes locked to
    the system clock in separate runs come from outside the game process.
    """
    out: dict = {"spikes": int(spikes.sum())}
    times = t_ms[spikes]
    if window_start_unix_ms and times.size >= 3:
        angle = 2.0 * math.pi * (((window_start_unix_ms + times) % 1000.0) / 1000.0)
        c, s = float(np.mean(np.cos(angle))), float(np.mean(np.sin(angle)))
        out["wall_phase_ms"] = (math.atan2(s, c) / (2.0 * math.pi) * 1000.0) % 1000.0
        out["wall_phase_r"] = math.hypot(c, s)
    if times.size >= 3:
        gaps = np.diff(times)
        out["gap_median_ms"] = float(np.median(gaps))
        out["gap_p25_ms"] = float(np.percentile(gaps, 25))
        out["gap_p75_ms"] = float(np.percentile(gaps, 75))
        out["gap_hz"] = 1000.0 / out["gap_median_ms"] if out["gap_median_ms"] > 0 else math.nan
    if times.size < 4 or t_ms.size < 8:
        return out
    # Impulse train on a uniform grid, one pulse per spike frame spread over its duration;
    # autocorrelation peak beyond two median frames is the dominant period.
    start = float(t_ms[0] - frame_ms[0])
    n = int(math.ceil((float(t_ms[-1]) - start) / grid_ms)) + 1
    series = np.zeros(n)
    for t, f in zip(times, frame_ms[spikes]):
        a = int((t - f - start) / grid_ms)
        b = max(a + 1, int((t - start) / grid_ms))
        series[max(0, a):min(n, b)] = 1.0
    series -= series.mean()
    size = 1 << int(math.ceil(math.log2(2 * n)))
    spectrum = np.fft.rfft(series, size)
    # Spectral peak of the spike train (the pulses span a frame, so harmonics are damped).
    freqs = np.fft.rfftfreq(size, d=grid_ms / 1000.0)
    median_frame = pct(frame_ms, 0.5)
    band = (freqs >= 0.5) & (freqs <= min(60.0, 500.0 / median_frame))
    if band.any():
        power = np.abs(spectrum[band]) ** 2
        k = int(np.argmax(power))
        out["spectral_hz"] = float(freqs[band][k])
        out["spectral_period_ms"] = 1000.0 / out["spectral_hz"]
    # Autocorrelation: first local maximum at least half the highest one, beyond two frames
    # (beats between the spike source and the frame rate make later multiples stronger).
    acf = np.fft.irfft(spectrum * np.conj(spectrum), size)[:n]
    if acf[0] <= 0:
        return out
    acf /= acf[0]
    lo = int(2.0 * median_frame / grid_ms)
    hi = min(n - 1, int(max_lag_ms / grid_ms))
    if hi <= lo + 2:
        return out
    window = acf[lo:hi]
    peak = float(window.max())
    idx = int(np.argmax(window))
    for i in range(1, window.size - 1):
        if window[i] >= window[i - 1] and window[i] >= window[i + 1] and window[i] >= 0.5 * peak:
            idx = i
            break
    lag = (lo + idx) * grid_ms
    out["acf_period_ms"] = lag
    out["acf_hz"] = 1000.0 / lag
    out["acf_peak"] = float(window[idx])
    return out


def rolling_median_1s(t_ms: np.ndarray, values: np.ndarray, half_window_ms: float = 500.0) -> np.ndarray:
    """Centred 1-second rolling median over ``[t_ms[i] - 500, t_ms[i] + 500]``."""
    n = values.size
    out = np.full(n, math.nan, dtype=np.float64)
    if n == 0:
        return out
    lo = hi = 0
    for i in range(n):
        ti = t_ms[i]
        if not math.isfinite(ti):
            continue
        while lo < i and (not math.isfinite(t_ms[lo]) or t_ms[lo] < ti - half_window_ms):
            lo += 1
        while hi + 1 < n and (not math.isfinite(t_ms[hi + 1]) or t_ms[hi + 1] <= ti + half_window_ms):
            hi += 1
        w = values[lo:hi + 1]
        finite = w[np.isfinite(w)]
        if finite.size:
            out[i] = float(np.median(finite))
    return out


def _detect_bursts(hitch_t: np.ndarray, window_ms: float = 100.0, min_count: int = 3) -> tuple[int, int, int]:
    """Count bursts (>= 3 hitches within 100 ms) and the size of the largest burst."""
    m = hitch_t.size
    if m < min_count:
        return 0, 0, 0
    in_burst = np.zeros(m, dtype=bool)
    lo = 0
    for hi in range(m):
        while hitch_t[hi] - hitch_t[lo] > window_ms:
            lo += 1
        if hi - lo + 1 >= min_count:
            in_burst[lo:hi + 1] = True
    bursts = 0
    max_burst = 0
    burst_hitches = int(in_burst.sum())
    i = 0
    while i < m:
        if not in_burst[i]:
            i += 1
            continue
        j = i + 1
        while j < m and in_burst[j] and (hitch_t[j] - hitch_t[j - 1]) <= window_ms:
            j += 1
        size = j - i
        bursts += 1
        if size > max_burst:
            max_burst = size
        i = j
    return bursts, max_burst, burst_hitches


def hitch_analysis(trace: Trace) -> dict:
    """Variable-refresh stutter metric and single-row hitch attribution (spec 0042)."""
    t_ms = trace["t_ms"]
    frame = trace["frame_ms"]
    n = frame.size
    seconds = float(np.nansum(frame)) / 1000.0 if n else 0.0

    def col(name: str) -> np.ndarray:
        return trace[name] if name in trace else np.zeros(n, dtype=np.float64)

    gc_pause = np.maximum(0.0, np.nan_to_num(col("gc_pause_ms"), nan=0.0))
    jit = np.maximum(0.0, np.nan_to_num(col("jit_ms"), nan=0.0))
    obs = np.maximum(0.0, np.nan_to_num(col("obs_load_ms"), nan=0.0))
    stream = np.maximum(0.0, np.nan_to_num(col("stream_ms"), nan=0.0))
    physics = np.maximum(0.0, np.nan_to_num(col("physics_ms"), nan=0.0))
    gpu = np.maximum(0.0, np.nan_to_num(col("gpu_ms"), nan=0.0))
    cpu_wait = np.nan_to_num(col("cpu_wait_ms"), nan=0.0)
    queue = np.maximum(0.0, np.nan_to_num(col("cpu_queue_ms"), nan=0.0))
    felt = np.maximum(0.0, np.nan_to_num(col("felt_marker"), nan=0.0))

    med_1s = rolling_median_1s(t_ms, frame)
    valid = np.isfinite(frame) & np.isfinite(med_1s)
    hitch_mask = valid & (frame >= 1.5 * med_1s) & (frame >= med_1s + 4.0)
    hitch_idx = np.flatnonzero(hitch_mask)
    bursts, max_burst, burst_hitches = _detect_bursts(t_ms[hitch_idx])

    causes = {
        c: {"count": 0, "count_share": 0.0, "excess_ms": 0.0, "excess_share": 0.0,
            "frame_ms": 0.0, "frame_share": 0.0, "max_ms": 0.0}
        for c in HITCH_CAUSES
    }
    row_cause: dict[int, str] = {}
    total_excess = 0.0
    total_hitch_frame = 0.0

    if hitch_idx.size > 0:
        phys_clean = np.maximum(0.0, physics - obs - gc_pause - jit)
        stream_med = rolling_median_1s(t_ms, stream)
        phys_med = rolling_median_1s(t_ms, phys_clean)
        gpu_med = rolling_median_1s(t_ms, gpu)

        for idx in hitch_idx:
            i = int(idx)
            fval = float(frame[i])
            excess = max(0.0, fval - float(med_1s[i]))
            candidates = (
                ("gc", float(gc_pause[i])),
                ("jit", float(jit[i])),
                ("obstacle", float(obs[i])),
                ("streaming", max(0.0, float(stream[i] - stream_med[i] - queue[i]))),
                ("physics", max(0.0, float(phys_clean[i] - phys_med[i] - queue[i]))),
                ("gpu", max(0.0, float(gpu[i] - gpu_med[i]))),
                ("cpu_queue", float(queue[i])),  # other programs held every core; also inside other timers
            )
            best_name = "unattributed"
            best_val = -1.0
            for cname, cval in candidates:
                if cval > best_val:
                    best_val = cval
                    best_name = cname
            if best_val < max(1.0, 0.25 * excess):
                best_name = "unattributed"

            row_cause[i] = best_name
            bucket = causes[best_name]
            bucket["count"] += 1
            bucket["excess_ms"] += excess
            bucket["frame_ms"] += fval
            if fval > bucket["max_ms"]:
                bucket["max_ms"] = fval
            total_excess += excess
            total_hitch_frame += fval

        for bucket in causes.values():
            bucket["count_share"] = bucket["count"] / float(hitch_idx.size)
            bucket["excess_share"] = bucket["excess_ms"] / total_excess if total_excess > 0 else 0.0
            bucket["frame_share"] = bucket["frame_ms"] / total_hitch_frame if total_hitch_frame > 0 else 0.0

    normal_mask = ~hitch_mask
    split_summary = {}
    for col_name in ("phys_sim_ms", "phys_ai_ms", "phys_vis_ms", "cpu_wait_ms"):
        vals = trace[col_name] if col_name in trace else np.zeros(n, dtype=np.float64)
        fin = vals[np.isfinite(vals)]
        norm_fin = vals[normal_mask & np.isfinite(vals)]
        hitch_fin = vals[hitch_mask & np.isfinite(vals)]
        split_summary[col_name] = {
            "present": col_name in trace,
            "p50_ms": pct(vals, 0.5),
            "p95_ms": pct(vals, 0.95),
            "max_ms": float(np.max(fin)) if fin.size else math.nan,
            "normal_mean_ms": float(np.mean(norm_fin)) if norm_fin.size else math.nan,
            "hitch_mean_ms": float(np.mean(hitch_fin)) if hitch_fin.size else math.nan,
        }

    felt_events = []
    for m in np.flatnonzero(felt > 0):
        mi = int(m)
        mt = float(t_ms[mi])
        best_hi: int | None = None
        best_score: tuple[float, float] | None = None
        for idx in hitch_idx:
            hi = int(idx)
            dt = float(t_ms[hi]) - mt
            if -1500.0 <= dt <= 200.0:
                excess = float(frame[hi] - med_1s[hi])
                score = (excess, -abs(dt))
                if best_score is None or score > best_score:
                    best_score = score
                    best_hi = hi
        matched = None
        if best_hi is not None:
            matched = {
                "frame": best_hi,
                "t_ms": float(t_ms[best_hi]),
                "dt_ms": float(t_ms[best_hi] - mt),
                "frame_ms": float(frame[best_hi]),
                "excess_ms": float(frame[best_hi] - med_1s[best_hi]),
                "cause": row_cause[best_hi],
                "gc_pause_ms": float(gc_pause[best_hi]),
                "jit_ms": float(jit[best_hi]),
                "obs_load_ms": float(obs[best_hi]),
                "physics_ms": float(physics[best_hi]),
                "gpu_ms": float(gpu[best_hi]),
                "cpu_wait_ms": float(cpu_wait[best_hi]),
            }
        felt_events.append({
            "frame": mi,
            "t_ms": mt,
            "count": int(round(float(felt[mi]))),
            "matched_hitch": matched,
        })

    return {
        "hitches": int(hitch_idx.size),
        "hitches_per_min": (hitch_idx.size / (seconds / 60.0)) if seconds > 0 else math.nan,
        "bursts": bursts,
        "burst_hitches": burst_hitches,
        "max_burst_hitches": max_burst,
        "total_excess_ms": total_excess,
        "total_hitch_frame_ms": total_hitch_frame,
        "causes": causes,
        "totals": {
            "jit_ms": float(np.sum(jit)),
            "jit_methods": int(np.nansum(col("jit_methods"))),
            "obs_loads": int(np.nansum(col("obs_loads"))),
            "obs_load_ms": float(np.sum(obs)),
            "felt_markers": int(sum(e["count"] for e in felt_events)),
        },
        "physics_split": split_summary,
        "felt_markers": felt_events,
    }


def refresh_histogram(frame_ms: np.ndarray, refresh_hz: float) -> dict:
    refresh_ms = 1000.0 / refresh_hz
    multiples = np.maximum(1, np.rint(frame_ms / refresh_ms)).astype(int)
    median_multiple = int(max(1, round(pct(frame_ms, 0.5) / refresh_ms)))
    hist = {}
    for m in range(1, 7):
        hist[str(m)] = float(np.mean(multiples == m))
    hist["7+"] = float(np.mean(multiples >= 7))
    return {
        "refresh_hz": refresh_hz,
        "median_multiple": median_multiple,
        "histogram": hist,
        "same_multiple": float(np.mean(multiples == median_multiple)),
        "within_1_multiple": float(np.mean(np.abs(multiples - median_multiple) <= 1)),
        "within_1_refresh_ms": float(np.mean(np.abs(frame_ms - pct(frame_ms, 0.5)) <= refresh_ms)),
    }


def display_model(t_ms: np.ndarray, refresh_hz: float, phases: int = 16) -> dict:
    """Modelled on-screen cadence: each refresh shows the newest finished frame.

    The trace times frames on the CPU; a compositor (or mailbox/FIFO swapchain) shows a frame
    at the first refresh after it is ready, and a frame overtaken before that refresh is never
    shown. Averaged over ``phases`` vblank phases. Shares of displayed intervals of 1, 2, 3...
    refreshes and of frames never shown: a 130 fps stream on 160 Hz shows ~1/4 of its frames
    for two refreshes (judder) even though no frame is late.
    """
    refresh_ms = 1000.0 / refresh_hz
    counts = np.zeros(8)
    dropped = 0
    frames = 0
    for p in range(phases):
        k = np.ceil((t_ms + p * refresh_ms / phases) / refresh_ms).astype(np.int64)
        shown = np.unique(k)
        dropped += t_ms.size - shown.size
        frames += t_ms.size
        d = np.clip(np.diff(shown), 1, 7)
        counts += np.bincount(d, minlength=8)
    total = counts[1:].sum() or 1.0
    hist = {f"{m}": float(counts[m] / total) for m in range(1, 7)}
    hist["7+"] = float(counts[7] / total)
    modal = max(hist, key=hist.get)
    return {"refresh_hz": refresh_hz, "displayed": hist, "modal": modal,
            "off_modal_share": 1.0 - hist[modal], "never_shown_share": dropped / frames if frames else 0.0}


def attribution(trace: Trace, spikes: np.ndarray) -> dict:
    """Mean of each column in normal frames, spike frames and the 1-2 frames before a spike."""
    n = spikes.size
    normal = ~spikes
    # Exclude frames adjacent to spikes from the normal baseline.
    near = np.zeros(n, dtype=bool)
    for lag in (1, 2):
        near[:-lag] |= spikes[lag:]
        near[lag:] |= spikes[:-lag]
    normal &= ~near
    before1 = np.zeros(n, dtype=bool)
    before1[:-1] = spikes[1:]
    before2 = np.zeros(n, dtype=bool)
    before2[:-2] = spikes[2:]
    out = {}
    for name, values in trace.columns.items():
        if name in SKIP_ATTRIBUTION:
            continue

        def mean(mask: np.ndarray) -> float:
            v = values[mask]
            v = v[np.isfinite(v)]
            return float(v.mean()) if v.size else math.nan

        out[name] = {"normal": mean(normal), "spike": mean(spikes),
                     "before1": mean(before1), "before2": mean(before2)}
    return out


def view_motion(t_ms: np.ndarray, frame_ms: np.ndarray, yaw_deg: np.ndarray, ht_age_ms: np.ndarray,
                smooth_ms: float = 150.0) -> dict:
    """Angular view judder (head tracking): per-frame yaw step versus the smoothed yaw rate.

    ``yaw_step_rms_deg`` is the RMS of (yaw step - smoothed rate x frame interval);
    ``yaw_stale_share`` the share of frames whose yaw did not change while the view was
    turning (> 0.5 deg/s), i.e. frames that repeat the previous head pose.
    """
    out: dict = {}
    if yaw_deg.size < 8 or float(np.nanmax(yaw_deg) - np.nanmin(yaw_deg)) < 1.0:
        return out
    step = np.diff(np.unwrap(np.radians(yaw_deg))) * 180.0 / math.pi
    dt = frame_ms[1:]
    t = t_ms[1:]
    # Smoothed angular rate: least-squares slope of yaw over a +-smooth_ms/2 window.
    yaw = np.unwrap(np.radians(yaw_deg)) * 180.0 / math.pi
    rate = np.empty(step.size)
    half = smooth_ms / 2.0
    lo = hi = 0
    for i in range(step.size):
        centre = t[i]
        while t_ms[lo] < centre - half:
            lo += 1
        while hi + 1 < t_ms.size and t_ms[hi + 1] <= centre + half:
            hi += 1
        tt = t_ms[lo:hi + 1]
        yy = yaw[lo:hi + 1]
        rate[i] = np.polyfit(tt, yy, 1)[0] if tt.size >= 3 else math.nan
    expected = rate * dt
    err = step - expected
    turning = np.abs(rate) * 1000.0 > 0.5
    out["yaw_rate_rms_deg_s"] = rms(rate * 1000.0)
    out["yaw_step_rms_deg"] = rms(err)
    out["yaw_step_p99_deg"] = pct(np.abs(err), 0.99)
    out["yaw_stale_share"] = float(np.mean(np.abs(step[turning]) < 1e-4)) if turning.any() else math.nan
    ages = ht_age_ms[ht_age_ms >= 0]
    if ages.size:
        out["ht_age_p50_ms"] = pct(ages, 0.5)
        out["ht_age_p99_ms"] = pct(ages, 0.99)
    return out


def sweep_fit(t_s: np.ndarray, yaw_deg: np.ndarray, hz: float | None = None) -> dict | None:
    """Least-squares ``c + a sin(w t) + b cos(w t)`` through the unwrapped yaw.

    ``hz`` None: the frequency is the periodogram peak in 0.05..3 Hz, refined to 0.0002 Hz. Returns
    None when the yaw does not sweep (range under 1 degree) or the fit explains under half of it.
    """
    if t_s.size < 16:
        return None
    yaw = np.degrees(np.unwrap(np.radians(yaw_deg)))
    if not np.all(np.isfinite(yaw)) or float(yaw.max() - yaw.min()) < 1.0:
        return None
    centred = yaw - yaw.mean()

    def power(freqs: np.ndarray) -> np.ndarray:
        phase = 2.0 * np.pi * np.outer(freqs, t_s)
        return np.hypot(np.cos(phase) @ centred, np.sin(phase) @ centred)

    if hz is None:
        coarse = np.arange(0.05, 3.0, 0.005)
        hz = float(coarse[int(np.argmax(power(coarse)))])
        fine = np.arange(hz - 0.01, hz + 0.01, 0.0002)
        hz = float(fine[int(np.argmax(power(fine)))])
    w = 2.0 * np.pi * hz
    design = np.column_stack([np.ones_like(t_s), np.sin(w * t_s), np.cos(w * t_s)])
    coef, *_ = np.linalg.lstsq(design, yaw, rcond=None)
    fitted = design @ coef
    residual = yaw - fitted
    if rms(residual) > 0.5 * rms(centred):
        return None
    return {"hz": hz, "w": w, "c": float(coef[0]), "a": float(coef[1]), "b": float(coef[2]),
            "fitted": fitted, "yaw": yaw, "residual_rms_deg": rms(residual),
            "amplitude_deg": float(np.hypot(coef[1], coef[2]))}


def head_sweep(t_ms: np.ndarray, frame_ms: np.ndarray, yaw_deg: np.ndarray, refresh_hz: float,
               vsync_on: bool, feed: dict | None = None, window_start_unix_ms: float | None = None,
               process_ms: np.ndarray | None = None) -> dict:
    """View motion of a sinusoidal head sweep against the smooth sinusoid fitted to the same trace.

    ``step_err_*``: RMS of (drawn yaw step - the fitted sinusoid's step over the frame's ``frame_ms``)
    in degrees and as a share of the RMS ideal step. ``held_*``: the same against the display itself
    (one refresh per frame) for VSync runs holding the refresh (as ``refresh_judder``); ``frame_ms``
    is CPU-side and varies by ~0.8 ms RMS where the display does not. ``zero_step_share``: frames in
    which the view was moving (ideal step above 2 % of its peak) but the drawn yaw did not change.
    ``cam_step_err_share``: the same against the instant the camera was updated, which is the end
    of the frame minus its idle pass (``process_ms``): how exactly the view follows the fed motion
    when the time reference is the sampling instant and not the CPU-side end of the frame (the head
    pose is a function of the wall clock at the camera update; a pose that follows the fed signal
    exactly scores near 0 here and ``step_err_share`` shows the frame-end timing noise on top).
    With the feed's metadata: ``lag_ms`` is how far the drawn yaw trails the fed signal (measured at
    the frame's end, so it includes the part of the frame between the camera update and the end of
    the idle pass, about 0.5-1 ms) and ``gain`` the amplitude ratio.
    """
    t_s = t_ms / 1000.0
    sweep_hz = 1.0 / float(feed["sweep_period_s"]) if feed and feed.get("sweep_period_s") else None
    fit = sweep_fit(t_s, yaw_deg, sweep_hz)
    if fit is None:
        return {}
    out: dict = {"sweep_hz": fit["hz"], "sweep_amplitude_deg": fit["amplitude_deg"],
                "fit_residual_rms_deg": fit["residual_rms_deg"]}
    steps = np.diff(fit["yaw"])
    dt = np.diff(t_s)
    w, a, b = fit["w"], fit["a"], fit["b"]

    def sinusoid(t: np.ndarray) -> np.ndarray:
        return a * np.sin(w * t) + b * np.cos(w * t)

    ideal = sinusoid(t_s[1:]) - sinusoid(t_s[:-1])
    moving = np.abs(ideal) > 0.02 * np.max(np.abs(ideal))
    err = steps - ideal
    out["ideal_step_rms_deg"] = rms(ideal)
    out["step_err_rms_deg"] = rms(err)
    out["step_err_share"] = rms(err) / rms(ideal)
    out["zero_step_share"] = float(np.mean(np.abs(steps[moving]) < 1e-4)) if moving.any() else math.nan
    if process_ms is not None and process_ms.size == t_ms.size:
        axis = t_s - process_ms / 1000.0
        cam_fit = sweep_fit(axis, yaw_deg, fit["hz"])
        if cam_fit is not None:
            ca, cb = cam_fit["a"], cam_fit["b"]
            cam_ideal = (ca * np.sin(w * axis[1:]) + cb * np.cos(w * axis[1:])
                         - ca * np.sin(w * axis[:-1]) - cb * np.cos(w * axis[:-1]))
            out["cam_step_err_share"] = rms(np.diff(cam_fit["yaw"]) - cam_ideal) / rms(cam_ideal)
    period = 1.0 / refresh_hz if refresh_hz > 0 else math.nan
    seconds = float(np.nansum(frame_ms)) / 1000.0
    if vsync_on and seconds > 0 and abs(frame_ms.size / seconds - refresh_hz) <= 0.01 * refresh_hz:
        rate = w * (a * np.cos(w * t_s[1:]) - b * np.sin(w * t_s[1:]))
        held_err = steps - rate * period
        # A missed refresh shows two periods of motion: counted, not scored (as refresh_judder).
        keep = np.abs(dt - period) < 0.5 * period
        out["held_step_err_rms_deg"] = rms(held_err[keep])
        out["held_step_err_share"] = rms(held_err[keep]) / rms((rate * period)[keep])
        out["held_missed_share"] = float(np.mean(~keep))
    if feed and window_start_unix_ms and feed.get("sweep_period_s") and feed.get("start_unix_s") is not None:
        tau = (window_start_unix_ms / 1000.0 + t_s) - float(feed["start_unix_s"])
        wf = 2.0 * np.pi / float(feed["sweep_period_s"])
        design = np.column_stack([np.ones_like(tau), np.sin(wf * tau), np.cos(wf * tau)])
        coef, *_ = np.linalg.lstsq(design, fit["yaw"], rcond=None)
        z = complex(coef[1], coef[2])
        if z.real < 0:  # the view yaw runs against the OpenTrack yaw
            z = -z
        out["lag_ms"] = float(-math.atan2(z.imag, z.real) / wf * 1000.0)
        out["gain"] = abs(z) / float(feed["sweep_deg"]) if feed.get("sweep_deg") else math.nan
    return out


def analyse(trace: Trace, refresh_hz: float | None, spike_rel: float, spike_min_ms: float,
            feed: dict | None = None) -> dict:
    frame = trace["frame_ms"]
    seconds = float(np.nansum(frame)) / 1000.0
    p50, p95 = pct(frame, 0.5), pct(frame, 0.95)
    spikes, threshold = spike_mask(frame, spike_rel, spike_min_ms)
    shown = trace["shown_ms"] - frame
    ticks = trace["ticks"].astype(int)
    tick_counts = {str(t): int(np.sum(ticks == t)) for t in range(int(ticks.min()), int(ticks.max()) + 1)} \
        if ticks.size else {}
    vsync = str(trace.meta.get("vsync", "")).lower()
    vsync_on = vsync not in ("", "disabled", "headless")
    hz = refresh_hz or trace.meta.get("refresh_hz") or 160.0
    if not hz or hz <= 0:
        hz = 160.0
    result = {
        "file": str(trace.path),
        "vsync": trace.meta.get("vsync"),
        "quality": trace.meta.get("quality"),
        "size": trace.meta.get("render_size") or trace.meta.get("size"),
        "frames": int(frame.size),
        "seconds": seconds,
        "fps": frame.size / seconds if seconds > 0 else math.nan,
        "p50_ms": p50,
        "p95_ms": p95,
        "p99_ms": pct(frame, 0.99),
        "max_ms": float(np.nanmax(frame)) if frame.size else math.nan,
        "spike_ms": p95 - p50,
        "over_1_5x_median": float(np.mean(frame > 1.5 * p50)),
        "spike_threshold_ms": threshold,
        "spike_share": float(np.mean(spikes)),
        "judder_rms_ms": rms(shown),
        "judder_p99_ms": pct(np.abs(shown), 0.99),
        "sim_judder_rms_ms": rms(trace["sim_ms"] - frame),
        "cam_judder_rms_ms": rms(trace["shown_cam_ms"] - frame) if "shown_cam_ms" in trace else math.nan,
        "ticks": tick_counts,
        "gpu_p50_ms": pct(trace["gpu_ms"], 0.5),
        "gpu_p99_ms": pct(trace["gpu_ms"], 0.99),
        "process_p50_ms": pct(trace["process_ms"], 0.5),
        "physics_p50_ms": pct(trace["physics_ms"], 0.5),
        "other_p50_ms": pct(trace["other_ms"], 0.5),
        "gc": {k: int(np.nansum(trace[k])) for k in ("gc0", "gc1", "gc2")},
        "gc_pause_ms": float(np.nansum(trace["gc_pause_ms"])),
        "gc_pause_max_ms": float(np.nanmax(trace["gc_pause_ms"])) if frame.size else 0.0,
        "alloc_main_mb_s": float(np.nansum(trace["alloc_kb"])) / 1024.0 / seconds if seconds > 0 else math.nan,
        "alloc_total_mb_s": float(np.nansum(trace["alloc_total_kb"])) / 1024.0 / seconds if seconds > 0 else math.nan,
        "subviewport_hz": float(np.nansum(trace["subviewports"])) / seconds if seconds > 0 else math.nan,
        "ht_packet_hz": float(np.nansum(trace["ht_packets"])) / seconds if seconds > 0 else math.nan,
        "view_yaw_deg_mean": float(np.nanmean(trace["view_yaw_deg"])),
        "view_yaw_deg_range": [float(np.nanmin(trace["view_yaw_deg"])), float(np.nanmax(trace["view_yaw_deg"]))],
        "view_pitch_deg_mean": float(np.nanmean(trace["view_pitch_deg"])),
        "view_motion": view_motion(trace["t_ms"], frame, trace["view_yaw_deg"], trace["ht_age_ms"]),
        "head_sweep": head_sweep(trace["t_ms"], frame, trace["view_yaw_deg"], float(hz), vsync_on, feed,
                                 trace.meta.get("window_start_unix_ms"),
                                 trace["process_ms"] if "process_ms" in trace else None),
        "periodicity": periodicity(trace["t_ms"], frame, spikes,
                                   window_start_unix_ms=trace.meta.get("window_start_unix_ms")),
        "attribution": attribution(trace, spikes),
        "vsync_on": vsync_on,
        "refresh": refresh_histogram(frame, float(hz)),
        "display_model": display_model(trace["t_ms"], float(hz)),
        "refresh_judder": refresh_judder(trace["shown_ms"], frame, float(hz), vsync_on),
        "hitches": hitch_analysis(trace),
    }
    return result


def fmt(v: float, width: int = 7, digits: int = 2) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return f"{'-':>{width}}"
    return f"{v:>{width}.{digits}f}"


def ticks_text(counts: dict) -> str:
    total = sum(counts.values()) or 1
    return " ".join(f"{k}:{100.0 * v / total:.0f}%" for k, v in counts.items() if v)


def print_table(results: dict[str, dict]) -> None:
    print(f"{'trace':<44}{'frames':>7}{'p50':>7}{'p95':>7}{'p99':>7}{'max':>7}{'spike':>7}"
          f"{'>1.5x':>7}{'judder':>7}{'gpu50':>7}{'vs=':>6}{'vs±1':>6}{'disp≠':>6}  ticks/frame")
    for name, r in results.items():
        refresh = r["refresh"]
        same = f"{100 * refresh['same_multiple']:5.1f}" if r["vsync_on"] else f"{'-':>5}"
        within = f"{100 * refresh['within_1_multiple']:5.1f}" if r["vsync_on"] else f"{'-':>5}"
        off_modal = f"{100 * r['display_model']['off_modal_share']:5.1f}" if r["vsync_on"] else f"{'-':>5}"
        print(f"{name:<44}{r['frames']:>7d}{fmt(r['p50_ms'])}{fmt(r['p95_ms'])}{fmt(r['p99_ms'])}"
              f"{fmt(r['max_ms'])}{fmt(r['spike_ms'])}{fmt(100 * r['over_1_5x_median'], 6, 1)}%"
              f"{fmt(r['judder_rms_ms'])}{fmt(r['gpu_p50_ms'])} {same} {within} {off_modal}  {ticks_text(r['ticks'])}")


def print_detail(name: str, r: dict, show_refresh: bool) -> None:
    print(f"\n== {name}  ({r['quality']}, {r['size']}, vsync={r['vsync']}, {r['frames']} frames, "
          f"{r['seconds']:.1f} s, {r['fps']:.1f} fps)")
    print(f"  frame p50/p95/p99/max  {r['p50_ms']:.2f} / {r['p95_ms']:.2f} / {r['p99_ms']:.2f} / {r['max_ms']:.2f} ms"
          f"   spike p95-p50 {r['spike_ms']:.2f} ms   >1.5x median {100 * r['over_1_5x_median']:.1f} %")
    print(f"  split p50: process {r['process_p50_ms']:.2f}  physics {r['physics_p50_ms']:.2f}  "
          f"other (render+present wait) {r['other_p50_ms']:.2f}  gpu(main viewport) {r['gpu_p50_ms']:.2f} ms")
    print(f"  judder shown-frame rms {r['judder_rms_ms']:.2f} ms  p99 {r['judder_p99_ms']:.2f} ms   "
          f"(sim {r['sim_judder_rms_ms']:.2f}, camera {r['cam_judder_rms_ms']:.2f})   ticks {ticks_text(r['ticks'])}")
    rj = r.get("refresh_judder") or {}
    if rj:
        print(f"  judder vs refresh ({rj['refresh_hz']:.0f} Hz held) rms {rj['rms_ms']:.3f} ms  p99 "
              f"{rj['p99_ms']:.3f} ms  missed refreshes {100 * rj['missed_share']:.2f} %")
    print(f"  gc0/1/2 {r['gc']['gc0']}/{r['gc']['gc1']}/{r['gc']['gc2']}  pause {r['gc_pause_ms']:.2f} ms "
          f"(max {r['gc_pause_max_ms']:.2f})  alloc main {r['alloc_main_mb_s']:.2f} MB/s  total "
          f"{r['alloc_total_mb_s']:.2f} MB/s   subviewport renders {r['subviewport_hz']:.1f}/s   "
          f"head-tracking packets {r['ht_packet_hz']:.1f}/s")
    print(f"  view yaw {r['view_yaw_deg_mean']:.1f} deg (range {r['view_yaw_deg_range'][0]:.1f}.."
          f"{r['view_yaw_deg_range'][1]:.1f})  pitch {r['view_pitch_deg_mean']:.1f} deg")
    vm = r.get("view_motion") or {}
    if vm:
        line = (f"  view motion: yaw rate rms {vm['yaw_rate_rms_deg_s']:.1f} deg/s  step error rms "
                f"{vm['yaw_step_rms_deg']:.4f} deg (p99 {vm['yaw_step_p99_deg']:.4f})  "
                f"stale-pose frames {100 * vm['yaw_stale_share']:.1f} %")
        if "ht_age_p50_ms" in vm:
            line += f"  head sample age p50/p99 {vm['ht_age_p50_ms']:.1f}/{vm['ht_age_p99_ms']:.1f} ms"
        print(line)
    hs = r.get("head_sweep") or {}
    if hs:
        line = (f"  head sweep {hs['sweep_hz']:.3f} Hz +-{hs['sweep_amplitude_deg']:.1f} deg: step error rms "
                f"{hs['step_err_rms_deg']:.4f} deg = {100 * hs['step_err_share']:.1f} % of the ideal step "
                f"({hs['ideal_step_rms_deg']:.4f})  zero-step frames {100 * hs['zero_step_share']:.1f} %")
        if "cam_step_err_share" in hs:
            line += f"  vs camera-update instant {100 * hs['cam_step_err_share']:.1f} %"
        if "held_step_err_share" in hs:
            line += (f"  held-refresh error {hs['held_step_err_rms_deg']:.4f} deg = "
                     f"{100 * hs['held_step_err_share']:.1f} %")
        if "lag_ms" in hs:
            line += f"  lag {hs['lag_ms']:.1f} ms gain {hs['gain']:.3f}"
        print(line)
    per = r["periodicity"]
    line = f"  spikes (> {r['spike_threshold_ms']:.2f} ms): {per['spikes']} ({100 * r['spike_share']:.1f} %)"
    if "gap_median_ms" in per:
        line += f"  median gap {per['gap_median_ms']:.1f} ms ({per['gap_hz']:.1f} Hz, IQR {per['gap_p25_ms']:.1f}-{per['gap_p75_ms']:.1f})"
    if "spectral_hz" in per:
        line += f"  spectrum {per['spectral_hz']:.1f} Hz"
    if "acf_period_ms" in per:
        line += f"  autocorr {per['acf_period_ms']:.1f} ms (r={per['acf_peak']:.2f})"
    if "wall_phase_ms" in per:
        line += f"  wall-clock phase {per['wall_phase_ms']:.0f} ms (R={per['wall_phase_r']:.2f})"
    print(line)
    if per["spikes"]:
        print(f"  {'attribution':<18}{'normal':>9}{'spike':>9}{'spike-1':>9}{'spike-2':>9}")
        attr = r["attribution"]
        for key in KEY_ATTRIBUTION:
            if key in attr:
                a = attr[key]
                print(f"  {key:<18}{fmt(a['normal'], 9, 3)}{fmt(a['spike'], 9, 3)}{fmt(a['before1'], 9, 3)}"
                      f"{fmt(a['before2'], 9, 3)}")
    if show_refresh:
        ref = r["refresh"]
        hist = "  ".join(f"{k}x:{100 * v:.1f}%" for k, v in ref["histogram"].items() if v > 0)
        print(f"  refresh {ref['refresh_hz']:.0f} Hz multiples: {hist}")
        print(f"  median multiple {ref['median_multiple']}  same {100 * ref['same_multiple']:.1f} %  "
              f"within ±1 multiple {100 * ref['within_1_multiple']:.1f} %  "
              f"within ±1 refresh (ms) {100 * ref['within_1_refresh_ms']:.1f} %")
        dm = r["display_model"]
        shown = "  ".join(f"{k}x:{100 * v:.1f}%" for k, v in dm["displayed"].items() if v >= 0.0005)
        print(f"  modelled display (newest frame each refresh): {shown}  off-modal "
              f"{100 * dm['off_modal_share']:.1f} %  never shown {100 * dm['never_shown_share']:.1f} %")


def print_head_table(results: dict[str, dict]) -> None:
    """One row per head-sweep trace: view-step error (CPU frame_ms and held refresh), zero-step frames, lag."""
    print(f"{'trace':<44}{'fps':>7}{'p50':>7}{'err°':>8}{'err%':>7}{'held%':>7}{'zero%':>7}"
          f"{'lag ms':>8}{'gain':>7}{'pk/s':>7}")
    for name, r in results.items():
        hs = r.get("head_sweep") or {}
        if not hs:
            print(f"{name:<44}{fmt(r['fps'], 7, 1)}{fmt(r['p50_ms'])}   (no head sweep)")
            continue
        held = fmt(100 * hs["held_step_err_share"], 7, 1) if "held_step_err_share" in hs else f"{'-':>7}"
        lag = fmt(hs["lag_ms"], 8, 1) if "lag_ms" in hs else f"{'-':>8}"
        gain = fmt(hs["gain"], 7, 3) if "gain" in hs else f"{'-':>7}"
        print(f"{name:<44}{fmt(r['fps'], 7, 1)}{fmt(r['p50_ms'])}{fmt(hs['step_err_rms_deg'], 8, 4)}"
              f"{fmt(100 * hs['step_err_share'], 7, 1)}{held}{fmt(100 * hs['zero_step_share'], 7, 1)}"
              f"{lag}{gain}{fmt(r['ht_packet_hz'], 7, 1)}")


def print_hitches(results: dict[str, dict]) -> None:
    """Print spec 0042 hitch attribution table, physics/wait split, and felt-it markers."""
    for name, r in results.items():
        h = r["hitches"]
        t = h["totals"]
        print(f"\n== {name}  ({r['quality']}, {r['size']}, vsync={r['vsync']}, {r['frames']} frames, "
              f"{r['seconds']:.1f} s, p50={r['p50_ms']:.2f} ms, max={r['max_ms']:.2f} ms)")
        print(f"  hitches: {h['hitches']} ({fmt(h['hitches_per_min'], 5, 1).strip()}/min)  "
              f"bursts: {h['bursts']} (hitches in bursts={h['burst_hitches']}, max_burst={h['max_burst_hitches']})  "
              f"excess={h['total_excess_ms']:.1f} ms  hitch_frame={h['total_hitch_frame_ms']:.1f} ms")
        print(f"  totals: jit={t['jit_ms']:.2f} ms ({t['jit_methods']} methods)  "
              f"obs_loads={t['obs_loads']} ({t['obs_load_ms']:.2f} ms)  "
              f"gc_pause={r['gc_pause_ms']:.2f} ms (max {r['gc_pause_max_ms']:.2f})  "
              f"felt_markers={t['felt_markers']}")
        print(f"  {'cause':<14}{'count':>7}{'%cnt':>7}{'excess_ms':>11}{'%exc':>7}{'frame_ms':>10}{'%frm':>7}{'max_ms':>9}")
        for cause in HITCH_CAUSES:
            c = h["causes"][cause]
            print(f"  {cause:<14}{c['count']:>7d}{fmt(100.0 * c['count_share'], 6, 1)}%"
                  f"{fmt(c['excess_ms'], 11, 2)}{fmt(100.0 * c['excess_share'], 6, 1)}%"
                  f"{fmt(c['frame_ms'], 10, 2)}{fmt(100.0 * c['frame_share'], 6, 1)}%"
                  f"{fmt(c['max_ms'], 9, 2)}")
        print(f"  {'split':<14}{'p50':>8}{'p95':>8}{'max':>8}{'norm_mean':>11}{'hitch_mean':>12}")
        for col_name in ("phys_sim_ms", "phys_ai_ms", "phys_vis_ms", "cpu_wait_ms"):
            s = h["physics_split"][col_name]
            print(f"  {col_name:<14}{fmt(s['p50_ms'], 8, 3)}{fmt(s['p95_ms'], 8, 3)}"
                  f"{fmt(s['max_ms'], 8, 3)}{fmt(s['normal_mean_ms'], 11, 3)}{fmt(s['hitch_mean_ms'], 12, 3)}")
        if h["felt_markers"]:
            print("  felt-it markers:")
            for ev in h["felt_markers"]:
                mh = ev["matched_hitch"]
                if mh is None:
                    print(f"    t={ev['t_ms']:.1f} ms (frame {ev['frame']}, x{ev['count']}): no hitch within [-1.5s, +0.2s]")
                else:
                    print(f"    t={ev['t_ms']:.1f} ms (frame {ev['frame']}, x{ev['count']}) -> "
                          f"hitch frame {mh['frame']} (dt={mh['dt_ms']:+.0f} ms, {mh['frame_ms']:.2f} ms, "
                          f"+{mh['excess_ms']:.2f} ms) cause={mh['cause']} "
                          f"[gc={mh['gc_pause_ms']:.2f} jit={mh['jit_ms']:.2f} obs={mh['obs_load_ms']:.2f} "
                          f"phys={mh['physics_ms']:.2f} gpu={mh['gpu_ms']:.2f} wait={mh['cpu_wait_ms']:.2f}]")


COMPARE_KEYS = ("p50_ms", "p95_ms", "p99_ms", "max_ms", "spike_ms", "over_1_5x_median", "spike_share",
                "judder_rms_ms", "judder_p99_ms", "gpu_p50_ms", "process_p50_ms", "physics_p50_ms",
                "other_p50_ms", "gc_pause_ms", "alloc_main_mb_s", "subviewport_hz")


def print_compare(a_name: str, a: dict, b_name: str, b: dict) -> dict:
    print(f"\n{'metric':<20}{a_name[:24]:>26}{b_name[:24]:>26}{'delta':>10}{'rel':>9}")
    out = {}
    for key in COMPARE_KEYS:
        va, vb = a[key], b[key]
        delta = vb - va
        rel = delta / va if va not in (0, None) and math.isfinite(va) and va != 0 else math.nan
        out[key] = {"a": va, "b": vb, "delta": delta, "rel": rel}
        rel_text = f"{100 * rel:8.1f}%" if math.isfinite(rel) else f"{'-':>9}"
        print(f"{key:<20}{fmt(va, 26, 3)}{fmt(vb, 26, 3)}{fmt(delta, 10, 3)}{rel_text}")
    return out


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("traces", nargs="*", type=Path)
    parser.add_argument("--refresh-hz", type=float, help="display refresh (default: the trace's, else 160)")
    parser.add_argument("--spike-rel", type=float, default=0.10,
                        help="spike frame: longer than median + max(min-ms, rel x median)")
    parser.add_argument("--spike-min-ms", type=float, default=1.0)
    parser.add_argument("--feed-meta", type=Path,
                        help="tools/opentrack_feed.py --meta file for every trace "
                             "(default: <trace>.feed.json next to each trace, if present)")
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("A", "B"))
    parser.add_argument("--table", action="store_true", help="summary table only, no per-trace detail")
    parser.add_argument("--head-table", action="store_true",
                        help="head-sweep table only (view-step error, zero-step frames, lag)")
    parser.add_argument("--hitches", action="store_true",
                        help="spec 0042 hitch attribution table, physics/wait split, and felt-it markers")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)

    paths = list(args.traces)
    if args.compare:
        paths = [p for p in paths if p not in args.compare] + list(args.compare)
    if not paths:
        parser.error("no trace CSV given")
    results: dict[str, dict] = {}
    for path in paths:
        try:
            trace = load_trace(path)
        except (OSError, ValueError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            return 1
        if trace["frame_ms"].size < 8:
            print(f"{path}: only {trace['frame_ms'].size} frames", file=sys.stderr)
            return 1
        key = trace.name if trace.name not in results else str(path)
        feed_path = args.feed_meta or path.with_suffix(".feed.json")
        feed = json.loads(feed_path.read_text(encoding="utf-8")) if feed_path.is_file() else None
        results[key] = analyse(trace, args.refresh_hz, args.spike_rel, args.spike_min_ms, feed)

    if args.head_table:
        print_head_table(results)
    elif args.hitches:
        print_hitches(results)
    else:
        print_table(results)
    if not args.table and not args.head_table and not args.hitches:
        for name, r in results.items():
            print_detail(name, r, show_refresh=r["vsync_on"] or args.refresh_hz is not None)
    output: dict = {"traces": results}
    if args.compare:
        a = load_trace(args.compare[0]).name
        b = load_trace(args.compare[1]).name
        a_key = a if a in results else str(args.compare[0])
        b_key = b if b in results and b != a else str(args.compare[1])
        output["compare"] = print_compare(a_key, results[a_key], b_key, results[b_key])
    if args.json:
        args.json.write_text(json.dumps(output, indent=2, default=float) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
