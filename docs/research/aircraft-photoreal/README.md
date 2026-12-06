# Photorealistic Exterior Aircraft — Research & Data Completeness Register

**Status:** in progress (Batch 4 of 5 complete: 20 / 26 types catalogued)
**Updated:** 2026-12-06
**Branch:** `research/aircraft-photoreal-data`
**Related:** [ROADMAP.md M5](../../ROADMAP.md), [aircraft-references.md](../../art/aircraft-references.md), [spec 0006](../../specs/0006-blueprint-driven-aircraft.md), [spec 0011](../../specs/0011-aircraft-roster.md), [spec 0016](../../specs/0016-photoreal-cockpits.md), [assets-and-licensing.md](../../assets-and-licensing.md).

> **Note on roster count:** `game/assets/aircraft/` contains **26 aircraft types** (`a20g` through `typhoon-1b`); the 27th subdirectory (`damage/`) holds shared bullet-hole/scorch decals, not an aircraft.

## Purpose

Following the owner decision (2026-12-06), **no aircraft geometry, textures, GLBs, Blender builders, or `aircraft.json` files are modified in this research lane.** This directory catalogues and verifies every open-licensed data source needed to produce photorealistic exterior aircraft so the owner can decide, per type, whether the evidence base is complete enough to start modelling.

## Method and Verification Rules

1. **Acceptable licences ONLY:**
   - **Public Domain** (US federal works under 17 U.S.C. § 105 — USAAF/USN/NACA/NASA/NMUSAF/NARA; UK Crown Copyright expired 50 years post-publication under CDPA 1988 §163, i.e., all 1939–1945 Air Ministry / MAP / RAF official works expired by 31 December 1995; verified PD museum uploads).
   - **CC0 1.0 Universal** (e.g., Smithsonian Open Access / NASM photos via Wikimedia Commons/DPLA, MLWatts/Marek Cel drawings, `mgg8` Sketchfab CC0 models).
   - **CC BY** (4.0, 3.0, 2.5, 2.0) and **MIT / BSD / Apache 2.0**.
2. **Strictly EXCLUDED licences & sources:**
   - **CC BY-SA** (all versions, including Wikimedia Commons walkarounds, Björn Huber 3-views, and German **Bundesarchiv** CC BY-SA 3.0 de photos).
   - **CC BY-NC / CC BY-ND / IWM Non-Commercial portal downloads** (use Wikimedia Commons `PD-BritishGov` verified copies of RAF official photos instead of `iwm.org.uk` NC downloads).
   - **GPL-only** assets (e.g., FlightGear repositories; note where an author such as Emmanuel Baranger / `helijah` explicitly dual-licenses their own uploads on Sketchfab under CC BY 4.0 — flagged for owner verification).
   - **Ripped game assets** (e.g., Sketchfab uploads labelled `War Thunder` by `KojfDiscord` or `"Not my model"` accounts — excluded even when the uploader clicked a CC BY radio button).
   - **Editorial / Personal Use / Commercial Store / Paywalled archives** (e.g., AirCorps Library, eFlightManuals, Printables — never accessed or worked around).
   - **Unclear provenance or German wartime manuals with uncertain illustrator/scan status** — flagged explicitly; never assumed PD without basis.
3. **Verification:**
   - Sketchfab public search/model metadata API queried anonymously (no accounts, no API keys; polite rate-limiting; generic User-Agent `IronSkies-research/1.0 (open-source flight sim)`). Promising candidates' thumbnails (≤1024 px) are downloaded to local scratch (`~/.cache/iron-skies/agy-aircraft-research/`) and visually inspected to verify variant accuracy, completeness, and non-ripped status. Every Sketchfab candidate is marked *(needs account)* because Sketchfab requires a free login to download files.
   - Wikimedia Commons API queried directly to read verbatim `LicenseShortName`, `LicenseUrl`, dimensions, and author metadata.
   - Internet Archive API queried for public-domain T.O./AN/AP/RLM technical manuals.
   - **Zero third-party images, models, or documents are committed to git.**

## Scoring Rubric (0–3 per column)

