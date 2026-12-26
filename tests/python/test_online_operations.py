#!/usr/bin/env python3
"""Unit tests for tools/check_online_operations.py and shipped online operations."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_online_operations as checker  # noqa: E402


class OnlineOperationsValidatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.catalogs = checker.load_asset_catalogs()
        cls.normandy_path = ROOT / "game" / "assets" / "online_operations" / "normandy-breakout-1944.json"
        cls.normandy_data = json.loads(cls.normandy_path.read_text(encoding="utf-8"))

    def _clone_normandy(self) -> dict:
        return copy.deepcopy(self.normandy_data)

    def test_validator_script_is_executable_and_passes_shipped_operations(self) -> None:
        script = ROOT / "tools" / "check_online_operations.py"
        self.assertTrue(os.access(script, os.X_OK), "check_online_operations.py must be executable")
        res = subprocess.run(
            [sys.executable, str(script)],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("ONLINE OPERATIONS OK", res.stdout)

    def test_shipped_normandy_operation_structure(self) -> None:
        errors, count = checker.validate_operations_dir(checker.DEFAULT_OPERATIONS_DIR, self.catalogs)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(count, 1)

        op = self.normandy_data
        self.assertEqual(op["id"], "normandy-breakout-1944")
        self.assertEqual(op["missionDate"], "1944-06-20")
        self.assertEqual(op["theatre"], "europe-1944")
        self.assertEqual(len(op["coalitions"]), 2)
        self.assertTrue(4 <= len(op["sectors"]) <= 6)

        af_ids = {af["airfieldId"] for af in op["airfields"]}
        for expected_af in (
            "alg-a1-saint-pierre-du-mont",
            "alg-a8-picauville",
            "alg-b3-sainte-croix",
            "gb-goodwood-aerodrome",
            "gb-lasham-airfield",
            "gb-raf-odiham",
            "caen-carpiquet",
            "beaumont-le-roger",
            "evreux-fauville",
            "fr-les-mureaux-airfield",
        ):
            self.assertIn(expected_af, af_ids)

        facility_ids = {t["facilityId"] for t in op["staticTargets"] if t.get("facilityId", 0) > 0}
        aaa_ids = {t["aaaSiteId"] for t in op["staticTargets"] if t.get("aaaSiteId", 0) > 0}
        self.assertTrue({2001, 2002}.issubset(facility_ids))
        self.assertTrue({1004, 1005, 1012}.issubset(aaa_ids))

    def test_rejects_bad_airfield_id(self) -> None:
        op = self._clone_normandy()
        op["airfields"][0]["airfieldId"] = "nonexistent-airfield-xyz"
        errors = checker.validate_operation(op, "bad-af.json", self.catalogs)
        self.assertTrue(any("unknown airfieldId 'nonexistent-airfield-xyz'" in e for e in errors), errors)

    def test_rejects_bad_aircraft_id(self) -> None:
        op = self._clone_normandy()
        op["airfields"][0]["planeset"][0]["aircraftId"] = "ufo-mk99"
        errors = checker.validate_operation(op, "bad-ac.json", self.catalogs)
        self.assertTrue(any("unknown aircraftId 'ufo-mk99'" in e for e in errors), errors)

    def test_rejects_bad_loadout(self) -> None:
        op = self._clone_normandy()
        op["airfields"][0]["planeset"][0]["allowedLoadouts"].append("99x-nuclear-torpedo")
        errors = checker.validate_operation(op, "bad-loadout.json", self.catalogs)
        self.assertTrue(any("99x-nuclear-torpedo" in e for e in errors), errors)

        # Aircraft without loadouts.json (e.g. c47) must reject non-empty loadout names.
        op2 = self._clone_normandy()
        for af in op2["airfields"]:
            for plane in af["planeset"]:
                if plane["aircraftId"] == "c47":
                    plane["allowedLoadouts"] = ["1x500lb"]
                    break
        errors2 = checker.validate_operation(op2, "bad-c47-loadout.json", self.catalogs)
        self.assertTrue(any("1x500lb" in e and "c47" in e for e in errors2), errors2)

    def test_rejects_bad_facility_and_aaa_site_ids(self) -> None:
        op = self._clone_normandy()
        op["staticTargets"][0]["facilityId"] = 99999
        op["staticTargets"][0]["aaaSiteId"] = 88888
        errors = checker.validate_operation(op, "bad-target-ids.json", self.catalogs)
        self.assertTrue(any("unknown facilityId 99999" in e for e in errors), errors)
        self.assertTrue(any("unknown aaaSiteId 88888" in e for e in errors), errors)

    def test_rejects_inactive_date_for_airfields_facilities_and_aaa(self) -> None:
        # 1944-06-01: ALG A-1 (activeFrom 1944-06-08) & AAA 1012 (activeFrom 1944-06-08) not active yet.
        op_early = self._clone_normandy()
        op_early["missionDate"] = "1944-06-01"
        errors_early = checker.validate_operation(op_early, "early-date.json", self.catalogs)
        self.assertTrue(any("alg-a1-saint-pierre-du-mont" in e and "not active" in e for e in errors_early), errors_early)
        self.assertTrue(any("aaaSiteId 1012" in e and "not active" in e for e in errors_early), errors_early)

        # 1944-07-05: Cherbourg ammo depot 2002 (activeTo 1944-06-29) & AAA 1005 no longer active.
        op_late = self._clone_normandy()
        op_late["missionDate"] = "1944-07-05"
        errors_late = checker.validate_operation(op_late, "late-date.json", self.catalogs)
        self.assertTrue(any("facilityId 2002" in e and "not active" in e for e in errors_late), errors_late)
        self.assertTrue(any("aaaSiteId 1005" in e and "not active" in e for e in errors_late), errors_late)

    def test_rejects_missing_unlimited_aircraft_for_coalition(self) -> None:
        op = self._clone_normandy()
        for af in op["airfields"]:
            if af["coalition"] == "axis":
                for plane in af["planeset"]:
                    plane["maxStock"] = 4
                    plane["replenishSeconds"] = 600
        errors = checker.validate_operation(op, "no-unlimited.json", self.catalogs)
        self.assertTrue(any("coalition 'axis'" in e and "unlimited aircraft" in e for e in errors), errors)

    def test_rejects_bad_weather_preset_and_duplicate_operation_ids(self) -> None:
        op = self._clone_normandy()
        op["weather"]["preset"] = "made-up-preset-1944"
        errors = checker.validate_operation(op, "bad-weather.json", self.catalogs)
        self.assertTrue(any("weather.preset 'made-up-preset-1944'" in e for e in errors), errors)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            valid = self._clone_normandy()
            (tmp_dir / "a.json").write_text(json.dumps(valid), encoding="utf-8")
            (tmp_dir / "b.json").write_text(json.dumps(valid), encoding="utf-8")
            dir_errors, count = checker.validate_operations_dir(tmp_dir, self.catalogs)
            self.assertEqual(count, 2)
            self.assertTrue(any("duplicate operation id 'normandy-breakout-1944'" in e for e in dir_errors), dir_errors)

    def test_rejects_invalid_ao_bounds_and_missing_air_gate_object(self) -> None:
        op = self._clone_normandy()
        op["aoBounds"]["minLat"] = 52.0
        for af in op["airfields"]:
            if "air_gate" in af["spawnModes"]:
                af["airSpawnGate"] = None
        errors = checker.validate_operation(op, "bad-bounds-gate.json", self.catalogs)
        self.assertTrue(any("aoBounds latitude invalid" in e for e in errors), errors)
        self.assertTrue(any("airSpawnGate is null" in e for e in errors), errors)

    def test_rejects_unknown_target_airfield_id_and_excessive_sector_goal(self) -> None:
        op = self._clone_normandy()
        op["staticTargets"][0]["airfieldId"] = "missing-airfield-ref"
        op["coalitions"][0]["sectorGoal"] = 99
        errors = checker.validate_operation(op, "bad-refs.json", self.catalogs)
        self.assertTrue(any("unknown airfieldId 'missing-airfield-ref'" in e for e in errors), errors)
        self.assertTrue(any("sectorGoal" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
