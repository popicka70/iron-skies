# 0161 — AAA atmospheric 3-DOF ballistics, fuzes & stochastic OBB shrapnel

**Status:** done
**Updated:** 2026-12-30
**Area:** combat, flight-model

> **Related:** [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) Pillar 1,
> [WW2 AAA Fire Control & Ballistics Research](../research/ww2-aaa-fire-control-and-ballistics.md) §1, §2.1, §2.6 & §3.1,
> [ADR-0001](../adr/0001-engine-and-language.md), [ADR-0002](../adr/0002-flight-model.md),
> [ADR-0007](../adr/0007-csharp-runtime.md), [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md),
> [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md),
> [Spec 0065](0065-destructible-integrated-aaa-and-radars.md),
> [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md),
> [Spec 0162](0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md),
> [Spec 0163](0163-light-aaa-human-tracking-range-error-and-mobile-mounts.md),
> [Spec 0164](0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md).

## Goal

Replace timer-only `PendingBurst` placeholders, clamped `[8.0, 18.0] s` time-of-flight estimates, light-AAA `14 m` hitscan dice rolls, and guaranteed `90 m` scalar shrapnel with a true engine-free, deterministic, zero-allocation 3-DOF atmospheric AAA projectile simulation (`AaaProjectilePool`) featuring ISA air density + G1 Mach drag, firing-table shooting, authentic mechanical time / date-gated VT proximity / *Zerleger* self-destruct fuzes, swept-segment 32-part OBB impact tests, and $1/r^2$ stochastic OBB fragmentation.

## Current state

Forensic audit of `main` (`28a4dd226`) shows four core ballistic and lethality defects:

- **Clamped non-physical ToF (`src/IronSkies.FlightModel/Combat/AaaBallisticsSolver.cs:36-37,112-130`):** `HeavyMinTimeOfFlightSec = 8.0` and `HeavyMaxTimeOfFlightSec = 18.0` artificially cap heavy shell travel time (real `8.8 cm Flak 36` climbs `20–31 s` at `8–10 km` and `4–7 s` at `2–3.5 km`), while `avgSpeed = v0 * exp(-k_d * r * 0.5)` omits gravitational deceleration along steep climbs, ISA density lapse $\rho(z)$, and transonic Mach drag $C_D(M)$.
- **No flying heavy shells & premature visual detonation (`AaaBatteryModel.cs:119-130,480-489,698-739`):** Heavy shots enqueue a static `PendingBurst` coordinate and timer instead of simulating an airborne shell, emit `HeavyAirburst` immediately at `t = 0` (8–18 s early!), and emit no visual burst event when `TimeRemainingSec` actually hits zero.
- **Light AAA hitscan magic sphere (`AaaBatteryModel.cs:491-508`):** Light automatic weapons (`20/37/40 mm`, `.50 cal`) never spawn a projectile — they evaluate a single instantaneous random radius at `t = 0` and award a "direct hit" anywhere within `missDist <= 14.0 m` (`28 m` diameter!), ignoring bullet flight time and maneuvering completely.
- **Overstated guaranteed shrapnel (`AaaBallisticsSolver.cs:192-225`; `AaaBatteryModel.cs:869-880`; `LivingWorldCatalogs.cs:236-284`):** `EvaluateAirburstShrapnel` guarantees damage on every heavy burst within `90 m` (`45 m` lethal/moderate, `12 m/s` delta-V impulse) instead of historical `~10 m` lethal core / `~30 m` moderate / $1/r^2$ Poisson fragment spray routed into real 32-part `AirframeHitboxLayout` OBBs.

## Requirements and constraints

