# Terrain, maps and persistence

> **Status:** [specs/0001-continental-terrain.md](../specs/0001-continental-terrain.md) is complete — full continental 120 m/30 m imagery, async tile I/O, floating origin, streamed OSM vector detail, packaging and telemetry. This page describes the implemented system.

The default path below remains planar. The opt-in
[spec 0021](../specs/0021-round-earth-world.md) globe path keeps the region
bundles and projects continuous geometry from source-grid metres
and height through WGS84 to ECEF. Meshes store float offsets from double-precision
anchors. Rebases rotate and translate the anchors without rebuilding geometry.
Source-grid texture coordinates remain separate from positions.

Every globe near-chunk edge uses the same 25 m height and normal samples.
Coarse edge quads connect those samples to their own interior, independently
of the neighbour's current LOD. Polar land and sea share one inverse projection
per horizontal sample and reuse the same grid coordinates across rings. The
near/far boundary is still an overlap with a lowered far inner edge and skirt,
not a welded seam. The sea shader fades toward the sky at the nearer of the
geometric sea tangent and the weather-limited mesh edge.

Water tiles, fallback river ribbons, OSM meshes and structure network/block
meshes project at build time. Forest instances use the local tangent at each
tree origin; canopy shading samples the reprojected terrain. Individual
landmarks, airfield props and 2 km building cells can still use similarities.
Exact reprojection preserves matching input samples; it does not repair a
missing or mismatched edge already in source geometry.

### Globe raster pages

With the optional `europe-geodetic-1944` catalog installed, `--globe` loads no
planar continental height sheets, mountain patches or planar base orthophoto.
The default catalog spans **32–64° N, 14° W–42° E**: the target European
rectangle plus a halo including part of coastal North Africa. It does not
provide worldwide DEM coverage. Outside its footprint unmapped terrain is
sea-level fallback (a submerged render floor); the pinned EGM2008 crop and
extended zone-30 projection have finite domains. Without the pack the globe
logs and uses the legacy prototype path; flat always keeps the legacy stack.

Pages are indexed by their integer WGS84 southwest corner. Each GLO-90
degree has 1,200 intervals at the finest level, with 300- and 75-interval
subsets for the far rings. The longitude pitch shrinks with latitude; that
oversamples some high-latitude input horizontally, but makes tile lookup and
seam ownership uniform across the theatre without any polar transitions.
East and south border posts are copied from their owning neighbour before
decimation, so every level shares exact edges and every coarse post is also
a fine post. Heights are EGM2008 orthometric metres; only the datum adapter
adds undulation. The checked-in Normandy GLO-30 runway inlay remains exact
at the airfield. An installed 30 m UTM catalog is a fine-only adapter and
feathers into GLO-90 at the old square and where its catalog has no neighbour.
This keeps the existing fine area without a second 30 m build.

The existing exact-projected near/far geometry is retained. The far mesh
smoothly blends to the coarser levels outside the overlap with the near mesh.
An independent synchronous, bounded DEM cache backs phase 2 ECEF contact;
render LOD, background prefetch and ortho uploads cannot change that surface.
The globe multiplayer protocol is not part of this phase.

Sentinel-2 `S2MSI_L3__MCQ` `2024/Q3` RGB uses the same one-degree
partition at 900 and 225 pixels/degree. The builder reads MGRS assets with
a fixed source sampling phase, warps them onto a common pixel-centre grid
and uses alpha for absent observations. The runtime stitches adjacent pixels
before generating mipmaps, rather than filtering across independently
clamped textures. Near and wide atlases blend at their outside edges; a
neutral material remains where no imagery was observed. Geographic UVs are
separate from the projected coordinates still used by vector layers and
canopy. One background worker prepares a replacement atlas and prefetches DEM;
the main thread updates the two fixed-size textures and synchronous misses
still resolve the exact requested page.

Build and verify in local scratch (bundle name is also recognized under
`user://terrain/`, so the data need not be added to export PCKs):

