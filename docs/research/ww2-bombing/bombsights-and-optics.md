# WW2 Bombsights and Optical Aiming Reference (Iron Skies 27-Aircraft Fleet)

- **Date:** 2026-12-20
- **Branch / Spec context:** `feature/0061-ww2-bombing` (Phase 1 research input for Spec 0061 and `BombsightModel.cs`)
- **Fleet scope:** All 27 aircraft directories under `game/assets/aircraft/` (25 bomb-capable types + unarmed `c47` + clean-fighter `p47b`)
- **Confidence labels used throughout:**
  - `[PRIMARY]` — Period technical manual / Air Publication / *Flugzeug-Handbuch* / *Anforderungszeichen* (`Fl.` number)
  - `[REPO]` — Verified directly in Iron Skies files (`tools/blender/build_*cockpit*.py`, `game/assets/stores/stores.json`, `src/IronSkies.FlightModel/`)
  - `[SECONDARY]` — Widely cited museum/historical synthesis where the primary manual page was not directly extracted
  - `[ESTIMATE]` — Engineering approximation or derived calculation flagged for implementation calibration

---

## 1. Conventions, Coordinate Frames & Solver Invariant

### 1.1 Angular Units & Mil Definitions

Period sights use three slightly different angular conventions. Keep `BombsightModel.cs` internally in **radians** (`double`) and convert only at display/reticle boundaries:

| System | Circle Division | 100 units in degrees | Used on |
| --- | --- | --- | --- |
| True milliradian (`mrad`) | `2000π ≈ 6,283.185` | `5.7296°` | Physics solver, optical formulas |
| US / NATO artillery `mil` | `6,400` | `5.6250°` | USAAF K-14 / N-3B / Norden trail tables (approx. `mrad`, `-1.82%`) |
| German *Strich* (Wehrmacht) | `6,000` | `6.0000°` | Luftwaffe *Stuvi* / *Revi* / artillery scales (`+4.72%` vs `mrad`) |

Note: At aiming angles `<= 150 mrad` (`8.6°`), `tan(θ) ≈ θ` introduces `< 0.75%` error, but for shallow glide bombing (`10°–20°`, depression `200–550 mrad`), **never** substitute small-angle `θ ≈ tan(θ)` — always use `DeterministicMath.Atan2`.

### 1.2 Coordinate Frames & Atmosphere (`[REPO]`)

- **Body frame** (`loadouts.json`, `AircraftSimulator`): `+X` forward, `+Y` right (starboard), `+Z` down, origin at CoG.
- **Store / World frame** (`src/IronSkies.FlightModel/Combat/StoreSystem.cs`): `+X` east, `+Y` north, `+Z` up (flat local frame; `ICombatFrame` handles curved-Earth theatre frames).
- **Atmosphere** (`src/IronSkies.FlightModel/Atmosphere/Isa.cs`): `g = 9.80665 m/s²`, `ρ₀ = 1.225 kg/m³`, `T₀ = 288.15 K`, `P₀ = 101,325 Pa`, `R = 287.05287 J/(kg·K)`, lapse rate `-0.0065 K/m` to `11,000 m`.

### 1.3 Critical Ballistic Parity Invariant

> **Mandatory rule for `BombsightModel.cs`:** Every bombsight computer (Norden M-9, Mk XIV, SABS, Lotfe 7, Stuvi 5B, fighter mil calculator) **must** integrate the exact same point-mass free-fall equations and store properties (`StoreDefinition.MassKg`, `ReferenceAreaM2`, `CdFreeFall`, `Isa.Sample`) used by `StoreSystem.Step`:
>
> $$\mathbf{a} = \begin{pmatrix} 0 \\ 0 \\ -g \end{pmatrix} - \frac{1}{2}\,\rho(z)\,C_{d,\text{free}}\,A_{\text{ref}}\,\frac{\|\mathbf{v}_{\text{rel}}\|\,\mathbf{v}_{\text{rel}}}{m}, \qquad \mathbf{v}_{\text{rel}} = \mathbf{v}_{\text{ground}} - \mathbf{v}_{\text{wind}}$$
>
> Note the **wind-term gap** in current `StoreSystem.cs` (lines 549–557): `StoreSystem.Step` currently opposes total world velocity `store.Velocity` rather than `v - v_wind` (`[REPO]`). Once wind drift is added to `StoreSystem.Step`, both the store integrator and `BombsightModel.cs` must use `v_rel = v - v_wind` identically.

**Drag-coefficient discrepancy flagged for balancing (`[REPO]` vs `[PRIMARY]`):** Current `game/assets/stores/stores.json` sets `cdFreeFall = 0.70` for standard GP/MC/SC bombs (`0.75` for `uk-hc-4000`, `0.65` for `uk-sap-500`). For `an-m64-500` (`227 kg`, `A = 0.0995 m²`), this yields sea-level terminal velocity `V_t0 = 228.4 m/s` (`749 ft/s`), whereas TM 9-1980 / OP 1664 streamlined GP bombs fall at `C_d ≈ 0.25–0.35` (`V_t0 ≈ 323–382 m/s`, `1,060–1,254 ft/s`). At `25,000 ft` (`7,620 m`) and `190 kt TAS` (`97.7 m/s`):

| `an-m64-500` `C_d` | `V_t0` (m/s) | Fall time `t_f` (s) | Ground range `X` (m) | Drop angle from nadir | Trail `T` (m / `mrad`) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `0.00` (vacuum) | ∞ | 39.42 | 3,851 | 26.81° | 0 m / 0.0 mrad |
| `0.25` (TM 9-1980 est.) | 382.2 | 41.85 | 3,603 | 25.31° | 486 m / 63.7 mrad |
| `0.35` (conservative GP) | 323.1 | 42.84 | 3,509 | 24.72° | 677 m / 88.5 mrad |
| **`0.70` (current `stores.json`)** | **228.4** | **46.31** | **3,202** | **22.79°** | **1,322 m / 171.8 mrad** |

If a bombsight used a hardcoded vacuum formula or historical TM 9-1980 table against `Cd = 0.70`, bombs dropped from 25,000 ft would miss **307–401 m short (649 m short vs vacuum)**. Conversely, in a 45° tactical dive at 2,000 ft and 300 kt IAS, `Cd = 0.25` vs `0.70` shifts depression by only `4.3 mrad` (`0.25°`, `4.4 m` ground delta).

---

## 2. Norden M-9 / M-9B (+ Minneapolis-Honeywell C-1 Autopilot)

- **Fleet assignment:** `b17g` (primary), `b24j` (primary), `b25j` (glazed Plexiglas nose in `tools/blender/build_b25j.py` with Norden M-9 + flexible `.50` nose gun; pilot deck `build_b25j_cockpit.py` mounts `N-3B` + ring sight + `PDI` for strafer/package runs), `b26b` (primary in glass-nose bomber variants; pilot deck models `PDI` + `N-3B`). Early/low-level B-25/B-26 variants substituted the **Estoppey D-8** or **N-9/N-3B** (Section 6).
- **Primary docs:** *AN 11-30-69* / *T.O. 11-30-69* (Norden M-9 maintenance & operation), *USAAF Bombardier's Information File (BIF)*, *TM 1-250* (*Precision Bombing Practice*), *USN OP 1326* (Mk XV Mod 1–3, Navy equivalent of M-9) `[PRIMARY]`.

### 2.1 Tachometric Operating Principle

The Norden M-9 (USN **Mk XV**) splits into two coupled assemblies:
1. **Stabilizer** (lower base, bolted to the nose mount): Houses a vertical-reference gyroscope keeping the sight platform level in pitch and roll, plus a directional gyro providing heading reference to the C-1 autopilot `[PRIMARY]`.
2. **Sight Head** (upper unit): Houses a low-power folded prism telescope, rotating sighting mirror, mechanical **ball-and-disc / disc-and-roller integrator** ("rate end"), **range/dropping-angle drum**, **trail arm** (calibrated in mils, modernized M-9 up to `230 mils` `[PRIMARY]`), and **bomb-release electrical contactor** `[PRIMARY]`.

During a bomb run:
- **Pre-run setup (from bombing tables + E-6B / G-1 computer):** Set **disc speed** (scales integrator to altitude `H` and bomb actual time of fall `t_f`), **trail** (in mils, accounting for aerodynamic lag behind vacuum trajectory), **drift/index**, and **sighting angle** (typically pre-positioned around `70°–75°` forward of nadir for acquisition `[SECONDARY]`).
- **Crab / drift cancellation:** Turning the **Course / Turn knob** rotates the stabilizer's heading reference (feeding the C-1 autopilot or PDI). The bombardier slews the aircraft heading until a ground landmark tracks cleanly along the vertical course hairline with zero lateral drift — automatically establishing the wind-corrected crab angle `β` so the ground-track vector aligns with the target `[PRIMARY]`.
- **Rate matching (ground-speed synchronization):** Turning the **Rate knob** moves a roller radially across the spinning speed disc, driving the prism tilt rate `ω_prism = V_g cos²(θ) / H` so the horizontal drop hairline stays locked motionless on the target `[PRIMARY]`. Once "killed" (zero apparent drift in both axes), the mechanical computer continuously compares the actual **sight angle** `θ_s` (measured from nadir) against the computed **dropping angle** `θ_d`:

$$\tan \theta_d = \frac{V_g\, t_f - T}{H} \quad \text{(level flight, zero headwind)}, \qquad \tan \theta_d = \frac{X_{\text{impact}}(\mathbf{v}_0, H, \mathbf{v}_w)}{H}$$

