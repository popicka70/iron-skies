# Historical Technical Research: Macchi C.202 Folgore (`mc202`)

Technical evidence archive supporting [Spec 0199](../specs/0199-aircraft-macchi-c202-folgore.md) under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md). All flight-model parameters, Alfa Romeo RA.1000 RC.41-I *Monsone* altitude power/cooling curves, Castoldi asymmetric wing aerodynamics, Serie VII–XII armament ballistics, and cockpit instrument ranges derive from Italian *Ministero dell'Aeronautica* handbooks (*Catalogo Nomenclatore* / *Istruzioni e Norme per il Montaggio e la Regolazione*), Allied technical intelligence evaluations (USAAF / RAF Middle East captured Folgore flight trials), and cross-checked aviation archives.

---

## 1. Donor Provenance & Forensic Audit (2027-01-02)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Faces | Disposition |
| --- | --- | --- | --- | --- | --- | --- |
| `mc202` *(excluded)* | Sketchfab `940a914ac88b4bc38e77110735fbb285` & `68ef37f04c1b474391c4b58713afc70e` | `42manako` / `A350-900HQS` | Claimed CC BY (SketchUp 3D Warehouse re-upload) | — | — | **Excluded** under ADR-0015 / ADR-0077 unauthorized SketchUp re-upload rule |
| `mc202` *(adopted)* | `macchi-c-202-folgore.glb` | `mgg8` (`airmuseums.co.uk/hangar/macchi-c-202-folgore`, Sketchfab `3c078c6a7488484b99ed8406a35764db`) | **CC0 1.0 Public Domain** | `2ed1330ae1f60737` | 165,468 | **Adopted** (`CLEAN`, Grade A); unpacked offline (`EXT_meshopt_compression`), 100% of bundled materials/textures/UVs, floating 3D fascist fasces roundels, cowl shield, fuselage codes, fin Savoy cross, and donor cockpit junk stripped; Castoldi `+20 cm` port wing asymmetry synthesized (`-5.39 m` / `+5.19 m`); original 4K PBR ADR-0015 *anelli di fumo* skin & hero cockpit authored |

---

## 2. Dimensions, Weights & Airframe (Serie VII–XII Canonical Production Fit)

- **Variant:** Macchi C.202 Folgore Serie VII–XII (mid-1942 to 1943 North Africa / El Alamein / Malta / Sicily standard, built by Aeronautica Macchi, Breda, and SAI Ambrosini).
- **Dimensions:**
  - **Wingspan:** **10.58 m** (34 ft 8.5 in) — **authentic Castoldi asymmetric span**: port wing **5.39 m** (`-5.390 m`), starboard wing **5.19 m** (`+5.190 m`), **`+0.20 m` (`20 cm`) port extension** designed by Mario Castoldi to generate counter-rolling lift offsetting the clockwise propeller torque of the RA.1000 / DB 601Aa without constant aileron trim drag.
  - **Length:** **8.85 m** (29 ft 0.4 in)
  - **Height (3-point):** **3.49 m** (11 ft 5.4 in; donor leveled airframe height `~3.35 m` with steep `~14.0°` three-point ground stance)
  - **Wing area:** **16.82 m²** (181.05 sq ft); aspect ratio **6.654**; mean aerodynamic chord **1.69 m** (tapered stressed-skin NACA 23015-class root to ~9% tip, ~2.6° dihedral on outer wing panels)
  - **Horizontal tailplane span:** **3.07 m** (half-span `1.535 m`)
  - **Main undercarriage track:** **2.90 m** (symmetric `±1.45 m`, inward-retracting hydraulic legs, `650×200 mm` main tyres; fixed semi-recessed `290×110 mm` tailwheel standard on desert/mid-production Serie V–XII)
