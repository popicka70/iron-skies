"""Unit tests for the game-clock table (spec 0038, lane L8).

Run: python3 -m unittest tests/python/test_frame_clock_table.py
Synthetic traces only; no game run.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import frame_clock_table  # noqa: E402
from test_pacing_report import COLUMNS, TICK_MS, accumulate_ticks, write_trace  # noqa: E402


class FrameClockTableTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_the_game_writes_the_clock_columns(self) -> None:
        for name in ("engine_ms", "smoothing", "cap_fps"):
            self.assertIn(name, COLUMNS)

    def test_smoothed_clock_locked_on_the_wrong_rate_runs_fast(self) -> None:
        # Real frames alternate 16.1 / 20.0 ms (55.4 fps mean); a smoother locked on 55 fps advances
        # every frame by 18.18 ms, so the engine clock (and every tick it drives) runs ~0.7 % fast.
        real = [16.1 if i % 2 == 0 else 20.0 for i in range(2000)]
        engine = [1000.0 / 55.0] * len(real)
        ticks = accumulate_ticks(engine)
        frames = [{"frame_ms": f, "engine_ms": e, "ticks": n, "sim_ms": n * TICK_MS, "shown_ms": e, "smoothing": 1}
                  for f, e, n in zip(real, engine, ticks)]
        row = frame_clock_table.row(write_trace(self.dir / "fast.csv", frames, vsync="Enabled"))
        expected = (1000.0 / 55.0) / (sum(real) / len(real))
        self.assertAlmostEqual(row["engine_rate"], expected, places=6)
        self.assertAlmostEqual(row["sim_rate"], expected, delta=5e-4)
        self.assertAlmostEqual(row["drawn_rate"], expected, places=6)
        self.assertAlmostEqual(row["motion_vs_engine_ms"], 0.0, places=9)
        self.assertEqual(row["smoothing_share"], 1.0)

    def test_raw_clock_runs_at_real_time(self) -> None:
        real = [16.1 if i % 2 == 0 else 20.0 for i in range(2000)]
        ticks = accumulate_ticks(real)
        frames = [{"frame_ms": f, "engine_ms": f, "ticks": n, "sim_ms": n * TICK_MS, "shown_ms": f}
                  for f, n in zip(real, ticks)]
        row = frame_clock_table.row(write_trace(self.dir / "raw.csv", frames, vsync="Enabled"))
        self.assertAlmostEqual(row["engine_rate"], 1.0, places=9)
        self.assertAlmostEqual(row["sim_rate"], 1.0, delta=5e-4)
        self.assertEqual(row["smoothing_share"], 0.0)
        self.assertIsNone(row["clock_switches"])

    def test_switches_are_counted_from_the_log_next_to_the_csv(self) -> None:
        real = [6.25] * 400
        frames = [{"frame_ms": f, "engine_ms": f, "ticks": n} for f, n in zip(real, accumulate_ticks(real))]
        csv = write_trace(self.dir / "held.csv", frames, vsync="Enabled")
        csv.with_suffix(".log").write_text(
            "[display] frame clock smoothing=off cadence=160 reason=startup\n"
            "[display] frame clock smoothing=on cadence=160 reason=held\n[pose] x\n"
            "[display] frame clock smoothing=off cadence=160 reason=not-held\n", encoding="utf-8")
        self.assertEqual(frame_clock_table.row(csv)["clock_switches"], 2)
        csv.with_suffix(".log").write_text(
            "[display] frame clock smoothing=on (fixed by --frame-delta-smoothing)\n", encoding="utf-8")
        self.assertEqual(frame_clock_table.row(csv)["clock_switches"], 0)


if __name__ == "__main__":
    unittest.main()
