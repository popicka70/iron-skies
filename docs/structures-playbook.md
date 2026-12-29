# World structures playbook

**Audience:** any agent or contributor (including smaller LLMs) working on buildings,
roads, railways, bridges, dams and landmarks. Follow these recipes; do not invent a new
approach. If a recipe does not cover your case, stop and add the case to this file in
the same change, with the reason.

**Design (why):** [`architecture/structures.md`](architecture/structures.md) and
[ADR-0011](adr/0011-world-structures.md). **Normandy slice (reference implementation):**
[spec 0009](specs/0009-world-structures-normandy.md). **Europe rollout (what is next):**
[spec 0010](specs/0010-europe-structures.md).

---

## 1. Mental model in one minute

```
 Geofabrik PBF ─┐                    tools/mapgen/build_structures.py
 GHSL 1975 tiles├─ fetch_structure_ ─► era filter → classify → oriented boxes
 era/<r>.toml  ─┘  sources.py           roads/rail/bridges (network.py)
                                         │
                       <bundle>/structures/manifest.json
                       cells/c_X_Y.bin  (2 km: buildings + minor roads)
                       blocks/b_X_Y.bin (8 km: merged prisms, towers, major roads, rail)
                                         │
 game: StructureStreamer ─ worker thread decode ─ main thread: HeightAt per footprint,
       MultiMesh per roof type, baked meshes, network ribbons, bridges ─ budget 1.5 ms
       shaders: structure.gdshader (buildings), network.gdshader (roads/bridges)
```

- **Offline does the thinking; runtime only draws.** Classification, era filtering,
  box fitting, triangulation and bridge typing happen in Python. The game never
  simplifies geometry or reads OSM.
- **A building is a 32-byte record**, not a mesh: box (centre, yaw, length, width),
  eave height, roof type + pitch, archetype, palette variant, flags, stable ID.
- **Distance bands are separate products** (cells to 5 km, blocks to 21 km) and blend
  per pixel with a dither in the shader.
- **Ground height is sampled at runtime** from `ITerrainSource.HeightAt` — never trust a
  baked elevation; the terrain is a stack of layers.

## 2. File map

