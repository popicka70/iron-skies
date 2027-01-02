# 0206 — Pacific Theatre Sparse Round-Earth Expansion

**Status:** implemented  
**Updated:** 2027-01-02  
**Area:** world, terrain, geodesy, tools, airfields, starts, localization

> **Related specs & ADRs:** [ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0013](../adr/0013-content-distribution.md), [ADR-0005](../adr/0005-licensing-and-costs.md), [0190 — Global geoid, sparse packs & antimeridian](0190-global-geoid-sparse-packs-and-antimeridian.md), [0192 — Dynamic regional scenery zones](0192-dynamic-regional-scenery-zones.md).

## Goal

Expand the Universal Round-Earth Globe (`earth-globe`, [ADR-0076](../adr/0076-single-universal-round-earth-globe.md)) across the full 1941–1945 WW2 Pacific island chain — from Singapore, Malaya, the Dutch East Indies, New Guinea, the Bismarck Archipelago, the Solomon Islands, the Philippines, Taiwan, Okinawa, and Iwo Jima east across the `±180°` Antimeridian through the Carolines, Marianas, Marshalls, Gilberts, Wake, and Midway to Pearl Harbor and the Hawaiian Islands — using a shaped sparse `catalog.json` v2 geodetic terrain pack that omits pure open ocean, mainland Australia, and mainland China/Indochina (~78.6% page reduction vs a dense bounding rectangle).

## Current state

- `europe-geodetic-1944` (v1, `2,128` dense pages, `4.1 GiB`) and `solomons-geodetic-1942` (v1, `63` dense pages, `76 MiB`) are mounted by `GeodeticTerrain.MultiPack` on `--theatre earth-globe`.
- Outside those two footprints, Pacific islands fall back to the `1/6°` (`~18.5 km`) `etopo1-global-coarse.gz` DEM with no Sentinel-2 imagery.
- `GeodeticTerrain.MultiPack.FeatherTowardFallback` previously feathered every point within `0.15°` of any missing `1°×1°` neighbor unconditionally toward `SampleFallbackMsl`, which erodes coastlines of ocean-surrounded sparse islands situated near a `1°` cell edge (e.g. Oahu, Kauai, Midway, Wake, Tarawa, Iwo Jima).
- `GeodeticTerrain.MultiPack.ScanRoot` previously mapped every non-Solomons `*-geodetic-*` pack to `TheatreCatalog.EuropeId`.

## Requirements and constraints

- **Shaped sparse coverage (`[99, -14, -153, 29]`):** Wraps across the `±180°` Antimeridian (`108°` longitude × `43°` latitude = `4,644` dense `1°×1°` cells). Scanning all `60×60` 1-arc-min pixels of NOAA `ETOPO1_Ice_g_geotiff.tif` per `1°` cell yields `1,327` land cells; applying the six mainland Australia and mainland China/Indochina exclusion boxes yields **`994` sparse pages** (`78.6%` reduction vs `4,644` dense), while retaining every WW2 Pacific island, archipelago, and coral atoll via an explicit `mustIncludePages` safety union.
- **Explicit mainland exclusions:**
  - Mainland Australia: `[112, -14, 146, -11]` (Kimberley, Darwin, Arnhem Land, Gulf of Carpentaria) and `[141, -14, 146, -10]` (Cape York Peninsula), preserving Timor, New Guinea, Port Moresby, and the Solomon Islands.
  - Mainland China & Indochina: `[99, 7, 110, 29]` (Burma, Thailand, Indochina, west China), `[107, 8, 111, 19]` (Vietnam, Hainan), `[110, 19, 119, 29]` (Guangdong, Hong Kong, Fujian), and `[119, 26, 123, 29]` (Fuzhou/Zhejiang north of Taiwan), preserving Singapore, Malaya south of `7° N`, Sumatra, Java, Borneo, Philippines, Taiwan, and Okinawa.
- **Un-eroded sparse island coastlines & preserved inland seams:** `GeodeticBoundaryFeather` skips boundary feathering whenever both the current page's nearest boundary edge (`h75`) and the fallback DEM at that boundary edge are sea (`<= 1.0 m` MSL), keeping sparse island coastlines razor-sharp while preserving smoothstep feathering across genuine inland pack cuts (such as Europe `42° E`).
- **Flagship 30 m detail ortho (`pacific-geodetic-detail-1942`):** Covers 10 flagship WW2 battlefields (`29` `0.5°×0.5°` `rgb3600` cells): Singapore, Manila/Clark, Leyte, Rabaul, Port Moresby, Guam, Saipan/Tinian, Iwo Jima, Midway, and Pearl Harbor/Oahu.
- **Out-of-git local distribution ([ADR-0013](../adr/0013-content-distribution.md)):** `pacific-geodetic-1942` and `pacific-geodetic-detail-1942` live under git-ignored `game/assets/terrain/*-1942` and never enter Git; clean clones remain playable with ETOPO1 coarse fallback.
- **Open licensing & privacy ([ADR-0005](../adr/0005-licensing-and-costs.md)):** Copernicus DEM GLO-90, Copernicus Sentinel-2 Global Mosaic (`2024/Q3`), NOAA ETOPO1 (public domain), and NGA EGM2008 (public domain). External HTTP fetches send only the generic `IronSkies-ortho-fetch/1.0 (open-source flight sim; contact via repo)` User-Agent and never embed local workstation paths.
- **Determinism & zero allocation:** `GeodeticBoundaryFeather` lives in `src/IronSkies.FlightModel/World/` using pure `double` + `DeterministicMath` with `0 B` steady-state heap allocation.

## Plan

