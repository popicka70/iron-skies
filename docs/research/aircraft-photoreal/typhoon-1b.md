# Hawker Typhoon Mk Ib (`typhoon-1b`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/typhoon-1b/aircraft.json`):** Hawker Typhoon Mk Ib (late-production Normandy 1944 fit: Napier Sabre IIA/IIB H-24 engine, 4-blade de Havilland 14 ft prop, sliding teardrop **bubble canopy** replacing early car-door hood, **enlarged Tempest-type horizontal tailplane**, deep chin radiator bath, 4 × 20 mm Hispano Mk II wing cannons, optional 8 × RP-3 60 lb rocket rails; current repo scheme: `198 Sqn` `TP-V` `MN526`, 2nd TAF, ALG B.10 Plumetot, June–July 1944, RAF Day Fighter Scheme with full invasion stripes).
- **Authoritative dimensions:** Span 12.674 m (41 ft 7 in), length 9.73 m (31 ft 11½ in), height 4.66 m (15 ft 4 in), wing area 25.92 m² (279 ft²).
- **Current repo state:** Rebuilt from the CC BY 4.0 `manilov.ap` 3D base mesh (`art/reference-models/tempest-manilov/source/tempest.zip` -> `tempest.WRL`) in `tools/blender/build_typhoon.py` + `tools/blender/build_typhoon_skin.py` (3D-model-only pipeline; early FM 30-30 car-door card and old fishbowl `blueprint.json`/`profiles.json` dropped), adapting the sleek `kab_G_G01` 3D bubble canopy and Hawker fuselage/hardware into Hawker Typhoon Mk Ib proportions with thick NACA 2219→2213 wings, 4× protruding 20 mm Hispano Mk II cannons + recoil springs, deep Sabre IIA chin radiator + louvers, 12× exhaust stubs, shorter rounded Typhoon tailplane & fin, Dowty gear, and 4K/2K procedural PBR textures (`198 Sqn` `TP-V` `MN526`).

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **0** | **Zero** Hawker Typhoon 3D models exist under PD/CC0/CC BY on Sketchfab, Smithsonian 3D, NASA 3D, or Commons (search returned only Hawker Tempest models). |
| Drawings / blueprints | **1** | Only the PD **FM 30-30 (April 1943, p. 85)** early car-door/3-blade/small-tail Typhoon I recognition card exists openly; **AP 1804A** Pilot's Notes (expired UK Crown Copyright) lacks orthographic 3-views; no PD/CC0 late-1944 bubble-canopy Typhoon Ib factory GA online. |
| Photo coverage (PD/CC0/CC BY) | **3** | **52 accepted PD/CC0/CC BY** files on Commons: super-crisp Normandy June–July 1944 RAF official PD photos (`CL 570` 3508×2417, `CL 157` 3508×2394 loading RP-3 rockets, `CH 18509`, `CH 11578`, `CH 9824`, `CH 18112`, `CL 3979`), plus **CC BY 2.0** shots of sole survivor `MN235` (3821×1506) and bare Napier Sabre IIA engine (5616×3744!). |
| Colours & markings | **3** | RAF Day Fighter Scheme (BS 381C 241/629/637), Sky spinner & rear band, full June 1944 18-in invasion stripes (note: Typhoons ALSO wore earlier black/white underwing ID stripes in 1943 — distinct from 1944 Overlord stripes!), Type C1/B roundels, 2nd TAF codes & stencils fully documented. |
| Surface detail data | **2** | Excellent wartime PD close-ups (`CL 157` rocket loading, `CL 570` scramble) and `MN235` (CC BY 2.0) show the unique **mixed construction** (removable Dzus-fastened side access panels over tubular steel forward frame, monocoque rear fuselage with **20 raised vertical structural fishplates** around the tail transport joint!), though no open PD AP 1804A Vol. 1 structural blueprint is freely hosted. |
| Surviving airframes | **1** | Only **one complete original airframe survives worldwide**: **MN235** at the **RAF Museum London (Hendon)** (an authentic late-1944 bubble-canopy Mk Ib!). No airworthy examples exist (Hawker Typhoon Preservation Group rebuild `RB396` is in progress). |
| **Total** | **10 / 18** | Superb wartime Normandy PD photos + bare Sabre engine shot + authentic sole survivor `MN235`, but **zero 3D candidates**, only an early-block recognition card for blueprints, and only 1 complete surviving airframe. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

