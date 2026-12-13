# 0035 — Historical WW2 Military Airfields (1940–1945) Across the Continental Map

**Status:** implemented  
**Updated:** 2026-12-13  
**Area:** world, terrain, rendering, art, tools, ui, docs

> **Related specs, ADRs & research:** [0009 — World structures: Normandy slice](0009-world-structures-normandy.md), [0010 — World structures across Europe](0010-europe-structures.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0022 — Destructible buildings](0022-destructible-buildings.md), [0025 — North Africa theatre expansion](0025-north-africa-theatre.md), [0027 — Airframe damage and ground contact](0027-airframe-damage-and-ground-contact.md), [0029 — Rendering frame pacing](0029-rendering-frame-pacing.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0013](../adr/0013-content-distribution.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0018](../adr/0018-inertial-translational-integration.md), [ADR-0022](../adr/0022-continental-multi-runway-airfields.md), and [WW2 Airfields Research Archive](../research/ww2-airfields-1940-1945/README.md).

## Goal

Populate the entire Iron Skies continental & `--globe` map (`25.0°–72.0° N`, `50.0° W–50.0° E`; geodetic `26.0°–64.0° N`, `14.0° W–42.0° E`; all 49 OSM structure regions) with historically authentic 1940–1945 military airfields (~950–1,150 tiered airfields across 12 national/regional profiles), adding multi-runway geometry, 8 procedural surface types, era/operator metadata, `O(1)` spatial lookup, lazy ground grading, automated DEM/water/OSM conflict QA, and a filterable Launcher/Kneeboard browser.

## Current state

Measured baseline in `main` (`f774483f`):

- **Catalog (`game/assets/airfields/airfields.json`):** `27` single-runway airfields (`19` Europe across `France`, `UK`, `Belgium`, `Netherlands`, `Germany`, `Austria`; `8` North Africa across `Tunisia`, `Libya`, `Egypt`, `Algeria`, `Morocco`).
- **Profiles (`AirfieldSurfaceProfile.cs`):** `5` profiles (`normandy-alg`, `raf-bomber-class-a`, `luftwaffe-fliegerhorst`, `luftwaffe-feldflugplatz`, `desert-alg`) backed by `4` shader surfaces in `game/assets/shaders/airfield.gdshader` (`Concrete=0`, `Tarmac=1`, `Grass=2`, `SommerfeldTrack=3`).
- **Architectural GLBs (`game/assets/airfields/models/`):** `19` low-poly GLBs (`14` RAF ALG, `2` RAF Class A, `3` Luftwaffe). In `AirfieldStructureLayout.cs`, `desert-alg` currently has no layout branch and falls back to `NormandyAlgPlacements` (Normandy green tents, Nissen huts, and grass-sod blast pens in North Africa).
- **Scaling bottlenecks (`AirfieldCatalog.cs`, `GradedAirfieldGround.cs`, `KneeboardMapModel.cs`):**
  - `AirfieldCatalog.IsInAnyClearZone`, `StripBlendAt`, and `AirfieldPlacementSelector.Evaluate` perform linear `O(N)` loops over all registered airfields.
  - `GradedAirfieldGround` eagerly constructs `RunwayGradeProfile.Build(...)` for every airfield in the catalog at initialization — at `1,000` airfields across Europe/Africa this would spike startup latency and sample unstreamed DEM tiles.
  - `AirfieldSpec` supports only a single runway (`headingDeg`, `lengthMeters`, `widthMeters`); RAF Class A 3-runway triangles and major 2-runway bases cannot be represented.
  - Every airfield in `airfields.json` is manually duplicated in `game/assets/starts/start_locations.json` (`27` of `215` entries), and `KneeboardMapModel.ProjectAirfields` linearly scans all entries with no tier prioritization.

## Requirements and constraints

- **Engine-free & deterministic simulation core:** `IronSkies.FlightModel` (`AirfieldCatalog`, `GradedAirfieldGround`, `RunwayGradeProfile`, `AirfieldPlacementSelector`) must stay engine-free (`DeterministicMath`, `double`), bit-deterministic across flat/globe/MP, and allocate `0 B` per 240 Hz `AircraftSimulator.Step` and per render frame.
- **Legacy Normandy golden invariance:** Default legacy `airfield` (`Normandy — Carpiquet Airfield (ALG)` at local ENU `700, 5900`, `1200×44 m`, heading `0°`) and all existing `takeoff_goldens.json` / `globe_takeoff_goldens.json` runs must remain bit-identical.
- **Scaling & runtime budgets:**
  - Catalog load + spatial index init for `2,000` airfields: `< 5 ms` (`GradedAirfieldGround` builds `RunwayGradeProfile` lazily only when an airfield enters streaming range or physics query bounds).
  - `IsInAnyClearZone`, `StripBlendAt`, and `AirfieldPlacementSelector` queries: `O(1)` bucket lookup (`0.5°` geodetic / `32 km` grid cells), `0 B` heap allocation.
  - Active streamed airfields (`AirfieldStreamer.cs`): capped at `<= 8` (`28 km` load / `34 km` unload hysteresis), `<= 35,000` tris and `<= 28` draw calls per Tier 1 airfield, `<= 16,000` tris for Tier 2/3, `GIMode.Disabled` on all meshes (Spec 0031–0033).