| Concern | File |
| --- | --- |
| Region/theatre inputs | `theatres/<id>/structures.toml`, pins in `structures.lock.json` |
| Era rules | `tools/mapgen/era/<region>.toml` |
| Era-rule diagnosis (no build) | `tools/mapgen/diagnose_rules.py` (§4.11) |
| Source download + pins | `tools/mapgen/fetch_structure_sources.py` |
| Shared format/codec/enums | `tools/mapgen/structures_common.py` |
| Buildings pipeline | `tools/mapgen/build_structures.py` |
| Roads/rail/bridges pipeline | `tools/mapgen/network.py` |
| Bundle validator | `tools/check_structures.py` |
| Unit tests | `tests/python/test_structures.py` (`python3 -m unittest discover -s tests/python`) |
| Decoder (C#) | `src/IronSkies.FlightModel/World/StructureCell.cs` |
| Roof kit & near detail (C#) | `game/scripts/World/StructureKit.cs`, `StructureKit.NearDetail.cs` |
| Worker detail models (C#) | `src/IronSkies.FlightModel/World/BuildingDetailModel.cs`, `TerraceClusterer.cs`, `ExtrudedRoofBuilder.cs` |
| Streaming/commit (C#) | `game/scripts/World/StructureStreamer.cs`, `StructureStreamer.NearDetail.cs` |
| Roads/bridges geometry (C#) | `game/scripts/World/StructureNetwork.cs` |
| Shaders | `game/assets/shaders/structure.gdshader`, `structure_common.gdshaderinc`, `network.gdshader` |
| Palettes & regional kits | `game/assets/structures/palettes/<palette>.json`, `game/assets/structures/kits/<kit>.json` |
| Review snapshots | `docs/media/structures/` |

## 3. Invariants — never break these

1. **Coordinates:** all theatres share the UTM 30N origin (`EPSG:32630`, easting
   691506.364, northing 5455241.9). Local metres = projected − origin. Godot
   `X = east`, `Z = −north`. Cells are on a global grid: cell `x = floor(east / 2000)`,
   block `x = floor(east / 8000)`. Points inside a file are relative to its cell's
   **south-west corner**.
2. **One owner per object; a cell/block may have several writers.** A footprint
   (representative point), a road/rail way (length midpoint) and a landmark (centre)
   belongs to the first region in `theatres/structures-regions.toml` (spec 0010 table
   order) whose **ownership area** contains it. A region writes every 2 km cell / 8 km
   block in which it owns at least one object; the same key may appear in several
   region bundles and their contents are disjoint. With no `[region] ownership` key
   (or `ownership = "bounds"`) the ownership area is the `bounds_m` rectangle and the
   old rule still applies: the first region whose rectangle contains the cell's
   **south-west corner** owns the whole cell, so bounds-only regions stay byte-identical.
   `ownership = "extracts"` replaces the rectangle with `bounds_m` ∩ the union of the
   Geofabrik `.poly` outlines of the region's extracts (see §4.10). **Ids and paths:**
   region id = theatre-style id with the year (`normandy-1944`); inputs in
   `theatres/<id>/`; bundle in `game/assets/terrain/<id>/structures/`; CLI flag
   `--theatre <id>`; package `structures-<id>.tar.xz`. Era and palette keys are
   separate and year-less.
3. **Stable IDs:** footprint ID = OSM area id × 8 + outer ring; record ID = footprint
   ID × 8 + part (0–2 boxes, 7 = generated church tower). Do not renumber; the server
   destruction journal will key on these.
4. **Format changes bump `FORMAT_VERSION`** in `structures_common.py` *and*
   `StructureCell.cs` in the same commit, update the checker and the round-trip test.
   Python and C# enums (`ARCHETYPES`, `ROOFS`, `LINE_KINDS`, `BRIDGES`) must match
   index for index; append, never reorder.
5. **Data rules live in data files.** Era rules, palettes, landmarks and per-region
   archetype defaults are TOML/JSON. Code holds algorithms only.
6. **Generated bundles are never committed** (ODbL derivative). Only configs, pins,
   palettes, code, tests and review JPEGs are committed.
7. **Main-thread budget:** streaming work targets 1.5 ms per frame (gate: mean ≤ 1.8 ms
   over work frames), no frame > 4 ms. Runtime GC pause time is excluded: a
   stop-the-world collection stalls every subsystem and is not streamer work.
   Any new per-cell work must be chunked (see `StepJob`). Baked and network geometry
   is **one surface per cell and category**, capped at 48,000 vertices: allocate it
   hidden in its own frame (raw `MeshAddSurface` buffers), compute the AABB in a
   separate step, patch it with `MaxVerticesPerUpload`-vertex
   `MeshSurfaceUpdateVertexRegion`/`…AttributeRegion` slices, then show it. The cap
   matters: a 65,535-vertex surface spent 0.9–1.2 ms on the AABB scan plus 0.7–1.1 ms
   copying its 2.9 MB zero buffers through `MeshAddSurface` in one step, while 48,000
   costs 0.8–0.9 ms for each part. Never go back to one `MeshInstance3D` per upload
   chunk (`structGeoms` is the draw bound; the cap leaves it at 648 of 650).
8. **Simulation determinism is untouched.** Structures are render-side; the future
   obstacle query (spec 0009 step 15) reads doubles from the bundle in engine-free code.
9. **Licences:** OSM ODbL attribution, GHSL CC BY 4.0 attribution (already in
   `docs/assets-and-licensing.md`). Any new source → licence check first, register in
   the same change, `python3 tools/check_licenses.py`.

## 4. Recipes

### 4.1 Build and check an existing region

```bash
python3 tools/mapgen/fetch_structure_sources.py --theatre normandy-1944   # verifies pins
python3 tools/mapgen/build_structures.py --theatre normandy-1944          # tiled, ≈3 min
python3 tools/check_structures.py game/assets/terrain/normandy-1944/structures/manifest.json
python3 -m unittest discover -s tests/python
```

The build is **tiled by default**: one bucketing pass, one build per 64 km tile, then
a merge. For a large region build the tiles in parallel (2–4 workers; the builder
lowers the count to fit `--max-rss-gib` from the measured per-tile peak):

```bash
python3 tools/mapgen/build_structures.py --theatre <id> --workers 4
python3 tools/check_structures.py game/assets/terrain/<id>/structures/manifest.json --digest
```

`--single-pass` runs the old whole-region pass with no reuse. It exists for the
offline fixtures and for isolated debugging only; the bundle must be byte-identical to
the tiled product (the golden fixture test enforces it). Resume lives in
`~/.cache/iron-skies/tiles/<id>/`, one cache per region; use `--tile-cache` only to run
a second worktree against a separate copy. Never point two builds at one cache.

**What invalidates what** (spec 0010 P4 follow-up):

| Input change | Bucket pass | Tiles rebuilt |
| --- | --- | --- |
| PBF pin / `structures.lock.json` osm sha256 | re-bucket | all |
| `[region] bounds_m` or the read margin | re-bucket | all |
| `ownership` kind or a pinned `.poly` digest | re-bucket | all |
| `BUCKET_FORMAT_VERSION` | re-bucket | all |
| `landmarks.toml` | **reused** | only tiles whose 64 km bounds + 200 m decision margin intersect a suppressing landmark ring (`replace_generic`, `bridge_bascule`, `bridge_arch`); a `replace_generic = false` landmark of another kind rebuilds none |
| `era/<region>.toml` | reused | all (`era` key) |
| `structures.toml` outside bounds/ownership (e.g. sizes) | reused | all (`config` key) |
| generator code | re-bucket | all (`code` key) |
| `OUTPUT_VERSION` in `build_structures.py` | re-bucket | all |
| GHSL tiles | reused | all (`ghsl` key: the era mask is baked into the output) |
| installed height source / sampler | reused | all (`heights` key: elevations and bridge types are baked in) |
| a cell/block/partial deleted or edited | reused | that tile (its marker lists every output hash) |
| nothing | reused | none |

The code key is over each generator module's Python syntax tree with docstrings
stripped, so comments and docstrings do not rebuild; any code change does. Bump
`OUTPUT_VERSION` for a semantic change that is not visible in those files (a cache-key
rule, a data-driven constant, anything outside `CODE_FILES`). `--force` ignores every
marker; **do not use it for a normal edit** — the keys already rebuild exactly what
changed. It is only for a new PBF pin or an `OUTPUT_VERSION` bump when you deliberately
want every marker rewritten (and to prove a cache bug). Delete the cache directory to
start completely from scratch.

The builder prints `Pass 2: N tile(s): R reused, B rebuilt` and one line per reason
(`bucket`, `code`, `landmark`, `ghsl`, `heights`, …) before it starts the tile phase.
Every bucket pass, tile and merge appends one JSON line to `build-log.jsonl` there
(`status` `built`/`skipped`/`failed`, seconds, footprints, records, lines, bytes, peak
RSS), so `tail` shows what a rerun did. Never delete bundle files per tile — the merge
removes cell/block files that no current partial lists, which is what cleans up a
shrunken region.

Expected: checker `0 issue(s)`; the builder prints kept/dropped counts, archetypes,
fits, network kinds and bridges. Copy those numbers into the region's spec row. The
fetcher verifies every PBF listed in `[osm] extracts` and prints one line per extract
plus the total MiB; the builder reads them in that order and keeps each object once
(see spec 0010 P3).

**Reproducibility check** — the build is deterministic for fixed pins and toolchain.
Before any refactor that must not change output (e.g. spec 0010 P1), compare digests:

```bash
python3 tools/check_structures.py <manifest> --digest --digest-list before.sha256
# … change code, rebuild …
python3 tools/check_structures.py <manifest> --digest --digest-list after.sha256
diff before.sha256 after.sha256        # empty = byte-identical
```

The recorded Normandy baseline and toolchain versions are in spec 0010 P1.

### 4.2 Add a new region (the standard checklist)

Do these in order, one commit each where marked. The spec 0010 region table tracks the
state of every region; tick the boxes there.

1. **Config** *(commit)* — create `theatres/<id>/structures.toml` (id from the spec 0010
   region table, e.g. `paris-1944`; there is no `regions/` tree), starting from the
   closest existing region's file. Fields: `era`, `cell_size_m = 2000`,
   `block_size_m = 8000`, a `[region]` table with `bounds_m = [west, south, east,
   north]` in local metres (each a multiple of 8,000 m, the block grid) and `tier =
   "A"` or `"B"`, optional `ownership = "extracts"` (§4.10; absent = the rectangle
   rule), optional `palette` (defaults to the era file's palette), `[osm]
   provider/extracts/licence/attribution` (`extracts` is a list of Geofabrik paths
   in priority order, e.g. `["belgium", "netherlands"]` for R06; never the old
   single `region` key, and it must not be empty), `[ghsl]
   product/version/...`. Then add the
   id to `theatres/structures-regions.toml` (`regions = [...]`, priority order = the
   spec 0010 region table order): the registry lists ids only, and each region's bounds
   live in its own `structures.toml`. `structures.toml` is the only authority for
   structure bounds; never derive them from terrain `meta.json` or `[geodesy]`.
2. **Era rules** *(commit)* — copy the closest file from `tools/mapgen/era/` and edit
   only values, using §5. Keep the key structure identical.
3. **Palette** *(same commit as 2)* — copy the closest palette JSON; pick colours from
   §6 for the architectural region. Keep 8 variants per archetype.
4. **Fetch + pin** *(commit the lock file)* — `fetch_structure_sources.py --repin`.
5. **Build + check** — the default tiled build (§4.1); numbers into the spec. Investigate
   if kept ratio is outside 55–85 % or if any archetype share looks wrong for the region
   (§5.4).
6. **Landmarks** *(commit)* — `landmarks.toml` entries (spec 0009 step 13 schema).
7. **Review in game** — §4.6 standard poses; save 3–4 JPEGs to
   `docs/media/structures/<region>-*.jpg` *(commit)*.
8. **Perf run** — §4.7; record numbers.
9. **Package** — `package_terrain.py` once spec 0010 P8 lands; record compressed size.
10. **Docs** — spec 0010 row, changelog, next step *(commit)*.

### 4.3 Change classification, heights or roofs

1. Write or update a unit test in `tests/python/test_structures.py` first (see
   `ClassifyTests`, `EraRuleTests`). Add a fixture element and expected count in
   `test_structures_fixture.py` for each new rule.
2. Change `classify()`, `heights_and_roof()` or the region's defaults — edit
   `[archetypes.<name>]` / `[roof_tags]` in `tools/mapgen/era/<region>.toml`, not
   Python.
3. Rebuild, check, and compare the archetype counts before/after in the commit message.

### 4.4 Change the roof kit or shaders

- New roof shape: append to `ROOFS` (Python) and `StructureCell.Roof` (C#), add the
  mesh case in `StructureKit.Build` using `V.Roof(x, z, rise, inset)` vertices, add the
  matching metric-offset case in `StructureKit.BuildNear` (encoding radial/vertical metres
  in `TexUV`), and add the height rule in `StructureKit.RoofHeight` (mirrored in
  `BuildingRoofFurniturePlanner.ComputeRoofHeight`). Roof vertices: rise > 0; eave/ground
  vertices: rise 0. Insets are in half-widths along x.
- Regional kit and material-slice bindings live in
  `game/assets/structures/kits/palette_bindings.json` (mapping each palette slug to one of
  the 8 profiles in `game/assets/structures/kits/*.json` plus explicit `"wallMaterials"`
  and `"roofMaterials"` slice tables `0..11` into `struct_0..11`), keeping regional
  `palettes/*.json` files byte-identical for offline manifest hashes.
- Shader colours are **sRGB in data and pre-linearized on CPU in `ColourTable`** — the
  `source_color` hint is not applied to uniform arrays.
- Do not name shader locals `E`, `PI`, `TAU` (reserved constants).

### 4.5 Change the network (roads/rail/bridges)

- Kind/era logic: `network.classify_way()`; bridge type: `network.bridge_type()`; both
  have tests in `NetworkTests`. Add a test case per new rule. Add a fixture element and
  expected count in `test_structures_fixture.py` for each new rule.
- Ribbon and bridge geometry: `StructureNetwork.cs`. All local functions copy `in`
  parameters to locals first (C# cannot capture `in` parameters).
- Major kinds (index < `MINOR_KIND_START`) go to blocks; adding a kind means choosing
  which side of that boundary it belongs to.

### 4.6 Visual review (standard poses)

Always run the real game, not the headless build, and wait for streaming:

```bash
export XDG_DATA_HOME="$PWD/build/gates/xdg"   # never the settings of the owner
godot --path game scenes/Main.tscn -- --air-start --spawn-east E --spawn-north N \
  --altitude A --chase-distance D --chase-pitch P --chase-yaw Y --no-hud \
  --screenshot /path/out.png --screenshot-delay 3
# straight down: add --camera top
```

Compute E/N from lat/lon with
`rasterio.warp.transform('EPSG:4326', 'EPSG:32630', [lon], [lat])` minus the origin.
Standard poses per region: largest city at 600 m (`--chase-distance 300`), old town at
110 m from the **sun side** (`--chase-yaw -30`) and the **shade side** (`150`), a
village at 200 m, each landmark at 300 m, one bridge side-on at 30 m, and the main
station top-down at 250 m. The sun comes from the south; shade-side walls look blue
from sky ambient — judge colours on the sun side.

Distant blocks (4–21 km) are merged L2 prisms coloured from their dominant buildings'
palette entries. After changing a palette, the block merge in `build_structures.py`,
`StructureStreamer.cs` fade parameters or `structure.gdshader`, rebuild with `--force`
(if offline outputs changed) and run both the low-level and high-altitude handover checks:

```bash
python3 tools/check_lod_continuity.py capture --out DIR/low --set low --analyse --reference
python3 tools/check_lod_continuity.py capture --out DIR/high --set high --analyse --reference
```

Keep the low-level mean `band_dE` near 2 (≤ 2.2) and the high-altitude radial ring metric
`ring_dE` ≤ 2 over dense city rings (use `--bins` to inspect the 500 m nadir-centred
radial profile and edge-density ratio; see `docs/architecture/structures.md` "Measuring
the handover").

### 4.7 Performance review

Fly the densest parts of the region at a fixed height above ground, not "somewhere
near 150 m": `--air-start` lets the autopilot climb (~800 m), so the run never sees
the intended street-level load. Generate deterministic paths from the built bundle,
fly them kinematically, then check the structure budgets:

```bash
export XDG_DATA_HOME="$PWD/build/gates/xdg"   # never the settings of the owner
python3 tools/structures_flight_paths.py --theatre <id> > paths.json
timeout 600 godot --headless --path game scenes/Main.tscn \
  -- --structures-test paths.json > structures.log 2>&1
grep "structures-test" structures.log        # path … done, then complete
python3 tools/check_telemetry.py structures.log --budget structures --agl 150
```

The generator picks the three densest 2 km cells by manifest record count (at least
6 km apart), emits a straight 16 km pass through each centre and one path chaining
all centres, and records `agl_m`/`speed_ms` (defaults 150 m, 130 m/s; 120 m/s makes
the default Normandy set 613 s, just over the gate's 600 s). `--count`, `--agl` and
`--speed` override them. `--structures-test` flies each path in turn, level, heading
along the path, engine running, with the normal chase camera and streaming focus;
telemetry is forced on. It prints `[structures-test] path <name> done` per path and
`[structures-test] complete`, then quits.

It prints one `ok`/`FAIL` row per budget and `Telemetry budgets: PASS` (or the
failing names). Fields: `structCells`, `structBlocks`, `structInstances`,
`structGeoms` (resident `GeometryInstance3D` nodes, the draw-call upper bound),
`structTris` (resident triangles, also split into `structTrisInstanced`,
`structTrisBaked`, `structTrisNetwork`), `structPending`,
`structCommitWorstMs`, `structCommitAvgMs` (mean over frames that ran structure
work; `structWorkFrames` counts them), `drawCalls`, `primitives`, `hitches`,
`fps`. Gates: hitches 0, `structCommitWorstMs` ≤ 4, `structCommitAvgMs` ≤ 1.8,
pending drains to 0, `structGeoms` ≤ 900, `structTris` ≤ 6,000,000, and at least
one sample with `structCells` > 0 (a missing bundle fails loudly). With `--agl`
the checker also requires ≥ 80 % of samples within ±25 m of that AGL, so a run
that climbed away from the requested height fails instead of passing silently.
Both commit timings exclude runtime GC pause time: a global collection is not
streamer work. Note the GPU used; budgets in `architecture/structures.md` are for
a GTX 1060.

### 4.8 Debugging "missing" geometry — do these in order

1. **Is it in the data?** Decode the cell with `structures_common.decode_cell_full()` and
   count records/lines near the spot.
2. **Is it built?** Temporarily log vertex counts in `PrepareCommit`.
3. **Is it streamed yet?** Telemetry `structPending` must be 0; take screenshots with a
   longer `--screenshot-delay`.
4. **Is it buried?** Temporarily add +30 m to the ribbon lift or building base. If it
   appears, something renders above it: check terrain layers (the far base mesh bug was
   exactly this) before touching structures.
5. **Is it faded?** Check the `fade` instance uniform and `VisibilityRange*`.
Remove every debug change before committing (`grep -n DEBUG game/scripts`).

### 4.9 Add a landmark

1. Find the OSM object in the pinned PBF, not on the website (ids drift): search by name
   with pyosmium over the region bbox and note `way/<id>` or `relation/<id>`.
2. Add a `[[landmark]]` entry to `theatres/<id>/landmarks.toml` with a `kind` from the
   architecture doc table; set `height_m` from a cited source (Wikipedia/Mérimée) or a
   reasoned estimate stated in a TOML comment.
3. Abbeys, cathedrals and churches accept the optional tower overrides from spec 0009
   step 13e and spec 0010 R03: `west_towers_m` (apex incl. spire; `0` = no west
   towers), `west_spire` (default `true`; `false` = flat top with a 1.5 m parapet),
   `west_tower_side` (`"both"` default, `"south"`, `"north"`; twin-front
   `abbey`/`cathedral` only, the other tower is omitted and the façade stays),
   `crossing_m` (apex of a crossing tower at ~60 % of the length; absent or `0` =
   none), `crossing_spire` (default `true`; `false` = flat-topped lantern) and
   `crossing_dome` (default `false`; drum + ogival dome + lantern to `crossing_m`
   instead of the crossing tower, which needs a non-zero `crossing_m`). All are
   metres above the landmark's ground, must exceed `height_m` when non-zero, and are
   only valid on those three kinds (`west_tower_side` on the two twin-front kinds).
   Cite each number in a comment; omit the key when the recipe's derived value is
   right, so the bundle stays byte-identical. A romanesque dome is white stone; other
   styles use the palette roof (lead/grey).

   Two more optional apices were added for R04 and are valid only on their own kind:
   `keep_m` on `castle` (the keep apex; the curtain walls stay `height_m`, so a 27 m
   White Tower over 12 m walls is one entry) and `chimney_m` on `works` with
   `chimneys` (the stack apex for a non-`steelworks` layout; Battersea's two 1944
   103 m chimneys). Both must exceed `height_m`; absent = the recipe's derived value.
   `style = "power_station"` builds one great hall on the works OBB instead of the
   seeded plot grid. A `bridge_bascule` can name a closed `man_made=bridge` area
   instead of one deck way: every bridge way whose midpoint lies inside the ring is
   suppressed, so the landmark replaces the generic deck (Tower Bridge). Its
   `style = "tower_bridge"` builds the two masonry towers at `height_m` and the
   high-level walkways instead of the small Pegasus counterweight frame.

4. Structures gone since 1944 use `source = "manual"` with lat/lon, heading, size and a
   comment naming the historical source.
5. A point-only feature uses `osm = "node/<n>"` plus `heading_deg`/`length_m`/`width_m`;
   a linear way (bridge, dam crest) uses `osm = "way/<n>"` plus `width_m` and its ring
   is the way buffered by `width_m / 2` with flat caps. A `bridge_bascule` on a linear
   way suppresses that way's generic bridge line; the way id appears in
   `counts.network.landmark_bridges`.
6. **Landmark loop:** edit `landmarks.toml` → run the normal build (no flags) → only the
   64 km tiles whose bounds + 200 m decision margin intersect the changed landmark's
   suppression ring rebuild; the bucket pass is reused and every other tile is skipped.
   The `Pass 2` lines name `landmark` as the reason and the `build-log.jsonl` shows the
   exact tile. Then run the checker and review at 300 m from two sides (§4.6). If only
   `landmarks.json` data changed (a height, a recipe parameter, or a new
   `replace_generic = false` landmark), `--landmarks-only` rewrites `landmarks.json` and
   `counts.landmarks` in the existing bundle and is byte-identical to a full build's
   landmark output; it is faster because it does not rebuild any tile. It refuses when a
   `replace_generic` footprint or a bridge-suppressing landmark is added, removed or
   moved (that suppression lives in the cells). Do not use `--force` here; the per-tile
   landmark key is exactly what limits the rebuild.
7. **A dam** uses `kind = "dam"` on the crest way (`width_m` = crest width) or a
   `man_made=dam` area; `height_m` is the crest above the valley floor. The style is
   `"gravity"` (default) or `"arch"`, and the optional `upstream_deg` (0–360, compass
   bearing the reservoir lies in) is valid only for a dam — without it the recipe picks
   the side whose ground 60 m away is lower. Optional `towers = n` adds n evenly spaced
   masonry crest towers at `towers_m` above the crest (default 8 m; the Möhne's two
   towers, spec 0010 R07 follow-up). A removed/historic dam uses the manual
   lat/lon rectangle like any other entry (and `replace_generic = false`: its generic
   records are unlikely and must not change the cells when rewriting landmarks only).
8. **A lattice tower** uses `kind = "tower"` on the closed footprint (the fallback
   for the Eiffel Tower, spec 0010 R03). `height_m` is the total apex including the
   mast (312 m in 1944; 330 m dates to 2022). The generic recipe scales its nominal
   330 m template by `height_m / 330`: a 125 m square between
   the leg outer corners, platforms at 57 m (≈70 m side), 116 m (≈40 m) and 276 m
   (≈17 m), legs merging into one shaft just above the second platform, a 300 m
   structure top and the mast closing the rest. Each leg is a tapered square member
   (≈15 m to ≈8 m) on an exponential curve in six stages, with a thin decorative arch
   per face below the first platform. It is a silhouette, not a lattice: no
   cross-bracing, so do not use it for a small ornamental tower where the truss pattern
   reads. `LandmarkObstacles` follows the curve, one box per leg stage and shaft slice,
   and leaves the space between the legs open. The palette uses the `industrial` wall
   row; the authored Eiffel Tower uses the period yellow-brown paint.

   **Authored landmark override (R03):** Keep `kind` as the fallback and add
   `model = "<slug>"` and `model_heading_deg` (a grid compass hint for local +X).
   Write `tools/blender/landmarks/build_<id>.py` using `landmark_mesh.py`: model in
   metres with Z up and ground at 0, including below-grade footings deep enough
   for the local relief. Mark an entrance with `grade=(x,y)` when ground at
   the plan origin is not representative. Specify the
   plan dimensions the exporter should normalize to one unit on each horizontal
   axis. Keep the three meshes centred on the same origin. Use original PBR
   materials, a readable reduced silhouette, and under 150k LOD0 triangles.
   `bridge_bascule` accepts the override too. Its generic deck suppression is
   still keyed from the landmark footprint in the offline network builder; the
   GLB only replaces the rendered recipe. For a compound monument with a named
   detached tower, keep separate landmark entries/assets rather than duplicating
   the tower in both authored meshes, so either missing model still has a
   coherent procedural fallback.

   ```bash
   free -g
   blender -b --threads 4 --python-exit-code 1 --python tools/blender/landmarks/build_<id>.py
   XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
   python3 tools/blender/landmarks/check_fit.py \
     game/assets/terrain/<region>/structures/landmarks.json game/assets/landmarks
   ```

   Use one GLB through Git LFS. Disable automatic mesh LODs in its `.import` file;
   the runtime uses the three named LOD children. Record citations/licences,
   triangle and texture budgets, plan IoU and centroid error in
   [landmark references](art/landmark-references.md). Run the landmark loop above;
   check the rebuilt cells for overlapping generic records before capture.
   If a manual box replaces a concave OSM footprint for suppression, use a
   scratch copy of `landmarks.json` with the original OSM ring substituted
   (leave the runtime transform intact) when measuring fit. Verify a cold
   start at skyline range and an intentionally missing model as well as both
   close views. Use `flock /tmp/iron-skies-gpu.lock` for GPU review.

   For an asymmetric complex, the OSM minimum rectangle is a placement
   frame, not necessarily the building axis. Inspect the ring in mesh-local
   metres before placing the major wings, and use the measured ring again
   after adding porticoes or terraces. For close shots, keep the test aircraft
   clear of the obstacle prism; a chase-camera shot aimed at the landmark
   from the aircraft's position can trigger a crash overlay. A fixed camera
   in the actual game scene can aim independently; convert absolute map
   coordinates through `WorldRoot` after the floating-origin shift.

9. **A civic belfry** uses `kind = "belfry"` on the tower footprint (closed way,
   relation or manual box). `height_m` is the top of the roof/spire; optional `shaft_m`
   is the top of the masonry (default 0.7 × `height_m`); optional `width_m` is the
   square shaft side (default the shorter OBB side, clamped 6–20 m) and is accepted on
   a closed footprint for this kind only. `top` is `"spire"` (default, octagonal),
   `"pyramid"`, `"flat"` (parapet) or `"lantern"` (a small domed baroque crown for the
   Flemish belfries). The upper masonry is a slightly set-back stage whose dark band
   implies the bell openings. A town-hall belfry normally references only the tower
   footprint so the hall stays a generic record; pointing `replace_generic = true` at
   the whole hall suppresses it deliberately. The obstacle is one square prism to
   `height_m`. Near LOD is a few dozen triangles (the lantern ≈120), far LOD < 80.

10. **Picking the recipe for a tower or church (R06 Low Countries).** The
    `belfry` recipe is also the right silhouette for a free-standing church
    tower (Utrecht Dom, 112 m): a square shaft and a crown, with the surviving
    nave stump left as its own generic record. A single west tower over a nave
    is the `church` recipe (`west_towers_m`; `west_spire = false` for the flat,
    unfinished tops of Ghent St Bavo, Mechelen St Rumbold and Delft Nieuwe
    Kerk); a twin front with one unfinished tower is `cathedral`/`abbey` plus
    `west_tower_side` (Antwerp's north tower at 123 m, the south tower
    omitted). A crossing tower is `cathedral`/`abbey` plus `crossing_m`
    (Haarlem's 78 m vieringtoren), and `west_towers_m = 0` removes the west
    front while keeping the crossing. Before adding an entry near a region
    seam, check `theatres/structures-regions.toml`: `write_landmarks` keeps a
    landmark only when its centre point belongs to the region. Since ownership
    follows the country outline (§4.10), Ypres and Tournai are R06's even though
    their centre cells overlap R05's rectangle; before that rule they were
    skipped. A steel-arch bridge uses `bridge_arch` (item 11).

11. **A steel arch bridge** uses `kind = "bridge_arch"` on a deck way (`osm =
    "way/<n>"`, `width_m`), a closed `man_made=bridge` area (every bridge way whose
    midpoint is inside is suppressed, like Tower Bridge), or a manual line
    (`source = "manual"`, lat/lon of both ends or the centre + `heading_deg` +
    `length_m`; use `replace_generic = false` for a bridge gone from OSM). `height_m`
    is the arch apex above the deck for `style = "through"` (default: the deck hangs
    from two arch ribs at ±(half deck − 0.55 m), three hangers per span and side,
    crown/quarter portal bracing) and the deck height above the arch springing for
    `style = "deck"` (the ribs spring below the deck over the middle 36 % of the
    footprint — clamped to the valley floor — and carry it with spandrel columns;
    Müngsten's main arch). `spans` (default 1) divides the arch into equal spans. Optional
    `towers_m` adds a pair of masonry bridgehead towers above the deck at each end
    (Remagen's 2 × 2 towers). The deck is at the generic bridge deck height
    (+0.55 m). Keep it small: near LOD < 600 triangles, far LOD < 120.
    `LandmarkObstacles` emits one box per deck piece, one per rib segment, one per
    tower and the abutments, and leaves the space between the ribs open. R07
    examples: Remagen (manual, three truss-arch spans, towers), Müngsten (`deck`);
    R06: Arnhem and Nijmegen (through).

12. **A U-boat pen** uses `kind = "pen"` on the closed footprint (spec 0010 R08
    follow-up). Modern OSM maps the Atlantic pens without a height, so the generic
    record is a 5 m slab. `height_m` is the concrete top above the ground (Keroman K3
    ≈ 20 m; Brest, Saint-Nazaire and La Pallice ≈ 18–19 m; K1/K2 are the lower
    1941–42 roofs). Optional `roof_m` is the stepped roof-band thickness (default
    0.2 × `height_m`, the burster layers) and must be below `height_m`. `bays` is the
    number of dark openings evenly spaced on the water side; `water_deg` is that
    side's compass bearing (0 = north, 90 = east), and without it the recipe picks
    the footprint edge whose ground 60 m out is lowest (nearest water). The walls use
    the `industrial` palette row (grey concrete); the recipe is a flat-roofed block,
    not a bunker interior. It is a landmark, so `replace_generic = true` suppresses
    the generic slab. The obstacle is one box to `height_m`; keep the footprint to the
    real pen, not the whole port. Near LOD < 300 triangles, far < 100. An
    authored shell may replace the block through `model` (Bordeaux, R33 round 2:
    the dark concrete mass with the recessed pen mouths and stepped roof, which
    the recipe cannot express); a pen without `model` keeps the recipe and its
    bundle bytes exactly.

### 4.10 Ownership by extract outline (`ownership = "extracts"`)

Rectangles cannot follow borders (spec 0010 P7 follow-up): the France rectangle of
R05 reaches into Belgian West Flanders, and R06's rectangle reaches into Germany while
Dutch Limburg and Twente reach past 6 E. A region that should own only its country's
objects declares:

```toml
[region]
bounds_m = [...]
ownership = "extracts"
```

The ownership area is then `bounds_m` ∩ the union of the Geofabrik `.poly` outlines of
the region's `[osm] extracts` (local metres after reprojection to UTM 30N). Fetch and
pin the outlines like the PBFs:

```bash
python3 tools/mapgen/fetch_structure_sources.py --theatre <id> --repin
```

This adds a `poly` list to `structures.lock.json` (`region`, `file`, `sha256`,
`bytes`) and caches the files in `~/.cache/iron-skies/poly/`. Never commit a `.poly`
or edit one by hand; the pin is what makes a rebuild reproducible.

Object ownership, not cell ownership:

- footprint → `polygon.representative_point()` (never the centroid of a concave
  shape; same lesson as the L2 prism merge);
- road/rail way → the length midpoint (`network.line_midpoint`);
- landmark → its centre.

The first registry region whose ownership area contains the point owns the object.
A region emits only its own objects and writes every cell/block that contains at
least one of them, so a border cell can appear in two bundles with disjoint contents;
the runtime loads every bundle that lists the key (§3 invariant 2). An object in the
border buffer of two extracts is emitted by the earlier region only, which keeps the
first-occurrence dedupe consistent.

Do not add the key to a region that already exists unless you intend to rebuild it:
the absent key must stay byte-identical. Prove a refactor with the fixture digest
(§4.1) and the bounds-only fixture test. `check_structures.py <manifest> --registry
theatres/structures-regions.toml` cross-checks all installed bundles: shared keys are
legal, but one object id emitted by two regions is an issue.

**An ownership clip for far-eastern regions (R17).** A UTM rectangle cannot follow
a latitude. At 27 E the zone-30 convergence makes the envelope of a 43.5–46.5 N /
20–27 E target reach 41.95 N at the south-east corner and 48.11 N at the
north-west corner, so `bounds_m` alone would own all of southern Bulgaria
(Sofia, Plovdiv) and northern Transylvania (Cluj, Oradea) through their country
outlines. `[region] ownership_clip_deg = [west, south, east, north]` intersects
the extract-outline ownership area with that geographic rectangle, projected
with densified edges (`structures_common.geographic_clip_geometry`). Ownership is
still per object and the first registry region still wins; only the region whose
config sets the key changes. Absent key = the old `bounds_m ∩ outlines` area, so
every earlier region stays byte-identical. The R17 build reports its clipped
ownership area in the spec row.

### 4.11 Diagnose era rules without a build (`diagnose_rules.py`)

Tuning a rule used to mean writing a throwaway script that re-read the PBF and
re-implemented the filter. The numbers drifted from the build (an R07 box used a
350 m core in the script against 250 m in the config, and the box centres were never
recorded, so its "before → after" counts cannot be reproduced). Use the tool instead:
it decides footprints with the build's own code path — `build_footprints` (GHSL,
settlement/built density, core distance, landuse, water, neighbours), the ownership
rule, then `apply_era` (every keep/drop reason, the density cap and the
`replace_generic` landmark suppression) — on the region's tile-cache buckets, once
with the current era and once with the baseline. It writes no bundle.

```bash
# any number of 2 km boxes; a ":control" box gates the run
python3 tools/mapgen/diagnose_rules.py --theatre rhine-ruhr-1944 \
    --box 51.025,6.895,chorweiler --box 50.938,6.958,altstadt:control \
    --json r07.json --detail 5 --verify-bundle
# a candidate rule file, measured against the committed rules
python3 tools/mapgen/diagnose_rules.py --theatre rhine-ruhr-1944 \
    --box 51.025,6.895,chorweiler --era /tmp/candidate.toml \
    --baseline tools/mapgen/era/rheinland.toml
```

- **Input** is `~/.cache/iron-skies/tiles/<id>/`, the buckets pass 1 writes, read
  with the build's codec and reused through the build's `buckets.done` key; a missing
  or stale cache re-runs that one bucket pass (never a second PBF reader). Buckets
  are read-only for a diagnosis; only a stale cache is written.
- **Baseline** (default) is the region's era with the opt-in `[drop.*]`/`[bridges]`
  tables removed: `drop.new_towns`, `drop.post_war_estates`,
  `drop.post_war_airports`, `drop.post_war_heritage`, `drop.osm_ways`,
  `drop.osm_relations`, `drop.levels_core`,
  `drop.water_1944`, `drop.reclaimed_land`, `bridges.keep`, `bridges.drop`,
  `bridges.drop_structures`. That is what the region kept before it added those
  tables. `drop.modern_slabs`, `drop.modern_halls`, `keep.military`,
  `ghsl.built_density` and `ghsl.settlement_radius_names` stay in the baseline — they
  are the generic filter or change classification, not a drop class, and stripping
  them moved every R07 control — but `--baseline-strip all` (or `KEY[,KEY]`) removes
  them for an experiment. `--baseline <name|path>` compares against another region's
  rules and `--baseline none` prints the current era only.
- **Output per box**: footprints in the box (membership by the output centroid, the
  point that keys the cell), kept before → after, Δ and %, and the drop reasons
  after; `--detail N` explains the N largest changed footprints (OSM area id, OBB,
  levels, GHSL/settlement/nearest core, before → after reason); the way summary
  (default on, `--no-network` to skip) counts street drops per post-war site and
  bridge drops per rule.
- **Controls**: a box named `NAME:control` must not move. One beyond
  `--control-tolerance` (0.5 %) is printed red and the run exits 1, so a brief can
  gate a rule change on it. `--verify-bundle [DIR]` decodes the built cells of every
  box and requires the "after" kept counts (record and mesh ids) to agree — the check
  that the tool still uses the build's decisions.
- Put the tool's `before → after` into the region row and keep the box centres with
  it (a TOML comment or the row), so the next run reproduces the numbers.

Measured 2026-12-01 on R07 (`rhine-ruhr-1944`, warm cache, 18 boxes of 2 km, 7 tiles
read, a 1.3 h build): **94–106 s** over three runs (landmarks 25 s, decisions 73–80 s,
verify 0.2 s), peak RSS 3.5 GiB, 8/8 controls 0.0 %, and the 72 cells of the boxes hold
the same kept footprint ids as the current-code build (`e0a7ef63…`).

## 5. Era rules guide

### 5.1 Decision order (already implemented — only edit values)

keep (historic/heritage/church/farm/old `start_date`) → drop (tiny, `start_date` > year,
too many levels, modern types above area thresholds, retail/commercial landuse) → GHSL
1975 mask, settlement radius or farmstead cluster → density cap per hectare.

### 5.2 Values by region type

| Setting | Dense old towns (FR, BE, NL, DE, IT) | Britain | Scandinavia / Alps | Eastern Europe / Balkans |
| --- | --- | --- | --- | --- |
| `max_levels` | 6 (Paris 8) | 5 | 4 | 5 (cities), 2 rural |
| `min_area_m2` | 25 | 25 | 20 | 20 |
| `built_fraction` | 0.15 | 0.15 | 0.10 | 0.10 |
| settlement radii (hamlet/village/town/city) | 250/500/900/2500 | 250/500/1000/3000 (London 8000) | 200/400/800/2000 | 300/600/1000/2500 |
| density caps (city/town/village/rural per ha) | 60/40/25/8 | 55/35/20/6 | 40/25/15/4 | 50/30/20/6 |

### 5.3 Known modern things to drop everywhere

Motorways and dual carriageways; supermarkets, retail parks, warehouses > 2,500 m²;
`building=apartments` > 1,800 m² outside historic cores; tower blocks (> `max_levels`);
high-speed rail; trams/light rail built after 1945 (check the city — Amsterdam, Lisbon,
Vienna, Milan, Rome kept trams in 1944: set `railways.keep` to include `tram` there).

**Modern river ships and botels (R16).** OSM maps river cruise ships, botels and
houseboats as building footprints on the water (`building=ship`, `boat` or
`houseboat`; Prague has `Bukanýr`, `Botel Admirál`, `Klára restaurační loď`,
`Botel Racek`, `Botel Marina`, `Botel Vodník`). They are not 1944 structures and
read as a large white hull from the air. Add the three classes to
`[drop] large_modern` with `area_m2 = 0` in a river city; the rule catches a
`building=yes` botel only when it is tagged as one of those classes, so do not add
a broad name rule for "Botel" (it would catch a period hotel).

Two data-driven rules cover the post-war suburbs and business parks that the GHSL 1975
mask cannot see (spec 0009 item 5). **Both are opt-in: without the table a region keeps
the previous output byte for byte.** The OSM reader always carries
`landuse=industrial|railway|port|harbour` now; `[drop] landuse` stays the list of zones
whose buildings are dropped outright (`retail`, `commercial`; R04 drops `retail` only,
because the City of London is mapped `commercial` and the zone rule would erase half of
it — period offices are kept, modern ones fall to the area/levels/slab rules).

**`[drop.modern_slabs]` — post-war apartment bars and towers.** A footprint in
`building = [...]` is dropped when it lies outside the historic core of the nearest
`place=city|town` node and either

- is at least `min_length_m` long (60 m) and has `building:levels >= min_levels` (5), or
- is at least `length_any_levels_m` long (90 m) whatever its (often missing) levels, or
- carries a tag in `level_implied` (`apartments`): a 60 m apartment bar is a slab even
  without levels. This matters: 29 of 33 long Hérouville bars have no levels tag.

`core_radius_m` is keyed by the nearest node's `place` rank. Normandy uses
`city = 2500` (the settlement radius, which keeps Caen's 1948–62 reconstruction) and
`town = 300`. Do **not** copy the 900 m town settlement radius blindly: OSM's
`place=town` node for a 1960s commune (Hérouville) sits in the middle of the ZUP, so a
900 m radius protects the suburb the rule exists to remove; 300 m keeps only the old
village core. Industrial/railway/port zones are excluded from this rule — a long goods
shed is a hall, not a slab. Set `min_levels = 0` or a zero length to disable a branch.
When adding a region, run `diagnose_rules.py` first (§4.11) and cite the sample in a
TOML comment; do not force the rule where apartment bars and period blocks cannot be
separated by tag + length + distance from the core.

**`min_height_m` — the tower branch (Paris, spec 0010 R03).** A few post-war towers carry
a mapped `height` but no `building:levels`, so the levels cap misses them (La Défense's
Tour Aurore: `building=tower`, `height=110`, no levels, 42 × 24 m plan) and their plan is
too short for the length branches. Setting `min_height_m = 30` makes any listed
`building` with a mapped height at or above 30 m outside the historic core a slab. It is
opt-in (`0`/absent = off) and only runs after the building/landuse/core tests, so period
churches and works keep their `[keep]` protection. Add the tag classes that carry the
towers (`tower`, `office`) to the table's `building` list, and check the control boxes:
Paris Cité 0 %, Opéra −0.2 %, Montmartre −1.0 %, Versailles −1.6 % (all < 2 %).

**Paris core radii.** The city radius must cover the 20 arrondissements (6,500 m from
the Paris `place=city` node; the outer boulevards are 6.0–6.4 km from Notre-Dame), and
the town radius must be narrower than the Normandy settlement radius or the 1960s
estates survive: Sarcelles' bars lie 660–880 m from the town node, so `town = 600`
keeps the old village core and drops 42 slabs, while `town = 900` drops 11. With this
pair the diagnosed 2 km boxes go La Défense 2,028 → 1,952 kept, Sarcelles 2,886 →
2,830, Créteil 1,189 → 1,098, Paris Nord 2 160 → 130; controls < 2 %. The nearest
city/town node rule means a Paris neighbourhood closer to a suburban town node than to
the Paris node is judged against that town's 600 m core (Montmartre loses 1.0 % of long
bars); that is the accepted trade-off, not a reason to widen the town radius.

**Bridge era rules (`[bridges]`, spec 0010 R03).** Modern bridges often have no date
on the deck way: the date sits on an enclosing `man_made=bridge` area or a `type=bridge`
relation, and OSM sometimes omits the date altogether. The network reader therefore
copies `start_date`/`opening_date` from an intersecting bridge area (intersection, not
midpoint: a deck may be mapped in sections, as at Brotonne) or from a bridge relation
that lists the way, before `classify_way` applies the era year; this drops Tancarville
(1959) and the Normandie decks (1995, already motorway/dual-carriageway drops). For a
modern bridge with no date anywhere, `[bridges] drop_structures = ["cable-stayed",
"extradosed"]` drops the deck and it inherits that structure from its area when the way
lacks one: Brotonne (1977) is primary with no date, so only the structure identifies
it. Do not add `suspension` — it is a period technology.

**`[drop.modern_halls]` — large single-storey business-park boxes.** A footprint at or
above `min_area_m2` (2,500 m², playbook §5.3) is dropped when its centroid lies in one of
`landuse = [...]` (`industrial`, `commercial`, `retail`) **or** its `building` tag is in
`building = [...]` (`industrial`, `warehouse`, `commercial`, `retail`). Escape hatches,
in this order: any key in `keep_tags` (`railway`, so goods sheds/stations survive),
`keep_landuse` (`railway`, `port`, `harbour`), `man_made` in `keep_man_made` (`works`)
with a `start_date` at or before the era year, and `keep_name_contains` (`Moulin`,
`Gare`, `Usine`). `historic`, `heritage` and old `start_date` are already kept by
`[keep]`. A hall that qualifies for an escape is also exempt from the overlapping
`large_modern` area thresholds, but still goes through the GHSL/settlement rules.
Other regions copy the table and choose their own threshold/escape names; a region
whose ports or works are mapped differently adds the tags there rather than in code.
R11 adds `aeroway` to `keep_tags`, so every mapped wartime hangar/apron building
escapes the hall rule while the `[drop.post_war_airports]` circles still remove
modern terminals. The same table also carries R11's named works escapes
(Rolls-Royce, Castle Bromwich, Don Valley, Barrow, Albert Dock).

**U-boat bunkers (`[keep] military`, R08).** A 1944 submarine pen is a huge concrete
hall in a port/industrial zone, so the modern-hall and slab rules would remove it if
it were tagged `building=yes`. The R08 era files therefore add `bunker` to
`[keep] building` and `man_made` and a new opt-in `[keep] military = ["bunker"]`
(the code reads the list; absent = off, so earlier regions are byte-identical).
Lorient Keroman 1–3 carry `building=bunker` + `military=bunker`, and Brest's Base
sous-marine is `building=yes` + `historic=bunker` (already kept by `[keep] tags`).
Do not rely on `keep_landuse=port` alone: a pen mapped outside a landuse polygon
would then be a slab.

**`[drop.post_war_heritage]` — modern listed buildings (R07).** A post-war
building that carries `heritage`/`historic` is protected by `[keep]` before any
modern rule, so a 1970s government tower survives forever: Bonn's 1969 Langer
Eugen (115 m, 30 storeys, `building=government` + `heritage`) is the diagnosed
case. This opt-in table runs **before** `[keep]`, like the water rule, but only
inside its circles and only for footprints whose `building:levels` reaches
`min_levels` (5) or whose mapped `height` reaches `min_height_m` (30 m) and
whose `building` is in the table's list; `keep_building` protects a listed
church/farm inside the circle. It drops the high-rise without touching the
2–3 storey Gronau villas or the 1949 provisional parliament. Absent table =
off (R01–R06 byte-identical). Cite the diagnosis circle in a TOML comment and
do not use it for a whole city core.

**`[drop] osm_ways` / `osm_relations` — specific diagnosed post-war buildings.**
Opt-in lists under `[drop]` (`osm_ways = [...]`, `osm_relations = [...]`);
absent or empty = off, so regions without the keys stay byte-identical. Use
real, human-checkable OSM way and relation ids (`openstreetmap.org/way/<id>` or
`/relation/<id>`), not libosmium's shifted area ids: `build_structures` decodes
`footprint_id = (area_id << 3) | ring_index` via `area_id = footprint_id >> 3`,
where `(area_id & 1) == 0` is a closed way (`way_id = area_id >> 1`) and
`(area_id & 1) == 1` is a multipolygon relation (`relation_id = area_id >> 1`),
matching every outer ring of the object (`diagnose_rules.py --detail` prints
both `osmArea` and `way/<id>`/`relation/<id>`). The rule runs **before**
`[keep]` (and before `[drop.post_war_heritage]`, after `tiny` and
`water_1944`/`reclaimed_land`), with drop reasons `osm_way` and `osm_relation`,
so it removes rebuilt churches (`amenity=place_of_worship`), modern memorials
(`historic=memorial`) and mis-dated replicas that `[keep]` would otherwise
protect. **Last resort only:** use it for individual diagnosed post-war or
demolished-and-rebuilt buildings that no generic tag, date or site circle can
reach without collateral damage (e.g. Kyiv's 1997–99 rebuild of St Michael's
Cathedral beside its surviving 1713 Refectory Church, or Brest Fortress's 1971
104.5 m Bayonet obelisk); always cite dates, historical sources and pinned PBF
verification in a TOML comment. **Repin caveat:** verify every listed id against
the pinned PBF, and re-check the list with `diagnose_rules.py` after any
`--repin` — OSM contributors occasionally split, merge or convert a closed way
into a multipolygon relation (or vice versa), which changes the id or moves it
between `osm_ways` and `osm_relations`.

**`[drop.new_towns]` — post-war new towns (R04).** The Mark I/II new towns are the one
mass that the other rules cannot separate: they are low-rise, inside the 1975 GHSL mask,
and OSM almost never dates their houses (R04 diagnosis: 2 km boxes at Crawley, Harlow,
Stevenage, Basildon and Bracknell have `start_date` on well under 5 % of footprints, and
the housing is `building=house`/`yes`, exactly like the 1930s suburb that must stay).
The rule is data-driven. Each entry is the **old** settlement (`lat`/`lon`) around which
the new town was built, with `radius_m` (covers the post-war development) and
`keep_core_m` (the pre-war high street/village that survives): a footprint inside
`radius_m` is dropped unless it is inside a `keep_core_m` of **any** entry. `[keep]`
still protects churches, heritage and dated pre-war buildings. Entries are WGS84
lat/lon, projected once per build like the OSM geometry (`prepare_era_sites`).
Absent table = rule off. Give one entry per old settlement core a new town absorbed
(Basildon absorbed Laindon and Pitsea; Crawley absorbed Ifield and Three Bridges — a
**core-only** entry, `radius_m == keep_core_m`, protects such a core inside a wider
circle while dropping nothing of its own). Never list a garden city whose fabric is
pre-war (Welwyn Garden City, designated 1948 but built from 1920; Letchworth 1903).

**New-town streets (R04 follow-up).** Dropping the houses alone left the post-war
lane grid drawn over empty ground (`r04-crawley-after.jpg`). The same sites therefore
also drop a way whose midpoint lies in a `new_towns`/`post_war_estates` circle outside
every `keep_core_m` when its `highway` is residential-scale: `residential`,
`living_street`, `service`, `unclassified`, `footway`, `cycleway`. `primary`,
`secondary`, `tertiary` and `trunk` (the old through roads) and any way with a pre-1945
`start_date`/`opening_date` stay — a dated pre-war road may cross a site without being
part of its grid. The rules are opt-in with the tables; a region without them is
byte-identical. Report the drops per site (they are in the build's
`network.street_drops`, not only in the truncated `dropped` counter).


**`[drop.post_war_estates]` — post-war overspill estates (R04).** The same circles and
the same rule as new towns, for council/overspill estates with **no** old settlement
inside them: Thamesmead (1967) was Erith marshes in 1944, and the generic rules kept
3,350 low-rise 1970s houses in its 2 km box, 2,489 of them classified as farmhouses.
Set `keep_core_m = 0` for the estate itself and add a core-only entry for each nearby
pre-war village (Abbey Wood). Estate blocks that are long bars are already `slab`;
this table is for the low-rise house fabric. Absent table = off. R11 also uses the
same circles for the post-1958 M1/M6/M4 service areas: the motorway carriageways and
slip roads already fall to the road class, but the hotels, restaurants and lodges are
ordinary `building=...` masses, so a tight circle is the only data-driven way to
remove them. The manifest reason is `estate`; the pipeline has no separate service
kind.

**`[drop.post_war_airports]` — airports that did not exist in 1944 (R04).** The same
circle mechanism and the same opt-in rule, but narrower: it drops only footprints whose
`aeroway` tag is in the table's `aeroway` list (default `terminal`, `hangar`) or whose
`building` is `hangar`. An optional `building` list adds countries that map the terminal
mass without `aeroway` (R10: Munich MUC and Vienna Schwechat use
`building=transportation`); absent = only `hangar`, so earlier regions are
byte-identical.
The wartime RAF stations are the game's bases and must survive,
so they are never listed (Biggin Hill, Kenley, Northolt, Hornchurch, Southend, Stansted,
Luton, Manston, Tangmere, Westhampnett, …); the villages inside an airport circle
(Longford, Harmondsworth, Sipson at Heathrow) carry no `aeroway` tag and stay.
`keep_name_contains` protects a genuine pre-war building by name (Gatwick's 1936
Beehive terminal is already kept by its `heritage` tag and has no `aeroway` tag;
the name rule is a second line of defence). Absent table = off.

**`[drop.water_1944]` — land that was water in June 1944 (R06).** Opt-in; without the
table a region is byte-identical. A footprint's `representative_point()` or a non-bridge
way's midpoint is tested against the shared polder/water mask
`game/assets/water/polder-mask.json` (the same file the runtime and `HeightSource` use):
class 2 is 1944 water, class 1 is land (including negative polder heights), and an
unknown cell falls back to `height <= fallback_height_m` (0.5 m). The mask's two era
overrides make Eastern/Southern Flevoland and the Markerwaard water in 1944, so Almere,
Lelystad and Dronten are dropped even though the modern WBM calls them land; class-2
modern water (sea, lakes, rivers) also drops houseboats and mapping errors. The rule runs
before `[keep]`, so a Flevoland `building=farm` cannot survive through the farm
protection. Bridges are exempt (the Moerdijk, Arnhem and Nijmegen decks cross 1944 water),
as are pre-1945 dated structures and `keep_name_contains` names — the Afsluitdijk (1932)
is a causeway whose 125 m WBM cells read water. In R06 the same rule also drops the
post-war polder road/rail grid (a non-bridge way whose midpoint is on 1944 water). Report
`water_1944` in the dropped counts and the before/after box counts.

**`[drop.reclaimed_land]` — post-war reclaimed land (R06).** Opt-in circles in WGS84
lat/lon (projected once by `prepare_era_sites`). A footprint or way whose
representative/midpoint lies inside a circle is dropped with reason `reclaimed_land`;
unlike `water_1944` there is no bridge exemption, because no 1944 bridge stood on land
that did not exist. This table is for places the modern WBM correctly calls land, so the
water rule cannot see them: R06 lists the Maasvlakte/Europoort (open North Sea until
1964–73) and Neeltje Jans/Delta works (a sandbank enlarged for the Oosterscheldekering in
the 1970s–80s). Justify every entry in a TOML comment; do not hand-edit the shared mask
to encode 20th-century reclamation history.

**`[bridges] keep` — same-site pre-war bridges (R06).** A bridge rebuilt on its pre-war
piers is still the 1944 crossing even when the modern OSM way carries a post-war
`start_date` (Arnhem's 1948 John Frost Bridge replaces the 1935 Rijnbrug on the same
piers). List the OSM way id(s) in the era file with a comment naming the pre-war bridge;
`classify_way` then ignores the `start_date` and `drop_structures` drops for those ids
only. Absent list = off. Never list a new crossing whose site did not carry a bridge in
1944.

**`[bridges] drop` — undated post-war crossings (R21).** The inverse list, for a
post-war bridge OSM gives no date and no usable structure tag anywhere (deck or
`man_made=bridge` area), so neither the inherited-date rule nor `drop_structures`
can see it: Luxembourg's 1966 Grand Duchess Charlotte Bridge is an undated
`primary` deck over a `man_made=bridge` area with `bridge:structure=beam`. List
the deck way ids in the era file with a comment naming the post-war bridge;
`classify_way` drops them (`bridge_drop`) unless the same id is also in `keep`.
Absent list = off.

**`[drop.levels_core]` — a higher storey cap in one city's core (R04).** `max_levels`
is regional. Britain is 5 (playbook §5.2), but inner London's period stock is 6-8
storeys, while the region's other cathedral cities (Canterbury, Chichester, Winchester,
Oxford) must keep 5 or a 1920s bank's `building:levels=7` rebuild survives. The table
raises the cap to its `max_levels` only for footprints whose nearest `place=city|town`
node **name** is in `names` and lies within `radius_m`; the flat `max_levels` applies
everywhere else. Keyed by name rather than rank so it cannot leak to other
`place=city` nodes. Absent table = off.

**`[ghsl] settlement_radius_names` — one place node's radius by name (R04).** The
settlement radius is keyed by rank, so a region with one metropolis and many small
cathedral cities cannot give the metropolis its playbook radius without swallowing the
villages around the others. The table overrides the radius of the place node whose OSM
name matches, e.g. `{ London = 8000 }`: 8,000 m reaches Clapham, Camberwell and the Isle
of Dogs, so the inner suburbs classify as a city (terraces, mansion blocks, the city
density cap) instead of rural (`farmhouse`/`barn`). The 1975 mask already keeps the
built-up area either way — this is about `settlement`, which drives `classify()` and
the density cap. Absent table = rank radii only.

**`[ghsl.built_density]` — settlement class from built-up density (R04 follow-up).** A
radius keyed to a `place` node cannot cover a conurbation that grew past it: the 1944
London fabric at Edgware, Kingston, Bromley and Ilford is 11–16 km from Charing Cross,
so it classified as rural and rendered as farmhouse/barn even though the 1975 GHSL mask
keeps every footprint. The rule samples the mean GHS-BUILT-S fraction around the
footprint (a `radius_m` half-width square at `step_m`, e.g. 3×3 at ±400 m) and raises
`rural` to `town` at `town_fraction` and to `city` at `city_fraction`. It only raises
the class, never lowers it. Diagnose before choosing the threshold: the R04 2 km boxes
read 0.40–0.50 at all six outer-London sites and 0.02–0.09 at the rural controls
(Chilham, Shere, Turville), so 0.30 is a clean separation. A neighbourhood mean, not a
single cell, is what makes it generic: one dense GHS cell in a village square must not
turn the village urban. Absent table = off (other regions byte-identical).


#### Opt-in period housing (`[fill]`, spec 0010 P9)

Add a top-level `[fill]` to the era file or to one region's `structures.toml`
(the region table replaces the era table). Without it, the builder does not
read fill-only OSM features or emit procedural records.

```toml
[fill]
mode = "dropped"
fill_after = ["estates", "levels"]
frontage_m = [8, 14]
depth_m = [10, 16]
setback_m = [2, 5]
storeys = [1, 2]
archetypes = ["house", "house", "townhouse"]
max_cell_records = 1500
max_cell_triangles = 24000
```

`dropped` normally uses `estates` (`drop.post_war_estates`) and/or `new_towns`
(`drop.new_towns`) to define where it is allowed. It needs an actual discard
with a listed reason within `drop_distance_m` (default 35 m); `levels` and
`start_date` are evidence inside the chosen circles, never global fill
triggers. A site inherits `fill` from its table (default `true` for a selected
table) and can override it. Set the table to `fill = false` and mark only
reviewed sites `fill = true` when other sites represent airports, greenfields
or rubble. Warsaw Muranów and Narva explicitly opt out. A protected old core
or an excluded circle wins over any overlapping fill circle.
Set `keep_estate_streets = true` only where the street layout predates the
replacement buildings. It bypasses the estate street drop for enabled
sites; dated modern roads and streets in overlapping excluded sites still
follow the normal network rules.

Use `[[fill.landuse_sites]]` (`name`, `lat`, `lon`, `radius_m`) only for
reviewed historic mixed-use neighbourhoods mistakenly blanked by current
retail/commercial zoning. The whole plot must lie in the circle near an
actual commercial/retail land-use discard. This does not override parks,
protected sites, industry or water. Do not add these sites to the estate drop
rules: restoring houses must not remove the old streets or kept buildings.

For urban districts, `block_coverage` enables perimeter plots on closed
retained street blocks. Fit frontages with 1–3 m gaps on all usable edges,
then continue into the interior only toward the specified total footprint
fraction (including retained houses), leaving courtyards. Measure comparable
nearby era-kept blocks to choose the target. Where the street graph does not
close a block, use roadside plots instead.

For `mode = "sparse"`, omit `fill_after`. A plot must lie within the era's
settlement radius of a `city`, `town`, `village` or `hamlet` node. The 100 m
local patch containing the plot must have a GHSL 1975 source pixel above
`ghsl_fraction` (default 0.20) and unioned mapped OSM footprint area below
`osm_ratio` (default 0.20) times that pixel's implied built area. Modern
estate, new-town and other protected drop circles are not sparse candidates.

Both modes use the sides of retained residential-scale streets; `setback_m`
is measured from the road edge. Whole plots must miss mapped water, rail,
parks, incompatible land use, landmarks and retained buildings. Heights and
the water correction mask protect the shore. Repeat an archetype name in
`archetypes` to increase its weight. Era roof defaults and the bundle palette
still apply. The cell ceilings account for the real records already present;
added houses are ordinary near-LOD instances (`FLAG_PROCEDURAL`), not far
block massing. `counts.procedural` reports the number added. Check disabled
and enabled bundles and fly matched paths over the fill cells before changing
regional defaults.

### 5.4 Sanity ranges after a build (investigate outside these)

Kept 55–85 % of footprints. House+farmhouse 55–80 % of archetypes in rural regions,
townhouse+apartment ≥ 25 % in city regions. Churches roughly 1 per 300–1,500 buildings
in Catholic/Lutheran regions. Bridges: tens per 1,000 km² in river country.

## 6. Architectural reference (palettes and roofs)

Use these when writing palettes and region archetype defaults. Colours are sRGB 0–1;
pitches in degrees. "Roof mix" is the default draw order for untagged houses.

| Region | Walls | Roofs | House pitch | Roof mix (house) | Notes |
| --- | --- | --- | --- | --- | --- |
| Normandy (done) | Caen limestone .80/.76/.66, whitewash, colombage infill | slate, red-brown tile, thatch | 42–55 | gable, gable, hip | half-timber style 5 on farms |
| Brittany | granite .55/.53/.50, whitewash | dark slate .22/.23/.26 | 45–55 | gable | chimneys on gable ends |
| Paris / Île-de-France | Haussmann limestone .82/.78/.68, plaster | zinc grey .55/.57/.58, slate | 30–45 (mansard) | mansard, mansard, hip | 6–7 storeys, `max_levels` 8 |
| Northern France, Flanders, Belgium | red brick .55/.30/.22, white paint | red/orange tile .60/.32/.20, slate | 40–50 | gable, gable, hip | mining towns: terraces |
| Netherlands | dark red-brown brick .45/.25/.20 | orange tile .66/.36/.22, slate | 45–55 | gable (step-gable in cities) | windmills common |
| England (south, Midlands) | red brick .58/.33/.25, render .80/.78/.72 | slate .30/.31/.34, clay tile .52/.30/.22 | 35–45 | gable, hip, gable | terraces; thatch in villages |
| Cotswolds / stone belt | honey stone .78/.68/.48 | stone slate .45/.42/.38 | 45–55 | gable | |
| Scotland, Wales | grey granite/whin .50/.50/.50, harling .82/.80/.75 | slate .26/.27/.30 | 40–45 | gable | |
| North Germany, Denmark | red brick .56/.28/.20 | red tile .58/.27/.18, thatch | 45–55 | gable, half-hip | brick Gothic churches |
| Central/south Germany, Alsace | plaster .85/.82/.74, half-timber | red/brown tile .55/.28/.20 | 50–60 | gable, half-hip | style 5 widely |
| Alps (CH, AT, Bavaria) | plaster lower, timber upper .45/.33/.22 | grey shingle .40/.38/.35, tile | 20–30 | gable (wide) | large overhangs |
| Italy, Provence, Corsica | ochre/sienna stucco .80/.62/.42, stone | terracotta .66/.38/.25 | 18–25 | hip, gable, flat | campanile towers |
| Spain, Portugal | whitewash .90/.88/.84 | terracotta .66/.40/.27 | 15–25 | hip, flat | |
| Scandinavia | painted wood: falu red .55/.20/.16, ochre, white | black/red tile, turf (rural) | 30–40 | gable | wooden churches |
| Poland, Baltic, Belarus, Ukraine | brick towns; rural wood .45/.36/.27 | thatch, shingle, tin .55/.56/.55 | 40–55 | gable | sparse OSM → procedural fill |
| Balkans, Greece | stone .65/.60/.52, whitewash | terracotta, stone slab | 20–30 | hip | |

Window styles (palette `style`): 0 none, 1 house + shutters, 2 town (tall), 3 church,
4 industrial, 5 half-timber, 6 small farm openings.

## 7. Lessons already paid for

- Repo TOML must be **TOML 1.0**: CI's Python rejects multi-line inline tables
  (`key = {` + newline) that a newer local Python accepts. Keep inline tables on one
  line or use a `[table]`; `tests/python/test_toml_compat.py` enforces it.
- The `source_color` hint is not applied to shader uniform **arrays** → everything
  looked washed out. Convert in the shader.
- `E` is a reserved constant in Godot shaders.
- The headless dummy renderer stores no MultiMesh data — skip read-back checks there.
- Multipolygon buildings with several outer rings share one OSM id → fold the ring
  index into the ID (the checker caught it).
- Simplified straight roads can be one multi-kilometre segment → `split_line`
  subdivides inside segments.
- The continental far base mesh covered valley floors and hid everything draped
  (fixed with `near_cutout` in `terrain.gdshader`). If geometry vanishes in a basin,
  suspect terrain first.
- Uploading a block's whole road mesh in one frame cost 11 ms → split uploads.
- `grep -v '^\s*\['` hides the `[takeoff]` result lines — grep for the verdict instead.
- Screenshots taken 1–2 s after spawn may precede streaming; check `structPending`.
- An OSM envelope is not a building width or a model fit score: Notre-Dame's
  envelope includes its off-centre south sacristy, and the Eiffel ring includes
  the empty space between piers. Compare actual projected triangles to the ring
  and preserve surveyed proportions inside the fitted plan.
- Authored landmark visibility is independent of the legacy 12 km creation
  radius. Check a distant spawn, not only a flight that already loaded the model.
  Record the camera FOV and weather: Eiffel's far mesh loads at 28–39 km, but
  the taper and open feet read at 28 km only with magnification in the test haze.
- Build skyline LODs from the silhouette, not from small decorative parts.
  At 720p/70° a 2 m chord covers 0.21 px at 5 km and 0.05 px at 20 km.
  Close sub-pixel openwork into the main taper, keep meaningful negative spaces,
  and compare at full flight framing. Pixel measurements or enlarged insets
  diagnose missing features; they do not count as recognition at normal FOV.
- For generic buildings or trees inside an authored precinct, use a tight opt-in polygon in
  `game/assets/landmarks/precincts.tres`. Coordinates are Blender plan metres
  divided by the same two extents used in the GLB exporter. This requires no
  terrain rebuild: matching buildings disappear from both rendering and collision.
  Trees are visual only.
- The minimum perimeter height buried Notre-Dame's west portals; the maximum
  exposed a tall, blank foundation. Ground the rigid mesh at the west entrance
  with an authored `Grade` point. Inspect the base from both sides.
- The landmark loop's tile reuse needs an existing compatible bucket/done cache.
  An installed bundle alone is not a warm cache; for render-only changes without
  footprint or suppression edits, the guarded `--landmarks-only` path can validate
  the placement in that bundle without rewriting its cells or blocks.
- A tower ring can anchor the entire hall without fitting the hall: Bruges and
  Brussels use that envelope as a unit conversion, then lay out their wings in
  metres. Check the adjoining installed cell footprints before placing those
  wings. Report the full-plan IoU against the pinned ring as measured, and say
  which precincts lie outside it; don't expand the suppression ring just to
  improve the score.
- Judge masonry palettes in the engine, not by reading the material RGB alone.
  Amiens's first pass read like clean white stone under the clear-weather sun.
  Compare the sunny and shaded sides, and distinguish monochrome tonal evidence,
  period colour evidence, and a material-based colour estimate in the record.
- Review a precinct against the actual streamed water. An authored flat canal
  surface at Chambord made a second disconnected patch beside the hydrography.
  Keep the masonry revetment in the GLB and leave the water to the terrain.
- Check the existing cell and block geometry before choosing `replace_generic`.
  The Arc's old solid building filled the new vault, and Garnier's generic shell
  covered its loggia. Fix those overlaps in the normal build, not in the GLB or
  by editing an installed cell.
- A `replace_generic` ring can miss its own generic record if its centroid
  falls in an exterior notch. For Invalides, inspect the surviving record
  centres, use a measured manual box that excludes neighbouring records, and
  verify the OSM fit with the original relation ring and the final transform.
- Report the enclosure being measured. The Arc's ring includes the apron;
  Invalides' ring encloses service courts, so the exterior-ring score also
  penalizes the open space intentionally left by the authored ranges.
- For a terrain-spanning landmark, a `Grade` marker supplies one vertical
  datum, not a conforming ground surface. Sample the wall turns in world
  coordinates and bury the skirt between those samples. A visual overlay does
  not extend the OSM suppression ring: Mont-Saint-Michel's church ring cannot
  suppress generic village roofs, and Dover's precinct ring is not its masonry
  footprint. Check both effects in-engine rather than adjusting the mesh to
  improve the whole-asset IoU.
- Review coastal navigation marks from low over water as well as from above.
  At distance, terrain and vegetation can hide the lower walls even when
  their DEM fit is correct. Record camera height and FOV with the capture;
  a silhouette that reads at 25° does not establish visibility at normal FOV.
- A concave footprint's centroid can lie outside the polygon (L-shape notch): never use
  the centroid for point-in-polygon membership; use `representative_point()` (fixed in
  `build_blocks`).
- Block files deliberately repeat some cell record IDs (church towers carried for the
  far band): IDs are unique per product (cells, blocks), not across the bundle.
- A single pyosmium `sparse_file_array` location index **cannot be reused across
  several PBFs**: each `FileProcessor` truncates/rebuilds it, and the second
  extract's node ids can fall outside the array built for the first. R06's Delft
  2 km box saw 14,335 buildings with an in-memory index and only 1,525 with the
  shared disk index. Create and delete one index per extract (R06 fix in
  `read_osm`, `_bucket_stream` and `read_ways`; the fixture test forces
  `LOCATION_INDEX_THRESHOLD_BYTES = 0` over the split extracts).
- **Rectangles cannot follow borders.** R05's France rectangle owned Belgian West
  Flanders, so Ypres, Poperinge, Kortrijk, Veurne, Tournai and half of Menen had no
  buildings at all (R05's France extract contains no Belgian objects). R06's
  rectangle reached 7.2 E and would have owned Aachen, Mönchengladbach, Düsseldorf,
  Duisburg, Essen, Cologne, Kleve and Dortmund without any German data. Ownership
  must be per object inside the extract's own outline (`ownership = "extracts"`,
  §4.10); never "fix" a border by moving the rectangle, because Dutch Limburg and
  Twente reach past 6 E and no rectangle separates them from Germany. A cell/block
  key may then legitimately appear in several bundles, and the runtime must load
  every entry (spec 0010 P7 follow-up), not keep the first.
- **Every baked input belongs in the tile key.** `ghsl` and `heights` were computed by
  `build()` but omitted from the tile key, so changing the height source or GHSL silently
  reused stale elevations and era masks. A cache is only safe when every input that reaches
  the bytes is keyed; test each one by changing it in isolation.
- **Hash code semantics, not source bytes.** Hashing raw bytes rebuilds a country for a
  comment. Hash the AST with docstrings stripped and add an explicit `OUTPUT_VERSION` for
  changes outside the hashed modules; keep `CODE_FILES` complete (the tile path imports
  `water_mask.py` too).
- **Key landmarks per tile, not globally.** A global `landmarks.toml` hash rebuilt every
  tile for one landmark edit, and including it in the bucket key re-read the whole PBF
  (France: ~55 min). Select only the `replace_generic`/bridge-suppression landmarks whose
  ring intersects the tile's decision area, and leave landmarks out of the bucket key.
- **Diagnose with the tool, not a throwaway script.** Each region task's ad-hoc
  diagnosis script re-implemented the filter, so its numbers drifted from the build
  (an R07 estate box used a 350 m core against the config's 250 m) and its box
  centres were never recorded, which makes the old "before → after" counts
  irreproducible. `tools/mapgen/diagnose_rules.py` (§4.11) uses the build's own
  decision path and bucket cache, reports the drop reason per footprint change and
  fails the run when a control box moves — which is what catches a rule that reaches
  old-town fabric. Use `--verify-bundle` after a build: it is the proof that the
  diagnosis and the cells agree.
- **Tiled is the default now; `--force` is not a change detector.** The keys rebuild
  exactly the affected tiles and print why. Use `--force` only after a new PBF pin or an
  `OUTPUT_VERSION` bump, never for an ordinary edit.
- **Bridge model overrides do not own bridge suppression.** Tower Bridge proved that
  the offline `landmark_ring_bridge_ways` decision must stay independent of the
  `model` field; a missing GLB must remove only the authored render, never re-enable
  the generic deck. Compound sites likewise need separate placements when their
  fallback recipes are separate.
- **Compare like footprints.** A Belfort tower ring or a castle curtain ring is
  not the plan of the attached hall or the keep and ward. Report the measured
  ensemble-vs-anchor IoU and identify the other rings used for placement. Do
  not enlarge a suppression footprint to make the metric pass.
- **Inspect open water crossings from both banks.** Chenonceau's piers and
  arches let streamed water show through; a shaded or tree-blocked reverse
  view alone cannot verify that. Review from a higher second pose if needed,
  without adding a water surface to the GLB or clearing unrelated trees.
- **Framing is part of a skyline check.** Record the approach bearing and
  camera altitude as well as range and FOV. A ridge silhouette reads differently
  against the sky and against the ground. Judge recognisability at the normal
  frame size; use crops only to diagnose what was drawn.
- **A ship is not a building.** OSM maps modern river cruise ships, botels and
  houseboats as `building=ship|boat|houseboat` polygons on the water; the generic
  pipeline draws the hull as a white-roofed building. Add the three classes to
  `[drop] large_modern` with `area_m2 = 0` (R16 Prague/Wrocław, 93 hulls). The R16
  review caught it as a large white slab at the Vltava; inspect the river in a city
  pose before accepting a region.
- **A UTM edge is not a WGS84 parallel.** `Theatre.wgs84_bounds()` sampled only the
  rectangle corners (and the origin axes), so the OSM read filter used a box that was
  too low on the north edge: the R19 north edge reaches 58.813 N at local east
  -192 km, above both corners (58.750 N west, 58.771 N east). The old east bound
  happened to sample a high enough corner; after the east extension the bucket pass
  dropped the Cape Wrath bulge (432 records in 9 cells, 4 cells gone). Sample the
  whole edge with a small margin; the corrected box is also a tighter superset and
  cut the R19 bucket from 1,150.7 to 546.8 MiB (the origin-axis samples had read
  southern England). Test with 256 edge samples (`RegionConfigTests`).