- **Structural Design:** Robust Macchi all-metal **twin-spar** stressed-skin light-alloy wing (`MultiSparMetal`, `structuralHealth = 1040.0`) with steel-framed pilot seat armour (`8 mm` RHA), armoured windscreen (`50 mm` laminated optical glass), and famed high-speed structural dive integrity (`Vne = 750 km/h` IAS / `208.3 m/s`, `+8.0 / -3.5 g`).
- **Mass Breakdown (Serie VII–XII 4-Gun Standard vs Early Serie I–VI 2-Gun):**
  - Empty mass: **2,350 kg** (5,181 lb)
  - Internal fuel: **430 L** (**310 kg** at `0.721 kg/L` 87/100-octane avgas) across self-sealing rubberized fuselage main tank behind the engine firewall (`270 L` / `195 kg`) and two center-wing-root auxiliary tanks (`2× 80 L` / `2× 57.5 kg`, `selfSealing: true` per ADR-0068)
  - Fixed combat payload (pilot, oil, glycol, 800× 12.7 mm + 1,000× 7.7 mm ammunition, B.30 radio, oxygen): **270 kg**
  - **Normal loaded combat mass:** **2,930 kg** (6,460 lb; wing loading **174.2 kg/m²**)
  - **Maximum takeoff weight (MTOW, with 2× 50 kg / 2× 100 kg wing bombs):** **3,010–3,134 kg**
  - *Early Serie I–VI delta:* Early Folgores omitted the two wing `7.7 mm Breda-SAFAT` MGs and their 1,000 rounds (~**60 kg** lighter loaded mass, `~2,870 kg`), trading ~2% climb rate for lighter outer-wing roll inertia. Shipped `mc202` models the definitive Serie VII–XII 4-gun combat fit.

---

## 3. Powerplant & Liquid Cooling System

- **Engine:** **Alfa Romeo RA.1000 RC.41-I *Monsone*** (license-built Daimler-Benz DB 601Aa inverted 60° V-12, `33.93 L` displacement, direct fuel injection, hydraulic fluid-coupling stepless variable-speed centrifugal supercharger with altitude barometric control).
- **Cooling (`coolingType: "liquid"`, ADR-0068):** Pressurized water-glycol cooling (`coolantCapPressureKpa: 95.0`, `coolantMaxC: 115`, `oilMaxC: 105`) with a prominent **ventral glycol radiator bath** beneath the cockpit/center wing and a **chin oil cooler** under the forward inverted-V12 cowling, plus a long port-side tropical sand-filter supercharger intake duct (*filtro antisabbia*) fitted for Western Desert / El Alamein service.
- **Ratings (Alfa Romeo RA.1000 RC.41-I / DB 601Aa):**
  - Takeoff / Emergency (*Potenza al decollo*, 1 min): **1,175 PS** (**1,159 hp** / `864 kW`) @ 2,500 RPM, `1.40 ata` (`41.3 inHg`) at sea level
  - Rated Combat Power (*Potenza normale di quota*): **1,075 PS** (**1,060 hp** / `791 kW`) @ 2,400 RPM at **4,000 m** critical altitude (fluid-coupled supercharger maintains strong ram/altitude curve up to ~5,600 m peak TAS)
  - Altitude power curve modeled: `1,159 hp` (SL), `1,120 hp` (2,000 m), `1,060 hp` (4,000 m), `1,015 hp` (5,000 m), `945 hp` (5,600 m), `810 hp` (7,000 m), `620 hp` (9,000 m), `440 hp` (11,000 m).
- **Propeller:** **Piaggio P.1001** 3-blade electric constant-speed metal propeller (`propGovernorType: "electric"`), **3.05 m** diameter, **clockwise** rotation viewed from cockpit, reduction gear ratio **0.645** (DB 601Aa 1:1.55 gear).

---

## 4. Flight Performance & Handling

| Metric | Published (Regia Aeronautica / Allied Trials) | Tolerance / Notes |
| --- | --- | --- |
| Max speed at sea level | **505 km/h** (314 mph) | Clean, 2,930 kg (`±3%`) |
| Max speed at optimal altitude (5,600 m) | **600 km/h** (373 mph / 324 kt) | Sleek low-drag Castoldi fuselage (`CD0 = 0.0172`, `±3%`) |
| Cruise speed | **480 km/h** (298 mph) | ~70% rated power at 4,500 m |
| Initial rate of climb (SL) | **18.0 m/s** (~3,540 ft/min) | `6,000 m` in `5 min 55 s` (`±5%`) |
| Service ceiling | **11,500 m** (37,730 ft) | — |
| Clean stall speed (2,930 kg) | **135 km/h** (73 kt / 37.5 m/s) | `CLmax = 1.62` clean (`±5%`) |
| Landing stall speed (flaps down) | **118 km/h** (64 kt) | Split flaps (`clFlapsPerUnit = 0.50`) |
| Dive speed limit ($V_{ne}$) | **750 km/h IAS** (208.3 m/s) | Renowned Macchi dive strength (`+8.0 / -3.5 g`, `criticalMach = 0.76`) |
| Roll & Torque Compensation | Crisp, responsive roll; minimal torque yaw/roll at cruise | Castoldi `+20 cm` port wing modeled via calibrated `wingWashInDiffDeg` |
| Takeoff ground run | **~330–420 m** (runway) | Wide `2.90 m` track gives markedly better ground handling than Bf 109 |