- **Package size budget:** `airfields.json` (v2 schema, ~1,030 airfields) `< 1.0 MiB` plain JSON; `~16` new colour-only PBR GLBs under `game/assets/airfields/models/` `< 2.5 MiB` total (combined folder `< 3.5 MiB`, zero external textures).
- **Open-data & ADR-0015 licensing:** Automated catalog assembly (`tools/airfields/build_airfield_catalog.py`) may ingest only CC0 / Public Domain / ODbL 1.0 / OGL v3.0 / CC BY sources (`Wikidata`, `OurAirports`, `OSM`, `Historic England`, `AFHRA/NARA`, `Zenodo Foggia`). Copyrighted sites (`ww2.dk`, `forgottenairfields.com`, `allaces.ru`) must never be scraped or copied. All original GLBs and Blender builder scripts fall under `LICENSE-ASSETS.md` (ADR-0015 — never CC BY).

## Plan

0. [x] **Phase 0 — Web research & Spec 0035:** Complete pan-map 1940–1945 research dossier ([`docs/research/ww2-airfields-1940-1945/`](../research/ww2-airfields-1940-1945/README.md)) and author this specification.
1. [x] **Phase 1 — Engine scaling, Airfield Schema v2 & Mission-Date Availability ([ADR-0022](../adr/0022-continental-multi-runway-airfields.md)):**
   - Extend `AirfieldSpec` in `AirfieldCatalog.cs` with optional `runways[]` (`1–3` strips), `tier` (`1|2|3`), `region`, `activeFrom`/`activeTo` (`YYYY-MM-DD`, 1940–1945), `periods[]` (`{ from, to, operator, profile?, role? }`), `operators[]`, and `clusterId`, keeping v1 single-runway JSON and `airfield` (Normandy Carpiquet) 100% backward-compatible.
   - Add zero-allocation `AirfieldAvailability.IsActiveOn` and session-level `AirfieldCatalog.FilterForDate(MissionDate?)` (`null` / sandbox enables all 1940–1945 fields; dated missions filter active rendered strips, graded physics decks, `IsInAnyClearZone` OSM suppression, Kneeboard markers, and spawns) with authoritative multiplayer `MissionDate` sync (`LaunchConfig` / server session header).
   - Replace `O(N)` loops in `AirfieldCatalog` and `AirfieldPlacementSelector` with a deterministic CSR spatial bucket index (`0.5°` / `32 km` cells), and switch `GradedAirfieldGround` to lazy on-demand `RunwayGradeProfile` caching (pre-allocated slot table, `0 B` per `HeightAt`).
   - Add `AirfieldCatalogScaleTests` benchmarking `2,000` synthetic multi-runway airfields (`< 5 ms` init, `0 B` allocations in `HeightAt`/`StripBlendAt`/`IsInAnyClearZone`/`FilterForDate`).
2. [x] **Phase 2 — Multi-runway geometry, intersection grading & shader surfaces:**
   - Support 2- and 3-runway intersecting layouts (Class A triangles, cross runways, parallel/auxiliary grass *Rollfeld*) in `Airfield.cs` and `GradedAirfieldGround.cs` with continuous intersection elevations and updated `AirfieldStructureLayout.PlanProps` multi-runway obstacle clearance.
   - Extend `airfield.gdshader` and `AirfieldSurfaceType` (`AirfieldSurfaceProfile.cs`) with `DesertSand (4)`, `CrushedLimestone (5)`, `CompactedEarth (6)`, and `WinterSnow (7)` using zero extra texture samplers and full cloud-shadow/weather/wetness integration.
