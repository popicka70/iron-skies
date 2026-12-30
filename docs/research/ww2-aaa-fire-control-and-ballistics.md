# WW2 Anti-Aircraft Artillery (AAA): Historical Fire Control, Ballistics, Human Tracking Limits & Simulation Architecture

- **Date:** 2026-12-30
- **Status:** Complete (pre-implementation engineering archive)
- **Target ADR:** [ADR-0069](../adr/0069-realistic-ww2-aaa-fire-control-and-ballistics.md) (extends and refines [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md) §1–§5; integrates with [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) OBB blast damage, [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md) bomber flak evasion, [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md) mobile SPAA/flak trains, and [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md) naval deck AAA)
- **Tracked Specs:** [Spec 0161](../specs/0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md) · [Spec 0162](../specs/0162-heavy-aaa-fire-control-directors-and-turret-kinematics.md) · [Spec 0163](../specs/0163-light-aaa-human-tracking-range-error-and-mobile-mounts.md) · [Spec 0164](../specs/0164-aaa-visuals-audio-multiplayer-sites-and-evasion-ai.md)
- **Builds On:** [Spec 0065](../specs/0065-destructible-integrated-aaa-and-radars.md) · [Spec 0067](../specs/0067-realistic-ai-tactical-flight-formations.md) · [Combat Damage, Flight & Fire Research](combat-damage-flight-and-fire.md)

This L3 engineering archive consolidates three investigations conducted against `main` (`28a4dd226`):

1. A forensic codebase audit of Iron Skies' current AAA, flak visual, mobile mount, multiplayer, and bomber-evasion code paths.
2. A historical WW2 technical and Operational Research Section (ORS) synthesis covering heavy/medium/light AA ballistics, mechanical/electrical fire-control directors, fuze-setting dead time, radar ground clutter, mechanical traverse limits, human visual range-estimation and tracking errors, and bomber/fighter evasion doctrine.
3. A quantitative, engine-free mathematical formulation (`double`, `DeterministicMath`, `0 B/tick`) replacing synthetic bursts and hitscan dice rolls with true aiming, slewing, prediction, shell flight, fuzing, and stochastic OBB fragmentation.

All spatial equations follow Iron Skies' theatre-local ENU coordinate frame (`+X` east, `+Y` north, `+Z` up; `--globe` WGS84 tangent parity) and preserve `0 B/tick` steady-state allocations inside `src/IronSkies.FlightModel`.

---

## 1. Forensic Audit of Current Iron Skies AAA (`main` @ `28a4dd226`)

[ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md) ([Spec 0065](../specs/0065-destructible-integrated-aaa-and-radars.md)) introduced a clean destructible site/sensor skeleton (`AaaCatalog`, `AaaBatteryModel`, `AaaBallisticsSolver`, `AaaNetProtocol`, `AaaSiteRenderer`) with `23` equipment definitions and `19` historical sites (`121` units). However, forensic inspection of the runtime code reveals that the actual aiming, firing, ballistics, visuals, and multiplayer paths still behave as **synthetic burst spawning and instant hitscan dice rolls** rather than true WW2 gunnery procedures:

| Defect Area | Verified Behaviour on `main` (`28a4dd226`) | Root Cause in Code / Data |
| --- | --- | --- |
| **1. Instant visual explosion at fire time (`t = 0`), silent damage `8–18 s` later** | When a heavy gun fires, the visual airburst pops **immediately at `t = 0`** while `PendingBurst` delays damage by `8–18 s`; when the shell's flight timer expires, shrapnel damages aircraft invisibly with zero burst flash, smoke puff, or audio. | `AaaBatteryModel.cs:480-489` calls `EnqueuePendingBurst(..., sol.FlightTimeSeconds, ...)` and immediately calls `EmitFireEvent(..., AaaFireEventKind.HeavyAirburst, burstPos)` on the same tick; `AdvancePendingBursts` (`:698-739`) emits zero fire/burst event on detonation. |
| **2. Fake cosmetic flak teleporting around aircraft + wrong burst visuals** | Bomber and Strike sorties run `FlakAndSearchlightFx` completely independently of ground batteries, spawning `48` cosmetic bursts `55–220 m` around bombers (`leadSec = 1.4..3.6 s`) with zero guns below. Meanwhile, live `AaaBatteryModel` bursts bypass `flak_burst.gdshader` entirely and spawn `8 kg TNT / 24 m` ground-bomb detonations in `_detonationFx`. | `Main.FrameLoop.cs:813-935` + `FlakAndSearchlightModel.cs:217-325` run unconditionally alongside `AaaBatteryModel`; `Main.LivingWorld.cs:581-597` and `MultiplayerMain.LivingWorld.cs:102-113` feed `HeavyAirburst` into `_detonationFx` instead of `flak_burst.gdshader`. |
| **3. Light AAA is instant hitscan with a 28 m magic hit sphere** | Light automatic guns (`2 cm Flak 38`, `Flakvierling`, `3.7 cm`, `Bofors 40 mm`, `Oerlikon 20 mm`, `M45 Quad .50`) fire **zero physical projectiles**. They sample a Gaussian offset using heavy-site `FireControlRadar` dispersion (`18–35 m` even for a hand-aimed Oerlikon!), score an instant "direct hit" anywhere inside **`missDist <= 14.0 m`** (`28 m` diameter!), throttle `1,800 RPM` quad mounts down to `2 Hz` (`120 RPM`) via `stepDt`, and draw fake straight-line `65 m` boxes updated at `20 Hz`. | `AaaBatteryModel.cs:472,491-508`; `AaaSiteRenderer.cs:370-428`. Maneuvering during bullet flight time (`0.5–3.5 s`) has zero effect on light-AA hits because resolution happens instantaneously at `t = 0`. |
| **4. Zero turret kinematics, angular rate limits, or dead zones** | Guns have no live azimuth or elevation state (`RuntimeUnit` stores only static placement `HeadingRad`). Every heavy `8.8 cm` / `12.8 cm` gun snaps instantaneously across `180°`, tracks a `620 km/h` fighter crossing at `400 m` (`25°/s`), ignores overhead zenith gimbal-lock dead cones (`> 80°–85°`), and ignores revetment/terrain depression masks. | `AaaBatteryModel.cs:93-104`, `AaaCatalog.cs:31-65`, `AaaSiteRenderer.cs:177-212` (gun meshes stay frozen at static `HeadingDeg`). |
| **5. Zero fire-control procedures, dead time, or sensor estimation** | `AaaBatteryModel.Step` feeds exact ground-truth `target.Velocity` directly into `SolveIntercept` on the very first tick in range: zero target acquisition delay, zero director velocity smoothing ($\tau_{\text{track}}$), zero fuze-setting/loading dead time ($t_{\text{dead}}$), zero stereoscopic quadratic range error ($\propto R^2$), zero radar ground-clutter low-altitude floor, zero battery-level salvo coordination, zero tactical firing-mode transitions (*Continuously Pointed* vs *Barrage*), and zero human range-estimation / tracer-chasing error for light AA. | `AaaBatteryModel.cs:384-476`, `AaaBallisticsSolver.cs:73-155`. Batteries also lock strictly onto `closestTargetIdx` (`:384-399`), letting a low-flying fighter pull heavy high-altitude batteries off a bomber box. |
| **6. Clamped, non-physical ballistics & overstated deterministic shrapnel** | Heavy `ToF` is artificially clamped to `[8.0, 18.0] s` (cutting off real `20–35 s` climbs at `7–10 km` and distorting `3–7 s` low-oblique shots). `SolveIntercept` ignores gravity deceleration along the climb, ISA air density lapse $\rho(z)$, transonic Mach drag $C_D(M)$, clockwork fuze scatter $\sigma_t$, date-gated VT proximity fuzes, and light-AA *Zerleger* self-destruct. `EvaluateAirburstShrapnel` guarantees damage on every burst within **`90 m`** (lethal/moderate out to `45 m`) and bypasses 32-part OBB hitboxes. | `AaaBallisticsSolver.cs:36-37,112-130,192-225`; `AaaBatteryModel.cs:869-880`; `LivingWorldCatalogs.cs:236-284`. |
| **7. Multiplayer environment bugs, missing client FX, dormant mobile mounts & Eastern Front gaps** | Multiplayer servers hardcode **`sunElevationDeg = 35.0`** (permanent midday — night searchlights never activate in MP!) and **`windVelocity = Vec3.Zero`**; MP clients ignore `LightTracer` and `SearchlightLock` packets; `aaaMountId` (`Wirbelwind`, `M16`, `flak_flatcar_20mm`) and `deckAaaMountIds` (`vessels.json`) are parsed/validated but never fire; `kursk-vvs-pvo-ewr` uses British `QF 3.7-in` / `GL Mk II` / `Kerrison` placeholders for Soviet PVO; procedural airfield AAA rings remain unbuilt; `FormationTacticsController` uses a rhythmic `7 s` sine wave (`±16°` every `3.5 s`) instead of realistic aperiodic WW2 bomber flak evasion. | `NetworkServer.LivingWorld.cs:564`; `MultiplayerMain.LivingWorld.cs:102-114`; `aaa_sites.json:301-322`; `GroundVehicleSim.cs` / `TrainConsistSim.cs` / `MaritimeVesselSim.cs`; `FormationTacticsController.cs:465-514`. |

