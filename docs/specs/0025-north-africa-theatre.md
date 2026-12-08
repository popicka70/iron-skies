# 0025 — North Africa theatre expansion

**Status:** active  
**Updated:** 2026-12-08  
**Area:** world, terrain, atmosphere, starts, tools, docs

> **Related specs & ADRs:** [0001 — Continental terrain detail](0001-continental-terrain.md), [0010 — World structures across Europe](0010-europe-structures.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0024 — Regional variable weather and continental weather maps](0024-regional-variable-weather.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0014](../adr/0014-round-earth-world.md).

## Goal

Expand the playable Iron Skies world southward across the Mediterranean into **North Africa** (`25.0°–37.5° N`, `10.0° W–35.0° E`: Morocco, Algeria, Tunisia, Libya, and Egypt) on the continental `europe-1944` / `--globe` WGS84 stack—adding historical 1941–44 start locations, arid/desert weather presets, southern geodetic DEM and Sentinel-2 imagery tiles, and regional OSM structures, airfields, and landmarks.

## Current state (Phase 0 audit, 2026-12-08)

Measured coverage across North Africa (`25.0°–37.5° N`, `10.0° W–35.0° E`) in the local workspace:

| Layer / asset | Bounds & resolution | North Africa (`25°–37.5° N`, `10° W–35° E`) coverage | Measured gaps |
| --- | --- | --- | --- |
| `europe-1944` (`ETOPO1` 2 km + `Blue Marble` 976.6 m/px) | `boundsWgs84 = [-50..50, 25..72]`, projected on `EPSG:32630` `±2,000 km` (`SW 29.88° N / -21.57° E`, `S-mid 31.22° N / -0.99° E`, `SE 29.29° N / 19.27° E`) | Covers Morocco (`≥ 29.9° N`), northern Algeria, Tunisia, and western Libya up to `~19.27° E` | Flat UTM square stops west of Cyrenaica (`> 19.3°–21.6° E`: Benghazi, Tobruk, Derna) and all of Egypt (`25°–33° E`) |
| `europe-500m-1944` & `europe-250m-1944` (`GLO-90`) | `boundsWgs84 = [-40..40, 29..68]` on same `±2,000 km` `EPSG:32630` square | Same `±2,000 km` footprint (`29.29°–37.5° N`, west of `~19.3° E`) | Same eastern/southern cutoff beyond `±2,000 km` UTM30N |
| `europe-90m-tiles-1944` & `europe-30m-tiles-1944` + `ortho` | 64.08 km UTM tiles (`63 × 63` grid) | `402` height tiles (`iy = 47..62`, `29.24°–37.49° N`, `-9.60°–21.57° E`); `405` ortho tiles (`399` at `120 m`, `6` at `30 m`) | Stops at `21.57° E`; no tiles in eastern Libya (`> 21.6° E`) or Egypt |
| `GlobeDatum` (`egm2008-europe.gz`) | `2403 × 1131` (2.5 arc-min) covering `[-50..50° E] × [24.92°..72.0° N]` | **100% covered** across all of North Africa (`25°–37.5° N`, `10° W–35° E`) | None |
| `europe-geodetic-1944` (`--globe` `h75/h300/h1200` + `rgb225/rgb900`) | Catalog `bounds = [-14, 26, 42, 64]` (`2,128` pages/tier, `4.1 GiB`); `GeodeticTerrain.Catalog` accepts `south ≥ 26` | **100% covered across `26.0°–64.0° N`, `14.0° W–42.0° E`** (`+336` new pages/tier in `26°–32° N`, `4,162` shared edges verified per tier, `99.96336%` RGB coverage above `+1 m` terrain) | Phase 2 complete (`25°–26° N` south of `egm2008-europe.gz` geodetic bound `26° N` remains out-of-bounds) |
| `europe-geodetic-detail-1944` (`rgb3600`, ~31 m N–S) | Half-degree S2GM `2024/Q3` land pages (`5,291` total, `3.1 GiB`) | `687` tiles in `32.0°–37.5° N` + **`148` new Phase 2 tiles `< 32° N`** (`108` built + `1` cached in Egypt/Suez `[24.5, 29.0, 34.5, 32.5]`, `40` built + `7` cached in Marrakech/High Atlas `[-10.0, 29.5, -6.0, 32.5]`) | Remaining Sahara desert cells `< 32° N` outside the Egypt/Suez & Marrakech corridors |
| `europe-rivers.json` (Natural Earth 1:10m) | `191` continental rivers (`±2,050 km` `EPSG:32630` clip) | `3` Moroccan systems south of `37.5° N` (`Moulouya`, `Oued Sebou`, `Oum Er Rbia`) | `Medjerda` & `Chelif` absent from NE 1:10m; `Nile`/`Rosetta`/`Damietta`/`Suez Canal` sit at `~3,200–3,623 km` E beyond `±2,050 km` flat clip (deferred to Phase 3 OSM `build_waterways.py`) |
| Structures / Forests / Mountain patches | `theatres/structures-regions.toml` (`45` EU + `4` North Africa regions), `theatres/forests.toml`, `17` patches | Phase 3a+3b built locally: `tunisia-1944` (`19,099` cells, `34.1 MiB`), `libya-1944` (`17,766` cells, `39.7 MiB`), `egypt-delta-1944` (`23,986` cells, `45.4 MiB`), `algeria-morocco-1944` (`72,783` cells, `167.4 MiB`); `6` authored colour-only PBR North Africa landmarks + `globe_only: true` starts | OSM `build_waterways.py` (Nile/Suez/Medjerda/Chelif), forests, and optional High/Tell Atlas `50 m` patches |
| Start locations (`start_locations.json`, `start_locations_landmarks.json`) & Airfields (`airfields.json`) | `215` city/airfield entries (`39` countries; `22` North Africa cities + `8` North Africa airfields in `airfields.json` across `5` profiles including `desert-alg`) + `424` landmark entries (`6` North Africa `globe_only: true` landmarks) | All `22` North Africa cities, `8` 1941–44 runway airfields, and `6` iconic North Africa landmarks (`globe_only: true`) active across Morocco, Algeria, Tunisia, Libya, and Egypt | None |

