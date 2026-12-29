---
updated: 2026-12-29
covers:
  - "tools/mapgen/**"
  - "theatres/**"
  - "tools/blender/build_*landmark*.py"
  - "tools/check_structures.py"
  - "game/assets/landmarks/**"
  - "game/assets/structures/dams.json"
  - "game/assets/structures/textures/**"
  - "game/scripts/World/TargetDestructionAnimator*.cs"
  - "game/scripts/World/StructureStreamer.CollapseHooks.cs"
  - "game/scripts/World/ForestStreamer.BlastResponse.cs"
  - "docs/structures-playbook.md"
related_adrs:
  - "0011"
  - "0013"
  - "0015"
  - "0016"
  - "0023"
  - "0025"
  - "0042"
  - "0043"
related_specs:
  - "0009"
  - "0010"
  - "0022"
  - "0025"
  - "0040"
  - "0043"
  - "0045"
  - "0062"
  - "0066"
  - "0078"
  - "0088"
  - "0148"
---

# World Structures & Historical Landmarks

Compact L2 operational guide for continental OSM structures (`0009`/`0010`) and hero landmarks. **Always read [`docs/structures-playbook.md`](../structures-playbook.md) before editing recipes.**

## Non-Negotiable Invariants

- **Follow `structures-playbook.md`:** Never invent ad-hoc building filters, palette hashes, or landmark export conventions; follow the documented archetype/material pipeline.
- **Generated structure/forest bundles stay out of git:** `game/assets/terrain/*-1944/{structures,forests,osm}` are local-only build outputs (ADR-0013), verified byte-reproducibly via `check_structures.py --digest`.
- **Landmark material discipline:** Export consolidated landmark GLBs (`<= 2` surfaces, colour-only PBR textures sized safely, single material family shared cleanly with runtime prewarming per spec 0029) and never commit `reference-photos/` or CC BY labels on original art (ADR-0015).
- **Respect host RAM limits (`<= 16–24 GiB`):** Run at most two `build_structures.py --workers 2` processes concurrently, and at most one `check_structures.py --registry` process (`~21 GB` RSS); offload heavy region builds to a secondary build host when available.

## Owner Feedback & Lessons Learned

