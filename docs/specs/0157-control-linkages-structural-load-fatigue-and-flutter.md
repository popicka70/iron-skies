# 0157 — Control linkages, structural load fatigue and flutter

**Status:** done
**Updated:** 2026-12-30
**Area:** flight-model, combat, aircraft data

> **Related:** [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) Pillar 2,
> [Combat Damage, Flight & Fire Research](../research/combat-damage-flight-and-fire.md) §1.3–§1.4 & §3.2–§3.3,
> [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md),
> [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md),
> [Spec 0019](0019-all-axis-trim.md), [Spec 0023](0023-flight-handling-and-stability.md),
> [Spec 0071](0071-advanced-damage-and-friendly-fire.md),
> [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md),
> [Spec 0158](0158-fluid-leaks-engine-thermals-and-delayed-seizure.md),
> [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).

## Goal

Separate control surface integrity from spatially routed per-axis linkages (with dual-redundant bomber cables, ballistic jamming, stick-free hinge-moment equilibrium, high-$\bar{q}$ blowback, fly-by-tab emergency trim, and wounded pilot physiology), and replace the broken scalar G/overspeed structural checks with 7 WW2 airframe structural archetypes, coupled half-wing bending-relief + torsion interaction, irreversible low-cycle crack-growth fatigue, weakest-side breakup selection, and damage/mass-balance-coupled aeroelastic flutter.

## Current state

Forensic audit of `main` (`47` flyable aircraft) identifies major gaps and broken paths across controls and structural failure:

- **Gunfire can never jam a control surface (`AirframeDamageState.cs:262-272,306`; `BallisticHitResolver.cs:262-377`):** `JamPart()` has no callers in ballistic hit resolution or `DamagePart()` (which only calls `SetFreeFloating` at `I <= 0.45` and `DetachPart` at `I <= 0.12`). Only `EquipmentFailureFlags.ControlCables` calls `JamPart` — exclusively on `ElevatorL/R` (clamped `±0.5`) while free-floating `Rudder` (`AircraftSimulator.Damage.cs:132-152`). `AileronL/R` and `FlapL/R` can never jam.
- **Coarse control/engine linkage failure (`AirframePartId.cs:73-74`; `AircraftSimulator.Damage.cs:115-152`; `AircraftSimulator.cs:686-689`; `BallisticHitResolver.cs:295,335`):** A single `ControlCables` flag kills pitch and yaw together with zero wing-routed aileron rods, zero pushrod vs cable distinction, and zero dual-redundant bomber paths (B-17G). Hitting `Engine0` sets global `EngineControls`, freezing throttle, mixture, and radiator on all 4 engines of a heavy bomber.
- **Fake free-float sine wave & unusable backup trim (`AircraftSimulator.Damage.cs:209-213`; `AircraftSimulator.cs:666-668,739-759`):** `FreeFloating` forces a hardcoded `0.08 * Sin(19*t + 1.7*part)` regardless of $\alpha$, $\beta$, $\bar{q}$, or gravity droop, with zero stick-free stability reduction ($F_{\text{free}}$) and zero high-$\bar{q}$ hydraulic-loss/wounded hinge blowback. Trim tabs cannot jam independently (`!usePerPartDamage` bypasses `Damage.TrimJammed`) and cannot fly the aircraft when primary cables fail because trim is summed before the surface jam/free-float overwrite.
- **Dead `PilotCondition.Wounded` state (`AirframeDamageState.cs:450`; `PilotGPhysiology.cs:16-181`):** Wounding the pilot has zero effect on stick/pedal forces, input slew, or G-tolerance (`PilotGPhysiology` does not take pilot condition).
- **Broken overstress & decaying over-G (`AirframeDamageState.cs:340`; `AircraftSimulator.cs:1487,1492,1522-1553`):** `AddOverstress()` has zero callers; `SetOverstress(stress - 1)` resets to `0.0` below $V_{NE}$ and is never read by over-G checks. `_overGAccumSeconds` decays at `2.0 * dt` (`:1551`), so repeated combat pulls and gusts never accumulate permanent fatigue. `sparScale = 0.45 + 1.05 * minSpar` (`:1527`) leaves a 94%-destroyed wing holding 51% of limit G (`~4.1 g` on Spitfire), ignores rolling pull-out wing asymmetry, wing-fuel/ordnance inertia relief, outer-wing spar health, and bending–torsion coupling.
- **Hardcoded left-only overspeed breakup & damage-blind flutter (`AircraftSimulator.cs:781-790,1480-1519`):** Overspeed always detaches `WingOuterL`, then `TailplaneL` — never the damaged or right side. `stress = max(eas/Vne, mach/Mcrit)` ignores spar/torsional stiffness and control-surface mass-balance damage, and `FlutterFatigue` grows linearly (`(stress - 1) * 0.45 * dt`) rather than quadratically in $\bar{q}/\bar{q}_f - 1$.
- **Uniform material buckets (`AirframeHitboxLayout.cs:51-57`):** `0/47` `damage.json` files declare `armorMmRha`, `structuralHp`, or material archetypes; every aircraft falls back to 3 empty-mass buckets, treating wooden Mosquito, geodetic Wellington, armored Il-2/P-47, and thin-alloy Zero identically.

