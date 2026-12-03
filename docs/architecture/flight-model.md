# Flight dynamics model

`src/IronSkies.FlightModel` is a standalone, engine-agnostic, double-precision 6-DOF
model. It is the single source of truth for both single- and multiplayer.

## 1. State

```
position      Vec3   (m, local ENU, origin-relative)
velocity      Vec3   (m/s, ENU)
orientation   Quat   (body → ENU)
angularRate   Vec3   (rad/s, body)
mass          double (kg, decreases with fuel burn)
inertia       Mat3   (kg·m², body; constant — fuel sits near the CoG, so a real change
                     needs a per-tank mass/CoG model: spec 0012 remaining work)
```

Body axes follow aerospace convention: **+X forward, +Y right, +Z down**. Altitude is
`-position.z` in ENU.

Per tick the model receives a `Controls` struct (elevator, aileron, rudder, throttle,
prop pitch, mixture, radiator, flaps, gear, brakes, trims) and returns a new state plus
derived telemetry (α, β, Mach, g-load, engine params). Trim is applied as an offset to
the pilot's control input (per-aircraft authority). Flaps and gear move toward the
commanded position over their configured travel time; the actual positions drive lift,
drag and gear contact.

## 2. Equations of motion

Translation, in the body frame:

```
m (V̇_b + ω × V_b) = F_aero + F_thrust + F_gravity_b + F_gear
```

Rotation:

```
I ω̇ + ω × (I ω + L_prop) = M_aero + M_thrust + M_gear
```

`L_prop` is the propeller spin angular momentum (per engine, along the thrust axis);
`ω × L_prop` is the gyroscopic precession the airframe feels in pitch or yaw. It is zero
unless an engine declares a `propellerInertiaKgM2`.

Quaternion integration (normalised every step):

```
q̇ = ½ q ⊗ (0, ω)
```

Integrator: semi-implicit Euler at 240 Hz. An RK4 variant exists behind a flag for
validation runs; it is not used in production because it complicates determinism and
costs 4× the force evaluations.

Weapon recoil is applied as a body-frame impulse (linear + angular, from the projectile
momentum at the muzzle offset) after each shot is spawned, so firing pushes the aircraft
back and an off-centre gun yaws/rolls it (spec 0012 step 4).

## 3. Aerodynamics

Dynamic pressure `q̄ = ½ ρ V²`, reference area `S`, mean chord `c̄`, span `b`.

```
L = q̄ S C_L        D = q̄ S C_D        Y = q̄ S C_Y
M_roll  = q̄ S b  C_l
M_pitch = q̄ S c̄ C_m
M_yaw   = q̄ S b  C_n
```

Coefficient build-up (all tables indexed by the stated variables, linear interpolation
between samples, clamped outside the table):

| Coefficient | Depends on | Contributions |
| --- | --- | --- |
| `C_L` | α, Mach | base curve, flap delta, gear delta, propwash, ground-effect lift increment (Mach tuck pending) |
| `C_D` | α, Mach | parasite + induced (ground-effect reduced) + compressibility + flap/gear/radiator deltas |
| `C_m` | α, Mach, q̂ | static stability, elevator, trim, power effects |
| `C_Y` | β | sideslip |
| `C_l` | β, p̂, r̂ | dihedral effect, roll damping, aileron, roll due to rudder |
| `C_n` | β, p̂, r̂ | weathercock stability, yaw damping, rudder, adverse yaw (aileron) |

`p̂ = p b / 2V`, `q̂ = q c̄ / 2V`, `r̂ = r b / 2V`.

**Stall and post-stall.** Below `α_stall` the table is authoritative. Above it, the
model blends (over a 3° band) into a flat-plate model:

```
C_L = 2 sin α cos α        C_D = 2 sin² α
```

with a hysteresis term for buffet and asymmetric wing drop driven by a per-aircraft
`wing_drop_bias` and a deterministic pseudo-random stream seeded per sortie.

**Propwash** adds `Δq̄ = factor · T / S` over the wing (the slipstream dynamic pressure,
with `T` the previous-step thrust), so lift and drag rise with power; this is what makes
the aircraft rotate and climb differently at high power. The factor is per-aircraft
(`PropwashLiftFactor`, default 0 = off).

