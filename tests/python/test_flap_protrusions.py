"""Regression tests for fleet-wide deployed-flap protrusion checks."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import check_flap_protrusions as cfp  # noqa: E402


class TestFlapProtrusions(unittest.TestCase):
    """Ensure deploying flaps across the entire fleet exposes zero protruding static geometry."""

    def test_fleet_has_zero_flap_protrusions_lod0(self) -> None:
        report = cfp.audit_all(all_lods=False, repo_root=ROOT)
        self.assertEqual(report["global_errors"], [])
        self.assertGreaterEqual(report["total"], 54)
        failures = [
            f"{e['aircraft']}: {e['protrusions']}"
            for e in report["aircraft"]
            if not e["pass"]
        ]
        self.assertTrue(
            report["pass"],
            "Deployed flaps expose protruding static structures:\n" + "\n".join(failures),
        )

    def test_repaired_multi_engine_and_fairing_aircraft_clean_across_all_lods(self) -> None:
        repaired = [
            "ar234-b2",
            "b17g",
            "b24j",
            "b25j",
            "bf110-g4",
            "c47",
            "fw190-a8",
            "fw190-d9",
            "halifax-b3",
            "he111-h16",
            "ju88-a4",
            "lancaster-b1",
            "p38j",
            "spitfire-mk9",
            "spitfire-mk14",
        ]
        report = cfp.audit_all(aircraft_filter=repaired, all_lods=True, repo_root=ROOT)
        self.assertEqual(report["global_errors"], [])
        failures = [
            f"{e['aircraft']}: {e['protrusions']}"
            for e in report["aircraft"]
            if not e["pass"]
        ]
        self.assertTrue(
            report["pass"],
            "Repaired aircraft have flap protrusions on LOD0/1/2:\n" + "\n".join(failures),
        )


if __name__ == "__main__":
    unittest.main()
