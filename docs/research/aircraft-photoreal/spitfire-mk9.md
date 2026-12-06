# Supermarine Spitfire LF Mk IX (`spitfire-mk9`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/spitfire-mk9/aircraft.json`):** Supermarine Spitfire LF Mk IX (low-altitude two-stage Rolls-Royce Merlin 66, four-blade Rotol propeller, C-wing with 2 × 20 mm Hispano Mk II + 4 × .303 Browning or E-wing late; current repo scheme: MK392 `JE-J`, 144 (RCAF) Wing, 83 Group, 2nd TAF, spring/June 1944; high-back fuselage with Mk II reflector sight).
- **Authoritative dimensions:** Span 11.23 m (36 ft 10 in), length 9.47 m (31 ft 1 in), height 3.86 m (12 ft 8 in, tail-down), wing area 22.49 m² (242.1 ft²).
- **Current repo state:** Best of the three legacy hero models (reworked to 36,437 tris, side/top IoU 0.9687 / 0.9773 against stretched Mk Vb drawing); still reads cartoonish because it is lofted from a Mk Vb 3-view stretched +0.35 m rather than a true Mk IX general arrangement, and surface detail/weathering is procedural rather than photo-verified PBR.

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **1** | Clean CC BY 4.0 highpoly mesh exists (`kryik1023`, 188k tris), but it is a **Mk Vb** (3-blade prop, short nose), plus cockpit-only CC BY scan/VR mesh; no genuine non-ripped Mk IX exterior under CC0/CC BY. |
| Drawings / blueprints | **1** | Only a CC0 **Mk Vb** 3-view (Marek Cel) and expired-Crown-copyright AP 1565J/P/L Pilot's Notes/maintenance text exist openly; no high-res PD/CC0 factory Mk IX 3-view with fuselage cross-sections verified online. |
| Photo coverage (PD/CC0/CC BY) | **2** | Strong period RAF PD photos (Normandy 1944, cockpit/wing/stance) and multiple CC BY 2.0/4.0 museum/airshow exterior angles (MH434, MJ755, EN398, RM927), but the best close-up walkaround (PH-OUQ) is CC BY-SA 4.0 and gear-bay/cowling-off CC BY detail is thin. |
| Colours & markings | **3** | RAF Day Fighter Scheme (BS 381C 241 Dark Green / Ocean Grey / BS 381C 637 Medium Sea Grey / Sky), Type C1/B roundels, fin flash, and June 1944 18-in invasion stripes fully standardised. |
| Surface detail data | **2** | AP 1565J & L (Vol. 1 / User Repair Manual) documents panel zones/repairs and access hatches, and CC BY/PD photos show cowling Dzuz fasteners and wing panel seams, but no open measured rivet map is freely archived. |
| Surviving airframes | **3** | Dozens of surviving original Mk IXs (static and airworthy) in accessible museums: MK356 (BBMF), MH434 (Duxford), MJ730 (Virginia), BR601 (Massachusetts), MJ755 (Hellenic AF Museum), MK912, TE566, etc. |
| **Total** | **12 / 18** | Strong colours, survivors, and good period/CC BY photos; main blockers for photoreal rebuild are a true PD/CC0 Mk IX factory 3-view + cross-sections and CC BY close-ups of gear bays / radiator baths / bare Merlin 66 cowl. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

> **Download note:** All Sketchfab models require a free Sketchfab user account to download (`needs account`). Formats available via Sketchfab include glTF/USDZ plus original upload format (typically `.blend`/`.fbx`/`.obj`).

