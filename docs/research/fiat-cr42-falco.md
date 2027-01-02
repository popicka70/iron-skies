# Historical Technical Research: Fiat CR.42 Falco (`cr42`)

Technical evidence archive supporting [Spec 0201](../specs/0201-aircraft-fiat-cr42-falco.md) under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md). All aerodynamic, structural, Fiat A.74 RC.38 engine power/cooling, Breda-SAFAT armament, and cockpit parameters derive from *Ministero dell'Aeronautica* technical handbooks (*Aeroplano Fiat CR.42 — Istruzioni e Norme per il Montaggio e la Regolazione*), wartime RAF/Air Ministry captured-airframe evaluations (Farnborough trials of MM 5701, 1940–41), and cross-checked aviation engineering archives.

---

## 1. Donor Provenance & Forensic Audit (2027-01-02)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Faces | Disposition |
| --- | --- | --- | --- | --- | --- | --- |
| `cr42` *(excluded)* | Sketchfab `dab3ebd51723445aa18e3b3b3565cb43` | `CarbonaraFreak` | Claimed CC BY (Minecraft voxel block build) | — | — | **Excluded** under ADR-0077 fidelity bar |
| `cr42` *(adopted)* | `fiat-cr-42-falco.glb` | `mgg8` (`airmuseums.co.uk/hangar/fiat-cr-42-falco`, Sketchfab `92016bf987b94d7e996899153012bdf8`) | **CC0 1.0 Public Domain** | `26656faacbf7a937` | 132,070 | **Adopted** (`CLEAN`, Grade A); unpacked offline (`EXT_meshopt_compression`), 100% of bundled materials/textures/UVs, ALL 4× floating 3D fascist fasces wing roundels, fuselage circular discs/`13`/`95`/emblems, fin Savoy cross + crown, raw donor wheels, and donor cockpit junk stripped via strict mechanical whitelist; original 4K PBR ADR-0015 Regia Aeronautica mottled skin & open hero cockpit authored |

---

## 2. Dimensions, Sesquiplane Geometry & Weights

- **Variant:** Fiat CR.42 *Falco* (standard fighter / *AS* North Africa fighter-bomber fit, Regia Aeronautica 1939–1944: Battle of France, *Corpo Aereo Italiano* Battle of Britain from Ursel Belgium, Malta, Greece, East Africa, North Africa, and night-fighter *CN* / post-Armistice training & ground attack).
- **Dimensions:**
  - **Upper Wingspan:** **9.70 m** (31 ft 10 in), constant chord center/outer panels with rounded wingtips (`1.58 m` chord)
  - **Lower Wingspan:** **6.50 m** (21 ft 4 in), true sesquiplane lower wing (`1.41 m` chord), zero flaps
  - **Length:** **8.27 m** (27 ft 1.5 in)
  - **Height (level / 3-point):** **3.30 m** (10 ft 10 in; donor leveled airframe `~3.51 m` over wheel spats at `13.41°` three-point ground stance)
  - **Combined Wing Area:** **22.40 m²** (241.1 sq ft); equivalent span-based aspect ratio `AR = 4.200` (sesquiplane effective induced-drag span factor `e_eff ≈ 0.62`, matching biplane Munk interference drag)
  - **Horizontal Tailplane Span:** **3.38 m** (half-span `1.69 m`), strut-braced underneath by twin steel V-struts
  - **Fixed Undercarriage Track:** **1.90 m** (`±0.950 m`), cantilever hydraulic oleo legs enclosed in streamlined painted aluminum leg trousers and wheel spats (`620×150 mm` main tyres; fixed spatted `200×60 mm` tailwheel; `retractable: false`)
