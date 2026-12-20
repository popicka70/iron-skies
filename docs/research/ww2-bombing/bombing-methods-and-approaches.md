# WW2 Bombing Methods, Approach Geometry & Ballistics Reference

- **Date:** 2026-12-20
- **Status:** Complete (Phase 1 research for Spec 0061 — WW2 Bombing Realism)
- **Scope:** Historical doctrine, approach geometry, free-fall ballistics, water-skip ricochet physics, fuze arming, bomb-bay aerodynamics, and intervalometer stick release mapped across all 27 aircraft directories in Iron Skies (25 bomb-capable types + unarmed `c47` and `p47b`).
- **Epistemic Tags:**
  - **`[H]`** — Primary historical manual, ordnance pamphlet, proving-ground table, or published wartime specification.
  - **`[E]`** — Engineering estimate, derived calculation, or simulation model parameter (not a direct handbook figure).
  - **`[R]`** — Verified directly from the Iron Skies repository (`6ebed93a`).
- **Related Repo Docs:** [`aircraft-payloads.md`](../combat-and-armament/aircraft-payloads.md), [`bomb-explosions-realism.md`](../bomb-explosions-realism.md), [`Spec 0054`](../../specs/0054-train-bombing-bombbay-and-promo-set.md), [`StoreSystem.cs`](../../../src/IronSkies.FlightModel/Combat/StoreSystem.cs), [`LoadoutDefinition.cs`](../../../src/IronSkies.FlightModel/Combat/LoadoutDefinition.cs), [`stores.json`](../../../game/assets/stores/stores.json), [`BombBayVisual.cs`](../../../game/scripts/BombBayVisual.cs).

---

## 1. Executive Summary & Audit of Current Iron Skies Gaps

Implementing authentic WW2 bombing in Iron Skies requires six physical subsystems beyond basic point-mass release. Auditing the repository at `6ebed93a` reveals the exact gaps between current code and WW2 doctrine:

| Subsystem | Current Iron Skies State `[R]` | Historical WW2 Physics Target | Primary Impact on Gameplay & Ballistics |
| --- | --- | --- | --- |
| **Free-fall drag (`CdFreeFall`)** | Uniform `0.70` on all GP/MC/SC bombs, `0.65` on `uk-sap-500`, `0.75` on `uk-hc-4000`, `0.72` on `uk-sbc-4lb` ([`stores.json`](../../../game/assets/stores/stores.json)). | Streamlined nose-first axial `Cd ≈ 0.25–0.42` `[E]`; bluff thin-wall `uk-hc-4000` Cookie `≈ 1.30–1.45` `[E]`; Tallboy `≈ 0.15` subsonic + transonic rise `[E]`. | Current GP bombs suffer **~1.7–2.0× excess trail** (`1,131 m` / `183 mil` vs `~582 m` / `95 mil` at 20,000 ft for `an-m64-500`). |
| **Ambient wind drift** | `StoreSystem.Step` applies drag against ground velocity `v` (lines 549–557), with **no wind vector**. | Drag acts on air-relative velocity `v_rel = v - v_wind`; ground impact drifts by `v_wind · t_fall` in uniform wind. | Wind drift and crab-angle bombsight solutions are currently impossible. |
| **Bomb-bay doors & drag** | `StoreStation.Internal` shields stores with zero door drag or release interlock (`StoreSystem.cs` lines 166–170). `BombBayVisual.cs` models visuals for only 4 heavy bombers (`b17g`, `b24j`, `lancaster-b1`, `halifax-b3`), not 7 other internal-bay aircraft. | Door transit `5–12 s` `[H]`, open cavity `ΔCd0 ≈ 0.004–0.013` (`10–25 mph` speed loss at constant power) `[H/E]`, nose-down/buffet trim shift, closed-door release interlock. | Players can drop internal bombs through closed doors with zero drag/speed penalty. |
| **Dive brakes & *Sturzflugautomatik*** | Zero dive-brake/speedbrake fields exist in `src/IronSkies.FlightModel/` or `aircraft.json`. | `ju88-a4` perforated wing dive brakes stabilize steep dives at `~560–600 km/h` IAS (limit `670–675 km/h` `[H]`); automatic trim-tab pull-out at preset contact altitude. | Steep dive-bombing in `ju88-a4` rapidly exceeds `vneIasMs = 186.1 m/s` (`670 km/h`). |
| **Fuze arming & mode selection** | `StoreDefinition.FuzeDelaySeconds` is fixed per store (`0.12 s` only on `uk-sap-500`; `0.0 s` on all other bombs). No arming-vane revolutions/distance/time check. | Mechanical vane revolutions (`7` to `850 rev` `[H]`) or electrical capacitor charge (`El.AZ`); selectable modes: Safe/Dud, Instant, Short Delay (`0.08–0.15 s`), Low-Level (`4–5 s`), Skip (`8–11 s`). | Low-level drops detonate instantaneously on contact with no arming duds and no delay escape window. |
| **Skip bombing / water ricochet** | Water contact immediately detonates (`HandleSurfaceContact`, `StoreSystem.cs` lines 803–856). | Ricochet off water below `α_crit ≈ 10°–15°` (optimal `1°–6°`) at `80–125 m/s` (`180–280 mph`) `[H/E]`, `1–3` attenuated bounces, `4–11 s` tail delay fuze. | Anti-shipping masthead attacks sink/detonate prematurely instead of skipping into hulls. |

> **Filler-mass consistency note `[R]`:** As documented in [`bomb-explosions-realism.md`](../bomb-explosions-realism.md) §3, `stores.json` currently lists `an-m64-500` at `68.0 kg` TNT (vs historic TM 9-1980 `~119–124 kg`) and `an-m65-1000` at `136.0 kg` (vs `~240–270 kg`). All ballistics below use `stores.json` `massKg` (total store mass), which already matches historic weights.

---

## 2. High-Altitude Level Bombing

### 2.1 USAAF Combat-Box Formation (8th / 15th Air Force: `b17g`, `b24j`)

- **Altitude band:** `20,000–30,000 ft` (`6,100–9,150 m`), most commonly `21,000–27,000 ft` (`6,400–8,230 m`) `[H]`.
- **Airspeed:** Formation IAS `150–170 mph` (`67–76 m/s`); at `25,000 ft` (`ρ/ρ0 ≈ 0.448`), this equals **`~224–254 mph` TAS (`100–114 m/s`)** `[H]` (heavily loaded early-leg B-17G boxes often flew `155–170 mph` IAS / `~210–245 mph` TAS). B-24J cruised `~10–15 mph` faster at the same power/drag setting.
- **IP-to-Release discipline:** Formations turned onto the final bombing axis at an **Initial Point (IP)** `15–30+ mi` (`24–48 km`) from the target `[H]`. The straight-and-level bomb run lasted **`3–10 min`** (evasive maneuvering prohibited inside the IP leg). Bombardiers opened bomb-bay doors `30–60 s` prior to release `[H]`.
- **Autopilot stabilization window:** After course alignment, the Norden bombsight coupled to the Minneapolis-Honeywell C-1 autopilot required **`30–45 s` minimum straight, level, unaccelerated flight** (`|φ| < 1°`, `|γ| < 0.5°`, constant TAS) to zero drift and cross-hair rate `[H/E]`.
- **Drop-on-lead vs individual aiming:** Combat boxes dropped **on the lead bombardier** ("togglier" crews toggled manually on visual smoke/drop cue from the lead aircraft) to concentrate ordnance inside a tight pattern (`~1,000 ft` / `305 m` CEP box carpet), rather than individual Norden solutions `[H]`.
- **Current repo defaults `[R]`:** Both `b17g` and `b24j` default to `ReleaseMode.Train` with `0.40–0.80 s` cadence (`0.50 s` for `12×500 lb`).

### 2.2 RAF Bomber Command Night & Precision Stream (`lancaster-b1`, `halifax-b3`)

- **Altitude band:** `14,000–22,000 ft` (`4,270–6,710 m`), typically `18,000–21,000 ft` (`5,490–6,400 m`) for main force Lancasters and `14,000–19,000 ft` for Halifaxes `[H]`.
- **Airspeed:** Bombing-run IAS `155–175 mph` (`69–78 m/s`), giving **`~200–245 mph` TAS (`89–110 m/s`)** at altitude `[H]`.
- **Bomber stream & marking:** Instead of tight daylight defensive boxes, aircraft flew loosely spaced in a **bomber stream** over a compressed time-over-target window (`15–30 min`). Pathfinder Force (PFF) crews dropped colored pyrotechnic **Target Indicators (TIs)** (red/green/yellow); a circling **Master Bomber** directed main-force bombers by VHF radio onto accurate markers and ordered adjustments/overshoots `[H]`.
- **Aiming & release discipline:** Each bomb aimer aimed individually via the **Mk XIV vector bombsight** (or **SABS** on precision squadrons such as 617 Sqn for Tallboy drops from `18,000–20,000 ft`), talking the pilot onto course via Pilot Direction Indicator (PDI) calls (`"Left, left, steady... bombs gone"`) `[H]`.
- **Stick sequence:** When carrying a `4,000 lb` HC `"Cookie"` plus `500 lb` MC bombs or `4 lb` SBC incendiary containers, the Cookie released **first** (or from center cell before wing/bay auxiliaries) followed by an alternating port/starboard train (`~0.40–0.65 s` per bomb) over a `5–10 s` stick `[H]`.

