# 0012 — Flight-model realism pass

**Status:** done
**Updated:** 2026-12-10
**Area:** flight-model

## Goal

Close the gap between the flight model described in
[`../architecture/flight-model.md`](../architecture/flight-model.md) and what the
simulator actually computes, so the model reads as *real* to a pilot: wind and
turbulence, adverse yaw and propeller gyroscopics, fuel-dependent inertia, propwash and
ground effect, and weapon reaction forces. The target is a believable study-level feel,
**not** a CFD/Navier–Stokes solve. "Done" means each effect below is implemented in the
engine-free core, covered by a deterministic unit test, and reflected in the
architecture doc — without regressing the validated takeoff/level numbers or the
zero-allocation contract.

## Current state

The 6-DOF core is sound: `src/IronSkies.FlightModel/Dynamics/AircraftSimulator.cs`
integrates the body-frame equations at a fixed step with the `ω×Iω` inertia coupling,
`Aero/AeroModel.cs` builds the coefficients, `Atmosphere/Isa.cs` is a full ISA
0–20 km, and `Propulsion/EngineModel.cs` is stateful (RPM lag, manifold, boost, heat).

The requested effects and their current opt-in paths:

| Effect | State in code |
| --- | --- |
| Wind + turbulence | Mean wind and an optional seeded Dryden velocity field drive air-relative velocity. |
| Adverse yaw | Opt-in `CnAileron` yaw moment. |
| Roll from rudder | Opt-in `ClRudder` roll moment. |
| Propeller gyroscopics | Opt-in propeller angular momentum and steady reaction torque. |
| Fuel-dependent inertia | Optional `fuelTanks` move CoG and update the full tensor; the legacy path keeps constant inertia. |
| Propwash / slipstream | **Implemented (opt-in).** Lift/drag use `q̄ + PropwashLiftFactor·T/S` over the wing (step 5); the slipstream also raises the elevator/rudder dynamic pressure via `PropwashTailFactor` (remaining work 4). |
| Ground effect | **Implemented (opt-in).** `AeroModel` scales the induced drag by McCormick's φ and scales the lift-curve slope by the φ-reduced induced-angle ratio (proportional to the wing's own C_L, so zero at the zero-lift alpha and sign-correct at negative alpha); default `GroundEffectStrength` 0 leaves it off (remaining work 2). |
| Weapon reaction force | Opt-in projectile and gas recoil impulse at each simulated muzzle. |
| Buffet / wing-drop | **Implemented (opt-in).** Above the stall a deterministic buffet (a pitch/roll moment oscillation, a sum of incommensurate sinusoids of the simulation time) and an asymmetric wing drop (a steady roll moment, sign from the sideslip β) are added, bounded and vanishing below the stall (step 6 goal 3); default `BuffetStrength`/`WingDropStrength` 0 leaves it off. |
| Mach / compressibility | **Implemented (opt-in).** `AeroTable` has an optional 2-D (alpha × Mach) dimension with bilinear lookup (step 6, goal 1); the opt-in compressibility model — wave drag (Korn/Lock fourth-power `ΔC_D = K·(M − M_cr)⁴`), lift-slope loss and Mach tuck above the critical Mach `M_cr` — is implemented (goal 2). The fourth-power law is an onset model; the drag-divergence Mach `M_dd = M_cr + 0.108` is derived, not an input. |

## Requirements and constraints

- **Determinism is a contract.** No `System.Math` transcendentals, no `float`, no FMA,
  no parallelism in the step. Use `DeterministicMath` and the seeded
  `DeterministicRandom`. See [`../../AGENTS.md`](../../AGENTS.md).
- **Zero heap allocations in `AircraftSimulator.Step`.** `AllocationTests` enforces it.
- **New coefficients default to a value that leaves existing behaviour unchanged**
  (0 for the new aero/control terms) so the validated takeoff and level-flight numbers
  do not move until an aircraft data set opts in. Data, not code, turns effects on.
- **Engine-free.** Everything lands in `src/IronSkies.FlightModel`; no Godot types.
- **One logical change per commit**, each with a test and a doc touch.

## Plan

1. [x] **Wind + turbulence field.** Added mean wind and seeded gusts to
   `AircraftSimulator`; α, β, `q̄`, Mach and thrust use air-relative velocity.
   Remaining work 5 replaced the initial Gauss–Markov model with Dryden.
   Default intensity 0 leaves behaviour identical.
2. [x] **Adverse yaw + roll-from-rudder + propeller gyroscopics.** Added `CnAileronPerRad`
   and `ClRudderPerRad` (default 0) and a per-engine `PropellerInertiaKgM2` (default 0)
   whose `ω×L` precession moment is summed into the body moment.
3. [x] **Fuel-dependent inertia — reverted.** A mass-ratio scale was tried and removed:
   it is physically wrong (fuel sits near the CoG, so the real change is single-digit
   percent, not ~25 %). The correct per-tank mass/CoG model is deferred with the CoG
   work (see remaining work).
4. [x] **Weapon reaction force.** Each shot applies the recoil impulse (projectile
   momentum) to the firing aircraft at the muzzle offset, via `WeaponSystem.Recoil`.
5. [x] **Propwash.** Added an optional propwash dynamic-pressure term over the wing
   (`PropwashLiftFactor`, default 0). Ground effect is deferred (needs an `AeroModel`
   change) — see remaining work.
6. [x] **Buffet + 2-D aero table (Mach).** **Done (goals 1–3).** `AeroTable`
   has an optional 2-D (alpha × Mach) dimension: a `mach` column in `aero.csv`
   (rectangular grid, validated) and bilinear (alpha, Mach) lookup; a 1-D table is
   bit-for-bit unchanged and ignores Mach (goal 1). The opt-in compressibility model for
   aircraft without a 2-D table is in: wave drag `ΔC_D = WaveDragFactor·(M − M_cr)⁴` above
   the critical Mach (Korn/Lock fourth-power, default K = 20; the fourth-power law is an
   *onset* model — the drag-divergence Mach `M_dd = M_cr + (0.1/(4K))^(1/3) ≈ M_cr + 0.108`
   is derived, not an input), a lift-slope loss and a nose-down Mach tuck `ΔC_m =
   −MachTuckFactor·(M − M_cr)` above `M_cr` (goal 2). Deterministic buffet (a pitch/roll
   moment oscillation, a sum of incommensurate sinusoids of the simulation time) and an
   asymmetric wing drop (a steady roll moment, sign from the sideslip β) appear above the
   stall, bounded and vanishing below it (goal 3); the buffet envelope is exposed as
   `FlightTelemetry.BuffetIntensity`.
7. [x] **Weather presets that drive the wind/turbulence field (SP + authoritative MP).**
   `game/assets/weather/presets.json` (loader + validation in the engine-free core,
   `Atmosphere/Weather.cs`): `calm` (default — zero wind/turbulence, byte-identical),
   `breezy`, `gusty`, `stormy`. Each preset has a 10 m surface wind (speed + meteorological
   *from* direction), a Hellmann power-law shear `V = V₁₀·(h/10)^α` (α ≈ 1/7 over open
   terrain) up to a gradient height, and an exponential turbulence profile (surface value
   decaying to a free-air floor). The game layer samples the preset each tick and sets
   `WindVelocityEnu`/`TurbulenceIntensity` on every aircraft (player, wingmen, bandits,
   bombers, formation members); `--weather <preset>` (default `calm`) plus optional
   `--wind <kmh>@<deg>` / `--turbulence <0..1>` overrides. In multiplayer the server owns
   the preset and a per-session turbulence seed and sends them in a new reliable
   `TypeWeather` message after the welcome; the client's predicted aircraft uses the same
   preset and the same per-aircraft seed (`WeatherSeed.DeriveAircraftSeed`), so prediction
   does not drift (proven by a bit-identical prediction test and a different-seed negative
   test). **Rework:** the shear/turbulence evaluation uses deterministic
   `DeterministicMath.Pow`/`Exp`/`Log` (no `System.Math` transcendentals, no FMA), so a
   Linux server and a Windows client agree bit-for-bit; the wind is sampled at AGL
   (`MSL − IGroundSurface.HeightAt`, the same `AirfieldSurface` source on both sides).