- **Structural Design:** Celestino Rosatelli's rigid welded chrome-molybdenum steel-tube / light-alloy **Warren-truss** sesquiplane frame with corrugated/riveted aluminum alloy forward fuselage and taut doped-linen fabric covering over wings, tail surfaces, and aft fuselage stringers (`GeodeticFabric` archetype under ADR-0068, modeling authentic linen fabric burn-off independently of the tough `+8.0 / -3.5 g` light-alloy truss; `structuralHealth = 790.0`).
- **Mass Breakdown:**
  - Empty mass: **1,720 kg** (3,792 lb)
  - Internal fuel: **460 L** (**331 kg** at `0.72 kg/L` avgas) split across a `350 L` (`252 kg`) main forward fuselage tank and a `110 L` (`79 kg`) auxiliary fuselage tank, fitted with Semape self-sealing rubber lining (`selfSealing: true`) on wartime production airframes
  - Fixed combat payload (pilot, parachute, oxygen, oil, 800 rounds of 12.7 mm ammunition): **244 kg**
  - **Normal loaded combat mass:** **2,295 kg** (5,060 lb; ultra-low wing loading **102.5 kg/m²** yielding exceptional low-speed turn radius and agility)
  - **Maximum takeoff weight (MTOW, CR.42AS with 2× 100 kg underwing bombs):** **2,495 kg** (5,501 lb)

---

## 3. Powerplant & Air-Cooled Radial System

- **Engine:** **Fiat A.74 RC.38** (14-cylinder twin-row air-cooled radial, `31.25 L` displacement, single-stage gear-driven centrifugal supercharger rated at `3,800 m`, `coolingType: "air"`).
- **Cowling & Exhausts:** Distinctive close-fitting NACA radial cowling carrying **28 prominent aerodynamic rocker-box fairing blisters** (14 front row + 14 rear row) and twin lower-flank collector exhaust stubs exiting below the cowling trailing edge.
- **Ratings (Fiat A.74 RC.38):**
  - Takeoff (*Potenza al decollo*): **870 hp** (`649 kW`) @ 2,520 RPM at sea level (`~36.5 inHg`)
  - Rated Altitude Power (*Potenza normale di quota*): **840 hp** (`626 kW`) @ 2,400 RPM at **3,800 m** critical altitude
  - Altitude power curve modeled: `870 hp` (SL), `855 hp` (2,000 m), `840 hp` (3,800 m), `775 hp` (5,300 m), `705 hp` (6,100 m), `560 hp` (8,000 m), `390 hp` (10,200 m).
- **Propeller:** **Fiat-Hamilton 3D.41-1** 3-blade constant-speed metal propeller (`propGovernorType: "counterweight_hydraulic"`), **2.90 m** diameter, **clockwise** rotation viewed from cockpit, reduction gear ratio **0.655**.

---

## 4. Flight Performance & Handling

| Metric | Published (Regia Aeronautica / Farnborough MM 5701) | Tolerance / Notes |
| --- | --- | --- |
| Max speed at optimal altitude (5,300–6,100 m) | **430 km/h @ 5,300 m / 441 km/h @ 6,100 m** (`238 kt`) | Clean, 2,295 kg (`±3%`) |
| Max speed at sea level | **342 km/h** (213 mph) | Fixed spatted gear & sesquiplane parasitic drag folded into `CD0` (`±3%`) |
| Cruise speed | **340 km/h** (211 mph) | Economical altitude cruise |
| Initial rate of climb (SL) | **11.8 m/s** (~2,320 ft/min) | `6,000 m` in `9 min 00 s` (`±5%`) |
| Service ceiling | **10,210 m** (33,500 ft) | — |
| Clean stall speed (2,295 kg, no flaps) | **105 km/h** (`29.2 m/s` / `56.7 kt`) | `CLmax = 1.48` flapless sesquiplane (`±5%`) |
| Dive speed limit ($V_{ne}$) | **550 km/h IAS** (`152.8 m/s`) | Rigid alloy Warren-truss frame (`+8.0 / -3.5 g`) |
| Turning performance | Exceptional tight sustained & instantaneous turn radius | Ultra-low `102.5 kg/m²` wing loading out-turns Hurricanes & Spitfires in low-speed flat scissors |
| Takeoff ground run | **~210–280 m** (runway) | Short ground roll; crisp tail-up authority |

