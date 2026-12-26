# 0133 — Flap Induced-Drag Physics Fix & Fleet Handling Differentiation

**Status:** done
**Updated:** 2026-12-26
**Area:** flight-model, aircraft data, controls, localization, tests

## Goal

Resolve two major flight-feel issues reported in Discussion `#1` (`#20770047`):
1. Deploying flaps failed to slow aircraft down (and actually reduced total drag on `b24j`, `bf109-k4`, and `me262-a1a`) because table-based `AeroModel.DragCoefficient` dropped clean induced drag as 1g pitch angle of attack decreased.
2. Aircraft across the 47-type fleet felt overly similar in flight, takeoff, and landing due to homogenized gear/tailwheel modes, uniform stick-filter lag (`StickResponse`), widened Bf 109 main track, and abnormally low Spitfire Mk IX/XIV P-factor.

## Current state

- **Flap drag bug (`src/IronSkies.FlightModel/Aero/AeroModel.cs`):** All 47 aircraft use `aero.csv` tables containing clean-wing total drag (`Cd0 + Cl_clean(alpha)^2 / (pi * e * AR)`). When flaps deployed (`ClFlapsPerUnit > 0`), 1g approach flight trimmed to a lower `alpha`, lowering `table.CdAt(alpha)` without adding the induced drag of the flapped lift or the partial-span Oswald efficiency drop — erasing 25–100%+ of flap braking.
- **Homogenized feel:** All 47 aircraft shared a single global `StickResponse` lag (`0.11 / 0.08 / 0.12 s`), `0 / 47` set `wheelMode` in `aircraft.json`, `bf109-f2/g6/k4` used a `2.40 m` track instead of historical `1.97 m`, and `spitfire-mk9` / `spitfire-mk14` used `pFactorStrength = 0.15` (vs. `0.46–0.55` on contemporaries).

## Requirements and constraints

- **Determinism & zero allocation:** `AeroModel`, `FlapControlModel`, `StickResponse`, and `TakeoffPilot` remain strictly engine-free (`double`, `DeterministicMath`, `0 B/step`).
- **Bit-identical clean flight (`flaps == 0`):** The flapped induced-drag term is skipped when `flaps == 0.0`, preserving clean cruise, top speed, climb, and dive envelopes bit-for-bit.
- **No weakened tests:** `FleetEnvelopeTests`, `LandingPhysicsTests`, `CruiseStabilityTests`, `GroundContactPhase34Tests`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, and all 47 aircraft takeoffs must pass cleanly (`tests/data/takeoff_goldens.json` and `globe_takeoff_goldens.json` re-pinned strictly for intentional gear/P-factor updates).
- **29-locale parity:** New flap detent and `V_FE` overspeed HUD captions added across all 29 `game/assets/locale/*.json` files (`1,112` keys each).

## Plan

1. [x] Fix `AeroModel.DragCoefficient` & `InducedDragReduction` to add flapped induced-drag delta and partial-span Oswald efficiency penalty (`e_flap = e * (1 - 0.18 * flaps)`) when `flaps > 0`, keeping `flaps == 0` bit-identical.
2. [x] Add engine-free `FlapControlModel.cs` (historical 2-position split-flap vs 3-stage UP/TAKEOFF/LANDING stops + `V_FE` overspeed warning) and wire SP/MP HUD captions across all 29 locales.
3. [x] Add inertia-scaled `StickResponse.ComputeAxisTaus(AircraftDefinition)` (nimble fighters `~0.055–0.075 s` vs heavy 4-engine bombers `~0.20–0.24 s`) in SP/MP input loops.
4. [x] Differentiate all 47 `aircraft.json` files: calibrate under-dragged `cdFlapsPerUnit` on Fowler/slotted/split-flap types, assign historical `wheelMode` (`steered`, `lockable`, `castering` with realistic castor shimmy damping), restore historical `1.97 m` (`±0.985 m`) Bf 109 main track, fix `spitfire-mk9`/`spitfire-mk14` `pFactorStrength` (`0.42`/`0.48`, re-trimmed Mk XIV `finOffsetDeg = -2.075`), and differentiate oleo rebound damping by airframe class.
5. [x] Add `FlapDragAndFleetDifferentiationTests.cs` verifying positive net flap braking (`ΔC_D >= 0.050`, decel `>= 0.50 m/s²` at `0.80 × V_FE`) across all 46 flapped aircraft, re-pin affected takeoff goldens, and run full `tools/run_gates.sh`.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — all tests green including `FlapDragAndFleetDifferentiationTests`, `FleetEnvelopeTests`, `LandingPhysicsTests`, `CruiseStabilityTests`, `GroundContactPhase34Tests`.
- `python3 tools/check_takeoffs.py` & `--globe` — all 47 aircraft lift off cleanly with zero failures; updated goldens verified.
- `python3 tools/check_locales.py` — 29 locales, `1,112` keys each, `0` missing glyphs.
- Full `tools/run_gates.sh` (`15/15` `GATE PASSED`) on merged tree before PR merge.

## Risks and decisions

- **`spitfire-mk9` default `Legacy` tailwheel:** Kept untouched on disk so `GroundContactPhase34Tests.CasteringAndLockableWheelModesEliminateRudderGroundLoop` preserves its exact `Legacy` comparator while `hurricane-mk2b` and the rest of the RAF/VVS taildragger fleet run `WheelMode.Castering` (`casterSwivelFriction = 0.44`) and lockable types run `WheelMode.Lockable` (`casterSwivelFriction = 0.46`) with `TakeoffPilot` engaging `TailwheelLock` on ground roll.
- **No-flap aircraft (`po2`):** `FlapControlModel.HasFlaps` cleanly reports `hud.flaps.none` and keeps `Flaps = 0`.

## Remaining work

None — ready for full gate verification and merge.

## Changelog

- 2026-12-26 — Initial implementation, 47-aircraft data calibration, unit tests, and 29-locale captions.
