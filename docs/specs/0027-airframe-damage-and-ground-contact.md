# 0027 — Airframe damage and ground contact

**Status:** active. Phase 1 opened by the owner on 2026-12-09; phases 2–8 wait for
[ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md) to be accepted.
**Updated:** 2026-12-09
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
- **Multiplayer health:** after stepping every player,
  `game/scripts/Net/NetworkServer.cs` sets each victim's
  `Sim.Health = StructuralHealth − Σ attacker damage − BurnDamage`. Health removed inside
  `Step` (a structure crash in `MarkCrashed`) is overwritten, so a server-side crash
  probably never kills (G7, not yet confirmed). `Respawn` resets `BurnDamage` and
  `DeadSeconds`. Single-player copies the in-step loss back
  (`Main.SyncTargetHealthAfterStep`).
- **Fixed gear:** `game/assets/aircraft/ju52-3m/aircraft.json` fakes fixed gear with
  `gearTravelSeconds: 999.0`. After 60 s of "gear up" on the ground, gear extension reads
  0.94, the legs have stopped carrying load, and the CoG drops from 2.44 m to 0.00 m.
- **Crash reporting:** two booleans, `Crashed` and `CrashedIntoCanopy`. `Main` logs
  `[crash] structure | forest canopy` once; the server logs nothing.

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
2. [ ] **Ground-contact baseline.**
   - Add an engine-free scenario helper, `GroundContactScenarios` in the test project, that
     reproduces the ADR-0017 probe on `FlatGround`:
     - touchdown sink sweep at 3 / 4.5 / 6 / 9 / 12 m/s, flying at 1.03 × flapped stall
       speed and measuring the first impact only;
     - 30° and 60° terrain impacts, gear up and gear down;
     - 45 m/s belly landing;
     - full-rudder ground roll at 5 / 15 / 30 m/s.
   - Add `GroundContactBaselineTests`. It compares each metric with
     `tests/data/ground_contact_baseline.json` (±1 %), which records the commit it was
     measured on.
   - Types: Spitfire IX, P-51D, Bf 109 G-6, Fw 190 A-8, B-17G, Lancaster I, Me 262 and
     P-38J.
3. [ ] **Single multiplayer health authority (G7).**
   - Move the per-tick composition into an engine-free `Net/ServerHealthLedger`: attacker
     damage, burn damage, and in-step loss (`max(0, healthBeforeStep − Sim.Health)`).
   - `NetworkServer` records the health before and after each `Step` and resets the ledger
     in `Respawn`.
   - First write a test that flies an `AircraftSimulator` into an obstacle box and shows the
     legacy composition restoring health. Then the fix makes the same aircraft `Destroyed`.
     If the test shows no overwrite, record that and drop the fix.
   - With no in-step loss, the composition must stay bit-identical to the legacy formula.
4. [ ] **Fixed gear as data.**
   - Add a per-leg `retractable` key in `gear[]`, default `true` (JSBSim's `retractable`).
     A fixed leg carries load at any gear position.
   - When no leg is retractable, the gear position is pinned at 1.0, so drag and `CmGear`
     stay constant.
   - Ju 52: `retractable: false` on all three legs; drop `gearTravelSeconds: 999`.
   - Tests:
     - the Ju 52 holding "gear up" for 60 s keeps its CoG height within 1 mm;
     - `Gear_RetractsOverTimeAndStopsSupporting` still passes;
     - absent keys are bit-identical.
5. [ ] **Crash cause.**
   - Add a `CrashCause` enum on `AircraftSimulator`: `None`, `Structure` and `ForestCanopy`
     now, with `Terrain`, `Water` and `GearCollapse` reserved for phase 2. It is set once in
     `MarkCrashed`.
   - `CrashedIntoCanopy` stays, as a value derived from the enum.
   - The `[crash]` log in `Main` and a new `[crash]` line in the server log print the cause.
6. [ ] **Close phase 1:** run `tools/run_gates.sh` on the merged tree, update this spec
   (numbers, changelog, next phase), merge with `--no-ff`, and record the merge in
   `docs/agent-orchestration.md`.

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

1. Phase 1, steps 2–6 (above). **Next: step 2.**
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
- 2026-12-09 — this commit — spec opened at phase 1; index, ROADMAP and doc pointers.
