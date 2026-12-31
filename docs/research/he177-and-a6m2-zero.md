# Historical Technical Research: Mitsubishi A6M2 Model 21 Zero & Heinkel He 177 A-5 Greif

Technical evidence archive supporting [Spec 0181](../specs/0182-he177-greif-and-a6m2-zero.md). All flight-model parameters, power curves, control-stiffening constants, thermal ceilings, weapon ballistics, loadouts, and defensive arcs derive from primary wartime manuals, Allied technical intelligence evaluations (USN TAIC / NACA Langley / RAE Farnborough TS439), and cross-checked aviation archives.

---

## 1. Donor Provenance & Forensic Audit (2026-12-31)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Faces | Disposition |
| --- | --- | --- | --- | --- | --- | --- |
| `he177` *(excluded)* | `heinkel_he_177.glb` | `helijah` (Sketchfab `fY5DQaL5CKSxPd7uKRu8sXaeQcK`) | Claimed CC BY 4.0 (FlightGear GPL v2+ conflict) | `0fca133a8a96cf72` | 64,886 | **Excluded** under ADR-0015 & Helijah FlightGear GPL rule (bundles shared FG instruments `ai.png`, `alt.png`, `asi.png`, `engine-ger.png`, `panel0..3.png`) |
| `he177` *(adopted)* | `heinkel-he-177-greif.glb` | `mgg8` (`airmuseums.co.uk/hangar/heinkel-he-177-greif`, Sketchfab `2d0ef69a0fdc401ba41d78cad6ae1c85`) | **CC0 1.0 Public Domain** | `b921ecae1edf1c1f` | 293,622 | **Adopted** (owner decision 2026-12-31); all materials/textures/UVs stripped; original 4K PBR ADR-0015 skin, hero cockpit & 3D crew stations authored |
| `a6m2` *(adopted)* | `mitsubishi_a6m2_zero_-_zeke.glb` | `Savinien B.` (`SavinienBerault`, Sketchfab `d701787b75fa4c979792b0c0c14221e2`) | **CC BY 4.0** | `050cad164c8cee4f` | 187,441 | **Adopted** (owner decision 2026-12-31); clean original SolidWorks 2018 CAD (`Rotor`/`Verriere`/`Corps`/`Leg d`/`Leg g`); all bundled textures/UVs/fixed drop tank stripped; original 4K PBR ADR-0015 skin & hero cockpit authored; CC BY 4.0 attribution in `a6m2/LICENSE` |

---

## 2. Mitsubishi A6M2 Model 21 Zero ("Zeke") (`a6m2`)

### 2.1 Dimensions, Weights & Airframe

- **Variant:** Mitsubishi A6M2b (Model 21), carrier-based fighter with folding wingtips, arresting tailhook, and internal mass-balanced ailerons (late 1941–1942 *Kidō Butai* / *Tainan Kōkūtai* production standard).
- **Geometry:**
  - Wingspan: **12.00 m** (39 ft 4.4 in)
  - Length: **9.06 m** (29 ft 8.7 in)
  - Height (3-point): **3.05 m** (10 ft 0 in)
  - Wing area: **22.44 m²** (241.54 sq ft); aspect ratio **6.42**; mean aerodynamic chord **1.87 m**
  - Wing airfoil: Mitsubishi 118 (NACA 2315 root tapering to NACA 3309 tip with 2° geometric washout; 6° dihedral on outer panels)
  - Horizontal tailplane span: **4.50 m**
  - Main undercarriage track: **3.50 m** (inward-retracting main legs, retractable steerable tailwheel, carrier arresting hook)
- **Mass Breakdown (Combat Normal Loaded):**
  - Empty mass: **1,680 kg** (3,704 lb)
  - Standard internal fuel: **518 L** (~**375 kg** at 0.724 kg/L avgas) across center-wing tank (145 L), port wing (186 L), and starboard wing (187 L) — **non-self-sealing** thin aluminum tanks (`selfSealing: false`), zero pilot armour (`structuralHealth: 860`, reflecting lightweight ESD extra-super-duralumin construction)
  - Fixed combat payload (pilot, oil, 1,000× 7.7 mm + 120× 20 mm ammo, radio/oxygen): **355 kg**
  - Normal loaded combat mass: **2,410 kg** (wing loading **107.4 kg/m²** — lowest of all WW2 frontline fighters in the roster)
  - Max overload mass (with 330 L drop tank or 250 kg bomb): **~2,796 kg**

### 2.2 Powerplant: Nakajima NK1C Sakae 12

