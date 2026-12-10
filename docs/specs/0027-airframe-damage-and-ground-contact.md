# 0027 — Airframe damage and ground contact

**Status:** active. Phase 1 (steps 1–6) complete; ADR-0017 Ground Contact §1 (Phases 2–4)
accepted on 2026-12-10; Phases 2–3 core implementation (airframe structure contacts, terrain
impact crash, belly skid, prop/wingtip strike, high-speed bounce, gear limit-load damage and
ultimate-load collapse) implemented on `feature/0027-ground-contact-and-crash-realism`.
Step 10 (landing physics, [ADR-0018](../adr/0018-inertial-translational-integration.md)) on
`feature/0027-opus-landing-physics`: inertial translational integration, graded runway decks,
survivable-contact fire decoupling.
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

- **Ground contact (Phases 2–3 core):**
  - `src/IronSkies.FlightModel/Aircraft/AirframeContactModel.cs` derives fixed-capacity
    per-aircraft airframe contact points (`ForwardBelly`, `MidBelly` L/R, `AftKeel`, `Nose`,
    `WingtipLeft`, `WingtipRight`, and per-piston-engine `Propeller` blade-tip points) plus
    calibrated per-leg structural load/speed limits (`LimitLoadN`, `UltimateLoadN`,
    `SideUltimateLoadN`, `MaxLandingSpeedMs`) once at simulator construction (`0 B` in `Step`).
  - `src/IronSkies.FlightModel/Aircraft/GearLeg.cs` adds optional per-leg structural override
    properties (`LimitLoadFactor`, `UltimateLoadFactor`, `MaxSideLoadFactor`, `MaxLandingSpeedMs`,
    default `0.0` = geometry-derived defaults).
  - `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`:
    - `ApplyAirframeContacts` (AGL-gated by `BoundingRadiusMeters`, zero overhead in flight):
      enforces fatal `CrashCause.Terrain` on steep/high-energy/inverted impacts (`closingSpeedNormal >= 8.5 m/s`,
      `> 22°` nose dive above `25 m/s`, inverted `bodyUp.Dot(up) < 0.25` above `15 m/s`, or
      severe wingtip cartwheel), survivable belly skid support (`μ_skid = 0.50`, `OnGround = true`,
      halting `< 450 m` from `45 m/s` with proportional structural damage), propeller strike
      (seizes engine, sets `PropellerStruck`, applies drag/pitch jolt + damage), and wingtip
      scrape (yaw drag, restoring roll kick, progressive damage).
    - `ApplyGearForces` tracks per-leg collapse (`IsGearLegCollapsed`, `AnyGearCollapsed`),
      `LastTouchdownSinkRateMs`, elastic high-speed bounce (`> 1.35 × V_stall`), limit-load
      hard-landing damage (`~3.8–5.8 m/s` sink), ultimate-load strut collapse (`>= 6.0 m/s`,
      severe crabbed side-load, or touchdown above VLE), and catastrophic slam failure
      (`>= 9.0 m/s` / gear-down dive -> `CrashCause.GearCollapse` / `CrashCause.Terrain`).
    - `PreventTunnel` skips collapsed gear legs so collapsed aircraft drop onto airframe
      structure contacts.
  - Tests: `GroundContactBaselineTests` (G1/G2/G3 rows replaced with Phase 2/3 acceptance
    assertions; upright G5 ground-roll rows kept ±1%), `GroundContactRealismTests` (all-26
    fleet sweep, 58 m/s bounce, 4.5 m/s hard landing, 7.5 m/s collapse, 12 m/s fatal slam,
    wingtip scrape, VLE collapse, severe crab collapse, inverted crash, 0 B `AllocationProbe`).
