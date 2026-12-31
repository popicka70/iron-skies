"""Unit tests for tools/check_damage_data.py (Spec 0160 §4 47-aircraft audit gate)."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import check_damage_data as cdd  # noqa: E402


def _load_pair(ac_id: str) -> tuple[dict, dict]:
    ac_dir = ROOT / "game" / "assets" / "aircraft" / ac_id
    return (
        json.loads((ac_dir / "aircraft.json").read_text(encoding="utf-8")),
        json.loads((ac_dir / "damage.json").read_text(encoding="utf-8")),
    )


class CheckDamageDataTests(unittest.TestCase):
    def test_real_fleet_passes_47_of_47_with_zero_errors(self) -> None:
        passed, total, errors = cdd.audit_fleet(ROOT)
        self.assertEqual(total, 52)
        self.assertEqual(errors, [])
        self.assertEqual(passed, 52)

        proc = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "check_damage_data.py")],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.strip(), "52/52 PASS, 0 errors")

    def test_check1_catches_missing_or_misclassified_cooling_and_governor(self) -> None:
        ac_fw, dmg_fw = _load_pair("fw190-a8")
        bad_radial = copy.deepcopy(ac_fw)
        bad_radial["coolingType"] = "liquid"
        errs = cdd.audit_aircraft("fw190-a8", bad_radial, dmg_fw)
        self.assertTrue(any("[check 1]" in e and "radial" in e for e in errs), errs)

        ac_tempest, dmg_tempest = _load_pair("tempest-v")
        bad_sabre = copy.deepcopy(ac_tempest)
        bad_sabre["coolingType"] = "air"
        errs = cdd.audit_aircraft("tempest-v", bad_sabre, dmg_tempest)
        self.assertTrue(any("[check 1]" in e and "Sabre" in e for e in errs), errs)

        bad_gov = copy.deepcopy(ac_tempest)
        bad_gov["propGovernorType"] = "magic_governor"
        errs = cdd.audit_aircraft("tempest-v", bad_gov, dmg_tempest)
        self.assertTrue(any("[check 1]" in e and "propGovernorType" in e for e in errs), errs)

        ac_jet, dmg_jet = _load_pair("ar234-b2")
        bad_jet_gov = copy.deepcopy(ac_jet)
        bad_jet_gov["propGovernorType"] = "electric"
        errs = cdd.audit_aircraft("ar234-b2", bad_jet_gov, dmg_jet)
        self.assertTrue(any("[check 1]" in e and "propGovernorType='none'" in e for e in errs), errs)

    def test_check2_catches_fuel_sum_mismatch_and_phantom_wing_tanks(self) -> None:
        ac_spit, dmg_spit = _load_pair("spitfire-mk9")

        bad_sum = copy.deepcopy(ac_spit)
        bad_sum["fuelTanks"][0]["capacityKg"] += 5.0
        if "initialKg" in bad_sum["fuelTanks"][0]:
            bad_sum["fuelTanks"][0]["initialKg"] += 5.0
        errs = cdd.audit_aircraft("spitfire-mk9", bad_sum, dmg_spit)
        self.assertTrue(any("[check 2]" in e and "fuelMassKg" in e for e in errs), errs)

        bad_phantom = copy.deepcopy(dmg_spit)
        bad_phantom["volumes"].append({
            "partId": "FuelTankWingL",
            "center": [0.1, -1.5, 0.0],
            "halfExtents": [0.4, 0.4, 0.2],
            "armorMmRha": 1.2,
            "structuralHp": 40.0,
            "selfSealing": True,
        })
        errs = cdd.audit_aircraft("spitfire-mk9", ac_spit, bad_phantom)
        self.assertTrue(any("[check 2]" in e and "phantom" in e for e in errs), errs)

    def test_check3_catches_archetype_hitboxes_and_cooler_mismatches(self) -> None:
        ac_spit, dmg_spit = _load_pair("spitfire-mk9")

        bad_arch = copy.deepcopy(dmg_spit)
        bad_arch["structuralArchetype"] = "TitaniumComposite"
        errs = cdd.audit_aircraft("spitfire-mk9", ac_spit, bad_arch)
        self.assertTrue(any("[check 3]" in e and "structuralArchetype" in e for e in errs), errs)

        no_prop = copy.deepcopy(dmg_spit)
        no_prop["volumes"] = [v for v in no_prop["volumes"] if v.get("partId") != "Propeller0"]
        errs = cdd.audit_aircraft("spitfire-mk9", ac_spit, no_prop)
        self.assertTrue(any("[check 3]" in e and "Propeller0" in e for e in errs), errs)

        no_rad = copy.deepcopy(dmg_spit)
        no_rad["subSystemVolumes"] = [sv for sv in no_rad["subSystemVolumes"] if sv.get("subSystem") != "Radiator"]
        errs = cdd.audit_aircraft("spitfire-mk9", ac_spit, no_rad)
        self.assertTrue(any("[check 3]" in e and "Radiator" in e for e in errs), errs)

        # Air-cooled radial with a forbidden Radiator hitbox must fail.
        ac_b17, dmg_b17 = _load_pair("b17g")
        bad_radial_rad = copy.deepcopy(dmg_b17)
        bad_radial_rad["subSystemVolumes"].append({
            "partId": "Engine0",
            "subSystem": "Radiator",
            "engineIndex": 0,
            "center": [2.0, -3.2, 1.0],
            "halfExtents": [0.2, 0.2, 0.1],
        })
        errs = cdd.audit_aircraft("b17g", ac_b17, bad_radial_rad)
        self.assertTrue(any("[check 3]" in e and "must not have liquid Radiator" in e for e in errs), errs)

        # Jets & rockets are properly exempted from Propeller* and liquid Radiator hitboxes.
        ac_me163, dmg_me163 = _load_pair("me163-b1a")
        self.assertEqual(cdd.audit_aircraft("me163-b1a", ac_me163, dmg_me163), [])
        ac_me262, dmg_me262 = _load_pair("me262-a1a")
        self.assertEqual(cdd.audit_aircraft("me262-a1a", ac_me262, dmg_me262), [])

    def test_check4_catches_extinguisher_bounds_and_ullage_inerting(self) -> None:
        ac_spit, dmg_spit = _load_pair("spitfire-mk9")
        bad_fighter_ext = copy.deepcopy(ac_spit)
        bad_fighter_ext["extinguisherType"] = "co2"
        bad_fighter_ext["extinguisherCharges"] = 1
        errs = cdd.audit_aircraft("spitfire-mk9", bad_fighter_ext, dmg_spit)
        self.assertTrue(any("[check 4]" in e for e in errs), errs)

        ac_lanc, dmg_lanc = _load_pair("lancaster-b1")
        bad_bomber_ext = copy.deepcopy(ac_lanc)
        bad_bomber_ext["extinguisherCharges"] = 0
        errs = cdd.audit_aircraft("lancaster-b1", bad_bomber_ext, dmg_lanc)
        self.assertTrue(any("[check 4]" in e for e in errs), errs)

        ac_yak3, dmg_yak3 = _load_pair("yak3")
        bad_inert = copy.deepcopy(ac_yak3)
        bad_inert["hasUllageInerting"] = False
        errs = cdd.audit_aircraft("yak3", bad_inert, dmg_yak3)
        self.assertTrue(any("[check 4]" in e and "hasUllageInerting" in e for e in errs), errs)

    def test_check5_catches_invalid_aero_decomposition_and_shader_registrations(self) -> None:
        ac_spit, dmg_spit = _load_pair("spitfire-mk9")
        bad_cma = copy.deepcopy(ac_spit)
        bad_cma["cmaWingBody"] = -0.95
        errs = cdd.audit_aircraft("spitfire-mk9", bad_cma, dmg_spit)
        self.assertTrue(any("[check 5]" in e and "cmaWingBody" in e for e in errs), errs)

        bad_cnb = copy.deepcopy(ac_spit)
        bad_cnb["cnbFuselage"] = 0.50
        errs = cdd.audit_aircraft("spitfire-mk9", bad_cnb, dmg_spit)
        self.assertTrue(any("[check 5]" in e and "cnbFuselage" in e for e in errs), errs)

        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp)
            (fake / "LICENSE-ASSETS.md").write_text("Protected\n", encoding="utf-8")
            (fake / "docs").mkdir(parents=True)
            (fake / "game" / "assets" / "shaders").mkdir(parents=True)
            (fake / "game" / "assets" / "shaders" / "airframe_damaged.gdshader").write_text(
                "// Protected project-original shader (ADR-0015)\n", encoding="utf-8"
            )
            (fake / "game" / "assets" / "shaders" / "spitfire_condensation.gdshader").write_text(
                "// Protected project-original shader (ADR-0015)\n", encoding="utf-8"
            )
            reg = fake / "docs" / "assets-and-licensing.md"
            reg.write_text(
                "airframe_damaged.gdshader\nspitfire_condensation.gdshader\n",
                encoding="utf-8",
            )
            # Existing shaders registered, optional Spec 0160 shaders absent -> PASS.
            self.assertEqual(cdd.audit_shaders(fake), [])

            # Optional Spec 0160 shader added without registration -> FAIL.
            oil_shader = fake / "game" / "assets" / "shaders" / "canopy_oil.gdshaderinc"
            oil_shader.write_text("// Protected project-original shader (ADR-0015)\n", encoding="utf-8")
            errs = cdd.audit_shaders(fake)
            self.assertTrue(any("canopy_oil.gdshaderinc" in e and "not registered" in e for e in errs), errs)

            # Once registered -> PASS.
            reg.write_text(reg.read_text(encoding="utf-8") + "canopy_oil.gdshaderinc\n", encoding="utf-8")
            self.assertEqual(cdd.audit_shaders(fake), [])

            # Missing ADR-0015 header -> FAIL.
            oil_shader.write_text("// plain shader\n", encoding="utf-8")
            errs = cdd.audit_shaders(fake)
            self.assertTrue(any("missing ADR-0015 Protected header" in e for e in errs), errs)


if __name__ == "__main__":
    unittest.main()