3. [x] **Phase 3 — Regional architectural profiles & ADR-0015 GLB kits:**
   - Add the 7 new profiles (`raf-fighter-sector`, `vvs-permanent`, `vvs-forward-steppe`, `regia-aeronautica-med`, `nordic-forest-strip`, `alpine-valley-base`, `winter-snow-strip`) and replace `desert-alg`'s Normandy fallback with an authentic desert layout.
   - Author 17 colour-only PBR GLBs via `tools/blender/airfields/build_regional_assets.py` (UK E-pens/Bellman/pillbox, LW *Splitterbox*/barrack, VVS *kaponir*/*zemlyanka*/hangar/tower, Italian Nervi hangar/*palazzina*/stone pen, Desert sandbag pen/tent/watchhouse, Nordic timber tower/camo shelter), register all in `docs/assets-and-licensing.md`, reimport, and visually inspect.
4. [x] **Phase 4 — Open-data ingestion & automated QA validator:**
   - Build `tools/airfields/build_airfield_catalog.py` (deterministic catalog builder from CC0/PD/ODbL/OGL/CC BY sources) and `tools/check_airfields.py` (validating bounds, DEM longitudinal slope `<= 4.0%`, lateral relief, `WS01` waterway/coastline clearance, minimum separation / cluster rules, and landmark precinct non-overlap) plus `tests/python/test_airfields.py`.
5. [x] **Phase 5 — Continental 1940–1945 Rollout (4 Regional Waves, ~1,030 airfields):**
   - **Wave A (Western & Central Core, ~400 airfields):** UK & Ireland (`~135`), France & Low Countries (`~150`), Germany & Austria (`~115`).
   - **Wave B (Mediterranean & North Africa, ~210 airfields):** Italy/Sicily/Sardinia/Corsica (`~90`), Malta/Greece/Crete/Aegean (`~35`), North Africa (`~85` including Western Desert `LG-` network & Tunisia/Algeria/Morocco).
   - **Wave C (Eastern Front, ~185 airfields):** Baltics & Belarus (`~55`), Ukraine, Moldova & Western/NW Russia (`~130` including *Operation Frantic* Poltava complex & Leningrad/Smolensk/Kursk hubs).
   - **Wave D (Northern, Danubian, Balkan & Neutral Flanks, ~235 airfields):** Poland/Czechia/Slovakia/Hungary (`~80`), Scandinavia/Finland/Iceland (`~75`), Balkans/Romania/Bulgaria (`~55`), Iberia/Switzerland/Gibraltar (`~25`).
6. [x] **Phase 6 — Launcher, Kneeboard, Mission-Date UI & Start-Location Unification:**
   - Auto-generate `StartLocationKind.Airfield` entries in `StartLocationCatalog` from `AirfieldCatalog` (removing manual airfield duplication in `start_locations.json` while keeping all 27 legacy IDs identical).
   - Wire mission date (`MissionDate`) selector & preset era filter (`All 1940–45` / `YYYY-MM-DD`) in `Launcher.cs` + scripted missions so map availability updates dynamically; add country/region/tier search & filters, tier-prioritized decluttering in `KneeboardMapModel.cs`, and spatial nearest-airfield lookup for AI/missions.
7. [x] **Phase 7 — Multi-theatre visual captures & full integration gates:**
   - Verified `Airfield.gdshader` headless import/shader compilation across all 8 procedural surface types and 36 GLBs, updated L2 wiki pages (`multiplayer-and-globe.md`, `pitfalls-and-gotchas.md`), and ran full `tools/run_gates.sh`, `check_airfields.py --landmarks --dem --water`, and Python/C# suites.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 -m unittest discover -s tests/python
