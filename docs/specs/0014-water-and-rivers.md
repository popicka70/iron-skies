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
optional local packs ([ADR-0013](../adr/0013-content-distribution.md)). No publishing from this branch.
Use bounded streaming and stay within 5% of baseline frame time at matched viewpoints.

## Plan

1. [ ] Capture the baseline and isolate placement, connectivity and height defects.
2. [x] Generate projected OSM channels and banks, preserving shared-node junctions and lake connections.
3. [x] Stream and render profiled, bank-bounded water and keep carving aligned with the surface.
4. [ ] In progress: compare captures and data sizes, verify connectivity, performance and unchanged bridges.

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
- Build a local pack with `python3 tools/mapgen/build_waterways.py --region paris-1944
  --river 'La Seine|Seine' --output game/assets/terrain/water-paris-1944/water`.
  The generator verifies the structures lock's PBF hashes. `--river` accepts
  OSM name aliases separated by `|`; `--topology-only` checks connectivity without
  writing meshes. `--bounds` selects review windows on the 8 km grid; separated
  windows are not a full-river topology gate.
- Archive locally with `python3 tools/package_terrain.py --bundle water-paris-1944
  --out "$HOME/.cache/iron-skies/water/archives"`. Install with
  `tools/fetch_terrain_bundle.py --bundle water-paris-1944 --manifest <manifest>
  --source-dir <archives> --dest <terrain-directory>`. No upload is required.

## Risks and decisions

Modern hydrography is not a historical survey. Keep explicit 1944 polder overrides.
Do not snap disconnected channels merely because they are nearby: levees,
parallel channels and separate drainage basins can be closer than the gap threshold.
Use riverbank polygons where mapped, with a conservative 24 m river / 12 m canal
fallback for untagged widths. [OSM's width key](https://wiki.openstreetmap.org/wiki/Key:width)
defines tagged widths in metres by default; the fallback values are rendering choices,
not surveyed channel widths.

## Remaining work

1. Record baseline and identify which surface path causes each defect.
2. Build and verify regional hydrography, then compare the runtime against baseline.

## Changelog

- 2026-12-03 — spec introduction — record the water workstream and acceptance gates.
- 2026-12-03 — OSM generator — preserve topology, fit DEM profiles and tile bank geometry.
- 2026-12-03 — runtime and packs — stream bank geometry, share water levels with carving, and isolate the inland sea fallback.
