# 0010 — World structures across Europe

**Status:** proposed (starts when spec 0009 steps 13–15 are done; P1–P8 may start now)
**Updated:** 2026-12-02
**Area:** tools, terrain, rendering, packaging

## Goal

Bring the Normandy level of detail — 1944-filtered buildings with roofs and facades,
roads, railways, bridges, dams and landmarks, streamed with distance LOD — to the whole
`europe-1944` theatre. Two tiers: **Tier A** (full detail) for every region where
missions fly low; **Tier B** (major roads, main railways, merged town blocks, landmarks)
everywhere else, so no part of the continent is empty from 1–3 km up. The work is long,
so it is split into small, independent sub-tasks that any agent can resume from this
file and the [playbook](../structures-playbook.md).

## Conventions (resolved 2026-11-28, review before P2)

- **Region directory = theatre directory.** There is no `regions/` tree. A region's
  inputs live in `theatres/<id>/structures.toml` and `theatres/<id>/structures.lock.json`
  (as Normandy does today). A region without its own terrain has a `theatres/<id>/`
  directory holding only these two files.
- **Region id = theatre-style id with the year**, e.g. `normandy-1944`, `paris-1944`
  (column *Id* in the region table). The id keys the config directory, the bundle
  directory, the package name and the CLI flag. Era (`era = "normandy"`) and palette
  (`palette = "normandy"`) are separate, year-less keys that several regions may share.
  New ids must not collide with terrain theatre ids (`ls theatres/`); `normandy-1944` is
  the one id that is both.
- **CLI flag stays `--theatre <id>`** for fetch, build and checks. No `--region` alias.
- **Bundle path stays `game/assets/terrain/<id>/structures/`** (manifest, `cells/`,
  `blocks/`). There is no `structures-<id>` directory; packages are named
  `structures-<id>.tar.xz`. `TheatreCatalog` only lists ids with a `meta.json`, so a
  structures-only directory is harmless.
- **Ownership of overlapping rectangles:** `theatres/structures-regions.toml` (created in
  P2) lists region ids in priority order only; each region's snapped bounds live in its
  own `structures.toml`. With no `[region] ownership` key (today's rule), a cell or block
  belongs to the first region whose bounds contain its south-west corner (west/south
  inclusive, east/north exclusive); a build skips cells and blocks owned by an earlier
  region. Order = the region table order (R01 first). `ownership = "extracts"` (spec
  0010 P7 follow-up, 2026-11-30) replaces the rectangle with `bounds_m` ∩ the Geofabrik
  `.poly` outlines of the region's extracts and makes ownership **per object**
  (footprint representative point / way midpoint / landmark centre). A region then
  writes every cell/block containing an object it owns; the same key may appear in
  several bundles with disjoint contents, and the runtime loads them all.

## Current state

- Reference implementation: [spec 0009](0009-world-structures-normandy.md) — Normandy
  44 km square, steps 1–12 done: pipeline (`tools/mapgen/build_structures.py`,
  `network.py`, `fetch_structure_sources.py`, `structures_common.py` format v2),
  checker, 27 unit tests, runtime (`StructureStreamer`, `StructureKit`,
  `StructureNetwork`, `structure.gdshader`, `network.gdshader`).
- Measured density: Normandy 254k footprints → 177k kept, 30k road/rail ways, 425
  bridges; bundle 8.0 MiB for 1,936 km² ≈ **4.2 KiB/km²**.
- Limits of the current code for a continent: one theatre heightmap per bundle; the
  whole region is held in memory (fine to ~100k km², not for France); one bundle
  directory per theatre; no procedural fill where OSM is sparse; structure bundles are
  packaged as optional downloads (P8).
- Approach and recipes: [`docs/structures-playbook.md`](../structures-playbook.md).

## Requirements and constraints

- **Budgets per frame** unchanged (playbook §3, invariant 7; architecture doc): streaming
  ≤ 1.5 ms average, ≤ 4 ms worst, 0 hitches; GTX 1060 target.
- **Size:** Tier A ≤ 6 KiB/km² compressed; Tier B ≤ 0.15 KiB/km² (≈ 1.5 GiB for the
  continent, to be validated by C1). Every region is an optional download; the
  minimal client ships Normandy only. Record every size here.
- **Licences:** OSM (ODbL) and GHSL (CC BY 4.0) only, plus project-authored kit. Any
  other source (historic maps, national cadastres) needs a licence check and a register
  entry before use.
- **Era:** the theatre date is June 1944 unless a region row says otherwise. Wartime
  damage states are out of scope here (spec 0009 remaining work / ADR-0003).
- **Reproducible:** every region pins its PBF snapshot(s) and GHSL tiles by SHA-256.
- **Resumable:** each build tile writes a done-marker and a JSONL log line; a rerun
  skips finished tiles.

## Plan

Each item is one commit on a `feature/0010-<short>` branch unless noted. Mark `[~]`
when in progress, `[x]` when merged, and add a changelog line.

### Phase 0 — finish the reference (tracked in spec 0009)

0.1 [ ] 0009 step 13 landmarks (`landmarks.toml` schema + kit) — required by R*.6.
0.2 [x] 0009 step 14 dam archetype — required by R06.
0.3 [x] 0009 step 15 obstacle query — required before multiplayer uses structures.
0.4 [ ] 0009 step 16 isolated structure telemetry + fixed-altitude test path — required
       by every R*.8.

### Phase 1 — pipeline at continental scale

P1 [x] **Region defaults to data.** Move `DEFAULTS` (eave, roof mix, pitch per
   archetype) into `[archetypes.<name>]` tables and `TAG_ROOFS` into a top-level
   `[roof_tags]` table (global, not per archetype) in `era/<region>.toml`; Normandy
   values unchanged. **Gate: byte-identical bundle.**
   Baseline recorded 2026-11-28 from `main` @ `ec2aa99` (two clean builds identical):
   `python3 tools/check_structures.py game/assets/terrain/normandy-1944/structures/manifest.json --digest`
   → `digest e6ee8b8d4cd07e0ed409bd732107960d28238c519b90175b152180e9e5088da8  (407 files)`.
   Inputs: pins in `theatres/normandy-1944/structures.lock.json` (PBF
   `basse-normandie-261127.osm.pbf`, GHSL R4_C18/R4_C19) and the committed
   `normandy-1944` heightmap. Toolchain: Python 3.15.2, shapely 2.2.0 (GEOS 3.14.1),
   osmium 4.3.2, rasterio 1.5.2 (GDAL 3.12.2, PROJ 9.8.1), numpy 2.5.5. A different
   toolchain may change bytes: then rebuild the baseline from `ec2aa99` first, record
   it here, and compare against that. Use `--digest-list` on both sides and `diff` to
   locate a mismatch.
P2 [x] **Region configs** (see Conventions). Extend `theatres/<id>/structures.toml` with
   `[region] bounds_m = [west, south, east, north]` in **local metres, multiples of
   8,000** (the block grid — two regions must never share a block file), a list of
   Geofabrik extracts, `era`, `palette`, `tier`. Lat/lon may appear only as a comment;
   no runtime reprojection or snapping, so PROJ versions cannot move a boundary.
   **`structures.toml` is the only authority for structure bounds.** `theatre.toml`
   `[geodesy] bounds` describe the terrain envelope and are a different rectangle
   (Normandy: east −23,254…23,520, north −25,193…23,061 m vs bundle ±22,000 m); never
   compare or assert them. `load_theatre` no longer requires a terrain `meta.json` (the
   UTM 30N origin is a shared constant) and no longer derives bounds from
   `halfExtentMeters` + `margin_m`. Create `theatres/structures-regions.toml`
   (priority-ordered ids only; bounds stay in each region's `structures.toml`) and
   enforce the ownership rule in the builder: a region writes only the cells and blocks
   whose south-west corner is owned by it, and prints the skipped counts.
   **Normandy moves from ±22,000 to `bounds_m = [-24000, -24000, 24000, 24000]`**, so
   its digest changes in the P2 bounds commit (`7b97c53`). That commit verified with
   `--digest-list` before/after: files could change only in the 19–25 km band around
   the old edge — cells with x or y in {−13, −12, −11, −10, 9, 10, 11, 12}, blocks
   with x or y in {−3, 2}, and `manifest.json`; every other cell file was
   byte-identical. The digest below is the new baseline for later refactors.
   Rebuilt 2026-11-28 on this branch: `digest
   57cafa8d02f934a1302f6e61fa383087124aeab7ba963f277a0de7bb5d08ff49  (465 files)`;
   checker 0 issues. After the L2 notch fix: digest
   46c5a0051763547fb59a4ded3fb423c7cc7667e4901e987cb973fcf9a0305266  (465 files).
   GHSL is sampled at footprint centroids in the source raster (no
   warp), so the era mask is independent of region extent; this changed Normandy's
   interior slightly once (kept 192,445 → 192,289 and `ghsl` drops 12,668 → 12,824 of
   275,767 footprints; an offline unit test samples the same points through ±8 km and
   ±16 km regions and gets identical values).
P3 [x] **Multi-PBF fetch.** `[osm]` names `extracts`, a **list of Geofabrik paths in
   priority order** (replacing the old single `region`); `theatres/<id>/structures.lock.json`
   pins every extract as a list of `{region, file, sha256, bytes}` in that order.
   `fetch_structure_sources.py --theatre <id>` downloads/verifies every extract
   (`--repin` resolves each dated snapshot), prints one line per extract plus the
   total MiB, and `osm_paths(theatre)` returns the cached PBFs in order. GHSL tiles
   come from the region bounds. Builders read the PBFs in order and keep the **first
   occurrence** of each object — buildings by footprint id (area id × 8 + ring),
   landuse by area id, places by node id, ways by way id — because Geofabrik
   extracts overlap at borders; per-file iteration order is otherwise unchanged, so
   one extract reproduces the previous bundle byte for byte.
P4 [ ] **Tiled, resumable, parallel build** — split (2026-11-28):
   - P4a [x] **Tiles, in process.** 64 km build tiles aligned to the block grid
     (multiples of 64,000 m). One pass over the PBF(s) buckets the geometry the reader
     already produces (building rings, landuse, places, ways) into per-tile
     intermediate files under `~/.cache/iron-skies/tiles/<id>/` (tile bounds + 3 km read
     margin; an object may land in several tiles). Each tile then builds only the
     footprints whose **output cell** — the 2 km cell keyed by the `simplify(0.3)`
     centroid, the same point the single pass outputs — lies in the tile (∩ region
     bounds), deriving the tile from that cell key and never from a different centroid;
     neighbour, density and landmark decisions see a 200 m margin beyond the tile.
     It writes the cells and blocks it contains (both align with the tile grid, so
     each file has exactly one writer); a merge writes the manifest.
     **Gate:** tiled output identical to the single-pass build (Normandy spans 4 tiles;
     the fixture straddles the origin and spans 4 tiles too).
     Measured 2026-11-28 on `feature/0010-p4a-tiles`: Normandy single pass **212 s**,
     tiled **234 s** (read 45 s, bucket 18 s, 4 tiles 170 s, merge <1 s), peak RSS
     ≈2.7 GiB, bucket files **270 MiB**; both digests
     `6d8971646eb2a97dec9e9add6bab90271836585bf7a41d41e1b819fd63b865d9` (465 files),
     checker 0 issues, `diff` of the per-file lists empty. The fixture golden test
     builds single and tiled and requires byte-identical bundles.
   - P4b [x] **Parallel + resumable.** `--tiled --workers N` (default 1) runs the
     per-tile builds in a `ProcessPoolExecutor` (Linux `fork`); a task carries the
     tile key and the bucket path, and each worker writes only its tile's cells,
     blocks and partial. A worker exception is logged with the tile key and
     traceback, the other tiles finish, then the build fails. Resume markers live in
     `~/.cache/iron-skies/tiles/<id>/`: `buckets.done` keys the bucketing pass by
     the pinned PBF sha256s, region `bounds_m`, read margin, `landmarks.toml` hash
     and a code hash (the five generator sources); `<x>_<y>.done` keys a tile by its
     bucket sha256, era/`structures.toml`/registry/`landmarks.toml` and code hashes,
     and lists every cell/block/partial it wrote with its sha256. A tile is skipped
     only while the key matches and every listed output still hashes; `--force`
     ignores all markers, and a full resume skips the OSM building/way read and the
     bucket pass. Every bucket pass, tile and merge appends one JSON line to
     `build-log.jsonl` (`time`, `tile`, `status`, `seconds`, `footprints`,
     `records`, `lines`, `bytes`, `peak_rss_mb`). The merge writes the manifest from
     all partials and then deletes `cells`/`blocks` files that no partial lists (a
     shrunken region cleans up); tile builds never delete. Buckets stay on disk for
     resume (Normandy **270 MiB**); P4c owns the compact format and deleting them
     after a tile succeeds.
     Measured 2026-11-28 on `feature/0010-p4b-parallel` (Python 3.15.2, the P1
     toolchain): from an empty bundle and cache, Normandy `--tiled --workers 4`
     **122 s** wall (read 44 s, bucket 19 s, 4 tiles 59 s in parallel — P4a's
     sequential tile phase was 170 s — merge < 0.01 s); main-process peak RSS
     **2.66 GiB** (PBF read + bucket), worker peaks 0.81/0.86/1.15/1.31 GiB. Digest
     `c8f0a21e95686ea6f3acae2dd4597031d6ec2dd4eae9ea3bff47f9a126a3c115` (465 files)
     and checker 0 issues — identical to the single pass and P4a. Immediate rerun:
     **0.34 s**, bucket pass and all four tiles `skipped`, same digest. Fixture tests
     cover `--workers 2` == single digest, full-skip rerun, one-marker rebuild,
     era-hash rebuild of all tiles, corrupt-output rebuild, `--force`, merge
     stale-file cleanup and worker failure reporting.
   - P4c [x] **Country scale.** Pass 1 streams the PBF(s) in chunks (areas,
     place nodes and highway/railway ways in one combined pyosmium pass) and
     projects/buckets each chunk before dropping it, so peak memory does not
     grow with the object count; dedupe keeps the seen-id sets and per-category
     source order, so the single pass is unaffected. The node-location index is
     disk-backed (`sparse_file_array`) for inputs ≥1 GiB, in-memory below that,
     and is deleted afterwards. Buckets are columnar numpy (float64
     coordinates + ring/object offsets, tag string table) written chunk-wise
     into a deflated zip; `--max-rss-gib` (default 12) shortens chunks near the
     cap and limits workers by the measured per-tile peak, peak RSS is logged
     per phase, and `--prune-buckets` deletes a tile's bucket only after that
     tile succeeds (default keeps them for resume).
     Measured 2026-11-29 on `feature/0010-p4c-country-scale` building R02 from
     the France extract (5,124,374,929 B = 4,887.0 MiB; GHSL 35.9 MiB; P1
     toolchain): pass 1 **2,053 s** (510 chunks, disk index), 20 tiles **465 s**
     wall with 6 workers (2,272 s CPU, 8 requested), main peak RSS **9,304 MB**,
     worst worker **3,441 MB**, buckets **609.2 MiB**; bundle **113.25 MiB** for
     59,904 km² = **1.94 KiB/km²** (land share 69.8 % → 2.77). Normandy buckets
     are **67.1 MiB** vs 270 MiB of P4a pickles (24.8 %), and Normandy single
     == tiled == `c8f0a21e…` (465 files) with only R01 in the registry; adding
     R02 changes the manifest's `registry` list, so the same build reports
     `81cf6c9e…` (the cell/block bytes are unchanged). R02 checker 0 issues,
     digest `46dd93f9…` (10,441 files).
     Two country-scale findings fixed here: a generated church tower can fall
     in the neighbouring tile's block, so the block owner regenerates the same
     tower from its 3 km read margin (exactly one writer per block file); and a
     footprint whose ≤3-box fit is still longer than the checker's 400 m cap is
     split into shorter boxes or, when impossible, written as its extrusion
     (the 913 m Maintenon aqueduct).
    - **Notes 2026-12-01 (cache keys).** Correctness and reuse fixes after P4.
      `bucket_key` no longer includes `landmarks.toml` (a landmark edit re-read the whole
      PBF, France ~55 min). Each tile key now includes `ghsl` and `heights`; both were
      computed by `build()` but ignored, so a changed height source or GHSL silently
      reused stale baked elevations/era masks. The code hash is over each generator's
      AST with docstrings stripped plus an `OUTPUT_VERSION`, and `CODE_FILES` now includes
      `water_mask.py`. A tile hashes only the resolved `replace_generic`/bridge landmarks
      whose ring intersects its bounds + 200 m decision margin, so an add/move/delete
      rebuilds the affected tile(s) and a `replace_generic = false` non-bridge landmark
      rebuilds none. Tiled is the default (`--single-pass` opts out) and pass 2 prints
      reused/rebuilt counts per reason. R01 cold **167 s** (pass 1 92 s, tiles 75 s, 4
      workers), warm **2.1 s** all reused, comment-only `network.py` edit **2.1 s** all
      reused, temporary landmark **39 s / 1 tile**, removal **39 s / 1 tile**. R07 cold
      **4,825 s** (pass 1 2,021 s, tiles 2,803 s, 2 workers; bucket 1,882.7 MiB), landmark
      edit near Cologne **730 s** (1 of 20 tiles rebuilt, tile 703 s), revert **763 s**
      (1 tile, 737 s); final digest **e0a7ef63…** (12,965 files), not the installed
      `0d78082e…`: the 13 differing cell/block files (plus manifest counts/bytes) are the
      already-merged R08 `historic=bunker` → `fort` reclassification (9 footprints, 10
      records), not this cache work. Python 288 tests, `dotnet test` 146. No output change
      from this task: a parent-commit (`33166a3`) build of R01 is byte-identical to the
      new code (`4b704549…`, 466 files); the installed R01 `e7c59122…` predates the same
      R08 reclassification.
    - **Notes 2026-12-01 (rule diagnosis).** `tools/mapgen/diagnose_rules.py` decides
      named 2 km boxes with the build's own code path (`build_footprints` → ownership →
      `apply_era`, incl. the read/decision margins, landmark suppression, GHSL,
      settlement/density and every opt-in table) on the region's tile-cache buckets,
      read with the build's codec and `buckets.done` key (a stale cache re-runs that
      one bucket pass; no bundle is written). Each box is decided twice: with the era
      and with the era minus its opt-in `[drop.*]`/`[bridges]` tables
      (`new_towns`, `post_war_estates`, `post_war_airports`, `post_war_heritage`,
      `levels_core`, `water_1944`, `reclaimed_land` and `[bridges]` `keep`/`drop`/
      `drop_structures`); `modern_slabs`, `modern_halls`, `keep.military`,
      `ghsl.built_density` and `ghsl.settlement_radius_names` stay unless
      `--baseline-strip all` — stripping them moved every R07 control, which is not
      what a control is for. Output: footprints, kept before → after, Δ %, drops by
      reason, `--detail N` changed footprints (OSM id, OBB, levels, core, before →
      after), an optional network summary (street drops per site, bridge drops per
      rule) and a per-box cell comparison with a built bundle (`--verify-bundle`).
      `NAME:control` gates the exit code at `--control-tolerance` (0.5 %). R07's 18
      boxes on the warm cache: **94–106 s** over three runs (landmarks 25 s, decisions
      73–80 s for 7 tiles, peak RSS 3.5 GiB), 8/8 controls 0.0 %, and the 72 cells of
      the boxes hold the same kept footprint ids as the current-code build
      (`e0a7ef63…`). The historical R07 numbers cannot be reproduced exactly —
      the throwaway script's box centres and membership were not recorded and it
      counted pre-`tiny` fabric: the tool reads Chorweiler 2,918 footprints → 1,866 →
      69 (report 1,421 → 159) at the same era-file centre, and Bonn government
      quarter/Wulfen street drops 176/187 against the report's 176/481. Playbook
      §4.11. Python 328 tests.
