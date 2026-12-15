# 0049 — Southern England Pilot: Satellite-Fused Forests & Copses

**Status:** proposed
**Updated:** 2026-12-15
**Area:** vegetation, terrain, tools, docs

> **Related ADRs & docs:** [ADR-0005](../adr/0005-licensing-and-costs.md), [ADR-0013](../adr/0013-content-distribution.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md), [Spec 0017](0017-vegetation-forests.md),
> [Spec 0044](0044-ground-photorealism-milestone-b1.md), [Spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md).

## Goal

Close the Southern England woodland coverage gap by fusing open-licensed `10 m` satellite canopy products (ESA WorldCover + Copernicus CLMS Tree Cover Density) with pinned OSM woodland/hedgerow/orchard features in `tools/mapgen/build_forests.py`, raising realism across Kent, Sussex, Surrey, Hampshire, and the Weald without changing the runtime `ISF1` tile format or exceeding `ForestStreamer` GPU/memory budgets.

## Current State

- `tools/mapgen/build_forests.py` (`TOOL_VERSION = 2`) extracts only OSM `natural=wood`, `landuse=forest`, and `wetland=swamp` polygons (`>= 250 m²`).
- Sampling 79 tiles (`20,224 km²`) across Southern England from `game/assets/terrain/europe-1944/forests/tiles/` shows `15.53%` coverage (`3,140.2 km²`), heavily concentrated in large named forests while unmapped farm copses, shaws, estate parkland, orchards (`landuse=orchard`), scrub, and treed hedgerows (`natural=tree_row`) leave coastal Downs and agricultural lowlands bare.

## Requirements and Constraints

- **Open licensing (ADR-0005):** ESA WorldCover 10 m (`CC BY 4.0`), Copernicus CLMS HRL Tree Cover Density 10 m (Copernicus open terms), and UK Forestry Commission National Forest Inventory (`OGL v3.0`, validation cross-check only) must be logged in `docs/assets-and-licensing.md` and pass `tools/check_licenses.py`.
- **Runtime compatibility (`ISF1`):** Emitted `t_<x>_<y>.bin.gz` 16 km tiles and `canopy.png.bin` must stay 100% compatible with existing `ForestStreamer.cs`, `ForestTileData.cs`, and `terrain_common.gdshaderinc`.
- **No false woodland over buildings/airfields/water:** Satellite tree-cover pixels must be masked cleanly against pinned OSM buildings, roads/railways (`ROAD_BUFFER_M = 6.0`), waterways (`WATER_BUFFER_M = 6.0`), `airfields.json` clear zones, and coastal water.
- **Performance:** Keep `--forests-test` (`check_telemetry.py --budget forests`) green and London near-4K `High` sideways `gpu50 <= 8.0 ms`, `0` Gen1/Gen2 GCs.

## Plan

1. [ ] **Step 1 — Register open canopy datasets & build fetcher (`docs/assets-and-licensing.md`, `tools/mapgen/fetch_canopy_sources.py`):** Document ESA WorldCover 10 m v200 (`CC BY 4.0`), Copernicus CLMS HRL TCD 10 m, and UK NFI (`OGL v3.0`) in `docs/assets-and-licensing.md`; add a deterministic anonymous downloader/cache (`~/.cache/iron-skies/canopy/`) using the generic repo User-Agent.
2. [ ] **Step 2 — Upgrade `tools/mapgen/build_forests.py` (v3) with satellite canopy fusion:** Add `--canopy-source osm|worldcover,tcd` (`osm` default for backwards compatibility); include OSM `landuse=orchard`, `natural=scrub` (low-density stand flag/density scale), and buffered `natural=tree_row` belts; rasterize WorldCover `Tree cover` (class `10`) + HRL TCD (`>= 20%` canopy threshold) at `10–16 m`, polygonize/simplify gap-fill copses not already in OSM, subtract roads/rail/water/airfields/OSM building polygons, and infer broadleaf/conifer mix from regional climate + Sentinel-2/TCD leaf-type layers.
3. [ ] **Step 3 — Rebuild Southern England pilot forest tiles & NFI cross-check:** Run `build_forests.py` across `england-southeast-1944` (`~124` tiles) and Southern England coastal overlap; verify coverage delta (`~15.5% -> ~18–22%` with dense small copses/shaws) against UK Forestry Commission NFI (`OGL v3.0`) and `tools/check_forests.py`.
4. [ ] **Step 4 — Flight telemetry, visual capture & pacing verification:** Run `--forests-test` over Southern England (`Kent/Sussex/Surrey/Dover`), inspect low- and medium-altitude screenshots (`<= 1200 px`), verify zero trees inside London buildings or airfield runways, and confirm near-4K `High` `pacing_bench.sh` stays within budget.

## Acceptance and Verification

- `python3 tools/check_forests.py` on the rebuilt Southern England forest bundle -> `0` issues.
- `python3 tools/check_licenses.py && python3 tools/check_docs.py` -> PASS.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` -> PASS.
- `--forests-test` + `tools/check_telemetry.py --budget forests` -> PASS (near/mid tree counts, `st_forest_ms`, and memory inside budget).
- Visual review of Kent/Sussex/Surrey/Dover hinterland captures confirms realistic small copses, shaws, and hedgerow tree clusters replacing bare farmland patches.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §4.
- **1944 vs modern canopy drift:** Modern post-war conifer plantations and urban expansion can differ slightly from 1944; subtracting 1944/GHSL urban masks and attenuating dense geometric monoculture plantations on historical airfields mitigates anachronisms while preserving England's ancient woodland/hedgerow fabric.

## Remaining Work

- Steps 1–4 (pending Spec 0048 & ADR-0026 approval).

## Changelog

- 2026-12-15 — init — Created Spec 0049 defining the Southern England satellite-fused forest & copse pilot.
