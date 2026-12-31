# 0182 — Solomon Islands Round-Earth Globe Theatre (`solomons-1942`)

**Status:** done  
**Updated:** 2026-12-31  
**Area:** world, terrain, rendering, vegetation, water, weather, airfields, ui, tools, docs

> **Related specs & ADRs:** [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0025 — North Africa theatre expansion](0025-north-africa-theatre.md), [0079 — Vegetation and canopy](0079-vegetation-and-canopy.md), [0081 — Sea and inland water](0081-sea-and-inland-water.md), [0085 — Weather situations and evolution](0085-weather-situations-and-evolution.md).

## Goal

Extend Iron Skies' round-Earth `--globe` architecture beyond Europe/North Africa to support independent global theatres, shipping the **Solomon Islands (`solomons-1942`, `5°–12° S, 154°–163° E`)** with real Copernicus GLO-90 elevation, Sentinel-2 satellite imagery, EGM2008 geoid datum, ESA WorldCover tropical rainforests, historical 1942–1943 WW2 airfields & starts, distinct tropical Pacific nature (rainforest canopy, coconut palms, volcanic cliffs, coral beaches), distinct tropical sea (deep cobalt ocean + turquoise coral reef lagoons & surf), and distinct South Pacific tropical weather (trade winds, towering equatorial cumulonimbus, rain squalls, Southern Hemisphere Coriolis).

## Current state

Implemented and verified end-to-end on `feature/0182-solomon-islands-globe-theatre`:
- Multi-region `--globe` engine supports `EPSG:32630` (Europe/North Africa) and `EPSG:32757` (Solomon Islands, UTM Zone 57S) with per-theatre EGM2008 geoid crops (`egm2008-solomons.gz`, `387×315`, payload SHA-256 `3b189c5ae6969fb9f34e55509a93e9a9813a651b064195be287a0f2d73ca62da`).
- Local git-ignored geodata built and validated: `solomons-geodetic-1942` (`[154, -12, 163, -5]`, `63` pages/tier, `110/110` exact shared edges per tier, `98.38%` Sentinel-2 `2024/Q3` land coverage), `solomons-geodetic-detail-1942` (`rgb3600` ~30 m/px over Guadalcanal/Tulagi/Savo and Munda/New Georgia/Kolombangara), and `solomons-1942/forests/` (`394` 16 km `ISF1` tiles from 11 ESA WorldCover 10 m v200 tiles).
- 12 historical 1942–43 Solomon Islands / Bougainville airfields (`pacific-psp` and `pacific-coral` profiles), 12 airborne island/harbour/lagoon/volcano start locations, and 15 `nav_gazetteer.json` entries.
- Distinct tropical Pacific nature (`ForestRegion.TropicalPacific` with 4 evergreen archetypes: `CoconutPalm` with curved trunk & arching double-sided frond crowns at LOD0 and impostor ranges, `TropicalEmergent`, `TropicalCanopy`, `TropicalMangrove`; `solomons-volcanic` basalt lithology; `AlpineRangeId.TropicalPacific` 3,400 m timberline & 4,850 m climatic snowline; Southern Hemisphere fixes in `terrain_common.gdshaderinc` and `GroundClutterRing`).
- Distinct tropical South Pacific sea (`tropical_sea` uniform in `water_plane.gdshader`: deep sapphire-cobalt ocean, luminous turquoise/aquamarine coral reef shallows & sandbars, extended clarity, crisp reef surf) and tropical weather (`honiara`, `munda`, `buka` stations; 4 tropical weather situations; `solomons-trade-winds` and `solomons-tropical-squalls` presets; Southern Hemisphere Coriolis sign in `SynopticFieldModel`; UTC+11 solar time in Launcher).
- Four `1280×720` live `--globe` proof screenshots captured and visually inspected under `docs/media/solomons/`.

## Requirements and constraints

- **Zero binary terrain bundles in git (ADR-0013):** `solomons-geodetic-1942`, `solomons-geodetic-detail-1942`, and `solomons-1942/forests/` stay local and git-ignored (`game/assets/terrain/*-1942`). Only lightweight metadata (`meta.json`, `theatre.toml`, `LICENSE-DATA.txt`, `egm2008-solomons.gz`) is committed.
- **100% Europe/Normandy invariance:** All existing take-off goldens (flat & `--globe`), `WeatherNetProtocol` European draws, European/North African shaders (`tropical_sea = 0.0`, `tropical_lat = 0.0`), and existing tests stay untouched and green.
- **Open/free data only:** PROJ/NGA EGM2008 (PD), Copernicus GLO-90 DEM, Sentinel-2 `S2MSI_L3__MCQ` (`2024/Q3`), ESA WorldCover 10 m v200 (CC BY 4.0), and OpenStreetMap (ODbL 1.0); all committed assets registered per `tools/check_licenses.py`.
- **Determinism & zero allocation:** `GlobeGeodesy.Projection`, `ForestSpeciesCatalog`, `SynopticFieldModel`, and `WeatherClimate` stay pure `double` + `DeterministicMath` with zero per-tick allocations.

## Plan