---

## 2. Historical WW2 Anti-Aircraft Physics, Capabilities & Operational Reality

### 2.1 Why High-Altitude Heavy AAA Required Tens of Seconds — Calibrated 3-DOF Firing Tables

A heavy anti-aircraft projectile climbing to medium or high bombing altitudes (`4,000–10,000 m`) fights both **transonic/supersonic aerodynamic drag** ($C_D(M)$ peaking near $M \approx 1.15$) and **constant gravitational deceleration** ($-g \sin\theta$, stealing `~200–300 m/s` over a 25–35 s climb), partially offset by decreasing ISA air density $\rho(z)$ aloft ($\rho(8\text{ km}) \approx 0.43\,\rho_0$).

Using a standard 3-DOF atmospheric point-mass integrator with ISA air density/sound speed ($\rho(z), a(z)$) and the Ingalls/Mayevski **G1 drag function** $C_{D,\text{G1}}(M)$ scaled by calibrated shell form factor $i$ (`13`-knot Mach lookup table, `0 B` runtime cost), Iron Skies reproduces published WW2 technical-manual ceilings and times of flight (*TM E9-369A* / *H.Dv. 119/318* for 8.8 cm Flak 36, *TM 9-370* / *FT 90-A-2* for 90 mm M1, British *QF 3.7-in* tables, Soviet *52-K*, and USN NavWeaps firing tables) to within `~2–5%`:

#### Heavy Anti-Aircraft Artillery (Calibrated 3-DOF Atmospheric Tables)

| Weapon System | Cal. (mm) | Shell / Filler Mass (kg) | $V_0$ (m/s) | G1 Form $i$ | Max Ceiling 85° (m) | 30 s Fuze Alt (m) | ToF @ 4 km (60° el) | ToF @ 6 km (60° el) | ToF @ 8 km (60° / 85° el) | ToF @ 10 km (85° el) | Fuze Type & Limits |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **8.8 cm Flak 36/37** | `88` | `9.24 / 0.87` | `820` | `0.86` | `10,490` | `9,884` | `8.0 s` | `15.4 s` | `— / 18.8 s` | `31.1 s` | `Zt.Z. S/30` clockwork (`1.5–30.0 s`) |
| **10.5 cm Flak 38/39** | `105` | `15.1 / 1.48` | `881` | `0.85` | `12,867` | `11,649` | `6.9 s` | `12.2 s` | `20.4 s / 14.8 s` | `21.7 s` | `Zt.Z. S/30` / `S/45` (`1.5–45.0 s`) |
| **12.8 cm Flak 40** | `128` | `26.0 / 3.40` | `880` | `0.82` | `14,666` | `12,789` | `6.6 s` | `11.3 s` | `17.7 s / 13.5 s` | `19.0 s` | `Zt.Z. S/45` (`2.0–45.0 s`) |
| **QF 3.7-in Mk III** | `94` | `12.7 / 1.15` | `792` | `0.84` | `11,495` | `10,574` | `7.8 s` | `14.3 s` | `25.5 s / 17.3 s` | `26.3 s` | `No. 208` mech. (`1.8–43.0 s`) / late `VT` |
| **90 mm M1/M2** | `90` | `10.6 / 0.93` | `823` | `0.81` | `11,690` | `10,756` | `7.6 s` | `13.8 s` | `24.3 s / 16.7 s` | `25.3 s` | `M43` mech. (`1.8–30.0 s`) / late `VT T-74` |
| **85 mm M1939 (52-K)** | `85` | `9.20 / 0.66` | `792` | `0.86` | `10,469` | `9,836` | `8.2 s` | `15.7 s` | `— / 19.1 s` | `31.6 s` | `T-5` powder / `VM-30` mech. (`2.0–30.0 s`) |
| **QF 4-in Mk XVI** | `102` | `15.9 / 1.40` | `811` | `0.89` | `11,916` | `10,894` | `7.6 s` | `13.7 s` | `23.7 s / 16.5 s` | `24.7 s` | `No. 207/208` mech. / late `VT` |
| **US 5-in/38 Mk 12** | `127` | `25.0 / 3.29` | `792` | `0.93` | `11,302` | `10,439` | `7.9 s` | `14.5 s` | `26.4 s / 17.6 s` | `27.0 s` | `Mk 18/25` mech. / `Mk 32 VT` (1943+ naval) |

*Key physical insight:* For an 8.8 cm Flak 36 firing at a B-17 formation at `6,000–8,000 m` altitude (`20,000–26,000 ft`) at typical oblique engagement angles (`45°–70°`), shell time of flight alone is **`15–28 seconds`**, reaching **`30+ s`** near `9,800 m`. Notice how at `60°` elevation an 8.8 cm shell cannot even reach `8,000 m` before peaking (effective oblique slant envelope emerges organically from the 3-DOF physics without ad-hoc `[8, 18] s` clamps!).

#### Light & Medium Automatic AA (Calibrated 3-DOF Slant-Range Tables, 30° Elevation)

