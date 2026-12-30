# 0159 — Multi-zone aircraft fire, burn-through & historical countermeasures

**Status:** done
**Updated:** 2026-12-30
**Area:** flight-model, combat, aircraft data

> **Related:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 4,
> [Research Archive](../research/combat-damage-flight-and-fire.md),
> [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md) (mass/CoG & damaged aero),
> [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md) (structural bending/fatigue $R_{b,s}$),
> [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md) (fuel tanks, oil & jet thermals),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md) (MP sync, VFX, cockpit, audio & AI);
> extends [Spec 0034](0034-combat-simulation-and-structural-damage.md) and [Spec 0071](0071-advanced-damage-and-friendly-fire.md).

## Goal

Model onboard fire with the engineering fidelity warranted by the #1 historical cause of WW2 combat aircraft loss (`40–60%` of USAAF combat losses; `~81%` [26 of 32] of RAF Bomber Command ORS verified losses, with `~50%` otherwise capable of returning to base; `~34%` engine and `~28%` fuel-tank origins). Replace the current arbitrary fire timers, teleporting wing-engine spread, and magic infinite `X` extinguisher with four physical fire classes, Antoine vapor-pressure ullage explosion physics, hot-exhaust oil-mist ignition, staggered ammunition cook-off, lumped-capacitance thermal softening coupled directly into [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md)'s spar load failure ratio, firewall/cockpit thermal injury, and historical pilot countermeasures — while preserving bit-identical intact flight and `0 B/tick` allocation.

## Current state

Forensic audit of `main` (`47` flyable aircraft) shows functional Spec `0071` fire scaffolding paired with five severe physics defects:

- **Magic infinite extinguisher on every aircraft (`src/IronSkies.FlightModel/Aircraft/AirframeDamageState.cs:480,559`):** Holding `Controls.Extinguish` (`X`) extinguishes *every* engine and wing-tank fire on *every* aircraft at `-0.85/s` (~`1.2 s`), with unlimited charges even on single-engine fighters that carried no extinguisher and on unplumbed wing-tank fires.
- **Wrong wing-engine propagation (`AirframeDamageState.cs:509`):** Unextinguished fires on `Engine0..3` unconditionally call `IgniteZone(0, 0.35)` after `6 s`, teleporting a wing-mounted nacelle fire on a B-17G, Lancaster, Ju 88, or Ar 234 straight into `Zone 0` (center fuselage) instead of heating the nacelle mount, adjacent wing tank (`Zone 1`/`Zone 2`), and wing spar.
- **Permanently latched `Damage.Fire` (`AirframeDamageState.cs:684-687`, `AircraftSimulator.cs:578-595`):** `ProjectToLegacy` only raises `legacy.Fire` (`if (maxFire > legacy.Fire) legacy.SetFire(maxFire)`) and never lowers it, while `Damage.Tick` is skipped whenever `!IsIntact`. Once ignited, legacy `Damage.Fire` stays latched high forever even after extinguishment, leaving HUD/cockpit `FIRE` lamps and fire audio stuck on.
- **Zero flight-physics fire coupling (`AirframeDamageState.cs:478-622`, `BallisticHitResolver.cs:289-292`):** Engine fires feed on global `remainingFuelKg > 0` (`:483`) even when the engine is shut off or feathered; there is no IAS slipstream blowout vs fanning curve, no altitude oxygen drop, no cowl-flap ventilation effect, no ullage flammability/explosion check, no oil-mist-on-exhaust ignition, and no ammunition cook-off.
- **Arbitrary linear HP burn instead of thermal softening (`AirframeDamageState.cs:496,574`):** Structure drains linearly at `0.025 * I * dt` (~`40 s` static) regardless of flight G-load, airframe material (metal vs wood vs fabric), or sideslip plume direction, and fires never breach firewalls or injure the pilot (`PilotCondition.Wounded`/`Killed`).

## Requirements and constraints

