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

The opt-in globe adapter publishes grid coordinates for scenery, exposes a
separate WGS84/MSL position and true local-level attitude for navigation, and
keeps the authoritative state in ECEF. The optional `IFlightNavigation` contract
lets formation pilots use ellipsoidal displacements, direct-geodesic offsets,
and transport headings and velocities between tangent frames. The leader,
stations, succession and stream history use the same contract. Globe guidance
is sampled at 60 Hz on integer ticks; every aircraft still integrates at 240 Hz.
Flat formation controllers continue to use Cartesian ENU at 240 Hz.

This does not make combat frame-aware: weapon tracks, released stores and target
collisions still assume one persistent Cartesian frame. They cannot be stepped
in a changing local-level frame until their world-state contract is migrated.

Translation, in the inertial (local ENU) frame — forces are summed in body axes and rotated
with the step's attitude ([ADR-0018](../adr/0018-inertial-translational-integration.md)):

```
m V̇_w = R(q) (F_aero + F_thrust + F_gravity_b + F_gear)
```

This is the same physics as the body-axis form `m (V̇_b + ω × V_b) = F_b`, but the `ω × V_b`
term only cancels against the axis rotation `R(q_{t+dt})`. Integrating it in body axes and
rotating back with the pre-step `q` (the code up to 2026-12-10) left a spurious `−R(q)(ω×V_b)`
acceleration of `V·|ω|` (3 g at 100 m/s and 0.3 rad/s). Never re-introduce it.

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
| `C_L` | α, Mach | base curve, flap delta, gear delta, propwash, ground-effect lift increment |
| `C_D` | α, Mach | parasite + induced (ground-effect reduced) + compressibility + flap/gear/radiator deltas |
| `C_m` | α, Mach, q̂, α̂̇ | static stability, elevator (with `q̄`/Mach stiffening & stall washout), trim, `CmFlapsPerUnit`, `CmGear`, `CmAlphaDot`, buffet |
| `C_Y` | β, p̂, r̂ | sideslip (`CyBetaPerRad`), fin offset (`finOffsetDeg`), rudder side force (`CyRudderPerRad`), `CyR`, `CyP` |
| `C_l` | β, p̂, r̂ | dihedral effect, roll damping, aileron (with `q̄`/Mach stiffening & stall washout), roll due to rudder, `ClR`/`ClRPerCl`, `wingWashInDiffDeg`, buffet + smooth wing drop |
| `C_n` | β, p̂, r̂ | weathercock stability, yaw damping, rudder (with `q̄`/Mach stiffening), adverse yaw, `CnP`/`CnPPerCl`, `CnAlphaSpin`, `finOffsetDeg` |

`p̂ = p b / 2V`, `q̂ = q c̄ / 2V`, `r̂ = r b / 2V`, `α̂̇ = α̇ c̄ / 2V`.

**Asymmetric airframe rigging & dynamic stability (Spec 0023 Phases 1–2).** Opt-in fields
(all default `0.0` for legacy bit-identity) let fixed-tab WW2 airframes fly hands-off in
cruise without cockpit trim while meeting MIL-F-8785C Level 1 modal damping:
- **Cruise rigging & tabs:** `finOffsetDeg` (fixed vertical-fin incidence offset adding
  steady weathercock yaw/side-force bias), `wingWashInDiffDeg` (differential wing
  incidence adding `0.125 · ClAlphaPerRad · Δi` roll bias), `engineSideCantDeg` /
  `engineDownThrustDeg` (rotating the synthesized single-engine thrust vector and applying
  propeller-arm moment), and ground-set `fixedAileronTabBias` / `fixedRudderTabBias` /
  `fixedElevatorTabBias` (added before dynamic-pressure scaling, independent of cockpit
  Spec 0019 trim limits).
