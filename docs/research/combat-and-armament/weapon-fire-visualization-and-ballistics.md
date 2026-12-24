# Realistic Weapon Fire Visualization, Fleet Placement & WW2 Ballistics Reference

- **Date:** 2026-12-24
- **Status:** Complete (forensic audit & historical engineering reference for [ADR-0045](../../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md))
- **Scope:** All **33 aircraft** in `game/assets/aircraft/` (`117` fixed forward weapon slots across `23` armed types, `45` defensive gunner mounts / `73` barrels across `11` `gunners.json` files, `2` unarmed types `ar234-b2` & `c47`), `game/assets/weapons/ammunition.json` (`28` cartridges, `12` belts), plus standard WW2 European theatre calibers (`7.62–37 mm`).
- **Supersedes errata in:** [`weapon-ballistics-and-efficiency.md`](weapon-ballistics-and-efficiency.md) (whose approximate `.50 M2` 500 yd drop of `1.0–1.2 m` sat below the `1.31 m` vacuum floor).

---

## 1. Fleet-Wide Gun & Turret Placement Audit (33 Aircraft)

### 1.1 Coordinate Frame Conventions

Verified identically across `SimBridge.cs`, `WeaponSystem.cs`, `GunnerSystem.cs`, `SpitfireCombatFx.cs`, `CombatVisual.cs`, `GunnerVisual.cs`, and `tools/blender/build_*.py`:

| Frame | Forward (Nose) | Right (Starboard) | Up / Down | Conversion to Sim Body |
| --- | :---: | :---: | :---: | --- |
| **Sim Body** (`aircraft.json` `muzzle`, `gunners.json` `pivot`) | `+X` | `+Y` | `+Z` **DOWN** (`-Z` UP) | Identity |
| **Godot Model Local** (`*_lod0.glb`, identity child of `AircraftVisual`) | `-Z` | `+X` | `+Y` **UP** | `body = (-g.Z, g.X, -g.Y)` |
| **Blender Source** (`tools/blender/build_*.py`) | `+Y` | `+X` | `+Z` **UP** | `body = (b.Y, b.X, -b.Z)` |

### 1.2 Fleet Summary & Systemic Defects

- **Totals:** `33` aircraft (`4 OK`, `2 MINOR OFFSET`, **`27 MISPLACED / DEFECTIVE`**), `190` weapon barrels audited (`117` fixed + `73` turret).
- **Inverted Body `Z` signs (`-Z` UP instead of `+Z` DOWN on low-wing/nose mounts):** `hurricane-mk2b`, `mosquito-fb6` (nose `.303`), `p51d-25`, `spitfire-mk2a`, `spitfire-mk9`.
- **Swapped weapon bays:** `bf110-g4` (upper `MK 108` & lower `MG 151/20` swapped), `p38j` (lower `.50`s above upper `.50`s), `spitfire-mk9` (`aircraft.json` swaps Hispano & `.50` inboard/outboard vs the C-wing model).
- **Unsynchronized wing guns inside the propeller disc in BOTH 3D GLB & data:** `p51d-25` inner `.50 M2` (`|Y|=1.25 m < R_prop=1.70 m`) and `spitfire-mk14` inboard `.50 M2` (`|Y|=1.15 m < R_prop=1.59 m`; historical E-wing inboard bay sat at `|Y| ≈ 1.83 m`).
- **Severe bomber turret displacement:** `lancaster-b1` mid-upper (`5.26 m` forward), `b26b` dorsal (`4.95 m` forward), `b25j` waist (`2.3–2.7 m` aft), `b17g` radio (`2.03 m` forward AND `az=[-60, 60]` fires **forward through the cockpit**), `he111-h16` ventral (`1.94 m` forward), `ju88-a4` nose (`0.68–1.05 m` ahead of nose tip) and ventral (`1.32 m` below belly in air).
- **C# FX / kinematics defects:**
  1. `SpitfireCombatFx.cs` `MaxMuzzleNodes = 8` silently drops slots `8–11` on 12-gun `hurricane-mk2b` (zero flashes, smoke, or spent cases on `R3–R6`).
  2. `SpitfireCombatFxModel.cs` hardcodes 6 C-wing ports for `spitfire-mk9`, diverging from `spitfire-mk9/aircraft.json`; because `SlotHasBelt == true`, `CombatVisual.cs` skips the muzzle-blend block so tracers spawn `0.6–1.2 m` sideways from muzzle flashes.
  3. `GunnerSystem.cs` offsets multi-barrel shots along fixed aircraft Body `+Y` (`GunLateralSpacingM = 0.30 m`) instead of perpendicular to `curDirBody`, with zero barrel-length projection (`barrelLengthM`) and no support for split quad-turret spacing (`halifax-b3` `±0.30/±0.37`, `lancaster-b1` `±0.18/±0.30`).
  4. `GunnerVisual.cs` anchors a single `1.2 m` additive billboard at turret pivot (ignoring barrel tips, multi-barrel count, aim orientation, and `b24j` `BallTurretLift` vertical displacement).
- **Model vs data inventory gaps:** `a20g_lod0.glb` models dorsal twin-`.50` + ventral `.50` turrets (`ExteriorGunMetal`) but lacks `gunners.json`; `he111-h16` ventral and `ju88-a4` dorsal/ventral model twin `MG 81Z` barrels vs `count: 1` in data; `bf109-f2` omits 3D MG 17 cowling troughs/barrels; `wellington-bx` omits 3D tail turret & beam gun barrels; `hurricane-mk2b` & `spitfire-mk2a` have painted wing-LE patches without 3D bores.

