# Avro Lancaster B.I (`lancaster-b1`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/lancaster-b1/aircraft.json`):** Avro Lancaster B.I (four Rolls-Royce Merlin XX/22/24 V-12s with distinctive **under-chin rectangular coolant radiators**, 3-blade de Havilland Hydromatic 13 ft 0 in props, **Nash & Thompson FN.5 nose, FN.50 mid-upper, and FN.20 tail turrets**, greenhouse canopy with raised astrodome, twin oval endplate fins, fixed tailwheel, long 33-ft belly bomb bay; current repo scheme: `R5868` *"S for Sugar"*, `PO-S`, No. 467 Sqn RAAF, RAF Waddington, June 1944, Bomber Command Dark Earth / Dark Green over Night, no H2S blister).
- **Authoritative dimensions:** Span 31.09 m (102 ft 0 in), length 21.18 m (69 ft 6 in), height 6.25 m (20 ft 6 in, tail-down), wing area 120.5 m² (1,297 ft² gross).
- **Current repo state:** Lofted from very low-res (~9.7 px/m!) PD FM 30-30 April 1943 sheet 233 (side/top IoU 0.945/0.958, 25,844 tris); turrets, Merlin cowlings/chin radiators, cockpit greenhouse framing, and Bomber Command flat Night/Dark Earth PBR finish are crude/cartoonish.

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **3** | **Exact repo airframe `R5868` *"S for Sugar"*** exists under **CC0** (`mgg8`, 308k faces, procedural Blender) PLUS a **1.34M-face CC BY 4.0** high-poly untextured Lancaster B.I (`jpo1703`, visually verified: FN.5/FN.50/FN.20 turrets, Merlin chin radiators, detailed twin-strut main gear + mudguards; remove ventral H2S blister for R5868). |
| Drawings / blueprints | **2** | Public-domain **FM 30-30 (April 1943) sheet 233** (only ~9.7 px/m — too coarse alone) + ultra-crisp **5968×3237 PD J.H. Clark / MAP / NARA cutaway drawing** (`44266126`, Commons) + expired-Crown-copyright **AP 2062A-P.N.** Pilot's Notes; **gap:** no high-res PD/CC0 factory Avro orthographic 3-view with fuselage cross-sections freely hosted. |
| Photo coverage (PD/CC0/CC BY) | **3** | **40 accepted PD/CC0/CC BY** files on Commons: four **3650 px PD National Steel Car factory construction photos** (`I0002710`–`I0002713` showing bare metal panels/rivets/assembly!), **5472×3648 CC BY 2.0** Scampton nose detail, and 10+ crisp **2480–3508 px RAF Bomber Command wartime PD photos** (`CL 2607`, `CH 14680`, `CH 14681`, `C 3697`, `CL 650`, Kaafjord)! |
| Colours & markings | **3** | RAF Bomber Command Night Scheme (MAP **Dark Earth** BS 381C 450 / **Dark Green** BS 381C 241 upper with high wavy demarcation over **Night / RDM2 matte black** sides & undersides), dull red squadron codes (`PO-S`) & serial (`R5868`), Type B upper/C1 fuselage/A fin flash, zero invasion stripes (heavies exempt), and `R5868` surviving paint at Hendon fully documented. |
| Surface detail data | **2** | **5968×3237 PD NARA cutaway** + **3650 px National Steel Car factory assembly PD photos** show fuselage frame/stringer layout, flush/domed skin riveting, long bomb-bay doors, Merlin cowling fasteners, and Nash & Thompson turret glazing; free PD scan of AP 2062A Vol. 1 structural diagrams would complete it. |
| Surviving airframes | **3** | **Exact repo airframe `R5868` *"S for Sugar"*** (137-mission veteran) preserved indoors at **RAF Museum London (Hendon)**, PLUS **two airworthy Lancasters** (`PA474` BBMF RAF Coningsby UK & `FM213` Canadian Warplane Heritage Museum), taxiable `NX611` *"Just Jane"* (East Kirkby), and 13+ more museum Lancasters worldwide! |
| **Total** | **16 / 18** | **Top-tier Allied heavy bomber.** Exact-airframe CC0 mesh + 1.34M CC BY highpoly clay mesh, 5.9K PD cutaway, 3.6K PD factory photos, and exact surviving `R5868` at Hendon! |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

> **Download note:** Sketchfab downloads require a free account (`needs account`).

