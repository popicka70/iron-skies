# Flight Handling, Stability, and Envelope Audit (Spec 0023 Research)

**Date:** 2026-12-08  
**Branch:** `feature/0023-flight-handling-research`  
**Scope:** Quantitative baseline measurement, 6-DOF architecture audit, root-cause diagnosis, and physics/schema design for Spec 0023 (*Advanced Flight Characteristics & Stability*). Zero production code or aircraft data files modified in this research phase.

---

## 1. Executive Summary

Quantitative measurements across all **26** flyable aircraft in `game/assets/aircraft/` (with deep dynamic characterization on **17** representative single-engine fighters, heavy twins, 4-engine bombers, and twin-jet aircraft) confirm and explain every handling issue raised by the owner:

1. **Fast banking opposite propeller torque in hands-off cruise:**
   - Every aircraft with a net non-zero propeller `rotation` banks steadily opposite prop spin when flown hands-off with neutral controls and neutral trim (`0019` trim = 0). At `2,000 m` / `80% Vmax` cruise: `bf109-k4` (`cw`) rolls at **`-5.13 °/s`** (`-49.9°` bank in `10 s`), `bf109-g6` (`cw`) at **`-4.29 °/s`** (`-41.9°` in `10 s`), `spitfire-mk14` (`ccw`) at **`+3.27 °/s`** (`+32.1°` in `10 s`), `spitfire-mk9` (`cw`) at **`-2.55 °/s`** (`-25.0°` in `10 s`), `p47d-25` at **`-2.29 °/s`**, `p51d-25` at **`-2.27 °/s`**, and same-hand twins `bf110-g4` / `mosquito-fb6` at **`-1.72` / `-1.62 °/s`**.
   - **Why:** The simulator applies full shaft reaction torque `Q_i = -s_i · P_i / ω_engine` around `+X`, while the airframe is **100% geometrically and aerodynamically symmetrical** (zero engine cant, zero vertical fin offset, zero differential wing wash-in, zero fixed ground-rigged trim tabs, zero P-factor/slipstream swirl). Eight fighters (`spitfire-mk9`, `spitfire-mk14`, `bf109-g6`, `bf109-k4`, `fw190-a8`, `fw190-d9`, `typhoon-1b`, `tempest-v`) also have `trim.aileron = false` under Spec 0019 (historically accurate — ground-set tabs only), so pilots **cannot trim out roll torque in flight at all**. Even worse, roll rate from torque worsens by **~30–35% at 5,000 m** because aerodynamic roll damping scales with $\rho V \propto \sqrt{\sigma}$ while supercharged engine torque stays near sea-level values. Meanwhile, `fw190-a8`, `fw190-d9`, and `tempest-v` currently disable torque (`"rotation": "none"`), and `lancaster-b1` fakes counter-rotation (`cw,ccw,cw,ccw`), to avoid takeoff/cruise roll issues.

2. **Excessive wobbling / oscillation during harder turns:**
   - **17 of 17** tested aircraft **fail MIL-F-8785C Level 1 Dutch roll damping ($\zeta_d \ge 0.19$)**. Fighters measure $\zeta_d \approx \mathbf{0.060\text{--}0.144}$ (`bf109-g6`: `0.060`, `me262-a1a`: `0.061`, `spitfire-mk14`: `0.077`, `bf109-k4`: `0.079`, `spitfire-mk9`: `0.081`, `p51d-25`: `0.087`, `fw190-a8`: `0.090`).
   - Four standard lateral-directional cross/damping derivatives (**`ClR`**, **`CnP`**, **`CyR`**, **`CyP`**) and longitudinal downwash-lag damping (**`CmAlphaDot`**) are **absent** from `AircraftSimulator.cs`. Uncoordinated turns at `85% Vmax` (`3.0 G`) exhibit **`3.2°–6.1°` sideslip spikes** and sustained `0.5–1.2 Hz` oscillations.
   - **High-speed linear roll rate & control hyper-sensitivity:** Because `ClAileronPerRad` and `CmElevatorPerRad` are constant with speed, steady roll rate scales linearly with TAS (`bf109-k4` reaches **`161.5 °/s`** and `spitfire-mk9` **`103.8 °/s`** at `700 km/h` IAS — the opposite of historical aileron stiffening), while pitch/yaw control authority grows as $q \propto V^2$. Combined with a `0.25 s` first-order input lag (`k = 4.0 * dt` in `Main.cs`), pilots over-control and excite lightly damped modes.
   - **Discontinuous, oversized stall wing-drop:** Across all 26 aircraft, `WingDropStrength` is **1.18×–4.67×** full aileron authority (`me262-a1a` **4.67×**, `typhoon-1b` **4.44×**, `fw190-a8` **3.60×**, `spitfire-mk9` **3.33×**, `bf109-g6` **3.00×**) and flips sign **discontinuously at `beta = 0`** (`beta > 0 ? 1 : -1`). Brushing `alpha_stall` in a hard turn triggers violent `120–184 °/s` snap-roll/yaw departures (`mosquito-fb6`, `p38j`, `bf110-g4`, `me262-a1a`).

3. **Full performance envelope gaps (takeoff, landing, stall, altitude, Mach):**
   - **Stall:** Zero pre-stall buffet warning (`buffetStrength` activates only *above* `alpha_stall`); no high-AoA control washout (`ClAileron`, `CmElevator` stay 100% effective at `alpha = 30°`); `mosquito-fb6` `CL_max` (`1.063`) is abnormally low.
   - **Altitude & propulsion:** Only `spitfire-mk14` uses `propellerEfficiencySchedule` and only `spitfire-mk14` + `mosquito-fb6` use `superchargerGears` (24/26 aircraft use single interpolated power tables and constant `propellerEfficiency`); `PropwashTailFactor` is `0.0` on **21/26** aircraft. Longitudinal phugoid is lightly damped (`263–296 m` altitude excursion on piston fighters; **`1,716 m`** on `me262-a1a` due to speed-invariant jet thrust). `JetFlameoutThrottleRatePerSec = 0.5/s` risks spurious runway/low-RPM flameouts under abrupt HOTAS throttle input.
   - **Takeoff & landing:** `AeroModel` has **no `CmFlapsPerUnit` and no `CmGear`** (deploying flaps/gear produces zero aerodynamic pitching moment, shifting `alpha` by `1.3°–1.6°` and causing `4.4–8.1 m/s` ballooning); wheel braking is a single symmetric scalar (no differential left/right braking).

---

## 2. 6-DOF Architecture Audit vs Standard Flight Mechanics

Inspection of `src/IronSkies.FlightModel/` (`Dynamics/AircraftSimulator.cs`, `Aero/AeroModel.cs`, `Aero/AeroTable.cs`, `Propulsion/EngineModel.cs`, `Propulsion/JetEngineModel.cs`, `Aircraft/AircraftDefinition.cs`, `Aircraft/AircraftLoader.cs`, `Control/TakeoffPilot.cs`, `Ai/FormationLeaderPilot.cs`, `Ai/FormationSlotPilot.cs`) and `game/scripts/Main.cs`:

### 2.1 Implemented Equations of Motion

Body frame is standard FRD (`+X` forward, `+Y` right, `+Z` down); world frame is ENU (`+X` east, `+Y` north, `+Z` up), integrated via semi-implicit Euler at fixed `240 Hz` (`dt = 1/240 s`, zero heap allocations per step, deterministic polynomial math via `DeterministicMath`).

