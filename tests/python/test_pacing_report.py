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

    def sweep_frames(self, packet_hz: float, delay_ms: float, mode: str, count: int = 4000) -> tuple[list[dict], dict]:
        """160 fps frames of a 0.25 Hz +-20 deg yaw sweep fed at ``packet_hz``.

        ``latest`` draws the newest packet; ``interpolate`` draws the sweep ``delay_ms`` behind the
        frame. The feed started at unix 1000.0 s, the trace window at 1000.0 s + 3 s.
        """
        period_ms = 1000.0 / 160.0
        w = 2.0 * math.pi * 0.25
        feed = {"start_unix_s": 1000.0, "hz": packet_hz, "sweep_deg": 20.0, "sweep_period_s": 4.0}
        frames = []
        for i in range(count):
            t_s = 3.0 + (i + 1) * period_ms / 1000.0  # feed clock
            if mode == "latest":
                packet_t = math.floor(t_s * packet_hz) / packet_hz
                yaw = 20.0 * math.sin(w * packet_t)
            else:
                yaw = 20.0 * math.sin(w * (t_s - delay_ms / 1000.0))
            frames.append({"frame_ms": period_ms, "ticks": 1, "view_yaw_deg": -(90.0 + yaw)})
        return frames, feed

    def test_head_sweep_reports_stale_poses_and_the_lag_of_the_latest_packet(self) -> None:
        frames, feed = self.sweep_frames(60.0, 0.0, "latest")
        path = write_trace(self.dir / "sweep_latest.csv", frames, vsync="Enabled")
        text = path.read_text(encoding="utf-8").replace("# {", '# {"window_start_unix_ms": 1003000.0, ', 1)
        path.write_text(text, encoding="utf-8")
        trace = pacing_report.load_trace(path)
        hs = pacing_report.analyse(trace, None, 0.10, 1.0, feed)["head_sweep"]
        self.assertAlmostEqual(hs["sweep_hz"], 0.25, delta=0.002)
        self.assertAlmostEqual(hs["sweep_amplitude_deg"], 20.0, delta=0.2)
        # 60 Hz packets at 160 fps: 2.67 frames per packet, so most moving frames repeat the pose.
        self.assertGreater(hs["zero_step_share"], 0.5)
        self.assertGreater(hs["step_err_share"], 1.0)
        self.assertGreater(hs["held_step_err_share"], 1.0)
        # The newest packet is on average half an interval old; at 160 fps the eight frames of a
        # 50 ms cycle see ages 6.25, 12.5, 2.1, 8.3, 14.6, 4.2, 10.4 and 0 ms: mean 7.3 ms.
        self.assertAlmostEqual(hs["lag_ms"], 7.3, delta=0.3)
        self.assertAlmostEqual(hs["gain"], 1.0, delta=0.01)

    def test_head_sweep_interpolated_view_is_smooth_and_one_packet_late(self) -> None:
        frames, feed = self.sweep_frames(60.0, 1000.0 / 60.0, "interpolate")
        path = write_trace(self.dir / "sweep_interp.csv", frames, vsync="Enabled")
        text = path.read_text(encoding="utf-8").replace("# {", '# {"window_start_unix_ms": 1003000.0, ', 1)
        path.write_text(text, encoding="utf-8")
        hs = pacing_report.analyse(pacing_report.load_trace(path), None, 0.10, 1.0, feed)["head_sweep"]
        self.assertLess(hs["step_err_share"], 0.01)
        self.assertLess(hs["held_step_err_share"], 0.01)
        self.assertEqual(hs["zero_step_share"], 0.0)
        self.assertAlmostEqual(hs["lag_ms"], 1000.0 / 60.0, delta=0.3)

    def test_head_sweep_scores_the_camera_update_instant_separately(self) -> None:
        # The view follows the fed sweep exactly at the camera update, 0.5-2 ms before the frame
        # ends (process_ms varies): against the frame end the steps look noisy, against the update
        # instant they are exact.
        period = 1000.0 / 160.0
        w = 2.0 * math.pi * 0.25
        frames, t_end = [], 0.0
        for i in range(4000):
            process = 0.5 + 1.5 * ((i * 7919) % 13) / 12.0
            t_end += period
            camera_time = (t_end - process) / 1000.0
            frames.append({"frame_ms": period, "ticks": 1, "process_ms": process,
                           "view_yaw_deg": -(90.0 + 20.0 * math.sin(w * camera_time))})
        hs = analyse(write_trace(self.dir / "cam.csv", frames, vsync="Enabled"))["head_sweep"]
        self.assertGreater(hs["step_err_share"], 0.05)
        self.assertLess(hs["cam_step_err_share"], 0.01)

    def test_head_sweep_finds_the_frequency_without_feed_metadata_and_skips_static_views(self) -> None:
        frames, _ = self.sweep_frames(250.0, 0.0, "latest")
        hs = analyse(write_trace(self.dir / "nometa.csv", frames, vsync="Enabled"))["head_sweep"]
        self.assertAlmostEqual(hs["sweep_hz"], 0.25, delta=0.002)
        self.assertNotIn("lag_ms", hs)
        still = [{"frame_ms": 6.25, "ticks": 1} for _ in range(800)]
        self.assertEqual(analyse(write_trace(self.dir / "still.csv", still))["head_sweep"], {})

    def test_head_sweep_held_refresh_ignores_cpu_side_frame_noise(self) -> None:
        # Frames alternate 5.5 / 7.0 ms on the CPU clock but the display shows one refresh each.
        frames, feed = self.sweep_frames(60.0, 1000.0 / 60.0, "interpolate", count=4000)
        noisy = [dict(f, frame_ms=5.5 if i % 2 else 7.0) for i, f in enumerate(frames)]
        # t_ms is rebuilt from frame_ms by write_trace, so the head sweep is re-timed with it:
        # build the yaw on the display clock (6.25 ms) and let only frame_ms jitter.
        path = write_trace(self.dir / "noisy.csv", noisy, vsync="Enabled")
        hs = pacing_report.analyse(pacing_report.load_trace(path), None, 0.10, 1.0, None)["head_sweep"]
        self.assertGreater(hs["step_err_share"], 0.05)
        self.assertLess(hs["held_step_err_share"], 0.01)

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

    def test_hitches_vrr_threshold_requires_1_5x_and_4ms(self) -> None:
        # At 6.25 ms median: 10.2 ms is >1.5x (1.63x) but only +3.95 ms (< 4 ms) -> NOT a hitch.
        # 10.5 ms is >=1.5x AND >= +4 ms -> IS a hitch.
        fast = [{"frame_ms": 6.25, "ticks": 2} for _ in range(300)]
        fast[100]["frame_ms"] = 10.2
        fast[200]["frame_ms"] = 10.5
        self.assertEqual(analyse(write_trace(self.dir / "vrr_fast.csv", fast))["hitches"]["hitches"], 1)

        # At 12.0 ms median: 16.5 ms is +4.5 ms (>= 4 ms) but <1.5x (1.375x) -> NOT a hitch.
        # 18.2 ms is >=1.5x AND >= +4 ms -> IS a hitch.
        slow = [{"frame_ms": 12.0, "ticks": 3} for _ in range(300)]
        slow[100]["frame_ms"] = 16.5
        slow[200]["frame_ms"] = 18.2
        self.assertEqual(analyse(write_trace(self.dir / "vrr_slow.csv", slow))["hitches"]["hitches"], 1)

    def test_hitches_bursts_eight_causes_and_felt_markers(self) -> None:
        frames = [{"frame_ms": 6.25, "ticks": 2, "physics_ms": 0.4, "gpu_ms": 4.0,
                   "st_struct_ms": 0.1, "phys_sim_ms": 0.1, "phys_ai_ms": 0.1,
                   "phys_vis_ms": 0.2, "cpu_wait_ms": 1.0} for _ in range(1000)]
        # Cluster 1: 3 hitches inside 100 ms -> 1 burst of 3.
        frames[100].update({"frame_ms": 22.0, "gc_pause_ms": 18.0, "physics_ms": 18.4})  # gc inside physics!
        frames[102].update({"frame_ms": 20.0, "jit_ms": 16.0, "jit_methods": 4, "physics_ms": 16.4})  # jit inside physics!
        frames[104].update({"frame_ms": 24.0, "obs_load_ms": 19.0, "obs_loads": 2, "physics_ms": 19.4})  # obs inside physics!
        # Cluster 2 (well after Cluster 1): isolated pair within 100 ms -> NOT a burst.
        frames[300].update({"frame_ms": 18.0, "st_struct_ms": 12.0})  # streaming
        frames[305].update({"frame_ms": 19.0, "physics_ms": 13.0})  # physics
        # Single GPU hitch + single unattributed hitch.
        frames[500].update({"frame_ms": 25.0, "gpu_ms": 22.0})  # gpu
        frames[700].update({"frame_ms": 20.0, "cpu_wait_ms": 14.0})  # unattributed (wait outside measured causes)
        frames[720].update({"frame_ms": 21.0, "cpu_queue_ms": 13.0, "physics_ms": 14.0})  # queue inside physics!
        # Owner pressed F7 ~500 ms after the GPU hitch and >1.5 s after the last hitch.
        frames[580]["felt_marker"] = 1
        frames[980]["felt_marker"] = 1

        path = write_trace(self.dir / "causes.csv", frames)
        r = analyse(path)
        h = r["hitches"]
        self.assertEqual(h["hitches"], 8)
        self.assertEqual(h["bursts"], 1)
        self.assertEqual(h["max_burst_hitches"], 3)
        self.assertEqual(h["burst_hitches"], 3)
        for cause in ("gc", "jit", "obstacle", "streaming", "physics", "gpu", "cpu_queue", "unattributed"):
            self.assertEqual(h["causes"][cause]["count"], 1, cause)
        self.assertEqual(h["totals"]["jit_methods"], 4)
        self.assertEqual(h["totals"]["obs_loads"], 2)
        self.assertEqual(h["totals"]["felt_markers"], 2)
        self.assertEqual(len(h["felt_markers"]), 2)
        self.assertEqual(h["felt_markers"][0]["matched_hitch"]["frame"], 500)
        self.assertEqual(h["felt_markers"][0]["matched_hitch"]["cause"], "gpu")
        self.assertIsNone(h["felt_markers"][1]["matched_hitch"])

        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = pacing_report.main([str(path), "--hitches"])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("obstacle", out)
        self.assertIn("felt-it markers:", out)

    def test_hitches_backward_compatible_with_legacy_csv(self) -> None:
        old_cols = [c for c in COLUMNS if c not in (
            "jit_ms", "jit_methods", "obs_loads", "obs_load_ms",
            "phys_sim_ms", "phys_ai_ms", "phys_vis_ms", "cpu_wait_ms", "felt_marker", "cpu_queue_ms")]
        lines = ["# " + json.dumps({"vsync": "Disabled", "quality": "medium"}), ",".join(old_cols)]
        t = 0.0
        for i in range(100):
            f = 20.0 if i == 50 else 6.25
            t += f
            row = {c: 0.0 for c in old_cols}
            row.update({"frame": i, "t_ms": t, "frame_ms": f, "ticks": 2, "sim_ms": 8.33,
                        "shown_ms": f, "gpu_ms": 14.0 if i == 50 else 4.0})
            lines.append(",".join(str(row[c]) for c in old_cols))
        path = self.dir / "legacy.csv"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        h = analyse(path)["hitches"]
        self.assertEqual(h["hitches"], 1)
        self.assertEqual(h["causes"]["gpu"]["count"], 1)
        self.assertFalse(h["physics_split"]["phys_sim_ms"]["present"])


if __name__ == "__main__":
    unittest.main()