---

## 5. Armament, Ballistics & AS Ground-Attack Stores (Spec 0194)

- **2× 12.7 mm Breda-SAFAT** synchronized upper-cowling heavy machine guns (`beltId: "it-127-breda-safat"`):
  - Cartridge: `12.7×81mmSR`, **765 m/s** muzzle velocity, **~650 rpm** synchronized (estimate vs ~700 rpm free), **400 rpg** (800 rounds total), `35.4 g` projectile (`damage = 3.2` on Iron Skies scale; AP-I / *Scoppiante* HE-I / AP-T mix from Spec 0194).
  - Mounted in paired upper-fuselage troughs ahead of the open cockpit (`muzzle = [+0.937, ±0.130, -0.654]` sim body, measured from `cr42_lod0.glb`).
- **External Underwing Ordnance (`loadouts.json`, CR.42AS *Africa Settentrionale* / ground-attack racks under lower wing):**
  - Clean fighter default (`""`)
  - `2x50kg`: **2× Italian 50 kg T (`it-50t`)** HE bombs on underwing racks beneath lower wing (`|Y| = 1.42 m`)
  - `2x100kg`: **2× Italian 100 kg M (`it-100m`)** HE bombs on underwing racks beneath lower wing (`|Y| = 1.42 m`)

---

## 6. Open Hero Cockpit, Gunsight & Modular Liveries

- **Open Hero 3D Cockpit (`cr42_cockpit.glb`):**
  - Painted in authentic Italian ***Grigio Azzurro Chiaro*** over exposed tubular steel longerons and cross-braced Warren-truss sidewall structure, framed by a padded brown leather horseshoe coaming rim and curved multi-pane wrap-around Perspex open windscreen (`Canopy` / `ArmourPane` / `HoodPane`) with upper-wing centre-section cut-out and cabane struts visible in the pilot's upper field of view.
  - Centered **San Giorgio Tipo B** reflector gunsight mounted on the forward cowl deck aligned directly on the pilot eye boreline (`(0.000, -1.560, 0.873)` Blender).
  - Complete OMI / Salmoiraghi metric dial panel calibrated 1:1 to `FighterCockpit.cs` `Fit.ItalianFighter` (metric `0–600/800 km/h` ASI, metric altimeter, `±30 m/s` variometer, artificial horizon + slip ball, gyro & magnetic compass, Fiat A.74 `0–3,000 RPM` tachometer, `0.6–1.8 ata` boost, air-cooled cylinder head temp, oil temp, `460 L` fuel gauge, OMI clock, oxygen), reversed-sense Italian pull-back throttle quadrant (*INDIETRO = MASSIMO / AVANTI = MINIMO*), elevator trim wheel, tubular control stick, and rudder pedals.
  - Open-cockpit slipstream wind acoustics (`EngineAudio.cs`) paired with Spec 0187 14-cylinder twin-row radial exhaust cadence (`radial14`).
- **Modular Liveries ([ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md) / Spec 0194):**
  - Shipped original 4K PBR skin depicts a Regia Aeronautica Mediterranean / North Africa 3-tone mottled scheme (*Giallo Mimetico 3* ochre-sand base with hand-sprayed *Verde Mimetico 3* olive green and *Bruno Mimetico* rust-brown blotches over *Grigio Mimetico* light grey undersides, corrugated/riveted forward aluminum cowl sheets and taut doped-linen fabric rib relief), with **strictly zero prohibited political symbols** and an unmarked rear fuselage so ADR-0073 modular liveries project clean markings and bands without duplication.
  - Modular `livery.json` supports `ra-1940`, `anr-1944`, `icbaf-1944`, and `none` markings across Mediterranean mottled, CAI Battle of Britain 1940 (yellow cowling), East Africa, Night Fighter (`CR.42CN` overall matte *Nero*), winter whitewash, and co-belligerent schemes, with `isMultiWing = true` so fuselage bands never bleed onto the upper wing center section.