- **Engine-free, deterministic & zero allocation ([ADR-0001](../adr/0001-engine-and-language.md), [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md)):** IEEE 754 `double`, `DeterministicMath`, and `DeterministicRandom` only; `0 B/tick` steady-state allocations (`AllocationProbe.MinAllocatedBytes == 0`) inside `AaaProjectilePool.Step` and `AaaBallisticsTable.SolveIntercept`.
- **CPU budget:** Stepping up to `MaxProjectiles = 1,024` live AAA shells/tracers at `20 Hz` (`dt = 0.05 s`, with exact swept-segment collision detection) must stay **`<= 0.25 ms/tick`**.
- **Historical ballistic fidelity:** Calibrated G1 Mach-drag + ISA trajectories must match published WW2 ceilings and times of flight within `±5%` across all `16` heavy/medium/light gun types (see [research §2.1](../research/ww2-aaa-fire-control-and-ballistics.md)).
- **Physical friendly fire ([ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md)):** Once fired, every AAA projectile and shrapnel fragment affects hostile and friendly aircraft identically.
- **Backward-compatible schema & file sizes:** Optional ballistic fields (`caliberMm`, `shellMassKg`, `explosiveMassKg`, `g1FormFactor`, `fuzeKind`, `minFuzeSec`, `maxFuzeSec`, `fuzeScatterSec`, `selfDestructSec`, `tracerBurnSec`, `vtAvailableFrom`, `vtAllowedZones`) in `aaa_catalog.json` carry calibrated defaults when absent; all new C# files stay `<= 1,200` lines (`tools/check_file_sizes.py`); code/JSON are MIT ([ADR-0015](../adr/0015-open-code-protected-assets.md)).

## Design

Full derivations and calibrated 16-weapon firing tables live in [`../research/ww2-aaa-fire-control-and-ballistics.md`](../research/ww2-aaa-fire-control-and-ballistics.md) §2.1, §2.6 & §3.1.

1. **ISA Atmosphere + G1 Mach-Drag 3-DOF Ballistic Kernel (`src/IronSkies.FlightModel/Combat/AaaBallisticsTable.cs`):**
   - Implement a zero-alloc `13`-knot G1 drag curve $C_{D,\text{G1}}(M)$ (`M = 0.0..3.0`) paired with ISA troposphere/stratosphere density $\rho(z)$ and sound speed $a(z)$, plus altitude wind-shear model $\mathbf{w}(z)$ (rotating/amplifying surface wind smoothly up to `6 km`).
   - At catalog initialization (`< 3 ms` total, one-time), precompute a compact `2D` firing table per gun (`36` elevations × `48` time samples) mapping $(\phi, t) \mapsto (r_h, \Delta z, v_{\text{rem}})$ via RK2 integration (`dt = 0.05 s`).
   - Implement `AaaBallisticsTable.SolveBallisticIntercept(gunPos, targetPos, windSurface, out azRad, out elRad, out tofSec, out terminalSpeedMs)`: `O(1)` bilinear inverse lookup followed by `3` damped wind-shift / shooting corrections converging intercept error to **`< 1.5 m`** across the entire physical envelope — returning `false` automatically if target altitude/slant exceeds ceiling, `maxFuzeSec`, or falls below `minFuzeSec`.
2. **Physical Zero-Alloc `AaaProjectilePool` (`src/IronSkies.FlightModel/Combat/AaaProjectilePool.cs`):**
   - Fixed preallocated struct ring (`MaxProjectiles = 1,024`) storing `Active`, `SiteId`, `UnitIndex`, `WeaponSpecIndex`, `Kind` (`HeavyTimed`, `HeavyVt`, `LightImpact`, `LightSelfDestruct`), `Position`, `Velocity`, `AgeSec`, `FuzeTimeSec`, `SelfDestructSec`, `TracerBurnSec`, `CaliberMm`, `ShellMassKg`, `ExplosiveMassKg`, `FormFactor`, `VtArmed`, `VtWillFunction`, `Seed`.
   - Each tick (`dt` up to `0.05 s`), integrate every active shell via RK2 with $\mathbf{a} = \mathbf{g} - \frac{\rho(z)\, i\, C_{D,\text{G1}}(M)\, A}{2 m} \|\mathbf{v}_{\text{rel}}\| \mathbf{v}_{\text{rel}}$.
   - **Collision & Detonation Checks (in exact physical order):**
     1. **Terrain / structure hit:** Terminate shell if `Position.Z <= terrainHeight` (or `IAaaTerrainLosQuery` segment blocked), emitting ground impact event on HE rounds.
     2. **Direct aircraft OBB hit (all calibers, critical for light/medium AA):** Perform broad-phase sphere check (`r_aircraft + segLen`) followed by swept-segment 32-part `AirframeHitboxLayout` OBB intersection via `BallisticHitResolver` (falling back to accurate aircraft bounding-box dimensions if target lacks an OBB layout, never a `14 m` sphere!).
     3. **VT Proximity Trigger (Allied date/theatre gated only):** When `Kind == HeavyVt && AgeSec >= minFuzeSec && VtWillFunction && aglM >= 150.0`, test point-of-closest-approach (PCA) along `[prevPos, pos]` against every aircraft within `vtTriggerRadiusM` (`16.0 m` for `90 mm / 3.7-in`, `18.0 m` for `4-in / 5-in`). Trigger at PCA; emit `AirburstDetonation` and stochastic shrapnel.
     4. **Clockwork Timed Fuze Detonation:** When `AgeSec >= FuzeTimeSec` (pre-sampled at spawn as `clamp(setFuzeSec + Normal(0, fuzeScatterSec), minFuzeSec, maxFuzeSec)`), interpolate exact burst position at `FuzeTimeSec`, emit `AirburstDetonation` **at detonation time** (fixing the `t = 0` burst bug!), and resolve shrapnel.
     5. ***Zerleger* Self-Destruct (`20/37/40 mm` HE-T):** When `SelfDestructSec > 0 && AgeSec >= SelfDestructSec`, detonate as a small `LightSelfDestruct` puff (`2–4 m` visual puff, minor shrapnel only within `<= 6 m`).
