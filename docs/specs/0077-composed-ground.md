# 0077 — Composed ground surface

**Status:** implemented for towns and fields, vote and exit rule open
**Updated:** 2026-12-24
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

See Results. Before this spec, the ground between houses was one grey stone texture and fields were
soft red and green blobs of 30 m pixels.

## Requirements and constraints

- `High` at most 8.5 ms and `Ultra` at most 16 ms for the whole frame (ADR-0040). The simpler terrain
  shader must pay for most of the new work.
- About 170 MiB GPU memory on `High` and `Ultra`; a half-size variant for `Medium`; `Low` keeps the
  present shader.
- No hitch above 2 ms during 700 km/h flight at 50 m. Fill work is spread over frames.
- The result depends only on data and position, so two clients see the same garden.
- No growth of the game package from generated plots; report any other growth here.

## Design

- **Ground plan per cell** (`GroundPlanComposer`, engine-free): a worker thread draws each 2 km structure cell
  once, 2048² (1 m per pixel) on `High` and `Ultra`, 1024² on `Medium`, none on `Low`. Block-compressed colour
  (BC1 with mips) and an 8-bit map of where the plan counts. 7×7 cells (5×5 on `Medium`) stay on the graphics
  card. The clipmap of ADR-0040 is replaced; the reasons are there.
- **Plots:** a plot is the ground nearer to its house than to any other house. Behind a terrace that gives
  long strips. The front is the free side that sees a road first. Uses: terrace, house, flats, works, farm,
  church; each with its own yards, paths, beds, sheds, trees and fences from a seed of the building number.
- **Fields** (`terrain_fields.gdshaderinc`): every place belongs to one field with straight, slightly askew
  sides, one direction of work, one crop and a hedge or a grass line with a shadow. The crop is drawn by lot
  with odds from the photograph at the middle of the field, so the regional pattern stays.
- **Satellite colour** sets half of the brightness and the odds of crops; too red soil is brought back to brown.
- **Not on:** airfields (520 m around runways), towns and parks near buildings, woods, slopes, shores.

## Plan

1. [x] **Prototype** with fill time and hitches: 230 to 290 ms per cell on the worker, at most 0.56 ms on the
   main thread for one upload a frame.
2. [x] Sliding window, render origin and `--globe` handling. [ ] Debug view.
3. [x] Roads with kerb and pavement in towns, railway ballast. [ ] Tracks, water edges, airfields.
4. [x] Plots with gardens, yards and edges; tests; `tools/ground_plan_preview` draws a cell to a picture.
5. [x] Field rules for Southern England: fields of 3 to 9 ha.
6. [x] The shader reads the plan first and then skips the photograph and most detail layers. [ ] The old mask
   pages are still needed for contact shadows, verges and distances beyond the plans.
7. [ ] Measure plots, hedges and fields from the IGN photographs. Sizes and colours are estimates today.
8. [x] Small fields with a hedge on every line in the bocage. [ ] Comparison with photographs from step 7.
9. [ ] Wetness, puddles and snow per material (with spec 0086).
10. [ ] Rebake a distant city: the ground in the ADR-0026 pictures is still the old grey.
11. [ ] Review and **exit rule**: open, needs the owner.

## Results

- Views: `build/review/after76-ultra` (before) and `build/review/after77-ultra`.
- Frame at 3608×2030 over London, GPU median, before → after: clear `High` 6.88 → 6.87 ms, clear `Ultra`
  14.27 → 14.33 ms, storm `High` 7.82 → 7.87 ms, storm `Ultra` 15.90 → 16.07 ms (repeated runs differ by 0.1).
- New benchmark `spit-fwd-kent-low` (120 m over Kent, `Ultra`): median 13.5 ms, p95 22.0 ms, p99 25.0 ms; without
  plans and masks 13.4, 22.3 and 25.4 ms. The long frames there are older than this spec.
- Memory: 137 MiB for plans and 17 MiB for cover on `High` and `Ultra`. Package size: no change.
- `IronSkies.FlightModel` is now compiled with optimisation in Debug builds too. Godot runs those, and a plan
  took 1.5 s there instead of 0.25 s.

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

- Owner: blind vote for set L and with it the exit rule before specs 0079 to 0081:
  `python3 tools/photoreal_review.py vote --set L --old build/review/before75-ultra --new
  build/review/after77-ultra --out build/review/vote77-L`, in the worktree that holds the captures.
- Open points of the plan: 2 (debug view), 3, 6, 7, 8, 9, 10.
- Buildings of the neighbour cell are not known, so a garden can end at a cell border.
- Hedges are flat paint; from below 100 m that shows. Real hedges belong to spec 0079.
- Rules for other regions (Mediterranean, steppe, open fields of Champagne) use the English ones.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-24 — Ground plans for towns and farms, generated fields, measurements.