- **Dynamic derivatives:** `ClR` + `ClRPerCl · C_L` (roll due to yaw rate),
  `CnP` + `CnPPerCl · C_L` (yaw due to roll rate), `CyR` / `CyP` / `CyRudderPerRad`
  (lateral-directional damping and rudder side force), and `CmAlphaDot` (downwash-lag
  pitch damping driven by a deterministic 1-pole filtered `α̇` in `AircraftSimulator`).
- **Configuration pitch trim (Phase 5):** `CmFlapsPerUnit` and `CmGear` add flap- and
  gear-deployment pitching moments (`ΔC_m = CmFlapsPerUnit · flaps + CmGear · gear`) so
  extending flaps or gear shifts trim realistically without excessive ballooning.

**High-speed control stiffening & Mach roll-off (Spec 0023 Phase 3).** Opt-in hinge-moment /
aeroelastic stiffening attenuates pilot surface commands with dynamic pressure:
`eff(q̄, q_ref) = 1 / (1 + (q̄ / q_ref)²)` using per-axis `aileronStiffeningQPa`,
`elevatorStiffeningQPa`, and `rudderStiffeningQPa` (default `0` = `1.0`). Above
`CriticalMach`, `machControlRolloff` additionally scales total control deflection by
`clamp(1 − machControlRolloff · (M − M_cr), 0.25, 1.0)`.

**Mach dimension (spec 0012 step 6).** `aero.csv` may be 1-D (alpha only, the original
format) or 2-D (alpha × Mach). A 2-D file has the header `alpha_deg,mach,cl,cd,cm` and a
rectangular grid: the same strictly-increasing Mach set for every alpha, and strictly-
increasing alpha. `AeroTable` then interpolates **bilinearly** in (alpha, Mach), exactly at
the grid nodes and clamped outside both axes; a 1-D table ignores the Mach argument, so the
same call sites work for both and the 1-D path is bit-for-bit unchanged. The simulator
computes the free-stream Mach before the coefficient build-up and passes it to `C_L`/`C_D`/
`C_m`; the 1-D and linear paths ignore it. The export path (spec 0008) packs `aero.csv`
verbatim, so the 2-D format needs no packaging change.