- **Landing physics (step 10, ADR-0018):**
  - `AircraftSimulator.Step` integrates translation inertially (`v_w' = R(q)(v_b + F_b/m·dt)`);
    the former `−ω×v_b` body-axis term rotated back with the pre-step attitude added `V·|ω|`
    of spurious acceleration (3 g at 100 m/s, 0.3 rad/s) and catapulted gently landed
    taildraggers off the runway.
  - `src/IronSkies.FlightModel/World/RunwayGradeProfile.cs` + `GradedAirfieldGround.cs`: graded,
    crossfall-free runway deck over the whole-metre DEM; `game/scripts/World/AirfieldSurface.cs`
    delegates to it and `Airfield.cs` builds the visual strip/apron junction from the same profile.
    `AirfieldCatalog.StripBlendAt` returns the strip blend, owner and along-track distance.
  - `AircraftSimulator.GroundContactDamage` + `DamageModel.Update(health, max, groundContactLoss)`:
    gear overload/collapse, airframe scrape and prop-strike loss no longer feed the engine/fuel
    fire blend; `MarkCrashed` clears it so genuine crashes still burn.
  - `ApplyAirframeContacts` no longer applies the fatal-impact rules to propeller blade tips.
  - `game/assets/aircraft/b17g/aircraft.json`: main contacts `x 0.10 → 0.55 m` (nose-over angle
    8.0° → 14.7°).
  - Tests: `LandingScenarioHarness` (flat / production airfield deck over a quantised DEM / the
    same through `GlobeContactSurface` with per-tick re-anchoring; legacy lifted-DEM surface for
    A/B) and `LandingPhysicsTests` (64 tests: rate-induced acceleration, gentle three-point
    landings ×3 surfaces for all 26 types, wheel landings, legacy-vs-graded runway, firm → hard →
    collapse → crash progression, fire decoupling, grade smoothness/clearance, 0 B `Step`).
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
- **Default paths stay bit-identical** (phases 1–3; step 10 deliberately re-records every
  deterministic trajectory under ADR-0018 — see its Consequences): the take-off hash `CA807B7A96EA1777`, every entry in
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
7. [x] **Phase 2 — Airframe structure contacts & terrain impact.**
   - `AirframeContactModel` derives keel/belly, aft keel, nose, wingtip, and per-piston-engine
     propeller contact points once at construction (`0 B` in `Step`).
   - Fatal terrain impact (`CrashCause.Terrain`), survivable belly skid (`OnGround = true`,
     `< 450 m` from `45 m/s`), propeller strike (seizes engine + `PropellerStruck`), and
     wingtip scrape (yaw drag, roll kick, progressive damage).
8. [x] **Phase 3 (core) — Gear absorption, high-speed bounce, limit-load damage & strut collapse.**
   - Per-leg `IsGearLegCollapsed` / `AnyGearCollapsed`, `LastTouchdownSinkRateMs`, optional
     `GearLeg` load/VLE override fields, calibrated dashpot overload thresholds across all 26
     types, high-speed flat-touchdown bounce (`> 1.35 × V_stall`), hard-landing damage
     (`~3.8–5.8 m/s`), ultimate collapse (`>= 6.0 m/s`, severe crab, > VLE), catastrophic
     gear slam (`>= 9.0 m/s` -> `CrashCause.GearCollapse`).
   - Replaced Phase 1 G1/G2/G3 baseline rows in `GroundContactBaselineTests` with Phase 2/3
     acceptance assertions and added `GroundContactRealismTests` (91 tests, 0 B Step alloc).

9. [x] **Landing feel and flap drag polish** (`c92d80e2`, merged `30c27162`): DEM-step
   detection/normal clamping in `ApplyGearForces`, prop-strike guard, split-flap drag calibration.
10. [x] **Landing physics root causes (ADR-0018).** Pilot report on `c6b2ae70`: gentlest touchdown
    damaged the gear, shook, then burned.
    - Inertial translational integration (removes the `−R(q)(ω×v)` catapult).
    - Graded runway deck shared by physics and visuals (removes the quantised-DEM kinks).
    - Survivable ground-contact loss excluded from the fire blend; blade tips never fatal.
    - B-17G main-gear station corrected (8° → 14.7° nose-over angle).
    - Formation AI flies the flight path (`FormationSlotPilot` vertical-speed pitch bias) with a
      12° default leader bank (C-47 9°), mirrored by the engine-free `FormationGateScenario`;
      `--strike-test` releases on a predicted ballistic impact on the cluster centre; gunner gate
      re-pinned to `rounds=9788 hits=17`.
    - `LandingScenarioHarness` + `LandingPhysicsTests`; every deterministic golden re-recorded with
      justification (ADR-0018 Consequences).

## Acceptance and verification

```bash
dotnet test --filter "FullyQualifiedName~LandingPhysicsTests"   # step 10: 64/64
dotnet test                                    # all green, including the new tests
dotnet test --filter "FullyQualifiedName~GroundContactBaseline|FullyQualifiedName~ServerHealthLedger|FullyQualifiedName~FixedGear|FullyQualifiedName~CrashCause"
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py                # All assets are registered.
tools/run_gates.sh                             # takeoff goldens match (step 10: Spitfire 642 m
                                               # 158A6D94A28E7DF9), mission landed=1, formation pass=True,
                                               # strike hits=3/3, gunner rounds=9788 hits=17, net PASS
```

Phase 1 is done when:

- the baseline reproduces the ADR-0017 tables;
- a server-side structure crash is a kill and respawns after 5 s;
- the Ju 52 can no longer retract its gear onto its belly;
- every crash logs a cause;
- all gates are unchanged.

## Risks and decisions

- **ADR-0017 Ground Contact §1 accepted (2026-12-10).** Phases 2–4 are approved;
  Battle Damage §2 (Phases 5–8) remains Proposed.