8. [x] **Scripted take-off pilot.** `Control/TakeoffPilot.cs` is the shared
   engine-free pilot for `--takeoff-test` and aircraft-validation tests: a four-second
   throttle advance, heading hold with rudder, wings-level with aileron, tail-up before
   rotation for tail-draggers, and the existing rate-limited tricycle attitude loop.
   The published `takeoff` object is loaded into `AircraftDefinition`. Every measured
   aircraft still reaches 15 m AGL.

## Acceptance and verification

```bash
dotnet test                 # all green, new tests included, count only grows
dotnet build game/IronSkies.Game.csproj
# determinism + allocation are covered by the existing suite; the new terms default off
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 615 m Spitfire
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
```

Each step adds at least one focused test (e.g. wind produces a lateral drift and a
nonzero β; adverse yaw produces a yaw moment opposite the roll; gyroscopic precession
appears with a spinning prop; recoil reduces forward speed while firing). The
`Simulation_IsBitForBitDeterministic` and `Step_DoesNotAllocate` tests must stay green.

## Risks and decisions

- **Doc drift is the main risk.** The architecture doc already claims wind, propwash,
  ground effect and inertia recompute. This spec makes them real; the doc is corrected in
  the same commit that lands each effect (or the claim is softened if deferred).
- **Defaults preserve the validated numbers.** New control derivatives default to 0 and
  the new field is opt-in, so the 832 m takeoff and level-flight tolerances are not
  perturbed by the model change itself. Turning an effect on for a type is a data change
  with its own validation number.
- **Gust model.** Three translational Dryden filters replace the equal-axis
  Gauss–Markov gust. They model a time series along the flight path, not a shared
  spatial field or the separate MIL-F-8785C angular gust gradients.
- **CoG travel uses a fixed airframe datum.** Tank point masses change the mass
  centre and full symmetric tensor about it. The initial fuel load anchors the
  published diagonal tensor and makes the initial CoG coincide with the existing
  datum. Gear, weapons, visuals and net/replay poses retain that datum.

## Remaining work

1. ~~Step 6: 2-D `AeroTable` (Mach) + buffet/wing-drop — needs a data-format change.~~
   **Done** (goals 1–3 + full-roster data pass): the optional 2-D (alpha × Mach) table, the
   opt-in compressibility model (wave drag / lift-slope loss / Mach tuck) and the
   deterministic buffet + wing drop are implemented and tested, and all **26** flyable
   aircraft now define calibrated `CriticalMach` / `MachTuckFactor` / `BuffetStrength` /
   `WingDropStrength` parameters (with Lock's `WaveDragFactor = 20.0` default properly
   applied when omitted in JSON). Optional 2-D `aero.csv` wind-tunnel grids remain open
   for any future type that acquires measured transonic tables.
2. ~~Ground effect (Prandtl/Hoerner induced-drag and `C_L` modifier)~~ — **done**
   (remaining work 2): `AeroModel` scales the induced drag by McCormick's
   φ = (16 h/b)² / (1 + (16 h/b)²) and scales the **lift-curve slope** by the
   φ-reduced induced-angle ratio, so the ground-effect C_L is the wing's own (attached)
   C_L times `1 + strength · (a_ge/a_free − 1) · smoothstep(1 − h/b)` (a_ge/a_free is
   the 3-D lift-slope ratio with the effective AR raised to AR/φ; ≈ +10–11 % at
   h/b ≈ 0.1 for AR ≈ 5.6, e ≈ 0.8). Because the factor multiplies the wing's own
   C_L, the increment is **zero at the zero-lift alpha, sign-correct at negative alpha,
   and vanishes in the stalled region** (it is not an additive constant). Opt-in via
   `GroundEffectStrength` (default 0, byte-identical). Measured C_L / C_D (strength 1,
   default AR 5.58, e 0.8, C_Lα 5.0):

   | alpha | h/b | C_L | C_D |
   | --- | --- | --- | --- |
   | 0.0 | 0.1 | 0.166243 | 0.022155 |
   | 0.0 | 0.5 | 0.150414 | 0.022581 |
   | 0.0 | 1.0 | 0.150000 | 0.022600 |
   | 0.0 | 2.0 | 0.150000 | 0.022604 |
   | 0.0 | free | 0.150000 | 0.022606 |
   | 0.1 | 0.1 | 0.720385 | 0.042683 |
   | 0.1 | 0.5 | 0.651794 | 0.050689 |
   | 0.1 | 1.0 | 0.650000 | 0.051036 |
   | 0.1 | 2.0 | 0.650000 | 0.051124 |
   | 0.1 | free | 0.650000 | 0.051153 |

   The C_L ratio at h/b = 0.1 is 1.108 at **both** alpha 0 and 0.1 (the factor is
   multiplicative, independent of alpha); C_D falls monotonically toward the free-air
   value and never rises above it.
3. **Centre of gravity + fuel/inertia:** per-tank mass and arm, moving CoG and the
   resulting inertia change. This is where the reverted step 3 belongs — a mass-ratio
   inertia scale is wrong; the real effect needs the tank geometry. Engine support
   is in; the tier-A fighter tank layouts and their evidence are tracked below.
4. ~~**Propwash on the tail:** the slipstream must also raise elevator and rudder
   authority (it matters most at low speed on the takeoff roll), not just wing lift.~~
   **Done** (remaining work 4): `PropwashTailFactor` (default 0) adds
   `factor · Σ(T_i / discArea_i)` to the dynamic pressure of the elevator and rudder
   control moments only, summed over the engines whose slipstream reaches the tail (on the
   centreline, |y| ≤ one propeller radius).
