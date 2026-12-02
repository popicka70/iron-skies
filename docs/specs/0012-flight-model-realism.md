# 0012 — Flight-model realism pass

**Status:** active
**Updated:** 2026-12-02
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

Measured against the requested effects, the following are **documented but not
implemented** (verified by reading the code, 2026-12-02):

| Effect | State in code |
| --- | --- |
| Wind + turbulence | **Absent.** `Isa.Sample(altitude)` takes altitude only; no wind field, no gusts. |
| Adverse yaw | **Absent.** `yawCoef` has `CnBeta/CnRudder/CnR`; no `CnAileron`. |
| Roll from rudder | **Absent.** `rollCoef` has no `ClRudder`. |
| Propeller gyroscopics | **Absent.** Only steady torque reaction (`AircraftSimulator` line ~319). |
| Fuel-dependent inertia | **Absent.** `Ixx/Iyy/Izz` are constants from the definition. |
| Propwash / slipstream | **Absent.** Lift/drag use freestream `q̄` only. |
| Ground effect | **Absent.** No `h/b` term in `AeroModel`. |
| Weapon reaction force | **Absent.** `WeaponSystem` steps projectiles but applies no recoil to the shooter. |
| Buffet / wing-drop | **Absent.** `AeroModel` blends to flat plate but has no buffet or asymmetric wing drop. |
| Mach / compressibility | **Absent.** `AeroTable` is 1-D (alpha only); no Mach column or tuck. |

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

1. [x] **Wind + turbulence field.** Added a mean wind vector and an optional
   first-order Gauss–Markov gust to `AircraftSimulator`; α, β, `q̄`, Mach and thrust
   now use the air-relative velocity. Default intensity 0 leaves behaviour identical.
2. [x] **Adverse yaw + roll-from-rudder + propeller gyroscopics.** Added `CnAileronPerRad`
   and `ClRudderPerRad` (default 0) and a per-engine `PropellerInertiaKgM2` (default 0)
   whose `ω×L` precession moment is summed into the body moment.
3. [x] **Fuel-dependent inertia.** The body inertia is scaled by the current mass
   fraction (opt-in `ScaleInertiaWithFuel`, default false) so a light aircraft has less
   inertia; CoG travel is deferred (step 7).
4. [x] **Weapon reaction force.** Each shot applies the recoil impulse (projectile
   momentum) to the firing aircraft at the muzzle offset, via `WeaponSystem.Recoil`.
5. [x] **Propwash.** Added an optional propwash dynamic-pressure term over the wing
   (`PropwashLiftFactor`, default 0). Ground effect is deferred (needs an `AeroModel`
   change) — see remaining work.
6. [ ] **Buffet + 2-D aero table (Mach).** Extend `AeroTable` to an optional Mach
   dimension and add a deterministic buffet/wing-drop term above the stall. **Deferred**
   — it changes the data format and every `aero.csv`; needs its own sub-spec.

## Acceptance and verification

```bash
dotnet test                 # all green, new tests included, count only grows
dotnet build game/IronSkies.Game.csproj
# determinism + allocation are covered by the existing suite; the new terms default off
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 832 m (unchanged)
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
- **Gust model.** A first-order Gauss–Markov (Ornstein–Uhlenbeck) process is used rather
  than a full Dryden 2-D spectrum: deterministic, allocation-free, and enough for feel.
  A full Dryden filter can replace it later without touching the integrator.
- **CoG travel is deferred.** Moving the CoG as fuel burns changes gear and aero geometry
  and is out of this pass; only the inertia magnitude is scaled here.

## Remaining work

1. Step 6: 2-D `AeroTable` (Mach) + buffet/wing-drop — needs a data-format change.
2. Ground effect (Prandtl/Hoerner induced-drag and `C_L` modifier) — needs an
   `AeroModel` change; the propwash half of step 5 is done.
3. CoG shift with fuel burn (per-tank arms) — geometry change, separate spec.
4. Full Dryden 2-D turbulence to replace the Gauss–Markov gust.
5. Propwash/ground-effect coefficients in the aircraft data sets + re-validation.

## Changelog

- 2026-12-02 — spec created; steps 1–5 planned, step 6 deferred.
- 2026-12-02 — step 1: wind + Gauss–Markov turbulence; air-relative α/β/q̄/Mach/thrust.
- 2026-12-02 — step 2: adverse yaw (CnAileron), roll due to rudder (ClRudder), propeller gyroscopic precession (PropellerInertiaKgM2).
- 2026-12-02 — step 3: opt-in fuel-dependent inertia (ScaleInertiaWithFuel); default off keeps golden trajectories.
- 2026-12-02 — step 4: weapon recoil impulse (projectile momentum at the muzzle offset) via WeaponSystem.Recoil.
- 2026-12-02 — step 5: propwash dynamic pressure over the wing (PropwashLiftFactor, default 0); ground effect deferred to remaining work.