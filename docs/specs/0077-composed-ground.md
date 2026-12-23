# 0077 — Composed ground surface

**Status:** proposed
**Updated:** 2026-12-23
**Area:** terrain, rendering, tools

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P2 and its exit rule,
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [spec 0045](0045-ground-photorealism-milestone-b2.md). Needs specs 0074 to 0076.

## Goal

The ground between buildings, roads and fields looks like a real place: pavements, gardens, yards,
hedges, paths, worn gates and tracks instead of one grey texture. Pilot area: Southern England, then
Normandy.

## Current state

- `terrain_common.gdshaderinc` (1,765 lines) mixes 10 detail textures over satellite colour of about
  30 m resolution, again for every pixel and frame.
- `TerrainGroundMaskCache` holds 7×7 pages of 512² (14 km × 14 km, about 4 m per pixel) with buildings
  and roads. It does not know what lies between them.
- Data already shipped: land use, roads, building outlines, water, forests, airfields, local 2 to 4 m
  imagery in some places.

## Requirements and constraints

- `High` at most 8.5 ms and `Ultra` at most 16 ms for the whole frame (ADR-0040). The simpler terrain
  shader must pay for most of the new work.
- About 170 MiB GPU memory on `High` and `Ultra`; a half-size variant for `Medium`; `Low` keeps the
  present shader.
- No hitch above 2 ms during 700 km/h flight at 50 m. Fill work is spread over frames.
- The result depends only on data and position, so two clients see the same garden.
- No growth of the game package from generated plots; report any other growth here.

## Design

- **Clipmap:** four levels of 2048² at 0.25, 1, 4 and 16 m per pixel (0.5, 2, 8 and 33 km wide), each
  with colour, normal, roughness, material number and wetness response. New strips are filled as the
  view moves.
- **Plots:** a worker divides each building block into plots from roads and outlines, using a seed from
  the cell number. Each plot gets a type (front garden, back garden, yard, farmyard, orchard, works
  yard, church yard) with its own edge (wall, hedge, fence, kerb).
- **Fields:** crop, direction of work, headland, gate wear, tracks and hedge shadow line per field.
- **Satellite colour** only shifts the regional tone at low frequency.
- **Beyond 33 km** the present far terrain stays, tinted to match the last level.

## Plan

1. [ ] **Prototype:** fill one level from today's masks, measure fill time and terrain pass time during
   fast low flight. Stop here if the hitch limit fails.
2. [ ] Clipmap manager, sliding update, render-origin and `--globe` handling, debug view.
3. [ ] Rasterize roads with kerb and pavement, tracks, railways, water edges and airfields into it.
4. [ ] `PlotGenerator` (engine-free, tested) and garden, yard and edge materials for English towns.
5. [ ] Field rules and materials for Southern England.
6. [ ] Terrain shader reads the clipmap; delete the replaced per-pixel mixing.
7. [ ] Measure plot width, depth, hedge spacing and field shape from IGN 1950–1965 photographs. Record
   the source in `assets-and-licensing.md` first. Ship numbers, not photographs.
8. [ ] Normandy rules from step 7; compare with the photographs from the same height.
9. [ ] Wetness, puddles and snow react per material (interface for spec 0086).
10. [ ] Rebake one ADR-0026 distant-city image and check the transition; list others to rebake.
11. [ ] Review and **exit rule**: if P1 and P2 lose in the pilot area, write the ADR on a separate
    renderer instead of starting spec 0078.

## Acceptance and verification

- Review set L: at least 9 of 12 wins, none clearly worse.
- `PlotGenerator` tests: plots do not overlap buildings or roads, every plot has an edge, the same cell
  gives the same result on Linux and Windows.
- `tools/pacing_bench.sh` plus a new 50 m, 700 km/h run over Kent; `gpu_attribution.sh` before and after.
- `check_structures.py`, `check_licenses.py`, full `tools/run_gates.sh`.

## Risks and decisions

- Modern building outlines differ from 1944. Rules must look right, not reproduce each address.
- 0.25 m is still soft at walking distance on airfields. Keep the present near detail there.
- Streaming aerial photographs instead is rejected in ADR-0040.

## Remaining work

Everything; not started. Rollout to other regions gets its own spec after the exit rule.

## Changelog

- 2026-12-23 — Proposed.
