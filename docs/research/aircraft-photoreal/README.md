# Photorealistic Exterior Aircraft — Research & Data Completeness Register

**Status:** complete (26 / 26 aircraft types catalogued)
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
   - **CC BY-SA** (all versions, including Wikimedia Commons walkarounds, Björn Huber / Joy Cohn / Voytek S 3-views, and German **Bundesarchiv** CC BY-SA 3.0 de photos).
   - **CC BY-NC / CC BY-ND / IWM Non-Commercial portal downloads** (use Wikimedia Commons `PD-BritishGov` verified copies of RAF official photos instead of `iwm.org.uk` NC downloads).
   - **GPL-only** assets (e.g., FlightGear repositories; note where an author such as Emmanuel Baranger / `helijah` explicitly dual-licenses their own uploads on Sketchfab under CC BY 4.0 — flagged for owner verification).
   - **Ripped game assets** (e.g., Sketchfab uploads labelled `War Thunder` by `KojfDiscord`, `Men of War` by `42manako`, `Call of Duty` by `SidewalkNZ`, or `"Not my model"` accounts — excluded even when the uploader clicked a CC BY radio button).
   - **Editorial / Personal Use / Commercial Store / Paywalled archives** (e.g., AirCorps Library, eFlightManuals, Printables — never accessed or worked around).
   - **Unclear provenance or German wartime manuals with uncertain illustrator/scan status** — flagged explicitly; never assumed PD without basis.
3. **Verification:**
   - Sketchfab public search/model metadata API queried anonymously (no accounts, no API keys; polite rate-limiting; generic User-Agent `IronSkies-research/1.0 (open-source flight sim)`). Promising candidates' thumbnails (≤1024 px) were downloaded to local scratch (`~/.cache/iron-skies/agy-aircraft-research/`) and visually inspected to verify variant accuracy, completeness, and non-ripped status. Every Sketchfab candidate is marked *(needs account)* because Sketchfab requires a free login to download files.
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

## Completeness Matrix (All 26 Aircraft Types)

| ID | Aircraft | 3D Model (best licence) | Drawings | Photos (PD/CC0/BY) | Colours & Markings | Surface Detail | Surviving Airframes | Total (/18) | Key Summary / Biggest Gap |
| --- | --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | --- |
| [`spitfire-mk9`](spitfire-mk9.md) | Spitfire LF Mk IX | **1** (CC BY 4.0 Mk Vb) | **1** | **2** | **3** | **2** | **3** | **12** | Needs true PD/CC0 Mk IX 3-view + CC BY close-ups of gear bays & Merlin 66 cowl |
| [`b24j`](b24j.md) | Consolidated B-24J Liberator | **2** (CC0 B-24L) | **3** | **3** | **3** | **2** | **3** | **16** | Strongest US heavy base; only missing free raw PD scan of AN 01-5E-2 & CC BY gear-bay close-ups |
| [`bf109-g6`](bf109-g6.md) | Messerschmitt Bf 109 G-6 | **0** (wreck/hub only) | **2** | **3** | **3** | **2** | **3** | **13** | 18+ CC0 NASM W.Nr. 160756 photos; needs clean PD/CC0 3-view (replace CC BY-SA) & Erla hood close-ups |
| [`p51d-25`](p51d-25.md) | North American P-51D-25 Mustang | **3** (CC BY 4.0 774k + CC0 243k) | **3** | **3** | **3** | **2** | **3** | **17** | **Tied #1 overall**: verified CC BY 4.0 highpoly + CC0 mesh, PD NAA/NASA 3-views, 72 PD/CC BY photos |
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
| [`halifax-b3`](halifax-b3.md) | Handley Page Halifax B.III | **2** (CC0 exact B.III) | **1** | **2** | **3** | **2** | **1** | **11** | Exact B.III CC0 base + PD Hercules photo; needs high-res PD factory 3-view & CC BY walkaround of Trenton `NA337` |
| [`ju88-a4`](ju88-a4.md) | Junkers Ju 88 A-4 | **0** (War Thunder rips / wreck) | **2** | **1** | **3** | **2** | **1** | **9** | Zero open 3D models, only 6 non-SA Commons photos, zero intact A-4 survivors; needs Cosford R-1 / Gardermoen walkaround |
| [`he111-h16`](he111-h16.md) | Heinkel He 111 H-16 | **3** (CC BY 4.0 3.62M H-6 + CC0 H-20) | **2** | **2** | **3** | **2** | **1** | **13** | **Best photoreal CC BY 4.0 mesh in audit (`AlanTinka` 3.62M)** + CC0 gear + 5K PD photos; convert dorsal hood & strip swastika |
| [`ar234-b2`](ar234-b2.md) | Arado Ar 234 B-2 Blitz | **2** (CC BY 4.0 341k clay B-2) | **0** | **2** | **3** | **2** | **2** | **11** | Clean CC BY 4.0 B-2 clay mesh + 5.3K PD Manching photos + sole NASM survivor `140312`; **zero PD/CC0 3-views** (legacy CC BY-SA) |
| [`c47`](c47.md) | Douglas C-47A Skytrain | **2** (CC BY 4.0 755k DC-3 + CC0 C-47B) | **3** | **3** | **3** | **3** | **3** | **17** | **Tied #1 overall**: 8K/6K PD NARA interior/exterior plates, PD NASA GA, CC BY + CC0 meshes, airworthy `42-92847` |
| [`ju52-3m`](ju52-3m.md) | Junkers Ju 52/3m g4e/g7e | **2** (CC0 CASA 352L) | **2** | **1** | **3** | **2** | **3** | **13** | Clean CC0 base + 2K PD ONI 3-view + many museum survivors; needs CC BY close-ups for ~25 mm corrugated skin PBR |