| Candidate | Author | Licence (verbatim) | Poly count | Type | Completeness & Accuracy Notes |
| --- | --- | --- | --- | --- | --- |
| [Avro Lancaster Bomber 1941 Airplane](https://sketchfab.com/3d-models/avro-lancaster-bomber-1941-airplane-f52898273e85457aa0413ea01987bfca) *(needs account)* | `jpo1703` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 1,344,282 faces | Hand-made (high-poly untextured clay) | Visually inspected thumbnail: **extraordinary high-poly detail** — accurate FN.5 nose turret with guns, bomb-aimer blister, stepped greenhouse canopy with astrodome, FN.50 dorsal turret, twin oval fins, four Merlin nacelles with deep chin radiators & exhaust shrouds, intricate twin-strut main gear with oleo scissors & mudguards! **Minor delta:** Models a ventral H2S radar dome (remove for June 1944 `R5868`); untextured (needs decimation/UVs/PBR textures). **One of the best CC BY bomber meshes found.** |
| [Avro Lancaster B.I — R5868 S for Sugar](https://sketchfab.com/3d-models/avro-lancaster-bi-r5868-s-for-sugar-9fc474d5aee94b55854c9d3059775aea) *(needs account)* | `mgg8` (`airmuseums`) | `CC0 Public Domain` (`http://creativecommons.org/publicdomain/zero/1.0/`) | 308,075 faces | Hand-made / procedural Blender | **Exact repo airframe `R5868` (`PO-S`)** under **CC0** (Dark Earth/Dark Green over Night, no H2S). Smooth procedural finish; clean unencumbered CC0 geometry/proportion baseline. |
| [Avro Lancaster](https://sketchfab.com/3d-models/avro-lancaster-2f15889043d84b09835aea5fa47ac0af) *(needs account)* | `helijah` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 93,828 faces | Hand-made (Blender) | FlightGear dual-licence caveat; lower detail than `jpo1703` and `mgg8`. |
| [Avro Lancaster ED603 Monument](https://sketchfab.com/3d-models/avro-lancaster-ed603-monument-kazemattenmuseum-b0904010d0314c76bfbdb4d682e45572) *(needs account)* | `archeosfryslan` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 999,999 faces | Photogrammetry scan | Salvaged IJsselmeer wreck monument — historical artifact only, not a flyable airframe mesh. |

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| J. H. Clark / Ministry of Aircraft Production (c. 1943), *The Avro Lancaster I cutaway* (NARA 44266126) | <https://commons.wikimedia.org/wiki/File:Avro_Lancaster_B.I_cutaway_drawing,_circa_1943_(44266126).png> | **Public domain** (`PD-UKGov` & `PD-USGov`) | **5968×3237 px** razor-sharp structural cutaway showing fuselage frames, main spars, Merlin installations, turrets, bomb bay, and fuel tanks! |
| US War Dept **FM 30-30 / BUAER 3** (April 1943), Sheet 233 `"LANCASTER"` | <https://www.maritime.org/doc/id/fm30-30-air/sheet233.htm> (committed in `docs/art/reference/lancaster-b1/`) | **Public domain** (US federal work) | 1000×624 px solid silhouette (~9.7 px/m — vertically compressed side, far too coarse alone for photoreal lofting). |
| Air Ministry **A.P. 2062A-P.N.** (*Pilot's Notes for Lancaster Mk I & III*, 1943–1944) | Historical Air Ministry publication (free raw PD facsimile needed) | **Public domain** (UK Crown Copyright expired 31 Dec 1994, CDPA 1988 §163) | Cockpit, systems, turret/bomb-bay equipment, dimensions; no exterior 3-views. |

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **National Steel Car WWII Factory Construction Series (3650×2710 TIFs, 4 photos, PD):**
  - `File:Avro-Lancaster bomber, National Steel Car (I0002710).tif` through `(I0002713).tif` — <https://commons.wikimedia.org/wiki/File:Avro-Lancaster_bomber,_National_Steel_Car_(I0002713).tif> — **Public domain**. Extraordinary crisp assembly-line photography of bare metal wings, fuselage stringers/rivets, and Merlin nacelles!
- **Wartime RAF Bomber Command PD Series (2445–3508 px):**
  - `File:Bremen-Farge, Royal Air Force Bomber Command, 1942-1945 CL2607.jpg` (3508×2400) — **Public domain** (`PD-BritishGov`).
  - `File:Avro Lancaster - Mepal - Royal Air Force 1939-1945- Bomber Command CH14681.jpg` (2480×1671) & `CH14680.jpg` (2480×1748) — **Public domain** (`PD-BritishGov`).
  - `File:British Avro Lancaster bomber over Kaafjord during Operation Paravane.jpg` (2445×1772), `CL650.jpg` (1772×2343), `C3697.jpg` (2480×1551), `C4743.jpg` (1794×1772) — **Public domain**.
  - `File:Avro Lancaster I, RR Merlin (15649790269).jpg` & `15649790289.jpg` — **Public domain**.
- **Nose artwork close-up (Scampton, 5472×3648):** `File:Avro Lancaster replica "Hi Ho, Hi Ho!" nose artwork Scampton 110816.jpg` — **CC BY 2.0**.

**Photo gaps:** Modern colour **CC0/CC BY** close-up walkaround of Hendon's **`R5868`** covering the **open main wheel wells (inboard nacelles)**, **FN.5/FN.50/FN.20 turret interiors/rings**, and **Merlin exhaust flame-damper shrouds**.

---

## 4. Colours and Markings (June 1944, RAF Bomber Command)

- **Official Night Bomber Scheme:**
  - **Upper surfaces:** MAP **Dark Earth** (BS 381C No. 450, approx. FS 30118) & **Dark Green** (BS 381C No. 241, approx. FS 34079) in standard Bomber Command disruptive pattern A/B.
  - **Fuselage sides & lower surfaces:** **Night** (RDM2A smooth/velvet matte carbon-black, approx. FS 37038) wrapping high up the fuselage sides in a wavy demarcation below the upper camouflage — weathers quickly to dusty dark charcoal with heavy pale-grey exhaust soot over the wings aft of all four Merlins!
- **Markings (`R5868` `PO-S`, No. 467 Sqn RAAF, Waddington):** **Dull Red** (`BS 381C 538` / Red-oxide matte) 48-in squadron codes `PO-S` and 8-in rear-fuselage serial `R5868` below tailplane; Type B upper-wing roundels (100 in), Type C1 fuselage roundel (54 in), Type C fin flash on outer twin fins; **NO invasion stripes** (four-engine heavies exempt).

---

## 5. Surface Detail Data

- **Slab-sided, flat-bottomed rectangular fuselage** with rounded upper decking and **huge 33-ft twin bomb-bay doors**; noticeable oil-canning on large side skin panels and recessed/flush glazing along mid-fuselage side windows (often overpainted black on late-1944 night bombers).
- **Four Rolls-Royce Merlin nacelles:** Deep boxy **under-chin coolant radiators** with shutters, long sheet-metal **night exhaust flame-damper shrouds** along both sides of every nacelle (12 stubs covered per engine), prominent inboard-nacelle main gear doors (mains retract aft into inboard nacelles; fixed non-retractable tailwheel).
- **Three Nash & Thompson framed Plexiglas turrets:** FN.5 nose (2 × .303) directly above the clear hemispherical bomb-aimer blister, FN.50 dorsal (2 × .303), and FN.20 four-gun (.303) tail turret projecting cleanly aft of the twin endplate oval fins.

---

## 6. Surviving Airframes (Exact Variant: Lancaster B.I)

- **R5868** (B.I, *"S for Sugar"*, `PO-S`, 137 ops — **exact repo airframe!**): **RAF Museum London (Hendon), UK** (static indoor display).
- **PA474** (B.I, *"City of Lincoln"*): **Battle of Britain Memorial Flight (BBMF)**, RAF Coningsby, UK (**airworthy!**).
- **NX611** (B.VII displayed in B.I configuration, *"Just Jane"*): Lincolnshire Aviation Heritage Centre, East Kirkby, UK (taxiable/restoring to flight).
- **FM213** (B.X, Canadian-built): Canadian Warplane Heritage Museum, Hamilton, ON (**airworthy!**), plus 13+ more static museum Lancasters across UK/Canada/Australia/USA.

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `Avro683`, `Halifax`, `Avro694` (Lincoln), `Avro685` (York) by `manilov.ap` (Sketchfab) | Low-detail generic meshes / different aircraft types. |
| `Bundesarchiv Bild 146-1985-075-09` & CC BY-SA Commons Lancaster photos | **CC BY-SA 2.0 / 3.0 / 4.0** — ShareAlike excluded. |
| `AvroLancasterMKIIIIL21946` (Archive.org) | IL-2 1946 video game mod/manual, not primary technical source. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **Inspect `jpo1703` CC BY 4.0 1.34M-face clay mesh in Blender** (owner Sketchfab download) — if clean and accurate against the 5.9K PD NARA cutaway & Hendon `R5868` dimensions, it could serve directly as a high-poly baking/retopology source!
2. **High-resolution PD/CC0 orthographic 3-view** (replacing the 9.7 px/m FM 30-30 card) + **CC0/CC BY close-up walkaround of `R5868` at Hendon**.
