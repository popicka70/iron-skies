# 0052 — Europe Rollout Wave 2: Central Europe, Alps & Nordic Regions

**Status:** proposed (blocked on Spec 0050 Southern England owner sign-off and Spec 0051 Wave 1)
**Updated:** 2026-12-15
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

1. [ ] **Step 1 — Coastal SDF mask & Baltic/North Sea/Nordic `.water` clipping:** Extend the `30 m` coastal mask and rebuild coastal `.water` packs (`water-germany-north-1944`, `water-poland-west-1944`, `water-denmark-norway-1944`, `water-finland-south-1944`) with `<= 300 m` edge caps and fjord/archipelago coastline clipping.
2. [ ] **Step 2 — Coastal cliff lithology entries (`coastal_cliffs.json`):** Add Baltic chalk cliffs (`Rügen`, `Møns Klint` -> `chalk_white`) and Norwegian/Swedish/Finnish coastal granite cliffs (`granite_dark`), guarding alpine high-altitude rock untouched.
3. [ ] **Step 3 — Satellite-fused boreal & central European forests:** Run `build_forests.py` v3 (`worldcover,tcd` + OSM) across `R08–R10`, `R13–R14`, `R17`, `R21`, `R24`, `R28–R29`, `R36`; verify spruce/pine/birch boreal transitions and wooded swamps against `check_forests.py`.
4. [ ] **Step 4 — Two-tier world-baked LOD ortho:** Generate Wave 2 Tier 1 (`30 m/px` `64 km` tiles + `--globe` `rgb3600`) and Tier 2 (`8–10 m/px` urban tiles + `--ortho-capture` hero passes for Berlin, Ruhr/Cologne, Hamburg, Prague, Vienna, Warsaw, Budapest, Copenhagen, Oslo), and validate via `check_ortho_tiles.py`.
5. [ ] **Step 5 — Visual & pacing verification:** Inspect captures across Berlin, Ruhr, Prague, Rügen/Møns Klint, Bergen/Oslo fjord, and Warsaw (`<= 1200 px`), plus 4K `High` pacing check over Berlin/Ruhr.

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py` and `python3 tools/check_forests.py` -> `0` issues across all Wave 2 regions.
- `python3 tools/mapgen/check_water_seams.py` -> `0` seams `> 1 m` or offshore sea triangles across Baltic/North Sea/fjord coastlines.
- Visual inspection confirms white chalk cliffs on Rügen/Møns Klint, clean Norwegian fjord waterlines, dense Central/Nordic woodland, and seamless high-altitude Ruhr/Berlin/Prague/Warsaw/Vienna LOD transitions.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Nordic archipelago & fjord complexity:** Thousands of small skerries along Norway/Finland can stress polygon clipping; `build_water_mask.py` and `build_waterways.py` must filter sub-grid skerry noise cleanly and cap vertex/triangle counts per tile.

## Remaining Work

- Blocked on Spec `0050` evaluation gate.

## Changelog

- 2026-12-15 — init — Created Spec 0052 for Central Europe, Alps & Nordic rollout (Wave 2).