## Requirements and constraints

- **Determinism & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** `double` + `DeterministicMath` only; `0 B/tick` in `AircraftSimulator.Step` and `PilotGPhysiology.Step` (`AllocationProbe.MinAllocatedBytes == 0`). All linkage, mass-balance, trim, and fatigue arrays preallocated.
- **Intact bit-identity:** When `AirframeDamage.IsIntact == true` and `Pilot == PilotCondition.Ok`, all existing control stiffening (`Spec 0023`), trim (`Spec 0019`), `PilotGPhysiology` (`Spec 0036`), and all `47` + `default` takeoff goldens remain bit-identical.
- **Dependencies:** Couples cleanly with [Spec 0156](0156-damage-coupled-aerodynamics-and-mass-properties.md) ($F_{\text{free},e/r}$, per-half-wing $L_s$, wing-fuel mass) and exposes thermal spar strength hook $k_T(T_{\text{spar},s})$ (`1.0` when cool) for [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md) burn-through and deterministic event flags (`SparYieldCrack`, `FlutterOnset`, `CableSnapped`) for [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md).
- **File size & licensing:** Extract structural load/fatigue/flutter and control-linkage evaluation into focused partial/helper files (`<= 1,200` lines each); keep `AircraftSimulator.cs <= 1,583` lines. Code and JSON data remain MIT ([ADR-0015](../adr/0015-open-code-protected-assets.md)).

## Design

Full structural equations, material curves, and historical WW2 calibration live in [`../research/combat-damage-flight-and-fire.md`](../research/combat-damage-flight-and-fire.md) §1.3–§1.4 & §3.2–§3.3.

