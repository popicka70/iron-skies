# 0051 — Europe Rollout Wave 1: Britain, Ireland, France, Low Countries & Channel/Atlantic Coasts

**Status:** proposed (blocked on Spec 0050 Southern England owner sign-off)
**Updated:** 2026-12-15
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

1. [ ] **Step 1 — Extend `30 m` coastal SDF mask & clip coastal `.water` packs:** Build the smooth `30 m` coastal mask over Britain, Ireland, France, and the Low Countries (keeping 1944 polder/IJsselmeer overrides green in `build_water_mask.py --check`), and rebuild coastal `.water` tiles (`water-england-wales-1944`, `water-scotland-north-england-1944`, `water-low-countries-1944`, `water-pas-de-calais-1944`, `water-normandy-1944`, `water-seine-cotentin-1944`, `water-brittany-1944`, `water-france-southwest-1944`, `water-france-southeast-1944`) with `<= 300 m` edge subdivision and OSM coastline clipping.
2. [ ] **Step 2 — Coastal cliff lithology entries (`coastal_cliffs.json`):** Add Côte d'Albâtre / Étretat & Cap Blanc-Nez (`chalk_white`), Cornwall / Wales / Scotland / Brittany / Ireland headlands (`granite_dark` / `sandstone_warm`), and verify against reference captures.
3. [ ] **Step 3 — Satellite-fused forests & bocage rebuild:** Run `build_forests.py` v3 (`worldcover,tcd` + OSM) for all Wave 1 regions (`R01–R07`, `R11–R12`, `R15–R16`, `R33–R34`), validate with `check_forests.py`, and verify zero runway/building overlaps.
4. [ ] **Step 4 — Two-tier world-baked LOD ortho (`build_baked_lod_ortho.py`):** Generate Wave 1 Tier 1 (`30 m/px` `64 km` tiles + `--globe` `rgb3600`) and Tier 2 (`8–10 m/px` urban tiles + `--ortho-capture` hero-city super-tiles for Paris, Brussels, Amsterdam, Manchester/Liverpool, Lyon, Marseille), and run `check_ortho_tiles.py`.
5. [ ] **Step 5 — Visual & performance verification:** Inspect captures across Paris, Étretat, Rotterdam/Zeeland, Liverpool, Edinburgh, and Marseille (`<= 1200 px`), verify `check_water_seams.py`, `check_licenses.py`, and near-4K `High` pacing benchmarks.

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py` -> `0` holes or seam failures across Wave 1 tiles.
- `python3 tools/check_forests.py` and `python3 tools/mapgen/check_water_seams.py` -> `0` issues across all Wave 1 packs.
- `python3 tools/mapgen/build_water_mask.py --check` -> all 15 Low Countries & English polder/1944 IJsselmeer assertions PASS.
- Visual captures confirm smooth Dutch/English estuaries, white chalk cliffs at Étretat/Cap Blanc-Nez, dense bocage/copse woodland across Britain & France, and seamless high-altitude Paris/Randstad/UK cityscapes.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Per-region palettes:** `build_baked_lod_ortho.py` must select each region's `game/assets/structures/palettes/*.json` (`france.json`, `england.json`, `low-countries.json`) so baked city tints match streamed 3D roofs across national borders.

## Remaining Work

- Blocked until Spec `0050` Southern England pilot passes owner evaluation.

## Changelog

- 2026-12-15 — init — Created Spec 0051 for Western Europe & British Isles rollout (Wave 1).
