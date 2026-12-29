# Spec 0148 — Realistic Road Surfaces (Asphalt, Paved, Gravel & Dirt)

- **Status:** done
- **Date:** 2026-12-29
- **Areas:** structures, rendering, shaders, flight-model, textures, tools, docs
- **Depends on:** [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md), [Spec 0070](0070-idling-propeller-drag-and-road-bed.md), [Spec 0077](0077-composed-ground.md), [Spec 0078](0078-regional-building-kits.md)

## Problem

Previously, all European and North African road ribbons in Iron Skies looked nearly uniform muddy warm-brown across cities, towns, and rural countryside:

1. `StructureNetwork.KindColour` painted every road class with warm brownish sRGB tints (`Primary` `0.33, 0.32, 0.30` through `Lane` `0.52, 0.46, 0.36`), and `network_common.gdshaderinc` classified gravel via a broken RGB heuristic (`(COLOR.r - COLOR.b) > 0.04 || luma > 0.42`) that forced urban `Minor` and `Tertiary` streets onto rural gravel ribbons — even in central London.
2. The procedural network texture array carried only two road slices (`net_0_tarmac` with synthetic swirly marble cracks and blurry tan `net_1_gravel`), with no cobblestone/sett slice and no rutted earth dirt slice.
3. Dividing `: source_color` linear texture samples by sRGB `0.79` darkened roads by ~25 % inside `1400 m`, producing a visible brightness pop across the `1400–2200 m` fade band.
4. Rain wetness applied one uniform glossy sheen across all road types, and `GroundPlanComposer` drew concrete sidewalks along rural gravel and dirt tracks.

## Design (Zero `ISST v2` / `.pck` Rebuild)

### 1. Six-Slice Procedural Network PBR Atlas (`gen_structure_and_network_textures.py`)

Expanded `game/assets/structures/textures/` from 4 to 6 toroidally seamless `512×512` `RGBA8` albedo+roughness and `RGB8` normal slices (100 % project-original procedural Python/NumPy under ADR-0015 / `LICENSE-ASSETS.md`; `struct_0..11`, `net_2_ballast`, and `net_3_masonry` remain byte-identical):

- **`net_0_tarmac` (slice 0, redesigned):** Fine salt-and-pepper mineral asphalt aggregate, twin tire-wear polish bands (`u = ±0.36`), `1–4 m` weathered bitumen mottling, lane-centre oil staining, and sparse jagged tar-sealed hairline cracks (`mean = 0.790`, `rough = [0.68, 0.92]`).
- **`net_1_gravel` (slice 1, redesigned):** Z-buffered multi-scale angular crushed limestone/granite chips, `0.5–3 m` coarser aggregate drifts and dusty patches, brighter loose crown/shoulders, and darker compacted wheel tracks (`mean = 0.810`, `rough = [0.85, 0.98]`).
- **`net_2_ballast` (slice 2) & `net_3_masonry` (slice 3):** Unchanged.
- **`net_4_paved` (slice 4, new):** `20×30` staggered variable-width European granite setts (*pavé* / *Kopfsteinpflaster*) with deep dark recessed mortar joints, per-stone value contrast (`±0.125`), and `3–8` stone weathered soot/dust clusters engineered to retain texture contrast through mip 2–3 at `100–220 m` (`mean = 0.798`, `rough = [0.64, 0.92]`).
- **`net_5_dirt` (slice 5, new):** Gently meandering twin depressed compacted wheel ruts with tire striations, organic cloddy `1–4 m` soil mottling, and sparse dust-coated pebbles (`mean = 0.780`, `rough = [0.88, 0.98]`).

### 2. Engine-Free Deterministic Classification (`RoadSurfaceModel.cs`)

- **`RoadSurfaceType` (`Asphalt = 0`, `Paved = 1`, `Gravel = 2`, `Dirt = 3`)** and **`RoadRegionStyle`** matching all 8 regional architectural kits (`WesternAtlantic`, `British`, `ParisUrban`, `CentralEurope`, `EasternEurope`, `Mediterranean`, `Nordic`, `NorthAfrica`), mapped via `RoadSurfaceModel.RegionFromKitId`.
- **`RoadUrbanGrid`:** Reusable `16×16` zero-allocation smoothed building-density grid populated from both `data.Records` and `data.Meshes` (including merged `8 km` block urban prisms), pooled per worker thread via `[ThreadStatic]` in `StructureStreamer.Worker.cs` and cached on the main thread for bridge builds in `StructureStreamer.MeshBuild.cs`.
- **Spatially coherent WW2 1944 surface mixes:** CDF-equalized 2D world-space value noise (`1800 m` for `Primary`/`Secondary`/`Tertiary`, `650 m` for `Minor`/`Lane`, plus `260 m` age/weathering tint) with vertex-reversal-invariant `ComputeLineMidpoint`, calibrated to physical European/North African sRGB reflectances (neutral-cool charcoal Asphalt with `B - R ∈ [+0.008, +0.014]`, weathered granite Paved `0.39–0.41`, crushed-stone Gravel `0.49–0.52`, muted earthy loam Dirt `0.38–0.40`, warmer limestone/sand in Mediterranean/North Africa).
- **Ground-plan parity (`GroundPlanComposer.cs` / `.Paint.cs`):** Classifies roads via `RoadSurfaceModel.Classify` + `RoadUrbanGrid`; urban Asphalt and Paved streets emit cool Asphalt / Cobble carriageways with kerbs and slab sidewalks, whereas Gravel and Dirt omit concrete sidewalks (`0 B` steady-state allocations preserved).

