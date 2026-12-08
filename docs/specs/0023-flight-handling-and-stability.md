# 0023 — Advanced flight characteristics and stability

**Status:** active  
**Updated:** 2026-12-08  
**Area:** flight-model, aircraft data, input, net, replay, docs

> **Research rationale & baseline measurements:** [`docs/research/flight-handling-and-stability.md`](../research/flight-handling-and-stability.md).  
> **Related specs & ADRs:** [0012 — Flight-model realism pass](0012-flight-model-realism.md), [0019 — Aileron and rudder trim](0019-all-axis-trim.md), [0011 — Aircraft roster](0011-aircraft-roster.md), [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md), [ADR-0012](../adr/0012-multi-engine-propulsion.md), [`docs/architecture/flight-model.md`](../architecture/flight-model.md).

## Goal

Upgrade the 6-DOF flight model and all 26 flyable aircraft data sets so every type flies **hands-off in normal cruise** without uncommanded torque banking, exhibits **MIL-F-8785C Level 1** damped handling during hard maneuvering turns (eliminating Dutch-roll and stall-boundary wobbling), and reproduces authentic WW2 performance and feel across takeoff, climb, high-altitude cruise, high-speed dive stiffening, stall/spin departure and recovery, and landing flare/ground handling — without breaking determinism, zero-allocation stepping, or engine-free core separation.

## Current state

