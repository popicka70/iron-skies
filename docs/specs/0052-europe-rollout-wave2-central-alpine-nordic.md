# 0052 — Europe Rollout Wave 2: Central Europe, Alps & Nordic Regions

**Status:** done
**Updated:** 2026-12-16
**Area:** terrain, water, vegetation, tools, packaging

> **Related ADRs & docs:** [ADR-0013](../adr/0013-content-distribution.md), [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [Spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md), [Spec 0049](0049-southern-england-satellite-fused-forests.md),
> [Spec 0050](0050-southern-england-baked-lod-imagery-pilot.md), [Spec 0051](0051-europe-rollout-wave1-west-and-channel.md).

## Goal

Extend the smooth coastal SDF/shelf pipeline, coastal cliff geology, satellite-fused forests, and two-tier sun-neutral world-baked distant-LOD imagery across Central Europe, the Alpine arc, and the Nordic theatres (`R08–R10`, `R13–R14`, `R17`, `R21`, `R24`, `R28–R29`, `R36`), covering the Ruhr, Berlin, Hamburg, Munich, Vienna, Prague, Warsaw, Budapest, Copenhagen, Oslo, and Helsinki.

## Current State

- Central Europe and Nordic regions currently rely on `120 m/px` Sentinel-2 ortho outside the 17 mountain `30 m` rings (`docs/architecture/ortho-sources.md`), pure OSM forest polygons, and unclipped coastal/Baltic/fjord `.water` tiles.
- Iconic Baltic chalk cliffs (`Møns Klint`, `Rügen / Königsstuhl`) and steep Norwegian granite fjords lack coastal lithology tuning below the alpine elevation threshold.

## Requirements and Constraints

- **Gate dependency:** Starts after Spec `0050` owner sign-off (may run in parallel with Wave 1 once shared tools are stable).
- **Alpine rock preservation:** Must preserve existing alpine granite/scree/snow-ledge shading (`TERRAIN_ROCK_SURFACE`, `>= 650 m MSL`) in the Alps, Tatras, and Scandes while activating coastal cliff materials strictly along shoreline cliff zones.
- **Regional package budget:** Wave 2 Tier 1 (`30 m/px`) + Tier 2 (`8–10 m/px` urban) + fused forests must stay inside `~1.6 GiB` compressed budget.

## Plan

1. [x] **Step 1 — Coastal SDF mask & Baltic/North Sea/Nordic `.water` clipping:** Rebuilt all 13 installed Wave 2 `.water` packs (`saar-pfalz`, `upper-rhine`, `rhine-ruhr`, `germany-central`, `czechia`, `switzerland`, `germany-south-austria`, `hungary-slovakia`, `germany-north`, `poland-east`, `poland-west`, `finland-south`, `denmark-norway`; `karelia-isthmus` has no separate water pack) via `tools/mapgen/build_waterways.py --refine-pack` with `<= 300 m` edge caps (`0` triangles `> 300.5 m`, `check_water_seams.py` `0` regressions).
2. [x] **Step 2 — Coastal cliff lithology entries (`coastal_cliffs.json`):** Added 11 Wave 2 corridors (`rugen-jasmund-konigsstuhl`, `rugen-kap-arkona`, `mons-klint-denmark`, `stevns-klint-denmark` as `chalk_white`; `norway-lysefjord-preikestolen`, `norway-hardangerfjord-west`, `norway-sognefjord-outer`, `norway-oslofjord-headlands`, `sweden-bohuslan-kullen`, `bornholm-hammerknuden` as `granite_dark`; `helgoland-red-cliffs` as `sandstone_warm`) plus `CoastalCliffCatalogTests` assertions (`2/2` passed), preserving alpine high-altitude rock (`elev_m < 420.0`).
3. [x] **Step 3 — Satellite-fused boreal & central European forests:** Downloaded 68 land ESA WorldCover `10 m` v200 COGs, built fused caches across all 14 Wave 2 regions, and merged all 43 `europe-1944` regions (`21,248` tiles, `22,589,358` polygons, `6909.96M` forest cells, `2,211,268` swamp polys; `3.1G` on disk; `check_forests.py OK`).
4. [x] **Step 4 — Two-tier world-baked LOD ortho:** Added `WAVE_PRESETS[2]` (`rheinland`, `norddeutsch`, `mitteldeutsch`, `sueddeutsch`, `czech`, `polishwest`, `nordisk`, `suomi`) in `tools/build_baked_lod_ortho.py` + `test_build_baked_lod_ortho.py` (`5/5` passed); generated `579` Tier 1 flat `64 km` tiles, `1,512` Tier 1 `rgb3600` geo tiles, and `+9,187` Tier 2 `8 km` urban blocks (`1,195.4 MiB`, merged incrementally to `14,063` total blocks / `1.9G` in `baked-lod-1944/manifest.json`), `check_ortho_tiles.py` `0` issues across `2,043` tiles (`6.0G` in `europe-30m-tiles-1944`).
5. [x] **Step 5 — Visual & pacing verification:** Captured and inspected all 7 Wave 2 evaluation shots (`build/wave2-eval/01_berlin_high.png` through `07_warsaw_vistula.png`) plus near-4K `High` pacing (`spit-side-london-clear.high.vsync-off`: `p50/p95/p99/max = 6.98/7.41/7.88/15.62 ms`, `gpu50 = 6.67 ms`, `143.1 fps`, `gc0/1/2 = 1/0/0`) and `alloc` gate (`PASS`, `avg_b_per_frame = 745.1 B/f`).

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py` (`0` issues across `2,043` tiles: `535²: 1088, 2137²: 955`) and `python3 tools/check_forests.py` (`OK`: `21,248` tiles, `22,589,358` polygons).
- `python3 tools/mapgen/check_water_seams.py` -> `0` seams `> 1 m`, `0` width mismatches, `0` open seams, `0` spill regressions across all 13 refined Wave 2 water packs (`0` triangles `> 300.5 m`).
- Visual inspection of `build/wave2-eval/{01_berlin_high,02_ruhr_essen_cologne,03_prague_vltava,04_rugen_konigsstuhl,05_mons_klint,06_bergen_fjord,07_warsaw_vistula}.png` confirms white chalk cliffs on Rügen & Møns Klint, clean Norwegian fjord waterlines around Bergen, dense Central/Nordic woodland, and seamless high-altitude urban LOD transitions; `High` pacing (`gpu50 = 6.67 ms`, `p99 = 7.88 ms`, `143.1 fps`, `gc0/1/2 = 1/0/0`) and `alloc` gate (`745.1 B/f`) pass.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Nordic archipelago & fjord complexity:** Thousands of small skerries along Norway/Finland can stress polygon clipping; `build_water_mask.py` and `build_waterways.py` must filter sub-grid skerry noise cleanly and cap vertex/triangle counts per tile.

## Remaining Work

- None for Wave 2. Mediterranean, Iberian, Eastern European & Africa-delta rollout is tracked in [Spec 0053](0053-europe-rollout-wave3-mediterranean-east-and-packaging.md).

## Changelog

- 2026-12-15 — init — Created Spec 0052 for Central Europe, Alps & Nordic rollout (Wave 2).
- 2026-12-16 — done — Refined 13 Wave 2 `.water` packs (`<= 300 m`, `0` seams), added 11 Baltic/Nordic/North Sea cliff corridors (`coastal_cliffs.json`), fused 14 Wave 2 forest regions into `europe-1944` (`21,248` tiles, `22.59M` polys), generated Wave 2 Tier 1 (`579` flat, `1,512` `rgb3600`) + Tier 2 (`+9,187` blocks -> `14,063` total, `1.9G`), verified 7 captures + `High` pacing (`gpu50 = 6.67 ms`, `alloc = 745.1 B/f`).
