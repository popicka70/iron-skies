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

    def test_all_nineteen_shipped_operations_and_eleven_playlists_validate_cleanly(self) -> None:
        errors, op_count, playlist_count = checker.validate_operations_and_playlists_dir(
            checker.DEFAULT_OPERATIONS_DIR,
            self.catalogs,
        )
        self.assertEqual(errors, [])
        self.assertEqual(op_count, 19)
        self.assertEqual(playlist_count, 11)

        playlist_path = checker.DEFAULT_OPERATIONS_DIR / "default-playlist.json"
        playlist = json.loads(playlist_path.read_text(encoding="utf-8"))
        self.assertEqual(playlist["version"], 1)
        self.assertEqual(playlist["id"], "default-playlist")
        self.assertTrue(playlist["title"].strip())
        self.assertIs(playlist["loop"], True)
        expected_theatre_order = [
            "battle-of-britain-1940",
            "el-alamein-1942",
            "kursk-belgorod-1943",
            "normandy-breakout-1944",
            "ardennes-winter-1944",
            "defense-of-the-reich-1945",
        ]
        expected_new_order = [
            "channel-fighter-sweep-1944",
            "kursk-air-supremacy-1943",
            "big-week-strategic-raids-1944",
            "blitz-london-swarm-defense-1940",
            "ruhr-bomber-swarm-defense-1945",
            "caen-scramble-1944",
        ]
        self.assertEqual(playlist["operations"], expected_theatre_order + expected_new_order)

        expected_catalogue_refs = {
            "battle-of-britain-1940": ({2006, 2008}, {1001, 1002, 1003}, "1940-08-15"),
            "el-alamein-1942": ({2009, 2010}, {1013, 1014}, "1942-10-23"),
            "kursk-belgorod-1943": ({2011, 2012}, {1015, 1016}, "1943-07-10"),
            "normandy-breakout-1944": ({2001, 2002}, {1004, 1005, 1012}, "1944-06-20"),
            "ardennes-winter-1944": ({2013, 2014}, {1017, 1018}, "1944-12-20"),
            "defense-of-the-reich-1945": ({2003, 2004, 2005}, {1007, 1008, 1009, 1010, 1011, 1019}, "1945-03-15"),
        }

        for op_slug in expected_theatre_order:
            op_path = checker.DEFAULT_OPERATIONS_DIR / f"{op_slug}.json"
            self.assertTrue(op_path.is_file(), f"Missing operation file {op_path}")
            op = json.loads(op_path.read_text(encoding="utf-8"))
            self.assertEqual(op["id"], op_slug)
            self.assertEqual(op["theatre"], "europe-1944")
            self.assertTrue(op["titleKey"].strip())
            self.assertTrue(op["briefingKey"].strip())
            self.assertEqual({c["id"] for c in op["coalitions"]}, {"allies", "axis"})

            # Both coalitions have >= 4 airfields and at least one strategic rear base.
            for cid in ("allies", "axis"):
                c_afs = [af for af in op["airfields"] if af["coalition"] == cid]
                self.assertGreaterEqual(len(c_afs), 4, f"{op_slug} coalition {cid} airfields")
                self.assertTrue(any(af["tier"] == "strategic" for af in c_afs), f"{op_slug} {cid} strategic")

            # Every operation airfield is fed by logisticsLinks.
            all_af_ids = {af["airfieldId"] for af in op["airfields"]}
            fed_af_ids = {af_id for link in op["logisticsLinks"] for af_id in link["targetAirfieldIds"]}
            self.assertEqual(fed_af_ids, all_af_ids, f"{op_slug} logistics coverage")

            exp_facs, exp_aaa, exp_date = expected_catalogue_refs[op_slug]
            self.assertEqual(op["missionDate"], exp_date)
            facs = {t["facilityId"] for t in op["staticTargets"] if t.get("facilityId", 0) > 0}
            aaas = {t["aaaSiteId"] for t in op["staticTargets"] if t.get("aaaSiteId", 0) > 0}
            self.assertTrue(exp_facs.issubset(facs), f"{op_slug} facilities {facs} missing {exp_facs}")
            self.assertTrue(exp_aaa.issubset(aaas), f"{op_slug} aaa {aaas} missing {exp_aaa}")

        # Verify the 6 Spec 0143/0147 mission-variety & Co-op operations + themed/pace playlists.
        expected_new_meta = {
            "caen-scramble-1944": ("fast_air_combat", "fast", "pvp", "allies"),
            "channel-fighter-sweep-1944": ("fast_air_combat", "fast", "pvp", "allies"),
            "kursk-air-supremacy-1943": ("fast_air_combat", "fast", "pvp", "allies"),
            "big-week-strategic-raids-1944": ("long_range_bomber", "long_term", "pvp", "allies"),
            "blitz-london-swarm-defense-1940": ("bomber_swarm_defense", "fast", "coop", "allies"),
            "ruhr-bomber-swarm-defense-1945": ("bomber_swarm_defense", "medium", "coop", "axis"),
        }
        for op_slug, (exp_profile, exp_pace, exp_mode, exp_coop_side) in expected_new_meta.items():
            op = json.loads((checker.DEFAULT_OPERATIONS_DIR / f"{op_slug}.json").read_text(encoding="utf-8"))
            self.assertEqual(op["missionProfile"], exp_profile)
            self.assertEqual(op["missionPace"], exp_pace)
            self.assertEqual(op["defaultPlayMode"], exp_mode)
            self.assertEqual(op["defaultCoopCoalition"], exp_coop_side)
            self.assertEqual(op["aiTuning"]["preferredDefaultSpawn"], "air_gate")
            # Defender / primary airfields all expose airborne air_gate spawn options.
            gate_afs = [af for af in op["airfields"] if "air_gate" in af["spawnModes"] and af["airSpawnGate"] is not None]
            self.assertGreaterEqual(len(gate_afs), 6, f"{op_slug} air_gate airfields")

        for themed_pl in (
            "fast-paced-playlist.json",
            "medium-paced-playlist.json",
            "long-term-playlist.json",
            "fast-combat-playlist.json",
            "bomber-ops-playlist.json",
            "coop-bomber-defense-playlist.json",
            "all-coop-playlist.json",
            "blitz-action-playlist.json",
            "blitz-solomons-playlist.json",
            "blitz-europe-playlist.json",
        ):
            self.assertTrue((checker.DEFAULT_OPERATIONS_DIR / themed_pl).is_file(), themed_pl)

        # Verify all 7 Spec 0185 Blitz Wave Defense operations (3 Solomons + 4 Europe).
        expected_blitz = {
            "blitz-munda-lagoon-1943": ("solomons-1942", "axis", 300),
            "blitz-guadalcanal-henderson-1942": ("solomons-1942", "allies", 300),
            "blitz-vila-kolombangara-1943": ("solomons-1942", "axis", 360),
            "blitz-normandy-beachhead-1944": ("europe-1944", "allies", 300),
            "blitz-kursk-prokhorovka-1943": ("europe-1944", "allies", 360),
            "blitz-dover-convoy-1940": ("europe-1944", "allies", 300),
            "blitz-ruhr-jabo-defense-1944": ("europe-1944", "axis", 360),
        }
        for op_slug, (exp_theatre, exp_coop_side, exp_dur) in expected_blitz.items():
            op = json.loads((checker.DEFAULT_OPERATIONS_DIR / f"{op_slug}.json").read_text(encoding="utf-8"))
            self.assertEqual(op["theatre"], exp_theatre)
            self.assertEqual(op["missionProfile"], "blitz_wave_defense")
            self.assertEqual(op["missionPace"], "blitz")
            self.assertEqual(op["defaultPlayMode"], "coop")
            self.assertEqual(op["defaultCoopCoalition"], exp_coop_side)
            self.assertEqual(op["durationSeconds"], exp_dur)
            self.assertEqual(op["debriefSeconds"], 10)
            self.assertEqual(op["aiTuning"]["aaaIntensity"], "light")
            self.assertIs(op["aiTuning"]["autoRespawn"], True)
            self.assertIs(op["aiTuning"]["missionAssignedAircraft"], True)
            self.assertIs(op["aiTuning"]["autoDeployOnJoin"], True)

        # Verify Kursk uses the newly added Tier-1/2 VVS & Luftwaffe operational airfields.
        kursk = json.loads((checker.DEFAULT_OPERATIONS_DIR / "kursk-belgorod-1943.json").read_text(encoding="utf-8"))
        kursk_afs = {af["airfieldId"] for af in kursk["airfields"]}
        self.assertTrue(
            {"kursk-vostochny", "oboyan-steppe", "shchigry-field", "korocha-steppe", "belgorod-mikoyanovka", "kharkiv-rogan"}.issubset(kursk_afs)
        )

    def test_rejects_invalid_mission_profile_play_mode_coop_side_and_ai_tuning(self) -> None:
        op = self._clone_normandy()
        op["missionProfile"] = "arcade_dogfight"
        op["missionPace"] = "hyper_fast"
        op["defaultPlayMode"] = "battle_royale"
        op["defaultCoopCoalition"] = "neutral"
        op["aiTuning"] = {
            "bomberWaveSize": 0,
            "maxConcurrentBomberWaves": 2,
            "bomberAttackerCoalition": "mars",
            "airCombatTempoMultiplier": 9.0,
            "airKillTicketDrain": 250,
            "preferredDefaultSpawn": "carrier_deck",
        }
        errors = checker.validate_operation(op, "bad-modes.json", self.catalogs)
        self.assertTrue(any("invalid missionProfile" in e for e in errors), errors)
        self.assertTrue(any("invalid defaultPlayMode" in e for e in errors), errors)
        self.assertTrue(any("defaultCoopCoalition" in e for e in errors), errors)
        self.assertTrue(any("bomberWaveSize must be >= 1" in e for e in errors), errors)
        self.assertTrue(any("bomberAttackerCoalition" in e for e in errors), errors)
        self.assertTrue(any("airCombatTempoMultiplier" in e for e in errors), errors)
        self.assertTrue(any("airKillTicketDrain" in e for e in errors), errors)
        self.assertTrue(any("preferredDefaultSpawn" in e for e in errors), errors)

    def test_rejects_playlist_missing_duplicate_empty_and_invalid_fields(self) -> None:
        known = {"normandy-breakout-1944", "battle-of-britain-1940"}

        missing = {
            "version": 1,
            "id": "bad-missing",
            "title": "Missing Operation",
            "loop": True,
            "operations": ["normandy-breakout-1944", "stalingrad-1942"],
        }
        errs_missing = checker.validate_playlist(missing, "bad-missing-playlist.json", known)
        self.assertTrue(any("unknown operation id 'stalingrad-1942'" in e for e in errs_missing), errs_missing)

        dup = {
            "version": 1,
            "id": "bad-dup",
            "title": "Duplicate Operation",
            "loop": True,
            "operations": ["normandy-breakout-1944", "normandy-breakout-1944"],
        }
        errs_dup = checker.validate_playlist(dup, "bad-dup-playlist.json", known)
        self.assertTrue(any("duplicate operation id 'normandy-breakout-1944'" in e for e in errs_dup), errs_dup)

        empty = {
            "version": 1,
            "id": "bad-empty",
            "title": "Empty Playlist",
            "loop": False,
            "operations": [],
        }
        errs_empty = checker.validate_playlist(empty, "bad-empty-playlist.json", known)
        self.assertTrue(any("non-empty list" in e for e in errs_empty), errs_empty)

        bad_meta = {
            "version": 2,
            "id": "bad meta",
            "title": "",
            "loop": "yes",
            "operations": ["normandy-breakout-1944"],
        }
        errs_meta = checker.validate_playlist(bad_meta, "bad-meta-playlist.json", known)
        self.assertTrue(any("playlist version must be 1" in e for e in errs_meta), errs_meta)
        self.assertTrue(any("playlist id must be a non-empty slug" in e for e in errs_meta), errs_meta)
        self.assertTrue(any("playlist title must be a non-empty string" in e for e in errs_meta), errs_meta)
        self.assertTrue(any("playlist loop must be a boolean" in e for e in errs_meta), errs_meta)

        # Directory-level check catches broken playlist alongside valid operation file.
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            (tmp_dir / "normandy-breakout-1944.json").write_text(
                json.dumps(self._clone_normandy()), encoding="utf-8"
            )
            (tmp_dir / "custom-playlist.json").write_text(json.dumps(missing), encoding="utf-8")
            dir_errors, op_count, pl_count = checker.validate_operations_and_playlists_dir(tmp_dir, self.catalogs)
            self.assertEqual(op_count, 1)
            self.assertEqual(pl_count, 1)
            self.assertTrue(any("stalingrad-1942" in e for e in dir_errors), dir_errors)

    def test_rejects_short_strategic_runway_oob_targets_missing_keys_and_no_loadouts_aircraft(self) -> None:
        op = self._clone_normandy()
        op["titleKey"] = ""
        op["briefingKey"] = "   "
        # gb-redhill-aerodrome has 900 m runway -> invalid for strategic tier (>= 1400 m).
        op["airfields"][5]["airfieldId"] = "gb-redhill-aerodrome"
        op["sectors"][0]["airfieldIds"][2] = "gb-redhill-aerodrome"
        op["logisticsLinks"][3]["targetAirfieldIds"][2] = "gb-redhill-aerodrome"
        # Static target far outside AO bounds.
        op["staticTargets"][0]["lat"] = 35.0
        op["staticTargets"][0]["lon"] = 18.0
        # Aircraft without loadouts.json (spitfire-mk2a) rejects non-empty loadout names.
        op["airfields"][0]["planeset"][0] = {
            "aircraftId": "spitfire-mk2a",
            "allowedLoadouts": ["1x500lb"],
            "maxStock": -1,
            "replenishSeconds": 0,
        }
        errors = checker.validate_operation(op, "phase4-neg.json", self.catalogs)
        self.assertTrue(any("titleKey must be a non-empty string" in e for e in errors), errors)
        self.assertTrue(any("briefingKey must be a non-empty string" in e for e in errors), errors)
        self.assertTrue(any("below minimum 1400 m for tier 'strategic'" in e for e in errors), errors)
        self.assertTrue(any("lies outside aoBounds" in e for e in errors), errors)
        self.assertTrue(any("spitfire-mk2a" in e and "1x500lb" in e for e in errors), errors)

        # Coalition with air_gate-only spawns (zero ground-spawnable airfields) must fail.
        op_air_only = self._clone_normandy()
        for af in op_air_only["airfields"]:
            if af["coalition"] == "axis":
                af["spawnModes"] = ["air_gate"]
                af["airSpawnGate"] = {
                    "lat": 49.05,
                    "lon": 1.45,
                    "altitudeM": 4500.0,
                    "headingDeg": 285.0,
                    "speedMs": 105.0,
                }
        errs_air_only = checker.validate_operation(op_air_only, "air-only.json", self.catalogs)
        self.assertTrue(any("ground-spawnable airfield" in e for e in errs_air_only), errs_air_only)

    def test_rejects_unflyable_heavy_weather_and_fog_presets_in_online_operations(self) -> None:
        # Normandy Overlord storm front: low vis + low ceiling + 13 m/s gale + heavy rain + thunderstorms.
        op_storm = self._clone_normandy()
        op_storm["weather"]["preset"] = "06-normandy-overlord-front"
        errs_storm = checker.validate_operation(op_storm, "storm.json", self.catalogs)
        self.assertTrue(any("not VFR-flyable" in e for e in errs_storm), errs_storm)
        self.assertTrue(any("surface wind" in e for e in errs_storm), errs_storm)
        self.assertTrue(any("heavy precipitation" in e for e in errs_storm), errs_storm)

        # Ardennes freezing fog: 0.9 km visibility and 0 m ground fog ceiling.
        ardennes = json.loads(
            (checker.DEFAULT_OPERATIONS_DIR / "ardennes-winter-1944.json").read_text(encoding="utf-8")
        )
        ardennes["weather"]["preset"] = "12-continental-freezing-fog"
        errs_fog = checker.validate_operation(ardennes, "fog.json", self.catalogs)
        self.assertTrue(any("not VFR-flyable" in e for e in errs_fog), errs_fog)
        self.assertTrue(any("low ceiling/fog" in e for e in errs_fog), errs_fog)

        # Battle of Britain post-front convective cell sitting directly on RAF Manston.
        bob = json.loads(
            (checker.DEFAULT_OPERATIONS_DIR / "battle-of-britain-1940.json").read_text(encoding="utf-8")
        )
        bob["weather"]["preset"] = "08-postfront-convective-streets"
        errs_bob = checker.validate_operation(bob, "bob-convective.json", self.catalogs)
        self.assertTrue(any("heavy precipitation" in e or "thunderstorm" in e for e in errs_bob), errs_bob)

        # Defense of the Reich spring high has 4 km / 120 m Rhine morning mist over Cologne.
        reich = json.loads(
            (checker.DEFAULT_OPERATIONS_DIR / "defense-of-the-reich-1945.json").read_text(encoding="utf-8")
        )
        reich["weather"]["preset"] = "03-continental-spring-high"
        errs_reich = checker.validate_operation(reich, "reich-mist.json", self.catalogs)
        self.assertTrue(any("not VFR-flyable" in e for e in errs_reich), errs_reich)

    def test_rejects_blitz_wave_defense_constraint_violations(self) -> None:
        munda_path = checker.DEFAULT_OPERATIONS_DIR / "blitz-munda-lagoon-1943.json"
        op = json.loads(munda_path.read_text(encoding="utf-8"))
        self.assertEqual(checker.validate_operation(op, "munda-ok.json", self.catalogs), [])

        bad = copy.deepcopy(op)
        bad["durationSeconds"] = 600
        bad["debriefSeconds"] = 45
        bad["aiTuning"]["aaaIntensity"] = "heavy"
        bad["aiTuning"]["autoRespawn"] = False
        bad["aiTuning"]["missionAssignedAircraft"] = False
        # Push defender air gate far (> 40 s) and too high (> 2500 m).
        bad["airfields"][0]["airSpawnGate"]["lat"] = -8.10
        bad["airfields"][0]["airSpawnGate"]["lon"] = 157.05
        bad["airfields"][0]["airSpawnGate"]["altitudeM"] = 4200.0
        errs = checker.validate_operation(bad, "bad-blitz.json", self.catalogs)
        self.assertTrue(any("durationSeconds must be in [300, 360]" in e for e in errs), errs)
        self.assertTrue(any("debriefSeconds must be in [5, 20]" in e for e in errs), errs)
        self.assertTrue(any("aaaIntensity must be 'light' or 'off'" in e for e in errs), errs)
        self.assertTrue(any("autoRespawn == true" in e for e in errs), errs)
        self.assertTrue(any("missionAssignedAircraft == true" in e for e in errs), errs)
        self.assertTrue(any("must be 500..2500 m" in e for e in errs), errs)
        self.assertTrue(any("> 40s" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
