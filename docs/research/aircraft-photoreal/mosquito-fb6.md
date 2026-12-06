# de Havilland Mosquito FB Mk VI (`mosquito-fb6`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/mosquito-fb6/aircraft.json`):** de Havilland DH.98 Mosquito FB Mk VI Series 2 (twin Rolls-Royce Merlin 25, 3-blade de Havilland Hydromatic 12 ft 6 in props, **solid fighter-bomber nose** housing 4 × .303 Browning upper + **4 × 20 mm Hispano Mk II** in ventral belly trough, wing-root leading-edge radiators, framed flat armoured windscreen, side-by-side 2-seat cockpit, internal 2 × 500 lb bomb bay + 2 × 500 lb underwing racks; current repo scheme: `MM417` `EG-T`, No. 487 (RNZAF) Sqn, Feb 1944, Day Fighter Scheme without invasion stripes).
- **Authoritative dimensions:** Span 16.51 m (54 ft 2 in), length 12.65 m (41 ft 6 in) / 12.34 m (40 ft 6 in depending on nose gun barrel inclusion), height 4.66 m (15 ft 3 in), wing area 42.18 m² (454 ft²).
- **Current repo state:** Built from expired-Crown-copyright Nov 1944 MAP sheet 336 (side/top IoU 0.9632/0.9563, 45,220 tris); canopy glazing has low-poly side bulge (flagged in spec 0016), nacelles, leading-edge radiators, and smooth wooden-monocoque skin sheen need photoreal rework.

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **2** | Clean **CC0** procedural Blender Mosquito exists (`mgg8`, 182k faces, **B.35** bomber nose — requires solid FB VI nose + ventral 20 mm trough + photoreal rework). All 5 FB Mk VI meshes by `KojfDiscord` are War Thunder rips (excluded). |
| Drawings / blueprints | **2** | Public-domain (expired UK Crown Copyright) **MAP Sheet 336 (Nov 1944)** Mosquito VI 3-view recognition plate committed + **A.P. 2019E-P.N.** Pilot's Notes (free PDF verified in spec 0016); **gap:** no high-res PD/CC0 factory de Havilland cross-section / structural 3-view openly archived (held by BAE Heritage/RAF Museum). |
| Photo coverage (PD/CC0/CC BY) | **3** | **93 accepted PD/CC0/CC BY** files on Commons: crisp 9215×4331 PD prototype profile, 4896×3240 PD Omaka museum close-up, 5616×3744 CC BY 2.0 crash/airframe detail, plus abundant RAF 2nd TAF wartime PD shots (`CH 12416`, `CL 2965`, `CL 1827`, `CH 14114`). |
| Colours & markings | **3** | RAF Day Fighter Scheme (Dark Green / Ocean Grey / Medium Sea Grey — note: mid-1944 2nd TAF Mosquitos also used Medium Sea Grey overall with Dark Green upper disruptive camo on night/intruder units!), June 1944 18-in invasion stripes (for Overlord operations), Type C1/B roundels & codes well documented. |
| Surface detail data | **2** | **Critical material advantage:** The Mosquito's birch-plywood/balsa sandwich monocoque fuselage and wings were covered in **doped madapollam fabric** — **NO rivets or metal panel lines on fuselage/wings!** Only metal engine cowlings (Dzus fasteners), nose gun-bay cover, bomb-bay/cannon-bay doors, and undercarriage doors carry metallic seams/fasteners. |
| Surviving airframes | **3** | Multiple intact surviving & airworthy FB Mk VI airframes: **TA122** (de Havilland Aircraft Museum, Salisbury Hall, UK), **KA114** (Military Aviation Museum, Virginia Beach — airworthy!), **PZ474 / NZ2384** (California), **HR339 / NZ2382** (Ferrymead, NZ), **HR621** (Camden, Australia). |
| **Total** | **15 / 18** | **Strong candidate.** Wooden fabric-doped skin simplifies surface mapping vs heavily riveted metal aircraft; strong PD photo coverage, CC0 base mesh (B.35), and multiple surviving FB VIs. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

> **Download note:** Sketchfab downloads require a free account (`needs account`).

