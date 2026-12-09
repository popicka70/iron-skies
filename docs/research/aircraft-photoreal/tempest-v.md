# Hawker Tempest V (`tempest-v`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/tempest-v/aircraft.json`):** Hawker Tempest Mk V Series 2 (Napier Sabre IIA/IIB/IIC H-24, 4-blade de Havilland/Rotol 14 ft prop, thin H.14/14/37.5 laminar elliptical wing with flush **short-barrel 4 × 20 mm Hispano Mk V** cannons, deep chin radiator, bubble canopy, enlarged fin with **dorsal fin fillet**, wide-track Dowty levered main gear; current repo scheme: `JN766` `SA-N`, No. 486 (RNZAF) Sqn, 150 Wing, Newchurch, June 1944, RAF Day Fighter Scheme + June 1944 invasion stripes).
- **Authoritative dimensions:** Span 12.50 m (41 ft 0 in), length 10.26 m (33 ft 8 in), height 4.90 m (16 ft 1 in, rigging prop tip) / 4.52 m (14 ft 10 in, tail-down fin), wing area 28.06 m² (302 ft²).
- **Current repo state:** Rebuilt solely from the CC BY 4.0 `manilov.ap` 3D base mesh (`art/reference-models/tempest-manilov/source/tempest.zip` -> `tempest.WRL`) in `tools/blender/build_tempest.py` + `tools/blender/build_tempest_skin.py` (3D-model-only pipeline; FM 30-30 recognition card and old `blueprint.json`/`profiles.json` dome dropped), deriving the sleek `kab_G_G01` 3D bubble canopy (~0.47 m above raw sill) and fuselage spine directly from `tempest.WRL`, rebuilding `tempest-v_cockpit.glb` via untouched `tools/blender/build_tempest_cockpit.py`, adding a seated 1944 RAF pilot inside `CanopyFrameLegacy`, and pairing with 4K/2K procedural PBR textures (`No. 3 Sqn` `JF-E` `JN751`).

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **1** | Only wrong-variant/low-fidelity CC0/CC BY meshes exist (`mgg8` CC0 **Tempest II** radial-engine Centaurus — different nose/wing-root radiators; `manilov.ap` generic 25k); Sketchfab's `CMBC` "Tempest Mk III" is AI-generated 4-engine slop (excluded). |
| Drawings / blueprints | **1** | Only the low-resolution (~23 px/m) PD **FM 30-30 Supplement Two (Aug 1944) sheet 201** (1000×648 px) and expired-Crown-copyright **AP 2458C-P.N.** Pilot's Notes (no exterior 3-view) exist openly; Commons CC0 `Hawker_Tempest_Mk_II_3-view.svg` is a radial Mk II (useful for tail/rear fuselage/wing planform cross-check only). |
| Photo coverage (PD/CC0/CC BY) | **3** | **43 accepted PD/CC0/CC BY** files on Commons: superb wartime 2nd TAF / 486 Sqn / Clostermann PD photos (`CH 13967`, `CH 14095`, `CH 18814`, `CL 1729`, `Le Grand Charles` 3352×2180) + **CC BY 2.0** high-res shots of surviving `NV778` at Hendon (4896×3672 & 3800×2211) + CC BY 2.0 bare Sabre IIA engine. |
| Colours & markings | **3** | RAF Day Fighter Scheme (BS 381C 241/629/637), Sky spinner & 18-in rear band, June 1944 18-in invasion stripes (for 150 Wing V-1 operations), Type C1/B roundels, fin flash, and 2nd TAF codes/stencils fully documented. |
| Surface detail data | **2** | Wartime PD close-ups + `NV778` CC BY 2.0 shots show the Hawker tubular-frame forward side panels, flush Hispano Mk V ports, riveted thin elliptical wing, and chin radiator lip; **no** freely hosted PD AP 2458C maintenance/structural panel-line drawings online. |
| Surviving airframes | **2** | Only **one fully intact museum airframe**: **NV778** (Tempest TT.5 target-tug conversion, **RAF Museum London / Hendon**), plus **EJ693** under long-term restoration at Fantasy of Flight (Florida, USA, fitted with modified Tempest II wings). |
| **Total** | **12 / 18** | Great wartime PD + `NV778` CC BY photos and markings; blocked from top tier by low-res 23 px/m blueprint card, no Tempest V 3D base, and lack of open AP 2458C structural drawings. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

