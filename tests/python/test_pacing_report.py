"""Unit tests for the frame-pacing report (spec 0038).

Run: python3 -m unittest tests/python/test_pacing_report.py
Synthetic traces only; no game run.
"""

from __future__ import annotations

import io
import json
import math
import re
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import pacing_report  # noqa: E402

TICK_MS = 1000.0 / 240.0


def csharp_columns() -> list[str]:
    """The CSV header the game writes (PacingTraceBuffer.Columns)."""
    source = (ROOT / "game/scripts/World/PacingTraceModel.cs").read_text(encoding="utf-8")
    block = re.search(r"Columns\s*=\s*\[(.*?)\];", source, re.S)
    assert block, "Columns array not found"
    return re.findall(r'"([a-z0-9_]+)"', block.group(1))


COLUMNS = csharp_columns()


def write_trace(path: Path, frames: list[dict], vsync: str = "Disabled", refresh_hz: float = 160.0) -> Path:
    meta = {"vsync": vsync, "refresh_hz": refresh_hz, "quality": "ultra", "size": "3608x2030"}
    lines = ["# " + json.dumps(meta), ",".join(COLUMNS)]
    t = 0.0
    for i, f in enumerate(frames):
        t += f["frame_ms"]
        row = {c: 0.0 for c in COLUMNS}
        row.update({"frame": i, "t_ms": t, "view_yaw_deg": -90.0, "view_pitch_deg": -10.0, "speed_mps": 120.0})
        row.update(f)
        row.setdefault("sim_ms", row["ticks"] * TICK_MS)
        row.setdefault("shown_ms", row["sim_ms"])
        row.setdefault("shown_cam_ms", row["shown_ms"])
        lines.append(",".join(str(row[c]) for c in COLUMNS))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def accumulate_ticks(frame_ms: list[float]) -> list[int]:
    acc, out = 0.0, []
    for f in frame_ms:
        acc += f
        n = int(acc // TICK_MS)
        acc -= n * TICK_MS
        out.append(n)
    return out


def analyse(path: Path, **kwargs) -> dict:
    return pacing_report.analyse(pacing_report.load_trace(path), kwargs.get("refresh_hz"), 0.10, 1.0)


class PacingReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_report_reads_every_column_the_game_writes(self) -> None:
        for name in ("frame_ms", "t_ms", "ticks", "sim_ms", "shown_ms", "physics_ms", "process_ms",
                     "other_ms", "gpu_ms", "subviewports", "gc0", "gc_pause_ms", "alloc_kb",
                     "alloc_total_kb", "ht_packets", "view_yaw_deg", "st_struct_ms"):
            self.assertIn(name, COLUMNS)

    def test_clean_interpolated_trace_has_no_spikes_or_judder(self) -> None:
        frame_ms = [6.25 + 0.05 * math.sin(i * 0.7) for i in range(3000)]
        ticks = accumulate_ticks(frame_ms)
        frames = [{"frame_ms": f, "ticks": n, "shown_ms": f, "gpu_ms": 5.5} for f, n in zip(frame_ms, ticks)]
        r = analyse(write_trace(self.dir / "clean.csv", frames, vsync="Enabled"))
        self.assertLess(r["spike_ms"], 0.2)
        self.assertLess(r["judder_rms_ms"], 0.01)
        self.assertEqual(r["over_1_5x_median"], 0.0)
        self.assertEqual(r["periodicity"]["spikes"], 0)
        self.assertTrue(r["vsync_on"])
        self.assertEqual(r["refresh"]["median_multiple"], 1)
        self.assertGreater(r["refresh"]["same_multiple"], 0.999)
        # Tick-quantised sim advance is still visible in the sim column.
        self.assertGreater(r["sim_judder_rms_ms"], 1.0)

    def test_15hz_spike_train_is_detected_and_attributed(self) -> None:
        frames, t, next_spike = [], 0.0, 1000.0 / 15.0
        for i in range(3600):
            spike = t >= next_spike
            if spike:
                next_spike += 1000.0 / 15.0
            frames.append({"frame_ms": 11.0 if spike else 7.0, "gpu_ms": 6.6})
            t += frames[-1]["frame_ms"]
        # The renders are requested two frames before the long frame (as the mirror is).
        for i, f in enumerate(frames):
            if i + 2 < len(frames) and frames[i + 2]["frame_ms"] > 10.0:
                f["subviewports"] = 1
        ticks = accumulate_ticks([f["frame_ms"] for f in frames])
        for f, n in zip(frames, ticks):
            f["ticks"] = n
        r = analyse(write_trace(self.dir / "spikes.csv", frames))
        self.assertGreater(r["spike_ms"], 3.5)
        per = r["periodicity"]
        self.assertAlmostEqual(per["gap_median_ms"], 1000.0 / 15.0, delta=8.0)
        self.assertAlmostEqual(per["spectral_hz"], 15.0, delta=1.0)
        self.assertAlmostEqual(per["acf_period_ms"], 1000.0 / 15.0, delta=8.0)
        attr = r["attribution"]["subviewports"]
        self.assertGreater(attr["before2"], 0.9)
        self.assertLess(attr["normal"], 0.05)
        self.assertLess(attr["spike"], 0.05)

    def test_wall_clock_locked_spikes_report_phase(self) -> None:
        frames, t = [], 0.0
        start_unix_ms = 1_765_000_000_250.0
        for i in range(3000):
            # One long frame each time the wall clock passes 600 ms into a second.
            wall = (start_unix_ms + t) % 1000.0
            spike = 600.0 <= wall < 607.0
            frames.append({"frame_ms": 12.0 if spike else 7.0, "ticks": 2})
            t += frames[-1]["frame_ms"]
        path = write_trace(self.dir / "wall.csv", frames)
        text = path.read_text(encoding="utf-8").replace(
            '"vsync"', f'"window_start_unix_ms": {start_unix_ms}, "vsync"', 1)
        path.write_text(text, encoding="utf-8")
        per = analyse(path)["periodicity"]
        self.assertGreater(per["wall_phase_r"], 0.95)
        self.assertAlmostEqual(per["wall_phase_ms"], 610.0, delta=15.0)

    def test_tick_quantised_motion_shows_judder(self) -> None:
        frame_ms = [7.0] * 3000
        ticks = accumulate_ticks(frame_ms)
        frames = [{"frame_ms": f, "ticks": n} for f, n in zip(frame_ms, ticks)]
        r = analyse(write_trace(self.dir / "quantised.csv", frames))
        self.assertLess(r["spike_ms"], 0.01)
        self.assertEqual(set(r["ticks"]), {"1", "2"})
        # 7 ms frames drawn at 4.17 / 8.33 ms of sim advance: RMS error ~2 ms.
        self.assertGreater(r["judder_rms_ms"], 1.5)
        self.assertGreater(r["judder_p99_ms"], 2.5)

    def test_judder_against_the_held_refresh_ignores_cpu_side_frame_noise(self) -> None:
        # VSync at 160 fps: every frame is on screen for one 6.25 ms refresh, while the CPU-side
        # interval wobbles +-1 ms. A pose that advances one refresh per frame has no judder
        # against the display even though shown - frame_ms says ~1 ms.
        frame_ms = [6.25 + (1.0 if i % 2 else -1.0) for i in range(3200)]
        frames = [{"frame_ms": f, "ticks": 1 + i % 2, "shown_ms": 6.25} for i, f in enumerate(frame_ms)]
        frames[100]["shown_ms"] = 12.5  # one missed refresh
        frames[101]["shown_ms"] = 6.30
        r = analyse(write_trace(self.dir / "held.csv", frames, vsync="Enabled"))
        self.assertGreater(r["judder_rms_ms"], 0.9)
        rj = r["refresh_judder"]
        self.assertAlmostEqual(rj["missed_share"], 1 / 3200)
        self.assertLess(rj["rms_ms"], 0.002)
        self.assertAlmostEqual(rj["p99_ms"], 0.0, places=6)
        off = analyse(write_trace(self.dir / "off.csv", frames, vsync="Disabled"))
        self.assertEqual(off["refresh_judder"], {})

    def test_head_pose_held_between_packets_is_reported_stale(self) -> None:
        # 7 ms frames, yaw sweeping at 5 deg/s but only updated by 60 Hz head packets.
        frames, t = [], 0.0
        for i in range(2000):
            t += 7.0
            packet_t = math.floor(t / (1000.0 / 60.0)) * (1000.0 / 60.0)
            frames.append({"frame_ms": 7.0, "ticks": 2, "view_yaw_deg": -90.0 + 0.005 * packet_t,
                           "ht_age_ms": t - packet_t})
        r = analyse(write_trace(self.dir / "head.csv", frames))
        vm = r["view_motion"]
        self.assertAlmostEqual(vm["yaw_rate_rms_deg_s"], 5.0, delta=0.3)
        self.assertGreater(vm["yaw_stale_share"], 0.5)
        self.assertGreater(vm["yaw_step_rms_deg"], 0.02)
        # A smooth per-frame yaw has no stale frames and a negligible step error.
        smooth = [dict(f, view_yaw_deg=-90.0 + 0.005 * 7.0 * (i + 1)) for i, f in enumerate(frames)]
        vm = analyse(write_trace(self.dir / "smooth.csv", smooth))["view_motion"]
        self.assertEqual(vm["yaw_stale_share"], 0.0)
        self.assertLess(vm["yaw_step_rms_deg"], 1e-6)

    def test_vsync_histogram_counts_refresh_multiples(self) -> None:
        refresh = 1000.0 / 160.0
        frame_ms = [refresh * (2 if i % 2 else 3) for i in range(2000)]
        frames = [{"frame_ms": f, "ticks": 3} for f in frame_ms]
        r = analyse(write_trace(self.dir / "vsync.csv", frames, vsync="Enabled"))
        hist = r["refresh"]["histogram"]
        self.assertAlmostEqual(hist["2"], 0.5, places=3)
        self.assertAlmostEqual(hist["3"], 0.5, places=3)
        self.assertLess(r["refresh"]["same_multiple"], 0.6)
        self.assertEqual(r["refresh"]["within_1_multiple"], 1.0)

    def test_display_model_shows_rate_mismatch_judder(self) -> None:
        refresh = 1000.0 / 160.0
        # Exactly one frame per refresh: every frame shown for one refresh.
        r = analyse(write_trace(self.dir / "locked.csv", [{"frame_ms": refresh, "ticks": 1}] * 1600,
                                vsync="Enabled"))
        dm = r["display_model"]
        self.assertGreater(dm["displayed"]["1"], 0.999)
        self.assertLess(dm["never_shown_share"], 0.001)
        # 130 fps on 160 Hz: steady CPU intervals, yet ~23 % of frames stay up for two refreshes.
        r = analyse(write_trace(self.dir / "mismatch.csv", [{"frame_ms": 1000.0 / 130.0, "ticks": 2}] * 1300,
                                vsync="Enabled"))
        dm = r["display_model"]
        self.assertAlmostEqual(dm["displayed"]["2"], 30.0 / 130.0, delta=0.02)
        self.assertLess(r["spike_ms"], 0.01)
        # 200 fps on 160 Hz: a fifth of the frames are never shown.
        r = analyse(write_trace(self.dir / "fast.csv", [{"frame_ms": 5.0, "ticks": 1}] * 2000, vsync="Enabled"))
        self.assertAlmostEqual(r["display_model"]["never_shown_share"], 0.2, delta=0.01)

    def test_cli_compare_and_json(self) -> None:
        frames = [{"frame_ms": 7.0 + (i % 3) * 0.1, "ticks": 2} for i in range(500)]
        a = write_trace(self.dir / "a.csv", frames)
        b = write_trace(self.dir / "b.csv", frames)
        out_json = self.dir / "out.json"
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = pacing_report.main([str(a), "--compare", str(a), str(b), "--json", str(out_json)])
        self.assertEqual(rc, 0)
        data = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(set(data["traces"]), {"a", "b"})
        self.assertAlmostEqual(data["compare"]["p50_ms"]["delta"], 0.0)
        self.assertIn("spike", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
