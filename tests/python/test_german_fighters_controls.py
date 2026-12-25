"""Regression tests for German fighter cockpit controls, [see_through] configs, and exterior kinematics."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import audit_german_fighters_controls as audit  # noqa: E402


class GermanFightersControlsAndKinematicsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = audit.audit_all()

    def test_global_gear_stowed_contract_nodes_wired(self) -> None:
        self.assertEqual(self.report["global_errors"], [])

    def test_all_nine_german_fighters_pass_controls_and_kinematics_audit(self) -> None:
        self.assertEqual(len(self.report["aircraft"]), 9)
        for entry in self.report["aircraft"]:
            with self.subTest(aircraft=entry["aircraft"]):
                self.assertEqual(entry["errors"], [], f"{entry['aircraft']} audit failed: {entry['errors']}")
                self.assertTrue(entry["pass"])

    def test_every_german_fighter_has_live_see_through_deck_match(self) -> None:
        for entry in self.report["aircraft"]:
            with self.subTest(aircraft=entry["aircraft"]):
                self.assertTrue(entry.get("see_through_decks"), f"{entry['aircraft']} matched no see_through deck")

    def test_bf109_auxiliary_pressure_and_mw50_needles_are_bound(self) -> None:
        cs = audit.parse_csharp_sources()
        for needle in ("NeedlePressureOil", "NeedlePressureFuel", "NeedleMW50"):
            self.assertIn(needle, cs["bound_needles"])

    def test_lever_tip_helper_detects_inverted_forward_sidewall_lever(self) -> None:
        # Forward-pointing lever (y=+0.026, z=-0.042): +25 deg tips UP, -25 deg tips DOWN.
        tip_up = audit._lever_tip_y_after_x_rot(0.026, -0.042, 25.0)
        tip_down = audit._lever_tip_y_after_x_rot(0.026, -0.042, -25.0)
        self.assertGreater(tip_up, tip_down)

    def test_all_wheeled_german_fighters_export_required_gear_stowed_across_lods(self) -> None:
        by_id = {entry["aircraft"]: entry for entry in self.report["aircraft"]}
        for aid, required in audit.REQUIRED_GEAR_STOWED.items():
            with self.subTest(aircraft=aid):
                self.assertEqual(tuple(by_id[aid]["gear_stowed_present"]), required)


if __name__ == "__main__":
    unittest.main()