The slipstream also raises the **elevator and rudder** authority (spec 0012 remaining
work 4): `PropwashTailFactor` (default 0) adds `factor · Σ(T_i / A_disc,i)` to the
dynamic pressure used for the control moments only (not the stability derivatives),
summed over the engines whose slipstream reaches the tail — those on the centreline,
i.e. the lateral body offset within one propeller radius (`A_disc = π D²/4` from the
engine's `PropellerDiameterM`). The term is the momentum-theory dynamic-pressure rise
across the disc, `Δq = T / A_disc`; it matters most at high power and low speed (the
takeoff roll) and fades as airspeed rises.

**Ground effect** (spec 0012 remaining work 2) is implemented in `AeroModel`: within
about one span of the terrain the induced drag is scaled by McCormick's factor
`φ = (16 h/b)² / (1 + (16 h/b)²)` (→ 1 in free air, → 0 at the ground) and the
**lift-curve slope** is scaled by the φ-reduced induced-angle ratio. In ground effect the
effective aspect ratio rises to `AR/φ`, so the 3-D lift slope
`a = a0 / (1 + a0/(π e AR))` increases; with `K = a/(π e AR − a)` the slope ratio is
`(1 + K)/(1 + φ K)` (≈ +10–11 % at `h/b ≈ 0.1` for AR ≈ 5.6, e ≈ 0.8), and the
ground-effect C_L is the wing's own (attached) C_L times
`1 + strength · (a_ge/a_free − 1) · smoothstep(1 − h/b)` (the smoothstep fades the gain
to zero at `h/b = 1` with a continuous slope). Because the factor multiplies the wing's
own C_L, the increment is **zero at the zero-lift alpha, has the same sign as C_L at
negative alpha, and vanishes in the stalled (flat-plate) region** — it is not an additive
constant. `h` is the wing (≈ the CoG; the data has no separate wing z offset) height above
the terrain under the aircraft, `b` the wing span. It is opt-in per aircraft via
`GroundEffectStrength` (default 0 = off, so the default trajectory is byte-identical). The
induced part is separated in `DragCoefficient` by reconstructing `C_Di = C_L²/(π·e·AR)`
from the **base** `C_L` (without the lift factor) and scaling it by φ, which works whether
the base `C_D` comes from a table (induced folded in) or the linear model; the lift factor
is a separate multiplicative term, so the ground effect never increases drag.

## 4. Propulsion

### Engine

State: throttle, manifold pressure, RPM, mixture, boost timer, coolant/oil temperature,
fuel. The implementation is `Propulsion/EngineModel.cs`: power follows the altitude
table at full throttle, RPM lags the throttle, mixture below 10% cuts the engine,
coolant heats with power and cools through the radiator, and sustained over-boost or
overheat derates the engine. Power available is modelled as:

```
P = P_sl · σ^a · boost_factor · mixture_efficiency · temperature_derate
```

where `σ` is density ratio and `a` is per-engine (supercharged engines have a
critical altitude plateau). Overshoot limits (e.g. 67 inHg for Merlin 66 at +18 lb
boost) are enforced for a limited time before damage accumulates.

### Propeller

Two fidelity levels, selected per aircraft:

1. **Map-based:** `C_T(J, β)` and `C_P(J, β)` tables with `J = V / (n D)`.
   Thrust `T = C_T ρ n² D⁴`. Cheap, stable, adequate for most aircraft.
2. **Blade-element theory:** per-blade section lift/drag integrated over the disc;
   used for the advanced/study model and for validating (1).

Both produce thrust, torque (→ rolling moment on the airframe), slipstream, and — when a
`propellerInertiaKgM2` is declared — a gyroscopic precession moment `ω × L_prop` that
couples pitch and yaw rate into a roll/yaw reaction (spec 0012 step 2).

### Multiple engines (spec 0011 S1, ADR-0012)

`aircraft.json` may declare an optional `engines` array. Each entry has a body-frame
`positionM` (+X forward, +Y right, +Z down), an optional `thrustAxis` (default +X), a
`rotation` (`cw`/`ccw` seen from behind) and optional overrides of every aircraft-level
propulsion key. Omitted keys inherit the aircraft-level value, so those keys keep their
meaning as **per engine**. Absent `engines` means one engine at the origin with +X
thrust and no torque or propeller drag — the pre-S1 path, byte-identical.

For engine *i* at `r_i` with unit axis `a_i`:

```
T_i = clamp(η_i P_i / V_eff, 0, T_static_i)
F_i = a_i T_i
M_i = r_i × F_i − s_i Q_i a_i
Q_i = P_i / ω_i,   ω_i = max(RPM_i, 1) · 2π / 60
```

`s_i` is +1 for `cw`, −1 for `ccw`, 0 when no rotation is declared. Thrust, moment and
fuel burn are summed over engines; the same RPM lag, manifold, boost and thermal model
runs per engine. One throttle/mixture/radiator input stays linked to all engines, with
per-engine overrides in the simulator API for AI and tests. A seized engine that is not
feathered windmills with disc drag `½ρV²(πD²/4)·0.12`; feathering drops it to `0.015`
(estimates). Combat hits map to the nearest engine by body position; the single-engine
zone rule is unchanged when the aircraft has no `engines`.

## 5. Atmosphere and turbulence

ISA up to 20 km: temperature lapse, pressure, density, speed of sound. The
simulator computes the airflow **relative to the air mass**: a mean wind vector
(`AircraftSimulator.WindVelocityEnu`, set from the weather) plus an optional
first-order Gauss–Markov gust (`TurbulenceIntensity`, 0…1) are subtracted from the
ground velocity before α, β, `q̄`, Mach and thrust are evaluated. The gust is an
Ornstein–Uhlenbeck process with a 2 s correlation time and a seeded, allocation-free
noise source, so it is deterministic and identical on every client; multiplayer sends
the weather seed and parameters, not per-frame wind. A full 2-D Dryden spectrum can
replace the gust later without touching the integrator (spec 0012 remaining work).

## 6. Ground contact

Each extended wheel uses a unilateral spring-damper, like the
[JSBSim ground reaction model](https://wiki.flightgear.org/JSBSim_GroundReactions).
The wheel's depth into the sampled terrain plane is the suspension displacement `x`.
The damping rate is `ẋ = −n·(V + ω×r)`, with `n` the terrain normal, not the
banked body axis. The data do not define articulated strut axes; this model
uses a terrain-normal guide and puts the tyre force at the compressed patch.
Damping ramps in over the first tenth of travel so a millimetre-deep contact
does not transmit the full dashpot force in one tick. The last quarter of
travel adds a [progressive elastomer bump stop](https://qks.cqu.edu.cn/cqdxzren/article/abstract/20201202)
(quadratic spring force) and additional jounce damping.
Beyond nominal stroke the spring retains the stop's terminal tangent; another
quarter of nominal travel is available for elastic stop/tyre deformation.
Support is `max(0, spring + damping)`: a light/rebounding wheel cannot pull
against the runway or generate tyre grip from a tensile load.

Rolling resistance and braking oppose wheel-frame longitudinal motion. Cornering
force is linear in `tan(slip angle)` up to a shared saturation near 7 degrees,
with a low-speed regularisation. Normalised braking and cornering demands share
a [friction ellipse](https://doi.org/10.4271/2011-01-0094); rolling resistance is
separate. Rudder rotates the steerable wheel frame rather than injecting a lateral
force even at zero slip; a nosewheel steers opposite to a tailwheel for the same
yaw command. Propeller torque remains in the angular equation; gear reacts it
through load transfer, never by cancelling it.

The terrain guard projects a wheel vertically only when its new burial exceeds
both elastic travel and its previous burial by more than the wheel's measured
3-D sweep that tick. A gradual bottom-out is not a tunnel event. It also recovers
a CoG below the surface beyond its vertical sweep. An externally replaced pose
has no valid sweep; remove impossible burial before evaluating spring loads on it.
None of these recoveries scale horizontal or angular velocity. Static geometry
retains its separate swept collision path.

At 240 Hz, `dt = 4.17 ms`. Linearising upright simultaneous heave, roll and
pitch at the maximum stop tangent (`9k`) and empty-fuel mass gives a worst
spring frequency of 54.5 rad/s (P-47), so `2/ω = 36.7 ms`. Even the upper
bound using the same model's maximum jounce damping eigenvalue (176/s) gives
`(ω·dt)² + 2·(c/m)·dt = 1.52 < 4` for semi-implicit Euler. At small bank the
world-vertical versus body-axis projection differs by under 0.1%; it could
not explain the original load spike.

**Validation lesson:** log the previous tick's wheel clearance and point velocity
alongside the current tick's normal, lateral, engine and aero moments. At the old
Ju 88 first contact (tick 4686), a 1 mm overlap at 2.4° bank preceded a 205 kN
normal load: about 205 kN from 4.55 m/s closing speed through the dashpot, under
1 kN from the spring. With the new engagement ramp, the same flat-plane inputs
give about 5.6 kN normal load. At 11.1 m/s lateral slip the old pulse produced +319 kN·m of tyre
roll moment in addition to +364 kN·m normal roll, against −6.7 kN·m prop torque.
At tick 4700 (1.59° bank), the same event was still producing +487 kN·m net gear
roll (+263 normal, +226 lateral, about −2 longitudinal) against −150 aero.
The Bf 109 at tick 4694 generated +184 kN·m tyre roll from 1.4–1.5 m/s lateral
slip; one main wheel was only 6 mm into the surface, and engine torque was zero.
Both pulses started before bottoming. The old tyre law already saturated, but
at 0.33 m/s regardless of rolling speed (0.36° slip at 53 m/s), on a normal load
that also incorrectly included the absolute value of rebound tension. Tally
forces and reconstruct their application points before trying to tune a track
width or an engine torque.

## 7. Damage model

Component tree per aircraft: wing L/R (spars, aileron, flap), tail (stab, elevator,
fin, rudder), fuselage sections, engine (cylinder banks, cooling, oil), fuel tanks,
radiators, pilot. Each component has HP, a failure threshold and effects:

- lift/drag coefficient degradation,
- control authority loss and asymmetry,
- engine power loss, overheating, fire,
- fuel leak (mass flow), oil smoke,
- structural failure above a g-limit that drops with damage.

Damage is applied by the server from projectile hits and over-g/overspeed conditions.

## 8. Determinism rules

- No `System.Math` in the sim assembly; CI enforces this with an assembly-scan test.
- Trigonometry uses project-owned polynomial approximations (`FastSin`, `FastCos`,
  `FastAtan2`) with documented max error; tables are generated, not hardcoded.
- No `float`, no FMA contraction, no `Parallel.For` inside a single aircraft step.
- All iteration orders are stable (arrays, not dictionaries).
- No heap allocations, no strings, no LINQ, no reference-type hashing, no
  `Random`/`DateTime`/`Guid`; randomness comes from an explicitly seeded PRNG.
  `AllocationTests` enforces zero bytes per step (see ADR-0007).
- Golden replay: a recorded input trace must produce a bit-identical state hash on
  Linux x64 and Windows x64.

`sqrt` is IEEE-754 correctly rounded and therefore safe. Division by zero is prevented
by epsilon guards with a documented minimum dynamic pressure.

## 9. Aircraft definition format

One directory per aircraft under `game/assets/aircraft/<id>/`:

```
aircraft.json     mass, inertia, geometry (S, b, c̄), gear, limits, engine ref,
                  optional per-engine engines[] (position, axis, rotation, power)
aero.csv          alpha, mach, CL, CD, Cm, ...
prop.csv          J, beta, CT, CP   (optional)
engine.json       power curve, boost limits, temperatures, fuel burn
validation.md     targets, sources, measured results
```

`aircraft.json` is loaded by the sim core (no engine types), validated against a schema,
and frozen at spawn. Modders can add aircraft without code changes. The Spitfire LF Mk IX
data set in `game/assets/aircraft/spitfire-mk9/` is the reference implementation, including
the alpha-indexed `aero.csv` and the altitude power table.

## 10. Validation workflow

1. Record a scripted test flight (climb, level speed sweep, turn, stall, take-off).
2. Run headless through the sim core at 240 Hz.
3. Compare against the targets table in `validation.md`; output a diff report.
4. Optionally cross-check the same conditions in JSBSim and inspect divergence.
5. CI runs the validation suite and fails on tolerance regressions.