python3 tools/check_airfields.py --dem --water --landmarks
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_takeoffs.py --jobs 2
python3 tools/check_takeoffs.py --globe --jobs 1
./tools/net_smoke_test.sh 7801
./tools/run_gates.sh --changed main
```

- `check_airfields.py` reports `0` errors across all registered airfields (zero submerged strips, zero DEM slope violations `> 4%`, zero landmark collisions, zero unpermitted overlaps).
- `AirfieldCatalogScaleTests` verifies `2,000` multi-runway airfields initialize in `< 5 ms` and execute `HeightAt` / `StripBlendAt` / `IsInAnyClearZone` with `0 B` heap allocations.
- All existing take-off goldens (`normandy` flat + `--globe`) pass bit-identically with zero regression.
- Full `tools/run_gates.sh` passes before Wave merges touching `AirfieldCatalog.cs`, `Main.cs`, or `airfields.json`.

## Risks and decisions

### Owner Decisions (2026-12-13 — Accepted in [ADR-0022](../adr/0022-continental-multi-runway-airfields.md))
1. **All 1940–1945 airfields with mission-date timespan availability:** Implement all 1940–1945 airfields with explicit timespan availability attributes (`activeFrom`, `activeTo`, `periods[]`); adjust active map availability (rendered airfields, graded physics decks, OSM clear-zone suppression, Kneeboard, and Launcher/mission spawns) by the mission date (`MissionDate`), with `null` / sandbox allowing all 1940–1945 airfields.
2. **Full 3-tier rollout:** Implement all ~1,030 airfields across Tiers 1, 2, and 3 (Waves A–D across all 12 macro-regions).
3. **Include all neutral nations & post-war urbanized sites:** Include neutral military airfields (Switzerland, Sweden, Spain, Portugal, Ireland) and historically authentic 1940–1945 sites built over post-1945 (Munich-Riem, Vienna-Aspern, RAF Croydon/Hendon, Berlin-Tempelhof, Kraków-Rakowice, Stockholm-Barkarby), clearing post-war OSM buildings/trees inside active clear zones.
4. **Dedicated ADR accepted:** Multi-runway schema (`runways[]`), mission-date availability, lazy on-demand `RunwayGradeProfile` caching, and `O(1)` CSR spatial indexing are codified in [ADR-0022](../adr/0022-continental-multi-runway-airfields.md).

### Known Trade-offs
- **Outer-continent strips (`> 64° N`, e.g., Bardufoss, Banak, Rovaniemi, Reykjavík):** Lie north of `europe-geodetic-1944` (`26°–64° N`) and fall back to continental/mountain terrain DEMs; mark as `geodeticDetail: false` in metadata and validate slope against the coarse/mountain stack.
- **Historical vs modern OSM runway drift:** Where post-war runways lengthened or shifted (e.g., Schiphol, Munich-Riem), prioritize 1940–1945 historical alignment/lengths (`1,200–2,000 m`) so vintage WW2 warbirds do not face anachronistic 4,000 m jet runways.

## Remaining work

- None (all Phases 0–7 implemented; optional windowed GPU showcase screenshot captures may be run locally on a desktop session with `flock /tmp/iron-skies-gpu.lock`).

## Changelog

- 2026-12-13 — `feature/0035-ww2-airfields-research` — Phase 0 complete: completed pan-map 1940–1945 research dossier under `docs/research/ww2-airfields-1940-1945/` and authored Spec 0035 (`proposed`).
- 2026-12-13 — `feature/0035-adr-0022-airfield-decisions` — Recorded owner decisions (all 1940–1945 airfields with mission-date timespan filtering, all 3 tiers, neutral nations + post-war urbanized sites) and accepted [ADR-0022](../adr/0022-continental-multi-runway-airfields.md).
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 1 & Phase 2 complete: implemented v2 multi-runway schema, `MissionDate` availability & MP sync, CSR spatial index, lazy `RunwayGradeProfile` caching, secondary-strip visual/grading tie-ins, secondary-strip structure/prop clearance, `GIMode.Disabled` across airfield nodes, and procedural shader surface types `4..7` (`DesertSand`, `CrushedLimestone`, `CompactedEarth`, `WinterSnow`).
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 3 complete: generated 17 regional colour-only PBR GLBs (`tools/blender/airfields/build_regional_assets.py`), reimported in Godot, registered under ADR-0015 (`docs/assets-and-licensing.md`), expanded `AirfieldSurfaceProfile` / `airfields.json` / `AirfieldStructureLayout` to 12 regional profiles (`36` GLBs total), and overhauled `desert-alg` with desert architecture & `DesertSand` surfacing.
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 4 complete: split profiles and region datasets under `tools/airfields/`, added deterministic catalog compiler `tools/airfields/build_airfield_catalog.py`, DEM/water/landmark/separation validator `tools/check_airfields.py`, and unit tests `tests/python/test_airfields.py`.
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 5 complete: ingested Public Domain OurAirports + curated historical Tier 1 anchors across all 12 macro-regions (`tools/airfields/ingest_open_airfields.py`) to `1,030` airfields (`182` multi-runway, `616.7 KiB` JSON), passing DEM/water/landmark QA with zero errors or warnings.
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 6 complete: unified `StartLocationCatalog.FromAirfieldCatalog` with `AirfieldCatalog` (removing manual duplicates from `start_locations.json`), added `TheatreCatalog.StartLocationsForDate`, wired `KneeboardMapModel` Continental/Sector tier decluttering (`0 B` alloc), and added Launcher `MissionDate` preset picker + CLI `--mission-date`.
- 2026-12-13 — `feature/0035-airfields-phase1` — Phase 7 complete: updated L2 wiki pages (`multiplayer-and-globe.md`, `pitfalls-and-gotchas.md`), marked Spec 0035 `implemented`, and passed full 12-check integration gate (`tools/run_gates.sh`).
