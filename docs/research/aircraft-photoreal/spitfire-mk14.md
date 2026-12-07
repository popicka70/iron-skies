# Supermarine Spitfire F Mk XIVe (`spitfire-mk14`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/spitfire-mk14/aircraft.json`):** Supermarine Spitfire F Mk XIVe (Rolls-Royce Griffon 65 V-12 with characteristic **twin upper rocker-cover cam bulges**, 5-blade Rotol 10 ft 5 in CCW propeller, deeper symmetrical twin underwing radiators, **enlarged broad-chord fin & rudder**, cut-down rear fuselage with **360° clear-view teardrop bubble canopy**, full-span E-wing with 2 × 20 mm Hispano Mk II + 2 × .50 M2 Browning; current repo scheme: `NH915` `EB-H`, No. 41 Sqn RAF, 2nd TAF, Celle, May 1945).
- **Authoritative dimensions:** Span 11.23 m (36 ft 10 in), length 9.96 m (32 ft 8 in), height 3.86 m (12 ft 8 in, tail-down), wing area 22.49 m² (242.1 ft²).
- **Current repo state:** Lofted from low-res (~24 px/m) FM 30-30 Supplement Two sheet 199 (side/top/front IoU 0.953/0.964/0.930, 21,584 tris); Griffon nose rocker bulges, 5-blade spinner/blade root, teardrop canopy rails, and surface finish are coarse/cartoonish.

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **0** | No clean non-ripped CC0/CC BY Mk XIV mesh: Sketchfab's two Mk XIVs (`KojfDiscord`) are **War Thunder rips** (excluded), and `atombits_model`'s 1.53M-face `"Spitfire with Cockpit & Engine"` is a kitbash of 3 unverified upstream files (provenance unclear — excluded until audited). |
| Drawings / blueprints | **1** | Only the low-resolution (~24 px/m) PD **FM 30-30 Supplement Two sheet 199** (1000×652 px) and expired-Crown-copyright **AP 1565T & W** Pilot's Notes exist openly; no high-res PD/CC0 factory Mk XIVe 3-view with Griffon cowling sections. |
| Photo coverage (PD/CC0/CC BY) | **2** | Good **Public Domain** RAF wartime photos (`CH 18430` at 5054×4011, `CL 1718`, `CL 1675`, `CL 826`, `CH 18184`) and **CC BY 2.0** museum shots (`MV370` FR.XIVc at Hannover Museum, 3668×2044; Manchester MOSI); however, bubble-canopy XIVe multi-angle CC BY walkarounds & close-ups are sparse (most airshow XIVe shots like `MV268` are CC BY-SA). |
| Colours & markings | **3** | RAF Day Fighter Scheme (BS 381C 241 Dark Green / Ocean Grey / BS 381C 637 Medium Sea Grey), Sky spinner/18-in band (note: late-1944/1945 2nd TAF orders removed Sky bands/spinners on some units — check per date!), Type C1/B roundels, fin flash, and underwing-only stripes (post-Jan 1945) well documented. |
| Surface detail data | **1** | Griffon cowling cam-cover bulges, enlarged symmetrical underwing radiators, E-wing gun bays, and teardrop canopy rails are identifiable from wartime PD photos, but no open PD maintenance/structural drawing set (AP 1565T Vol. 1) with panel/rivet maps is freely archived online. |
| Surviving airframes | **3** | Several intact original Mk XIVs exist (static & airworthy): `RM689` (`G-MXIV`), `MV268` (`JE-J`), `NH749`, `MV370` (Hannover-Laatzen Museum), `SG-55` (Royal Military Museum Brussels), `RN201`, `NH904`. |
| **Total** | **10 / 18** | **Low readiness today.** Zero clean 3D base, only a 24 px/m recognition card for blueprints, and sparse CC BY close-up walkaround coverage of a bubble-canopy XIVe. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