### 1.3 Verified Target Coordinates Across All 33 Aircraft (Sim Body Frame, Metres)

All measured targets are extracted directly from `*_lod0.glb` (`ExteriorHardware` / `ExteriorGunMetal` / named muzzle nodes / wing LE skin-patch slices). `Delta = Current − Measured`.

| # | Aircraft | Fixed / Turret | Status | Verified Target Body Coords `(X_fwd, Y_right, Z_down)` & Key Delta |
| ---: | --- | :---: | --- | --- |
| 1 | `a20g` | 6 / 0* | **MISPLACED + NO GUNNERS** | Nose cheek pairs: lower `(+5.260, ±0.374, +0.172)`, mid `(+5.220, ±0.436, -0.028)`, upper `(+5.080, ±0.452, -0.228)` (`ΔZ=+0.38..+0.78 m`). *Modeled turrets:* dorsal `(-2.29, 0, -1.25)` tips `(-3.131, ±0.102, -1.236)`; ventral breech `(-0.95, 0, +0.77)` tip `(-1.841, 0, +0.806)`. |
| 2 | `ar234-b2` | 0 / 0 | **OK** | Unarmed operational bomber configuration. |
| 3 | `b17g` | 0 / 9 (13) | **MISPLACED + BAD ARC** | `chin` breech→tip `(+4.57..+5.44, ±0.14, +2.06)` (`ΔZ=-0.76`); `cheek_l/r` `(+4.41..+4.88, ±1.13, +0.99)` (`ΔX=-1.2..-1.7, ΔZ=-0.99`); `top` `(+0.61..-0.40, ±0.15, -0.74)` (`ΔX=-1.55`); `ball` `(-4.13..-5.05, ±0.11, +2.18)` (`ΔZ=-0.58`); `radio` `(-4.33..-5.13, 0, -0.37)` (**`ΔX=+2.03`, fix arc `[-60,60]` → `[120,240]` aft**); `waist_l` `(-7.53..-8.17, -1.17, +0.89)` & `waist_r` `(-7.98..-8.62, +1.15, +0.88)` (staggered, `ΔZ=-0.68`); `tail` `(-15.81..-16.54, ±0.11, +0.73)` (`ΔX=+1.0..+1.7`). |
| 4 | `b24j` | 0 / 6 (10) | **MISPLACED** | `nose` `(+7.18..+7.86, ±0.278, +0.14)` (`ΔZ=-0.35`); `top` `(+2.02..+2.68, ±0.310, -1.42)` (`ΔZ=-0.18`); `ball` trunnion `(-4.50, 0, +1.42)` barrels `(-4.46..-5.14, ±0.24, +1.72)` (sync `BallTurretLift`); `waist_l` `(-6.66..-6.91, -1.18, -0.29)` & `waist_r` `(-6.26..-6.51, +1.18, -0.29)` (staggered, `ΔZ=+0.37`); `tail` `(-11.98..-12.63, ±0.318, +0.13)` (`ΔZ=-0.42`). |
| 5 | `b25j` | 5 / 5 (7) | **MISPLACED** | Fixed: pkg upper `(+2.191, ±0.874, -0.607)`, pkg lower `(+2.191, ±0.889, -0.227)` (`Δ\|Y\|=+0.32 m`), nose `(+5.680, 0, -0.103)` (OK). Turrets: `nose` `(+4.71..+5.68, 0, -0.11)`; `top` `(+1.06..+0.10, ±0.10, -1.58)` (`ΔX=-1.80, ΔZ=+0.48`); `waist_l` `(-2.31..-3.02, -0.80, -0.39)` & `waist_r` `(-2.71..-3.42, +0.80, -0.39)` (`ΔX=-2.5, ΔZ=+0.59`); `tail` `(-9.87..-10.36, ±0.08, -0.49)` (`ΔX=+0.8, ΔZ=+0.49`). |
| 6 | `b26b` | 4 / 5 (7) | **MISPLACED** | Fixed: pkg upper `(+2.080, ±1.098, -0.509)` (`ΔX=-0.63`), lower `(+2.080, ±1.175, -0.169)` (`ΔX=-0.53`). Turrets: `nose` `(+5.94..+6.68, 0, +0.11)`; `top` `(-5.26..-6.31, ±0.11, -1.10)` (**`ΔX=+4.95 m`!**); `waist_l/r` `(-5.87..-6.62, ±1.08, -0.18)` (`ΔX=+0.8, ΔZ=+0.38`); `tail` `(-10.35..-11.01, ±0.09, -0.12)` (`ΔX=+1.3`). |
| 7 | `bf109-f2` | 3 / 0 | **MISPLACED + NO COWL 3D** | Hub MG 151/15 `(+3.586, 0, -0.060)` (`ΔX=-1.39`); cowl MG 17 `(+2.220, ±0.100, -0.520)` (`Δ\|Y\|=+0.22, ΔZ=+0.34`; no 3D troughs in GLB). |
| 8 | `bf109-g6` | 3 / 0 | **MISPLACED (SEVERE)** | Hub MG 151/20 `(+3.591, 0, -0.060)` (`ΔX=-1.39`); cowl MG 131 `(+2.222, ±0.098, -0.520)` (**`Δ\|Y\|=+0.552 m` floating in air!**, `ΔZ=+0.37`). |
| 9 | `bf109-k4` | 3 / 0 | **MISPLACED** | Hub MK 108 `(+3.592, 0, -0.060)` (`ΔX=-0.19, ΔZ=-0.16`); cowl MG 131 `(+2.262, ±0.098, -0.516)` (`ΔX=+0.49`). |
| 10 | `bf110-g4` | 4 / 1 (2) | **SWAPPED + OFFSET** | **Swap bays:** upper `MK 108` `(+4.040, ±0.110, -0.180)`, lower `MG 151/20` `(+4.140, ±0.130, +0.020)`. Rear `MG 81Z` yoke `(-0.560, 0, -0.900)` tips `(-1.221, ±0.055, -0.940)`. |
| 11 | `c47` | 0 / 0 | **OK** | Unarmed transport. |
| 12 | `fw190-a8` | 6 / 0 | **MISPLACED** | Cowl MG 131 `(+3.238, ±0.110, -0.484)`; inner root MG 151/20 `(+2.319, ±0.930, +0.345)`; outer wing MG 151/20 `(+2.319, ±2.340, +0.201)` (`ΔX=-0.19..-0.39, Δ\|Y\|=+0.08..+0.22`). |
| 13 | `fw190-d9` | 4 / 0 | **MISPLACED** | Cowl MG 131 `(+3.972, ±0.170, -0.220)` (OK, 2 mm); inner root MG 151/20 `(+1.962, ±1.080, +0.261)` (`ΔZ=+0.189 m` low). |
| 14 | `halifax-b3` | 0 / 3 (9) | **MINOR OFFSET** | `nose` `(+7.64..+8.19, 0, +0.25)`; `dorsal` `(-3.25..-2.44, ±0.31/±0.39, -1.48)`; `tail` `(-12.92..-13.62, ±0.30/±0.37, -0.45)`. Needs quad lateral array `±0.30/±0.37`. |
| 15 | `he111-h16` | 0 / 5 (5) | **MISPLACED + ARC/COUNT** | `nose` `(+4.04..+4.80, -0.22, +0.36)` (`ΔX=-0.7, ΔY=+0.22, ΔZ=-0.36`); `dorsal` `(-0.68..-1.71, 0, -1.05)` (restrict aft arc, no forward cockpit fire); `ventral` `(-3.99..-4.94, ±0.055, +1.19)` (`ΔX=+1.94`, twin modeled vs `count: 1`, aft arc); `waist_l/r` `(-3.02..-3.49, ±1.20, +0.03)` (`ΔX=-1.45`). |
| 16 | `ho229-v3` | 2 / 0 | **OK** | 2× MK 103 `(+2.980, ±1.280, -0.400)` matches GLB within `3 cm`. |
| 17 | `hurricane-mk2b` | 12 / 0 | **MISPLACED (Z-FLIP) + CAP BUG** | 12× `.303` wing LE at red patches: `(+1.597,±1.760,+0.342)`, `(+1.579,±1.960,+0.330)`, `(+1.562,±2.160,+0.317)`, `(+1.544,±2.360,+0.297)`, `(+1.507,±2.740,+0.281)`, `(+1.483,±2.980,+0.257)` (`ΔZ=-0.28..-0.39` Z-flip; `MaxMuzzleNodes=8` drops slots 8–11). |
| 18 | `ju52-3m` | 0 / 1 (1) | **MINOR OFFSET** | B-Stand pintle `(-1.38, 0, -1.92)` tip `(-2.171, 0, -1.87)` vs ring center `(-1.10, 0, -1.75)`. |
| 19 | `ju88-a4` | 0 / 3 (3) | **MISPLACED (SEVERE)** | `nose` lower `(+2.78..+3.34, +0.16, -0.13)` & upper `(+3.72..+4.02, +0.17, -0.91)` (**current `+4.70` floats `0.68–1.05 m` ahead of nose!**); `dorsal` twin `(+0.51..-0.27, ±0.055, -1.70)` (`ΔZ=+0.70`, aft arc); `ventral` twin `(-0.99..-1.72, ±0.045, -0.16)` (**current `+1.30` floats `1.32 m` below belly!**, aft arc). |
| 20 | `lancaster-b1` | 0 / 3 (8) | **MISPLACED (SEVERE)** | `nose` `(+6.37..+7.16, ±0.16, -0.35)` (`ΔX=-0.8, ΔZ=+0.34`); `mid_upper` `(-6.57..-7.66, ±0.17, -1.95)` (**`ΔX=+5.26 m, ΔZ=+0.75 m`!**); `tail` `(-13.33..-13.99, ±0.18/±0.30, +0.18)` (`ΔX=+1.1, ΔZ=-0.18`). |
| 21 | `me163-b1a` | 2 / 0 | **MISPLACED** | 2× MK 108 `(+1.500, ±0.640, -0.040)` (`ΔX=-0.550 m` aft). |
| 22 | `me262-a1a` | 4 / 0 | **MISPLACED** | Upper 2× MK 108 `(+3.108, ±0.404, -0.013)`; lower 2× MK 108 `(+3.052, ±0.449, +0.139)` (`ΔX=+0.54..+0.60, Δ\|Y\|=-0.19..-0.26`). |
| 23 | `mosquito-fb6` | 8 / 0 | **MISPLACED (Z-FLIP)** | Belly Hispanos: outer `(+1.995, ±0.296, +0.612)`, inner `(+2.105, ±0.128, +0.612)` (`ΔX=+0.28..+0.39`). Nose `.303`: outer `(+3.428, ±0.222, +0.158)`, inner `(+3.528, ±0.082, +0.158)` (`ΔZ=-0.19..-0.24` Z-flip). |
| 24 | `p38j` | 5 / 0 | **MISPLACED (INVERTED)** | Hispano `(+3.755, 0, +0.245)`; M2 upper L/R `(+3.564, -0.220, +0.140)` / `(+3.484, +0.220, +0.140)`; M2 lower L/R `(+3.444, -0.220, +0.340)` / `(+3.524, +0.220, +0.340)` (current lower `.50`s inverted `0.30 m` above upper!). |
| 25 | `p47b` | 8 / 0 | **OK** | All 8× `.50 M2` blast tubes match GLB to `0.000 m`. |
| 26 | `p47d-25` | 8 / 0 | **MISPLACED** | 8× `.50 M2`: `(+2.239,±2.737,+0.998)`, `(+2.109,±2.911,+0.981)`, `(+1.968,±3.057,+0.967)`, `(+1.797,±3.203,+0.950)` (`ΔX=-0.23..-0.45, ΔZ=-0.21..-0.25, Δ\|Y\|` up to `+0.40`). |
| 27 | `p51d-25` | 6 / 0 | **MISPLACED (Z-FLIP) + PROP ARC** | Current GLB tips: `(+2.084,±1.250,+0.600)`, `(+1.962,±1.700,+0.560)`, `(+1.917,±2.150,+0.520)` (`ΔZ=-0.68..-0.76` Z-flip, `ΔX=-0.72..-0.88`). **Prop-arc flaw:** inner pair `\|Y\|=1.25 m < R_prop=1.70 m` (historical stations `\|Y\| ≈ 1.88, 2.12, 2.35 m`). |
| 28 | `spitfire-mk14` | 4 / 0 | **MISPLACED + PROP ARC** | Outboard Hispano `(+2.664, ±2.300, +0.148)` (minor); inboard `.50 M2` current GLB `(+2.425, ±1.150, +0.263)` (**`\|Y\|=1.15 m < R_prop=1.59 m`**; historical E-wing bay `\|Y\| ≈ 1.83 m`). |
| 29 | `spitfire-mk2a` | 8 / 0 | **MISPLACED (Z-FLIP)** | 8× `.303` wing LE: `(+2.175,±1.650,+0.326)`, `(+2.167,±2.050,+0.278)`, `(+2.157,±2.420,+0.235)`, `(+2.139,±2.850,+0.186)` (`ΔX=-1.14..-1.18, ΔZ=-0.29..-0.48` Z-flip). |
| 30 | `spitfire-mk9` | 4 / 0 | **SWAPPED + C# OVERRIDE** | C-wing GLB: 2× Hispano `(+2.718, ±1.830, +0.120)`, 4× `.303` ports `(+2.099, ±2.580, +0.047)` & `(+2.075, ±2.900, +0.015)` (`aircraft.json` swaps Y, Z-flips, and lags `-0.7..-1.3 m`; retire `SpitfireCombatFxModel` hardcoded override). |
| 31 | `tempest-v` | 4 / 0 | **MISPLACED** | Inner Hispano Mk V `(+2.590, ±2.550, +0.695)`, outer `(+2.570, ±2.780, +0.695)` (`ΔZ=-0.50..-0.52 m` floating above wing). |
| 32 | `typhoon-1b` | 4 / 0 | **MISPLACED** | Inner Hispano Mk II `(+2.860, ±2.450, +0.530)`, outer `(+2.800, ±3.050, +0.472)` (`ΔZ=+0.22 m` low, `ΔX=-0.15 m`). |
| 33 | `wellington-bx` | 0 / 4 (8) | **MISPLACED + NO TAIL/BEAM 3D** | `nose` turret ctr `(+8.42, 0, +0.13)` tips `(+8.50..+9.55, ±0.13, +0.22)` (`ΔZ=-0.55..-0.60` above turret glass). `tail` `(-8.65, 0, -0.15)` and `beam_l/r` `(-2.10, ±0.82, -0.45)` lack 3D barrels in GLB. |

