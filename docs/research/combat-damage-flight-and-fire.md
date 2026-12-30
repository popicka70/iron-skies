# Combat Damage, Coupled Flight Dynamics, Propulsion Failures & Aircraft Fire

- **Date:** 2026-12-30
- **Status:** Complete (pre-implementation engineering archive)
- **Target ADR:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) (extends/refines [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md) §3–5 and [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md) §3–5; propulsion schema addendum to [ADR-0012](../adr/0012-multi-engine-propulsion.md))
- **Tracked Specs:** [Spec 0156](../specs/0156-damage-coupled-aerodynamics-and-mass-properties.md) · [Spec 0157](../specs/0157-control-linkages-structural-load-fatigue-and-flutter.md) · [Spec 0158](../specs/0158-fluid-leaks-engine-thermals-and-delayed-seizure.md) · [Spec 0159](../specs/0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md) · [Spec 0160](../specs/0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)
- **Builds On:** [Detailed Damage Model & In-Flight Structural Failure Proposal](combat-and-armament/damage-and-structural-failure.md) · [Spec 0034](../specs/0034-combat-simulation-and-structural-damage.md) · [Spec 0071](../specs/0071-advanced-damage-and-friendly-fire.md)

This L3 engineering archive consolidates three read-only investigations conducted on `main` (`cd170804d`, 47 flyable aircraft):

1. A forensic audit of the current Iron Skies damage, flight-dynamics, propulsion, fire, data, multiplayer, visual, cockpit, audio, and AI code paths.
2. A comparative architecture benchmark across WW2 combat flight simulators (*IL-2: Great Battles*, *DCS World WWII New Damage Model*, *IL-2: Cliffs of Dover*, *War Thunder*), general flight-dynamics frameworks (*X-Plane*, *JSBSim*, *FlightGear*), and NASA Langley damaged-aircraft flight-dynamics research.
3. A quantitative engineering and WW2 Operations Research Section (ORS) physics dossier formulated for Iron Skies' engine-free `double` / `DeterministicMath` / `0 B/tick` 6-DOF core (`src/IronSkies.FlightModel`).

All body-axis equations follow Iron Skies' convention (`+x` nose, `+y` starboard/right wing, `+z` down; `+L` right-wing-down, `+M` nose-up, `+N` nose-right) and collapse **bit-identically** to intact flight when `AirframeDamage.IsIntact == true` (`_revision == 0`), preserving all 47 aircraft + `default` take-off performance goldens.

---

## 1. Current Iron Skies Forensic Baseline (47 Flyable Aircraft)

Iron Skies already ships substantial Spec 0027 / 0034 / 0071 scaffolding: the 32-part `AirframeDamageState` hierarchy, 47 generated `damage.json` hitbox files, `BallisticHitResolver`, `AirframeMassProperties`, `AircraftSimulator.Damage.cs`, `EngineModel`/`JetEngineModel` thermal wear, the `44 B` `TypeAirframeDamage` (`29`) packet, the ADR-0015 fracture shader (`airframe_damaged.gdshader`), break stubs, pooled debris, and finite fuel-leak mist ribbons. Forensic inspection of `main` (`cd170804d`) uncovered critical simulation bugs, disconnected subsystems, and simplified approximations across all five upgrade pillars.

### 1.1 Aerodynamic Degradation (`AeroModel.cs`, `AircraftSimulator.Damage.cs`)

Existing code (`AeroModel.cs:25-193`, `AircraftSimulator.cs:766,844,998-1033`, `AircraftSimulator.Damage.cs:226-385`, `AirframeDamageState.cs:161-185`) gates all damaged aero on `!AirframeDamage.IsIntact`, computes `WingPanelLiftFactor = 0.60 * eff(Inner) + 0.40 * eff(Outer)`, scales `cl *= wingAvg`, shifts a single global `effectiveStallRad = AlphaStallRad * (0.60 + 0.40 * wingAvg)`, and adds flat `+0.008 * (1 - I)` parasite drag per intact structural panel (`+0.014` per detached panel, capped `0.12`).

Verified defects and gaps:

1. **Global `cm` scaling & artificial `0.15` stability floor (`AircraftSimulator.Damage.cs:275-276,334`):** `cm *= tailPitchScale` (`0.15 + 0.85 * tailAvg`) scales the entire pitching moment — including wing `Cm0`, `CmFlaps`, `CmGear`, and Mach tuck — instead of decomposing wing-body vs tailplane stability (`CmAlpha`, `CmQ`, `CmAlphaDot`, `CmElevator`). Worse, the `0.15` floor on `tailPitchScale` and `FinYawScale` preserves 15% static pitch and directional stability even at **100% tailplane or fin detachment**, making genuine pitch divergence ($C_{m\alpha} > 0$) or flat-spin directional divergence ($C_{n\beta} < 0$) impossible.
2. **No independent left/right wing stall (`AircraftSimulator.Damage.cs:301,348`):** A single global `wingAvg` drives `effectiveStallRad`, so a heavily perforated left wing cannot stall earlier than an intact right wing until the whole-wing average drops.
3. **Unused geometric panel shares (`AirframeHitboxLayout.cs:17-18,82-125`):** `DamagePartVolume.LiftShare` and `StabilityShare` are populated at load time but never read. Asymmetric roll and yaw rely on hardcoded constants (`rollCoef += (L - R) * 0.28 * max(0.25, |cl|)`, `yawCoef += (R - L) * 0.045`) rather than panel centroids `CenterBody.Y` and actual per-wing lift/drag differentials.
4. **Speed- and drag-independent yaw bias (`AircraftSimulator.Damage.cs:344`):** `yawCoef += (R - L) * 0.045` is constant at low $C_L$ / high speed instead of following actual per-wing parasite and induced drag differentials ($\Delta C_{D,R} y_R - \Delta C_{D,L} y_L$).
5. **Induced drag ordering bug (`AircraftSimulator.Damage.cs:296,315`):** `cl` is scaled down by `wingAvg` *before* evaluating `(cl * cl) / damagedDenom`, understating induced drag when the pilot pulls higher $\alpha$ to maintain 1 g flight.
6. **Unweighted roll damping & missing drag/stability terms:** `RollDampingScale = 0.25 + 0.75 * wingAvg` weights inner/outer wings by lift share (`0.60 / 0.40`) rather than $y^2$ (outer 40% span provides ~78% of half-wing $C_{l_p}$). Dihedral degradation ($C_{l_\beta}$), cross-derivatives ($C_{l_r}, C_{n_p}, C_{y_r}$), and battle drag from `FuselageFront`, `FuselageCenter`, `Cockpit` (shattered/lost canopy), and `Engine*` nacelles (`0` contribution in `ParasiteDragIncrement()`) are absent.

### 1.2 Partial Structural Losses, Mass, CoG & Inertia

Existing code (`AirframePartId.cs:7-212`, `AirframeMassProperties.cs:9-100`, `FuelMassProperties.cs:60-129`, `AircraftSimulator.cs:547-570,1086-1168`) tracks a 32-part parent-child bitmask (`DescendantMaskOf`) and updates inertia via Steiner parallel-axis `Combine()` with a positive-definite fallback (`AirframeMassProperties.cs:96-98`).

Verified critical bugs and gaps:

1. **BUG — `BurnFuel` wipes out detached airframe mass every tick (`AircraftSimulator.cs:548-554` vs `:1379`):** `Step` subtracts `_appliedDetachedMassKg` from `State.MassKg`, then `BurnFuel` (`:1379`) overwrites `State.MassKg = Definition.ZeroFuelMassKg + State.FuelKg + _stores.AttachedMassKg` on every tick with fuel burn. On the next tick, `:567` passes `State.MassKg + _appliedDetachedMassKg` into `Combine()`, **double-adding detached mass** into `baseMassKg` while translational $F/m$ (`:1144`) and `loadFactor` (`:1169,1229`) run at intact full mass.
2. **BUG — CoG shift is dead on 27/47 aircraft (`AircraftSimulator.cs:123,884,1086,1094,1142,1164`; `AircraftSimulator.GroundContact.cs:114,257,542,702`):** Every CoG-offset force/moment term (`-center × aeroForce`, `engineArm = pos - center`, datum-to-CoG kinematics, `CenterOfGravityBody`) gates on `if (_fuelMassModel is not null)` rather than `useCustomInertia`. Only **20/47** aircraft define `fuelTanks[]` in `aircraft.json`; all **27** others — every twin- and four-engine bomber, every jet, `spitfire-mk14`, `bf109-k4`, `fw190-d9`, `typhoon-1b`, `tempest-v`, `p38j`, and `me163-b1a` — receive **zero aerodynamic CoG-shift pitch/roll moments** when wings or empennage detach.
3. **BUG — Severed wings leave ghost engines and stores floating (`AirframePartId.cs:94-124`, `StoreSystem.cs:73-82`):** `Engine0..3` declare `ParentOf => null`. Detaching `WingInnerL/R` on `b17g`, `ju88-a4`, `mosquito-fb6`, `ar234-b2`, or other wing-mounted types does not detach outboard engines, propellers, external racks, or drop tanks — detached wings leave phantom engines generating thrust and torque in mid-air.
4. **Missing hitbox & mass coupling:** `Propeller0..3` and `GearMainL/R`/`GearTailOrNose` have **zero volumes** in `AirframeHitboxLayout.FromDefinition` or any `damage.json`, so gunfire cannot hit propellers or landing gear. `FuelTank*` entries hardcode `MassFraction = 0.0` (`AirframeHitboxLayout.cs:149-155`), so losing a wing never drops its fuel mass. `AirframeMassProperties` uses generic `MassParts` ignoring `damage.json` geometry.
5. **Coarse break granularity:** Wings have two break stations (`WingInner`, `WingOuter`) with no distinct wingtip vs mid-wing snap, and `FuselageRear` detachment forces `IsDestroyed = true` (`AirframeDamageState.cs:86`), immediately zeroing throttle (`AircraftSimulator.cs:524-526`).

### 1.3 Control Surfaces, Linkages & Pilot State

Existing code (`AircraftSimulator.Damage.cs:97-153,201-285`, `AirframeDamageState.cs:150-159,262-272,306-333`, `AircraftSimulator.cs:661-795`) supports split L/R ailerons, elevators, and flaps, `Detached`/`FreeFloating`/`Jammed` surface states, `Hydraulics` flap/gear clamping, and `EngineControls` latching.

Verified defects and gaps:

1. **Gunfire can never jam a control surface (`AirframeDamageState.cs:262-272`, `BallisticHitResolver.cs:262-377`):** `JamPart()` has zero callers in hit resolution or `DamagePart()` (which only transitions to `SetFreeFloating` at `I <= 0.45` and detaches at `I <= 0.12`). Only `EquipmentFailureFlags.ControlCables` invokes `JamPart` — solely on `ElevatorL/R` (clamped `±0.5`) while free-floating `Rudder` (`AircraftSimulator.Damage.cs:132-152`). `AileronL/R` and `FlapL/R` can never jam.
2. **No per-axis or redundant linkages:** A single `EquipmentFailureFlags.ControlCables` bit kills pitch and yaw together on a `FuselageCenter` hit or Zone-0 fire. Separate `ControlRunElevator`/`Aileron`/`Rudder` runs (promised in ADR-0017 §2), wing-routed aileron rods, dual-redundant bomber cables (B-17G), and pushrod-vs-cable distinctions do not exist.
3. **Fake free-float oscillation & missing hinge-moment blowback (`AircraftSimulator.Damage.cs:211`):** `FreeFloating` drives a fixed `0.08 * sin(19 * t + 1.7 * part)` oscillation around zero regardless of $\alpha, \beta, \bar{q}$, or trim tab position, with no aerodynamic streamline trail or high-$\bar{q}$ blowback.
4. **Trim disconnected & unusable as emergency backup (`AircraftSimulator.cs:666-668,739-759`):** `!usePerPartDamage` bypasses `TrimJammed`, so trim tabs can never fail independently; when `ControlCables` jams `ElevatorL/R`, jam overwrite occurs after trim summation, preventing fly-by-tab limp-home recovery.
5. **Global `EngineControls` jam (`AircraftSimulator.cs:686-689`, `BallisticHitResolver.cs:295`):** A single hit to `Engine0` freezes throttle, mixture, and radiator on **all four engines** of a B-17G or Lancaster.
6. **Dead `PilotCondition.Wounded` state (`AirframeDamageState.cs:450`):** `Wounded` is never read by input scaling or `PilotGPhysiology.cs` — wounded pilots retain 100% stick force and 100% G-tolerance.