3. **Stochastic $1/r^2$ Fragmentation & OBB Blast Handoff (`src/IronSkies.FlightModel/Combat/AaaFragmentationModel.cs`):**
   - Compute expected penetrating fragment hits for each aircraft within `maxFragRadiusM` (`95 m` for `85–94 mm`, `115 m` for `105 mm`, `130 m` for `128 mm`):
     $$\lambda = N_{\text{eff}} \cdot \frac{A_{\text{proj}}}{4\pi r^2} \cdot e^{-r / L_{\text{frag}}} \cdot f_{\text{aspect}}(\theta_{\text{shell}})$$
     where $f_{\text{aspect}}$ models the equatorial fragment belt (`1.35×` abeam shell axis, `0.45×` dead ahead/behind), $A_{\text{proj}}$ comes from the target's wingspan/length (`AaaAircraftTarget`), and $N_{\text{eff}} \propto m_{\text{shell}}^{0.85}$.
   - Sample exact fragment hit count $K \sim \text{Poisson}(\lambda)$ with `DeterministicRandom` (capped `<= 24` rays per burst/aircraft) and compute physically scaled Hopkinson–Cranz blast turbulence impulse (`<= 5.0 m/s` at `10 m`, `<= 0.5 m/s` at `40 m`).
   - Emit structured `AaaAirframeDamageEvent` / `AaaFragmentRay` outputs feeding directly into `BallisticHitResolver.ApplyBlastShrapnel` ([Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)), so `r <= 10–12 m` is devastating, `12–35 m` causes realistic stochastic part/fluid/cable hits, and `40–95 m` delivers sparse lucky splinters instead of guaranteed damage.
4. **VT Fuze `MissionDate` & Theatre Gate (`AaaFuzePolicy.cs`):**
   - Pure deterministic helper returning `VtFuzeAllowed(AaaEquipmentSpec, MissionDate, AaaSiteZoneKind)`: `false` for all Axis units, `true` for Allied naval mounts (`>= 1943-01-01`), Allied coastal V-1 zones (`>= 1944-07-15`), and Allied ETO land batteries (`>= 1944-12-19`).

## Plan