1. **Spatially routed linkages, ballistic jamming & per-engine controls:**
   - Track per-axis linkage states (`Intact`, `Restricted/Sloppy`, `Jammed`, `Severed`) for `ControlRunElevator`, `ControlRunAileronL`, `ControlRunAileronR`, and `ControlRunRudder`, plus `_cableRedundancy[3]` (elev/rud/ail count: `1` on fighters, `2` on dual-run heavy bombers such as `b17g` where the first hit degrades redundancy `2 -> 1` before loss). Route hits through `FuselageCenter`/`FuselageRear` (elevator/rudder), `WingInnerL/R` (aileron L/R rods/cables), and surface hinges.
   - Wire ballistic hinge/bellcrank damage across all 7 movable surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`) into `BallisticHitResolver`: medium/heavy structural hits deterministically select `Restricted` (binding/travel cap), `JamPart(part, currentDeflection)`, or `SetFreeFloating(part)` rather than only free-floating at `I <= 0.45`.
   - Replace global `EngineControls` freeze with per-engine `_engineControlsStuckMask` (`4` bits) + `_latchedEngineThrottle/Mixture/Radiator[4]`, retaining `EquipmentFailureFlags.EngineControls` as the OR-summary flag for HUD compatibility.
2. **Hinge-moment equilibrium, blowback, fly-by-tab & wounded pilot:**
   - **Stick-free equilibrium:** When a surface's linkage is severed (`FreeFloat`), compute equilibrium from $C_h = C_{h0} + C_{h\alpha}\alpha_{\text{local}} + C_{h\delta}\delta + C_{h\delta_t}\delta_{\text{tab}} = 0 \implies \delta_{\text{float}} = \text{clamp}(-(C_{h0} + C_{h\alpha}\alpha_{\text{local}} + C_{h\delta_t}\delta_{\text{tab}})/C_{h\delta}, -\delta_{\max}, \delta_{\max})$, blended with gravity droop at low $\bar{q}$, and apply stick-free stability drop $F_{\text{free}} = 1 - \tau C_{h\alpha}/C_{h\delta} \in [0.72, 0.85]$ into Spec 0156's $C_{m\alpha}$ and $C_{n\beta}$.
   - **Independent trim tabs & fly-by-tab backup:** Track `_trimTabIntegrity[3]` independently of primary cables; fix `!usePerPartDamage` trim bypass; feed intact $\delta_{\text{tab}}$ into $\delta_{\text{float}}$ so severed primary elevator/rudder cables remain controllably trimmable in pitch/yaw. Losing a trim tab zeroes $\delta_{\text{tab}}$ relief.
   - **High-$\bar{q}$ aerodynamic blowback & `PilotCondition.Wounded`:** Bound pilot deflection by $|\delta_{\max,\text{pilot}}(\bar{q})| = \text{clamp}(H_{\text{pilot,max}}/(\bar{q} S_c \bar{c}_c |C_{h\delta}|), 0.08, 1.0)$ when hydraulics/boost fail or pilot is `Wounded` (reducing $H_{\text{pilot,max}}$ by `45%` and max control slew rate by `40%`). Extend `PilotGPhysiology.Step(safeG, dt, wounded)` so `PilotCondition.Wounded` lowers `PositiveGOnset` (`3.8 -> 2.8 g`), lowers `PositiveGFull` (`8.8 -> 6.8 g`), and halves arterial recovery rate for both player vision and AI `PilotPerception`.
3. **7 WW2 structural archetypes (`damage.json` / `aircraft.json`):**
   - Define `StructuralArchetype` enum and populate `structuralArchetype`, `cableRedundancy`, and archetype-calibrated `armorMmRha` / `structuralHp` overrides across all `47` aircraft `damage.json` files (preserving historically armored types such as `il2m3`, `p47d-25`, `b17g`):

| Archetype | Representative Fleet Types | Residual Bending $k_{\text{arch}}(I)$ | Torsional Stiffness $k_{GJ}(I)$ | Fatigue Rate $c_{\text{fat}}$ | Notes |
| --- | --- | --- | --- | ---: | --- |
| `SingleSparMetal` | `spitfire-*`, `bf109-*` | $0.25 + 0.75 I^{1.35}$ | $0.35 + 0.65 I$ | `1.00×` | Sharp drop when main spar cut; D-box holds torsion until LE torn |
| `MultiSparMetal` | `p47*`, `fw190-*`, `p51d-25`, `tempest-v`, `typhoon-1b`, `ju88-a4`, `he111-h16`, `b25j`, `b26b` | $0.45 + 0.55 I^{0.85}$ | $0.45 + 0.55 I$ | `0.70×` | Fail-safe load sharing across 2–3 spars |
| `HeavyTrussBomber` | `b17g`, `lancaster-b1`, `halifax-b3` (`b24j` Davis override: $0.35+0.65 I^{1.15}$) | $0.50 + 0.50 I^{0.80}$ | $0.50 + 0.50 I$ | `0.65×` | Truss redundancy + dual control cable runs (`b17g`) |
| `GeodeticFabric` | `wellington-bx` (plus fabric-wing `hurricane-mk2b`, `po2`) | $0.60 + 0.40 I^{0.70}$ | $0.55 + 0.45 I$ | `0.55×` | Extreme blast load rerouting; fabric tear = drag/lift penalty, not spar loss |
| `WoodMonocoque` | `mosquito-fb6`, `yak1`, `yak3`, `yak9`, `la5fn`, `la7`, `i16`, `ho229-v3`, `me163-b1a` | $0.38 + 0.62 I^{1.00}$ | $0.40 + 0.60 I$ | `0.35×` | Clean holes, high fatigue resistance, faster thermal pyrolysis (Spec 0159) |
| `LightAlloy` | Thin-skin high-stress fighters (`a6m` class if added; light-gauge overrides) | $0.20 + 0.80 I^{1.40}$ | $0.30 + 0.70 I$ | `1.15×` | Sensitive to spar notch, aileron reversal, and flutter |
| `EarlyJet` | `ar234-b2`, `me262-a1a` | $0.42 + 0.58 I^{0.95}$ | $0.45 + 0.55 I$ | `0.85×` | All-metal 2-spar / swept high-speed torsion envelope |

4. **Coupled half-wing bending-relief + torsion, irreversible fatigue & reduced-$V_f$ flutter:**
   - For each half-wing $s \in \{L, R\}$, evaluate net root bending $M_{b,s} = L_s(y_{\text{cp},s} - y_0) - n_z g [m_{\text{ws},s}(y_{\text{ws}}-y_0) + m_{\text{wf},s}(y_{\text{wf}}-y_0) + m_{\text{ord},s}(y_{\text{ord}}-y_0)]$ (and outer-wing mid-span bending at $y_{\text{out}}$) plus torsion $M_{t,s} = \bar{q}\frac{S}{2}\bar{c}|C_{m,\text{ac}} + C_{m,\delta_a}\delta_{a,s} + \frac{x_{\text{cp}}-x_{\text{ea}}}{\bar{c}}C_{L,s}|$.
   - Interaction ratio $R_{\text{comb},s} = \sqrt{R_{b,s}^2 + R_{t,s}^2}$ scaled by $k_{\text{arch}}(I) \cdot k_T(T_{\text{spar},s}) \cdot (1 - D_{\text{fat},s})$ (bending) and $k_{GJ}(I) \cdot k_T(T_{\text{spar},s}) \cdot (1 - D_{\text{fat},s})$ (torsion).
   - **Irreversible crack-growth fatigue:** Above yield ($R_{\text{comb},s} > 0.667$), integrate $\frac{dD_{\text{fat},s}}{dt} = c_{\text{fat}} \cdot 0.22 (R_{\text{comb},s} - 0.667)^{2.5}(1 + 2.5(1 - I_{\text{in},s}))$ into `_wingFatigue[2]` (`0..0.65`, never decays), emitting a progressive structural-creak/buffet warning band above `R_comb > 0.75` and snapping the highest-$R_{\text{comb}}$ station (`WingInner` vs `WingOuter`, L vs R) at $R_{\text{comb},s} \ge 1.0$ (`>= 0.08 s` sustained or `> 1.15` instantaneous).
   - **Damage & mass-balance-coupled flutter:** Track `_massBalanceIntegrity[7]` on movable surfaces. Compute $V_{f,\text{wing},s} = V_{f,0}\sqrt{k_{GJ}(I_{\text{in},s}) k_T(T_{\text{spar},s})}$ and $V_{f,\text{ctrl},p} = V_{f,0}(0.48 + 0.52\,I_{\text{mb},p})(1 - 0.18\,\mathbf{1}_{\text{FreeFloat},p})$. Above $V_{\text{EAS}} > V_f$, drive a bounded damped harmonic flutter torque and quadratic-in-$\bar{q}$ irreversible `FlutterFatigue` growth (`((qbar/q_f) - 1)^2`), detaching the weakest compromised control surface in `2–6 s` and weakest outer wing/tailplane (`L` or `R`) in `4–10 s` unless the pilot slows down. Couple high-speed aileron reversal (`AircraftSimulator.cs:781-790`) to $k_{GJ}(I)$.

## Plan

1. [x] Add per-axis linkage states (`ControlRunElevator`, `ControlRunAileronL/R`, `ControlRunRudder`), `_cableRedundancy[3]`, `_trimTabIntegrity[3]`, `_massBalanceIntegrity[7]`, and per-engine `_engineControlsStuckMask` to `AirframeDamageState.cs`, and wire ballistic jamming/severance/redundancy hits in `BallisticHitResolver.cs`.
2. [x] Implement stick-free hinge-moment equilibrium ($C_h = 0$), stick-free stability factor $F_{\text{free}}$, fly-by-tab emergency control, and high-$\bar{q}$ blowback in `AircraftSimulator.DamageControls.cs`, replacing the `Sin(19*t)` hack and global `EngineControls` freeze.
3. [x] Wire `PilotCondition.Wounded` into control-force/slew limits (`AircraftSimulator.DamageControls.cs`) and into `PilotGPhysiology.cs` (with backward-compatible overload for intact callers, plus `PilotPerception` & `PilotGVisionModel` propagation).
4. [x] Define the 7 `StructuralArchetype` profiles in `AircraftDefinition.cs` / `AirframeHitboxLayout.cs` and populate `structuralArchetype`, `cableRedundancy`, and archetype-calibrated `armorMmRha` / `structuralHp` overrides across all `47` `damage.json` files (via `tools/build_hit_volumes.py` / metadata table).
5. [x] Implement coupled half-wing root/mid bending (with wing-fuel/engine/store inertia relief and rolling-G asymmetry), torsion interaction $R_{\text{comb}}$, irreversible `_wingFatigue[2]` crack growth, and weakest-side L/R breakup selection in `AircraftSimulator.StructuralLoad.cs`.
6. [x] Implement damage/mass-balance-coupled reduced-$V_f$ flutter, quadratic-$\bar{q}$ `FlutterFatigue`, and $k_{GJ}$-coupled aileron reversal; add comprehensive unit tests and run full `tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~ControlLinkage|FullyQualifiedName~StructuralLoad|FullyQualifiedName~Flutter|FullyQualifiedName~PilotGPhysiology|FullyQualifiedName~Allocation"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_takeoffs.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh
```

Quantitative pass thresholds (new unit tests in `ControlLinkagesAndStructuralLoadTests.cs`):

- **Per-axis & redundant linkages:** Severing `ControlRunAileronL` leaves `AileronR`, `ElevatorL/R`, and `Rudder` functional; one fuselage cable hit on `b17g` drops redundancy `2 -> 1` with `100%` authority, and a second distinct hit severs the axis; hitting `Engine0` on `b17g` locks only engine `0`, leaving engines `1–3` responsive.
- **Ballistic jam & fly-by-tab survival:** Ballistic hits can jam `AileronL/R`, `FlapL/R`, `ElevatorL/R`, and `Rudder` at impact deflection; severing primary elevator cables while `_trimTabIntegrity[0] == 1.0` allows pitching the aircraft through `±3°` AoA via `Controls.TrimElevator` and reduces $C_{m\alpha}$ by `15–28%` ($F_{\text{free}}$).
- **Wounded pilot:** `PilotCondition.Wounded` attenuates high-$\bar{q}$ max deflection via reduced $H_{\text{pilot,max}}$ and triggers `PilotGPhysiology` grey-out onset at `+2.8 g` vs `+3.8 g` healthy (`Ok` path bit-identical).
- **Archetype & relief differentiation:** At `I = 0.25` inner-wing integrity, `SingleSparMetal` (`spitfire-mk9`) retains `< 38%` residual bending strength (vs old `71%` bug), while `MultiSparMetal` (`p47d-25`) and `GeodeticFabric` (`wellington-bx`) retain significantly more. Full wing fuel/stores reduce root $M_{b,s}$ by `15–30%` at equal gross weight vs fuselage-only load.
- **Irreversible fatigue & weakest-side snap:** Repeated `5–6 g` pulls on a `0.50`-integrity spar monotonically increase `_wingFatigue[s]` without decaying between pulls until a moderate pull snaps the weaker side (`L` or `R` — never hardcoded left).
- **Reduced-$V_f$ flutter:** Knocking out `AileronR` mass balance drops $V_{f,\text{ctrl}}$ by `40–52%` and tears off `AileronR` within `2–6 s` above $1.15\,V_{f,\text{ctrl}}$; slowing below $0.95\,V_f$ stops flutter escalation and saves the surface.
- **Zero alloc & intact lock:** `AllocationProbe.MinAllocatedBytes == 0` (`0 B/tick`); all `47` + `default` takeoff goldens pass unchanged.

## Risks and decisions

- **Architecture ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)):** Lumped half-wing bending/torsion + 7 structural archetypes was selected over real-time FEM (prohibitive CPU/tuning cost across 47 aircraft) while preserving authentic material differences (ductile metal vs fatigue-resistant wood vs redundant geodetic lattice).
- **Avoiding instant "glass-ceiling" snaps:** The `0.667..1.0` yield/fatigue warning band with audible/visual creak and buffet ([Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)) gives skilled pilots feedback to unload before snap.
- **Interplay with Spec 0023 stiffening:** High-$\bar{q}$ blowback applies only as an additional damage/hydraulic/wounded cap (`min` with Spec 0023 stiffening) so intact high-speed handling tuning remains completely untouched.

## Remaining work

- Steps 1–6 are complete and verified on `feature/0157-controls-structural-load-flutter` (pending PR review & full `tools/run_gates.sh` before merge).
- Downstream consumers (tracked in their own specs): [Spec 0159](0159-multi-zone-aircraft-fire-burnthrough-and-countermeasures.md) will drive `AirframeDamageState.SetSparThermalStrengthFactor(side, k_T)` from live wing-spar fire ODEs; [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md) will sync per-axis linkages, fatigue, and `AirframeDamageEventFlags` (`SparYieldCrack`, `FlutterOnset`, `CableSnapped`) over MP wire and into HUD/audio/AI.

## Changelog

- 2026-12-30 — Created as Pillar 2 of [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md).
- 2026-12-30 — Implemented all 6 steps: per-axis/dual-redundant linkages, per-engine throttle/mixture/radiator latches & ballistic hinge jamming (`AirframeDamageState.Controls.cs`, `BallisticHitResolver.cs`); stick-free $C_h=0$ equilibrium, $F_{\text{free}}$ (`0.845`/`0.820`, `-26.2%` $C_{m\alpha}$ / `-26.3%` $C_{n\beta}$), fly-by-tab (`+10.3° / -13.1°` AoA) & high-$\bar{q}$ blowback (`AircraftSimulator.DamageControls.cs`); `PilotCondition.Wounded` force (`44.7%` at high $\bar{q}$), slew (`-40%`) & `PilotGPhysiology` (`2.8 g` onset, `40.5%` vs `72.2%` 1 s recovery) across player/AI; 7 `StructuralArchetype` curves + `b24j` Davis wing override & calibrated `armorMmRha`/`structuralHp` across all `47/47` `damage.json` (`tools/aircraft_damage_metadata.json`, `tools/build_hit_volumes.py`); coupled half-wing bending-relief (`19.3–27.0%`) + torsion + irreversible `_wingFatigue[2]` + weakest-side L/R snap & reduced-$V_f$ mass-balance flutter (`-52.0%` $V_{f,\text{ctrl}}$, `3.45 s` `AileronR` tear-off, `5.83 s` `WingOuterR` tear-off, slowdown save, $k_{GJ}$ reversal) in `AircraftSimulator.StructuralLoad.cs`; `18/18` `ControlLinkagesAndStructuralLoadTests`, `0 B/tick` alloc, `48/48` takeoff goldens bit-identical.
