"""Ratchet guarding against new bare GC.GetAllocatedBytesForCurrentThread() calls in tests.

Bare single-pass GC.GetAllocatedBytesForCurrentThread() brackets around hot loops are flaky under
parallel gate load due to .NET tiered-JIT OSR bookkeeping (~7 KiB once on the measuring thread;
see docs/wiki/pitfalls-and-gotchas.md and tests/IronSkies.FlightModel.Tests/AllocationProbe.cs).

New zero-allocation tests MUST use AllocationProbe.MinAllocatedBytes(...). Existing legacy files
are ratcheted below so counts can only go down as they migrate to AllocationProbe.
"""

from __future__ import annotations

from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
TESTS_DIR = ROOT / "tests"
BARE_ALLOC_RE = re.compile(r"\bGetAllocatedBytesForCurrentThread\s*\(")

# Legacy bare call counts outside AllocationProbe.cs (ratchet: decrease or delete entries as tests migrate).
LEGACY_BARE_CALLS: dict[str, int] = {
    "tests/IronSkies.FlightModel.Tests/AaaBatteryTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/AtmosphereModelTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/CloudFieldModelTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/CrewAutopilotHandoffTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/CrewNetProtocolTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/CrewStationControlModelTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/DamHydrologyTests.cs": 4,
    "tests/IronSkies.FlightModel.Tests/DetonationAudioSynthTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/EngineStartStopAndWeaponsTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/FleetCockpitLifeAndFxTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/FleetExhaustAndPropTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/GroundPlanComposerTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/GroundVehicleAndTrainTests.cs": 8,
    "tests/IronSkies.FlightModel.Tests/GunnerAmmoHeatTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/IcingTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/LandingGearRigTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/LocalAirTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/RailNetworkTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/RocketEngineModelTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/StrategicHazardTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/WeatherGeneratorTests.cs": 2,
    "tests/IronSkies.FlightModel.Tests/WeatherSchemaVersion3Tests.cs": 2,
}


def scan_bare_alloc_calls(tests_dir: Path = TESTS_DIR) -> dict[str, int]:
    """Return {repo-relative path: count} for GetAllocatedBytesForCurrentThread calls outside AllocationProbe.cs."""
    found: dict[str, int] = {}
    for cs in sorted(tests_dir.rglob("*.cs")):
        if cs.name == "AllocationProbe.cs":
            continue
        text = cs.read_text(encoding="utf-8")
        count = len(BARE_ALLOC_RE.findall(text))
        if count:
            found[cs.relative_to(ROOT).as_posix()] = count
    return found


class ZeroAllocProbeRatchetTests(unittest.TestCase):
    def test_no_new_bare_get_allocated_bytes_outside_allocation_probe(self) -> None:
        observed = scan_bare_alloc_calls()
        violations: list[str] = []
        for path, count in sorted(observed.items()):
            allowed = LEGACY_BARE_CALLS.get(path, 0)
            if count > allowed:
                violations.append(
                    f"{path}: {count} bare GetAllocatedBytesForCurrentThread() call(s) "
                    f"(ceiling {allowed}) — use AllocationProbe.MinAllocatedBytes(...) instead"
                )
        self.assertEqual(violations, [], "\n".join(violations))

    def test_legacy_ratchet_does_not_keep_migrated_files_stale(self) -> None:
        observed = scan_bare_alloc_calls()
        stale = [
            f"{path}: recorded {recorded}, actual {observed.get(path, 0)} — lower LEGACY_BARE_CALLS"
            for path, recorded in sorted(LEGACY_BARE_CALLS.items())
            if observed.get(path, 0) < recorded
        ]
        self.assertEqual(stale, [], "\n".join(stale))


if __name__ == "__main__":
    unittest.main()