- **Determinism & zero allocation ([ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md)):** Fixed `1/240 s` step, `double` + `DeterministicMath` only (no `System.Math` transcendentals or `float`), `0 B` heap allocation in `AircraftSimulator.Step` (`AllocationProbe.MinAllocatedBytes`), fixed preallocated arrays (`MaxEngines = 4`, `MaxFuelZones = 3`, `MaxAmmoBanks = 3`).
- **Intact fast path:** When `AirframeDamage.IsIntact == true`, all fire and thermal ODEs are bypassed; all 47 aircraft + `default` takeoff goldens remain bit-identical.
- **Anti-exploit balance:** High-IAS dive blowout must **only** extinguish external or fuel-cut/sealed fires; diving into an active pressurized fuel-line or open-cowl internal fire must fan combustion and accelerate structural heating.
- **File size & licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** C# simulation code is MIT; new files `<= 1,200` lines and baselined files (`AircraftSimulator.cs <= 1,583`) stay within `tools/file_size_baseline.json` (place new thermal/fire ODE logic in a dedicated partial or engine-free helper class).

## Design

### 1. Four physical fire classes & ignition physics

Track a preallocated `_fireClass[MaxEngines + MaxFuelZones]` (`EngineOilFuel`, `PressurizedFuelLine`, `FuelTank`, `Tailpipe`) plus `CockpitTempC` and `_ammoTempC[3]` (`L`, `R`, `Nose` banks):

| Medium | Flash Point (`°C`) | Autoignition (`°C`) | LFL–UFL (`% vol`) | Combat Ignition & Propagation Role |
| --- | ---: | ---: | --- | --- |
| **100/130 Avgas** | `-43` | `280–440` | `1.3%–7.6%` | Cold/high-alt ullage explosion; warm SL external exit-hole fire; pressurized feed-line blowtorch |
| **J2 Diesel / Kerosene** | `+40–65` | `210–250` | `0.7%–5.0%` | Too lean in cold tank ullage (low blast risk); ignites readily as mist on `> 350–450 °C` turbine/tailpipe |
| **Engine Oil Mist** | `+205–235` | `350–400` | `0.6%–6.5%` (mist) | Pressurized spray onto `600–850 °C` exhaust stacks or turbocharger -> `EngineOilFuel` |
| **70/30 Water–Glycol** | `+111` (glycol) | `400` | Weak mist only | Dense white steam plume; weak mist ignition only on glowing exhaust |
| **Ammo (Cordite / NC)** | — | `165` / `185` | Solid propellant | Staggered thermal cook-off (`>= 20 mm` HEI deals sympathetic wing/nose blast damage) |

1. **Tank ullage flammability & explosion (Antoine vapor pressure):** Evaluate deterministic saturation pressure (`DeterministicMath.Pow`, calibrated to MIL-G-5572 `7.0 psi` RVP Avgas and `+45 °C` flashpoint J2 diesel/kerosene; exact derivations in [research §3.5](../research/combat-damage-flight-and-fire.md)):
   - $P_{\text{sat,avgas}}(T_C) = 10^{5.18 - 920/(T_C + 225)}$ kPa; $P_{\text{sat,J2}}(T_C) = 10^{6.20 - 1650/(T_C + 215)}$ kPa; vapor mole fraction $y_{\text{vap}} = P_{\text{sat}}(T_{\text{fuel}}) / P_{\text{amb}}(h)$.
   - **Explosion gate** on incendiary/HEI penetration into tank $z$: requires ullage fraction $u_z = 1 - f_{\text{fill},z} > 0.12$ (`> 90%` full liquid tanks suppress ullage blast and instead suffer external leak ignition) **and** $y_{\text{vap}} \in [0.85\,\text{LFL},\, 1.15\,\text{UFL}]$ (Avgas active in cold/high-altitude `-43 °C` to `-10 °C` air; warm sea-level Avgas is over-rich at `~20%` and ignites externally at the exit hole; J2 diesel stays too lean in cold tanks).
   - Explosion probability scales with projectile thermal factor (`0.04` ball/AP, `0.22` tracer, `0.55` API/I, `0.85` `20/30 mm` HEI), smooth ullage factor, Soviet exhaust-gas ullage inerting (`hasUllageInerting`: `-85%`), and small-caliber self-sealing (`-55%`). Triggering emits `FuelTankUllageExplosion` and immediately detaches the hosting wing panel or destroys `FuselageCenter`.