### 1.4 Structural Weakening, Load Failure & Flutter

All 47 `aircraft.json` files already define sourced `vneIasMs`, `criticalMachLimit`, `limitLoadPositiveG`, `limitLoadNegativeG`, `vfeFlapsMs`, and `vleGearMs` (`AircraftSimulator.cs:780-790,1395-1554`).

Verified critical bugs and gaps:

1. **BUG — Overstress is completely broken (`AircraftSimulator.cs:1487,1492,1524-1553`):** `AddOverstress()` has **zero callers**. `SetOverstress(stress - 1)` resets to `0.0` whenever speed drops below $V_{\text{NE}}$, never accumulates permanent plastic buckling from $n_{\text{limit}} < |n_z| < n_{\text{ult}}$, and is **never read** in the over-G failure check (violating ADR-0020 §3).
2. **Battle-blind overspeed & linear flutter (`AircraftSimulator.cs:1482-1518`):** `stress = max(eas / Vne, mach / Mcrit)` ignores spar, skin, tail, and control-surface mass-balance integrity; `FlutterFatigue` accumulates linearly as `(stress - 1) * 0.45 * dt` instead of quadratically in $\bar{q}/\bar{q}_{\text{ne}} - 1$.
3. **Hardcoded left-only overspeed breakup (`AircraftSimulator.cs:1509-1516`):** Overspeed always detaches `WingOuterL`, then `TailplaneL` — never selecting the weaker, more damaged, or right-hand panel.
4. **Over-coarse over-G model (`AircraftSimulator.cs:1522-1553`):**
   - `sparScale = 0.45 + 1.05 * minSpar` leaves a 94%-destroyed wing (`minSpar = 0.06`) sustaining **51% of limit G** (~4.1 g on Spitfire Mk IX).
   - Scalar `loadG = lift / (m * g)` ignores rolling pull-out wing asymmetry (ADR-0020 §3 tie-break missing; `:1540` checks only `sparL <= sparR`), ignores wing-fuel/engine/store inertial bending relief, ignores `WingOuterL/R` integrity, ignores empennage maneuvering loads, and ignores bending-torsion interaction ($\bar{q} + n_z$).
   - Gust spikes (`DrydenTurbulence`) never accumulate crack fatigue because `_overGAccumSeconds` decays at `2.0 * dt` (`:1551`).
   - Zero structural archetype differentiation across single-spar metal, multi-spar metal, heavy truss bombers, geodetic fabric, wood monocoque, light alloy, and early jets.

### 1.5 Fluid Leaks, Engine Thermals & Seizure

Existing code (`AirframeDamageState.cs:17-24,193-225,371-415,467-550`, `EngineModel.cs:96-118,383-548`, `JetEngineModel.cs:165-180,302-339`, `RocketEngineModel.cs`, `BallisticHitResolver.cs:222-313`) provides single-drain finite fuel leaks, basic `<= 6 cm²` self-sealing decay, and `ThermalWear` (`0..1`) sputtering/seizure.

Verified critical bugs and gaps:

1. **BUG — 10/47 aircraft misclassified for cooling (`EngineModel.cs:441`):** The heuristic `bool isAirCooled = _config.CoolantMaxC >= 180.0;` misclassifies **8 air-cooled radials** (`a20g`, `b17g`, `b24j`, `b26b`, `c47`, `fw190-a8`, `hs129`, `ju52-3m`, carrying `coolantMaxC = 120..170`) as **liquid-cooled** (suffering glycol leaks and rapid coolant seizure) and **2 liquid-cooled Napier Sabre fighters** (`typhoon-1b`, `tempest-v`, `coolantMaxC = 260`) as **air-cooled**.
2. **Engine hits always leak both coolant and oil (`BallisticHitResolver.cs:288`):** `DamageEngineFluid(engIdx, leak, leak * 0.9)` leaks both fluids on every engine hit — even air-cooled radials and turbojets receive `_engineCoolantLeak` — because separate radiator, coolant header, oil cooler, and cylinder-block hit volumes do not exist.
3. **Airflow- and pressure-blind thermodynamics + 12 s idle cliff (`EngineModel.cs:442-494,526-533`):** Cooling `0.020 + 0.060 * radiatorInput` ignores IAS, air density, and propwash; pressurized glycol boiling-point drop on puncture is missing; air-cooled radial cylinder knock-out and baffle/CHT modeling are absent; a hard `12 s` extreme-overheat timer (`:526-533`) seizes an oil-starved engine in 12 s even at idle throttle.
4. **No oil-pressure propeller governor failure:** Zero modeling of hydraulic counterweight (coarse pitch), double-acting Hydromatic (fine-pitch overspeed runaway requiring electric feather), or electric VDM/Curtiss (oil-loss immune) failure modes.
5. **Jet & rocket damage gaps:** `JetEngineModel` omits compressor/turbine blade damage (thrust drop, surge-margin collapse, rotor vibration, EGT creep, tailpipe fire); `RocketEngineModel` ignores fluid/thermal damage and Me 163 hypergolic T-Stoff/C-Stoff leak reactivity.
6. **Fuel topology & bookkeeping bugs:**
   - Hardcoded 3-tank shares `{0.40, 0.30, 0.30}` (`AirframeDamageState.cs:24`) ignore `aircraft.json` `fuelTanks[]`, giving fuselage-tank-only fighters (`spitfire-mk9`, `fw190-a8`, `bf109-g6`, `p47d-25`) 60% of their fuel in phantom `FuelTankWingL/R` boxes generated by `tools/build_hit_volumes.py`.
   - `BurnFuel` (`AircraftSimulator.cs:1352-1380`) **never decrements `_tankFuelFraction[0..2]`**, so tanks stay at `1.0` until leaked; `FuelMassModel.At(State.FuelKg)` accepts only scalar total fuel, so leaking one wing tank causes **zero asymmetric roll weight or CoG shift**.
   - `Controls` lacks tank selector, crossfeed, and shutoff valves; drop tanks (`StoreSystem`) have no hitboxes and cannot be punctured or ignited.
7. **Unexposed engine telemetry:** `AircraftSimulator` does not expose `EngineOilPressurePsiAt(i)`, `EngineThermalWearAt(i)`, or `EngineFuelStarvedAt(i)`.

### 1.6 Aircraft Fire Simulation

Existing code (`AirframeDamageState.cs:25-28,405-446,478-622`, `BallisticHitResolver.cs:289-292`, `DamageModel.cs:47-52,163-203`) tracks 3 fuel zones (`0..2`) and 4 engine bays (`3..6`) in `BurningMask` with flat ignition rolls, linear intensity growth, exposure-timed `EquipmentFailureFlags`, and linear `0.025 * I * dt` burn-through (~40 s).

Verified critical bugs and gaps:

1. **Magic infinite extinguisher on every aircraft (`Controls.Extinguish`, `AirframeDamageState.cs:480,559`):** Holding `X` extinguishes every engine and wing-tank fire on every aircraft in ~1.2 s (`-0.85 /s`), with unlimited charges — even on single-engine fighters that never carried extinguishers and on unplumbed wing tanks.
2. **Zero flight-physics coupling:** No IAS/dive slipstream blowout (or low-speed fanning), no altitude oxygen scaling, and no fuel-shutoff / mixture-cutoff / feathering / cowl-flap effect (engine fire feeds on global `hasTotalFuel` even after engine shutdown).
3. **No ignition physics or tank explosion:** Ignores tank ullage flammability (half-empty vapor explosion vs full liquid suppression), pressurized oil mist on hot exhaust stacks, glycol-mist distinction, and ammunition cook-off.
4. **Wrong propagation & missing thermal spar softening (`AirframeDamageState.cs:509`):** Wing-mounted engine fires (`Engine0..3`) spread to **`Zone 0` (center fuselage)** rather than to the hosting wing tank (`Zone 1/2`) or adjacent wing spar. Aluminum/wood/fabric thermal yield softening ($k_T(T)$), steel firewall hold times, and cockpit heat/CO smoke injury to the pilot are unmodeled.
5. **BUG — `ProjectToLegacy` permanently latches `Damage.Fire` (`AirframeDamageState.cs:684-687`, `AircraftSimulator.cs:578-595`):** `if (maxFire > legacy.Fire) legacy.SetFire(maxFire)` never lowers `legacy.Fire`, while `Damage.Tick` is skipped when `!IsIntact`. Once a fire starts, `Damage.Fire` stays latched ON permanently even after extinguishment, leaving fire audio and HUD/cockpit `FIRE` lamps stuck ON forever.

### 1.7 Aircraft Data Schema, Multiplayer, Visuals, Cockpit, Audio & AI

- **Aircraft data (`game/assets/aircraft/*/`):** `0/47` `damage.json` files specify `armorMmRha`, `structuralHp`, or `selfSealing` overrides (all fall back to 3 empty-mass buckets in `AirframeHitboxLayout.cs:51-57` and `EmptyMassKg > 2000 && id != "ju52-3m"` at `:146`). `27/47` lack `fuelTanks[]` in `aircraft.json`. Missing fields: `coolingType`, `structuralArchetype`, `propGovernorType`, `extinguisherType`/`extinguisherCharges`, `cableRedundancy`, `hasUllageInerting`, and empennage aero decomposition ratios.
- **Multiplayer & Replay (`NetProtocol.cs:255-256,1715-1801`, `NetworkServer.cs:679-688,1553-1571`, `MultiplayerMain.Network.cs:818-840`, `MultiplayerMain.Reconciliation.cs:212-268`):**
  - `TypeAirframeDamage = 29` is `44 B` (`<= 45 B` ADR-0020 cap, leaving `1 B` headroom) and omits `JammedDeflection[]`, `EngineCoolantLeak[]`, `EngineOilLeak[]`, `TankLeakAreaCm2[]`, `TankFuelFraction[]`, `ThermalWear[]`, `FlutterFatigue`, and continuous fire intensities (`ApplyWireState` hardcodes remote fire to `0.65`).
  - **Silent fluid-drain desync:** `TickSystems` (`AirframeDamageState.cs:469-476`) drains `_engineCoolant`/`_engineOil` without bumping `_revision`, so `NetworkServer.cs:1556` never broadcasts dropping coolant/oil levels until an unrelated hit bumps `_revision`.
  - **Unfiltered Channel 0 broadcast (`NetworkServer.cs:1553-1571`):** Sends reliable `TypeAirframeDamage` to every connected peer on ENet Channel 0 with zero relevance filtering and zero per-tick coalescing, risking Channel 0 head-of-line (HoL) blocking and >1 KB/s in 64-player furballs.
  - **BUG — Reconciliation double-steps leaks/wear/fire (`MultiplayerMain.Reconciliation.cs:229-258`):** `ApplyPredictedReplayWithSmoothing` replays up to `MaxReplaySubStepsPerSnapshot` `StepLocal` ticks without snapshotting/restoring `AirframeDamageState`, `EngineModel` thermal/wear, or `State.FuelKg`, accelerating leaks, thermal wear, and fire on every server correction.
  - **OBB blast bypass:** `StoreSystem.Detonate` (`StoreSystem.cs:1080-1109`) subtracts only scalar `target.Health`; `AaaBatteryModel.cs:869-880` + `LivingWorldCatalogs.cs:236-284` uses a coarse 4-quadrant/8-part selector that always leaks `Engine0` coolant+oil and never punctures tanks or ignites fires.
  - **Packet ID inventory (`src/IronSkies.FlightModel/Net/*NetProtocol*.cs`):** Bytes `1..55` are assigned (`1..15` core/inputs, `15..17` globe, `18..25` destruction, `25..29` weather/misc/airframe damage, `30` bombing, `31` rail, `32..33` AAA, `34..38` entities, `39..40` strategic hazards, `41` `TypeInputGunner`, `42..45` OIDC/admin, `46..55` online ops/logistics/logbook, highest `55 = TypeLogbookAction`). Exact next free wire IDs are **`56`** and **`57`**. ENet allocates `LivingWorldChannelCount = 4` channels (`0` control, `1` flight, `2` destruction/rail/AAA/hazard, `3` traffic/fire).