---

## Best Verified 3D-Model Candidates (Acceptable Licences Only)

> **Important:** All Sketchfab downloads require a free account (`needs account`). Neither **Smithsonian 3D (`3d.si.edu`)** nor **NASA 3D Resources** hosts WWII European combat aircraft.

### Tier A — High-Detail / Photoreal-Grade CC BY 4.0 Originals

| Aircraft | Model & Author | Verbatim Licence | Faces | Completeness & Caveats |
| --- | --- | --- | ---: | --- |
| `he111-h16` | [He 111 h-6](https://sketchfab.com/3d-models/he-111-h-6-949f0902a19e4c59a78db39a01fdd8ef) by `AlanTinka` | `Creative Commons Attribution` (`CC BY 4.0`) | 3,616,703 | **Highest fidelity in audit.** Weathered PBR RLM 70/71/65 skin with rivets/oil-canning & glazed Bugkanzel interior. Adapt dorsal hood for H-16, add extended gear (reference `mgg8` CC0), **strip tail swastika**. |
| `lancaster-b1` | [Avro Lancaster Bomber 1941 Airplane](https://sketchfab.com/3d-models/avro-lancaster-bomber-1941-airplane-f52898273e85457aa0413ea01987bfca) by `jpo1703` | `Creative Commons Attribution` (`CC BY 4.0`) | 1,344,282 | Ultra-detailed untextured clay B.I incl. FN.5/FN.50/FN.20 turrets, Merlin chin radiators, detailed main gear + mudguards. Remove ventral H2S dome for `R5868`, decimate/UV/PBR-texture. |
| `p51d-25` | [P51 D MUSTANG_MAX](https://sketchfab.com/3d-models/p51-d-mustang-max-24df4189d81a4e42802e10fb6739d1b4) by `max.carloni1` | `Creative Commons Attribution` (`CC BY 4.0`) | 774,014 | Original MODO high-poly NMF Mustang with crisp panel lines, drop tanks, cockpit/gear detail. Decimate/bake to game LODs and apply June 1944 invasion-stripe scheme. |
| `ar234-b2` | [Arado Ar 234 B-2 Blitz (Grounded)](https://sketchfab.com/3d-models/arado-ar-234-b-2-blitz-grounded-70c6dd4200e948b7932770799893dab8) & [(airborne)](https://sketchfab.com/3d-models/arado-ar-234-b-2-blitz-airborne-5e33a85726c64e2c9763f4db0476812d) by `ammardhamiri1` | `Creative Commons Attribution` (`CC BY 4.0`) | 341,026 / 346,356 | Clean untextured clay exact Ar 234 B-2 with glazed nose/seat, Jumo 004B bullets, extended tricycle gear & periscope. Audit topology/scale vs NASM `140312` on download. |
| `c47` | [Douglas-dc-3](https://sketchfab.com/3d-models/douglas-dc-3-3381e60d25b14c6b8073c86fc13d2796) by `adim09` | `Creative Commons Attribution` (`CC BY 4.0`) | 755,641 | Crisp civil DC-3. Convert port aft fuselage to C-47A cargo doors & add astrodome; **must verify non-ripped original authorship on download** (empty description, duplicate upload by `zairiq-123`). |
| `me262-a1a` | [ME 262](https://sketchfab.com/3d-models/me-262-846f435a2a3641a69e494d4c85ff8a2a) by `ROBLy360` | `Creative Commons Attribution` (`CC BY 4.0`) | 68,948 | Clean textured A-1a with 4×MK 108, leading-edge slats, and panel lines. **Must verify provenance & landing-gear presence on download, and strip tail swastika.** |

### Tier B — Unencumbered CC0 Procedural Baselines (`mgg8` / `airmuseums`)

Author `mgg8` publishes a consistent series of procedural Blender aircraft models under **`CC0 Public Domain`** (`http://creativecommons.org/publicdomain/zero/1.0/`, 175k–308k faces, with extended landing gear) covering **16 of the 26 types**:
- **Exact or near-exact variant (11):** `lancaster-b1` (**exact `R5868` *"S for Sugar"***!), `b17g`, `b25j`, `a20g`, `fw190-a8` (`A-8/R6`), `bf110-g4`, `halifax-b3`, `p51d-25`, `ju52-3m` (`CASA 352L`), `c47` (`C-47B`), `b24j` (`B-24L`).
- **Close variant requiring targeted modification (5):** `p47d-25` (`D-40` — remove dorsal fillet), `me262-a1a` (`A-2a` — 4 vs 2 nose guns), `mosquito-fb6` (`B.35` — solid 4-cannon nose conversion), `he111-h16` (`H-20` — useful for extended gear alongside `AlanTinka`), `tempest-v` (`Mk II` radial — rear fuselage/wing/tail only, wrong engine/nose).

These are smooth procedural models (not photoreal PBR), but their **CC0** status makes them risk-free dimensional/proportion references and fast starting cages for high-poly detailing and PBR texturing.

### Tier C — Genuine Museum Photogrammetry Scans (Components)

- `he111-h16`: [Heinkel HE 111 Instrument Panel](https://sketchfab.com/3d-models/heinkel-he-111-instrument-panel-9e538d6146cc4ff0af40eb02d25aeb02) by `artfletch` (`CC BY 4.0`, 999k faces) — real salvaged cockpit panel scan.
- `bf109-g6`: [Propeller Hub Bf 109](https://sketchfab.com/3d-models/propeller-hub-bf-109-c3690328eb62467c847be9aa90c06bb6) (`CC BY 4.0`) — museum component scan.

---

## Recommended Build Order

Ordered strictly by **data completeness first** so no modelling effort is wasted guessing missing shapes or surface detail:

### Wave 1 — Ready Now (Score 16–17 / 18; zero major data blockers)
1. **`p51d-25` (17/18)** — **Ideal first photoreal fighter pilot!** Verified 774k CC BY 4.0 highpoly + 243k CC0 mesh, PD NAA/NASA GA drawings, 72 PD/CC BY photos, and ubiquitous survivors. Proves the PBR NMF + invasion-stripe workflow end-to-end.
2. **`c47` (17/18)** — **Ideal first photoreal transport.** 8K/6K PD NARA plates, PD NASA GA, CC BY + CC0 meshes, exact airworthy `42-92847`.
3. **`a20g` (16/18)** — **Only type with a complete free PD E&M manual PDF (`AN 01-40AL-2`) already verified**, exact CC0 mesh, and 69 PD photos up to 7.3K px.
4. **`lancaster-b1` (16/18)** — **Ideal first Allied heavy bomber.** 1.34M CC BY clay mesh + exact `R5868` CC0 mesh + 5.9K PD NARA cutaway + 3.6K National Steel Car factory photos.
5. **`b17g` (16/18)** & **`b24j` (16/18)** — Complete USAAF PD GA drawings, Archive.org flight manuals, abundant wartime/museum PD photos, and CC0 `mgg8` bases.
6. **`p38j` (16/18)** — Exact PD `AN 01-75FF-2` GA + 94 PD/CC BY photos (to 6K px); verify `mixmamo.studio` CC BY nacelles before deciding mesh vs scratch loft.
7. **`b26b` (16/18)** — Complete PD `AN 01-35E-2` GA + **5K CC0 NASM studio photos of exact repo airframe *"Flak-Bait"* `41-31773`** (no usable 3D mesh, so loft from the high-precision Martin GA).

### Wave 2 — Ready with One Targeted Verification or Minor Gap (Score 14–15 / 18)
8. **`fw190-a8` (15/18)** — **Best first Axis fighter.** Exact CC0 A-8/R6 base + 45 PD/CC0/CC BY photos (to 7.9K px) + 1944 MG 131 manual.
9. **`mosquito-fb6` (15/18)** — Smooth doped-wood fuselage minimizes panel-line ambiguity; 93 PD/CC BY photos + CC0 B.35 base (convert glazed nose to solid 4-gun FB VI).
10. **`b25j` (15/18)** — Upgrade blueprint to the newly located **1995×4716 PD US Military 3-view** on Commons + exact CC0 base + Archive.org `AN 01-60GE-1`.
11. **`me262-a1a` (15/18)** — Strong PD/CC BY photos (incl. bare Jumo 004s) + CC BY/CC0 meshes; first resolve the **CC BY-SA 3-view legacy exception** (see Gaps below).
12. **`p47d-25` (14/18)** — Exact CC0 D-40 base (drop dorsal fillet); obtain free raw PD late-1944 bubble-top `AN 01-65BC-2` GA & close-up CC BY photos.

### Wave 3 — Needs Specific Drawings, Walkarounds, or 3D Audit First (Score 11–13 / 18)
13. **`he111-h16` (13/18)** — **Special shortcut opportunity:** despite lacking an intact German H-16 survivor, `AlanTinka`'s 3.62M CC BY 4.0 H-6 mesh is photoreal-grade! Inspect in Blender early; if topology holds up, this jumps straight into Wave 1/2.
14. **`bf109-g6` (13/18)** — Extraordinary **18+ CC0 NASM photos** of `W.Nr. 160756`, but zero open 3D base and needs a clean PD/CC0 3-view to replace the legacy CC BY-SA Björn Huber drawing.
15. **`bf110-g4` (13/18)** — Exact CC0 G-4 base + Archive.org manuals + sole survivor `730301` at Hendon; needs a CC BY Hendon close-up walkaround & PD G-4 3-view (and fix the single-fin typo in `docs/art/aircraft-references.md` line 40!).
16. **`ju52-3m` (13/18)** — Clean CC0 base + 2K PD ONI 3-view; needs CC BY museum close-ups of the ~25 mm corrugated skin before PBR shader authoring.
17. **`spitfire-mk9` (12/18)** — **Owner's M5 hero fighter**, but currently **blocked on drawings** (current repo uses a CC0 Mk Vb wing + CC BY-SA Mk IX side profile) and needs a clean PD/CC0 Mk IX GA + CC BY close-up walkaround of Merlin 66 cowling/wheel wells (since PH-OUQ walkaround is CC BY-SA 4.0). *High priority for targeted data acquisition before modelling!*
18. **`tempest-v` (12/18)** — Strong wartime PD + Hendon `NV778` CC BY photos, but blocked by a coarse 23 px/m recognition card and no Tempest V 3D base.
19. **`ar234-b2` (11/18)** — Clean CC BY 4.0 clay mesh (`ammardhamiri1`) + sole NASM survivor `140312`, but **zero PD/CC0 3-views** (legacy CC BY-SA).
20. **`halifax-b3` (11/18)** — Exact CC0 base, but only coarse AP 1480A outlines and needs a CC BY walkaround of Trenton `NA337`.

### Wave 4 — Defer Until Major Data Gaps Are Closed (Score 5–10 / 18)
21. **`typhoon-1b` (10/18)** — Great Normandy PD photos, but zero 3D models, wrong car-door drawing card, and only 1 survivor (`MN235`).
22. **`spitfire-mk14` (10/18)** — Zero clean 3D models, coarse 24 px/m FM 30-30 card, needs low-back XIVe CC BY walkaround.
23. **`fw190-d9` (10/18)** — Zero non-ripped 3D models, zero PD/CC0 D-9 3-views (legacy CC BY-SA).
24. **`ju88-a4` (9/18)** — Zero non-ripped 3D models, only 6 non-SA Commons photos, zero intact A-4 survivors.
25. **`bf109-k4` (5/18)** — **Hardest blocker in the roster:** zero surviving airframes worldwide, zero open 3D models, zero PD/CC0 3-views, almost no non-SA K-4 photos. Should be derived last as a documented engineering delta from a completed photoreal `bf109-g6`.

---

## Cross-Cutting Gaps & Uncertainties for Owner Decision

1. **Five Legacy CC BY-SA Luftwaffe Blueprints (`bf109-g6`, `bf109-k4`, `fw190-d9`, `me262-a1a`, `ar234-b2`):**
   - None of these five has a freely hosted, verified PD/CC0 orthographic 3-view on Wikimedia Commons, NARA, or FM 30-30. Current repo models carry recorded CC BY-SA exceptions. For a clean CC BY 4.0 / MIT photoreal rebuild, the owner must decide whether to (a) commission/draw fresh original CC0 3-views measured from PD dimensions + museum photos/surviving airframes, (b) locate PD USAAF/RAF wartime intelligence evaluation drawings (Wright Field `FE` / RAE Farnborough reports in NARA/TNA), or (c) retain recorded CC BY-SA exceptions for those bundles.
2. **British Fighter Blueprint Gap (`spitfire-mk9`, `spitfire-mk14`, `typhoon-1b`, `tempest-v`, `halifax-b3`):**
   - While all 1939–1945 UK Air Ministry / MAP drawings are **Public Domain** (Crown Copyright expired 31 Dec 1995), almost no high-resolution raw scans of Air Ministry *Air Publications* (Vol. 1 rigging/GA diagrams) are freely hosted outside paywalled sites. Acquiring raw scans from public archives (The National Archives Kew, RAF Museum Hendon reading room, or verified PD digitizations) would unlock all 5 RAF fighters/heavies at once — especially the hero **`spitfire-mk9`**.
3. **Sketchfab Free-Account Download Gate (`needs account`):**
   - Every verified 3D model candidate (`AlanTinka`, `jpo1703`, `max.carloni1`, `ammardhamiri1`, `mgg8` CC0 series, etc.) is hosted on Sketchfab, which requires a free logged-in account to download files. The owner (or an authorised human contributor) will need to download selected candidates and inspect mesh topology/UVs locally in Blender.
4. **Provenance Verification Required on Download (Two CC BY 4.0 Candidates):**
   - **`ROBLy360` (`ME 262`, 68.9k)** and **`adim09` (`Douglas-dc-3`, 755k, duplicated by `zairiq-123`)** have sparse/empty descriptions. Before accepting either into the repo, inspect exported metadata/textures/UV layout on download to confirm neither is a converted commercial sim model (MSFS/FSX/War Thunder). Both have safe **`mgg8` CC0** fallbacks.
5. **FlightGear Dual-Licence Question (`helijah` / Emmanuel Baranger):**
   - `helijah` publishes many aircraft on Sketchfab under `CC BY 4.0`, whereas FlightGear's FGAddon repository distributes them under `GPL-2.0+`. As the original copyright holder, he may dual-license his own work, but given lower visual fidelity than `mgg8` CC0 or Tier-A CC BY meshes, **`helijah` models can simply be skipped** unless explicitly needed and confirmed.
6. **German Wartime RLM Manuals (`Flugzeug-Handbuch` / `D.(Luft)T.` on Archive.org):**
   - Unlike US federal works (17 U.S.C. § 105) or expired UK Crown Copyright (CDPA §163), German wartime corporate/ministry technical illustrations can have nuanced copyright/restoration status (70 years p.m.a. for known illustrators, or corporate/anonymous 70-year rules in Germany/EU). Using them for **factual dimensions/mechanical reference** is clean; **do not redistribute raw scanned manual pages** unless per-document PD status is verified.
7. **Wikimedia Commons / Flickr Commons `"No restrictions"` / SDASM Tags:**
   - Several aircraft categories contain San Diego Air & Space Museum Flickr Commons images marked `No restrictions` / `"No known copyright restrictions"`. Because our automated licence filter treats those strictly as unverified (`unclear — excluded`), a human check confirming wartime US military / pre-1929 / expired copyright provenance could unlock dozens of additional clean period photos (notably for `ar234-b2`, `p38j`, `p47d-25`, `b24j`).
8. **Existing Repo Doc Typo Found (`docs/art/aircraft-references.md` line 40):**
   - Line 40 currently states the Bf 110 G-4 has `"single fin/rudder (not twin fins)"`; real Bf 110 G-4s had twin endplate fins (noted in [`bf110-g4.md`](bf110-g4.md) for future correction outside this research lane).

## Global Excluded Sources (Applies Across All Types)

- **Printables.com:** Explicitly excluded per brief (prior access refused; never accessed or worked around).
- **Imperial War Museums (`iwm.org.uk`) portal downloads:** Most carry the **IWM Non-Commercial Licence**; excluded. Use Wikimedia Commons copies independently verified as `PD-BritishGov` (expired Crown Copyright) instead.
- **German Bundesarchiv on Wikimedia Commons (`Bundesarchiv Bild ...`):** Licensed **CC BY-SA 3.0 de**; excluded across all Luftwaffe types.
- **Björn Huber / Joy Cohn / Voytek S 3-views on Wikimedia Commons:** Licensed **CC BY-SA**; excluded across all types for new photoreal builds.
- **War Thunder / Men of War / Call of Duty / IL-2 / MSFS game rips on Sketchfab** (notably `KojfDiscord`, `42manako`, `SidewalkNZ`, and `"Not my model"` accounts): Ripped commercial game assets falsely marked CC BY 4.0; strictly excluded.
- **Smithsonian 3D (`3d.si.edu`) & NASA 3D Resources (`nasa/NASA-3D-Resources`):** Audited globally — neither hosts 3D scans/models of any of the 26 WWII European combat aircraft in this roster.
- **Paywalled manual portals** (`AirCorps Library`, `eFlightManuals`, `Flight Manuals Online`, `Scribd` paywall): Excluded per rules; only free PD archives (Archive.org, NARA, Wikimedia Commons, open institutional PDFs) are catalogued as actionable sources.