## Requirements and constraints

- **Zero binary terrain bundles in git (ADR-0013):** Never commit generated terrain bundles under `game/assets/terrain/*-1944/`. Phase 2 geodetic/ortho tiles stay local and git-ignored.
- **Engine-free & deterministic core:** All `StartLocationCatalog` and `WeatherPreset` / `RegionalWeatherMap` evaluations remain pure C# (`double` + `DeterministicMath`), zero-allocation in simulation ticks, and bit-identical across `--globe` and flat modes.
- **Existing Europe invariance:** Existing European starts, `calm` baseline, takeoff goldens (`tests/data/takeoff_goldens.json` and `globe_takeoff_goldens.json`), and existing weather presets remain byte-identical.
- **Open/free data only:** Copernicus GLO-90/GLO-30, Sentinel-2 `S2MSI_L3__MCQ` (`2024/Q3`), Geofabrik Africa OSM extracts (ODbL 1.0), and GHSL `GHS-BUILT-S` (CC BY 4.0); all committed assets/media registered per `tools/check_licenses.py`.

## Plan

1. [x] **Phase 0 — Audit & spec:** Measure exact North Africa (`25°–37.5° N`, `10° W–35° E`) coverage across flat UTM, tiled 90/30 m, geodetic `--globe`, datum, rivers, structures, forests, and starts; author `docs/specs/0025-north-africa-theatre.md` and register in `docs/specs/README.md`.
2. [x] **Phase 1 — North Africa starts, desert weather & `--globe` continuity (this branch):**
   - Add `22` historical 1941–44 North African starts (`globe_only: true`, airborne `600 m` AGL) across `Morocco` (Casablanca, Rabat, Tangier, Marrakech), `Algeria` (Algiers, Oran, Constantine, Annaba), `Tunisia` (Tunis, Bizerte, Sfax, Gabès), `Libya` (Tripoli, Benghazi, Tobruk, Derna), and `Egypt` (El Alamein, Mersa Matruh, Alexandria, Cairo, Port Said, Suez) in `game/assets/starts/start_locations.json`, updating `StartLocationCatalogTests` latitude bounds (`[25.0, 71.0]` / `[26.0, 64.0]`).
   - Add two curated North Africa v2 regional weather presets in `game/assets/weather/presets/` (`desert-clear.json`, `khamsin-dust.json`) while keeping existing presets byte-identical.
   - Add `tests/IronSkies.FlightModel.Tests/NorthAfricaTheatreTests.cs` verifying coordinate bounds, unique IDs, `globe_only: true`, finite `--globe` WGS84/ECEF/local ENU projection, flight initialisation (`0` NaNs / `0` forbidden tokens), and North Africa weather preset validation + zero-alloc sampling.
   - Capture 3 verified `1280×720` `--theatre europe-1944 --globe --no-clouds` baseline screenshots inside current geodetic coverage (`>= 32° N`, e.g., `city-tunis`, `city-derna`, `city-tangier`) under `docs/media/north-africa/`, inspect all 3, and run full verification gates.