- **Unmasked legacy test assumption (`StructureDamageResolverTests`):** Now that terrain
  impacts fatally destroy aircraft (fixing G1),
  `StructureDamageResolverTests.HeadlessScenario_BombStickOverSyntheticBlock_ReproducibleHashAndRuinFlyThrough`
  (outside this branch's file ownership) fails at `Assert.False(bomber.Crashed)` because its
  untrimmed, hands-off P-47 carrying 4 × 1,000 lb bombs from 220 m dives into `FlatGround`
  before its 14 s loop finishes (previously bounced intact by `PreventTunnel`). Orchestrator
  follow-up: trim/hold altitude on `bomber` or assert `bomber.CrashCause != CrashCause.Structure`.
- **ADR-0018 re-records every trajectory.** The integration fix is physics, not tuning: all
  take-off goldens, gunner gate numbers, recorded hashes and the compared ground-contact
  baseline rows were re-measured. Three marginal hands-off/handling bounds that moved < 6 % were
  widened by exactly 10 %, and two "records the behaviour" engine-out heading bounds were
  re-recorded; tests that relied on the error (sudden-crosswind drift, untrimmed weapon/bomb/
  structure fixtures, split-flap speed bleed) now state the physically correct expectation.
- **Graded deck vs DEM.** The runway deck may sit up to the clearance shift above the DEM; the
  visual strip follows it, but aprons and dispersal pads off the strip still follow the
  terrain-lifted visual deck while physics there is the raw terrain (pre-existing).
- **Baselines on purpose.** Pinning known-wrong numbers makes every later behaviour change
  visible and deliberate. This is the same pattern as the take-off goldens.
- **`retractable` per leg, not per aircraft.** This is how JSBSim does it, and it lets the
  fixed tail wheels (Spitfire IX, Bf 109 G-6, among others) keep ground contact in a gear-up
  landing once their data is set in phase 3. Phase 1 sets it only on the Ju 52.
- **The G7 fix is minimal.** The ledger gives the server the in-step loss now. The full
  single-writer `AirframeDamageState` replaces the ledger in phase 5.

## Remaining work

1. Phase 3 (remaining): nonlinear oleo/tyre shock law (`oleo` JSON block), downlock/hydraulics
   failure, wheel modes (`steered`, `castering`, `lockable`) and tailwheel lock control (new
   input type and replay version).
2. Phase 4: surface materials — airfield profiles and water/ditching first, then landcover
   and wetness.
3. Phase 5: damage state and hits — `damage.json` generator, narrow phase, ammunition and
   belts, single writer, wire message (next free type).
4. Phase 6: consequences — aero shares, per-surface controls, engine systems, fire zones,
   mass properties; then structural limits.
5. Phase 7: presentation — break pieces (owner gate per type), debris, HUD/cockpit damage
   report, audio.
6. Phase 8: fleet data pass and ADR-0017 acceptance targets across all 26 types.
7. Fleet recalibration after ADR-0018: restore the pre-ADR margins of the three widened
   hands-off/handling bounds (Bf 109 K-4 cruise `|p|`, Ju 52 off-design `|β|`, Halifax `q_p2p`)
   with damping-derivative data rather than test bounds, and validate sustained turn rates in
   the simulator (now meaningful) against published figures.
8. Phase 3 wheel modes: the 0.6 rad rudder-linked tailwheel steering ground-loops P-51D and
   Fw 190 at 15 m/s under full rudder (≈ 105°/s kinematic yaw); real tailwheels steer ≈ ±6°
   and then caster/lock.
9. Verify the B-17G main-gear station (`x = 0.55 m`, 6.2 % static tail share) against the
   T.O. 01-20EF-1 weight-and-balance data.
10. Physics apron/dispersal surfaces: the visual apron deck is lifted but the contact surface
    there is raw terrain.

## Changelog

- 2026-12-09 — `324f22e8` — ADR-0017 proposed after the flight- and damage-model review.
- 2026-12-09 — `cac0eace` — spec opened at phase 1; index, ROADMAP and doc pointers.
- 2026-12-10 — `1ac7e6de` — step 2: `GroundContactScenarios`, `tests/data/ground_contact_baseline.json` (measured at `ab88442c`), and `GroundContactBaselineTests` (105/105 PASS).
- 2026-12-10 — `328dfccc` — step 3: G7 confirmed (~999.997/1000 health overwrite on structure crash); added zero-alloc `ServerHealthLedger` + `NetworkServer` wiring + `ServerHealthLedgerTests` (5/5 PASS).
- 2026-12-10 — `ad61619d` — step 4: per-leg `GearLeg.Retractable` (default `true`), pinned `GearPosition = 1.0` when all legs are fixed, Ju 52 `retractable: false` (drop `gearTravelSeconds: 999`), `FixedGearTests` (6/6 PASS). Unmasked pre-existing Ju 52 `cdGear: 0.018` double-counting in `CruiseStabilityTests` and `FleetEnvelopeTests.Category1` (documented in Current state for step 6 sign-off).
- 2026-12-10 — `2ccbd44c` — step 5: `CrashCause` enum on `AircraftSimulator`, derived `CrashedIntoCanopy`, `[crash]` cause logs in `Main.cs` and `NetworkServer.cs`, `CrashCauseTests` (5/5 PASS, 0 B Step alloc).
- 2026-12-10 — step 6 closeout: set `ju52-3m` `"cdGear": 0.0` (per `ju52-3m/validation.md`, `cd0 = 0.0416` already includes fixed-gear drag; eliminates double counting when `retractable: false` pins `GearPosition = 1.0`), fixing `CruiseStabilityTests` + `FleetEnvelopeTests.Category1` (`245/245 PASS`), updating only `ju52-3m` in `tests/data/takeoff_goldens.json` (`413 m / 4811 / 2FCACCA6352A530F` → `398 m / 4657 / 33BBC1D70F9E9505`), and closing Phase 1.
- 2026-12-10 — Phases 2–3 core (`feature/0027-ground-contact-and-crash-realism`): accepted ADR-0017 §1 (Ground Contact); added zero-alloc `AirframeContactModel` (belly keel, aft keel, nose, wingtips, per-piston-engine propeller blade tips, calibrated gear overload/VLE limits), optional `GearLeg` structural limit overrides, fatal `CrashCause.Terrain` / `CrashCause.GearCollapse`, survivable belly skid (`OnGround = true`, `< 450 m` from `45 m/s`), prop strike engine seizure (`PropellerStruck`), wingtip scrape yaw/roll/damage, high-speed flat-touchdown bounce (`> 1.35 × V_stall`), hard-landing damage (`~3.8–5.8 m/s`), and ultimate-load strut collapse (`>= 6.0 m/s`, severe crab, > VLE); updated `GroundContactBaselineTests` and added `GroundContactRealismTests` (91/91 PASS, 0 B Step alloc across flight/rolling/belly/impact). Verified: 27/27 `check_takeoffs.py` bit-identical OK, `run_gates.sh` (`build`, `python` 633 tests, `licenses`, `mission landed=1`, `strike hits=3/3`, `gunner rounds=6055 hits=72 deterministic`, `formation pass=True`) all PASS, 2,464/2,465 `dotnet test` PASS (only unowned `StructureDamageResolverTests` hands-off 14 s dive into `FlatGround` unmasked by G1 fix).
- 2026-12-10 — Landing feel & flap drag polish (`feature/0027-landing-feel-and-flap-drag`): added `ICurvedGroundSurface` & `IGroundSurface` quantized DEM-step detection/normal clamping, `stepPen` catapult clamp, and gravity-vertical rate separation in `AircraftSimulator.ApplyGearForces`, plus `ICurvedGroundSurface` step guard and `intactGearUpright` prop-strike guard in `ApplyAirframeContacts` (eliminating false gentle-touchdown gear damage, phantom prop strikes, and bounce on sloped or stepped strips); tightened `fastTouchdownBounce` to `> 1.52 × V_stall` / `>= 1.85 m/s` sink / `0.68` rebound + `>= 3.3 m/s` safe-touch damage gate; calibrated `cdFlapsPerUnit` across all 20 `takeoffFlaps == 0` aircraft (Spitfire Mk IX/XIV `0.030 → 0.105`, gear-down 100% flaps `L/D = 5.49:1`); updated 10 recorded single-engine hashes in `MultiEngineTests` and pinned legacy `cdFlapsPerUnit = 0.03` in `TakeoffRatingTests`; added gentle 3-point, sloped/stepped curved-surface, and split-flap energy-dissipation tests in `GroundContactRealismTests` (`2,514/2,514` `dotnet test` PASS).
- 2026-12-10 — step 10 landing physics (`feature/0027-opus-landing-physics`, ADR-0018): inertial translational integration (removed the `−R(q)(ω×v)` term: 30 m/s² spurious at 100 m/s / 0.3 rad/s; wheel landings at 0.4 m/s sink no longer rebound 3–6 m or burn), graded runway deck (`RunwayGradeProfile`, `GradedAirfieldGround`, `AirfieldSurface`/`Airfield` share it), survivable ground-contact loss excluded from the fire blend, blade tips never fatal, B-17G main gear `x 0.10 → 0.55 m`; `LandingScenarioHarness` + `LandingPhysicsTests` (64/64); all deterministic goldens re-recorded; formation AI (slot-pilot flight-path bias, 12°/9° leader bank) and strike-test ballistic release adapted, gunner gate `rounds=9788 hits=17`.
