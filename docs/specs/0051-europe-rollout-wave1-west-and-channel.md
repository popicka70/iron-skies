# 0051 — Europe Rollout Wave 1: Britain, Ireland, France, Low Countries & Channel/Atlantic Coasts

**Status:** done
**Updated:** 2026-12-16
**Area:** terrain, water, vegetation, tools, packaging

> **Related ADRs & docs:** [ADR-0013](../adr/0013-content-distribution.md), [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [Spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md), [Spec 0049](0049-southern-england-satellite-fused-forests.md),
> [Spec 0050](0050-southern-england-baked-lod-imagery-pilot.md).

## Goal

Roll out the owner-approved Southern England terrain pipeline (Specs `0048`–`0050`) across Western Europe & the British Isles (`R01–R07`, `R11–R12`, `R15–R16`, `R33–R34`, plus Ireland), fixing all Atlantic/Channel/North Sea coastlines, regional coastal cliffs, satellite-fused forests, and two-tier baked distant-LOD imagery across major cities (`Paris`, `Brussels`, `Amsterdam`, `Rotterdam`, `Antwerp`, `Birmingham`, `Manchester`, `Liverpool`, `Edinburgh`, `Glasgow`, `Lyon`, `Bordeaux`, `Marseille`).

## Current State

- Southern England pilot (Specs `0048`–`0050`) defines and validates the tooling, shaders, and runtime loaders.
- Outside Southern England, Western Europe shares the `120 m/px` continental ortho blur around `Paris`/`Brussels`/`Ruhr` fringes, `125 m` binary `polder-mask.json` staircasing in the Dutch/Belgian estuaries and Fens, `water-england-wales-1944` offshore coastal triangles (up to `3,146 m` / `2.069 km²` at `-4_62.water`), unmapped OSM copses/hedgerows, and non-geological coastal cliff shading along Normandy (`Étretat`/`Cap Blanc-Nez`) and Britain/Brittany.

## Requirements and Constraints

- **Gate dependency:** Requires explicit owner evaluation sign-off on Spec `0050` before execution.
- **1944 Low Countries integrity:** Preserve exact June 1944 `IJsselmeer`, `Flevoland`, and `Markerwaard` water overrides and dry below-sea-level polders (`Wieringermeer`, `Noordoostpolder`, `Haarlemmermeer`, `Walcheren`, `Fens`, `Romney Marsh`) in the new `30 m` coastal mask.
- **Regional package budget:** Wave 1 Tier 1 (`30 m/px`) + Tier 2 (`8–10 m/px` urban) + fused forests must stay inside `~1.4 GiB` compressed budget.

## Plan

1. [x] **Step 1 — Extend `30 m` coastal SDF mask & clip coastal `.water` packs:** Verified all 15 Low Countries & English polder/1944 IJsselmeer assertions in `build_water_mask.py --check`; added 3D height-preserving conformal edge refinement (`--refine-pack`) to `tools/mapgen/build_waterways.py` (`test_waterways_refine.py`: `3/3` OK) and refined all 14 Wave 1 water packs (`0` triangles `> 300.5 m`, `max_edge` `298.1–300.4 m` across all 15 Wave 1 packs; `check_water_seams.py`: `0` width/height/open-seam/spill regressions).
2. [x] **Step 2 — Coastal cliff lithology entries (`coastal_cliffs.json` & shader):** Added 4-material lithology branching (`0`: `chalk_white`, `1`: `limestone_pale`, `2`: `granite_dark`, `3`: `sandstone_warm`, ceiling raised to `420 m` for Calanques) in `terrain_common.gdshaderinc` and added 19 Wave 1 corridors (Côte d'Albâtre/Étretat, Cap Blanc-Nez, Flamborough, Dorset/Portland, Calanques/Cap Canaille, Cornwall, Pembrokeshire, Brittany, Cotentin, Scotland, Cliffs of Moher, Devon Red Cliffs, Cap Gris-Nez, Yorkshire, Basque coast) to `coastal_cliffs.json` (`CoastalCliffCatalogTests`: `2/2` PASS).
3. [x] **Step 3 — Satellite-fused forests & bocage rebuild:** Added ocean-only `404` HEAD handling to `fetch_canopy_sources.py` (`19/19` tests OK in `test_canopy_fusion.py` + `test_forests.py`), downloaded all Wave 1 ESA WorldCover `10 m` v200 tiles, built satellite-fused caches for all 14 Wave 1 regions, and merged into `game/assets/terrain/europe-1944/forests` (`20,813` tiles, `13,467,430` polygons, `6133.15M` forest cells vs `20,687` / `8,925,393` previously; `check_forests.py`: `OK`).
4. [x] **Step 4 — Two-tier world-baked LOD ortho (`tools/build_baked_lod_ortho.py`):** Extended `build_baked_lod_ortho.py` with `--wave 1`, `--jobs N`, auto border discovery, smallest-area regional palette lookup, conservative Tier 2 fast early-skip, `tile_north_origin` north-to-south flat tile indexing + `15 m` half-pixel sample alignment, untouched S2GM snapshots (`build/ortho-s2gm-backup/`), and incremental `manifest.json` merge (`test_build_baked_lod_ortho.py`: `5/5` OK). Generated `330` Tier 1 flat `2137²` tiles (`5.7 GiB` bundle), `629` Tier 1 `rgb3600` geodetic tiles, and `5,817` Tier 2 `8 km` `1024²` urban blocks (`814.1 MiB` tiles / `827 MiB` on disk, well inside `~1.4 GiB` Wave 1 pack budget); `check_ortho_tiles.py` -> `0` issues across all `2,043` flat tiles (`1,596` `535²` + `447` `2137²`).
5. [x] **Step 5 — Visual & performance verification:** Inspected all 7 Wave 1 captures (`build/wave1-eval/{01_paris_high,02_etretat_cliffs,03_rotterdam_zeeland,04_liverpool_mersey,05_edinburgh_firth,06_marseille_calanques,07_brittany_bocage}.png`); verified near-4K `High` London sideways pacing (`gpu50 = 6.65 ms`, `p50 = 6.84 ms`, `p99 = 7.72 ms`, `145.9 fps`, `gc0/1/2 = 1/0/0`) and `./tools/run_gates.sh --only alloc` (`avg_b_per_frame = 745.1 PASS`).

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py game/assets/terrain/europe-30m-tiles-1944 --max-fill-percent 2 --max-seam 24` -> **`0` issue(s)** across `2,043` tiles (`535²: 1596, 2137²: 447`).
- `python3 tools/check_forests.py game/assets/terrain/europe-1944/forests/manifest.json` -> **`OK`** (`20,813` tiles, `13,467,430` polygons); `python3 tools/mapgen/check_water_seams.py` -> `0` width/height/open-seam/spill regressions and `0` triangles `> 300.5 m` across all 15 Wave 1 water packs.
- `python3 tools/mapgen/build_water_mask.py --check` -> all 15 Low Countries & English polder/1944 IJsselmeer assertions PASS.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers`, `python3 -m unittest tests/python/test_waterways_refine.py tests/python/test_canopy_fusion.py tests/python/test_build_baked_lod_ortho.py`, and `./tools/run_gates.sh --only alloc` (`avg_b_per_frame = 745.1`) -> PASS.
- Near-4K (`3608×2030`) `tools/pacing_bench.sh --scenario spit-side-london-clear --quality high --vsync off --no-repeat` -> `frames=3648 p50=6.84 ms gpu50=6.65 ms p95=7.25 ms p99=7.72 ms fps=145.9 gc0/1/2=1/0/0`.
- Visual captures (`build/wave1-eval/01..07`) verified clean across Paris, Étretat, Rotterdam/Zeeland, Liverpool/Mersey, Edinburgh/Forth, Marseille/Calanques, and Brittany bocage.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Per-region palettes:** `build_baked_lod_ortho.py` must select each region's `game/assets/structures/palettes/*.json` (`france.json`, `england.json`, `low-countries.json`) so baked city tints match streamed 3D roofs across national borders.

## Remaining Work

- None for Wave 1; ready for Wave 2 ([Spec 0052](0052-europe-rollout-wave2-central-alpine-nordic.md)) upon owner confirmation.

## Changelog

- 2026-12-16 — done — Completed Wave 1 across Britain, Ireland, France, and the Low Countries: refined 14 water packs (`0` tris `> 300.5 m`), added 4-material coastal cliff shader & 19 corridors, built & merged Wave 1 satellite-fused forests (`20,813` tiles / `13.47M` polygons), generated `330` Tier 1 flat (`0` seam issues), `629` Tier 1 `rgb3600`, and `5,817` Tier 2 urban blocks (`814.1 MiB`), and verified captures (`build/wave1-eval/`) + `High` London pacing (`gpu50 = 6.65 ms`, `145.9 fps`).
- 2026-12-15 — init — Created Spec 0051 for Western Europe & British Isles rollout (Wave 1).