```bash
scratch="$HOME/.cache/iron-skies/globe-p3"
bundle="$scratch/europe-geodetic-1944"
python3 tools/build_globe_terrain.py --scratch "$scratch" --output "$bundle"
python3 tools/check_globe_terrain.py "$bundle"
ln -s "$bundle" game/assets/terrain/europe-geodetic-1944
```

New eastern regions can retain the exact extended zone-30 CRS and existing
origin. Use `tools/mapgen/structures_common.py`'s `projected_region_bounds`
to convert a geographic rectangle to outward-snapped `bounds_m`, and set
`[region] height_source = "geodetic"` in the new `structures.toml` to use the
same GLO-90 catalog for offline building/bridge elevations. No existing region
needs new coordinates. Treat projected metres as grid coordinates, not true
distances. Continuous networks and water edges use pointwise reprojection;
local ratios and convergence are needed for disconnected scenery.

### Globe navigation

`GlobeNavigation` resolves legacy EPSG:32630 theatre offsets to WGS84 latitude,
longitude and orthometric MSL height. Terrain and rendering still consume the
offsets; navigation does not subtract grid coordinates. `--spawn-lat` and
`--spawn-lon` accept paired decimal degrees within the loaded EPSG:32630
theatre. They are mutually exclusive with `--spawn-east`/`--spawn-north`.
`--altitude` is the air-start altitude in metres MSL. With a geodetic spawn,
`--heading` is true; with legacy coordinates, it retains its grid meaning.

