# World structures: settlements, infrastructure and landmarks

> **Status:** accepted design ([ADR-0011](../adr/0011-world-structures.md)); the first
> implementation slice is [spec 0009](../specs/0009-world-structures-normandy.md)
> (Normandy) and [spec 0010](../specs/0010-europe-structures.md) the Europe rollout.
> This page is the durable concept; the specs record progress; the
> [playbook](../structures-playbook.md) holds the step-by-step recipes.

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

Spec 0010 P9 adds a separate, opt-in placement pass after the era decisions.
It uses retained streets inside reviewed replacement districts or within
settlements where 1975 GHSL indicates substantially more built area than OSM
maps. The urban opt-in polygonizes the noded street graph into blocks and
fills their edges before adding rear plots toward a coverage target. Named
historic mixed-use sites can replace locally discarded commercial/retail
footprints without changing the era's mapped-building decisions. Whole parcels
still avoid retained fabric, protected sites, water and other incompatible
land use. Stable placement emits `FLAG_PROCEDURAL`
instances in the existing 2 km cell format, using the era roof and palette
tables. Placement budgets include existing geometry; the 8 km far product
continues to reflect mapped geometry only. See the
[playbook](../structures-playbook.md#opt-in-period-housing-fill-spec-0010-p9)
for configuration.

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

- **Roads and railways** (`tools/mapgen/network.py` → lines in the cell files): era
  rules in `era/<region>.toml` (no motorways or dual carriageways, trunk drawn as a
  route nationale, disused lines kept, trams dropped). Major roads and railways live in
  the 8 km blocks and draw to 21 km; minor roads live in the 2 km cells and draw to
  5 km. `StructureNetwork` drapes mitred ribbons; `network.gdshader` paints verges,
  ballast, sleepers and rails.
- **Bridges:** each `bridge=*` way becomes a deck between its abutment heights with a
  structure chosen from `bridge:structure`/`bridge:movable`, carried mode, length and
  valley depth — stone arch, masonry viaduct, girder, Pratt steel truss or bascule.
  Masonry piers reach the ground; arches get spandrel walls and soffits. The era filter
  runs on the **deck way's date**, so the reader copies `start_date`/`opening_date`
  from an intersecting `man_made=bridge` area or a `type=bridge` relation before
  classification (spec 0010 R03); `[bridges] drop_structures` names technologies with
  no 1944 precedent (cable-stayed, extradosed), and a deck inherits that structure
  from its area when OSM omits it. Suspension bridges are period and are dated, not
  dropped by structure.
- **Dams:** gravity or arch wall across the waterway from `man_made=dam|waterway=dam`,
  sized from the valley profile; reservoir surface from OSM water.

## Level of detail

Window and road surface detail fade by 3D camera distance; the LOD band cross-fade
compresses the vertical component (`length(dx, 0.35·dy, dz)` in `structure.gdshader` and
`network.gdshader`) so 1.5–5 km altitude flight does not pull the 4–6 km handover ring
directly underneath the aircraft while very high flight still hands off smoothly to L2.
Cell `visibility_range_end` carries +4.5 km of 3D headroom so Godot never culls a cell
before the shader finishes fading it out.

| Band | Range (initial) | Product | Draw cost | Shadows |
| --- | --- | --- | --- | --- |
| **L0** | 0–1.7 km | instanced roof-kit meshes with shader facades (windows, shutters, colombage); extruded complex meshes | ≈ cells × roof types | yes |
| **L1** | 1.7–6 km | the same instances; windows fade out by 1.6 km, shadows off | (shared with L0) | no |
| **L2** | 4–21 km | pre-merged block prisms per 8 km block cell + church towers | 1–2 per block cell | no |
| **L3** | 21 km+ | coarse landmark geometry only; towns are carried by the ortho | 1 mesh per visible landmark | no |

- **Cells:** 2 km instance cells (L0/L1) and 8 km block cells (L2) on the theatre grid;
  one `MultiMeshInstance3D` per cell × roof type (≈ 7 per cell) plus one baked mesh.
- **Transitions:** per-pixel dithered fade in `structure.gdshader` (instance uniform
  `fade`). At 4–6 km, the outgoing and incoming buildings use opposite sides of the same
  dither threshold, avoiding a shared set of holes; minor roads fade across 4–5.5 km.
  Each merged prism carries the archetype and variant of its dominant member buildings
  (area-weighted, `build_structures.py`), looked up through `PaletteColour` in
  `StructureStreamer.AddBakedMesh` so blocks keep the real wall and roof palette rather
  than one flat region row. The shader tunes flat tops and walls separately
  (`merged_roof_shade`, `merged_wall_shade`, `merged_wall_roof_mix`), and from elevated
  views blends a small view-angle internal-wall peek (`merged_roof_wall_mix`) with a
  camera-directed normal tilt (`merged_roof_view_tilt`, zero at nadir) so urban blocks
  match the sun-side, cross-lit and shade-side response of pitched roofs and courtyard
  facades. Blocks fade into the photo at 14–21 km.
  Node `visibility_range_end` only culls whole cells beyond the band. No transparent
  pass. `--lod-debug-structures` tints cells cyan, merged blocks magenta and other
  fading-in structure geometry amber.
- **Measuring the handover:** `tools/check_lod_continuity.py capture --reference`
  renders fixed poses three ways: normal, LOD-tinted (`--lod-pair`), and
  `--lod-reference`, where instanced buildings reach ~10 km.
  - **Low-level set (`--set low`, default):** Caen, Rouen, Paris, Bayeux at 450–1,500 m
    looking into the 4–6 km band. `band_dE` is the CIELAB difference between the merged
    band and the real buildings it stands in for, over the same pixels (December 2026:
    6.6 → 1.95; non-Paris subset after the high-altitude pass: 2.27 → 1.90). The per-row
    `dE` is kept for information only: near and merged pixels in one screen row are often
    different neighbourhoods.
  - **High-altitude set (`--set high`):** 11 poses at 1,500, 3,000 and 5,000 m AGL
    pitched down 35–48° over dense cities with rebuilt dominant-member palettes (London,
    Caen, Rouen, Amsterdam, Lille, Brussels). Pixels are binned in 500 m horizontal radial
    annuli around camera nadir (using the fixed 70° vertical FOV geometry), recording
    mean CIELAB L/a/b and Sobel luminance edge density per bin plus the reference-grounded
    ring metrics `ring_dE`, `ring_dL`, `ring_max_dE`, `ring_edge_ratio` and the
    difference-in-differences `ring_did_dE`. December 2026: mean `ring_dE` 5.30 → 1.89
    (London 3.42–4.81 → 0.72–0.96, Lille 4.54 → 1.38, Brussels 5 km 12.42 → 3.01 with
    `ring_dL` +0.01; before/after captures in `docs/media/structures/lod-high/`).
  Re-run both sets after changing the structure shader, palettes, streamer fade or block
  merging.
- **Landmarks** use near/coarse procedural meshes or three authored mesh LODs.
  The far mesh survives to 40 km; atmosphere and projection still govern readability.

### Budgets (GTX 1060 6 GB, 1080p, "high"; within the global budget in `rendering.md`)

| Item | Budget |
| --- | --- |
| Structure draw calls | ≤ 400 |
| Structure triangles | ≤ 1.2 M |
| Main-thread streaming work | ≤ 1.5 ms/frame average, no frame > 4 ms (runtime GC pause excluded) |
| Resident RAM / VRAM | ≤ 200 MB / ≤ 256 MB |
| Hitches | none > 50 ms (existing telemetry budget) |

## Runtime

- `StructureStreamer` (new node, sibling of `OsmDetail`) reads `structures/manifest.json`,
  keeps an L0/L1 ring of 2 km cells and an L2 ring of 8 km block cells, and always holds
  the theatre landmark list.
- Decode and `MultiMesh` buffer assembly run on a worker thread (same pattern as
  `TiledDetailTerrain`); the main thread only commits buffers within its budget.
- Baked and network geometry is one raw surface per cell and category, capped at
  48,000 vertices, allocated once and patched in ≤ 9,600-vertex region updates; the
  AABB scan is a separate step and the instance stays hidden until the surface is
  complete. The frame cost is bounded without one draw node per upload chunk, and the
  cap keeps the `MeshAddSurface` zero-buffer copy below ~0.9 ms per step.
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

The v2 decoder lives engine-free in
`src/IronSkies.FlightModel/World/StructureCell.cs` and is shared by the game streamer
and the obstacle field; `tools/mapgen/structures_common.py` is the reference codec.

Cell header (32 bytes): magic `ISST`, version 2, flags, cell x/y, record, mesh and
line counts. Line: kind `u8`, flags `u8` (bridge, disused, movable), bridge type `u8`,
width `f32`, point count `u16`, then cell-relative east/north `f32` pairs.

Instance record (32 bytes, little-endian): `id u64` (OSM area id × 64 + outer ring × 8 +
part; part 7 = generated church tower), east/north `f32` (cell-relative),
base elevation `f32`, yaw `u16`, length/width `u16` (dm), eave height `u8` (0.5 m),
roof type `u8`, roof pitch `u8`, archetype `u8`, palette `u8`, flags `u8` (landmark,
procedural, destructible, extruded, multipart). Ground elevation is **not**
baked: the runtime terrain is a composite (continental base, regional layers, streamed
tiles, mountain patches, carved rivers), so the streamer samples `ITerrainSource.HeightAt`
at each footprint's corners during its budgeted commit — the same source `OsmDetail`
drapes onto. The elevation field holds the offline estimate for tools only.

## Landmarks (design for spec 0009 step 13)

Landmarks are the few named structures that must read as themselves from the air
(castles, abbeys, cathedrals, châteaux, lighthouses, works, movable and arch bridges,
dams). They default to a **data-described parametric kit**, like the roof kit, so a
new placement usually only needs a TOML entry. Exceptional buildings can override
the render mesh with an authored GLB without changing the procedural fallback or
collision recipe.

**Input** — `theatres/<id>/landmarks.toml`:

```toml
[[landmark]]
id = "caen-castle"                 # stable slug, unique per region; becomes the ID key
name = "Château de Caen"
kind = "castle"                    # assembly recipe, see table below
# model = "caen-castle"            # optional GLB id; kind remains the fallback
# model_heading_deg = 90          # required direction hint for authored +X
source = "osm"                     # "osm": footprint from an OSM node/way/relation
osm = "way/24019543"               #   (verify the id in the PBF; never guess)
# osm = "node/123456789"           # a point: heading_deg/length_m/width_m required
# osm = "way/123456789"            # a linear way: width_m required, ring = buffer
# source = "manual"                # for structures absent from modern OSM:
# lat = 50.5794
# lon = 7.2444
# heading_deg = 112.0              # long axis, clockwise from north
# length_m = 325.0
# width_m = 9.0
height_m = 18.0                    # wall height; the nave ridge for abbey/church
# Optional per-landmark tower overrides (spec 0009 step 13e), metres above the
# landmark's ground. Absent = the recipe's derived value.
# west_towers_m = 46.0             # west-façade tower apex incl. spire; 0 = none
# west_spire = true                # false = flat top with a 1.5 m parapet
# west_tower_side = "both"         # "south"/"north" keeps one of a twin front
# crossing_m = 151.0               # crossing-tower apex; absent or 0 = none
# crossing_spire = true            # false = flat-topped lantern, no spire
# crossing_dome = false            # true = drum + dome + lantern to crossing_m
style = "medieval"                 # kit style variant for the kind
replace_generic = true             # suppress generic records inside the footprint
```

**Footprints** — a closed way/relation is the polygon; a node is an explicit
`heading_deg`/`length_m`/`width_m` rectangle centred on the node; a linear way (a bridge
deck, a dam crest) is buffered by `width_m / 2` with flat caps. Resolution fails loudly
when an object is not found in the pinned PBF.

**Kinds and recipes** (each a function in a C# `LandmarkKit`, mirroring `StructureKit`):

| kind | Assembly from footprint + params |
| --- | --- |
| `castle` | curtain wall along the outline (thickness 2.5 m, crenellated top band), round towers at outline vertices with turn > 35°, a square keep at the footprint centroid (1.8 × wall height, ≈18 % of the shorter OBB side). Optional `keep_m` sets the keep apex independently of `height_m` (the curtain wall), so the Tower of London is a 27 m White Tower over 12 m walls (spec 0010 R04) |
| `chateau` | corps de logis on the main OBB (mansard or steep hip), corner pavilions with pyramid roofs, optional wings from the OBB decomposition |
| `abbey`, `cathedral` | nave on the long axis with its ridge at `height_m`, buttresses every 6.5 m, transept at 2/3 length if the OBB width allows, west-front twin towers on the façade corners (square shaft to 2.1 × `height_m`, octagonal spire to 3.3 ×; 2.6/3.9 for `gothic`), half-octagon apse at the east end. `west_towers_m` replaces the derived apex with the same shaft proportion (0 removes the towers); `west_spire = false` makes them flat-topped with a 1.5 m parapet; `west_tower_side = "south"`/`"north"` builds one tower and leaves the façade (spec 0010 R03). `crossing_m` adds a square crossing tower at 60 % of the length (side ≈ 0.9 × nave width, shaft to 55 % of the apex) with an octagonal spire, or a flat-topped lantern when `crossing_spire = false`; `crossing_dome = true` replaces it with a cylindrical drum (diameter = nave width, height ≈ 40 % of `crossing_m`), an ogival 16-segment/5-ring dome and a lantern to `crossing_m` |
| `church` | nave + single west tower with spire (better than the generic record for named churches); `west_towers_m` sets the tower apex (0 removes it), `west_spire = false` makes it flat-topped with a 1.5 m parapet (spec 0010 R03) |
| `lighthouse` | tapered round tower (16 sides near, 8 coarse), white with one dark band, gallery ring at 90 % of the focal height and a dark lantern with a dome cap; `height_m` is the focal height |
| `works` | seeded grid of separate plots on the OBB (≤220 × 60 m, 25–40 m yards, 35–50 % building coverage): 14–20 m rolling-mill sheds (sawtooth/pitched), 8–10 m pitched stores, a 20 m flat-roof brick power house and a 120 × 15 m coke battery with a row of short stacks. `style = "steelworks"` keeps a two-by-two empty yard with 2–3 35–40 m blast furnaces (top platform and slanted charging bridge), 1–2 30 m gas holders and exactly two 50–60 m brick chimneys. Walls 120 m or longer use pilaster bands instead of a window grid; the coarse LOD is the same layout with plain boxes and 8-sided vertical elements. `style = "power_station"` builds one great brick hall on the OBB instead of the plot grid; a non-`steelworks` layout with `chimney_m` (and `chimneys`) adds the tall brick stacks (Battersea Power Station's two 1944 103 m chimneys, spec 0010 R04) |
| `bridge_bascule` | deck at the abutment heights (road surface drawn with the network shader), parapet railings, lowered leaf girders, a raised 6–8 m counterweight frame at the west bank with an operator cabin, and masonry piers; suppresses the generic bridge line of the referenced linear way. `style = "tower_bridge"` replaces the frame with two masonry towers at `height_m` and high-level walkways (Tower Bridge, spec 0010 R04); a closed `man_made=bridge` area may be referenced, in which case every bridge way whose midpoint lies inside its ring is suppressed |
| `bridge_arch` | steel arch bridge (spec 0010 R07 follow-up): deck at the generic bridge deck height (road surface drawn with the network shader), two arch ribs at ±(half deck width − 0.55 m), masonry abutments. `style = "through"` (default): the ribs spring from the deck at each span end and rise `height_m` above it, with three hangers per span and side down to the deck and crown/quarter portal bracing. `style = "deck"`: the ribs spring `height_m` below the deck (clamped to the valley floor) over the middle 36 % of the footprint and carry the deck at the crown, with spandrel columns (Müngsten's main arch). `spans` (default 1) divides the arch into equal spans; `towers_m` adds a pair of masonry bridgehead towers at each end, `towers_m` above the deck (Remagen's 2 × 2 towers). A linear deck way's generic bridge line is suppressed; a closed `man_made=bridge` area suppresses every bridge way whose midpoint is inside its ring. Near LOD is under 600 triangles, far LOD under 120. `LandmarkObstacles` emits one box per deck piece, one per rib segment on the same arch curve, one per tower and the abutments; the space between the ribs stays open |
| `dam` | wall across the valley along the crest footprint/way in ≤8 m segments; each base is the lowest ground under the segment minus 1.5 m and the crest is level, `height_m` above the lowest ground along the whole axis (segments whose ground has reached the crest are skipped, so the wall ends in the hillside). `style = "gravity"` (default): trapezoid, crest width from the footprint's short OBB side (the buffered `width_m` for a straight crest way; min 4 m), upstream face vertical, downstream batter 0.75 : 1. `style = "arch"`: constant-thickness wall bowed upstream on a circular arc through the two abutment ends (rise 15 % of the chord, thickness = crest + 0.12 × local height). Upstream is the side named by optional `upstream_deg` (compass bearing the reservoir lies in) or, when absent, the side whose ground 60 m away is lower. Near LOD adds a crest road and parapets, a spillway notch (12 % of the crest length, 1.5 m deep) with a stepped chute and a valve house; far LOD is the wall prisms plus the crest towers. Optional `towers` (default 0) adds that many evenly spaced masonry crest towers at `towers_m` above the crest (default 8 m; the Möhne's two towers, spec 0010 R07 follow-up). `LandmarkObstacles` emits one conservative box per wall segment to the crest, one per crest tower (`spec 0009 step 14`) |
| `tower` | minimal lattice tower for the 1944 Eiffel Tower (spec 0010 R03), scaled by `height_m / 330`: the real 125 m base between the leg outer corners, first platform at 57 m (≈70 m side), second at 116 m (≈40 m), legs merging into one shaft just above it, third at 276 m (≈17 m), structure top at 300 m and the antenna mast to `height_m`. The four legs are tapered square members (≈15 m at the base to ≈8 m at the second platform) following an exponential plan curve in six segments; each face has a thin decorative arch below the first platform. Shaft (four tapered stages), lantern and mast close the silhouette. No cross-bracing: it is a silhouette. Far LOD cuts the legs to three segments and leaves the arches out. `LandmarkObstacles` follows the same curve, one box per leg stage and shaft slice, and leaves the space between the legs open |
| `belfry` | free-standing civic belfry (spec 0010 R05 follow-up): a square masonry shaft whose eave is `shaft_m` (default 0.7 × `height_m`), a slightly set-back belfry stage with a dark opening band, and a crown to `height_m`: octagonal `spire` (default), `pyramid`, flat `parapet` or a small baroque domed `lantern`. `width_m` is the shaft side (6–20 m; default the footprint's shorter OBB side). It is deliberately small: ≈25–50 near triangles for the spire/pyramid/flat crowns and ≈120 for the lantern; the far LOD keeps every crown under 80 triangles. A town-hall belfry can use its own tower footprint or a manual box; the hall stays a generic footprint unless the belfry's `replace_generic` footprint encloses it. The obstacle is one square prism to `height_m` |
| `pen` | U-boat pen / concrete shelter (spec 0010 R08 follow-up): a flat-roofed concrete block on the closed footprint to `height_m`, a thicker stepped roof band `roof_m` above the wall top (default 0.2 × `height_m`, the burster layers) and `bays` dark openings evenly spaced on the water side. `water_deg` names that side (compass bearing); without it the recipe picks the footprint edge whose ground 60 m out is lowest (nearest water). The walls use the `industrial` palette row (grey concrete). Near LOD is the block, two roof bands and one quad per bay (< 300 triangles); far LOD uses the OBB block and one roof mass (< 100). The obstacle is one box to `height_m` |

**Tower and crossing overrides** (spec 0009 step 13e, spec 0010 R03) — the
`abbey`, `cathedral` and `church` recipes accept optional, per-landmark fields, all
metres above the landmark's ground like `height_m`:

- `west_towers_m` — apex of the west-façade tower(s) including the spire. `0` removes
  them; an absent key keeps the recipe's derived apex (so old bundles are unchanged).
- `west_spire` — boolean, default `true`. `false` gives flat-topped west towers: the
  body rises to the apex minus a 1.5 m parapet band (no crenellation, no pinnacles).
  Notre-Dame and the 1944 Saint-Denis south tower use this.
- `west_tower_side` — `"both"` (default), `"south"` or `"north"`; twin-front kinds
  (`abbey`, `cathedral`) only. The other tower is omitted and the façade stays. A
  south tower is the façade corner with the lower world-north coordinate. Saint-Denis
  had only its south tower in 1944 (the north one was dismantled in 1846).
- `crossing_m` — apex of a crossing tower at ~60 % of the length from the west end.
  Absent or `0` means no crossing tower. Only valid on the three tower kinds.
- `crossing_spire` — boolean, default `true`: an octagonal spire on the crossing tower;
  `false` gives a flat-topped lantern (Saint-Ouen).
- `crossing_dome` — boolean, default `false`; the three tower kinds only. It replaces
  the crossing tower with a cylindrical drum on the crossing roof (diameter = nave
  width, height ≈ 40 % of `crossing_m`), an ogival dome (16 segments and 5 rings near,
  8/4 far) and a lantern to `crossing_m`; it needs a non-zero `crossing_m`. A
  `romanesque`/`byzantine` style paints the dome as stone (white); other styles use
  the palette roof (lead/grey), because one landmark mesh has one vertex colour. The
  obstacle is the drum's cylinder bound (a box) to the lantern apex.

The validator rejects negative values, a non-zero apex that does not exceed
`height_m`, `crossing_dome` without a non-zero `crossing_m`, `west_tower_side` on any
kind but `abbey`/`cathedral`, and all of these fields on any other kind.
`landmarks.json` emits each key only when it is present in the TOML, so a landmark
without them has byte-identical output.

Two further optional apices follow the same rules (spec 0010 R04): `keep_m` on
`castle` and `chimney_m` on `works` (with `chimneys`). Each must exceed `height_m`,
is rejected on any other kind, and is emitted only when present.

The `belfry` kind (spec 0010 R05 follow-up) adds `shaft_m`, `width_m` and `top`
(`"spire"`, `"pyramid"`, `"flat"` or `"lantern"`), valid only on that kind.
`shaft_m` is the top of the masonry below the crown and must lie between 0 and
`height_m`; `width_m` is the square shaft side and is also accepted on a closed
OSM footprint (where every other kind rejects it as a linear-way field). Absent
keys keep the recipe's derived values, so old `landmarks.json` files are unchanged.

The `bridge_arch` kind (spec 0010 R07 follow-up) adds `spans` (a whole number
≥ 1, default 1) and `towers_m` (masonry bridgehead tower height above the deck),
and limits `style` to `"through"` (or absent) and `"deck"`. `height_m` is the
arch apex above the deck for a through arch and the deck height above the arch
springing for a deck arch. `towers_m` is also accepted on a `dam`, where it is
the crest tower height above the crest and needs `towers` > 0; `towers` itself
(default 0, a whole number) is valid only on a dam. Both keys are emitted only
when present, so a landmark without them keeps its bytes.

The `pen` kind (spec 0010 R08 follow-up) adds `roof_m` (the stepped roof-band
thickness above the wall top, default 0.2 × `height_m`, and must be below
`height_m`), `bays` (a non-negative whole number of dark openings on the water
side, default 0) and `water_deg` (the compass bearing that side faces, 0–360;
absent = the footprint edge whose ground 60 m out is lowest). All three are
valid only on `pen` and are emitted only when present, so old `landmarks.json`
files are unchanged.

**Authored render overrides** (spec 0010 R03) — `model` is a slug under
`res://assets/landmarks/`; `model_heading_deg` selects the direction of local +X
from the four edges of the footprint's minimum-area rectangle (grid compass).
The bundle adds an optional `model` object with the `id`, fitted `heading_deg`,
`size_m` along both axes and `offset_m` east/north from the ring centroid.
Absent `model` leaves landmarks and procedural tile keys unchanged. This render
override is not supported on arch bridges or dams. A pen may opt into it: with
`model` the authored concrete shell replaces the `pen` recipe, and a pen
without `model` keeps the recipe and its bundle bytes exactly (spec 0010 R33
round 2, the Bordeaux U-boat base).

The GLB contains three root mesh children `LOD0`/`LOD1`/`LOD2` and optionally an
empty named `Grade` at the main ground contact (for example the west entrance).
The transform maps its unit horizontal plan to the fitted rectangle and keeps
authored heights in metres. The runtime samples terrain at the transformed
`Grade` point, or at the plan origin when absent. Rigid meshes need footings
deep enough to cover the footprint's terrain relief. Imported PBR meshes switch at
1 and 3 km and stop at 40 km (50 m hysteresis); only the first two LODs can cast
shadows, within the existing 3 km shadow range. Authored landmarks can first
load out to 42 km, including on a distant spawn. Missing or invalid assets use
the original `kind` and log a warning. Collision and suppression keep using the
procedural data; the fitted mesh does not become a collision mesh.

Selected `LOD2` meshes are authored for the skyline rather than the near
construction: solid tapered profiles replace sub-pixel lattice or tracery, and
the spaces between the main members stay open. The streamer uses active
perspective FOV and viewport size to estimate metres per pixel. It ramps from
3.5 to 7.5 km into bounded plan widening (targeting 1.25 pixels for the model's
characteristic member width) and height emphasis (targeting a 4.5-pixel overall
rise). The cap limits silhouette distortion; it is not a guarantee for every
spire tip or angle. `LOD0`/`LOD1`, fit, depth testing, weather fog and the authored
visibility ranges stay unchanged. These are world meshes, not overlays; relief
or foreground buildings can still hide them.

An authored override alone is merge-only data. If a new or enlarged footprint
replaces generic buildings, the cell and block products must also be rebuilt.
Paris uses this for the Arc de Triomphe, Invalides, Panthéon and Palais Garnier;
leaving the old generic geometry would close the Arc's vault and conceal façades.
At Invalides the generic campus centroid falls outside its own concave outline.
The deployment uses a manual suppression box on the surveyed OSM axis; the
mesh is normalized to that box without changing its surveyed world-space plan.

**Authored precincts** (spec 0010) are optional per-model polygons in
`game/assets/landmarks/precincts.tres`, in the normalized Blender plan (+X, +Y).
They follow the same fitted size, heading and offset as the model, and are indexed
once on the absolute 512 m grid. Structure cells and simplified blocks skip a
generic instance if its OBB centre or outer footprint centroid is inside. Roads,
rails, procedural landmarks and render LODs are not filtered. Forest near meshes
and mid billboards apply the same point test to the final jittered tree positions;
the distant terrain canopy mask is unchanged. The legacy OSM building path is
disabled whenever structure bundles supply buildings. An absent polygon changes
neither the input bytes nor the emitted instance data for an otherwise unchanged
tile; the map generator does not read this resource.

The client and headless server use the same resource, ordered bundle placements,
polygon transform and centre tests for `StructureObstacleField`. Precincts remove
only the matching cell building boxes; procedural landmark hulls, bridges and the
existing airfield clear zone are unchanged. Forest instances are not obstacle
solids. An absent polygon leaves both rendering and collisions unchanged.

The same resource's `Silhouettes` dictionary independently opts an authored
`LOD2` into viewport-aware scaling. Each entry is `Vector2(feature width in
metres, maximum scale)`: use the width of the identifying tower, shaft or dome,
not the footprint. A missing entry leaves the far mesh at its normal scale.

**Pipeline** — the builder resolves each landmark's footprint (or manual box), writes
`structures/landmarks.json` (id, kind, style, params, footprint ring in local metres,
owner cell), sets `FLAG_LANDMARK` and drops generic records whose centroid falls inside
a `replace_generic` footprint. IDs: `0xF000_0000_0000_0000 | crc32(region id + slug)`,
so landmark IDs never collide with OSM-derived IDs and stay stable when OSM changes.
A linear way referenced by a `bridge_bascule` or `bridge_arch` landmark is also removed
from the network product (no generic deck or frame) and its OSM way id is recorded in the
manifest as `counts.network.landmark_bridges`; a closed bridge area named by either kind
suppresses every bridge way whose midpoint lies inside it.

**Runtime** — `StructureStreamer` loads `landmarks.json` for the whole region at start
(tens of entries), builds each landmark mesh once on first approach (budgeted like a
cell job) and keeps it resident; procedural landmark meshes use `structure.gdshader` (baked mode)
and draw to 40 km with a reduced far LOD (the same recipe at coarse settings: no
crenellation, no buttresses, 8-sided towers) instead of octahedral impostors. Impostors
stay a later optimisation if the far LOD costs more than 50 draws.

**Procedural grounding** — the kit builds against the composited terrain, not on one base:
the node origin is the lowest footprint point minus 1.5 m, and `LandmarkKit` receives a
`GroundHeight` sampler in that local frame. Curtain walls are emitted in ≤10 m pieces
whose base sits 1.5 m under the local ground and whose walkway is `height_m` above it,
with the crenellation on the local top and a riser quad closing each step — so the
Caen castle's wall follows the promontory instead of one wall standing in the air and
the next under the grass. Towers and keeps take the ground range under their own
footprint (base 1 m under its lowest point, top above its highest); churches, abbeys and
châteaux base on the lowest footprint point and measure `height_m` from the highest.
The build log prints per-part triangle counts and the mesh height range so a recipe
that silently loses a part is visible in the console.

## Gameplay hooks

- **Collision:** `src/IronSkies.FlightModel/World/` holds the shared v2 decoder
  (`StructureCell`), `StructureObstacles` (cell → oriented boxes and landmark hulls)
  and `StructureObstacleField` (bundle discovery, lazy cell LRU). The query is
  deterministic doubles from the file, with no Godot physics; `AircraftSimulator`
  sweeps nose/tail/wingtips/gear points each tick and treats a hit as destroyed.
  `Main` and the server build the field from the installed bundles. See "Obstacle
  query" below.
- **Destruction (spec 0022, [ADR-0016](../adr/0016-destructible-buildings-sync.md)):**
  - **Engine-free state & damage resolution (`src/IronSkies.FlightModel/`):** `StructureIdentity`
    normalises whole-building canonical IDs (`id & ~7`, church towers `| 7`, procedural fill
    bit-63 intact, landmarks `0xF000...`). `WorldDestructionState` stores sparse per-2 km-cell
    1-byte `BuildingDamageFlags` (`DamageStage` `Intact`/`Light`/`Gutted`/`Rubble`, `FireState`,
    breach quadrant) with monotonic revisions, a 64-entry delta ring, deterministic integer-tick
    fire burn-down (`StepFire`), and a `1,024`/cell cap (`65,536` global) backed by a 32-byte
    `16 × 16` `RazedSectorMask` (125 m sub-sectors); named landmarks live in an uncapped table.
    `StructureDamageResolver` (`IStructureImpactHandler`) hooks into `StoreSystem` for bombs
    and rockets only (OBB blast falloff and direct roof/wall hits; `WeaponSystem` guns never
    damage buildings; bridges and dams are tagged `DeferredBridgeOrDam` and skipped until
    Phase 7). `StructureObstacleField.DamageReader` lowers swept collision bounds to eave×0.85
    (`Gutted`), `RubbleHeightM` (`Rubble`, ~2.0–2.5 m), and clears `UpperPart` spires/masts.
  - **Single-player & multiplayer hookup:** `Main.cs` wires `_sessionDestructionState`,
    `_sessionDamageResolver` (wrapping `StructureObstacleField` with `FrameProjectedObstacleField`
    + `GlobeEcefObstacleMapper` in `--globe` mode), `_structures.SetDestructionState(...)`, and
    `_structureDamageFx` for both flat and `--globe` sorties (zero allocations in `Step`).
    Multiplayer uses `DestructionNetProtocol` (types `18..24`, Channel 2, `<= 1,100 B`/packet)
    and `DestructionInterestScheduler` (`4 KB/s` nominal, `8 KB/s` burst, `<= 32 KB/s/client`
    total); see [`docs/multiplayer.md`](../multiplayer.md#destructible-buildings-sync-spec-0022-adr-0016).
  - **L0/L1, L2, landmarks & FX (`game/scripts/World/`):** `StructureKit.BuildDamagedAll()`
    provides `GuttedShell`, `RubbleMound`, and `RuinedTower`; `structure.gdshader` applies
    `INSTANCE_CUSTOM.y`/`UV2.y` soot scorching and broken windows. `StructureCellDamageIndex`
    and `StructureStreamer` mutate L0/L1 instances, extruded slices, and lazy `DamageOverlay`
    MultiMeshes inside the 1.5 ms frame budget. `StructureBlockDamageMask` rasterises lazy
    `256 × 256 R8` L2 block masks and hides destroyed L2 church towers; `LandmarkKit` renders
    `Light`/`Gutted`/`Rubble` states (plus optional `<id>_ruin.glb` overrides).
    `StructureDamageFx` + `StructureDamageFxPlanner` coalesce burning/smouldering ruins into
    `<= 24` emitters per 2 km cell across two pooled `MultiMeshInstance3D` draw calls.
  - **Verification:** `godot --headless --path game scenes/Main.tscn -- --destruction-test`
    (also `tools/run_gates.sh --only destruction`) and `./tools/net_destruction_test.sh 7805`.
- **Missions:** landmarks and bridges are addressable targets by ID.

### Obstacle query (spec 0009 step 15)

- **Model.** One oriented box per record part: centre, yaw, half length/width, base
  (lowest sampled ground − 0.4 m) and top (`highest ground + eave + RoofHeight`, so
  the ridge/apex, not the eave). Extruded footprints use the minimum-area rectangle
  of their 2D hull × flat height. Bridge lines follow `StructureNetwork`'s 8 m
  densification, abutment lift and hump, one box per deck segment with at least
  1.5 m thickness, plus the piers the renderer actually draws. Landmarks mirror
  `LandmarkKit`'s recipes: curtain-wall pieces, keep and round towers, château logis
  and pavilions, church nave/transept/apse to the ridge, west and crossing towers as
  a shaft box plus a tapered stack of spire boxes to the exact apex, lighthouse,
  belfry square prism, works plot grid/furnaces/gas holders/chimneys, and the bascule
  deck/frame/cabin/piers. Boxes may over-cover slightly; a visible spire is never under-covered.
- **Query.** `IObstacleField.Intersects(Vec3)` and `SegmentHits(Vec3, Vec3, out t)`
  (slab test in the box frame, so a 150 m/s aircraft cannot tunnel a 1 m spire in
  one tick). `ObstacleIndex` is a uniform grid per 2 km cell; the field's landmark
  index uses a coarser grid. After load the queries allocate nothing.
  `NoObstacles` is the default (tests, training, theatres without bundles).
- **Loading.** `StructureObstacleField.Discover` reads every
  `<terrain>/<id>/structures/manifest.json`, validates v2, orders regions by their
  registry lists and groups cells by key; every region that lists a key contributes
  its disjoint objects (spec 0010 P7 follow-up: ownership is per object, so a border
  cell can have several writers). Cells decode lazily into a 48-cell LRU;
  `landmarks.json` hulls load once per region and are deduplicated by key.
  `--no-structures` disables the field. The game and server log one line with the
  regions and the lazily indexed cell count.
- **Crash.** A hit sets `AircraftSimulator.Crashed`, health 0 and zero velocity and
  rotation at the impact point — the same destroyed state the down/respawn paths
  already consume (the simulation had no separate terrain-impact crash path).
  The airfield clear zone is excluded from the field so runway contact is unchanged.
- **Limits (P11 scales).** L2 block prisms and truss members above a deck are not
  obstacles. A lazy cell load happens inside the first query that needs it (the game
  and server prewarm a 3 km ring each frame to keep ticks I/O-free). Discovery uses
  the filesystem, so bundles inside an exported PCK need a pack-aware path later.