### 2.3 Luftwaffe Level Runs (`he111-h16`, `ju88-a4`, `ar234-b2`, `ju52-3m`)

- **`he111-h16`:** Classic level bomber using internal vertical `ESAC 250/IX` cassettes (`8× SC 250` or `32× SC 50`, hung nose-up vertically) or external ventral racks (`PVC 1006`; note `aircraft-payloads.md` refers to `ETC 2000` for heavy `SC 1000` external carriage depending on sub-kit). Typical level run: `4,000–6,000 m` (`13,100–19,700 ft`), `280–340 km/h` TAS (`174–211 mph` / `78–94 m/s`), `Lotfe 7` tachometric sight + **Siemens `Kurssteuerung K 4ü` / `LKu 4`** autopilot (Teil 9A `Kurssteuerung` annunciator in repo `he111-h16.md`) `[H/E]`.
- **`ju88-a4`:** Level runs when flak, cloud base, or heavy external `SC 1000` loads precluded steep diving: `3,000–6,000 m` (`9,800–19,700 ft`), `350–420 km/h` TAS (`217–261 mph` / `97–117 m/s`), `Lotfe 7D` `[H/E]`.
- **`ar234-b2`:** Single-seat high-speed jet level bombing using **`Lotfe 7K`** floor periscope + **Patin PDS** 3-axis autopilot at **`6,000–10,000 m` (`19,700–32,800 ft`)** and **`660–740 km/h` TAS (`410–460 mph` / `183–206 m/s`)** `[H]`. High speed shortened enemy intercept windows dramatically, though external-nacelle bombs reduced TAS vs clean recon spec.
- **`ju52-3m` (auxiliary bomber fit):** Pre-war/1940 `g4e`/`g7e` configuration (`10× SC 50` internal). Slow level runs at `1,500–3,000 m` (`4,900–9,800 ft`), `210–240 km/h` TAS (`130–149 mph` / `58–67 m/s`) `[H/E]`.

### 2.4 Level-Bombing Release Geometry Equation (Deterministic C#)

For level release at height $H$ above target elevation, aircraft groundspeed vector $\mathbf{V}_g = \mathbf{V}_{\text{TAS}} + \mathbf{W}$, wind vector $\mathbf{W}$, time of fall $t_f$, and air-mass trail (range lag) $T$:

$$\mathbf{R}_{\text{imp}} = \mathbf{W}\,t_f + \hat{\mathbf{u}}_{\text{TAS}}\bigl(V_{\text{TAS}}\,t_f - T\bigr), \qquad \tan\theta_{\text{drop}} = \frac{\|\mathbf{R}_{\text{imp}}\|}{H}$$

In zero wind, the pure range-lag angle (**trail angle**) is $\tau = \arctan(T / H)$ (in radians; convert to NATO/artillery mils via $\tau_{\text{mil}} = 1000\,\arctan(T/H)$ or true milliradians; note US WW2 bombing tables often express mils as `6400/(2π) ≈ 1018.59` mils/rad, difference `< 1.9%` — pick one convention explicitly in `BombsightModel.cs`).

---

## 3. Dive Bombing

### 3.1 Junkers `ju88-a4` Steep Dive & *Sturzflugautomatik*

The `ju88-a4` was the heaviest twin-engine bomber stressed for steep dive bombing `[H]` (`L.Dv. T. 2150` / *Flughandbuch Ju 88 A-4*).

- **Dive angles:** Operational **`45°–70°`** (commonly `50°–60°`; airframe tested steeper during V-prototype trials, up to `80°–90°` reported on early variants) `[H]`.
- **Dive brakes (*Sturzflugbremsen*):** Perforated hydraulic slat brakes hinged beneath the outer wing spars (`~90°` into the airstream). Drag penalty holds typical steep-dive (`50°–60°`) brakes-out IAS around **`~450–550 km/h`** (`125–153 m/s`, climbing toward `~560–600 km/h` in steeper/higher-entry dives) `[H/E]`.
- **Dive speed limits:** Maximum permissible diving IAS **`600–675 km/h`** depending on altitude/variant (`L.Dv. T. 2150` cites `~670–675 km/h` structural/flutter ceiling — distinct from normal brakes-out `~450–550 km/h` operational aiming speed) `[H]`. This matches Iron Skies' `ju88-a4/aircraft.json` `vneIasMs = 186.1 m/s` (**`670.0 km/h`**) `[R]`.
- **Automatic pull-out (*Sturzflugautomatik* / *Abfangautomatik*):** Because steep pull-outs produced **`4.0–4.5 g`** `[H]` risking pilot grey-out/blackout, Junkers automated the recovery via the **elevator trim tabs** rather than hydraulic stick servos `[H]`.

**Deterministic C# State Machine — *Sturzflugautomatik* Sequence:**

| Phase | Trigger | Aircraft / Control Action | Flight-Model Effect (`[E]` parameters) |
| --- | --- | --- | --- |
| **1. `PreDiveSetup`** | Pilot dials contact altimeter (*Kontakthöhenmesser*) | Set release/recovery altitude `H_rel` (`450–1,000 m` AGL, typical `500–800 m`) `[H]`; retard throttles, close radiator gills, adjust prop pitch/supercharger `[H]`. | Stores `H_rel`, clears pull-out flag. |
| **2. `EngageDive`** | Pilot activates *Sturzflughebel* | Extend wing dive brakes (`~1.5–2.5 s` transit `[E]`); bias elevator trim slightly nose-down to ease push-over; lock stick limiter `[H]`. | Add `ΔCd0_brake ≈ +0.055–0.075` `[E]` (stabilizing `50°–60°` dive near `~450–550 km/h` IAS, well below `670 km/h` limit). |
| **3. `DiveTrack`** | Descending at `45°–70°` | Pilot tracks target via `Stuvi 5B` sight; contact altimeter monitors `h_baro - h_target`. | Audio warning horn/light triggers near `H_rel` (`+50 m` cue `[E]`). |
| **4. `ReleaseAndPullout`** | `h <= H_rel` OR pilot presses bomb release | Bomb shackles fire (`0.0–0.2 s` clearance); trim tabs snap to **nose-up pull-out deflection**; dive brakes retract simultaneously (or during pull-out) `[H]`. | Command controlled positive load factor capped at **`n_z = 4.0–4.5 g`** `[H]` (below `limitLoadPositiveG = 5.3 g` `[R]`). |
| **5. `Recovery`** | Pitch angle `θ >= +5°` OR pilot override | Pilot reclaims stick/trim, advances throttles, re-trims for climb/egress `[H]`. | Manual heavy stick force or disengage switch cancels automation instantly `[H]`. |

### 3.2 Fighter-Bomber Tactical Dives (`30°–60°`)