> **Download note:** Sketchfab downloads require a free account (`needs account`).

| Candidate | Author | Licence (verbatim) | Poly count | Type | Completeness & Accuracy Notes |
| --- | --- | --- | --- | --- | --- |
| [Hawker Tempest II](https://sketchfab.com/3d-models/hawker-tempest-ii-9a54084587024033a79abf2d0adad0ae) *(needs account)* | `mgg8` (`airmuseums`) | `CC0 Public Domain` (`http://creativecommons.org/publicdomain/zero/1.0/`) | 174,978 faces | Hand-made / procedural Blender | Clean **CC0** procedural mesh, **wrong variant (Tempest Mk II)**: Bristol Centaurus radial nose with wing-root oil/carburettor intakes instead of the Tempest V's inline Napier Sabre & massive chin radiator. Only the rear fuselage, tail unit, bubble canopy, and outer laminar wing planform match the Mk V. |
| [Tempest](https://sketchfab.com/3d-models/tempest-534490e7624d41f791cad16fd6a1a7b8) *(needs account)* | `manilov.ap` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 25,211 faces | Hand-made | Low/mid-poly generic Tempest; lacks photoreal detail. |

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| US War Dept **FM 30-30 / BUAER 3 Supplement Two** (Aug 1944), Sheet 201 `"TEMPEST V"` | <https://www.maritime.org/doc/id/fm30-30-air/img/sheet201.jpg> | **Public domain** (US federal work, 17 U.S.C. § 105) | Historical reference only (dropped from repo in favour of 3D-model-only `tempest.WRL` rebuild): 1000×648 px (~23 px/m) Series 2 solid silhouette card with zero fuselage cross-sections. |
| *Hawker Tempest Mk II 3-view.svg* (Wikimedia Commons) | <https://commons.wikimedia.org/wiki/File:Hawker_Tempest_Mk_II_3-view.svg> | **CC0 1.0 Universal** | 1750×1250 vector 3-view of the **Tempest Mk II** (radial nose differs; useful cross-check for thin laminar wing planform, wide-track gear, bubble canopy, and dorsal-fillet fin!). |
| Air Ministry **A.P. 2458C-P.N.** (*Pilot's Notes for Tempest V*, July 1944) | Partial excerpts linked in `aircraft-references.md` (commercial full re-hosts excluded) | **Public domain** (UK Crown Copyright expired 31 Dec 1994, CDPA 1988 §163) | Cockpit layout, Sabre IIA/IIB systems, weights, limits; no exterior orthographic 3-views. |

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **Surviving Tempest V `NV778` at RAF Museum Hendon (CC BY 2.0):**
  - `File:2013-05-04 - RAF Royal Air Force Museum London - 10.jpg` (4896×3672) — <https://commons.wikimedia.org/wiki/File:2013-05-04_-_RAF_Royal_Air_Force_Museum_London_-_10.jpg> — **CC BY 2.0**.
  - `File:NV778 Hawker Tempest.jpg` (3800×2211) — <https://commons.wikimedia.org/wiki/File:NV778_Hawker_Tempest.jpg> — **CC BY 2.0**. Crisp clean side/3/4 profile of intact Tempest V airframe.
- **Wartime 486 Sqn RNZAF & 2nd TAF PD Photos:**
  - `File:Flying Officer J R Cullen of No. 486 Squadron RNZAF, standing in front of his Hawker Tempest Mk V at Castle Camps, Cambridgeshire, 8 April 1944. CH13967.jpg` (1772×1971) — <https://commons.wikimedia.org/wiki/File:Flying_Officer_J_R_Cullen_of_No._486_Squadron_RNZAF,_standing_in_front_of_his_Hawker_Tempest_Mk_V_at_Castle_Camps,_Cambridgeshire,_8_April_1944._CH13967.jpg> — **Public domain** (`PD-BritishGov`). Direct close-up of chin radiator, 4-blade prop, and 486 Sqn markings!
  - `File:Pierre Clostermann-CP-Le Grand Charles.jpg` (3352×2180) & `File:Pierre Clostermann i en Hawker Tempest.jpg` (2143×1564) — **Public domain**.
  - `File:Aircraft of the Royal Air Force 1939-1945- Hawker Tempest. CH14095.jpg` (2480×1744), `CH18814.jpg` (2480×1711), `CL1729.jpg` (2480×2603, Volkel Dec 1944) — **Public domain** (`PD-BritishGov`).
- **Bare Napier Sabre IIA engine:** `File:Napier Sabre II A Engine from Hawker Typhoon or Tempest (7326244724).jpg` (5616×3744) — **CC BY 2.0**.

**Photo gaps:** Close-up **CC0/CC BY** shots of `NV778`'s **chin radiator grille/shutter**, **dorsal fin fillet**, **wide-track Dowty main wheel wells**, and **wing cannon access panels** (note: Alan Wilson's `NV778` Hendon detail photos on Commons are CC BY-SA 2.0 and excluded).

---

## 4. Colours and Markings (June 1944, 150 Wing / 486 Sqn RNZAF)

- **Official scheme:** **RAF Day Fighter Scheme** — MAP Dark Green (BS 381C 241) / Ocean Grey (BS 381C 629) upper over Medium Sea Grey (BS 381C 637) lower; Sky (BS 381C 210) spinner & 18-in rear fuselage band; 4-in Identification Yellow wing leading-edge strips.
- **Invasion stripes (June 1944):** Five 18-in W/B/W/B/W full-wrap fuselage and wing bands (serial `JN766` masked in a box inside the rear stripes); Sky squadron codes `SA-N`; Type C1 fuselage (36 in), Type B upper-wing (56 in), Type C lower-wing roundels, Type C fin flash.

---

## 5. Surface Detail Data

- **Key differences from Typhoon Mk Ib:** Longer forward nose (+0.53 m), **much thinner laminar-flow elliptical wing** (14.5 % root / 10 % tip vs Typhoon's 19.5 %!), **recessed/flush Hispano Mk V barrels** (Series 2; Series 1 had protruding Mk II fairings), **integral dorsal fin fillet** (NO Typhoon external tail fishplates!), wider-track Dowty levered-suspension main gear with inward-folding doors, and clean monocoque aft fuselage joined to Hawker tubular-frame forward Dzus-fastened side panels.

---

## 6. Surviving Airframes (Exact Variant: Tempest V)

- **NV778** (Tempest TT.5 converted from Mk V): **RAF Museum London (Hendon), UK** — sole fully intact display Tempest V.
- **EJ693** (Tempest Mk V): **Fantasy of Flight**, Polk City, FL, USA — long-term restoration to flight (with modified Tempest II wings).

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `Hawker Tempest Mk III - British WW2 plane` by `CMBC` (Sketchfab, 166k) | Visually verified: **AI-generated 3D slop** (hallucinated 2 wing propellers + 2 jet intakes on a single-engine fighter!). |
| `Hawker Tempest TT Mk.V (NV778) nose/tail detail, RAF Museum Hendon` (Commons, 26 excluded files) | **CC BY-SA 2.0** — ShareAlike excluded. |
| `The Hawker Tempest Page` (`hawkertempest.newchurchvillage.org`) & commercial `eFlightManuals` | Site copyright / paid manual portal — excluded. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **High-resolution PD/CC0 Tempest V factory 3-view + Sabre chin-cowling cross-sections** (the 23 px/m FM 30-30 card is too coarse for photoreal sculpting).
2. **CC0/CC BY close-up detail walkaround of `NV778` at Hendon** (chin radiator matrix, wide-track Dowty gear bays, flush cannon bays, Sabre exhaust shrouds).
