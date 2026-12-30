---
updated: 2026-12-30
covers:
  - "src/IronSkies.FlightModel/Dynamics/**"
  - "src/IronSkies.FlightModel/Aero/**"
  - "src/IronSkies.FlightModel/Propulsion/**"
  - "src/IronSkies.FlightModel/Control/AutoTrim*"
  - "src/IronSkies.FlightModel/Control/FlightAssist.cs"
  - "src/IronSkies.FlightModel/Aircraft/SurfaceMaterial.cs"
  - "src/IronSkies.FlightModel/Ai/**"
  - "src/IronSkies.FlightModel/Combat/*Pilot.cs"
  - "src/IronSkies.FlightModel/World/GradedAirfieldGround.cs"
  - "src/IronSkies.FlightModel/World/RunwayGradeProfile.cs"
  - "game/assets/aircraft/*/aircraft.json"
  - "game/assets/aircraft/*/aero.csv"
  - "game/assets/aircraft/*/bombing.json"
  - "game/assets/aircraft/*/loadouts.json"
  - "game/assets/stores/stores.json"
  - "tools/ai_training/**"
related_adrs:
  - "0002"
  - "0007"
  - "0012"
  - "0017"
  - "0018"
  - "0019"
  - "0020"
  - "0021"
  - "0030"
  - "0038"
  - "0045"
  - "0068"
related_specs:
  - "0012"
  - "0019"
  - "0023"
  - "0027"
  - "0034"
  - "0036"
  - "0054"
  - "0061"
  - "0069"
  - "0070"
  - "0071"
  - "0092"
  - "0132"
  - "0133"
  - "0156"
  - "0157"
  - "0158"
  - "0159"
  - "0160"
---

# Flight & Landing Physics

Deterministic 6-DOF flight model invariants, stability/trim tuning, and ADR-0018 ground-contact physics.

## Non-Negotiable Invariants

