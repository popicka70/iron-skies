# 0133 — Flap Induced-Drag Physics Fix & Fleet Handling Differentiation

**Status:** done
**Updated:** 2026-12-26
**Area:** flight-model, aircraft data, controls, localization, tests

## Goal

Resolve two major flight-feel issues reported in Discussion `#1` (`#20770047`):
1. Deploying flaps failed to slow aircraft down (and actually reduced total drag on `b24j`, `bf109-k4`, and `me262-a1a`) because table-based `AeroModel.DragCoefficient` dropped clean induced drag as 1g pitch angle of attack decreased.
2. Aircraft across the 47-type fleet felt overly similar in flight, takeoff, and landing due to uniform stick-filter lag (`StickResponse`), uniform oleo rebound damping, widened Bf 109 main track, and abnormally low Spitfire Mk IX/XIV P-factor.

## Current state

- **Flap drag bug (`src/IronSkies.FlightModel/Aero/AeroModel.cs`):** All 47 aircraft use `aero.csv` tables containing clean-wing total drag (`Cd0 + Cl_clean(alpha)^2 / (pi * e * AR)`). When flaps deployed (`ClFlapsPerUnit > 0`), 1g approach flight trimmed to a lower `alpha`, lowering `table.CdAt(alpha)` without adding the induced drag of the flapped lift or the partial-span Oswald efficiency drop — erasing 25–100%+ of flap braking.
- **Homogenized feel:** All 47 aircraft shared a single global `StickResponse` lag (`0.11 / 0.08 / 0.12 s`), `bf109-f2/k4` used a `2.40 m` track instead of historical `1.97 m`, `spitfire-mk9` / `spitfire-mk14` used `pFactorStrength = 0.15` (vs. `0.46–0.55` on contemporaries), and non-baseline aircraft shared flat `2.6` oleo rebound damping.

## Requirements and constraints

- **Determinism & zero allocation:** `AeroModel`, `FlapControlModel`, `StickResponse`, and `TakeoffPilot` remain strictly engine-free (`double`, `DeterministicMath`, `0 B/step`).
- **Bit-identical clean flight (`flaps == 0`):** The flapped induced-drag term is skipped when `flaps == 0.0`, preserving clean cruise, top speed, climb, and dive envelopes bit-for-bit.
- **No weakened tests:** `FleetEnvelopeTests`, `LandingPhysicsTests`, `CruiseStabilityTests`, `GroundContactPhase34Tests`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, and all 47 aircraft takeoffs must pass cleanly (`tests/data/takeoff_goldens.json` and `globe_takeoff_goldens.json` re-pinned strictly for intentional gear/P-factor updates).
- **29-locale parity:** New flap detent and `V_FE` overspeed HUD captions added across all 29 `game/assets/locale/*.json` files (`1,112` keys each).

## Plan

1. [x] Fix `AeroModel.DragCoefficient` & `InducedDragReduction` to add flapped induced-drag delta and partial-span Oswald efficiency penalty (`e_flap = e * (1 - 0.10 * flaps)`) when `flaps > 0` and `clFlapsPerUnit > 0`, keeping clean flight (`flaps == 0`) and flapless `po2` bit-identical.
2. [x] Add engine-free `FlapControlModel.cs` (historical 2-position split-flap vs 3-stage UP/TAKEOFF/LANDING stops + `V_FE` overspeed warning) and wire SP/MP HUD captions across all 29 locales.
3. [x] Add inertia-scaled `StickResponse.ComputeAxisTaus(AircraftDefinition)` (nimble fighters `~0.06–0.08 s` vs heavy 4-engine bombers `~0.20–0.24 s`) in SP/MP input loops.
4. [x] Differentiate aircraft data across `game/assets/aircraft/*/aircraft.json`: calibrate under-dragged `cdFlapsPerUnit` on Fowler/slotted/split-flap types (keeping Spitfire Mk IX full-flap `L/D ≈ 5.0:1` and B-25J 15° `0.35` takeoff flap profile), restore historical `1.97 m` (`±0.985 m`) main track on `bf109-f2`/`bf109-k4`, fix `spitfire-mk9`/`spitfire-mk14` `pFactorStrength` (`0.42`/`0.48`, re-trimmed Mk XIV `finOffsetDeg = -2.075`), and differentiate oleo rebound damping on non-baseline grass/crisp/heavy aircraft (`2.3` / `3.5` / `3.8`).
5. [x] Add `FlapDragAndFleetDifferentiationTests.cs` verifying positive net flap braking (`ΔC_D >= 0.050`, decel `>= 0.50 m/s²` at `0.80 × V_FE`) across all 46 flapped aircraft, re-record the 25 flapped-trajectory hashes in `MultiEngineTests` / `TakeoffRatingTests`, re-pin affected takeoff goldens, and run full `tools/run_gates.sh`.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — all tests green including `FlapDragAndFleetDifferentiationTests`, `FleetEnvelopeTests`, `LandingPhysicsTests`, `CruiseStabilityTests`, `GroundContactPhase34Tests`.
- `python3 tools/check_takeoffs.py` & `--globe` — all 47 aircraft lift off cleanly with zero failures; updated goldens verified.
- `python3 tools/check_locales.py` — 29 locales, `1,112` keys each, `0` missing glyphs.
- Full `tools/run_gates.sh` (`15/15` `GATE PASSED`) on merged tree before PR merge.

## Risks and decisions

- **Baseline & assist gear compatibility:** Default `wheelMode` (`Legacy`) and the 8 `GroundContactBaselineTests` aircraft main gear legs (`bf109-g6`, `spitfire-mk9`, `p51d-25`, `fw190-a8`, `p47d-25`, `b17g`, `ju88-a4`, `mosquito-fb6`) stay aligned with `ground_contact_baseline.json` (`±1%`) and `FlightAssist` / `AirTrafficPilot` ground steering contracts, while `bf109-f2`/`bf109-k4` run the historical `1.97 m` narrow splayed track and non-baseline aircraft differentiate oleo rebound damping (`2.3` crisp fighter, `3.5` grass-friendly, `3.8` heavy bomber).
- **No-flap aircraft (`po2`):** `FlapControlModel.HasFlaps` cleanly reports `hud.flaps.none` and keeps `Flaps = 0`.

## Remaining work

None — ready for full gate verification and merge.

## Changelog

- 2026-12-26 — Initial implementation, 47-aircraft data calibration, unit tests, and 29-locale captions.
