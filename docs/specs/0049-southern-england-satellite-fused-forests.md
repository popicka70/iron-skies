# 0049 — Southern England Pilot: Satellite-Fused Forests & Copses

**Status:** done
**Updated:** 2026-12-15
**Area:** vegetation, terrain, tools, docs

> **Related ADRs & docs:** [ADR-0005](../adr/0005-licensing-and-costs.md), [ADR-0013](../adr/0013-content-distribution.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md), [Spec 0017](0017-vegetation-forests.md),
> [Spec 0044](0044-ground-photorealism-milestone-b1.md), [Spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md).

## Goal

Close the Southern England woodland coverage gap by fusing open-licensed `10 m` satellite canopy products (ESA WorldCover `10 m` v200 `CC BY 4.0`, plus optional local Copernicus CLMS HRL Tree Cover Density `10 m`) with pinned OSM woodland/hedgerow/orchard features in `tools/mapgen/build_forests.py` (`tools/mapgen/canopy_fusion.py`), raising realism across Kent, Sussex, Surrey, Hampshire, and the Weald without changing the runtime `ISF1` tile format or exceeding `ForestStreamer` GPU/memory budgets.

## Current State

- `tools/mapgen/build_forests.py` (`TOOL_VERSION = 2`) extracts only OSM `natural=wood`, `landuse=forest`, and `wetland=swamp` polygons (`>= 250 m²`).
- Sampling 79 tiles (`20,224 km²`) across Southern England from `game/assets/terrain/europe-1944/forests/tiles/` shows `15.53%` coverage (`3,140.2 km²`), heavily concentrated in large named forests while unmapped farm copses, shaws, estate parkland, orchards (`landuse=orchard`), scrub, and treed hedgerows (`natural=tree_row`) leave coastal Downs and agricultural lowlands bare.

## Requirements and Constraints

- **Open licensing (ADR-0005):** ESA WorldCover 10 m v200 (`CC BY 4.0`, anonymous S3 COGs), Copernicus CLMS HRL Tree Cover Density 10 m (Copernicus open terms, supported via `--tcd-dir` when locally staged since EEA Discomap returned HTTP 503 and CDSE requires authentication), and UK Forestry Commission National Forest Inventory (`OGL v3.0`, validation cross-check only) must be logged in `docs/assets-and-licensing.md` and pass `tools/check_licenses.py`.
- **Runtime compatibility (`ISF1`):** Emitted `t_<x>_<y>.bin.gz` 16 km tiles and `canopy.png.bin` must stay 100% compatible with existing `ForestStreamer.cs`, `ForestTileData.cs`, and `terrain_common.gdshaderinc`.
- **No false woodland over buildings/airfields/water:** Satellite tree-cover pixels must be masked cleanly against pinned OSM buildings, roads/railways (`ROAD_BUFFER_M = 6.0`), waterways (`WATER_BUFFER_M = 6.0`), `airfields.json` clear zones, and coastal water.
- **Performance:** Keep `--forests-test` (`check_telemetry.py --budget forests`) green and London near-4K `High` sideways `gpu50 <= 8.0 ms`, `0` Gen1/Gen2 GCs.

## Plan