- **Visuals (`SpitfireCombatFx.DamagePlumes.cs:252`, `AircraftVisual.DamageFracture.cs:272`):** Air-cooled radials and jets emit white glycol steam; zero windscreen oil splatter (`CanopyWeatherRig` handles rain/ice only); `EquipmentFailureFlags.CockpitSmoke` has zero visual rendering; no extinguisher discharge plume; remote fire intensity is binary (`0` or `0.65`) and remote control surfaces lose jammed deflections.
- **Cockpit & HUD (`SpitfireCockpit.cs`, `FighterCockpit.cs`, `FighterCockpitMotionModel.cs:118-151`, `HudEnginePanel.cs:1009-1070`, `CockpitPanel.cs:110-245`):** 3D hero cockpits never check `EquipmentFailureFlags.Instruments` (3D needles stay live during `INST FAIL`); `ComputeBf109Pressures` fabricates oil pressure from RPM/OilC instead of reading real `OilPressurePsi`/`OilLevel`; no indicators for `CockpitSmoke`, `PilotCondition.Wounded`, structural overstress/flutter, per-engine fault IDs, or tank/extinguisher status; `FIRE` lamp stays latched ON after extinguishment.
- **Audio (`EngineAudio.cs:486-684`, `SpitfireSoundscapeSynth.cs`):** Driven by latched legacy `Damage.Fire` and `Damage.EngineDamage` (ignores `ThermalWear` sputtering and `OilPressurePsi`); `EngineAudio.cs:565` checks `sim.Damage.EngineSeized` instead of `EngineFailedAt(0)`, so thermal self-seizure plays no seizure audio on Spitfire Mk IX; no structural snap, cable snap, flutter buzz, or extinguisher discharge DSP.
- **AI (`PursuitPilot.cs`, `BomberPilot.cs`, `LearnedPilot.cs`, `TacticalIntentLayer.cs:188`, `PolicyObservationBuilder.cs`):** `PursuitPilot` and `BomberPilot` are 100% damage-blind. `LearnedPilot`/`TacticalIntentLayer` inspect only `EngineIntegrityAt(0)` (blind to engines `1..3`, fires, leaks, thermal wear, jams, and lowered $n_{\text{ult,eff}}$), and `RtbDamaged` holds fixed `0.85` throttle / `0.5` radiator (`:188`), burning out its own wounded engine.

---

## 2. Comparative WW2 Flight-Simulator & Academic Benchmark

### 2.1 Seven-Pillar Simulator Architecture Matrix

