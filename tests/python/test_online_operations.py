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

    def test_shipped_normandy_logistics_links_cover_all_airfields_and_corridors(self) -> None:
        op = self.normandy_data
        links = op.get("logisticsLinks")
        self.assertIsInstance(links, list)
        self.assertGreaterEqual(len(links), 4)

        coalitions_present = {link["coalition"] for link in links}
        self.assertEqual(coalitions_present, {"allies", "axis"})

        corridors = {link["corridorKind"] for link in links}
        self.assertEqual(corridors, {"road", "rail", "sea"})

        expected_afs = {af["airfieldId"] for af in op["airfields"]}
        covered_afs = {af_id for link in links for af_id in link["targetAirfieldIds"]}
        self.assertEqual(covered_afs, expected_afs)

    def test_logistics_links_optional_when_omitted_and_valid_when_populated(self) -> None:
        op_no_links = self._clone_normandy()
        del op_no_links["logisticsLinks"]
        self.assertEqual(checker.validate_operation(op_no_links, "no-links.json", self.catalogs), [])

        op_with_links = self._clone_normandy()
        self.assertEqual(checker.validate_operation(op_with_links, "valid-links.json", self.catalogs), [])

    def test_rejects_bad_logistics_corridor_and_unknown_targets(self) -> None:
        op = self._clone_normandy()
        op["logisticsLinks"][0]["corridorKind"] = "airdrop"
        op["logisticsLinks"][0]["sourceTargetId"] = "nonexistent-depot"
        op["logisticsLinks"][0]["bridgeTargetId"] = "nonexistent-bridge"
        op["logisticsLinks"][1]["coalition"] = "neutral"
        errors = checker.validate_operation(op, "bad-link-targets.json", self.catalogs)
        self.assertTrue(any("invalid corridorKind 'airdrop'" in e for e in errors), errors)
        self.assertTrue(any("unknown sourceTargetId 'nonexistent-depot'" in e for e in errors), errors)
        self.assertTrue(any("unknown bridgeTargetId 'nonexistent-bridge'" in e for e in errors), errors)
        self.assertTrue(any("unknown coalition 'neutral'" in e for e in errors), errors)

    def test_rejects_unknown_and_wrong_coalition_logistics_airfields(self) -> None:
        op = self._clone_normandy()
        # Allies link referencing an unknown airfield and an Axis airfield.
        allies_link = next(link for link in op["logisticsLinks"] if link["coalition"] == "allies")
        allies_link["targetAirfieldIds"] = ["missing-strip", "caen-carpiquet", "caen-carpiquet"]
        errors = checker.validate_operation(op, "bad-link-afs.json", self.catalogs)
        self.assertTrue(any("unknown targetAirfieldId 'missing-strip'" in e for e in errors), errors)
        self.assertTrue(
            any("targetAirfieldId 'caen-carpiquet' belongs to coalition 'axis'" in e for e in errors),
            errors,
        )
        self.assertTrue(any("duplicate targetAirfieldId 'caen-carpiquet'" in e for e in errors), errors)

        op_empty_afs = self._clone_normandy()
        op_empty_afs["logisticsLinks"][0]["targetAirfieldIds"] = []
        errors_empty = checker.validate_operation(op_empty_afs, "empty-link-afs.json", self.catalogs)
        self.assertTrue(any("targetAirfieldIds must contain" in e for e in errors_empty), errors_empty)

    def test_rejects_non_positive_rate_short_repair_duplicate_id_and_missing_coalition(self) -> None:
        op = self._clone_normandy()
        op["logisticsLinks"][0]["nominalRatePerMinute"] = 0.0
        op["logisticsLinks"][0]["repairSeconds"] = 30
        op["logisticsLinks"][0]["railCuttable"] = "yes"
        op["logisticsLinks"][1]["id"] = op["logisticsLinks"][0]["id"]
        errors = checker.validate_operation(op, "bad-link-fields.json", self.catalogs)
        self.assertTrue(any("nominalRatePerMinute must be > 0" in e for e in errors), errors)
        self.assertTrue(any("repairSeconds must be >= 60" in e for e in errors), errors)
        self.assertTrue(any("railCuttable must be a boolean" in e for e in errors), errors)
        self.assertTrue(any("duplicate logistics link id" in e for e in errors), errors)

        op_neg_rate = self._clone_normandy()
        op_neg_rate["logisticsLinks"][0]["nominalRatePerMinute"] = -2.5
        errors_neg = checker.validate_operation(op_neg_rate, "neg-rate.json", self.catalogs)
        self.assertTrue(any("nominalRatePerMinute must be > 0" in e for e in errors_neg), errors_neg)

        op_one_side = self._clone_normandy()
        op_one_side["logisticsLinks"] = [
            link for link in op_one_side["logisticsLinks"] if link["coalition"] == "allies"
        ]
        errors_one_side = checker.validate_operation(op_one_side, "missing-axis-links.json", self.catalogs)
        self.assertTrue(
            any("logisticsLinks must define at least 1 link for coalition 'axis'" in e for e in errors_one_side),
            errors_one_side,
        )

        op_empty_links = self._clone_normandy()
        op_empty_links["logisticsLinks"] = []
        errors_empty_links = checker.validate_operation(op_empty_links, "empty-links.json", self.catalogs)
        self.assertTrue(
            any("at least 1 link for coalition 'allies'" in e for e in errors_empty_links),
            errors_empty_links,
        )
        self.assertTrue(
            any("at least 1 link for coalition 'axis'" in e for e in errors_empty_links),
            errors_empty_links,
        )


if __name__ == "__main__":
    unittest.main()