1. [x] **Architecture & specs:** Create isolated worktree `feature/0182-solomon-islands-globe-theatre`, author ADR-0074 & Spec 0182, add `theatres/solomons-1942/theatre.toml`, `game/assets/terrain/solomons-1942/meta.json`, and `.gitignore` rules.
2. [x] **Real Solomon Islands geodata:** Fix Southern Hemisphere MGRS UTM South (`32700 + zone`) in `tools/build_globe_terrain.py`, generate `game/assets/geodesy/egm2008-solomons.gz` from verified NGA `us_nga_egm08_25.tif`, build local `solomons-geodetic-1942` (`[154, -12, 163, -5]` GLO-90 + S2GM), `solomons-geodetic-detail-1942` (`rgb3600` over Guadalcanal/Tulagi/Savo & Munda/Kolombangara), and ESA WorldCover 10 m tropical forest tiles (`solomons-1942/forests/`).
3. [x] **Multi-region `--globe` engine:** Parameterize `GlobeGeodesy` (`Projection`: `EPSG:32630` + `EPSG:32757`), `GlobeDatum` (multi-crop EGM2008), `GeodeticTerrain`, `GeodeticImagery`, `TheatreCatalog`, `Main`, `MultiplayerMain`, `NetworkServer`, `AirfieldCatalog.GlobeProjection.cs`, `StartLocationCatalog`, and `Launcher`, plus UTC+11 solar time conversion and projection-bounds guards for Living World catalogs.
4. [x] **Historical 1942–43 airfields & starts:** Add `pacific-coral` and `pacific-psp` airfield profiles, 12 historical Solomon Islands / Bougainville airfields (Henderson Field, Fighter 1, Kukum, Carney, Banika, Segi Point, Munda, Vila, Barakoma, Kahili, Torokina, Buka), 12 island/harbour/lagoon/volcano start locations, and 15 `nav_gazetteer.json` entries.
5. [x] **Tropical nature:** Add `ForestRegion.TropicalPacific` + 4 evergreen tropical tree archetypes (`CoconutPalm`, `TropicalEmergent`, `TropicalCanopy`, `TropicalMangrove`), fix Southern Hemisphere `arid_lat`/`med_lat`/`GroundClutterRing` bugs, add `tropical_lat` lush jungle floor/coral beaches/zero snowline in `terrain_common.gdshaderinc`, volcanic basalt lithology (`solomons-volcanic`), and tropical peak treeline in `AlpineTreelineModel`.
6. [x] **Tropical South Pacific sea & weather:** Add `tropical_sea` deep cobalt ocean + turquoise coral reef lagoons + reef surf in `water_plane.gdshader`; add `honiara`, `munda`, `buka` (`tropical_pacific`) climate stations, 4 tropical weather situations, 2 curated presets, and Southern Hemisphere Coriolis in `SynopticFieldModel`.
7. [x] **Verification & visual proof:** Add C# (`SolomonsTheatreTests`) & Python (`test_globe_terrain.py`) unit tests, capture and visually verify 4 `1280×720` `--globe` screenshots (`docs/media/solomons/01..04-*.jpg`), pass full `tools/run_gates.sh`, and merge PR.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 -m unittest tests/python/test_globe_terrain.py -v
python3 tools/check_airfields.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
tools/run_gates.sh
```

Visual proof captures (`1280×720`, `--theatre solomons-1942 --globe`):
- `docs/media/solomons/01-henderson-field-guadalcanal.jpg` — Henderson Field PSP strip, dispersal bays, P-38J, lush jungle treeline with curved coconut palms, trade-wind cumulus.
- `docs/media/solomons/02-savo-ironbottom-sound.jpg` — Savo Island volcanic cone cloaked in evergreen rainforest rising from deep sapphire Ironbottom Sound.
- `docs/media/solomons/03-munda-roviana-lagoon.jpg` — Roviana Lagoon & Munda barrier reef islets with glowing turquoise coral shallows, curved coconut palms, and mangroves.
- `docs/media/solomons/04-guadalcanal-tropical-squalls.jpg` — Guadalcanal under convective South Pacific squalls, rain haze, and coastal surf.

## Risks and decisions

- **Southern Hemisphere MGRS UTM South:** `build_globe_terrain.py` previously added `32600` to all MGRS zone numbers; fixed to `32700` for latitude bands `C–M`.
- **Southern Hemisphere shader/biome latitude gates:** Fixed `arid_lat` (`16°–37.6° N`), `med_lat` (`23.5°–45.6° N`), `GroundClutterRing` (`16°–35.5° N`), and `ClimaticSnowLineMslM` (`4,850 m` for `|lat| < 23.5°`) so tropical Southern Hemisphere latitudes never receive Sahara sand, dry Mediterranean grass, or low alpine snow.
- **Coconut palm impostor fade range:** Custom 3D palm-star impostors (`380–2,000 m`) duplicate `_trunkMaterial`/`_leafMaterial` with `MidHandoverStart..MidHandoverEnd` fade distances so fronds remain visible beyond LOD0 (`380–460 m`).
- **Europe-only subsystems gated on `IsGlobeNativeTheatre` / `IsWithinProjection`:** Structures, Normandy OSM, Europe rivers, Europe baked urban LOD, and out-of-projection Europe AAA/strategic/maritime/rail/road catalogs are skipped cleanly for non-Europe globe-native theatres.
- **File size ratchets:** Isolated Solomons projection logic in `AirfieldCatalog.GlobeProjection.cs` so `AirfieldCatalog.cs` stays within `tools/file_size_baseline.json`.

## Remaining work

None — all phases complete. Optional future follow-ups (recorded in ADR-0074): Solomon Islands OSM villages/harbour jetties, Pacific maritime ship lanes in The Slot, and optional downloadable `world-pck-solomons` release pack.

## Changelog

- 2026-12-31 — `feature/0182-solomon-islands-globe-theatre` — Created ADR-0074, Spec 0182, theatre metadata, real Solomons geodata/forests/geoid, multi-region `--globe` engine (`EPSG:32757`), 12 historical airfields & starts, tropical Pacific nature/sea/weather, unit tests, and 4 verified `--globe` screenshots.