where `T` is aerodynamic **trail** (distance the bomb lags behind `V_g · t_f` in air coordinates). Because the C-1 / Norden stabilizer tracks actual ground speed `V_g`, headwind/tailwind compensation emerges automatically once the bombardier kills apparent fore-aft target motion — the pilot/bombardier does **not** dial wind speed separately for along-track error.

### 2.2 Minneapolis-Honeywell C-1 Autopilot Link & Auto-Release

- **Primary architecture (`[PRIMARY]`):** Two gyros drive servo motors on aileron, elevator, and rudder:
  - **Flight Gyro** (near aircraft CoG): pitch and roll stabilization.
  - **Directional Gyro** (inside Norden stabilizer): yaw stabilization and steering command from the sight's **turn/course knob**.
- **Pilot Cockpit Interface (`[REPO]` verified in `build_b17g_cockpit.py`, `build_b24j_cockpit.py`):**
  - Central **C-1 autopilot box** with master **Turn knob** (`C-1 autopilot turn knob` / pointer), **Sensitivity dials** (3–4 channels: aileron, rudder, elevator, ratio/centering), and **Engage / AFCE** switches.
  - **Pilot Direction Indicator (PDI):** Left/Right vertical needle (`L / 0 / R`) driven by the sight stabilizer error signal when running manually without autopilot coupling (common on flak-evading runs or B-25/B-26 runs without C-1 engaged).
- **Auto-release sequence:** As ground range closes, `θ_s` decreases smoothly from acquisition (`~70°`) toward `θ_d` (`~22°–36°`). Two rotating cams/discs (the **sighting index** and **computed dropping-angle index**) converge; at `θ_s == θ_d`, an **electrical contact closes** energizing the bomb-rack solenoids / intervalometer (typically `B-2` / `B-3A` in B-17G/B-24J) `[PRIMARY]`. Bombardier retains a manual **Bomb Release** toggle override and **Clutch** disengage for immediate evasive breakaway.

### 2.3 Optical Characteristics