- **Regional authenticity & polish:** Owner explicitly prioritizes iconic European/North African landmarks matching real architecture (e.g., Prague Castle, Slovakian landmarks, Egyptian pyramids rendered as sculpted running-bond limestone with smooth tapered Tura caps/casings, carved demolition breaches, and an anatomical Great Sphinx rather than coarse stepped boxes).
- **North Africa desert biome, precincts & DEM-seated monuments (`terrain_common.gdshaderinc`, `FieldBocageModel.cs`, `GroundClutterRing.cs`, `precincts.tres`, `egypt_pyramids.py`, `egypt_dem.py`, `maghreb_masonry.py`):** Suppress European procedural farmland/furrows (`arid_lat` `<= 36.8° N`, strictly `0.0` north of `37.6° N`), 3D bocage hedgerows (`MinBocageLatitudeDeg = 37.2`), and green meadow clutter tufts (`< 35.5° N` and inside `precincts.tres` polygons) across arid North Africa. Keep all light stone/alabaster/limewash tones `<= 0.43` linear RGB under AgX; use embedded Copernicus GLO-90 relative terrain samplers (`egypt_dem.py`) so pyramid aprons feather below surrounding sand and smoothly envelop GLO-90 radar domes without white terrain bites; verify lofted tubes with `add_loft_grid(..., auto_outward=True)` and always invoke Blender with `--python-exit-code 1` so script tracebacks fail builds immediately. Close-range (`< 820 m`) colour-only procedural stone micro-grain in `landmark_packed_common.gdshaderinc` breaks up untextured matte masonry (`rough > 0.76`) at zero texture taps.
- **Use capable spatial models for flagship landmarks:** Assign flagship landmark geometry/proportion passes to Claude or `grog3d` multi-angle evaluation when available; verify every landmark visually against cropped reference images before merging.
- **Destruction parity (spec 0022 / 0040):** Buildings stream cleanly in 2 km cells / 8 km L2 blocks with CW `cull_back` winding and integrate with `StructureObstacleField` and `DestructionNetProtocol`. Bridges and dams use progressive multi-section state (`<= 8` spans/bays in `WorldDestructionState.Segmented.cs`, wire message `TypeStructSegmented = 25`), where collapsing one span opens a passable gap (`ObstacleBox.EffectiveTopZ(SectionStage)`) while leaving surviving neighbor spans solid and pier collapses cascade onto adjacent bays.
- **Bridge water clearance (spec 0040, `BridgeGeometry.cs`, `IWaterSurfaceProvider`):** Riverbeds under waterways carve below water level (`CarvedTerrain`). Generic cell bridges (`StructureNetwork.Bridges.cs`), procedural bridges (`LandmarkKit.BridgesAndDams.cs`), and authored GLB bridge landmarks (`StructureStreamer.LandmarkMeshes.cs`) must query `IWaterSurfaceProvider` (`WaterwayData` + legacy `RiverCarver.IsInLegacyRiverChannel` + `DamReservoirAndFloodRenderer`) and seat decks above the water surface rather than raw carved terrain.
- **Dam calibration, reservoirs & flood waves (`game/assets/structures/dams.json`, `DamHydrology.cs`, `DamReservoirAndFloodRenderer.cs`):** All 7 dams load waterline/crest overrides and reservoir/flood tuning from `dams.json`. Demolished historical 1944 reservoirs (`barrage-de-vezins`, `barrage-de-la-roche-qui-boit`) and upstream gap seals behind dam faces are restored from DEM contours (`ReservoirGrid.BuildContour`), clamped cleanly at the wall plane, while breached bays spawn 3-step parabolic waterfalls (`flood_water.gdshader`) and terrain-following valley flood waves (`FloodChannel.TraceValley` with linearly interpolated leading bores) that draw down the lake, immerse aircraft/ordnance via `CarvedTerrain.DynamicWaterSampler`, and collapse flooded downstream buildings (`StepDamFloodDestruction`). Hydrostatic breach erosion (`damBreachErosionDamagePerSecond` in `destruction.json` / `WorldDestructionState.Segmented.cs`) progressively collapses blast-weakened `Damaged` flanking bays over the following seconds while keeping `Intact` outer wings standing, triggering masonry collapse-dust bursts via `StructureDamageFx` (`SegmentedMutated`).
- **No riverborne OSM buildings (`StructureStreamer.cs`, `WaterwayData.cs`, `era/england.toml`):** `StructureStreamer.Decode()` skips generic instanced/baked buildings whose centre lies inside an installed `WaterwayData` (`WS01`) polygon (`WaterwayData.Tile.ContainsPoint`), while `england.toml` adds pre-`[keep]` `[drop]` tags for ships/houseboats/floating piers (`building=ship|houseboat|bridge`, `man_made=pier`, `floating=yes`), keeping authored landmarks and bridge decks intact.
- **PBR structure & network atlases & realistic road surfaces (`StructureStreamer.MaterialsAndVisibility.cs`, `RoadSurfaceModel.cs`, ADR-0025 / ADR-0043 / specs 0043, 0078, 0148):** L0/L1 buildings (`< 3.5 km` albedo, `< 1.45 km` normals) and roads/rail/masonry (`< 2.2 km` albedo, `< 0.9 km` normals) lazily load project-original `512²` `Texture2DArray`s (`12` structure slices `struct_0..11` + `6` network slices `net_0_tarmac`, `net_1_gravel`, `net_2_ballast`, `net_3_masonry`, `net_4_paved`, `net_5_dirt`, skipped on `headless`; `LICENSE-ASSETS.md`) mapped for buildings via `game/assets/structures/kits/palette_bindings.json` (keeping all 40 regional palette JSONs byte-identical for `build_structures.py` manifest hashes). Without rebuilding `ISST v2` bundles, `StructureStreamer.Worker.cs` (`[ThreadStatic] RoadUrbanGrid`) and `StructureStreamer.MeshBuild.cs` classify non-rail roads, junction caps, and bridge decks via engine-free zero-alloc `RoadSurfaceModel.Classify` into 4 regional WW2 surfaces (`Asphalt = 0`, `Paved = 1`, `Gravel = 2`, `Dirt = 3`), packing `surface_type | is_urban(4) | is_major(8) | is_grassy_track(16)` into `UV2.y` while keeping `COLOR.a = 0.25` (checked via `StructureNetwork.IsSurfaceDeck` in `--rail-bed-check`). `network_common.gdshaderinc` normalizes `: source_color` fetches by per-slice linear means (`0.59/0.61/0.63/0.57`) to prevent `1400–2200 m` fade pops, drives per-surface edges/grassy tracks/aerial weathering/rain/snow, preserves `0` `discard` in `network_cull_back_opaque.gdshader`, and `GroundPlanComposer` omits concrete sidewalks on Gravel/Dirt roads; L2 `structure_block_opaque.gdshader` skips texture arrays.
- **Zero-rebuild aerial building detail & two-tier L0a near kit ([ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md), [Spec 0078](../specs/0078-regional-building-kits.md)):** Without changing `ISST v2` bundles, `.pck` packs, or `palettes/*.json`, `StructureStreamer`'s worker runs engine-free `BuildingRoofEnricher` (upgrades excessive European residential `Roof.Flat` records per regional kit while keeping industrial/fort/shed and North Africa flat), `TerraceClusterer` (`id >> 3` unification + `O(N)` terrace union-find), and `BuildingRoofFurniturePlanner` (incl. inside-footprint chimneys on pitched extruded wings, backed by pooled `RoofFurniturePlacement` lists), while `ExtrudedRoofBuilder` uses a pooled zero-alloc watertight medial-subdivision pitched roof over `mesh.Triangles` (pre-warmed on the main thread in `WarmUp()` because `BuildImmediateParallel` initializes `[ThreadStatic]` buffers only on pool threads; pre-sized `6×` triangulation indices) for residential/apartment courtyards and historic multi-courtyard civic complexes (`RingSizes.Length >= 2`) and `0.65 m` parapeted decks + `RoofMonitor` skylights for single-ring industrial flats. `BuildingPaletteResolver` derives per-palette `FlatRoofIndices` / `PitchedRoofIndices` (never painting clay tile on flat decks or black tarred felt on European pitched roofs), calibrates over-bright European grey/zinc roofs under physical zenith light, and resolves colliding `(wall, roof)` pairs across all 40 palettes. Inside `<= 1.6 km` (`<= 1.0 km` `Medium`, off `Low`, `200 m` exit hysteresis), `StructureStreamer.NearDetail.cs` swaps resident cell `MultiMesh`es onto `StructureKit.NearDetail.cs` (preserving `v.Rise` on flush gable/shed wall apexes) and **lazily materializes** up to 4 `CastShadow = Off` rooftop furniture layers (releasing GPU `MultiMeshInstance3D` nodes past `1.8 km` while keeping CPU destruction buffer parity so distant cells never inflate `structGeoms`/`structTris`). Eight kit JSONs (`game/assets/structures/kits/*.json`) + per-edge snapped extruded wall UVs drive `structure_common.gdshaderinc`'s `fwidth`-AA Early-Z facade grammar (4 per-building urban variants, *piano nobile*/ground-floor hierarchy, flanking muted shutters, narrow gable restraint, crisp painted/stone surrounds, grazing Fresnel glass, and building-aligned flat-roof seams). Keep street-level micro-detail (3D frames/doors/balconies/downpipes) out of generic kits.
- **Worker-rasterized ground surface masks (`GroundSurfaceMaskRasterizer.cs` -> `TerrainGroundMaskCache.cs`, ADR-0025 / spec 0045):** `StructureStreamer`'s worker thread rasterizes non-empty `2 km` `StructureCell.Data` cells via pooled `ArrayPool<byte>` scratch and preallocated `byte[1_398_100]` mip buffers into a `512×512` `RGBA8` contact-AO (`R`), urban courtyard (`G`), road/rail verge (`B`), and industrial (`A`) mask committed into TerrainWorld's `7×7` sliding `Texture2DArray` (`0 B` steady-state LOH, `null`/zero GPU memory for empty sea/rural cells).
- **Rail cuts, AAA sites & strategic hazard complexes (`Main.LivingWorld.cs`, `LivingWorldCatalogs.cs`, Specs 0062–0066):** `RailNetworkCodec` bounds-checks untrusted `ISRN` payloads; `RailDamageVisual.ComputeTangentYaw` aligns local `+X` along `(TangentEast, 0, -TangentNorth)` in Godot space; `MaritimeVesselRenderer.ComputeVesselBasis` applies `-rollRad` so positive `ListRollDeg` heels starboard (`+X`) downward. `Main.LivingWorld.cs` loads all 9 catalogs via `Godot.FileAccess`, anchors procedural renderers to `RenderOrigin` (flat & `--globe`), and forwards `StoreSystem` detonations into rail cuts, AAA batteries, vehicles, trains, vessels, and `StrategicHazardResolver` cascades (depth `<= 4`). Verified headless via `--living-world-test`; continental `ISRD`/`ISRN` PBF `.pck` baking and GPU showcase captures remain deferred.
- **Rails sit on `RailBed`, not on `HeightAt` (spec 0069, owner 2026-12-22):** terrain is drawn as 25 m triangles lifted `0.35 m`, so a height at the track centre does not clear it. Ribbon, embankment, level crossing, rail cut and train wheels must all use `RailBed` with the *structure* map (`_heightmap`, never the collision `_ground`). Coarse terrain LODs are handled by the view-ray depth slide in `network_common.gdshaderinc`. After any change to terrain lattice, chunk lift or rail drape run `--rail-bed-check [--globe] [--rail-bed-at E,N]`.
- **Roads sit on `RoadBed` (spec 0070, owner 2026-12-22):** each edge follows the drawn triangles (`DrawnTerrain`), so roads lean with the slope; do not give them the flat `RailBed` section, it would float. `--rail-bed-check` covers roads too: at most 0.1 % may be below the ground. Large `above:` values beside waterways are the mesh's bank cut (`MaxBankShoulder`), not floating roads.
- **Roads and rails never dip into mapped water (spec 0070):** `DrawnTerrain.Water` lifts lattice corners in water to its surface; unbridged crossings become slabs, and `StructureNetwork.RoadWalls` closes the sides where the bank cut leaves a road standing. `--rail-bed-check` prints `underWater=`. Roads and rails are built on the streaming worker (`BuildRoadsAndRails`), so anything they call must be thread-safe; only bridges are built on the main thread.
- **Vehicle routes come from the road mesh points (`RoadRoute`, spec 0070):** never invent a line or sample `HeightAt`; edges must join end to end because spacing and scatter use the distance along the whole route.
- **Zero-rebuild animated target destruction ([ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md), [Spec 0088](../specs/0088-photoreal-explosions-shockwaves-and-animated-destruction.md)):** `TargetDestructionAnimator` (+ `.Buildings.cs`, `.BridgesAndDams.cs`, backed by engine-free `TargetCollapseModel.cs`) and `StructureStreamer.CollapseHooks.cs` replace single-frame ruin pops with pooled GPU collapse proxies, shearing roof slabs, hinged buckling bridge trusses, calving dam monoliths, and material-matched dust curtains (`0` `RigidBody3D`, `0` `.pck` rebuilds). L0/L1 ruin meshes emerge smoothly via `INSTANCE_CUSTOM.zw` (`structure_common.gdshaderinc`); landmarks stay alive until ruin/`*_ruin.glb` finishes loading and swap atomically after animating `collapse_progress` + `blast_origin_local` (`landmark_packed_common.gdshaderinc`); generic cell bridges render in a dedicated per-cell child `BridgeMesh` rebuilt in `< 0.5 ms` without evicting 2 km town cells (`StructureNetwork.Bridges.cs`, `StructureStreamer.SegmentedDestruction.cs`); `ForestStreamer.BlastResponse.cs` drives zero-rebuild GPU `blast_waves[8]` (radial crown whip) and `blast_scars[32]` (crater snapping/defoliation/char) across all tree LODs (`tree_blast_response.gdshaderinc`).

## Key Entry Points

- Full L3 playbook & recipes: [`docs/structures-playbook.md`](../structures-playbook.md)
- Pipeline scripts: `tools/mapgen/build_structures.py`, `tools/mapgen/landmarks.py`, `tools/check_structures.py`
- Destruction & hydrology configs: `game/assets/structures/destruction.json`, `game/assets/structures/dams.json`
- Region specs: `theatres/<id>/structures.toml`, `theatres/structures-regions.toml`

## Verification

- `python3 -m unittest discover -s tests/python`
- `python3 tools/check_structures.py --digest <bundle>/manifest.json`
- `python3 tools/check_licenses.py` and in-game flyover verification around `start_locations_landmarks.json`
- `godot --headless --path game scenes/Main.tscn -- --bridge-dam-test` (plus `--globe --start landmark-barrage-de-vezins`) and `./tools/net_destruction_test.sh 7805`
