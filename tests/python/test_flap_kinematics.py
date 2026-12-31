"""Regression gate for all-47 aircraft exterior flap kinematics (GLBs vs C# models).

Verifies C# source invariants unconditionally and runs exact triangle-plane slicing
across all 47 aircraft LOD0/LOD1/LOD2 GLBs whenever Git LFS binaries are present.
"""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_flap_kinematics as checker  # noqa: E402


class FlapKinematicsGateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.report = checker.audit_all()

    def test_no_global_csharp_invariant_errors(self) -> None:
        self.assertEqual(self.report["global_errors"], [])

    def test_all_47_aircraft_discovered_and_explicitly_configured(self) -> None:
        self.assertEqual(self.report["total"], 54)
        kin_map, errs = checker.parse_csharp_kinematics()
        self.assertEqual(errs, [])
        self.assertEqual(len(kin_map), 54)
        for aid, kin in kin_map.items():
            with self.subTest(aircraft=aid):
                self.assertNotEqual(kin["runtime_path"], "LegacyFallback")
                self.assertTrue(kin["explicit_flap_left"], f"{aid} must configure flapLeft explicitly")
                self.assertTrue(kin["explicit_flap_deg"], f"{aid} must configure flapMaxDeg explicitly")

    def test_all_checked_out_aircraft_flaps_pass_geometry_and_poke_through_gate(self) -> None:
        checked = [e for e in self.report["aircraft"] if not e.get("skipped_lfs")]
        if not checked:
            self.skipTest("Git LFS aircraft GLBs are not checked out in this workspace")
        for entry in checked:
            with self.subTest(aircraft=entry["aircraft"]):
                self.assertEqual(entry["errors"], [], f"{entry['aircraft']} failed: {entry['errors']}")
                self.assertTrue(entry["pass"])

    def test_lfs_pointer_stub_is_skipped_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            stub = Path(tmp) / "fake_lod0.glb"
            stub.write_text(
                "version https://git-lfs.github.com/spec/v1\noid sha256:0000\nsize 12345\n",
                encoding="utf-8",
            )
            self.assertFalse(checker.is_binary_glb(stub))

    def test_uncalibrated_bare_x_fails_p51d_gate(self) -> None:
        p51_glb = ROOT / "game/assets/aircraft/p51d-25/model/p51d-25_lod0.glb"
        if not checker.is_binary_glb(p51_glb):
            self.skipTest("Git LFS aircraft GLBs are not checked out in this workspace")
        bad_kin = {
            "runtime_path": "FleetLivingExterior",
            "profile_name": "ProfileP51d",
            "explicit_flap_left": True,
            "explicit_flap_deg": True,
            "flap_max_deg": 50.0,
            "FlapL": {"axis": [1.0, 0.0, 0.0], "pivot": [0.0, 0.0, 0.0]},
            "FlapR": {"axis": [1.0, 0.0, 0.0], "pivot": [0.0, 0.0, 0.0]},
            "overwrites_rest_basis": False,
        }
        res = checker.audit_aircraft("p51d-25", bad_kin)
        self.assertFalse(res["pass"])
        joined = "\n".join(res["errors"])
        self.assertIn("axis error", joined)
        self.assertIn("hinge detachment", joined)
        self.assertIn("upward poke-through", joined)


if __name__ == "__main__":
    unittest.main()
