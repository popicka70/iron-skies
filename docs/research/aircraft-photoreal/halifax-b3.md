# Handley Page Halifax B.III (`halifax-b3`) — Photoreal Exterior Data Dossier

- **Target variant (`game/assets/aircraft/halifax-b3/aircraft.json`):** Handley Page Halifax B.III (four **Bristol Hercules XVI** 14-cylinder sleeve-valve radials with circular cowlings and flame-damped exhausts, 3-blade de Havilland Hydromatic props, **extended rounded wingtips** [104 ft 2 in span], **large D-shaped twin vertical fins/rudders**, clear moulded Perspex nose blister with single Vickers K gun, **Boulton Paul Type A Mk VIII dorsal turret** [4 × .303] and **Type E tail turret** [4 × .303], retractable tailwheel on late B.III / fixed on early; current repo scheme: `LV907` `NP-F`, No. 158 Squadron [4 Group], RAF Lissett, 1944, Bomber Command Dark Earth / Dark Green over Night).
- **Authoritative dimensions:** Span 31.75 m (104 ft 2 in, extended B.III wingtips), length 21.82 m (71 ft 7 in), height 6.32 m (20 ft 9 in, tail-down), wing area 118.45 m² (1,275 ft²).
- **Current repo state:** Lofted from expired-Crown-copyright Air Ministry AP 1480A Section D Issue 2 (March 1944) recognition outlines; Hercules cowlings, Perspex nose framing, Boulton Paul turrets, and Bomber Command Night/Dark Earth/Dark Green PBR weathering are coarse/cartoonish.

## Completeness Scores (0–3)

| Category | Score | One-line rationale |
| --- | :---: | --- |
| 3D model candidate | **2** | **Exact B.III variant under CC0** (`mgg8`, 286,467 faces, procedural Blender with four Bristol Hercules radials, D-type twin fins, and extended gear); smooth procedural surfaces require PBR/detail rework; `helijah` (64k CC BY) also exists with FlightGear dual-licence caveat. |
| Drawings / blueprints | **1** | Expired-Crown-copyright **Air Ministry AP 1480A (March 1944)** B.III recognition sheet (low-res solid outline only, committed) + small PD `HalifaxCutAway.jpg` (1193×360); **gap:** no high-res PD/CC0 factory Handley Page GA 3-view with fuselage cross-sections freely hosted. |
| Photo coverage (PD/CC0/CC BY) | **2** | **44 accepted PD files** on Wikimedia Commons (`C 4109`, `CH 4435`, `CH 10649`, `C 4743`, `CH 14526`, `E 32215`, plus dedicated PD **Bristol Hercules engine** close-up `15650664137`), but many depict early Merlin Mk I/II airframes; **gap:** modern high-res CC BY/CC0 close-up walkaround of Mk VII `NA337` (identical B.III external configuration). |
| Colours & markings | **3** | Standard RAF Bomber Command Night Scheme (MAP **Dark Earth** BS 381C 450 / **Dark Green** BS 381C 241 upper with high gently wavy shoulder demarcation over **Night** RDM2A matte black sides/undersides), Dull Red codes (`NP-F`) & serial (`LV907`), Type B/C1/C markings, zero invasion stripes fully documented. |
| Surface detail data | **2** | Wartime PD photos + `15650664137` Hercules shot + `HalifaxCutAway.jpg` show the slab-sided fuselage plating, wing-cell & bomb-bay doors, Hercules cowling cooling gills & exhaust flame dampers, and Boulton Paul turret glazing; free PD scan of **AP 1719C** Vol. 1 structural/panel diagrams would complete it. |
| Surviving airframes | **1** | **Zero intact original B.III airframes survive worldwide.** Restored **Halifax Mk VII `NA337`** (National Air Force Museum of Canada, Trenton — externally identical Hercules XVI / extended-tip / D-fin airframe) is the sole intact restored Halifax; Hendon's **`W1048`** is an un-restored Mk II lake wreck; Elvington's display is a composite rebuild using Hastings wings. |
| **Total** | **11 / 18** | **Mid-tier Bomber Command heavy.** Exact B.III CC0 baseline mesh and solid PD wartime photos exist, but blocked on high-res PD blueprints and modern CC BY close-ups of `NA337`. |

---

## 1. Existing 3D Model Candidates (Acceptable Licences Only)

> **Download note:** Sketchfab downloads require a free account (`needs account`).