3. [x] **Phase 2 — Southern geodetic DEM & Sentinel-2 imagery corridor (`26°–32° N`):**
   - Added `--extend` contiguous union-bounds logic to `tools/build_globe_terrain.py` (with unit tests in `tests/python/test_globe_terrain.py`), extended `europe-geodetic-1944` across `--bounds -14 26 42 32` (`+336` pages/tier -> `2,128` pages/tier, union `bounds = [-14, 26, 42, 64]`, verified by `tools/check_globe_terrain.py`), and generated `148` new `rgb3600` detail ortho pages (`5,143 -> 5,291` total) for Egypt/Suez (`[24.5, 29.0, 34.5, 32.5]`, `108` built / `48.77 MiB`) and Marrakech/High Atlas (`[-10.0, 29.5, -6.0, 32.5]`, `40` built / `33.94 MiB`).
   - Audited `GeodeticTerrain.cs` / `GeodeticImagery.cs` (`< 32° N` bounds & negative-longitude detail windows confirmed clean) and `tools/mapgen/build_rivers.py` (`ne_10m_rivers_lake_centerlines.geojson` lacks `Medjerda`/`Chelif`, while `Nile`/`Rosetta`/`Damietta`/`Suez Canal` sit outside `europe-1944`'s `±2,050 km` `EPSG:32630` clip; kept `europe-rivers.json` unchanged for flat compatibility and deferred North Africa waterways to Phase 3 OSM `build_waterways.py`).
   - Added southern-corridor `GeodeticDetailGrid` and installed-bundle assertions to `tests/IronSkies.FlightModel.Tests/NorthAfricaTheatreTests.cs`, and captured 3 verified `1280×720` `--theatre europe-1944 --globe --no-clouds` screenshots in `docs/media/north-africa/` (`04-cairo-nile-delta.jpg`, `05-el-alamein-coast.jpg`, `06-marrakech-high-atlas.jpg`).
   - Optional High Atlas / Tell Atlas `50 m` GLO-30 mountain patches remain deferred to Phase 3.
4. [~] **Phase 3 — North Africa OSM structures, airfields & landmarks:**
   - [x] Lifted `tools/mapgen/structures_common.py` (`projected_region_bounds`) southern latitude clamp from `34° N` to `25° N` with unit tests in `tests/python/test_height_source.py`.
   - [x] Added `northafrica` era rules (`tools/mapgen/era/northafrica.toml`) and palette (`game/assets/structures/palettes/northafrica.json`), defined `tunisia-1944`, `libya-1944`, `egypt-delta-1944`, and `algeria-morocco-1944` (`height_source = "geodetic"`, `ownership = "extracts"`), appended to `theatres/structures-regions.toml`, regenerated `game/export_presets.cfg`, and pinned Geofabrik Africa + GHSL `structures.lock.json` for all 4 regions.
   - [x] Built and verified local git-ignored structure bundles (`tools/check_structures.py --digest --registry theatres/structures-regions.toml`: `49` installed regions, `5,555` shared cells, `2,333` shared blocks, `0` duplicate object id issues, `0` issues):
     - `tunisia-1944`: `19,099` cells, `572,635` records, `10,188` meshes, `34.1 MiB`, `1` landmark, digest `a35b5200f72bbbc9b8f88884be981b83418cc1921589b9800cf5fd9c980a85e4` (`20,904` files).
     - `libya-1944`: `17,766` cells, `1,184,339` records, `15,955` meshes, `39.7 MiB`, `1` landmark, digest `85a40670e93d763352e2df69ee68ced232f37c20f6d6c7e3a7e5f55897a2d4d5` (`20,416` files).
     - `egypt-delta-1944`: `23,986` cells, `300,050` records, `9,437` meshes, `45.4 MiB`, `3` landmarks, digest `1a5cf25325c29b69cb905b4b1a98f7660539b3734ac7a71094d611a2ff2d9e36` (`26,640` files).
     - `algeria-morocco-1944`: `72,783` cells, `5,037,217` records, `63,247` meshes, `167.4 MiB`, `1` landmark, digest `d082af2615b97675ecd600ebe5e9235fb91bfad4d3713acf08acb7c3ac727a04` (`82,634` files).
   - [x] Added `desert-alg` profile and `8` historical 1941–44 North Africa runway airfields (`airfield-tunis-el-aouina`, `airfield-tripoli-castel-benito`, `airfield-benghazi-benina`, `airfield-tobruk-el-adem`, `airfield-el-alamein-lg104`, `airfield-cairo-west`, `airfield-algiers-maison-blanche`, `airfield-casablanca-cazes`) in `game/assets/airfields/airfields.json` with matching `globe_only: true` runway starts in `game/assets/starts/start_locations.json`, updated C#/Python tests (`NorthAfricaTheatreTests`, `MultiAirfieldPlacementTests`, `AirfieldSurfaceProfileTests`, `AirfieldStructureLayoutTests`, `test_structures.py`), and captured 2 verified `1280×720` `--globe` screenshots (`07-tunis-structures.jpg`, `08-cairo-structures.jpg`).
   - [x] **Phase 3b — `algeria-morocco-1944` bundle + 6 authored North Africa landmarks:** built local `algeria-morocco-1944` (`5,037,217` records across `72,783` cells), authored `6` colour-only PBR (`0` textures, `<= 2.5 MB`, `meshes/generate_lods=false`, solid foundation/escarpment skirts) landmarks (`giza-great-pyramid`, `cairo-citadel`, `alexandria-qaitbay-citadel`, `tripoli-red-castle`, `tunis-zitouna-mosque`, `algiers-casbah-citadel`) via `tools/blender/landmarks/{maghreb_masonry,build_*}.py`, registered in `theatres/*/landmarks.toml`, added `africa/*` (`globe_only: true`) support in `tools/generate_landmark_starts.py` + `game/assets/starts/start_locations_landmarks.json` + unit tests (`NorthAfricaTheatreTests`, `test_generate_landmark_starts.py`), verified `check_fit.py` (`Plan IoU 0.8894–0.9873`) & `docs/art/north-africa-landmarks.md`, and captured `6` `768×480` `-model.jpg` previews + `6` `1280×720` `--globe --no-clouds` proof shots (`docs/media/north-africa/landmark-*.jpg`).
   - [ ] Remaining Phase 3 follow-ups: OSM `build_waterways.py` (Nile/Suez/Medjerda/Chelif), forests, and optional High Atlas / Tell Atlas `50 m` GLO-30 mountain patches.

## Acceptance and verification

```bash
dotnet test --nologo
python3 tools/check_licenses.py
./tools/run_gates.sh --jobs 2 --only build,unittest,python,licenses,mission,net
./tools/run_gates.sh --jobs 2 --only formation,strike,gunner
python3 tools/check_takeoffs.py --globe --jobs 1
```

- All 22 North Africa starts appear cleanly sorted under `Algeria`, `Egypt`, `Libya`, `Morocco`, and `Tunisia` in `Launcher.cs`, resolve finite WGS84/ECEF/UTM coordinates, and pass `StartLocationCatalogTests` + `NorthAfricaTheatreTests`.
- `desert-clear` and `khamsin-dust` load cleanly via `WeatherPresetDiscovery` / `WeatherPresetLoader` with zero diagnostics, zero allocations, and deterministic `NetWeatherMap` sync.
- 8 `1280×720` `--globe` screenshots in `docs/media/north-africa/` (`01`–`03` Phase 1 `>= 32° N`; `04`–`06` Phase 2 `29.9°–31.7° N` Cairo/Nile Delta, El Alamein coast, Marrakech/High Atlas; `07`–`08` Phase 3 live Tunis & Cairo OSM structures/roads) verify real satellite textures, terrain relief, sun lighting, North Africa OSM structures, and HUD compass headings.

## Risks and decisions

- **Southern geodetic boundary (`32.0° N`) in Phase 1:** `europe-geodetic-1944` currently stops at `south = 32` (`[-14, 32, 42, 64]`). Phase 1 registers all 22 historical starts (including `29.97°–31.63° N` Egypt and Marrakech) with `globe_only: true` and updates `StartLocationCatalogTests` to allow `[26.0, 64.0]` (matching `GeodeticTerrain.Catalog` `Bounds[1] >= 26`), while Phase 1 visual captures use `>= 32° N` starts that already have full GLO-90 + 30 m Sentinel-2 data until Phase 2 generates the `26°–32° N` geodetic pages.
- **Flat UTM square eastern boundary (`~19.3°–21.6° E`):** Eastern Libya and Egypt lie east of the `±2,000 km` `EPSG:32630` square, so `globe_only: true` is mandatory for North Africa expansion rather than expanding the planar UTM grid.

## Remaining work

- Phase 3 follow-ups: OSM waterways (`build_waterways.py` for Nile/Suez/Medjerda/Chelif), forests, and optional High Atlas / Tell Atlas `50 m` GLO-30 patches.

## Changelog

- 2026-12-08 — `feature/0025-north-africa-expansion` — Phase 0 audit complete; created spec 0025 with exact measured North Africa terrain/geodetic/ortho/vector coverage and 3-phase expansion plan.
- 2026-12-08 — `feature/0025-north-africa-expansion` — Phase 1 complete: added 22 historical North Africa starts (`Morocco`, `Algeria`, `Tunisia`, `Libya`, `Egypt`, `globe_only: true`) in `start_locations.json`, curated `desert-clear` and `khamsin-dust` weather presets, `NorthAfricaTheatreTests`, updated `StartLocationCatalogTests` latitude bounds, `docs/ROADMAP.md`, and 3 verified 1280×720 `--globe` captures in `docs/media/north-africa/`.
- 2026-12-08 — `feature/0025-north-africa-phase2` — Phase 2 complete: added `--extend` contiguous union-bounds support + unit tests to `tools/build_globe_terrain.py`, built `+336` `26°–32° N` geodetic DEM/S2GM pages (`europe-geodetic-1944` union `[-14, 26, 42, 64]`, `2,128` pages/tier, `4.1 GiB`) and `+148` `rgb3600` detail pages (`5,291` total, `3.1 GiB`) across Egypt/Suez and Marrakech/High Atlas, audited `GeodeticTerrain`/`GeodeticImagery` and `build_rivers.py`, extended `NorthAfricaTheatreTests`, and verified 3 `1280×720` `--globe` captures (`04-cairo-nile-delta.jpg`, `05-el-alamein-coast.jpg`, `06-marrakech-high-atlas.jpg`).
- 2026-12-08 — `feature/0025-north-africa-phase3` — Phase 3 structures & airfields: lifted `projected_region_bounds` south bound to `25° N`, added `northafrica` era/palette and 4 Geofabrik Africa structure regions (`tunisia-1944`, `libya-1944`, `egypt-delta-1944`, `algeria-morocco-1944`) with pinned `structures.lock.json`, built and cross-checked `tunisia-1944` (`19,099` cells, `34.1 MiB`), `libya-1944` (`17,766` cells, `39.7 MiB`), and `egypt-delta-1944` (`23,986` cells, `45.5 MiB`) (`0` registry issues across `47` regions), added `desert-alg` + `8` 1941–44 North Africa runway airfields (`airfields.json` + `start_locations.json`), updated C#/Python tests, and verified `07-tunis-structures.jpg` and `08-cairo-structures.jpg`.
- 2026-12-08 — `feature/0025-north-africa-landmarks` — Phase 3b complete: built `algeria-morocco-1944` (`72,783` cells, `5,037,217` records, `167.4 MiB`) and verified all `49` regions (`0` registry issues); authored `6` colour-only PBR North Africa landmarks (`giza-great-pyramid`, `cairo-citadel`, `alexandria-qaitbay-citadel`, `tripoli-red-castle`, `tunis-zitouna-mosque`, `algiers-casbah-citadel`) with `globe_only: true` starts, `NorthAfricaTheatreTests`, `docs/art/north-africa-landmarks.md`, `docs/assets-and-licensing.md`, `6` `-model.jpg` renders, and `6` `1280×720` `--globe` captures.
