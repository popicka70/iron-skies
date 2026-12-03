# 0014 — Water and rivers

**Status:** active  
**Updated:** 2026-12-03  
**Area:** terrain, rendering, tools, packaging

## Goal

Rivers follow their mapped channels and flow continuously through bends, junctions and
lakes. River and lake surfaces stay inside their banks, including on the Oder in
Wrocław and Szczecin. Sea level and bridge alignment remain unchanged.

## Current state

`tools/mapgen/build_rivers.py` projects Natural Earth 1:10m centrelines into
`game/assets/water/europe-rivers.json`. `RiverData`, `RiverNetwork` and `RiverCarver`
consume this geometry. `WaterMaskLoader` reads the Copernicus/1944 mask made by
`tools/mapgen/build_water_mask.py`. `TerrainWorld` and `OsmDetail` render water.

## Requirements and constraints

Use the already licensed OSM extracts pinned by the structures pipeline. Keep
1944 filtering where supported by source tags and don't change structures or
bridge ownership rules. Build data reproducibly; store generated region data in
optional local packs ([ADR-0013](../adr/)). No publishing from this branch.
Use bounded streaming and stay within 5% of baseline frame time at matched viewpoints.

## Plan

1. [ ] In progress: capture the baseline and isolate placement, connectivity and height defects.
2. [ ] Generate projected OSM channels and banks, preserving shared-node junctions and lake connections.
3. [ ] Stream and render profiled, bank-bounded water and keep carving aligned with the surface.
4. [ ] Compare captures and data sizes, verify connectivity, performance and unchanged bridges.

## Acceptance and verification

- Capture the same views before and after at Paris, Rouen, London, Cologne,
  Wrocław, Szczecin and the Vistula, from roughly 300 m and 1,500 m, with an ortho
  overlay. GPU runs use `flock /tmp/iron-skies-gpu.lock` after checking for existing runs.
- Report connected components and gaps over 50 m for each major river; expect
  one connected component per river in the covered area.
- Run `python3 -m unittest discover -s tests/python`, `dotnet test`,
  `dotnet build game/IronSkies.Game.csproj`, and `python3 tools/check_licenses.py`.
- Compare matched captures with `tools/check_render_perf.py` and compare
  `tools/check_structures.py --digest` on unchanged bridge bundles.

## Risks and decisions

Modern hydrography is not a historical survey. Keep explicit 1944 polder overrides.
Do not snap disconnected channels merely because they are nearby: levees,
parallel channels and separate drainage basins can be closer than the gap threshold.

## Remaining work

1. Record baseline and identify which surface path causes each defect.
2. Build and verify regional hydrography, then compare the runtime against baseline.

## Changelog

- 2026-12-03 — spec introduction — record the water workstream and acceptance gates.
