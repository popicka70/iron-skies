# 0156 — Damage-coupled aerodynamics and mass properties

**Status:** done
**Updated:** 2026-12-30
**Area:** flight-model, combat, aircraft data

> **Related:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 1,
> [Combat Damage, Flight & Fire Research](../research/combat-damage-flight-and-fire.md) §1.1–§1.2, §2 & §3.1,
> [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md),
> [ADR-0018](../adr/0018-inertial-translational-integration.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md),
> [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md),
> [Spec 0071](0071-advanced-damage-and-friendly-fire.md),
> [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md),
> [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md),
> [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Goal

Replace the coarse scalar aerodynamic damage approximations and broken mass/CoG accounting with a deterministic, zero-allocation hybrid baseline-polar + fixed-size strip-delta model and consistent SPD-clamped Steiner mass/inertia updates across all 47 flyable aircraft. Damaged wings must suffer authentic skin-hole/petaling drag, independent left/right premature stall with emergent wing-drop, panel-centroid roll/yaw coupling, and $y^2$-weighted roll damping loss; lost tailplanes or fins must genuinely flip static stability margins; and intact aircraft must stay bit-identical to preserve all 47 aircraft takeoff goldens.

## Current state

Forensic audit of `main` (`47` flyable aircraft) reveals critical mass/CoG bugs and simplified aerodynamic damage heuristics:

- **Detached-mass overwrite bug (`src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs:548-554,1379`):** `Step` subtracts `_appliedDetachedMassKg` from `State.MassKg`, then `BurnFuel` (`:1379`) overwrites `State.MassKg = Definition.ZeroFuelMassKg + State.FuelKg + _stores.AttachedMassKg` on every tick with fuel burn. On the next tick, `:567` passes `State.MassKg + _appliedDetachedMassKg` into `AirframeMassProperties.Combine`, double-adding detached mass into `baseMassKg` while translational `F/m` (`:1144`) and `stepLoadG` (`:1169`) run at full intact mass.
- **CoG-shift moments dead on 27/47 aircraft (`AircraftSimulator.cs:123,884,1086,1094,1142,1164`; `AircraftSimulator.GroundContact.cs:114,257,542,702`):** Every CoG-offset moment (`-center × aeroForce`, `engineArm = pos - center`, store gravity shift, datum-to-CoG kinematics, `CenterOfGravityBody`, ground contact arms) gates on `if (_fuelMassModel is not null)` instead of `useCustomInertia`. Only `20/47` aircraft define `fuelTanks`; the remaining `27/47` (all twins, 4-engine bombers, jets, rocket, `spitfire-mk14`, `bf109-k4`, `fw190-d9`, `typhoon-1b`, `tempest-v`, `p38j`) get zero aerodynamic or kinematic CoG-shift moments when wings or empennage detach.
- **Ghost wing engines, stores, and wing fuel (`AirframePartId.cs:94-124`; `StoreSystem.cs:73-82`; `AirframeHitboxLayout.cs:149-155`):** `AirframePartHierarchy.ParentOf` returns `null` for `Engine0..3`, so detaching `WingInnerL/R` on multi-engine aircraft leaves wing engines/propellers generating thrust and torque in thin air. Wing-mounted external stores and drop tanks stay attached to severed wings, and `FuelTank*` have `MassFraction = 0.0`, so detaching a wing never drops its fuel mass. `AirframeMassProperties` (`:25`) uses generic `MassParts` ignoring measured `damage.json` geometry.
- **Whole-`cm` scaling & artificial `0.15` stability floor (`AircraftSimulator.Damage.cs:275-276,334`):** `cm *= s.TailPitchScale` scales wing `Cm0`, `CmFlaps`, `CmGear`, and Mach tuck instead of decomposing empennage stability (`CmAlpha`, `CmQ`, `CmAlphaDot`, `CmElevator`). The `0.15` floor on `TailPitchScale` and `FinYawScale` preserves 15% pitch and directional stability even with 100% tailplane or fin loss, preventing genuine pitch divergence ($C_{m\alpha} > 0$) or directional divergence ($C_{n\beta} < 0$).
- **Symmetric stall, unused panel geometry, and wrong drag/damping (`AircraftSimulator.Damage.cs:277,296,301,311-315,343-348,377-385`; `AirframeDamageState.cs:161-185`; `AirframeHitboxLayout.cs:17-18,82-125`):**
  - `effectiveStallRad` uses global `wingAvg`, so a perforated left wing cannot stall earlier than an intact right wing.
  - `DamagePartVolume.LiftShare` and `StabilityShare` are populated but never read; roll/yaw asymmetries use hardcoded scalars (`0.28`, `0.045`) independent of panel centroids `CenterBody.Y` or per-wing drag differentials.
  - `cl *= wingAvg` (`:296`) runs before induced drag `(cl * cl) / damagedDenom` (`:315`), understating induced drag when pulling higher $\alpha$ to maintain 1 g lift.
  - `RollDampingScale` (`:277`) weights inner/outer wing by `0.60/0.40` lift share rather than $y^2$ (`0.22/0.78`), understating roll-damping loss on outer-wing detachment.
  - `ParasiteDragIncrement()` (`AirframeDamageState.cs:161-185`) applies a flat `+0.008*(1-I)` / `+0.014` cap (`0.12`) and assigns `0.0` battle drag to `FuselageFront`, `FuselageCenter`, `Cockpit` (blown canopy), and `Engine0..3` nacelles.
  - Missing degradation of $C_{l\beta}$ (dihedral loss), $C_{lr}$, $C_{np}$, $C_{yr}$, and twin-fin partial survival (`b24j`, `lancaster-b1`, `halifax-b3`, `bf110-g4`, `p38j`, `pe2`, `tu2`, `b25j`).

## Requirements and constraints

- **Determinism & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** `double` + `DeterministicMath` only; no `System.Math` transcendentals, `float`, FMA, or heap allocations inside `AircraftSimulator.Step` (`AllocationProbe.MinAllocatedBytes == 0`). Fixed-size preallocated arrays (`PartCount = 32`, `MaxEngines = 4`, `MaxFuelZones = 3`).
- **Bit-identical intact fast path:** When `AirframeDamage.IsIntact == true`, all delta terms are bypassed identically so all 47 aircraft + `default` takeoff goldens (`tests/data/takeoff_goldens.json`) and intact flight-envelope tests remain bit-identical.
- **Engine-free core & file-size ratchet:** All physics live in `src/IronSkies.FlightModel` without Godot dependencies. Keep `AircraftSimulator.cs` within its `tools/file_size_baseline.json` ceiling (`<= 1,583` lines) by placing new damaged-aero and mass/cascade helpers in dedicated partial/helper files (`<= 1,200` lines each).
- **Backward-compatible data schema:** Optional aero decomposition fields (`cmaWingBody`, `cnbFuselage`, twin-fin flags) in `aircraft.json` fall back to calibrated WW2 defaults (`+0.38 rad⁻¹`, `-0.055 rad⁻¹`) when omitted.
- **Numerical safety:** Every detachment update enforces positive residual mass, symmetric positive-definite (SPD) inertia with bounded off-diagonal products, finite force/moment guards (`double.IsFinite`), and momentum conservation across the discrete CoG shift.
- **Licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** C# code and JSON data changes remain MIT (`LICENSE`); zero new binary assets.

## Design

Full derivations and historical wind-tunnel benchmarks (Irwin 1998, Render & Walton, NASA Shah AIAA-2008-6203) live in [`../research/combat-damage-flight-and-fire.md`](../research/combat-damage-flight-and-fire.md) §1.1–§1.2, §2 & §3.1. Core implementation contracts:

1. **Canonical mass, wing-detachment cascade & momentum-conserving SPD Steiner inertia:**
   - Replace `BurnFuel`'s raw mass assignment with a single helper `RecomputeTotalMassKg()` (`ZeroFuelMassKg - _appliedDetachedMassKg + State.FuelKg + _stores.AttachedMassKg`, clamped `>= 0.30 * EmptyMassKg`).
   - Switch all CoG-offset moment, engine-arm, store-gravity, ground-contact, and datum-to-CoG kinematic checks (`AircraftSimulator.cs`, `AircraftSimulator.GroundContact.cs`) from `_fuelMassModel is not null` to `useCustomInertia` (`_fuelMassModel is not null || hasDetachedMass || hasAsymmetricFuel`).
   - Build a per-aircraft detachment cascade map at construction: any engine `Engine0..3` whose `PositionBody.Y` lies outboard of the fuselage half-width attaches to `WingInnerL` (`y < 0`) or `WingInnerR` (`y > 0`), cascading detachment to `EngineN` and `PropellerN`. Detaching `WingInnerL/R` (or `WingOuterL/R` for outboard pylons) drops matching wing stores in `StoreSystem` (`DropStationsOnDetachedWing`, releasing mass/drag/drop-tank fuel without arming ordnance) and empties `FuelTankWingL/R` fuel mass immediately.
   - Update `AirframeMassProperties.Combine` to read measured `damage.json` centroids when available (preserving intact datum at `DetachedMask == 0`), clamp diagonal inertia `>= 0.25 * baseDiag`, project off-diagonal products onto the SPD cone (Cholesky margin `> 1e-4`), and adjust datum velocity/angular rate at the detachment tick so linear momentum $m\mathbf{v}_{\text{cg}}$ and angular momentum $\mathbf{I}\boldsymbol{\omega}$ stay continuous without impulse spikes.
2. **Hybrid Baseline-Polar + Fixed-Size Strip-Delta damaged aerodynamics:**
   - Track preallocated `_partHoleAreaM2[32]` and `_partPetalFactor[32]` (`1.0` AP, `1.6–2.4` HE/exit-petalled, `2.8–3.5` torn fabric) updated by `BallisticHitResolver` / `DamagePart`.
   - **Skin-hole, petaling & airframe battle drag:**
     - $\Delta C_{D0,\text{skin}} = \sum_{p \in \text{attached}} k_{\text{petal},p}\,c_{d,\text{hole}}\,A_{\text{hole},p}/S$ ($c_{d,\text{hole}} \in [1.2, 2.2]$) plus incidence-coupled jet-in-crossflow drag $\Delta C_{D,\text{jet}}(\alpha) = \sum_{s \in \{L,R\}} 0.5\,k_{\text{jet}}\,d_s\,\alpha^2$.
     - Extend battle drag to `FuselageFront`, `FuselageCenter`, `Cockpit` (blown/shattered canopy), and `Engine0..3` nacelles, plus exposed stub drag on detached panels.
   - **Independent L/R wing lift, stall & panel-centroid moments:**
     - Evaluate $C_{L,L}(\alpha_{\text{eff},L})$ and $C_{L,R}(\alpha_{\text{eff},R})$ independently with $\alpha_{\text{eff},s} = \alpha \pm p\,y_{\text{cp},s}/V$, local lift-slope factor $k_{a,s} = f_{\text{area},s}(1 - 0.28\,d_{\text{skin},s})$, and local stall angle $\alpha_{\text{stall},s} = \alpha_{\text{stall},0}(1 - 0.28\,d_{\text{skin},s} - 0.12\,\mathbf{1}_{\text{outerDet},s})$.
     - Total $C_L = 0.5(C_{L,L} + C_{L,R})$; roll moment $\Delta C_{l,\text{wing}} = \frac{y_{\text{cp},L}}{b} C_{L,L} - \frac{y_{\text{cp},R}}{b} C_{L,R}$; differential-drag yaw $\Delta C_{n,\text{wing}} = \frac{y_{\text{cp},R}}{b} C_{D,R} - \frac{y_{\text{cp},L}}{b} C_{D,L}$, reading $y_{\text{cp},s}$ and panel shares from `AirframeHitboxLayout` volumes.
     - Induced drag $C_{Di} = C_L^2 / (\pi e_{\text{eff}} AR_{\text{eff}})$ computed on true wing lift with disrupted $e_{\text{eff}}$ and reduced $AR_{\text{eff}} = b_{\text{eff}}^2 / S_{\text{eff}}$; chordwise suction loss adds $\Delta C_{m0} = -0.025\,d_{\text{wing,avg}}$.
   - **Weighted damping & decomposed empennage stability:**
     - $C_{lp} = C_{lp,0}\,(k_{\text{damp},L} + k_{\text{damp},R})/2$ with $y^2$-weighted $k_{\text{damp},s} = 0.22\,I_{\text{in},s} + 0.78\,I_{\text{out},s}$; degrade $C_{l\beta}$ (dihedral loss + asymmetric $\beta \to p$), $C_{lr}$, $C_{np}$, and $C_{yr}$ consistently.
     - Decompose pitch and yaw stability (keeping wing `Cm0`, `CmFlaps`, `CmGear`, and Mach tuck intact; removing the `0.15` floor):
       $C_{m\alpha} = C_{m\alpha,wb} + f_H F_{\text{free},e}(C_{m\alpha,0} - C_{m\alpha,wb})$, $C_{mq} = C_{mq,0}(0.12 + 0.88\,f_H)$,
       $C_{n\beta} = C_{n\beta,\text{fus}} + f_V F_{\text{free},r}(C_{n\beta,0} - C_{n\beta,\text{fus}})$, $C_{nr} = C_{nr,0}(0.18 + 0.82\,f_V)$ (with $F_{\text{free},e/r}$ supplied by [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md), defaulting to `1.0` until wired).
     - **Twin-fin partial survival:** Detect twin-fin aircraft from multi-volume `Fin` definitions in `damage.json` (or explicit `finCount: 2` in `aircraft.json`) and track independent L/R fin effectiveness (`_finHalfIntegrity[2]`) so losing one fin sets $f_V \approx 0.50$ and retains directional controllability.

### Partial-loss aerodynamic & stability calibration targets

| Lost / Damaged Part | Lift / Drag / Trim Impact | Stability Derivatives | Mass / CoG / Inertia | Recoverability Target |
| --- | --- | --- | --- | --- |
| `WingOuterL/R` (~25–30% half-area) | $-13\text{ to }-18\%$ $C_L$; $+\Delta C_{D0} \approx 0.015\text{–}0.025$; $\Delta C_{l0} \approx \pm 0.08\text{–}0.14\,C_L$ | $C_{lp}$ $-35\text{ to }-42\%$; $C_{l\beta}$ $-30\text{ to }-40\%$; aileron $-50\%$ | $\Delta y_{\text{cg}}$ toward intact wing; $I_{xx}$ $-25\text{ to }-35\%$ | **Survivable** above $1.35\text{–}1.6\,V_{s0}$; snap-roll below |
| `WingInnerL/R` (>55% half-span) | $-50\%$ $C_L$; $\Delta C_{l0} > 0.25\,C_L$; cascades wing engines, stores & wing fuel | $C_{lp}$ $-50\%$; roll divergence | Large $I_{xx}$ drop + lateral CoG shift | **Fatal** departure within `1–2 s` |
| `1× Tailplane` (`TailplaneL` or `R`) | $\Delta C_{m0} \approx \pm 0.02\text{–}0.05$; elevator $-50\%$ | Static margin shrinks to `1–4% MAC`; $C_{mq}$ $-42\text{ to }-46\%$ | Forward $\Delta x_{\text{cg}}$; $I_{yy}$ $-8\text{ to }-12\%$ | **Survivable** with careful trim/power |
| `Both Tailplanes` ($f_H < 0.20$) | Zero elevator authority | $C_{m\alpha} \to C_{m\alpha,wb} > 0$ (unstable); $C_{mq}$ $-85\text{ to }-90\%$ | Forward CoG insufficient to offset AC jump | **Fatal** pitch divergence / tumble |
| `Fin` (single vs 1-of-2 twin-fin) | Stub drag $+0.012$; rudder `0` (single) or `50%` (twin) | Single: $C_{n\beta} < 0$, $C_{nr}$ $-80\%$; twin 1-lost ($f_V \approx 0.50$): $C_{n\beta} > 0$ | $I_{zz}$ $-8\text{ to }-15\%$ | Single **fatal**; twin 1-lost **survivable** |

## Plan

1. [x] Fix `BurnFuel` detached-mass overwrite bug (`RecomputeTotalMassKg()`), unify `useCustomInertia` CoG-shift gates across `AircraftSimulator.cs` and `AircraftSimulator.GroundContact.cs` for all 47 aircraft, and add regression unit tests (`DamageAeroAndMassTests.cs`).
2. [x] Add per-aircraft wing-to-engine/propeller detachment cascade, `StoreSystem.DropStationsOnDetachedWing`, wing-tank fuel drop on `WingInnerL/R` detachment, and SPD-clamped momentum-conserving Steiner updates in `AirframeMassProperties.cs` + 47-aircraft SPD fuzz tests.
3. [x] Add preallocated `_partHoleAreaM2[32]` / `_partPetalFactor[32]` + twin-fin `_finHalfIntegrity[2]` / `_rudderHalfIntegrity[2]` to `AirframeDamageState.cs`, populate from `BallisticHitResolver`, and replace `ParasiteDragIncrement()` with skin-hole/petaling, jet-in-crossflow, canopy, fuselage, and nacelle battle drag.
4. [x] Implement the Hybrid Baseline-Polar + Fixed-Size Strip-Delta damaged-aero evaluator in `AircraftSimulator.DamageAero.cs` (independent L/R lift/stall/wing-drop, panel-centroid $\Delta C_l$/$\Delta C_n$, fixed $AR_{\text{eff}}/e_{\text{eff}}$ induced drag, $y^2$-weighted $C_{lp}$, degraded $C_{l\beta}/C_{lr}/C_{np}/C_{yr}$, and decomposed $C_{m\alpha}/C_{mq}/C_{n\beta}/C_{nr}$ with zero `0.15` floor).
5. [x] Add optional `cmaWingBody`, `cnbFuselage`, and `finCount` schema fields in `AircraftDefinition.cs` / `AircraftLoader.cs` and calibrate twin-fin and representative fleet overrides (`b24j`, `lancaster-b1`, `halifax-b3`, `bf110-g4`, `p38j`, `pe2`, `tu2`, `b25j`, `ho229-v3`, `me163-b1a`).
6. [x] Run targeted aerodynamic, recoverability, SPD-fuzz, zero-alloc, and full 47-aircraft takeoff-golden verification, then hand off for full `tools/run_gates.sh` gate verification before merge.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Damage|FullyQualifiedName~Mass|FullyQualifiedName~Allocation|FullyQualifiedName~FleetEnvelope"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh
```

Quantitative pass thresholds (new unit tests in `DamageAeroAndMassTests.cs`):

- **Intact bit-identity:** All `47` aircraft + `default` entries in `tests/data/takeoff_goldens.json` pass unchanged; `IsIntact == true` ticks match pre-change outputs to `0` ULP.
- **Mass & CoG bug closure:** Burning fuel for `30 s` after `WingOuterL` detachment preserves exact `ZeroFuelMassKg - DetachedMassKg + FuelKg + StoresKg`; all `27` aircraft without `fuelTanks` exhibit nonzero aerodynamic CoG-shift pitch/roll moments upon wing/tail detachment.
- **Wing-detachment cascade:** Detaching `WingInnerL` on `b17g`, `ju88-a4`, `mosquito-fb6`, and `ar234-b2` immediately detaches port wing engine(s), zeroes their thrust/torque, drops port wing stores, and drops port wing-tank fuel mass.
- **25% wingtip loss recoverability:** Detaching `WingOuterL` on `spitfire-mk9`, `p47d-25`, and `b17g` at $1.5\,V_{s0}$ remains roll-trimmable and level-flight recoverable using remaining aileron + rudder without instantaneous snap-roll; detaching `WingInnerL` departs uncontrollably within `2.0 s`.
- **Asymmetric wing-drop stall:** Perforating `WingInnerL/OuterL` to `0.55` integrity drops $\alpha_{\text{stall},L}$ by `2°–5°` below $\alpha_{\text{stall},R}$ and produces uncommanded roll into the left wing when pulling $\alpha \in (\alpha_{\text{stall},L}, \alpha_{\text{stall},R})$.
- **True empennage divergence & twin-fin survival:** Losing both `TailplaneL` and `TailplaneR` flips $C_{m\alpha} > 0$ (pitch divergence); losing single `Fin` on `spitfire-mk9` flips $C_{n\beta} < 0$ (yaw departure); losing 1 of 2 fins on `b24j` / `lancaster-b1` keeps $C_{n\beta} > 0$.
- **SPD inertia fuzz & zero allocation:** `1,000` seeded random single/multi-part detachment bitmasks across all `47` aircraft maintain `IsPositiveDefinite() == true`, finite state (`!NaN`/`!Inf`), and continuous momentum; `AllocationProbe.MinAllocatedBytes == 0` (`0 B/tick`) in damaged `AircraftSimulator.Step`.

## Risks and decisions

- **Architecture ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):** Hybrid Baseline-Polar + Fixed-Size Strip-Delta was chosen over pure BET (too high a tuning risk to validated 47-aircraft `aero.csv` polars and takeoff goldens) and over pure coefficient scaling (incapable of independent L/R stall or physical centroid roll/yaw coupling).
- **Tailless / flying-wing edge cases (`me163-b1a`, `ho229-v3`):** These types have no horizontal tailplane (`TailplaneL/R`); their data overrides must set `cmaWingBody = CmAlphaPerRad` so missing/absent tail volumes never falsely flip them unstable.
- **Outer-wing recoverability calibration:** Overly aggressive $\Delta C_{l,\text{wing}}$ multipliers cause unrecoverable snap-rolls on minor wingtip hits; lever arms `y_cp` and remaining aileron/rudder authority must be verified against the `1.35–1.6 V_s0` envelope across single- and multi-engine types.

## Remaining work

None for Pillar 1 (`0156`). Downstream pillars build directly on this foundation:
1. [Spec 0157](0157-control-linkages-structural-load-fatigue-and-flutter.md) wires `ElevatorStickFreeFactor` / `RudderStickFreeFactor` (`F_free,e/r`), per-axis linkages, structural archetypes, fatigue, and flutter.
2. [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md) adds explicit `coolingType`, expanded hitboxes, and per-tank fuel/engine thermals.

## Changelog

- 2026-12-30 — Implemented all 6 Plan steps (`AircraftSimulator.DamageAero.cs`, `AirframeDamageState.AeroDrag.cs`, `StoreSystem.Damage.cs`, SPD-projected `AirframeMassProperties.cs`, `cmaWingBody`/`cnbFuselage`/`finCount` schema + 10 fleet overrides, and `34` tests in `DamageAeroAndMassTests.cs`); verified `0 B/tick` damaged `Step`, `1,000`-mask 47-aircraft SPD fuzzing, and `47 + default` intact takeoff goldens unchanged.
- 2026-12-30 — Created as Pillar 1 of [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md).