**Translation (`AircraftSimulator.cs` lines 471–565, 646–652):**
- Air-relative velocity: $\mathbf{V}_{\text{air}} = \mathbf{V}_b - q^{-1}(\mathbf{W}_{\text{ENU}} + \mathbf{g}_{\text{Dryden}})$, $\alpha = \text{atan2}(w_{\text{air}}, u_{\text{air}})$, $\beta = \text{atan2}(v_{\text{air}}, \sqrt{u_{\text{air}}^2 + w_{\text{air}}^2})$.
- Dynamic pressure: $\bar{q} = \frac{1}{2}\rho V_{\text{air}}^2$; wing propwash $\bar{q}_{\text{wing}} = \bar{q} + k_{\text{pw}} \frac{T_{\text{prev}}}{S}$.
- Aerodynamic forces:
  - $L = \bar{q}_{\text{wing}} S C_L(\alpha, \delta_e, \delta_f, h/b, M)$ along $\hat{\mathbf{e}}_L = \text{norm}(w, 0, -u)$
  - $D = \bar{q}_{\text{wing}} S C_D(\alpha, \delta_f, \delta_g, \delta_{\text{rad}}, h/b, M) + \bar{q} (C_D A)_{\text{stores}}$ along $-\hat{\mathbf{V}}_{\text{air}}$
  - $Y = \bar{q} S (-C_{Y_\beta} \beta)$ along $+Y$ (missing $C_{Y_p}\hat{p}$, $C_{Y_r}\hat{r}$, $C_{Y_{\delta_r}}\delta_r$)
- Propulsion force: $\mathbf{F}_T = \sum_i T_i \hat{\mathbf{a}}_i$, where $T_i = \text{clamp}(\eta_i(J) P_i / V_{\text{eff}}, 0, T_{\text{static},i})$ (piston) or $T_{\text{static},i}(N/N_{\max})^2 \sigma^k (1 - c_r M)$ (jet).

**Rotation (`AircraftSimulator.cs` lines 521–668):**
$$\mathbf{I}\dot{\boldsymbol{\omega}} + \boldsymbol{\omega} \times (\mathbf{I}\boldsymbol{\omega} + \mathbf{L}_{\text{prop}}) = \mathbf{M}_{\text{aero}} + \mathbf{M}_{\text{engine}} + \mathbf{M}_{\text{stores}} + \mathbf{M}_{\text{gear}}$$

Non-dimensional aerodynamic moments (`lines 568–628`):
- Roll: $C_l = C_{l_\beta}\beta + C_{l_{\delta_a}}\delta_a + C_{l_{\delta_r}}\delta_r + C_{l_p}\hat{p} + \Delta C_{l,\text{buffet}} + \Delta C_{l,\text{wingdrop}}$
- Pitch: $C_m = C_{m,\text{table}}(\alpha, M) + \Delta C_{m,\text{tuck}}(M) + C_{m_{\delta_e}}\delta_e + C_{m_q}\hat{q} + \Delta C_{m,\text{buffet}}$
- Yaw: $C_n = C_{n_\beta}\beta + C_{n_{\delta_r}}\delta_r + C_{n_{\delta_a}}\delta_a + C_{n_r}\hat{r}$

### 2.2 Structural Gaps vs Standard 6-DOF Stability & Control Theory

| Axis / Subsystem | Implemented in `IronSkies.FlightModel` | Standard 6-DOF / WW2 Flight Physics Gap |
| --- | --- | --- |
| **Propulsion asymmetry** | Axial shaft reaction torque $-s_i (P_i / \omega_{\text{engine}}) \hat{\mathbf{a}}_i$; $\mathbf{L}_{\text{prop}} = s_i I_{\text{prop}}\omega_{\text{engine}}\hat{\mathbf{a}}_i$ | Uses engine RPM rather than prop-shaft RPM (`propRatio`); no P-factor (asymmetric blade lift with $\alpha$/$\beta$), no helical slipstream swirl torque on vertical fin, no thrust-line side-cant or down-thrust (`thrustAxis` exists per engine but is `[1,0,0]` everywhere). |
| **Airframe rigging / fixed tabs** | Zero fixed aerodynamic offsets ($C_{l_0}=0$, $C_{n_0}=0$, no fin incidence or differential wing wash-in) | Real WW2 aircraft used fixed fin incidence/camber, engine cant, differential wing incidence, and ground-adjustable aileron/rudder trim straps to fly hands-off at cruise. |
| **Lateral-directional dynamics** | Only $C_{l_\beta}, C_{l_p}, C_{l_{\delta_a}}, C_{l_{\delta_r}}$ and $C_{n_\beta}, C_{n_r}, C_{n_{\delta_r}}, C_{n_{\delta_a}}$ and $C_{Y_\beta}$ | Missing **$C_{l_r}$** (roll due to yaw rate), **$C_{n_p}$** (yaw due to roll rate, $\propto C_L$), **$C_{Y_r}$** (fin side force due to yaw rate), **$C_{Y_p}$**, and **$C_{Y_{\delta_r}}$** (rudder side force). |
| **Longitudinal dynamics** | Static $C_m(\alpha)$ + pitch damping $C_{m_q}\hat{q}$ | Missing **$C_{m_{\dot{\alpha}}}$** (wing downwash lag at tail, typically 25–40% of pitch damping) and **flap/gear pitching moments** ($C_{m_{\delta_f}}, C_{m_{\text{gear}}}$). |
| **High-speed control forces** | Constant $C_{l_{\delta_a}}, C_{m_{\delta_e}}, C_{n_{\delta_r}}$ at all $\bar{q}$ and $M$ | Missing **control-force / aeroelastic stiffening** with $\bar{q}$ (pilot stick-force limit / hinge moment $C_h$) and **Mach control-effectiveness roll-off**. Roll rate grows linearly without bound as $V \to \infty$. |
| **Stall & spin physics** | Sharp activation at $|\alpha| > \alpha_{\text{stall}}$: flat-plate blend + sinusoid buffet + signum wing drop | No **pre-stall buffet** below $\alpha_{\text{stall}}$; **discontinuous $\text{sgn}(\beta)$ wing drop** at `1.2×–4.7×` aileron authority; zero control surface **high-$\alpha$ washout**; no pro-spin autorotation coupling. |
| **Player stick filtering (`Main.cs`)** | `_elevator += (pitch - _elevator) * 4.0 * dt` (`τ = 0.25 s` uniform lag) | Same slow lag on roll/pitch/yaw; no non-linear stick sensitivity curve / high-speed authority shaping. |

---

## 3. Baseline Quantitative Measurements

All measurements below were executed directly against the compiled `IronSkies.FlightModel.dll` at `240 Hz` (`dt = 1/240 s`) in ISA calm air, clean configuration (`gear = 0`, `flaps = 0`), with neutral roll/yaw inputs and neutral `0019` trim (`Trim = 0`). Standard aerospace sign convention is used: **`+p` / `+bank` = right wing down**, **`+r` = nose right**, **`+beta` = relative wind from right (nose left of flight path)**.

### 3.1 Hands-Off Cruise Banking (17 Representative Types at 500 m & 5,000 m, 80% Vmax)