1. [x] **Declarative Pacific theatre & sparse page config:** Add `theatres/pacific-1942/theatre.toml` and `theatres/pacific-1942/pacific_pages_config.json` defining `[99, -14, -153, 29]`, the 6 mainland exclusion boxes, `mustIncludePages` for every strategic atoll/island, and the 10 flagship `detailBattlefields`.
2. [x] **Shaped sparse Pacific terrain & detail builder:** Add `tools/build_pacific_terrain.py` scanning 1-arc-min `ETOPO1_Ice_g_geotiff.tif` (with `.gz` fallback), applying exclusions + `mustIncludePages`, wrapping Antimeridian UTM zones `1 ↔ 60` for S2GM tile discovery, pre-seeding intersecting pages from `solomons-geodetic-1942`, writing `catalog.json` v2 + `LICENSE-DATA.txt`, and supporting `--detail` for `pacific-geodetic-detail-1942`.
3. [x] **Sparse-island coastal feathering fix & MultiPack theatre resolution:** Add pure-C# `src/IronSkies.FlightModel/World/GeodeticBoundaryFeather.cs` and wire it into `game/scripts/World/GeodeticTerrain.MultiPack.cs` alongside `pacific-1942` pack theatre ID resolution in `ScanRoot`.
4. [x] **Build & validate local Pacific packs:** Built `pacific-geodetic-1942` (`994` pages, `1.6 GiB` on disk: `h75` `1.97 MiB`, `h300` `27.15 MiB`, `h1200` `382.26 MiB`, `rgb225` `77.70 MiB`, `rgb900` `1,078.29 MiB`; `1,393` exact shared edges per level, `96.69121%` Sentinel-2 imagery coverage above `+1 m` terrain) and `pacific-geodetic-detail-1942` (`29/29` flagship cells across 10 battlefields, `15.01 MiB` / `16 MiB` on disk) locally in git-ignored `game/assets/terrain/` and verified `tools/check_globe_terrain.py` passes with 0 shared-edge mismatches.
5. [x] **Unit tests:** Add `tests/python/test_pacific_terrain.py` and sparse-island vs inland-cut boundary feather tests in `tests/IronSkies.FlightModel.Tests/UniversalGlobeDatumTests.cs`.
6. [x] **Pacific playable content & GPU verification:** Merged in PR #294 (`46` Pacific airfields in `pacific-west.json` / `pacific-central.json`, `16` `earth-globe` airborne starts, `39` navigation gazetteer entries, `PacificZone`, 29-locale coverage); 5-view GPU proof captures follow on the combined `earth-globe` build.

## Acceptance and verification

```bash
dotnet build game/IronSkies.Game.csproj
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~UniversalGlobeDatum|FullyQualifiedName~Category7"
python3 -m unittest tests/python/test_pacific_terrain.py tests/python/test_globe_terrain.py -v
python3 tools/check_globe_terrain.py game/assets/terrain/pacific-geodetic-1942
python3 tools/check_docs.py
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
```

Expected:
- `tools/build_pacific_terrain.py --dry-run` selects `994` sparse pages (`78.6%` reduction vs `4,644` dense) from `ETOPO1_Ice_g_geotiff.tif`, excluding Darwin/Arnhem/Cape York/Hong Kong/Guangdong/Fuzhou/Vietnam/Thailand while keeping every WW2 Pacific island and atoll.
- `tools/check_globe_terrain.py game/assets/terrain/pacific-geodetic-1942` reports `version=2 (sparse)`, `994` pages per level, 0 mismatched shared edges (including across `179° E ↔ -180° W` and Solomons overlap).
- `GeodeticBoundaryFeather` preserves `0.0 m` coastal erosion on sea-surrounded sparse islands, feathers Europe `42° E` inland cuts continuously to fallback elevation, and allocates `0 B` in steady state.

## Risks and decisions

- **1-arc-min ETOPO1 vs 1/6° coarse DEM for page selection:** Coarse `1/6°` (`~18.5 km`) grids miss tiny coral atolls (Midway, Wake, Johnston, Peleliu); scanning all `60×60` pixels of 1-arc-min `ETOPO1_Ice_g_geotiff.tif` captures all `994` land-bearing pages directly while `mustIncludePages` guarantees every strategic atoll even if someone runs with `--land-mask game/assets/geodesy/etopo1-global-coarse.gz`.
- **Antimeridian UTM zone wrapping (`1 ↔ 60`):** `ortho_s2gm.intersecting_tiles` probes `zone ± 1` near zone edges, which previously yielded invalid `zone 0` (`EPSG:32600`) for Midway (`-178, 28`) and Date Line cells (`-180, -14..-11`). `build_pacific_terrain.py` wraps neighbor zones cyclically across `1 ↔ 60` so every Date Line and Midway page fetches real Sentinel-2 MGRS tiles cleanly.
- **Pre-seeding intersecting Solomons pages:** Pre-seeding only the `32` land-bearing pages overlapping `solomons-geodetic-1942` avoids orphan pure-ocean files while guaranteeing bit-identical shared boundaries between `solomons-geodetic-1942` and `pacific-geodetic-1942`.

## Remaining work

- Future optional ADR-0013 world-pack `.tar.xz` publishing for `pacific-geodetic-1942` (`1.6 GiB`) and `pacific-geodetic-detail-1942` (`16 MiB`), plus optional regional OSM structures/forests outside the Solomon Islands zone.

## Changelog

- 2027-01-02 — `feature/0206-pacific-sparse-terrain-pack` — Initial spec, declarative Pacific sparse config, Antimeridian-safe builder, `GeodeticBoundaryFeather` sparse-island non-erosion fix, unit tests, and validated local `pacific-geodetic-1942` (`994` pages, `1.6 GiB`, `1,393` exact shared edges) + `pacific-geodetic-detail-1942` (`29` cells, `15.01 MiB`) packs.