- **Engine-free & deterministic core:** `src/IronSkies.FlightModel` never references Godot. Inside `AircraftSimulator.Step`, **zero allocations**, fixed `1/240 s` timestep, **no `float`**, **no `System.Math` transcendentals** (`Sin/Cos/Atan2/Exp/Log/Pow` must go through `DeterministicMath`), no FMA, and deterministic iteration order.
- **No weakening goldens:** Physics or aero edits must preserve or deliberately re-verify all 33 takeoff goldens (`tests/data/takeoff_goldens.json`), `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, and `FleetEnvelopeTests`.
- **AI flies by the player's rules (spec 0036):** AI pilots act only through `Controls` on the real `AircraftSimulator`; `PilotPerception` is enabled **by default** for AI bandits (`--no-ai-senses` opts out for A/B) so they act only on what they have seen (view/blind sectors + optional `CanopyVisibility` per `aircraft.json`, sun glare, `WeatherCloudLineOfSight`, reaction delay, noise, memory). G physiology is one shared integrator, `Ai/PilotGPhysiology` (player overlay and AI) — never fork its thresholds. Perception randomness is seeded `DeterministicRandom`, a fixed 25 draws per update. RL training (`tools/ai_training/`) stays strictly outside `IronSkies.FlightModel` and `IronSkies.Game`.
- **Inertial translational integration (ADR-0018):** Integrate velocity in the inertial world frame rather than pre-step body `-omega x v` projection, eliminating upward catapult spikes during hard turns and gear springback.

## Owner Feedback & Lessons Learned

- **Hands-off cruise stability & asymmetric rigging (spec 0023):** Aircraft were historically trimmed/rigged so cruising flight does not rapidly bank opposite prop torque; hard turns must stay damped (`CmAlphaDot`, `Clp`/`Cnr`, high-speed control stiffening) without violent wobbling.
- **Airborne spawns start trimmed (`auto-trim`):** Never drop the pilot mid-air or on approach untrimmed where immediate torque roll prevents recovery. Approach scenarios start high/far enough (`SingleMissionScenarioModel`) to take control cleanly.
- **No inconsequential ground bouncing (ADR-0017 / ADR-0018):**
  - Every touchdown has physical consequences: normal landings compress oleo gear (`ReboundDampingMultiplier`), fast touches bounce, hard sinks or gear-up belly impacts score structural/prop/gear damage, and fatal impacts crash/burn — gentle touchdowns must **not** falsely destroy gear or ignite the aircraft.
  - Graded C¹ level-crossways runway decks (`RunwayGradeProfile` + `GradedAirfieldGround`) prevent quantized 25 m `int16` DEM steps from shaking gear during rollouts.
  - Propeller blade tips (`AirframeContactKind.Propeller`) score prop strikes instead of fatal terrain explosions.
  - Opt-in Phases 3–4 ground mechanics (`AircraftSimulator.GroundContact.cs`): `GearOleoSpec` nonlinear polytropic gas + quadratic orifice + series tyre law (`oleo` JSON block), `WheelMode` (`Legacy`, `Steered`, `Castering`, `Lockable` + `Controls.TailwheelLock`), `GearHydraulicsIntegrity` / `IsGearDownlocked`, `ISurfaceMaterialQuery` / `SurfaceMaterialTable` (`GradedAirfieldGround` regional concrete/PSP/grass/dirt/mud/snow), and controlled water ditching (`CrashCause.Water` / `IsDitched`); legacy defaults stay bit-identical when omitted.
  - **Roll-out depends on the surface (spec 0069, owner 2026-12-22):** an unbraked aircraft must stop in a believable distance, and *much* sooner off the runway. The game enables `SurfaceMaterialTable` through `AirfieldSurface` and `GlobeFlight`; any new ground wrapper must forward `ISurfaceMaterialQuery`, or every wheel silently falls back to 0.03. Hard-surface friction is capped by the Ar 234, which barely makes the 45 s take-off limit.
  - **A parked aircraft stays parked:** `StepTyreGrip` is a spring limited by friction. A purely viscous wheel creeps on any grade or headwind.
- **Flap induced-drag & multi-stage flap control (spec 0133):** When `d.Table != null`, `flaps > 0`, and `d.ClFlapsPerUnit > 0`, `AeroModel.DragCoefficient` adds the flapped induced-drag increment (`clFlapped^2/(pi*eFlap*AR) - clClean^2/(pi*eClean*AR)`, where `eFlap = Max(0.25, eClean * (1 - 0.10 * flaps))`) so lowering 1g pitch alpha with flaps no longer cancels induced drag; when `flaps == 0` or `ClFlapsPerUnit == 0`, the branch is skipped and clean flight (and flapless `po2`) stay bit-identical. `FlapControlModel` steps 2-position split-flap aircraft (`0 -> 1`) vs 3-position hydraulic/electric aircraft (`0 -> 0.35 -> 1 -> 0`) and flags `V_FE` overspeed above `0.94 * VfeFlapsMs`.
- **Inertia-scaled stick lag & fleet gear differentiation (spec 0133):** Player input smoothing uses `StickResponse.ComputeAxisTaus(definition)` scaled from `Ixx/Iyy/Izz` (nimble fighters `~0.06–0.08 s`, heavy 4-engine bombers `~0.20–0.24 s`, bypassed by AI). Non-baseline `aircraft.json` files differentiate oleo rebound damping (`2.3` crisp fighter, `3.5` grass-friendly, `3.8` heavy bomber), `bf109-f2`/`bf109-k4` run the historical `1.97 m` (`±0.985 m`) narrow main track, and `spitfire-mk9`/`spitfire-mk14` use calibrated `pFactorStrength` (`0.42`/`0.48`).
- **A closed throttle brakes (spec 0070, owner 2026-12-22) & pilot engine start/stop (spec 0132):** `EngineModel.IdlingPropellerDragN` adds windmilling drag to a running engine; it is zero once the engine makes 13 % power, so full-throttle goldens never move. Tests that measure airframe drag power-off must feather the propeller first. `IEngineModel.IgnitionEnabled` (default `true`, toggled via `AircraftSimulator.ToggleEngineIgnition()` / `Ctrl+E`) and mixture idle cut-off coast piston/jet RPM cleanly to `0` on the ground (or windmill in flight), while re-enabling ignition runs a deterministic starter crank-and-catch (`4.2 s` piston) or spool-up (`5.5 s` jet) sequence; `EngineAudio` gates combustion synthesis on `EngineIgnitionEnabledAt(i) && !EngineStartingAt(i)`.
- **Staggered multi-gun belts, caliber gun groups & dedicated rocket fire (spec 0132):** `WeaponSystem` staggers belt phase by `(roundIndex + slotIndex) % belt.Rounds.Length` across multi-gun batteries (preventing synchronized 180 m daylight gaps on 8-/12-gun wings) and classifies slots `< 15 mm` as `Primary` (MGs) vs `>= 15 mm` or explicit `Secondary` as `Secondary` (cannons). `StoreSystem.Step(..., fireRockets)` launches only `IsRocket` stations (symmetric port/starboard pairs under `ReleaseMode.Pairs`) without dropping bombs.
- **Player aids (`FlightAssist.cs`, spec 0069):** `F6` level autopilot, `Shift+F6` rudder assistance. They only move `Controls`, run once per fixed step on the assisted input that is also recorded and sent to the server, and always yield to the pilot. Scripted flights bypass them. `--flight-assist-test [--globe]` checks both in the real world.
- **Combat ballistics, friendly fire & 32-part structural failure (`ADR-0017` §2, `ADR-0019`–`0021`, `ADR-0038`, `ADR-0045`, `Specs 0034, 0071, 0092`):**
  - `ammunition.json` (`35` cartridges, `14` belts, wired across `117` fixed weapons in `23` `aircraft.json` and `45` turret mounts in `11` `gunners.json`) drives quadratic ISA-density drag (`DeterministicMath`), wind drift, fixed-step drag-compensated convergence (`250–400 m` across all `23` armed aircraft, `<= 2 cm` SL datum error), normalized `±1 σ` dispersion, and caliber-scaled AP/Incendiary/HE/*Minengeschoss*/*Zerleger* terminal ballistics (`BallisticHitResolver`: `7.62/7.7 mm << 12.7/13 mm << 15/20 mm << 30 mm`). `GunnerSystem.Ballistics.cs` shares bit-identical ISA drag, wind, *Zerleger* `Airburst`, drag-aware `ComputeLead`, and payload-typed `ProjectileImpactEvent` ring buffers (`RoundKind`, `Incendiary`, `ExplosiveMassKg`, `BlastRadiusM`, `Explosive = ExplosiveMassKg > 0`) with `WeaponSystem`, and replay `AircraftSimulator` passes `AmmoCatalog.Catalogue`. Once fired, bullets, turret rounds, flak bursts, and bombs **never** discriminate friend or foe; AI pilots, gunners (`SelectTarget`/`FriendInLine`), and AAA (`AaaBatteryModel.Step`) still avoid aiming at or through friendlies.
  - `AirframeDamageState` tracks 32 hierarchical parts, `EquipmentFailureFlags` (`ushort`, bits `0..10`), `BurningMask` (`0..2` zone fires, `3..6` engine fires, `8..10` active tank leaks), fire-heat exposure failures, finite single-drain per-tank fuel leaks (no double-leak; empty tanks stop leaks and starve fuel-fed zone fires), and `44 B` `NetAirframeDamage` (`<= 45 B` ADR-0020 cap). `IEngineModel` (`ThermalWear`, `OilPressurePsi`, `FuelStarved`) models delayed coolant/oil overheat, sputtering (`> 0.35` wear), derating, and permanent seizure (throttling back slows heating/wear), with dry piston RPM → `0` and dry jet windmill drag only (no ghost thrust).
  - `!AirframeDamage.IsIntact` gates per-surface jam/free-float/detach aero, asymmetric wing/flap lift loss, earlier stall/wing drop, induced & exposed-hinge drag, reduced damping, detached-propeller zeroing (thrust/torque/gyro/windmill drag), equipment couplings, and `WeaponSystem.DisabledSlotMask` (`AircraftSimulator.Damage.cs`); `IsIntact` short-circuits intact aircraft and legacy `Health`-only damage so normal flight and all 33 takeoff goldens remain bit-identical.
  - **`Destroyed` is not `Crashed` (owner 2026-12-22):** a mid-air kill (tail, centre fuselage or both wings lost, pilot killed) only sets `Health = 0`; the wreck keeps its momentum and falls under the normal damaged aero. Only an impact may call `MarkCrashed`, which stops the aircraft. After a `Structure`/`ForestCanopy` impact `SettleCrashedWreck` drops it to the ground, so nothing hangs at treetop height. Detached chunks (`AirframeDebrisModel`) live until they reach the ground (`AircraftVisual.SetDebrisWorld`) and stay visible after the wreck is hidden. Guard: `WreckFallTests`.
  - All 26 `aircraft.json` declare sourced `vneIasMs`, `criticalMachLimit`, `limitLoadPositiveG/NegativeG`, `vfeFlapsMs`, `vleGearMs`. Synthetic wind-tunnel high-speed probes running bombers past `V_ne` set `StructuralEnvelopeEnabled = false`; MP clients set `AllowIrreversibleStructuralFailure = false` so only the server detaches wings.
- **Intervalometer train & WW2 bombing physics (specs 0054, 0061; ADR-0030):** `StoreSystem.cs` (`partial`, `ReleaseMode.Train`, clamped `[0.10, 2.50] s`) pairs with `StoreSystem.Bombing.cs` for air-relative wind drag (`v_rel = v - v_wind`, default `Vec3.Zero` preserves legacy drops), selectable `BombFuzeMode` (`Auto`/`Safe`/`Instant`/`ShortDelay`/`LowLevel`/`Skip`), arming vane (`armingVaneMinSeconds`, default `0.0 s`), and water-skip ricochet (`<= 12°` graze, `>= 75 m/s` horizontal, up to `3` bounces, `0.76` tangential / `0.42` normal). `BombsightModel.Solve` integrates the exact same `Isa.Sample` + `StoreDefinition` + wind equations via zero-alloc RK2 (`dt = 0.05 s`, max `2,400` steps; `0.250 m` error from `6,000 m` with `15 m/s` crosswind, `0 B/step`). `BombBayState` couples door drag (`OpenFraction * BayOpenDragAreaM2`) and blocks `Internal` normal release below `0.90` (external stations bypass); `DiveBrakeState` models `ju88-a4` perforated dive brakes + *Sturzflugautomatik* `4.2 g` pull-out; `BombingAutopilot` (`C1`, `KurssteuerungK4u`, `PatinPds`, `VirtualPilotPdi`, `LevelHold`) drives real PD `Controls` with immediate `15%` stick breakout. `stores.json` keeps all `27` original IDs physics-preserved verbatim plus `12` additive WW2 IDs (`39` total); all `27` aircraft carry `bombing.json` (`25` bomb-capable + unarmed `c47`/`p47b`).
- **Liquid-bipropellant rocket propulsion (`RocketEngineModel`, 2026-12-21):** `engines[].type: "rocket"` (`EngineDefinition.IsRocket`, `IsDirectThrust => IsJet || IsRocket`, `engineSound.layout: "rocket"`, `ExhaustTopology.RocketPlume`) implements deterministic, zero-alloc thrust with `rocketMinThrustFraction`, `rocketCutoffThrottle`, `rocketVacuumThrustGain` (thrust rises with altitude pressure drop), and `rocketLagSeconds` (`EngineDefinition.Validate` still expects positive `maxManifoldPressureInHg` nominal gauge ceiling, e.g. `30`). For high-speed direct-thrust types (`v80 > 192 m/s`), `HighSpeedAndEnvelopeTests` scales the phugoid altitude-excursion bound proportionally to the `vTrim + 15 m/s` kinetic-energy impulse (`1.65 * (v80 + 7.5) * 15 / g`), and holds `FuelKg`/`MassKg` constant inside `MeasurePhugoid120s` for `IsRocket` only so the ~8%/2 min propellant burn does not mask aerodynamic phugoid damping.
- **Jet EGT spool coupling, airborne spawn speeds & rocket HUD/audio (2026-12-21):** `JetEngineModel` couples EGT to spooled turbine load (`0.85*spool + 0.15*throttle`, convex `0.65*load + 0.35*load²`, `tau = 7 s`) so `<= 90%` throttle is continuously safe `< 750 °C` and full-throttle takeoff/combat bursts have a ~15–22 s grace window before overtemp (still seizing `< 90 s` at sustained 100%). `HudEngineGaugeModel.IsOverheating` reflects real over-temperature only (never cold jet flameout, while `WorstEgtBand` stays `Danger` on flameout) and excludes rockets (`HasRocketEngines`). `SingleMissionScenarioModel.ComputeAirborneSpawnSpeedMs` spawns jets at `180 m/s` so low-drag jets (`ho229-v3`, `cd0 = 0.0068`) auto-trim cleanly above the `6,000 RPM` compressor-stall floor, and caps slow bombers (`wellington-bx`) below `0.82 * vEstMax`. Rocket audio (`EngineSynth`, `SpitfireAudioMath`) must gate on chamber fraction (never `rpm / 400`, since rocket `maxRpm = 100`).

- **Damage-coupled flight dynamics, linkages, thermals & multi-zone fire ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md), [research](../research/combat-damage-flight-and-fire.md), Specs [0156](../specs/0156-damage-coupled-aerodynamics-and-mass-properties.md)–[0160](../specs/0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)):**
  - **Intact fast path & mass/aero integrity (Spec 0156):** `AirframeDamage.IsIntact` stays bit-identical across intact flight and all 47 aircraft + `default` takeoff goldens (`0 B/tick`). `BurnFuel` must never overwrite `_appliedDetachedMassKg`; CoG-shift moments activate on all `47` aircraft regardless of `fuelTanks[]`; `WingInnerL/R` detachment cascades to wing-mounted engines, props, stores, and wing-tank fuel under SPD-clamped Steiner inertia. Damaged flight overlays fixed-size strip deltas on `aero.csv` (petaling drag, independent L/R $\alpha_{\text{stall},s}$, $y^2$-weighted $C_{lp}$, and decomposed wing-body vs empennage stability without the legacy `0.15` floor so total tail/fin loss produces genuine pitch/yaw divergence).
  - **Linkages, structural archetypes & flutter (Spec 0157):** Surface area integrity is decoupled from spatially routed per-axis/redundant control linkages (`ControlRun*`, per-engine throttle/mixture, ballistic `JamPart`), stick-free hinge-moment equilibrium ($C_h = 0$) enables fly-by-tab backup and high-$\bar{q}$ blowback, and `PilotCondition.Wounded` degrades stick force and `PilotGPhysiology` G-tolerance. Seven WW2 structural archetypes govern bending-with-wing-relief + torsion interaction ($R_{\text{comb}}$), irreversible low-cycle crack fatigue (replacing dead `AddOverstress()`), L/R-weakest breakup, and mass-balance-coupled reduced-$V_f$ flutter.
  - **Explicit cooling, per-tank fuel & engine failures (Spec 0158):** Every aircraft declares explicit `coolingType` (`"liquid"`/`"air"`/`"jet"`/`"rocket"` -> `Liquid`/`AirRadial`/`AxialJet`/`Rocket`, eliminating the `CoolantMaxC >= 180` misclassification on 10/47 types) plus radiator/oil-cooler/prop/gear/drop-tank hitboxes and real 47-aircraft `fuelTanks[]`. Orifice-law fuel leaks pair with caliber/temp self-sealing and lateral tank CoG shift; liquid engines model pressurized glycol depressurization/flash-boil and IAS/propwash cooling; oil loss drives viscous boundary-friction seizure and `PropGovernorType` failure modes; radials track dead cylinders/baffles and axial jets track blade/surge/tailpipe failures.
  - **Physical fire, burn-through & countermeasures (Spec 0159):** Four fire classes (`EngineOilFuel`, `PressurizedFuelLine`, `FuelTank`, `Tailpipe`) pair with Antoine vapor-pressure ullage explosion physics, hot-exhaust oil-mist ignition, staggered ammo cook-off, nacelle-to-wing-root propagation (fixing `Zone 0` teleport), and unlatched `ProjectToLegacy` `Damage.Fire`. Lumped-capacitance thermal ODEs with sideslip deflection $\psi_{\text{slip}}(\beta)$ and altitude $\phi_{O_2}(h)$ feed material strength retention $k_T(T)$ (permanent 2024-T3 overaging `>= 200 °C`, wood pyrolysis, fabric burn-off) directly into Spec `0157`'s bending snap and steel firewall breach -> `CockpitSmoke` -> pilot injury. Magic infinite `X` is retired in favor of fuel shutoff, feathering, cowl-flap closure, anti-exploit high-IAS dive blowout (extinguishes fuel-cut external fires, fans pressurized fires), and finite historical `CO2`/Graviner bottles.
  - **MP sync, OBB blasts, visuals, audio & AI (Spec 0160):** `StoreSystem.Detonate` and `AaaBatteryModel` route through directional OBB hitboxes; plumes respect `coolingType`; 3D cockpits honor `Instruments` failure and real `EngineOilPressurePsiAt`; `EngineAudio` checks `EngineFailedAt(0)`; and all AI pilots respond via `Controls` (throttling/cooling, feathering, extinguishing, G-capping, RTB/bailout).

## Key Entry Points

- Simulation step & structural limits: `src/IronSkies.FlightModel/Dynamics/{AircraftSimulator,AircraftSimulator.Damage,AircraftSimulator.PropellerDrag}.cs`, `AirframeDamageState.cs`, `AirframePartId.cs`, `AirframeMassProperties.cs`, `game/scripts/AirframeDamageVisualModel.cs`
- Ballistics, belts, bombing solver & stores: `src/IronSkies.FlightModel/Combat/{WeaponSystem,GunnerSystem,GunnerSystem.Ballistics,StoreSystem,StoreSystem.Bombing,BombsightModel,BombingAutopilot,BombBayState,DiveBrakeState,BombingSpec,BombingSpecLoader,BallisticHitResolver}.cs`, `Dynamics/AircraftSimulator.Bombing.cs`, `game/assets/weapons/ammunition.json` (`35` cartridges, `14` belts), `game/assets/stores/stores.json` (`39` stores), `game/assets/aircraft/*/bombing.json` (`27` files)
- Aerodynamics & cruise stability: `src/IronSkies.FlightModel/Aero/AeroModel.cs`
- Graded runway surface & landing tests: `RunwayGradeProfile.cs`, `LandingPhysicsTests.cs`, `InFlightStructuralFailureTests.cs`
- AI senses & training: `Ai/PilotPerception.cs`, `Ai/PerceptionProfile.cs`, `Ai/WeatherCloudLineOfSight.cs`, `Ai/PilotGPhysiology.cs`; throughput & RL bridge: `tools/sim_bench`, `tools/ai_training/`
- Learned AI runtime (Spec 0036 Steps 4–8 / ADR-0027): `Ai/PolicyObservationBuilder.cs` (40-dim obs including AGL via `AircraftSimulator.GroundHeightAt`, 4 s terrain lookahead, `VneIasMs` / `CriticalMachLimit` / `G` limit ratios, thrust-to-weight, stall margin, and overspeed/flutter stress), `Ai/PolicyNetwork.cs` (`ISPN` v1 FNV-1a, scalar `double` + `DeterministicMath.Tanh`, `9.12 µs` min / `9.17 µs` median `fighter_v1.ispn` Release latency, `0 B` alloc), `Ai/LearnedPilot.cs` (30 Hz `DecisionIntervalTicks = 8`, zero trim), `Ai/AiPilotProfile.cs` (4 personalities + `Novice`/`Average`/`Veteran` perception/motor noise), `Ai/TacticalIntentLayer.cs` (~1 Hz `Search`/`Engage`/`Extend`/`DefensiveBreak`/`Disengage`/`RtbDamaged`), MIT policies `game/assets/ai/policies/fighter_{v1,turn,bnz,survivor}.ispn` (`82,036 B` each, `40->80->80->5`) behind opt-in `--learned-ai` / `--ai-personality` / `--ai-skill` / `--ai-tactical` (`--classic-ai` forces `PursuitPilot`), plus spectator `--player-learned-ai` / `--player-ai-personality`.
- Learned AI training & evaluation (`tools/ai_training/`): deterministic `RollingTerrainGround`, 8 scenarios (`Pursuit`, `NeutralMerge`, `DefensiveBreak`, `EnergyRecovery`, `DamagedFlight`, `LowAltDogfight`, `HighSpeedDiveCap`, `AerobaticTerrainRecovery`), and 5-stage autonomous RL (`train_autonomous.py`: 3-round safety-weighted DAgger -> `--curriculum envelope` -> `gunnery_drone` -> `gunnery` -> `standard` -> self-play) + Stage-5 league (`train_league.py`) using `48`-ep deterministic `--arena` gating (`0` snaps, `0` ground crashes, `0` overspeeds, `0` losses across all 4 personalities vs `PursuitPilot`), plus `render_dogfight_report.py` and `blind_review.py`.

## Verification

- `dotnet test` (all flight, envelope, landing, rocket, bombing, Wave 3B thermal/audio/spawn, Spec 0071 caliber/friendly-fire/delayed-engine/finite-leak/envelope, and 0-byte `Step` allocation tests; `3,532 / 3,532 PASS` on `feature/0071-advanced-damage-and-friendly-fire` Stage 1 `891c8a35`)
- `python3 tools/check_takeoffs.py`, `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --bombing-test` (`4/4 PASS`: `level-b17g`, `dive-ju88`, `skip-a20g`, `interlock`), and full `./tools/run_gates.sh` (runs on merged `main` after Spec 0061 closure)
- Spec 0012 / 0023 / 0061 data changes always re-verify `--strike-test` (`hits=3/3`) and `--gunner-test`, not just takeoffs.
