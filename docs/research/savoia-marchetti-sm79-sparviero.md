# Historical Technical Research: Savoia-Marchetti SM.79-II Sparviero (`sm79`)

Technical evidence archive supporting [Spec 0200](../specs/0200-aircraft-savoia-marchetti-sm79-sparviero.md) under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md). All flight-model parameters, `3×` Alfa Romeo 126 RC.34 altitude power curves, composite wood/steel-tube airframe characteristics, `450 mm Siluro F200` aerial torpedo drop envelopes, dorsal *gobbo* + ventral gondola defensive station geometry, and cockpit instrument ranges derive from Italian *Ministero dell'Aeronautica* technical manuals (*Aeroplano S.79 — Istruzioni e Norme per il Montaggio, la Regolazione e la Manutenzione*, *Catalogo Nomenclatore*), wartime Allied Air Intelligence evaluations (RAF Middle East / USAAF Mediterranean technical reports), and cross-checked aviation archives.

---

## 1. Donor Provenance & Forensic Audit (2027-01-02)

| Aircraft ID | Donor File | Author / Source | Licence | SHA-256 (16-hex) | Raw Faces | Disposition |
| --- | --- | --- | --- | --- | ---: | --- |
| `sm79` *(excluded)* | Sketchfab `3c7297bb44c949c8afda81f6f649e738` | `KojfDiscord` | Claimed CC BY (War Thunder rip) | — | — | **Excluded** under ADR-0015 / ADR-0077 ripped-game-asset prohibition |
| `sm79` *(adopted)* | `savoia-marchetti-sm-79.glb` | `mgg8` (`airmuseums.co.uk/hangar/savoia-marchetti-sm-79`, Sketchfab `b60a57a55e964bce8401ad999518e810`) | **CC0 1.0 Public Domain** | `b0a4bcd93c0163dc` | 157,270 | **Adopted** (`CLEAN`, Grade A); unpacked offline (`EXT_meshopt_compression`), deleted `badge_cloud` entirely, stripped 100% of bundled materials/textures/UVs, ALL floating 3D fascist fasces/emblem discs, fuselage `27-2` codes, fin Savoy crosses/royal arms, nose cowl shield, and donor gear/cockpit junk; leveled `-11.34°` and scaled to `21.20 × 16.20 m`; authored 100% original 4K PBR ADR-0015 Mediterranean mottled skin (`POS_OFFSET = 20.0`), Stage 2 nacelle-retracting gear (`gear.toml`), hero tri-motor flight deck, and 5 non-pilot crew stations |

---

## 2. Dimensions, Weights & Composite Airframe (SM.79-II *Silurante* Standard)

- **Variant:** Savoia-Marchetti SM.79-II Sparviero (*Aerosilurante* / Medium & Torpedo Bomber, 1940–1944 Mediterranean, Malta convoys *Pedestal* / *Harpoon* / *Vigorous*, Crete, North Africa, Sicily, and post-Armistice ANR / ICBAF service).
- **Dimensions:**
  - **Wingspan:** **21.20 m** (69 ft 6.6 in), symmetric single-piece cantilever low wing (`±10.600 m`) with leading-edge Handley Page automatic slots and camber-changing flaps outboard of the engine nacelles.
  - **Length:** **16.20 m** (53 ft 1.8 in), nose spinner tip `+5.111 m` to rudder trailing edge `-11.088 m` around CoG at `0.000 m`.
  - **Height:** **4.10 m** (level fuselage + fin) / **~4.60 m** (tail-down 3-point ground attitude at `~11.0°` pitch).
  - **Wing area:** **61.70 m²** (664.1 sq ft); aspect ratio **7.284**; mean aerodynamic chord **3.06 m** (thick root ~16% tapering to ~9% tip; wood 3-spar plywood box construction).
  - **Horizontal tailplane span:** **5.96 m** (braced underneath by twin diagonal steel V-struts on each side).
  - **Main undercarriage track:** **5.30 m** (`±2.651 m`, directly beneath the outboard engine nacelles; `1,150 × 380 mm` main tyres folding straight aft into the deep outboard nacelle wells; fixed `500 × 180 mm` tailwheel `11.32 m` behind main axle).