- **Configuration:** 14-cylinder twin-row air-cooled radial, 27.86 L displacement, single-stage single-speed gear-driven centrifugal supercharger (`boostDrive: gear`, 1 stage, impeller ratio 7.14:1, 14 vanes), downward carburettor scoop, collector ring with dual lower-fuselage exhaust outlets.
- **Ratings (USN TAIC / Akutan Zero DI-106 / Japanese Navy Manual):**
  - Takeoff / WEP: **940 hp** (701 kW) @ 2,550 RPM, +150 mmHg (~35.9 inHg) at sea level
  - Rated combat power at critical altitude: **950 hp** (709 kW) @ 2,500 RPM at **4,200 m** (13,780 ft)
  - Altitude power profile: 940 hp (SL), 945 hp (2,000 m), 950 hp (4,200 m), 860 hp (5,500 m), 710 hp (7,000 m), 550 hp (8,500 m), 390 hp (10,000 m)
- **Propeller:** Sumitomo-Hamilton 3-blade constant-speed metal propeller, **2.90 m** (9 ft 6 in) diameter, **clockwise** rotation viewed from cockpit, reduction gear ratio **0.6875**.

### 2.3 Flight Performance & Handling Characteristics

| Metric | Published (TAIC / IJN) | Notes |
| --- | --- | --- |
| Max speed at sea level | **454 km/h** (282 mph) | Clean, 2,410 kg |
| Max speed at critical alt (4,550 m) | **533 km/h** (331.5 mph) | Peak speed at 14,930 ft |
| Initial rate of climb (SL) | **15.7 m/s** (~3,100 ft/min) | 3,000 m in ~3.3 min, 6,000 m in ~7.4 min |
| Service ceiling | **10,000 m** (32,800 ft) | — |
| Clean stall speed | **124–130 km/h** (67–70 kt) | Exceptional low-speed lift (`CLmax ≈ 1.48` clean, `~1.92` flaps) |
| Landing stall speed (flaps 60°) | **110 km/h** (59 kt) | Carrier approach speed ~130 km/h |
| Sustained 360° turn (SL / 2,000 m) | **~16–18 s** (radius ~185 m @ 240 km/h) | Tightest WW2 fighter turning circle |
| Dive speed limit ($V_{ne}$) | **629 km/h IAS** (340 kt / 174.7 m/s) | Lightweight ESD wing; structural limit lower than Bf 109/Fw 190/P-47 |
| Critical Mach | **0.68** | Thick NACA 2315 root section |
| High-speed aileron stiffening | Severe above **200–215 kt IAS** (~370–400 km/h) | Modeled via `aileronStiffeningQPa = 8200.0` (half of late-war fighters!) — crisp >80°/s roll at 250 km/h, stiffening heavily toward 480 km/h just as reported by Lt. Cmdr. Eddie Sanders in the Akutan Zero tests |
| Takeoff ground run (land) | **~220–280 m** (carrier deck run < 140 m with WOD) | Ultra-short takeoff & gentle taildragger stance |

### 2.4 Armament, Ammunition & External Stores

- **2× 7.7 mm Type 97 machine guns** (upper cowling, synchronized through propeller arc):
  - Licensed Vickers `.303` (`7.7×56mmR`), **750 m/s** muzzle velocity, **~850 rpm** synchronized (~900–1,000 free), **500 rpg** (1,000 total), 11.3 g projectile (`beltId: "ijn-77-type97"` — Type 97 Ball, AP, Incendiary, Tracer).
- **2× 20 mm Type 99 Model 1 cannons** (wing-mounted outboard of landing gear, clear of prop arc):
  - Licensed short-barrel Oerlikon FF (`20×72mmRB`), low **600 m/s** muzzle velocity, **520 rpm**, **60 rpg** drum-fed (~6.9 s burst endurance!), 128 g HEI / AP-T shells (`beltId: "ijn-20-type99-mk1"`).
- **External Stores (centerline rack + optional wing bomb shackles):**
  - `1x330l-tank`: Contoured **330 L** IJN centerline aluminum drop tank (`tank-330l-ijn`, 240 kg fuel, jettisonable).
  - `2x60kg`: **2× Type 97 No. 6 (60 kg)** GP bombs (`ijn-type97-60`, underwing racks).
  - `1x250kg`: **1× Type 98 No. 25 (250 kg)** GP bomb (`ijn-type98-250`, centerline rack).

### 2.5 Cockpit & Liveries