No verified, unencumbered PD/CC0/CC BY 3D exterior model of the Spitfire Mk XIV exists.
- *Flagged / excluded for unverified provenance:* [Spitfire with Cockpit & Engine -High Quality](https://sketchfab.com/3d-models/spitfire-with-cockpit-engine-high-quality-c73121d4f2c741c882f6db710ce59cc2) by `atombits_model` (1,530,519 faces, labelled CC BY 4.0) visually depicts a 5-blade Griffon Spitfire XIV (`RM619` `AP-D`) with transparent nose and engine inside, **but** its description states `"Asset from three source file below"` and `"Use Blender Copilot"` — upstream source licences/provenance are not guaranteed free of War Thunder rips or CC BY-SA/NC components. **Excluded until all three upstream sources are individually audited.**

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| US War Dept **FM 30-30 / BUAER 3 Supplement Two** (Aug 1944), Sheet 199 `"SPITFIRE XIV"` | <https://www.maritime.org/doc/id/fm30-30-air/img/sheet199.jpg> (committed in `docs/art/reference/spitfire-mk14/`) | **Public domain** (US federal work, 17 U.S.C. § 105) | 1000×652 px solid silhouette card (~24 px/m; plan is 7.6 % short in length and must be stretched to 9.96 m). Too coarse for photoreal cowling cross-sections or rocker-cover bulges. |
| Air Ministry **AP 1565T & W — P.N.** (*Pilot's Notes for Spitfire XIV & XIX*, April/June 1944 & 1945 editions) | Community/web mirrors (e.g., Stephen Taylor Historian / archival scans; avoid paywalled Scribd/Flight Manuals Online) | **Public domain** (UK Crown Copyright expired 50 years post-publication for 1944–1945 editions, CDPA 1988 §163; verify edition is ≤1945 or ≤1975) | Cockpit Part V diagrams, Griffon 65 controls, weights, dimensions, handling. No exterior orthographic 3-view. |

**Drawing gap:** No high-resolution PD/CC0 factory Supermarine Mk XIVe 3-view or Griffon cowling station drawings are freely hosted online.

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **Wartime RAF official high-res Mk XIV (5054×4011!):** `File:Aircraft of the Royal Air Force, 1939-1945- Supermarine Spitfire. CH18430.jpg` — <https://commons.wikimedia.org/wiki/File:Aircraft_of_the_Royal_Air_Force,_1939-1945-_Supermarine_Spitfire._CH18430.jpg> — **Public domain** (`PD-BritishGov`). Exceptional wartime detail of Griffon nose, 5-blade Rotol prop, enlarged fin/rudder, and finish.
- **Wartime 2nd TAF Mk XIV series (PD):**
  - `File:Royal Air Force- 2nd Tactical Air Force, 1943-1945. CL1718.jpg` (2480×1601) — <https://commons.wikimedia.org/wiki/File:Royal_Air_Force-_2nd_Tactical_Air_Force,_1943-1945._CL1718.jpg> — **Public domain**.
  - `File:Royal Air Force- 2nd Tactical Air Force, 1943-1945. CL1675.jpg` (800×549) & `CL826.jpg` (800×542) & `CH18184.jpg` (800×595) & `CH13493.jpg` (1300×1007) — **Public domain** (`PD-BritishGov`).
- **Museum FR.XIVc `MV370` (Hannover-Laatzen Museum, 3668×2044):** `File:MV370 Vickers Supermarine Spitfire FR.XIVc Hanover Museum (50730179142).jpg` — <https://commons.wikimedia.org/wiki/File:MV370_Vickers_Supermarine_Spitfire_FR.XIVc_Hanover_Museum_(50730179142).jpg> — **CC BY 2.0**. Shows colour scheme, Griffon nose bulges, 5-blade prop, broad rudder (note: high-back FR.XIVc, not bubble-canopy XIVe).
- **Museum of Science & Industry Manchester Spitfire shots (4320×3240):** `File:M.O.S.I 25 6 11 (5870611570).jpg` (and `5870052165`, `5870053973`) — **CC BY 2.0**.

**Photo gaps:** Dedicated **CC0/CC BY** multi-angle walkaround of a **low-back / bubble-canopy F Mk XIVe** (showing cut-down rear fuselage, teardrop hood rail fairing, Griffon rocker-cover cowl bulges from front/top, deep symmetrical underwing radiators, and E-wing gun bays).

---

## 4. Colours and Markings (Mid-1944 to May 1945, 2nd TAF)

- **Official scheme:** **RAF Day Fighter Scheme** — MAP Dark Green (BS 381C 241) / Ocean Grey (BS 381C 629) upper over Medium Sea Grey (BS 381C 637) lower; Identification Yellow wing leading-edge strips (4 in).
- **Theatre / date nuances:**
  - **Mid-1944 (anti-V-1 / Normandy):** Sky spinner and 18-in Sky rear fuselage band; full 18-in W/B/W/B/W invasion stripes (June 1944) or under-surface stripes (July–Dec 1944).
  - **Jan–May 1945 (2nd TAF order, e.g. `NH915` `EB-H`, 41 Sqn):** Upper-wing/fuselage invasion stripes removed; Sky rear fuselage band overpainted on many 2nd TAF aircraft and spinner painted black (verify exact May 1945 41 Sqn fit — current repo retains Sky band/spinner + underwing stripes).
- **National insignia:** Type C1 fuselage roundel (36 in, 3:4:8:9), Type B upper wing roundel (56 in), Type C lower wing roundel (32 in), Type C fin flash on enlarged rudder/fin; Sky squadron codes (`EB-H`), 8-in black serial (`NH915`) on rear fuselage.

---

## 5. Surface Detail Data

- **Griffon 65 cowling (critical shape difference from Mk IX):** Longer, deeper cowling with **two prominent tear-drop cylinder-head rocker-cover bulges** on the upper nose ahead of the windscreen and a smaller third bulge on the upper-starboard cowl (magneto/auxiliary drive), six larger tubular ejector exhaust stacks per side, and a chin carburettor scoop further forward.
- **Symmetrical deep underwing radiators:** Unlike the asymmetric Mk IX/V, the Mk XIV has **two matching deep rectangular radiator/intercooler baths** under both wings (housing radiator + oil cooler / intercooler).
- **5-blade Rotol propeller:** Counter-clockwise rotation (viewed from cockpit), broad composite/wood blades in a longer, fuller pointed spinner.
- **Broad-chord enlarged fin & rudder:** Tall, wider chord fin and horn-balanced/enlarged rudder to counter Griffon torque; retractable tailwheel with twin small doors.
- **E-wing panels:** One 20 mm Hispano cannon in the **outboard** cannon bay + one .50 M2 Browning in the **inboard** bay (no outer .303 ports), smooth puttied/flush-riveted D-nose.

---

## 6. Surviving Airframes (Exact Variant: Mk XIV)

- **RM689 (`G-MXIV`):** Airworthy UK (high-back F Mk XIVe).
- **MV268 (`JE-J`):** Airworthy UK/Europe (FR Mk XIVe low-back bubble canopy!).
- **NH749 (`SG-53`):** Airworthy (ex-Belgian AF FR Mk XIVe).
- **SG-55:** Royal Museum of the Armed Forces and Military History, Brussels, Belgium (static, FR Mk XIV).
- **MV370:** Aviation Museum Hannover-Laatzen, Germany (static, FR Mk XIVc).
- **NH904 / RN201:** Museum/private collections (bubble-canopy XIVe).

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `Spitfire F Mk XIVc (War Thunder)` & `Spitfire F Mk XIVe (War Thunder)` by `KojfDiscord` (Sketchfab) | **Ripped game assets (War Thunder)** — falsely tagged CC BY. |
| `Spitfire with Cockpit & Engine -High Quality` by `atombits_model` (Sketchfab) | Kitbash of 3 unverified upstream files (`"Asset from three source file below"`); provenance unclear — excluded unless audited. |
| `Spitfire XIV MV268`, `G-ALGT`, `Spitfire FR.XIV` (Commons, 9 excluded files) | **CC BY-SA 2.0 / 4.0** — ShareAlike excluded. |
| Commercial/paywalled AP 1565T scans (`Scribd`, `Flight Manuals Online`) | Paywalled/commercial; excluded. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **High-resolution PD/CC0 Mk XIVe 3-view + Griffon cowling cross-sections** (the 24 px/m FM 30-30 card cannot support photoreal sculpting of the Griffon cam bulges, symmetrical radiator baths, or teardrop spine).
2. **Multi-angle CC0/CC BY walkaround of a low-back Mk XIVe** (e.g., `MV268`, `NH749`, `SG-55`) covering nose bulges, canopy rails, E-wing gun bays, and gear wells.
3. **No open 3D base mesh** — must be built from scratch or adapted from a future photoreal Spitfire Mk IX airframe once verified Griffon station data is acquired.
