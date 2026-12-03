"""Unit tests for the telemetry budget checker (spec 0009 step 16a).

Run: python3 -m unittest discover -s tests/python
Synthetic logs only; no game run or terrain data.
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

import check_telemetry  # noqa: E402


def takeoff_sample(tick: int = 1) -> dict:
    return {
        "tick": tick,
        "fps": 60.0,
        "agl": 100.0,
        "hitches": 0,
        "worstFrameMs": 50.0,
        "focusWorstMs": 50.0,
        "detailTiles": 10,
        "detailMb": 100.0,
        "patches": 1,
        "patchMb": 100.0,
        "osmTiles": 5,
        "osmMb": 30.0,
        "totalMb": 230.0,
    }


def structures_sample(tick: int = 1) -> dict:
    return {
        "tick": tick,
        "fps": 60.0,
        "agl": 150.0,
        "totalMb": 100.0,
        "hitches": 0,
        "structCells": 10,
        "structBlocks": 2,
        "structCommitWorstMs": 3.0,
        "structCommitAvgMs": 1.0,
        "structPending": 0,
        "structGeoms": 800,
        "structTris": 5_000_000,
    }


def forests_sample(tick: int = 1) -> dict:
    return {
        "tick": tick,
        "fps": 60.0,
        "agl": 150.0,
        "totalMb": 100.0,
        "hitches": 0,
        "forestTiles": 9,
        "forestNear": 12_000,
        "forestMid": 150_000,
        "forestPending": 0,
        "forestMb": 1.2,
        "forestBuildWorstMs": 4.0,
        "forestBuildAvgMs": 2.0,
    }


class TelemetryBudgetTests(unittest.TestCase):
    def setUp(self) -> None:
        self._temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._temp.cleanup)
        self.path = Path(self._temp.name) / "telemetry.log"

    def write(self, samples: list[dict]) -> Path:
        lines = ["noise before", "[telemetry] not-json"]
        lines += ["[telemetry] " + json.dumps(sample) for sample in samples]
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return self.path

    def run_checker(self, *args: str) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_telemetry.main([str(self.path), *args])
        return code, out.getvalue()

    def test_takeoff_profile_is_unchanged_on_a_passing_log(self) -> None:
        self.write([takeoff_sample(i) for i in range(6)])
        code, output = self.run_checker()
        self.assertEqual(code, 0)
        self.assertIn("Telemetry budgets: PASS", output)
        self.assertIn("hitches", output)
        self.assertIn("worstFrameMs", output)
        self.assertIn("totalMb", output)

    def test_takeoff_profile_still_fails_a_regression(self) -> None:
        samples = [takeoff_sample(i) for i in range(6)]
        samples[-1]["totalMb"] = 700.0
        self.write(samples)
        code, output = self.run_checker()
        self.assertEqual(code, 1)
        self.assertIn("FAIL", output)
        self.assertIn("totalMb", output)

    def test_structures_profile_passes(self) -> None:
        self.write([structures_sample(i) for i in range(6)])
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 0)
        self.assertIn("Telemetry budgets: PASS", output)
        self.assertIn("structCommitWorstMs", output)
        self.assertIn("structGeoms", output)
        self.assertIn("structTris", output)

    def test_forests_profile_passes(self) -> None:
        self.write([forests_sample(i) for i in range(6)])
        code, output = self.run_checker("--budget", "forests")
        self.assertEqual(code, 0)
        self.assertIn("Telemetry budgets: PASS", output)
        self.assertIn("forestNear", output)
        self.assertIn("forestMid", output)

    def test_forests_profile_fails_without_instances(self) -> None:
        samples = [forests_sample(i) for i in range(6)]
        samples[-1]["forestMid"] = 0
        self.write(samples)
        code, output = self.run_checker("--budget", "forests")
        self.assertEqual(code, 1)
        self.assertIn("FAIL", output)
        self.assertIn("forestMid", output)

    def test_forests_profile_fails_when_pending_does_not_drain(self) -> None:
        samples = [forests_sample(i) for i in range(6)]
        samples[-1]["forestPending"] = 2
        self.write(samples)
        code, output = self.run_checker("--budget", "forests")
        self.assertEqual(code, 1)
        self.assertIn("forestPending", output)

    def test_structures_profile_fails_on_a_hitch(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[2]["hitches"] = 1
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: hitches", output)

    def test_structures_profile_fails_on_worst_commit(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[3]["structCommitWorstMs"] = 4.5
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: structCommitWorstMs", output)

    def test_structures_profile_fails_on_average_commit(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[-1]["structCommitAvgMs"] = 1.9
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: structCommitAvgMs", output)

    def test_structures_profile_fails_when_the_queue_is_not_drained(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[-1]["structPending"] = 1
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: structPending", output)

    def test_structures_profile_fails_on_geometry_instances(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[4]["structGeoms"] = 1000
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: structGeoms", output)

    def test_structures_profile_fails_on_triangles(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[4]["structTris"] = 6_500_000
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL: structTris", output)

    def test_structures_profile_fails_when_nothing_loaded(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        for sample in samples:
            sample["structCells"] = 0
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL no structures loaded", output)
        self.assertIn("FAIL: structures", output)

    def test_structures_overrides_apply(self) -> None:
        samples = [structures_sample(i) for i in range(6)]
        samples[-1]["structCommitAvgMs"] = 1.9
        self.write(samples)
        code, output = self.run_checker(
            "--budget", "structures", "--max-struct-avg-ms", "2.0")
        self.assertEqual(code, 0)
        self.assertIn("Telemetry budgets: PASS", output)

    def test_structures_agl_check_is_skipped_without_the_target(self) -> None:
        self.write([structures_sample(i) for i in range(6)])
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 0)
        self.assertNotIn("aglWithin", output)

    def test_structures_agl_check_passes_at_the_requested_height(self) -> None:
        self.write([structures_sample(i) for i in range(6)])
        code, output = self.run_checker("--budget", "structures", "--agl", "150")
        self.assertEqual(code, 0)
        self.assertIn("aglWithin%", output)
        self.assertIn("100.0 /", output)

    def test_structures_agl_check_fails_when_the_flight_climbs(self) -> None:
        samples = [structures_sample(i) for i in range(10)]
        for sample in samples[:3]:
            sample["agl"] = 800.0
        self.write(samples)
        code, output = self.run_checker("--budget", "structures", "--agl", "150")
        self.assertEqual(code, 1)
        self.assertIn("FAIL aglWithin%", output)

    def test_takeoff_profile_checks_gc_pauses(self) -> None:
        samples = [takeoff_sample(i) for i in range(6)]
        for sample in samples:
            sample["gcPauseMs"] = 0.2
        self.write(samples)
        code, output = self.run_checker()
        self.assertEqual(code, 0)
        self.assertIn("gcPauseWorstMs", output)
        self.assertIn("gcPausePerMinMs", output)

    def test_gc_worst_second_fails_the_budget(self) -> None:
        samples = [takeoff_sample(i) for i in range(60)]
        for sample in samples:
            sample["gcPauseMs"] = 1.0
        samples[30]["gcPauseMs"] = 23.0
        self.write(samples)
        code, output = self.run_checker()
        self.assertEqual(code, 1)
        self.assertIn("FAIL gcPauseWorstMs", output)

    def test_gc_total_per_minute_fails_the_budget(self) -> None:
        samples = [takeoff_sample(i) for i in range(60)]
        for sample in samples:
            sample["gcPauseMs"] = 2.0
        self.write(samples)
        code, output = self.run_checker()
        self.assertEqual(code, 1)
        self.assertIn("FAIL gcPausePerMinMs", output)

    def test_gc_second_over_the_hitch_peg_counts_as_a_hitch(self) -> None:
        samples = [structures_sample(i) for i in range(60)]
        samples[10]["gcPauseMs"] = 51.0
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL hitches", output)
        self.assertIn("counted as hitches", output)

    def test_structures_profile_checks_gc_pauses(self) -> None:
        samples = [structures_sample(i) for i in range(60)]
        for sample in samples:
            sample["gcPauseMs"] = 0.5
        samples[5]["gcPauseMs"] = 23.0
        self.write(samples)
        code, output = self.run_checker("--budget", "structures")
        self.assertEqual(code, 1)
        self.assertIn("FAIL gcPauseWorstMs", output)

    def test_gc_budget_overrides_apply(self) -> None:
        samples = [structures_sample(i) for i in range(60)]
        for sample in samples:
            sample["gcPauseMs"] = 23.0
        self.write(samples)
        code, output = self.run_checker(
            "--budget", "structures", "--max-gc-worst-ms", "24",
            "--max-gc-total-per-min-ms", "1500")
        self.assertEqual(code, 0)
        self.assertIn("Telemetry budgets: PASS", output)


if __name__ == "__main__":
    unittest.main()