- **Cockpit:** Mitsubishi Interior Green (semi-gloss dark olive-grey), high compact metric/knot-era IJN flight cluster, **Type 98 Reflector Gunsight** (collimated reticle on pilot boreline, no thick armoured windscreen glass on A6M2 — pure clear multi-framed Plexiglas greenhouse!), throttle-mounted gun selector/trigger, floor stick, compass & Sakae 12 gauges (RPM, manifold boost in mmHg, CHT, oil temp, fuel).
- **Default Baked Paint:** *Kidō Butai* **IJN *Akagi***, December 1941 (`AI-101`): factory Mitsubishi **J3 *Ameiro*** (warm amber-grey-green), blue-black cowling (Q1), crimson *Hinomaru* roundels (6 positions, no white outline on early war), single red rear-fuselage carrier division band, black fin tail code `AI-101`.
- **Modular Livery Support (Spec 0179/0180):** New national markings **`ijn-1941`** (early crimson *Hinomaru*) and **`ijn-1943`** (mid/late-war *Hinomaru* with white surround), new IJN immatriculations (`AI-101` Akagi, `BII-124` Hiryū, `V-103` Tainan Kōkūtai), plus 10 historical IJN camouflages (Ameiro Pearl Harbor, IJN Dark Green D1 over J3, Tainan Rabaul weathered green, Solomon Islands mottled green, Yokosuka test orange, etc.).

---

## 3. Heinkel He 177 A-5 Greif (`he177`)

### 3.1 Dimensions, Weights & Airframe

- **Variant:** Heinkel He 177 A-5 (definitive late-1943/1944 production heavy bomber & maritime standoff carrier, exemplified by W.Nr. 550062 `F8+AP` of `6./KG 40`).
- **Geometry:**
  - Wingspan: **31.44 m** (103 ft 1.75 in)
  - Length: **22.00 m** (72 ft 2 in; ~22.48 m over protruding tail MG 151/20 barrel)
  - Height (3-point): **6.39 m** (20 ft 11.5 in)
  - Wing area: **100.00 m²** (1,076.4 sq ft); aspect ratio **9.88** (high-aspect long-range wing!); mean chord **3.18 m**
  - Horizontal tailplane span: **9.32 m**
  - Engine nacelle centers: **±3.62 m** lateral from centerline
  - Dual-split main undercarriage: **4 main wheels** (inboard pair at `±3.045 m`, outboard pair at `±4.195 m`, folding inward and outward into the inner wing) + retractable steerable tailwheel
- **Mass Breakdown:**
  - Empty mass: **16,800 kg** (37,038 lb)
  - Standard internal combat fuel: **7,400 kg** (full internal wing + fuselage capacity up to 10,400 L / ~7,500 kg across 6 self-sealing tanks; clean cruise/combat test mass ~26,800–27,200 kg with crew/ammo/moderate fuel, scaling up to **31,000–32,000 kg** max takeoff weight with heavy bomb loadouts)
  - Fixed combat payload (6 crew + heavy defensive ammo + oil): **1,600 kg**
  - Structural fragility note (Capt. Eric Brown RAE TS439 evaluation): light structural factors for a 31.4 m heavy bomber (`limitLoadPositiveG = 3.2`, `limitLoadNegativeG = -1.3`, `vneIasMs = 152.8 m/s` / 550 km/h IAS — originally stressed for shallow dive, later restricted after structural/fire losses).

### 3.2 Powerplant: 2× Coupled Daimler-Benz DB 610A/B

- **Configuration:** Each nacelle houses a **DB 610** (two side-by-side inverted-V12 DB 605 engines geared through a common crankcase gearbox onto a single propeller shaft — 24 cylinders, 71.4 L displacement per nacelle!).
  - **Port nacelle (`DB 610A`):** **CCW** viewed from behind (or opposite rotation to starboard — **counter-rotating propellers** eliminated critical-engine torque roll!).
  - **Starboard nacelle (`DB 610B`):** **CW** viewed from behind.
  - **Propellers:** 2× 4-blade VDM constant-speed metal propellers, **4.50 m** (14 ft 9 in) diameter, reduction ratio **0.48**.
- **Ratings:**
  - Takeoff / Emergency (*Start- und Notleistung*, 1 min): **2,950 PS** (~2,909 hp / 2,170 kW) @ 2,800 RPM, 1.42 ata at sea level
  - Combat / Rated (*Kampfleistung*): **2,700 PS** (~2,663 hp) @ 2,600 RPM at **5,700 m** critical altitude (fluid-coupled variable-speed supercharger)
  - Altitude power profile (per DB 610): 2,909 hp (SL), 2,750 hp (2,000 m), 2,700 hp (4,000 m), 2,663 hp (5,700 m), 2,420 hp (6,500 m), 1,920 hp (8,000 m), 1,450 hp (9,500 m)