---

## 5. Armament, Ballistics & External Stores (Spec 0194)

- **2× 12.7 mm Breda-SAFAT** synchronized upper-cowling machine guns (`beltId: "it-127-breda-safat"`):
  - Cartridge: `12.7×81mmSR`, **765 m/s** muzzle velocity, **~600 rpm** synchronized (~700 free), **400 rpg** (800 total), `35.4 g` projectile (`damage = 3.2` on Iron Skies scale; AP-I / *Scoppiante* HE-I / AP-T combat mix from Spec 0194).
- **2× 7.7 mm Breda-SAFAT** wing-mounted machine guns (`beltId: "it-77-breda-safat"`, Serie VII+):
  - Cartridge: `7.7×56mmR`, **730 m/s** muzzle velocity, **~800 rpm** unsynchronized, **500 rpg** (1,000 total), `10.5 g` projectile (`damage = 1.5`; Ball / AP / Incendiary / Tracer combat mix from Spec 0194). Mounted cleanly outboard of the main undercarriage bay and propeller disc (`|Y_body| = 1.740 m > R_prop + 0.05 m`).
- **External Underwing Ordnance (`loadouts.json`, Serie IX+ shackles):**
  - Clean interceptor default (`""`)
  - `2x50kg`: **2× Italian 50 kg T (`it-50t`)** HE bombs on underwing pylons
  - `2x100kg`: **2× Italian 100 kg M (`it-100m`)** HE bombs on underwing pylons

---

## 6. Cockpit, Gunsight & Modular Liveries

- **Cockpit (`mc202_cockpit.glb`):**
  - Painted in authentic Italian ***Grigio Azzurro Chiaro*** (light blue-grey-green structural tub) with matte dark crinkle OMI / Salmoiraghi metric instrument panel (`km/h` ASI `100–800`, metric altimeter, `±30 m/s` variometer, artificial horizon + slip ball, gyro/compass, RA.1000 `0–3,000 RPM` tachometer, `0.6–1.8 ata` boost, `0–130 °C` glycol coolant & oil temp, `430 L` fuel, clock, oxygen).
  - **San Giorgio Tipo B** optical reflector gunsight centered on the hero pilot eye boreline behind a thick sloped **armoured windscreen** (`ArmourPane`, ~`46°` rake, `50 mm` laminated glass providing periscopic lift over the long DB 601 cowling).
  - **Italian Pull-Back Throttle Note:** Authentic Regia Aeronautica cockpits used a **reversed-sense throttle quadrant** (*INDIETRO = MASSIMO / AVANTI = MINIMO* — pulling aft increased power!). Our hero cockpit preserves authentic Italian quadrant placards and mechanical styling while Iron Skies keeps standard sim throttle control bindings so player HOTAS/keyboard muscle memory stays consistent across all 55+ aircraft.
- **Modular Liveries ([ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md) / Spec 0194):**
  - Shipped original 4K PBR skin depicts a Regia Aeronautica Mediterranean Folgore in ***Nocciola Chiaro 4*** with hand-sprayed ***Verde Oliva Scuro 2*** ***anelli di fumo*** ("smoke rings") over ***Grigio Azzurro Chiaro 1*** and white Mediterranean theatre rear band & spinner (strictly zero prohibited political symbols).
  - Full modular `livery.json` catalog (`ITALIAN_CAMOS`) supporting `ra-1940`, `anr-1944`, `icbaf-1944`, and `none` markings with curated presets `ra-90-4` (90ª Squadriglia, 4° Stormo), `anr-1-12` (1° Gruppo Caccia ANR), and `icbaf-51-4` (51° Stormo Co-Belligerent).