5. **Done:** deterministic three-component Dryden turbulence. The
   [MIL-F-8785C](https://mil-spec.tpub.com/MIL-F/MIL-F-8785C/index.htm) and
   [NASA NTRS 20190000875](https://ntrs.nasa.gov/citations/20190000875) spectra
   give one longitudinal pole and a double pole plus zero on each transverse axis.
   Bilinear discretization uses `dt = 1/240 s` in game with seeded unit Gaussian
   white noise. Below 1,000 ft AGL, use the specification's anisotropic scale
   lengths and horizontal-to-vertical RMS ratio; above 2,000 ft use 1,750 ft
   and approximate figure 7 RMS curves. Interpolate parameters between the endpoints
   to retain filter history in the gap. Intensity 1/3, 2/3 and 1 correspond to
   15/30/45 kt reference winds at 20 ft and the 10^-2/10^-3/10^-5 free-air
   exceedance curves; weather can vary continuously between levels. Zero skips the
   filter. The fixed-seed PSD test uses 256 Hann windows and fits all three axes
   at five frequencies to within 23% at 240 Hz.
6. Fixed-gun recoil fills the missing mass/gas inputs on the documented types. The
   low-speed pass uses the initial estimates below; measured per-mount and per-type
   calibration is still open.

## Step 6 data pass — original suggested values

The model is in; turning it on per type is a data change with its own validation number.
Original starting points (see the calibration evidence below). The wave
drag, lift-slope loss and Mach tuck all onset at the **critical Mach** `M_cr` (the
fourth-power law is an onset model; the drag-divergence Mach `M_dd = M_cr + 0.108` is
derived, not an input). The `CriticalMach` column is the onset for all three compressibility
terms.

| Aircraft | `CriticalMach` | `MachTuckFactor` | `BuffetStrength` | `WingDropStrength` | Basis |
| --- | --- | --- | --- | --- | --- |
| P-47D-25 | 0.70 | 0.35 | 0.05 | 0.15 | thick high-lift wing; documented dive compressibility (NACA ACR/WR P-47 series, public domain); strong buffet near the 0.7–0.8 dive |
| P-51D-25 | 0.76 | 0.25 | 0.04 | 0.12 | laminar-flow wing, higher M_cr (NACA 45 series); mild tuck |
| Spitfire LF Mk IX | 0.74 | 0.30 | 0.04 | 0.12 | thin elliptical wing; late-war Griffon/Spitfire dive reports |
| Fw 190 A-8 | 0.72 | 0.40 | 0.06 | 0.18 | stubby high-lift wing, strong buffet and a pronounced wing drop (A. A. 1011 reports) |
| Typhoon Mk Ib | 0.68 | 0.45 | 0.07 | 0.20 | thick wing, early buffeting and a heavy wing drop at the stall |
| B-17G / B-26B / C-47 (bomber) | 0.66 | 0.30 | 0.03 | 0.08 | high-drag thick sections; mild tuck, gentle buffet (no 2-D table yet) |
| Ju 88 A-4 | 0.68 | 0.35 | 0.05 | 0.15 | thick wing, dive-brake compressibility |

The `WaveDragFactor` default (20, Lock's constant) is a reasonable start for all; refine
per type against measured wave-drag rise. A 2-D `aero.csv` (goal 1) supersedes the
compressibility model for any type that gets wind-tunnel data (the model is skipped when a
2-D table is present). Buffet/wing-drop values are feel targets, to be checked in the
gallery/stall tests, not published data.

**C_D vs Mach example (P-47-like, M_cr = 0.70, K = 20, C_D0 = 0.021):** the wave-drag
increment `ΔC_D = 20·(M − 0.70)⁴` is zero at/below M = 0.70 and rises to 0.000125 at
M = 0.75, 0.00082 at M = 0.78, 0.0020 at M = 0.80, 0.0041 at M = 0.82 and 0.0101 at
M = 0.85. The drag-divergence Mach (where `dC_D/dM = 0.1`) is `M_dd ≈ 0.81`; the
fourth-power law is an onset model valid to about `M_dd + 0.05–0.1` (≈ 0.86–0.91), beyond
which a 2-D table is needed for the steeper rise.

### Data-pass evidence

Tank stations are relative to the loaded CoG, in FRD metres. Capacities come from
manual volumes; stations are engineering estimates unless noted. Fixed payload
preserves spawn weight without treating gross-minus-empty as burnable fuel.

| Aircraft | Fuel / fixed payload (kg) | Capacity, station and feed evidence |
| --- | --- | --- |
| Spitfire LF IX | 277.6 / 534.4 | [AP 1565J §4](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf): upper 48 feeds lower 37 imp gal. [A&AEE AB197 §§2–5](https://www.wwiiaircraftperformance.com/org/spitcom/mk9/spitmkIX_Weights_and_Loading.html): 612 lb at 13 in aft of datum, loaded CoG 4.4 in aft, combined X = −0.2184 m (Mk IX proxy). Split Z estimated. |
| Bf 109 G-6 | 296 / 104 | [Operating instructions, June 1943](https://www.wwiiaircraftperformance.org/me109/BF109_G-2-4-6_Bedienungsvorschrift_June43.pdf): single 400 L tank below/behind the seat; use 0.74 kg/L. |
| Fw 190 A-8 | 478 / 432 | [A-5/A-6 handbook, p. 9](https://archive.org/download/flugzeuchhandbucher/Fw%20190%20A-5%2C%20A-6%20%283%29_djvu.txt) and [A-8 Baubeschreibung 284](https://www.wwiiaircraftperformance.org/fw190/td284.pdf): 232 L forward, 292 L aft, optional 115 L aft auxiliary. Auxiliary/upper aft/front/remaining aft is a provisional transfer approximation; primary selector schedule not verified. |
| P-51D-25 | 408 / 0 | [AN 01-60JE-1, fig. 12 and fuel management](https://archive.org/details/01-60-jf-1-foi-p-51-h): 92 US gal per wing, 85 US gal aft; launch on left main, use aft down to 25 US gal, alternate mains, then use aft reserve. Spawn approximates 40 gal aft (the separate aerobatics limit) and 55 gal per wing; symmetric main draw omits the brief left-main launch segment. Draining 15 gal aft moves modeled CoG forward about 16 mm, not a certified CoG limit. |
| P-47D-25 | 1007 / 580 | [AAF 51-127-3, fuel system and management](https://raw.githubusercontent.com/RavenSystem/il2_specs/refs/heads/main/real_manuals/p47d28.Pilot_Training_Manual.eng.pdf): 270 US gal main from D-25 and 100 US gal aux; use main first to allow vapor return, then aux. The model uses a 25-gal allowance, omitting recurrent selection. [NACA D-30 tests](https://ntrs.nasa.gov/citations/20090022749) support the aft influence of auxiliary fill. |

Tuck, stall buffet and wing-drop entries are simulator gains, not measured derivatives.
Stall buffet is distinct from vibration observed in a high-speed dive.

| Aircraft | Critical Mach / tuck / buffet / wing drop | Basis |
| --- | --- | --- |
| Spitfire LF IX | 0.70 / 0.15 / 0.05 / 0.15 | [ARC R&M 2535](https://wwiiaircraftperformance.org/2535.pdf): drag rise near 0.70, no significant trim/stability change through 0.775; AP 1565J for stall. |
| Bf 109 G-6 | 0.70 / 0.35 / 0.04 / 0.12 | [Flugbericht M44/33](https://www.wwiiaircraftperformance.org/me109/Flugbericht_M_44_33.pdf) and operating instructions are qualitative; onset is an estimate. |
| Fw 190 A-8 | 0.72 / 0.40 / 0.06 / 0.18 | [Dive report](https://www.wwiiaircraftperformance.org/fw190/fw190-0022-dive.html) records nose heaviness; [stability tests](https://www.wwiiaircraftperformance.org/fw190/fw190a8-733705-2-german.html) document handling. Dive limit is not onset. |
| P-51D-25 | 0.74 / 0.25 / 0.04 / 0.12 | [Wright Field dives](https://www.wwiiaircraftperformance.com/org/p-51/mustangIV-divetest.html): compressibility vibration at 0.76 distinct from earlier porpoising; [NACA P-51B](https://ntrs.nasa.gov/citations/19930092458) is a drag proxy; AN 01-60JE-1 for stall. |
| P-47D-25 | 0.68 / 0.35 / 0.05 / 0.12 | [NACA ACR L6B21](https://ntrs.nasa.gov/citations/19930092751): first local shock at M0.68 in a low-lift condition; D-30 tests for stall warning. |
| Me 262 A-1a | 0.78 / 0.28 / 0.05 / 0.14 | 18.5° swept outer panels, thin NACA 00011/00009 section (RAE TN Aero 2355, Messerschmitt Rechlin dive reports): delays shock onset past 6 km level speed (M 0.764) to M_dd ≈ 0.89; pronounced nose-down tuck above M 0.80–0.83. |
| Ar 234 B-2 | 0.75 / 0.30 / 0.04 / 0.11 | Straight-tapered thin shoulder wing (~12%→9%, unswept; RAE TN Aero 2355 comparison): higher M_cr than thick piston fighters, lower than swept Me 262; moderate tuck, gentle straight-wing stall. |
| Spitfire F Mk XIVe | 0.72 / 0.14 / 0.05 / 0.14 | Thin NACA 2213/2209.4 elliptical wing with stiffened Griffon tailplane/fin; RAE high-Mach dive trials (ARC R&M 2535 / Spitfire XI & XIV dives to M 0.89–0.92) recorded benign trim change and high dive-Mach tolerance. |
| Tempest V | 0.74 / 0.22 / 0.04 / 0.12 | Thin Hawker H.14/14/37.5→H.14/10/37.5 aft-max-thickness laminar-like wing (A&AEE Boscombe Down JN.731 / AP 2458C), engineered to delay M_cr and cure the Typhoon's dive tuck. |
| Typhoon Mk Ib | 0.67 / 0.45 / 0.07 / 0.20 | Thick NACA 2219 root (19.5% t/c)→2213 tip (AP 1804A / RAE dive reports): early shock onset, heavy nose-down tuck/buffet in dives, pronounced stall buffet and wing drop. |
| P-38J-25-LO | 0.67 / 0.55 / 0.06 / 0.13 | Thick NACA 23016 root / 4412 tip + twin-boom pod junction; NACA WR L-253 / Lockheed dive tests documented sharp nose-down Mach tuck ("compressible wake" losing tail downwash) from ~M 0.67–0.68. |
| Bf 109 K-4 | 0.70 / 0.35 / 0.04 / 0.12 | Same NACA 2R1 (14.2%→11.35%) wing section and planform as Bf 109 G-6 (Flugbericht M44/33); leading-edge slats moderate stall wing drop. |
| Fw 190 D-9 | 0.72 / 0.38 / 0.06 / 0.17 | Same NACA 23015.3/23009 short-span wing as Fw 190 A-8 with lengthened fuselage/enlarged fin giving slightly improved high-speed longitudinal damping; crisp Fw 190 stall drop. |
| Mosquito FB Mk VI | 0.70 / 0.25 / 0.04 / 0.11 | Clean wooden RAF 34 modified wing tapering to ~9% tip (DH.98 Pilot's Notes): mild dive tuck and docile stall. |
| Bf 110 G-4/R6 | 0.67 / 0.30 / 0.05 / 0.13 | Thick twin-engine NACA 2R1 wing with FuG 220 SN-2 radar dipoles and flame dampers; conservative compressibility envelope. |
| A-20G-20-DO | 0.66 / 0.30 / 0.04 / 0.10 | Thick NACA 23018 root / 23010 tip (18% root, AR 8.1) attack bomber; moderate onset and docile stall. |
| Ju 88 A-4 | 0.67 / 0.35 / 0.05 / 0.14 | Thick Junkers dive-bomber wing (~16% root) with dive-brake compressibility onset near M 0.67. |
| B-26B | 0.66 / 0.30 / 0.04 / 0.12 | Fast, high-wing-loading medium bomber (NACA 2213/2209 / 0017-64 class); crisper stall wing drop at high wing loading. |
| B-25J | 0.65 / 0.28 / 0.04 / 0.09 | Thick NACA 23017 root / 4409R tip twin medium bomber; conservative M_cr and benign stall. |
| He 111 H-16 | 0.64 / 0.25 / 0.03 / 0.08 | Thick ~18% root elliptical bomber wing, low cruise/max Mach; conservative onset and gentle stall. |
| B-17G | 0.65 / 0.28 / 0.03 / 0.08 | Thick NACA 0018 root / 0010 tip (18% root, AR 7.57) heavy bomber with external turrets; conservative M_cr and mild stall warning. |
| B-24J | 0.64 / 0.30 / 0.04 / 0.10 | Thick 22% root Davis airfoil (AR 11.55); earlier critical Mach than thinner wings and slightly firmer high-AR stall break. |
| Lancaster B.I | 0.65 / 0.28 / 0.03 / 0.08 | Thick NACA 23018 root / 23012 tip heavy bomber wing (AR 8.02); conservative M_cr and gentle stall. |
| Halifax B.III | 0.64 / 0.28 / 0.03 / 0.08 | Thick RAF 34 modified heavy bomber wing (~18–20% root, AR 8.51); conservative M_cr and gentle stall. |
| C-47A | 0.63 / 0.25 / 0.03 / 0.07 | NACA 2215/2206 unpressurized transport with blunt nose/nacelles; conservative M_cr and very docile stall. |
| Ju 52/3m | 0.62 / 0.22 / 0.03 / 0.06 | Thick corrugated Junkers wing (~18–20% t/c) with fixed landing gear; lowest M_cr in roster and gentle low-speed stall. |

Fixed-gun ammunition references: [TM 9-1990, Small Arms Ammunition](https://archive.org/details/tm-9-1990-small-arms-ammunition-1942),
[TM 9-1901](https://archive.org/details/Tm9-1901) and the [War Office small-arms textbook](https://archive.org/details/textbooksmallarms1929).
Model mass/multiplier pairs are .50 M2 0.046 kg / 1.16 (A-20G, B-25J, P-38J),
Hispano 0.130 kg / 1.37 (P-38J, Mosquito, Tempest), and .303 Browning 0.0113 kg /
1.28 (Mosquito). Gas multipliers are simulation estimates, not measured mount forces.

[NACA Report 265](https://ntrs.nasa.gov/citations/19930091333) supports the direction
of ground effect but does not fit particular gains. A-20G, B-17G, B-25J, He 111 H-16
and Lancaster use an estimated `GroundEffectStrength=0.25`.
[NACA powered slipstream tests](https://ntrs.nasa.gov/citations/19930091767) support
the direction of tail authority changes, not the numerical disc couplings.
`PropwashTailFactor` estimates for the centreline fighters are 0.12 (Bf 109 G-6),
0.14 (Spitfire LF IX), and 0.16 (Fw 190 A-8, P-51D-25 and P-47D-25). The Bf 109
uses the smallest gain consistent with the limited elevator authority in M44/33.

Other types, Mach/alpha grids and exact fuel selector schedules remain follow-ups.

### Measured free-air envelope deltas

An engine-free sweep compared the `848d226` and working aircraft definitions
at their unchanged spawn weights. Each altitude uses a 12 s full-power engine
settle, ISA, clean configuration, a 1 km altitude grid from 0–10 km and a 0.25 m/s
speed grid. Climb and sustained turn are sea-level excess-power estimates; stall
uses the clean maximum-lift coefficient. This is a regression comparison, **not**
a claim of matched historical tolerances under the various test weights and ratings.
Each cell is both before and after at the displayed precision.

| Type | Max TAS (km/h) | Climb (m/s) | Turn (s) | Stall (km/h) | Takeoff to 15 m (m) |
| --- | ---: | ---: | ---: | ---: | ---: |
| a20g | 539.1 | 13.13 | 20.6 | 160.8 | 1181 |
| ar234-b2 | 688.5 | 11.88 | 26.7 | 194.3 | 1302 |
| b17g | 458.1 | 7.61 | 22.6 | 152.5 | 1174 → 1173 |
| b24j | 489.6 | 8.25 | 24.0 | 172.8 | 1147 |
| b25j | 442.8 | 7.89 | 31.2 | 199.1 | 1179 |
| b26b | 477.9 | 9.83 | 22.7 | 164.6 | 1177 |
| bf109-g6 | 672.3 | 23.09 | 13.8 | 165.4 | 728 → 712 |
| bf109-k4 | 711.9 | 22.42 | 22.1 | 170.1 | 753 |
| bf110-g4 | 541.8 | 14.88 | 23.9 | 175.2 | 669 |
| c47 | 364.5 | 9.28 | 14.4 | 112.5 | 695 |
| fw190-a8 | 641.7 | 17.65 | 25.4 | 184.9 | 812 → 809 |
| fw190-d9 | 677.7 | 18.16 | 24.5 | 182.1 | 724 |
| halifax-b3 | 456.3 | 12.30 | 20.0 | 159.8 | 652 |
| he111-h16 | 443.7 | 7.41 | 25.0 | 155.4 | 823 → 813 |
| ju52-3m | 289.8 | 8.98 | 12.7 | 104.7 | 438 |
| ju88-a4 | 478.8 | 12.98 | 17.1 | 162.0 | 929 |
| lancaster-b1 | 457.2 | 5.48 | 31.8 | 170.9 | 1183 → 1182 |
| me262-a1a | 800.1 | 15.31 | 27.3 | 205.9 | 983 |
| mosquito-fb6 | 649.8 | 19.96 | 20.7 | 194.2 | 738 |
| p38j | 674.1 | 16.62 | 22.2 | 187.1 | 1153 |
| p47d-25 | 696.6 | 15.91 | 27.9 | 174.4 | 1169 → 1163 |
| p51d-25 | 729.9 | 22.93 | 13.3 | 159.9 | 600 → 606 |
| spitfire-mk14 | 739.8 | 23.64 | 17.2 | 152.9 | 626 |
| spitfire-mk9 | 630.9 | 24.01 | 11.0 | 145.7 | 612 → 615 |
| tempest-v | 673.2 | 19.86 | 19.0 | 141.9 | 667 |
| typhoon-1b | 681.3 | 21.66 | 20.3 | 147.7 | 647 |

### Changed takeoff goldens

Measured with `python3 tools/check_takeoffs.py` (15 m AGL, isolated profile); the
explicit and default Spitfire runs agree. Ground effect changes wing lift/drag
near the surface. On the fighters, tail propwash changes the rotation and climb-out;
burned fuel changes moment arms and inertia as well. These are physical changes,
not tweaks to the pilot or liftoff criterion. Historical ground runs cannot be
compared directly with an obstacle-clearance distance; see the
[takeoff source audit](../research/takeoff-sources-2026-12.md) and type validation notes.

| Type | Distance m / tick / hash, old → new | Driver | Closer to cited data? |
| --- | --- | --- | --- |
| A-20G | 1181 / 8092 / `57D17D5E0895DC2B` → 1181 / 8089 / `D1505E73A845A565` | ground lift/drag | same rounded distance; audit found no primary distance |
| B-17G | 1174 / 9026 / `5F7F06436565B2C8` → 1173 / 9017 / `E2AB92865A06D878` | ground lift/drag | unknown; SAC 1,152 m is ground run at a heavier weight |
| B-25J | 1179 / 7786 / `D16E29FEA49A895F` → 1179 / 7779 / `8581FC890063D95F` | ground lift/drag | unchanged relative to 1,280 m Characteristics Summary anchor |
| Bf 109 G-6 | 728 / 5713 / `B470DA1E689D109F` → 712 / 5646 / `2AA844E26AF54052` | rotation authority and fuel mass properties | unknown; no matched primary obstacle run |
| Fw 190 A-8 | 812 / 5658 / `6BA142A66946809B` → 809 / 5649 / `567149359B1982A5` | rotation authority and fuel mass properties | unknown; no matched primary obstacle run |
| He 111 H-16 | 823 / 5981 / `6C3BDCFD23D2565E` → 813 / 5931 / `4F6314A6F11C3865` | ground lift/drag | toward secondary 500–800 m range; no matched primary run |
| Lancaster B.I | 1183 / 7584 / `BF06DEDCCC628BAB` → 1182 / 7577 / `F7B7308E795FD936` | ground lift/drag | 1 m farther from unmatched 1,420 m at 50 ft / mean weight |
| P-47D-25 | 1169 / 8068 / `70A87CAE539A105F` → 1163 / 8043 / `534B4B381A0396C6` | rotation authority and fuel mass properties | 6 m closer to tentative 410 m note; not a matched anchor |
| P-51D-25 | 600 / 4623 / `AE27AF53C150EA0C` → 606 / 4642 / `0881CD7DC56B73AC` | rotation authority and fuel mass properties | 6 m farther from [NA-46-130](https://www.wwiiaircraftperformance.org/mustang/p-51d-na-46-130.html), 524 m at 50 ft at a heavier test weight |
| Spitfire LF IX and default | 612 / 5136 / `CA807B7A96EA1777` → 615 / 5141 / `ADDD460CA5345386` | rotation authority and fuel mass properties | unknown; the audited Spitfire XIV is a different variant |

The gunner regression keeps an exact check. Restoring the legacy Bf 109 and B-17
data reproduced `6178/97` with player health `387.6`; two independent runs with
the new flight data returned `11548/224`, health `85.8`. The changed fighter
trajectory changes time in the defensive arcs; gunner definitions are unchanged.

**Full-roster compressibility & buffet pass (2026-12-08):** all 5 previously populated
fighters (`bf109-g6`, `fw190-a8`, `p47d-25`, `p51d-25`, `spitfire-mk9`) and `default`
(`615 m / 5141 / ADDD460CA5345386`) are unchanged. All compressibility terms (`CriticalMach`,
`WaveDragFactor`, `MachTuckFactor`) are strictly zero for `M <= 0.30`. Enabling
`BuffetStrength` / `WingDropStrength` on the remaining 21 types triggers a tiny perturbation
during the initial `0.5–5 m/s` gear-settle bounce on `CreateOnGround` (where vertical
bounce gives `|α| > α_stall`) and at rotation (`α = 15.2°–15.4° > 15.0°`) on `bf109-k4` and
`me262-a1a`: 18 of the 21 keep identical rounded distance and tick (hash only updated),
`bf109-k4` moves `753 / 5663 -> 752 / 5658`, `me262-a1a` moves `983 / 9208 -> 982 / 9206`,
and `ar234-b2` moves `1302 / 10842 -> 1302 / 10843` (`tests/data/takeoff_goldens.json` and
`tests/data/globe_takeoff_goldens.json` updated to match). Mission, formation, strike, and
gunner regressions are unchanged.

## Notes

- **Effects now on (data pass, 2026-12-03).** The 9 merged aircraft set the new
  coefficients (guns, propeller inertia/rotation, adverse yaw, roll-from-rudder,
  ground effect, propwash lift); the propwash-on-tail is left 0 (the fixed-elevator
  takeoff test over-rotates). The scripted pilot now holds torque/gyro for the
  Spitfire, Typhoon and Bf 109, so their real propeller rotation is enabled. Players
  will notice the recoil, propeller swing, propwash lift and ground effect. The model
  work was the enabler; the data pass is the payoff.
- **Scripted take-off pilot (2026-12-03).** The
  [Spitfire IX Pilot's Notes, AP 1565J, printed p. 22](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf)
  say to open to the take-off setting and warn of a left swing which rudder can check.
  The Typhoon I A/IB notes, AP 1804A, printed p. 18, are more explicit about throttle:
  with 30° flap a strong starboard swing requires the throttle to be "opened
  progressively as speed increases". The shared pilot therefore advances the throttle
  from half to full over four seconds instead of applying an open-loop full-throttle
  step. The controls are still a validator, not a tactical pilot. The simulator exposes
  only a common brake command, so it uses the model's steerable-wheel rudder below
  aerodynamic authority; there is no fictitious differential brake channel.

  Harness change, measured with
  `godot --headless --path game scenes/Main.tscn -- --takeoff-test --aircraft <id>`:

  | Aircraft | Before: run / lift-off speed / max bank / max heading error | Pilot: run / lift-off speed / max bank / max heading error |
  | --- | --- | --- |
  | Spitfire LF Mk IX | 634 m / 38.5 m/s / 1.93° / 0.80° | 613 m / 38.5 m/s / 1.93° / 0.81° |
  | P-51D-25 | 670 m / 36.0 m/s / 6.78° / 6.35° | 596 m / 36.0 m/s / 6.75° / 6.39° |
  | Bf 109 G-6 | 823 m / 37.3 m/s / 1.65° / 0.77° | 702 m / 37.3 m/s / 1.65° / 0.76° |
  | Fw 190 A-8 | 878 m / 36.0 m/s / 1.32° / 0.30° | 812 m / 36.0 m/s / 1.32° / 0.30° |
  | P-47D-25 | 1,164 m / 39.8 m/s / 6.07° / 6.03° | 1,157 m / 39.8 m/s / 6.71° / 10.40° |
  | Typhoon Mk Ib | 723 m / 36.0 m/s / 1.36° / 0.58° | 654 m / 36.0 m/s / 1.36° / 0.58° |
  | Ju 88 A-4 | 1,162 m / 41.4 m/s / 2.81° / 5.47° | 929 m / 41.4 m/s / 2.80° / 5.51° |
  | B-26B | 1,177 m / 62.0 m/s / 6.97° / 3.19° | 1,177 m / 62.0 m/s / 6.98° / 3.30° |
  | C-47 | 683 m / 39.1 m/s / 1.33° / 0.53° | 695 m / 40.2 m/s / 1.34° / 0.57° |
  | B-17G | 1,174 m / 58.3 m/s / 6.79° / 2.13° | 1,174 m / 58.3 m/s / 6.75° / 2.15° |
  | B-25J | 1,179 m / 56.5 m/s / 6.89° / 1.56° | 1,179 m / 62.2 m/s / 6.94° / 1.52° |
  | A-20G | 1,181 m / 59.6 m/s / 7.45° / 1.68° | 1,181 m / 59.6 m/s / 7.45° / 1.67° |
  | He 111 H-16 | 897 m / 52.0 m/s / 1.33° / 0.45° | 823 m / 50.2 m/s / 1.38° / 0.53° |
  | Lancaster B.I | 1,183 m / 60.9 m/s / 7.30° / 1.36° | 1,183 m / 60.9 m/s / 7.30° / 1.36° |

  The default Spitfire run is therefore **613 m**. The B-25J's stricter lift-off report
  is at 62.2 m/s (the first sustained gear-clearance event); its old 56.5 m/s event was
  a bounce below the 15 m acceptance point.
- **Torque/gyro restored (2026-12-03).** The Merlin Spitfire uses `cw` (Key.Aero's
  Merlin description, seen from the cockpit; AP 1565J records the left swing), the
  Sabre Typhoon uses `ccw` inferred from AP 1804A's starboard swing, and the DB 605
  Bf 109 uses `cw` (the captured Bf 109 trial explicitly states clockwise from the
  cockpit). Clockwise singles use the pilot's stronger, more damped rudder loop.
  Results to 15 m: Spitfire 612 m, lift 38.3 m/s, max bank 8.61°, max heading error
  5.88°; Typhoon 647 m, 36.0 m/s, 7.15°, 7.58°; Bf 109 728 m, 36.7 m/s, 11.28°,
  8.12°. The Bf 109 alone reduces estimated propeller inertia 18 → 9 kg·m²; torque
  remains on and all three meet the <15° bank / <10° heading gates. The final default
  Spitfire golden is **612 m**.
- **Multiplayer + turbulence.** The gust state is not in the network snapshot. Before
  turbulence is enabled in multiplayer the server must own it (or send the seed and
  params), otherwise client predictions will drift from the server.
- **Ground-roll prerequisite.** The Ju 88/Bf 109 rollovers were gear contact
  transients, not a reason to suppress engine torque. See
  [spec 0011](0011-aircraft-roster.md) and
  [the ground contact force budget](../architecture/flight-model.md#6-ground-contact).
  This worker branch predates the pending data-pass loader for single-engine `rotation`
  and `propellerInertiaKgM2`. Test those values in an isolated compatibility build;
  copying the JSON into the old loader silently leaves both effects off. The pending
  data sets `rotation: none` on the Spitfire and Typhoon, which disables both effects
  despite the inertia values. The Typhoon's 53 kg·m² also needs the pending branch's
  increased validation cap (100 rather than 50).
  All six passed the stricter climb gate with the pending data: Bf 109 846 m
  (`cw`, 18 kg·m²), Fw 190 1,138 m (`cw`, 21), P-47 1,187 m (`cw`, 37),
  P-51 703 m (`cw`, 27), Spitfire 686 m (`none`, 25) and Typhoon 880 m
  (`none`, 53). The last two reproduced the shipped-data state hashes.
  params), otherwise client predictions will drift from the server. **Addressed (step 7):**
  the server owns the preset and a per-session turbulence seed and sends both in a reliable
  `TypeWeather` message after the welcome; the client's predicted aircraft uses the same
  preset and the same per-aircraft seed, so the gust stream is identical (prediction test).
- **Flaky Ju 88 takeoff.** Resolved: the headless takeoff test is deterministic (fixed
  stepping and runway prewarm, merge `7318ac2`) and the Ju 88/Bf 109 rollovers were gear
  contact transients, fixed by the gear model on `fix/ground-contact-tunnel` (see the
  ground-roll note above).

## Changelog

- 2026-12-08 — M1 Merlin 66 supercharger stages & mixture leaning: added opt-in `mixtureLeaningEnabled` / `autoMixtureControl` (plus `BestPowerMixture`, `BestEconomyMixture`, `RichCutoutRatio`, `LeanCutoutRatio`) to `EngineDefinition`/`AircraftDefinition`/`AircraftLoader` and continuous altitude-aware `EngineModel.EvaluateMixture`, keeping `!MixtureLeaningEnabled` and sea-level takeoff/default mixtures (`σ >= 0.92`, `mixture >= 0.80`) exact `1.0` for golden bit-identity. Exposed `SuperchargerStageIndex`, `ActiveSuperchargerStage`, `SuperchargerMode` (with `Auto`/`Low`/`High` toggle), `MixturePowerFactor`, `MixtureFuelScale`, `IsAutoMixture`, `IsMixtureLeaningEnabled` on `IEngineModel`/`EngineModel`/`AircraftSimulator` and `HudEngineGaugeModel` (`MixtureDisplayState`, `IsMixturePowerLoss`). Enabled `mixtureLeaningEnabled: true` across all 24 piston `aircraft.json` files (17 `autoMixtureControl: true`, 7 manual-quadrant `autoMixtureControl: false`, 2 jets untouched); wired `I`/`O` (mixture lean/rich), `U` (supercharger stage), HOTAS, and zero-allocation `HudEnginePanel` badges (`AUTO R`/`AUTO L`/`CUT`/`RICH!`/`LEAN!`/`S/C M*`/`S/C S*`). Added `MixtureLeaningTests`; checked off `docs/ROADMAP.md` line 43.

- 2026-12-08 — full-roster compressibility & buffet data pass (remaining work #1):
  populated `criticalMach`, `machTuckFactor`, `buffetStrength`, `wingDropStrength` across
  all 21 remaining aircraft against NACA/RAE/historical references; fixed `AircraftDto.WaveDragFactor`
  (`double? ?? 20.0`) in `AircraftLoader.cs` so omitted `waveDragFactor` uses Lock's 20.0
  default instead of 0 under `System.Text.Json` source generation; added
  `RosterCompressibilityTests`; updated `takeoff_goldens.json` and `globe_takeoff_goldens.json`
  for the 21 buffet-enabled types (`spitfire-mk9` `615 m / ADDD460CA5345386` and all 5
  existing fighters unchanged).

- 2026-12-05 — fighter data pass: five tank layouts and high-speed/stall/tail
  estimates, five ground-effect opt-ins, and recoil coverage for every shipped
  fixed gun. The 26 clean envelope comparisons are unchanged at displayed
  precision; 11 takeoff entries and the exact gunner expectation are documented above.

- 2026-12-05 — remaining work 5: deterministic 240 Hz translational Dryden gust; calm path unchanged.
- 2026-12-05 — remaining work 3: optional fuel loading, grouped drain order and parallel-axis inertia with products of inertia; types without tank data keep the legacy path.
- 2026-12-02 — spec created; steps 1–5 planned, step 6 deferred.
- 2026-12-02 — step 1: wind + Gauss–Markov turbulence; air-relative α/β/q̄/Mach/thrust.
- 2026-12-02 — step 2: adverse yaw (CnAileron), roll due to rudder (ClRudder), propeller gyroscopic precession (PropellerInertiaKgM2).
- 2026-12-02 — step 3: opt-in fuel-dependent inertia (ScaleInertiaWithFuel); default off keeps golden trajectories.
- 2026-12-02 — step 4: weapon recoil impulse (projectile momentum at the muzzle offset) via WeaponSystem.Recoil.
- 2026-12-02 — step 5: propwash dynamic pressure over the wing (PropwashLiftFactor, default 0); ground effect deferred to remaining work.
- 2026-12-02 — remaining work 2: ground effect (McCormick induced-drag factor φ = (16 h/b)²/(1+(16 h/b)²) + smoothstep lift increment fading to zero at h/b = 1; opt-in `GroundEffectStrength`, default 0); 6 tests, default trajectory bit-identical.
- 2026-12-02 — remaining work 4: propwash on the tail (opt-in `PropwashTailFactor`, default 0; momentum-theory Δq = T/A_disc summed over centreline engines, applied to the elevator and rudder control moments only); 6 tests, default trajectory bit-identical.
- 2026-12-02 — review: recoil default 0 (off) + propellant-gas factor documented; step 3 (mass-ratio inertia) reverted as physically wrong; notes added (data pass, multiplayer turbulence, propwash-on-tail, flaky Ju 88 takeoff).
- 2026-12-02 — review fix (remaining work 2): the ground-effect lift term is now a **lift-curve-slope factor proportional to the wing's own C_L** (not an additive constant). `C_L,ge = C_L · (1 + strength · (a_ge/a_free − 1) · smoothstep(1 − h/b))`, with a_ge/a_free the 3-D lift-slope ratio at effective AR = AR/φ (≈ +10–11 % at h/b ≈ 0.1). The increment is now zero at the zero-lift alpha, sign-correct at negative alpha and vanishes in the stall; drag still never increases. 5 new tests (zero-lift, negative-alpha sign, ratio bound, proportional-to-base, drag-never-increases); 263 tests green, default trajectory bit-identical (golden 13458062910915085014).
- 2026-12-03 — remaining work 6 (data pass): turned the new effects on for the 9 merged aircraft (not b17g). Per-gun `projectileMassKg` + `recoilGasFactor` (gas factor = 1 + 1.5·chargeMass/projectileMass, propellant gases leave at ≈1.5× muzzle velocity; 1.16 for .50 M2, 1.37 for MG 131/Hispano, 1.41 for MG 151/20); `propellerInertiaKgM2` (gyro) + `rotation` (torque) + `cnAileronPerRad` (adverse yaw) + `clRudderPerRad` (roll from rudder) + `groundEffectStrength` (1.0 = McCormick) + `propwashLiftFactor` per aircraft. **Reductions (only the new effect, with reason):** `propwashTailFactor` left 0 on every aircraft — the 0.55-elevator takeoff unit test over-rotates for any factor > ~0.03 (the slipstream gives the elevator airspeed-independent authority; needs a pilot model, spec 0013); gyro (propI) left off (rotation none) on the Spitfire and Typhoon — the 0.55-elevator unit test can't hold the torque/gyro roll for the narrow-track Spitfire / huge-prop Typhoon; `clRudderPerRad` reduced on the twins (0.003–0.004) so the fixed-rudder one-engine-out heading stays inside the test bounds. Analytical eq/climb/stall are unchanged (they use only the aero table + engine power, not the new dynamic effects); takeoff, one-engine-out and recoil re-validated. 270 tests green (6 golden hashes updated for the new trajectories).
- 2026-12-03 — step 6 goal 1: optional 2-D (alpha × Mach) `AeroTable`. A `mach` column in `aero.csv` (rectangular grid, validated: monotonic axes, matching Mach set per alpha) gives bilinear (alpha, Mach) lookup, exact at the grid nodes and clamped outside; a 1-D table and the linear model ignore Mach, so the pre-spec path is bit-for-bit unchanged (golden 13458062910915085014). The simulator computes the free-stream Mach before the coefficient build-up and passes it to C_L/C_D/C_m. 13 new tests (1-D independence + golden hash, bilinear exact-at-nodes/between/clamp, loader rejects non-rectangular/non-monotonic/short grids); 305 tests green.
- 2026-12-03 — step 6 goal 1 addendum: 2-D loader sane-range validation — Mach values must be finite and non-negative and alpha within ±90° (1-D tables are not range-checked, so the pre-spec path is unchanged). 2 new tests (negative-Mach reject, alpha-out-of-range reject); 326 tests green.
- 2026-12-03 — step 6 goal 2: opt-in compressibility for aircraft without a 2-D table (skipped when a 2-D table is present). Wave drag `ΔC_D = WaveDragFactor·(M − M_dd)⁴` above the drag-divergence Mach (Korn/Lock fourth-power, default K = 20), a lift-slope loss `1 − (M − M_cr)` floored at 0.5 above the critical Mach, and a nose-down Mach tuck `ΔC_m = −MachTuckFactor·(M − M_cr)`. New definition keys `DragDivergenceMach`/`WaveDragFactor`/`CriticalMach`/`MachTuckFactor` (all default 0/off, so the pre-spec path is byte-identical, golden 13458062910915085014). 10 new tests (drag off/on fourth-power/none-below, tuck sign+onset, lift-slope loss+floor, 2-D-table skip); 315 tests green.
- 2026-12-03 — step 6 goal 3: deterministic buffet + asymmetric wing drop above the stall. A small pitch/roll moment oscillation (a sum of incommensurate sinusoids of the simulation time — reproducible, allocation-free, no unseeded randomness) and a steady roll moment (sign from the sideslip β) grow with the stall blend, are bounded by `BuffetStrength`/`WingDropStrength` (default 0 = off) and vanish below the stall. The buffet envelope is exposed as `FlightTelemetry.BuffetIntensity` (a small additive field) for a later camera shake. 9 new tests (intensity zero-below-stall/positive-bounded-above, determinism, no-alloc, wing-drop sign/zero-below/bounded/default-off); 324 tests green, default trajectory bit-identical (golden 13458062910915085014).
- 2026-12-03 — review fix (goal 2): the wave drag now onsets at the **critical Mach** `M_cr` (not the drag-divergence Mach `M_dd`), matching the published fourth-power law `ΔC_D = K·(M − M_cr)⁴` (Lock; Korn/Lock in Anderson/Mason). The drag-divergence Mach `M_dd = M_cr + (0.1/(4K))^(1/3) ≈ M_cr + 0.108` is now derived, not an input; the `DragDivergenceMach` definition key is removed (no data file used it). The fourth-power law is documented as an onset model valid to about `M_dd + 0.05–0.1`, beyond which a 2-D table is needed. Suggested per-aircraft values updated to a single `CriticalMach` column (the old `DragDivergenceMach` values, which were the desired onsets). 326 tests green, default trajectory bit-identical (golden 13458062910915085014).
- 2026-12-03 — review fix (goal 3): the buffet and wing drop apply **with or without** a 2-D (alpha × Mach) table — a Mach table carries the stall C_L/C_D/C_m, not the buffet oscillation or the asymmetric wing drop, so only the compressibility terms are redundant with a Mach table. 2 new tests (buffet intensity positive with a 2-D table, wing drop rolls with a 2-D table); 328 tests green, default trajectory bit-identical (golden 13458062910915085014).
- 2026-12-03 — step 7 goal 1: weather presets as data. `game/assets/weather/presets.json` (`calm`/`breezy`/`gusty`/`stormy`) with loader + validation in the engine-free core (`Atmosphere/Weather.cs`): 10 m surface wind (speed + meteorological *from* direction), Hellmann power-law shear `V = V₁₀·(h/10)^α` (α ≈ 1/7) to a gradient height, and an exponential turbulence profile (surface → free-air floor). `calm` is zero wind/turbulence. 13 new tests (4-preset load, direction convention, power-law shear + gradient cap, turbulence fade, determinism, calm bit-identical, gusty drift, prediction equality + different-seed divergence, validation); 370 tests green.
- 2026-12-03 — step 7 goal 2: apply the preset in single player. `Main.cs` loads `presets.json`, selects `--weather <preset>` (default `calm`) with optional `--wind <kmh>@<deg>` / `--turbulence <0..1>` overrides, and once per frame sets `WindVelocityEnu = preset.WindAt(agl)` / `TurbulenceIntensity = preset.TurbulenceAt(agl)` on the player, wingmen, bandits, bombers and formation members (AGL = MSL altitude − terrain height). Calm leaves both at zero, so the takeoff (832 m) and mission (landed=1) goldens are unchanged; `--weather gusty` logs `wind=32 km/h from 270 deg turbulence=0.45`.
- 2026-12-03 — step 7 goal 3: server-owned weather in multiplayer. New reliable `TypeWeather` message (type 11, after the welcome; the welcome/snapshot layouts are byte-identical) carries the full preset as 7 doubles (bit-exact) plus the per-session turbulence seed. The server picks the preset (`--weather`, default `calm`) and seed, uses `WeatherSeed.DeriveAircraftSeed(seed, playerId)` for its authoritative sim, and sends the message after the welcome; the client rebuilds the identical preset and re-seeds its predicted sim with the same per-aircraft seed, so the gust stream matches and prediction does not drift. `AircraftSimulator.SetTurbulenceSeed` re-seeds a just-created predicted sim. 3 new tests (weather message preserves full double precision, same-message prediction bit-identical, wrong-type/short-buffer reject) plus the goal-1 prediction tests; 373 tests green. `net_smoke_test.sh 7811` passes; a `--weather gusty` server+client run shows the client receiving `[mp] weather: gusty wind=32 km/h from 270 deg turbulence=0.45`.
- 2026-12-03 — step 7 rework (deterministic Exp/Log): `Weather.cs` used `System.Math.Pow`/`Exp`, whose results feed `WindVelocityEnu`/`TurbulenceIntensity` on every simulator step (server and predicting client). libm `exp`/`pow` are not guaranteed bit-identical across C runtimes, so a Linux server and a Windows client could drift. Added `DeterministicMath.Exp` (Cody–Waite ln2 reduction + 13-term Taylor + exact 2^k), `Log` (mantissa split to [√½, √2) + 10-term 2·atanh series + k·ln2) and `Pow(x,y) = Exp(y·Log x)` (x > 0) using only IEEE `+ − × ÷`, comparisons and exact power-of-two scaling (no FMA, no `System.Math`); `Weather.cs` now uses them. Measured ≤ 3e-16 relative vs `System.Math` (Exp on [−50, 5], Log on [1e-6, 1e6], Pow bases 0–1e3 / exponents 0–1). The wind altitude source is now an explicit `WeatherPreset.WindAltitudeAgl(msl, ground)` helper used by the server, the client and single player, so both sides sample at the same AGL from the same `AirfieldSurface` source. 9 new tests (Exp/Log/Pow dense-grid accuracy, special values, determinism, no-alloc, AGL agreement); 382 tests green, calm golden unchanged.
- 2026-12-03 — data-pass rework (re-measured on the merged gear fix 02ebc2e + weather): the earlier numbers were on the old gear and are void. Bisected the 3 new-gear failures by zeroing one key at a time (10 s full-throttle roll): **fw190-a8** all-on 2.45 / all-off 32.56 / gyro-off 1.35 / rotation-none 31.74 → the **torque** is the culprit (gyro slightly helping), so rotation → none (no torque scale; needs a pilot model, spec 0013); **p51d-25** all-on 8.38 / all-off 34.42 / gyro-off 16.49 / propwash-off 12.17 → the **gyro** dominates, so propI 27 → 10 (sweep 0→16.49, 5→13.43, 10→10.71, 15→9.33, 20→8.52, 27→8.38; 10 keeps a meaningful gyro and clears the >10 m/s gate); **bf109-g6** `FullThrottleRoll_HoldsWingsLevel` hasTorque is data-derived (the DB 605 is a real right-hand-rotating engine with take-off torque) → expectation false → true (55.8 m/s, 8.8° bank still pass). **Torque/gyro on the Spitfire/Typhoon (task 3):** with the new gear the headless full-pilot take-off is controlled for both (Spitfire max bank 7.3°/heading 4.2°, Typhoon 6.1°/3.2°, no ground loop), but each breaks a different unit-test gate — the Spitfire fixed-elevator `SpitfireTakeoff_RotatesAndLeavesTheGround` rolls over (180° bank, no aileron) and the Typhoon throttle-only `FullThrottle_RollsOnTheGround` fails (4.93 m/s, huge 53 kg·m² prop) — so both stay rotation none. `propwashTailFactor` stays 0 (the 0.55-elevator test over-rotates). Re-measured every number on this branch (effects on vs main effects-off, new gear): take-off spitfire 634/686, bf109 fail/805, fw190 878/1154, p51d 670/707, p47 1164/1170, typhoon 723/880, ju88 1162/1181 (×3 identical), c47 683/761, b26b 1182/1181 m; one-engine-out (effects on / off) b26b 20.5 m/−11.1° / 20.0/−8.1, c47 17.9/−9.0 / 17.8/−7.1, ju88 8.7/−2.3 / 8.9/−0.8 (all in bound); level/climb/stall unchanged (analytical). 459 tests green (2 golden hashes updated: fw190, p51d); `--mission-test` landed=1, `--formation-test` unchanged, determinism/allocation green. The bf109 headless take-off is marginal on the real airfield with the torque (flat-ground full-pilot lifts off at 803 m inside the 1230 m usable runway; the real headless with warm-up settles back) — a placeholder not in the validated set, reported not hidden.
- 2026-12-03 — step 7 follow-up (spec 0015 remaining work 3): the weather preset now also carries an optional meteorological visibility `visibilityKm` (5 % contrast) and haze-layer top `hazeTopM` (loader + finite/positive validation in `Weather.cs`; the `WeatherVisibility` Koschmieder helper `sigma = 3.912/V` with exponential haze thinning above the top lives in the engine-free core). This is **visual only, never fed to the simulator** — it drives the depth-fog density and the far-mesh outer band in `Main.UpdateViewRange` (up to 200 km in clear air at altitude), not the wind/turbulence. The `TypeWeather` message appends the two values as extra doubles (NaN = absent) with a length check so the pre-spec layout still parses; a multiplayer client rebuilds the identical preset and derives the same visibility. `--visibility <km>` overrides it like `--wind`. Absent key = the altitude-only view-range curve, bit-identical. 11 new tests (loader absent/present/validation, Koschmieder, message round-trip/old-layout); 485 tests green.
- 2026-12-03 — step 8: reusable deterministic/zero-allocation scripted take-off pilot in the engine-free core, wired into `--takeoff-test` and the aircraft-level Spitfire/ground-handling tests. Progressive half-to-full throttle, rudder heading hold, aileron wings-level, tail-up/rotation and tricycle closed-loop rotation reuse data-loaded take-off profiles. The first-contact torque transmission trace remains fixed-input. All 14 aircraft reach 15 m; default Spitfire **634 m → 613 m**. *(this commit)*
- 2026-12-03 — torque/gyro data restoration: Merlin/DB 605 `cw`, Sabre `ccw`; scripted pilot with stronger damped clockwise rudder control holds Spitfire 612 m (8.61°/5.88°), Typhoon 647 m (7.15°/7.58°), Bf 109 728 m (11.28°/8.12°). Bf 109 propeller inertia 18 → 9 kg·m² is the only reduction; all three take off controlled. *(this commit)*
- 2026-12-04 — two-speed / two-stage supercharger (propulsion). Optional per-engine `superchargerGears` (aircraft level or `engines[]`): each gear holds a rated power to a full-throttle height and decays as `(σ/σ_FTH)^n` above it (or a full `powerCurve`), with an automatic change at the crossover where the higher gear gives more power (or an explicit `changeoverAltitudeM`) and a short linear blend so the power is continuous. `SuperchargerGearbox` precomputes the changeovers and full-throttle density ratios once, so the run-time evaluation is allocation-free and deterministic; `EngineModel` uses it when present, else the single `enginePowerHp` curve. Absent key = byte-identical (every existing golden trajectory and take-off unchanged; 540 → 551 tests, 11 new `SuperchargerGearboxTests`: switch altitude, power continuity, single-curve fallback, per-engine override, zero-alloc). **Spitfire F Mk XIVe (W2-02) column 5:** replaced the single fitted curve with the cited Griffon 65 MS/FS (MS 2,035 hp at 7,000 ft, FS 1,820 hp at 22,000 ft, the A&AEE full-throttle height; n = 1 / 0.4). Re-validated at 3,700 kg: sea level 566.7 km/h (−1.4 %), 20,000 ft 672.8 km/h (+1.9 %, was +3.0 %), 25,400 ft 702.7 km/h (−2.1 %, was −0.9 %), all within ±3 %; stall 152.9 km/h (+1.1 %); climb 4,933 ft/min (+7.7 %) unchanged — the sea-level climb is thrust-limited, so the constant-efficiency propeller (0.85 vs the real ~0.78) is the remaining cause, reported with numbers. Take-off 659 m (was 658 m); golden 0x399BB9A2FA29D0C8. **Spitfire LF Mk IX (Merlin 66) left unchanged** — its current validation is within spec 0011 tolerances (speed 394.2 mph at 21,000 ft = −2.4 %, climb 4,731 ft/min = +0.7 %, stall 90.5 mph = +0.6 %), so item 3 does not apply. Column 5 stays unticked (orchestrator ticks).
- 2026-12-04 — optional propeller efficiency schedule η(J) (propulsion). New `PropellerEfficiencySchedule` (rows `[J, η]` over advance ratio J = V/(n·D), linear interpolation, clamped) and `propellerEfficiencySchedule` key (aircraft level or per `engines[]`, per-engine inherits the aircraft value). `EngineModel.ThrustN` uses η(J) at the current rpm and propeller diameter when present, with a smooth (C1) blend into the static-thrust cap below 45 m/s (a schedule whose η→0 at J→0 still gives static thrust at the start of the roll). Absent the key the constant `PropellerEfficiency` path is used, byte-identical (all 588 golden trajectories/take-offs unchanged). 7 new `PropellerEfficiencyTests` (interpolation/clamp, validation, blend continuity at 10/45 m/s, absent-key = clamp(ηP/V), flat schedule = constant, per-engine twin, zero-alloc); 595 tests green. **Spitfire F Mk XIVe (W2-02):** applied a generic constant-speed η(J) (rising to the 0.85 peak at design J≈0.9, held above; 0.01/0.46/0.67/0.76/0.82/0.85/0.85 at J=0/0.25/0.45/0.62/0.78/0.9/2.0) — sea-level climb 4,933 → 4,588 ft/min (+7.7 % → +0.2 %, inside ±5 %), 6,000 m climb 4,555 → 4,169 ft/min, 25,400 ft 702.7 km/h (−2.1 %) and 20,000 ft 672.8 km/h (+1.9 %) unchanged (both J>0.9), stall unchanged; golden 0x399BB9A2FA29D0C8 unchanged (the golden runs at J>0.9). Other merged aircraft with a constant-η climb/speed compromise are reported in the brief, not changed (data pass, orchestrator). Column 5 stays unticked (orchestrator ticks).
- 2026-12-10 — **done**: all 8 steps of the realism pass are complete; subsequent handling, stability, and full-envelope tuning shipped in [spec 0023](0023-flight-handling-and-stability.md).
