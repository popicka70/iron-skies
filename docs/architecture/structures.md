# World structures: settlements, infrastructure and landmarks

> **Status:** accepted design ([ADR-0011](../adr/0011-world-structures.md)); the first
> implementation slice is [spec 0009](../specs/0009-world-structures-normandy.md)
> (Normandy). This page is the durable concept; the spec records progress.

## Goal

A believable **1940s** Europe seen from a cockpit: cities with dense historic cores,
villages around a church, bocage farmsteads, roads and railways, bridges, dams, and
recognisable landmarks (castles, châteaux, cathedrals, lighthouses, works) that serve as
navigation and mission targets. It must hold **60 FPS** when flying over a large city at
low level and must stream at 600 km/h without hitches. Historical accuracy is
*plausible*, not archival: the period look matters more than any single building.

## Principles

1. **Classify offline, instance at runtime.** No per-building unique meshes. The
   pipeline turns each footprint into a small parameter record (oriented box, height,
   roof type, palette, archetype); the runtime draws thousands of them with a handful of
   `MultiMesh` draw calls.
2. **LOD is pre-computed, not discovered.** Every distance band has its own product
   (instances → merged blocks → impostors). Runtime never simplifies geometry.
3. **The era is a filter, not a hand edit.** Modern sprawl is removed by data rules,
   with per-theatre overrides for named landmarks.
4. **Data, not code.** Archetypes, palettes, era rules and landmarks are files. A new
   region is a new rule/palette file plus a pipeline run.
5. **One record, many consumers.** The same cell data feeds rendering, a deterministic
   obstacle query for crashes, and (later) the server destruction journal; records have
   stable IDs.

## Data sources

| Source | Use | Licence |
| --- | --- | --- |
| OpenStreetMap (Geofabrik regional PBF) | footprints, `building:levels`/`height`, `roof:*`, `place=*`, `historic=*`, `heritage`, `bridge`, `man_made=dam`, `railway`, walls | ODbL 1.0 (derived bundles local, ODbL) |
| GHSL GHS-BUILT-S R2023A, 1975 epoch (JRC) | era mask: built-up that existed by 1975 (earliest available epoch) | CC BY 4.0, attribution + note of changes |
| Project-authored kit (Blender scripts) + Poly Haven CC0 textures | archetype meshes, facade/roof materials | project licence / CC0 |

Regional PBF + `osmium` replaces Overpass for structures: one deterministic download
instead of thousands of throttled queries (the fragile part of spec 0001).

## Era model (1940s plausibility)

Rules live in `tools/mapgen/era/<region>.toml` and are applied in this order:

1. **Keep explicitly old:** `historic=*`, `heritage=*`, `amenity=place_of_worship`,
   `building=church|chapel|cathedral|castle|farm|barn|farm_auxiliary`, any
   `start_date`/`building:start_date` ≤ 1944, and named landmarks.
2. **Drop explicitly new:** `start_date` > 1944; `building=retail|supermarket|
   warehouse|commercial|industrial` above a size threshold; motorways and
   high-speed rail; wind turbines, pylons of modern lines, solar fields.
3. **GHSL mask:** footprints outside the 1975 built-up mask are kept only if they lie
   within a hamlet/village radius or in a farmstead cluster (rural buildings are mostly
   old); inside the mask they are kept unless rule 2 drops them.
4. **Thin to a period density:** cap per-hectare density by settlement class; prefer
   larger, older-typed buildings.

Imagery still shows today's towns. The first slice accepts that; a later step tints
the ortho under dropped built-up areas toward the surrounding farmland.

## Archetypes

The archetype says what a building *is*; the regional palette says what it is *made of*.

| Archetype | Mesh family | Typical source |
| --- | --- | --- |
| `house`, `townhouse`, `apartment` | box + gable/hip/mansard roof | `building=house|residential|apartments`, urban cores |
| `farmhouse`, `barn`, `shed` | long box, steep gable, half-hip | rural / farmyard clusters |
| `church`, `chapel` | nave + tower + spire | `place_of_worship` |
| `cathedral`, `abbey` | landmark kit | `historic`, named |
| `castle`, `chateau`, `manor`, `fort` | landmark kit (keep, curtain wall, towers, corps de logis, pavilions) | `historic=castle|manor`, `castle_type` |
| `industrial`, `works`, `hangar` | sawtooth/shed roof, chimneys | `landuse=industrial`, `aeroway=hangar` |
| `station`, `lighthouse`, `water_tower`, `windmill` | small kit pieces | specific tags |

Complex footprints are decomposed offline into ≤3 oriented boxes; if the union still
fits poorly (IoU < 0.80) the footprint becomes a pre-built extruded mesh in the cell.

## Infrastructure