| Weapon System | Cal. (mm) | Shell Mass (kg) | $V_0$ (m/s) | G1 Form $i$ | ToF @ 0.5 km | ToF @ 1.0 km | ToF @ 1.5 km | ToF @ 2.0 km | ToF @ 3.0 km | Practical Ceiling (m) | Self-Destruct (*Zerleger*) | Feed & Practical RoF |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| **Bofors 40 mm L/60** | `40` | `0.900` | `850` | `0.88` | `0.64 s` | `1.36 s` | `2.18 s` | `3.16 s` | `5.74 s` | `3,500–4,500` | `~8.5–10.0 s` (`~3.7–4.2 km`) | `4-rd` clips, `120 RPM` |
| **3.7 cm Flak 36/37** | `37` | `0.635` | `820` | `0.92` | `0.68 s` | `1.48 s` | `2.44 s` | `3.68 s` | `7.02 s` | `2,800–3,800` | `~8.0–9.5 s` (`~3.2–3.8 km`) | `6-rd` clips (`8-rd` Flak 43), `80–150 RPM` |
| **37 mm M1939 (61-K)** | `37` | `0.732` | `880` | `0.90` | `0.62 s` | `1.32 s` | `2.14 s` | `3.10 s` | `5.72 s` | `3,000–4,000` | `~8.0–10.0 s` | `5-rd` clips, `80–100 RPM` |
| **25 mm M1940 (72-K)** | `25` | `0.281` | `900` | `0.96` | `0.62 s` | `1.34 s` | `2.22 s` | `3.36 s` | `6.54 s` | `2,500–3,000` | `~6.0–7.5 s` | `7-rd` clips, `120 RPM` |
| **2 cm Flak 38 / Vierling** | `20` | `0.119` | `900` | `1.15` | `0.66 s` | `1.62 s` | `3.08 s` | `5.04 s` | `10.6 s` | `1,800–2,200` | `~4.5–6.0 s` (`~1.9–2.2 km`) | `20-rd` mags, `180–220 RPM/bbl` |
| **Oerlikon 20 mm L/70** | `20` | `0.123` | `830` | `1.28` | `0.74 s` | `1.86 s` | `3.60 s` | `5.82 s` | `12.3 s` | `1,500–1,800` | `~4.5–5.5 s` (or burnout) | `60-rd` drum (`5 s` swap), `250–320 RPM` |
| **M45 Quad .50 cal** | `12.7` | `0.046` | `890` | `0.92` | `0.66 s` | `1.52 s` | `2.76 s` | `4.48 s` | `9.12 s` | `1,200–1,500` | None (ballistic impact) | `200-rd` tombstones/bbl, `450 RPM/bbl` |
| **DShK 12.7 mm** | `12.7` | `0.048` | `850` | `0.94` | `0.68 s` | `1.60 s` | `2.92 s` | `4.68 s` | `9.42 s` | `1,200–1,500` | None (ballistic impact) | `50-rd` belt boxes, `125 RPM` practical |

*Validation benchmark:* USN NavWeaps firing table for the 20 mm Oerlikon lists `1,000 yd (914 m) = 1.71 s`, `1,500 yd (1,372 m) = 3.16 s`, `2,000 yd (1,830 m) = 5.01 s`; our calibrated G1 model (`i = 1.28`) yields `1.69 s`, `3.16 s`, and `5.05 s` respectively (`< 1.2%` error across the entire envelope).

---

### 2.2 The Heavy AAA Fire-Control Loop, Dead Time & Why Maneuvering Defeated Prediction

WW2 heavy flak batteries did **not** aim individual guns by eye at high-altitude targets. A standard battery (`4–6` guns, or `12–24` guns in late-war German *Großbatterien*) operated as a **centralized, multi-stage mechanical/electrical feedback loop**:

1. **Detection & Sector Alert (`Freya`, `Chain Home`, `RUS-2`):** Early-warning radars alerted batteries `5–15 min` ahead of raid arrival with coarse azimuth/range/height plots, cueing directors and searchlights into the target quadrant.
2. **Acquisition & Track Settling (`t_acq ≈ 5–15 s`):**
   - Fire-control radar (`Würzburg` / `Würzburg-Riese`, `GL Mk II`, `SCR-584`, `SON-2`) or an optical rangefinder/tracker (`Em 4m R` stereoscopic rangefinder + `Kommandogerät 36/40`, `Kerrison` / `Vickers` / `M9` / `PUAZO-3`) acquired the target and continuously fed noisy present coordinates $(\hat{\psi}, \hat{\phi}, \hat{R})$.
   - Crucially, **analog directors could not read instantaneous target velocity**. They differentiated noisy azimuth, elevation, and range inputs through mechanical/electrical **smoothing filters** (integrator time constant $\tau_{\text{track}} \approx 4\text{–}12\text{ s}$; fastest on automatic conical-scan `SCR-584 + M9` at `~4–6 s`, slower on manual optical `Kdo.Gr. 40` at `~7–10 s` and early `GL Mk II` at `~10–14 s`).
   - Whenever an aircraft turned, pitched, or varied speed, the director's velocity estimate lagged and oscillated, inflating the track-residual variance until the target resumed straight-and-level flight for `~1.5–2.0 × τ_track`.
3. **Dead Time (*Kommando- und Ladeverzugszeit*, `t_dead = 1.8–4.5 s`):**
   - Once the director computed future azimuth, quadrant elevation, and fuze time, gun crews still had to:
     1. Match pointer dials (or wait for RPC/electro-hydraulic servos to settle),
     2. Twist the clockwork time fuze ring in the mechanical fuze setter (*Zünderstellmaschine* / M14 / M20),
     3. Hoist and ram the `9–26 kg` round into the breech, close the block, and fire.
   - German *Kommandogerät* tables explicitly budgeted **`t_dead ≈ 3.0 s`** for manual 8.8 cm Flak 36/37 (`~2.0–2.5 s` for power-rammed 10.5/12.8 cm Flak 39/40 and US 90 mm M2/M9 RPC; `~3.5–4.5 s` for older manual 85 mm 52-K and early QF 3.7-in).
   - Therefore the gun had to predict the aircraft's position over the **full prediction horizon**:
     $$T_{\text{pred}} = t_{\text{dead}} + t_{\text{flight}}$$
4. **Why Maneuvering Made Aimed Heavy Fire Mathematically Impossible:**
   - Because WW2 directors assumed **constant velocity** (linear extrapolation) over $T_{\text{pred}}$, any sustained lateral or vertical acceleration $a_\perp$ during $T_{\text{pred}}$ produces a miss distance:
     $$\Delta s = \frac{1}{2} a_\perp T_{\text{pred}}^2$$
   - Quantitative examples at `6,000 m` altitude (`8.8 cm Flak 36`, $t_{\text{flight}} \approx 15.5\text{ s}$, $t_{\text{dead}} = 3.0\text{ s} \Rightarrow T_{\text{pred}} = 18.5\text{ s}$):
     - **Heavy bomber gentle `10°` bank** ($a_\perp = g \tan 10^\circ = 1.73\text{ m/s}^2$): $\Delta s = \mathbf{296\text{ m}}$ miss (`> 8×` severe shrapnel radius!).
     - **Heavy bomber `15°` bank** ($a_\perp = 2.63\text{ m/s}^2$): $\Delta s = \mathbf{450\text{ m}}$ miss.
     - **Heavy bomber `1.5 m/s` vertical climb/descent step** initiated at fire time: $\Delta z = 28\text{ m}$ plus velocity-filter corruption.
     - **Nimble fighter pulling mild `2 g` weave** ($a_\perp = 17.0\text{ m/s}^2$) or changing heading every `6–10 s`: $\Delta s > \mathbf{1,000\text{ m}}$, AND the director's velocity filter **never converges** ($\hat{\mathbf{v}}$ stays saturated with lag error). A maneuvering single fighter at medium/high altitude was **effectively untrackable by predicted heavy AAA**.
5. **Heavy AAA Tactical Doctrine — Three Historical Firing Modes:**
   - **Mode A — Continuously Pointed / Predicted Concentration (*Kommandoverfahren*):** Used when a fire-control radar or clear-weather optical director held a **converged, low-acceleration track** (e.g., bombers on approach or locked onto the `45–60 s` IP-to-Bombs-Away Norden/Lotfe bomb run). All `4–6` guns of the battery fired coordinated salvos around one central director solution (with individual gun parallax offset and ballistic/fuze scatter).
   - **Mode B — Optical Auxiliary (*Kommandohilfsverfahren*):** When radar was lost/jammed or director links failed, crews fell back to optical stereoscopic ranging (`Em 4m R`) + simplified local predictors — accurate enough at short slant ranges (`3–5 km`) but rapidly degraded at high altitude by quadratic optical range error.
   - **Mode C — Predicted Box / Curtain Barrage (*Sperrfeuer* / *Feuerriegel* / *Blockfeuer*):** Whenever targets were **actively evading** (track innovation exceeded threshold), obscured by overcast without FC radar, jammed by *Window*/chaff, or saturating the sector, batteries abandoned single-target continuous tracking and fired **pre-computed spatial barrage boxes** along the expected bomber corridor, IP-to-target lane, or defended facility approaches. A barrage cannot be "jinked" individually — instead, bomber formations countered barrage fire by **spreading laterally and vertically** (diluting burst density) or **compressing streams in trail** (minimizing time spent inside the box).