Single- and twin-engine fighter-bombers lacked dive-recovery automation (none in Iron Skies' fleet besides `ju88-a4` carry dive brakes for bombing; `ar234-b2` had a landing drag chute only `[H]`). Pilots relied on fixed/gyro reflector gunsights (mil depression ticks — see companion `bombsights-and-optics.md` research) and strict **entry/release/pull-out speed & altitude margins**.

**Typical operational envelope `[H/E]`:**
- **Entry altitude:** `6,000–12,000 ft` (`1,830–3,660 m`) AGL (below flak ceiling or diving out of escort cover).
- **Release altitude:** `1,500–3,500 ft` (`457–1,067 m`) AGL (`>= 1,000–1,500 ft` / `305–457 m` absolute floor for `500 lb` GP instant fuze frag safety `[H/E]`).
- **Release IAS:** `300–400 mph` (`480–645 km/h` / `134–179 m/s`) for prop fighters (`250–350 mph` for heavy `bf110-g4`), **`600–750 km/h` (`373–466 mph` / `167–208 m/s`)** for `me262-a1a` (careful: `criticalMachLimit = 0.84` `[R]` makes steep sustained dives hazardous due to Mach tuck).
- **Aim-off (in dive):** Gravity bends the trajectory below the sight line. Using a reflector sight angled forward along the aircraft longitudinal axis, the pilot aims slightly *over* the target (or places the target on a depressed mil tick) by roughly $\Delta\alpha_{\text{grav}} \approx \frac{g \cos\theta_d \cdot t_f}{2 V_{\text{rel}}}$ (plus aerodynamic trail and sight line offset from aircraft flight-path angle $\alpha_{\text{AoA}}$).

### 3.3 Dive Pull-Out Safety Clearance Table (`[E]`, Deterministic Formula)

Assuming `t_react = 1.0 s` between bomb release and peak pull-out load factor, followed by a circular recovery arc with effective mean excess load factor $n_{\text{eff}} = n_z - \tfrac{1}{2}(1 + \cos\theta_d)$:

$$R_{\text{arc}} = \frac{V^2}{g\,n_{\text{eff}}}, \qquad h_{\text{loss}} = V\,t_{\text{react}}\sin\theta_d + R_{\text{arc}}(1 - \cos\theta_d)$$

| Dive Angle $\theta_d$ | Release Speed (km/h / m/s) | $n_z = 3.5\,g$ | $n_z = 4.0\,g$ | $n_z = 4.5\,g$ | $n_z = 5.0\,g$ | $n_z = 6.0\,g$ | Recommended Min Release AGL (`500 lb` GP Inst.) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **15°** (glide) | 500 (138.9) | 63 m | 58 m | 55 m | 53 m | 49 m | `>= 300 m` (`1,000 ft`) — frag-limited |
| **15°** (glide) | 600 (166.7) | 81 m | 75 m | 71 m | 67 m | 62 m | `>= 300 m` (`1,000 ft`) — frag-limited |
| **20°** (glide) | 500 (138.9) | 94 m | 87 m | 81 m | 77 m | 71 m | `>= 300 m` (`1,000 ft`) — frag-limited |
| **20°** (glide) | 600 (166.7) | 125 m | 113 m | 105 m | 99 m | 91 m | `>= 300 m` (`1,000 ft`) — frag-limited |
| **30°** (shallow dive) | 500 (138.9) | 172 m | 155 m | 143 m | 134 m | 121 m | `>= 350 m` (`1,150 ft`) |
| **30°** (shallow dive) | 600 (166.7) | 231 m | 207 m | 190 m | 177 m | 158 m | `>= 400 m` (`1,300 ft`) |
| **45°** (tactical dive) | 500 (138.9) | 316 m | 281 m | 256 m | 237 m | 210 m | `>= 450 m` (`1,500 ft`) |
| **45°** (tactical dive) | 600 (166.7) | 431 m | 382 m | 345 m | 318 m | 279 m | `>= 550 m` (`1,800 ft`) |
| **60°** (steep dive) | 500 (138.9) | 478 m | 423 m | 383 m | 352 m | 308 m | `>= 600 m` (`2,000 ft`) |
| **60°** (steep dive) | 600 (166.7) | 659 m | 580 m | 522 m | 478 m | 414 m | `>= 750 m` (`2,450 ft`) |
| **70°** (`ju88-a4`) | 550 (152.8) | 697 m | 614 m | 553 m | 505 m | 437 m | `>= 700 m` (`2,300 ft`) for `4.0–4.5 g` auto |

> **Engineering insight:** For `15°–30°` runs, **own-bomb fragmentation clearance** (`300–450 m` AGL with instantaneous fuze) dominates over ground-impact pull-out loss (`50–230 m`). For `45°–70°` dives at `550–600 km/h`, **pull-out altitude loss** (`345–614 m` at `4.0–4.5 g`) dominates. Note `t_react = 1.0 s` assumes no compressibility tuck; add `+25–40%` margin for `me262-a1a` / high-Mach dives `[E]`.

---

## 4. Glide & Shallow-Dive Bombing (`10°–30°`)

Glide/shallow-dive runs traded a small accuracy penalty relative to `60°` diving for drastically lower structural G-loads, faster egress, shorter flak exposure, and safer pull-out in twins and jets lacking dive brakes.

| Aircraft | Historical Context & Sight | Typical Angle | Entry -> Release Alt (AGL) | Release Speed (IAS) | Key Operational Constraint |
| --- | --- | --- | --- | --- | --- |
| **`ar234-b2`** | Pinpoint bridge/depot strikes (`BZA 1` / `PV-1B` roof periscope; note `RF 2C` is rearward lookout only) `[H]` | `15°–30°` | `2,500–4,000 m` -> `800–1,500 m` `[E]` | `550–700 km/h` (`153–194 m/s`) | Gentle dive to avoid Mach tuck (`M_c = 0.82` `[R]`) & early Jumo 004 compressor surge/flameout `[H]`. |
| **`mosquito-fb6`** | Precision tactical / rail / radar / V-1 site strikes (`Mk II*` reflector sight `[R]`) | `15°–30°` | `1,500–3,000 m` -> `450–900 m` `[E]` | `280–360 mph` (`125–161 m/s`) | Open bay before entry; pair-release wing+bay to avoid asymmetry. |
| **`a20g`** | Glide/low-level gunship strafe-and-bomb (`6× .50` solid-nose suppression) | `10°–20°` | `600–1,500 m` -> `150–450 m` `[E]` | `220–280 mph` (`98–125 m/s`) | Must use `4–5 s` delay fuze below `~300 m` AGL. |
| **`b25j`** | Strafing/glide attack against airfields, bridges & shipping | `10°–20°` | `800–1,800 m` -> `200–500 m` `[E]` | `220–270 mph` (`98–121 m/s`) | No dive brakes; speed builds quickly above `20°`. |
| **`b26b`** | Medium/low tactical bridge & marshalling-yard runs | `10°–15°` | `1,200–2,400 m` -> `300–600 m` `[E]` | `230–285 mph` (`103–127 m/s`) | High wing loading; smooth recovery required (`+G = 4.0` `[R]`). |
| **`typhoon-1b` / `tempest-v`** | Rocket/bomb interdiction & armoured targets (`Mk II` / `G.G.S. Mk IID` sights `[R]`) | `20°–35°` | `1,500–3,000 m` -> `450–900 m` `[E]` | `300–400 mph` (`134–179 m/s`) | High-speed pull-out; heavy underwing drag reduces IAS by `~20–30 mph`. |
| **`p38j` / `bf110-g4`** | Twin-engine tactical glide-bombing | `20°–35°` | `1,500–3,000 m` -> `450–900 m` `[E]` | `260–360 mph` (`116–161 m/s`) | `p38j` compressibility risk above `M_c = 0.75` `[R]`. |

---

## 5. Low-Level, Masthead & Skip Bombing

### 5.1 Historical Doctrine (USAAF 5th AF & European Theatre)

- **USAAF 5th Air Force (Southwest Pacific, 1943–45):** Pioneered by Gen. George Kenney and Maj. William Benn against Japanese convoys (e.g., Battle of the Bismarck Sea) using **`b25j`** (strafer nose `5–8× .50`) and **`a20g`** (`6× .50` nose) `[H]`. Suppress deck flak with forward guns on the inbound leg, hug the waves at **`50–100 ft` (`15–30 m`, up to `250 ft` / `76 m` in masthead passes)** at **`200–250 mph` (`89–112 m/s`)**, release `~200–350 yd` (`180–320 m`) short of the target, skip the bomb across the water into the ship's thin waterline hull plating, and pull up cleanly over the mast `[H]`.
- **European Theatre (bridges, dams, barges, HQ buildings):** **`b26b`**, **`a20g`**, and **`mosquito-fb6`** executed tree-top/rooftop precision runs (e.g., Operation Jericho / Amiens Prison, coastal shipping strikes with **`uk-sap-500`** `[R]`). Note: British **"bouncing bomb" (*Upkeep*)** on dams is a separate back-spun cylindrical drum munition not in `stores.json`.

### 5.2 Water-Skip Hydrodynamic Physics & Deterministic C# Model

When a steel-cased GP/MC/SAP bomb strikes water at shallow grazing angle $\alpha = \arctan(|v_z| / v_h)$ (measured from the horizontal water surface; in **`StoreSystem.cs` flat-ENU world frame** `+X East, +Y North, +Z Up`, downward motion is **`v_z < 0`** — distinct from aircraft body frame `+X fwd, +Y right, +Z down` and Godot local frame `+X right, +Y up, -Z fwd` `[R]`):

- **Critical ricochet angle ($\alpha_{\text{crit}}$):** **`10°–15°`** depending on nose shape, L/D ratio, velocity, and wave state `[H/E]` (classical Birkhoff / Johnson–Reid hydrodynamic ricochet theory). For reliable gameplay & historical alignment, model **`α_crit = 12.0°`** nominal (`10°` in heavy sea chop, `13°–14°` for flat glassy water and high speed `[E]`). Above `α_crit`, hydrodynamic suction pulls the nose downward and the bomb plunges/sinks immediately (fuze delay still counts down underwater).
- **Optimal skip graze window:** **`1°–6°`** `[E]` yields predictable low bounces straight into hull plating. Note the table below: a purely **level** drop from `100 ft` (`30.5 m`) already hits at `12.5°`! Real pilots either flew **`50–75 ft` (`15–23 m`)** level OR pushed slightly down? Actually, at `50 ft` and `200 mph`, pure free-fall hits at **`11.0°`** — right inside `α_crit ≈ 12°`! Above `~100 ft`, **skipping is unreliable** unless dropping at higher speed (`> 250 mph`).
- **Minimum speed threshold:** **`180–280 mph` (`80–125 m/s`)** `[H/E]`. Below `~70 m/s` (`~155 mph`), hydrodynamic lift cannot overcome weight/cavity suction, causing sink-in even below `α_crit` `[E]`.
- **Per-bounce attenuation (deterministic model `[E]`):**
  Let pre-impact horizontal speed be $v_h$ and downward vertical speed be $v_z < 0$ (assuming flat sea or sea-normal $\hat{\mathbf{n}}$). On bounce $k \in \{1, 2, 3\}$ with $\alpha \le \alpha_{\text{crit}}$ and $v_h \ge v_{\min}$:
  - Horizontal retention: $v_h' = k_t\,v_h$, where **`k_t = 0.72–0.80`** (`~20–28%` horizontal speed / `~36–48%` kinetic energy lost to splash cavity per bounce) `[E]`.
  - Vertical restitution: $v_z' = -k_n\,v_z$, where **`k_n = 0.35–0.50`** `[E]` — capping bounce apex height at **`~1.5–6 m` (`5–20 ft`)** `[H/E]` so the bomb stays at waterline height.
  - **Max bounce count:** **`2–3` bounces** before speed falls below $v_{\min}$ or nose-down tumble pushes $\alpha_{\text{impact}} > \alpha_{\text{crit}}$ and the bomb sinks `[E]`.
  - **Fuze behavior on first water impact:** Pyrotechnic delay (`4–5 s` or `8–11 s`) **starts ticking on first hull/water impact deceleration** exceeding the inertia trigger threshold (or specifically on ship-hull contact for hardened tail fuzes, vs soft water skip — model inertia threshold `Δv >= 12 m/s` or `skip_arms_on_first_hit` flag `[E]`). **Mandatory:** any `<= 300 m` drop without a `4–11 s` tail delay risks destroying the bomber!

### 5.3 Mandatory Tail Delay Fuzes & Blast-Clearance Envelope

- **USAAF `4–5 s` delay:** Standard 5th AF skip-bombing setting — modified nose/tail fuzes (e.g., **AN-M103** with delay element / `T32E1`, **M106A1** / **M160–M162** tail fuzes with 4–5 s or pyrotechnic delay train) `[H]`.
- **USAAF `8–11 s` long delay:** Specialized masthead/low-level deep-clearance setting (`M106A1` / `M16` delay primer-detonator variants) `[H]`.
- **RAF `11 s` delay:** Fast low-level Mosquito / anti-shipping operations used **11-second** delay tail-pistol/detonator setups (e.g., colour-coded blue 11–15 s delay detonators paired with **Pistol No. 28/30/37** chemical/delay tail pistols) `[H]`.

**Low-level / skip-bombing kinematic & self-blast separation table (`an-m64-500`, `Cd_ref = 0.35` `[E]`):**

| Release Profile (`H` AGL, `V` TAS) | Drop Time `t_drop` | Ground Range to 1st Hit | Water Graze Angle $\alpha$ | Impact Speed | Bomber Separation @ `4.5 s` | Bomber Separation @ `11.0 s` | Skip Viable? (`α <= 12°`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `50 ft` (`15.2 m`), `200 mph` (`89.4 m/s`) | `1.76 s` | `156.7 m` | **`11.0°`** | `90.1 m/s` | **`402 m`** | **`983 m`** | **Yes (optimal)** |
| `75 ft` (`22.9 m`), `225 mph` (`100.6 m/s`) | `2.17 s` | `216.4 m` | **`12.0°`** | `101.4 m/s` | **`453 m`** | **`1,107 m`** | **Borderline (calm sea)** |
| `100 ft` (`30.5 m`), `250 mph` (`111.8 m/s`) | `2.50 s` | `276.9 m` | `12.5°` | `112.4 m/s` | **`503 m`** | **`1,230 m`** | **Risky — nose-down or sink** |
| `150 ft` (`45.7 m`), `280 mph` (`125.2 m/s`) | `3.07 s` | `379.1 m` | `13.7°` | `125.6 m/s` | **`563 m`** | **`1,377 m`** | **No — plunges** |
| `200 ft` (`61.0 m`), `250 mph` (`111.8 m/s`) | `3.54 s` | `390.8 m` | `17.5°` | `114.1 m/s` | `503 m` | `1,230 m` | **No — direct masthead only** |
| `300 ft` (`91.4 m`), `250 mph` (`111.8 m/s`) | `4.34 s` | `477.6 m` | `21.2°` | `116.0 m/s` | `503 m` | `1,230 m` | **No — low-level delay drop** |

> **Self-damage safety envelope `[H/E]`:** For a `500 lb` GP bomb (`an-m64-500`), game `damageRadiusM` is `15 m` (Hopkinson–Cranz crater/heavy blast `[R]`), whereas **real lethal/airframe-damaging steel casing fragmentation** carries **`~150–300 m`** (much wider for `uk-hc-4000` / `1,000 lb` / `2,000 lb`). At `200–250 mph` with a **`4.5 s` delay**, the bomber clears **`402–503 m`** horizontally *plus* pull-up climb (`>= 30–60 m` AGL above ship masts) — safely outside the frag cone. With `0.0–0.12 s` instant/SAP delay at `50 ft`, the bomber is directly over the blast (`~0–15 m`) and suffers severe frag/shock damage.

---

## 6. Aerodynamic Free-Fall Ballistics (Deterministic C# Specification)

### 6.1 Equations of Motion & Exact Wind-Drift Identity

Iron Skies already runs a deterministic `Isa.Sample(altitudeMeters)` table (`0–20,000 m`, `g = 9.80665 m/s²`, `ρ0 = 1.225 kg/m³`, `L = -0.0065 K/m` up to `11,000 m`, isothermal `216.65 K` above `[R]`). Note the **coordinate-frame contract** `[R]`: `StoreSystem.Step` integrates projectiles in **flat-ENU world coordinates** (`+X East, +Y North, +Z Up`, so gravity acts along `-Z` and `position.Z` is altitude), distinct from aircraft body frame (`+X fwd, +Y right, +Z down`) and Godot local frame (`+X right, +Y up, -Z fwd`); when `ICombatFrame` is supplied, `ToWorldPoint`/`ToWorldVector` maps into round-earth coordinates. To make `StoreSystem.Step` physically complete while remaining zero-allocation, `double`-only, and `DeterministicMath`-only:

$$\mathbf{v}_{\text{rel}} = \mathbf{v} - \mathbf{v}_{\text{wind}}(z), \qquad \mathbf{a}_d = -\frac{1}{2}\,\rho(z)\,\frac{C_d(M)\,A_{\text{ref}}}{m}\,\|\mathbf{v}_{\text{rel}}\|\,\mathbf{v}_{\text{rel}}, \qquad \mathbf{a} = \mathbf{g} + \mathbf{a}_d$$

- **Ballistic coefficient (SI drag-area inverse):** $BC = \dfrac{m}{C_d\,A_{\text{ref}}}$ ($\text{kg/m}^2$). Higher $BC$ $\Rightarrow$ steeper impact, higher terminal velocity, smaller trail.
- **Sea-level incompressible terminal velocity:** $V_{t,\text{SL}} = \sqrt{\dfrac{2\,m\,g}{\rho_0\,C_d\,A_{\text{ref}}}} = \sqrt{\dfrac{2\,g\,BC}{\rho_0}}$.
- **Compressibility caveat (`Cd(M)`):** Above $M \approx 0.78\text{–}0.85$, wave drag rises sharply (`2–3×` subsonic `Cd`). Incompressible math predicts `Tallboy` `Vt_SL = 896 m/s`, whereas **real `Tallboy` (12,000 lb)** capped out around **`~355–370 m/s` (`~1,165–1,210 ft/s`, `M ≈ 1.05`)** `[H]`. Add a simple deterministic Mach-rise multiplier when implementing deep-penetration stores:
  - $M \le 0.78$: $k_M = 1.0$
  - $0.78 < M \le 1.05$: $k_M = 1.0 + 4.5\,(M - 0.78)^{1.5}$ `[E]`
  - $M > 1.05$: $k_M \approx 1.63$ (plateau or gentle decline `[E]`)
- **Exact uniform-wind vector identity (verified numerically to `0.0000 m`):** If an aircraft flies in uniform wind $\mathbf{W}$ with release velocity $\mathbf{v}_0 = \mathbf{V}_{\text{TAS}} + \mathbf{W}$, the bomb enters the air mass with zero crosswind slip ($\mathbf{v}_{\text{rel},0} = \mathbf{V}_{\text{TAS}}$) and therefore **drifts identically with the air mass**:
  $$\mathbf{p}_{\text{imp}} = \mathbf{p}_0 + \mathbf{W}\,t_f + \hat{\mathbf{u}}_{\text{TAS}}\bigl(V_{\text{TAS}}\,t_f - T\bigr)$$
  *(Contrast: if an aircraft is held on a fixed ground track at constant `V_g = 100 m/s` in a `20 m/s` crosswind/headwind, `v_rel,0` is non-zero — e.g., crabbed with zero ground cross-drift — and air drag pushes the bomb downwind proportional to drag: at `H = 6,096 m`, `20 m/s` wind shifts it by `260.9 m` for `an-m64-500` at `Cd = 0.70` vs `98.8 m` at `Cd = 0.25` vs `18.4 m` for `Tallboy` at `Cd = 0.15`, compared with `712–815 m` vacuum carry `W·t_f`.)*

**Deterministic zero-alloc C# step (`StoreSystem.Step`, semi-implicit Euler matching repo convention):**

```csharp
// v_rel uses wind sampled at store altitude (double, DeterministicMath only)
Vec3 vRel = store.Velocity - windAtAltitude;
double speedRel = vRel.Length;
if (speedRel > 0.1)
{
    AtmosphereSample atm = Isa.Sample(DeterministicMath.Max(altitude, 0.0));
    double mach = speedRel / atm.SpeedOfSoundMs;
    double cd = store.Store.CdFreeFall * MachDragMultiplier(mach); // 1.0 below M 0.78
    double dragCoeff = 0.5 * atm.DensityKgM3 * speedRel * cd * store.Store.ReferenceAreaM2 / currentMass;
    // Clamp factor avoids velocity reversal on extreme dt
    double dvScale = DeterministicMath.Min(1.0, dragCoeff * dt);
    store.Velocity -= vRel * dvScale;
}
store.Position += store.Velocity * dt;
```

### 6.2 Ballistic Comparison: Current `stores.json` vs Real-World Axial Estimates

Computed by exact `dt = 1/240 s` ISA integration matching [`Isa.cs`](../../../src/IronSkies.FlightModel/Atmosphere/Isa.cs) at **`H = 6,096 m` (`20,000 ft`), `V_TAS = 100 m/s` (`223.7 mph`), zero wind**. Vacuum reference time of fall: **`t_vac = 35.26 s`**. Trail angle uses $\tau_{\text{mil}} = 1000\,\arctan(T/H)$.

| Store ID | Mass (kg) | Ref Area `A` (m²) | `Cd` Cur `[R]` | `BC` Cur (kg/m²) | `Vt_SL` Cur (m/s) | `t_fall` Cur (s) | Trail Cur (m / mil) | `Cd` Ref `[E]` | `BC` Ref (kg/m²) | `Vt_SL` Ref (m/s) | `t_fall` Ref (s) | Trail Ref (m / mil) | `V_imp` Ref (m/s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sc-50` | 50.0 | 0.0314 | 0.70 | 2,275 | 190.8 | 43.12 | 1,577.9 / 253.3 | 0.32 | 4,976 | 282.3 | 38.86 | 755.6 / 123.3 | 262.9 |
| `uk-mc-250` | 111.0 | 0.0536 | 0.70 | 2,958 | 217.6 | 41.32 | 1,238.4 / 200.4 | 0.38 | 5,450 | 295.4 | 38.55 | 692.2 / 113.1 | 269.3 |
| `an-m57-250` | 118.0 | 0.0603 | 0.70 | 2,796 | 211.6 | 41.67 | 1,305.4 / 211.0 | 0.36 | 5,436 | 295.0 | 38.56 | 693.9 / 113.3 | 269.1 |
| `an-m64-500` | 227.0 | 0.0995 | 0.70 | 3,259 | 228.4 | 40.76 | 1,130.8 / 183.4 | 0.35 | 6,518 | 323.1 | 38.01 | 581.8 / 95.2 | 281.1 |
| `uk-mc-500` | 227.0 | 0.0995 | 0.70 | 3,259 | 228.4 | 40.76 | 1,130.8 / 183.4 | 0.38 | 6,004 | 310.0 | 38.25 | 630.2 / 103.0 | 275.8 |
| `uk-sap-500` | 227.0 | 0.0731 | 0.65 | 4,777 | 276.6 | 39.01 | 785.9 / 128.2 | 0.25 | 12,421 | 446.0 | 36.70 | 309.2 / 50.7 | 314.2 |
| `an-m65-1000` | 454.0 | 0.1219 | 0.70 | 5,321 | 291.9 | 38.63 | 708.4 / 115.7 | 0.35 | 10,641 | 412.8 | 36.94 | 360.1 / 59.0 | 307.6 |
| `sc-250` | 250.0 | 0.1064 | 0.70 | 3,357 | 231.8 | 40.60 | 1,100.0 / 178.5 | 0.32 | 7,343 | 342.9 | 37.70 | 518.1 / 84.8 | 288.3 |
| `uk-mc-1000` | 454.0 | 0.1219 | 0.70 | 5,321 | 291.9 | 38.63 | 708.4 / 115.7 | 0.38 | 9,801 | 396.1 | 37.08 | 390.3 / 63.9 | 303.7 |
| `sc-500` | 500.0 | 0.1735 | 0.70 | 4,117 | 256.7 | 39.62 | 906.4 / 147.6 | 0.30 | 9,606 | 392.2 | 37.12 | 398.1 / 65.2 | 302.8 |
| `an-m66-2000` | 930.0 | 0.2753 | 0.70 | 4,826 | 278.0 | 38.98 | 778.3 / 127.0 | 0.34 | 9,936 | 398.8 | 37.06 | 385.1 / 63.1 | 304.4 |
| `sc-1000` | 1,002.0 | 0.3360 | 0.70 | 4,260 | 261.2 | 39.47 | 877.0 / 142.9 | 0.30 | 9,940 | 398.9 | 37.06 | 385.0 / 63.1 | 304.4 |
| `uk-hc-4000` ("Cookie") | 1,814.0 | 0.6940 | 0.75 | 3,485 | 236.2 | 40.40 | 1,061.7 / 172.4 | 1.35 | 1,936 | 176.1 | 44.46 | 1,824.5 / 290.8 | 184.6 |
| `uk-sbc-4lb` (container) | 181.0 | 0.1018 | 0.72 | 2,469 | 198.8 | 42.50 | 1,463.8 / 235.7 | 1.10 | 1,616 | 160.9 | 46.23 | 2,138.7 / 337.4 | 169.2 |
| `an-m76-500-inc` | 215.0 | 0.0995 | 0.70 | 3,087 | 222.3 | 41.07 | 1,190.2 / 192.8 | 0.42 | 5,145 | 287.0 | 38.74 | 731.6 / 119.4 | 265.3 |
| *`Tallboy` 12,000 lb (ref, not in repo)* | 5,443.0 | 0.7238 | n/a | n/a | n/a | n/a | n/a | 0.15 | 50,134 | 895.9\* | 35.62\* | 77.4 / 12.7\* | 347.6\* |

*\*Incompressible `Tallboy` calculation; actual transonic/supersonic drag caps sea-level impact near **`~355–370 m/s` (`M ≈ 1.05`)** `[H]`. `uk-hc-4000` at `Cd_ref = 1.35` gives `176.1 m/s` (`394 mph`), matching published Cookie terminal velocity **`~380–390 mph`** `[H]`. Note `an-m64-500` sensitivity: `Cd = 0.30` $\to$ `81.9 mil`, `0.35` $\to$ `95.2 mil`, `0.40` $\to$ `108.2 mil`, whereas current `0.70` gives **`183.4 mil`**.*

> **Key takeaway for `stores.json`:** Current `CdFreeFall = 0.70` is roughly **2× too high** for fin-stabilized nose-first GP/MC/SC bombs (realistic `0.25–0.42` `[E]`) and **~1.8× too low** for the bluff cylindrical `uk-hc-4000` Cookie (`~1.30–1.45` `[E]`) and blunt `uk-sbc-4lb` container (`~1.10` `[E]`). Note that **attached drag (`cdAttached = 0.28–0.35`) is separate** and already reasonable for external stations.

---

## 7. Fuze Arming, Bomb-Bay Aerodynamics & Release Mechanics

### 7.1 Arming Vanes, Electrical Charging & Selectable Fuze Modes

Real WW2 bombs landed as **inert kinetic duds** if dropped below minimum arming distance/time (preventing mid-bay or aircraft-adjacent detonation).

| Nation & Fuze | Location / Type | Arming Mechanism | Revolutions / Charge `[H]` | Min Air Travel / Time `[H/E]` | Delay Options `[H]` |
| --- | --- | --- | --- | --- | --- |
| **US `AN-M103` / `M103A1`** | Nose mechanical impact (GP) | Spinning wind vane + gear train | `~525 rev` (delay) / `~850 rev` (inst) | **`500–1,000+ ft`** (`152–305 m`, `~2–4 s`) | Instant (`0 s`), `0.08–0.10 s` (short), `4–5 s` (modified/T32E1) |
| **US `M112`–`M114`** | Tail mechanical impact (low-level) | Direct-drive vane (no reduction gear) | **`18–21 rev`** | **`~100 ft`** (`30 m`, `~0.3–0.6 s`) | `0.01–0.10 s`, `4–5 s` (prohibited on carriers due to hazard) |
| **US `M160`–`M162`** | Tail mechanical impact (heavy/medium) | Fine-thread slow-arming vane | Higher than M112 `[H]` | **`~400–800 ft`** `[E]` (prevents bay bumps) | `0.01–0.15 s` (short), `4–5 s` / `8–11 s` (delay primer variants) |
| **RAF `Pistol No. 27` / `No. 30`** | Nose (`27`) / Tail (`30`) mechanical | 5-vane cap unthreads & sheds | **`~7 rev`** | Very short (`~50–150 ft` `[E]`) | Instant (`No. 27`), `0.025–0.12 s` SAP (`No. 30` + delay det.) |
| **RAF `Pistol No. 37`** | Tail chemical long-delay (AP/low-level) | Acetone dissolves celluloid discs | Chemical + vane release | `~1–2 s` air safety `[E]` | **`11 s`** (`11–15 s` blue det., Mosquito low-level) up to hours |
| **Luftwaffe `El.AZ 25 / 38 / 55`** | Side-pocket electrical impact (`SC`/`SD`) | **No vane** — capacitor leak charge from `ZSK 244` rack pulse | Electrical RC time constant | **`~0.1–2.0 s`** selectable via `ZSK 244` (`o.V.`/`m.V.`/`Vz`) `[H/E]` | `o.V.` (instant), `m.V.` (`~0.08 s` short delay `[E]`), `Vz` (long delay) |

**Recommended selectable fuze presets for Iron Skies (`FuzePreset` enum `[E]`):**

| Preset | Delay (s) | Min Arm Distance / Time | Intended Bombing Profile |
| --- | ---: | --- | --- |
| `Safe` (or unfuzed jettison) | Dud | Never arms | Emergency jettison over friendly territory |
| `Instant` (`o.V.`) | `0.00` | `150 m` (heavy/med GP) / `30 m` (low-level vane) | High-altitude level, steep dive (`>= 450 m` AGL) |
| `ShortDelay` (`m.V.` / SAP) | `0.08–0.15` (default `0.12` matching `uk-sap-500` `[R]`) | `100–150 m` | Masonry/bridge/bunker/deck penetration |
| `LowLevelDelay` | `4.5` (range `4.0–5.0`) | `30–60 m` (`M112`/elec) | `50–300 m` AGL strafing, masthead & skip attacks |
| `SkipLongDelay` | `11.0` (range `8.0–11.0`) | `30–60 m` | Fast Mosquito / anti-shipping / deep-clearance low-level |

### 7.2 Open Bomb-Bay Door Drag Penalty, Transit Times & Interlocks

All **11 internal-bay aircraft** in Iron Skies (`aircraft.json` `S`, `cd0` verified `[R]`). Historical transit times and heavy-bomber speed loss (`10–25 mph` `[H]`) are anchored from flight-test summaries; individual `CdA_bay` values are engineering estimates `[E]` assuming parasitic drag accounts for `~70%` of total cruise drag ($V_2/V_1 \approx [C_d/(C_d+\Delta C_{d0})]^{1/3}$).

| Aircraft ID | Door Style | `BombBayVisual` `[R]` | `S` (m²) `[R]` | `cd0` `[R]` | Est. `CdA_bay` (m²) `[E]` | Est. `ΔCd0` `[E]` | `%` of `cd0` | Est. `ΔV` Loss (mph / km/h) | Transit Time (s) `[H/E]` | Pitch / Trim Effect `[E]` |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| **`b17g`** | Clamshell (electric) | Yes | 131.90 | 0.0230 | 1.45 | `0.0110` | +48% | `18.5 / 29.7` | `8–12 s` `[H]` | Mild nose-down + aft buffet |
| **`b24j`** | Roll-up slat (electric) | Yes | 97.36 | 0.0325 | **0.75** | **`0.0077`** | +24% | **`10.3 / 16.5`** | `8–12 s` `[H]` | Minimal (tracks inside hull) |
| **`lancaster-b1`** | Clamshell (pneu./hyd., 33 ft) | Yes | 120.50 | 0.0180 | 1.55 | `0.0129` | +71% | `25.2 / 40.5` | `5–10 s` `[H]` | Noticeable nose-down + drag |
| **`halifax-b3`** | Clamshell (hydraulic, 22 ft) | Yes | 118.45 | 0.0295 | 1.40 | `0.0118` | +40% | `15.4 / 24.8` | `5–10 s` `[H]` | Mild nose-down + rumble |
| **`b25j`** | Clamshell (hydraulic) | Missing | 56.70 | 0.0324 | 0.65 | `0.0115` | +35% | `15.6 / 25.1` | `4–7 s` `[E]` | Mild nose-down |
| **`b26b`** | Clamshell (hydraulic) | Missing | 61.10 | 0.0270 | 0.75 | `0.0123` | +45% | `20.7 / 33.3` | `4–7 s` `[E]` | Mild nose-down |
| **`a20g`** | Clamshell (hydraulic) | Missing | 43.18 | 0.0230 | 0.55 | `0.0127` | +55% | `25.5 / 41.0` | `3–5 s` `[E]` | Slight nose-down |
| **`he111-h16`** | Twin belly doors (ESAC) | Missing | 87.60 | 0.0170 | 0.85 | `0.0097` | +57% | `20.9 / 33.6` | `4–6 s` `[E]` | Mild nose-down + buffet |
| **`ju88-a4`** | Twin clamshell (small bay) | Missing | 54.70 | 0.0270 | 0.60 | `0.0110` | +41% | `17.0 / 27.4` | `3–5 s` `[E]` | Slight nose-down |
| **`mosquito-fb6`** | Hydraulic split bay doors | Missing | 42.18 | 0.0205 | 0.35 | `0.0083` | +40% | `23.2 / 37.3` | `2–4 s` `[E]` | Slight pitch-down at high IAS |
| **`ju52-3m`** | Belly trap doors (aux) | Missing | 110.50 | 0.0416 | 0.45 | `0.0041` | +10% | `3.2 / 5.1` | `3–5 s` `[E]` | Negligible at `~65 m/s` |

> **Door release interlock rule:** For any station with `station.Internal == true`, block normal `Release` pulses until `bombBayOpenFraction >= 0.90` `[E]` (aligned with `bombsights-and-optics.md`). (External wing/fuselage racks such as `ju88-a4` wing racks, `mosquito-fb6` wings, and `he111-h16` `PVC 1006` / `ETC 2000` release independently of bay doors. Emergency salvo/jettison in real bombers could mechanically punch through light wooden/pin doors or auto-open first — document choice in Spec 0061.)

### 7.3 Intervalometer Stick Spacing (`d = V_g · Δt`)

- **USAAF `B-2 / B-2A / B-3A` Intervalometer:** Electromechanical timer coupled to the Norden sight `[H]`. Bombardier sets **desired ground spacing in feet** (`~50–250+ ft` dial), **groundspeed** (mph), and **bomb quantity**; unit computes $\Delta t = d / V_g$ and fires alternating port/starboard & fore/aft shackles via station distributor `[H]`.
- **RAF `Type 5D/656` Selector + `Type VII` (`5D/1065`) Distributor:** 16-station toggle panel (`SAFE` / `SINGLE & SALVO` / `DISTRIBUTOR` / `CONTAINER`) paired with an electromechanical timer distributor controlling stick cadence `[H]`. Released centerline `Cookie` first, then alternated wing/bay cells over `5–10 s`.
- **Luftwaffe *Reihenabwurf* (`RAB 14` / `ZSK 244` / `ESAC`):** Automated series-drop timer (`RAB 14` on `ju88-a4`, `he111-h16`) and cockpit switchbox **`ZSK 244`** (`Fl. 50869`, fighter-bombers) sequencing electrical arming + release pulses to racks (`ETC 500/501/503/504`, vertical `ESAC 250`) `[H]`.

**Ground stick spacing table (`d = V_g · Δt`):**

| Group / Typical Groundspeed $V_g$ | $\Delta t = 0.20\text{ s}$ | $\Delta t = 0.35\text{ s}$ | $\Delta t = 0.40\text{ s}$ | $\Delta t = 0.50\text{ s}$ | $\Delta t = 0.65\text{ s}$ | $\Delta t = 0.80\text{ s}$ | Current `loadouts.json` Default `[R]` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| **USAAF `b17g` / `b24j`** (`180 mph` / `80.5 m/s` GS) | — | — | `32.2 m` (`106 ft`) | `40.2 m` (`132 ft`) | `52.3 m` (`172 ft`) | `64.4 m` (`211 ft`) | `Train`, `dt = 0.40–0.80 s` (`0.50 s` on `12×500`) |
| **RAF `lancaster-b1` / `halifax-b3`** (`200 mph` / `89.4 m/s` GS) | — | — | `35.8 m` (`117 ft`) | `44.7 m` (`147 ft`) | `58.1 m` (`191 ft`) | — | `Train`, `dt = 0.40–0.65 s` (`0.55 s` Cookie+12) |
| **Luftwaffe `he111-h16` / `ju88-a4`** (`210 mph` / `93.9 m/s` GS) | `18.8 m` (`62 ft`) | `32.9 m` (`108 ft`) | — | `46.9 m` (`154 ft`) | `61.0 m` (`200 ft`) | `75.1 m` (`246 ft`) | Currently `salvo`/`pairs` — candidate for `Train`! |

---

## 8. Complete 27-Aircraft Bombing-Methods Matrix

All 27 directories under `game/assets/aircraft/` (excluding `damage/`). Current `loadouts.json` modes/intervals verified `[R]`; historical approach parameters combine `[H]` handbook envelopes and `[E]` defaults where manuals vary by sub-variant.

| # | Aircraft ID | Primary Method | Secondary Method(s) | Typical Release Speed (IAS/TAS km/h / mph) | Typical Release Alt (m / ft AGL) | Dive Angle | Dive Brakes | Recommended Fuze Presets | Bay Transit (s) / `ΔCd0` Est. | Intervalometer / Release (Hist. vs Repo `[R]`) |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | **`b17g`** | High-alt level (combat box, drop-on-lead) | Individual Norden run | `340–410 TAS` / `210–255` | `6,400–8,230` / `21k–27k` | `0°` | None | `Instant` (opt. `0.08–0.15 s` pen.) | `8–12 s` / `0.0110` | `B-2/B-3A` `Train` `0.40–0.80 s` (repo: `Train 0.4–0.8 s`) |
| 2 | **`b24j`** | High-alt level (combat box, drop-on-lead) | Low-alt oil/special (rare) | `355–425 TAS` / `220–265` | `6,100–7,900` / `20k–26k` | `0°` | None | `Instant` (opt. `0.08–0.15 s`) | `8–12 s` / `0.0077` | `B-2/B-3A` `Train` `0.42–0.80 s` (repo: `Train 0.42–0.8 s`) |
| 3 | **`lancaster-b1`** | Night/precision stream level (Mk XIV / TI) | High-alt SABS (`Tallboy`, n/a yet) | `320–395 TAS` / `200–245` | `5,490–6,400` / `18k–21k` | `0°` | None | `Instant` (Cookie/MC), `ShortDelay` (AP) | `5–10 s` / `0.0129` | `5D/656 + Type VII` `Train` `0.40–0.60 s` (repo: `Train 0.4–0.6 s`) |
| 4 | **`halifax-b3`** | Night stream level (Mk XIV / TI) | Tactical daylight level | `320–375 TAS` / `200–233` | `4,270–5,800` / `14k–19k` | `0°` | None | `Instant` (Cookie/MC) | `5–10 s` / `0.0118` | `5D/656 + Type VII` `Train` `0.50–0.65 s` (repo: `Train 0.5–0.65 s`) |
| 5 | **`b25j`** | Low-level / skip & masthead (5th AF) | Medium level (Norden), glide `10°–20°` | `320–400 TAS` / `200–250` (skip); `360–420` (med) | `15–75` / `50–250` (skip); `2.4k–4.6k` (med) | `0°` (`10°–20°` glide) | None | **`4.5 s` skip**; `Instant` (med) | `4–7 s` / `0.0115` | `B-2/B-3A` `Train 0.25–0.50 s` / `Salvo` (repo: `Salvo`) |
| 6 | **`b26b`** | Medium level (formation Norden) | Low-level/glide `10°–15°`, rare skip | `370–445 TAS` / `230–275` | `2,740–4,270` / `9k–14k` (med); `30–90` (low) | `0°` (`10°–15°` glide) | None | `Instant` (med); `4.5 s` (low) | `4–7 s` / `0.0123` | `B-2/B-3A` `Train 0.25–0.50 s` (repo: `Salvo`) |
| 7 | **`he111-h16`** | Medium/high level (`Lotfe 7` + `K 4ü` / `LKu 4`) | Low-level torpedo/anti-ship (ext. `PVC 1006` / `ETC 2000`) | `280–340 TAS` / `174–211` | `4,000–6,000` / `13k–19.7k` | `0°` | None | `o.V.` (`Instant`), `m.V.` (`0.08 s`) | `4–6 s` / `0.0097` | `RAB 14` `Train 0.25–0.50 s` (repo: `Salvo`/`Pairs`/`Single`) |
| 8 | **`ju88-a4`** | **Steep dive (`Sturzflugautomatik`)** | Medium level (`Lotfe 7D`), glide `20°–35°` | `450–550 IAS` (brakes-out; lim `670`); `350–420 TAS` (lvl) | `450–1,000` / `1.5k–3.3k` (dive); `3k–6k` (lvl) | **`45°–70°`** | **Yes (wing slat)** | `o.V.` (`Instant`), `m.V.` (`0.08 s`), `Vz` (low) | `3–5 s` / `0.0110` | `RAB 14` / `Pairs` (repo: `Salvo`/`Pairs`) |
| 9 | **`a20g`** | Low-level / skip & masthead (**solid-nose 6-gun gunship**, vs glass-nose J/K) | Shallow glide `10°–20°`, rare level | `355–450 TAS` / `220–280` | `15–90` / `50–300` (low); `150–450` (glide) | `0°–20°` | None | **`4.5 s` skip/low**; `Instant` (glide) | `3–5 s` / `0.0127` | `Salvo` / `Train 0.20–0.40 s` (repo: `Salvo`) |
| 10 | **`mosquito-fb6`** | Low-level precision / rooftop / anti-ship (**solid-nose FB Mk VI**, vs glazed B IV/XVI) | Shallow glide `15°–30°` (`Mk II*` sight) | `400–580 IAS` / `250–360` | `15–90` / `50–300` (low); `450–900` (glide) | `0°–30°` | None | **`11.0 s` low-level**; `0.12 s` `uk-sap-500` | `2–4 s` / `0.0083` | `Pairs` (bay + wing) / `Salvo` (repo: `Pairs`) |
| 11 | **`ar234-b2`** | High-speed level (`Lotfe 7K` + Patin) | Shallow dive `15°–30°` (`BZA 1` / `PV-1B`; `RF 2C` = rear lookout only) | `660–740 TAS` (lvl); `550–700 IAS` (glide) | `6,000–10,000` (lvl); `800–1,500` (glide) | `0°` / `15°–30°` | None (drag chute land only) | `o.V.` (`Instant`), `m.V.` (`0.08 s`) | External only (`ETC 504`) | `Single`/`Pairs`/`Salvo` (repo: matches) |
| 12 | **`ju52-3m`** | Auxiliary low/med level (`g4e`/`g7e` legacy) | Supply drop (primary role) | `210–240 TAS` / `130–149` | `1,500–3,000` / `4.9k–9.8k` | `0°` | None | `o.V.` (`Instant`) | `3–5 s` / `0.0041` | `RAB` `Train 0.30–0.50 s` (repo: `Salvo`) |
| 13 | **`p47d-25`** | Tactical dive bombing | Glide `15°–30°`, low-level delay | `480–645 IAS` / `300–400` | `450–900` / `1.5k–3k` | `30°–55°` | None | `Instant`, `ShortDelay`, `4.5 s` (low) | External only | `Pairs` wings + `Single` CL (repo: `Pairs`/`Single`) |
| 14 | **`p51d-25`** | Tactical dive bombing | Glide `20°–35°`, low-level | `480–645 IAS` / `300–400` | `450–900` / `1.5k–3k` | `30°–50°` | None | `Instant`, `ShortDelay`, `4.5 s` (low) | External only | `Pairs` (repo: `Pairs`) |
| 15 | **`p38j`** | Tactical dive / glide bombing | High-alt `Droopsnoot` lead (variant n/a) | `450–600 IAS` / `280–373` | `450–900` / `1.5k–3k` | `20°–45°` | None (compressibility note) | `Instant`, `ShortDelay`, `4.5 s` (low) | External only | `Pairs` (repo: `Pairs`) |
| 16 | **`typhoon-1b`** | Tactical dive / glide bombing ("Bomphoon") | Low-level rocket/bomb interdiction | `480–645 IAS` / `300–400` | `450–900` / `1.5k–3k` | `25°–50°` | None | `Instant`, `ShortDelay`, `11.0 s` (low) | External only | `Pairs` (repo: `Pairs`) |
| 17 | **`tempest-v`** | Tactical dive / glide bombing | Low-level armed recce | `500–650 IAS` / `310–405` | `450–900` / `1.5k–3k` | `25°–50°` | None | `Instant`, `ShortDelay`, `11.0 s` (low) | External only | `Pairs` (repo: `Pairs`) |
| 18 | **`spitfire-mk9`** | Tactical dive bombing (late-war Jabo) | Low-level pinpoint | `480–610 IAS` / `300–380` | `450–900` / `1.5k–3k` | `30°–55°` | None | `Instant`, `ShortDelay` | External only | `Single` CL / `Pairs` wings (repo: `Single`/`Pairs`) |
| 19 | **`spitfire-mk14`** | Tactical dive bombing | Glide `20°–35°` | `500–645 IAS` / `310–400` | `450–900` / `1.5k–3k` | `30°–55°` | None | `Instant`, `ShortDelay` | External only | `Single` CL / `Pairs` wings (repo: `Single`/`Pairs`) |
| 20 | **`bf109-g6`** | Jabo shallow/medium dive bombing | Low-level fast pass | `480–610 IAS` / `300–380` | `450–900` / `1.5k–3k` | `30°–50°` | None | `o.V.` (`Instant`), `m.V.` (`0.08 s`), `Vz` | External only (`ETC 500`) | `ZSK 244` `Single` / `Salvo` (`4×SC 50`) (repo bomb loadouts only; `2xwgr21` is `Pairs`) |
| 21 | **`bf109-k4`** | Jabo shallow/medium dive bombing | Low-level fast pass | `500–640 IAS` / `310–398` | `450–900` / `1.5k–3k` | `30°–50°` | None | `o.V.`, `m.V.` (`0.08 s`), `Vz` | External only (`ETC 500`) | `ZSK 244` `Single` (repo: `Single`) |
| 22 | **`bf110-g4`** | Glide / medium dive (Jabo) | Low-level fast pass | `400–540 IAS` / `250–335` | `450–1,000` / `1.5k–3.3k` | `20°–45°` | None | `o.V.`, `m.V.` (`0.08 s`), `Vz` | External only (`ETC 500`) | `ZSK 244` `Pairs` (repo: `Pairs`) |
| 23 | **`fw190-a8`** | Jabo dive / low-level (*Sturmbock*/`F-8` lineage) | Fast tree-top egress | `520–680 IAS` / `323–423` | `350–900` / `1.1k–3k` | `30°–60°` | None | `o.V.`, `m.V.` (`0.08 s`), `Vz` (low) | External only (`ETC 501`) | `ZSK 244` `Single` (repo bomb loadouts only; `2xwgr21` is `Pairs`) |
| 24 | **`fw190-d9`** | Jabo dive / low-level | Armed recce | `540–700 IAS` / `336–435` | `400–900` / `1.3k–3k` | `30°–55°` | None | `o.V.`, `m.V.`, `Vz` (low) | External only (`ETC 503`) | `ZSK 244` `Single` (repo: `Single`) |
| 25 | **`me262-a1a`** | High-speed shallow dive (*Sturmvogel* fit) | High-speed low-level (`B-2`/`A-2a`) | `600–750 IAS` / `373–466` | `600–1,200` / `2k–3.9k` | `15°–35°` | None (`M_c = 0.84`) | `o.V.` / `m.V.` (`0.08 s`) / `Vz` (low) | External only (nose racks) | `ZSK 244` `Pairs` (repo bomb loadouts only; `24xr4m` is `Salvo`) |
| 26 | **`c47`** | *Unarmed transport* | — | — | — | — | None | — | No `loadouts.json` `[R]` | Unarmed baseline |
| 27 | **`p47b`** | *Unarmed early fighter* | — | — | — | — | None | — | No `loadouts.json` `[R]` | Unarmed baseline |

---

## 9. Open Engineering Questions for Spec 0061 Implementation

1. **`CdFreeFall` recalibration vs regression goldens:** Changing GP/MC/SC `CdFreeFall` from `0.70` to `0.30–0.42` and `uk-hc-4000` from `0.75` to `~1.35` halves GP trail (`1,131 m` $\to$ `582 m` at 20,000 ft) and nearly doubles Cookie trail (`1,062 m` $\to$ `1,825 m`). Any bombsight validation test must pin expected drop tables to the chosen `CdFreeFall` + Mach multiplier.
2. **`stores.json` `explosiveMassKg` discrepancy (`an-m64-500` / `an-m65-1000`):** Confirm whether Spec 0061 leaves filler masses untouched (preserving Spec 0057 damage goldens) or recalibrates to TM 9-1980 (`~120 kg` / `~245 kg`).
3. **Wind integration source:** Confirm whether `StoreSystem.Step` receives an `IWindField` / altitude-varying wind callback (`v_wind(z)`) or constant weather wind from `WorldSurfaceWeatherModel` / `Atmosphere` so bombsight wind compensation and projectile drift share one deterministic source of truth.
4. **Remaining 7 internal-bay aircraft:** `a20g`, `b25j`, `b26b`, `he111-h16`, `ju88-a4`, `mosquito-fb6`, and `ju52-3m` need bay-door specs in `BombBayVisual` (or flight-model-only `ΔCd0` + door state/interlock first if GLB cutaways are deferred).
5. **Dive-brake modeling for `ju88-a4`:** Decide whether `aircraft.json` gains an optional `diveBrakeCd0` + `diveBrakeTransitSeconds` (with *Sturzflugautomatik* as an autopilot-assisted mode on `ju88-a4` only). Note: `ju88-a4` `RAB 14`, `he111-h16` `RAB 14`, `b25j`, and `b26b` currently default to `Salvo`/`Pairs` in `loadouts.json` — decide whether to add `Train` presets.
6. **Water-skip sea state & hull-impact trigger:** Decide whether `skip_arms_on_first_hit` arms the `4.5 s` / `11 s` pyrotechnic delay on the first water bounce (simpler, safer for missed skips) vs only upon ship/structure impact.
7. **Fragmentation vs blast damage radius:** Current `StoreSystem` damages `DamageTarget` out to `damageRadiusM` (`15 m` for `an-m64-500`). Self-blast safety for low-level drops needs a separate **fragmentation hazard envelope** (`~150–300 m` for 500 lb GP with altitude/delay gating) if authentic low-level frag damage to the dropping aircraft is modeled.

---

## 10. Primary Sources & Engineering References

### Primary US Sources (`[H]`)
1. US War Department, ***TM 9-1980: Bombs for Aircraft*** (1944) — GP/AP/Incendiary weights, dimensions, filler ratios, fuzes (`AN-M103`, `M112–M114`, `M160–M162`).
2. US Navy Bureau of Ordnance, ***OP 1664: U.S. Explosive Ordnance*** & ***OP 1280: Aircraft Bombs*** — bomb physical specs, fuze pistols, arming-vane revolution counts.
3. US Navy Bureau of Ordnance, ***OP 1616D: Bombing Table, Trail and Time of Fall, 500-lb General Purpose Bomb M43, AN-M64, and AN-M64A1*** (1945) — empirical trail (mils/ft) and time-of-fall methodology.
4. USAAF ***FM 1-10 / AAF Manual 51-130*** & ***T.O. 01-20EF-1/2*** (B-17G), ***T.O. 01-5E-1*** (B-24J) — combat-box formation, IP discipline, Norden/C-1 stabilization, `B-2`/`B-3A` intervalometer operation, electric bay-door transit (`~8–12 s`).
5. USAAF 5th Air Force tactical doctrine & historical studies (Battle of the Bismarck Sea / Kenney's skip-bombing notes) — `50–100 ft` masthead height, `200–250 mph`, `4–5 s` tail delay fuzes (`AN-M103`/`T32E1`, `M106A1`).

### Primary UK Sources (`[H]`)
6. UK Air Ministry, ***AP 1535*** & War Office bomb data sheets — `MC` (`250/500/1000 lb`), `SAP` (`500 lb`), `HC` (`4,000 lb` Cookie), `SBC` (`90×4 lb`), and `Pistol No. 27 / 28 / 30 / 37` (mechanical `~7 rev` & chemical `11 s` acetone/celluloid delay).
7. UK Air Ministry, ***AP 1730*** & RAF Bomber Command Pilot's Notes (Lancaster B.I / Halifax B.III / Mosquito FB VI) — `Mk XIV` / `SABS`, TI/Master Bomber stream tactics, `Type 5D/656` selector & `Type VII` (`5D/1065`) distributor, hydraulic/pneumatic bay doors (`~5–10 s`).
8. Barnes Wallis / Vickers-Armstrongs *Tallboy* (12,000 lb) ballistic notes — streamlined deep-penetration casing reaching **`~M 1.05` (`~355–370 m/s` / `1,165–1,210 ft/s`)** from `18,000–20,000+ ft`, contrasted with flat-drum `4,000 lb` HC Cookie **`~380–390 mph` (`170–174 m/s`)**.

### Primary German Sources (`[H]`)
9. Luftwaffe ***L.Dv. 4000*** & ***Handbuch der Flugzeugbordwaffenmunition*** (also US ***TM 9-1985-2***) — `SC 50 / 250 / 500 / 1000` casings, `El.AZ 25 / 38 / 55` electrical capacitor-arming side-pocket fuzes (`o.V.` / `m.V.` / `Vz`), **`ZSK 244`** (`Fl. 50869`), **`RAB 14`**, **`ESAC`**, and `ETC 500/501/503/504/2000`.
10. Luftwaffe ***L.Dv. T. 2150*** / *Flughandbuch Ju 88 A-4* — perforated wing dive brakes, `600–675 km/h` dive IAS limit, *Sturzflugautomatik* trim-tab pull-out (`4.0–4.5 g`), contact altimeter release (`450–1,000 m`).
11. Luftwaffe *Flughandbuch He 111 H-16* & *Ar 234 B-2* operational notes — `Lotfe 7D/7K` + Patin PDS level runs (`660–740 km/h` at `6,000–10,000 m` on Ar 234 B-2) and `BZA 1B` / `PV-1B` shallow-dive alternative.

### Hydrodynamics & External Ballistics Literature (`[H/E]`)
12. G. Birkhoff, G. D. Birkhoff, W. E. Bleick, E. H. Handler, F. N. Murnaghan & T. L. Smith (1944) / W. Johnson & S. R. Reid (1975), *Ricochet of Spheres and Projectiles off Water* — critical water-skip angle `~10°–15°` and cavity drag energy loss.
13. R. L. McCoy, *Modern Exterior Ballistics* — quadratic drag, ISA lapse, wind-drift air-mass invariance, and transonic wave-drag rise `Cd(M)` modeling.

### Iron Skies Repository Sources (`[R]`)
14. `src/IronSkies.FlightModel/Combat/StoreSystem.cs`, `StoreDefinition.cs`, `LoadoutDefinition.cs`, and `src/IronSkies.FlightModel/Atmosphere/Isa.cs`.
15. `game/assets/stores/stores.json`, `game/assets/aircraft/*/aircraft.json`, `game/assets/aircraft/*/loadouts.json` (all 27 aircraft directories at commit `6ebed93a`).
16. `game/scripts/BombBayVisual.cs`, `docs/research/combat-and-armament/aircraft-payloads.md`, `docs/research/bomb-explosions-realism.md`, and `docs/specs/0054-train-bombing-bombbay-and-promo-set.md`.