- **Roads:** existing OSM ribbons, era-filtered (no motorways; trunk drawn as a route
  nationale; gravel tone for minor roads).
- **Railways:** new ribbon class with ballast; stations from `railway=station`.
- **Bridges:** generated from `bridge=yes` ways by span and carried mode — stone arch
  (short road), masonry viaduct (rail, multi-span), steel truss (long rail), bascule
  (canal, landmark override). Deck + piers are terrain-aware; the road ribbon is lifted
  onto the deck.
- **Dams:** gravity or arch wall across the waterway from `man_made=dam|waterway=dam`,
  sized from the valley profile; reservoir surface from OSM water.

## Level of detail

Distances are 3D camera distances, so altitude naturally pushes everything outward.

| Band | Range (initial) | Product | Draw cost | Shadows |
| --- | --- | --- | --- | --- |
| **L0** | 0–1.5 km | instanced archetypes with roof detail, chimneys, shader facades; extruded complex meshes | ≈ cells × archetype meshes | yes |
| **L1** | 1.5–5 km | same instances, simplified mesh (box + roof), no chimneys | ≈ cells × archetype meshes | no |
| **L2** | 5–20 km | pre-merged block prisms per 8 km block cell + church towers | 1–2 per block cell | no |
| **L3** | 20 km+ | landmark impostors only; towns are carried by the ortho | 1 per landmark | no |

- **Cells:** 2 km instance cells (L0/L1) and 8 km block cells (L2) on the theatre grid.
  A `MultiMeshInstance3D` switches LOD as a whole, so cell size bounds both popping and
  draw calls (≈25 cells × ~8 meshes within 5 km ≈ 200 draws).
- **Transitions:** dithered cross-fade in the structure shader driven by a per-instance
  uniform, with hysteresis margins — no engine alpha fade (avoids the transparent
  pipeline). Verify against Godot's `visibility_range_fade_mode` in the slice.
- **Landmarks** carry authored LOD0/LOD1 plus an octahedral impostor, visible to 40 km
  so spires and keeps work as navigation references.

### Budgets (GTX 1060 6 GB, 1080p, "high"; within the global budget in `rendering.md`)

| Item | Budget |
| --- | --- |
| Structure draw calls | ≤ 400 |
| Structure triangles | ≤ 1.2 M |
| Main-thread streaming work | ≤ 1.5 ms/frame average, no frame > 4 ms |
| Resident RAM / VRAM | ≤ 200 MB / ≤ 256 MB |
| Hitches | none > 50 ms (existing telemetry budget) |

## Runtime

- `StructureStreamer` (new node, sibling of `OsmDetail`) reads `structures/manifest.json`,
  keeps an L0/L1 ring of 2 km cells and an L2 ring of 8 km block cells, and always holds
  the theatre landmark list.
- Decode and `MultiMesh` buffer assembly run on a worker thread (same pattern as
  `TiledDetailTerrain`); the main thread only commits buffers within its budget.
- Cell origins are rebased with `RenderOrigin`/`WorldRoot` (ADR-0006); per-instance
  positions are float32 relative to the cell, so precision is millimetric.
- When a structures bundle exists, `OsmDetail` skips its building stage.

## Bundle format

```
<theatre>/structures/
  manifest.json          version, cell sizes, height-source hash, counts, bytes
  cells/c_<x>_<y>.bin    instance records + optional extruded meshes (zstd/zlib)
  blocks/b_<x>_<y>.bin   L2 merged prisms
  landmarks.json         theatre-wide placements (asset, transform, id)
```

Instance record (32 bytes, little-endian): `id u64` (OSM area id × 64 + outer ring × 8 +
part; part 7 = generated church tower), east/north `f32` (cell-relative),
base elevation `f32`, yaw `u16`, length/width `u16` (dm), eave height `u8` (0.5 m),
roof type `u8`, roof pitch `u8`, archetype `u8`, palette `u8`, flags `u8` (landmark,
procedural, destructible, extruded, multipart). Ground elevation is **not**
baked: the runtime terrain is a composite (continental base, regional layers, streamed
tiles, mountain patches, carved rivers), so the streamer samples `ITerrainSource.HeightAt`
at each footprint's corners during its budgeted commit — the same source `OsmDetail`
drapes onto. The elevation field holds the offline estimate for tools only.

## Gameplay hooks

- **Collision:** an engine-free obstacle query (cell → oriented boxes, landmark hulls)
  for crash detection on the authoritative server; deterministic doubles from the file,
  no Godot physics.
- **Destruction (later):** stable record IDs feed the delta journal of ADR-0003; a
  destroyed instance swaps to a ruin archetype.
- **Missions:** landmarks and bridges are addressable targets by ID.