| Candidate | Author | Licence (verbatim) | Poly count | Type | Completeness & Accuracy Notes |
| --- | --- | --- | --- | --- | --- |
| [Spitfire Highpoly](https://sketchfab.com/3d-models/spitfire-highpoly-36cffd3cb4094f6fb2cde882a89bd9a4) *(needs account)* | `kryik1023` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 188,116 faces / 195,093 verts | Hand-made (high-poly clay mesh for Sketchfab texturing challenge) | Visually inspected thumbnail: clean hard-surface mesh with crisp recessed panel lines, wing-root fairing, extended main/tail gear, canopy framing, 20 mm cannon blisters, exhausts, mast. **Major variant error:** **Mk Vb** (short single-stage Merlin nose, 3-blade propeller, single radiator bath, small rounded rudder), NOT Mk IX. Untextured (clay bake source). Note `noai` tag on page (applicable to AI dataset scraping, not human/open-source game modelling, though confirm with owner). |
| [Spitfire](https://sketchfab.com/3d-models/none-3e20bf74f3d448d8ae53616a2f15c8d8) *(needs account)* | `manilov.ap` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 27,907 faces / 13,267 verts | Hand-made | Generic mid-poly Spitfire; lacks Mk IX-specific accuracy and photoreal exterior detail. |
| [Supermarine Spitfire Mk.IIa](https://sketchfab.com/3d-models/none-a49be5ab6d624e75b55231948a31b1b3) *(needs account)* | `barking_dogo` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 41,750 faces / 21,874 verts | Hand-made | Author notes "This model have a few issues, so i give it away for free." Wrong variant (Mk IIa, 8 × .303 A-wing, 3-blade prop, single-stage Merlin). |
| [The Spitfire Cockpit experience](https://sketchfab.com/3d-models/the-spitfire-cockpit-experience-fff15c46761b43049520cca82b5b4334) *(needs account)* | `Alexios_Apokaukos` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 427,641 faces / 255,808 verts | Hand-made / VR museum asset | Cockpit/forward-section reference only (Mk IX cockpit interior); not a full exterior airframe. |

**Smithsonian Open Access / NASM 3D & NASA 3D & Wikimedia Commons 3D:** Checked — **no** Spitfire 3D scan or mesh exists in Smithsonian 3D (`3d.si.edu`), NASA 3D Resources, or Wikimedia Commons `.stl` files.

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| Marek Cel, *Supermarine Spitfire Mk Vb 3-view.svg* (Wikimedia Commons) | <https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk_Vb_3-view.svg> | **CC0 1.0 Universal** | Side and top vector line drawing (no front view, no fuselage cross-sections). **Variant gap:** Mk Vb (shorter single-stage Merlin nose; ~4 % length discrepancy vs published 9.12 m). Already used by repo with +0.35 m stretch. |
| Air Ministry, *A.P. 1565J, P & L — Pilot's Notes for Spitfire IX, XI & XVI* (2nd ed., 1944/1945) | <https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf> | **Public domain** (UK Crown Copyright expired 50 years post-publication, CDPA 1988 §163; 1944–1945 editions expired by 31 Dec 1995) | Operational specs, cockpit plates (Part V figs. 1–3), fuel/coolant/undercarriage schematics. No orthographic exterior 3-view or fuselage frame sections. |
| Air Ministry, *A.P. 1565J & L Vol. 1 (General & Technical / Erection & Maintenance)* & *Vol. 2 Part 3 (User Repair Manual)* (Dec 1944 / Mar 1945) | Archived on community mirrors (not directly mirrored on Archive.org under PD tag; wartime Air Ministry originals) | **Public domain** (UK Crown Copyright expired for 1944–1945 editions; verify edition date — 1952 reprint may have post-war revisions; note: third-party paywalled/Scribd hosts add platform terms — obtain raw PD facsimile) | Structural breakdown, rigging dimensions, cowling/panel/repair diagrams, undercarriage geometry, control-surface throws. **Gap:** Needs a verified open PD scan URL without account walls. |
| US War Department / Navy *U.S. Army-Navy Journal of Recognition* (May–Aug 1944, Internet Archive / Commons) | <https://commons.wikimedia.org/wiki/File:U.S._Army-Navy_Journal_Of_Recognition_-_1944_May,_June,_July,_August_(IA_USANJOR194405).pdf> | **Public domain** (US federal work, 17 U.S.C. § 105) | Low-res recognition notes on Spitfire IX identification features (longer nose, twin underwing radiators, 4-blade prop, pointed rudder). Not a precision CAD/modelling blueprint. |

**Drawing gap:** No verified, freely downloadable **Public Domain or CC0** high-resolution factory Supermarine Mk IX general-arrangement 3-view with fuselage cross-section lofting stations (e.g., Supermarine drawing sheets or measured Arthur Bentley drawings — Bentley's drawings are commercial/copyrighted and excluded).

---

## 3. Photographs (PD / CC0 / CC BY Only)

### Period WWII Photographs (Public Domain — Crown Copyright Expired / US Gov)
- **Normandy wing/cockpit/fuselage close-up (July 1944):** `File:Wing Commander J E 'Johnnie' Johnson, commanding No. 144 (Canadian) Wing, on the wing of his Supermarine Spitfire Mk IX with his Labrador retriever Sally, at Bazenville, Normandy, 31 July 1944. CL604.jpg` (2216×1772) — <https://commons.wikimedia.org/wiki/File:Wing_Commander_J_E_%27Johnnie%27_Johnson,_commanding_No._144_(Canadian)_Wing,_on_the_wing_of_his_Supermarine_Spitfire_Mk_IX_with_his_Labrador_retriever_Sally,_at_Bazenville,_Normandy,_31_July_1944._CL604.jpg> — **Public domain** (`PD-BritishGov`, RAF official photo CL 604). Shows authentic MK392 `JE-J` wing-root fairing, invasion stripes, exhaust staining, canopy frame, and painted finish.
- **Cockpit / windscreen / Ferranti sight (Normandy, Aug 1944):** `File:Ferranti Mark IID gyroscopic gunsight mounted in a Supermarine Spitfire Mk IX of No. 127 Wing RAF at B2-Bazenville, Normandy, 17 August 1944. CL854.jpg` (1772×1839) — <https://commons.wikimedia.org/wiki/File:Ferranti_Mark_IID_gyroscopic_gunsight_mounted_in_a_Supermarine_Spitfire_Mk_IX_of_No._127_Wing_RAF_at_B2-Bazenville,_Normandy,_17_August_1944._CL854.jpg> — **Public domain** (`PD-BritishGov`). Windscreen framing, armoured glass, coaming.
- **Wing/cockpit side (Jan 1943):** `File:Group Captain A.G. 'Sailor' Malan on the wing of Squadron Leader Hugo 'Sinker' Armstrong's Spitfire Mk IX at Biggin Hill, 2 January 1943 CH8108.jpg` (1772×2413) — <https://commons.wikimedia.org/wiki/File:Group_Captain_A.G._%27Sailor%27_Malan_on_the_wing_of_Squadron_Leader_Hugo_%27Sinker%27_Armstrong%27s_Spitfire_Mk_IX_at_Biggin_Hill,_2_January_1943_CH8108.jpg> — **Public domain** (`PD-BritishGov`).
- **Cockpit/canopy/upper cowl (Feb 1943):** `File:Wing Commander Richard 'Dickie' Milne in the cockpit of his Spitfire Mk IX at Biggin Hill, February 1943. CH8656.jpg` (1772×2313) — <https://commons.wikimedia.org/wiki/File:Wing_Commander_Richard_%27Dickie%27_Milne_in_the_cockpit_of_his_Spitfire_Mk_IX_at_Biggin_Hill,_February_1943._CH8656.jpg> — **Public domain** (`PD-BritishGov`).
- **601 Sqn Venafro (May 1944):** `File:A ground crewman helps a pilot into the cockpit of a Supermarine Spitfire Mark VIII of No. 601 Squadron RAF at Venafro, Italy, May 1944. CNA2829.jpg` — **Public domain** (`PD-BritishGov`, RAF official photo CNA 2829; already cited in `aircraft-references.md`).

### Museum & Airshow Walkaround Photographs (PD / CC0 / CC BY)
- **Front/port 3/4 high-res (MH434, Duxford):** `File:Red Arrows Formation with Supermarine Spitfire IX MH434 Duxford Flying Finale 2024 01.jpg` (5557×3710) — <https://commons.wikimedia.org/wiki/File:Red_Arrows_Formation_with_Supermarine_Spitfire_IX_MH434_Duxford_Flying_Finale_2024_01.jpg> — **CC BY 4.0** (Julian Herzog). Crisp in-flight airframe lines, underside radiators, wing planform.
- **LF Mk IX exterior (high-res):** `File:Spitfire LF-Mk-IX (7177609213).jpg` (5616×3744) — <https://commons.wikimedia.org/wiki/File:Spitfire_LF-Mk-IX_(7177609213).jpg> — **CC BY 2.0** (happy days photos and art).
- **Mk IX exterior angles (Tony Hisgett):**
  - `File:Spitfire Mk IX (42690941022).jpg` (4946×3424) — <https://commons.wikimedia.org/wiki/File:Spitfire_Mk_IX_(42690941022).jpg> — **CC BY 2.0**.
  - `File:Supermarine Spitfire Mk IX (40929727970).jpg` (4400×2455) — <https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk_IX_(40929727970).jpg> — **CC BY 2.0**.
- **Mk IXc HAF MJ755 (4-angle set, high-res):**
  - `File:HAF MJ755 (55290948360).jpg` (3600×2400) — <https://commons.wikimedia.org/wiki/File:HAF_MJ755_(55290948360).jpg> — **CC BY 4.0**.
  - `File:HAF MJ755 (55290948350).jpg` (3200×2400) — <https://commons.wikimedia.org/wiki/File:HAF_MJ755_(55290948350).jpg> — **CC BY 4.0**.
  - `File:HAF MJ755 (55290781034).jpg` (3000×2000) — <https://commons.wikimedia.org/wiki/File:HAF_MJ755_(55290781034).jpg> — **CC BY 4.0**.
  - `File:HAF MJ755 (55290105646).jpg` (2500×2500) — <https://commons.wikimedia.org/wiki/File:HAF_MJ755_(55290105646).jpg> — **CC BY 4.0**.
- **Mk IXc / LF IX (RM927 `3R-X`):** `File:Spitfire F-AYXX (RM927 3R-X).jpg` (4839×3226) — <https://commons.wikimedia.org/wiki/File:Spitfire_F-AYXX_(RM927_3R-X).jpg> — **CC BY 4.0**.
- **Mk IX EN398 Coningsby:** `File:EN398 VS Spitfire IX FSM Coningsby 270825.jpg` (3006×1722) — <https://commons.wikimedia.org/wiki/File:EN398_VS_Spitfire_IX_FSM_Coningsby_270825.jpg> — **CC BY 4.0**.
- **G-LFIX Flying Legends 2016:** `File:Supermarine Spitfire IX G-LFIX - Flying Legends 2016 (28123071802).jpg` (3250×2437) — <https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_IX_G-LFIX_-_Flying_Legends_2016_(28123071802).jpg> — **CC BY 2.0** (wallycacsabre).
- **Geoff J Mckay Mk IX:** `File:Supermarine Spitfire Mk IX - Flickr - Geoff J Mckay.jpg` (5222×3470) — <https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk_IX_-_Flickr_-_Geoff_J_Mckay.jpg> — **CC BY 2.0**.
- **Malcolm-hood Mk IX (Kbely Museum, Prague):** `File:Kbely museum spitfire 310.jpg` — <https://commons.wikimedia.org/wiki/File:Kbely_museum_spitfire_310.jpg> — **Public domain** (Jan Suchý).
- **Malta Memorial Hangar Mk IX:** `File:Supermarine Spitfire Mk. IX in the Air Battle of Malta Memorial Hangar.jpg` (1250×830) — <https://commons.wikimedia.org/wiki/File:Supermarine_Spitfire_Mk._IX_in_the_Air_Battle_of_Malta_Memorial_Hangar.jpg> — **CC BY 2.0**.

**Photo gaps (PD/CC0/CC BY):**
- Close-up **open wheel wells** (main leg retraction bay, hydraulic lines, inner leg door geometry).
- Close-up **bare Merlin 66 engine with upper/side cowlings removed** (bearer frame, intercooler header tank, plumbing).
- Close-up **underwing radiator bath & oil cooler** interior shutters/matrices and **fishtail/tubular ejector exhaust stacks** under CC BY/CC0 (the best existing Commons walkaround, Ad Meskens's PH-OUQ series, is CC BY-SA 4.0 and must be excluded).

---

## 4. Colours and Markings (Mid-1944 Western Europe / Normandy)

- **Official scheme:** **RAF Day Fighter Scheme** (Air Ministry Order A.664/41, effective August 1941 through 1945):
  - **Upper surfaces (disruptive pattern A/B):**
    - **Dark Green:** MAP Dark Green ≈ BS 381C No. 241 (approx. FS 34079; Munsell `2.3GY 5.1/3.9`; approx. sRGB `#3F4A32`).
    - **Ocean Grey:** MAP Ocean Grey ≈ BS 381C No. 629 / FS 36152–35237 (Munsell `8.6B 4.2/2.0`; approx. sRGB `#566872`).
  - **Lower surfaces:** **Medium Sea Grey** — MAP Medium Sea Grey ≈ BS 381C No. 637 (approx. FS 36270; Munsell `5.0PB 5.3/1.6`; approx. sRGB `#7B888D`).
  - **Spinner & rear fuselage band (18 in wide ahead of tailplane):** **Sky (Type S)** — BS 381C No. 210 (approx. FS 34424; pale duck-egg green).
  - **Wing leading-edge ID stripe:** **Identification Yellow** (BS 381C No. 356, 4 in deep along outer wing leading edges from cannon bay outboard).
- **National insignia (1944 standard, AMO A.664/41 + May 1942 Type C revision):**
  - **Fuselage:** **Type C1** roundel, 36 in outer diameter, concentric ratio **3 : 4 : 8 : 9** (12 in dull red : 16 in white : 32 in dull blue : 36 in yellow).
  - **Upper wings:** **Type B** roundel (red/blue, 56 in standard on Spitfire wings, ratio 2 : 5).
  - **Lower wings:** **Type C** roundel (32 in, ratio 3 : 4 : 8, no yellow border) — frequently partially overpainted or omitted during full invasion-stripe period.
  - **Fin flash:** **Type C** (24 in high × 27 in wide, vertical stripes 11 in red leading / 2 in white / 11 in blue — or 24 × 24 in depending on batch; confirm against period photo CL 604 for MK392).
- **Squadron codes & serials:**
  - Squadron codes in **Sky** (24–30 in high, 4 in stroke), centred on mid-fuselage height. Serial number (8 in black) aft of the Sky band on the rear fuselage (e.g., `MK392` or representative generic serial).
- **Invasion stripes (SHAEF/AEAF order, 6 June 1944):**
  - Five alternating **18-in** bands (White–Black–White–Black–White, total 90 in) wrapped around the rear fuselage (stopping ahead of the tailplane, masking/leaving the serial box) and chordwise around both upper and lower wings inboard of the roundels. Note: upper-wing and upper-fuselage stripes were ordered removed on 6 July 1944 (lower surfaces retained until late 1944/Jan 1945).
- **Airframe stencils:** Red dotted **NO STEP** walkway lines inboard on both wing roots; **DTD 517 / 100 OCTANE** filler ring on upper nose ahead of windscreen; trestle/jacking points (`TRESTLE HERE`) on aft fuselage; **FIRST AID** red cross on port aft fuselage; W/T / camera-gun / oxygen / glycol filler markings.

---

## 5. Surface Detail Data (Panels, Rivets, Fasteners)

- **Construction:** All-metal stressed-skin Alclad monocoque fuselage and semi-monocoque elliptical wings (flush-riveted ahead of main spar and over forward fuselage; domed/mushroom rivets aft of main spar and on rear fuselage aft of cockpit bulkhead).
- **Key visible exterior features:**
  - **Engine cowling:** Removable top, starboard, port, and lower panels secured by conspicuous **Dzus quarter-turn slotted fasteners** along the firewall frame and side longerons; prominent 2-stage Merlin 66 longer nose with slight upper cowl bulge and half-round chin carburettor air scoop.
  - **Wing panels:** Large gun-bay access panels outboard of main undercarriage bays (C-wing: single Hispano cannon fairing inboard + stub/plug outboard; E-wing: outboard 20 mm + inboard .50 Browning port); red doped fabric patches over gun muzzles on operational aircraft; flush-riveted D-nose leading edge; piano hinges on ailerons and split landing flaps.
  - **Exhausts:** Six individual tubular ejector stubs per side (`fishtail` on early Mk IX, cylindrical/flared ejector stubs on mid/late 1944 LF Mk IX), heavy matte soot/lead-grey exhaust staining sweeping aft over wing root and fuselage sides.
  - **Primary source:** *AP 1565J & L Vol. 1 & Vol. 2 (User Repair Manual)* contains station/frame numbers and removable panel diagrams; **no** freely hosted PD/CC0 measured rivet-line blueprint sheet was found online (the repo currently consulted Eduard kit instructions 8281 p. 18, which is copyrighted and cannot be redistributed/copied).

---

## 6. Surviving Airframes (Exact Variant: Mk IX)

| Serial | Variant | Museum / Operator | Location | Notes |
| --- | --- | --- | --- | --- |
| **MK356** | LF Mk IXe | RAF Battle of Britain Memorial Flight (BBMF) | RAF Coningsby, UK | Combat veteran (No. 443 Sqn RCAF, Normandy D-Day), airworthy. |
| **MH434** | LF Mk IXb | Old Flying Machine Company | IWM Duxford, UK | Original unmodified 1943 Vickers-built airframe, airworthy, heavily photographed. |
| **MJ730** | LF Mk IX | Military Aviation Museum | Virginia Beach, VA, USA | Combat veteran (>100 sorties RAF/RCAF), airworthy. |
| **BR601** | F Mk IX | American Heritage Museum | Hudson, MA, USA | Early Mk IX combat veteran (116 missions), static display. |
| **MJ755** | LF Mk IXc | Hellenic Air Force Museum | Tatoi / Dekeleia, Greece | Restored to flight; CC BY 4.0 walkaround photos on Commons. |
| **EN398** | F Mk IX | RAF Museum / BBMF reference | UK | Historic J.E. Johnson airframe (replica/composite display at Coningsby). |
| **TE566 / SL633** | LF Mk IXe | National Czech / Prague Kbely (`SL633` / `TE565` display) | Prague, Czechia | Malcolm-hood fit; PD photo on Commons. |

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | URL | Reason Excluded |
| --- | --- | --- |
| `Spitfire F Mk IX (War Thunder)` & `Spitfire LF Mk IX (War Thunder)` by `KojfDiscord` (Sketchfab) | <https://sketchfab.com/3d-models/spitfire-f-mk-ix-war-thunder-711a88c98f624016894b27d241864eb5> / `...731482589659448faf852f98f525f446` | **Ripped game asset (War Thunder / Gaijin)** — uploader clicked CC BY 4.0 without rights. Strictly forbidden. |
| `Antwerp Supermarine Spitfire Mk IX PH-OUQ` walkaround (Ad Meskens, Wikimedia Commons) | <https://commons.wikimedia.org/wiki/File:Antwerp_Supermarine_Spitfire_Mk_IX_PH-OUQ_01.jpg> (series 01–20) | **CC BY-SA 4.0** — ShareAlike excluded by brief. |
| `File:Spitfire MKIX.jpg` (B. Huber) & `Spitfire_LF_IX_MK_732` (RAFMACHEM) drawings on Commons | <https://commons.wikimedia.org/wiki/File:Spitfire_MKIX.jpg> | **CC BY-SA 3.0** — ShareAlike excluded. |
| `Grace Spitfire ML407 Duxford 2006` & `BBMF RAF Coningsby` (Geograph) on Commons | Various Commons files | **CC BY-SA 4.0 / CC BY-SA 2.0** — ShareAlike excluded. |
| `Triumph Spitfire MKIII` by `Alexios_Apokaukos` (Sketchfab) | <https://sketchfab.com/3d-models/triumph-spitfire-mkiii-9c5c1a73f65046459051f9d0bf1132a0> | Sports car, not an aircraft. |
| Imperial War Museums portal downloads (`iwm.org.uk`) | <https://www.iwm.org.uk/collections> | **IWM Non-Commercial Licence** on portal downloads; use only Commons `PD-BritishGov` verified copies. |
| The Spitfire Site (`spitfiresite.com`), Arthur Bentley drawings, Eduard kit PDFs | Various | **All Rights Reserved / commercial copyright** — excluded. |
| `Spitfire-mk-vb` by `philano` (Sketchfab) | <https://sketchfab.com/3d-models/spitfire-mk-vb-3dea1c02e15f4337892f482cbfc41a4a> | Wrong variant (Mk Vb), spinning disc artifact, lower fidelity than `kryik1023`. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **True Mk IX PD/CC0 factory 3-view + fuselage cross-sections:** Current loft stretches a CC0 Mk Vb drawing (+0.35 m) with no front view or cross-sections. Need an openly licensed Mk IX general arrangement (or measured museum photogrammetry/drawings from a surviving Mk IX like MH434 / MK356).
2. **PD/CC0/CC BY close-up detail photography:** Missing open wheel wells, radiator/oil-cooler interiors, bare Merlin 66 engine bay, and close-up wing/cowl rivet photography (existing repo relied on CC BY-SA PH-OUQ photos).
3. **Open-licensed panel/rivet map:** Need an unencumbered scan of *AP 1565J & L* Vol. 1/2 structural/panel sheets (raw PD Air Ministry 1944–1945 facsimile) so panel lines and Dzus fastener positions do not rely on copyrighted kit sheets.