6. **Friendly-Fighter Deconfliction (*Flak-Jagd* / *Sperrhöhe*):** Heavy batteries held predicted fire (or capped burst ceiling to a safe *Sperrhöhe* below the dogfight) whenever friendly interceptors were actively mixing inside the target formation's airspace (`<= 800 m` of target cluster), preventing mass fratricide while remaining physically lethal to any friendly that strayed into already-airborne shells.

---

### 2.3 Sensor Error Physics & Low-Altitude Radar Ground Clutter

WW2 sensors had distinct, well-documented physical error laws that directly shaped air tactics:

1. **Stereoscopic Optical Rangefinder Quadratic Error (`Em 4m R`, Allied M1/UB7):**
   - For optical baseline $B$ (`4.0 m` on *Em 4m R*, `4.1 m` on US M1), magnification $M$ (`12×–24×`), and human field stereoscopic acuity $\epsilon_{\text{field}} \approx 10\text{–}15\text{ arcsec}$ (`4.8–7.3 × 10⁻⁵ rad` under combat stress, degraded by haze/glare):
     $$\sigma_R(R) = \frac{R^2 \cdot \epsilon_{\text{field}}}{B \cdot M}$$
   - Numerically for `Em 4m R` ($B = 4\text{ m}$, effective $M = 12\times$, field $\epsilon = 12'' \approx 5.8 \times 10^{-5}\text{ rad}$):
     - At $R = 3\text{ km}$: $\sigma_R \approx \mathbf{11\text{ m}}$ (tight).
     - At $R = 6\text{ km}$: $\sigma_R \approx \mathbf{44\text{ m}}$.
     - At $R = 9\text{ km}$: $\sigma_R \approx \mathbf{98\text{ m}}$ (quadruples when range doubles!).
   - Optical tracking is completely blocked by darkness (unless searchlight-illuminated), cloud layers (`CloudLineOfSightQuery`), thick haze/smoke, and degrades sharply when looking within `15°` of a bright low sun.
2. **Fire-Control Radar Precision & Low-Altitude Ground Clutter Blind Floor:**
   - **GL Mk II (British, 1941, ~5 m wavelength):** $\sigma_R \approx 35\text{–}50\text{ m}$, $\sigma_\theta \approx 0.5^\circ\text{–}1.5^\circ$; severe ground reflection below `~12°` elevation (`~500–800 m` AGL blind zone).
   - **Würzburg / Würzburg-Riese (`FuMG 62/65`, 53 cm UHF):** $\sigma_R \approx 25\text{–}35\text{ m}$, $\sigma_\theta \approx 0.15^\circ\text{–}0.25^\circ$ (*Riese* `~0.1°`); broad UHF side-lobes caused heavy ground clutter (*Festzeichen*) below **`~5°–8°` elevation** or **`< 300–450 m` AGL**, blinding radar gun-laying against low-level raiders (the exact physics exploited by RAF Mosquito tree-top raids and Operation Chastise!).
   - **SCR-584 (US, 1944, 10 cm S-band microwave conical-scan):** $\sigma_R \approx 20\text{–}25\text{ m}$, $\sigma_\theta \approx 0.06^\circ$ (`~1 mil`), automatic motorized tracking (`~20°/s`); narrow microwave pencil beam cut ground clutter dramatically down to **`~2°–3°` elevation / `~120–180 m` AGL**.
   - **Soviet SON-2 (1943, Lend-Lease GL Mk II derivative):** $\sigma_R \approx 40\text{ m}$, $\sigma_\theta \approx 0.8^\circ$, ground-clutter floor `~10° / 500 m AGL`.
3. **Night Searchlights (`150 cm Flakscheinwerfer` / Allied 90–150 cm):**
   - Master searchlights were radar-slaved (*Würzburg* / `SLC`) to sweep and acquire; slave lamps converged once the beam caught the bomber (`2–8 s` acquisition lag, limited by `~8°–12°/s` slew). Illuminating an aircraft restored optical-grade tracking at night (`OpticalDirector` tier, NOT better than microwave `SCR-584` — fixing a subtle bias in current `AaaBatteryModel.cs:347` where a searchlight upgrades accuracy to full `FireControlRadar`!) and dazzled cockpit crews when locked on.

---

### 2.4 Why Heavy Guns Could Not Hit Low, Fast Aircraft — Mechanical Slew & Zenith Dead Cones

For a target crossing perpendicular to the line of sight at groundspeed $V$ and slant range $r$, the required sightline angular rate is $\omega = V / r$:

| Aircraft Speed | $r = 200\text{ m}$ | $r = 400\text{ m}$ | $r = 600\text{ m}$ | $r = 1,000\text{ m}$ | $r = 2,000\text{ m}$ | $r = 4,000\text{ m}$ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **360 km/h (100 m/s, bomber)** | `28.6°/s` | `14.3°/s` | `9.5°/s` | `5.7°/s` | `2.9°/s` | `1.4°/s` |
| **500 km/h (139 m/s, fighter-bomber)** | `39.8°/s` | `19.9°/s` | `13.3°/s` | `8.0°/s` | `4.0°/s` | `2.0°/s` |
| **620 km/h (172 m/s, fast strafer)** | `49.3°/s` | `24.7°/s` | `16.4°/s` | `9.9°/s` | `4.9°/s` | `2.5°/s` |

Worse still, on an azimuth-elevation mount, the **azimuth traverse rate** diverges as elevation $\phi \to 90^\circ$:
$$\dot{\psi} = \frac{v_{\perp,\text{horiz}}}{r \cos\phi}$$
At $\phi = 80^\circ$ ($\cos\phi = 0.174$), even a `150 m/s` aircraft `2,000 m` overhead demands **`24.7°/s` of pure azimuth rotation** — creating a physical **zenith dead cone** (`> 78°–85°` depending on mount) where heavy guns mechanically saturate and must swing `180°` to re-acquire on the far side!

#### Historical WW2 Gun Mount Traverse, Elevation & Operational Kinematics

| Weapon System | Drive Mechanism | Max Traverse (°/s) | Max Elevation (°/s) | Elev Limits (°) | Min Practical AA Slant / Alt | Dead Time $t_{\text{dead}}$ (s) |
| --- | --- | ---: | ---: | --- | --- | ---: |
| **8.8 cm Flak 36/37** | Manual 2-speed handwheel (`3.6°` / `1.8°` per rev) | `10–12` (fine `6–8`) | `7–8` | `-3° .. +85°` | `1,200 m / 400 m` | `3.0 s` |
| **10.5 cm Flak 38/39** | Electro-hydraulic / electric | `14–16` | `10–12` | `-3° .. +85°` | `1,500 m / 600 m` | `2.4 s` |
| **12.8 cm Flak 40** | Electro-hydraulic remote power | `12–15` | `8–10` | `-3° .. +88°` | `1,800 m / 800 m` | `2.5 s` |
| **QF 3.7-in Mk III** | Manual (`10°/s`) / late RPC (`20°/s`) | `10` / `20` | `8` / `14` | `-5° .. +80°` | `1,200 m / 450 m` | `3.2 s` / `2.2 s` |
| **90 mm M1 / M2** | Manual M1 (`12°/s`) / M1A1-M2 RPC (`24°/s`) | `12` / `24` | `8` / `15` | `-10° .. +80°/+90°` | `1,200 m / 450 m` | `3.0 s` / `2.0 s` |
| **85 mm M1939 (52-K)** | Manual geared handwheels | `10–12` | `7–8` | `-3° .. +82°` | `1,200 m / 400 m` | `3.4 s` |
| **QF 4-in / US 5-in/38** | Naval power mount | `20–25` | `12–15` | `-10°/-15° .. +80°/+85°` | `1,200 m / 350 m` | `2.0 s` |
| **3.7 cm Flak 36 / 61-K** | Manual geared handwheels | `25–30` | `18–22` | `-8° .. +85°` | `180 m / 25 m` | `0.5 s` (sight) |
| **Bofors 40 mm L/60** | Manual (`28°/s`) / Powered Kerrison–Mk 51 (`50°/s`) | `28` / `50` | `22` / `55` | `-5° .. +90°` | `180 m / 25 m` | `0.45 s` / `0.35 s` |
| **2 cm Flak 38 / Vierling** | Manual 2-speed (`30°`/`10°` per rev) | `42` (fine `24`) | `28` | `-20° .. +90°` | `80 m / 15 m` | `0.40 s` |
| **Oerlikon 20 mm** | Un-geared free-swing shoulder harness | `65–75` | `55–65` | `-15° .. +90°` | `60 m / 10 m` | `0.35 s` |
| **M45 Quad .50 cal** | Maxson electric turret (`60°/s`) | `60` | `60` | `-10° .. +90°` | `60 m / 10 m` | `0.30 s` |
| **DShK 12.7 mm** | Free-swing pintle / tripod | `65` | `55` | `-10° .. +85°` | `60 m / 10 m` | `0.35 s` |