| Aircraft | Alt (m) | IAS (km/h) | TAS (km/h) | Thr | $p_{1s}$ (°/s) | $\phi_{5s}$ (°) | $\phi_{10s}$ (°) | $\phi_{30s}$ (°) | $\beta_{10s}$ (°) | $\Delta\psi_{10s}$ (°) | EngRoll (N·m) | AeroRoll (N·m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `spitfire-mk9` | 500 | 413.2 | 423.3 | 0.48 | **−2.28** | −11.31 | **−22.37** | −59.06 | −0.060 | −4.03 | −3,161.6 | +3,159.1 |
| `spitfire-mk9` | 5,000 | 380.4 | 490.7 | 0.50 | **−2.97** | −14.67 | **−29.16** | −77.00 | −0.062 | −4.64 | −3,011.3 | +3,015.7 |
| `spitfire-mk14` | 500 | 438.7 | 449.5 | 0.53 | **+2.95** | +14.64 | **+28.98** | +74.97 | +0.069 | +4.83 | +4,343.8 | −4,338.5 |
| `spitfire-mk14` | 5,000 | 386.5 | 498.5 | 0.56 | **+3.73** | +18.34 | **+36.48** | +92.95 | +0.079 | +5.79 | +3,835.6 | −3,841.7 |
| `bf109-g6` | 500 | 436.2 | 446.9 | 0.50 | **−3.68** | −18.09 | **−35.93** | −106.78 | −0.077 | −6.19 | −2,825.8 | +2,835.0 |
| `bf109-g6` | 5,000 | 405.1 | 522.6 | 0.51 | **−4.98** | −24.23 | **−48.43** | −121.35 | −0.075 | −7.21 | −2,812.3 | +2,823.7 |
| `bf109-k4` | 500 | 459.2 | 470.4 | 0.55 | **−4.80** | −23.49 | **−46.68** | −124.28 | −0.086 | −8.06 | −3,849.3 | +3,844.9 |
| `bf109-k4` | 5,000 | 393.6 | 507.7 | 0.60 | **−6.00** | −29.16 | **−58.31** | −140.44 | −0.098 | −9.79 | −3,293.5 | +3,272.1 |
| `fw190-a8` *(none)* | 500 | 433.5 | 444.1 | 0.57 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `fw190-d9` *(none)* | 500 | 456.9 | 468.1 | 0.56 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `p51d-25` | 500 | 429.2 | 439.7 | 0.47 | **−1.96** | −9.69 | **−19.23** | −52.40 | −0.053 | −3.40 | −2,913.3 | +2,911.1 |
| `p51d-25` | 5,000 | 409.0 | 527.6 | 0.48 | **−2.74** | −13.54 | **−26.99** | −73.41 | −0.053 | −4.01 | −3,088.6 | +3,088.3 |
| `p47d-25` | 500 | 429.2 | 439.7 | 0.58 | **−2.06** | −10.15 | **−20.13** | −54.74 | −0.067 | −4.11 | −4,989.2 | +4,990.7 |
| `p47d-25` | 5,000 | 387.5 | 499.9 | 0.61 | **−2.83** | −13.86 | **−27.60** | −73.88 | −0.076 | −5.25 | −4,901.9 | +4,904.2 |
| `p38j` *(ccw,cw)* | 500 | 404.9 | 414.8 | 0.56 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `typhoon-1b` | 500 | 469.9 | 481.3 | 0.61 | **+1.70** | +8.36 | **+16.57** | +46.04 | +0.047 | +2.92 | +4,344.9 | −4,344.7 |
| `typhoon-1b` | 5,000 | 391.3 | 504.8 | 0.82 | **+2.27** | +11.15 | **+22.18** | +60.70 | +0.068 | +4.10 | +3,856.0 | −3,856.2 |
| `tempest-v` *(none)* | 500 | 447.9 | 458.9 | 0.57 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `mosquito-fb6` | 500 | 405.1 | 415.0 | 0.55 | **−1.50** | −7.27 | **−14.61** | −41.06 | −0.071 | −3.39 | −6,546.2 | +6,514.2 |
| `mosquito-fb6` | 5,000 | 353.2 | 455.6 | 0.58 | **−1.86** | −9.11 | **−18.51** | −52.07 | −0.080 | −4.18 | −5,787.2 | +5,684.2 |
| `bf110-g4` | 500 | 368.3 | 377.3 | 0.57 | **−1.57** | −7.68 | **−15.35** | −42.23 | −0.084 | −3.68 | −6,575.0 | +6,583.1 |
| `bf110-g4` | 5,000 | 325.7 | 420.2 | 0.62 | **−2.04** | −10.04 | **−20.24** | −55.50 | −0.098 | −4.73 | −6,117.5 | +6,108.3 |
| `b17g` | 500 | 306.1 | 313.6 | 0.60 | **−0.31** | −1.55 | **−3.15** | −9.64 | −0.051 | −1.05 | −11,829.3 | +11,867.0 |
| `b17g` | 5,000 | 272.9 | 352.0 | 0.65 | **−0.43** | −2.12 | **−4.34** | −13.45 | −0.063 | −1.42 | −11,590.6 | +11,624.4 |
| `lancaster-b1` *(alt)* | 500 | 332.8 | 341.0 | 0.65 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `me262-a1a` *(jet)* | 500 | 653.5 | 669.4 | 0.67 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |
| `ar234-b2` *(jet)* | 500 | 564.5 | 578.3 | 0.68 | 0.00 | 0.00 | 0.00 | 0.00 | 0.000 | 0.00 | 0.0 | 0.0 |

**Remaining 9 aircraft at 2,000 m, 80% Vmax:**

| Aircraft | Prop Rotation | TAS (km/h) | Thr | $p_{1s}$ (°/s) | $\phi_{10s}$ (°) | $\phi_{30s}$ (°) | EngRoll (N·m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `a20g` | `cw,cw` | 384.4 | 0.60 | −1.20 | −11.81 | −30.29 | −5,923.2 |
| `b24j` | `cw,cw,cw,cw` | 322.9 | 0.61 | −0.39 | −3.89 | −10.71 | −10,957.4 |
| `b25j` | `cw,cw` | 336.4 | 0.64 | −1.11 | −11.49 | −32.66 | −7,766.6 |
| `b26b` | `cw,cw` | 350.5 | 0.60 | −0.84 | −8.69 | −27.68 | −7,207.0 |
| `c47` | `cw,cw` | 280.2 | 0.57 | −0.31 | −3.30 | −12.79 | −5,240.3 |
| `halifax-b3` | `cw,cw,cw,cw` | 319.5 | 0.59 | −0.45 | −4.53 | −13.85 | −14,082.2 |
| `he111-h16` | `cw,cw` | 317.3 | 0.65 | −0.53 | −5.38 | −17.19 | −5,716.4 |
| `ju52-3m` | `cw,cw,cw` | 221.7 | 0.56 | −0.37 | −3.64 | −10.82 | −5,769.1 |
| `ju88-a4` | `cw,cw` | 344.7 | 0.52 | −0.71 | −6.72 | −17.40 | −4,996.9 |

**Spec 0019 Trim Authority Check (`2,000 m`, `80% Vmax`):**

| Aircraft | Cockpit Aileron Trim? | Cockpit Rudder Trim? | EngRoll (N·m) | Max Aileron Trim Moment (N·m) | Required Trim Fraction |
| --- | :---: | :---: | ---: | ---: | ---: |
| `spitfire-mk9` | `false` | `true` | −3,226.6 | 0.0 | **impossible in flight** |
| `bf109-g6` | `false` | `false` | −3,064.4 | 0.0 | **impossible in flight** |
| `p51d-25` | `true` | `true` | −3,129.5 | 8,992.5 | `0.348` (34.8% full trim) |
| `p47d-25` | `true` | `true` | −5,014.1 | 12,818.8 | `0.391` (39.1% full trim) |
| `mosquito-fb6` | `true` | `true` | −6,336.5 | 37,024.4 | `0.171` (17.1% full trim) |
| `b17g` | `true` | `true` | −11,896.3 | 52,185.8 | `0.228` (22.8% full trim) |

---

### 3.2 Modal Damping (Dutch Roll & Short Period) and Hard Turn Wobble (`2,000 m`, `85% Vmax`)

MIL-F-8785C **Level 1** flying-qualities targets for combat/maneuvering phases: Dutch roll **$\zeta_d \ge 0.19$** ($\zeta_d\omega_{nd} \ge 0.35\text{ rad/s}$); longitudinal short period **$\zeta_{sp} \ge 0.35$** ($\le 1.30$).

| Aircraft | $V$ (km/h) | DR $f_n$ sim (Hz) | DR $\zeta_d$ sim | DR $\zeta_d$ 2-DOF lin | SP $f_n$ sim (Hz) | SP $\zeta_{sp}$ sim | 3G Turn $\beta_{\max}$ (°) | 3G $p_{\text{p2p}}$ (°/s) | 3G $r_{\text{p2p}}$ (°/s) | 3.8G Turn Behavior |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `spitfire-mk9` | 477 | 0.931 | **0.081** ❌ | 0.124 | 1.051 | **0.245** ❌ | 5.67 | 1.85 | 3.42 | $\beta_{\max}=5.83^\circ$, $p_{\text{p2p}}=2.99^\circ$/s |
| `spitfire-mk14` | 502 | 0.939 | **0.077** ❌ | 0.119 | 0.984 | **0.225** ❌ | 3.46 | 0.99 | 1.13 | $\beta_{\max}=4.18^\circ$, $p_{\text{p2p}}=2.29^\circ$/s |
| `bf109-g6` | 512 | 0.859 | **0.060** ❌ | 0.096 | 0.446 | **0.197** ❌ | 3.37 | 1.70 | 1.87 | $\beta_{\max}=3.37^\circ$, $p_{\text{p2p}}=2.44^\circ$/s |
| `bf109-k4` | 512 | 0.917 | **0.079** ❌ | 0.096 | 0.452 | **0.197** ❌ | 5.68 | 2.09 | 2.79 | $\beta_{\max}=6.82^\circ$, $p_{\text{p2p}}=3.24^\circ$/s |
| `fw190-a8` | 483 | 0.940 | **0.090** ❌ | 0.130 | 0.956 | **0.315** ❌ | 4.30 | 0.84 | 1.53 | $\beta_{\max}=6.18^\circ$, $p_{\text{p2p}}=1.82^\circ$/s |
| `fw190-d9` | 532 | 1.017 | **0.086** ❌ | 0.128 | 1.028 | **0.316** ❌ | 3.96 | 0.62 | 1.28 | $\beta_{\max}=4.52^\circ$, $p_{\text{p2p}}=1.53^\circ$/s |
| `p51d-25` | 503 | 0.958 | **0.087** ❌ | 0.136 | 1.081 | 0.371 ✅ | 5.94 | 1.49 | 3.49 | $\beta_{\max}=6.37^\circ$, $p_{\text{p2p}}=2.55^\circ$/s |
| `p47d-25` | 489 | 1.108 | **0.127** ❌ | 0.177 | 1.319 | 0.380 ✅ | 3.92 | 1.02 | 0.69 | $\beta_{\max}=4.75^\circ$, $p_{\text{p2p}}=1.88^\circ$/s |
| `p38j` | 466 | 0.645 | **0.106** ❌ | 0.146 | 0.525 | **0.325** ❌ | 6.05 | 2.00 | 3.39 | **Snap departure:** $\beta=16.3^\circ$, $p_{\text{p2p}}=150^\circ$/s |
| `typhoon-1b` | 529 | 1.204 | **0.144** ❌ | 0.185 | 1.350 | **0.203** ❌ | 5.03 | 0.41 | 0.57 | $\beta_{\max}=5.73^\circ$, $p_{\text{p2p}}=1.33^\circ$/s |
| `tempest-v` | 521 | 1.188 | **0.122** ❌ | 0.181 | 1.257 | 0.434 ✅ | 0.46* | 0.24* | 0.16* | *(`cnAileron=0, clRudder=0`)* |
| `mosquito-fb6` | 456 | 0.670 | **0.108** ❌ | 0.153 | 0.633 | 0.433 ✅ | 3.18 | 0.75 | 1.40 | **Snap departure:** $\beta=82.7^\circ$, $p_{\text{p2p}}=120^\circ$/s |
| `bf110-g4` | 416 | 0.552 | **0.089** ❌ | 0.123 | 0.539 | 0.376 ✅ | 5.54 | 4.46 | 4.91 | **Snap departure:** $\beta=19.5^\circ$, $p_{\text{p2p}}=167^\circ$/s |
| `b17g` *(1.8G)* | 348 | 0.379 | **0.153** ❌ | 0.192 | over | ≥1.0 | 0.62 | 12.25 | 0.76 | — |
| `lancaster-b1` *(1.8G)* | 372 | 0.371 | **0.136** ❌ | 0.169 | over | ≥1.0 | 0.66 | 13.41 | 1.15 | — |
| `me262-a1a` | 727 | 0.680 | **0.061** ❌ | 0.078 | 0.607 | **0.293** ❌ | 2.31 | 1.87 | 1.83 | $\beta_{\max}=3.55^\circ$, $q_{\text{p2p}}=3.57^\circ$/s |
| `ar234-b2` | 621 | 0.456 | **0.054** ❌ | 0.080 | over | ≥1.0 | 2.55 | 3.84 | 2.18 | $\beta_{\max}=4.34^\circ$, $p_{\text{p2p}}=7.91^\circ$/s |

**Longitudinal Phugoid Test (`2,000 m`, `+15 m/s` perturbation, wings leveled, 60 s hands-off pitch):**
- `spitfire-mk9`: `2000.0..2263.4 m` (**263.4 m** excursion, `422.7..502.6 km/h`)
- `bf109-g6`: `2000.0..2293.9 m` (**293.9 m** excursion, `454.4..536.2 km/h`)
- `p51d-25`: `2000.0..2296.2 m` (**296.2 m** excursion, `445.2..527.2 km/h`)
- `b17g`: `2000.0..2282.7 m` (**282.7 m** excursion, `272.2..381.7 km/h`)
- `me262-a1a`: `1999.9..3716.2 m` (**1,716.3 m** climb excursion, `386.9..738.1 km/h`) — amplified by speed-invariant jet thrust.

---

### 3.3 Full 26-Aircraft Performance & Roll-Rate-vs-IAS Sweep

Measured equilibrium TAS (`km/h`) at `0 / 3,000 / 6,000 / 9,000 m`, peak excess-power climb rate (`m/s`), SL sustained 360° turn time & G, and peak roll rate (`°/s`) at `300 / 450 / 600 / 700 km/h` IAS (`1,000 m`):

| Aircraft | $V_{\max}$ 0k | 3k | 6k | 9k | RoC 0k | 3k | 6k | Sust 360° (s) | Sust G | Roll 300 | 450 | 600 | 700 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `a20g` | 498.2 | 517.9 | 492.4 | 144.0 | 12.94 | 10.19 | 4.90 | 24.3 | 2.45 | 22.6 | 35.5 | 47.7 | 55.8 |
| `ar234-b2` | 720.2 | 735.7 | 749.7 | 750.2 | 15.70 | 12.17 | 8.72 | 23.8 | 2.59 | 23.5 | 36.2 | 48.8 | 58.1 |
| `b17g` | 386.3 | 421.9 | 443.2 | 415.1 | 7.51 | 6.87 | 4.99 | 24.8 | 1.96 | 14.6 | 22.4 | 30.1 | 35.2 |
| `b24j` | 380.4 | 416.0 | 456.5 | 462.9 | 7.97 | 7.34 | 6.60 | 24.4 | 2.07 | 24.1 | 36.7 | 49.3 | 57.8 |
| `b25j` | 402.6 | 424.0 | 434.4 | 144.0 | 7.74 | 5.94 | 3.54 | 35.3 | 1.78 | 20.4 | 32.3 | 43.4 | 50.7 |
| `b26b` | 418.1 | 449.0 | 462.1 | 144.0 | 9.65 | 8.43 | 5.64 | 24.4 | 2.07 | 17.8 | 27.6 | 37.2 | 43.6 |
| `bf109-g6` | 543.2 | 620.9 | 653.8 | 623.3 | 22.46 | 25.04 | 22.08 | 14.0 | 5.26 | 39.5 | 64.3 | 88.3 | **104.2** |
| `bf109-k4` | 582.8 | 612.2 | 646.1 | 661.5 | 21.92 | 17.99 | 13.66 | 22.9 | 2.28 | 62.5 | 100.4 | 137.2 | **161.5** |
| `bf110-g4` | 465.8 | 502.0 | 528.3 | 383.9 | 14.77 | 12.79 | 9.39 | 24.4 | 2.16 | 26.5 | 41.5 | 56.2 | 66.0 |
| `c47` | 333.0 | 356.0 | 336.1 | 218.6 | 8.85 | 8.75 | 4.66 | 14.8 | 2.66 | 16.1 | 24.4 | 32.6 | 38.2 |
| `fw190-a8` | 550.7 | 577.6 | 620.7 | 144.0 | 17.48 | 13.52 | 10.93 | 25.8 | 2.16 | 47.5 | 71.4 | 95.4 | 111.5 |
| `fw190-d9` | 567.6 | 650.4 | 656.7 | 529.7 | 17.99 | 19.90 | 12.63 | 24.9 | 2.22 | 47.5 | 71.4 | 95.4 | 111.5 |
| `halifax-b3` | 379.7 | 399.2 | 392.0 | 331.1 | 11.87 | 9.46 | 5.11 | 21.5 | 2.29 | 30.1 | 45.7 | 61.3 | 71.7 |
| `he111-h16` | 397.0 | 423.2 | 422.3 | 144.0 | 7.29 | 5.92 | 3.23 | 25.6 | 1.74 | 21.0 | 32.2 | 43.2 | 50.6 |
| `ju52-3m` | 282.8 | 272.7 | 231.9 | 144.0 | 8.59 | 8.44 | 2.56 | 13.1 | 2.60 | 16.0 | 24.3 | 32.6 | 38.1 |
| `ju88-a4` | 421.2 | 424.9 | 429.9 | 144.0 | 12.84 | 8.78 | 5.54 | 17.5 | 3.27 | 23.1 | 35.4 | 47.6 | 55.7 |
| `lancaster-b1` | 421.7 | 440.2 | 399.3 | 144.0 | 5.35 | 3.82 | 0.84 | 35.6 | 1.59 | 15.1 | 22.8 | 30.6 | 35.8 |
| `me262-a1a` | 828.2 | 861.7 | 858.1 | 812.3 | 20.13 | 16.79 | 11.30 | 24.8 | 2.98 | 28.6 | 44.0 | 59.2 | 69.4 |
| `mosquito-fb6` | 510.8 | 546.8 | 577.8 | 599.2 | 19.60 | 17.22 | 13.80 | 21.3 | 2.97 | 49.6 | 78.1 | 104.5 | **122.3** |
| `p38j` | 509.2 | 568.8 | 617.6 | 638.4 | 16.34 | 16.76 | 14.83 | 23.8 | 2.50 | 28.2 | 42.4 | 56.6 | 66.1 |
| `p47d-25` | 541.5 | 591.4 | 641.4 | 673.4 | 15.59 | 14.20 | 11.70 | 28.7 | 1.99 | 34.4 | 54.2 | 73.7 | 86.5 |
| `p51d-25` | 536.4 | 621.4 | 680.0 | 688.8 | 22.56 | 26.09 | 23.16 | 13.7 | 5.19 | 37.0 | 58.2 | 79.0 | 92.8 |
| `spitfire-mk14` | 552.9 | 598.8 | 644.9 | 698.1 | 23.16 | 22.33 | 20.22 | 17.6 | 3.25 | 49.2 | 70.0 | 91.7 | **106.3** |
| `spitfire-mk9` | 518.7 | 577.7 | 616.8 | 595.0 | 23.16 | 25.15 | 23.75 | 11.2 | **6.31** | 41.3 | 65.0 | 88.3 | **103.8** |
| `tempest-v` | 565.0 | 596.2 | 628.1 | 576.2 | 19.39 | 17.14 | 13.32 | 19.9 | 2.09 | 40.7 | 60.2 | 80.3 | 93.7 |
| `typhoon-1b` | 593.8 | 628.4 | 637.8 | 144.0 | 21.17 | 19.62 | 14.14 | 21.3 | 2.41 | 39.6 | 57.2 | 75.4 | 87.6 |

*(Note: `144.0` at 9 km indicates the aircraft could not maintain level flight above its ceiling in the `40..300 m/s` search grid. Notice also: `spitfire-mk9` SL sustained turn `11.2 s` / `6.31 G` and `bf109-g6` `14.0 s` / `5.26 G` are unrealistically tight because their legacy `aero.csv` tables omit induced drag at intermediate angles or carry overly optimistic Oswald/drag numbers compared to the later Wave-2 aircraft like `bf109-k4` `22.9 s`, `fw190-a8` `25.8 s`!)*

---

### 3.4 Stall, Wing-Drop Authority Ratio, and Takeoff/Landing Sweep

**Stall & Wing-Drop (1G slow deceleration, `2,000 m`, plus `WingDropStrength / ClAileronPerRad` ratio):**

| Aircraft | $C_{L,\max}$ | $\alpha_{\text{stall}}$ (°) | $V_{s,1G}$ theo (km/h) | `WingDrop` | `ClAil` | `WD / ClAil` | Post-Stall $p_{\max}$ (°/s) | Post-Stall Bank (°) | Post-Stall $r_{\max}$ (°/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `spitfire-mk9` | 1.458 | 16.0 | 145.7 | 0.150 | 0.0450 | **3.33×** | 75.0 | 14.6 | 6.7 |
| `bf109-g6` | 1.458 | 15.0 | 165.5 | 0.120 | 0.0400 | **3.00×** | 173.8 | **141.7** | **89.6** |
| `fw190-a8` | 1.451 | 15.0 | 185.0 | 0.180 | 0.0500 | **3.60×** | 38.5 | 0.8 | 0.2 |
| `p51d-25` | 1.438 | 16.0 | 160.0 | 0.120 | 0.0420 | **2.86×** | 21.4 | 5.1 | 1.3 |
| `p47d-25` | 1.488 | 15.0 | 174.5 | 0.120 | 0.0450 | **2.67×** | 32.4 | 6.9 | 1.8 |
| `p38j` | 1.544 | 16.0 | 187.1 | 0.130 | 0.0450 | **2.89×** | 121.2 | **179.9** | **102.0** |
| `typhoon-1b` | 1.871 | 15.0 | 147.9 | 0.200 | 0.0450 | **4.44×** | 42.2 | 10.1 | 2.9 |
| `mosquito-fb6` | **1.063** | 15.0 | 194.2 | 0.110 | 0.0620 | **1.77×** | 118.7 | **178.3** | **80.4** |
| `b17g` | 1.689 | 15.0 | 152.5 | 0.080 | 0.0300 | **2.67×** | 5.4 | 0.1 | 0.0 |
| `me262-a1a` | 1.458 | 15.0 | 205.9 | 0.140 | 0.0300 | **4.67×** | 184.0 | **178.4** | **85.9** |

Across all 26 aircraft, `WingDropStrength / ClAileronPerRad` ranges from **1.18×** (`halifax-b3`) to **4.67×** (`me262-a1a`), with median **~3.0×**.

**Takeoff & Landing / Flap-Gear Trim Shift:**
- Official takeoff goldens (`tests/data/takeoff_goldens.json`, `check_takeoffs.py`): `spitfire-mk9` `615 m` (tick `5141`, hash `ADDD460CA5345386`), `bf109-g6` `712 m`, `fw190-a8` `809 m`, `p51d-25` `606 m`, `p47d-25` `1,163 m`, `p38j` `1,153 m`, `mosquito-fb6` `738 m`, `b17g` `1,173 m`, `me262-a1a` `982 m`.
- Flap + gear deployment pitch shift at `58 m/s` (`500 m` alt, fixed elevator): `AeroModel.PitchMomentCoefficient` has **zero `CmFlaps` and zero `CmGear`**, so deploying gear+flaps causes instantaneous nose-up/lift ballooning (`Vz` up to `+8.10 m/s` on `spitfire-mk9`, `+7.04 m/s` on `p51d-25`, `+4.86 m/s` on `p38j`, `+4.44 m/s` on `b17g`) and forces `alpha` down by `1.3°–1.6°` rather than producing realistic flap nose-down/nose-up trim shifts.
- Note on `JetEngineModel` startup/flameout: spawning on the ground with `Throttle = 0` (`_started = true, _prevThrottle = 0`) followed by a rapid throttle advance `> 0.5/s` (such as an instant HOTAS slider jump or scripted step to `0.50`) immediately triggers `fastAdvance && dangerZone` flameout below `6,000 rpm`.

---

## 4. Root-Cause Diagnosis

### 4.1 Hands-Off Cruise Banking & Torque Instability

1. **Exact mechanism:** For every clockwise (`cw`) single-engine prop (`spitfire-mk9`, `bf109-g6`, `bf109-k4`, `p51d-25`, `p47d-25`), `EngineDefinition.RotationSign = +1`, producing `LastEngineRollMoment = -P / ω_engine` (negative = left-wing-down). In level cruise at `423–523 km/h`, engine shaft torque is **`-2,812` to `-4,989 N·m`** (and **`-5,787` to `-14,082 N·m`** on same-hand twins/heavies).
2. **Zero counteracting asymmetry:** Because `ThrustAxisBody = [1,0,0]`, `Cl0 = 0`, `Cn0 = 0`, and there is no fin incidence offset, engine cant, differential wing wash-in, or ground-set trim tab, the only balancing roll moment at zero pilot input is aerodynamic roll damping $M_{\text{damp}} = \bar{q} S b \cdot C_{l_p}\frac{p b}{2V}$. Setting $M_{\text{damp}} + Q_{\text{eng}} = 0$ forces a steady roll rate:
   $$p_{ss} = -\frac{Q_{\text{eng}}}{\frac{1}{4}\rho V S b^2 C_{l_p}}$$
   Notice $p_{ss} \propto 1/(\rho V) \propto 1/\sqrt{\sigma}$ at constant IAS — which is why **`bf109-k4` worsens from `-4.80 °/s` at 500 m to `-6.00 °/s` at 5,000 m** (`-58.3°` bank in `10 s`)!
3. **Why real WW2 aircraft flew hands-off at cruise:**
   - **Engine side-cant & down-thrust** (e.g., Bf 109 / P-51D / Fw 190 `1°–2°` right thrust cant to offset P-factor + slipstream swirl).
   - **Vertical fin offset / airfoil camber** (e.g., Bf 109 cambered asymmetric fin, Hurricane/Typhoon/Tempest offset fin, Spitfire/P-47/P-51 rudder rigging).
   - **Differential wing incidence / wash-in** (e.g., Spitfire/Hurricane/Yak slight higher AoA on downgoing-torque wing) + **ground-adjustable fixed trim tabs** on rudder/aileron trailing edges set for cruise speed and cruise power.
   - **Why `0019` alone cannot solve this:** Under Spec 0019 (`docs/trim.md`), 8 single-engine fighters have `trim.aileron = false` (no cockpit aileron trim wheel; they had ground-set tabs!). Furthermore, even aircraft *with* cockpit trim (`p51d-25`, `p47d-25`) spawn at `0` trim and need `35%–39%` of full cockpit aileron trim just to stay level in cruise.
4. **Torque/prop-RPM & P-factor accuracy:**
   - `AircraftSimulator.cs` line 524 uses `engine.Rpm` instead of propeller shaft RPM (`propRatio * engine.Rpm`, ~0.47–0.59 on geared V-12/radials). Simply multiplying torque by `1/propRatio` without airframe rigging would double the uncommanded roll! Both **gear reduction ratio** (or physically scaled prop torque) AND **cruise rigging/asymmetry** + **P-factor & slipstream swirl** must be introduced together in Phase 1 so net torque at cruise trims near zero while low-speed high-power climbs/takeoffs still exhibit authentic swing and roll!
   - Also: `fw190-a8` (`cw`), `fw190-d9` (`cw`), `tempest-v` (`ccw`), and `lancaster-b1` (4× `cw`, not `cw/ccw/cw/ccw`) currently suppress real rotation.

### 4.2 Excessive Wobbling in Hard Turns

Four defects combine to produce the hard-turn wobble:

1. **Severely underdamped Dutch Roll ($\zeta_d = 0.054\text{--}0.153 < 0.19$ Level 1):**
   - `AircraftSimulator.cs` omits **`ClR`**, **`CnP`**, **`CyR`**, and **`CyP`**.
   - `CnR` (`-0.15` to `-0.18` on fighters) and `CyBeta` (`0.28–0.35`) are too small relative to `CnBeta` (`0.11–0.14`) and `ClBeta` (`-0.06` to `-0.08`). Adding `ClR`, `CnP`, `CyR` + calibrating `CnR`/`CyBeta` brings Dutch roll into MIL-F-8785C Level 1 ($\zeta_d \ge 0.19$, $\zeta_d \omega_{nd} \ge 0.35$).
2. **Short-period pitch underdamping (`zeta_sp = 0.197–0.245` on `bf109`, `spitfire`, `typhoon`):**
   - `AircraftSimulator.cs` omits **`CmAlphaDot`** (downwash lag at horizontal tail). Adding `CmAlphaDot` (using smooth $\dot{\alpha}$ finite difference or analytic $(w\dot{u} - u\dot{w})/V^2$ without noise) raises short-period $\zeta_{sp}$ cleanly into `0.35–0.65`.
3. **Uncapped linear control sensitivity vs dynamic pressure & speed:**
   - Steady roll rate $p_{ss} = -(C_{l_{\delta_a}}/C_{l_p})(2V/b)\delta_a$ climbs linearly to `104–162 °/s` at `700 km/h` IAS, whereas real fighters experienced **aileron hinge-moment / aeroelastic stiffening** above `350–500 km/h` IAS (e.g., Bf 109 / Spitfire IX / P-38J stiffened dramatically; Fw 190 / Tempest remained lighter).
   - Pitch/yaw stick inputs have constant `CmElevator` / `CnRudder` authority at all $\bar{q}$, plus `Main.cs` applies a sluggish `τ = 0.25 s` uniform lag (`k = 4.0 * dt`) with no stick curve, causing pilot-induced oscillation (PIO) during hard turns.
4. **Discontinuous signum stall wing drop (`1.18×–4.67×` aileron authority):**
   - `dropSign = beta > 0.0 ? 1.0 : beta < 0.0 ? -1.0 : 1.0;` in `AircraftSimulator.cs` line 608 flips `±WingDropStrength` instantaneously across `beta = 0` whenever `alpha > AlphaStallRad`. Because `WingDropStrength` (`0.08–0.20`) is up to **4.67×** full aileron deflection (`0.03–0.06`), any turn near `alpha_stall` snaps violently.

### 4.3 Envelope, Stall, and Ground-Handling Gaps

- **Legacy Wave-1 polar calibration:** `spitfire-mk9` (`11.2 s` / `6.31 G` SL sustained turn) and `bf109-g6` (`14.0 s` / `5.26 G`, copied from Spitfire table) are far tighter than historical `~17–21 s` SL sustained turns (`validation.md` for `bf109-g6` already notes its `aero.csv` is a Spitfire copy!). `mosquito-fb6` `CL_max = 1.063` is too low (causes premature turn stalls).
- **Two-speed superchargers & prop efficiency:** Only `spitfire-mk14` uses `propellerEfficiencySchedule` and `superchargerGears` (plus `mosquito-fb6` `superchargerGears`); 24 aircraft lack `eta(J)` schedules (over-predicting climb/acceleration at low `J` or missing critical-altitude knees).
- **Compressibility & Mach:** All 26 aircraft have `CriticalMach` and `MachTuckFactor`, but none have `2-D (alpha × Mach)` tables or high-Mach `ClAileron` / `CmElevator` compressibility loss.
- **Takeoff/Landing:** `PropwashTailFactor` is `0` on 21/26 types; `AeroModel` lacks `CmFlapsPerUnit` and `CmGear`; `Controls` lacks differential left/right wheel brakes (`BrakeLeft`, `BrakeRight`) for realistic taildragger ground steering in crosswinds.

---

## 5. Physics & Data Schema Design (Spec 0023 Architecture)

All additions strictly obey:
- **Engine-free `src/IronSkies.FlightModel`**, **`DeterministicMath` only** (no `System.Math`, no `float`, no FMA), **0 B heap allocations in `AircraftSimulator.Step`**.
- **Backward-compatible defaults:** Every new JSON key defaults to `0.0` / `false` / `null` so untouched definitions remain bit-identical until each aircraft opts in during Phases 1–6.

### 5.1 Phase 1 Schema: Airframe Asymmetry, Propulsion Rigging & Cruise Trim

Add optional `rigging` / propulsion fields to `AircraftDefinition` / `AircraftDto` / `EngineDefinition`:

1. **Engine thrust-line cant & down-thrust (per-engine or derived):**
   - `engineSideCantDeg` (`double`, default `0.0`, positive = nose thrust canted right `+Y`) and `engineDownThrustDeg` (`double`, default `0.0`, positive = thrust angled down `+Z`), or direct `thrustAxis` vector on `engines[]` (already supported by `EngineDto.ThrustAxis`, extended to synthesized single engine via `engineSideCantDeg` / `engineDownThrustDeg`).
2. **Fixed airframe rigging & ground-adjustable tabs (`AircraftDefinition`):**
   - `finOffsetDeg` (`double`, default `0.0`, fixed vertical stabilizer incidence offset: adds steady weathercock bias $\Delta C_n = C_{n_{\delta_r,\text{eff}}} \cdot \text{finOffsetRad}$ and $\Delta C_Y$ proportional to $\bar{q}$, independent of power — meaning at cruise speed it balances cruise P-factor/swirl, while at slow climb it under-compensates and at high speed it slightly over-compensates, just like real WW2 aircraft!).
   - `wingWashInDiffDeg` (`double`, default `0.0`, differential wing incidence / ground-set aileron tab: adds $\Delta C_{l,\text{rig}} = C_{l_{\text{rig}}} \cdot \bar{q}$ at cruise speed to offset cruise torque).
   - `fixedElevatorTabBias` / `fixedRudderTabBias` / `fixedAileronTabBias` (`double`, default `0.0`, normalised surface offset `-1..+1` representing ground-crew bendable tabs; adds directly to surface deflection *before* dynamic-pressure scaling, independent of cockpit `0019` trim limits!).
3. **Propeller aerodynamic couplings (`EngineDefinition`, opt-in):**
   - `propellerGearRatio` (`double`, default `1.0` for bit-identity; real `0.47–0.59` when opted in) so shaft torque $Q = P / (\text{gearRatio} \cdot \omega_{\text{engine}})$ and $\mathbf{L}_{\text{prop}}$ reflect real propeller RPM.
   - `pFactorStrength` (`double`, default `0.0`): asymmetric blade angle-of-attack yaw/pitch moment proportional to thrust $T$, propeller radius $R$, rotation hand $s_i$, and $\alpha$ (yaw left for CW prop at positive $\alpha$, i.e. taildragger ground run & steep climb!).
   - `slipstreamSwirlFactor` (`double`, default `0.0`): for centreline engines (`SlipstreamReachesTail`), helical wake swirl angle $\Delta\beta_{\text{fin}} \propto s_i \frac{Q}{R \cdot q_{\text{tail}} \cdot A_{\text{disc}}}$ produces yawing moment on the vertical fin proportional to **power / airspeed**! Together, `finOffsetDeg` (scales with $\bar{q}$) + `slipstreamSwirlFactor` + `pFactorStrength` + `wingWashInDiffDeg` naturally yield **hands-off equilibrium at cruise speed**, **left swing at low-speed high-power climb/takeoff**, and **mild opposite trim shift at high-speed dive** — exact WW2 fighter behavior!

### 5.2 Phase 2 Schema: Dynamic Stability & Cross-Coupling Derivatives

Extend `AircraftDefinition` / `AircraftDto` (all default `0.0` for bit-identical legacy tests):
- `ClR` (`double`, default `0.0`): roll moment due to yaw rate ($\partial C_l / \partial \hat{r}$, typically `+0.08..+0.25`, or `ClRBase + ClRPerCl * CL` to capture turn-induced roll coupling accurately across speeds!).
- `CnP` (`double`, default `0.0`) and `CnPPerCl` (`double`, default `0.0`): yaw moment due to roll rate ($\partial C_n / \partial \hat{p} = C_{n_p,0} + C_{n_p,C_L} C_L$, typically `-0.03` to `-0.10` at cruise `CL`).
- `CyR` (`double`, default `0.0`): side force due to yaw rate ($\partial C_Y / \partial \hat{r}$, typically `+0.15..+0.35`, vertical tail damping).
- `CyP` (`double`, default `0.0`): side force due to roll rate ($\partial C_Y / \partial \hat{p}$, typically `-0.05..+0.05`).
- `CyRudderPerRad` (`double`, default `0.0`): rudder side force ($\partial C_Y / \partial \delta_r$, typically `+0.10..+0.22`).
- `CmAlphaDot` (`double`, default `0.0`): longitudinal downwash-lag pitch damping ($\partial C_m / \partial \hat{\dot{\alpha}}$, computed deterministically from previous-step $\alpha$ with a clean 1-pole lowpass or analytic $\dot{\alpha}$ = $(u\dot{w} - w\dot{u})/(u^2+w^2)$ stored in `AircraftSimulator` — 1 `double`, 0 B allocation).

### 5.3 Phase 3 Schema: High-Speed Control Stiffening & Mach Fidelity

Extend `AircraftDefinition` / `AircraftDto` (defaults `0.0` = off):
- **Dynamic-pressure control stiffening (pilot hinge-moment / aeroelastic roll-off):**
  $$\text{eff}(\bar{q}, q_{\text{ref}}) = \frac{1}{1 + (\bar{q} / q_{\text{ref}})^p}$$
  (or $\min(1, q_{\text{ref}}/\bar{q})$ smooth rational hinge-moment saturation: `aileronStiffeningQPa`, `elevatorStiffeningQPa`, `rudderStiffeningQPa`, plus optional `aileronStiffeningExponent`, default `0` = off).
  - Physical meaning: Up to $\bar{q} \approx 0.5 q_{\text{ref}}$, control authority is ~90–100%; at high IAS ($\bar{q} \gg q_{\text{ref}}$), hinge moment saturates pilot stick force and aeroelastic wing twist reduces effective deflection smoothly, capping Bf 109 / Spitfire IX roll rates at `~45–75 °/s` above `600 km/h` IAS while letting Fw 190 A-8 (`q_ref` much higher) retain crisp high-speed roll!
- **Mach control effectiveness & 2-D `aero.csv` tables:** Optional `machControlLossFactor` above `CriticalMach` (aileron/elevator effectiveness loss in transonic shock buffeting).

### 5.4 Phase 4 Schema: Pre-Stall Buffet, Smooth Wing Drop, Washout & Spin

- **Pre-stall buffet:** `buffetOnsetMarginDeg` (`double`, default `0.0` = pre-existing behavior at `alpha_stall` only; `2.5°–3.5°` when opted in) ramps `BuffetIntensity` smoothly from `0` at `alpha_stall - margin` to warn the pilot *before* stall break.
- **Smooth, bounded wing-drop (`AircraftSimulator.cs`):** Replace discontinuous `sgn(beta)` with a smooth `tanh`-like rational saturation `beta / (|beta| + betaScale)` (plus optional deterministic slight left/right rigging bias `wingDropBias` `-1..+1` so even at `beta == 0` a wing drops consistently rather than oscillating across zero!), and reduce `WingDropStrength` to realistic `0.025–0.055` (`~0.6–1.2×` aileron authority, recoverable with opposite rudder + stick forward!).
- **High-AoA control washout:** `stallAileronWashout` / `stallElevatorWashout` (`double`, default `0.0` = off; `0.5–0.8` when opted in) scales `ClAileronPerRad` and `CmElevatorPerRad` by `1 - washout * stallBlend`, modeling separated flow over outer-wing ailerons and tailplane blanketing in deep stall.

### 5.5 Phase 5 Schema: Flap/Gear Pitching Moments, Ground Effect & Differential Brakes

- `CmFlapsPerUnit` (`double`, default `0.0`): pitching moment delta from flap deployment (negative for nose-down trim shift on slotted/split flaps, calibrated per airframe).
- `CmGear` (`double`, default `0.0`): pitching moment delta from landing gear drag below CoG (nose-down moment).
- **Differential wheel brakes:** Optional `Controls.BrakeLeft` / `Controls.BrakeRight` (or `BrakeDifferential` `-1..+1`, default `0` = symmetric `Brake` preserved byte-identically; net protocol uses new input type `15` with fallback to type `14`/`12`/`1`, keeping legacy packets byte-identical). Coupled with `rudder` below `15 m/s` or explicit HOTAS toe-brake axes / key bindings for taildragger ground control.
- **Landing gear oleo & bounce:** Calibrate `GearLeg` damping ratios (`ζ_gear = c / (2 sqrt(k m))`) across tricycles (`p38j`, `me262`, `ar234`, `b26b`) and heavy taildraggers (`b17g`, `lancaster`) so `3 m/s` sink rate absorbs energy without `> 1 m` rebound.

### 5.6 Autopilot, AI, and `Main.cs` Input Interaction

- **`TakeoffPilot.cs`:** Currently checks `_singleEngineRotationSign > 0` for clockwise rudder gains; with `pFactorStrength`, `slipstreamSwirlFactor`, and restored `fw190`/`tempest`/`lancaster` rotation, `TakeoffPilot` should compute feedforward rudder from yaw rate/heading error symmetrically for both `cw` and `ccw` singles without special-casing only `cw`.
- **`FormationLeaderPilot.cs` / `FormationSlotPilot.cs`:** Both use simple proportional + rate damping (`(DesiredBank - bank)*gain - p*damp`) with `rudder = headingError * gain - r * damp`. Once Dutch roll damping ($\zeta_d \ge 0.19$) and `ClR`/`CnP` are active, slot pilots will hold tighter, steadier turns without wing rock. Verify `formations.json` C-47 / bomber stream tests remain green.
- **`Main.cs` (`ReadControls`):** Evaluate replacing or parameterizing the fixed `k = 4.0 * dt` (`τ = 0.25 s`) filter with an axis-appropriate response (`τ_aileron ≈ 0.08–0.12 s`, `τ_elevator ≈ 0.10–0.15 s`) plus optional user-configurable non-linear stick curve (cubic/expo blend for fine center precision without sacrificing full deflection).

---

## 6. Recommended Phased Roadmap

1. **Phase 1 — Hands-off cruise stability, asymmetric rigging & P-factor/swirl:** Add rigging/tab/cant/P-factor/swirl schema, restore real rotation on `fw190-a8`/`d9`, `tempest-v`, `lancaster-b1`, calibrate cruise equilibrium (`|p| < 0.05 °/s`, `|phi_60s| < 3°` at cruise), update `TakeoffPilot` & takeoff goldens.
2. **Phase 2 — Turn coordination & MIL-F-8785C Level 1 dynamic damping:** Add `ClR`, `CnP`, `CyR`, `CyP`, `CyRudder`, `CmAlphaDot`; tune all 26 aircraft to $\zeta_d \ge 0.19$, $\zeta_{sp} \ge 0.35$, 3G–4G turn $\beta_{\max} \le 2.5^\circ$ without post-entry wobble.
3. **Phase 3 — High-speed & altitude envelope fidelity:** Add $\bar{q}$-based control stiffening (`aileronStiffeningQPa`, `elevatorStiffeningQPa`, `rudderStiffeningQPa`), calibrate roll-rate-vs-IAS curves, expand `superchargerGears` & `propellerEfficiencySchedule` to remaining piston types, fix `spitfire-mk9`/`bf109-g6`/`mosquito-fb6` polars, and guard jet runway throttle-rate flameout.
4. **Phase 4 — Stall, pre-stall buffet, smooth wing drop & spin dynamics:** Pre-stall buffet margin, smooth `beta`-saturated wing drop (`0.6–1.2×` aileron), high-$\alpha$ control washout, spin entry & recovery verification.
5. **Phase 5 — Takeoff & landing mastery:** `CmFlapsPerUnit`, `CmGear`, `PropwashTailFactor` fleet rollout, differential toe brakes (net type `15` + fallback), gear oleo rebound calibration, flare/touchdown tests.
6. **Phase 6 — Fleet-wide 26-aircraft calibration & automated acceptance suite:** Unified `FlightEnvelopeTests` covering all 26 aircraft (cruise, Dutch roll, short period, 3G turn, roll-rate-vs-IAS, 1G/3G stall, landing, takeoff goldens, `Main.cs` stick response).
