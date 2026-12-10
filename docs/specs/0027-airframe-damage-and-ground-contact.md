# 0027 — Airframe damage and ground contact

**Status:** active. Phase 1 (steps 1–6) complete on 2026-12-10; phases 2–8 wait for
[ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md) to be accepted.
**Updated:** 2026-12-10
**Area:** flight-model, combat, net, aircraft data

## Goal

Implement the rollout in [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md):

- the ground becomes a real boundary: crash landings, belly landings, ground loops, prop
  strikes and ditching;
- battle damage becomes component-based, with aerodynamic, propulsion, mass and structural
  consequences;
- one authoritative writer owns the damage state.

**Phase 1** builds the safety net and makes the quick fixes:

- measured baselines for the ground-contact gaps;
- a single authority for multiplayer health;
- fixed gear as data;
- a recorded crash cause.

Phase 1 is independent of ADR-0017's acceptance: it is bug fixes plus test scaffolding.

## Current state

The findings, with measurements at `5b3a4629`, are in ADR-0017 §Context (G1–G7, D1–D8).
The paths phase 1 touches:

- **Ground contact:** `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`
  (`ApplyGearForces`, `PreventTunnel`, `MarkCrashed`, `CheckObstacles`) and
  `Aircraft/GearLeg.cs`. Tests: `GroundHandlingTests`, `LandingAndGroundTests`,
  `GearSupportTests`, `ForestCanopyCrashTests`, `StructureObstacleTests`.
- **Multiplayer health:** `src/IronSkies.FlightModel/Net/ServerHealthLedger.cs` now composes
  attacker damage, cumulative fire burn damage, and per-step health loss
  (`max(0, healthBeforeStep − Sim.Health)`) with 0 B allocation and bit-identical output when
  in-step loss is zero. `game/scripts/Net/NetworkServer.cs` records pre/post-step health on
  every `Step` and resets the ledger in `Respawn`. G7 was confirmed by regression test
  (`ServerHealthLedgerTests.LegacyComposition_OverwritesStructureCrashHealth_ConfirmingG7`):
  the legacy formula overwrote structure-crash `Health = 0` back to `~999.997 / 1000` (losing
  only one tick of post-crash fire burn), clearing `Destroyed`. Single-player copies the
  in-step loss back (`Main.SyncTargetHealthAfterStep`).
- **Fixed gear:** `GearLeg.Retractable` (default `true`, matching JSBSim) and
  `AircraftDefinition.HasRetractableGear` replace the `gearTravelSeconds: 999.0` workaround.
  Fixed legs carry load at any gear position, and aircraft with no retractable legs pin
  `GearPosition` at `1.0` (with omitted `gearTravelSeconds` defaulting to `0.0`).
  `game/assets/aircraft/ju52-3m/aircraft.json` sets `"retractable": false` on all three legs
  and drops `"gearTravelSeconds": 999.0`; holding "gear up" for 60 s keeps its CoG height
  within 1 mm.
  - **Unmasked pre-existing Ju 52 data conflict:** `ju52-3m/aircraft.json` still carries
    `"cdGear": 0.018` even though `ju52-3m/validation.md` documents that `cd0 = 0.0416`
    (`aero.csv`) already includes the fixed gear drag. Previously `SetGearAndFlaps(0.0, 0.0)`
    in airborne cruise tests secretly set `GearPosition = 0.0` (zeroing `cdGear`), whereas
    pinning `GearPosition = 1.0` applies `+0.018` in cruise and causes `CruiseStabilityTests`
    and `FleetEnvelopeTests.Category1` to fail on `ju52-3m` (`|p| = 0.0756 deg/s > 0.05 deg/s`,
    `dAlt = -138.9 m`). Verified fix awaiting orchestrator sign-off in step 6: setting
    `"cdGear": 0.0` restores both cruise tests (`|p| = 0.0220 deg/s`, `dAlt = 6.0 m`,
    `dotnet test` 2,114/2,114 PASS) and moves only the `ju52-3m` golden in
    `tests/data/takeoff_goldens.json` from `413 m / tick 4811 / 2FCACCA6352A530F` to
    `398 m / tick 4657 / 33BBC1D70F9E9505`.
- **Crash reporting:** `CrashCause` enum (`None`, `Structure`, `ForestCanopy` active;
  `Terrain`, `Water`, `GearCollapse` reserved for phase 2) on `AircraftSimulator`, set once in
  `MarkCrashed`, with `CrashedIntoCanopy` derived from `CrashCause == CrashCause.ForestCanopy`.
  Both `Main.cs` and `NetworkServer.cs` log `[crash]` with `AircraftSimulator.CrashCauseLabel`.

## Requirements and constraints