2. **Engine oil-mist, pressurized line & tailpipe ignition:** Pressurized oil leaks spraying onto `600–850 °C` exhaust stacks or turbochargers and J2 fuel pooling inside a hot `> 450 °C` Jumo 004 nacelle/tailpipe ignite `EngineOilFuel` or `Tailpipe` fires deterministically when leak rate and exhaust/EGT exceed thresholds; pressurized feed-line hits ignite high-heat `PressurizedFuelLine` blowtorch fires (`3–8 s` drop once fuel cock/pump cut).
3. **Staggered ammunition cook-off:** Active adjacent fire raises `_ammoTempC[bank]`; crossing `165 °C` (British cordite) or `185 °C` (US/German nitrocellulose) emits staggered deterministic `AmmoCookOff` events, draining live rounds in `WeaponSystem` and applying explosive structural damage to the host wing/nose when `>= 20 mm` HEI belts cook off.

### 2. Spatial propagation graph & `ProjectToLegacy` unlatch fix

- **Adjacency topology (no center-fuselage teleport):** Each engine maps via its structural mount (`EngineAttachmentPart[e]` from [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md)):
  - Nose-mounted engine (`FuselageFront`) heats `Firewall[e]` -> fuselage tank `Zone 0` / `CockpitTempC` (`EquipmentFailureFlags.CockpitSmoke`).
  - Wing-mounted engine (`WingInnerL`/`WingInnerR`) heats `Firewall[e]` -> nacelle mount + adjacent wing tank (`Zone 1` port / `Zone 2` starboard) + corresponding wing spar (`_sparTempC[0]`/`[1]`) and wing ammo bank — **never** `Zone 0`.
  - Wing-tank fires (`Zone 1`/`Zone 2`) heat the corresponding wing spar and inboard root; center fuselage tank (`Zone 0`) heats `CockpitTempC` directly (`15–45 s` lethal window on nose/belly-tank fighters such as Spitfire, Hurricane, and Bf 109).
- **Bidirectional legacy projection (`AirframeDamageState.cs:684-687`):** Replace the one-way `if (maxFire > legacy.Fire)` latch with `legacy.SetFire(maxFire)` every step (and zero out cleanly when all zone and engine fires extinguish), immediately fixing permanently stuck HUD/cockpit `FIRE` lamps and fire audio.

### 3. Lumped-capacitance thermal ODEs, sideslip & structural burn-through

Per active fire $k$, integrate fire intensity $I_k \in [0, 1]$ with altitude oxygen scaling $\phi_{O_2}(h) = (P_{\text{amb}}(h)/P_0)^{0.70}$ (`~0.50` at `7.5 km`), cowl-flap/slipstream ventilation $\phi_{\text{air}}$, fuel/oil feed $f_{\text{fuel},k}$, Damköhler blowout, and extinguishing agent $E_{\text{agent},k}$:
$$\dot{I}_k = c_{\text{grow}}\phi_{O_2}\phi_{\text{air}}f_{\text{fuel},k}(1-I_k) - c_{\text{starve}}(1-f_{\text{fuel},k})I_k - c_{\text{blow}}\max\!\left(0,\frac{V_{\text{IAS}}-V_{\text{blow}}(f_{\text{fuel},k})}{35}\right)I_k - c_{\text{ext}}\eta_{\text{ext}}E_{\text{agent},k}$$

Couple heat flux into lumped-capacitance structural temperatures (`_sparTempC[2]`, `_sparMaxTempC[2]`, `_firewallTempC[4]`, `_cockpitTempC`, `_ammoTempC[3]`):
$$C_{\text{th},p}\frac{dT_p}{dt} = \dot{Q}_{\max,p}\,I_k\,\psi_{\text{slip}}(\beta) - h_{\text{conv}}(V_{\text{IAS}},\rho)(T_p - T_{\text{amb}})$$