| Candidate | Author | Licence (verbatim) | Poly count | Type | Completeness & Accuracy Notes |
| --- | --- | --- | --- | --- | --- |
| [De Havilland Mosquito B.35 — TJ138](https://sketchfab.com/3d-models/de-havilland-mosquito-b35-tj138-490062a590764af3ba5e7d5b3c4027dd) *(needs account)* | `mgg8` (`airmuseums`) | `CC0 Public Domain` (`http://creativecommons.org/publicdomain/zero/1.0/`) | 182,321 faces | Hand-made / procedural Blender | Visually inspected thumbnail: clean **CC0** procedural Mosquito with twin Merlin nacelles, leading-edge radiators, extended main & tail gear, framing. **Variant delta:** Modelled as **B.35** (glazed bomber nose, two-stage Merlin nacelles slightly longer than single-stage Merlin 25 on FB VI, no ventral 20 mm cannon trough). Solid CC0 geometry reference. |
| [Dh98](https://sketchfab.com/3d-models/dh98-6a3aa4f123444a20a5086fae7be262b8) *(needs account)* | `manilov.ap` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 69,741 faces | Hand-made | Visually inspected thumbnail: cartoonish proportions, neon-green paint, spinning prop disc artifacts — low quality. |

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| UK Ministry of Aircraft Production **Sheet No. 336** (Nov 1944), *Mosquito VI recognition sheet* | Committed in `docs/art/reference/mosquito-fb6/mosquito-fb6-map-336.png` | **Public domain** (UK Crown Copyright expired 31 Dec 1994, CDPA 1988 §163) | Exact FB Mk VI 3-view silhouette (side, plan, front). Sufficient for overall silhouette; lacks detailed fuselage/nacelle cross-sections and structural drawings. |
| Air Ministry **A.P. 2019E-P.N.** (*Pilot's Notes for Mosquito FB.6*) | <https://stephentaylorhistorian.com/wp-content/uploads/2020/04/mosqito-fb-6.pdf> | **Public domain** (UK Crown Copyright expired, 1944–1945) | Verified accessible PDF (cited in spec 0016): cockpit Part V diagrams, Merlin 21/25 systems, 4×20 mm + 4×.303 gun/bomb layouts, weights & dimensions. |
| Air Ministry **A.P. 2019E Vol. 1** (*General & Technical / Maintenance Manual*) | Preserved at RAF Museum / BAE Heritage (no free PD PDF verified online) | **Public domain** (1944–1945 Air Ministry original; UK Crown Copyright expired) | Needed for detailed nacelle cowling fasteners, leading-edge radiator shutters, undercarriage bay doors, and nose gun-access panel seams. |

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **Museum close-up (Omaka Aviation Heritage Centre, 4896×3240):** `File:De Havilland DH.98 Mosquito close-up at Omaka Aviation Heritage Centre's 'Dangerous Skies' exhibition.jpg` — <https://commons.wikimedia.org/wiki/File:De_Havilland_DH.98_Mosquito_close-up_at_Omaka_Aviation_Heritage_Centre%27s_%27Dangerous_Skies%27_exhibition.jpg> — **Public domain**. Crisp close-up of doped wood skin, canopy framing, Merlin nacelle, exhaust shrouds.
- **Ultra-high-res prototype side profile (9215×4331!):** `File:Img877 de Havilland Mosquito TT.35 prototype RS719 with ML Type G winch.jpg` — <https://commons.wikimedia.org/wiki/File:Img877_de_Havilland_Mosquito_TT.35_prototype_RS719_with_ML_Type_G_winch.jpg> — **Public domain**.
- **Wartime 2nd TAF FB Mk VI RAF Official PD Photos:**
  - `File:The Strategic Air Offensive Against Germany 1939-1945 CH12416.jpg` (2480×1394) — <https://commons.wikimedia.org/wiki/File:The_Strategic_Air_Offensive_Against_Germany_1939-1945_CH12416.jpg> — **Public domain** (`PD-BritishGov`, Amiens Raid era 487 Sqn FB VI!).
  - `File:Royal Air Force- 2nd Tactical Air Force, 1943-1945. CL2965.jpg` (2480×1694) & `CL1827.jpg` (2219×1772) — **Public domain** (`PD-BritishGov`).
  - `File:RAF Mosquito with Molins gun WWII IWM CH 14114.jpg` (2169×1772) — **Public domain** (`PD-BritishGov`, FB Mk XVIII derivative sharing FB VI airframe/nacelles).
- **Wreck/structure close-up (5616×3744):** `File:Crased RAF De Havilland Mosquito FB IV DZ-497 XD-Q (7326133704).jpg` — **CC BY 2.0**.

**Photo gaps:** Dedicated **CC0/CC BY** close-up shots of the **solid FB Mk VI nose gun bay** (4 × .303 muzzle ports + hinged upper access panel), **ventral 4 × 20 mm Hispano barrel trough**, and **open main wheel wells** (mudguards + twin oleo legs).

---

## 4. Colours and Markings (Mid-1944, 2nd TAF)

- **Official scheme:** **RAF Day Fighter Scheme** — Dark Green (BS 381C 241) / Ocean Grey (BS 381C 629) upper over Medium Sea Grey (BS 381C 637) lower; Sky (BS 381C 210) or Medium Sea Grey squadron codes (`EG-T`), 8-in black serial (`MM417`) on rear fuselage ahead of tailplane; Type C1 fuselage (36 in), Type B upper wing (56 in), Type C fin flash.
- **Invasion stripes:** Omitted in Feb 1944 (`MM417` Amiens Raid); **five 24-in (or 18-in on some aircraft) W/B/W/B/W twin-engine bands** applied around rear fuselage and outer wings for June 1944 Overlord operations.
- **Material sheen note:** Because the wooden skin was doped fabric and smooth gloss/semi-gloss painted plywood (with **no metal oil-canning or rivet rows**), its PBR roughness and specular response look noticeably smoother and less metallic than an aluminium Spitfire or P-51D — metallic weathering/chipping occurs ONLY on the aluminium engine cowlings, spinners, nose gun hatch, and wing-root radiator fairings!

---

## 5. Surface Detail Data

- **Smooth wooden airframe:** One-piece balsa/birch-plywood fuselage halves joined along top/bottom centrelines (virtually seamless under doped madapollam fabric) and single-piece wooden wing.
- **Metallic detail zones:** Removable **Merlin 25 aluminium cowlings** with Dzus fasteners, shrouded night/day exhaust manifolds (6 stubs per side, often with glare shrouds), recessed **wing-root leading-edge coolant radiators** with splitter vanes and underwing shutters, hinged solid **upper nose gun hatch** (4 × .303 ports), **ventral 4 × 20 mm cannon blast trough**, and twin-oleo main undercarriage doors with characteristic curved mudguards on the tyres.

---

## 6. Surviving Airframes (Exact Variant: FB Mk VI)

- **TA122:** de Havilland Aircraft Museum, Salisbury Hall, London Colney, UK (static display, intact FB Mk VI).
- **KA114:** Military Aviation Museum, Virginia Beach, VA, USA (airworthy Avspecs/Glyn Powell restoration).
- **PZ474 (`NZ2384`):** Private collection, California, USA (airworthy/intact FB Mk VI).
- **HR339 (`NZ2382`):** Ferrymead Aeronautical Society, Christchurch, New Zealand (487 Sqn combat veteran, under restoration).
- **HR621:** Camden Museum of Aviation, NSW, Australia (under restoration).

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `Mosquito FB Mk VI` (5 uploads, incl. `#1/#2 Custom`, `Norway ASH`) by `KojfDiscord` (Sketchfab) | **Ripped game assets (War Thunder)** — falsely tagged CC BY 4.0. |
| `De Havilland DH.98 Mosquito (21419942515)` & `B Mk IV restoration` (Commons, 11 excluded files) | **CC BY-SA 2.0 / 4.0** — ShareAlike excluded. |
| `IWM CH 12415` portal copy on `iwm.org.uk` | IWM Non-Commercial portal licence (use Commons `PD-BritishGov` copies like `CH 12416` instead). |
| Commercial manual re-hosts (`Factory Manuals`, `eFlightManuals`) | Paywalled/commercial; excluded. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **High-res PD/CC0 factory FB Mk VI 3-view with nacelle/nose cross-sections** (MAP 336 is a silhouette sheet only).
2. **CC0/CC BY close-up walkaround of `TA122` or `KA114`** covering the solid 4×.303 nose hatch, ventral 4×20 mm cannon trough, leading-edge radiator grilles, and main wheel wells.