- **Phase 1 complete (`feature/0023-p1-cruise-rigging`):** Opt-in airframe rigging (`engineSideCantDeg`, `engineDownThrustDeg`, `finOffsetDeg`, `wingWashInDiffDeg`, `fixedAileronTabBias`, `fixedRudderTabBias`, `fixedElevatorTabBias`) and propulsion couplings (`propellerGearRatio`, `pFactorStrength`, `slipstreamSwirlFactor`) implemented in `IronSkies.FlightModel` (`0 B` heap allocation, `DeterministicMath` only, legacy bit-identical defaults). Authentic propeller rotation restored on `fw190-a8`/`fw190-d9` (`cw`), `tempest-v` (`ccw`), and `lancaster-b1` (`cw`×4). All 26 flyable aircraft hold `60 s` hands-off level cruise at `2,000 m / 80% Vmax` within `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, and `|beta| <= 0.3°`, with symmetric `TakeoffPilot` and updated flat (`27/27`) & `--globe` (`3/3`) takeoff goldens.
- **Phase 2 complete (`feature/0023-p2-dynamic-stability`):** Added opt-in lateral-directional cross/side derivatives (`clR`, `clRPerCl`, `cnP`, `cnPPerCl`, `cyR`, `cyP`, `cyRudderPerRad`) and longitudinal downwash-lag damping (`cmAlphaDot` using 1-pole filtered `α̇` in `AircraftSimulator`, `0 B` allocation, legacy `0.0` bit-identical) across `AircraftDefinition`/`Loader`, `AeroModel`, and `AircraftSimulator`. Calibrated all 26 `aircraft.json` files to MIL-F-8785C Level 1 at `2,000 m / 85% Vmax`: 6-DOF Dutch roll `ζ_d = 0.217–0.255` (before: `0.051–0.193`, 24/26 failing `< 0.19`), `ζ_d·ω_nd = 0.530–1.715 rad/s` (before: `0.167–0.950`, 13/26 failing `< 0.35`), 6-DOF short period `ζ_sp = 0.428–0.784` (before: `0.284–0.671`, 9/26 failing `< 0.35`), coordinated `3.0 G`/`4.0 G` turns (`|β_max| <= 0.96°`, `p_p2p <= 0.69 °/s`, `q_p2p <= 0.34 °/s`, zero stall departure), uncoordinated `3.0 G` turns (`p_p2p <= 0.91 °/s`, `q_p2p <= 0.30 °/s`, post-capture `|β| <= 2.5°`), and `CruiseStabilityTests` 46/46 green. Note: observed pre-existing `AircraftSimulator.cs` body-velocity integration (`accelBody = forceBody/m - ω×vBody` followed by `q.Rotate(vBody)` with pre-step `q`) doubles kinematic `ω×v` coupling (`ω_d ≈ √2 ω_lin`); preserved untouched in Phase 2 to keep legacy defaults bit-identical and calibrated against true 6-DOF response (linear 4-DOF/2-DOF modes also pass Level 1: `ζ_d,lin = 0.316–0.329`, `ζ_sp,lin = 0.488–0.845`).

Baseline measured on `feature/0023-flight-handling-research` (`@ 6e025533`) across all 26 flyable aircraft (full tables in [`docs/research/flight-handling-and-stability.md`](../research/flight-handling-and-stability.md)):

- **Hands-off cruise banking (`2,000 m`, `80% Vmax`, neutral controls/trim):**
  - Clockwise (`cw`) and counter-clockwise (`ccw`) prop aircraft roll steadily opposite prop torque because the airframe is 100% symmetrical (zero engine cant, zero fin offset, zero differential wing wash-in, zero ground-set tabs): `bf109-k4` `-5.13 °/s` (`-49.9°` in `10 s`), `bf109-g6` `-4.29 °/s` (`-41.9°`), `spitfire-mk14` `+3.27 °/s` (`+32.1°`), `spitfire-mk9` `-2.55 °/s` (`-25.0°`), `p47d-25` `-2.29 °/s`, `p51d-25` `-2.27 °/s`, `bf110-g4` `-1.72 °/s`, `mosquito-fb6` `-1.62 °/s`.
  - Eight fighters lack cockpit aileron trim (`trim.aileron = false`, Spec 0019) and cannot be trimmed in flight; roll rate worsens ~30–35% at `5,000 m` as aerodynamic damping ($\propto \rho V$) falls while supercharged torque holds. `fw190-a8`, `fw190-d9`, and `tempest-v` currently set `"rotation": "none"` and `lancaster-b1` sets alternating `cw,ccw,cw,ccw` as workarounds.
- **Hard-turn wobble & modal damping (`2,000 m`, `85% Vmax`):**
  - **17/17 tested aircraft fail MIL-F-8785C Level 1 Dutch roll damping ($\zeta_d \ge 0.19$):** fighters measure $\zeta_d = 0.060\text{--}0.144$ (`bf109-g6` `0.060`, `me262-a1a` `0.061`, `spitfire-mk14` `0.077`, `bf109-k4` `0.079`, `spitfire-mk9` `0.081`, `p51d-25` `0.087`). Short-period pitch damping is below `0.35` on 8/17 types (`bf109` `0.197`, `typhoon-1b` `0.203`, `spitfire-mk14` `0.225`, `spitfire-mk9` `0.245`).
  - `AircraftSimulator.cs` lacks `ClR`, `CnP`, `CyR`, `CyP`, `CyRudder`, and `CmAlphaDot`. Uncoordinated `3.0 G` turns spike to `3.2°–6.1°` sideslip.
  - Roll rate scales linearly with TAS without high-Q hinge-moment stiffening (`bf109-k4` `161.5 °/s`, `spitfire-mk9` `103.8 °/s` at `700 km/h` IAS).
  - `WingDropStrength` is `1.18×–4.67×` full aileron authority (`0.08–0.20` vs `ClAileron 0.03–0.068`) and switches discontinuously on `sgn(beta)` above `alpha_stall`, causing violent `120–184 °/s` snap departures when brushing stall in hard turns (`mosquito-fb6`, `p38j`, `bf110-g4`, `me262-a1a`).
- **Stall, propulsion, and landing gaps:**
  - Zero pre-stall buffet warning below `alpha_stall`; zero high-AoA control washout; `mosquito-fb6` `CL_max = 1.063` is too low; `spitfire-mk9` (`11.2 s` / `6.31 G`) and `bf109-g6` (`14.0 s` / `5.26 G`) SL sustained turns are unrealistic.
  - `AeroModel` omits `CmFlapsPerUnit` and `CmGear`; `PropwashTailFactor` is `0.0` on 21/26 types; only `spitfire-mk14` uses `propellerEfficiencySchedule` and only `spitfire-mk14` + `mosquito-fb6` use `superchargerGears`; wheel braking is a single symmetric scalar; longitudinal phugoid on `me262-a1a` exhibits `1,716 m` altitude excursions on `+15 m/s` speed disturbance.

## Requirements and constraints

- **Determinism & zero-allocation contract:** Strictly `double` arithmetic, `DeterministicMath` only (no `System.Math` transcendentals, no `float`, no FMA, no parallelism in `Step`). `Simulation_IsBitForBitDeterministic` and `AllocationTests` (`0` bytes in `AircraftSimulator.Step`) must remain green.
- **Engine-free simulation core:** All new aerodynamic, propulsion, rigging, and braking logic lives in `src/IronSkies.FlightModel/` with zero Godot dependencies.
- **Opt-in backward compatibility & golden management:** Every new `aircraft.json` field defaults to `0` / neutral so legacy unit tests and untouched definitions remain bit-identical. Phases that update aircraft data explicitly re-validate and update `tests/data/takeoff_goldens.json` and `tests/data/globe_takeoff_goldens.json` via `tools/check_takeoffs.py --update`, recording before/after deltas in the changelog.
- **Data-driven aircraft configs:** All rigging, dynamic derivatives, stiffening thresholds, and schedules live in `game/assets/aircraft/<id>/aircraft.json` (and optional `aero.csv` / `prop` / `supercharger` tables), with `AircraftDefinition.Validate()` bounds checks.
- **Network & replay compatibility:** Any new `Controls` fields (e.g., differential brakes in Phase 5) follow the ADR-0012 precedent: new packet type constant (`TypeInputBrakes = 15`) and versioned replay block with legacy fallback so old packets/replays decode cleanly.
- **AI & autopilot compatibility:** `TakeoffPilot`, `FormationLeaderPilot`, `FormationSlotPilot`, and `--mission-test` / `--formation-test` / `--strike-test` / `--gunner-test` must remain green at every phase.

## Plan

Each phase is sized for one feature branch / reviewable PR series:

1. [x] **Phase 1 — Hands-off cruise stability, asymmetric rigging & P-factor/swirl:**
   - **Owned:** `src/IronSkies.FlightModel/Aircraft/{AircraftDefinition,AircraftLoader,EngineDefinition}.cs`, `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`, `src/IronSkies.FlightModel/Control/TakeoffPilot.cs`, `game/assets/aircraft/*/aircraft.json`, `tests/IronSkies.FlightModel.Tests/CruiseStabilityTests.cs`, `tests/data/{takeoff_goldens,globe_takeoff_goldens}.json`.
   - **Scope:** Add opt-in asymmetric rigging (`engineSideCantDeg`, `engineDownThrustDeg`, `finOffsetDeg`, `wingWashInDiffDeg`, `fixedAileronTabBias`, `fixedRudderTabBias`, `fixedElevatorTabBias`) and opt-in propeller couplings (`propellerGearRatio`, `pFactorStrength`, `slipstreamSwirlFactor`). Restore authentic rotation on `fw190-a8`/`d9` (`cw`), `tempest-v` (`ccw`), and `lancaster-b1` (`cw` × 4); verify P-38J counter-rotation (`ccw,cw`). Calibrate cruise rigging across all 26 aircraft so hands-off `60 s` level cruise holds `|p| < 0.05 °/s` and `|bank| < 3.0°` without cockpit trim. Improve `TakeoffPilot` symmetric yaw-rate/torque handling and update takeoff goldens.

2. [x] **Phase 2 — Turn coordination & MIL-F-8785C Level 1 dynamic stability:**
   - **Owned:** `src/IronSkies.FlightModel/Aircraft/{AircraftDefinition,AircraftLoader}.cs`, `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`, `game/assets/aircraft/*/aircraft.json`, `tests/IronSkies.FlightModel.Tests/DynamicStabilityTests.cs`.
   - **Scope:** Add `ClR` (roll due to yaw rate, base + `ClRPerCl`), `CnP` (yaw due to roll rate, base + `CnPPerCl`), `CyR`, `CyP`, `CyRudderPerRad`, and `CmAlphaDot` (allocation-free analytic/1-pole $\dot{\alpha}$ downwash lag). Calibrate lateral-directional and longitudinal damping across all 26 aircraft to meet MIL-F-8785C Level 1 ($\zeta_d \ge 0.19$, $\zeta_d \omega_{nd} \ge 0.35$, $\zeta_{sp} \ge 0.35$) and eliminate hard-turn sideslip spikes and rate oscillation.

3. [ ] **Phase 3 — High-speed control stiffening & altitude/propulsion envelope fidelity:**
   - **Owned:** `src/IronSkies.FlightModel/Aircraft/{AircraftDefinition,AircraftLoader,EngineDefinition}.cs`, `src/IronSkies.FlightModel/Aero/AeroModel.cs`, `src/IronSkies.FlightModel/Propulsion/JetEngineModel.cs`, `game/assets/aircraft/*/aircraft.json`, `game/assets/aircraft/{spitfire-mk9,bf109-g6,mosquito-fb6}/aero.csv`, `tests/IronSkies.FlightModel.Tests/`.
   - **Scope:** Add $\bar{q}$-driven control-force/aeroelastic stiffening (`aileronStiffeningQPa`, `elevatorStiffeningQPa`, `rudderStiffeningQPa`, optional Mach control roll-off) so roll rate vs IAS peaks and drops realistically at high IAS per type (Bf 109 / Spitfire IX / P-38 vs Fw 190 / Tempest). Roll out `superchargerGears` and `propellerEfficiencySchedule` $\eta(J)$ across remaining piston fighters/bombers, calibrate legacy `spitfire-mk9`/`bf109-g6`/`mosquito-fb6` polars against historical speed/climb/turn/stall anchors, and refine `JetEngineModel` idle/runway throttle-rate flameout threshold and longitudinal phugoid damping.

4. [ ] **Phase 4 — Pre-stall buffet, smooth wing drop, high-AoA washout & spin dynamics:**
   - **Owned:** `src/IronSkies.FlightModel/Aircraft/{AircraftDefinition,AircraftLoader}.cs`, `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`, `game/assets/aircraft/*/aircraft.json`, `tests/IronSkies.FlightModel.Tests/StallAndSpinTests.cs`.
   - **Scope:** Add `buffetOnsetMarginDeg` for realistic pre-stall warning below `alpha_stall`. Replace discontinuous `sgn(beta)` wing drop with smooth `beta`-saturated roll asymmetry (`wingDropBias` + `wingDropBetaScaleDeg`) and calibrate `WingDropStrength` to `0.6–1.2×` aileron authority (eliminating uncommanded snap-flips in hard turns while retaining sharp stall break on high-wing-loading types). Add `stallAileronWashout` and `stallElevatorWashout`, plus pro-spin yaw-roll coupling and verified spin recovery (`opposite rudder + stick forward`).

5. [ ] **Phase 5 — Takeoff, landing, flap/gear trim & differential braking:**
   - **Owned:** `src/IronSkies.FlightModel/Aero/AeroModel.cs`, `src/IronSkies.FlightModel/Aircraft/{AircraftDefinition,AircraftLoader,GearLeg}.cs`, `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`, `src/IronSkies.FlightModel/Net/NetProtocol.cs`, `src/IronSkies.FlightModel/Replay/ReplayCodec.cs`, `game/scripts/{Main,MultiplayerMain,FlightInput}.cs`, `game/scripts/Input/HotasInput.cs`, `game/assets/aircraft/*/aircraft.json`, `tests/IronSkies.FlightModel.Tests/`.
   - **Scope:** Add `CmFlapsPerUnit` and `CmGear` for realistic flap/gear pitch trim shifts; roll out calibrated `PropwashTailFactor` across all prop aircraft; tune `GearLeg` oleo spring/damping ratios to eliminate excessive landing rebounds (`3 m/s` sink `< 0.5 m` bounce); add opt-in differential wheel braking (`BrakeLeft`, `BrakeRight` with `TypeInputBrakes = 15` and legacy fallback); tune `Main.cs` stick response (`τ` filter and optional non-linear input curve) for crisp manual flying without PIO.

6. [ ] **Phase 6 — Fleet-wide 26-aircraft calibration & automated acceptance suite:**
   - **Owned:** `tests/IronSkies.FlightModel.Tests/FleetEnvelopeTests.cs`, `game/assets/aircraft/*/validation.md`, `tests/data/{takeoff_goldens,globe_takeoff_goldens}.json`, `docs/architecture/flight-model.md`.
   - **Scope:** Add unified automated acceptance test suite across all 26 aircraft covering: hands-off cruise (`60 s`), Dutch roll & short-period damping (`MIL-F-8785C Level 1`), `3G` coordinated/uncoordinated turn stability, roll-rate-vs-IAS envelope, `1G`/`3G` stall & recovery, landing flare/touchdown, and full `tools/run_gates.sh` regression sign-off.

## Acceptance and verification

At the completion of Spec 0023, every gate and quantitative acceptance test must pass:

```bash
./tools/run_gates.sh                # build, unittest, python, licenses, takeoffs, mission, formation, strike, gunner, net
python3 tools/check_takeoffs.py     # all 26 aircraft + default updated and deterministic
```

Per-category quantitative acceptance thresholds (automated in `tests/IronSkies.FlightModel.Tests/`):
1. **Hands-off cruise (`60 s`, `500 m` & `5,000 m`, `80% Vmax`, neutral controls & trim):** `|p| <= 0.05 °/s` steady roll rate, `|phi| <= 3.0°` bank angle after `60 s`, `|beta| <= 0.3°` sideslip across all 26 aircraft.
2. **MIL-F-8785C Level 1 modal damping (`2,000 m`, `85% Vmax`):** Dutch roll $\zeta_d \ge 0.19$ and $\zeta_d \omega_{nd} \ge 0.35\text{ rad/s}$ on all 26 aircraft; short period $\zeta_{sp} \in [0.35, 1.30]$.
3. **Hard turn stability (`3.0 G` and `4.0 G` turns at `85% Vmax`):** Peak sideslip $|\beta_{\max}| \le 2.5^\circ$, zero post-entry rate divergence, post-roll-capture rate oscillation $p_{\text{p2p}} \le 1.5\text{ °/s}$ and $q_{\text{p2p}} \le 0.5\text{ °/s}$, zero uncommanded snap-roll below `alpha_stall`.
4. **High-speed roll-rate curve (`300–700 km/h` IAS):** Heavy-stick-force fighters (`bf109-g6`/`k4`, `spitfire-mk9`, `p38j`) peak and roll off realistically above `450–550 km/h` IAS (`<= 75 °/s` at `700 km/h`), while light-aileron fighters (`fw190-a8`/`d9`, `tempest-v`) sustain superior high-speed roll (`>= 95 °/s`).
5. **Stall & spin:** Pre-stall buffet `BuffetIntensity > 0` for `1°–3°` before `alpha_stall`; 1G/3G stall break is smooth and recoverable within `<= 300 m` altitude loss using standard spin/stall recovery (`stick forward + opposite rudder`).
6. **Landing & ground handling:** `3.0 m/s` sink touchdown rebounds `< 0.5 m`, remains controllable on rollout (`< 5°` heading excursion without ground loop), and flap/gear deployment induces calibrated trim shift without `> 3 m/s` uncontrolled ballooning.
7. **Core contracts:** `AllocationTests` = `0` bytes per step; `Simulation_IsBitForBitDeterministic` bit-identical; `Math` assembly scan clean (`No System.Math` in sim core).

## Risks and decisions

- **Takeoff golden churn:** Turning on `pFactorStrength`, `slipstreamSwirlFactor`, `finOffsetDeg`, `PropwashTailFactor`, and real prop rotation on `fw190`/`tempest`/`lancaster` physically alters ground-roll trajectories and therefore changes `tests/data/takeoff_goldens.json` hashes. Decision: keep new coefficients opt-in (`0` default) so code commits are verifiable without hidden golden drift, and update goldens explicitly per aircraft data phase with `TakeoffPilot` bounds verified (`< 15°` bank, `< 10°` heading error, realistic distance).
- **Gear-reduction torque vs airframe rigging balance:** Using real `propellerGearRatio` (`~0.5`) roughly doubles shaft torque compared to the current engine-RPM calculation. Decision: pair `propellerGearRatio` with matched cruise rigging (`wingWashInDiffDeg` / `finOffsetDeg` / `engineSideCantDeg`) in Phase 1 so cruise stays hands-off while low-speed climb/takeoff torque feels authentically stronger.
- **Wave-1 legacy `aero.csv` re-tuning:** `spitfire-mk9` and `bf109-g6` legacy `aero.csv` tables currently yield unrealistic `11.2 s / 6.31 G` and `14.0 s / 5.26 G` sea-level sustained turns (`bf109-g6` still copies Spitfire's table). Re-calibrating those polars in Phase 3 will require checking `SpitfireDataTests`, `MissionTest`, `GunnerTest`, and `StrikeTest` tolerances.
- **Player vs AI control dynamics:** `Main.cs` `k = 4.0 * dt` (`0.25 s` lag) masks/interacts with short-period & roll response, while `FormationLeaderPilot`/`FormationSlotPilot` and `TakeoffPilot` bypass `Main.cs`. Phase 5 must validate AI pilots alongside manual player input curves.

## Remaining work

1. Next: Begin **Phase 3** (`feature/0023-p3-high-speed-propulsion`) — add $\bar{q}$-driven control stiffening (`aileronStiffeningQPa`, `elevatorStiffeningQPa`, `rudderStiffeningQPa`), calibrate roll-rate-vs-IAS curves, expand `superchargerGears` & `propellerEfficiencySchedule`, fix `spitfire-mk9`/`bf109-g6`/`mosquito-fb6` polars, and refine `JetEngineModel`.
2. Phases 3–6 remain queued in sequence.

## Changelog

- 2026-12-08 — `feature/0023-flight-handling-research` — Completed 26-aircraft baseline audit, root-cause diagnosis (`docs/research/flight-handling-and-stability.md`), and proposed Spec 0023 6-phase plan.
- 2026-12-08 — `feature/0023-p1-cruise-rigging` — Implemented Phase 1 rigging & P-factor/swirl couplings (`AircraftDefinition`/`Loader`, `EngineDefinition`, `AircraftSimulator`, unified low-speed tail propwash floor when swirl enabled), calibrated all 26 `aircraft.json` files (`CruiseStabilityTests` 46/46), made `TakeoffPilot` symmetric (`TakeoffPilotTests` 29/29, 0 B alloc), updated `MultiEngineTests` single-engine golden hashes and `tests/data/{takeoff_goldens,globe_takeoff_goldens}.json` (`27/27` flat & `3/3` globe passing; notable flat deltas: `spitfire-mk9` `615->1154 m`, `spitfire-mk14` `626->733 m`, `bf109-g6` `712->818 m`, `ju88-a4` `929->848 m`, `p47d-25` `1163->1068 m`, `p51d-25` `606->672 m`, `tempest-v` `667->730 m`, `bf109-k4` `752->792 m`, `fw190-d9` `724->741 m`, `typhoon-1b` `647->650 m`; globe `spitfire-mk9` `611.3->1625.1 m`, `c47` `695.3->702.1 m`, `p38j` `1156.3->1144.9 m`), and updated `run_gates.sh` deterministic gunner baseline (`rounds=6693 hits=37`).
- 2026-12-08 — `feature/0023-p2-dynamic-stability` — Implemented Phase 2 dynamic stability derivatives (`ClR`, `ClRPerCl`, `CnP`, `CnPPerCl`, `CyR`, `CyP`, `CyRudderPerRad`, `CmAlphaDot`) in `AircraftDefinition`/`Loader`/`AeroModel`/`AircraftSimulator` (`0 B` alloc, `DeterministicMath` only, `0.0` defaults bit-identical), calibrated all 26 `aircraft.json` files to MIL-F-8785C Level 1 (6-DOF `ζ_d` `0.051–0.193 -> 0.217–0.255`, `ζ_d·ω_nd` `0.167–0.950 -> 0.530–1.715 rad/s`, `ζ_sp` `0.284–0.671 -> 0.428–0.784`; coordinated `3G`/`4G` turns `|β_max| <= 0.96°`, `p_p2p <= 0.69 °/s`, `q_p2p <= 0.34 °/s`; added `DynamicStabilityTests` 98/98; `CruiseStabilityTests` 46/46), updated `MultiEngineTests`/`TakeoffRatingTests` and `tests/data/{takeoff_goldens,globe_takeoff_goldens}.json` (`27/27` flat & `3/3` globe passing; notable flat deltas: `spitfire-mk9` `1154->612 m`, `spitfire-mk14` `733->636 m`, `bf109-g6` `818->742 m`, `p47d-25` `1068->1178 m`, `p51d-25` `672->635 m`, `tempest-v` `730->690 m`, `fw190-d9` `741->765 m`, `ju88-a4` `848->876 m`, `me262-a1a` `992->1005 m`, `ar234-b2` `1293->1300 m`; globe `spitfire-mk9` `1625.106->611.743 m`, `c47` `702.073->701.862 m`, `p38j` `1144.859->1144.427 m`), and updated `run_gates.sh` deterministic gunner baseline (`rounds=5696 hits=63`).
