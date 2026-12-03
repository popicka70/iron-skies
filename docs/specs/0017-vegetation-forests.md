# 0017 — Vegetation: real forests over the theatre

**Status:** active
**Updated:** 2026-12-03
**Area:** terrain, rendering, tools, packaging

## Goal

Forests read as forests at every distance the player can see. Today only a small ring
of the camera carries trees (at most 1,500 dark cones per 16 km OSM tile, near LOD
only); beyond it woodland is a colour in the orthophoto. This work adds real forest
data for every structures region, a three-tier GPU-instanced renderer (near meshes,
mid billboard impostors, far canopy on the terrain), deterministic placement and a
measured frame-time cost. Species follow 1944 European forestry: beech/oak lowlands,
spruce/pine/fir uplands and the north, poplar rows in France, birch/pine in Poland.

## Current state

- `game/scripts/World/OsmDetail.cs`: `MaxTreesPerTile = 1500`, `StepWoods`,
  `AddWoodPolygon`, cone `MultiMesh`; near LOD only, one species, no leaf type.
- `game/assets/shaders/terrain.gdshader`: landcover-driven green push and water only;
  no canopy layer. `TerrainWorld.CreateMaterial` binds `ortho_tex`, `landcover_tex`,
  `mask_tex`, `inland_tex` (~line 560 in `TerrainWorld.cs` for landcover use).
- `tools/mapgen/fetch_osm_tiles.py` queries `natural=wood` and `landuse=forest` and
  stores bare rings (no `leaf_type`), 16 km tiles.
- World-structures data (spec 0010) pins Geofabrik PBFs in
  `theatres/<id>/structures.lock.json`; the same ODbL extracts are the forest source.
- No tree art exists beyond the cone; no forest performance test.

## Requirements and constraints

- **Sources:** OSM `landuse=forest` / `natural=wood` from the structures pipeline's
  pinned extracts (ODbL 1.0), `leaf_type`/`wood`/species tags where present. Coarse
  fallback from the existing landcover raster where OSM is sparse; no new dataset and
  no new licence row unless one is added with verbatim licence text.
- **1944:** use dated tags where present; keep forests off airfield clear zones
  (`Airfield.IsInClearZone`), runways, mapped roads and water. Modern forest extent is
  an acceptable approximation at sortie scale (documented).
- **Determinism:** placement seeded per tile (integer PRNG), identical on every client;
  no per-frame allocations in the steady state.
- **Data:** built by a tool, one bundle per theatre under
  `game/assets/terrain/<id>/forests/`, git-ignored, packed per ADR-0013, never uploaded
  from this branch. Bounded memory and streaming (16 km source tiles, radial LOD).
- **Rendering:** GPU instancing (`MultiMesh`) in three tiers: near ≤2 km low-poly meshes
  with alpha-tested leaf cards (3–6 species, size variation, wind sway); mid 2–8 km
  cross/impostor billboards baked from the near meshes; far >8 km a canopy layer in
  `terrain.gdshader` (height offset, canopy normal/roughness, edge falloff). The canopy
  is an **additive** shader hunk plus one hook where `TerrainWorld` binds the
  landcover texture; the far-field/LOD ring code is untouched.
- **Performance:** ≤ +15 % frame time at 150 m over dense forest, ≤ +5 % at 3,000 m
  (median steady frame, `tools/check_render_perf.py --baseline-dir`).
- **Licensing:** original tree geometry and textures, in-house procedural/Blender
  (CC BY 4.0), registered in `docs/assets-and-licensing.md`; `check_licenses.py` green.

## Plan

1. [ ] Spec, index entry and baseline captures (150/600/3,000 m over Ardennes, Black
   Forest, Normandy bocage; old cone scatter kept as the before image).
2. [ ] `tools/mapgen/build_forests.py`: OSM wood polygons + leaf type from the pinned
   PBFs, regional species tables, airfield/road/water exclusion, per-tile wood data and
   per-theatre canopy mask; `tools/check_forests.py` validator.
3. [ ] Tree art: `tools/blender/build_forest_assets.py` builds six species (beech, oak,
   spruce, pine, fir, birch/poplar) with procedural alpha leaf-card textures and baked
   cross-impostor atlases; licence rows.
4. [ ] Runtime: `ForestStreamer` (near `MultiMesh`, mid impostors, deterministic
   seeded placement, radial streaming), `tree.gdshader` wind sway, `OsmDetail` defers
   when a bundle is present, terrain canopy hook + shader hunk.
5. [ ] Gameplay decision (visual-only trees, canopy-aware crash note), telemetry fields
   and `--no-forests` A/B switch.
6. [ ] `--forests-test` scripted fixed-AGL passes, `check_telemetry.py --budget forests`,
   matched before/after screenshots and `check_render_perf.py` numbers; spec, docs and
   remaining work.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 -m unittest discover -s tests/python
godot --headless --path game scenes/Main.tscn -- --takeoff-test   # 686 m, no trees on the runway
godot --headless --path game scenes/Main.tscn -- --mission-test   # landed=1
python3 tools/mapgen/build_forests.py --theatre wallonia-ardennes-1944   # data, local
python3 tools/check_forests.py game/assets/terrain/wallonia-ardennes-1944/forests/manifest.json
godot --headless --path game scenes/Main.tscn -- --forests-test paths.json   # fixed AGL
python3 tools/check_telemetry.py forests.log --budget forests --agl 150
python3 tools/check_render_perf.py --baseline-dir before after/*.log --max-regression-pct 15
```

Screenshots: 1280×720, downscaled before review, at 150 m, 600 m and 3,000 m over the
Ardennes, the Black Forest and Normandy bocage, plus a forest-edge close-up, before and
after. Look at every image and record what it shows.

## Risks and decisions

- **Trees are visual only.** No per-tree collision; the aircraft does not collide with
  trunks or canopy. A low-level crash into a forest therefore still ends at the terrain
  surface, not at the canopy. A cheap canopy-surface crash test using
  `ForestStreamer.CanopyHeightAt` is noted for later (see Remaining work) rather than
  guessed now, because it changes crash semantics outside this lane.
- **Modern forest extent** is used (OSM today). Clearings, roads, rivers and airfields
  are respected; a 1944-specific thinning is limited to dated tags. The alternative (a
  1944 land-cover reconstruction) has no open, per-region source at this quality.
- **Species** come from `leaf_type` where mapped, otherwise from a regional climatic
  table (latitude, elevation from the height source, distance to coast). The runtime
  picks per-tree species from polygon weights with the tile seed.
- **Mid tier** uses cross billboards baked from the near mesh, not octahedral impostors:
  cheaper to build, deterministic and adequate at 2–8 km.
- **Canopy texture** is per theatre and sampled through the existing landcover UV rect:
  no new world-space rect and no change to the LOD rings. Height offset fades in from
  4 km so the walkable surface is unchanged near the player.

## Remaining work

1. Build forest bundles for every remaining theatre (only the review regions and the
   structures-region set are built on this branch) and measure the pack size.
2. Canopy-aware crash: treat `ground + canopyHeight` as a collision surface for an
   aircraft below tree-top height, with a suitable damage model.
3. Poplar rows along French roads/rivers as a separate row-geometry pass.
4. Season/weather variants (leaf-off winter) and a wind strength uniform driven by the
   weather system.
5. Night lighting and shadow casting for near trees once the shadow budget allows.

## Changelog

- 2026-12-03 — initial — spec, index entry and baseline captures.