---

## 2. Daylight Airflow-Sheared Muzzle Flash Physics & Mount Archetypes

### 2.1 Why Real In-Flight Daylight Muzzle Flashes Are Mostly Cordite Smoke

1. **Timescale & duty cycle:** Visible propellant combustion lasts **`1–3 ms`** (`0.1–0.4 ms` primary flash, `0.4–1.2 ms` intermediate Mach shock bottle, `0.5–1.5 ms` secondary afterburning in `150 m/s` slipstream). Over a `16.7 ms` (60 fps) frame or `~25–40 ms` photopic integration window (Bloch's Law), apparent luminance is diluted **`8–20×`**.
   - *Current code defect:* `SpitfireCombatFx.cs` holds flashes for **`50–78 ms`** with concave `pow(norm, 0.45)` decay (`67–100%` continuous duty cycle at WW2 ROF) at **`0.93–1.92 m`** length and fixed HDR `(2.35, 2.15, 1.45)`, while `GunnerVisual.cs` holds a flat `1.2 m` additive billboard (`Emission = 3.0`) for **`60 ms`**.
2. **Slipstream shearing & aerodynamic quenching:** At `100–180 m/s` TAS ($\bar{q} = 6\text{–}18\text{ kPa}$, higher in propwash), turbulent entrainment of cold ambient air drops fuel-rich CO/H₂ gases below the `~850–1,000 K` auto-ignition point within `1–2 ms` and sweeps the gas/smoke aft along `-v_air`.
3. **Structural shrouding & flash hiders:** Recessed wing blast tubes conceal primary/intermediate stages; conical *Mündungsfeuerdämpfer* on night fighters disrupt the Mach disk to preserve scotopic vision.
4. **Photopic vs scotopic contrast:** Against sunlit sky (`10,000–35,000 cd/m²`), a `2 ms` flash (`~6,000–18,000 cd/m²` frame-averaged) is barely above background; at night (`0.001–0.1 cd/m²`), the identical impulse exceeds ambient by `10⁵–10⁷×`, casting warm `2,400–2,800 K` bounce light onto cowlings, wings, and cockpit glazing.

### 2.2 Lighting Regimes & Engineering Scaling Laws

- **Slipstream factor:** $s = \text{clamp}(V_{\text{TAS}} / 150.0,\; 0.0,\; 1.4)$. Forward axial flash length scales by $(1.0 - 0.55\,s)$; cordite smoke puffs advect aft at `0.60–0.85 × V_TAS` over `120–280 ms`.
- **Daylight-to-night envelope (`night_factor` $\in [0, 1]$ from sun elevation / ambient EV):**
  - `flash_alpha = mix(mount.DaylightFlashScale, mount.NightFlashScale, smoothstep(0.15, 0.85, night_factor))`
  - `flash_duration_s = mix(0.016, 0.032, night_factor)` with steep convex decay (`pow(norm, 1.8–2.2)`) — `<= 1` frame crisp lip glint in bright daylight, compact `20–32 ms` sheared flash at night.
  - `omni_light_energy = 0.0` in bright daylight (`sun > +12°`); warm pulsed bounce (`2,400–2,800 K`, `20–35 ms`) ramps smoothly across twilight into full night (`sun < -4°`), attenuated `0.15×` on flash-hider mounts.
  - `smoke_alpha = mount.SmokeScale * mix(1.0, 0.18, night_factor)` — prominent crisp grey-white cordite puff in daylight, subtle flash-lit silhouette at night; incandescent powder sparks (`3–8` grains, `40–100 ms`) visible only at dusk/night.

### 2.3 Seven Physical Mount Archetypes (A–G)

| Archetype | Fleet Examples | Daylight Flash Scale | Night Flash Scale | Night Max Plume (@140 m/s) | Cordite Smoke Scale | Night Bounce Light |
| --- | --- | :---: | :---: | :---: | :---: | --- |
| **A. Recessed Wing / Nose Port** | `spitfire-mk2a`, `hurricane-mk2b`, `p51d-25`, `p47b/d-25`, `spitfire-mk9/14` (.50), `tempest-v`, `me262-a1a`, `me163-b1a`, `ho229-v3` | `0.04–0.12` | `0.65` | `0.18–0.35 m` (MG) / `0.40–0.60 m` (20/30) | `0.60–1.45` | Low (mod. `me262`) |
| **B. Protruding Wing Cannon** | `spitfire-mk9/14` (Hispano), `typhoon-1b`, `fw190-a8` (outer) | `0.18–0.28` | `0.95` | `0.45–0.65 m` | `1.15` | Low–moderate |
| **C. Sync Cowl / Wing-Root** | `bf109-f2/g6/k4` (cowl), `fw190-a8/d9` (cowl + inner root) | `0.15–0.22` | `0.85` | `0.25–0.45 m` | `0.90` | **High** (ahead of glass) |
| **D. Prop-Hub *Motorkanone*** | `bf109-f2` (15 mm), `bf109-g6` (20 mm), `bf109-k4` (30 mm) | `0.20–0.30` | `0.90` | `0.40–0.70 m` | `1.35` | Moderate |
| **E. Exposed Nose / Cheek Battery** | `p38j`, `mosquito-fb6`, `a20g`, `b25j`, `b26b` | `0.16–0.25` | `0.90` | `0.30–0.55 m` | `1.10` | Mod–high (`mosquito` belly low) |
| **F. Open / Glazed Bomber Turret** | All `11` `gunners.json` aircraft (crossflow-sheared!) | `0.14–0.22` | `1.00` | `0.22–0.55 m` | `0.95` | Moderate (turret glass) |
| **G. Night-Fighter Flash Hider** | `bf110-g4` nose (`MG 151/20` + `MK 108` *Mündungsfeuerdämpfer*) | `0.03–0.06` | `0.28–0.35` | `0.15–0.28 m` | `1.10` | Very low (`0.15×`) |

---

## 3. Historical WW2 Ammunition Belts, Non-Tracers & Impact Signatures

### 3.1 Payload-Typed Terminal Impact Signatures

Non-tracer cartridges (`Ball`, `AP`, `I`, `API`, `SAPI`, `HE`, `HEI`, standard `Minengeschoss`) represent **75–80 %** of historical belts and MUST remain **strictly dark in flight**, announcing themselves only on impact:

| Payload Class | In-Flight | Airframe Impact | Ground / Water Impact |
| --- | --- | --- | --- |
| **Ball / AP / APCR** | Dark (or tracer if `-T`) | Crisp metallic white-yellow sparks (`0.20–0.35 m`, `30–50 ms`); zero HE fireball (fixes `20 mm AP-T` / `30 mm APCR` false HE explosions!) | Dirt puff / clean water column; ricochet sparks |
| **Incendiary (`I`, `API`, `API-T`)** (*De Wilde*, *M23*, *B-Patrone*) | Dark (or tracer if `-T`) | **Bright white-blue / white-amber impact flash (`0.40–0.90 m`, `40–80 ms`)** + crisp tiny white smoke tuft (distinct hit-confirmation signature!) | Brief bright flash + white smoke tuft |
| **HE / HEI / SAPI** (`13/15/20 mm`) | Dark (unless `-T`) | Sharp orange-yellow flash (`0.9–1.6 m`) + **dark grey-black HE smoke burst** + fragment sparks (incl. `13/15 mm HEI-T`!) | Crater dirt plume + black HE burst |
| ***Minengeschoss*** (`20/30 mm`) | Standard = **dark** (`M-Geschoss`) | Violent blinding orange-white flash + **dense dark blast cloud (`1.5–2.0 m` 20 mm; `2.8–4.0 m` 30 mm)** + skin debris | Heavy crater blast (`3–6 m`) / `6–10 m` water column |
| ***Zerleger* Airburst** (`SelfDestruct`) | Active tracer terminates at `selfDestructS` | N/A | **Mid-air compact grey-white cottony puff (`1.2–2.2 m`) + millisecond flash** (fixes floating vertical dirt-fountain bug!) |

### 3.2 Historical Belts, National Tracer Palettes & Repo Data Corrections

| Nation & Weapon | Belt ID | Verified Belt Pattern (Tracer Ratio) | Tracer Color (Linear Core / sRGB Halo) | Ignition Delay | Burn Time | Self-Destruct | Required Repo Fix |
| --- | --- | --- | --- | :---: | :---: | :---: | --- |
| **RAF `.303` Fighter** | `raf-303-4to1` | `[Ball, API/De Wilde I, Ball, API, T]` (`1/5`) | `red` `(1.00,0.70,0.55)` / `#FF3322` | `0.025 s` | `0.90 s` | — | Fix `spitfire-mk2a`/`hurricane-mk2b` `V0: 811 → 745 m/s`; tag `De Wilde` incendiary |
| **RAF `.303` Night Turret** | `raf-303-night-turret` *(opt.)* | `[AP, I, AP, I, Dim-T]` (`1/5`) | `dim_red` `(0.95,0.45,0.30)` / `#CC2818` | `0.065 s` | `0.90 s` | — | Optional Bomber Command G Mk Vz dark-ignition night tracer |
| **RAF `20 mm` Hispano** | `raf-hispano-1944` | `[HEI, SAPI, HEI, AP-T]` (`1/4`) | `yellow_white` `(1.00,0.96,0.80)` / `#FFE688` | `0.025 s` | `1.35 s` | — | Keep `yellow_white` (distinct from red MG tracers; AP-T must impact as AP, not HE!) |
| **USAAF `.50` Fighter** | `usaaf-50-late` | `[M8 API, M23 I, M8 API, M2 Ball, M20 API-T]` (`1/5`) | `red` `(1.00,0.72,0.58)` / `#FF2B1A` | **`0.060 s`** | **`2.15 s`** | — | Extend `50-m20-apit` burn `0.85 → 2.15 s` + `0.060 s` dim ignition |
| **USAAF `.50` Bomber** | `usaaf-50-bomber-m21` | `[M8 API, Ball, M8 API, Ball, M21 Headlight]` (`1/5`) | **`red_headlight`** `(1.00,0.84,0.72)` / `#FF3B1F` | `0.020 s` | `1.50 s` | — | Fix `50-m21-headlight` color `orange → red_headlight` (`~2.4×` flux) |
| **USAAF `20 mm` AN/M2** | `usaaf-20mm-anm2` *(new)* | `[M97 HEI, M97 HEI, M97 HEI, M95 AP-T]` (`1/4`) | `red` `(1.00,0.74,0.56)` / `#FF2E1A` | `0.030 s` | `1.65 s` | — | Add belt & assign to `p38j` (replacing `raf-hispano-1944`) |
| **LW `7.92 mm` MG 17/81** | `lw-mg17-fighter`, `lw-mg81-def` | `[S.m.K., S.m.K., B-Patrone, L'spur]` (`1/4`) | `yellow_white` `(1.00,0.96,0.86)` / `#FFF0B0` | `0.025 s` | `1.35 s` | — | Ensure `B-Patrone` carries incendiary impact signature |
| **LW `13 mm` MG 131** | `lw-mg131-mix` | **`[13mm-hei, 13mm-api, 13mm-hei-t]` (`1/3`)** | `orange` `(1.00,0.82,0.48)` / `#FF8C24` | `0.025 s` | `1.50 s` | — | Replace `100%` (`3/3`) tracer belt with non-tracer HEI/API mix (`1/3`) |
| **LW `15 mm` MG 151/15** | `lw-mg151-15` | **`[15mm-hei, 15mm-ap, 15mm-hei-t]` (`1/3`)** | `orange` `(1.00,0.86,0.55)` / `#FFAA33` | `0.025 s` | `1.80 s` | `2.10 s` | Reduce `67%` (`2/3`) tracer ratio to `33%` (`1/3`) |
| **LW `20 mm` MG 151/20** | `lw-mg151-mgeschoss` | `[M-Gesch., M-Gesch., HEI-T SD, AP-I]` (`1/4`) | `green` `(0.85,1.00,0.72)` / `#88FF55` *(or `yellow_white`)* | `0.025 s` | `2.40 s` | `2.60 s` | Historically spot-on; green/yellow *L'spur* distinguishes LW from Allied red |
| **LW `20 mm` Night** | `lw-mg151-night-glimmspur` | `[M-Gesch., M-Gesch., Gl'spur SD, AP-I]` (`1/4`) | `dim_glimmspur` `(0.85,0.42,0.18)` / `#B84414` | `0.120 s` | `2.20 s` | `2.60 s` | Raise dark ignition ramp to `0.120 s` (`~95 m`) |
| **LW `30 mm` MK 108** | `lw-mk108-bomber` | `[M-Gesch., Brgr. L'spur SD]` (`1/2`) | `orange` `(1.00,0.90,0.58)` / `#FFC23B` | `0.025 s` | `2.00 s` | `2.30 s` | Raise `k_d: 0.00140 → 0.00150` to match *Schusstafel* |
| **LW `30 mm` Night** | `lw-mk108-night-glimmspur` *(new)* | `[M-Gesch., M-Gesch., Gl'spur SD]` (`1/3`) | `dim_glimmspur` `(0.85,0.42,0.18)` / `#B84414` | `0.160 s` | `1.90 s` | `2.30 s` | Add belt & assign to `bf110-g4` nose `MK 108`s |
| **LW `30 mm` MK 103** | `lw-mk103-heavy` | `[M-Gesch., M-Gesch., H-Pzgr. APCR-T]` (`1/3`) | `orange` `(1.00,0.85,0.50)` / `#FFA028` | `0.025 s` | `1.80 s` | — | APCR-T must impact as AP sparks, not HE fireball |
| **VVS `7.62–37 mm`** *(Wave 3)* | `vvs-*` | `1/4–1/5` (`ShKAS`/`UB`/`ShVAK`), `1/2–1/3` (`VYa`/`NS`) | `red` `(1.00,0.72,0.55)` / `#FF2E1C` | `0.025 s` | `1.2–2.2 s` | `2.4 s` (`ShVAK`) | Reference baseline for Wave 3 Eastern Front aircraft |

---

## 4. Caliber-Separated Ballistics Tables & Code Gaps

### 4.1 Quadratic Drag Calibration

`WeaponSystem.Step` integrates $\mathbf{a}_{\text{drag}} = -\frac{1}{2}\rho(h)k_d|\mathbf{v}_{\text{rel}}|\mathbf{v}_{\text{rel}}$ (`240 Hz`, `DeterministicMath`), where $k_d = C_{d,\text{eff}} A / m \approx (0.00063\text{–}0.00066)/\text{BC}_{G1}$ matches WW2 firing tables (`TM 9-225`, RAF Hispano tables, Luftwaffe *Schusstafeln*) within `< 4 %` at `0 B` allocation.

### 4.2 Static Sea-Level & Air-to-Air (`3,000 m`, `150 m/s` TAS) Reference Tables

| Weapon & Cartridge | Cal (mm) | $V_0$ (m/s) | $k_d$ (m²/kg) | Static SL 300 / 500 / 800 m Drop (`V_rem` @ 800 m) | Air-to-Air 3,000 m, 150 m/s: 300 / 500 / 800 m Drop (`t` @ 800 m) |
| --- | ---: | ---: | ---: | --- | --- |
| `.303` Browning Mk II (Mk VII) | `7.7` | `745` | `0.00160` | `0.98` / `3.15` / **`10.26 m`** (`340 m/s`) | `1.02` / `3.45` / **`12.73 m`** (`1.81 s`) |
| `7.92 mm` MG 17 / MG 81 (*S.m.K.*) | `7.92` | `755` | `0.00155` | `0.95` / `3.03` / **`9.79 m`** (`353 m/s`) | `0.98` / `3.30` / **`11.88 m`** (`1.75 s`) |
| `.50` AN/M2 (M2 / M8 API) | `12.7` | `880` | `0.00099` | `0.65` / `1.96` / **`5.76 m`** (`542 m/s`) | `0.66` / `2.01` / **`6.08 m`** (`1.19 s`) |
| `13 mm` MG 131 (*Brsprgr.*) | `13.0` | `750` | `0.00165` | `0.97` / `3.15` / **`10.34 m`** (`334 m/s`) | `1.02` / `3.46` / **`12.97 m`** (`1.84 s`) |
| `15 mm` MG 151/15 (*Pzgr.*) | `15.0` | `850` | `0.00125` | `0.72` / `2.23` / **`6.83 m`** (`461 m/s`) | `0.74` / `2.35` / **`7.75 m`** (`1.38 s`) |
| `20 mm` Hispano Mk II | `20.0` | `860` | `0.00129` | `0.70` / `2.20` / **`6.78 m`** (`457 m/s`) | `0.72` / `2.29` / **`7.45 m`** (`1.35 s`) |
| `20 mm` MG 151/20 (*M-Gesch.*) | `20.0` | `790` | `0.00185` | `0.90` / `2.98` / **`10.16 m`** (`319 m/s`) | `0.94` / `3.29` / **`13.14 m`** (`1.88 s`) |
| `20 mm` MG 151/20 (HEI-T SD) | `20.0` | `705` | `0.00165` | `1.10` / `3.56` / **`11.70 m`** (`314 m/s`) | `1.16` / `3.97` / **`15.25 m`** (`2.00 s`) |
| `30 mm` MK 108 (*M-Gesch.* C) | `30.0` | `540` | **`0.00150`** | `1.84` / `5.86` / **`18.73 m`** (`259 m/s`) | `2.00` / `6.95` / **`28.19 m`** (`2.72 s`) |
| `30 mm` MK 108 (*M-Gesch.* A) | `30.0` | `505` | **`0.00150`** | `2.10` / `6.70` / **`21.42 m`** (`243 m/s`) | `2.30` / `7.95` / **`32.40 m`** (`2.91 s`) |
| `30 mm` MK 103 (*M-Gesch.*) | `30.0` | `860` | `0.00138` | `0.71` / `2.25` / **`7.03 m`** (`437 m/s`) | `0.73` / `2.35` / **`7.83 m`** (`1.39 s`) |
| `30 mm` MK 103 (APCR-T) | `30.0` | `940` | `0.00110` | `0.58` / `1.76` / **`5.27 m`** (`548 m/s`) | `0.59` / `1.81` / **`5.55 m`** (`1.15 s`) |
| `37 mm` NS-37 *(Wave 3)* | `37.0` | `900` | `0.00095` | `0.62` / `1.86` / **`5.42 m`** (`565 m/s`) | `0.63` / `1.92` / **`5.78 m`** (`1.16 s`) |

**Key mixed-battery air-to-air vertical splits:** `bf109-k4` (`13 mm` vs `30 mm MK 108`): **`0.98 m` @ 300 m, `3.49 m` @ 500 m, `15.22 m` @ 800 m**; `mosquito-fb6` (`20 mm Hispano` vs `.303`): **`0.30 / 1.16 / 5.28 m`**; `bf109-f2` (`15 mm` vs `7.92 mm`): **`0.40 / 1.45 / 5.95 m`**.

### 4.3 Verified Simulation & Code Gaps

1. **Zero fleet convergence (`0/33` aircraft set `convergenceDistanceM`),** and `WeaponSystem.cs` uses a vacuum drop formula (`0.5 * g * (conv/V0)^2`) shooting `6.5–24.1 cm` low at `275 m`.
2. **`GunnerSystem.cs` executes in vacuum** (zero quadratic drag, zero wind, no per-round tracer color/burnout/self-destruct, and `DrainGunnerImpacts` hardcodes `12.7 mm, explosive: false`).
3. **Replay divergence:** `Main.ResetFlight.cs:206-210` instantiates the replay `AircraftSimulator` without `ammoCatalogue`, falling back to vacuum legacy ballistics.
4. **Dispersion inconsistency:** Axis/early-RAF `aircraft.json` guns use `0.010–0.018 rad` vs late Allied `0.0025–0.0035 rad` (`4–6×` spread gap), and `WeaponSystem` draws `±0.5 * spread` while `GunnerSystem` draws `±1.0 * sigma`.
5. **Payload-blind `ProjectileImpactEvent`:** `WeaponSystem.RecordImpact` reads `slot.Explosive = caliberMm >= 20.0` instead of the projectile's `AmmunitionKind`, `Incendiary`, and `ExplosiveMassKg`.

---

## 5. Caliber-Proportional Tracer Sizing Parameters

Because end-burning tracer pellets scale with bore diameter ($d_{\text{cup}} \approx 0.5\text{–}0.6\,d_{\text{bore}}$), luminous flux scales with pellet area ($\propto d_{\text{bore}}^2$, **`26×`** from `7.7 mm` to `30 mm`).

*Current code defect:* `tracer_streak.gdshader` **adds** a caliber-blind `px_expand = clamp(dist * 0.0038, 0.04, 1.15)` to both sides (`0.94 m` vs `1.04 m` at `100 m` — 90 % identical across `7.7 mm` and `30 mm`), `TracerVisualModel.cs` applies `night_boost` twice (both CPU and shader), and `length = speed * 0.022 s` makes `7.7 mm` (`20.9 m`) longer than `30 mm MK 108` (`15.0 m`).

**Target monotonic scaling (`max(w_world, px_min * w_clip / VIEWPORT_SIZE.y)`, shutter $\tau_{\text{exp}} = 0.015\text{ s}$):**

| Caliber Class | Cup Area Ratio | World Core Width (m) | `px_min` Floor (Day / Night) | HDR Emissive Mult | Halo Radius Mult | Smoke Ribbon Width (m) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`7.62–7.92 mm`** | `1.0×` | `0.028` | `0.85 / 1.05 px` | `1.00×` | `1.00×` | `0.045` |
| **`12.7–13 mm`** | `4.3×` | `0.052` | `1.20 / 1.50 px` | `1.65×` | `1.35×` | `0.085` |
| **`12.7 mm` M21 Headlight** | `~11×` | `0.072` | `1.55 / 1.90 px` | `2.40×` | `1.75×` | `0.110` |
| **`15 mm`** | `6.2×` | `0.062` | `1.35 / 1.65 px` | `1.85×` | `1.48×` | `0.100` |
| **`20 mm`** | `11.5×` | `0.088` | `1.65 / 2.05 px` | `2.35×` | `1.75×` | `0.140` |
| **`20 mm` *Glimmspur*** | `0.6×` (dim) | `0.055` | `0.95 / 1.15 px` | `0.35×` | `0.75×` | `0.060` |
| **`23 mm`** *(Wave 3)* | `16×` | `0.105` | `1.80 / 2.25 px` | `2.65×` | `1.90×` | `0.165` |
| **`30 mm`** | `26×` | `0.135` | `2.20 / 2.70 px` | `3.20×` | `2.25×` | `0.220` |
| **`37 mm`** *(Wave 3)* | `39×` | `0.165` | `2.55 / 3.10 px` | `3.60×` | `2.55×` | `0.260` |

---

## 6. Primary Sources

- **Luftwaffe:** *L.Dv. 4000/10 — Handbuch der Munition für Fliegerschußwaffen* (1942–1944); *Erprobungsstelle Tarnewitz* MK 108 & MG 151/20 *Schusstafeln*; US War Dept. *TM 9-1985-2 / TM 9-1985-3 German Explosive Ordnance*.
- **USAAF:** US War Dept. *TM 9-1900 Ammunition, General*, *TM 9-225 Browning Machine Gun Caliber .50, AN-M2*, *TM 9-1901 / OP 1664* (`.50` M2/M8/M20/M21/M23 & `20 mm` M95/M97 specifications).
- **RAF:** Air Ministry *AP 1641B* (`.303` Browning, G Mk II–VIII tracers, B Mk VI/VII *De Wilde* incendiary), *AP 1641F* (`20 mm` Hispano Mk I/II/V HE/I & SAPI belts).
- **Soviet VVS:** *NKB / GAU* aviation ordnance handbooks (`ShKAS`, `UB`, `ShVAK`, `VYa-23`, `NS-37`).
- **Ballistics & Muzzle Flash Physics:** Anthony G. Williams, *Flying Guns – World War 2*; BRL high-speed slipstream muzzle-flash quenching & spectroscopy literature.