- **Thermal / Fire Vulnerability ("*Reichsfeuerzeug*"):** Tightly packed inner cylinder banks with high exhaust proximity gave narrow cooling margin (`coolantMaxC = 112`, `oilMaxC = 92`, `boostLimitSeconds = 180`, 2× CO₂ engine fire extinguisher charges).

### 3.3 Flight Performance

| Metric | Published (He 177 A-5 / RAE TS439) | Notes |
| --- | --- | --- |
| Max speed at sea level | **475–488 km/h** (295–303 mph) | At ~27,000 kg combat weight |
| Max speed at 6,000 m | **565 km/h** (351 mph) | Exceptionally fast for a 32-tonne heavy bomber due to clean 2-nacelle drag |
| Rate of climb (SL / combat weight) | **3.2–4.5 m/s** (~190–270 m/min) | 6,000 m in ~25–30 min loaded |
| Service ceiling | **8,000 m** (26,246 ft) | — |
| Clean stall speed | **135–145 km/h** (84–90 mph) | Fowler flaps (`clFlapsPerUnit = 0.65`) lower landing stall to ~125 km/h |
| Takeoff run | **1,150–1,600 m** (weight-dependent) | Long takeoff roll requiring flaps & smooth rotation |

### 3.4 Defensive Armament (6 Positions) & Heavy Bomb Loadouts

- **Defensive Gun Positions (`gunners.json` + 3D `he177_stations.glb`):**
  1. `nose` (*A-Stand* glazed nose ball): 1× **7.92 mm MG 81** (`lw-mg81-def`, 2,000 rds)
  2. `ventral_fwd` (*C1-Stand* forward *Bola* gondola): 1× **20 mm MG 151/20** (`lw-mg151-mgeschoss`, 300 rds)
  3. `ventral_aft` (*C2-Stand* rear *Bola* gondola): 1× **13 mm MG 131** (`lw-mg131-mix`, 750 rds)
  4. `dorsal_fwd` (*B1-Stand* remote **FDL 131Z** barbette): 2× **13 mm MG 131** (`lw-mg131-mix`, 750 rpg = 1,500 rds, powered 360° traverse, optical cupola sight)
  5. `dorsal_aft` (*B2-Stand* manned **HDL 131** turret): 1× **13 mm MG 131** (`lw-mg131-mix`, 750 rds, powered 360° hydraulic traverse)
  6. `tail` (*Heckstand* tail turret): 1× **20 mm MG 151/20** (`lw-mg151-mgeschoss`, 300 rds)
- **Internal & External Ordnance (`loadouts.json`, up to 6,000 kg):**
  - `12xsc500`: 12× **SC 500** (6,000 kg internal across forward/mid/aft bays)
  - `16xsc250`: 16× **SC 250** (4,000 kg internal)
  - `6xsc1000`: 6× **SC 1000** (6,000 kg internal/heavy carrier)
  - `2xsc1800+4xsc500`: 2× external underwing **SC 1800** + 4× internal **SC 500** (5,600 kg)
  - `2xpc1000+4xsc500`: Anti-shipping armored fit (2× external **PC 1000** + 4× internal **SC 500**)
- **Bombing System (`bombing.json`):** Glazed nose **Lotfe 7D** stabilized bombsight + `KurssteuerungK4u` autopilot + 3-section clamshell internal bomb bay.

### 3.5 Cockpit & Default Paint Scheme

- **Cockpit:** Stepless multi-framed Heinkel glazed nose greenhouse (`RLM 66` *Schwarzgrau*), left-offset pilot seat (`X = -0.35 m`) with bomber control yoke, dual DB 610 instrument panel (twin RPM, twin boost 0.6–1.8 ata, twin coolant/oil temps, Fahrtmesser 80–600 km/h, Höhenmesser, Variometer, Wendehorizont, Peiltochterkompass), overhead engine-fire/prop-feathering switches, and glazed nose visibility.
- **Default Baked Paint:** **`6./KG 40`** maritime strike / Western Europe **1944** (`F8+AP`, W.Nr. 550062 prior to capture): RLM 70/71 dark green splinter upper surfaces, RLM 76 light blue-grey fuselage sides with soft RLM 74/75 maritime wave mottle, RLM 65/76 undersides, standard Luftwaffe *Balkenkreuz* (zero tail swastikas per repo rule), and `F8+AP` fuselage codes.