**None.** Sketchfab CC0/CC BY search returned zero Hawker Typhoon meshes (only Hawker Tempest II by `mgg8` and `Tempest` by `manilov.ap`, which have a completely different thin laminar wing and longer fuselage). Smithsonian 3D, NASA 3D, and Wikimedia Commons 3D have zero Typhoon models.

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| US War Department **FM 30-30 / BUAER 3** (April 1943, p. 85), *Typhoon I recognition card* | <https://www.ibiblio.org/hyperwar/NHC/NewPDFs/USN/ONI%20Recognition%20Manuals%20and%20other%20material/ONI%20FM%2030-30.Recognition.Pictorial.Manual.Aircraft.pdf> | **Public domain** (US federal work, 17 U.S.C. § 105) | Historical reference only (dropped from repo in favour of 3D-model-only `tempest.WRL` rebuild): depicted early car-door canopy, 3-blade prop, and smaller original tailplane, not the late-1944 bubble canopy Mk Ib. |
| Air Ministry **A.P. 1804A-P.N.** (*Pilot's Notes for Typhoon Marks IA & IB*, 2nd ed. Nov 1943) & **A.P. 1804A Vol. 1** (*Maintenance Manual*) | Historical Air Ministry publications (free raw PD facsimile needed; commercial hosts excluded) | **Public domain** (UK Crown Copyright expired 50 years post-publication, 1943–1944 editions expired by 1994–1995) | Cockpit, Sabre IIA controls, RP-3 rocket/bomb installations, fuel/hydraulic/structural maintenance diagrams in Vol. 1. |
| Luftwaffe intelligence manual *Die Kriegsflugzeuge der Feindmächte, Teil I* (Nov 1943, Archive.org) | <https://archive.org/details/die-kriegsflugzeuge-der-feindmachte-teil-i-grossbritannien-und-usa-november-1943> | Wartime anonymous intelligence manual (1943) | Recognition sketches only (early car-door Typhoon); not a modelling blueprint. |

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **Sole surviving Typhoon Mk Ib `MN235` (RAF Museum Hendon, 3821×1506):** `File:MN235 Hawker Typhoon.jpg` — <https://commons.wikimedia.org/wiki/File:MN235_Hawker_Typhoon.jpg> — **CC BY 2.0**. Clean side profile of a genuine bubble-canopy, 4-blade Mk Ib with invasion stripes and rocket rails.
- **Bare Napier Sabre IIA engine close-up (5616×3744!):** `File:Napier Sabre II A Engine from Hawker Typhoon or Tempest (7326244724).jpg` — <https://commons.wikimedia.org/wiki/File:Napier_Sabre_II_A_Engine_from_Hawker_Typhoon_or_Tempest_(7326244724).jpg> — **CC BY 2.0**. Ultra-sharp exhaust banks, H-24 cylinder blocks, accessories.
- **Normandy 1944 RAF Official PD Photos (ultra-high-res):**
  - `File:A pilot of No. 175 Squadron RAF scrambles to his waiting Hawker Typhoon Mk IB fighter-bomber at Le Fresne-Camilly in Normandy, 24 July 1944. CL570.jpg` (3508×2417) — <https://commons.wikimedia.org/wiki/File:A_pilot_of_No._175_Squadron_RAF_scrambles_to_his_waiting_Hawker_Typhoon_Mk_IB_fighter-bomber_at_Le_Fresne-Camilly_in_Normandy,_24_July_1944._CL570.jpg> — **Public domain** (`PD-BritishGov`). Shows bubble canopy, 4-blade prop, chin radiator, invasion stripes, dusty Normandy weathering.
  - `File:Ground crews loading 3-inch rocket projectiles onto a Hawker Typhoon Mk IB of No. 247 Squadron RAF at B2-Bazenville, Normandy, 15 June 1944. CL157.jpg` (3508×2394) — <https://commons.wikimedia.org/wiki/File:Ground_crews_loading_3-inch_rocket_projectiles_onto_a_Hawker_Typhoon_Mk_IB_of_No._247_Squadron_RAF_at_B2-Bazenville,_Normandy,_15_June_1944._CL157.jpg> — **Public domain** (`PD-BritishGov`). Unbeatable close-up of thick wing leading edge, 4 × Hispano fairings, underwing RP-3 rails, main wheel/strut, and invasion stripes.
  - `File:Hawker Typhoon Squadron 137 Eindhoven.jpg` (2498×1045) — **CC0**.
  - `File:Royal Air Force 1939-1945- Fighter Command CH18509.jpg` (2480×1713), `CH11578.jpg` (2459×1772), `CH9824.jpg` (2280×1772), `CH18112.jpg` (1748×2044), `CH12253.jpg`, `CL3979.jpg` — **Public domain** (`PD-BritishGov`).
  - `File:Hawker Typhoon Mk IB loaded with rocket projectiles and fuel tanks.jpg` (1300×928) — **Public domain**.

**Photo gaps:** Modern high-res **CC0/CC BY** multi-angle walkaround of `MN235` at Hendon covering the **rear fuselage tail-joint fishplates**, **inside the chin radiator duct & shutter**, **main wheel wells**, and **overhead/wing-top panels**.

---

## 4. Colours and Markings (June–July 1944, 2nd TAF Normandy)

- **Official scheme:** **RAF Day Fighter Scheme** — MAP Dark Green (BS 381C 241) / Ocean Grey (BS 381C 629) upper over Medium Sea Grey (BS 381C 637) lower; Sky (BS 381C 210) spinner and 18-in rear fuselage band; 4-in Identification Yellow wing leading-edge strips.
- **Invasion stripes (June 1944):** Five 18-in W/B/W/B/W bands around rear fuselage (serial `MN526` masked in a Medium Sea Grey/camo box below the tailplane line!) and chordwise around both wings inboard of roundels. *(Note: Distinguish June 1944 five-band Overlord stripes from the earlier 1943 black/white four-band underwing Typhoon recognition stripes used to avoid confusion with Fw 190s!)*
- **National insignia:** Type C1 fuselage roundel (36 in), Type B upper wing roundel (56 in), Type C lower wing roundel, Type C fin flash; Sky squadron codes (`TP-V`).
- **Stencils:** Prominent `NO STEP` walkways over thick wing roots, `DTD` / `100 OCTANE` nose/wing tank fillers, cannon bay access lettering, jacking/trestle points, and heavy oily/sooty Sabre exhaust streaks along lower fuselage sides.

---

## 5. Surface Detail Data

- **Distinctive Typhoon structural features (essential for photorealism):**
  - **20 external fishplate reinforcement straps:** Following wartime tail-separation failures, ALL operational Mk Ib Typhoons had **20 riveted external metal fishplates** ringing the aft fuselage transport joint just ahead of the tailplane! Leaving these out makes a Typhoon look immediately fake.
  - **Forward fuselage removable access panels:** Hawker's tubular-steel forward structure was covered by large flat/gently-curved removable Alclad side cowling panels with prominent Dzus fasteners and subtle panel-fit oil-canning.
  - **Thick NACA 2219/2213 wing:** Very thick wing root (19.5 % chord!) with large top gun-bay access panels for the 4 × 20 mm Hispanos and **four prominent protruding barrel fairings** on the leading edge, plus 8 underwing Mk I/Mk III steel rocket rails with pig-tail ignition leads.
  - **Massive chin radiator bath:** Deep, gaping rectangular/rounded chin intake directly under the spinner housing the coolant radiator + oil cooler + internal carburettor intake mesh, with a large trailing exit flap.
  - **12 stub exhausts per side** (two rows of 6 from the H-24 Napier Sabre, covered by a horizontal anti-glare strip / flame shroud).

---

## 6. Surviving Airframes (Exact Variant: Mk Ib)

- **MN235** (Hawker Typhoon Mk Ib, Gloster-built early 1944): **Royal Air Force Museum London (Hendon), UK** — the **ONLY complete surviving original Hawker Typhoon in the world** (bubble canopy, 4-blade prop, Tempest tailplane, rocket rails).
- *(Partial/in-progress)* **RB396** (Hawker Typhoon Preservation Group, UK) — fuselage rear/components under long-term restoration to flight.

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `Hawker Typhoon.svg`, `Double-Split Brake Flaps.png`, `Napier Momentum Air Filter` (Commons, 21 excluded files) | **CC BY-SA 3.0 / 4.0** — ShareAlike excluded. |
| `Hawker Tempest II` (`mgg8`, CC0) & `Tempest` (`manilov.ap`, CC BY) | Different aircraft (Tempest II radial / Tempest V thin wing & longer fuselage). |
| Commercial manual portals (`Flight Manuals Online`, `Scribd` paywall) | Paywalled/commercial; excluded. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **PD/CC0 factory late-Mk Ib 3-view & cross-sections** (the FM 30-30 card is an early car-door/3-blade/small-tail Typhoon I).
2. **Free raw PD facsimile of AP 1804A Vol. 1** (for fuselage fishplate spacing, thick-wing gun-bay panels, and chin radiator duct geometry).
3. **CC0/CC BY walkaround photography of `MN235` at RAF Museum Hendon** (especially wheel wells, chin radiator internals, tail fishplates, and rear 3/4 angles).