P5 [x] **Height source for estimates.** `tools/mapgen/height_source.py` replaces the
   theatre-only sampler: `height_sampler(theatre)` returns the first installed source
   that covers the point — the region's own terrain layer (Normandy 25 m, ±20 km, the
   pre-P5 bilinear code unchanged), `europe-30m-tiles-1944`, `europe-90m-tiles-1944`
   (lazy LRU of 16 decoded tiles, zlib or raw int16, the runtime's tile indexing and
   north-to-south rows with the `tileStride` overlap), then `europe-250m-1944`,
   `europe-500m-1944` and `europe-1944` (single files). Ocean samples, missing tiles
   and points outside an extent fall through to the next source; with nothing installed
   the estimate is 0 m. Used for record `elevation` and bridge valley depth. Built
   2026-11-28 on `feature/0010-p5-height-source`: digest
   `2ba67f5d9a84d2483c04fc73810f572a1f363f44586c3771ea9850ef886137a1` (465 files),
   checker 0 issues. `--digest-list` before/after: only `manifest.json`, 113 cells and
   14 blocks changed, all with x or y in {−12, −11, 10, 11} (cells) / {−3, 2} (blocks);
   2 bridges changed type (`viaduct` 6 → 4, `stone_arch` 563 → 565). Synthetic
   catalog/seam/row-order/fall-through tests in `tests/python/test_height_source.py`.
P6 [x] **Golden fixture.** A hand-written `tests/data/structures/mini.osm` (≈40
   buildings, roads, a rail bridge, a church, a castle) and an end-to-end test that runs
   the builder on it and checks the counts and the checker — no network, runs in CI.
P7 [x] **Runtime multi-bundle catalog.** `StructureStreamer` reads the region ids from
   a shipped copy of `structures-regions.toml` (or scans
   `res://assets/terrain/*/structures/manifest.json`), merges catalogs by cell key
   and picks the palette per region. **Follow-up (2026-11-30):** ownership is per
   object, so a cell/block key may be listed by several regions with disjoint
   contents; the catalog keeps a list per key and loads every entry (each with its
   own palette, all into one resident node). The conflict warning remains only for a
   key shared by a region whose manifest lacks `ownership = "extracts"` (older
   bundles default to `"bounds"`). Obstacles (`StructureObstacleField`) merge the
   same way. Implemented 2026-11-29 on `feature/0010-p7-multi-bundle` (not merged): discovery
   lists `res://assets/terrain/*/structures/manifest.json` with `DirAccess`
   (exported-`.pck` safe), orders regions by the `registry` arrays (topological sort,
   id as tie-break), merges cells/blocks into the existing keyed catalogs (earlier
   region wins, one warning per conflict), unions `landmarks.json` (dedup by key),
   sets `HasNetwork` from any region's lines and caches one instanced/baked material
   pair per palette name. `Main` now calls `Build(_heightmap)`; `--no-structures` is
   unchanged. With R01+R02 installed the summary is
   `normandy-1944 (434 cells, 30 blocks), seine-cotentin-1944 (9792 cells, 648 blocks);
   10226 cells @ 2000 m, 678 blocks @ 8000 m; palettes normandy`.
   Border flight Caen (92, −4126) → Bayeux cathedral (−24,466, 5,501) at 150 m AGL,
   130 m/s: 201 samples, AGL within ±25 m 100 %, worst commit 2.2 ms, average 1.4 ms,
   pending 0, 666 geometry instances, 2.25 M triangles, 0 hitches — PASS. The scripted
   test now holds the last path's focus until the streamer drains (≤5 s, at least one
   telemetry sample with pending 0) instead of quitting on the same frame. Review
   JPEGs: `r02-bayeux-600m.jpg`, `r01-r02-border-top.jpg`. Identity: with only R01
   visible the Caen sun-side pose differs from pre-change `main` by mean |Δ| 1.4e-6
   (max 2 on 3 of 1.44 M pixels) — unchanged.

P8 [x] **Packaging.** `package_terrain.py --structures <id>` produces
   `structures-<id>.tar.xz` with SHA-256 in the manifest; `fetch_terrain_bundle.py`
   installs it; export presets unchanged (bundles stay optional). Measured
   `structures-normandy-1944.tar.xz`: **8.7 MiB** (99.8 % of 8.8 MiB uncompressed,
   434 cells, 30 blocks), bundle digest
   `c8f0a21e95686ea6f3acae2dd4597031d6ec2dd4eae9ea3bff47f9a126a3c115`.
P9 [ ] **Procedural fill** for sparse OSM: where GHSL 1975 built-up > 0.2 and OSM
   building density < 20 % of what GHSL implies, generate village layouts along roads
   from `place=*` nodes (archetype mix from the era file, `FLAG_PROCEDURAL`,
   deterministic seed from the cell key). Unit tests on a synthetic village.
P10 [ ] **Tier B product.** Continental pass writing only blocks: primary/secondary
   roads, main railways (no sidings), merged prisms for settlements ≥ village with
   12 m simplification, church/cathedral towers and landmarks. Runtime: Tier B blocks
   load only where no Tier A block exists.
P11 [ ] **Server/obstacle at scale.** Lazy cell loading with an LRU for the obstacle
   query (mirrors the 128-tile height LRU).
P12 [x] **Region perf gate.** `tools/structures_flight_paths.py --theatre <id>` reads the
   region bundle (`structures/manifest.json`), picks the `--count 3` densest 2 km cells by
   record count (centres ≥ 6 km apart), emits a straight 16 km pass through each centre
   (heading through the next-densest centre) plus one path chaining all centres, and
   records `agl_m`/`speed_ms` (defaults 150 m, 130 m/s; 120 m/s makes the default
   Normandy set 613 s, just over the 600 s gate). `--structures-test paths.json`
   flies each path kinematically at ground + AGL (smoothed, level, heading along the
   path, engine running, normal chase camera and streaming focus), forces telemetry,
   prints `[structures-test] path <name> done` per path and `[structures-test] complete`,
   then quits. `check_telemetry.py --budget structures --agl 150` gates the result; with
   `--agl` it also requires ≥ 80 % of samples within ±25 m of the requested height.
   **Normandy result (2026-11-28):** `cell_0_-3`, `cell_3_3`, `cell_9_4` (16.0 km each)
   plus the 25.6 km chain = 73.6 km, 566 s at 130 m/s. 563 samples, AGL within ±25 m
   for 99.8 % (one 178 m sample on a steep drop), worst commit 2.8 ms, average 1.5 ms,
   689 geometry instances, 2.17 M triangles, pending 0, hitches 0 — PASS.

### Phase 2 — Tier A regions

Every region runs the playbook §4.2 checklist; tick the columns in the table. Region
ids are fixed here (see Conventions). R01's bounds are the existing Normandy square;
every later region excludes cells owned by earlier rows. Columns:
**1** config + era + palette, **2** fetch + pin, **3** build + checker (numbers in Notes),
**4** landmarks, **5** review JPEGs, **6** perf run, **7** package, **8** docs.

