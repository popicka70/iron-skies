# 0158 — Fluid leaks, engine thermals and delayed seizure

**Status:** done
**Updated:** 2026-12-30
**Area:** flight-model, propulsion, combat, aircraft data, tools

> **Related:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 3,
> [Combat Damage, Flight & Fire Research](../research/combat-damage-flight-and-fire.md) §1.5, §3.4 & §4,
> [ADR-0007](../adr/0007-csharp-runtime.md), [ADR-0012](../adr/0012-multi-engine-propulsion.md) (addendum),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md),
> [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md),
> [Spec 0071](0071-advanced-damage-and-friendly-fire.md),
> [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md),
> [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md),
> [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Goal

Fix the 10/47 engine cooling misclassification and phantom fuel-tank topology across the fleet, add realistic subsystem hitboxes (radiator, oil cooler, propeller, gear, drop tanks), and upgrade fuel, coolant, oil, propeller-governor, air-cooled radial, early axial turbojet, and hypergolic rocket damage physics into coupled lumped-capacity deterministic ODEs so pilot airmanship (throttling back, opening shutters, feathering, isolating leaking tanks) materially extends survival.

## Current state

Forensic audit of `main` (`47` flyable aircraft) uncovers critical propulsion, fluid, and hitbox defects:

- **10/47 aircraft misclassified for cooling (`EngineModel.cs:441`):** `bool isAirCooled = _config.CoolantMaxC >= 180.0;` classifies **8 air-cooled radials** (`a20g`, `b17g`, `b24j`, `b26b`, `c47`, `fw190-a8`, `hs129`, `ju52-3m`, `coolantMaxC = 120..170`) as liquid-cooled (giving them glycol leaks and rapid coolant seizure) and **2 liquid-cooled Napier Sabres** (`typhoon-1b`, `tempest-v`, `coolantMaxC = 260`) as air-cooled.
- **Indiscriminate fluid leaks & missing subsystem hitboxes (`BallisticHitResolver.cs:288`; `AirframeHitboxLayout.cs:46-156`; `tools/build_hit_volumes.py`):** Every hit to `Engine0..3` leaks both coolant and oil (`DamageEngineFluid(engIdx, leak, leak * 0.9)`), even on radials and turbojets. Zero volumes exist for `Propeller0..3`, `GearMainL/R`, `GearTailOrNose`, radiator cores, coolant headers, oil coolers, or attached drop tanks.
- **Airspeed-blind thermals & 12 s idle seizure cliff (`EngineModel.cs:442-533`):** Cooling conductance `0.020 + 0.060 * radiatorInput` ignores IAS, density, and propwash; there is no pressurized water–glycol depressurization boiling curve, no viscous oil-film boundary-friction wear, no radial dead-cylinder/baffle/CHT model, and no oil-pressure propeller governor failure. Line `:526-533` seizes any oil-starved engine after `12.0 s` even at idle throttle.
- **Jet & rocket damage gaps (`JetEngineModel.cs:165-339`; `RocketEngineModel.cs:1-149`):** `JetEngineModel` lacks compressor/turbine blade ballistic damage, degraded surge margin, Tinidur turbine creep, and tailpipe fuel-pooling fire hooks. `RocketEngineModel` ignores fluid/thermal damage and Me 163 hypergolic T-Stoff / C-Stoff leak reactivity completely.
- **Phantom wing tanks, missing `fuelTanks[]`, and zero lateral CoG imbalance (`AirframeDamageState.cs:24,218,539`; `AircraftSimulator.cs:1352-1380`; `FuelMassProperties.cs:60-129`; `AirframeHitboxLayout.cs:146-155`):**
  - Hardcoded `_tankCapacityShare = {0.40, 0.30, 0.30}` and generated `FuelTankWingL/R` boxes place 60% of fuel in phantom wing tanks on fuselage-only fighters (`spitfire-mk9`, `fw190-a8`, `bf109-g6`, `p47d-25`).
  - `27/47` `aircraft.json` files lack `fuelTanks[]` (all twins/4-engine bombers, jets, rocket, `spitfire-mk14`, `bf109-k4`, `fw190-d9`, `typhoon-1b`, `tempest-v`, `p38j`).
  - `BurnFuel` never decrements `_tankFuelFraction[0..2]`, and `FuelMassModel.At(State.FuelKg)` takes scalar total fuel only — so draining or leaking one wing tank produces zero lateral CoG shift. There is no tank selector, fuel shutoff, or crossfeed in `Controls`.
  - Self-sealing defaults to `EmptyMassKg > 2000 && id != "ju52-3m"` (`AirframeHitboxLayout.cs:146`) and ignores fuel temperature and blast tears.
- **Unexposed telemetry (`AircraftSimulator.cs`):** `EngineOilPressurePsiAt(i)`, `EngineThermalWearAt(i)`, and `EngineFuelStarvedAt(i)` are not exposed on `AircraftSimulator`, forcing cockpits (`FighterCockpitMotionModel`) and audio (`EngineAudio`) to fake oil pressure or miss self-seizure.

## Requirements and constraints

- **Determinism & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** `double` + `DeterministicMath` only; `0 B/tick` across `AircraftSimulator.Step`, `EngineModel.Step`, `JetEngineModel.Step`, `RocketEngineModel.Step`, and `FuelMassModel` (`AllocationProbe.MinAllocatedBytes == 0`).
- **Intact bit-identity:** All `47` + `default` takeoff goldens (`tests/data/takeoff_goldens.json`) and intact climb/cruise engine benchmarks stay unchanged. New `aircraft.json` / `engines[]` keys ([ADR-0012](../adr/0012-multi-engine-propulsion.md) addendum) carry backward-compatible defaults for legacy fixtures, and symmetric intact fuel consumption matches `FuelMassModel.At(State.FuelKg)` identically.
- **32-part mask stability:** Keep `AirframePartId` at `32` canonical parts (`uint` masks); model radiator, coolant header, oil cooler, and attached drop tanks as typed subsystem volumes (`DamageSubSystem`) in `AirframeHitboxLayout` / `damage.json` that route ballistic hits to their parent engine/tank fluid channels without breaking the `32`-bit structural mask.
- **File size & licensing:** Keep all new/modified C# files `<= 1,200` lines (`AircraftSimulator.cs <= 1,583` lines); Python tooling (`tools/build_hit_volumes.py`) stays pure-MIT with zero personal data.

## Design

Full thermodynamic curves, orifice constants, and historical survival tables live in [`../research/combat-damage-flight-and-fire.md`](../research/combat-damage-flight-and-fire.md) §1.5, §3.4 & §4.

1. **Explicit propulsion/cooling schema & fleet hitboxes:**
   - Add `CoolingType` (JSON `coolingType`: `"liquid"` / `Liquid`, `"air"` / `AirRadial`, `"jet"` / `AxialJet`, `"rocket"` / `Rocket`), `PropGovernorType` (JSON `propGovernorType`: `"counterweight_hydraulic"` / `CounterweightHydraulic`, `"hydromatic_double_acting"` / `HydromaticDoubleActing`, `"electric"` / `ElectricVdmOrCurtiss`, `"fixed"` / `FixedPitch`, `"none"` / `None`), `CoolantCapPressureKpa`, `CylinderCount`, and `FuelType` (JSON `fuelType`: `"avgas100"` / `Avgas100`, `"j2_kerosene"` / `J2Kerosene`, `"hypergolic_rocket"` / `HypergolicRocket`) to `EngineDefinition.cs` and all `47` `aircraft.json` files (fixing all `10/47` misclassifications explicitly).
   - Extend `DamagePartVolume` / `AirframeHitboxLayout` / `tools/build_hit_volumes.py` to emit `Propeller0..3` (hub/disc), `GearMainL/R`, `GearTailOrNose`, and typed subsystem volumes (`Radiator`, `CoolantHeader`, `OilCooler`, `OilTank`, plus runtime-active external drop tanks queried from `StoreSystem`). Remove phantom `FuelTankWingL/R` boxes on fuselage-only fighters.
   - Populate historically sourced `fuelTanks[]` (with `arm`, `capacityKg`, optional `initialKg`, `zoneIndex`, `selfSealing`, `unprotected` flags) across the missing `27/47` `aircraft.json` files, driving `_tankCapacityShare` and tank hitboxes from one source of truth.
   - Expose `EngineOilPressurePsiAt(i)`, `EngineThermalWearAt(i)`, `EngineFuelStarvedAt(i)`, `EngineDeadCylindersAt(i)`, `EngineBladeDamageAt(i)`, `EngineCoolantBoilingAt(i)`, and `WindscreenOilFraction` on `AircraftSimulator`.
2. **Orifice-law fuel leaks, self-sealing kinetics, per-tank CoG & fuel controls:**
   - Replace linear leak rates with $\dot{m}_{\text{leak},z} = C_d A_{\text{eff},z} \sqrt{2 \rho_{\text{fuel}} \Delta P_z}$ ($C_d = 0.62$, $\rho_{\text{avgas}} = 720$, $\rho_{\text{J2}} = 815\text{ kg/m}^3$), distinguishing gravity head ($\Delta P_{\text{grav}} = \rho g h f_{\text{fill},z} \max(0.15, n_z)$, `2–7 kPa`) from pressurized boost-pump feed (`35–105 kPa`). Turning off the boost pump or isolating the tank drops $\Delta P_z$ to gravity head (or `0` for an isolated feed line).
   - **Self-sealing kinetics:** Kinetic MG/HMG punctures (`<= 12.7 mm`, $A_0 \le 5.5\text{ cm}^2$) seal exponentially with cold-slowed time constant $\tau_{\text{seal}}(T_{\text{fuel}}) = \tau_0 \cdot \text{clamp}(1 + 0.035(15 - T_{\text{fuel}}), 0.7, 3.0)$ (`8 s` for `.303`/`7.92 mm`, `20 s` for `.50 cal`, leaving `~2%` weep for `3–6 cm²`); `20/30 mm` HE/HEI or blast tears (`> 6 cm²`) defeat the rubber carcass (max `15–20%` contraction); unprotected tanks and drop tanks never seal.
   - **Per-tank depletion, asymmetric CoG & fuel management:** `BurnFuel` decrements active `_tankFuelKg[z]` according to tank selector / drain group (`FuelSelectorMode`: `All/Auto`, `Main`, `WingL`, `WingR`, `Crossfeed`, plus per-engine `FuelShutoffMask` and `BoostPumpMask`). Add zero-alloc `FuelMassModel.AtPerTank(ReadOnlySpan<double> tankFuelKg)` so asymmetric wing-tank drain or leak shifts lateral CoG $\Delta y_{\text{cg}}$ and inertia tensor dynamically.
3. **Liquid-cooled pressurized glycol depressurization & breach-site timelines:**
   - Couple intact & damaged radiator/cowl cooling conductance to IAS, air density $\sigma$, and slipstream/propwash velocity.
   - Model 70/30 water–glycol saturation boiling $T_{\text{boil}}(p_r) = 104.5 + 29.8 \ln(p_r) + 1.8(\ln p_r)^2$ with $P_{\text{sys}} = P_{\text{amb}}(h) + (1 - \mathbf{1}_{\text{breached}})\Delta P_{\text{cap}}$ (e.g., Merlin `175–205 kPa`, DB 605 `85–110 kPa`). Puncture drops $T_{\text{boil}}$ immediately to ambient (`104.5 °C` SL / `84 °C` at `6 km` / `73 °C` at `9 km`), ejecting an initial high-pressure surge, driving flash-boil vapor quality $x_v$, and collapsing conductance $h_{\text{eff}} = h_0 (1 - 0.85 x_v) f_{\text{cool}}^{0.6}$.
   - Route subsystem hits into `CoolantBreachType` (`Radiator`, `Header`, `Jacket`) with distinct drain/boiling timelines so pilot throttling materially governs survival:

| Coolant Breach Site | Drain Time (Combat / Idle) | Combat Power Survival | Throttled (30–40% / Open Rad) | Failure Mode |
| --- | --- | --- | --- | --- |
| `Radiator` (`.303`/`.50` small) | `60–180 s` / `180–400 s` | `2.5–5 min` | `8–20+ min` | Gradual boil-off -> head warp -> seizure |
| `Radiator` / main line (`20 mm`) | `15–45 s` / `30–90 s` | `1–2.5 min` | `3–6 min` | Rapid boil-off -> steam-lock -> detonation/seizure |
| `Header` / expansion tank | `20–60 s` + immediate vapor lock | `1.5–3 min` | `4–8 min` | Immediate head cavitation / hotspots |
| `Jacket` (cylinder block) | `10–30 s` + combustion blow-in | `45–120 s` | `2–4 min` | Severe hotspot piston seizure / cracked head |

4. **Viscous oil-film bearing wear, propeller governors & windscreen oil:**
   - Remove the `12.0 s` hard seizure cliff (`EngineModel.cs:526-533`). Drive oil leak rate by hit site (pressurized cooler/gallery `20–90 s` vs gravity tank `90–300 s`), film thickness $\phi_{\text{film}} = \text{clamp}(P_{\text{oil}}/25, 0, 1)\cdot\text{clamp}(1 - \max(0, T_{\text{oil}}-115)/65, 0.15, 1)$, boundary friction heat $\dot{Q}_{\text{fric}} = k_{\text{fric}}(1-\phi_{\text{film}})(\text{RPM}/\text{RPM}_{\max})^2$, and bearing wear $\frac{dW_{\text{brg}}}{dt} \propto (1-\phi_{\text{film}})^2(\text{RPM}/\text{RPM}_{\max})^2$ -> seizure in `1.5–3.5 min` at combat power vs `4–8 min` at low RPM/idle.
   - Apply `PropGovernorType` failure semantics cleanly across the fleet:

| `PropGovernorType` (JSON `propGovernorType`) | Fleet Examples | Oil Loss ($P_{\text{oil}} < 25\text{ psi}$) | Electrical Failure (`Electrical`) |
| --- | --- | --- | --- |
| `CounterweightHydraulic` (`"counterweight_hydraulic"`) | Early Rotol, `b25j`, early counterweight Hamilton Standard | Blades drive to **full coarse** (safe RPM drop, moderate drag) | Unaffected |
| `HydromaticDoubleActing` (`"hydromatic_double_acting"`) | `p51d-25`, `b17g`, `b24j`, late uncounterweighted Rotol | Blades drift **fine -> overspeed runaway** (`115–130% RPM`) until electric feather | Electric feather pump unavailable |
| `ElectricVdmOrCurtiss` (`"electric"`) | `bf109-*`, `fw190-*`, `ju88-a4`, `he111-h16`, `p47*` | **Immune** — retains pitch control & feathering | Locks at last blade angle (fixed-pitch) |
| `FixedPitch` (`"fixed"`) | `po2`, `ju52-3m` (and early `i16`) | Unaffected | Unaffected |
| `None` (`"none"`) | `ar234-b2`, `me262-a1a`, `ho229-v3`, `me163-b1a` | N/A (non-propeller direct thrust) | N/A |

   - Integrate nose-mounted tractor oil-spray scalar `_windscreenOil` (`0..0.92`) for [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).
5. **Air-cooled radials, `Jumo 004B` axial jets & `Me 163` hypergolic rocket:**
   - **Air-cooled radials:** Zero coolant loop (`CoolantLevel` unused); hits to cylinders increment `_deadCylinders[e]` (`0..N_cyl`), cutting power by `1.15 / N_cyl` per dead cylinder + adding vibration and unburned exhaust fire risk (Spec 0159) while allowing flight home with `1–2` dead cylinders if oil holds; hits to cowling degrade `_baffleIntegrity[e]`, raising CHT (`>260 °C` detonation/derate, `>300 °C` seizure; mitigated by cowl flaps, rich mixture, IAS, reduced MAP).
   - **Axial jets (`ar234-b2`, `me262-a1a`, `ho229-v3`):** Track `_jetBladeDamage[e]` (`0..1`), reducing thrust by `(1 - 0.85 D_blade)`, shrinking surge margin (`JetFlameoutThrottleRatePerSec * (1 - 0.75 D_blade)`), raising EGT by `+180 °C * D_blade`, driving nonlinear Tinidur turbine creep $\propto (\text{EGT} - 750)^2$ (`15–60 s` rotor burst), and signalling pooled J2 tailpipe fire on surge/nacelle breach ([Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md)).
   - **Hypergolic rocket (`me163-b1a`):** Model separate T-Stoff / C-Stoff compartment breaches and turbopump damage in `RocketEngineModel` / `AirframeDamageState`: single-propellant leak drains range cleanly; simultaneous or cross-breach mixing triggers immediate chamber cutoff and hypergolic deflagration/fire signal into [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md).

## Plan

1. [x] Add `CoolingType`, `PropGovernorType`, `CoolantCapPressureKpa`, `CylinderCount`, and `FuelType` to `EngineDefinition.cs` / `AircraftLoader.cs`, replace `CoolantMaxC >= 180.0` in `EngineModel.cs:441`, and populate explicit values across all `47` `aircraft.json` files (plus ADR-0012 addendum note).
2. [x] Populate historically sourced `fuelTanks[]` across the missing `27/47` `aircraft.json` files, extend `AirframeHitboxLayout.cs` + `tools/build_hit_volumes.py` with `Propeller0..3`, `Gear*`, `Radiator`, `CoolantHeader`, `OilCooler`, `OilTank`, and active drop-tank volumes, remove phantom wing tanks on fuselage-only fighters, and regenerate `damage.json` across the fleet (`build_hit_volumes.py --write`).
3. [x] Implement orifice-law fuel leaks (gravity vs boost-pump head), caliber/temperature-gated self-sealing kinetics, per-tank `BurnFuel` depletion, `FuelMassModel.AtPerTank` asymmetric lateral CoG shift, and tank selector / shutoff / crossfeed controls.
4. [x] Upgrade `EngineModel.cs` with IAS/density/propwash-coupled cooling, pressurized 70/30 water–glycol depressurization boiling & flash-boil convective collapse, breach-site timelines (`Radiator`/`Header`/`Jacket`), viscous oil-film boundary-friction bearing wear (removing the `12 s` idle cliff), `PropGovernorType` oil-loss behavior, and `_windscreenOil` accumulation.
5. [x] Implement air-cooled radial dead cylinders + baffle/CHT model (`EngineModel.cs`), `Jumo 004B` axial-jet blade damage / surge margin / Tinidur creep / tailpipe-fire hook (`JetEngineModel.cs`), and `Me 163` hypergolic T-Stoff/C-Stoff reactivity (`RocketEngineModel.cs`).
6. [x] Expose `EngineOilPressurePsiAt`, `EngineThermalWearAt`, `EngineFuelStarvedAt`, and fluid/propulsion diagnostics on `AircraftSimulator`, add full unit tests, verify `0 B/tick` and `47` takeoff goldens, and run `tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Engine|FullyQualifiedName~Fuel|FullyQualifiedName~Thermal|FullyQualifiedName~Hitbox|FullyQualifiedName~Allocation"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/build_hit_volumes.py --report
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh
```

Quantitative pass thresholds (new unit tests in `FluidLeaksAndEngineThermalsTests.cs`):

- **Fleet classification & tank audit:** `47/47` `aircraft.json` files specify explicit `coolingType`, `propGovernorType`, and `fuelTanks[]` summing to `fuelMassKg`; all `8` previously misclassified radials (`a20g`, `b17g`, `b24j`, `b26b`, `c47`, `fw190-a8`, `hs129`, `ju52-3m`) report `CoolingType.AirRadial` with zero coolant leaks, and `typhoon-1b`/`tempest-v` report `CoolingType.Liquid`; fuselage-only fighters (`spitfire-mk9`, `fw190-a8`, `bf109-g6`, `p47d-25`) contain zero `FuelTankWingL/R` volumes.
- **Self-sealing & asymmetric fuel CoG:** `.303` / `.50 cal` kinetic punctures seal within `5–45 s` (faster warm than cold); `20 mm` HEI tears (`> 6 cm²`) stay open until tank empties; draining `FuelTankWingL` alone shifts `CenterOfGravityBody.Y > 0` and induces a steady right-wing-down rolling trim bias.
- **Glycol depressurization & throttled-back survival:** Puncturing `spitfire-mk9` `Radiator` at `6 km` drops $T_{\text{boil}}$ from `~127 °C` to `~84 °C` and induces flash-boil vapor lock; running combat power seizes in `1–5 min`, whereas throttling to `35%` with radiator open survives `>= 8 min`.
- **Viscous oil seizure & governor differentiation:** Eliminating oil at idle no longer seizes at `12.0 s` (survives `4–8 min` at low RPM vs `1.5–3.5 min` at combat power). At $P_{\text{oil}} < 25\text{ psi}$, `HydromaticDoubleActing` (`p51d-25`) runs away `> 115% RPM` until feathered, `CounterweightHydraulic` drops RPM safely, and `ElectricVdmOrCurtiss` (`bf109-g6`, `fw190-a8`, `p47d-25`) maintains constant speed.
- **Radial, jet & rocket:** Knocking out `2/18` cylinders on `p47d-25` cuts power `~12.8%` while keeping the engine running cleanly; `0.40` blade damage on `ar234-b2` shrinks surge margin by `30%`, raises EGT `+72 °C`, and triggers Tinidur creep above `750 °C`; dual T-Stoff/C-Stoff breach on `me163-b1a` cuts chamber thrust and raises the hypergolic deflagration event.
- **Zero alloc & intact lock:** `AllocationProbe.MinAllocatedBytes == 0` (`0 B/tick`); all `47` + `default` takeoff goldens pass unchanged.

## Risks and decisions

- **Architecture ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):** Coupled lumped-capacity ODEs parameterized by 4 cooling/propulsion archetypes were chosen over War Thunder-style countdown timers (which ignore pilot throttling/feathering) and over bespoke per-aircraft 3D pipe plumbing (which stalled IL-2 BoX's 2022–2025 fuel overhaul across far fewer types).
- **Hitbox regeneration stability:** Updating `tools/build_hit_volumes.py` and `damage.json` across `47` aircraft can alter existing gunnery smoke-test hit counts (`gate_gunner`); inspect `tools/build_hit_volumes.py --report` coverage and verify `gate_gunner` determinism before merging.
- **Controls & MP wire coordination:** New fuel-selector / per-engine shutoff inputs must preserve `Controls` defaults and coordinate wire packing with [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Remaining work

- None within Spec 0158. Downstream handoffs:
  - Tailpipe/hypergolic/exhaust ignition events (`TailpipeFireIgnite`, `HypergolicDeflagration`, `CylinderKnockedOut`) and fuel-shutoff/feather state -> [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md).
  - Oil-pressure/wear/windscreen-oil getters (`EngineOilPressurePsiAt`, `EngineThermalWearAt`, `EngineFuelStarvedAt`, `WindscreenOilFraction`) and `Controls` fuel-selector/shutoff wire packing -> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Changelog

- 2026-12-30 — Implemented Steps 1–6: explicit `coolingType`/`propGovernorType`/`coolantCapPressureKpa`/`cylinderCount`/`fuelType`/`tractorNoseEngineIndices` & `fuelTanks[]` across all 47 aircraft (`intactFuelMassShift: false` preserving 48/48 takeoff goldens), `Propeller*`/`Gear*`/`subSystemVolumes` & active drop-tank hitboxes (zero phantom wing tanks on 14 fuselage-only fighters), orifice-law fuel leaks + caliber/temp self-sealing + `FuelMassModel.AtPerTank` asymmetric CoG + fuel selector/shutoff/boost-pump controls, IAS/density/propwash cooling + pressurized 70/30 glycol boiling + viscous oil-film seizure (12 s cliff retired) + `PropGovernorType` failure semantics + tractor windscreen oil, radial dead cylinders/baffles, Jumo 004B blade/surge/Tinidur creep/tailpipe hooks, Me 163 hypergolic deflagration, telemetry getters, and `FluidLeaksAndEngineThermalsTests.cs` (`0 B/tick`).
- 2026-12-30 — Created as Pillar 3 of [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md).