- **Sideslip plume deflection $\psi_{\text{slip}}(\beta)$:** Slipping *away* from the burning wing/engine sweeps external flames outboard (`1.0 -> 0.30` at $|\beta| \approx 8^\circ\text{–}12^\circ$, cutting wing-root/cockpit heat flux `50–70%`); slipping *into* the fuselage raises $\psi_{\text{slip}} \to 1.35$.
- **Material thermal strength retention $k_T(T_{\text{eff}})$ (fed directly into [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md) $R_{b,s}, R_{t,s}$):**
  - **2024-T3 Alclad / duralumin:** $k_T = 1.00$ for $T \le 150^\circ\text{C}$, `0.74` at `200 °C` (permanent overaging onset — $T_{\text{eff}}$ uses `Max(T, _sparMaxTempC)` once `>= 200 °C`, so extinguishing a fire never restores overaged metal), `0.42` at `260 °C`, `0.20` at `315 °C`, `0.05` at `>= 400 °C`. Under `2–3 g` combat loads a burning wing snaps in `15–30 s`; under `1 g` level flight in `45–90 s` (heavy bombers `40–110 s`).
  - **Wood / plywood (`Mosquito`, `Yak-9`, `La-5FN`/`La-7` *delta-drevesina* `1.5×` slower):** $k_T = 1.0$ to `180 °C`, linear pyrolysis to `0.10` at `330 °C` (`20–55 s` failure).
  - **Fabric over lattice (`Wellington`, early `Hurricane`, `Po-2`):** fabric skin burns off above `220 °C` in `10–25 s` (large $\Delta C_D$ and $C_L$ penalty via [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md)), while metal geodetic lattice holds `45–120 s` on the aluminum $k_T$ curve.
- **Firewall breach & pilot injury:** Steel/asbestos firewall holds `60–180 s` against engine-bay fire; breaching emits `FirewallBreached`, sets `EquipmentFailureFlags.CockpitSmoke`, and ramps `CockpitTempC` -> `PilotCondition.Wounded` (degraded control force & G-tolerance in [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md)) -> `PilotCondition.Killed` if the pilot fails to extinguish or bail out.

### 4. Historical pilot countermeasures (retiring magic infinite `X`)

| Countermeasure | Physics Effect | Fleet Availability |
| --- | --- | --- |
| **Fuel shutoff / idle-cutoff** | Sets $f_{\text{fuel,line}} \to 0$; starves pressurized-line & engine fuel fires in `3–10 s` (mandatory prerequisite) | All `47` aircraft |
| **Propeller feathering** | Stops windmilling mechanical oil/fuel pumps and cuts engine-bay $\phi_{\text{air}}$ by `40%` | Multi-engine bombers, `mosquito-fb6`, `p38j` |
| **Cowl-flap / radiator closure** | Cuts engine-bay $\phi_{\text{air}}$ by `50–65%` and doubles agent efficiency $\eta_{\text{ext}}$ (`2.0×`) | Radials & controllable-shutter inlines |
| **High-IAS dive blowout (anti-exploit)** | Extinguishes **external / fuel-cut / sealed** fires at `115–155 m/s` IAS (`250–350 mph`); **fans** (`+40–65%` heat) active pressurized/internal fires | All aircraft (`V_NE`-limited) |
| **Finite `CO2` bottle** | `1–2` bottles/engine (`3–4 s` burst); $\eta_{\text{ext}} = 0.75$ closed & feathered, `0.20` open slipstream | USAAF/Luftwaffe bombers (`b17g`, `b24j`, `b25j`, `b26b`, `he111-h16`, `ju88-a4`), `ar234-b2` nacelles |
| **Finite Graviner `MethylBromide`** | `1–2` bottles/engine (`3 s` burst); $\eta_{\text{ext}} = 0.90$ closed & fuel off, `0.30` open > `100 m/s` | RAF bombers (`lancaster-b1`, `halifax-b3`, `wellington-bx`), `mosquito-fb6`, late `tempest-v` |
| **No chemical extinguisher** | Pressing `X` is a deterministic no-op (`0` bottles); survival requires fuel shutoff + slip + dive/bailout | Single-engine fighters (`spitfire-*`, `bf109-*`, `fw190-*`, `p51d-25`, `p47*`, `yak*`, `la*`, `i16`, `po2`) |

### 5. Preallocated state, JSON schema & deterministic events (`0 B/tick`)