- **Structural Archetype (`WoodMonocoque`, ADR-0068):**
  - **Wing:** Three-spar wooden cantilever structure skinned in stressed birch plywood (*compensato*) covered in doped linen — remarkably buoyant on ditching and resistant to shattering from AP rounds, while vulnerable to incendiary pyrolysis.
  - **Fuselage:** Welded chrome-molybdenum steel-tube truss (*traliccio in tubi d'acciaio*), sheet duralumin forward cowling/cockpit panels, plywood upper decking/dorsal *gobbo* ("hunchback") fairing, and doped-fabric aft fuselage flanks and control surfaces.
  - `structuralHealth = 2200.0`, `+3.5 / -1.5 g` bomber load envelope, `Vne = 500 km/h` IAS (`138.9 m/s`).
- **Mass Breakdown (SM.79-II Torpedo / Medium Bomber):**
  - Empty mass: **7,600 kg** (16,755 lb)
  - Internal fuel: **3,460 L** (**2,490 kg** at `0.72 kg/L` avgas) across self-sealing Semape rubberized center/inner-wing tanks (`selfSealing: true` on SM.79-II) plus auxiliary fuselage transfer tank. Normal tactical sortie fuel loaded to **1,950 kg** (~78% internal, matching standard loaded combat mass of **10,500 kg** with crew + defensive ammo + equipment; full internal fuel `2,490 kg` + torpedo brings takeoff mass to **11,300 kg** MTOW).
  - Fixed operational payload (5–6 crew, engine oil, 300× 12.7 mm forward + 1,000× 12.7 mm dorsal/ventral + 1,000× 7.7 mm waist ammo, radio, Jozza bombsight, external torpedo crutches): **950 kg**.
  - **Normal loaded combat mass:** **10,500 kg** (23,149 lb; wing loading **170.2 kg/m²**).
  - **Maximum takeoff weight (MTOW):** **11,300 kg** (24,912 lb; up to `12,300 kg` overload with twin torpedoes).

---

## 3. Tri-Motor Powerplants (`3×` Alfa Romeo 126 RC.34, ADR-0012)

- **Engines:** **`3×` Alfa Romeo 126 RC.34** (license-developed Bristol Pegasus derivative, 9-cylinder single-row air-cooled radial, `28.63 L` displacement, single-stage geared centrifugal supercharger, `coolingType: "air"`, `extinguisherType: "co2"`, `extinguisherCharges: 1` per engine).
- **Engine Indexing Order (matching `ju52-3m` ADR-0012 contract):**
  - `0 = centre` (`Propeller`): body `[+4.843, 0.000, 0.000]`
  - `1 = left` (`PropellerL`): body `[+3.113, -2.651, +0.560]`
  - `2 = right` (`PropellerR`): body `[+3.113, +2.651, +0.560]`
- **Ratings (per engine, `× 3` total):**
  - Takeoff (SL, 2,300 RPM): **780 hp** (`2,340 hp` combined)
  - Rated Combat Power @ **3,400 m** critical altitude (2,300 RPM): **750 hp** (`2,250 hp` combined)
  - Altitude power curve modeled (per engine): `780 hp` (SL), `765 hp` (1,500 m), `750 hp` (3,400 m), `705 hp` (4,000 m), `585 hp` (5,500 m), `445 hp` (7,000 m), `320 hp` (8,500 m).
- **Propellers:** `3×` **3.20 m** 3-blade SIAI / Alfa Romeo constant-speed metal propellers (clockwise viewed from cockpit, reduction gear ratio `0.655`, `propGovernorType: "hydromatic_double_acting"` with independent per-engine feathering).
- **Asymmetric / Engine-Out Handling:** Tri-motor layout gives benign single-engine-out yaw compared to twins: losing one outboard radial (`±2.651 m` arm) leaves `67%` total power (`1,500+ hp`), easily held with moderate rudder trim once the failed outboard propeller is feathered; losing the centre engine produces zero yaw asymmetry and allows sustained level flight on the two wing engines.

---

## 4. Flight Performance & Handling Targets

| Metric | Published (SM.79-II, 10,500 kg clean) | Validation Tolerance / Notes |
| --- | --- | --- |
| Max speed at sea level | **360 km/h** (194 kt) | `±3%` |
| Max speed at 4,000 m | **434 km/h** (234 kt / 120.6 m/s) | Clean, 10,500 kg (`±3%`) |
| Cruise speed | **360 km/h** (194 kt) | ~70% power at 4,000 m |
| Initial rate of climb (SL) | **~5.4 m/s** (~1,063 ft/min) | `4,000 m` in `13 min 15 s` (`±5%`) |
| Service ceiling | **7,000 m** (22,966 ft) | — |
| Clean stall speed (10,500 kg) | **~130 km/h** (70 kt / 36.1 m/s) | Handley Page slats aid benign stall (`±5%`) |
| Landing stall speed (flaps/slots) | **~110 km/h** (59 kt / 30.6 m/s) | Camber-changing flaps (`clFlapsPerUnit = 0.52`) |
| Dive speed limit ($V_{ne}$) | **500 km/h IAS** (138.9 m/s) | `+3.5 / -1.5 g` bomber envelope |
| Takeoff ground run | **~450–650 m** (normal loaded) | Wide `5.30 m` track; smooth tail-up rotation |

---

## 5. Armament, Crew Stations & Torpedo/Bomb Ordnance

- **Pilot-Fired Fixed Forward Armament (`aircraft.json`):**
  - **`1× 12.7 mm Breda-SAFAT`** (`beltId: "it-127-breda-safat"`, `300 rds`, `765 m/s`, `700 rpm`, `damage = 3.2`) mounted atop the forward dorsal *gobbo* fairing (`body [+1.150, 0.000, -1.665]`), firing cleanly over the `1.60 m`-radius centre propeller disc without synchronization gear.
- **5 Non-Pilot Crew Stations (`crew.json`, `gunners.json`, `sm79_stations.glb`, ADR-0046):**
  1. **`bombardier`** (`crew_bombardier`, ventral gondola forward prone bay, `body [-3.750, 0.000, +0.620]`): Italian **`Jozza` U.3** optical bombsight (`sightVariantId: "it-jozza-u3"`, `GoerzGv219` optical class) viewing through the forward glazed gondola window.
  2. **`dorsal_rear`** (`crew_dorsal`, aft dorsal *gobbo*, `body [-1.450, 0.000, -1.720]`): **`1× 12.7 mm Breda-SAFAT`** (`it-127-breda-safat`, `500 rds`, `RingAndBead`), covering the upper rear hemisphere (`az [118..242]`, `el [+2..+65]`) with vertical fin and D/F loop occlusion cones.
  3. **`ventral`** (`crew_bombardier` dual-role, aft ventral gondola, `body [-5.720, 0.000, +0.760]`): **`1× 12.7 mm Breda-SAFAT`** (`it-127-breda-safat`, `500 rds`, `RingAndBead`), covering the lower rear hemisphere (`az [125..235]`, `el [-55..-2]`).
  4. **`waist_left`** (`crew_waist_l`, port open waist hatch, `isOpenSlipstream: true`, `body [-5.950, -0.620, -0.575]`): **`1× 7.7 mm Breda-SAFAT`** (`it-77-breda-safat`, `500 rds`, `RingAndBead`, `az [-145..-35]`, `el [-35..+45]`) with wing/nacelle/tailplane occlusion cones.
  5. **`waist_right`** (`crew_waist_r`, starboard open waist hatch, `isOpenSlipstream: true`, `body [-5.950, +0.620, -0.575]`): **`1× 7.7 mm Breda-SAFAT`** (`it-77-breda-safat`, `500 rds`, `RingAndBead`, `az [35..145]`, `el [-35..+45]`) with wing/nacelle/tailplane occlusion cones.
- **Torpedo & Internal Bomb Loadouts (`loadouts.json`, Spec 0194 & ADR-0075):**
  - **`1xit-f200-torp`** (standard *Aerosiluranti* fit): `1× 450 mm Siluro F200` aerial torpedo (`900.0 kg`, `200 kg` Tritolital warhead, `40 kt` / `20.6 m/s` run, `3,000 m` range, drop envelope `<= 92 m/s`, `<= 110 m` AGL, `<= 18°` pitch, `<= 20°` bank) on the offset port belly semi-recessed crutch (`[+0.10, -0.34, +0.92]`, `releaseMode: "single"`).
  - **`2xit-f200-torp`** (heavy convoy overload): `2× Siluro F200` (`1,800 kg`) on port & starboard ventral belly crutches (`[+0.10, ±0.34, +0.92]`, `releaseMode: "single"`).
  - **`2xit-500m`**: `2× 500 kg` (`it-500m`, `1,000 kg`) internal vertical-cell fuselage bomb bay (`BombBayStyle.VerticalCells`).
  - **`5xit-250m`**: `5× 250 kg` (`it-250m`, `1,250 kg`) internal vertical-cell fuselage bomb bay.
  - **`12xit-100m`**: `12× 100 kg` (`it-100m`, `1,224 kg`) internal vertical-cell fuselage bomb bay.
