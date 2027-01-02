# 0169 — WW2 Strategic Oil Refineries: Ploiești (Romania) & European Oil Campaign Plan

**Status:** active (executing via [Spec 0212](0212-european-industrial-complexes-and-refineries.md))
**Updated:** 2027-01-02
**Area:** world, landmarks, structures, combat, mission, multiplayer, tools, docs

> **Related:** [ADR-0011](../adr/0011-world-structures.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [ADR-0063](../adr/0063-online-server-gameplay-content.md),
> [Spec 0010](0010-europe-structures.md),
> [Spec 0066](0066-strategic-property-buildings-and-hazard-destruction.md),
> [Spec 0168](0168-major-target-destruction-and-developing-plumes.md).

## Goal

Establish a historically grounded, multi-phase rollout plan to implement the Romanian Ploiești oil refineries targeted by the USAAF (Operation Tidal Wave, 1 August 1943, and the 15th Air Force Oil Campaign, April–August 1944) alongside the decisive Axis synthetic hydrogenation, Fischer–Tropsch, and crude-oil refineries across Europe (1940–1945) as fully interactive, multi-component destructible strategic targets producing cascading BLEVE tank infernos and 60 km wind-driven smoke clouds across single-player missions and online Theatre Operations.

## Current state

- **All 7 Romanian Ploiești / Prahova Tidal Wave refineries shipped as DEM-fitted Round-3.5 GLB landmarks (`R17 balkans-romania-1944`, delivered via [Spec 0212](0212-european-industrial-complexes-and-refineries.md)):**
  - `astra-romana.glb` (**White IV**, `2026`), `concordia-vega.glb` (**White II**, `2027`), `romano-americana.glb` (**White I**, `2030`), `unirea-speranta.glb` (**White III**, `2031`), `columbia-aquila.glb` (**White V**, `2032`), `creditul-minier-brazi.glb` (**Blue**, `2033`), and `steaua-romana-campina.glb` (**Red**, `2034`), each paired with `landmark_zone` strategic hazard overlays (`strategic_facilities.json`), airborne approach start locations (`start_locations_landmarks.json`), and Festung Ploiești / Prahova heavy & light flak + radar + barrage-balloon rings (`aaa_sites.json`).
- **Reich Synthetic Fuel "Big Four" & Danube/Western flagship refineries shipped as DEM-fitted GLB landmarks (Spec `0212`):**
  - `leuna-merseburg.glb`, `poelitz-hydrierwerke.glb`, `bruex-most-stw.glb`, `blechhammer-north.glb`, `gelsenkirchen-scholven.glb`, `vienna-lobau-refinery.glb`, `bratislava-apollo-refinery.glb`, and `rotterdam-pernis-refinery.glb`, plus Tier-3 European crude/synthetic/shale refineries (`wesseling`, `zeitz-troeglitz`, `hamburg-harburg`, `almasfuzito-szony`, `pardubice-fanto`, `trzebinia`, `drohobycz-polmin`, `rijeka-romsa`, `sisak`, `bosanski-brod`, `pancevo`, `ruse`, `piraeus-drapetsona`, `kucove`, `kohtla-jarve`, `kivioli`, `fawley`, `stanlow`, `gonfreville`, `donges`, `berre`, `pechelbronn`, `porto-marghera`, `trieste-aquila`, `naples-san-giovanni`, `antwerp-petroleum-zuid`) with upgraded procedural refinery silhouettes, starts, strategic hazard overlays, and flak defences.
- **Remaining campaign-layer gaps:** Dedicated Ploiești / European Oil Campaign single-player missions, Online Theatre Operations (`ploiesti-oil-campaign-1944.json`, `central-germany-oil-campaign-1944.json`), radar-triggered `smoke-screen-generator` defensive screening veils, and linking refinery `outputMultiplier` into `OnlineLogisticsModel` / fuel-train dispatch frequency.

## Target Roster — Part A: Romanian Refineries (Ploiești & Prahova Valley)

Ploiești supplied roughly one-third of Axis crude petroleum products and was the centerpiece of **Operation Tidal Wave** (178 USAAF B-24 Liberators of 9th/8th Air Force at treetop level from Benghazi, 1 August 1943) and the **15th Air Force Strategic Oil Campaign** from Foggia (April–August 1944).

| ID | Target Name | Tidal Wave Code | Location (approx. WGS84) | Wartime Role & Key Components | Asset Status |
| --- | --- | --- | --- | --- | --- |
| `2026` | **Astra Română**, Ploiești | **White IV** (98th BG) | `44.9189° N, 26.0247° E` | Largest Romanian refinery (~1.6 Mt/yr); 6 bunded tank farms (71 tanks), 3 distillation batteries, cracking units, rail loading yard | Round-3.5 GLB + hazard overlay + Festung Ploiești AAA shipped (`0212`) |
| `2027` | **Concordia Vega**, Ploiești | **White II** (93rd BG) | `44.9606° N, 26.0289° E` | 2nd largest Ploiești plant; 7 bunded tank farms (67 tanks), 4 bitumen lagoons, 2 distillation batteries, cat cracker, boiler houses | Round-3.5 GLB + hazard overlay + Festung Ploiești AAA shipped (`0212`) |
| `2030` | **Româno-Americană**, Teleajen (Ploiești E) | **White I** (376th BG) | `44.9485° N, 26.0715° E` | Standard Oil (NJ) pre-war plant (~1.0 Mt/yr); large east tank farm, modern pipe stills, cracking battery, rail sidings | GLB + hazard overlay + AAA + start shipped (`0212`) |
| `2031` | **Standard Petrol Block & Unirea Speranța**, Ploiești N/E | **White III** (93rd BG) | `44.9565° N, 26.0460° E` | Paired medium refineries adjacent to Vega; dense crude/spirit tanks, thermal crackers, pump houses | GLB + hazard overlay + AAA + start shipped (`0212`) |
| `2032` | **Columbia Aquila**, Ploiești W | **White V** (44th BG) | `44.9255° N, 25.9960° E` | Franco-Romanian high-octane aviation-spirit cracker & compact tank farm beside west rail yards | GLB + hazard overlay + AAA + start shipped (`0212`) |
| `2033` | **Creditul Minier**, Brazi (S of Ploiești) | **Blue** (389th/44th BG) | `44.8435° N, 26.0055° E` | Modern high-grade aviation-gasoline refinery (100-octane ethyl blending); isolated south of town along Prahova rail corridor | GLB + hazard overlay + AAA + start shipped (`0212`) |
| `2034` | **Steaua Română**, Câmpina (NW of Ploiești) | **Red** (389th BG) | `45.1305° N, 25.7388° E` | Prahova Valley foothills refinery (~1.4 Mt/yr); valley-floor tank terraces, narrow approach corridor flanked by flak ridges | GLB + hazard overlay + AAA + start shipped (`0212`) |
| `2035` | **Orion / Xenia & Ploiești Marshalling Yard** | Oil Campaign 1944 | `44.9280° N, 26.0380° E` | Tank-car marshalling yards & crude storage dispatching fuel trains north toward Hungary/Germany | Planned rail-yard + fuel-train hub |

### Ploiești Integrated Defences & Airfields

- **5th Flak Division ("Festung Ploiești"):** Ring of ~40 heavy 8.8 cm / 10.5 cm Flak batteries (`237` heavy barrels), ~100 light 2 cm / 3.7 cm mounts, barrage balloons, Freya/Würzburg-Riese radars (`aaa_sites.json`), and **defensive chemical smoke-pot generators** (`plumeKind: "WhiteSteam"` / neutral screening veil activated on radar early warning — new `smoke-screen-generator` hazard profile).
- **Historical Fighter & Bomber Bases (`tools/airfields/regions/balkans-romania-bulgaria.json` & Italy):** Verify/complete Axis interceptor bases at **Târgșoru Nou**, **Mizil**, **Buzău**, **Popești-Leordeni**, and **Bucharest–Otopeni** (Bf 109 G-6, IAR 80/81 once Wave 3 ships, Bf 110 G-4) plus 15th AF ingress air gates over the Danube / Banat / Carpathians (`b24j`, `b17g`, `p51d-25`, `p38j`).

## Target Roster — Part B: Other Major WW2 European Oil Refineries & Synthetic Plants

### Tier 2 — The Axis Synthetic Fuel "Big Four" (USAAF 8th/15th AF & RAF Oil Plan, May 1944–April 1945)

| Target | Region / Theatre Pack | Coordinates | Historical Significance & Layout |
| --- | --- | --- | --- |
| **Leuna–Merseburg** (I.G. Farben Ammoniakwerke) | `germany-central-1944` | `51.3160° N, 12.0120° E` | Largest single synthetic oil plant in the Reich (~600 kt/yr Bergius hydrogenation, aviation fuel); 3 km × 1.5 km complex with colossal compressor halls, gasometers, cooling towers, 14+ stacks, massive smoke-screen ring, and the heaviest flak concentration in Europe (22+ major raids) |
| **Pölitz** (Hydrierwerke Pölitz AG, N of Stettin) | `poland-west-1944` / `germany-north-1944` | `53.5580° N, 14.5570° E` | 2nd largest synthetic aviation-fuel complex (~580 kt/yr); Oder river barge terminals, coal-hydrogenation stalls, and dispersed tank farms |
| **Brüx / Most** (Sudetenländische Treibstoffwerke, Záluží) | `czechia-1944` | `50.5695° N, 13.5975° E` | Major brown-coal hydrogenation works (~450 kt/yr); bombed heavily by 8th/15th AF & RAF from May 1944 through Jan 1945 |
| **Blechhammer North & South / Heydebreck** (Upper Silesia) | `poland-west-1944` | `50.3380° N, 18.2730° E` | Twin synthetic hydrogenation + chemical works targeted by 15th AF B-17/B-24 deep-penetration raids from Italy (Jul–Dec 1944) |

### Tier 3 — Secondary Strategic Synthetic & Crude Refineries Across Europe

| Group | Plants | Region Packs | Historical Role |
| --- | --- | --- | --- |
| **Central German BRABAG Belt** | **Zeitz–Tröglitz** (`51.064° N, 12.192° E`), **Böhlen** (`51.196° N, 12.371° E`), **Lützkendorf** (`51.304° N, 11.868° E`), **Magdeburg–Rothensee** (`52.176° N, 11.675° E`), **Schwarzheide–Ruhland** (`51.484° N, 13.862° E`) | `germany-central-1944` | Core brown-coal hydrogenation & Fischer–Tropsch plants repeatedly hit during the May–Sept 1944 Oil Campaign |
| **Ruhr / Rhineland Coal-Oil Belt** | **Gelsenkirchen–Scholven** (`51.601° N, 7.015° E`) & **Gelsenberg** (`51.531° N, 7.033° E`), **Wesseling** (`50.818° N, 6.985° E`), **Bottrop–Welheim**, **Castrop-Rauxel**, **Sterkrade / Oberhausen–Holten** | `rhine-ruhr-1944` | Primary Ruhr synthetic fuel & benzol belt; upgrade existing `2004` to OSM-anchored GLB + multi-zone tank farms |
| **North Sea / Hamburg Refineries** | **Hamburg–Harburg** (Rhenania-Ossag / Ebano / Eurotank, `53.479° N, 9.963° E`), **Misburg–Hanover** (`52.382° N, 9.855° E`) | `germany-north-1944` | Major crude & lubricants refineries (aviation lubricating oil bottleneck in late 1944) |
| **Danube & Central-East Crude Belt** | **Vienna–Lobau / Schwechat / Floridsdorf / Moosbierbaum** (`48.165° N, 16.512° E`), **Bratislava–Apollo** (`48.141° N, 17.131° E`, bombed 16 Jun 1944), **Budapest–Almásfüzitő / Szőny / Csepel** (`47.728° N, 18.250° E`), **Sisak** & **Rijeka** (`45.327° N, 14.414° E`) | `germany-south-austria-1944`, `hungary-slovakia-1944`, `yugoslavia-nw-1944` | Danube barge & rail oil network carrying Romanian/Hungarian crude; 15th AF primary targets |
| **Galicia, Western Europe & Allied Hubs** | **Drohobycz–Borysław** & **Trzebinia** (`50.155° N, 19.465° E`), **Pechelbronn** (Alsace, `48.938° N, 7.821° E`), **Donges** / **Berre** (France), **Bari / Livorno / Trieste** (Italy), **Fawley** & **Stanlow** (UK) | `poland-east-1944`, `ukraine-west-1944`, `saar-pfalz-1944`, `italy-*`, `england-southeast-1944` | Regional crude oil fields, coastal refineries, and Allied fuel hubs |

## Requirements and constraints

- **Zero rebuild of `ISST v2` unless adding new OSM landmark rings:** Follow [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), and `docs/structures-playbook.md` (`<= 2` surfaces per consolidated GLB, colour-only PBR textures, `check_licenses.py` registration, DEM-fitted bilinear base grids as proven on `astra-romana.glb`).
- **Component-level destruction on landmark GLBs:** Pair each refinery GLB with `12–24` individually targetable `StrategicComponentSpec` zones (tank farms, distillation batteries, cracking towers, boiler houses, rail loading racks) in `strategic_facilities.json` so hitting one tank farm triggers local thermal spread, delayed BLEVEs (`20–90 s`), and a 60 km smoke banner without collapsing the entire 1.4 km complex from one bomb.
- **No overlapping procedural geometry on GLB landmarks:** Add a `renderProceduralShell: false` flag (or `"shapeKind": "landmark_zone"`) on `StrategicComponentSpec` when an authored GLB already provides the tanks/towers, so `StrategicFacilityKit` only draws fire, scorch/ruin overlays, and plumes over the GLB rather than double-drawing cylinders.
- **VFR flyability & `--globe` parity:** Ploiești (`balkans-romania-1944`) is `--globe`-only; all missions and online operations in Romania/Central Europe must validate cleanly under `tools/check_online_operations.py` and `--globe`.

## Plan

1. [ ] **Phase 1 — Landmark-Zone Integration & Ploiești Baseline (`Astra Română` + `Concordia Vega`):**
   - Add `"landmark_zone"` support in `StrategicFacilityKit` so authored refinery GLBs never double-render procedural tanks while still driving component integrity, BLEVEs, tank-lid debris, and 60 km developing plumes.
   - Add Ploiești 5th Flak Division radar/heavy-flak/light-flak sites (`aaa_sites.json`) and verify Târgșor / Mizil / Buzău / Otopeni airfields (`airfields.json`).
   - Add a `smoke-screen-generator` profile (`hazard_properties.json`) triggered by EWR raid detection over Ploiești and Leuna.
2. [ ] **Phase 2 — Complete Ploiești Operation Tidal Wave Complexes:**
   - Author OSM-anchored, DEM-fitted Round-2-grade GLB landmarks (`tools/blender/landmarks/`) for **Româno-Americană**, **Columbia Aquila**, **Unirea Speranța / Standard**, **Creditul Minier (Brazi)**, and **Steaua Română (Câmpina)** with `strategic_facilities.json` multi-component hazard maps and rail loading yards dispatching fuel trains.
   - Author single-player missions: *Operation Tidal Wave — Low-Level B-24 Strike on Ploiești (1 Aug 1943)* and *15th AF High-Altitude Raid on Astra Română (Jun 1944)*.
   - Author Online Theatre Operation `ploiesti-oil-campaign-1944.json` (15th AF B-24J / B-17G / P-51D / P-38J vs Luftwaffe & Romanian Bf 109 G-6 / Bf 110 G-4, defending all 7 refineries + fuel trains + rail corridors).
3. [ ] **Phase 3 — Reich Synthetic Fuel "Big Four" (Leuna, Pölitz, Brüx/Most, Blechhammer):**
   - Author consolidated landmark GLBs + multi-component `strategic_facilities.json` entries + heavy flak rings for Leuna–Merseburg, Pölitz, Brüx/Most, and Blechhammer.
   - Author Online Theatre Operation `central-germany-oil-campaign-1944.json` (8th AF vs Reich Defense around Leuna / Zeitz / Böhlen / Brüx) and expand `big-week-strategic-raids-1944` / `oil-campaign-playlist.json`.
4. [ ] **Phase 4 — Ruhr, Danube & Regional Refineries (Wesseling, Scholven GLB, Vienna–Lobau, Bratislava–Apollo, Budapest, Sisak/Rijeka):**
   - Upgrade Gelsenkirchen–Scholven (`2004`) to an authored GLB and add Tier 3 European refineries across `rhine-ruhr-1944`, `germany-north-1944`, `germany-south-austria-1944`, `hungary-slovakia-1944`, and `yugoslavia-nw-1944`.
   - Connect refinery `outputMultiplier` directly to `OnlineLogisticsModel` coalition fuel/aircraft-replenishment rates and `TrafficWorld` fuel-train dispatch frequency.

## Acceptance and verification

- Every authored refinery landmark passes `tools/check_structures.py`, `tools/check_licenses.py`, and in-engine `--globe` flyover visual checks with zero floating/buried tanks.
- Every Ploiești and European Oil Campaign online operation passes `python3 tools/check_online_operations.py` and dedicated `--globe` MP E2E tests.
- Bombing any refinery tank farm triggers progressive thermal spread, delayed BLEVEs, and a developing wind-carried oily-black plume visible from 40–60 km without frame-pacing regressions (`<= 0.45 ms` GPU plume budget).

## Risks and decisions

- **Landmark GLB triangle & VRAM budgets:** Giant 1.5–3.0 km complexes (Leuna, Astra Română) must remain consolidated to `<= 2` surfaces and colour-only PBR textures (`spec 0029`) so streaming into a dense target cluster never stalls flight.
- **High-altitude smoke screening vs VFR playability:** Defensive smoke pots over Ploiești/Leuna obscure the target visually without violating `tools/weather_flyability.py` airfield VFR minimums (`>= 12 km` regional visibility).

## Remaining work

- Campaign-layer follow-ups: Ploiești & Central Germany Oil Campaign SP missions, Online Theatre Operations (`ploiesti-oil-campaign-1944.json`, `central-germany-oil-campaign-1944.json`), radar-triggered `smoke-screen-generator` screening veils, and `OnlineLogisticsModel` / fuel-train feedback.

## Changelog

- 2026-12-30 — initial plan — Created master planning spec for Romanian Ploiești refineries (Operation Tidal Wave & 15th AF Oil Campaign) and major WW2 European oil refineries.
- 2027-01-02 — landmarks/starts/AAA delivered — Delivered all 7 Ploiești/Prahova Tidal Wave refinery GLBs, the Reich Big Four synthetic fuel GLBs, 4 Danube/Ruhr/Rotterdam flagship refinery GLBs, Tier-3 European refineries, airborne starts, multi-component `strategic_facilities.json` zones, and Festung Ploiești + European flak rings via [Spec 0212](0212-european-industrial-complexes-and-refineries.md).