1. [x] Extend `AaaEquipmentSpec` / `AaaCatalog` and `game/assets/combat/aaa_catalog.json` with backward-compatible ballistic/fuze/shell-mass/G1 fields for all existing `23` equipment entries (calibrated to [research §2.1](../research/ww2-aaa-fire-control-and-ballistics.md)).
2. [x] Implement `AaaBallisticsTable.cs` (ISA $\rho(z)/a(z)$, 13-knot G1 $C_D(M)$, startup RK2 firing-table builder, and wind-compensated inverse solver) + firing-table calibration unit tests against published WW2 ceilings and NavWeaps/TM tables.
3. [x] Implement `AaaProjectilePool.cs` and `AaaFuzePolicy.cs` (3-DOF RK2 shell integration, terrain termination, swept-segment OBB direct hits, clockwork fuze scatter, date/theatre-gated Allied VT proximity trigger, and *Zerleger* self-destruct) + `0 B/tick` allocation tests.
4. [x] Implement `AaaFragmentationModel.cs` (equatorial $1/r^2$ Poisson fragment sampler + Hopkinson–Cranz blast impulse) and wire heavy detonations + light direct OBB hits into `AaaBatteryModel` (retiring `PendingBurst`, `t = 0` premature `HeavyAirburst`, and the `14 m` hitscan sphere).
5. [x] Update `AaaBatteryTests.cs` and add `AaaBallisticsAndFuzeTests.cs` verifying firing-table accuracy, `t = t_burst` event timing, OBB direct-hit dodging during flight time, VT `MissionDate` gates, Poisson $1/r^2$ falloff, determinism, and `0 B/tick`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Aaa"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Quantitative pass thresholds:
- **Firing-table parity:** `flak-88-36` `85°` ceiling `10,490 ± 300 m`, `30 s` altitude `9,884 ± 250 m`, `6 km @ 60°` `15.4 ± 0.8 s`; `flak-128-40` ceiling `14,666 ± 400 m`; `oerlikon-20mm` slant ToF at `914 / 1,372 / 1,830 m` within `±5%` of NavWeaps (`1.71 / 3.16 / 5.01 s`); solver intercept error `< 1.5 m` across valid envelope.
- **No premature bursts / no hitscan:** Heavy `AirburstDetonation` emits at `t == FuzeTimeSec ± dt`, never at `t == 0`; a `20 mm` round aimed at a fighter that banks `25 m` laterally during the `1.6 s` flight time registers **`0` hits** (`14 m` hitscan sphere gone).
- **VT gate & shrapnel falloff:** Axis guns never spawn VT shells; Allied ETO land `90 mm` uses mechanical time fuze on `1944-06-15` and VT fuze on `1944-12-22`; `1,000`-trial Monte Carlo burst test at `88 mm` yields `>= 90%` hit probability at `10 m`, `35–65%` at `30 m`, and `< 10%` at `75 m` for a single-engine fighter.
- **Determinism & performance:** Bit-identical replay across dual runs, `AllocationProbe.MinAllocatedBytes == 0`, and `1,024` active projectiles step in `<= 0.25 ms/tick`.

## Risks and decisions

- **Architecture ([ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md)):** Table-backed 3-DOF RK2 shooting replaces constant-drag clamping while avoiding expensive runtime root-finding per gun per tick.
- **OBB dependency on Spec 0160:** Until [Spec 0160](0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md) lands `BallisticHitResolver.ApplyBlastShrapnel`, `AaaFragmentationModel` routes fragment rays through existing `BallisticHitResolver` OBB ray tests (or aircraft bounding dimensions in unit tests without OBB layouts) and seamlessly upgrades to full Spec 0160 blast/fire coupling once merged.
- **Legacy test compatibility:** Update `AaaBatteryTests.cs` assertions that previously pinned the artificial `[8.0, 18.0] s` clamp and `90 m` guaranteed scalar damage to reflect physical firing tables and stochastic fragmentation.

## Remaining work

- None — all acceptance checks pass; follow-on fire-control director/turret kinematics continue in [Spec 0162](0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md).

## Changelog

- 2026-12-30 — implemented — Landed ISA+G1 firing tables (`AaaBallisticsTable.cs`), hot/cold 1,024-shell 3-DOF RK2 `AaaProjectilePool.cs` (`<= 0.25 ms/tick`, `0 B/tick`), Allied date/theatre-gated `AaaFuzePolicy.cs`, stochastic $1/r^2$ `AaaFragmentationModel.cs` + `BallisticHitResolver.ApplyDiscreteFragments`, detonation-time `HeavyAirburst`, and `AaaBallisticsAndFuzeTests.cs`.
- 2026-12-30 — initial draft — Spec 0161 created under accepted [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md).