1. [x] **Step 1 — Register open canopy datasets & build fetcher (`docs/assets-and-licensing.md`, `tools/mapgen/fetch_canopy_sources.py`):** Documented ESA WorldCover 10 m v200 (`CC BY 4.0`), Copernicus CLMS HRL TCD 10 m (optional `--tcd-dir` hook; EEA Discomap returned HTTP 503 and CDSE requires auth), and UK NFI (`OGL v3.0`) in `docs/assets-and-licensing.md`; built deterministic anonymous downloader/cache (`~/.cache/iron-skies/canopy/worldcover/`) with SHA-256 verification and generic User-Agent.
2. [x] **Step 2 — Upgrade `tools/mapgen/build_forests.py` & add `tools/mapgen/canopy_fusion.py`:** Added `--canopy-source osm|worldcover|worldcover,tcd` (`osm` default) and `--tcd-dir`; included OSM `landuse=orchard`, `natural=scrub`, and buffered `natural=tree_row` belts (`6 m`); reprojected WorldCover `10 m` onto `16 m` tile grids, subtracted WorldCover `WC_BUILT` (`32 m` halo), `WC_WATER` (`32 m` halo), OSM woods (`16 m` halo), `airfields.json` runway clearings (`120 m` pad), roads/waters (`6 m`), and pre-projected `england-southeast-1944/structures/cells/c_<cx>_<cy>.bin` (`8 m` halo); polygonized clean `>= 4`-cell copses cleanly inside `ISF1`.
3. [x] **Step 3 — Rebuild Southern England pilot forest tiles & NFI cross-check:** Rebuilt `england-southeast-1944` (`124` tiles, `379,821` pieces including `154,474` WorldCover copses and `28,096` orchard/scrub/swamp pieces) -> forested area rose from `4,306.0 km²` (`16.00%`) to `6,025.5 km²` (`22.40%` of `26,905 km²` land, `+39.9%` relative) matching UK NFI SE England rural woodland + copses/hedgerows; merged into `europe-1944/forests` (`20,687` tiles, `8,925,393` polygons) and passed `check_forests.py` (`0` issues).
4. [x] **Step 4 — Flight telemetry, visual capture & pacing verification:** Passed `--forests-test` + `check_telemetry.py --budget forests`, visually inspected Kent/Sussex/Dover/London/Biggin Hill captures (`<= 1200 px`), and verified London near-4K `High` `pacing_bench.sh`.

## Acceptance and Verification

- `python3 -m unittest tests/python/test_forests.py tests/python/test_canopy_fusion.py` -> `18/18` OK.
- `python3 tools/check_forests.py game/assets/terrain/europe-1944/forests/manifest.json` -> `OK` (`20,687` tiles, `8,925,393` polygons, `0` issues).
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py` -> all PASS (`build_forests.py` `1297` lines `<= 1314` cap).
- `--forests-test` + `tools/check_telemetry.py --budget forests --agl 180` -> `Telemetry budgets: PASS` (`forestBuildWorstMs=4.0/8.0`, `forestBuildAvgMs=0.3/3.5`, `forestMb=4.1/64.0`, `gcPauseWorstMs=5.2/22.0`, `gcPausePerMinMs=6.7/20.0`, `hitches=0`).
- Visual review of `build/se-pilot-0049/shots/*.png` (`kent_weald_low`, `sussex_downs_med`, `dover_hinterland`, `london_no_overlap`, `biggin_hill_airfield`) confirms dense rural copses/shaws/hedgerows with zero trees overlapping London streets/buildings or Biggin Hill airfield.
- Near-4K London `High` sideways (`3608×2030`) `tools/pacing_bench.sh` -> `p50=6.98 ms`, `gpu50=6.66 ms` (`+0.01 ms`), `p99=7.80 ms`, `143.3 fps`, `gc0/1/2=1/1/0`.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §4.
- **1944 vs modern canopy drift:** Subtracting `england-southeast-1944/structures/cells/*.bin` (`1944` footprints) + `WC_BUILT` (`32 m` halo) + `airfields.json` (`120 m` runway clearings) avoids both modern urban gardens and runway trees while scaling cleanly to multi-region Europe builds.

## Remaining Work

- None — Spec `0049` complete; ready for Spec `0050` (`feature/0050-se-baked-lod-imagery`).

## Changelog

- 2026-12-15 — done — Added ESA WorldCover 10 m fetcher and `canopy_fusion.py`, fused SE England (`16.00% -> 22.40%` coverage), merged `europe-1944/forests`, and verified telemetry, visuals, and 4K `High` pacing.
- 2026-12-15 — init — Created Spec 0049 defining the Southern England satellite-fused forest & copse pilot.
