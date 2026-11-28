# ADR-0011: World structures from classified OSM footprints, instanced archetypes and pre-computed LOD

- **Status:** Accepted (2026-11-28)
- **Date:** 2026-11-28
- **Design:** [architecture/structures.md](../architecture/structures.md)
- **First slice:** [spec 0009](../specs/0009-world-structures-normandy.md)

## Context

`OsmDetail` extrudes OSM footprints into flat-roofed prisms, merged per 16 km tile and
shown only in the near ring. Spec 0001 had to prune them to ≥200 m² and ≤1,500 per tile
to stay in budget. That cannot show a city, has no roofs, no period look, no landmarks,
bridges or dams, and today's OSM is a 2020s Europe: supermarkets, motorways and suburbs.

The world needs tens to hundreds of thousands of buildings per theatre, visible from
50 m to 20 km, at 60 FPS on a GTX 1060, streamed at combat speed.

## Decision

1. **Footprints are classified offline into parameter records** (oriented box, height,
   roof, archetype, palette, flags, stable ID) and written to 2 km binary cells.
2. **The runtime draws records by GPU instancing** of a small project-authored archetype
   kit (`MultiMesh` per cell × mesh), with facades and roofs in a shader driven by
   per-instance data. Poorly-fitting footprints are pre-built extruded meshes.
3. **LOD bands are separate pre-computed products:** instances (L0/L1), merged block
   prisms per 8 km (L2), landmark impostors (L3). No runtime simplification.
4. **The 1940s era is applied by data rules** (OSM tags, `start_date`, GHSL 1975
   built-up mask, density caps) with per-theatre landmark overrides.
5. **Landmarks** (castles, châteaux, cathedrals, bridges, dams) are assembled from a
   parametric kit and placed from OSM IDs listed in `theatres/<id>/landmarks.toml`.
6. **Structures sourcing moves to Geofabrik regional PBF + osmium** instead of Overpass.

## Alternatives considered

- **Keep merged per-tile extrusion (current).** Simple, but every building is unique
  geometry: memory and build time scale with count, no LOD below "whole tile", no roofs.
- **Fully procedural towns from `place=*` nodes.** Cheap and era-clean, but loses real
  street layouts and the recognisable shape of Caen, Rouen, Paris from the air — the
  main navigation cue in a WW2 sim. Kept as a fill strategy for regions with poor OSM.
- **Runtime mesh simplification / HLOD generation.** CPU cost at streaming time and
  hitches; Godot 4.7 has no built-in HLOD. Rejected in favour of offline products.
- **Photogrammetry/3D Tiles.** Not open-licensed at continental scale, modern, huge.
- **Historic maps (1940s topographic sheets) as footprint source.** Licence varies by
  country and requires vectorisation; may be used later as a reference, not a source.

## Consequences

- New pipeline stage and binary bundle format with a version; generated data stays
  local and ODbL like the existing OSM tiles.
- A new runtime node and shader; `OsmDetail` loses its building stage when a structures
  bundle is present.
- Building geometry is approximate (boxes and roof types); landmark accuracy comes from
  the kit and overrides, not footprints.
- GHSL adds a CC BY 4.0 attribution (recorded in `docs/assets-and-licensing.md`).
- Stable record IDs make server-side collision and destruction possible without a
  second data source.