- **Fixed-size arrays on `AirframeDamageState`:** `_fireClass[7]` (4 engines + 3 zones), `_sparTempC[2]`, `_sparMaxTempC[2]` (irreversible aluminum overaging floor), `_firewallIntegrity[4]`, `_cockpitTempC`, `_ammoTempC[3]`, `_extinguisherCharges[4]` (`byte`), `_extinguisherActiveSec[4]` (`double`).
- **Additive `aircraft.json` fields (safe defaults when omitted; lowercase snake_case JSON tokens per [ADR-0012](../adr/0012-multi-engine-propulsion.md) / [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):** `fuelType` (`"avgas100"` default | `"j2_kerosene"` | `"hypergolic_rocket"`), `extinguisherType` (`"none"` default | `"co2"` | `"methyl_bromide"`), `extinguisherCharges` (`0` default per engine), `hasUllageInerting` (`false` default; `true` on late Soviet `yak9`, `yak3`, `la5fn`, `la7`, `il2m3`, `pe2`, `tu2`), and `ammoPropellantType` (`"cordite"` | `"nitrocellulose"`).
- **Zero-alloc deterministic simulation event flags (consumed by VFX, HUD, audio, and [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)):** `FuelTankUllageExplosion`, `FireIgnited`, `FireExtinguishedByBlowout`, `FireExtinguishedByAgent`, `FirewallBreached`, `AmmoCookOff`.

## Plan

1. [x] Add fire-class enums, preallocated thermal/extinguisher/ammo state arrays, deterministic event flags (`FuelTankUllageExplosion`, `FireIgnited`, `FireExtinguishedByBlowout`, `FireExtinguishedByAgent`, `FirewallBreached`, `AmmoCookOff`), and the bidirectional `ProjectToLegacy` unlatch fix in `src/IronSkies.FlightModel/Aircraft/AirframeDamageState.cs` + new `AirframeFireModel.cs` & `AirframeDamageState.Fire.cs`, plus populate all `47` `aircraft.json` files (`extinguisherType`, `extinguisherCharges`, `hasUllageInerting`, `ammoPropellantType`, `deltaDrevesina`).
2. [x] Implement Antoine vapor-pressure ullage explosion physics, hot-exhaust oil-mist ignition, Jumo 004 tailpipe fire ignition, and nacelle-to-wing-root spatial adjacency propagation (removing `Zone 0` teleport) across `BallisticHitResolver.cs`, `AirframeDamageState.Fire.cs`, `AirframeDamageState.Fluids.cs`, and `AircraftSimulator.Damage.cs`.
3. [x] Implement lumped-capacitance thermal ODEs (`_sparTempC`/`_sparMaxTempC`, `_firewallIntegrity`/`_firewallTempC`, `_cockpitTempC`, `_ammoTempC`, `_fabricBurnFraction`), sideslip plume deflection $\psi_{\text{slip}}(\beta)$, altitude $\phi_{O_2}(h)$, Stefan-Boltzmann radiation, material $k_T(T)$ curves wired into [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md)'s $R_{b,s}/R_{t,s}$, `GeodeticFabric` burn-off drag/lift coupling, firewall breach -> `CockpitSmoke` -> pilot `Wounded`/`Killed`, and staggered `WeaponSystem` ammo cook-off.
4. [x] Replace infinite `Controls.Extinguish` with finite per-engine `CO2`/`MethylBromide` bottles (`Controls.EngineExtinguishMask` + edge-triggered `Extinguish`), fuel-shutoff/feather/cowl-flap starvation, and the anti-exploit Damköhler dive-blowout rule; expose per-engine bottle counts, active discharge timers, fire classes, and thermal telemetry on `AircraftSimulator.Fire.cs` for [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).
5. [x] Add comprehensive deterministic unit tests (`AircraftFireAndThermalTests.cs`) covering ullage flammability bands, non-teleporting wing-nacelle spread, thermal spar snap timelines (`1 g` vs `3 g` vs wood vs *delta-drevesina* vs fabric), permanent aluminum overaging, firewall/pilot injury, anti-exploit dive blowout, finite bottle depletion, `ProjectToLegacy` unlatch, intact bit-identity, and `0 B/tick` allocation.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~AircraftFireAndThermalTests|FullyQualifiedName~AllocationTests"
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
./tools/run_gates.sh --changed origin/main
```

Quantitative pass thresholds:
- **Zero-alloc & determinism:** `AllocationProbe.MinAllocatedBytes == 0` in `AircraftSimulator.Step` under simultaneous multi-zone fires, active extinguisher discharge, and ammo cook-off; identical bit-for-bit trajectory across two runs.
- **Ullage explosion physics:** `95%` full Avgas tank hit by `20 mm` HEI does **not** detonate in ullage (causes external leak fire); `40%` full cold (`-20 °C`) Avgas tank detonates deterministically in flammable band; cold J2 tank does not ullage-explode; Soviet `hasUllageInerting` cuts explosion probability by `85%`.
- **Non-teleporting spread & unlatch:** Burning `Engine1` on `b17g` heats `WingInnerL` spar and `Zone 1` while `Zone 0` stays `0.0`; extinguishing any fire returns `sim.Damage.Fire == 0.0` on the next tick.
- **Thermal burn-through windows:** Active wing fire on `spitfire-mk9` snaps the wing under sustained `3 g` in `15–30 s` and under `1 g` level flight in `45–90 s`; extinguishing after `T_spar >= 220 °C` retains permanent overaged `k_T < 0.74`; `wellington-bx` fabric burns off in `10–25 s` while its geodetic lattice survives `>= 45 s`.
- **Anti-exploit countermeasures:** Single-engine fighter (`spitfire-mk9`) `Controls.Extinguish` has `0` effect (`0` bottles); diving to `140 m/s` IAS with fuel cut extinguishes an external fire, whereas diving at `140 m/s` IAS with an active pressurized fuel-line fire increases spar heating rate by `>= 35%`; closing cowl + cutting fuel + discharging 1 Graviner bottle on `lancaster-b1` extinguishes the nacelle fire and decrements bottles `2 -> 1`.

## Risks and decisions

- Architectural trade-offs and rejected alternatives (instant-death RNG fires, exploitable sideslip blowout on active fires, linear HP drain) are recorded in [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) and [research §2.3 & §3.5](../research/combat-damage-flight-and-fire.md).
- **Coupling order:** `k_T(T)` interfaces cleanly with [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md) via a default `1.0` factor when fire is inactive, allowing parallel development and incremental integration.
- **Fleet extinguisher rollout:** Default `extinguisherType = "none"` (`0` bottles) for omitted JSON prevents regressing synthetic fixtures; all `47` `aircraft.json` files ship explicit `extinguisherType`, `extinguisherCharges`, `hasUllageInerting`, `ammoPropellantType`, and `deltaDrevesina` here in Spec `0159`, while [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md) wires VFX, cockpit HUD, audio, MP sync, and AI consumers.

## Remaining work

1. Wire fire classes, continuous intensities, extinguisher discharge plumes, cockpit smoke, and unlatched audio/HUD cues across rendering, audio, MP sync, and AI in [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Changelog

- 2026-12-30 — Implemented all 5 plan steps (`AirframeFireModel.cs`, `AirframeDamageState.Fire.cs`, `AircraftSimulator.Fire.cs`, `WeaponSystem.cs`, `BallisticHitResolver.cs`, `47/47` `aircraft.json` fire/extinguisher/inerting/propellant metadata, and `AircraftFireAndThermalTests.cs`). Measured: `0 B/tick` allocation under simultaneous multi-zone fires + extinguisher + ammo cook-off; `48/48` bit-identical takeoff goldens; Spitfire Mk IX wing snap `21.35 s` (`3 g`) / `59.81 s` (`1 g`) and permanent overaged `k_T = 0.606 < 0.74`; Wellington fabric burn-off `16.96 s` vs geodetic lattice `57.76 s`; Mosquito vs La-5FN *delta-drevesina* `1.50×`; Zone 0 cockpit lethality `27.84 s`; cordite (`18.38 s`) vs nitrocellulose (`21.13 s`) staggered cook-off; `95%`-full `0/80` vs `40%`-cold-Avgas `71/80` vs `40%`-cold-J2 `0/80` vs Soviet inerted `yak3` `22/200` (`0.15×` prob); dive blowout on fuel-cut external vs `+74.1%` fanned pressurized line; Lancaster Graviner `2 -> 1` extinguish & `sim.Damage.Fire == 0.0` unlatch.
- 2026-12-30 — Proposed as Pillar 4 of [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md).