### 3. `UV2.y` Shader Bitfield & Physical Weather (`network_common.gdshaderinc`)

- **`UV2.y` road surface code (`RoadSurfaceStyle.ShaderCode`):** `surface_type = road_code & 3`, `is_urban = (road_code & 4) != 0`, `is_major = (road_code & 8) != 0`, `is_grassy_track = (road_code & 16) != 0`. Passed uniformly across road ribbons (`AddLine`), junction aprons (`AddJunctionCap`), and intact/damaged/cached bridges (`AddBridge` / `CachedCellBridge`). `COLOR.a` remains `0.25` for all roads; `StructureStreamer.RailBedCheck.cs` uses `StructureNetwork.IsSurfaceDeck(color, line.IsRail)`.
- **Zero fade pop:** Divides `: source_color` linear texture fetches by per-slice linear means (`0.59 / 0.61 / 0.63 / 0.57`) with matching per-surface far base roughness so `tex_mod` averages `1.0` across `1400–2200 m`.
- **Early-Z & surface detail:** Preserves `0` `discard` in `network_cull_back_opaque.gdshader` (`NETWORK_NO_DITHER`); adds multi-scale world-space aerial weathering (`7 m` + `24 m` + `143 m`), road-aligned derivative tangent frames, subdued architectural kerbs and rural shoulders, isotropic world-scale cobbles (`UV * 0.17`), organic multi-scale gravel/dirt verge wobble, patchy meadow-olive grassy centre strips on rural tracks, and per-surface rain/puddle/snow physics (glossy impermeable puddles on Asphalt/Paved, damp-matte Gravel, muddy standing rut water on Dirt).

## Verification

- [x] **Unit tests:** `RoadSurfaceModelTests`, `GroundPlanComposerTests`, `NetworkPolishPlannerTests` (`36/36` passing; `0 B` steady-state allocations verified via `AllocationProbe` and `test_zero_alloc_probe.py`).
- [x] **Texture generator & licensing:** `python3 tools/textures/gen_structure_and_network_textures.py --self-test` (`18/18` slices PASS + 5-pair determinism PASS), `python3 tools/check_licenses.py` (`All assets are registered`), `python3 tools/check_file_sizes.py` (`<= 1200` lines), `python3 tools/check_docs.py` (`0` issues).
- [x] **Road & rail bed clearance (`--globe --rail-bed-check`):** All 6 road checks (`france-train`, `england-train`, `station-yard` × `cell`/`block`) bit-identical to `origin/main` baseline (`step25 <= 0.03%`, `underWater = 0`, zero skipped road samples under `IsSurfaceDeck`).
- [x] **Two-round BEFORE/AFTER GPU visual audit (6 standard poses + 2 tight 45–48 m close-ups):**
  - Round 1 caught chalky-bright Paved/Gravel palettes, steel-blue Asphalt tint, orange Dirt chroma, bright linear kerbs/shoulders, and mid-altitude mip smoothing on cobbles/gravel.
  - Round 2 verified all 4 surface types clearly distinct and photorealistic across Normandy outskirts (180 m), Normandy rural bocage (90 m & 45 m close-up with grassy centre strip), London urban streets (150 m & 48 m close-up), Czechia village/countryside roundabout (140 m), steady-rain wet response (100 m), and Caen high altitude (1100 m, zero `1400–2200 m` brightness pop).
- [x] **Merge gate:** `tools/run_gates.sh --changed origin/main` on merged `origin/main` (`GATE PASSED`).

## Changelog

- 2026-12-29 — Spec 0148 implemented and verified: 6-slice procedural road PBR atlas (`net_0..5`), engine-free `RoadSurfaceModel` + `RoadUrbanGrid`, `GroundPlanComposer` surface-aware pavements, `UV2.y` surface-code shader with per-surface aerial weathering/edges/rain/snow and linear fade normalization, `IsSurfaceDeck` `--rail-bed-check` parity, 2-round BEFORE/AFTER GPU visual polish, and `tools/run_gates.sh --changed origin/main` green.