`GlobeGeodesic` solves WGS84 inverse/direct navigation with
[Karney's auxiliary sphere](https://doi.org/10.1007/s00190-012-0578-z) and
deterministic quadrature. It returns distance and clockwise true
azimuths (both forward bearings, not a reciprocal). The inverse brackets the
canonical shortest branch; unlike an unguarded Vincenty iteration, it resolves
near-antipodal legs. No new dataset or native library is needed.

The globe HUD and cockpit direction/compass cards display **true north**.
The cards derive their heading from orientation and do not simulate a magnetic
instrument, so no declination is applied. Press `M` for the globe navigation
plot. The plot is centred on the player, with geodesic bearing and distance to
the home airfield and, in the Milan transit, to the destination. It is a route
plot, not a terrain raster. The default flat UI is unchanged.

## 1. Principles

1. **The map is data, not a scene.** Nothing about a theatre lives in a Godot `.tscn`.
2. **Reproducible.** A theatre bundle can be rebuilt from pinned sources and a seed.
3. **Persistent.** Edits and battle damage survive restarts, with a journal that can be
   replayed and compacted.
4. **Streamed.** Mesh memory is bounded; the player can cross the 4,000 km Europe base
   without a loading screen. Source data is still resident for one theatre; tiled source
   streaming is the next step.

## 2. Theatre bundle

```
theatres/normandy-1944/theatre.toml    definition: bounds, CRS, sources, seed

game/assets/terrain/normandy-1944/     built bundle (shipped with the demo)
  meta.json                            size, spacing, CRS, height range, scene IDs
  heightmap.r16                        16-bit little-endian, row 0 = south
  ortho.jpg / ortho.jpg.bin            Sentinel-2 true colour (raw JPEG buffer for export)
  landcover.png / landcover.png.bin    RGBA masks (raw PNG buffer for export)
  osm.json                             roads + hedges around the spawn (local metres)
  LICENSE-DATA.txt                     generated attribution
```

The M0 sample is committed (≈5 MiB) so the demo runs from a clone. Larger theatres are
release artifacts, not Git content. Clients can rebuild any bundle with `tools/mapgen`.

The runtime reads `heightmap.r16`, `ortho.jpg` and `landcover.png` as **plain files**
(not imported Godot resources). Export presets must therefore include
`assets/terrain/**` explicitly when we add Linux/Windows exports.

## 3. Source data

| Layer | Source | Resolution | Licence |
| --- | --- | --- | --- |
| Elevation | Copernicus DEM GLO-30 (fallback SRTM 1″; USGS 3DEP for CONUS) | 30 m | free, attribution |
| Landcover | Sentinel-2 L2A indices + OSM landuse | 10 m | free, attribution / ODbL |
| Colour | Sentinel-2 true colour; NAIP (US) | 10 m / 0.6 m | free / public domain |
| Roads, water, settlements | OpenStreetMap extract | vector | ODbL 1.0 |
| Buildings | OSM footprints, extruded procedurally | vector | ODbL 1.0 |
| Local detail | hand-authored + CC0 textures | 0.25–1 m | CC0 |

OSM-derived bundles are Derivative Databases under ODbL: they stay open and carry
attribution. This is compatible with Iron Skies being fully open source, and is
recorded automatically in `LICENSE-DATA.txt`.

## 4. Offline pipeline (`tools/mapgen`)

```
fetch → clip/reproject → heightmap LOD pyramid → derivatives (normals, slope, flow)
      → landcover classification → splats → ortho mosaicking → vector import
      → object placement → manifest + attribution → validation report
```

- Python 3.11+, `rasterio`/GDAL, `numpy`, `scipy`, `osmium`, `shapely`, `pyproj`.
- Every stage is cached by input hash; re-running is incremental.
- Output is deterministic for a pinned source snapshot and seed.
- A `--quick` mode builds a 4 × 4 km test tile in minutes for development.

## 5. Runtime terrain

- **Chunked LOD** around the camera: 1 km tiles at 25/50/100/200 m spacing within
  10 km, plus a camera-centred polar far mesh (`FarTerrainLod`) from 7 km to the
  altitude-dependent outer range (100 km at ≤500 m AGL, 125 km at 3,000 m, 150 km at
  6,000 m; see spec 0015). The far mesh has variable radial spacing (≈500 m /
  1.5 km / 2.5 km+), 256 shared angular columns, one draw call and 0.9–1.1 MB.
  Heights come from the same composed source as the chunks (30/90 m tiles, 50 m
  mountain patches, 250/500 m layers), sampled over frames and meshed on a
  background thread. Chunks are lifted 0.35 m above the far field; an inner skirt
  and an 8 m inner bias hide the overlap. Earth curvature (`d²/2R`, 785 m at
  100 km) is a vertex-shader displacement shared with the subdivided sea plane.
  The legacy 20 km base mesh remains only behind the diagnostic `--legacy-far` flag
  for matched captures.
- **Data-driven extents:** the runtime derives map size, chunk count and base step from
  `meta.json`, so the same code serves the 40 km sample and a 400 km regional bundle.
- **Textures:** a world-space orthophoto/landcover pair covers the whole theatre (4096²
  for the 40 km sample and for the 4,000 km Europe base, 4096² for the 400 km region).
  The runtime layers finer orthos over the base with feathered edges: the 400 km regional
  inset and the 40 km Normandy 10 m inset. A virtual-texture page table is still needed
  for full-resolution continental imagery.
- **River fallback:** Natural Earth 1:10m polylines and a 2 km OSM waterway patch are projected
  to local metres, turned into ribbon meshes and shaded by `river.gdshader`
  (flow-aligned scrolling ripples, fresnel, foam, transparency). `RiverCarver` lowers
  the terrain into shallow channels along the same polylines; the water sits inside the
  banks. The airfield clear zone is excluded, and the far-field mesh is lowered so near
  terrain and water keep the depth test.
- **Detailed European waterways** ([spec 0014](../specs/0014-water-and-rivers.md)):
  optional `water-*/water/` bundles replace the fallback within their 8 km cells.
  The generator uses the structures locks' OSM extracts, the theatre's UTM frame,
  and the finest installed DEM. Mapped banks and islands bound the triangulated
  surface; connected centrelines supply downhill levels and lake levels. Tagged
  dock outlines have bounded corner fillets, and mapped exposed sediment cuts
  holes only where it overlaps mapped channels. Optional `.quays` sidecars
  classify directed shoreline edges in the existing `WS01` mesh; the
  boundaries use OSM quay, retaining wall, embankment, dock, port, and mapped
  riverbanks near city centres as evidence. Older packs still load without walls.
  `WaterwayStreamer` follows the terrain focus with at most a 5×5 ring. The same
  triangles supply the channel bed and collision water level. A narrow, render-only
  bank shoulder reduces mesh stair-steps without expanding the surface.
  At natural banks the river shader integrates that outline over the projected
  pixel using the baked bank-edge distances; quays and internal tile cuts keep
  their mapped geometry. The near reflection uses one Fresnel-weighted sun
  glint rather than a second sun disc that can wash out a whole reach.
  Inland tiles with no mapped coastline nearby suppress the negative-height sea
  fallback, but explicit 1944 polder-water overrides remain authoritative.
- **Composite height:** a continental base with independently offset 400 km layers
  (Normandy, Alps, later Pyrenees/Scandes) and the 40 km Normandy layer on top;
  `HeightAt` converts base-local coordinates into each layer's local frame, selects the
  finest containing layer and feathers the boundaries. All layer origins are UTM 30N so
  the offsets are exact.
- **Dynamic insets:** `TerrainWorld` loads the installed detail orthos and selects the
  regional/local inset containing the camera; the shader only samples the active two.
- **Mountain catalog:** 17 independently offset 400 km GLO-30 patches (Alps, Pyrenees,
  Scandes, Carpathians, Apennines, Dinarides, Pindus, Iberia, Cantabrian, Sierra Nevada,
  Massif Central, UK Highlands, Wales/Lake District, Iceland) are loaded under the
  Europe base; the Single Player dialog lists each installed range as an airborne start.
  All patches together are ~2.1 GB of heightmaps. `MountainPatchManager` streams them:
  at most three are resident, loading within half extent + 75 km and unloading beyond
  +125 km; `TerrainWorld` refreshes ortho insets and marks only chunks that overlap
  a changed patch as stale. Stale meshes stay visible until replaced. The near
  ring refreshes its work list every 0.75 s but spends the shared budget each
  frame, filling missing ground before re-LOD or height rebuilds. The multiplayer
  server uses the full composite for determinism.
- **Continental 500 m layer:** a generated 4,000 km GLO-90 heightmap (8,001², 128 MB)
  and 8,192² Blue Marble ortho sit between the 2 km base and the 50 m ranges; the
  lowlands and medium hills now have 500 m relief. An optional 250 m layer (16,001²,
  512 MB) refines it further; the composite orders equal-extent layers by spacing so
  the finer one wins deterministically.
- **Streamed near field (90 m / 30 m):** `europe-90m-tiles-1944` stores 713² GLO-90 tiles
  (64,080 m stride, one shared boundary sample) generated by
  `tools/build_height_tiles.py`. `TiledDetailTerrain` keeps a 3×3 ring around the
  focus (≤9 tiles, ≈9 MB, plus up to 3 prefetched tiles) and fades the outer ring back
  to the continental base, so 90 m relief covers the lowlands without a multi-gigabyte
  resident grid. The 50 m
  mountain patches still win on top, and the 25 m airfield/50 m France layers keep
  their finer ground. The authoritative server uses a bounded 128-tile lazy LRU
  (≈1.2 GB at 30 m) so any queried ground point matches the client's centre tile
  without unbounded growth. The
  `europe-30m-tiles-1944` bundle uses the same catalog at 30 m, with zlib-compressed
  tiles decoded by `ZLibStream`; the runtime prefers 30 m when it is installed and
  falls back to 90 m otherwise. Release exports include both levels. Optional
  Sentinel-2 ortho tiles on the same 64 km grid are stitched into a 192 km detail
  inset (three shader insets: regional, Sentinel-2, local) with the 10 m airfield
  winning at the bottom. Tiles come from the ESA `S2MSI_L3__MCQ` quarterly cloudless
  mosaic (10 m, 2024 Q3) through its anonymous Source Cooperative mirror; the source
  evaluation and batch procedure are in [`ortho-sources.md`](ortho-sources.md) and
  [ADR-0008](../adr/0008-ortho-imagery-source.md). The atlas uses the finest
  available spacing down to 60 m, so a 30 m input no longer expands the entire
  192 km resident ring to 30 m. All-120 m rings retain their native size. A 9-bit
  mask records which cells decoded. Each edge bordering a gap feathers to the
  next coarser imagery, rather than dropping the whole inset. At a mixed-resolution
  edge, only the fine side feathers its mip footprint toward the 120 m imagery
  over the last 9% of the tile; the interior keeps the atlas detail. The same
  mipmapped anisotropic atlas serves both the near and polar terrain meshes.
  On the client, one background thread reads and decompresses height tiles and
  stitches the ortho inset; finished work is applied on the main thread. The next
  ring's tiles are prefetched within 8 km of a tile boundary, in the direction of
  travel, so crossing a 64 km boundary does not start a cold read. The last ortho
  texture stays bound until its replacement is ready, including when a request
  has no usable tiles; the texture's world rect still bounds its coverage.
  The texture is created on the loader thread and the main thread only rebinds
  it. The 60 m ceiling limits the RGB image to 29.4 MiB (39.2 MiB including
  mips, before driver layout); imagery source files are unchanged.
- **OSM detail:** `tools/mapgen/fetch_osm_tiles.py` fetches 16 km tiles plus a manifest
  from Overpass. `OsmDetail` streams a 3×3 ring and applies near/mid/far LOD: near
  adds roads, hedges, buildings, trees and streams; mid keeps roads/streams; far keeps
  major roads. Geometry is built in ≈4 ms chunks across frames. Buildings are pruned
  to ≥200 m² and ≤1,500/tile; a 48 km Normandy ring is 9 tiles / 10.6 MiB. The single
  `osm.json` patch remains the fallback. EU-Hydro is licence-compatible but requires an
  EU Login for basin downloads and is not adopted for this pass.
- **Geomorphing** (vertex position blending) over the last 15% of each LOD range removes
  popping; skirts hide cracks at chunk borders.
- **Splatting:** 4-channel splat blended with a macro-variation texture (two scales)
  and triplanar projection on slopes > 40°.
- **Forests:** `MultiMesh` instances generated per chunk from the landcover mask with a
  deterministic Poisson-disc sampler; density fades with distance; impostors beyond 2 km.
- **Grass/field detail:** close-range MultiMesh patches, dithered out at 150 m.
- **Water:** planar reflection for rivers/lakes, depth-based colour absorption,
  flow-map normals, shoreline foam from the water mask.
- **Roads:** vector ribbons draped on the heightfield, blended into the splat with
  decals; no separate collision mesh (the surface stays the heightfield).

### Collision and queries

The heightfield is the single source of truth for both rendering and physics:

- `SampleHeight(x, z)` bilinear at LOD0 resolution (1 m) near the aircraft.
- `Raycast(origin, dir)` marches the heightfield with a coarse-to-fine step; used by gear
  contacts, cameras and weapons.
- Static props get convex hulls in Jolt; trees are not collidable (they damage on
  contact via a cheap radius check).

### Streaming budget

| Resource | Budget |
| --- | --- |
| Resident heightmap | 64 MB |
| Resident splats | 128 MB |
| Resident ortho | 512 MB (compressed, mipmapped) |
| Trees/instances | 150k visible instances |
| Chunk build time | ≤ 8 ms per chunk on a worker thread |

## 6. Persistence

### Storage layout (server)

```
world/
  world.sqlite          metadata + object instances + journal
  cas/<aa>/<hash>       content-addressed blobs (chunks, generated meshes)
  backups/<timestamp>/  snapshot of the above
```

### Schema (initial)

```sql
CREATE TABLE theatre (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, bounds BLOB NOT NULL,
  seed INTEGER NOT NULL, sources_hash TEXT NOT NULL, generator_version TEXT NOT NULL
);

CREATE TABLE chunk (
  hash TEXT PRIMARY KEY, kind TEXT NOT NULL, bytes INTEGER NOT NULL,
  refcount INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE object (
  id INTEGER PRIMARY KEY, theatre_id TEXT NOT NULL, chunk_key TEXT NOT NULL,
  asset_hash TEXT NOT NULL, transform BLOB NOT NULL,
  state INTEGER NOT NULL DEFAULT 0,          -- 0 intact, 1 damaged, 2 destroyed
  updated_tick INTEGER NOT NULL
);

CREATE TABLE journal (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  tick INTEGER NOT NULL, chunk_key TEXT NOT NULL,
  op TEXT NOT NULL, payload BLOB NOT NULL
);

CREATE TABLE mission (
  id TEXT PRIMARY KEY, theatre_id TEXT NOT NULL, name TEXT NOT NULL,
  definition BLOB NOT NULL, created_at TEXT NOT NULL
);

CREATE TABLE pilot (
  id TEXT PRIMARY KEY, callsign TEXT NOT NULL, stats BLOB NOT NULL
);
```

- WAL mode, `synchronous=NORMAL`, single writer thread, batched transactions per tick.
- Journal is append-only; compaction every N minutes rewrites a compacted snapshot and
  truncates the log. Replaying the journal after a crash restores exact object state.
- Blobs are immutable and deduplicated; deleting a chunk decrements `refcount`.

### Map editing

An in-engine editor (M4) places/removes objects and paints ground layers. Edits are
written as journal rows against the chunk key, never by modifying the source bundle.
This keeps the base theatre immutable and makes edits revertible and shareable as
small patches.

### Multiplayer handshake

On join, the client sends `theatre_hash` (hash of `manifest.json` + generator version).
Mismatch → refuse with a clear message and a link to the bundle. The server never sends
terrain geometry, only spawn points and object deltas.

## 7. Scaling beyond one server

The storage layer is deliberately boring: a directory that can be copied. If a single
SQLite file becomes a bottleneck (many concurrent theatres, hundreds of persistent
objects per second), the schema maps 1:1 to PostgreSQL + S3-compatible blob storage.
No application-level rewrite is expected; only the repository implementation changes.

## 8. Validation

- Height accuracy: sample N points, compare to source DEM within 2 m RMSE.
- M0 baseline: 40 × 40 km, 1601² samples at 25 m, heights −44…248 m, built in < 1 s.
- Regional baseline: 400 × 400 km, 8001² samples at 50 m, multi-date Sentinel-2 mosaic
  at 4096² (optionally 8192²); the runtime keeps the same 10 km detailed ring.
- Continental baseline: 4,000 × 4,000 km, 2001² ETOPO1 samples at 2 km, NASA Blue Marble
  at 4096² (≈1 km/px), with the 400 km/40 km layers composited on top. Floating-origin
  rebasing (ADR-0006) is implemented; `--precision-test` reports the worst float32
  round-trip error at the map corners and must stay below 10 mm.
- Alpine baseline: 400 × 400 km, 8001² Copernicus GLO-30 samples at 50 m, Blue Marble
  ortho at 4096², offset over the Europe base; height range −7…4,532 m.
- Visual: side-by-side screenshots vs. reference photos at 6 landmark locations.
- Streaming: fly a 40 km transect, assert no hitch > 16 ms and memory within budget.
- Persistence: kill -9 the server mid-mission, restart, assert state matches the journal.
- Determinism: rebuild the bundle twice from pinned sources, assert identical hashes.