- **Eyepiece & eye relief:** Central eyepiece between stabilizer and rate end, wrapped in a thick rubber light-shield cup (pressed tight at high altitude — the "Norden eye" ring) `[PRIMARY]`.
- **Magnification & FOV:** Low-power gyro-stabilized prism telescope with an **inherently narrow angular field of view** relative to the RAF Mk XIV and Luftwaffe Lotfe 7 `[PRIMARY/SECONDARY]`. Open secondary summaries disagree on exact M-9 figures (quoting `~1.5×–2.5×` and narrow telescope aperture, occasionally conflated in web forums with Lotfe 7's `1.4× / 35°`; do **not** treat `2.5× / 13°` as confirmed primary data until checked directly against *AN 11-30-69* / *OP 1326* — see Section 10). Late-war **Maxon X-1 Reflex Sight** ("extended vision" attachment) elevated the forward acquisition angle by **`+20°`** `[SECONDARY]`.
- **Filters & lighting:** Selectable optical glare/haze **amber** and **neutral-density** swing filters; rheostat-controlled internal **crosshair illumination** for dusk/dawn/high-contrast haze; heated optics/windshield defroster against high-altitude frosting `[PRIMARY]`.
- **Reticle:** Fine crosshairs etched directly onto an internal glass lens `[PRIMARY]`: vertical **course line** (aligned to track/heading plane), horizontal **rate/drop hairline**, plus optional circular acquisition reference ring on X-1 reflex attachment.

### 2.4 ASCII Reticle & Period Dial Labels (Norden M-9 / C-1)

```text
           Norden M-9 Telescope Eyepiece (Amber / ND Filter Optional)
                     .-=========================-.
                 .-'              |                '-.
               .'                 | Course Line       '.
              /                   | (drift/crab = 0)    \
             |                    |                      |
             |--------------------+----------------------|  <-- Drop / Rate
             |                    |     [TARGET]         |      Hairline
             |                    |                      |      (zero motion)
              \                   |                     /
               '.                 |                   .'
                 '-.              |                .-'
                     '-=========================-'
   Angle Pointers (external dial): [SIGHTING INDEX] ---> <--- [DROPPING INDEX]
   Auto-release fires when the two pointers coincide (theta_s == theta_d).
```

| Period English Label | Function / Range (`[PRIMARY/SECONDARY]`) | Simulation Binding |
| --- | --- | --- |
| `DISC SPEED` | Rate-integrator RPM scale (set from `H`, `t_f` table) | Derived from `H`, `t_f` |
| `TRAIL (MILS)` | Aerodynamic lag dial (`0–230 mils`, modernized M-9) | `atan2(T, H) * 1000` |
| `DROP ANGLE` / `SIGHTING ANGLE` | Depression from vertical (`0°–75°` operational window) | `theta_d`, `theta_s` |
| `DRIFT` / `COURSE` | Crab/drift scale (`±25°`–`±30°` est. `[ESTIMATE]`) | `heading - groundTrack` |
| `SEARCH` / `TACK` / `CLUTCH` | Stabilizer & autopilot coupling clutch | `EngageC1` state |
| `RATE KNOB` / `DISPLACEMENT` | Fine ground-speed rate & vertical offset trim | `rateError`, `posError` |
| `CROSSHAIR LIGHT` | Rheostat reticle dimmer | Reticle alpha/brightness |
| `FILTER: CLEAR / AMBER / DARK` | Eyepiece contrast/glare filter | Post-process tint / contrast |
| `RELEASE: AUTO / MANUAL` | Electrical contact auto-drop vs pickle switch | `AutoReleaseEnabled` |
| `PDI` (`L / 0 / R`) | Pilot Direction Indicator (`±5°`–`±10°` full scale est.) | `headingErrorDeg` |
| `C-1 TURN / SENSITIVITY` | Autopilot turn trim & servo gain (`Ail / Rud / Elev`) | `BombsightAutopilotInput` |

### 2.5 Exact Solver Equations (`BombsightModel.cs` — Norden Mode)

Let aircraft position be `(E, N, H_msl)`, target ground position `(E_t, N_t, H_t)`, ground velocity `(V_E, V_N, V_Z ≈ 0)`, constant wind `(W_E, W_N, 0)`:

1. **Height above target:** `H = H_msl - H_t` (if `H <= 10 m`, sight invalid).
2. **Forward trajectory integration (exact parity with `StoreSystem.Step`):** Integrate a single point mass `(0, 0, H)` with initial velocity `(V_E, V_N, V_Z)` using the selected store's `(m, A_ref, C_d)` and `Isa.Sample(H_t + z)` down to `z = 0` (fixed `dt = 0.05 s` RK2 or `0.02 s` semi-implicit Euler — see Section 9). Obtain exact impact offset `(ΔE_imp, ΔN_imp)` and actual time of fall `t_f`.
3. **Ground-track unit vector & required crab/bearing:**
   - Ground range vector to target: `r_E = E_t - E`, `r_N = N_t - N`, `R_g = sqrt(r_E² + r_N²)`.
   - Required impact range `R_req = sqrt(ΔE_imp² + ΔN_imp²)`.
   - Lateral miss vector (cross-track steering error to feed **PDI** and **C-1 autopilot**):
     $$\psi_{\text{err}} = \operatorname{wrap}_{[-\pi,\pi]}\!\left(\operatorname{atan2}(r_E, r_N) - \operatorname{atan2}(\Delta E_{\text{imp}}, \Delta N_{\text{imp}})\right)$$
   - `pdiNorm = Clamp(psi_err / (5.0 * DegToRad), -1.0, +1.0)`.
   - **Crab / drift angle** displayed on `DRIFT` dial: `drift = wrap(heading - atan2(V_E, V_N))`.
4. **Dropping angle & trail (measured from nadir):**
   $$\theta_d = \operatorname{atan2}(R_{\text{req}},\, H), \qquad T = \|(V_E,\, V_N)\,t_f - (\Delta E_{\text{imp}},\, \Delta N_{\text{imp}})\|$$
   $$\text{trailMils} = 1000 \cdot \operatorname{atan2}(T,\, H)$$
   *(In air-relative coordinates, `V_air · t_f - (Δimp - W · t_f)` reduces identically to `V_g · t_f - Δimp`.)*
5. **Tachometric tracking (interactive player mode):** Player adjusts `rateScale` (ground-speed estimate `V_est`) and `driftOffset` (course knob); simulated prism angular rate tracks `ω_s = V_est · cos²(θ_s) / H`. Auto-release triggers when `|ψ_err| <= ψ_gate` (e.g. `0.5°`), `θ_s <= θ_d`, and bay doors are open (`bayDoorOpen >= 0.90`).

---

## 3. RAF Mk XIV Vector Bombsight & SABS

- **Fleet assignment:** `lancaster-b1` (Mk XIV / XIVA standard; SABS on No. 617 Sqn precision/Tallboy Lancasters), `halifax-b3` (Mk XIV / XIVA), `mosquito-fb6` (note: **fighter-bomber Mk VI** carried **no** Mk XIV bombsight — it used the `Mk II` reflector sight! Only *bomber* variants `B.IV`/`B.XVI`/`B.IX` carried the Mk XIV in a glazed nose `[PRIMARY]`).
- **Primary docs:** *AP 1730 Vol. 1 Ch. 9* (Bomb Sights — Mk XIV / Mk XIVA), *AP 1535* (RAF bombs), *AP 3013* / RAF Bomber Command SABS notes `[PRIMARY/SECONDARY]`.

### 3.1 Mk XIV ("Blackett Sight") Vector-Triangle Computor

Unlike the tachometric Norden, the **Mark XIV** is a **preset vector-triangle mechanical analog computor** (`[PRIMARY]`):
- **Computor Unit** (mounted on the port fuselage wall beside the bomb aimer, connected via flexible shafts/cables): Solves the horizontal velocity triangle `(TAS vector) + (Wind vector) = (Groundspeed vector)` plus bomb-ballistic trail cam `[PRIMARY]`:
  - **Blue dials:** `WIND SPEED` (knots / mph, `0–80+ kt` typical operational range `[SECONDARY]`) and `WIND DIRECTION` (°True/Magnetic from).
  - **Green dials:** `HEIGHT` (barometric altitude above sea level corrected for target elevation/QFE; early Mk XIV rated to `20,000 ft`, **Mk XIVA** late-1944 raised to `25,000 ft` — operationally pushed higher `[PRIMARY]`) and `TERMINAL VELOCITY` (`~500–1,500 ft/s` cam selector matching bomb ballistic class — e.g. high-drag `Cookie`/SBC vs streamlined `MC` `[SECONDARY]`).
  - **ASI / Air-temperature linkage:** Fed airspeed automatically (converting IAS to TAS via height/temp cam) `[PRIMARY]`.
- **Sighting Head** (compact unit at the nose Perspex dome): Gyro-stabilized platform holding a **unit-power (`1×`) wide-angle reflector glass** `[PRIMARY]`. Because it does **not** require long tachometric tracking lock, a bomber could **weave/corkscrew violently** right up to **`~10 s` straight-and-level** before release (`[PRIMARY]`), making it dramatically superior at night over flak-lit Europe.

### 3.2 PDI Behavior & Bomb-Aimer Voice Discipline

The Mk XIV drives a **Pilot Direction Indicator (PDI)** needle mounted on the pilot's dashboard (`L / 0 / R` horizontal pointer) from the bomb aimer's steering box `[PRIMARY]`. Standard RAF Bomber Command R/T intercom discipline:
- Bomb aimer steers **course corrections** verbally *and* via PDI while monitoring the target's drift against the vertical datum wire: `"Left — Left — Steady — Right a touch — Steady — Holding — Bombs gone!"`
- **No autopilot coupling** on standard Mk XIV (unlike Norden + C-1); the pilot flies the PDI manually for the final 10–30 s `[PRIMARY]`. Note: `halifax-b3`'s modeled `Autopilot attitude box` `[REPO]` is a basic flight-hold autopilot, not a bombsight steering coupler.

### 3.3 Contrast: Mk XIV vs SABS (Stabilised Automatic Bomb Sight)

| Feature | RAF Mk XIV / XIVA ("Blackett") | RAF SABS Mk II / IIA |
| --- | --- | --- |
| Principle | Preset **vector triangle** (wind input from navigator) | **Tachometric** (auto-measures wind/groundspeed by tracking) |
| Primary units | Bomber Command fleet (`lancaster-b1`, `halifax-b3`) | Specialist precision (**No. 617 Sqn**, *Tallboy* / *Grand Slam*) |
| Optics | `1×` wide-angle reflector glass, sword-shaped graticule | Magnified optical sight head + sword graticule (variable mag. requested but never fielded `[PRIMARY/SECONDARY]`) |
| Straight-and-level run | `~10 s` (ideal after night evasive weaving) | `~40–60+ s` (high exposure; daylight precision) |
| Release | Manual pickle by bomb aimer (red press-switch) | Automatic electrical contact when solution met |
| Typical accuracy (15–18k ft) | Area/TI-marking (~250–600 yd typical night ops) | Pinpoint (~50–100 yd; recorded `< 25 m` on *Tirpitz*/tunnels `[SECONDARY]`) |

### 3.4 ASCII Reticle & Period Dial Labels (RAF Mk XIV)

```text
          Mk XIV Sighting Head Reflector Glass (~1x Wide-Angle, Amber/Dim)
               +-------------------------------------------+
               |                    ^                      |
               |                    |  Wind/Track Datum    |
               |                    |                      |
               |                ----+----  <-- Crossguard  |
               |                    |      ("Sword"        |
               |            --------+--------  Graticule)  |
               |                    |                      |
               |                   [X]  <-- Impact Point   |
               |                    |       (release when  |
               |                    |        target hits   |
               |                    v        cross point)  |
               +-------------------------------------------+
```

| Period RAF Label | Computor Dial Color | Range / Units (`[PRIMARY/SECONDARY]`) |
| --- | --- | --- |
| `HEIGHT (FEET)` | Green | `0–20,000 ft` (Mk XIV) / `0–25,000 ft` (Mk XIVA) |
| `TERMINAL VELOCITY` | Green | `500–1,500 ft/s` (bomb ballistic class cam) |
| `WIND SPEED` | Blue | `0–80 kt` (`0–90 mph` variants) |
| `WIND DIRECTION` | Blue | `0°–360°` True (direction *from*) |
| `AIRSPEED (IAS/TAS)` | Auto / Mechanical | Coupled from Pitot + altitude/temp cam |
| `VARIATION / COURSE` | Brass / Black | Magnetic variation & desired track offset |
| `BOMB SELECTOR / FUSE` | Separate panel | Safe / Live + `Type 5D/656/VII` distributor |
| `PDI` (`PORT / STBD`) | Pilot panel | Left (`PORT`) / Center / Right (`STBD`) needle |

### 3.5 Exact Solver Equations (Mk XIV Vector Mode)

Given bomb aimer's *dialed* inputs `(H_set, V_t_set, W_spd_set, W_dir_from_set)` and aircraft `(TAS, ψ_hdg, φ_bank, θ_pitch)`:

1. **Wind vector (to):** `W_E = -W_spd_set * sin(W_dir_from)`, `W_N = -W_spd_set * cos(W_dir_from)`.
2. **Air velocity vector:** `A_E = TAS * sin(ψ_hdg)`, `A_N = TAS * cos(ψ_hdg)`.
3. **Computed ground velocity:** `V_gE = A_E + W_E`, `V_gN = A_N + W_N`.
4. **Effective `C_d A / m` from dialed terminal velocity `V_t_set`:**
   $$k_{\text{drag}} = \frac{g}{V_{t,\text{set}}^2}$$
   (Note: exact parity with `StoreSystem.cs` when `V_t_set = sqrt(2 m g / (ρ₀ C_d A))`; players who dial the wrong TV cam for `Cookie` vs `MC` immediately get authentic range bias!)
5. **Compute `(t_f, trail)`** via the same vertical/horizontal drag integrator with `(H_set, k_drag)` and project **predicted impact vector** relative to aircraft in Earth frame:
   $$\Delta E = V_{gE}\,t_f - T\,\frac{A_E}{TAS}, \qquad \Delta N = V_{gN}\,t_f - T\,\frac{A_N}{TAS}$$
   (Notice trail acts **along the airspeed vector**, while wind blows the bomb along `(W_E, W_N) · t_f` — this reproduces the real Mk XIV vector triangle!)
6. **Gyro-stabilized reflector ray:** Convert `(ΔE, ΔN, -H_set)` into the horizon-level sight frame (immune to pitch/roll errors up to the gyro gimbal stop `±25°–30°` `[ESTIMATE]`). Project the "sword" graticule crosshair at `u = atan2(Δ_right, Δ_fwd)`, `v = atan2(-H_set, hypot(Δ_fwd, Δ_right))` onto the reflector glass. Bomb aimer clicks manual pickle when `[X]` intersects the target.

---

## 4. Luftwaffe Lotfe 7C / 7D / 7H / 7K (+ Siemens K 4ü / Patin PDS Autopilot)

- **Fleet assignment:** `he111-h16` (`Lotfe 7C`/`7D`, repo models `Lotfe 7C` + `LotfeDial Fl.52640`), `ju88-a4` (`Lotfe 7C`/`7D` for level bombing alongside `Stuvi 5B` dive sight; repo models `Lotfe 7C` + `BZA 1` placard), `ar234-b2` (`Lotfe 7K` floor column + `BZA 1` + `RF 2C` rear periscope `[REPO]`).
- **Primary docs:** *D.(Luft) T. 5205* (`Lotfe 7C/7D` horizontal & glide bombing), Carl Zeiss *Lotfernrohr 7* spec (`Fl. 52640` series), *Ar 234 B-2 Flugzeug-Handbuch Teil 0–10* (Dec 1944, Teil 9A pp. 168–169 held locally `[REPO]`), *He 111 H-16 Teil 9A* `[PRIMARY]`.

### 4.1 Optical & Tachometric System

- **Manufacturer / Optics (`[PRIMARY/SECONDARY]`):** Carl Zeiss Jena — **`1.4×` magnification**, **`35°` field of view** (`630 m` ground width at `1,000 m` altitude!). Low magnification and wide FOV dramatically simplified target acquisition under vibration and fast jet approaches compared with narrow high-power telescopes.
- **Core Operating Principle:** Like the Norden, the Lotfe 7 is a **gyro-stabilized tachometric prism sight** that continuously solves ground speed and wind drift by driving a tilting prism to keep the target stationary on the reticle crosshair `[PRIMARY]`.
- **Period German Parameter Terms:**
  - **`Abdrift` (Drift angle):** Sideways wind drift angle; rotating the sight head in azimuth until target tracks parallel to the vertical course line aligns aircraft heading through the autopilot.
  - **`Vorhalt` / `Vorhaltewinkel` (Lead / Dropping angle):** Forward aiming angle from nadir (`0°–70°` operational tracking, measured via `LotfeDial` `VORHALT °` `0–60°` `[REPO]`).
  - **`Höhe` (Altitude):** Target height above ground/sea level (`m`), entered manually (or barometric altimeter / `FuG 101` radio altimeter reference on He 111 H-16 `[REPO]`).
  - **`Fahrt` (Speed):** True airspeed / ground-speed rate (`km/h`) entered initially, then refined automatically by the tachometric tracking motor.
  - **`Rücktrift` / `Nachlauf` (Trail / Aerodynamic lag):** Horizontal drag lag of the falling bomb behind its vacuum trajectory (`Nachlauf` also covers tracking lag correction for changing parameters) `[PRIMARY]`.

### 4.2 Variant Lineup (`7C` / `7D` / `7H` / `7K`)

| Variant | Aircraft / Role | Key Distinctions |
| --- | --- | --- |
| **Lotfe 7C** | He 111 H-16, Ju 88 A-4 | Standard mid-war tachometric sight; manual/assisted drift & rate knobs, coupling to Siemens *Kurssteuerung K 4ü* / `LKu 4` (`he111-h16`) or *Patin* (`ju88-a4`). |
| **Lotfe 7D** | He 111 H-16 (late), Ju 88 A-4 | Improved gyro stabilization, enhanced autopilot course-steering output, horizontal + shallow-glide capability (*D.(Luft) T. 5205*). |
| **Lotfe 7H** | Ju 88 / Do 217 / He 177 | Late-war variant with refined mechanical range/speed gear ratios for higher-altitude/faster piston bombers. |
| **Lotfe 7K / 7K-2** | **Ar 234 B-2** (and Me 262 A-2a/U2 trials) | Compact floor-mounted periscopic column adapted for **single-seat high-speed jet bombers** (`600–742 km/h`). Paired with **Patin PDS** 3-axis autopilot (`LKS 7D-15` override). |

### 4.3 Arado Ar 234 B-2 Single-Seat Installation & Critical Periscope Distinction

Because the Ar 234 B-2 had **no separate bombardier**, its cockpit (`[REPO]` `build_ar234_cockpit.py`, Teil 9A) uniquely combines three separate optical devices:
1. **`Lotfe 7K` (Floor-mounted tachometric bombsight column, center-forward):** Pilot trims level at `6,000–8,000 m`, engages the **Patin PDS 3-axis autopilot**, swings aside the control yoke (`ControlColumn`), leans forward over the central eyepiece with rubber brow rest, tracks the target, and lets the sight steer the autopilot and fire automatic release `[PRIMARY/SECONDARY]`. *Speed limit:* Level-bombing `Lotfe 7K` runs were constrained by external-bomb drag speed (`~690–700 km/h` max at `6,000 m` vs `742 km/h` clean — operational level band `~660–740 km/h TAS` depending on load/altitude) and narrow pilot tracking time at `~194 m/s` (`~5.5 km` release range at `6,000 m`!).
2. **`BZA 1` (*Bombenzielanlage 1*) / `PV 1B` (*Periskopvisier*):** In operational **KG 76** jet combat, pilots frequently abandoned level `Lotfe 7K` runs in favor of **shallow/medium dive-bombing (`20°–40°`)** using the **BZA 1** dive computer + port-mounted aiming glass (`BZA 1 — ZIELANLAGE · STURZ` `[REPO]`) or *PV 1B* periscopic dive sight `[SECONDARY]`.
3. **`RF 2C` (*Rückblickfernrohr 2C*, Steinheil Söhne, overhead starboard):** **Important correction vs common myth `[REPO]` `[PRIMARY/SECONDARY]`:** `RF 2C` is a pressure-tight **rearward-looking** roof periscope (originally for rear-hemisphere threat warning / aiming fixed aft MG 151 cannons on prototypes), **not** the primary downward bombing optic. Do not map `RF 2C` as the bombing sight camera — map `Lotfe 7K` (down/forward nadir column) and `BZA 1` (forward-left shallow-dive glass).

### 4.4 ASCII Reticle & Period German Labels (`Lotfe 7C/7D/7K`)

```text
          Lotfe 7 Optical Reticle (1.4x, 35° FOV — Carl Zeiss Jena)
                     .-=========================-.
                 .-'              |                '-.
               .'                 | Kurslinie         '.
              /                   | (Abdrift = 0°)      \
             |                    |                      |
             |      - - - - - - - + - - - - - - -        | <-- Vorhalt / Ziel-
             |                    |   (target held       |     marke (drop line)
             |                    |    stationary)       |
              \                   |                     /
               '.             [RÜCKTRIFT]             .'
                 '-.              |                .-'
                     '-=========================-'
   External glass / side drum indicators: HÖHE (m), FAHRT (km/h), ABDRIFT (°),
   VORHALT (°), NACHLAUF (s / Strich), AUSLÖSUNG (EIN/AUS).
```

| Period German Label | English Equivalent | Simulation Binding |
| --- | --- | --- |
| `ABDRIFT` (°) | Drift angle (crosswind crab) | `heading - groundTrack` |
| `VORHALT` (°) | Forward dropping / lead angle | `theta_d` (`0°–60°` dial) |
| `HÖHE` (m) | Altitude above target | `H_msl - H_t` |
| `FAHRT` (km/h) | Groundspeed / TAS input | `V_g * 3.6` |
| `RÜCKTRIFT` / `NACHLAUF` | Ballistic trail / lag compensation | `trailM` / `trailMrad` |
| `KURSEINSTELLUNG` / `PATIN PDS` | Autopilot course steering | `BombsightAutopilotInput` |
| `AUSLÖSUNG` (`AUTO` / `HAND`) | Auto-release contact vs manual override | `AutoReleaseEnabled` |
| `STURZ` / `BZA 1` | Shallow-dive computer mode (Ju 88 / Ar 234) | `DiveComputed` mode |
| `REIHENABWURF` (`RAB` / `RS`) | Intervalometer stick spacing | `ReleaseMode.Train` |

### 4.5 Exact Solver Equations (Lotfe 7 Mode)

Structurally identical tachometric solution to Section 2.5 (metric units: `H` in meters, `V` in `m/s`), with two key differences for realism:
1. **Optics & gimbal FOV:** `mag = 1.4×`, `fovDeg = 35.0°`, maximum forward look angle `70°` from nadir (`60°` dial mark).
2. **Release gate:** Auto-release via **electrical contact** (`AUSLÖSUNG`) when `|ψ_err| <= 0.5°`, `θ_s <= θ_d`, and bay doors open (or immediately on manual `HAND` override). Note **Ar 234 B-2** external-rack loadout (`3× SC 500` / `1× SC 1000`) has **no bomb-bay doors**, so door interlock is bypassed automatically when `hasBayDoors == false`.

---

## 5. Luftwaffe Stuvi 5B Dive-Bombing Sight (+ BZA 1)

- **Fleet assignment:** `ju88-a4` (primary dive-bombing sight on pilot's glare coaming `[REPO]`; paired with underwing dive brakes & *Sturzflugautomatik* automatic pull-out). *(Note: `ar234-b2` used **BZA 1**, not Stuvi 5B.)*
- **Primary docs:** Zeiss-Ikon Dresden *Stuvi 5B* (`Fl. 52870` `[PRIMARY/SECONDARY]`), *Ju 88 A-4 Flughandbuch* (dive-bombing procedure).
  - **Catalog discrepancy flagged `[REPO]`:** `tools/blender/build_ju88_cockpit.py:177` currently paints the placard `"STUVI 5B  Fl.52950"`. Primary Luftwaffe *Anforderungszeichen* sources list **`Fl. 52870`** for *Stuvi 5B* (whereas `Fl. 52955` is `Revi 16B`). Confirm against a Teil 9C sheet before changing the placard texture.

### 5.1 Operating Principle & Couplings

The **Stuvi 5B** (*Sturzvisier 5B*) is a gyro/pendulum-compensated **mechanical-optical reflex dive-bombing sight**:
- **Pre-dive manual inputs:** Target elevation / release **altitude** (`m`), estimated **wind speed & direction** (manual dial or *IWG 1* wind-speed transmitter `[SECONDARY]`), and planned **dive angle** (`45°–70°` for Ju 88 A-4 with dive brakes deployed).
- **Dynamic reticle shift:** Unlike a fixed `Revi` ring, an internal mechanical cam/prism linkage shifts the illuminated reticle pip vertically (in degrees / *Strich*) as a function of barometric altitude, dive angle, airspeed, and wind — eliminating mental lead calculation during steep dives.
- **Dive-brake & *Sturzflugautomatik* coupling:** Deploying the Ju 88 A-4 underwing slat dive brakes arms the automatic pull-out sequence (`STURZFLUGBREMSE / BZA: EIN · AUS · ABFANGAUTOMATIK` `[REPO]`):
  1. Pilot sets contact altimeter (`FuG` / barometric **pull-out buzzer / warning lamp** threshold, typically `600–800 m` AGL).
  2. Rolls into `45°–70°` dive with brakes out (stabilizes IAS around `450–500 km/h` / `125–139 m/s`).
  3. Places the shifted Stuvi pip on the target, holds until contact buzzer / release height.
  4. Presses stick bomb-release button → bombs release → **automatic elevator trim-tab bias (`~4–5 G` recovery `[ESTIMATE]`)** pulls the Ju 88 out above blast/ground clearance and retracts dive brakes.

### 5.2 Reticle, Labels & Exact Solver Equation

```text
          Stuvi 5B Reflex Combiner (Dynamic Pip Shift along Vertical Axis)
                      +---------------------------+
                      |             |             |
                      |        ---  |  ---        |  <-- Fixed horizontal wings
                      |       (    (+)    )       |      (boresight / roll cue)
                      |             |             |
                      |             |             |
                      |           --+--           |  <-- Dynamic drop pip
                      |             o             |      (shifted down delta_dep
                      |             |             |       for H, V, gamma, wind)
                      +---------------------------+
```

**Exact zero-alloc dive equation** (identical to fighter-bomber equation in Section 7.2, plus automatic dynamic pip pitch offset):
$$\delta_{\text{pip}}(H, V, \gamma, \mathbf{v}_w) = \operatorname{atan2}\!\left(H,\, R_{\text{imp}}\right) - \gamma + \alpha - \theta_{\text{mount}}$$
where `R_imp` is the exact forward ground distance from the release point to impact using the `StoreSystem.cs` drag integrator from current dive angle `γ = -asin(v_z / ||v||)` and speed `||v||`.

**Example Ju 88 A-4 check (`[ESTIMATE]` from `StoreSystem.cs` `sc-500`, `Cd = 0.70`, ISA):** At `450 km/h IAS` (`125 m/s IAS`, `132.5 m/s TAS`), `60°` dive, release at `1,200 m AGL` (recovery ~`600 m`): `t_f = 8.33 s`, `X_imp = 507.6 m`, **`δ = 123.4 mrad` (`7.07°` / `117.8 Strich`)** below flight path!

**Period German labels:** `STURZFLUG-VISIER STUVI 5B`, `ZIELHÖHE (m)`, `WINDSTÄRKE (m/s)`, `STURZWINKEL (°)`, `ABFANGBUZZER / HÖHENWARNUNG`, `STURZFLUGBREMSE EIN/AUS`, `ABFANGAUTOMATIK`.

---

## 6. Goerz GV 219, Estoppey D-8 & Legacy Optical Drift Sights

### 6.1 Goerz GV 219 / GV 219d (`ju52-3m` auxiliary bomber)

- **Fleet assignment:** `ju52-3m` (auxiliary bomber `g4e`/`g7e` carrying `10× SC 50` internal bay `[REPO]` `loadouts.json`). Early Ju 88 / Fw 189 / pre-war Luftwaffe types also used `GV 219d` (`Fl. 52375-1`, C.P. Goerz Berlin/Vienna `[PRIMARY]`).
- **Operating principle:** Simple non-gyro **mechanical sight frame** with **spirit levels** (*Libellen*), altitude/airspeed scales, and an **optical groundspeed-timing pair of crossbars**:
  1. Level the sight using the spirit bubble (requires dead-steady unaccelerated flight).
  2. Measure groundspeed `V_g` by timing a ground landmark between an **upper/forward timing angle `α₁`** and **lower angle `α₂`** (measured from nadir):
     $$V_g = \frac{H\,(\tan\alpha_1 - \tan\alpha_2)}{\Delta t_{\text{timing}}}$$
  3. Read/set the **computed drop angle** `θ_d = atan2(V_g · t_f - T, H)` on the mechanical degree arc (`0°–60°`), align target drift laterally using the grid wires (no autopilot — pilot steers verbal left/right), and pull the manual release handle when the target crosses the `θ_d` hairline.

```text
          Goerz GV 219 Mechanical Frame / Simple Optical Drift Grid
                      +---[ Spirit Level: ( o ) ]---+
                      |      \      |      /        |
                      |  -----\-----|-----/-----    | <-- alpha_1 timing wire
                      |        \    |    /          |
                      |  -------+---+---/-------    | <-- drop hairline (theta_d)
                      |          \  |  /            |
                      |  ---------\-+-/---------    | <-- alpha_2 / nadir ref
                      +-----------------------------+
```

- **Period German labels:** `BOMBENRICHTGERÄT GV 219`, `FLUGHÖHE (m)`, `GESCHWINDIGKEIT (km/h)`, `ABDRIFT (°)`, `VORHALTEWINKEL (°)`, `LIBELLE` (spirit level).

### 6.2 Estoppey D-8 (USAAF Low-Altitude Tactical Sight — `a20g`, early `b25j`/`b26b` note)

- **Historical context:** Mass-produced by National Cash Register Co. during WW2 from an interwar design `[SECONDARY]`. A cheap, rugged **pendulum-stabilized, clock-timer low-altitude mechanical bombsight** with no complex gyro telescope — used extensively on early/tactical low-level **A-20**, **B-25**, and **B-26** runs (and Lend-Lease Soviet aircraft) when carrying no Norden M-9.
- **A-20G note (`[REPO]`):** Iron Skies' `a20g` is the **solid-nose 6× .50 cal gunship**, fitted with an **`N-3B / N-6` reflector sight** (not a glass-nose Norden bay). Bomb aiming uses fixed reflector depression / low-level skip-bomb visual cues (Section 7). Glass-nose A-20B/C/J/K variants used either Norden M-9 or Estoppey D-8.

---

## 7. Fighter-Bomber & Low-Level Reflector / Gyro Gunsight Bombing

- **Fleet assignment (15 bomb-capable types + clean `p47b`):** `p47d-25`, `p51d-25`, `p38j`, `typhoon-1b`, `tempest-v`, `spitfire-mk9`, `spitfire-mk14`, `bf109-g6`, `bf109-k4`, `bf110-g4`, `fw190-a8`, `fw190-d9`, `me262-a1a`, `a20g`, `mosquito-fb6` (plus unarmed-rack `p47b` carrying `N-3B`).
- **Owner-preference / UI rule (`[REPO]` `docs/wiki/owner-preferences.md`):** **No arcade 3D floating ground markers or artificial CCIP diamonds!** Players aim through the authentic cockpit reflector/gyro reticle using **known ring radius, depression ticks, pilot kneeboard tables, and nose/cowling visual references**.

### 7.1 Verified Gunsights in Iron Skies Cockpits (`[REPO]` + `[PRIMARY/SECONDARY]`)

| Gunsight | Iron Skies Aircraft (`[REPO]` builder) | Reticle Geometry & Mil Dimensions | Bomb-Mode Notes |
| --- | --- | --- | --- |
| **K-14A** (gyro) | `p47d-25`, `p51d-25` | Fixed center cross/pip + gyro ring of **6 diamonds** scaled to target wingspan (`30–120 ft`); switchable `FIXED` / `FIXED & GYRO` / `GYRO` `[PRIMARY/REPO]`. | Use **`FIXED`** mode for dive bombing (gyro pip wanders under G/pitch rate during pull-in/release!). |
| **N-3B / N-6 / L-3** | `a20g`, `b25j` (+ ring sight), `b26b`, `p38j`, `p47b` | Fixed center dot + cardinal crosshairs + **`70 mrad` dia (`35 mrad` radius)** ring `[SECONDARY]`. | No depression drum; pilot memorizes ring-bottom / cowling offset at `30°–45°` dives. |
| **RAF Mk II / Mk II*** | `spitfire-mk9` (8B/2361), `typhoon-1b`, `mosquito-fb6` | Fixed center dot/cross + **`100 mrad` dia (`50 mrad` radius)** ring (ring diameter ≈ `5.73°`, horizontal stadia) `[SECONDARY]`. | At `45°`, `1,000 ft`, `300 kt` → `54 mrad` (just outside bottom ring rim!). |
| **Ferranti G.G.S. Mk IID** | `spitfire-mk14`, `tempest-v` | Fixed cross + gyro ring (**`~118 mrad` dia / `59 mrad` radius** nominal fixed/standard scale `[SECONDARY]`), arched combiner `[REPO]`. | Select fixed cross (`GYRO OFF`) or fixed+gyro reference for consistent dive pip. |
| **Revi 16B** (`Fl. 52955`) | `bf109-g6`, `bf109-k4`, `bf110-g4`, `fw190-a8`, `me262-a1a` | Fixed center cross/dot + **`100 mrad` dia (`50 mrad` radius)** ring + deflection crossbars (`~10 mrad` ticks / `~100 Strich` scale `[SECONDARY]`). | Hinged amber sun filter; Me 262 A-2a carried bomb racks (`2× SC 250`). |
| **EZ 42** (gyro) | `fw190-d9` *(variant choice — dossier flags standard D-9 used Revi 16B)* | Fixed cross + scalable gyro diamond/circle (`SPANNWEITE` wingspan table) `[REPO/SECONDARY]`. | Lock/disable gyro lead (`FIXED`) during bomb dive. |
| *(Legacy ref: Revi C/12D)* | Earlier Luftwaffe fighters (ref baseline) | Fixed `100 mrad` ring + center cross + tick lines (`50 mrad` radius) `[SECONDARY]`. | Superseded by Revi 16B on all modeled Iron Skies fighters. |

### 7.2 Exact Mil Depression Equation (Fixed Gunsight)

Let aircraft release altitude above target be `H` (m), true airspeed `V_TAS` (m/s), dive angle **`γ` positive nose-down** (rad), aircraft angle of attack `α` (rad), and gunsight optical mount pitch relative to fuselage datum `θ_mount` (rad, positive nose-up). Using the `StoreSystem.cs` drag integrator to obtain horizontal ground range `X_imp(H, V_TAS, γ, v_wind)` down to target elevation `z = 0`:

1. **Line-of-sight depression below horizontal:**
   $$\phi_{\text{LOS}} = \operatorname{atan2}(H,\, X_{\text{imp}})$$
2. **Depression below the flight-path (velocity) vector:**
   $$\delta_{\text{fp}} = \phi_{\text{LOS}} - \gamma$$
3. **Actual reticle depression below the fixed gunsight center dot (boresight):**
   $$\delta_{\text{reticle}} = \delta_{\text{fp}} + (\alpha - \theta_{\text{mount}}), \qquad \delta_{\text{mrad}} = 1000 \cdot \delta_{\text{reticle}}$$
   *(At high-speed dive `AoA ≈ 0°–1.5°`, `α - θ_mount` is typically `~0–25 mrad`, shifting the aim point slightly **higher** on the glass when nose pitch sits above the velocity vector. Computing exact `α` via `AircraftSimulator` state keeps `BombsightModel` exact!)*
4. **IAS ↔ TAS conversion at release height `H`:**
   $$V_{\text{TAS}} = \frac{V_{\text{IAS}}}{\sqrt{\rho(H) / \rho_0}}$$

### 7.3 Computed Fighter-Bomber Dive-Depression Tables (`[ESTIMATE]` from `StoreSystem.cs`)

All values computed via exact ISA + `StoreSystem.cs` quadratic drag for **`an-m64-500`** (`227 kg`, `A = 0.0995 m²`, `C_d = 0.70`, zero wind, `α - θ_mount = 0°`), displayed as **`mrad (deg)` below the flight-path vector**. *(Compare visually against `Revi 16B` / `Mk II` ring radius = **`50 mrad`** and `N-3B` ring radius = **`35 mrad`**.)*

**Dive angle `γ = 10°` (shallow glide / low-level)**
| Release `H` (ft / m) | 200 kt IAS | 250 kt IAS | 300 kt IAS | 350 kt IAS | 400 kt IAS | 450 kt IAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 ft (152 m) | 186 (10.7°) | 141 (8.1°) | 110 (6.3°) | 89 (5.1°) | 73 (4.2°) | 61 (3.5°) |
| 1,000 ft (305 m) | 281 (16.1°) | 220 (12.6°) | 177 (10.2°) | 147 (8.4°) | 124 (7.1°) | 106 (6.1°) |
| 2,000 ft (610 m) | 404 (23.1°) | 327 (18.7°) | 271 (15.6°) | 230 (13.2°) | 199 (11.4°) | 173 (9.9°) |
| 3,000 ft (914 m) | 487 (27.9°) | 402 (23.0°) | 340 (19.5°) | 293 (16.8°) | 256 (14.6°) | 226 (13.0°) |
| 4,000 ft (1,219 m) | 549 (31.5°) | 460 (26.4°) | 394 (22.6°) | 343 (19.6°) | 302 (17.3°) | 270 (15.4°) |

**Dive angle `γ = 20°` (shallow tactical dive)**
| Release `H` (ft / m) | 200 kt IAS | 250 kt IAS | 300 kt IAS | 350 kt IAS | 400 kt IAS | 450 kt IAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 ft (152 m) | 132 (7.5°) | 94 (5.4°) | 71 (4.1°) | 55 (3.1°) | 44 (2.5°) | 35 (2.0°) |
| 1,000 ft (305 m) | 212 (12.2°) | 159 (9.1°) | 123 (7.1°) | 98 (5.6°) | 80 (4.6°) | 66 (3.8°) |
| 2,000 ft (610 m) | 320 (18.3°) | 251 (14.4°) | 202 (11.6°) | 166 (9.5°) | 139 (7.9°) | 117 (6.7°) |
| 3,000 ft (914 m) | 393 (22.5°) | 317 (18.2°) | 261 (14.9°) | 219 (12.5°) | 186 (10.7°) | 160 (9.2°) |
| 4,000 ft (1,219 m) | 448 (25.7°) | 368 (21.1°) | 308 (17.7°) | 262 (15.0°) | 226 (12.9°) | 196 (11.3°) |

**Dive angle `γ = 30°` (standard fighter-bomber dive)**
| Release `H` (ft / m) | 200 kt IAS | 250 kt IAS | 300 kt IAS | 350 kt IAS | 400 kt IAS | 450 kt IAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 ft (152 m) | 95 (5.5°) | 66 (3.8°) | 48 (2.8°) | 37 (2.1°) | 29 (1.7°) | 23 (1.3°) |
| 1,000 ft (305 m) | 160 (9.2°) | 116 (6.7°) | 88 (5.0°) | 68 (3.9°) | 55 (3.1°) | 44 (2.5°) |
| 2,000 ft (610 m) | 251 (14.4°) | 192 (11.0°) | 150 (8.6°) | 121 (6.9°) | 99 (5.7°) | 82 (4.7°) |
| 3,000 ft (914 m) | 313 (18.0°) | 247 (14.2°) | 199 (11.4°) | 163 (9.4°) | 136 (7.8°) | 115 (6.6°) |
| 4,000 ft (1,219 m) | 361 (20.7°) | 291 (16.7°) | 239 (13.7°) | 199 (11.4°) | 168 (9.6°) | 144 (8.2°) |

**Dive angle `γ = 45°` (preferred USAAF / RAF precision dive)**
| Release `H` (ft / m) | 200 kt IAS | 250 kt IAS | 300 kt IAS | 350 kt IAS | 400 kt IAS | 450 kt IAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 ft (152 m) | 60 (3.4°) | 41 (2.3°) | 29 (1.7°) | 22 (1.3°) | 17 (1.0°) | 14 (0.8°) |
| 1,000 ft (305 m) | 104 (6.0°) | 74 (4.2°) | 54 (3.1°) | 42 (2.4°) | 33 (1.9°) | 26 (1.5°) |
| 2,000 ft (610 m) | 169 (9.7°) | 126 (7.2°) | 96 (5.5°) | 76 (4.3°) | 61 (3.5°) | 50 (2.9°) |
| 3,000 ft (914 m) | 215 (12.3°) | 165 (9.5°) | 130 (7.5°) | 105 (6.0°) | 86 (4.9°) | 71 (4.1°) |
| 4,000 ft (1,219 m) | 250 (14.3°) | 197 (11.3°) | 159 (9.1°) | 129 (7.4°) | 107 (6.1°) | 90 (5.2°) |

**Dive angle `γ = 60°` (steep dive-bomber / Ju 88 / precision fighter dive)**
| Release `H` (ft / m) | 200 kt IAS | 250 kt IAS | 300 kt IAS | 350 kt IAS | 400 kt IAS | 450 kt IAS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 500 ft (152 m) | 35 (2.0°) | 24 (1.4°) | 17 (1.0°) | 13 (0.7°) | 10 (0.6°) | 8 (0.5°) |
| 1,000 ft (305 m) | 63 (3.6°) | 44 (2.5°) | 32 (1.8°) | 24 (1.4°) | 19 (1.1°) | 15 (0.9°) |
| 2,000 ft (610 m) | 104 (6.0°) | 76 (4.4°) | 58 (3.3°) | 45 (2.6°) | 36 (2.1°) | 29 (1.7°) |
| 3,000 ft (914 m) | 134 (7.7°) | 102 (5.8°) | 79 (4.5°) | 63 (3.6°) | 51 (2.9°) | 42 (2.4°) |
| 4,000 ft (1,219 m) | 158 (9.0°) | 123 (7.0°) | 97 (5.6°) | 78 (4.5°) | 64 (3.7°) | 53 (3.1°) |

**Bomb-class sensitivity at `45°` dive, `2,000 ft` (`610 m`), `300 kt IAS` (`stores.json` `C_d = 0.70`):**

| Store ID | Fall time `t_f` (s) | Ground range `X` (m) | Depression `mrad (deg)` | Impact speed (m/s) |
| --- | ---: | ---: | ---: | ---: |
| `sc-50` | 4.91 | 499.1 | 99.3 (5.69°) | 163.0 |
| `an-m64-500` / `uk-mc-500` | 4.79 | 502.2 | 96.3 (5.52°) | 171.3 |
| `sc-250` | 4.78 | 502.4 | 96.1 (5.51°) | 171.9 |
| `sc-500` | 4.73 | 503.6 | 94.9 (5.44°) | 175.5 |
| `sc-1000` | 4.73 | 503.8 | 94.7 (5.43°) | 176.1 |
| `an-m65-1000` / `uk-mc-1000` | 4.69 | 504.9 | 93.7 (5.37°) | 179.3 |

*Key tactical takeaway:* Across the entire 50 kg – 1,000 kg fighter-bomber fleet, bomb type shifts dive depression by only **`±3 mrad` (`±0.17°`)**. Airspeed, dive angle, and release altitude dominate — which explains why WW2 fighter pilots successfully used a single laminated kneeboard table and their gunsight ring rim!

### 7.4 ASCII Reflector Reticle Comparison (Showing `50 mrad` Cue)

```text
    Revi 16B / Mk II (100 mrad dia)       K-14A (Fixed + 6-Diamond Gyro)
            . - - - .                              .   .
         .'     |     '.                        ◇         ◇
        /       |       \                      ----  +  ----   <-- FIXED mode
       |  ------+------  |  <-- 0 mrad          ◇         ◇        for bombing
        \       |       /                          .   .
         '.     |     .'                  (30-120 ft span dial; outer edge
            ' - * - '   <-- 50 mrad        varies continuously with range)
     (45°/1,000 ft/300 kt = 54 mrad:
      aim just below the bottom rim)

    N-3B / N-6 (70 mrad dia)              G.G.S. Mk IID (118 mrad dia nom.)
             . - - .                            . - - - - .
           /    |    \                       .'      |      '.
          | ----+---- | <-- 0 mrad          |   -----+-----   | <-- 0 mrad
           \    |    /                       '.      |      .'
             ' -* - '   <-- 35 mrad             ' - - - - '   <-- 59 mrad
```

---

## 8. Level-Bombing Benchmark Table (`StoreSystem.cs` Drag Parity)

Computed with exact `Isa.Sample` + `StoreSystem.cs` drag (`C_d = 0.70`, `0.75` for `uk-hc-4000`, `dt = 0.005 s`, zero headwind). `xwind10` = lateral drift for a steady `10 m/s` (`19.4 kt`) crosswind (`= 10 × t_f`).

| Aircraft Profile | Store | Altitude `H` (m) | `TAS` (m/s) | `t_vac` (s) | `t_f` (s) | Range `X` (m) | Drop Angle (vac) | Trail `T` (m / mrad) | `xwind10` (m) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B-17G / B-24J (20k ft) | `an-m64-500` | 6,096 | 92.6 | 35.26 | 40.69 | 2,743 | 24.23° (28.17°) | 1,024 / 166.4 | 406.9 |
| B-17G / B-24J (25k ft) | `an-m64-500` | 7,620 | 97.7 | 39.42 | 46.31 | 3,202 | 22.79° (26.81°) | 1,322 / 171.8 | 463.1 |
| B-17G / B-24J (25k ft) | `an-m65-1000` | 7,620 | 97.7 | 39.42 | 43.62 | 3,437 | 24.27° (26.81°) | 825 / 107.8 | 436.2 |
| B-25J / B-26B (10k ft) | `an-m64-500` | 3,048 | 102.9 | 24.93 | 27.49 | 2,216 | 36.02° (40.09°) | 613 / 198.4 | 274.9 |
| Lancaster / Halifax (18k ft) | `uk-mc-1000` | 5,486 | 97.7 | 33.45 | 36.45 | 2,935 | 28.15° (30.78°) | 626 / 113.6 | 364.5 |
| Lancaster Cookie (18k ft) | `uk-hc-4000` | 5,486 | 92.6 | 33.45 | 37.98 | 2,643 | 25.72° (29.45°) | 874 / 158.0 | 379.8 |
| He 111 H-16 (4 km) | `sc-250` | 4,000 | 88.9 | 28.56 | 31.83 | 2,195 | 28.76° (32.41°) | 635 / 157.4 | 318.3 |
| Ju 88 A-4 (5 km) | `sc-500` | 5,000 | 105.6 | 31.93 | 35.50 | 2,930 | 30.37° (34.00°) | 818 / 162.1 | 355.0 |
| Ar 234 B-2 (6 km jet) | `sc-500` | 6,000 | 194.4 | 34.98 | 40.09 | 5,514 | 42.58° (48.58°) | 2,280 / 363.1 | 400.9 |
| Ju 52/3m (2 km aux) | `sc-50` | 2,000 | 61.1 | 20.20 | 22.11 | 1,088 | 28.54° (31.67°) | 263 / 130.7 | 221.1 |

*Notice Ar 234 B-2:* At `700 km/h` (`194.4 m/s`), the `sc-500` bomb falls **`5.5 km` forward** with **`2.28 km` trail (`363.1 mrad`)**, far beyond the Norden M-9's `230 mil` limit — demonstrating why fast jet bombing required either specialized high-trail `Lotfe 7K` scaling or `BZA 1` shallow-dive runs!

---

## 9. Complete 27-Aircraft Bombsight Mapping Table

Verified directly against `game/assets/aircraft/` and `tools/blender/build_*cockpit*.py` (`[REPO]`):

| # | Directory ID | Aircraft | Modeled Cockpit Sight / AP (`[REPO]`) | Historical Primary Bombsight | Secondary / Tactical Optic | Coupling / Release | Key Gap / Variant Note |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | `b17g` | Boeing B-17G | C-1 autopilot box (pedestal) | **Norden M-9 / M-9B** | X-1 reflex attach; visual lead-drop | C-1 3-axis AP + auto-release + B-2/B-3A | Simplified nose in `_lod0.glb`; no `*_bombardier.glb` |
| 2 | `b24j` | Consolidated B-24J | C-1 autopilot box + `PDI` dial | **Norden M-9 / M-9B** | X-1 reflex; wing-follow lead | C-1 AP + PDI + auto-release | Chin skin opaque in `_lod0.glb`; no `*_bombardier.glb` |
| 3 | `lancaster-b1` | Avro Lancaster B Mk I | Pilot deck only (no bombsight) | **RAF Mk XIV / XIVA** | **SABS Mk II/IIA** (617 Sqn Tallboy) | Manual pickle + verbal/PDI (`Type 5D/VII`) | Simplified nose in `_lod0.glb`; no `*_bombardier.glb` |
| 4 | `halifax-b3` | HP Halifax B Mk III | Pilot deck + `Autopilot attitude box` | **RAF Mk XIV / XIVA** | Mk IX legacy (early marks) | Manual pickle + verbal/PDI | Simplified nose in `_lod0.glb`; no `*_bombardier.glb` |
| 5 | `b25j` | NA B-25J Mitchell | `N-3B` + ring sight + `PDI` dial (pilot deck); glazed nose w/ Norden (`build_b25j.py`) | **Norden M-9** (glass-nose) | **N-3B** / **Estoppey D-8** (strafer/skip) | PDI manual (optional C-1) | Glazed nose in `_lod0.glb`; no `*_bombardier.glb` |
| 6 | `b26b` | Martin B-26B Marauder | `N-3B` + `PDI` dial | **Norden M-9** | Estoppey D-8 (low-level) | PDI manual / C-1 auto (glass-nose) | Simplified nose in `_lod0.glb`; no `*_bombardier.glb` |
| 7 | `he111-h16` | Heinkel He 111 H-16 | `Lotfe 7C` (`Fl.52640`) + `LotfeDial` *(dossier notes `Revi C/12D` on pilot deck)* | **Lotfe 7C / 7D** | Siemens *Kurssteuerung K 4ü* / `LKu 4` | Autopilot-coupled auto-release + `RAB` | Glazed nose in `_lod0.glb`; no `*_bombardier.glb` |
| 8 | `ju88-a4` | Junkers Ju 88 A-4 | `Stuvi 5B` (`Fl.52950*`) + `Lotfe 7C` + `BZA` | **Lotfe 7C / 7D** (level) + **Stuvi 5B** (dive) | `BZA 1` shallow-dive computer | `Sturzflugautomatik` + `Lotfe` auto | `*`Check `Fl. 52870` vs `Fl.52950` placard |
| 9 | `a20g` | Douglas A-20G Havoc | `N-3B / N-6` reflector | **N-3B / N-6** (gunship/skip) | Estoppey D-8 (glass-nose A-20B/C/J) | Manual pickle, fixed depression | Solid-nose 6× .50 cal variant |
| 10 | `mosquito-fb6` | DH Mosquito FB Mk VI | `Mk II` reflector | **Mk II / II*** reflector | *(Mk XIV only on B.IV/B.XVI bombers)* | Manual pickle, glide/skip/low-level | Fighter-bomber has no glazed nose |
| 11 | `ar234-b2` | Arado Ar 234 B-2 | `Lotfe 7K` + `BZA 1` + `RF 2C` rear peri | **Lotfe 7K** (level) / **BZA 1** (dive) | `PV 1B` dive periscope (`RF 2C` = **rear**) | **Patin PDS** 3-axis AP + auto-release | Do not treat `RF 2C` as bomb lens |
| 12 | `ju52-3m` | Junkers Ju 52/3m | Transport panel (no sight) | **Goerz GV 219 / GV 219d** (aux `g4e`/`g7e`) | Visual drift timing | Manual release handle (`10xsc50`) | No bombsight modeled in cockpit yet |
| 13 | `p47d-25` | Republic P-47D-25 | `K-14A` gyro gunsight | **K-14A** (`FIXED` mode) | Wing/nose string protractor | Manual pickle, `30°–45°` dive | Switch `K-14A` off gyro during dive |
| 14 | `p51d-25` | NA P-51D-25 Mustang | `K-14A` gyro gunsight | **K-14A** (`FIXED` mode) | Pilot kneeboard mil table | Manual pickle, `30°–45°` dive | Dossier notes dimmer rheostat TBD |
| 15 | `p38j` | Lockheed P-38J-25 | `N-3B / L-3` reflector | **N-3B** (or Droop Snoot Norden*) | `70 mrad` ring / nose cue | Manual pickle, `30°–45°` dive | `*`Only `P-38J Droop Snoot` carried Norden |
| 16 | `typhoon-1b` | Hawker Typhoon Mk Ib | `Mk II` reflector | **Mk II** reflector | `100 mrad` ring (bombs + RP-3) | Manual pickle, `20°–45°` dive | Standard Bomphoon fit |
| 17 | `tempest-v` | Hawker Tempest Mk V | `G.G.S. Mk IID` | **G.G.S. Mk IID** | Fixed cross / `118 mrad` ring | Manual pickle, `20°–45°` dive | Check fixed-reticle toggle |
| 18 | `spitfire-mk9` | Spitfire LF Mk IX | `Mk II*` (Ref 8B/2361) | **Mk II*** reflector | Optional late-1944 `G.G.S. Mk IID` | Manual pickle, `30°–45°` dive | Late-44 Mk IID fit photo-dependent |
| 19 | `spitfire-mk14` | Spitfire Mk XIV | `G.G.S. Mk IID` | **G.G.S. Mk IID** | Fixed cross / ring cue | Manual pickle, `30°–45°` dive | — |
| 20 | `bf109-g6` | Bf 109 G-6 | `Revi 16B` (`Fl. 52955`) | **Revi 16B** | `100 mrad` ring / crossbars | Manual pickle, `30°–60°` dive | *Jabo* `ETC 500/IXb` fit |
| 21 | `bf109-k4` | Bf 109 K-4 | `Revi 16B` (`Fl. 52955`) | **Revi 16B** | `100 mrad` ring / crossbars | Manual pickle, `30°–60°` dive | *Jabo* `SC 250` / `SC 500` |
| 22 | `bf110-g4` | Bf 110 G-4 | `Revi 16B` (`Fl. 52955`) | **Revi 16B** *(earlier C/E used Stuvi)* | `100 mrad` ring / crossbars | Manual pickle, shallow/medium dive | Night-fighter primary; Jabo secondary |
| 23 | `fw190-a8` | Fw 190 A-8 | `Revi 16B` (`Fl. 52955`) | **Revi 16B** | `100 mrad` ring / crossbars | Manual pickle, `30°–45°` dive | *Jabo* `ETC 501` fit |
| 24 | `fw190-d9` | Fw 190 D-9 | `EZ 42` gyro gunsight | **EZ 42** (`FIXED`) / **Revi 16B** | Wingspan reticle locked fixed | Manual pickle, `30°–45°` dive | Many D-9s carried Revi 16B in reality |
| 25 | `me262-a1a` | Me 262 A-1a | `Revi 16B` (`Fl. 52955`) | **Revi 16B** (`TSA 2A` / `A-2a` mod) | High-speed shallow glide `15°–30°` | Manual pickle (`2× SC 250` racks) | `A-2a/U2` glass-nose Lotfe 7K excluded |
| 26 | `c47` | Douglas C-47 Skytrain | Sperry `A-3 / C-1` AP | *(none — unarmed transport)* | — | — | No `loadouts.json` (`[REPO]`) |
| 27 | `p47b` | Republic P-47B | `N-3B` reflector | *(none — clean early fighter)* | — | — | No `loadouts.json` / no bomb racks (`[REPO]`) |

---

## 10. Zero-Alloc Deterministic C# Solver Spec (`BombsightModel.cs`)

Design targets aligned with Iron Skies' engine-free rules (`src/IronSkies.FlightModel/`, zero heap allocations, `double` + `DeterministicMath` only, `<= 1,200` lines):

```csharp
public enum BombsightKind : byte
{
    None = 0,
    NordenM9 = 1,      // Tachometric + C-1 AP + auto-release
    RafMk14 = 2,       // Preset vector triangle + sword graticule + PDI
    RafSabs = 3,       // Tachometric precision + auto-release (No. 617 Sqn)
    Lotfe7 = 4,        // 1.4x/35° tachometric + K 4ü / Patin AP + auto-release
    Lotfe7K = 5,       // Single-seat Ar 234 variant (same math, cockpit camera + yoke stow)
    Stuvi5B = 6,       // Gyro/baro computed dive pip + pull-out warning
    GoerzGv219 = 7,    // Non-gyro drift grid + 2-angle timing groundspeed
    FixedReflector = 8 // K-14A (fixed), N-3B, Mk II, G.G.S. Mk IID, Revi 16B, EZ 42 (fixed)
}

public readonly struct BombsightSolution
{
    public bool Valid;
    public double TimeOfFallS;
    public double DropAngleRad;        // Level sights: from nadir; dive: phi_LOS
    public double TrailMeters;
    public double TrailMrad;
    public double ImpactEastM;         // Relative to release point (world frame)
    public double ImpactNorthM;
    public double DriftRad;            // heading - groundTrack
    public double PdiNormalized;       // -1 (steer Left/Port) .. +1 (Right/Stbd)
    public double DiveDepressionMrad;  // Below boresight (includes AoA - theta_mount)
    public bool AutoReleaseReady;      // Sighting angle <= drop angle && PDI gate && doors open
}
```

- **Fixed-step integrator (zero alloc, deterministic):** Use `dt = 0.05 s` RK2 (midpoint) up to `maxSteps = 2,400` (`120 s` max fall time — covers `12 km` drops with safety margin), calling `Isa.Sample` and `(store.MassKg, store.ReferenceAreaM2, store.CdFreeFall)` directly. At `<= 1 Hz` HUD/autopilot update rate (`~100–900` iterations), cost is `< 15 µs` on CPU with zero GC pressure.
- **No `System.Math` transcendentals or `float`:** Route `Sqrt`, `Atan2`, `Sin`, `Cos`, `Clamp`, `Abs` exclusively through `DeterministicMath`.
- **Localization compatibility (Spec 0060 / ADR-0029):** Store **canonical English sight IDs** (`"norden-m9"`, `"mk14-vector"`, `"lotfe-7c"`, `"lotfe-7k"`, `"stuvi-5b"`, `"gv-219"`, `"k14a"`, `"revi-16b"`, etc.) in aircraft/sight config JSONs; render period-authentic dial labels (`ABDRIFT`, `VORHALT`, `HÖHE`, `RÜCKTRIFT` / `TRAIL`, `DISC SPEED`, `TERMINAL VELOCITY`) in the bombsight overlay, keeping UI instructions localized across the 29 European WW2 languages.

---

## 11. Primary Sources & Open-Discrepancy Register

### Primary & Official Technical Sources
1. **USAAF / USN Norden & C-1:** *AN 11-30-69* / *T.O. 11-30-69* (Norden M-9 bombsight); *USAAF Bombardier's Information File (BIF)*; *TM 1-250* (*Precision Bombing Practice*); *USN OP 1326* (Mk XV Mod 1–3 bombsight); Minneapolis-Honeywell *C-1 Autopilot* technical orders (*T.O. 11-30-1* series).
2. **US Ordnance & Aircraft Manuals:** *TM 9-1980* (*Bombs for Aircraft*); *OP 1664* (*US Explosive Ordnance*); *AN 01-20EF-1* (B-17G); *AN 01-5E-1* (B-24J); *AN 01-60GE-1* (B-25J); *AN 01-35EB-1* (B-26B); *AN 01-40AL-1* (A-20G); *AN 01-60JE-1* (P-51D-25); *AN 01-65BC-1A* (P-47D-25).
3. **RAF Air Publications:** *AP 1730 Vol. 1 Ch. 9* (Mark XIV / XIVA Bomb Sight); *AP 1535* (RAF bombs & ballistics); *AP 3013* (sight/instrument servicing references); *AP 1565J / AP 1565TW* (Spitfire IX / XIV); *AP 1804A* (Typhoon Ib); *AP 2458C* (Tempest V); *AP 2019E* (Mosquito FB VI); *AP 2062A* (Lancaster B.I); *AP 1719C* (Halifax B.III).
4. **Luftwaffe Manuals & *Anforderungszeichen*:** *D.(Luft) T. 5205* (*Lotfe 7C / 7D* horizontal & glide bombing); *Fl. 52640* (Lotfe 7 series); *Fl. 52870* (Zeiss-Ikon *Stuvi 5B*); *Fl. 52375-1* (Goerz *GV 219d*, *Beschreibung o. 747/III*); *Fl. 52955* (*Revi 16B*); *Ar 234 B-2 Flugzeug-Handbuch Teil 0–10* (Dec 1944, Teil 9A); *Ju 88 A-4 Flugzeug-Handbuch Teil 1* (Dec 1941); *He 111 H-16 Teil 9A*.
5. **Iron Skies Repo Sources:** `docs/wiki/cockpits-and-optics.md`, `docs/wiki/owner-preferences.md`, `docs/research/cockpit-reference-research/*.md`, `docs/research/combat-and-armament/aircraft-payloads.md`, `tools/blender/gunsight_geometry.py`, `tools/blender/build_*cockpit*.py`, `game/assets/stores/stores.json`, `src/IronSkies.FlightModel/Combat/StoreSystem.cs`, `src/IronSkies.FlightModel/Atmosphere/Isa.cs`.

### Open Discrepancies & Items Requiring Primary-Page Confirmation
1. **Norden M-9 exact magnification & FOV (`[SECONDARY]`):** Online secondary sources diverge between `~1.5×–2.5×` narrow aperture and mistakenly copying Lotfe 7's `1.4× / 35°` figure. Confirm against *AN 11-30-69* / *OP 1326* optical schematic before locking camera FOV in the Norden viewport (recommend starting playtest at **`2.0× / 18°–22°` `[ESTIMATE]`** so high-altitude targets remain readable without excessive zoom).
2. **`Stuvi 5B` `Fl.` number mismatch (`[REPO]`):** `build_ju88_cockpit.py` labels `Stuvi 5B` as `Fl.52950`; Luftwaffe catalog lists **`Fl. 52870`** (with `Fl. 52955` = Revi 16B). Verify against *Ju 88 A-4 Teil 9C* before updating cockpit art.
3. **`stores.json` `cdFreeFall = 0.70` vs TM 9-1980 `~0.25–0.35`:** Current drag coefficient produces `645–836 m` more trail at `25,000 ft` than real GP bombs (`1,322 m` vs `486–677 m`). Keep `BombsightModel.cs` coupled to `stores.json` so any future physics tuning propagates automatically.
4. **Wind vector in `StoreSystem.Step`:** Currently computes drag relative to ground velocity rather than `v - v_wind`; must be updated jointly with `BombsightModel.cs` for realistic crosswind drift (`xwind10` column in Section 8).
5. **Dedicated bombardier interiors (`*_bombardier.glb`) not yet authored:** No dedicated interior `*_bombardier.glb` exists yet for any bomber, although simplified nose interiors *are* modeled inside `*_lod0.glb` for `b17g`, `lancaster-b1`, `halifax-b3`, `b25j`, `b26b`, `he111-h16`, and `ju88-a4` (`b24j`'s chin skin is currently opaque, `ju52-3m` has no floor hatch/sight, and `ar234-b2` already has `Lotfe 7K` + `BZA 1` modeled in 3D inside its single-seat cockpit). Phase 2 bombsight camera mode can initially present a dedicated authentic optical viewport overlay before building full 3D nose-bay interiors.
6. **Variant-specific gunsights pending confirmation:** `fw190-d9` (`EZ 42` vs standard `Revi 16B`), `spitfire-mk9` (late-1944 `G.G.S. Mk IID` option vs `Mk II*`), `a20g` / `b25j` / `b26b` (`N-3B` vs `N-6` nose placards).