- **Engine-free core and determinism** (AGENTS.md, ADR-0002): new logic lives in
  `src/IronSkies.FlightModel`, uses `DeterministicMath`, and allocates nothing in
  `AircraftSimulator.Step`.
- **Default paths stay bit-identical:** the take-off hash `CA807B7A96EA1777`, every entry in
  `tests/data/takeoff_goldens.json`, `--mission-test` `landed=1`, `--formation-test`
  `pass=True`, `--strike-test` `hits=3/3`, and `--gunner-test` `rounds=6178 hits=97`.
  - The only data change in phase 1 is the Ju 52 gear. The take-off pilot holds the gear
    down, so the Ju 52 golden should not move. If any gate changes, record the cause in the
    changelog before merging.
- **No change to the wire or replay format in phase 1:** message types 1–28 and
  `ReplayCodec` stay as they are.
- **Baselines record known-wrong behaviour.** A later phase that fixes a gap replaces the
  baseline row with an ADR-0017 acceptance assertion. Rows are never loosened to make a
  change pass.

## Plan

1. [x] Open the spec: ADR-0017 (`324f22e8`), this spec, the index, the ROADMAP line and
   pointers from `docs/damage.md` and `architecture/flight-model.md` §7.
2. [x] **Ground-contact baseline.** (`1ac7e6de`)
   - Add an engine-free scenario helper, `GroundContactScenarios` in the test project, that
     reproduces the ADR-0017 probe on `FlatGround`:
     - touchdown sink sweep at 3 / 4.5 / 6 / 9 / 12 m/s, flying at 1.03 × flapped stall
       speed and measuring the first impact only;
     - 30° and 60° terrain impacts, gear up and gear down;
     - 45 m/s belly landing;
     - full-rudder ground roll at 5 / 15 / 30 m/s.
   - Add `GroundContactBaselineTests` (105 tests, ±1 % against
     `tests/data/ground_contact_baseline.json`, measured on `ab88442c`).
   - Types: Spitfire IX, P-51D, Bf 109 G-6, Fw 190 A-8, B-17G, Lancaster I, Me 262 and
     P-38J.
3. [x] **Single multiplayer health authority (G7).** (`328dfccc`)
   - Move the per-tick composition into an engine-free `Net/ServerHealthLedger`: attacker
     damage, burn damage, and in-step loss (`max(0, healthBeforeStep − Sim.Health)`).
   - `NetworkServer` records the health before and after each `Step` and resets the ledger
     in `Respawn`.
   - Regression test confirms G7 (legacy formula restores `~999.997 / 1000` health after a
     structure crash, clearing `Destroyed`); `ServerHealthLedgerTests` (5 tests) proves a
     server-side structure crash remains `Destroyed`, triggers respawn after 5 s, stays
     bit-identical with zero in-step loss, and allocates 0 B.