| Candidate | Author | Licence (verbatim) | Poly count | Type | Completeness & Accuracy Notes |
| --- | --- | --- | --- | --- | --- |
| [Handley Page H.P.61 Halifax B.III](https://sketchfab.com/3d-models/handley-page-hp61-halifax-biii-553a6660b7864a27acdd6a8b3b046e66) *(needs account)* | `mgg8` (`airmuseums`) | `CC0 Public Domain` (`http://creativecommons.org/publicdomain/zero/1.0/`) | 286,467 faces | Hand-made / procedural Blender | Visually inspected thumbnail: **exact Halifax B.III** with four Bristol Hercules radial nacelles, large D-shaped twin vertical fins, rounded extended wingtips, clear Perspex nose, dorsal/tail turrets, and extended main/tail gear. Smooth procedural finish (not photoreal PBR), but an unencumbered CC0 proportion/geometry baseline. |
| [Handley Page Halifax](https://sketchfab.com/3d-models/handley-page-halifax-c50a8ba43b8a497cbdff9f4086ec845a) *(needs account)* | `helijah` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 64,723 faces | Hand-made (Blender) | Lower detail; FlightGear dual-licence caveat (verify original CC BY 4.0 grant on Sketchfab). |
| [Halifax](https://sketchfab.com/3d-models/halifax-2ecaec6695ae48e1b8b0335b8a2e87f0) *(needs account)* | `manilov.ap` | `Creative Commons Attribution` (`http://creativecommons.org/licenses/by/4.0/`) | 40,844 faces | Hand-made | Basic low-detail silhouette model; inferior to `mgg8`. |

---

## 2. Drawings, Blueprints, and Technical Manuals

| Source | URL | Licence / Copyright Status | Views / Coverage & Reliability |
| --- | --- | --- | --- |
| UK Air Ministry **AP 1480A**, Section D, A.L. 111, Issue 2 (March 1944) | Committed in `docs/art/reference/halifax-b3/halifax-b3-ap1480a.png` | **Public domain** (UK Crown Copyright expired 31 Dec 1994, CDPA 1988 §163) | Exact B.III side, underside plan, and front silhouettes (Hercules radials, rounded tips, D-type fins); recognition-grade outline only (no panel lines or cross-sections). |
| `File:HalifaxCutAway.jpg` (1193×360) | <https://commons.wikimedia.org/wiki/File:HalifaxCutAway.jpg> | **Public domain** | Wartime cutaway diagram showing fuselage structural bays, bomb bay, and turret stations; low resolution. |
| *Die Kriegsflugzeuge der Feindmächte, Teil I: Großbritannien und USA* (Nov 1943) | <https://archive.org/details/die-kriegsflugzeuge-der-feindmachte-teil-i-grossbritannien-und-usa-november-1943> | Wartime German intelligence manual (verify PD/scan status) | Recognition notes and dimensions (covers earlier Merlin Halifax). |
| Air Ministry **AP 1719C-P.N.** (*Pilot's Notes for Halifax III & VII*, 1944) | Historical Air Ministry publication (free raw PD facsimile needed) | **Public domain** (expired UK Crown Copyright) | Cockpit, Hercules XVI systems, fuel/bomb-bay equipment; no exterior GA 3-views. |

---

## 3. Photographs (PD / CC0 / CC BY Only)

- **Wartime RAF Official PD Series (Wikimedia Commons — `PD-BritishGov`):**
  - `File:15 Handley Page Halifax Bristol Hercules Engine (15650664137).jpg` (1491×875) — <https://commons.wikimedia.org/wiki/File:15_Handley_Page_Halifax_Bristol_Hercules_Engine_(15650664137).jpg> — **Public domain**. Close view of the B.III **Bristol Hercules radial nacelle, cowling, and propeller hub**!
  - `File:15 Handley Page Halifax (15833937961).jpg` (1533×875), `(15650664017).jpg` (1472×875), `(15835800135).jpg` (1457×875), `(15835800215).jpg` (1435×875) — **Public domain** (wartime B.III series).
  - `File:Handley Page Halifax CH14526.jpg` (1300×1002) & `File:Handley Page Halifax - British Forces in the Middle East, 1945-1947 E32215.jpg` (1300×1031) — **Public domain** (radial-engined late Halifaxes showing D-fins and Perspex nose).
  - `File:Halifaxes over Brest Dec 1941 IWM C 4109.jpg` (2425×1772), `CH4435.jpg` (2401×1772), `CH10649.jpg` (2293×1772), `C4743.jpg` (1794×1772) — **Public domain** (early Merlin Mk I/II — useful for general fuselage/wing-panel reference only, NOT engines/fins/nose).
  - `File:Halifax 518 squadron artificially coloured.jpg` (2048×1332) & `File:HP Halifax Bomberson dispersal.jpg` (1200×751) — **Public domain**.

**Photo gaps:** High-resolution modern colour **CC0/CC BY** close-up walkaround of Trenton's **`NA337`** (Hercules XVI cowling latches/gills, main wheel wells, Boulton Paul A Mk VIII & E turrets, Perspex nose framing, and wing-root bomb cells).

---

## 4. Colours and Markings (1944, RAF Bomber Command)

- **Official Night Bomber Scheme:**
  - **Upper surfaces:** MAP **Dark Earth** (BS 381C No. 450, approx. FS 30118) & **Dark Green** (BS 381C No. 241, approx. FS 34079) in Bomber Command disruptive pattern.
  - **Fuselage sides & lower surfaces:** **Night** (RDM2A smooth/velvet matte black, approx. FS 37038) extending high up the fuselage sides to a gently wavy shoulder demarcation. Heavy pale-grey exhaust staining trails back across the upper wing skin from the Hercules collector rings/flame dampers.
- **Markings (`LV907` `NP-F`, No. 158 Sqn, 4 Group, RAF Lissett):** **Dull Red** (BS 381C 538) 48-in squadron codes `NP-F` and 8-in rear-fuselage serial `LV907`; Type B upper-wing roundels, Type C1 fuselage roundel, Type C fin flash on outer faces of the D-shaped twin fins; **NO invasion stripes** (four-engine heavy bombers exempt).

---

## 5. Surface Detail Data

- **Slab-sided rectangular fuselage** built in modular jig sections with prominent horizontal & vertical transport-joint seams, flush/domed alloy riveting, and large flat side panels prone to subtle oil-canning.
- **Four Bristol Hercules XVI radial nacelles:** Short cylindrical NACA-style cowlings with prominent **rear cooling gills**, circular front collector rings (heat-blued bronze/rust), recessed carburettor/oil-cooler intakes under each nacelle, and long black **exhaust flame-damper shrouds**; inboard nacelles house the Messier hydraulic main gear legs (forward-hinged double bay doors).
- **Wing & armament details:** Six **underwing bomb cells** inboard between the fuselage and inner engines (with separate small hinged doors alongside the main 22-ft fuselage bomb bay), clear single-piece moulded **Perspex nose** with internal framing and Vickers K gun slot, stepped framed cockpit canopy, **Boulton Paul Type A Mk VIII** (4-gun) mid-upper turret and **Type E** (4-gun) tail turret, and **large squared-off D-type twin fins** (introduced to cure rudder overbalance on early triangular fins).

---

## 6. Surviving Airframes (Exact Variant: Halifax B.III / Equivalent)

- **NA337** (Halifax **Mk VII**, externally identical Hercules XVI / rounded extended wingtips / D-fins / Perspex nose airframe to late B.III): **National Air Force Museum of Canada**, CFB Trenton, Ontario — **only intact restored Halifax in the world**.
- **W1048** (Halifax **Mk II**, Merlin engines, early triangular fins): **RAF Museum London (Hendon)** — conserved as-recovered from Lake Hoklingen (Norway) as a corroded bare wreck.
- **HR792 / *"Friday the 13th"*** (composite replica/rebuild incorporating Mk II fuselage sections and Handley Page Hastings wings): **Yorkshire Air Museum**, Elvington, UK — useful for general Halifax hardware only, not exact B.III wing geometry.

---

## 7. Excluded Sources (Do Not Re-Check)

| Source | Reason Excluded |
| --- | --- |
| `File:Handley Page Halifax - Fairey Aviation, Ringway (Manchester) c.1946 - geograph.org.uk - 7570621.jpg` | **CC BY-SA 2.0** — ShareAlike excluded. |
| `iwm.org.uk` portal direct downloads (e.g., `CH 14589` on IWM website) | **IWM Non-Commercial Licence** — excluded unless an independently verified `PD-BritishGov` copy is hosted on Wikimedia Commons. |
| `Mały Modelarz 1957–1999` (Archive.org) | Copyrighted Polish commercial paper-model magazine scans — excluded. |

---

## 8. Gaps Remaining Before Photoreal Rebuild

1. **High-resolution PD/CC0 factory orthographic 3-view** of the Halifax B.III (replacing the coarse AP 1480A recognition outline) + free PD scan of **AP 1719C** structural/panel sheets.
2. **Modern colour CC0/CC BY close-up walkaround of `NA337` (Trenton)** covering the Hercules XVI cowlings, inboard main wheel wells, Boulton Paul turrets, and Perspex nose framing.
3. **Owner inspection of `mgg8` CC0 mesh** in Blender to evaluate how much base geometry (wingtips, D-fins, Hercules nacelles) can be reused before photoreal detailing.