| Pillar | *IL-2: Great Battles* (1CGS; DD #243/#245, Patch 4.005) | *DCS World WWII NDM* (Eagle Dynamics; Yo-Yo PFM/NDM) | *IL-2: Cliffs of Dover* (Maddox / Team Fusion) | *War Thunder* (Dagor) / *X-Plane* (BET) / *JSBSim* & *FlightGear* |
| --- | --- | --- | --- | --- |
| **1. Aero Degradation** | Spanwise BET wing/tail cells evaluate local $\alpha, V$, propwash, downwash; skin holes cut local $C_L$ & spike drag, causing asymmetric roll/yaw & glide loss. | Segmented PFM elements coupled to NDM skin cells: perforations drop local $C_L$, add form drag, trigger early local boundary-layer separation (asymmetric wing-drop stall). | Localized panel lift/drag degradation separating fabric-over-truss (Hurricane "Swiss cheese" low structural loss, high flutter/drag) vs stressed skin. | **WT:** Root/mid/tip polar segments shifted by damage. **X-Plane:** Up to 10 BET strips/side; damaged strips scale/zero cleanly. **JSBSim:** Global derivative tables needing external delta hooks. |
| **2. Partial Loss & Mass/Inertia** | Progressive breaks at blueprint joints; updates CoG/mass; wingtip/chunk loss flyable with smooth inputs; clean modular seam visuals critiqued. | Volumetric detachment drives PFM active-element mask; missing segments remove lift/drag at exact lever arms; matches NASA Shah (2008, AIAA-2008-6203) stability collapse. | Individual ribs/spars/geodetic lattice members fail locally (Wellington geodetic load redistribution until clustered hits sag/buckle). | **WT:** Discrete modular chunks (>50% wing = "Severe Damage"). **X-Plane/JSBSim:** Parallel-axis inertia updates with positive-definite clamping to avoid Euler blowup. |
| **3. Control Surfaces & Linkages** | Separates movable surfaces from 3D-routed pushrods/cables; AP strikes snap hinges or sever elevator rods (free-float -> nose-down dive). | 3D-routed cables, rods, bellcranks, hydraulics & independent trim-tab linkages: severance (limp), partial jam/binding, CSU/governor jams. | Discrete per-surface cables routed through fuselage/wings (single severed elevator cable -> asymmetric pitch/slop; trim + differential throttle limp-home). | **WT:** Internal cable modules; partial hit adds sluggishness, blacked-out cable kills axis (critiqued for light tail hits stripping all elevator). |
| **4. Structural Load, Fatigue & Flutter** | **Gold standard for fatigue:** blueprint spar count/thickness/material (brittle wood vs ductile duralumin); damaged spars lower G-limit; over-G accumulates fatigue; $V_{\text{NE}}/\bar{q}$ flutter tears surfaces. | Decouples load-bearing skeleton (spars/longerons/stringers) from skin; ray-traced hits lower spar yield strength so 1 g holds until combat pull or gust snaps wing. | Cumulative airframe stress on spars/ribs; combat hits reduce G tolerance; separates wood, fabric/tube, metal, and geodetic load paths. | **WT:** Spar HP pools per segment (0 HP shears wing regardless of skin). **FlightGear/X-Plane:** Lumped modal spring-mass-damper oscillators with damping against numeric resonance. |
| **5. Fuel Leaks & Self-Sealing** | **Cautionary scope lesson:** 2022–2025 per-aircraft fuel-selector/drop-tank/inerting overhaul stalled & shelved over plumbing complexity; aggregate fuel with caliber-gated sealing. | Spatial 3D tanks with caliber/velocity self-sealing probability and fuel-line routing; distinct fuel vapor vs fluid plumes. | Individual tanks, fuel cocks, and pumps per engine; cutting fuel cock isolates leaking/burning lines. | **WT:** Per-tank leaks; self-sealing rubber plugs small caliber in seconds while HE/fire defeats lining; variable fuel CoG shift. |
| **6. Fluid Leaks & Engine Seizure** | Distinguishes pressurized glycol flash-boil (white steam) vs radial cylinder drop/rough running; progressive friction -> locked prop; Jumo 004 throttle-slam rich fire & high-alt lean flameout. | Volumetric oil/coolant/hydraulic plumbing with pressure & volume; distinct white steam (coolant), brownish haze (oil), white/red mist (hydraulics) + windscreen oil shader; friction runaway -> seizure. | **Gold standard for CEM:** independent CHT, oil-T, glycol-T, oil pressure, pump health; 3D pipes bleed by hole size; windscreen oil splatter; shock-cooling & piston scoring. | **WT:** Fixed leak + overheat countdown timer after empty (water -> red temp -> seizure; oil -> grinding -> seizure); throttling back stretches timer. |
| **7. Aircraft Fire** | Splits fuel vs engine/oil fires; engine fires usually fatal; wing/fuse fires blown out by dive/sideslip (community flagged aggressive sideslip blowout as overly reliable/exploitable). | Tracer/HEI/exhaust ignition on leaking fluid or wood/fabric; **thermal burn-through** continuously weakens adjacent structural nodes (firewall, wing-root spar, mounts); bomber/Mosquito CO2/CH3Br + feather lights. | Dynamic fuel/oil/exhaust fires; fuel cock cutoff + shutdown + high-speed slip smothers external flames away from cockpit before spar/cable burn-through. | **WT:** High instant-explosion RNG on fuel fire; timer HP drain on engine fire; EFS cuts fuel & suppresses engine fire (critiqued for flying torches vs RNG deaths). |

### 2.2 Architectural Trade-Off Synthesis for Iron Skies

1. **Damaged Aerodynamics — Hybrid Baseline-Polar + Fixed-Size Strip-Delta:**
   - Pure stability-derivative perturbation cannot organically model asymmetric tip stall or partial-wing roll/yaw/damping shifts across 47 types without combinatorial tables.
   - Pure BET across 47 aircraft would duplicate high-burden 3D downwash/interference tuning and risk breaking validated `aero.csv` polars and all 47 aircraft + `default` take-off goldens.
   - **Selected architecture:** Keep validated `aero.csv` polars as the intact anchor (zero delta when `IsIntact == true`), overlaid with a fixed-size inline strip/panel-delta struct (`0 B/tick`) derived from `aircraft.json`/`damage.json` geometry (6 wing stations [L/R inner/mid/outer] or inner/outer with panel centroids, 2 H-stab halves, 1–2 V-fins, fuselage/canopy drag station). Each damaged/detached station evaluates local $\alpha_{\text{eff}}$, skin perforation ($\Delta C_{D0}, \Delta C_L, \Delta\alpha_{\text{stall}}$), and lever-arm moments $(\mathbf{r}_i - \mathbf{r}_{\text{cg}}) \times \Delta\mathbf{F}_i$, naturally recovering asymmetric roll, drag-induced yaw, Shah (2008) cross-axis coupling, and $y^2$-weighted rotational damping loss.
2. **Mass, CoG & Inertia:** Recompute mass, CoG, and Steiner inertia tensor on discrete detachment events and quantized fuel-burn/leak steps across **all 47 aircraft**, enforcing symmetric positive-definiteness (SPD) clamping on $I$, positive mass floors, momentum-preserving detachment, and `IsFinite` guards.
3. **Structural Load, Fatigue & Flutter:** Avoid real-time FEM. Use blueprint-parameterized lumped spar archetypes with coupled half-wing bending (including wing-fuel/ordnance inertia relief) + torsion interaction, irreversible low-cycle fatigue accumulation (giving audible/tactile creak/buffet warning before snap), and reduced-$V_f$ damped flutter oscillators when spar stiffness or control mass balance degrades.
4. **Fluid & Thermal Dynamics:** Reject War Thunder countdown timers in favor of coupled lumped-capacity ODEs (`~15–20` `double` ops/engine/tick, `0 B/tick`) tracking coolant pressure/mass/temp/vapor quality, oil pressure/mass/temp/bearing wear, radial dead cylinders/baffles, Jumo 004 blade/surge/creep state, and Me 163 hypergolic reactivity.
5. **Multi-Zone Fire & Burn-Through:** Replace magic extinguisher + linear HP drain with a multi-zone thermal-coupling model where fire intensity responds to fuel/oil supply, altitude $O_2$, cowl/slipstream ventilation, and finite historical agents, while fire heat drives lumped-capacitance structural temperature ODEs ($T_{\text{spar}}, T_{\text{firewall}}, T_{\text{cockpit}}, T_{\text{ammo}}$) that directly lower structural bending strength $k_T(T)$.
6. **Three-Tier Authoritative ENet Sync:** Keep `TypeAirframeDamage` (`29`, `44 B`) intact for structural masks/integrities and add a quantized dirty-flagged extension packet (`TypeAirframeDamageExt = 56`, `<= 28 B`) routed off Channel 0 HoL with relevance filtering and coalescing; clients run deterministic ODEs and debris locally while waiting for server authority on irreversible detachments/kills.

### 2.3 Seven Simulator Damage Pitfalls Explicitly Avoided

| # | Historical Sim Pitfall | Source Lesson | Iron Skies Architectural Guard |
| --- | --- | --- | --- |
| 1 | Binary "glass ceilings" (100.1% G / +1 kt snap; light tail hit kills all elevator) | War Thunder / legacy sims | Progressive fatigue warning band (creak/buffet) before snap; separate partial jam/slop vs cable severance & dual bomber runs. |
| 2 | Phantom snap-roll on minor wing perforations | War Thunder | Calibrate strip-delta lift loss against NASA Shah (2008) & WW2 recoverability: minor skin holes raise drag & stall speed; 25% wingtip loss remains controllable above $1.35\text{–}1.6\,V_{s0}$. |
| 3 | Visual-vs-physics desync (intact model flies like missing wing or vice versa) | War Thunder / early IL-2 | Single authoritative `AirframeDamageState` detachment/jam bitmask drives aero stations, OBB hitboxes, and Godot fracture/debris/surface visuals. |
| 4 | Exploitable sideslip blowout vs helpless RNG instant-kill fires | IL-2 BoX vs War Thunder | Blowout requires fuel feed cut/sealed AND high IAS (`115–155 m/s`) on *external* fires (active pressurized fires fan instead); ullage explosions obey physical Antoine vapor limits; sustained fires guarantee thermal spar burn-through. |
| 5 | Single-tick inertia/CoG singularities & NaN cascades over MP | X-Plane / JSBSim / MP | SPD inertia tensor clamping, positive residual mass floor, momentum-preserving detachment, and `IsFinite` guards at physics and wire ingress. |
| 6 | Over-scoping bespoke per-aircraft plumbing across 47 types | IL-2 BoX 2022–2025 shelved fuel overhaul | Parameterize all 47 aircraft through **7 structural + 4 propulsion archetypes** with compact per-aircraft `aircraft.json`/`damage.json` overrides. |
| 7 | Uniform vulnerability across wood, fabric, geodetic, and alloy | War Thunder wood/fabric critique | Explicit material archetype properties governing skin load fraction, fatigue rate, HE fuze response, fabric burn-off drag, and thermal yield curve $k_T(T)$. |

---

## 3. Engineering Physics & WW2 Combat-Loss Dossier

### 3.1 Battle-Damaged Aerodynamics & Stability

#### Skin Perforation & Petaling (Irwin 1998; Render & Walton; Robinson & Leishman 1998; Ball)

Through-holes bleed high-pressure lower-surface air to the upper suction surface ("jet-in-crossflow"), flattening the suction peak (most severe at $0.25c\text{–}0.50c$), triggering premature local separation, and adding form/wake drag amplified by outward exit petaling ($k_{\text{petal}} = 1.0$ clean AP, $1.6\text{–}2.4$ exit-petalled/HE, $2.8\text{–}3.5$ shredded fabric).

For each wing half $s \in \{L, R\}$ with attached panel integrities $I_{\text{in},s}, I_{\text{out},s} \in [0, 1]$, skin damage fraction $d_s = 1 - (0.60\,I_{\text{in},s} + 0.40\,I_{\text{out},s})$, and accumulated hole area $A_{\text{hole},p}$:

1. **Zero-lift + incidence-coupled drag increment** (replaces flat `0.008 * (1 - I)`):
   $$\Delta C_{D0,\text{skin}} = \sum_{p \in \text{attached}} k_{\text{petal},p}\, c_{d,\text{hole}}\, \frac{A_{\text{hole},p}}{S}, \qquad c_{d,\text{hole}} \in [1.2, 2.2]$$
   $$\Delta C_{D,\text{jet}}(\alpha) = \sum_{s \in \{L,R\}} 0.5\, k_{\text{jet}}\, d_s\, \alpha^2, \qquad k_{\text{jet}} \approx 0.45\text{–}0.75\;\text{rad}^{-2}$$
   - Calibration benchmark (Irwin/Render $0.20c$ quarter-chord hole): $\Delta C_{D0} \approx +0.004\text{ to }+0.015$ per major cannon strike ($+15\text{–}60\%$ of a clean fighter's $C_{D0} \approx 0.022$); torn fabric panel (Wellington/Hurricane): $+0.020\text{ to }+0.045$. Add canopy-loss / fuselage / nacelle perforation increments cleanly from attached fuselage/cockpit/engine hole areas.
2. **Independent left/right wing lift slope, $C_{L,\max}$, and asymmetric stall**:
   $$k_{a,s} = f_{\text{area},s}\,(1 - 0.28\, d_{\text{skin},s}), \qquad \alpha_{\text{stall},s} = \alpha_{\text{stall},0}\,\bigl(1 - 0.28\, d_{\text{skin},s} - 0.12\,\mathbf{1}_{\text{outerDet},s}\bigr)$$
   - A $0.20c$ quarter-chord wound cuts local $C_{L\alpha}$ by $10\text{–}22\%$ and lowers $\alpha_{\text{stall},s}$ by $2^\circ\text{–}5^\circ$ on the damaged wing alone.
   - Evaluate $C_{L,L}(\alpha_{\text{eff},L})$ and $C_{L,R}(\alpha_{\text{eff},R})$ independently using $\alpha_{\text{eff},s} = \alpha \pm \frac{p\, y_{\text{cp},s}}{V}$:
     $$C_L = 0.5\,(C_{L,L} + C_{L,R}), \qquad \Delta C_{l,\text{wing}} = \frac{y_{\text{cp},L}}{b}\,C_{L,L} - \frac{y_{\text{cp},R}}{b}\,C_{L,R}$$
     $$\Delta C_{n,\text{wing}} = \frac{y_{\text{cp},R}}{b}\,C_{D,R} - \frac{y_{\text{cp},L}}{b}\,C_{D,L}$$
     with intact $y_{\text{cp}} \approx 0.212\,b$ and outer-detached $y_{\text{cp}} \approx 0.125\,b$ (or exact panel centroids from `damage.json`). When $\alpha_{\text{stall,dmg}} < \alpha < \alpha_{\text{stall,intact}}$, the wounded wing stalls while the intact wing continues lifting, producing authentic uncommanded wing-drop, incipient autorotation, and landing-approach stall hazards.
3. **Induced drag & pitching-moment shift**:
   - $e_{\text{eff}} = e_0\,(1 - 0.35\,d_{\text{wing,avg}} - 0.25\,n_{\text{outerDet}}/2)$, $b_{\text{eff}} = b\,(1 - 0.20\,n_{\text{outerDet}})$, $AR_{\text{eff}} = b_{\text{eff}}^2 / S_{\text{eff}}$, computed with the **actual post-damage lift coefficient required at current $\alpha$** (fixing the pre-scaled $C_L$ bug; $+35\text{–}70\%$ induced drag on outer-panel loss).
   - Quarter-chord suction-peak loss adds nose-down $\Delta C_{m0} \approx -0.025\,d_{\text{wing,avg}}$.

#### Partial Structural Loss & Decomposed Stability Derivatives

Separate stabilizing empennage contributions from destabilizing fuselage/wing-body contributions so total tail/fin loss genuinely flips static stability signs (eliminating the artificial `0.15` floor while remaining bit-identical at $f_H = f_V = f_W = F_{\text{free}} = 1$):

$$C_{m\alpha} = C_{m\alpha,wb} + f_H\, F_{\text{free},e}\,(C_{m\alpha,0} - C_{m\alpha,wb}), \qquad C_{m\alpha,wb} \approx +0.38\;\text{rad}^{-1}$$
$$C_{mq} = C_{mq,0}\,(0.12 + 0.88\, f_H)$$
$$C_{n\beta} = C_{n\beta,\text{fus}} + f_V\, F_{\text{free},r}\,(C_{n\beta,0} - C_{n\beta,\text{fus}}), \qquad C_{n\beta,\text{fus}} \approx -0.055\;\text{rad}^{-1}$$
$$C_{nr} = C_{nr,0}\,(0.18 + 0.82\, f_V)$$
$$C_{lp} = C_{lp,0}\,\frac{k_{\text{damp},L} + k_{\text{damp},R}}{2}, \qquad k_{\text{damp},s} = 0.22\,I_{\text{in},s} + 0.78\,I_{\text{out},s}$$

| Lost / Damaged Structure | Lift / Drag / Trim Impact | Stability Derivatives | Mass / CoG / Inertia Shift | Survivable vs Fatal Threshold |
| --- | --- | --- | --- | --- |
| **Outer Wing (`WingOuterL/R`, ~35–42% half-span)** | $-13\text{ to }-18\%$ total $C_L$; $+\Delta C_{D0} \approx 0.015\text{–}0.025$; roll bias $\Delta C_{l0} \approx \pm 0.08\text{–}0.14\,C_L$ | $C_{lp}$ drops $-35\text{ to }-42\%$ (outer 40% provides $1 - 0.6^3 = 78\%$ of half-wing damping); $C_{l\beta}$ drops ~30–40%; aileron $-50\%$ | CoG shifts $\Delta y \approx \mp 0.02\text{–}0.04\,b$ toward intact wing; $I_{xx}$ drops $-25\text{ to }-35\%$; $I_{xz}, I_{xy} \neq 0$ | **Survivable** above $V_{\text{min,ctrl}} \approx 1.35\text{–}1.6\,V_{s0}$ using opposite aileron + rudder dihedral roll; **fatal** snap roll below $V_{\text{min,ctrl}}$. |
| **Inner Wing (`WingInnerL/R`, >55% half-span)** | $-50\%$ $C_L$; $\Delta C_{l0} > 0.25\,C_L$ (exceeds max aileron $C_{l\delta_a} \approx 0.06\text{–}0.09$) | $C_{lp}$ drops $-50\%$; instant roll divergence | Massive $I_{xx}$ drop + lateral CoG shift; wing engine/stores/tank shed | **Fatal** departure within 1–2 s. |
| **One Horizontal Tailplane (`TailplaneL` or `R`)** | $\Delta C_{m0} \approx \pm 0.02\text{–}0.05$; elevator $-50\%$; asymmetric roll $\Delta C_{l,\delta_e}$ | Static margin shrinks from 8–12% MAC to **1–4% MAC**; $C_{mq}$ drops $-42\text{ to }-46\%$ | Forward CoG $\Delta x \approx +0.02\text{–}0.05\,\bar{c}$; $I_{yy}$ drops $-8\text{ to }-12\%$ | **Survivable** (historical B-17 *All-American*, P-47, Bf 109) with delicate trim/power pitch control. |
| **Both Horizontal Tailplanes ($f_H < 0.20$)** | Zero elevator authority | $C_{m\alpha} \to +0.30\text{ to }+0.55\;\text{rad}^{-1} > 0$ (statically unstable); $C_{mq}$ drops $-85\text{ to }-90\%$ | Forward CoG insufficient to offset AC jump | **Fatal** pitch divergence / tumble. |
| **Vertical Fin (`Fin`, $f_V \to 0$)** | Rudder authority $0$; exposed stub $\Delta C_{D0} \approx +0.012$ | $C_{n\beta} \to -0.055\;\text{rad}^{-1} < 0$ (weathercock unstable); $C_{nr}$ drops $-75\text{ to }-85\%$ | Slight forward CoG; $I_{zz}$ drops $-8\text{ to }-15\%$ | **Fatal** on single-fin types (flat spin/yaw divergence). **Survivable** on twin-fin bombers (`b24j`, `lancaster-b1`, `halifax-b3`, `b25j`, `bf110-g4`, `p38j`, `pe2`, `tu2`) with 1 of 2 fins lost ($f_V \approx 0.50$). |

### 3.2 Control Linkages, Hinge-Moment Equilibrium, Blowback & Redundancy

Decouple **movable surface integrity** ($I_{\text{surf}}$) from **spatially routed per-axis linkages** (`ControlRunElevator`, `ControlRunAileronL/R`, `ControlRunRudder`, plus per-engine `EngineControlLink[0..3]`), **trim-tab integrity** ($I_{\text{tab}}$), and **mass-balance integrity** ($I_{\text{mb}}$):

1. **Stick-free equilibrium when linkage is severed (`FreeFloat`)** (replaces fake `0.08 * sin(19 * t)`):
   $$C_h = C_{h0} + C_{h\alpha}\,\alpha_{\text{local}} + C_{h\delta}\,\delta + C_{h\delta_t}\,\delta_{\text{tab}} = 0 \implies \delta_{\text{float}} = \operatorname{clamp}\!\left(-\frac{C_{h0} + C_{h\alpha}\,\alpha_{\text{local}} + C_{h\delta_t}\,\delta_{\text{tab}}}{C_{h\delta}},\; -\delta_{\max},\; \delta_{\max}\right)$$
   - Typical WW2 aerodynamically balanced surfaces: $C_{h\alpha} \in [-0.15, -0.35]\;\text{rad}^{-1}$, $C_{h\delta} \in [-0.30, -0.60]\;\text{rad}^{-1}$, $C_{h\delta_t} \in [-0.25, -0.45]\;\text{rad}^{-1}$.
   - **Stick-free stability drop:** $F_{\text{free}} = 1 - \tau \frac{C_{h\alpha}}{C_{h\delta}} \approx 0.72\text{–}0.85$ (reduces $C_{m\alpha}$ or $C_{n\beta}$ by 15–28%).
   - **Fly-by-tab emergency recovery:** If the primary elevator or rudder linkage severs (`FreeFloat`) while the independent trim-tab linkage stays intact ($I_{\text{tab}} > 0.30$), pilot trim $\delta_{\text{tab}}$ drives $\delta_{\text{float}}$ cleanly in the opposite direction.
2. **High-$\bar{q}$ aerodynamic hinge-moment blowback & pilot wounding:**
   $$|\delta_{\max,\text{pilot}}(\bar{q})| = \operatorname{clamp}\!\left(\frac{H_{\text{pilot,max}}}{\bar{q}\,S_c\,\bar{c}_c\,|C_{h\delta}|},\; 0.08,\; 1.0\right)$$
   - Baseline max pilot force: ~250–350 N (stick pitch/roll), ~600–800 N (rudder pedals). Hydraulic boost loss or `PilotCondition.Wounded` cuts $H_{\text{pilot,max}}$ by 40–60% (and lowers `PilotGPhysiology` black-out/GLOC threshold), producing authentic high-speed control stiffening and wounded limp-home handling.
3. **Ballistic jamming & redundancy:**
   - Kinetic/fragment hits near hinge stations can jam any movable surface (`AileronL/R`, `ElevatorL/R`, `Rudder`, `FlapL/R`) at its current deflection (`JammedAtAngle`) or restrict travel (`Sloppy/Restricted`), synced to clients.
   - Heavy bombers (`b17g`) carry dual spatially separated port/starboard control runs (`cableRedundancy = 2`, decremented `2 -> 1 -> 0` by independent hits); twin-fin aircraft retain 50% directional control when one fin/rudder run is lost; single-engine fighters use single elevator/rudder runs and independent L/R aileron rods/cables.

### 3.3 Structural Archetypes, Bending-Torsion Interaction, Fatigue & Flutter

#### Seven WW2 Structural Archetypes

| Archetype Enum | Representative Fleet Types | Clean $n_{\text{lim}} / n_{\text{ult}}$ ($+g$ / $-g$) | Residual Bending $k_{\text{arch}}(I)$ | Fatigue Rate $c_{\text{fat}}$ | Torsional Stiffness $k_{GJ}(I)$ | Thermal / Fire Strength Retention |
| --- | --- | --- | --- | --- | --- | --- |
| `SingleSparMetal` | Spitfire IIa/IX/XIV, Bf 109 F-2/G-6/K-4 | $+6.5\text{–}8.0 / +10.0\text{–}12.0$, $-3.5\text{–}4.0$ | $0.25 + 0.75\,I^{1.35}$ (sharp drop when main spar cut) | $1.00\times$ | $0.35 + 0.65\,I$ (D-box resists torsion until LE torn) | 2024-T3 curve (15–60 s) |
| `MultiSparMetal` | P-47B/D, Fw 190 A-8/D-9, P-51D, Tempest V, Typhoon Ib, P-38J, P-39Q, Ju 87D, Ju 88A, Bf 110G, Hs 129, Il-2M3, Pe-2, Tu-2, B-26B, A-20G | $+5.3\text{–}8.0 / +8.0\text{–}12.0$, $-2.0\text{–}4.0$ | $0.45 + 0.55\,I^{0.85}$ (fail-safe load sharing across 2–3 spars) | $0.70\times$ | $0.45 + 0.55\,I$ | 2024-T3 curve (30–90 s) |
| `HeavyTrussBomber` | B-17G, B-24J (Davis 2-spar $0.35+0.65\,I^{1.15}$), Lancaster, Halifax, B-25J, He 111, Il-4, C-47, Ju 52/3m | $+2.5\text{–}4.5 / +3.75\text{–}6.75$, $-1.0\text{–}2.0$ | $0.50 + 0.50\,I^{0.80}$ | $0.65\times$ | $0.50 + 0.50\,I$ | 2024-T3 curve (40–110 s) |
| `GeodeticFabric` | Wellington B.X, Hurricane IIb (fabric rear/tube), Po-2 (wire/fabric biplane) | $+3.5\text{–}6.8 / +5.25\text{–}10.2$, $-1.75\text{–}3.0$ | $0.60 + 0.40\,I^{0.70}$ (high HE blast redistribution; fabric loss = aero drag, not spar loss) | $0.55\times$ | $0.55 + 0.45\,I$ | Fabric burns off in **10–25 s** ($\Delta C_D \uparrow$); metal lattice holds **45–120 s** |
| `WoodMonocoque` | Mosquito FB VI, Yak-1/3/9, La-5FN/La-7 (*delta-drevesina*), I-16, Ho 229 V3, Me 163 B-1a | $+4.5\text{–}8.0 / +6.75\text{–}12.0$, $-2.0\text{–}4.0$ | $0.38 + 0.62\,I^{1.00}$ (clean holes, no metal crack-zippering) | $0.35\times$ (wood resists cyclic fatigue) | $0.40 + 0.60\,I$ | Pyrolysis $>250^\circ\text{C}$ -> failure in **20–55 s** (*delta-drevesina* $1.5\times$ slower) |
| `LightAlloy` | Future light-alloy types (e.g. A6M Zero, Ki-43) | $+7.0 / +10.5$ (low $V_{\text{NE}}$), $-3.5$ | $0.20 + 0.80\,I^{1.40}$ (thin high-stress skin/spar) | $1.15\times$ | $0.30 + 0.70\,I$ (flutter/reversal prone) | Fast thermal/explosive loss (**10–40 s**) |
| `EarlyJet` | Ar 234 B-2, Me 262 A-1a | $+4.5\text{–}7.0 / +6.75\text{–}10.5$, $-2.0\text{–}3.0$ | $0.42 + 0.58\,I^{0.95}$ | $0.85\times$ | $0.45 + 0.55\,I$ | 2024-T3 + engine pod mount shear (**25–75 s**) |

#### Coupled Half-Wing Bending (with Wing Relief), Torsion, Irreversible Fatigue & Flutter

For each half-wing $s \in \{L, R\}$ at root station $y_0$ (and analogously at mid-span station $y_{\text{out}}$):

1. **Net root bending moment with wing inertial relief** (capturing asymmetric roll, battle damage, and turbulence gusts $\Delta\alpha_g = K_g w_g / V$):
   $$M_{\text{relief},s} = n_z g\,\Bigl[m_{\text{ws},s}(y_{\text{ws}} - y_0) + m_{\text{wf},s}(y_{\text{wf}} - y_0) + m_{\text{ord},s}(y_{\text{ord}} - y_0)\Bigr]$$
   $$M_{b,s} = L_s\,(y_{\text{cp},s} - y_0) - M_{\text{relief},s}, \qquad L_s = \bar{q}\,\frac{S}{2}\,C_{L,s}(\alpha_{\text{eff},s})$$
   Full wing tanks/engines/ordnance relieve $+n_z$ root bending by **15–30%** compared to empty wing tanks at equal gross weight, whereas fuselage bomb loads add zero bending relief.
2. **Dynamic-pressure torsion moment**:
   $$M_{t,s} = \bar{q}\,\frac{S}{2}\,\bar{c}\,\left|C_{m,\text{ac}} + C_{m,\delta_a}\delta_{a,s} + \left(\frac{x_{\text{cp}} - x_{\text{ea}}}{\bar{c}}\right) C_{L,s}\right|$$
   calibrated to ultimate torsion $M_{t,\text{ult},0}$ at $1.25\,V_{\text{NE}}$.
3. **Combined interaction ratio & irreversible crack-growth fatigue ODE** (incorporating thermal strength retention $k_T(T_{\text{spar},s})$ from §3.5 and permanent fatigue $D_{\text{fat},s} \in [0, 0.65]$):
   $$R_{b,s} = \frac{|M_{b,s}|}{M_{b,\text{ult},0}\,k_{\text{arch}}(I_{\text{in},s})\,k_T(T_{\text{spar},s})\,(1 - D_{\text{fat},s})}, \qquad R_{t,s} = \frac{M_{t,s}}{M_{t,\text{ult},0}\,k_{GJ}(I_{\text{in},s})\,k_T(T_{\text{spar},s})\,(1 - D_{\text{fat},s})}$$
   $$R_{\text{comb},s} = \sqrt{R_{b,s}^2 + R_{t,s}^2}$$
   Whenever $R_{\text{comb},s} > 0.667$ (the $1/1.5$ yield-to-ultimate threshold, automatically lowered by damage and heat):
   $$\frac{d D_{\text{fat},s}}{dt} = c_{\text{fat}}\cdot 0.22\cdot(R_{\text{comb},s} - 0.667)^{2.5}\cdot\bigl(1 + 2.5\,(1 - I_{\text{in},s})\bigr)$$
   $D_{\text{fat},s}$ **never decays** in flight (replacing dead `AddOverstress()` and decaying `_overGAccumSeconds`). Sustained $R_{\text{comb},s} \ge 1.0$ for $\ge 0.08\;\text{s}$ (or instantaneous $> 1.15$) snaps the higher-$R_{\text{comb},s}$ panel (eliminating hardcoded left-only breakup; deterministic left tie-break only on exact equality).
4. **Damage- & mass-balance-coupled aeroelastic flutter speed reduction**:
   $$V_{f,\text{wing},s} = V_{f,0}\sqrt{k_{GJ}(I_{\text{in},s})\cdot k_T(T_{\text{spar},s})}, \qquad V_{f,\text{ctrl},p} = V_{f,0}\,(0.48 + 0.52\,I_{\text{mb},p})\,(1 - 0.18\,\mathbf{1}_{\text{FreeFloat},p})$$
   Losing a control surface's mass-balance weight ($I_{\text{mb}} \to 0$) or severing its cable cuts flutter onset speed by **40–55%** (e.g., 240–290 kt IAS on a wounded fighter instead of 420+ kt). Above $V_{\text{EAS}} > V_f$, bounded deterministic oscillation scales with $(V_{\text{EAS}}/V_f - 1)$ and accumulates irreversible `FlutterFatigue` $\propto (\bar{q}/\bar{q}_f - 1)^2\,\Delta t$, tearing off the damaged control surface in 2–6 s or outer wing/tailplane in 4–10 s unless the pilot slows down.

### 3.4 Fluid Leaks & Engine Thermodynamics / Seizure

#### Fuel Orifice Leaks, Self-Sealing Kinetics & Asymmetric Mass

1. **Orifice discharge law** (replaces linear `holeArea * 0.12`):
   $$\dot{m}_{\text{leak},z} = C_d\,A_{\text{eff},z}\sqrt{2\,\rho_{\text{fuel}}\,\Delta P_z}, \qquad C_d \approx 0.62,\quad \rho_{\text{avgas}} = 720\;\text{kg/m}^3,\quad \rho_{\text{J2}} = 815\;\text{kg/m}^3$$
   - Gravity head: $\Delta P_{\text{grav}} = \rho_{\text{fuel}}\,g\,h_{\text{tank}}\,f_{\text{fill},z}\,\max(0.15, n_z) \approx 2\text{–}7\;\text{kPa}$ ($\approx 0.10\text{–}0.19\;\text{kg/s}$ per $1\;\text{cm}^2$ hole).
   - Boost-pump / pressurized header line: $\Delta P_{\text{pump}} \approx 35\text{–}105\;\text{kPa}$ ($\approx 0.44\text{–}0.76\;\text{kg/s}$ per $1\;\text{cm}^2$ hole). Switching off the boost pump or isolating the tank selector drops $\Delta P_z$ back to gravity head (or `0` for an isolated feed line).
2. **Self-sealing kinetics (caliber- and temperature-gated):**
   - Kinetic punctures $\le 12.7\;\text{mm}$ ($A_0 \le 1.8\;\text{cm}^2$ entry, $\le 5.5\;\text{cm}^2$ tumbled exit) seal cleanly in 5–45 s, slowed at cold high-altitude fuel temperatures:
     $$\tau_{\text{seal}}(T_{\text{fuel}}) = \tau_0\,\operatorname{clamp}\bigl(1 + 0.035\,(15 - T_{\text{fuel}}),\; 0.7,\; 3.0\bigr)$$
     ($\tau_0 \approx 8\;\text{s}$ for `.303`/`7.92 mm`, `20 s` for `.50 cal`; $3\text{–}6\;\text{cm}^2$ leaves ~2% weep).
   - `20/30 mm` HE/HEI/*Minengeschoss* detonations ($A_0 > 6.0\;\text{cm}^2$ or blast-tear flag) shred the rubber carcass and **never seal** (max 15–20% contraction). Unprotected tanks and external drop tanks never seal.
3. **Asymmetric fuel CoG shift & tank selector:** Per-tank `TankFuelKg[z]` decrements during both normal `BurnFuel` and leaks, feeding `FuelMassModel` directly so losing a 250 kg wing tank at $y = 2.5\;\text{m}$ on a 4,000 kg aircraft shifts CoG $0.16\;\text{m}$ laterally (~15–25% continuous opposite aileron trim).

#### Liquid-Cooled Depressurization & Flash-Boil Thermodynamics

For 70/30 water–ethylene glycol ($p_r = P_{\text{sys}} / 101325\;\text{Pa}$):

$$P_{\text{sys}} = P_{\text{amb}}(h) + (1 - \mathbf{1}_{\text{breached}})\,\Delta P_{\text{cap}}, \qquad T_{\text{boil}}(p_r) = 104.5 + 29.8\,\ln(p_r) + 1.8\,(\ln p_r)^2\;\;[{}^\circ\text{C}]$$

- Intact Merlin ($\Delta P_{\text{cap}} = 175\text{–}205\;\text{kPa}$, 25–30 psi): $T_{\text{boil}} \approx 136\text{–}140^\circ\text{C}$ at SL ($127^\circ\text{C}$ at 6 km). Intact DB 605 ($\Delta P_{\text{cap}} = 85\text{–}110\;\text{kPa}$, 12–16 psi): $T_{\text{boil}} \approx 122\text{–}125^\circ\text{C}$ at SL ($110^\circ\text{C}$ at 6 km).
- **On breach:** $P_{\text{sys}} \to P_{\text{amb}}(h)$ immediately, dropping $T_{\text{boil}}$ to **$104.5^\circ\text{C}$ at SL, $84^\circ\text{C}$ at 6 km, and $73^\circ\text{C}$ at 9 km**. Superheat $\Delta T_{\text{sup}} = \max(0, T_{\text{cool}} - T_{\text{boil}})$ drives flash-boil vapor loss $\dot{m}_{\text{boil}}$ and vapor-lock fraction $x_v = \operatorname{clamp}(\Delta T_{\text{sup}}/18.0 + (1 - f_{\text{cool}}), 0, 1)$, collapsing effective cooling conductance $h_{\text{eff}} = h_{\text{air}}(V_{\text{IAS}}, \rho, V_{\text{propwash}}, \theta_{\text{rad}})\,(1 - 0.85\,x_v)\,f_{\text{cool}}^{0.6}$ while heat capacity falls $\propto f_{\text{cool}}$.

| Breach Site | Pressurization | Drain Time (Full / Idle) | Combat-Power Survival | Throttled-Back (30–40% / Glide) Survival | Failure Mode |
| --- | --- | --- | --- | --- | --- |
| **Radiator Core (`.303`/`.50`)** | Lost immediately | 60–180 s / 180–400 s | **2.5–5 min** | **8–20+ min** (radiator open, cool air) | Gradual boil-off -> head warp -> seizure |
| **Radiator / Main Line (`20 mm`)** | Lost immediately | 15–45 s / 30–90 s | **1–2.5 min** | **3–6 min** | Rapid boil-off -> steam-lock -> detonation/seizure |
| **Header / Expansion Tank** | Lost + vapor lock | 20–60 s | **1.5–3 min** | **4–8 min** | Immediate cylinder-head cavitation/hotspots |
| **Cylinder Block Jacket** | Lost + gas blow-in | 10–30 s | **45–120 s** | **2–4 min** | Severe hot-spot piston seizure / cracked head |

#### Viscous Oil Seizure, Propeller Governor Failure & Windscreen Oil

- **Oil film & boundary friction:** Oil pressure-line/cooler breach drains in 20–90 s; oil tank gravity puncture drains in 90–300 s. Lubricating film factor:
  $$\phi_{\text{film}} = \operatorname{clamp}\!\left(\frac{P_{\text{oil}}}{25\;\text{psi}}, 0, 1\right)\cdot\operatorname{clamp}\!\left(1 - \frac{\max(0, T_{\text{oil}} - 115)}{65}, 0.15, 1\right)$$
  When $\phi_{\text{film}} < 1$, boundary friction injects $\dot{Q}_{\text{fric}} = k_{\text{fric}}(1 - \phi_{\text{film}})(\text{RPM}/\text{RPM}_{\max})^2$ and integrates bearing wear $\frac{dW_{\text{brg}}}{dt} \propto (1 - \phi_{\text{film}})^2 (\text{RPM}/\text{RPM}_{\max})^2$, throwing a rod or seizing the crank in **1.5–3.5 min at combat power** or **4–8 min at low RPM/idle** (eliminating the hard `12 s` idle cliff).
- **Three `PropGovernorType` failure modes** (plus `Fixed` / `None`):
  1. `CounterweightHydraulic` (early Hamilton Standard, VISh, many Rotol): $P_{\text{oil}} < 25\;\text{psi}$ -> counterweights drive blades to **full coarse pitch** (safe low RPM, moderate drag).
  2. `HydromaticDoubleActing` (late Hamilton Standard Hydromatic on P-51D/B-17G/B-24J, de Havilland Hydromatic on Lancaster/Mosquito/Typhoon/Tempest): $P_{\text{oil}} < 25\;\text{psi}$ -> blades drift to **fine pitch -> overspeed runaway** ($>115\text{–}130\%$ RPM, severe windmilling drag, rapid seizure/fire) unless pilot engages the independent **electric feathering pump**.
  3. `ElectricVdmOrCurtiss` (VDM on Bf 109/Fw 190/Ju 88/He 111/Bf 110; Curtiss Electric on P-47/P-38/P-39/B-26): **immune to oil loss**, retaining pitch/feathering unless `EquipmentFailureFlags.Electrical` fails (locks blade angle as fixed-pitch).
- **Windscreen oil obscuration:** Tractor nose-engine oil leaks integrate $\dot{O}_{\text{oil}} = k_{\text{spray}}\,\dot{m}_{\text{oil,leak}}\,\mathbf{1}_{\text{tractorNose}}$ (`O_oil` clamped `0..0.92`; slight IAS/rain thinning, never clears fully) feeding the ADR-0015 windscreen oil shader.

#### Air-Cooled Radials, Early Axial Turbojets (`Jumo 004B`) & Rockets (`Me 163`)

- **Air-cooled radials (`coolingType = "air"`):** Zero liquid coolant vulnerability. Discrete dead cylinders $N_{\text{dead}} \in [0, N_{\text{cyl}}]$ (5, 14, or 18 cylinders) reduce power by $\approx 1.15 / N_{\text{cyl}}$ each (including dead-piston pumping loss), add high-frequency roughness, and raise unburned fuel/oil exhaust fire risk; losing 1–2 cylinders stays flyable if the oil gallery survives. Baffle/cowl damage (`baffleIntegrity`) degrades fin conductance, driving CHT past $260^\circ\text{C}$ (detonation/derate) and $300^\circ\text{C}$ (seizure) unless mitigated by open cowl flaps, rich mixture, higher IAS, and lower MAP. Front annular oil coolers (BMW 801 on `fw190-a8`) are high-probability nose oil-leak volumes.
- **Early axial turbojet (`coolingType = "jet"`, `Jumo 004B` on `ar234-b2`, `me262-a1a`, `ho229-v3`):** Compressor/turbine blade ballistic damage $D_{\text{blade}} \in [0, 1]$ cuts thrust by $(1 - 0.85\,D_{\text{blade}})$, collapses compressor surge margin (`JetFlameoutThrottleRatePerSec` scaled by $1 - 0.75\,D_{\text{blade}}$), adds rotor vibration, and elevates EGT by $+180^\circ\text{C}\,D_{\text{blade}}$. Tinidur turbine creep above $750^\circ\text{C}$ grows $\propto (\text{EGT} - 750)^2$, causing blade liberation/seizure in 15–60 s. J2 diesel/kerosene leaks into hot nacelles/tailpipes ($>450^\circ\text{C}$) or surge-pooled fuel ignite fierce **tailpipe/nacelle fires** controllable by HP fuel-cock cutoff + high-airflow dive below 4 km.
- **Liquid bipropellant rocket (`coolingType = "rocket"`, `me163-b1a`):** Puncturing pressurized T-Stoff (80% $\text{H}_2\text{O}_2$) or C-Stoff (hydrazine/methanol) tanks or lines produces violent hypergolic autoignition/explosion on cross-contact or catalyst exposure; shutting off fuel flow and jettisoning/venting residual propellant is the sole mitigation.

### 3.5 Aircraft Fire — #1 Historical WW2 Combat-Loss Mechanism

#### WW2 ORS Calibration & Fluid Flammability

- **RAF Bomber Command ORS** (Smeed losses division, evader surveys): **81% (26 of 32)** verified loss cases involved onboard fire; ~**50%** were judged otherwise flyable to base; primary origins were **engines (~34%)** and **fuel tanks (~28%)**.
- **USAAF / Ball (*Aircraft Combat Survivability*):** Fire and fuel-tank explosions caused **40–60%** of total WW2 aircraft combat losses across fighters and bombers.
- **Historical survival windows:** Uncontained wing/fuselage fuel fire -> structural breakup or cockpit breach in **15–90 s** (fighters) / **30–180 s** (heavy bombers); engine-bay fire behind steel firewall -> **60–180 s** before firewall breach or wing-root spread if fuel/oil stay fed.

| Fluid / Medium | Flash Point ($^\circ\text{C}$) | Autoignition ($^\circ\text{C}$) | Vapor LFL–UFL (% vol) | Combat Ignition Mechanism |
| --- | --- | --- | --- | --- |
| **100/130 Avgas** | $-43$ | $280\text{–}440$ | $1.3\%\text{–}7.6\%$ | Incendiary/API/HEI spark in tank ullage or external leaking spray; hot exhaust |
| **J2 Diesel / Kerosene** | $+40\text{–}65$ | $210\text{–}250$ | $0.7\%\text{–}5.0\%$ | Too lean in cold tank ullage; ignites readily as mist on hot turbine/tailpipe ($>350^\circ\text{C}$) |
| **Engine Oil Mist** | $+205\text{–}235$ | $350\text{–}400$ | $0.6\%\text{–}6.5\%$ (mist) | Pressurized oil spray onto $600\text{–}850^\circ\text{C}$ exhaust stacks / turbocharger |
| **70/30 Water–Glycol** | $+111$ (pure glycol) | $400$ | Weak mist only | Dense white steam plume; ignites only as fine mist on glowing exhaust |
| **Ammo (Cordite / NC)** | — | **150–180** (Cordite) / **170–200** (NC) | Solid propellant | Thermal cook-off -> staggered discharges; 20/30 mm HEI belt blasts host wing/nose |

#### Antoine Vapor-Pressure Ullage Explosion Physics

Calibrated to MIL-G-5572 (7.0 psi RVP Avgas) and $+45^\circ\text{C}$ flashpoint J2 kerosene:

$$P_{\text{sat,avgas}}(T_C) = 10^{5.18 - \frac{920}{T_C + 225}}\;[\text{kPa}], \qquad P_{\text{sat,J2}}(T_C) = 10^{6.20 - \frac{1650}{T_C + 215}}\;[\text{kPa}], \qquad y_{\text{vap}} = \frac{P_{\text{sat}}(T_{\text{fuel}})}{P_{\text{amb}}(h)}$$

On incendiary/HEI penetration into tank $z$:

- Requires ullage volume $u_z = 1 - f_{\text{fill},z} > 0.12$ (>90% full liquid tanks cannot detonate in ullage — hydraulic ram ruptures skin into an external leak fire) **and** $y_{\text{vap}} \in [0.85\,\text{LFL},\; 1.15\,\text{UFL}]$ (for Avgas: cold/high-altitude $-43^\circ\text{C}$ to $-10^\circ\text{C}$ or descent venting; warm sea-level ullage is over-rich at $y_v \approx 20\%$ and burns externally at the exit hole where air dilutes it).
- Explosion probability:
  $$P_{\text{expl}} = p_{\text{proj}}\cdot\operatorname{smooth}(u_z)\cdot\mathbf{1}_{\text{inFlammableBand}}\cdot(1 - 0.85\,\mathbf{1}_{\text{inerted}})\cdot(1 - 0.55\,\mathbf{1}_{\text{selfSeal,smallCal}})$$
  with $p_{\text{proj}} = 0.04$ (ball/AP), $0.22$ (tracer), $0.55$ (API/I), $0.85$ (20/30 mm HEI). Note late Soviet exhaust-gas ullage inerting (`la5fn`, `la7`, `il2m3`, `pe2`, `tu2`, `yak3`, `yak9`) cuts ullage explosion risk by 85%.

#### Four Fire Classes, Thermal Propagation & Structural Spar Softening

Track four distinct classes across engine bays (`0..3`), fuel tanks, and cockpit/ammo bays: **(1) `EngineOilFuel`**, **(2) `PressurizedFuelLine`**, **(3) `FuelTank`**, and **(4) `Tailpipe` / `Ammo`**. Wing-mounted engine fires propagate along real structural adjacency (nacelle -> hosting wing spar + wing tank `Zone 1/2`), never teleporting to `Zone 0` center fuselage.

- **Fire intensity ODE** (with altitude oxygen $\phi_{O_2}(h) = (P_{\text{amb}}(h)/P_0)^{0.70}$):
  - Internal/baffled engine-bay & pressurized-line fires are *fanned* by airflow: $\phi_{\text{air}} = (0.35 + 0.65\,\theta_{\text{cowl}})\,(1 + 0.65\,\min(V_{\text{IAS}}/100, 1.5))$. Closing cowl flaps + feathering cuts $\phi_{\text{air}} \to 0.25$.
  - External/fuel-cut slipstream fires obey Damköhler blowout above $V_{\text{blow}} \approx 115\text{–}155\;\text{m/s}$ IAS **only when fuel feed is cut or sealed** (unattainable while a pressurized line gushes):
    $$\dot{I}_k = c_{\text{grow}}\,\phi_{O_2}\,\phi_{\text{air}}\,f_{\text{fuel},k}\,(1 - I_k) - c_{\text{starve}}\,(1 - f_{\text{fuel},k})\,I_k - c_{\text{blow}}\,\max\!\left(0, \frac{V_{\text{IAS}} - V_{\text{blow}}(f_{\text{fuel},k})}{35}\right) I_k - c_{\text{ext}}\,\eta_{\text{ext}}\,E_{\text{agent},k}$$
- **Lumped-capacitance structural temperature ODE** (for wing spars, steel firewalls, cockpit, and ammo bays):
  $$C_{\text{th},p}\,\frac{dT_p}{dt} = \dot{Q}_{\max,p}\,I_k\,\psi_{\text{slip}}(\beta) - h_{\text{conv}}(V_{\text{IAS}}, \rho)\,(T_p - T_{\text{amb}})$$
  - **Sideslip plume deflection $\psi_{\text{slip}}(\beta)$:** Slipping *away* from a burning wing/engine sweeps the external plume outboard ($\psi_{\text{slip}}: 1.0 \to 0.30$ at $|\beta| \approx 8^\circ\text{–}12^\circ$, protecting wing root/cockpit); slipping *into* the fire raises $\psi_{\text{slip}} \to 1.35$.
- **Thermal yield retention $k_T(T_s)$ coupled directly into §3.3 bending failure $R_{b,s}$:**
  - **2024-T3 Alclad / Duralumin** (heated at $5\text{–}14^\circ\text{C/s}$ under active flame): $k_T = 1.00$ ($\le 150^\circ\text{C}$), $0.74$ ($200^\circ\text{C}$, permanent overaging floor tracked via `MaxTempSeenC` so cooling never restores lost temper), $0.42$ ($260^\circ\text{C}$), $0.20$ ($315^\circ\text{C}$), $0.05$ ($\ge 400^\circ\text{C}$). A burning wing snaps under 3 g in **15–30 s** and under 1 g level flight in **45–90 s**.
  - **Wood/Plywood (`mosquito-fb6`, `yak1/3/9`, `la5fn/7`):** $k_T = 1.00$ to $180^\circ\text{C}$, linear drop to $0.10$ at $330^\circ\text{C}$ (failure in **20–55 s**; *delta-drevesina* $1.5\times$ slower).
  - **Fabric (`wellington-bx`, `hurricane-mk2b`, `po2`):** Skin burns away above $220^\circ\text{C}$ in **10–25 s** (severe drag/lift loss) while underlying geodetic/tube structure follows metal $k_T$.
  - **Firewall breach, cockpit injury & ammo cook-off:** Steel/asbestos engine firewalls hold **60–180 s** (forward fuselage tanks ahead of the cockpit on `spitfire-mk2a/9/14`, `hurricane-mk2b`, `bf109-*` breach in **15–45 s**), after which rising `CockpitTempC` and `CockpitSmoke` wound (`PilotCondition.Wounded`) and then kill the pilot unless bailed out. Ammo bays exceeding $165^\circ\text{C}$ (British cordite) or $185^\circ\text{C}$ (US/German nitrocellulose) trigger staggered cook-offs, with 20/30 mm HEI belts inflicting explosive damage to host wing/nose structure.

#### Countermeasures Effectiveness Matrix

| Countermeasure | Mechanism & Precondition | Quantitative Effect | Fleet Availability |
| --- | --- | --- | --- |
| **Fuel Shutoff / Idle-Cutoff** | Sets $f_{\text{fuel,line}} \to 0$ | Starves pressurized line & engine fuel fires in **3–10 s** (mandatory prerequisite) | All 47 aircraft |
| **Propeller Feathering** | Halts windmilling RPM (stops mechanical oil/fuel pumps & fan airflow) | Cuts engine-bay $\phi_{\text{air}}$ by 40% & stops windmilling oil feed | Multi-engine bombers, Mosquito, P-38, Tu-2, C-47 |
| **Cowl-Flap / Radiator Closure** | Chokes engine-bay airflow | Cuts $\phi_{\text{air}}$ by 50–65%; doubles chemical extinguisher $\eta_{\text{ext}}$ ($2.0\times$) | Air-cooled radials & shuttered inlines |
| **High-IAS Dive Blowout** | Exceeds Damköhler $V_{\text{blow}}$ (`115–155 m/s` IAS) | Extinguishes **external fuel-cut/sealed** fires; **fans** active internal/pressurized fires ($+40\text{–}65\%$ heat!) | All aircraft ($V_{\text{NE}}$-limited) |
| **Sideslip Away from Fire** | Deflects external plume by $\beta$ | Cuts fuselage/cockpit/root heat flux **50–70%** (buys escape/extinguish window) | All aircraft |
| **Graviner Methyl Bromide ($\text{CH}_3\text{Br}$)** | Chemical flame-chain inhibitor, 1–2 finite bottles (3 s burst) | $\eta_{\text{ext}} = 0.90$ with cowl closed & fuel off; drops to $0.30$ in open $>100\;\text{m/s}$ slipstream | `lancaster-b1`, `halifax-b3`, `wellington-bx`, `mosquito-fb6`, late `tempest-v` |
| **USAAF / Luftwaffe / VVS $\text{CO}_2$ Bottle** | Oxygen displacement, 1–2 finite bottles (3–4 s burst) | $\eta_{\text{ext}} = 0.75$ with cowl closed & feathered; $0.20$ in open slipstream | `b17g`, `b24j`, `b25j`, `b26b`, `a20g`, `c47`, `he111-h16`, `ju88-a4`, `ju52-3m`, `bf110-g4`, `hs129`, `il4`, `pe2`, `tu2`, `ar234-b2`, `me262-a1a`, `ho229-v3` |
| **High Altitude ($>7.5\;\text{km}$)** | Low ambient $p_{O_2}$ | Cuts open flame intensity 40–50% ($\phi_{O_2}$); slows spread without extinguishing rich spray alone | All aircraft |

---

## 4. Complete 47-Aircraft Fleet Archetype & Bug Audit Table

Every flyable aircraft under `game/assets/aircraft/*/` (`main` @ `cd170804d`) mapped to its target ADR-0068 data-driven archetype, explicit propulsion/cooling class, propeller governor, tank protection, extinguisher config, and verified current codebase defects (`[COOL-BUG]` = misclassified by `CoolantMaxC >= 180.0`; `[NO-TANKS]` = missing `fuelTanks[]` causing dead CoG shift; `[PHANTOM-W]` = phantom wing tanks in `damage.json`).

| # | Aircraft ID | Structural Archetype | Cooling Type (Current Bug) | Prop Governor | Fuel Layout & Protection (Audit) | Extinguisher | Redundancy & Special Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | `a20g` | `MultiSparMetal` | `AirRadial` (`[COOL-BUG]` 120°C) | `HydromaticDoubleActing` | Wing + fuse, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Twin engine, electric feather |
| 2 | `ar234-b2` | `EarlyJet` | `AxialJet` (Jumo 004B) | `None` | Fuse J2 kerosene, self-sealing (`[NO-TANKS]`) | `CO2` (1/nacelle) | Low ullage risk; tailpipe/surge fire |
| 3 | `b17g` | `HeavyTrussBomber` | `AirRadial` (`[COOL-BUG]` 120°C) | `HydromaticDoubleActing` | 4–6 wing cells, self-sealing (`[NO-TANKS]`) | `CO2` (2/eng) | Dual-path cables + C-1 autopilot, elec feather |
| 4 | `b24j` | `HeavyTrussBomber` | `AirRadial` (`[COOL-BUG]` 170°C) | `HydromaticDoubleActing` | Wing cells, self-sealing (`[NO-TANKS]`) | `CO2` (2/eng) | Davis 2-spar override; twin fins/rudders |
| 5 | `b25j` | `HeavyTrussBomber` | `AirRadial` (250°C) | `HydromaticDoubleActing` | Wing cells, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Twin fins/rudders, elec feather |
| 6 | `b26b` | `MultiSparMetal` | `AirRadial` (`[COOL-BUG]` 120°C) | `ElectricVdmOrCurtiss` | Mareng wing cells, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Curtiss Electric oil-loss immune props |
| 7 | `bf109-f2` | `SingleSparMetal` | `Liquid` (DB 601N, 120°C) | `ElectricVdmOrCurtiss` | Fuse tank behind/under pilot (early seal) | `None` | Single cables; VDM electric prop |
| 8 | `bf109-g6` | `SingleSparMetal` | `Liquid` (DB 605A, 120°C) | `ElectricVdmOrCurtiss` | Fuse tank, self-sealing (`[PHANTOM-W]`) | `None` | Single cables; fuse fire threatens cockpit |
| 9 | `bf109-k4` | `SingleSparMetal` | `Liquid` (DB 605D, 120°C) | `ElectricVdmOrCurtiss` | Fuse tank, self-sealing (`[NO-TANKS]`) | `None` | Single cables; VDM electric prop |
| 10 | `bf110-g4` | `MultiSparMetal` | `Liquid` (2× DB 605B, 120°C) | `ElectricVdmOrCurtiss` | Wing tanks, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Twin fins/rudders; VDM electric props |
| 11 | `c47` | `HeavyTrussBomber` | `AirRadial` (`[COOL-BUG]` 120°C) | `HydromaticDoubleActing` | Unprotected wing tanks (`[NO-TANKS]`) | `CO2` (1/eng) | Multi-spar DC-3 wing; electric feather |
| 12 | `fw190-a8` | `MultiSparMetal` | `AirRadial` (`[COOL-BUG]` 120°C) | `ElectricVdmOrCurtiss` | Fuse tanks, self-sealing (`[PHANTOM-W]`) | `None` | BMW 801 nose oil cooler hotspot; pushrods |
| 13 | `fw190-d9` | `MultiSparMetal` | `Liquid` (Jumo 213A, 120°C) | `ElectricVdmOrCurtiss` | Fuse tanks, self-sealing (`[NO-TANKS]`) | `None` | Annular nose radiator hotspot; pushrods |
| 14 | `halifax-b3` | `HeavyTrussBomber` | `AirRadial` (250°C) | `CounterweightHydraulic` | Wing tanks, self-sealing (`[NO-TANKS]`) | `MethylBromide` (2/eng) | Twin fins/rudders; Graviner bottles |
| 15 | `he111-h16` | `HeavyTrussBomber` | `Liquid` (2× Jumo 211F, 120°C) | `ElectricVdmOrCurtiss` | Wing + fuse, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Single fin; VDM electric props |
| 16 | `ho229-v3` | `WoodMonocoque` | `AxialJet` (2× Jumo 004B) | `None` | Wing J2 tanks, self-sealing (`[NO-TANKS]`) | `CO2` (1/nacelle) | Tailless flying wing (elevons + drag rudders) |
| 17 | `hs129` | `MultiSparMetal` | `AirRadial` (`[COOL-BUG]` 140°C) | `ElectricVdmOrCurtiss` | Center + wing, self-sealing | `CO2` (1/eng) | Heavy armored steel cockpit/nose tub |
| 18 | `hurricane-mk2b` | `GeodeticFabric` | `Liquid` (Merlin XX, 125°C) | `CounterweightHydraulic` | Wing + nose reserve tank, self-sealing | `None` | Fabric rear truss -> high drag on burn |
| 19 | `i16` | `WoodMonocoque` | `AirRadial` (M-63, 220°C) | `CounterweightHydraulic` | Unprotected fuse tank ahead of pilot | `None` | Compact wood/fabric; high fire risk |
| 20 | `il2m3` | `MultiSparMetal` | `Liquid` (AM-38F, 120°C) | `CounterweightHydraulic` | Armored-tub fuse tanks + inert purge | `None` | Steel armor hull protects engine/rad/pilot |
| 21 | `il4` | `HeavyTrussBomber` | `AirRadial` (M-88B, 230°C) | `CounterweightHydraulic` | Wing + fuse, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Single fin; mixed wood nose/tail sections |
| 22 | `ju52-3m` | `HeavyTrussBomber` | `AirRadial` (`[COOL-BUG]` 120°C) | `Fixed` | Unprotected wing tanks (`[NO-TANKS]`) | `CO2` (1/eng) | 3-engine corrugated multi-spar; low $V_{\text{NE}}$ |
| 23 | `ju87d` | `MultiSparMetal` | `Liquid` (Jumo 211J, 120°C) | `ElectricVdmOrCurtiss` | Wing tanks, self-sealing | `None` | 2-spar dive-rated; fixed gear; dive brakes |
| 24 | `ju88-a4` | `MultiSparMetal` | `Liquid` (2× Jumo 211J, 120°C) | `ElectricVdmOrCurtiss` | Wing + fuse, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Dive-rated 2-spar; VDM feather |
| 25 | `la5fn` | `WoodMonocoque` | `AirRadial` (ASh-82FN, 215°C) | `CounterweightHydraulic` | Wing tanks, self-sealing + inert purge | `None` | *Delta-drevesina* ($1.5\times$ wood fire resist) |
| 26 | `la7` | `WoodMonocoque` | `AirRadial` (ASh-82FN, 215°C) | `CounterweightHydraulic` | Wing tanks, self-sealing + inert purge | `None` | *Delta-drevesina* + metal spar caps |
| 27 | `lancaster-b1` | `HeavyTrussBomber` | `Liquid` (4× Merlin, 120°C) | `HydromaticDoubleActing` | 6 wing tanks, self-sealing (`[NO-TANKS]`) | `MethylBromide` (2/eng) | Twin fins/rudders; large wing fuel relief |
| 28 | `me163-b1a` | `WoodMonocoque` | `Rocket` (HWK 109-509A-2) | `None` | Unprotected T-Stoff/C-Stoff (`[NO-TANKS]`) | `None` | Hypergolic reactivity on breach; tailless |
| 29 | `me262-a1a` | `EarlyJet` | `AxialJet` (2× Jumo 004B) | `None` | Fuse J2 tanks, self-sealing (`[NO-TANKS]`) | `CO2` (1/nacelle) | Swept all-metal wing; pod surge/tailpipe fire |
| 30 | `mosquito-fb6` | `WoodMonocoque` | `Liquid` (2× Merlin, 125°C) | `HydromaticDoubleActing` | Wing + center, self-sealing (`[NO-TANKS]`) | `MethylBromide` (1/eng) | Fatigue-immune wood; fast wood pyrolysis |
| 31 | `p38j` | `MultiSparMetal` | `Liquid` (2× V-1710, 135°C) | `ElectricVdmOrCurtiss` | Center + wing, self-sealing (`[NO-TANKS]`) | `CO2` (1/eng) | Twin booms & twin fins; Curtiss Electric |
| 32 | `p39q` | `MultiSparMetal` | `Liquid` (mid V-1710, 125°C) | `ElectricVdmOrCurtiss` | Wing tanks, self-sealing | `None` | Mid-engine + driveshaft; nose 37 mm cannon |
| 33 | `p47b` | `MultiSparMetal` | `AirRadial` (R-2800, 260°C) | `ElectricVdmOrCurtiss` | Fuse tanks, self-sealing | `None` | Heavy 3-spar; Curtiss Electric; turboducting |
| 34 | `p47d-25` | `MultiSparMetal` | `AirRadial` (R-2800, 260°C) | `ElectricVdmOrCurtiss` | Fuse + wing-root, self-sealing (`[PHANTOM-W]`) | `None` | Heavy 3-spar; oil-loss immune prop |
| 35 | `p51d-25` | `MultiSparMetal` | `Liquid` (Merlin 30 psi, 150°C) | `HydromaticDoubleActing` | Wing + aft fuse, self-sealing | `None` | Belly glycol/oil radiator hotspot |
| 36 | `pe2` | `MultiSparMetal` | `Liquid` (2× VK-105PF, 115°C) | `CounterweightHydraulic` | Wing + fuse, self-sealing + inert (`[NO-TANKS]`) | `CO2` (1/eng) | Twin fins/rudders; dive-bomber 2-spar |
| 37 | `po2` | `GeodeticFabric` | `AirRadial` (M-11D, 235°C) | `Fixed` | Unprotected fuse tank | `None` | Wire-braced fabric biplane; low $V_{\text{NE}}$ |
| 38 | `spitfire-mk14` | `SingleSparMetal` | `Liquid` (Griffon 65, 135°C) | `CounterweightHydraulic` | Fuse + LE wing, self-sealing (`[NO-TANKS]`) | `None` | Forward fuse fire threatens cockpit fast |
| 39 | `spitfire-mk2a` | `SingleSparMetal` | `Liquid` (Merlin XII, 125°C) | `CounterweightHydraulic` | Fuse tanks ahead of pilot (early prot) | `None` | Single cables; vulnerable upper tank |
| 40 | `spitfire-mk9` | `SingleSparMetal` | `Liquid` (Merlin 66 28 psi, 135°C) | `CounterweightHydraulic` | Fuse tanks, self-sealing (`[PHANTOM-W]`) | `None` | Single cables; fuse fire 15–45 s cockpit |
| 41 | `tempest-v` | `MultiSparMetal` | `Liquid` (`[COOL-BUG]` Sabre 260°C) | `HydromaticDoubleActing` | Fuse + wing, self-sealing (`[NO-TANKS]`) | `MethylBromide` (1, late) | Chin radiator hotspot; liquid H-24 |
| 42 | `tu2` | `MultiSparMetal` | `AirRadial` (2× ASh-82FN, 215°C) | `CounterweightHydraulic` | Wing + fuse, self-sealing + inert (`[NO-TANKS]`) | `CO2` (1/eng) | Twin fins/rudders; heavy 2-spar metal |
| 43 | `typhoon-1b` | `MultiSparMetal` | `Liquid` (`[COOL-BUG]` Sabre 260°C) | `HydromaticDoubleActing` | Wing tanks, self-sealing (`[NO-TANKS]`) | `None` | Large chin radiator hotspot; liquid H-24 |
| 44 | `wellington-bx` | `GeodeticFabric` | `AirRadial` (2× Hercules, 230°C) | `HydromaticDoubleActing` | Wing tanks, self-sealing (`[NO-TANKS]`) | `MethylBromide` (1/eng) | Geodetic alloy lattice + fabric skin |
| 45 | `yak1` | `WoodMonocoque` | `Liquid` (M-105PA, 120°C) | `CounterweightHydraulic` | Wing tanks, self-sealing | `None` | Steel-tube/fabric fuse + wood wing |
| 46 | `yak3` | `WoodMonocoque` | `Liquid` (VK-105PF2, 115°C) | `CounterweightHydraulic` | Wing tanks, self-sealing + inert purge | `None` | Light wood/plywood; wing-root oil cooler |
| 47 | `yak9` | `WoodMonocoque` | `Liquid` (VK-105PF, 120°C) | `CounterweightHydraulic` | 4 wing tanks, self-sealing + inert purge | `None` | Metal spar + wood skin; strong wing relief |

---

## 5. Preallocated Core State, Schema Additions & Deterministic Events (`0 B/tick`)

All runtime additions live in fixed-size preallocated arrays on `AirframeDamageState`, `EngineModel`, `JetEngineModel`, and `RocketEngineModel` (`0 B` heap allocation inside `AircraftSimulator.Step`):

- **Aero & controls:** `_partHoleAreaM2[32]`, `_partPetalFactor[32]`, `_massBalanceIntegrity[7]` (ailerons L/R, elevators L/R, rudder, flaps L/R), `_trimTabIntegrity[3]`, `_cableRedundancy[3]` (elev/rud/ail), `_engineControlLinkOk[4]`, `_windscreenOil` (`double`).
- **Structure & thermal:** `_wingFatigue[2]` (L/R irreversible crack damage), `_sparTempC[2]`, `_sparMaxTempC[2]` (irreversible aluminum overaging floor), `_firewallIntegrity[4]`, `_cockpitTempC`, `_ammoTempC[3]` (L/R/nose gun banks).
- **Fluids & engines:** `_coolantPressurized[4]`, `_coolantBreachType[4]` (`None`, `Radiator`, `Header`, `Jacket`), `_coolantVaporQuality[4]`, `_oilBearingWear[4]`, `_deadCylinders[4]` (`byte`), `_baffleIntegrity[4]`, `_jetBladeDamage[4]`, `_tankFuelKg[MaxFuelZones]`, `_tankBoostPumpOn[MaxFuelZones]`, `_tankIsolated[MaxFuelZones]`.
- **Fire & countermeasures:** `_fireClass[MaxEngines + MaxFuelZones]` (`EngineOilFuel`, `PressurizedFuelLine`, `FuelTank`, `Tailpipe`), `_extinguisherCharges[MaxEngines]` (`byte`), `_extinguisherActiveSec[MaxEngines]`.
- **JSON schema additions (defaulting cleanly so intact legacy trajectories stay bit-identical; lowercase snake_case JSON tokens per [ADR-0012](../adr/0012-multi-engine-propulsion.md) / [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):** `coolingType` (`"liquid"` / `"air"` / `"jet"` / `"rocket"`), `structuralArchetype`, `cmaWingBody`, `cnbFuselage`, `propGovernorType` (`"counterweight_hydraulic"` / `"hydromatic_double_acting"` / `"electric"` / `"fixed"` / `"none"`), `coolantCapPressureKpa`, `fuelType` (`"avgas100"` / `"j2_kerosene"` / `"hypergolic_rocket"`), `extinguisherType` (`"none"` / `"co2"` / `"methyl_bromide"`), `extinguisherCharges`, `cableRedundancy`, `hasUllageInerting`.
- **Zero-alloc deterministic simulation events (bitflags / fixed ring buffer for FX, audio, HUD, AI, MP):** `CoolantDepressurized`, `CoolantFlashBoil`, `OilPressureCritical`, `PropGovernorRunaway`, `CylinderKnockedOut`, `CompressorSurgeDamage`, `SparYieldCrack`, `FlutterOnset`, `FuelTankUllageExplosion`, `FireIgnited`, `FireExtinguishedByBlowout`, `FireExtinguishedByAgent`, `FirewallBreached`, `AmmoCookOff`.
- **Multiplayer wire IDs:** Keep `NetProtocol.TypeAirframeDamage = 29` (`44 B`, `<= 45 B`) unchanged (moved off Channel 0 to Channel 2 reliable); add `TypeAirframeDamageExt = 56` (`<= 28 B`, quantized dirty-flagged off Channel 0 HoL on Channel 1 unreliable) and `TypeInputSystems = 57` (`10 B`, additive client -> server fuel-selector, per-engine shutoff/feather, and extinguisher controls).

---

## 6. Primary & Technical References

- G. H. Shah (2008), *"Aerodynamic Effects and Modeling of Damage to Transport Aircraft"*, NASA Langley Research Center / AIAA-2008-6203.
- R. E. Ball (2003), *The Fundamentals of Aircraft Combat Survivability Analysis and Design*, 2nd ed., AIAA Education Series.
- A. J. Irwin (1998), *Investigation into the Aerodynamic Effects of Battle Damage on a Wing*, Loughborough University; P. M. Render & M. Walton, battle-damaged wing wind-tunnel studies; K. W. Robinson & J. G. Leishman (1998), perforated airfoil aerodynamic characteristics (ICAS / AIAA).
- RAF Bomber Command Operational Research Section (ORS) loss & fire-cause surveys (Smeed losses division, 1942–1945); USAAF *Aircraft Combat Survivability* / wartime fire-protection reports; MIL-G-5572 aviation gasoline vapor-pressure tables.
- WW2 Pilot's Notes & Technical Orders cited in [`combat-and-armament/damage-and-structural-failure.md`](combat-and-armament/damage-and-structural-failure.md) §5 (AP 1565J/P, AP 1804A, AP 2062A, AP 2095, AP 2305C, AP 2458B, T.O. 01-20EF-1, T.O. 01-5E-1, T.O. 01-60JE-1, T.O. 01-65BC-1, Luftwaffe *Flughandbücher*).
- Comparative simulator technical documentation: 1CGS *IL-2: Great Battles* Dev Diaries #243/#245 & Patch 4.005; Eagle Dynamics *DCS World* WWII New Damage Model & PFM technical notes; Team Fusion *IL-2: Cliffs of Dover* Blitz/Tobruk CEM & DM docs; *War Thunder* FM/DM & Severe Damage devblogs; *X-Plane* BET & *JSBSim*/*FlightGear* documentation.