| # | Id | Region | Approx. bounds (lat, lon) | Geofabrik extracts | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | `normandy-1944` | Normandy (Calvados core) | 49.0–49.42, −0.68–−0.06 | france/basse-normandie | x | x | x | | x | x | | x | spec 0009; 177k bldg |
| R02 | `seine-cotentin-1944` | Normandy rest + Cotentin + Seine valley | 48.4–50.1, −2.0–1.8 | europe/france | x | x | x | x | | | | | France extract; era tuning 2026-11-29 (spec 0009 item 5): 2,817,469 kept of 4,061,426 (69.4 %), 3,122,166 records, 9,792 cells, 9,508 bridges (was 9,519), 110.8 MiB, 1.89 KiB/km² (2.71 on land); slab 4,602, halls 3,546; rebuild after the R03 bridge rules (inherited dates/Tancarville, cable-stayed/Brotonne): pass 1 36 min, tiles 10 min, peak 15.3 GB; digest `6094ceaa…` (10,442 files); 9 landmarks (Bayeux/Rouen cathedrals, Saint-Ouen, Château Gaillard, Falaise, Mont-Saint-Michel abbey, Fort du Roule, Vezins and La Roche-qui-Boit dams), 0 issues |
| R03 | `paris-1944` | Paris & Île-de-France | 48.1–49.25, 1.4–3.6 | europe/france | x | x | x | x | | | | | France extract (R02 pin); 2.847M kept of 4.318M (65.9 %, was 2.875M/66.6 %), 3.041M records, 5,031 cells, 321 blocks, 15,057 bridges (was 15,068), 111.8 MiB, 4.52 KiB/km²; pass 1 39 min, tiles 23 min (total 63 min), peak 16.7 GB main / 11.0 GB worker; digest `fbbf1104…` (5,354 files); era tuning enabled (spec 0009 item 5): slab 26,130, halls 4,721, `min_height_m` 30 m, `core_radius_m` city 6.5 km / town 0.6 km; box kept before→after: La Défense 2,028→1,952, Sarcelles 2,886→2,830, Créteil 1,189→1,098, Paris Nord 2 160→130, controls 0.0/−0.2/−1.0/−1.6 % (Cité/Opéra/Montmartre/Versailles); house roofs gable/hip (mansard only townhouse/apartment); 6 landmarks (Notre-Dame 69/96 m, Sacré-Cœur 83 m flat lantern, Invalides 107 m manual 60 m square, Eiffel 330 m `tower`, Saint-Denis 58 m twin, Versailles château); bridge `start_date` inherited from `man_made=bridge` areas/`type=bridge` relations (115 tile-level deck ways; Tancarville 1959 dropped), `[bridges] drop_structures` drops Brotonne (cable-stayed, undated) — 7 net bridge chunks fewer; L2 blocks 25,-7 / 26,-5 / 26,-4 thinned to 8,000 prisms; `max_levels` 8; Screenshots `r03-la-defense-{before,after}.jpg`, `r03-brie-chaumes-{before,after}.jpg`, `r03-notre-dame.jpg`, `r03-eiffel.jpg` |
| R04 | `england-southeast-1944` | South-east England & London | 50.7–52.0, −1.5–1.5 | europe/united-kingdom/england | x | x | x | x | x | | | | England extract 261128 at `europe/united-kingdom/england` (Geofabrik renamed the path; 1.64 GiB, `4954c17f…`); 3,670,895 kept of 4,545,701 (80.8 %), 4,126,829 records, 6,947 cells, 463 blocks, 633,892 ways, 16,653 bridges, 139.8 MiB, 3.99 KiB/km²; pass 1 17 m 18 s + tiles 11 m 6 s (4 workers) = 28 m 23 s, peak RSS 3.7 GB main / 6.4 GB worker; digest `aaa4d939…` (7,411 files), 0 issues; new rules: new_town 110,568, estate 6,591, airport 22, slab 18,366, halls 4,840, levels 5,251; 2 km box kept before→after: Crawley 5,321→1,005, Harlow 1,481→17, Stevenage 4,950→352, Basildon 1,056→10, Bracknell 704→35, Hemel Hempstead 2,717→386, Hatfield 5,281→801, Thamesmead 3,350→253, London City 1,923→2,123, Westminster 1,809→1,940; controls Canterbury −0.04 %, Clapham −0.8 %, Edgware −0.8 %, Chilham −0.4 %, Welwyn GC (not listed) 4,181→4,163; cells 7,131/8,130 thinned to the 12,000-record checker cap; 30 m terrain set covers all 15 needed tiles; no landmarks yet (step 6); Screenshots `r04-london-city`, `r04-london-westminster`, `r04-crawley-{before,after}`, `r04-kent-village`, `r04-biggin-hill`; follow-up 2026-11-29: outer London classified from GHSL 1975 neighbourhood density (`[ghsl.built_density]`, 0.30 town / 0.50 city): 2 km box rural share Edgware 39.4→0.0 %, Croydon 16.2→0.1, Ilford 10.1→0.0, Ealing 20.4→0.0, Kingston 44.3→0.1, Bromley 27.1→1.6; rural controls unchanged (Chilham 320→320, Shere 754→754, Turville 135→135); kept 3,670,895→3,672,466, farmhouse 1,715,866→918,605 (46.6→25.0 %), townhouse 813,458→1,619,571 (22.1→44.0 %), house 575,535→643,109, barn 111,592→75,186, apartment 64,968→90,649; new-town/estate streets dropped 13,524 ways (Crawley 2,138, Harlow 1,842, Stevenage 1,788, Basildon 2,192 + Pitsea 408, Bracknell 2,385, Hemel Hempstead 1,434, Hatfield 594, Thamesmead 707 + East 36), kept ways 633,892→620,364, lines 654,618→640,911; 10 landmarks (St Paul's 111 m dome + 68 m flat west towers, Palace of Westminster 98 m twin Gothic front, Westminster Abbey 69 m flat west towers, Tower of London 27 m keep inside the enceinte, Tower Bridge 65 m towers on its `man_made=bridge` area with the generic decks suppressed, Battersea 2×103 m chimneys, Canterbury 72 m flat crossing lantern + 40 m west towers, Rochester 34 m keep, Windsor 30 m keep, Dover 25 m keep), 166 generic footprints suppressed; 4,128,449 records, 6,941 cells, 463 blocks, 139.5 MiB, 3.99 KiB/km², digest `3f8c0595…` (7,406 files), 0 issues; pass 1 1,099 s + tiles 721 s, peak RSS 6.6 GB; Screenshots `r04-crawley-after` (rerun), `r04-edgware-{before,after}`, `r04-st-pauls`, `r04-westminster-palace`, `r04-tower-bridge` |
| R05 | `pas-de-calais-1944` | Pas-de-Calais & Picardy | 49.6–51.1, 1.4–3.2 | europe/france | x | x | x | x | x | | | | France extract (R02 pin; 4,887.0 MiB, `b735ad95…`); 2,236,157 kept of 3,471,079 (64.4 %), 2,554,041 records, 4,330 cells, 289 blocks, 248,572 lines, 9,867 bridges, 87.5 MiB (67.1 cells + 23.6 blocks), 3.20 KiB/km²; pass 1 2,094 s + tiles 1,332 s (2 workers; 7,755 MiB measured per tile limited the 20 GiB cap to 2) = 57 m 5 s, peak RSS 9.79 GB main / 7.76 GB worker; digest `fbf03945…` (4,620 files), 0 issues; ownership skipped 847 cells / 56 blocks of R02's 896-cell / 56-block overlap; era `nord`: new_town 16,585, estate 18, slab 3,400, halls 3,687, `settlement_radius_names` for the textile belt and mining basin (Roubaix 3,909 farmhouse → 0 / 8,013 townhouse, Liévin 1,292 → 0 / 4,372); box kept before→after: Villeneuve 3,803→808, Grande-Synthe 3,925→947, Euralille 5,032→5,012, Calais-Coquelles 402→399, Lens 4,748→4,738, Lesquin 2,764→2,718, Lesquin airport 184→183, Vieux-Lille 5,636→5,619, Arras 5,328→5,326, Amiens 7,740→7,740, Liévin 4,934→4,928, Saint-Omer 5,912→5,894, Long 593→592, Roubaix 9,932→9,885; 30 m terrain set covers all 16 needed tiles; no landmarks (follow-up); Screenshots `r05-lille`, `r05-arras`, `r05-corons`, `r05-villeneuve-dascq-{before,after}`, `r05-picardy-village` (Conty; Long is inside R02's owned rectangle); no clean rule for the Louvre-Lens museum (tourism=museum, historic=yes or inside the 2.5 km Lens core) Bounds extended south to 24,000 m (closes the band to R03): 2.47M kept of 3.82M (64.6 %), 2,752,984 records, 4,901 cells, digest `73dcb56f…`. Follow-up 2026-11-30: rebuilt with the R04 new-town street drop and 15 landmarks (Amiens 112 m crossing spire + 66 m flat west towers, Beauvais choir 48 m as an abbey with no towers, Arras 75 m lantern belfry, Lille 104 m flat belfry, Calais 75 m belfry, Dunkirk Saint-Éloi 58 m, Béthune 47 m, Douai 64 m, Boulogne 101 m dome + castle, Saint-Omer 50 m flat west tower, Calais 51 m and Risban 63 m lighthouses, Compiègne palace, Pierrefonds castle); new `belfry` kind; 12 generic footprints (23 records) suppressed; street drops Villeneuve 819, Grande-Synthe 668, Euralille 13; controls unchanged except landmark suppression (Amiens -4, Saint-Omer -4, Boulogne -4, Vieux-Lille -1, belfry cells -1/-2 records) and the Villeneuve/Grande-Synthe/Euralille line drops; 2,465,720 kept of 3,819,377 (64.6 %), 2,752,961 records, 4,901 cells, 325 blocks, 271,637 lines, 9,884 bridges, 94.7 MiB (69.1 cells + 25.6 blocks), digest `72912f66…` (5,228 files), 0 issues; pass 1 2,230 s + tiles 1,134 s (4 workers) = 56 m 4 s, peak RSS 11.85 GB main / 7.70 GB worker; Screenshots `r05-villeneuve-dascq-after` (rerun), `r05-amiens`, `r05-arras-belfry`, `r05-lille-belfry`, `r05-boulogne`. P7 follow-up 2026-11-30: `ownership = "extracts"` (France outline, `france.poly` pinned `97870c5d…`); ownership is per object (footprint representative point, way midpoint, landmark centre), not per cell. 3,411,783 owned footprints (of 3,819,377 in bounds), 2,200,248 kept, 2,752,626 records, 4,896 cells, 325 blocks, 271,190 lines, 15 landmarks, 69.1 + 25.6 MiB; digest `f35c7dd7…` (5,223 files), 0 issues; pass 1 2,253 s + tiles 1,119 s (4 workers), bucket 644.7 MiB. The old kept 2,465,720 included 265,472 kept footprints in R02-owned cells that were skipped at write time; records fell only 335. Ownership skipped 23 cells / 12 blocks (was 847 / 56); the 23 are crossing way chunks in R02's rectangle, which R02 emits whole. Controls Lille 15,608, Arras 11,097, Amiens 18,056 and Dunkirk 9,611 records (1.5 km) unchanged; Menen −28 and Halluin −12 at the seam because those Belgian/edge objects are now R06's. |
| R06 | `low-countries-1944` | Belgium & Netherlands | 50.6–53.5, 2.5–7.2 | belgium, netherlands | x | x | x | x | x | | | | R06 Belgium & Netherlands, 135,424 km², bounds [168000,160000,536000,528000]; 30 m terrain 37/49 64 km tiles (12 all-ocean absent; all 5,099 class-1 land samples covered); polder mask low-countries-polders-1944 5157×3162 @125 m covers the rectangle; land checks Haarlemmermeer −2 m, Beemster −4, Wieringermeer −5, Noordoostpolder −3, Zuidplaspolder −6, Moëres −2, Flevoland/Markerwaard class 2. Extracts europe/belgium 667.9 MiB `0c58d507…` + europe/netherlands 1,348.6 MiB `a189680f…` (2,016.5 MiB); GHSL R3_C19/R4_C19. Multi-PBF fix: one pyosmium location index per extract (a shared sparse_file_array lost 90% of Delft, 14,335→1,525 buildings). 18,058,997 footprints, 5,992,058 kept (33.2%; 46.7% excluding <25 m²; controls Amsterdam 83.3%, Bruges 82.2%, Ghent 89.0%, Antwerp 93.1%; the low overall ratio is complete BAG/cadastre dates plus post-war stock, not misclassification), 6,601,119 records, 13,668 cells, 966 blocks, 1,379,174 lines, 36,617 bridges, 236.2 MiB, 1.79 KiB/km²; pass 1 3004 s + tiles 3458 s = 6462 s, 2 workers (a 4-worker attempt was stopped after 20 tiles: 15.7 GB/tile peak, 4x would not fit), main peak 4.30 GB, worker 15.69 GB; bucket 2804.2 MiB; digest `eee846e9…` (14,635 files), 0 issues; ownership skipped 851 non-empty cells/61 blocks of R05 (geometric 1,728/108). Era lowcountries/palette: Dutch dark red-brown + Flemish brick, white paint, orange-red/black-glazed tile, Belgian slate; 3-4 storey canal townhouse, long-gable farmhouse. Opt-in `[drop.water_1944]` 471,787 buildings + 57,891 ways, `[drop.reclaimed_land]` 1,462, new_town 293, estate 8,509, airport 23, slab 5,545, halls 10,593. Box kept before→after: Almere 11→0 (water 3,594 of 5,769), Lelystad 8→0 (6,005), Dronten 16→0 (2,934), Maasvlakte 8→0 (85 of 98), Neeltje Jans 0→0 (13); Zoetermeer 404→399, Nieuwegein 286→284, Houten 176→172, Capelle 529→518 (BAG dates already remove most new-town fabric), LLN 2,595→9, Bijlmermeer 14→9, Brussels EU 8,911→8,151, Antwerp port 211→13, Schiphol 35→32, Zaventem 399→392, Eindhoven 11→7; controls unchanged except one water cell each at Antwerp Grote Markt, Delft, Hindeloopen. Bridges: John Frostbrug 1948 deck kept by `[bridges] keep` (way 6879707), Waalbrug 1936, Spoorbrug 1879, Moerdijk road A16 (ways 7344501/2, motorway→primary) and rail Staatslijn I 1872, Sint Servaasbrug 1298 (cycleway→minor); Zeelandbrug 1965, Haringvlietbrug 1964 and Haringvlietdam 1971 dropped. Screenshots `r06-amsterdam`, `r06-bruges`, `r06-antwerp`, `r06-arnhem-bridge`, `r06-flevoland-{before,after}`, `r06-haarlemmermeer`. Landmarks: 17 written, 16 generic footprints (37 records) suppressed: 5 belfries (Bruges 83 m lantern, Ghent 91 m spire, Brussels town-hall tower 96 m spire with the hall generic, Utrecht Dom 112 m spire), 8 churches/cathedrals (Mechelen St Rumbold 97 m flat west tower, Antwerp north tower 123 m with the unfinished south omitted, Ghent St Bavo 89 m flat, Bruges OLV 115 m spire, Haarlem 78 m crossing tower, Delft 109 m spire, Brussels Sts-Michel twin 69 m flat, Leuven truncated twin 50 m flat), 3 castles (Gravensteen, Muiderslot, Loevestein) and 2 lighthouses (Brandaris 55 m, Westkapelle Hoog 52 m); 5,992,042 kept of 18,058,997 (was 5,992,058), 6,601,082 records (was 6,601,119), 13,668 cells, 966 blocks, 1,379,174 lines, 36,617 bridges, 236.2 MiB, pass 1 3,040 s + tiles 3,267 s (2 workers), bucket 2,804.2 MiB, digest `6fbcf792…` (14,636 files), 0 issues; cell/block changes only the 13 landmark cells + 15 blocks, controls Amsterdam/Hindeloopen unchanged. Landmark screenshots `r06-bruges-belfry`, `r06-ghent`, `r06-antwerp-cathedral`, `r06-utrecht-dom`, `r06-brussels`. Follow-up: a `bridge_arch` kind for the Arnhem/Nijmegen steel arches (done 2026-12-01 below); the Dutch brick castles (Muiderslot, Loevestein) took the palette's limestone castle seed and read white; blocky 125 m water edges; Antwerp Eilandje modern dockland partly kept by the port/harbour hall escape. P7 follow-up 2026-11-30: `ownership = "extracts"` (Belgian and Dutch outlines, `belgium.poly` `67b4b585…` and `netherlands.poly` `a309e3be…` pinned); 18,017,387 owned footprints, 5,964,118 kept, 7,390,412 records, 14,440 cells, 1,019 blocks, 1,450,310 lines, 20 landmarks, 193.7 + 69.8 MiB; digest `2a8582f6…` (15,461 files), 0 issues; pass 1 3,053 s + tiles 3,542 s (2 workers), bucket 2,804.2 MiB. The old kept 5,992,042 included objects in R05-owned cells that were skipped at write; the new count is R06-owned only. Belgian West Flanders is now built: Ypres 0→9,716 records (1.5 km radius), Poperinge 0→7,751, Kortrijk 0→14,275, Veurne 0→5,458, Tournai 0→17,264; Menen 4,085 R05 + 7,581 R06 records across the seam; Halluin 10,221 R05 + 227 R06; Aachen still 0 (German strip outside the Belgian/Dutch outlines). 67 cells and 18 blocks are shared with R05; `check_structures.py --registry` reports 0 duplicate object ids (block prism ids are synthetic per-block indices and are excluded). Landmarks: 20 written (3 new); the Ypres Cloth Hall belfry (70 m) was restored by 1934, so it stood in 1944; Tournai belfry 72 m flat/parapet; Tournai Cathedral uses the closest recipe (twin west + crossing = 3 of its 5 × 83 m towers; no four-corner-tower option). Follow-up 2026-12-01: two `bridge_arch` landmarks replace the generic decks. Arnhem John Frostbrug (deck way 6879707, the 1948 rebuild of the 1935 Rijnbrug on the same piers; three 14 m through-arch spans over the 604 m deck way, 18 m deck) and the Nijmegen Waalbrug (deck way 231509637 inside bridge relation 18561255; one 40 m through arch, 23.5 m deck; the real arch is 244.1 m over a 604 m bridge, so the deck way's 454 m is the modelled span and the approach spans stay generic). Both `replace_generic = false`; the deck ways are suppressed from the network (landmark_bridges 6879707 + 231509637) and the old truss/viaduct lines are gone. 22 landmarks (20 unchanged, 2 new); kept 5,964,118 of 18,017,387 (unchanged), 7,390,412 records, 14,440 cells, 1,019 blocks, 1,450,308 lines (was 1,450,310), 36,615 bridges (truss 1,829, viaduct 562), 193.7 + 69.8 MiB, digest `e4806fe2…` (15,461 files), 0 issues; 0 cells and 2 blocks changed (b_52_40 Nijmegen, b_52_42 Arnhem), no files added/removed; registry cross-check 277 shared cells / 66 blocks, 0 duplicate ids; tiles 3,785 s with 1 worker (the first 2-worker attempt on a fresh tile cache overran the 24 GiB cap and the OS killed a 15.7 GB worker; the retry reused the bucket pass and the 23 completed tiles). Screenshot `r06-arnhem-bridge-arch`. |
| R07 | `rhine-ruhr-1944` | Rhine–Ruhr | 50.3–52.0, 6.0–9.06 (Eder) | germany/nordrhein-westfalen, hessen, rheinland-pfalz | x | x | x | x | x | | | | R07 Rhine–Ruhr, 55,552 km², bounds [424000,152000,672000,376000] (lat 50.3–52.0, lon 6.0–9.06; the east edge reaches the Eder dam at 9.060 E); 3 extracts NRW 876.1 MiB `edda838c…` + Hesse 332.6 MiB `269e4df9…` + Rhineland-Palatinate 264.3 MiB `3b044a6f…` (1,473.0 MiB, Geofabrik 2026-11-29) + 3 `.poly`, GHSL R3_C19/R4_C19. `ownership = "extracts"`: R07 owns the German objects inside R06's rectangle — 4,533 R07 cells lie in it, 4,323 were not written by R06, 210 are shared (disjoint contents; blocks 300/252/48); registry cross-check 277 shared cells/66 shared blocks, 0 duplicate ids. Aachen, Mönchengladbach, Düsseldorf, Duisburg, Essen, Cologne, Kleve and Dortmund are built by R07; Dutch/Belgian objects stay R06. 13,809,541 buildings + 4,810,540 ways read, 10,464,618 footprints, 7,195,138 kept (68.75 %), 8,079,701 records, 12,180 cells, 783 blocks, 1,256,009 lines, 30,809 bridges (25,878 stone arch, 2,804 girder, 1,974 truss, 150 viaduct, 3 bascule), 58,524 meshes, 295.1 MiB (207.7 cells + 87.4 blocks), 5.44 KiB/km²; pass 1 1,973 s + tiles 2,760 s = 4,733 s with 2 workers (peak 2.73 GB main / 11.29 GB tile, buckets 1,882.7 MiB); digest `c33046a6…` (12,965 files), 0 issues. 30 m terrain covers all 20 64 km tiles; dams in 39_26 (Ennepe), 40_26 (Möhne/Sorpe/Lister), 41_26 (Eder). Era `rheinland`/palette: Ruhr/Lower Rhine red-brown brick, rendered grey/ochre/cream terraces, Bergisches Land/Sauerland slate-hung walls and slate roofs with Fachwerk, red tile on the Lower Rhine, 3–4 storey Gründerzeit townhouse, 1.5–2 storey Zechenkolonien; `[keep]` man_made works/mineshaft/headframe/blast_furnace/gasometer; opt-in slabs/halls/new_towns/post_war_estates/post_war_airports/levels and `[ghsl.built_density]` 0.30/0.50; new opt-in `[drop.post_war_heritage]` (runs before `[keep]`, 2 drops: Langer Eugen, Abgeordnetenhochhaus) with 6 tests. Box kept before→after: Chorweiler 1,421→159 (7.5 %; core 350 in the diagnosis, final 250), Wulfen 1,222→438 (23.1 %), Garath 926→14 (0.8 %), Ruhr-Universität 680→9 (0.8 %), Bonn government quarter 1,101→116 (8.0 %), Düsseldorf airport 70→62, Köln/Bonn airport 29→24, Essen ring-road 2,126→2,113, Dortmund ring-road 3,164→3,164, Gelsenkirchen Arena 849→828; controls Cologne Altstadt 2,949→2,949, Aachen 4,548→4,548, Zollverein 2,202→2,191, Welheim 773→765, Schmallenberg 1,501→1,495, Hattingen 2,515→2,508, Bonn Altstadt 3,928→3,926, Duisburg Ruhrort 1,220→1,214; post-war streets dropped Bonn 176, Chorweiler 372, Garath 482, Arena 6, Wulfen 481, Ruhr-Uni 319. Lignite opencast Garzweiler/Hambach have 0 footprints in the 2 km boxes (the 1944 villages are gone from OSM; no invented geometry). Bridges: Hohenzollern 1911 rail kept (236/239 m truss pieces through the 1948 repair areas), Deutzer 1915 kept (441/442 m girder), Mülheimer 1929 kept (956/1,096 m primary + 937 m secondary), Rodenkirchen 1941 kept (572 m girder), Oberkassel 1898/1976 same-site rebuild kept (`[bridges] keep`; 629 m truss ×2), Pfaffendorf 1934/1953 kept (358/359 m), Duisburg-Hochfeld rail kept (263/264 m truss), Neuwied rail kept as OSM short girder pieces (26/35 m; no long deck); Severins 1959 (cable-stayed), Zoo 1966, Rheinknie 1969, Fleher 1979 and Theodor-Heuss 1957 drop; Remagen Ludendorff 1919 is absent from OSM (no manual bridge-line support) — follow-up. 5 dam landmarks: Möhne (manual crest 650 m, 40 m gravity, upstream 92.8), Eder (relation multipolygon, manual crest 400 m, 48 m arch, upstream 264.2), Sorpe (manual crest 700 m, 69 m gravity as the closest section for the earth dam, upstream 207.4), Ennepe (OSM crest way, 41 m) and Lister (manual crest 235 m, 42 m); the three area/relation footprints are the whole masonry/embankment mass (OBB 555×80, 373×86, 657×186 m), so a thin manual crest is used. The reservoirs render as flat dark water at Möhne 213 m, Eder 243 m and Lister 306 m (HeightSource); the Sorpe DEM is not flat (318 m at the centroid vs 285 m 300 m north) and the shared 125 m polder mask ends at 552,375 E, so those dams rely on the height/landcover rule. Möhne's two crest towers were a follow-up (now done); the earth-embankment section is still not in the dam recipe. Follow-up 2026-12-01 (column 4): 28 landmarks added (33 total). Cathedrals/churches: Cologne (way 4532022, 157.38 m twin spires over a 61 m ridge), Aachen (20470246, 72 m west tower; octagon/choir not modelled), Xanten (45053062, 72/74 m towers built equal at 74 m), Altenberg (27999096, no towers), Bonn Minster (112526702, 81 m crossing tower), Essen (53212149, 35 m westwork + 38 m crossing), Düsseldorf St Lambertus (23445439, 70 m plain spire for the twisted one), Münster cathedral (40967526, 57.7 m twins), St Lamberti (97542159, 90.5 m), Soest Patrokli (178611697, 80 m), Paderborn (255378538, 93 m), Groß St. Martin (25270980, 75 m crossing tower; four turrets not modelled), Dortmund Reinoldi (34239929, 100 m in 1944). Castles/palaces: Schloss Burg (relation 10223099), Burg Altena (108332082, main building only), Drachenfels (11198453), Wewelsburg (3922836), Nordkirchen (24815139), Augustusburg (25187730), Benrath (13014237), Vischering (25923960), Hülshoff (83292820), Moyland (3322304). Industry/monument: Zollverein XII (60099736, works + the 106.25 m 1944 boiler-house chimney), Henrichshütte (92438369, steelworks) and the Hermannsdenkmal (node 241929305, 53.5 m flat belfry; the statue is not modelled). Bridges: Remagen (manual 330 m between the four surviving bridgehead tower ways 1573528161/62 and 1573529715/16; three 20 m through-arch spans, 2 × 2 20 m towers) and Müngsten (14265683, 107 m deck arch over the middle 36 % of the 522 m viaduct). New `bridge_arch` kind with `spans`/`towers_m`; dam `towers` (Möhne 2, Eder 2); the church recipe now builds `crossing_m`/`crossing_dome`. 68 generic footprints suppressed (church_tower 13, castle 9, chateau 7, church 7, cathedral 6, others 26); 21 cells and 20 blocks changed, none added/removed; the changed cells are the landmark cells (Cologne Altstadt −8 records for the cathedral and Groß St. Martin, Aachen −3, Zollverein −3, Hattingen −39 for the Henrichshütte, Bonn −4; Drachenfels, Nordkirchen, Augustusburg, Vischering, Remagen and the five dam cells are unchanged because their footprints carry no generic record), so controls change only by landmark suppression; kept 7,195,070 of 10,464,618 (was 7,195,138), 8,079,575 records (was 8,079,701), 58,520 meshes, 1,256,007 lines, 30,807 bridges (viaduct 148), landmark bridges 14265683 + 61479855 (the parallel Müngsten track), 295.1 MiB, digest `0d78082e…` (12,965 files), 0 issues; pass 1 1,929 s + tiles 2,659 s (2 workers, bucket 1,882.7 MiB) = 4,588 s. Skipped: Krupp Essen (the 1944 plant footprint is gone), the Deutsches Eck (no monument footprint in the extract, only viewpoint/bus-stop nodes), Marksburg (50.27 N) and Burg Eltz (50.18 N), both south of 50.3 N. Screenshots `r07-cologne-cathedral`, `r07-cologne-far`, `r07-remagen`, `r07-mungsten`, `r07-mohne-towers`, `r07-aachen`, `r07-zollverein`. |
| R08a | `brittany-1944` | Brittany | 47.2–48.9, −4.8–−1.0 | europe/france/bretagne | x | x | x | x | x | | | | R08a Brittany, 57,600 km² rectangle (46,856 km² ownership outline), bounds [-328000,-232000,-40000,-32000]; extract `europe/france/bretagne` 315.8 MiB `14bc8b69…` + 10.7 KiB `.poly` `c9505227…`, GHSL R4_C18; `ownership = "extracts"` (Brittany outline; the Breton band north of R02's 48.4 N edge and the Pays-de-la-Loire border; R08a is earlier so its outline wins the border). 30 m terrain 18/20 64 km tiles; the two absent are all-ocean (max sampled height −79 m). Era `bretagne` from `normandy`: granite/schist and whitewash walls, dark slate 45–55°, longère farmhouse; opt-in `post_war_estates` Rennes Villejean 971→76, Maurepas 3,081→587, Brest Bellevue 2,123→545; `post_war_airports` Rennes-Saint-Jacques 439→399 (40 airport drops) and Brest-Guipavas 161→152 (9); `[ghsl.built_density]` 0.30/0.50; settlement names Rennes/Brest 3 km. Diagnosis (one OSM pass, 2 km boxes): 229,464 footprints, before (normandy) 165,271 (72.0 %) → after 160,107 (69.8 %); controls Quimper 5,931, Vannes 4,443, Saint-Malo 743, Dinan 4,017, Locronan 611 and the Saint-Thurien bocage hamlet 334 unchanged; Lorient centre 5,931→5,931 (post-war reconstruction stand-in). U-boat pens: Lorient Keroman 1–3 (`building=bunker`/`military=bunker`) and Brest Base sous-marine (`building=yes`+`historic=bunker`) kept by the new opt-in `[keep] military = ["bunker"]` (building/man_made bunker too); the pens are the fort/industrial masses (eave 5–6.5 m; OSM has no height). Bridges: Pont Albert-Louppe (1930) kept; Pont de Recouvrance (1954) on the 1861 Pont National site in `keep` (way 1423115033); the 2011 Pont de Térénez dropped by way id (120303414/322248659/842201753/1426633385), the 1925 alignment stays as the old footway. Build: 2,910,791 footprints, 2,193,277 kept (75.4 %), 2,706,447 records, 6,895 cells, 500 blocks, 383,560 lines, 5,193 bridges (4,970 stone arch, 113 girder, 56 truss, 47 viaduct, 7 bascule), 100.6 MiB (78.4 cells + 27.1 blocks), 2.20 KiB/km²; pass 1 361 s + tiles 1,078 s = 1,439 s at 2 workers, peak RSS 2.74 GiB; ownership skipped 24 cells/9 blocks; digest `5cce6c46…` (7,397 files), 0 issues. 18 landmarks: Quimper 76 m twin spires, Rennes 68 m flat twins, Saint-Pol 50 m twins, Kreisker 78 m tower, Fougères/Vitré/Josselin/Suscinio/Fort La Latte/Brest castles, Île Vierge 82.5 m, Eckmühl 65 m, Pontusval 14.5 m, Pont Albert-Louppe (3 × 186 m, `deck`) and the `pen` kind at Brest + Keroman K1/K2/K3 (18/16/16/20 m, 5/5/5/7 bays); 104 generic records suppressed, bridge deck 190390497; Screenshots `r08-quimper`, `r08-saint-malo`, `r08-lorient-keroman`, `r08-bocage`, `r08-keroman-pens`, `r08-ile-vierge`, `r08-plougastel`. |
| R08b | `loire-1944` | Loire country (Pays-de-la-Loire, Centre-Val de Loire, Vendée, north Poitou-Charentes) | 46.1–48.9, −2.6–3.0 | europe/france | x | x | x | x | x | | | | R08b Loire, 150,528 km² rectangle (150,327 km² ownership outline), bounds [-168000,-352000,280000,-16000]; France pin 4,887.0 MiB `b735ad95…` (R02/R03/R05/R21d's lock, same file and SHA-256, never repinned) + `france.poly` 15.0 KiB `97870c5d…`, GHSL R4_C18/R4_C19; `ownership = "extracts"`; R02 (bounds-owned to 48.4 N), R03 (Paris) and R08a keep what they own, R08b writes the rest of Pays-de-la-Loire, Centre-Val de Loire, Vendée and north Poitou-Charentes. 30 m terrain 47/48 64 km tiles; the absent tile is all-ocean (max sampled height −41 m). Era `loire` from `lorraine`: white tuffeau with slate (Anjou/Touraine/Blésois), brick-and-stone Sologne/Orléanais, rendered Vendée farms with low canal tile, 3–4 storey tuffeau townhouse. Opt-in tables (one OSM pass, 2 km boxes, before→after kept): `post_war_estates` Orléans-La Source 265→5, Nantes Bellevue 1,250→573, Malakoff 900→298 (1,100 m), Tours Les Fontaines 2,279→1,083, Le Mans Les Sablons 2,197→756, Angers Belle-Beille 1,721→58, Saint-Nazaire Montoir 571→84, Chinon nuclear 198→22, Saint-Laurent 303→230; `post_war_airports` Nantes-Atlantique 100→88 (12) and Tours-Saint-Symphorien; `[ghsl.built_density]` 0.30/0.50; settlement names Nantes 3.5 km, Tours/Orléans/Angers/Le Mans 2.5 km. Controls Nantes Bouffay 3,927→3,853 (−1.9 %, the 1,100 m Malakoff circle clips the box edge), Angers château 5,104, Saumur 3,662, Tours Vieux 6,031, Amboise 2,996, Blois 4,961, Orléans centre 6,171, Chinon 2,453, Bourges 6,514, La Rochelle old port 5,373, Vouvant 155 and Poitiers 6,089 unchanged; overall 382,015 (64.9 %) → 373,901 (63.6 %). U-boat pens: La Pallice `building=bunker`/`military=bunker` (Base de Sous-Marins de la Pallice) kept by the new `[keep] military`/bunker entries; Saint-Nazaire's Base Sous-Marine (`building=yes`+`historic=memorial`) is kept by `[keep] tags`. Bridges: Tours Pont Wilson, Blois Jacques-Gabriel 1724, Saumur Pont Cessart, Orléans George-V 1760, Ancenis Pont Bretagne-Anjou and the Loire rail bridges are undated period decks and stay; the 1975 Pont de Saint-Nazaire (cable-stayed) and 1991 Pont de Cheviré decks drop (area date/structure plus explicit way ids); the 1973 L'Aquitaine and other motorway viaducts drop with the motorway road class; Pont René Thinat (1958, primary) is undated and dropped by its deck ways 50177842/656818742/1372630417 (1958, Wikipedia fr:Pont René-Thinat). Build: 7,603,607 footprints, 5,148,834 kept (67.7 %), 6,428,434 records, 23,067 cells, 1,487 blocks, 851,929 lines, 18,433 bridges (17,435 stone arch, 497 girder, 340 truss, 158 viaduct, 3 bascule), 244.5 MiB (184.0 cells + 72.3 blocks), 1.67 KiB/km²; pass 1 3,402 s + tiles 2,933 s = 6,335 s at 2 workers; ownership skipped 39 cells/31 blocks; registry cross-check 13 regions, 967 shared cells/278 blocks, 0 duplicate ids; digest `14441d24…` (24,556 files), 0 issues. 23 landmarks: Chambord (56 m lantern keep), the Loire châteaux (Chenonceau/Amboise/Blois/Saumur/Azay/Villandry/Cheverny/Ussé as `chateau`; Angers/Chinon/Langeais/Nantes as `castle`), Fontevraud abbey (manual), Tours/Nantes/Bourges/Orléans/Le Mans/Angers/Poitiers cathedrals and the `pen` kind at Saint-Nazaire and La Pallice; 47 generic records suppressed, 3 Pont René Thinat decks dropped (1958), fort 154→322 (about 170 `historic=bunker` footprints reclassified, 2 pen-suppressed); Screenshots `r08-nantes`, `r08-tours`, `r08-blois`, `r08-saint-nazaire`, `r08-la-source-{before,after}`, `r08-brittany-loire-border`, `r08-chambord`, `r08-chenonceau`, `r08-angers`, `r08-tours-cathedral`. |
| R09 | `germany-north-1944` | North Germany (Hamburg–Bremen–Berlin) | 52.0–54.5, 8.0–14.5 | germany/niedersachsen, bremen, hamburg, schleswig-holstein, mecklenburg-vorpommern, berlin, brandenburg, sachsen-anhalt | x | x | x | | x | | | | R09 North Germany, 182,528 km² rectangle [512000, 360000, 1008000, 728000] (lat 52.0–54.5 N, lon 8.0–14.5 E sampled along the edges; the UTM rectangle reaches about 51.2 N at 14.2 E and 55.8 N at 9 E). Eight state extracts, 1,385.2 MiB: Niedersachsen 511.5 MB `86b28842…`, Bremen 21.3 `30b2fbfc…`, Hamburg 54.3 `ad21c798…`, Schleswig-Holstein 159.7 `c4889e68…`, Mecklenburg-Vorpommern 129.1 `9893761a…`, Berlin 100.4 `83908799…`, Brandenburg 298.1 `c1c2c99b…`, Sachsen-Anhalt 178.1 `f189fc20…`, plus 8 `.poly` (51.6 KiB); `ownership = "extracts"`; GHSL R3_C19/R3_C20/R4_C20. 30 m terrain 54/56 64 km tiles; the two absent 30 m tiles (45,19) and (46,19) are open Baltic water NE of Rügen (310 of 45,632 2 km samples fall through to 0 m, no land gap). Ownership map: 35,662 built 2 km cells in the rectangle, 4,179 unowned (11.7 %); inside the intended lat/lon box 700 unowned (2.0 %) — 457 cells at 52.01–52.50 N/8.27–9.15 E (NRW north of R07's 52.0 bound: Minden-Lübbecke, Herford, Bad Oeynhausen) and 240 cells at 52.69–53.95 N/14.16–14.50 E (Polish Oder strip, Stettin/Świnoujście). Outside the box: Poland east of 14.5 (1,415 cells), Denmark/northern Schleswig (1,305), Saxony (517 at 51.22–51.64 N/12.26–14.33 E), western Lower Saxony/Grafschaft Bentheim-Emsland west of 8.0 (241); Thuringia is south of the rectangle and unowned. Follow-up rows, not built. 10.77 M buildings + 4.51 M ways read, 9,632,559 footprints, 7,528,332 kept (78.2 %), 8,483,844 records, 32,321 cells, 2,200 blocks, 1,388,274 lines, 29,924 bridges (25,878 stone arch, 2,300 girder, 1,492 truss, 172 viaduct, 82 bascule), 59,248 cell meshes, 1,630,551 block meshes, 216.1 MiB (1.46 KiB/km² on 151,906 km² ownership, 1.21 on the rectangle); archetypes farmhouse 2,609,455, house 2,134,681, townhouse 1,165,655, shed 799,560, barn 432,400, apartment 326,094, industrial 40,924, church 9,320, church_tower 9,336, chapel 4,188; drops tiny 969,101, garage(s) 340,314, roof 37,181, landuse 31,795, ghsl 562,273, estate 31,661, slab 21,925, halls 11,463, levels 11,955, new_town 4,058, start_date 5,061, airport 29; build 3,100 s tiles (pass 1 reused, merge 0 s), 51 m 42 s wall at 2 workers, peak RSS 5.79 GiB, worst tile 2.24 GiB, buckets 1,563.7 MiB; digest `518ea375…` (34,522 files), checker 0 issues, registry 14 regions/1,015 shared cells/287 shared blocks/0 duplicate ids. Era `norddeutsch`/palette: red/brown brick and brick Gothic, Fachwerk, Hallenhaus thatch/red pantile, grey-ochre stucco Mietskaserne, gable/half-hip roofs, long Hallenhaus `farmhouse`; opt-in `new_towns` (Wolfsburg 52.4423,10.8059 r2,200 with works core), 22 `post_war_estates` (Berlin five, Hamburg three, Bremen two, Hannover Mühlenberg, Rostock Lütten Klein, Schwedt new town/PCK, six nuclear plants), three `post_war_airports` (BER, Tegel, Fuhlsbüttel), `[ghsl.built_density]` 0.30/0.50 and north settlement names; `[keep] military` bunker/flak_tower, `building=hall`, `keep_name_contains` Halle/U-Boot/Bauhalle/Peenemünde/Reichswerke/Volkswagen/Germaniawerft; no `post_war_heritage` (the 1969 Fernsehturm drops by start_date; the 1932 Berolinahaus stays). Diagnosis 58 2 km boxes, 188 s, 33/33 controls 0.0 %: Märkisches Viertel 1,794→14, Gropiusstadt 1,544→6, Marzahn 1,093→25, Hellersdorf 1,155→24, Neu-Hohenschönhausen 1,873→6, Steilshoop 2,227→781, Mümmelmannsberg 1,533→785, Osdorfer Born 3,247→1,919, Neue Vahr 2,264→247, Tenever 1,928→505, Mühlenberg 1,962→740, Lütten Klein 571→4, Schwedt 1,566→479, Tegel 659→426, Wolfsburg new town 1,078→43, VW works box 660→503, BER 16→15, Fuhlsbüttel 249→241, Brokdorf 153→91, Brunsbüttel 43→13, Krümmel 295→139, Stade 184→76, Unterweser 35→0, Lubmin 43→2; post-war streets 5,994 ways (Marzahn 1,483, Hellersdorf 899, Neu-Hohenschönhausen 790, Lütten Klein 553, Gropiusstadt 457, Märkisches 455, Wolfsburg 452, Mühlenberg 200, Schwedt 215, …). Must-stay: Peenemünde shelters/Kraftwerk kept; Valentin `U-Boot-Bunker Valentin` 36,087 m² kept (actual OSM 53.217,8.503, 3.3 km north of the brief's 53.188); Humboldthain Flakturm, Heiligengeistfeld Flakbunker IV, Wilhelmsburg Energiebunker, Tempelhof `Flughafen Tempelhof` (1936–39) kept; Zoo and Friedrichshain towers absent in OSM; Elbe II/Fink II not mapped as buildings (sites redeveloped); VW works halls kept; Salzgitter Stahlwerk/Hochofen/Walzwerk kept (Strangguss post-war drops); Wilhelmshaven bunkers/works kept; Kiel LSB-1400 Germaniawerft bunker kept. Bridges: Köhlbrand 1974 and Kattwyk 1973 undated decks dropped by id; Neue Bahnbrücke Kattwyk dropped; Fehmarnsund 1963 only a dated `man_made=bridge` area, no deck way, so no crossing is drawn; Rügendamm 1936 kept; 2007 Strelasund dropped as dual carriageway; Rendsburg 1913 and Hochdonn 1920 kept; Hamburg Freihafenelbbrücke 1929 and 1927 rail decks kept, Neue Elbbrücke/Norderelbbrücke dropped; Glienicker 1949 same-site kept by id; Oberbaum 1895 kept; Magdeburg Stern/Jerichower/Friedensbrücke kept, Neue Strombrücke 6 undated decks dropped by id; Lauenburg 1951 road/rail rebuilds kept on the 1878 site; Autobahn bridges dropped with the motorway class. Screenshots `r09-luebeck`, `r09-hamburg-port`, `r09-berlin-mitte`, `r09-berlin-marzahn-{before,after}`, `r09-peenemuende`, `r09-heide-farms` (Bispingen on the Heide geest; Wilsede has 2 OSM footprints and Undeloh 0, so the Heide fabric is sparse; the Altes Land Hallenhaus control at 53.520,9.700 is flooded by the runtime water mask — polder-mask gap), `r09-bremen`, `r09-r07-border` (R07's north edge is at 52.0; the NRW north-of-52 strip is unowned, so the palette seam is interrupted by a gap, not a clean seam). No landmarks; follow-up: Lübeck Holstentor+Marienkirche, Hamburg Michel+Nikolaikirche, Berlin Reichstag/Brandenburger Tor/Dom/Zoo flak tower, Potsdam Garnisonkirche, Stralsund Marienkirche, Schwerin castle, Magdeburg cathedral, Bremen Dom. |
| R10 | `germany-south-austria-1944` | Southern Germany & Austria | 47.2–50.3, 8.0–16.5 | germany/bayern, baden-wuerttemberg, austria | x | x | x | | x | | | | R10 Southern Germany & Austria, 337,920 km² rectangle [584000,-176000,1288000,304000] (lat 47.2–50.3 N, lon 8.0–16.5 E sampled along the whole edge; grid convergence moves the corners). Three extracts, 2,224.1 MiB: Bayern 820.0 MiB `72f74d90…`, Baden-Württemberg 625.0 `2c210cf2…` (new 261201 pin; R21b keeps its older 261130 pin) and Austria 779.2 `176f3543…`, plus 3 `.poly` 54.2 KiB; `ownership = "extracts"`; GHSL R3_C19/R4_C19/R4_C20. 30 m terrain 96/96 64 km tiles and 84,480/84,480 2 km samples; the alps-1944 50 m patch covers 47.2–48.8 N / 6.5–13.5 E (western/central Alps), the eastern Alps rely on the 30 m set; no gap. Ownership map (2 km cells with a GHSL-1975 built pixel): 79,031 built, 26,999 unowned (34.2 %); inside the intended box 12,976 = Bohemia/Moravia 10,820, Switzerland 1,401, Hesse south of R07's UTM edge (Darmstadt/Offenbach) 681, other 74; outside 14,023 = Thuringia/Saxony/Hesse north 7,258, Italy/Slovenia/Croatia south 3,291, Slovakia/Hungary east 2,973, France/Switzerland west 501. Switzerland and the other neutral/foreign countries deliberately stay empty. Earlier regions: R21b overlaps 3,473 cells (3,369 wholly), R21c 1,606 (1,414), R07 3,335 (3,322); all three are extract-owned, so the builder skipped 0 whole cells/blocks and the registry cross-check reports 1,121 shared cells / 312 shared blocks with 0 duplicate object ids (R21b keeps the southern Baden-Württemberg objects; R10 writes only its own). 14,110,259 footprints, 11,335,818 kept (80.3 %), 12,826,188 records, 2,856,755 lines, 94,177 cell meshes, 2,722,497 block meshes, 45,686 cells, 3,067 blocks, 89,704 bridges (81,978 stone arch, 4,620 girder, 2,626 truss, 478 viaduct, 2 bascule), 385.0 MiB (2.00 KiB/km² on 197,101 km² ownership, 1.17 on the rectangle); archetypes house 4,551,418, farmhouse 2,875,307, townhouse 1,783,259, shed 895,804, barn 711,217, apartment 410,339, industrial 67,424, church_tower 19,403, church 19,380, chapel 13,631, station 2,710, chateau 2,157, hangar 1,082, fort 596, castle 537, abbey 408, water_tower 361, manor 95, chimney 62, cathedral 23, windmill 4, lighthouse 4; drops tiny 1,240,343, garages 771,915, ghsl 525,630, roof 49,743, landuse 22,269, halls 19,885, slab 17,525, start_date 17,484, levels 13,356, modern:retail 13,536, estate 8,743, airport 10; 1,312 post-war streets. Build 2 workers, 24 GiB cap: pass 1 reused (2,924.5 MiB buckets), tiles 4,695 s, merge 1 s, wall 1 h 18 m 17 s, peak RSS 5.40 GiB main / 5.40 GiB worst worker (5,660 MB main, 5,527 MiB worker); no split (under 4 h and 600 MiB). Checker 0 issues, digest `53fe27f5…` (48,754 files), registry 15 regions. Era `sueddeutsch`/palette: Franconian and Swabian Fachwerk and red sandstone, Old Bavarian pastel ochre/white stucco with red tile and onion-dome towers, alpine timber farmhouses with 20–32° wide eaves, Vierkanthof farms and 4–5 storey Gründerzeit stucco blocks, one farmhouse mix (the era format has no latitude-dependent defaults). Rule diagnosis (`diagnose_rules.py`, 61 boxes of 2 km, 3,275 s total, 3,990 MiB peak, 19/19 controls 0.0 %): Neuperlach 1,167→11, Olympiapark 631→142, Allianz Arena 131→101, Messe Riem 423→59, Langwasser 284→3, Asemwald 1,121→846, Augsburg university 926→616, Alterlaa 3,179→2,555, UNO-City 888→427, Großfeldsiedlung 2,532→824, Ingolstadt refineries 444→5, Gundremmingen 54→7, Isar/Ohu 116→55, Grafenrheinfeld 104→80, Zwentendorf 12→0, Neckarwestheim 341→274, Philippsburg 53→5, Garching 216→53, Munich airport MUC 39→0, Schwechat 22→18 (5 terminals/hangars); controls Rothenburg, Bamberg, Regensburg Altstadt, Würzburg, Marienplatz, Augsburg, Ulm, Tübingen, Salzburg, Innsbruck, Innere Stadt, Ottakring, Graz, Linz, Hallstatt, Oberammergau, Ramsau, Mostviertel and Iphofen unchanged. Graz Liebenau/Puntigam (1,713/2,065 kept) show no clean estate separation; the rules leave them as period stand-ins. Must-stay (verified in the pinned PBF): Schweinfurt SKF/Kugelfischer (50.040,10.222) 2,625→2,625; Regensburg Prüfening (49.020,12.040) 1,689→1,689; Obertraubling (48.960,12.170) 1,215→1,215; Augsburg Haunstetten (48.330,10.900) 1,252→942, the 310 drops are Universität Augsburg buildings on the works site, not the period halls; Kongresshalle 57,994 m² `historic=building` at 65 m and Steintribüne 13,254 m² at 40 m kept; Führerbau/Haus der Kulturinstitute 4,218 m² heritage 1937 and Haus der Kunst 9,707 m² 1937 kept; Munich-Riem Wappenhalle 1,117 m² historic at 295 m kept (the 414 Messe drops are the post-war fair); Augarten Flakturm 2,232 m², Arenbergpark MAK-Tower 3,684 m² and Feuerleitturm 1,392 m², Esterházypark Flakturm 1,454 m² all `building=bunker` kept; the Stiftskaserne tower is not separately mapped within 300 m (the barracks complex is); Linz VOEST Warmwalzwerk 261,017 m², LD3 65,572 m² and voestalpine 48,680 m² `man_made=works` kept (the post-war halls inside the 1938 works are not separable); Steyr works corrected from the brief's 48.040,14.420 (old town) to 48.033,14.410 (Objekt 22/ZF Steyr, about 900 m south) and kept by name; Wiener Neustadt works kept (FRA hangar 1,235 m², a 16,464 m² `man_made=works` hall); Friedrichshafen Ludwig Dürr Halle 26,365 m² and the named/`Halle` works kept (unnamed 44,775 m² halls drop); Burghausen Wacker kept by name (anonymous `LP…` halls drop); Kehlsteinhaus 1,013 m² historic 1938 kept; Dachau keeps what OSM has, the Jourhaus, Bunker, old and new crematoria, reconstructed barracks and watchtowers (all `historic`), the post-war memorial chapels (1960/1967/1995) are kept by `building=chapel`, nothing was added. Bridges: Regensburg Steinerne Brücke kept (1711/undated decks; the 1146 pedestrian deck is a footway and not drawn), Würzburg Alte Mainbrücke kept (1703/undated decks), Vienna Reichsbrücke kept with same-site way ids 11362300/371685474 (1937 site, 1980 rebuild), Floridsdorfer Brücke and the Nordbahn rail deck are undated and kept, Europabrücke Innsbruck (1963) and Kochertalbrücke (1979) drop with the A13/A6 motorway class, Passau and Ulm undated decks kept, Ulm 1949 Donaustraße/2006 Steinerne Brücke/2021 Donausteg drop by start_date, post-war Autobahn and dual-carriageway decks drop with the class. Screenshots `r10-rothenburg`, `r10-munich`, `r10-munich-neuperlach-{before,after}`, `r10-nuremberg-rally-grounds`, `r10-schweinfurt`, `r10-alpine-village` (Ramsau under the Watzmann), `r10-vienna`, `r10-vierkanthof`, `r10-r21b-border`; the border pose shows no geometry seam, only the cooler cream/grey R21b palette west of the line against the redder R10 tile east of it. No landmarks; follow-up: Munich Frauenkirche/Theatinerkirche, Nuremberg Kaiserburg/St. Lorenz, Regensburg Dom, Ulm Münster (161 m), Bamberg Dom, Würzburg Residenz/Marienberg, Neuschwanstein, Salzburg Hohensalzburg/Dom, Vienna Stephansdom/Hofburg/Riesenrad, Melk Abbey, Innsbruck Hofkirche, Augarten flak tower; unnamed works halls (Friedrichshafen, Wiener Neustadt, Burghausen, Augsburg) need a works-area rule or manual landmark; Graz Liebenau has no clean estate; the Vienna Stiftskaserne tower is unmapped; R21b and R10 use different Baden-Württemberg snapshots (261130 vs 261201). |
| R11 | `england-wales-1944` | England rest & Wales | 50.0–54.0, −5.8–1.8 | great-britain/england, wales | | | | | | | | | East Anglia bomber bases |
| R12 | `italy-central-south-1944` | Italy central & south | 40.5–42.5, 11.5–16.0 | italy/centro, sud | | | | | | | | | Rome, Cassino, Anzio; terracotta |
| R13 | `italy-north-1944` | Italy north (Po valley) | 44.0–46.5, 7.0–13.5 | italy/nord-ovest, nord-est | | | | | | | | | keep trams in Milan |
| R14 | `provence-1944` | Southern France (Provence) | 43.0–44.5, 4.5–7.6 | france/provence-alpes-cote-d-azur | | | | | | | | | Operation Dragoon |
| R15 | `denmark-norway-1944` | Denmark & southern Norway | 54.5–60.5, 5.0–12.8 | denmark, norway (subset) | | | | | | | | | wooden churches |
| R16 | `czech-poland-west-1944` | Czechia, Poland west, Silesia | 49.0–54.5, 12.0–19.5 | czech-republic, poland (subset) | | | | | | | | | P9 fill likely |
| R17 | `balkans-romania-1944` | Romania & Balkans (Ploiești) | 43.5–46.5, 20.0–27.0 | romania, serbia, bulgaria (subset) | | | | | | | | | refinery archetype; P9 fill |
| R18 | `med-islands-1944` | Mediterranean islands | Sicily, Sardinia, Corsica, Malta, Crete | italy/isole, france/corse, malta, greece (subset) | | | | | | | | | |
| R19 | `scotland-north-england-1944` | Scotland & northern England | 54.0–58.7, −6.5–−1.0 | great-britain/scotland, england (subset) | | | | | | | | | |
| R20 | `eastern-front-1944` | Eastern Front (Belarus, Ukraine, Baltic) | 49–58, 21–35 | belarus, ukraine, baltic | | | | | | | | | mostly P9 fill + Tier B |
| R21a | `wallonia-ardennes-1944` | Wallonia south & Luxembourg | 49.4–50.6, 3.2–6.6 | europe/belgium, europe/luxembourg | x | x | x | x | x | | | | Gap filler found 2026-11-30: no region covered Mons, Charleroi, Namur, Liège-south, the Ardennes (Bastogne, Bulge 1944–45), Reims, Metz, Nancy, Strasbourg. `ownership = "extracts"` so it only takes objects no earlier region owns; Maginot/Westwall forts as landmarks. R21a bounds [240000,32000,512000,200000] (45,696 km²); extracts europe/belgium 667.9 MiB `0c58d507…` (R06's pin, same file and SHA-256) + europe/luxembourg 45.8 MiB `6cc9f0d9…` (new), 2 `.poly`; GHSL R4_C19; 30 m terrain 10/10 tiles; 5,613,052 buildings + 1,282,691 ways read, 1,391,029 footprints, 1,008,242 kept (72.5 %), 1,167,445 records, 3,237 cells, 248 blocks, 163,340 lines, 3,935 bridges (3,537 stone arch, 201 girder, 161 truss, 34 viaduct, 2 bascule), 41.3 MiB, 0.93 KiB/km²; pass 1 804 s peak 2.36 GB + tiles 540 s at 2 workers (worst tile 5.7 GB), buckets 838.4 MiB; digest `0731b483…` (3,487 files), 0 issues. Era `ardennes`; opt-in post-war estates Kirchberg 1,175 → 142 (a 250 m core-only entry keeps the old village) and Sart-Tilman 365 → 0, airports Findel and Gosselies, slab 751, halls 955; `[bridges] drop` the 1966 Grande-Duchesse Charlotte, Adolphe (1903) and the Dinant/Namur Meuse decks kept (undated); controls Dinant, Bastogne, Namur citadel, Luxembourg old town 0 changed. 7 landmarks: Dinant citadel + collegiate (93 m onion spire read as an octagonal tower), Bouillon, Vianden, Clervaux, Adolphe (1903 stone deck arch, 85 m span), Luxembourg cathedral (65 m spire on a node footprint); 13 generic records suppressed, Adolphe deck 26774765; Screenshots `r21-dinant`, `r21-luxembourg`, `r21-bastogne`, `r21-luxembourg-adolphe`, `r21-vianden`. |
| R21b | `upper-rhine-1944` | Upper Rhine: Alsace & Baden | 47.4–49.1, 6.8–8.3 | europe/france/alsace, europe/germany/baden-wuerttemberg | x | x | x | x | x | | | | Upper Rhine, bounds [520000,-160000,664000,48000] (29,952 km²); extracts alsace 126.3 MiB `bc34c726…` + Baden-Württemberg 624.9 MiB `2100c84b…` (both new; R10 will reuse the Baden pin), 2 `.poly`; GHSL R4_C19; 30 m 12/12 tiles; 3,303,268 buildings + 1,308,614 ways, 2,652,381 footprints, 1,841,855 kept (69.4 %), 2,078,370 records, 4,730 cells, 322 blocks, 395,050 lines, 11,409 bridges (10,557 stone arch, 506 girder, 327 truss, 17 viaduct, 2 bascule), 81.3 MiB, 2.78 KiB/km²; pass 1 552 s peak 1.80 GB + tiles 751 s at 2 workers (worst 4.2 GB), buckets 495.9 MiB; digest `ae5b9610…` (5,054 files), 0 issues. Era `alsace`; estates Wacken 2,538 → 2,324, Hautepierre 1,753 → 29 (plus a 120 m core-only entry for Villa Hatt), Esplanade 2,694 → 2,540, airport Entzheim 21; controls Petite France, Colmar, Riquewihr, Freiburg 0; the 1861 Strasbourg–Kehl rail bridge kept, Pont de l'Europe (1960) dropped by its inherited area date. The Baden and France outlines overlap 236.1 km² / 6,301 footprints, but one region and palette covers both banks, so there is no seam. 6 landmarks: Strasbourg (north spire 142 m), Freiburg (116 m, `cathedral` with one west tower), Colmar St Martin (58 m), Haut-Kœnigsbourg (keep 30 m), Mont Sainte-Odile (manual abbey, no towers), Breisach St Stephan (68 m); 11 generic records suppressed; the 1861 Strasbourg–Kehl rail bridge stays generic (not an arch); Screenshots `r21-colmar`, `r21-strasbourg`, `r21-strasbourg-cathedral`, `r21-freiburg`. |
| R21c | `saar-pfalz-1944` | Saarland & Palatinate | 49.0–50.6, 6.0–8.3 | europe/germany/saarland, europe/germany/rheinland-pfalz | x | x | x | x | x | | | | Saarland and Palatinate, bounds [440000,8000,640000,216000] (41,600 km²); extracts saarland 52.7 MiB `eebf5889…` (new) + rheinland-pfalz 264.3 MiB `3b044a6f…` (R07's pin, same file and SHA-256), 2 `.poly`; GHSL R4_C19; 30 m 11/11 tiles; 2,921,195 buildings + 1,111,242 ways, 2,228,946 footprints, 1,773,914 kept (79.6 %), 1,944,050 records, 4,346 cells, 305 blocks, 322,249 lines, 7,605 bridges (6,688 stone arch, 558 girder, 316 truss, 43 viaduct), 74.0 MiB, 1.82 KiB/km²; pass 1 381 s peak 1.34 GB + tiles 666 s at 2 workers (worst 3.7 GB), buckets 453.9 MiB; digest `e82d4992…` (4,653 files), 0 issues. Era `pfalz`; Eschberg 956 → 531, Ensheim airport 2 (the 9,129 m² terminal already falls to the slab rule; a Güdingen circle was rejected because it caught the old village core and a kindergarten), controls Saarbrücken centre stand-in, St Johann, Trier and Bernkastel-Kues 0; Trier's Roman Römerbrücke kept (undated unclassified deck), the A1/A61 viaducts dropped with the motorway class. The Saarland and France outlines overlap 107.3 km² / 22,620 footprints on the Forbach strip; R21c is earlier, so that strip takes the pfalz palette — at 300 m the border rows read like Lorraine (`r21-saar-border`), no visible seam, order kept. 6 landmarks: Porta Nigra (30 m flat belfry), Trier (45 m west towers), Mainz (83 m crossing tower), Ludwigskirche (50 m flat tower), Cochem (25 m keep), Trifels (30 m keep); Burg Eltz/Marksburg are R07's and the Westwall is skipped; 21 generic records suppressed; Screenshots `r21-trier`, `r21-saar-border`. |
| R21d | `champagne-lorraine-1944` | Champagne & Lorraine | 48.0–50.2, 3.2–7.2 | europe/france | x | x | x | x | x | | | | Champagne and Lorraine, bounds [248000,-128000,576000,160000] (94,464 km²); France pin 4,887.0 MiB `b735ad95…` (R02/R03/R05's lock, same file and SHA-256), `.poly`; GHSL R4_C19; 30 m 27/27 tiles; 15,947,351 buildings + 3,784,951 ways, 3,757,607 footprints, 2,494,202 kept (66.4 %), 3,002,434 records, 13,653 cells, 967 blocks, 452,532 lines, 14,172 bridges (13,226 stone arch, 432 girder, 424 truss, 68 viaduct, 22 bascule), 113.0 MiB, 1.22 KiB/km²; pass 1 3,312 s peak 13.6 GB + tiles 1,335 s at 2 workers, buckets 1,435.1 MiB; digest `afd3b077…` (14,622 files), 0 issues; ownership skipped 23 cells / 21 blocks of earlier regions. Era `lorraine`; estates Haut-du-Lièvre 3,578 → 1,202, Metz-Borny 1,295 → 341, Reims Croix-Rouge 2,636 → 1,179, Metz Amphithéâtre 4,028 → 3,942; controls Metz centre, Nancy, Reims, Sedan and the Pulligny village-rue 0 changed, Verdun +1; Hayange/Florange unchanged (the 1944 works kept via `man_made=works`, the large post-war halls dropped); the Metz Moselle bridges are undated and kept. Post-R21 ownership map of the 1,995 built 2 km cells: 8 unowned (0.4 %), the Belfort–Montbéliard strip at 47.56–47.67 N / 6.47–6.88 E, outside the Alsace outline and south of R21d's 48.0 bound. 11 landmarks: Reims (81 m flat twins), Metz (88 m; the 69 m south tower is not modelled), Toul (65 m flat twins), Verdun (60 m), Laon (three of five towers at 56 m), Châlons (50 m flat), Troyes (60 m), Sedan (keep 30 m), Douaumont and Vaux forts (6 m walls, 14 m casemates) and the Douaumont ossuary tower (46 m flat belfry); Saint-Quentin is R05's and the Maginot ouvrages are skipped (whole landuse, no fortress kind); 20 generic records suppressed, fort 625→714 (+89 net; the two fort landmarks suppress 2 more); Screenshots `r21-metz`, `r21-reims`, `r21-lorraine-village`, `r21-haut-du-lievre-{before,after}`, `r21-reims-cathedral`, `r21-douaumont`. |

Order is gameplay priority; R02–R07 first. A region may be split further when its
build exceeds 4 h or its bundle exceeds 600 MiB — split along the 8 km grid and add rows.

### Phase 3 — Tier B continent

C1 [ ] Pilot Tier B on France; measure KiB/km² and draw calls at 3,000 m; adjust the
   simplification and the settlement threshold until within budget.
C2 [ ] Build Tier B for the whole theatre in 512 km chunks (resumable via P4).
C3 [ ] Package Tier B as `structures-continent-tier-b.tar.xz`; record size.
C4 [ ] Review: flight from Normandy to Berlin at 3,000 m with telemetry; no empty
   regions inside the land mask, no seams at Tier A/B boundaries.

### Phase 4 — closing

E1 [ ] Update `architecture/structures.md`, `terrain-and-maps.md`, `building.md`
   (bundle list and sizes), AGENTS current state; close the spec.

## Acceptance and verification

**Valid today** (before P2): the playbook §4.1 recipe —

```bash
python3 tools/mapgen/fetch_structure_sources.py --theatre <id>
python3 tools/mapgen/build_structures.py --theatre <id>
python3 tools/check_structures.py game/assets/terrain/<id>/structures/manifest.json   # 0 issues
python3 tools/check_structures.py game/assets/terrain/<id>/structures/manifest.json --digest
python3 -m unittest discover -s tests/python
```

plus the manual in-game review (§4.6) and a telemetry run read by hand (§4.7).

**Target per-region gate — valid from P12** (not runnable yet; missing pieces are
deliverables, not regressions): `build_structures.py --tiled --workers N` (P4),
`--structures-test` with flight paths from `tools/structures_flight_paths.py` (P12),
structure counters and `check_telemetry.py --budget structures` (0009 step 16 + P12;
today `check_telemetry.py` has one fixed budget tuple and no structure counters),
`package_terrain.py --structures` (P8).

```bash
python3 tools/mapgen/build_structures.py --theatre <id> --tiled --workers 8       # P4
python3 tools/structures_flight_paths.py --theatre <id> > paths.json                    # P12
godot --headless --path game scenes/Main.tscn -- --structures-test paths.json --telemetry
python3 tools/check_telemetry.py <log> --budget structures                              # P12: PASS
python3 tools/package_terrain.py --structures <id> --out build/terrain                  # P8
```

Always green before merge: `dotnet test`, `dotnet build game/IronSkies.Game.csproj`,
`python3 tools/check_licenses.py`, takeoff 832 m, mission landed=1, net smoke.

Region done = all eight columns ticked, numbers in Notes (footprints, kept %, records,
lines, bridges, MiB, KiB/km², perf), JPEGs committed.

## Risks and decisions

- **One projection for the continent (UTM 30N).** Far-east regions get scale error
  (~4 % at 16° from the central meridian) and grid convergence; acceptable because
  terrain, ortho and simulation use the same frame (ADR-0006). Do not reproject
  structures differently from terrain.
- **OSM is modern and uneven.** Cadastre imports (FR, NL, BE, DK, ES) are complete;
  UK, IT, DE good; the east is sparse → P9 procedural fill and Tier B carry it.
- **Things that no longer exist** (the Ludendorff Bridge at Remagen, demolished bridges
  and stations, lost industrial sites) need manual landmark entries
  (`source = "manual"` in `landmarks.toml`) — never invented geometry in code.
  **Places already destroyed by June 1944** (Rotterdam centre 1940, Coventry centre
  1940, Monte Cassino abbey Feb 1944) appear intact from modern OSM; they need ruin
  overrides, deferred to the damage-state work (ADR-0003).
- **Build cost.** France alone is ~4 GiB of PBF and tens of millions of footprints;
  without P4 a build cannot finish. P4 is the critical path.
- **Below-sea-level land (polders).** Offline height estimates treated ≤ 0 m as sea and
  the runtime terrain rendered ≤ 0.5 m as sea, so Dutch polders (≈ −5 m) were flattened
  to sea level. Fixed 2026-11-30 with one shared correction mask
  (`game/assets/water/polder-mask.json`, 125 m, Copernicus GLO-30/GLO-90 WBM) plus a
  June 1944 water override for Eastern/Southern Flevoland and Markerwaard. Land keeps
  its real negative height; sea, lakes and rivers stay water. The runtime uses the mask
  for the near mesh, terrain tint, sea plane and `WaterGround` collision; the offline
  `HeightSource` uses the same file for elevations and bridge depth. Existing bundles
  are byte-identical; rebuilding R04/R05 changes only low cells (Moëres 0 → −2 m, Fens
  0 → −1.58 m). Small water bodies inside the 125 m mask still have blocky edges; a
  vector 30 m water mask is the follow-up if they matter at low altitude.
- **Package size.** Tier A everywhere would be ~40 GiB; hence tiers and optional
  per-region bundles.

## Remaining work

1. Pipeline P1–P8 and P12 done; R01 + R02 stream together. Next: R02 columns 4–8
   (landmarks running), era tuning (modern industrial halls near Bayeux pass the
   filter), then R03 Paris.
2. Spec 0009 steps 13–16 in parallel (landmarks, dams, obstacle query, telemetry).
3. R02 as the first rollout region using the playbook unchanged; fix the playbook where
   it was unclear.

## Changelog

- 2026-11-28 — `20f6730` — spec created: tiers, pipeline sub-tasks P1–P12, regions
  R01–R20, Tier B C1–C4, playbook.
- 2026-11-28 — `f231975` — review resolutions: theatres/ is the region directory, ids with year, `--theatre` flag, bundle path, ownership registry, acceptance split into today/target, P1 digest baseline (`check_structures.py --digest`).
- 2026-11-28 — `e3e38f0` — P2 bounds decided: `bounds_m` in local metres on the 8 km grid, `structures.toml` sole authority (no equality with `[geodesy]`), Normandy → ±24 km with a band-limited diff check.
- 2026-11-28 — `36cb8e2` — P1: per-archetype defaults (`[archetypes.*]`) and global `[roof_tags]` moved to `era/normandy.toml`; Normandy digest unchanged (`e6ee8b8d…`, verified by an independent clean rebuild). Implemented by DeepSeek V4.1 Flash via OpenCode, reviewed by Claude.
- 2026-11-28 — `82ce424` — P6: offline golden fixture (`tests/data/structures/mini.osm`, 9 end-to-end tests, injectable `build()` inputs, CI installs osmium + rasterio); Normandy digest unchanged; found the L2 notch bug. Implemented by DeepSeek V4.1 Flash via OpenCode, reviewed by Claude.
- 2026-11-28 — on `7b97c53` — P2 follow-up: GHSL is sampled at footprint centroids in the source raster instead of warped, making the era mask extent-invariant; Normandy digest `57cafa8d…` (465 files), kept 192,445 → 192,289, `ghsl` drops 12,668 → 12,824. Implemented by DeepSeek V4.1 Flash via OpenCode.
- 2026-11-28 — `7b97c53`, `b65325a` — P2: `[region] bounds_m` + tier, ids-only ownership registry, terrain-free regions, GHSL sampled in the source raster (extent-invariant; first attempt's legacy-window overlay rejected in review). Normandy ±24 km: 434 cells, digest `57cafa8d…` (465 files). DeepSeek, reviewed by Claude.
- 2026-11-28 — `2a02b0b` — L2 notch fix: block membership by representative point; Normandy +222 prisms (30,516), cells unchanged, digest `46c5a005…`. DeepSeek, reviewed by Claude.
- 2026-11-28 — `4a5d78b` — P3: `[osm] extracts` list, per-extract lock (Normandy migrated in place, no repin), first-occurrence dedupe of buildings/landuse/places/ways; split-fixture test proves dedupe. Normandy cells/blocks unchanged, digest `d8b9da33…` (manifest `sources` only). DeepSeek, reviewed by Claude.
- 2026-11-28 — on `feature/0010-p4a-tiles` — P4a follow-up: one ownership point for output cells/blocks (the simplify(0.3) centroid that keys the cell), a 200 m decision margin for neighbour/density/landmark inputs, and a P4b/P4c note on the 270 MiB bucket size. Implemented by DeepSeek V4.1 Flash via OpenCode.
- 2026-11-28 — `e8e88e9` — P5: `tools/mapgen/height_source.py` chain (region layer → 30 m → 90 m → 250/500 m → 2 km tiles, lazy LRU); Normandy interior unchanged, 20–24 km band now real heights (2 viaducts → stone arch); digest `c8f0a21e…` after merging 13a. DeepSeek, reviewed by Claude.
- 2026-11-28 — `b6020b1`, `c99f12c` — P4a: 64 km tiled build (bucket → per-tile build → merge) byte-identical to the single pass incl. manifest; ownership follows the cell key (fixed in review); verified after merging P5: single = tiled = `c8f0a21e…`. DeepSeek, reviewed by Claude.
- 2026-11-28 — `bfe3bf2` + review fix — P4b: `--tiled --workers N`, bucket/tile markers keyed by inputs + code hash (GHSL and height-source keys added in review), JSONL log, stale-file cleanup, 8 resume tests. Normandy 4 workers 2 m 3 s (single 3 m 30 s), no-op rerun 0.37 s, digest `c8f0a21e…`. DeepSeek, reviewed by Claude.
- 2026-11-28 — `9fa03d2` — P8: `package_terrain.py --structures <id>` / `--structures-all` (deterministic `structures-<id>.tar.xz`, checker-gated, digest in the manifest), `fetch_terrain_bundle.py` installs and verifies `kind: structures`; Normandy archive 8.7 MiB (cells already zlib, xz gains ~0 %). DeepSeek, reviewed by Claude.
- 2026-11-29 — `eb89c69` — P12 (+0009 16b): `tools/structures_flight_paths.py` (densest non-adjacent cells, 16 km passes + chain) and `--structures-test` scripted fixed-AGL flight; `check_telemetry.py --agl`. Normandy 4 paths/74 km: AGL ±25 m 99.8 %, worst streaming 2.8 ms, PASS. DeepSeek, reviewed by Claude.
- 2026-11-29 — `5811875`, `f1f927b`, `a856fd2` — P4c: streaming pass 1, disk node index, compact columnar buckets (Normandy 270 → 67 MiB), RSS cap, tower hand-off across tiles, >400 m box split; R02 `seine-cotentin-1944` on the France extract (numbers in the table). Review: registry prefix per region (later regions no longer change earlier digests or invalidate their caches), `--tile-cache`. Verified on merged code: Normandy `33984ec3…` unchanged, R02 `63602d30…`. DeepSeek, reviewed by Claude.
- 2026-11-29 — `55f1a9f` — P7: the streamer discovers every `res://assets/terrain/*/structures/manifest.json`, orders regions by registry, merges cells/blocks/landmarks with per-region palettes; Caen → Bayeux border flight PASS (worst 2.2 ms), no seam at x = −24 km, Normandy-only images identical. DeepSeek, reviewed by Claude.
- 2026-11-29 — `35e74ed` — R02 column 4: `theatres/seine-cotentin-1944/landmarks.toml` (Bayeux and Rouen cathedrals, Saint-Ouen, Château Gaillard, Falaise, Mont-Saint-Michel abbey, Fort du Roule); digest `f11121d1…` (10,442 files). Recipe follow-up: crossing towers/spires (Rouen 151 m) and per-landmark tower heights. DeepSeek, reviewed by Claude.
- 2026-11-29 — `632822a` — R02 rebuilt with the Normandy era tuning: 3,122,166 records (slab 4,602, halls 3,546 dropped), digest `6b6fa242…`; R02 build peak RSS rose to 15.5 GB (landuse polygons now read for industrial/railway/port; concurrent R03 build) — watch on R04+. DeepSeek, reviewed by Claude.
- 2026-11-29 — `d38dbcf` — 0.3: spec 0009 step 15 obstacle query merged (prerequisite for P11).
- 2026-11-29 — `834c783` — 0.2: dam recipe merged (gravity + arch); narrow gorges need finer terrain than the 30 m DEM to read well (check Möhne/Eder in R07).
- 2026-11-29 — `64d1a94` — R03 Paris: columns 1–3 (config, build, checker 0 issues); independent rebuild reproduces digest `e958b649…` (5,353 files). Era slab/hall rules not yet enabled for Paris (follow-up). DeepSeek, reviewed by Claude.
- 2026-11-29 — installed bundles on `a4cbbde`: R02 rebuilt on the merged R03 code (bridge chunking > 1,200 m changes blocks b_7_3, b_9_4 only) + dam landmarks via `--landmarks-only` → digest `8d95b2d5…` (10,442 files); R03 `e958b649…` (5,353 files); R01 unchanged `f51a3406…`.
- 2026-11-29 — `9c7ba0c` — R03 column 4: Paris era rules (slab 26,130, halls 4,721 dropped), post-war bridge dating inherited from `man_made=bridge` areas / `type=bridge` relations plus `drop_structures` (cable-stayed) — Tancarville and Brotonne gone; rural `house` roofs gable instead of mansard; 6 landmarks incl. new `tower` kind (Eiffel). R03 `fbbf1104…` (5,354 files), R02 `6094ceaa…` (10,442 files). Follow-ups: Eiffel taper reads as a gantry, Notre-Dame west towers need flat tops, R01 rebuild pending for Pont de Calix. DeepSeek, reviewed by Claude.
- 2026-11-29 — `2d66f31` — R03 landmark shapes: Eiffel `tower` on the real curved profile (656/192 tris), `west_spire = false` (Notre-Dame, Saint-Denis), `west_tower_side` (Saint-Denis south only), `crossing_dome` (Sacré-Cœur, Invalides; ready for St Paul's). R03 `72f689c0…`; R01/R02 landmarks byte-identical. DeepSeek, reviewed by Claude.
- 2026-11-29 — installed bundles on `5926bb1`: R01 rebuilt on current code (bridge dating drops the 2008 Pont de Calix; 234,047 records) → `e7c59122…` (466 files); R02 `6094ceaa…`; R03 with the new landmark shapes `72f689c0…`.
- 2026-11-29 — `b9237dc` — R04 South-east England & London: columns 1–3 and 5. 3.67M kept of 4.55M (80.8 %), 4.13M records, 6,947 cells, 463 blocks, 16,653 bridges, 139.8 MiB, digest `aaa4d939…`. New opt-in era tables `new_towns`, `post_war_estates`, `post_war_airports`, `levels_core`, `[ghsl] settlement_radius_names`; cell record cap thinning. Follow-ups: outer London classifies rural beyond the 8 km London radius; new-town street network still drawn; landmarks. DeepSeek, reviewed by Claude.
- 2026-11-29 — `6549162` — R05 Pas-de-Calais & Picardy: columns 1–3 and 5. Nord era/palette (brick, orange tile, corons as townhouses), `new_towns` for Villeneuve-d'Ascq and Grande-Synthe, Euralille Grand Palais site; south bound extended to R03's edge by Claude. Digest `73dcb56f…`. Follow-ups: Louvre-Lens not separable; new-town streets (R04 follow-up rule); landmarks. DeepSeek, reviewed by Claude.
- 2026-11-30 — R04 follow-up: column 4. Opt-in `[ghsl.built_density]` (GHSL 1975 3×3 mean at ±400 m: ≥ 0.30 town, ≥ 0.50 city) — outer-London rural share 10–44 % → ≤ 1.6 %, rural controls unchanged; new-town/estate residential streets dropped (13,524 ways); 10 landmarks (St Paul's dome, Westminster Abbey and Palace, Tower of London, Tower Bridge, Battersea 2 chimneys, Canterbury, Rochester, Windsor, Dover), new optional `keep_m`/`chimney_m`. 3.67M kept (80.8 %), 4.13M records, digest `3f8c0595…`. Follow-ups: `palace` recipe (Big Ben at the north end), light-stone Tower Bridge, round keep for Windsor, semis as `house`. DeepSeek, reviewed by Claude.
- 2026-11-30 — R05 follow-up: column 4. New `belfry` landmark kind (square shaft, belfry stage, `top` spire/pyramid/flat/lantern; 24–148 near tris); 15 R05 landmarks (Amiens, Beauvais choir, Boulogne basilica dome + castle, Saint-Omer, belfries of Arras, Lille, Calais, Dunkirk, Béthune, Douai, Calais and Dunkirk lighthouses, Compiègne, Pierrefonds); named abbeys/cathedrals/churches use the palette's stone `cathedral` row in every region; new-town street drop applied (Villeneuve 819, Grande-Synthe 668 ways). 2.47M kept (64.6 %), 2,752,961 records, digest `72912f66…`. R04 TOML: Elizabeth Tower `belfry`, single Victoria Tower (needs the R04 rebuild). DeepSeek, reviewed by Claude.
- 2026-11-30 — installed bundles on `15deefe`: R04 rebuilt with the Elizabeth Tower `belfry` and single Victoria Tower → `89c4119a…` (7,406 files, 11 landmarks); R05 `72912f66…`. Polder water mask (`fix/0010-polders`, Copernicus WBM 125 m correction mask, June 1944 Flevoland/Markerwaard water) merged; buildings sit on runtime terrain, so the offline 0 → −1.6 m Fens/Moëres estimates need no rebuild. Follow-up: blocky 125 m lake edges inside polders; mask texture 49 MB RGB8 could be R8.
- 2026-11-30 — R06 Belgium & Netherlands: columns 1–3 and 5. Two extracts (BE + NL) — fixed a multi-PBF bug (shared on-disk node index lost ~90 % of the second extract's buildings; single-extract regions R01–R05 unaffected). Era `lowcountries`; opt-in `[drop.water_1944]` (shared water mask: Flevoland/Markerwaard), `[drop.reclaimed_land]` (Maasvlakte, Neeltje Jans), `[bridges] keep` (Arnhem 1948 deck on the 1935 piers, Moerdijk). 5.99M kept of 18.06M (33.2 %: complete BAG dates, ~⅔ of the stock is post-war; old centres 82–93 %), 6.60M records, 13,668 cells, 36,617 bridges, 236 MiB, 2 workers (15.7 GB/tile), 1 h 48 m, digest `eee846e9…`. Follow-ups: landmarks, canals below the 125 m mask, Antwerp Eilandje. DeepSeek, reviewed by Claude.
- 2026-11-30 — R06 landmarks: column 4. 17 landmarks (belfries of Bruges, Ghent, Brussels town hall, Utrecht Dom; Antwerp north spire, Mechelen, Ghent St Bavo, Bruges OLV, Haarlem, Delft Nieuwe Kerk, Brussels and Leuven cathedrals; Gravensteen, Muiderslot, Loevestein; Brandaris, Westkapelle). Digest `6fbcf792…`. Found: Belgian West Flanders inside R05's rectangle (Ypres, Poperinge, Kortrijk, Veurne, Tournai, Belgian Menen) has no buildings — R05 was built from the France extract only (fix: R05 with France + Belgium). Follow-ups: `bridge_arch` (Arnhem, Nijmegen), unequal twin towers (Antwerp), brick palette for Dutch castles, windmill sails. DeepSeek, reviewed by Claude.
- 2026-11-30 — P7 follow-up: ownership by extract outline. Optional `[region] ownership = "extracts"` (bounds ∩ pinned Geofabrik `.poly` union), objects owned by representative point/midpoint, first region wins; the runtime and obstacle field load every bundle that lists a shared cell/block key. R05 + R06 opted in and rebuilt: Belgian West Flanders built (Ypres 9,716, Kortrijk 14,275, Tournai 17,264 records; Menen both sides), R05 controls unchanged, R06 empty in Germany (R07 will own Aachen–Cologne–Ruhr). 67 shared cells / 18 blocks, 0 duplicate object ids. R05 `f35c7dd7…`, R06 `2a8582f6…` (20 landmarks: + Ypres Cloth Hall belfry, Tournai belfry and cathedral). New region R21 for the uncovered Wallonia–Ardennes–Champagne–Lorraine–Alsace gap. DeepSeek, reviewed by Claude.
- 2026-11-30 — R07 Rhine–Ruhr: columns 1–3 and 5. Three German extracts (NRW, Hesse, Rhineland-Palatinate) with `ownership = "extracts"`: R07 takes Aachen–Cologne–Düsseldorf–Ruhr inside R06's rectangle (4,323 new cells, 210 shared, 0 duplicate ids). Era `rheinland` (brick Ruhr, slate/Fachwerk Sauerland); post-war estates/new towns (Chorweiler, Garath, Wulfen, Ruhr-Uni, Bonn government quarter), airports and new opt-in `[drop.post_war_heritage]` (Langer Eugen). 1944 Rhine bridges kept incl. same-site rebuilds; Severin/Zoo/Rheinknie/Fleher/Theodor-Heuss dropped; Remagen absent (follow-up: manual bridge line). Dams Möhne, Eder (arch), Sorpe (gravity stand-in for earth), Ennepe, Lister as `dam` landmarks; Cologne Cathedral and other landmarks pending (column 4). 7.20 M kept (68.8 %), 295 MiB, 4,733 s at 2 workers (peak 11.3 GB/tile), digest `c33046a6…`, 0 issues.
- 2026-12-01 — R07 landmarks: column 4. 28 new landmarks (Cologne Cathedral 157 m twin spires, Aachen, Xanten, Bonn, Essen, Münster, Soest, Paderborn, Groß St. Martin, Reinoldikirche; Schloss Burg, Altena, Drachenfels, Wewelsburg, Münsterland moated castles, Brühl, Benrath, Nordkirchen; Zollverein XII, Henrichshütte; Hermannsdenkmal). New kind `bridge_arch` (through/deck, spans, bridgehead towers; manual lines for bridges gone from OSM): Remagen Ludendorff (manual), Müngsten, and R06 Arnhem/Nijmegen. Dam key `towers` (Möhne, Eder); the church recipe now builds `crossing_m` towers. R07 `0d78082e…`, R06 `e4806fe2…`, 0 issues, 0 duplicate ids. Follow-ups: landmark build radius 12 km is too short for Cologne from 20 km; Eder towers at the abutments; Krupp/Deutsches Eck skipped.
- 2026-12-01 — R21 Ardennes–Lorraine gap: columns 1–3 and 5, split into four regions sharing the gap by extract outline (one palette per bundle): R21a `wallonia-ardennes-1944` (BE + LU, `ardennes`, 1.01 M kept, `9ba68c7d…`), R21b `upper-rhine-1944` (Alsace + Baden-Württemberg, `alsace`, 1.84 M, `17130d78…`), R21c `saar-pfalz-1944` (Saarland + RLP, `pfalz`, 1.77 M, `35edf1d9…`), R21d `champagne-lorraine-1944` (France pin, `lorraine`, 2.49 M, `18514d62…`). 0 unowned built cells in 48.0–50.6 N / 3.2–8.0 E; Franche-Comté (Belfort–Montbéliard) remains outside every region. New opt-in `[bridges] drop` (undated post-war crossings, e.g. Pont Grande-Duchesse Charlotte 1966) and a `make_valid` retry for self-intersecting block pieces. Registry: 11 regions, 0 duplicate ids. Follow-ups: R21 landmarks; post-war village lotissements (e.g. Pulligny) remain.
- 2026-12-01 — R08 Brittany & Loire: columns 1–3 and 5, split by extract outline: R08a `brittany-1944` (Bretagne pin, `bretagne` granite/slate, 2.19 M kept 75.4 %, `353b3ad2…`) and R08b `loire-1944` (France pin, `loire` tuffeau/slate, Pays-de-la-Loire + Centre-Val de Loire + Vendée + north Poitou to 46.1 N, 5.15 M kept 67.7 %, `12d93196…`). U-boat pens Lorient Keroman, Brest, Saint-Nazaire, La Pallice kept (bunker keep keys; `historic=bunker` now classifies as `fort` — older bundles change on their next rebuild). Orléans-La Source, Rennes, Nantes, Tours, Le Mans, Angers estates dropped; Saint-Nazaire 1975 and Cheviré 1991 bridges dropped, Recouvrance same-site kept, Térénez 2011 dropped. 0 unowned built cells in both rectangles; remaining France gaps for new rows: Aquitaine/Bordeaux, Limousin, south Charente-Maritime, Burgundy, northern Massif Central, Franche-Comté. Follow-ups: pens read low (no height tags), Pont René Thinat 1958 undated, Loire at Tours not rendered as water.
- 2026-12-01 — R08a/R08b/R21a–d column 4: 71 landmarks (new `pen` kind for the U-boat pens), Pont René Thinat dropped (1958); digests R08a `5cce6c46`, R08b `14441d24`, R21a `0731b483`, R21b `ae5b9610`, R21c `e82d4992`, R21d `afd3b077`. Follow-ups: Pont Albert-Louppe deck grounded at water level, pens/Angers palette too pale, Loire at Tours is grass (Natural Earth ribbon too coarse).

- 2026-12-02 — R09 North Germany: columns 1–3 and 5. `germany-north-1944` from eight Geofabrik state extracts (`ownership = "extracts"`), `norddeutsch` brick/Fachwerk/Hallenhaus/Mietskaserne palette; 7.53 M kept (78.2 %), 216.1 MiB, 51 m 42 s at 2 workers, peak 5.79 GiB, digest `518ea375…`, 0 duplicate ids. Diagnosis-driven drops for 22 post-war estates (Berlin Plattenbau −98–99.7 %, Wolfsburg new town −96 %), three post-war airports and six nuclear plants; bunkers/flak towers/Peenemünde/Valentin/Tempelhof/VW and Reichswerke halls kept by tag/name escape (unit test). Bridges: Köhlbrand/Kattwyk/Strelasund 2007 dropped, Rügendamm/Rendsburg/Hochdonn/Glienicker (same-site)/Lauenburg kept. Follow-ups: Hamburg estates only −41–65 % (Steilshoop, Mümmelmannsberg, Osdorfer Born); German North Sea polder mask (Altes Land renders as water); unowned NRW strip north of 52.0 (Minden–Herford, 457 cells) and the Oder strip/Stettin; Saxony, Thuringia, Denmark rows; Kiel U-Boot Bauhalle undated; landmarks (column 4).
- 2026-12-02 — R10 Southern Germany & Austria: columns 1–3 and 5. `germany-south-austria-1944` from the Bayern, Baden-Württemberg and Austria extracts (`ownership = "extracts"`; R21b keeps BW west of 8.3 E, R07 north of 50.3; 1,121 shared cells / 312 shared blocks, 0 duplicate ids), `sueddeutsch` palette (Fachwerk/sandstone, Old Bavarian stucco, alpine, Vierkanthof, Gründerzeit). 14.11 M footprints, 80.3 % kept, 45,686 cells, 3,067 blocks, 89,704 bridges; 385 MiB cells + 189 MiB blocks (580 MiB, just under the 600 MiB split threshold); 1 h 18 m at 2 workers, peak 5.4 GiB; checker 0 issues, digest `53fe27f5…`. Diagnosis-driven drops: Neuperlach, Olympiapark, MUC (−100 %), Garching, Messe Riem, Augsburg university; all 1944 must-stay works, rally grounds, Königsplatz, flak towers, Obersalzberg and the Dachau site kept (Steyr works coordinate corrected ~900 m south); Reichsbrücke same-site keep; Europabrücke/Kochertalbrücke drop with the motorway class. New `clamp_part_local` multipart-centre clamp (one record in 45,686 cells; other bundles unaffected). Follow-ups: unnamed period works halls still drop under `modern_halls` (needs a works-area keep rule), Graz Liebenau/Puntigam no clean rule, Stiftskaserne tower not mapped, `diagnose_rules.py --verify-bundle` not completed, no landmarks (list in the R10 Notes).