*Operational consequence:* Any `88 mm`–`128 mm` heavy mount physically cannot slew fast enough to track a low-level fighter inside `~1,000–1,400 m` crossing at `500–620 km/h`, AND its clockwork fuze has a minimum `1.5–2.0 s` arming floor (`~1,100–1,500 m` minimum slant burst distance). In real WW2 air defence, **low-altitude point defence belonged strictly to `12.7 mm–40 mm` light/medium AAA**.

---

### 2.5 Why Even Light AAA Struggled — Human Range Estimation, Tracking Lag & Tracer Illusions

Historical NDRC Division 7 (Applied Psychology Panel) and British AA Command Operational Research studies proved that hitting a fast, low-flying fighter with light automatic weapons was extraordinarily hard for human gunners:

1. **Human Eye-Hand Tracking Lag & Bandwidth:** Human operators exhibit a neuromuscular response lag of **`0.35–0.65 s`** (worse under combat stress or suppression) and cannot accurately track sudden acceleration ($\dot{\omega}$) or high angular velocities (`> 25–35°/s`), causing steady trail lag behind fast crossing targets and overshoot on sudden jinks/breakaways.
2. **Visual / Stadiametric Slant-Range Estimation Error ($\Delta R / R$):**
   - Without radar or stereoscopic rangefinders, light-AA gunners estimated range visually or with stadiametric ring sights calibrated to an assumed wingspan (`10–12 m` fighter vs `20–31 m` bomber).
   - Under combat pressure against a rapidly closing or crossing fighter (`1,400 m -> 300 m` in `6 s`), human range estimation carried **`±18% to ±35%` systematic + slowly drifting error** ($\tau_{\text{range}} \approx 2.0\text{–}4.0\text{ s}$ — gunners lagged behind rapid range rate $\dot{R}$!).
   - **Aspect foreshortening:** A fighter diving nose-on or banking steeply shrinks its apparent wingspan silhouette, causing gunners to **overestimate slant range** (leading too high / setting excessive lead).
   - **Impact on lead error:** Because true lead displacement is $\mathbf{L} \approx \mathbf{v}_{\perp} t_{\text{flight}}(R)$, a `25%` error in estimated range produces a `~25–32%` error in $t_{\text{flight}}$ (compounded by rapid light-shell deceleration!). At `1,000 m` (`ToF = 1.6 s`) against a `150 m/s` crossing fighter (`240 m` lead), a `25%` range error yields **`~60 m` of pure miss distance**!
3. **Sight Technology Tiers:**
   - **Tier 0 — Ring-and-Bead / Iron Cartwheel Sight** (`DShK`, early `Oerlikon`, degraded `Flak 38`): Pure human lead + range guessing; high initial lead bias (`±25–35%` range error, `±20–30%` speed error).
   - **Tier 1 — Mechanical Course-Speed Sight** (`Linealvisier 21`, `Flakvisier 35/38`, `Bofors` manual stadiametric): Operator dials estimated speed/range; cuts speed error when target flies steady, but lags `2–4 s` behind speed/dive changes.
   - **Tier 2 — Gyro Lead-Computing Sight** (`USN Mark 14` gyro sight on 20 mm Oerlikon / 40 mm Mk 51, late `M18` reflex on M45): Internal gyroscope measures angular rate $\boldsymbol{\omega}$ directly from barrel tracking motion, needing only a range input (still sensitive to human range error and gun-slew smoothness, and requires `~1.0–1.5 s` of smooth tracking for the gyro to settle!).
   - **Tier 3 — Electro-Mechanical Light Director** (`Kerrison Predictor` / `US M5` / `USN Mk 51` driving powered `Bofors 40 mm`): Smooth powered `50°/s` laying + automated ballistic lead; highly dangerous against steady low-level/diving targets (`500–2,500 m`), yet still defeated by high-G jinking during the `1.4–3.5 s` shell flight time.
4. **Tracer Walk-In & The "Tracer-Chasing" Optical Illusion:**
   - Light AA crews fired in **disciplined bursts** (`1.2–2.5 s`), watched tracers curve toward the target, and walked subsequent bursts onto the flight path.
   - However, because the gunner viewed tracers almost along the line of fire (foreshortened parallax), tracers appeared to bend "into" the target even when passing well behind or beneath it — causing gunners to under-lead ("chase the tracer") on high-crossing-angle shots.
   - Crucially, **first bursts almost always missed**; accuracy improved over `2–4 s` of steady target flight ("walk-in") and **reset immediately** if the pilot jinked, rolled out of plane, or crossed at high angular rate!
5. **Feed Cycles, Reloads & Barrel Overheating:**
   - Real light mounts did not fire endless streams: `2 cm Flak 38` emptied a `20-rd` magazine in `~2.5 s` (followed by a `~2.0–3.0 s` magazine swap; on `Flakvierling`, crews staggered pairs of barrels to maintain `~400–500 RPM` practical fire with brief dips); `Oerlikon 20 mm` emptied a `60-rd` drum in `~8–10 s` (`~4–5 s` drum swap); `Bofors 40 mm` / `3.7 cm` fed `4–8 rd` clips continuously (`~90–120 RPM` practical) with periodic thermal pauses after `~40–60` sustained rounds.

---

### 2.6 Fuze Physics, Stochastic Fragmentation & Historical Rounds-Per-Kill (RPK)

1. **Clockwork Time Fuze Scatter ($\sigma_t$):**
   - Mechanical spring-wound time fuzes (`Zt.Z. S/30`, `No. 208`, `M43`) carried an inherent timing standard deviation of **`σ_t ≈ 0.15–0.25 s`** (early powder-train fuzes like early Soviet `T-5` / early British `No. 199`: `0.30–0.50 s`, worsening with low atmospheric pressure at high altitude!).
   - At residual shell velocity `350–450 m/s`, `σ_t = 0.20 s` alone creates **`70–90 m` of along-track burst scatter** — an irreducible physical dispersion floor even with a perfect radar and gun!
2. **VT Radio Proximity Fuze (Strict Historical Gating):**
   - Eliminated clockwork timing error along the shell trajectory by triggering a miniature Doppler radar transceiver within `~12–22 m` of an aircraft airframe (`~5–10×` lethality increase vs mechanical time fuzes).
   - **Strict `MissionDate` & Theatre Rules:**
     - **Axis:** NEVER deployed operationally in WW2 (`hasVtFuze = false`).
     - **Allied Naval (`5-in/38`, `QF 4-in`):** Authorized over open water from **1943-01-01**.
     - **Allied Coastal / V-1 Air-Defence Belts (`se-england-1944`, `antwerp`):** Authorized over coastal sectors from **1944-07-15** (`SCR-584 + M9 + 90 mm / QF 3.7-in`).
     - **Allied Land Batteries (ETO inland, e.g. Ardennes / Rhine):** Strictly prohibited until **1944-12-19** (SHAEF release during Battle of the Bulge).
     - **Physical limits:** Minimum arming time `~1.5–2.0 s`, maximum clutter-free floor (`> 150 m` AGL to avoid premature ground-return detonation unless firing ground-burst), and backup pyrotechnic self-destruct timer (`~25–35 s`).
