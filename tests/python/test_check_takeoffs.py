"""Unit tests for the all-aircraft take-off golden checker.

Run: python3 -m unittest discover -s tests/python
Synthetic log text and temporary folders only; no Godot run needed.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_takeoffs  # noqa: E402

SUCCESS_LOG = """\
Godot Engine v4.7.2.stable.mono
[takeoff] t=17s speed=45.4 east=691 north=5810 agl=2.4 health=1000 ground=False
[takeoff] lift-off at 210 m (48.3 m/s)
[takeoff] success at 612 m (21s, 55.2 m/s)
[takeoff] control max-bank=8.61 deg max-heading-error=5.88 deg
[takeoff] finish tick=5136 hash=CA807B7A96EA1777
"""

OVERRUN_LOG = """\
[takeoff] t=30s speed=20.1 east=691 north=6400 agl=0.0 health=1000 ground=True
[takeoff] fail: overran the runway
"""

STALL_LOG = """\
[takeoff] t=45s speed=12.0 east=691 north=5600 agl=0.0 health=1000 ground=True
[takeoff] fail: still on the ground after 45 s; max-bank=1.00 deg max-heading-error=2.00 deg
"""


def success_golden() -> dict:
    return {"distance_m": 612.0, "tick": 5136, "hash": "CA807B7A96EA1777"}


class ParseTests(unittest.TestCase):
    def test_success_line(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG)
        self.assertIsNotNone(result)
        self.assertTrue(result.ran)
        self.assertEqual(result.distance_m, 612.0)
        self.assertEqual(result.seconds, 21)
        self.assertEqual(result.speed_ms, 55.2)
        self.assertEqual(result.tick, 5136)
        self.assertEqual(result.hash, "CA807B7A96EA1777")
        self.assertIsNone(result.fail)

    def test_overrun_failure(self):
        result = check_takeoffs.parse_takeoff_log(OVERRUN_LOG)
        self.assertIsNotNone(result)
        self.assertTrue(result.ran)
        self.assertEqual(result.fail, "overran the runway")
        self.assertIsNone(result.distance_m)

    def test_stall_failure_reason_stops_at_semicolon(self):
        result = check_takeoffs.parse_takeoff_log(STALL_LOG)
        self.assertIsNotNone(result)
        self.assertEqual(result.fail, "still on the ground after 45 s")

    def test_no_outcome_lines_is_none(self):
        self.assertIsNone(check_takeoffs.parse_takeoff_log("Godot Engine\n"))
        self.assertIsNone(check_takeoffs.parse_takeoff_log(""))
        # progress lines alone are not an outcome
        self.assertIsNone(check_takeoffs.parse_takeoff_log(
            "[takeoff] t=5s speed=10.0 east=1 north=2 agl=0.0 health=1000 ground=True\n"))

    def test_hash_is_uppercased(self):
        log = SUCCESS_LOG.replace("CA807B7A96EA1777", "ca807b7a96ea1777")
        result = check_takeoffs.parse_takeoff_log(log)
        self.assertEqual(result.hash, "CA807B7A96EA1777")


class CompareTests(unittest.TestCase):
    def test_ok(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG)
        self.assertEqual(check_takeoffs.compare(result, success_golden()), "OK")

    def test_missing_golden(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG)
        self.assertEqual(check_takeoffs.compare(result, None), "MISSING")

    def test_changed_distance(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG.replace("612 m", "640 m"))
        self.assertEqual(check_takeoffs.compare(result, success_golden()), "CHANGED")

    def test_changed_tick(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG.replace("tick=5136", "tick=5200"))
        self.assertEqual(check_takeoffs.compare(result, success_golden()), "CHANGED")

    def test_changed_hash(self):
        result = check_takeoffs.parse_takeoff_log(
            SUCCESS_LOG.replace("CA807B7A96EA1777", "0123456789ABCDEF"))
        self.assertEqual(check_takeoffs.compare(result, success_golden()), "CHANGED")

    def test_failed_run_against_success_golden(self):
        result = check_takeoffs.parse_takeoff_log(OVERRUN_LOG)
        self.assertEqual(check_takeoffs.compare(result, success_golden()), "CHANGED")

    def test_failed_run_with_no_output(self):
        # crash/timeout: nothing parsed
        self.assertEqual(check_takeoffs.compare(None, success_golden()), "FAILED")

    def test_pinned_failure_matches(self):
        result = check_takeoffs.parse_takeoff_log(OVERRUN_LOG)
        self.assertEqual(
            check_takeoffs.compare(result, {"fail": "overran the runway"}), "OK")

    def test_pinned_failure_differs(self):
        result = check_takeoffs.parse_takeoff_log(OVERRUN_LOG)
        self.assertEqual(
            check_takeoffs.compare(result, {"fail": "still on the ground after 45 s"}),
            "CHANGED")

    def test_success_against_failure_golden(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG)
        self.assertEqual(
            check_takeoffs.compare(result, {"fail": "overran the runway"}), "CHANGED")


class DiscoveryTests(unittest.TestCase):
    def test_ids_and_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for good in ("spitfire-mk9", "ju88-a4"):
                (root / good).mkdir()
                (root / good / "aircraft.json").write_text("{}")
            (root / "damage").mkdir()  # shared data, no aircraft.json
            (root / "LICENSE").write_text("CC0")  # not a directory
            ids, skipped = check_takeoffs.discover_aircraft(root)
            self.assertEqual(ids, ["ju88-a4", "spitfire-mk9"])
            # stray files are not candidates and are not listed as skipped
            self.assertEqual(
                skipped,
                [("damage", "no aircraft.json (not a flyable aircraft)")])

    def test_missing_directory(self):
        ids, skipped = check_takeoffs.discover_aircraft(Path("/nonexistent"))
        self.assertEqual(ids, [])
        self.assertEqual(skipped, [])


class CommandTests(unittest.TestCase):
    def test_command_with_aircraft(self):
        cmd = check_takeoffs.build_command("godot", "p38j")
        self.assertEqual(
            cmd,
            ["godot", "--headless", "--path", str(check_takeoffs.GAME_PATH),
             "scenes/Main.tscn", "--", "--takeoff-test",
             "--start-location", "airfield", "--aircraft", "p38j"])

    def test_command_default_has_no_aircraft_flag(self):
        cmd = check_takeoffs.build_command("godot", None)
        self.assertNotIn("--aircraft", cmd)


class EnvIsolationTests(unittest.TestCase):
    """Every Godot run must use an isolated user-data dir (settings.cfg)."""

    def test_build_env_sets_xdg_data_home(self):
        env = check_takeoffs.build_env(Path("/tmp/xdg-unit-test"))
        self.assertEqual(env["XDG_DATA_HOME"], "/tmp/xdg-unit-test")
        # the rest of the environment is inherited unchanged
        for key in ("PATH", "HOME"):
            if key in os.environ:
                self.assertEqual(env[key], os.environ[key])

    def test_default_user_data_home_is_under_build_gates(self):
        home = str(check_takeoffs.USER_DATA_HOME)
        self.assertTrue(home.endswith("build/gates/xdg"), home)
        self.assertTrue(home.startswith(str(check_takeoffs.ROOT)), home)

    def test_run_one_passes_isolated_env_to_godot(self):
        captured = {}

        class FakeCompleted:
            returncode = 0
            stdout = SUCCESS_LOG
            stderr = ""

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return FakeCompleted()

        original = check_takeoffs.subprocess.run
        check_takeoffs.subprocess.run = fake_run
        try:
            result, note = check_takeoffs.run_one("godot", "spitfire-mk9", 10)
        finally:
            check_takeoffs.subprocess.run = original
        self.assertEqual(note, "")
        self.assertIsNotNone(result)
        self.assertTrue(result.ran)
        self.assertEqual(
            captured["kwargs"].get("env", {}).get("XDG_DATA_HOME"),
            str(check_takeoffs.USER_DATA_HOME))


class GoldenRoundTripTests(unittest.TestCase):
    def test_golden_entry_round_trip(self):
        result = check_takeoffs.parse_takeoff_log(SUCCESS_LOG)
        entry = check_takeoffs.golden_entry(result)
        self.assertEqual(json.loads(json.dumps(entry)), success_golden())
        fail_entry = check_takeoffs.golden_entry(
            check_takeoffs.parse_takeoff_log(OVERRUN_LOG))
        self.assertEqual(fail_entry, {"fail": "overran the runway"})

    def test_globe_requires_matching_runway_and_datum(self):
        log = ("[globe-golden] aircraft=p38j runway=normandy-airfield-north "
               f"terrain={'a' * 64} datum={'b' * 64} distance=1156.320m "
               "tick=7284 hash=445E962876036EE4")
        with patch.object(check_takeoffs.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout, run.return_value.stderr = log, ""
            result, note = check_takeoffs.run_one("godot", "p38j", 10, globe=True)
        self.assertEqual(note, "")
        self.assertIsNotNone(result)
        self.assertIn("--globe-takeoff-golden", run.call_args.args[0])
        self.assertNotIn("--takeoff-test", run.call_args.args[0])
        entry = check_takeoffs.golden_entry(result)
        self.assertEqual(check_takeoffs.compare(result, entry), "OK")
        for key in ("runway", "datum_sha256", "terrain_sha256"):
            self.assertEqual(check_takeoffs.compare(result, {**entry, key: "different"}), "CHANGED")


if __name__ == "__main__":
    unittest.main()