**Compressibility (spec 0012 step 6 goal 2)** is an opt-in model for aircraft **without** a
2-D table (it is skipped when one is present, since the table already carries the Mach
variation). Three terms, all default-off, all onset at the **critical Mach** `M_cr`:
- **Wave drag** above `M_cr` (Korn/Lock fourth-power law):
  `ΔC_D = WaveDragFactor · (M − M_cr)⁴` for `M > M_cr`, zero at/below. `WaveDragFactor`
  defaults to 20 (Lock's constant). The fourth-power law is an *onset* model: the
  drag-divergence Mach `M_dd` (where `dC_D/dM = 0.1`) follows as
  `M_dd = M_cr + (0.1 / (4·K))^(1/3) ≈ M_cr + 0.108`; the law is valid up to about
  `M_dd + 0.05–0.1`, beyond which a 2-D (alpha × Mach) table is needed for the steeper rise.
- **Lift-slope loss** above `M_cr`: the attached `C_L` is scaled by
  `1 − (M − M_cr)` floored at 0.5 (the lift slope peaks near `M_cr`, then falls as the
  shock forms).
- **Mach tuck** above `M_cr`: a nose-down `ΔC_m = −MachTuckFactor · (M − M_cr)`.

`M_cr` defaults to 0 (off), so the pre-spec path is byte-identical. Sources:
Anderson, *Fundamentals of Aerodynamics* (ch. 7 lift slope, ch. 11 compressibility);
Hoerner, *Fluid-Dynamic Drag*; NACA ACR/WR reports on the P-38/P-47 dive compressibility
(public domain).

**Stall and post-stall.** Below `α_stall` the table is authoritative. Above it, the
model blends (over a 3° band) into a flat-plate model:

```
C_L = 2 sin α cos α        C_D = 2 sin² α
```

with an opt-in **buffet, smooth wing drop, control washout, and spin coupling**
(spec 0012 step 6 goal 3 / spec 0023 phase 4):
- **Pre-stall buffet (`buffetOnsetMarginDeg`):** when `0` (default), buffet starts only
  above `α_stall`; when `> 0`, `AeroModel.BuffetBlend` ramps `FlightTelemetry.BuffetIntensity`
  smoothly from `0` at `α_stall − margin` to `0.35` at `α_stall` and `1.0` at full stall
  using a deterministic sum of incommensurate sinusoids of `_simTime`.
- **Smooth wing drop (`wingDropBetaScaleDeg`, `wingDropBias`):** replaces discontinuous
  `sgn(β)` with smooth `clamp(tanh(β / scale) + wingDropBias, −1, 1)` via
  `DeterministicMath.Tanh` (preserving exact `sgn(β)` when both are `0`), bounded by
  `WingDropStrength`.
- **High-AoA washout & spin coupling:** `stallAileronWashout` and `stallElevatorWashout`
  scale `ClAileronPerRad` and `CmElevatorPerRad` by `1 − washout · stallBlend` above
  stall (`propwashTailQbar` elevator slipstream remains effective), while `cnAlphaSpin`
  adds pro-spin yaw-roll coupling `cnAlphaSpin · stallBlend · p̂` for authentic spin entry
  and `stick forward + opposite rudder` recovery.
These apply **with or without** a 2-D (alpha × Mach) table — a Mach table carries the
stall C_L/C_D/C_m, not buffet, wing drop, washout, or spin coupling.

**Propwash** adds `Δq̄ = factor · T / S` over the wing (the slipstream dynamic pressure,
with `T` the previous-step thrust), so lift and drag rise with power; this is what makes
the aircraft rotate and climb differently at high power. The factor is per-aircraft
(`PropwashLiftFactor`, default 0 = off).

The slipstream also raises the **elevator and rudder** authority (spec 0012 remaining
work 4 / spec 0023 phase 5): `PropwashTailFactor` (default `0`, calibrated `0.20–0.25` on
prop aircraft) adds `factor · Σ(T_i / A_disc,i)` to the dynamic pressure used for the
control moments only (not the stability derivatives), summed over the engines whose
slipstream reaches the tail — those on the centreline, i.e. the lateral body offset within
one propeller radius (`A_disc = π D²/4` from the engine's `PropellerDiameterM`). When
`slipstreamSwirlFactor > 0`, a minimum floor of `0.25` applies for tail slipstream. The term
is the momentum-theory dynamic-pressure rise across the disc, `Δq = T / A_disc`; it matters
most at high power and low speed (the takeoff roll) and fades as airspeed rises.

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

An optional piston take-off rating (`takeoffPowerW`, with optional
`takeoffRpm` and `takeoffManifoldInHg`) replaces the normal full-throttle curve
only below `takeoffAltitudeLimitM` and for `takeoffTimeLimitS` accumulated
full-throttle seconds. Partial throttle, altitude above the limit, or an
expired timer uses the normal curve immediately. The fields are available at
aircraft level and per `engines[]` entry with normal inheritance; all default
to absent/off, preserving the pre-rating trajectory byte-for-byte.

An optional **multi-speed supercharger** (`superchargerGears`, aircraft level or
per `engines[]` entry) models a two-stage two-speed supercharger (the Griffon 65
MS/FS, the Merlin 66). Each gear holds a rated power to a full-throttle height and
above it decays with the density ratio, `P = P_rated · (σ/σ_FTH)^n` (the standard
mass-flow law; a two-stage second stage keeps boosting above the nominal
full-throttle height, so the high gear uses a gentler `n`), or a full power curve
(`powerCurve`) replaces the rated-power/decay pair. The gear change is automatic at
the crossover where the higher gear gives more power (or at an explicit
`changeoverAltitudeM`), with a short linear blend so the power stays continuous.
The changeovers and full-throttle density ratios are precomputed once in the
`SuperchargerGearbox`, so the run-time evaluation is allocation-free and
deterministic. Absent the key the single `enginePowerHp` curve is used,
byte-identical (every existing golden trajectory and take-off unchanged).
`EngineModel` exposes the active `SuperchargerStageIndex` (0 = NA/jet, 1 = MS/low,
2 = FS/high), `ActiveSuperchargerStage`, and `SuperchargerMode` (`Auto` crossover
or manual `Low`/`High` lock, cycled via `CycleSuperchargerMode()` / `U`).

**Mixture leaning (`mixtureLeaningEnabled`, `autoMixtureControl`):** When
`mixtureLeaningEnabled` is `false` (default, and all jets), `EngineModel` keeps the
legacy binary cutoff (`mixtureInput > 0.1 ? 1 : 0`). When enabled on the 24 piston
aircraft:
- `mixtureInput <= 0.10` cuts fuel flow and power (`0.0`).
- **Auto mixture (`autoMixtureControl: true`, 17 types):** Bendix-Stromberg/SU
  pressure carburetors and Bosch/Junkers direct injection compensate for air
  density `σ`: `>= 0.80` is **AUTO RICH** (`1.0` power, `1.0` fuel scale),
  `0.50..0.75` is **AUTO LEAN** (`0.94` power, `0.85` fuel scale, slight thermal
  rise), and `0.10..0.50` tapers smoothly to lean cutout below `0.20`.
- **Manual mixture (`autoMixtureControl: false`, 7 types):** equivalence ratio
  `φ_eq = mixtureInput / max(0.20, σ)` keeps sea-level takeoff/cruise (`σ >= 0.92`,
  `mixtureInput >= 0.80`) on the exact `1.0` plateau (`BestPowerMixture = 0.85`),
  loses power and burns excess fuel when left overly rich at altitude (tapering to
  `RichCutoutRatio = 2.4`), recovers `1.0` power when leaned to `~0.85·σ`, saves ~15%
  fuel flow at `BestEconomyMixture ~ 0.65·σ`, and cuts out below `LeanCutoutRatio = 0.45`.
  Keyboard (`I`/`O`, `U` supercharger) and HOTAS bindings/HUD indicators update
  zero-allocation via `HudEngineGaugeModel` and `HudEnginePanel`.

### Propeller

Two fidelity levels, selected per aircraft:

1. **Map-based:** `C_T(J, β)` and `C_P(J, β)` tables with `J = V / (n D)`.
   Thrust `T = C_T ρ n² D⁴`. Cheap, stable, adequate for most aircraft.
2. **Blade-element theory:** per-blade section lift/drag integrated over the disc;
   used for the advanced/study model and for validating (1).

Both produce thrust, torque (→ rolling moment on the airframe), slipstream, and — when a
`propellerInertiaKgM2` is declared — a gyroscopic precession moment `ω × L_prop` that
couples pitch and yaw rate into a roll/yaw reaction (spec 0012 step 2).

The power-limited model (`T = clamp(η·P/V_eff, 0, T_static)`, §4 *Multiple engines*)
uses a constant propeller efficiency `η` by default. An optional per-engine
**efficiency schedule** `propellerEfficiencySchedule` (rows `[J, η]` over the advance
ratio `J = V/(n·D)`, linearly interpolated and clamped outside the table) replaces the
constant with `η(J)` at the current rpm and propeller diameter, with a smooth (C1) blend
into the static-thrust cap below 45 m/s so a schedule whose η→0 at J→0 still gives the
static thrust at the start of the take-off roll. A real propeller's efficiency is zero at
J=0, peaks near the design J and falls toward the windmill; a single constant (0.85)
over-predicts the low-speed climb (the Spitfire XIV Griffon climbs at J≈0.62 where the
Rotol five-blade is ~0.76, so the constant over-predicted the initial climb by 7.7 %).
Absent the key the constant is used, byte-identical (every golden trajectory and take-off
unchanged). The evaluation is deterministic and allocation-free.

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
Q_i = P_i / ω_prop,i,   ω_prop,i = max(RPM_i · propellerGearRatio_i, 1) · 2π / 60
```

`s_i` is +1 for `cw`, −1 for `ccw`, 0 when no rotation is declared; `propellerGearRatio`
defaults to `1.0` for legacy bit-identity (set to real reduction ratios `0.42–0.69` on
opted-in piston aircraft). Two additional opt-in propeller couplings (default `0.0`) model
takeoff/climb power asymmetry:
- **`pFactorStrength`:** asymmetric blade angle-of-attack yaw/pitch moment proportional to
  `pFactorStrength · s_i · T_i · R · clamp(V / 10, 0, 1)` acting through `sin(α)` (yaw)
  and `sin(β)` (pitch).
- **`slipstreamSwirlFactor`:** for centreline propellers (`SlipstreamReachesTail`), helical
  wake swirl angle `Δβ_swirl = clamp(−slipstreamSwirlFactor · s_i · Q_i / (2 q_slip A_disc R), −0.35, 0.35)`
  acting on the vertical tail at `q_fin = q̄ + tailPropwashFactor · T_i / A_disc`.

Thrust, moment and fuel burn are summed over engines; the same RPM lag, manifold, boost and
thermal model runs per engine. One throttle/mixture/radiator input stays linked to all engines, with
per-engine overrides in the simulator API for AI and tests. A seized engine that is not
feathered windmills with disc drag `½ρV²(πD²/4)·0.12`; feathering drops it to `0.015`
(estimates). A *running* engine with a closed throttle also drags its propeller (spec 0070):
`min(½ρV²·A_disc·0.12·(1 − (20/V)³), P_friction / (0.6 V))`, nothing below 20 m/s, fading out as
power rises to 13 % of rated. Combat hits map to the nearest engine by body position; the single-engine
zone rule is unchanged when the aircraft has no `engines`.

### Turbojet (spec 0011 S3, Jumo 004B class)

An engine with `engines[].type: "jet"` uses `Propulsion/JetEngineModel.cs` instead of the
piston `EngineModel`; absent `type` (or `"piston"`) is the pre-S3 path, byte-identical. Both
implement `IEngineModel`, so the simulator never branches on the concrete type in the hot
path. The turbojet is a spool model, not a thermodynamic one (Jumo 004B data, cited in the
source; estimates marked):

- **Spool.** `RPM → idle + (max−idle)·throttle` through a first-order lag whose time constant
  is longer at low rpm (9 s at idle → 3 s at max, derived from the published idle→full time of
  ~15 s) plus a 500 rpm/s acceleration cap. Measured idle→full (95 %) is **15.3 s**.
- **Thrust.** `T = T_static·(rpm/max)² · σ · g(M)`, `T_static` and idle/max rpm from the data
  (8.8 kN at 8,700 rpm, idle 3,000 rpm), `σ = ρ/ρ₀` (mass flow ∝ density), `g(M) = max(0,
  1 − 0.5·M)` (linear ram-drag estimate). Measured static 8,800 N; vs altitude 8,800 / 6,531 /
  4,739 / 3,350 N at 0 / 3 / 6 / 9 km; vs Mach 8,800 / 7,920 / 7,040 / 6,160 / 5,280 N at
  M = 0 / 0.2 / 0.4 / 0.6 / 0.8.
- **Handling.** Advancing the throttle faster than 0.1/s below 6,000 rpm, or above 6,000 m,
  flames the engine out (Me 262 manual: the control unit only operates above 6,000 rpm; key.aero:
  above ~6,000 m any throttle change can flame out). A flamed-out engine makes no thrust, spools
  to the windmill rpm and makes only windmill drag; it relights only below 4,000 m and above
  50 m/s after a 3 s delay (key.aero: relight only below ~4,000 m).
- **Abuse.** Sustained over-temperature (EGT > 750 °C, turbine limit ~775 °C = 1,427 °F) or
  overspeed (rpm > max) for 60 s seizes the engine through the existing `Seized` hook — no new
  damage system.
- **Fuel.** `burn = TSFC·thrust + idle flow`, TSFC = 1.43 kg/(daN·h) (Deutsches Museum 143 kg/kNh)
  derived from the data's full-throttle flow and static thrust, plus a small idle flow (estimate).
  Full static thrust burns 0.352 kg/s (0.342 from TSFC + 0.01 idle).

Per-engine state (RPM, flamed-out) is carried by the existing multi-engine snapshot block
(ADR-0012 addendum: the feathered byte's bit 1 is the flamed-out flag, byte-compatible).

### Internal fuel mass properties

Optional `fuelTanks` declare `name`, `capacityKg`, `arm: [x, y, z]` (metres,
forward/right/down), `initialKg` (defaults to capacity) and `drainGroup` (ascending,
equal groups drain proportionally). Initial loads sum to `fuelMassKg`. Optional
`fixedPayloadKg` is non-burning reference load, separate from empty mass. The existing
drop-tank-first policy runs before internal drain groups. Tank loading is reconstructed
from total internal fuel so it needs no extra per-tank replay state.

The initial-load CoG coincides with the airframe datum and its tensor is the declared
diagonal inertia. Subtract burned fuel point masses from that reference tensor, then
use the parallel-axis theorem to move the complete tensor to the current CoG.
Forces and recoil use current moment arms; translation is integrated at the
CoG but the published pose remains at the fixed datum. External stores retain their
separate gravity-moment approximation and do not enter this internal inertia tensor.
Aircraft without tanks keep the legacy dynamics.

## 5. Atmosphere and turbulence

ISA up to 20 km: temperature lapse, pressure, density, speed of sound. The
simulator computes the airflow **relative to the air mass**: a mean wind vector
(`AircraftSimulator.WindVelocityEnu`, set from the weather) plus an optional
three-component Dryden gust (`TurbulenceIntensity`, 0…1) are subtracted from the
ground velocity before α, β, `q̄`, Mach and thrust are evaluated. The seeded,
allocation-free filters use `τ = L/V`, where `V` excludes the gust itself, and the
bilinear transform at each 240 Hz step. The longitudinal filter has one pole;
the lateral and vertical filters have a repeated pole and a zero. The low-altitude
horizontal axes follow the mean wind (or relative track in still air); AGL selects
boundary-layer or free-air scale lengths and RMS intensities. See
[spec 0012](../specs/0012-flight-model-realism.md) for the severity mapping and
transition. Multiplayer sends weather parameters and seed, not gust samples.

**Weather presets (spec 0012 step 7)** drive that wind/turbulence field from data
(`game/assets/weather/presets.json`, loaded and validated by the engine-free
`Atmosphere/Weather.cs`; the default `calm` is zero wind/turbulence, so the pre-spec
trajectory is byte-identical). Each preset supplies:

- a **surface wind** at the 10 m reference height: a speed and a meteorological
  *from* direction (degrees clockwise from true north; the wind vector is the
  direction the air moves *toward*, `east = −speed·sin θ`, `north = −speed·cos θ`);
- a **Hellmann wind-shear** power law `V(h) = V₁₀·(h/10)^α` with the exponent
  `α ≈ 1/7` over open terrain, held constant above a per-preset **gradient height**
  (the gradient wind; no Ekman veer);
- a **turbulence-intensity** profile `I(h) = floor + (surface − floor)·exp(−h/scale)`,
  strongest in the surface boundary layer and fading to a free-air floor with height
  (the qualitative shape of the MIL-HDBK-1797 / MIL-F-8785C low-altitude curve).

The game layer samples the preset **once per tick** at each aircraft's height above
ground level and sets `WindVelocityEnu = preset.WindAt(agl)` and
`TurbulenceIntensity = preset.TurbulenceAt(agl)` on every aircraft (player, wingmen,
bandits, bombers, formation members). The evaluation is allocation-free and
**deterministic**: the power law uses `DeterministicMath.Pow` and the turbulence decay
uses `DeterministicMath.Exp` — project-owned polynomial implementations (Cody–Waite
ln2 reduction + Taylor for `Exp`, mantissa split + 2·atanh series for `Log`,
`Exp(y·Log x)` for `Pow`; ≤ 3e-16 relative vs `System.Math`, no FMA, no libm) — so a
Linux server and a Windows client compute the same wind from the same preset and the
predicted sim does not drift. The AGL is `MSL altitude − IGroundSurface.HeightAt(x,y)`;
both the server and the client use the same `AirfieldSurface` height source, so for the
same position they compute the same AGL (the wind stays a boundary-layer quantity
referenced to the surface). Single player selects a preset with `--weather <preset>`
(default `calm`) plus optional `--wind <kmh>@<deg>` and `--turbulence <0..1>` manual
overrides.

**Multiplayer (server-owned).** The server picks the preset and a per-session
turbulence seed and sends both in a new reliable `TypeWeather` message after the
welcome (the existing welcome/snapshot layouts are byte-identical). The per-aircraft
gust seed is `WeatherSeed.DeriveAircraftSeed(sessionSeed, playerId)`, so the client's
predicted aircraft uses the same gust stream as the server's authoritative copy and
prediction does not drift (guarded by a bit-identical prediction test and a
different-seed negative test). Because the wind evaluation is deterministic and both
sides sample at the same AGL from the same height source, the server and the
client-predicted sim stay bit-identical for the same inputs.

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
(quadratic spring force) and additional jounce damping; during oleo extension
(`compressionRate <= 0`), `GearLeg.ReboundDampingMultiplier` (default `1.0` = symmetric;
calibrated `2.0–6.0` on landing-tuned types) scales dashpot damping to arrest landing
rebounds. Beyond nominal stroke the spring retains the stop's terminal tangent; another
quarter of nominal travel is available for elastic stop/tyre deformation.
Support is `max(0, spring + damping)`: a light/rebounding wheel cannot pull
against the runway or generate tyre grip from a tensile load.

Rolling resistance and braking oppose wheel-frame longitudinal motion. `Controls` supports
independent left/right wheel brakes (`BrakeLeft`, `BrakeRight`, `Q`/`E` and HOTAS toe-brake
axes/buttons) routed to port (`Y < 0`) and starboard (`Y > 0`) braked legs, with exact
fallback to symmetric `Controls.Brake` when both `BrakeLeft == 0` and `BrakeRight == 0`.
Cornering force is linear in `tan(slip angle)` up to a shared saturation near 7 degrees,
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

**Runway surface ([ADR-0018](../adr/0018-inertial-translational-integration.md)).** The
theatre heightmaps are whole-metre `int16` grids, so a runway that follows the bilinear DEM has
0 %↔4 % slope kinks every 25 m cell (a ~1.6 m/s wheel impact every 0.6 s at 40 m/s). Airfield
strips therefore sit on a graded deck: `RunwayGradeProfile` smooths the terrain under the paved
width (12.5 m stations, ≈ σ 56 m), interpolates C¹, has no crossfall and stays ≥ 0.25 m above the
DEM; `GradedAirfieldGround` (used by the game's `AirfieldSurface`, and so by the globe contact
patches too) blends it back to terrain across the 22 m shoulders, and the visual strip uses the
same profile.

**Survivable contact is not ignition.** Health lost to gear overload/collapse, airframe scrape and
prop strikes is tracked as `AircraftSimulator.GroundContactDamage` and excluded from the
engine/fuel blend that drives fire; a fatal crash still burns. Blade-tip contact is a prop strike,
never a fatal impact.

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

This is the design target, not the shipped model (see [`../damage.md`](../damage.md)). The
decision is [ADR-0017](../adr/0017-airframe-damage-and-ground-contact.md) (proposed) and
the rollout is [spec 0027](../specs/0027-airframe-damage-and-ground-contact.md).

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
                  optional per-engine engines[] (position, axis, rotation, power,
                  type: "piston" default | "jet")
aero.csv          alpha, mach, CL, CD, Cm, ...   (1-D: alpha,cl,cd,cm; 2-D: alpha,mach,cl,cd,cm)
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

## 11. Formation AI

Formation planning is engine-free under `src/IronSkies.FlightModel/Ai/`; gameplay only
feeds the resulting `Controls` to each `AircraftSimulator`.

- `formations.json` owns validated slot layouts. Combat-box slot spacing is scaled from
  the aircraft wingspan; stream scatter uses the explicit `DeterministicRandom` seed.
- `FormationLeaderPilot` follows route waypoints with bounded bank/climb and throttle
  airspeed control. `FormationSlotPilot` keeps station in the leader frame with separate
  longitudinal, lateral and vertical loops plus turn-geometry speed feed-forward.
- `Formation` owns stable slot assignment, deputy succession, squadron-local close-up and
  deterministic separation target offsets. Combat-box close-up stays within lateral lanes,
  begins from each survivor's current leader-relative station and interpolates to the
  compacted target while the new leader commands 80% route speed for 30 s. Close pairs
  receive separation-aware vertical target clearance; controls remain bounded pilot
  commands.
- A stream is a route-following column rather than a rigid leader-frame shape. `Formation`
  preallocates a 300 s historical leader-track ring and samples it by metres along track,
  with a succession graft while the promoted leader records its own path. This avoids
  rotating a kilometre-scale longitudinal offset during turns.
- The C-47 formation profile uses a 15-degree leader bank, stronger slot roll response and
  temporary recovery gain because its outer slots otherwise reach full throttle. The
  profile is loaded from `formations.json` by aircraft id; an absent profile defaults to
  20 degrees, 3.5 roll gain, 1.0 recovery gain and zero extra clearance. The loader
  validates every authored value, and aircraft FDM data is unchanged.
- Geometry, pilots, track history and scratch buffers are allocated at construction;
  `Compute` is allocation-free.
- The authoritative simulation runs the same formation tick in single-player and on the
  server. Clients only present interpolated states; no formation wire messages are added.
- The headless formation test injects only ordinary damage at leader loss. AI never sets
  aircraft position, orientation, velocity or acceleration directly.

## 12. Manual stick shaping, network & replay (Spec 0023 Phase 5)

- **Manual stick shaping (`Input/StickResponse.cs`):** Player control inputs in `Main.cs`
  and `MultiplayerMain.cs` pass through monotonic cubic-linear expo
  `ApplyExpo(x, expo) = (1 − expo)·x + expo·x³` (`GameSettings.StickExpo`, default
  `DefaultStickExpo = 0.30`) and per-axis 1-pole `FilterAxis` smoothing (`τ` = `0.11 s`
  elevator, `0.08 s` aileron, `0.12 s` rudder) for fine center precision without sluggish
  lag or pilot-induced oscillation. AI pilots (`TakeoffPilot`, `FormationLeaderPilot`,
  `FormationSlotPilot`) bypass manual stick shaping.
- **Network input protocol (`NetProtocol.TypeInputBrakes = 15`):** Carries all three trim
  axes, differential wheel brakes (`BrakeLeft`, `BrakeRight`), and store flags (`75` bytes);
  `TryDecodeInputBrakes` falls back to legacy types `14` (`TypeInputTrim`), `12`
  (`TypeInputStores`), and `1` (`TypeInput`) with differential brakes defaulting to `0.0`.
- **Replay codec (`ReplayCodec` `Version6`):** Encodes `Version6` whenever any frame sets
  `BrakeLeft` or `BrakeRight` non-zero, preserving `Version1..Version5` bit-identity when
  differential brakes are unused.