3. **Stochastic $1/r^2$ Fragmentation vs Guaranteed 90 m Damage:**
   - An `8.8 cm Sprgr. L/4.5` (`9.24 kg` shell, `0.87 kg` Amatol/TNT) shatters into `~1,200–1,600` steel splinters (`~400–600` aerodynamically effective `>= 2 g` fragments) ejected in a primarily **lateral equatorial spray band** (roughly `±25°` around the shell's normal plane, plus nose cone) at initial velocities `~900–1,200 m/s` decelerating rapidly in air (`v_frag` falls below structural penetration threshold beyond `~60–110 m`).
   - For an aircraft of projected vulnerable area $A_{\text{proj}}$ (`~12–18 m²` single-engine fighter, `~55–85 m²` 4-engine heavy bomber) at burst distance $r$, the expected number of penetrating fragment hits obeys inverse-square solid-angle scaling plus atmospheric fragment drag:
     $$\mathbb{E}[N_{\text{hits}}(r)] = N_{\text{eff}} \cdot \frac{A_{\text{proj}}}{4\pi r^2} \cdot e^{-r / L_{\text{frag}}} \cdot f_{\text{aspect}}(\theta_{\text{shell}})$$
   - Resulting **historically accurate damage zones** for `88 mm / 90 mm / 3.7-in` (`128 mm` scales radii by `~1.35×`):
     - **`r <= 10–12 m` (Lethal core):** High blast overpressure (`> 20–50 kPa`) + `8–25+` heavy fragments; severe structural failure, control loss, fuel/engine ignition, or immediate breakup.
     - **`12 m < r <= 30–35 m` (Severe / moderate damage zone):** `1–6` stochastic fragments striking actual OBB airframe parts (`WingInner/Outer`, `Engine*`, `FuelTank*`, `Cockpit`, `ControlRuns`) via `BallisticHitResolver.ApplyBlastShrapnel`, plus audible shrapnel rattle and mild-to-moderate blast buffeting (`<= 4–6 m/s` delta-V, scaled physically by Hopkinson–Cranz impulse rather than `12 m/s` at 45 m!).
     - **`35 m < r <= 95 m` (Outer stray-splinter zone):** Rapidly falling Poisson hit probability (`~30%` at `40 m` down to `< 3%` at `85 m` for a fighter; `~3×` higher for a large B-17 due to larger $A_{\text{proj}}$): most bursts at `50–80 m` miss cleanly or put a single minor skin/radiator puncture rather than guaranteed damage!
4. **Historical Expenditure Calibration Targets (Rounds Per Kill / Damage):**
   - **Heavy optical/radar time-fuzed vs straight-and-level bomber:** `~800–2,500` rounds per kill (`~150–400` rounds per damaged aircraft); **vs actively evading bomber:** `~4,000–12,000+` rounds per kill; **vs maneuvering high-altitude fighter:** `> 15,000` rounds (essentially zero probability of aimed kill).
   - **Heavy `SCR-584 + M9 + VT` (late 1944+ steady target):** `~150–500` rounds per kill (`~4–6×` more lethal than mechanical time fuzes, yet still defeated by aggressive maneuvering during the `10–25 s` flight time!).
   - **Light/medium AA (`20/37/40 mm`) vs low steady/diving strafer (`< 1,200 m`):** `~500–2,500` rounds per kill (dangerous if a pilot flies straight into a battery's guns for `> 3–4 s`, survivable if approaching fast, jinking on breakaway, or attacking from high crossing angle / terrain masking).

---

### 2.7 Comparative Flight Simulator AAA Benchmark

| Simulator | AAA Architecture | Strength | Known Community Failure Mode | Iron Skies Lesson |
| --- | --- | --- | --- | --- |
| **IL-2: Great Battles** | Skill-tier (`Rookie..Ace`) timers + ballistic shells + dispersion cone | Real flying tracers and flak puffs; strong sense of danger over dense frontlines | `Ace` light/medium AAA feels like an omniscient "sniper laser" that snaps onto fast crossing fighters and scores first-round hits; low-level strafing feels unfair | Never fake density by shrinking individual gun dispersion into an aimbot; model human range error, tracking lag, initial burst walk-in, and real slew caps |
| **DCS World (WWII Asset Pack)** | Scripted heavy flak barrage / point-lead AI + ballistic shells | High visual fidelity and real flying shells/tracers | Heavy flak either misses completely or uses rigid aimbot lead; minimal sensor-to-director state machine (no stereoscopic $R^2$ error, radar clutter floor, or dead-time tracking lag) | Make the director's stateful velocity estimator, dead time, radar clutter floor, and mode switching (*Predicted* vs *Barrage*) genuine first-class simulation mechanics |
| **War Thunder** | Arcade/RB simplified proximity bursts & instant lead AI | High performance with many units | Teleported proximity damage around airfields ("bubble of death") decoupled from turret slew or evasive physics | Zero teleported damage bubbles; every single hit comes from a real flying ballistic projectile or fragment ray emitted at actual detonation |

---

## 3. Engine-Free Mathematical & Architectural Formulation (`src/IronSkies.FlightModel`)

Every equation below uses IEEE 754 `double` and `DeterministicMath` exclusively, executes with `0 B/tick` heap allocation, and fits within **`<= 0.6 ms/tick` server CPU** for `32` active batteries (`<= 1,024` live projectiles) across flat UTM and `--globe` WGS84.

### 3.1 3-DOF Atmospheric Shell Integrator & Shooting Table Solver (`Spec 0161`)

- **Fixed-capacity `AaaProjectilePool`** (`MaxProjectiles = 1,024` value-struct slots; stepped at `20 Hz` (`dt = 0.05 s`) for heavy shells and `60 Hz` sub-steps or exact `20 Hz` swept segments against aircraft OBBs for fast light projectiles):
  $$\mathbf{v}_{\text{rel}} = \mathbf{v} - \mathbf{w}(z), \qquad \mathbf{a} = \begin{pmatrix} 0 \\ 0 \\ -g \end{pmatrix} - \frac{\rho(z)\, i \, C_{D,\text{G1}}\!\left(\frac{\|\mathbf{v}_{\text{rel}}\|}{a(z)}\right)\, A_{\text{shell}}}{2 m_{\text{shell}}} \|\mathbf{v}_{\text{rel}}\|\, \mathbf{v}_{\text{rel}}$$
  where $\rho(z)$ and $a(z)$ come from a `0 B` ISA helper matching `AtmosphereModel`, and $\mathbf{w}(z)$ adds simple Ekman/altitude wind-shear rotation/amplification above surface wind (`1.0×` surface to `1.8×` at `6 km`, `15°–25°` veering).
- **Precomputed Firing Table + 3-Iteration Secant Shooting Solver (`AaaBallisticsTable`):**
  - At catalog load time (one-time startup, `< 3 ms` total for all equipment), precompute a compact `2D` table `(elevIdx, tofIdx) -> (horizRangeM, altM)` per gun type (`0 B/tick` lookup during flight!).
  - To lay a gun onto predicted intercept point $\mathbf{P}_{\text{pred}} = (r_h, \Delta z)$ under wind $\mathbf{w}$:
    1. Bilinear inverse table lookup yields initial $(\phi_0, t_{\text{flight},0})$ in `O(1)` (`< 150 ns`).
    2. `2–3` damped Newton/fixed-point corrections with wind shift $-\mathbf{w}_{\text{eff}} t_{\text{flight}}$ converge intercept error to `< 1.5 m` across the entire physical ballistic envelope — **and naturally return `Valid = false` when a target lies above the physical ceiling, beyond max fuze burn time, or below minimum fuze arming time!**
- **Fuze Detonation & Hit Resolution:**
  - **Heavy Mechanical Time Fuze:** Arms after `minFuzeTimeSec` (`1.5–2.0 s`), detonates at $t_{\text{burst}} = \text{clamp}(t_{\text{set}} + \mathcal{N}(0, \sigma_t),\, t_{\min},\, t_{\max})$, emitting `AaaFireEventKind.AirburstDetonation` at the shell's **actual 3D position** at detonation time!
  - **Allied VT Proximity Fuze (`MissionDate` & theatre gated):** When armed ($t \ge t_{\min}$) and AGL $> 150\text{ m}$, sweeps segment $[\mathbf{p}_{k-1}, \mathbf{p}_k]$ against enemy & friendly aircraft bounding spheres (`r_vt = 16 m` heavy); triggers at point of closest approach (PCA) with authentic `~85%` fuze reliability (historically `10–15%` duds/premature bursts) and backup pyrotechnic self-destruct at `t_max`.
  - **Light/Medium AA Impact + *Zerleger* Self-Destruct:** Sweeps segment $[\mathbf{p}_{k-1}, \mathbf{p}_k]$ against aircraft `AirframeHitboxLayout` 32-part OBBs (and terrain/structures) via `BallisticHitResolver` — **zero 14 m magic spheres!** If no impact occurs before `selfDestructSec` (`4.5–10 s` for HE-T `20/37/40 mm`), shell self-destructs with a tiny white puff (`~2–4 m` tiny flash, harmless unless within `<= 6 m`).
  - **Stochastic OBB Fragmentation:** On heavy airburst at $\mathbf{P}_b$, for each aircraft within `maxFragRadiusM` (`~95–130 m`), compute expected fragment hits $\lambda(r, A_{\text{proj}}, \theta_{\text{shell}})$, draw deterministic Poisson count $K \sim \text{Poisson}(\lambda)$ using `DeterministicRandom`, and route $K$ directional fragment rays + Hopkinson–Cranz blast wave (`<= 5 m/s` delta-V at `10 m`, `< 0.5 m/s` at `40 m`) into `BallisticHitResolver.ApplyBlastShrapnel` (ADR-0068 / Spec 0160).

### 3.2 Heavy Battery Fire-Control State Machine & Turret Kinematics (`Spec 0162`)

- **Per-Battery Director (`AaaBatteryDirectorState`, fixed preallocated struct per site):**
  - **Target Priority Selector:** Scores hostile targets inside detection range by **trackability & threat weight** rather than blind `closestTargetIdx`: heavy directors prioritize high/medium-altitude multi-engine bombers and steady formations inside the heavy ballistic envelope (scoring low/fast crossing fighters near `0` so heavy guns don't waste their slew chasing un-trackable strafers!).
  - **Noisy Sensor Measurement + Finite-Bandwidth $\alpha\text{–}\beta$ Director Filter:**
    - Generates noisy sensor observation $\tilde{\mathbf{p}}_k = \mathbf{p}_{\text{true}} + \boldsymbol{\varepsilon}_{\text{sensor}}(R, \phi, \text{tier})$ using radar $(\sigma_R, \sigma_\theta)$ or stereoscopic $\sigma_R = R^2 \epsilon / (B M)$ — never reading `target.Velocity` directly!
    - Enforces radar **ground-clutter blind floor** (elevation `< minRadarElevDeg` or AGL `< minRadarAglM` -> radar loses lock and falls back to optical/barrage!).
    - Updates smoothed state $(\hat{\mathbf{p}}, \hat{\mathbf{v}})$ with director time constant $\tau_{\text{track}}$ (`4–12 s` depending on director model) and tracks **maneuver innovation** $\nu_k = \|\tilde{\mathbf{p}}_k - (\hat{\mathbf{p}}_{k-1} + \hat{\mathbf{v}}_{k-1}\Delta t)\|$ (`EMA` residual).
  - **Doctrinal Mode Machine (`AaaHeavyFireMode`):**
    1. `Idle` -> `Acquiring` (`t_acq = 5–12 s` until track settles),
    2. `PredictedContinuous` (*Kommandoverfahren*): active when FC radar or optical director is locked AND innovation $\nu$ is low (target flying steady); predicts $\mathbf{P}_{\text{pred}} = \hat{\mathbf{p}} + \hat{\mathbf{v}} \cdot (t_{\text{dead}} + t_{\text{flight}})$ and transmits dial orders $(\psi_{\text{cmd}}, \phi_{\text{cmd}}, t_{\text{fuze}})$ to all linked heavy guns.
    3. `BoxBarrage` (*Sperrfeuer*): engaged automatically when innovation $\nu$ spikes (target evading aggressively), optical LOS is blocked in cloud without FC radar, or radar is jammed/destroyed; computes a spatial `400 × 400 × 250 m` curtain box ahead of the coarse raid vector/corridor and distributes battery guns across fixed grid points inside the box.
    4. `HoldFireFriendly` (*Sperrhöhe*): suppresses predicted bursts within `800 m` of friendly aircraft or caps burst ceiling below an active friendly fighter interception altitude.
- **Per-Gun Turret Kinematics & Fuze-Setting Pipeline (`RuntimeUnit`):**
  - Stores live `CurrentAzimuthRad`, `CurrentElevationRad`, `LaidOnTarget`, `LoadedFuzeTimeSec`, `LoadingProgressSec`, and `BurstSalvoPhase`.
  - Slews azimuth and elevation every tick at `<= MaxTraverseRateRadSec` and `<= MaxElevationRateRadSec` (manual vs RPC/electro-hydraulic), clamping elevation to `[MinElevationRad, MaxElevationRad]` and naturally stalling in azimuth across the **zenith gimbal-lock dead cone** (`> 78°–85°`).
  - **Fuze-setter dead-time commit:** Once the gun is laid within `1.5°` of the director's command dial, the crew commits the round to the fuze-setter/breech for `t_dead` (`2.0–3.5 s`); the gun holds its committed fuze setting and fires at the end of `t_dead` (with slight mechanical dispersion `σ_az/σ_el ≈ 1.5–3.0 mil` and parallax offset from the director), spawning a real shell in `AaaProjectilePool` and emitting `MuzzleFire`!

### 3.3 Light & Medium AAA Human Gunner Model & Mobile Mounts (`Spec 0163`)

- **Per-Gun `AaaLightGunnerState` (fixed preallocated struct per light gun & mobile mount):**
  - **Mount Kinematics:** Live `CurrentAzimuthRad` / `CurrentElevationRad` slewing at mount-specific manual/powered rates (`24–75°/s`), with 2-speed coarse/fine transition (`Flak 38`) and crew suppression slowdown.
  - **Human Sight & Tracking Lag:** Tracks true line-of-sight with first-order human neuromuscular lag ($\tau_{\text{human}} = 0.35\text{–}0.65\text{ s}$) + angular-rate saturation penalty (tracking error grows nonlinearly once $\omega > 0.65\,\omega_{\max}$).
  - **Visual Range-Estimation Model:** Maintains a slowly drifting estimated slant range $\hat{R}$ updated with lag constant $\tau_R \approx 2.0\text{–}3.5\text{ s}$, multiplicative stadiametric bias $\beta_R \sim \mathcal{N}(0, \sigma_{\text{range}})$ (`±20–32%` ring sight; `±12–18%` Flakvisier/Mark 14; `±6–10%` Kerrison/Mk 51), and an **aspect-foreshortening overestimate** when target closing angle is nearly nose-on (`|cos α_aspect| > 0.85`).
  - **Tracer Walk-In & Break-on-Jink:** Tracks consecutive steady-target burst seconds $t_{\text{walk}}$: first burst carries full initial aim bias (`~2.0×` baseline mil error + tracer-chasing under-lead on high-crossing targets); over `3–5 s` of steady flight, walk-in tightens aim toward sight-tier floor (`1.0×`); any target acceleration `> 1.5 g` or heading shift `> 15°` resets walk-in!
  - **True Burst, Magazine & Thermal Duty Cycle:** Fires real multi-round bursts (`1.0–2.5 s`) at historical cyclic RPM (spawning actual `AaaProjectilePool` rounds at `60–20 Hz` sub-frame timestamps), respects magazine/clip capacity (`20`, `60`, `4/5/8`, `200` rds) and reload pauses (`2–5 s`), and enforces barrel heat cooldowns.
  - **Unified Mobile AAA Host (`MobileAaaAdapter`):** Drives SPAA (`Wirbelwind`, `M16`), flak trains (`flak_flatcar_20mm`), and naval deck mounts (`vessels.json` `deckAaaMountIds`) through the exact same `AaaLightGunnerState` + `AaaProjectilePool` (adding vehicle/vessel platform velocity to projectile launch velocity and sea-state roll/pitch error to unstabilized deck mounts).

### 3.4 Visuals, Acoustics, Historical Catalog, Bomber Evasion AI & Multiplayer Parity (`Spec 0164`)

- **Synchronized Visual Lifecycle:**
  - At `t = 0` (`MuzzleFire`): emit ground muzzle flash, cordite dust ring, barrel recoil kick, and distant thump at the gun pit.
  - During flight (`0 < t < t_burst`): render real curving light/medium AA tracers via `tracer_streak.gdshader` parity (color-coded by nation/caliber, burning out at historical tracer duration).
  - At `t = t_burst` (`AirburstDetonation`): feed directly into an upgraded **ADR-0015 `flak_burst.gdshader`** MultiMesh pool (`MaxActiveFlakPuffs = 256`, `<= 0.4 ms` GPU) — NOT ground-bomb `_detonationFx`! Differentiate puff appearance by faction/caliber: charcoal-black dense cordite knots (`Axis 88/105/128 mm`), lighter slate-grey/tan puffs (`Allied 90 mm / 3.7-in / 5-in`), and small crisp white *Zerleger* self-destruct puffs (`20/37/40 mm`), hanging and drifting with altitude wind for **`25–40 s`** so pilots can visually read battery tracking and verify successful evasion.
  - **Retire Fake Cosmetic Flak:** When live `AaaBatteryModel` is active (`!_noAaaFlag`), disable `FlakAndSearchlightModel.EvaluateFlakBarrage` synthetic bursts completely (keeping `--no-aaa` + `--flak` opt-in for visual benchmarks), and drive night `FlakAndSearchlightFx` beams from real surviving `AaaBatteryModel` searchlight unit positions and slew directions!
- **Acoustics:** Add zero-alloc procedural AAA audio (sharp supersonic airburst crack + low-frequency thump for near heavy flak, metallic fuselage shrapnel pings on fragment hits, distant ground battery rumble, and authentic cyclic cadence for `20 mm` / `37 mm` / `40 mm` / `.50 cal`).
- **Multiplayer Parity & Bandwidth (`<= 2.5 KB/s` per client on Channel 3):**
  - Fix `NetworkServer.LivingWorld.cs:564` to pass true server `sunElevationDeg` and real weather wind velocity into `_lwAaa.Step`.
  - Keep `TypeAaaSiteState = 32` (`<= 1,100 B`) and legacy `TypeAaaFireEvent = 33` (`18 B`) intact, and add additive **`TypeAaaBallisticEvent = 58`** (`<= 24 B`, exact next free global packet ID after ADR-0068's `56` & `57`) on ENet **Channel 3** (interest-culled to `<= 20 km` around each peer): encodes `MuzzleFire` (site/unit + packed launch velocity vector so clients extrapolate ballistic tracers smoothly with zero per-tick updates), `AirburstDetonation` (exact burst position + caliber/faction code + seed), `SearchlightTrack` (packed unit beam direction at `2 Hz`), and `ReadyAmmoCookOff`.
- **Historical Catalog, Soviet PVO, Procedural Airfield Rings & Bomber Evasion AI:**
  - Add `8` historical equipment entries to `aaa_catalog.json` (`rus-2`, `son-2`, `puazo-3`, `85mm-52k`, `37mm-61k`, `25mm-72k`, `dshk-12-7mm`, `5in-38`) and upgrade `kursk-vvs-pvo-ewr` to authentic Soviet PVO equipment.
  - Add deterministic seeded procedural light/medium airfield AAA rings (scaled by airfield Tier 1–3 and `MissionDate`, zero hand-placement across `~1,030` airfields) within the `25 km` active bubble.
  - Upgrade `FormationTacticsController` (`src/IronSkies.FlightModel/Ai/FormationTacticsController.cs:465-514`) from the unrealistic `7 s` sine wave to authentic **aperiodic WW2 bomber flak evasion**: seeded non-rhythmic heading shifts (`15°–30°`) and altitude steps (`100–300 m`) held for `12–24 s` intervals (never reversing onto the prior course), automatic formation spread under detected barrage fire, and strict straight-and-level discipline during `FormationTactic.BombRun` (`IP -> Bombs Away`).

---

## 4. Verification & Calibration Targets

Implementation across [Specs 0161–0164](../specs/0161-aaa-atmospheric-ballistics-fuzes-and-obb-shrapnel.md) is gated by quantitative physics and historical-fidelity proofs:

1. **Ballistic table accuracy:** All `16` gun types match calibrated 3-DOF ceilings and ToF milestones (e.g., `8.8 cm Flak 36` `30 s` ceiling `9,884 ± 250 m`, `6 km @ 60°` `15.4 ± 0.8 s`; `Oerlikon 20 mm` `914/1372/1830 m` within `±5%` of NavWeaps).
2. **Maneuvering fighter immunity at altitude:** A fighter weaving at `6,000 m` altitude (`±25°` turns every `8–12 s` at `1.8–2.5 g`) sustains `< 1%` hit rate over `5 min` of continuous `4`-gun `8.8 cm` heavy battery fire (`0` aimed direct hits; director drops to barrage mode).
3. **Bomber evasion vs bomb-run vulnerability:** A B-17G flying straight and level at `6,500 m` through a radar-directed 8.8 cm battery suffers `>= 4×` higher fragment hit rate than an identical B-17G executing aperiodic `20°` / `150 m` flak-evasion steps every `15–20 s`.
4. **Heavy-gun low/fast impossibility:** An `8.8 cm Flak 36` battery scores **`0` tracked hits** against a `560 km/h` fighter crossing at `400 m` slant range / `250 m` AGL (`22°/s` angular rate exceeds `10–12°/s` manual traverse and falls below Würzburg clutter floor + minimum fuze arming).
5. **Light-AAA human-limit realism:** A `2 cm Flak 38` / `Bofors 40 mm` battery firing at a `550 km/h` crossing strafer (`600 m` slant range) misses on the initial burst (range-estimation + tracking lag), walks fire closer during sustained straight flight (`> 3 s`), and drops hit rate `>= 5×` when the fighter breaks hard (`4 g` jink).
6. **Zero-alloc, determinism & budgets:** `AllocationProbe.MinAllocatedBytes == 0` (`0 B/tick` in `AaaBatteryModel.Step` + `AaaProjectilePool.Step`), bit-identical replay determinism, `<= 0.6 ms/tick` CPU for `32` active batteries + `1,024` shells, `<= 0.4 ms` GPU for `256` flak puffs + tracers, and `<= 2.5 KB/s` per MP client on Channel 3.