4. [x] **Fixed gear as data.** (`ad61619d`)
   - Add a per-leg `retractable` key in `gear[]`, default `true` (JSBSim's `retractable`).
     A fixed leg carries load at any gear position.
   - When no leg is retractable, the gear position is pinned at 1.0, so drag and `CmGear`
     stay constant.
   - Ju 52: `retractable: false` on all three legs; drop `gearTravelSeconds: 999`.
   - `FixedGearTests` (6 tests): Ju 52 holding "gear up" for 60 s keeps CoG height within
     1 mm; mixed retractable/fixed legs; pinned drag/`CmGear`; absent keys bit-identical;
     0 B Step allocation; `Gear_RetractsOverTimeAndStopsSupporting` still passes.
5. [x] **Crash cause.** (`2ccbd44c`)
   - Add a `CrashCause` enum on `AircraftSimulator`: `None`, `Structure` and `ForestCanopy`
     now, with `Terrain`, `Water` and `GearCollapse` reserved for phase 2. Set once in
     `MarkCrashed`.
   - `CrashedIntoCanopy` stays, derived from `CrashCause == CrashCause.ForestCanopy`.
   - `[crash]` log in `Main.cs` and new `[crash]` line in `NetworkServer.cs` print the cause.
   - `CrashCauseTests` (5 tests, including 0 B `AllocationProbe` verification).
6. [x] **Close phase 1:** `ju52-3m` `cdGear: 0.018 → 0.0` double-counted fixed-gear drag removed (all 245 cruise/envelope/Ju52 unit tests PASS, `ju52-3m` takeoff golden updated `413 m / 4811 / 2FCACCA6352A530F` → `398 m / 4657 / 33BBC1D70F9E9505`), `tools/run_gates.sh` PASS on the merged tree, merged `--no-ff`, and recorded in `docs/agent-orchestration.md`.

## Acceptance and verification

```bash
dotnet test                                    # all green, including the new tests
dotnet test --filter "FullyQualifiedName~GroundContactBaseline|FullyQualifiedName~ServerHealthLedger|FullyQualifiedName~FixedGear|FullyQualifiedName~CrashCause"
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py                # All assets are registered.
tools/run_gates.sh                             # takeoff CA807B7A96EA1777, takeoff goldens unchanged,
                                               # mission landed=1, formation pass=True, strike hits=3/3,
                                               # gunner rounds=6178 hits=97, net smoke test PASS
```

Phase 1 is done when:

- the baseline reproduces the ADR-0017 tables;
- a server-side structure crash is a kill and respawns after 5 s;
- the Ju 52 can no longer retract its gear onto its belly;
- every crash logs a cause;
- all gates are unchanged.

## Risks and decisions

- **ADR-0017 is still Proposed.** Phase 1 does not depend on its decisions. Phases 2–8
  start only after it is accepted (or amended).
- **Baselines on purpose.** Pinning known-wrong numbers makes every later behaviour change
  visible and deliberate. This is the same pattern as the take-off goldens.
- **`retractable` per leg, not per aircraft.** This is how JSBSim does it, and it lets the
  fixed tail wheels (Spitfire IX, Bf 109 G-6, among others) keep ground contact in a gear-up
  landing once their data is set in phase 3. Phase 1 sets it only on the Ju 52.
- **The G7 fix is minimal.** The ledger gives the server the in-step loss now. The full
  single-writer `AirframeDamageState` replaces the ledger in phase 5.

## Remaining work

1. **Decision gate:** Accept (or amend) [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md) before starting Phases 2–8 (Phase 1 steps 1–6 are complete).
2. Phase 2: structure contacts (keel, wingtips, nose, propeller disc, tail), the terrain
   impact rule, belly skid, and prop and wingtip strikes.
3. Phase 3: gear — oleo/tyre law, strut limits and collapse, downlock, VLE/VLO, wheel modes
   (`steered`, `castering`, `lockable`) and the lock control (new input type and replay
   version).
4. Phase 4: surface materials — airfield profiles and water/ditching first, then landcover
   and wetness.
5. Phase 5: damage state and hits — `damage.json` generator, narrow phase, ammunition and
   belts, single writer, wire message (next free type).
6. Phase 6: consequences — aero shares, per-surface controls, engine systems, fire zones,
   mass properties; then structural limits.
7. Phase 7: presentation — break pieces (owner gate per type), debris, HUD/cockpit damage
   report, audio.
8. Phase 8: fleet data pass and ADR-0017 acceptance targets across all 26 types.

## Changelog

- 2026-12-09 — `324f22e8` — ADR-0017 proposed after the flight- and damage-model review.
- 2026-12-09 — `cac0eace` — spec opened at phase 1; index, ROADMAP and doc pointers.
- 2026-12-10 — `1ac7e6de` — step 2: `GroundContactScenarios`, `tests/data/ground_contact_baseline.json` (measured at `ab88442c`), and `GroundContactBaselineTests` (105/105 PASS).
- 2026-12-10 — `328dfccc` — step 3: G7 confirmed (~999.997/1000 health overwrite on structure crash); added zero-alloc `ServerHealthLedger` + `NetworkServer` wiring + `ServerHealthLedgerTests` (5/5 PASS).
- 2026-12-10 — `ad61619d` — step 4: per-leg `GearLeg.Retractable` (default `true`), pinned `GearPosition = 1.0` when all legs are fixed, Ju 52 `retractable: false` (drop `gearTravelSeconds: 999`), `FixedGearTests` (6/6 PASS). Unmasked pre-existing Ju 52 `cdGear: 0.018` double-counting in `CruiseStabilityTests` and `FleetEnvelopeTests.Category1` (documented in Current state for step 6 sign-off).
- 2026-12-10 — `2ccbd44c` — step 5: `CrashCause` enum on `AircraftSimulator`, derived `CrashedIntoCanopy`, `[crash]` cause logs in `Main.cs` and `NetworkServer.cs`, `CrashCauseTests` (5/5 PASS, 0 B Step alloc).
- 2026-12-10 — step 6 closeout: set `ju52-3m` `"cdGear": 0.0` (per `ju52-3m/validation.md`, `cd0 = 0.0416` already includes fixed-gear drag; eliminates double counting when `retractable: false` pins `GearPosition = 1.0`), fixing `CruiseStabilityTests` + `FleetEnvelopeTests.Category1` (`245/245 PASS`), updating only `ju52-3m` in `tests/data/takeoff_goldens.json` (`413 m / 4811 / 2FCACCA6352A530F` → `398 m / 4657 / 33BBC1D70F9E9505`), and closing Phase 1.
