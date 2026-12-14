"""Unit tests for the VSync / frame-cap comparison table (spec 0038, lane L4).

Run: python3 -m unittest tests/python/test_pacing_modes_table.py
Synthetic traces only; no game run.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests" / "python"))

import pacing_modes_table  # noqa: E402
from test_pacing_report import TICK_MS, accumulate_ticks, write_trace  # noqa: E402


def frames(intervals: list[float]) -> list[dict]:
    out = []
    for f, t in zip(intervals, accumulate_ticks(intervals)):
        sim = t * TICK_MS  # the drawn pose advances by whole physics ticks
        out.append({"frame_ms": f, "ticks": t, "sim_ms": sim, "shown_ms": sim, "shown_cam_ms": sim})
    return out


class PacingModesTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_cap_at_half_refresh_shows_a_uniform_on_screen_cadence(self) -> None:
        # 80 fps on a 160 Hz display: every frame stays on screen for exactly two refreshes.
        path = write_trace(self.dir / "capped.csv", frames([12.5] * 2000), vsync="Enabled")
        row = pacing_modes_table.row(path)
        self.assertEqual(row["modal"], "2")
        self.assertLess(row["off_modal_pct"], 1.0)
        self.assertEqual(row["within_1ms_pct"], 100.0)
        self.assertAlmostEqual(row["fps"], 80.0, places=1)
        self.assertIn("2x:100%", row["cadence"])

    def test_uncapped_130_fps_on_160_hz_mixes_one_and_two_refresh_frames(self) -> None:
        interval = 1000.0 / 130.0
        path = write_trace(self.dir / "uncapped.csv", frames([interval] * 3000), vsync="Enabled")
        row = pacing_modes_table.row(path)
        self.assertGreater(row["off_modal_pct"], 15.0)
        self.assertIn("1x:", row["cadence"])
        self.assertIn("2x:", row["cadence"])

    def test_onscreen_judder_is_zero_when_motion_matches_the_screen_time(self) -> None:
        # 80 fps, three whole 240 Hz ticks per frame: the pose advances 12.5 ms and stays 12.5 ms.
        path = write_trace(self.dir / "locked.csv", frames([12.5] * 2000), vsync="Enabled")
        row = pacing_modes_table.row(path)
        self.assertLess(row["onscreen_judder_ms"], 0.1)
        self.assertLess(row["judder_vrr_ms"], 0.1)

    def test_onscreen_judder_grows_with_refresh_quantisation(self) -> None:
        # 130 fps (ticks accumulate to whole numbers) on 160 Hz: durations of 1 and 2 refreshes alternate.
        interval = 1000.0 / 130.0
        path = write_trace(self.dir / "mixed.csv", frames([interval] * 3000), vsync="Enabled")
        row = pacing_modes_table.row(path)
        self.assertGreater(row["onscreen_judder_ms"], 1.5)

    def test_interval_spread_of_an_imprecise_limiter_is_reported(self) -> None:
        # A limiter that oversleeps every tenth frame by 1.5 ms.
        intervals = [12.5 + (1.5 if i % 10 == 0 else 0.0) for i in range(2000)]
        path = write_trace(self.dir / "jitter.csv", frames(intervals), vsync="Enabled")
        row = pacing_modes_table.row(path)
        self.assertAlmostEqual(row["p50"], 12.5, places=2)
        self.assertGreater(row["p99"], 13.9)
        self.assertGreater(row["interval_std_ms"], 0.4)
        self.assertLess(row["within_1ms_pct"], 95.0)

    def test_cli_prints_a_table_and_writes_json(self) -> None:
        path = write_trace(self.dir / "a.csv", frames([12.5] * 800), vsync="Enabled")
        out_json = self.dir / "table.json"
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = pacing_modes_table.main([str(path), "--markdown", "--json", str(out_json)])
        self.assertEqual(code, 0)
        text = buffer.getvalue()
        self.assertTrue(text.startswith("| run |"))
        self.assertIn("a |", text)
        rows = json.loads(out_json.read_text(encoding="utf-8"))
        self.assertEqual(rows[0]["name"], "a")


if __name__ == "__main__":
    unittest.main()