| Score | 3D Model Candidate | Drawings / Blueprints | Photo Coverage (PD/CC0/CC BY) | Colours & Markings (mid-1944) | Surface Detail Data | Surviving Airframes |
| :---: | --- | --- | --- | --- | --- | --- |
| **3** | High-detail, exact-variant non-ripped mesh or museum scan (PD/CC0/CC BY) | High-res (≥80 px/m) PD/CC0 factory GA 3-view + sections / E&M manual of exact variant | All quarters + gear wells + cockpit ext. + engine/exhausts + close-up panels (exact variant) | Full official paint chips (BS/FS/RAL), insignia geometry, unit codes, stripes & stencils | PD factory E&M panel/station/fastener maps + high-res close-up skin photos | Multiple intact surviving airframes of exact variant in public museums |
| **2** | Usable mid-detail or close-variant PD/CC0/CC BY mesh (rework needed) | Usable PD/CC0 3-view (close block GA or manual without sections) | Most exterior quarters + some details; 1–2 close-up areas missing | Standards, chips, insignia & stripes clear; minor stencil gaps | Partial manual diagrams OR strong close-up skin photos | 1–2 surviving exact-variant airframes (or small group of close variants) |
| **1** | Low-poly, wrong sub-variant, wreck, or single-component scan only | Low-res recognition card (FM 30-30 / ONI / MAP) or major block mismatch | Sparse PD/CC0/CC BY angles (best walkarounds are CC BY-SA / IWM NC) | General scheme known; mid-1944 or variant details incomplete | Only inferable from distant photos or non-open sources | Composite/wreck or related sub-variant only |
| **0** | None under acceptable licence | No PD/CC0/CC BY 3-view (current repo relies on CC BY-SA) | Practically none under PD/CC0/CC BY | Missing / unverified | None open | None surviving |

## Completeness Matrix (26 Aircraft Types)

*(Populated batch-by-batch; Batches 1–2 complete below.)*

| ID | Aircraft | 3D Model (best licence) | Drawings | Photos (PD/CC0/BY) | Colours & Markings | Surface Detail | Surviving Airframes | Total (/18) | Key Summary / Biggest Gap |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| [`spitfire-mk9`](spitfire-mk9.md) | Spitfire LF Mk IX | **1** (CC BY 4.0 Mk Vb) | **1** | **2** | **3** | **2** | **3** | **12** | Needs true PD/CC0 Mk IX 3-view + CC BY close-ups of gear bays & Merlin 66 cowl |
| [`b24j`](b24j.md) | Consolidated B-24J Liberator | **2** (CC0 B-24L) | **3** | **3** | **3** | **2** | **3** | **16** | Strongest heavy bomber so far; only missing free raw PD scan of AN 01-5E-2 & CC BY gear-bay close-ups |
| [`bf109-g6`](bf109-g6.md) | Messerschmitt Bf 109 G-6 | **0** (wreck/hub only) | **2** | **3** | **3** | **2** | **3** | **13** | 18+ CC0 NASM W.Nr. 160756 photos; needs clean PD/CC0 3-view (replace CC BY-SA) & Erla hood close-ups |
| [`p51d-25`](p51d-25.md) | North American P-51D-25 Mustang | **3** (CC BY 4.0 774k + CC0 243k) | **3** | **3** | **3** | **2** | **3** | **17** | **Highest-scoring fighter**: verified CC BY 4.0 highpoly + CC0 mesh, PD NAA/NASA 3-views, 72 PD/CC BY photos |
| [`p47d-25`](p47d-25.md) | Republic P-47D-25-RE Thunderbolt | **2** (CC0 D-40) | **2** | **2** | **3** | **2** | **3** | **14** | Good CC0 D-40 base (drop dorsal fillet); needs free raw PD scan of late-1944 bubble AN 01-65BC-2 & CC BY close-ups |
| [`p38j`](p38j.md) | Lockheed P-38J-25-LO Lightning | **2** (CC BY 4.0 188k, early block check) | **3** | **3** | **3** | **2** | **3** | **16** | 94 PD/CC BY photos (up to 6K px) + exact-geometry PD AN 01-75FF-2 GA; verify `mixmamo.studio` nacelles |
| [`spitfire-mk14`](spitfire-mk14.md) | Supermarine Spitfire F Mk XIVe | **0** (ripped / unclear kitbash) | **1** | **2** | **3** | **1** | **3** | **10** | Low readiness: only 24 px/m FM 30-30 card, zero clean 3D meshes, needs low-back XIVe CC BY walkaround |
| [`typhoon-1b`](typhoon-1b.md) | Hawker Typhoon Mk Ib | **0** (none) | **1** | **3** | **3** | **2** | **1** | **10** | Great Normandy PD photos + Sabre IIA shot, but zero 3D models, early car-door card only, 1 sole survivor (MN235) |
| [`tempest-v`](tempest-v.md) | Hawker Tempest V | **1** (CC0 Mk II radial) | **1** | **3** | **3** | **2** | **2** | **12** | Strong wartime PD + Hendon NV778 CC BY photos; blocked by 23 px/m card and no Tempest V 3D base |
| [`mosquito-fb6`](mosquito-fb6.md) | de Havilland Mosquito FB Mk VI | **2** (CC0 B.35 nose) | **2** | **3** | **3** | **2** | **3** | **15** | Smooth doped-wood skin simplifies surface detail; 93 PD/CC BY photos + CC0 B.35 base + multiple FB VI survivors |
| [`bf109-k4`](bf109-k4.md) | Messerschmitt Bf 109 K-4 | **0** (1.8k low-poly) | **1** | **1** | **2** | **1** | **0** | **5** | **Lowest readiness**: zero surviving airframes, zero PD/CC0 3-views (legacy CC BY-SA), almost no PD/CC BY K-4 photos |
| [`fw190-a8`](fw190-a8.md) | Focke-Wulf Fw 190 A-8 | **2** (CC0 exact A-8/R6) | **2** | **3** | **3** | **2** | **3** | **15** | **Top Axis fighter**: exact CC0 A-8/R6 base, 45 PD/CC0/CC BY photos (to 7.9K px), 1944 MG 131 manual, strong survivors |
| [`fw190-d9`](fw190-d9.md) | Focke-Wulf Fw 190 D-9 | **0** (War Thunder rips) | **1** | **2** | **3** | **2** | **2** | **10** | Good NMUSAF W.Nr. 601088 PD/CC BY photos, but zero open 3D models & zero PD/CC0 D-9 3-views (legacy CC BY-SA) |
| [`me262-a1a`](me262-a1a.md) | Messerschmitt Me 262 A-1a | **2** (CC BY 4.0 A-1a + CC0 A-2a) | **2** | **3** | **3** | **2** | **3** | **15** | Strong Axis jet: exact `W.Nr. 500071` survives, 42 PD/CC0/CC BY photos (incl. bare Jumo 004s); needs PD/CC0 3-view |
| [`bf110-g4`](bf110-g4.md) | Messerschmitt Bf 110 G-4/R6 | **2** (CC0 exact G-4) | **2** | **2** | **3** | **2** | **2** | **13** | Exact CC0 G-4 base + 3 Archive.org manuals + sole survivor `730301` at Hendon; needs PD G-4 3-view & CC BY Hendon walkaround |
| [`b17g`](b17g.md) | Boeing B-17G Flying Fortress | **2** (CC0 exact B-17G) | **3** | **3** | **3** | **2** | **3** | **16** | Exact CC0 B-17G base + PD T.O. GA + Archive.org AN 01-20EF-1 + abundant PD USAAF photos & ~45 survivors |
| [`b25j`](b25j.md) | North American B-25J Mitchell | **2** (CC0 exact B-25J + CC BY 689k) | **3** | **2** | **3** | **2** | **3** | **15** | Higher-res 1995×4716 PD 3-view on Commons + Archive.org AN 01-60GE-1 + 100+ survivors; needs CC BY cheek-gun/gear close-ups |
| [`b26b`](b26b.md) | Martin B-26B Marauder | **1** (cartoon CC BY) | **3** | **3** | **3** | **3** | **3** | **16** | **5K CC0 NASM walkaround of exact airframe *"Flak-Bait"* `41-31773`** + 88 PD/CC0 photos + PD AN 01-35E-2 GA; no usable 3D mesh |
| [`a20g`](a20g.md) | Douglas A-20G-20-DO Havoc | **2** (CC0 exact A-20G) | **3** | **3** | **3** | **3** | **2** | **16** | **Complete free PD AN 01-40AL-2 E&M PDF** + exact CC0 A-20G base + 69 PD photos (to 7.3K px) + NMUSAF survivor |
| [`lancaster-b1`](lancaster-b1.md) | Avro Lancaster B.I | **3** (CC BY 4.0 1.34M + CC0 exact R5868) | **2** | **3** | **3** | **2** | **3** | **16** | 1.34M CC BY highpoly clay mesh + exact `R5868` CC0 mesh + 5.9K PD NARA cutaway + 3.6K factory photos + surviving `R5868` |

## Global Excluded Sources (Applies Across All Types)

- **Printables.com:** Explicitly excluded per brief (prior access refused; never accessed or worked around).
- **Imperial War Museums (`iwm.org.uk`) portal downloads:** Most carry the **IWM Non-Commercial Licence**; excluded. Use Wikimedia Commons copies independently verified as `PD-BritishGov` (expired Crown Copyright) instead.
- **German Bundesarchiv on Wikimedia Commons (`Bundesarchiv Bild ...`):** Licensed **CC BY-SA 3.0 de**; excluded across all Luftwaffe types.
- **Björn Huber 3-views on Wikimedia Commons:** Licensed **CC BY-SA 2.0 de / 3.0**; excluded across all types (even where current repo models hold a legacy CC BY-SA exception).
- **War Thunder / IL-2 / MSFS game rips on Sketchfab** (notably uploader `KojfDiscord` and `"Not my model"` accounts): Ripped commercial game assets falsely marked CC BY 4.0; strictly excluded.
- **Smithsonian 3D (`3d.si.edu`) & NASA 3D Resources (`nasa/NASA-3D-Resources`):** Audited globally — neither hosts 3D scans/models of any of the 26 WWII European combat aircraft in this roster.
- **Paywalled manual portals** (`AirCorps Library`, `eFlightManuals`, `Flight Manuals Online`, `Scribd` paywall): Excluded per rules; only free PD archives (Archive.org, NARA, Wikimedia Commons, open institutional PDFs) are catalogued as actionable sources.
