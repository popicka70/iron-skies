# ADR-0026: Continental coastline smoothing, coastal geology, satellite-fused canopy & two-tier world-baked distant-LOD imagery

- **Status:** Proposed
- **Date:** 2026-12-15
- **Area:** terrain, rendering, water, vegetation, tools, packaging
- **Related:** [ADR-0005](0005-licensing-and-costs.md), [ADR-0006](0006-floating-origin.md),
  [ADR-0008](0008-ortho-imagery-source.md), [ADR-0011](0011-world-structures.md),
  [ADR-0013](0013-content-distribution.md), [ADR-0014](0014-round-earth-world.md),
  [ADR-0015](0015-open-code-protected-assets.md), [ADR-0025](0025-ground-photorealism-pipeline.md),
  [Spec 0014](../specs/0014-water-and-rivers.md), [Spec 0015](../specs/0015-view-range.md),
  [Spec 0017](../specs/0017-vegetation-forests.md), [Spec 0045](../specs/0045-ground-photorealism-milestone-b2.md),
  [Spec 0047](../specs/0047-ground-photorealism-milestone-c2.md)

## Context

Owner visual inspection of six in-flight screenshots over Southern England (London high-altitude `289°`, Solent/Portsmouth `267°`, Channel coast `293°`/`268°`, and White Cliffs of Dover `045°`/`061°`) identified five concrete defects across the current terrain, water, vegetation, and distant-city pipeline:

1. **Jagged and blocky shorelines:**
   - **Blocky harbour/estuary stairs (Solent, Portsmouth, Chichester Harbour, Thames Estuary):** `game/assets/water/polder-mask.json` spans `(-1.5° E..7.5° E, 50.5° N..53.6° N)` at `125 m/px` (`5157×3162`). `WaterMaskLoader.CreateTexture` calls `image.GenerateMipmaps()` on the RGB class grid, and `game/assets/shaders/water_plane.gdshader` samples it with `filter_nearest_mipmap` and runs `if (mask_inside > 0.5 && mask.r > 0.5 && mask.g < 0.5) discard;`. At oblique angles mip levels 1–2 (`250–500 m`) discard the sea plane in binary square blocks across tidal estuaries and harbours.
   - **Sawtooth zig-zag cliff coastlines (Dover Cliffs):** `TerrainWorld.MeshBuilder.cs` (`MeshWaterHeight`) discontinuously snaps any vertex with `seaHeight <= 0.5 m` down to `-10.0 m`, while every terrain quad splits on a single fixed diagonal (`b-c`). Along steep coastal cliffs across `25–100 m` quads, the `y = +0.3 m` sea-plane intersection forms triangular sawtooth teeth, and `water_plane.gdshader`'s depth-driven `surf_foam` (`0.03 < vertical_depth < 3.4 m`, `< 5,500 m`) outlines every sawtooth tooth in white foam.
2. **Offshore sea triangles:**
   - **Primary (terrain mesh straddling coastal outliers):** Coarse `FarTerrainLod` triangles (`400 m / 800 m / 1,600 m` rings) and near LOD 2/3 quads (`100–200 m`) straddling a low coastal spit, `polder-mask` land outlier, or isolated positive Copernicus DSM cell interpolate linearly from `h > +0.3 m` down to `-10.0 m` offshore. The inshore wedge pokes above `y = 0.3 m` as flat green land while the submerged slope stays inside `0.03 < vertical_depth < 3.4 m` across hundreds of metres of sea, triggering bright lacy `water_plane.gdshader` `surf_foam` across the whole triangle.
   - **Secondary (oversized coastal `.water` triangles):** Coastal `.water` tiles in `water-england-southeast-1944` and `water-england-wales-1944` extend past OSM `natural=coastline` at `y = 0.32 m` with oversized Delaunay triangles (`6_31.water` `1,961 m` / `1.217 km²`, `-5_21.water` `1,116 m`, `-10_22.water` `1,059 m`, `7_32.water` ~408 offshore vertices; `water-england-wales-1944` `-4_62.water` `3,146 m` / `2.069 km²`).
3. **White Cliffs of Dover render green-grey instead of white chalk:**
   - `TerrainWorld.MeshBuilder.cs` sets `rock_chunk_enable = 0` on chunks with `< 250 m MSL` and `normal.Y > 0.955` (`< 17.2°`), while Dover Cliffs peak at `~105 m MSL` and smoothed 30/90 m DEM slopes sit near `18°–42°`.
   - `terrain_common.gdshaderinc` gates `steep_rock` at `sin_slope > 0.52` (`31°`) × `ortho_bare` (non-green Sentinel-2 pixel — fails on narrow sea cliffs where 30–120 m satellite pixels blend green cliff-top turf with dark sea) and carries only a single dark alpine granite/slate tint (`vec3(0.090, 0.095, 0.105)`), with no coastal chalk/limestone/sandstone geology.
4. **Sparse Southern England woodland:**
   - `tools/mapgen/build_forests.py` extracts only OSM `natural=wood`, `landuse=forest`, and `wetland=swamp` (`MIN_POLYGON_M2 = 250.0`), missing unmapped copses, shaws, estate parks, hedgerow tree belts (`natural=tree_row`), orchards (`landuse=orchard`), and scrub (SE England sample measures `15.53%` concentrated in large blocks while coastal Kent/Sussex/Hampshire farmland reads bare).
5. **High-altitude city LOD circle (London):**
   - `game/assets/terrain/europe-30m-tiles-1944/ortho/tile_31_35.jpg.bin` (London) and all surrounding SE England tiles (`tile_30_35`, `tile_31_34`, `tile_32_35`) are `535×535` = **`119.8 m/px`** (`~96 KiB`), while `StructureStreamer` fades L0/L1 buildings at `4–6 km`, L2 blocks at `14–21 km`, and `TerrainGroundMaskCache` fades at `4.2–7.2 km`. Outside that ring, dense 3D London drops abruptly onto blurred `120 m/px` satellite soup.

### Feasibility Analysis: Overhead-Rendered Distant-LOD Bitmaps (Cities vs Entire Map)

Generating distant-LOD bitmaps by rendering 3D world objects from above and baking them into flat terrain imagery **is feasible — both for cities and across the entire 4,000 km European map — provided it uses a two-tier sun-neutral world-baked architecture** rather than uniform `10 m/px` raw Godot screenshots:

| Approach | Scope | Resolution | Europe Disk Size | Offline Build Effort | Runtime VRAM / GPU | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| **Pure Godot 3D screenshots everywhere** | All ~20,000 land `16 km` tiles | `10 m/px` (`1600²`) | `~22–28 GiB` | `~28+` GPU-hours | Exceeds `~10 GiB` pack cap | **Rejected** (pack budget & build time) |
| **Cities-only baked screenshots** | ~1,500–2,500 urban tiles | `8–10 m/px` | `~1.1–1.5 GiB` | `~2–4` GPU-hours | Leaves rural Europe at `120 m/px` | **Incomplete** (rural `120 m` blur remains) |
| **Adopted: Two-Tier Sun-Neutral World-Baked Hybrid** | **Tier 1:** All `2,043` `64 km` tiles (+ `--globe` `rgb3600`)<br>**Tier 2:** Urban tiles (`>= 2%` built footprint) | **Tier 1:** `30 m/px` (`2136²`)<br>**Tier 2:** `8–10 m/px` (`1024²`/`1600²`) | **Tier 1:** `~2.4–2.8 GiB`<br>**Tier 2:** `~1.1–1.5 GiB`<br>**Total: `~3.6–4.3 GiB`** | `~25–45 min` CPU baker + `--ortho-capture` calibration & hero-city passes | **Tier 1:** `+0 MiB` VRAM<br>**Tier 2:** `5×5` `Texture2DArray` (`~33 MiB` VRAM, `<= +0.15 ms` GPU, `0 B/frame`) | **Adopted** |

**Crucial lighting rule:** Distant-LOD bitmaps must bake **sun-neutral albedo + non-directional sky-hemisphere ambient occlusion only** (never directional sun shadows). Baking directional sun shadows would freeze midday shadows into the ground at dawn, dusk, night, and under `VolumetricCloudsCompositorEffect` cloud shadows. An in-engine Godot orthographic capture mode (`--ortho-capture`) calibrates the fast offline CPU baker (`ΔE <= 3` colour match at the `StructureStreamer` fade boundary) and optionally captures direct top-down 3D super-tiles (including authored `.glb` landmarks) for the ~20–50 major hero cities.

## Decision

Adopt a **five-pillar pan-European visual upgrade architecture**, piloted and owner-evaluated first on **Southern England** (Specs `0048`–`0050`) before rolling out across Europe in three regional waves (Specs `0051`–`0053`):

1. **Smooth 30 m Coastal SDF Mask & Polder-Only Sea Discard:**
   - Replace binary `125 m` `filter_nearest_mipmap` `polder-mask.json` sea discards with a smooth `30 m` linear coastal signed-distance / fractional land-cover mask, restricting sea-plane `discard` strictly to true below-sea-level inland polders (`Fens`, `Romney Marsh`, Dutch polders, 1944 `IJsselmeer`/`Flevoland`/`Markerwaard`) rather than harbour coastlines.
2. **Zero-Artifact Coastal Mesh & Clipped Waterway Meshes:**
   - Replace the discontinuous `-10.0 m` `MeshWaterHeight` cliff snap with a smooth bathymetric shelf ramp (`0 m -> -10 m` over offshore distance) and contour-aligned quad diagonal flipping in `TerrainWorld.MeshBuilder.cs`, paired with coastal-SDF-gated `surf_foam` in `water_plane.gdshader`.
   - Clamp isolated offshore Copernicus DSM spikes and `FarTerrainLod` shoreline vertices cleanly, and clip coastal `.water` meshes in `tools/mapgen/build_waterways.py` strictly inside OSM `natural=coastline` with max triangle edge `<= 300 m`.
3. **Data-Driven Coastal Cliff Lithology (`coastal_cliffs.json`):**
   - Lower coastal `rock_chunk_enable` slope/height gating for shoreline chunks (`normal.Y <= 0.975`), preserve OSM `natural=cliff` scarp steepness, and introduce a project-original coastal geology config (`coastal_cliffs.json`) + ADR-0015 procedural chalk/limestone/granite cliff textures (`chalk_white` for Dover/Seven Sisters/Côte d'Albâtre/Møns Klint/Rügen, `limestone_pale` for Mediterranean/Dalmatian cliffs, `granite_dark` for Atlantic/Nordic cliffs).
4. **Satellite-Fused Canopy Gap-Filling (`build_forests.py` v3):**
   - Fuse **ESA WorldCover 10 m** (v200, CC BY 4.0) + **Copernicus CLMS High Resolution Layer Tree Cover Density 10 m** (Copernicus open licence) with existing OSM `natural=wood` / `landuse=forest` / `wetland=swamp` / `landuse=orchard` / `natural=tree_row` inputs inside `tools/mapgen/build_forests.py` (subtracting roads, railways, airfields, water, and urban footprints), emitting standard `ISF1` 16 km tiles and `canopy.png.bin` with zero runtime format change. Cross-check the Southern England pilot against UK Forestry Commission NFI (OGL v3.0).
5. **Two-Tier Sun-Neutral World-Baked Distant-LOD Imagery:**
   - **Tier 1 (`30 m/px` Continental Baked Ortho):** Upgrade all `2,043` `64 km` tiles (and `--globe` `0.5°` `rgb3600` cells) from `120 m/px` to `30 m/px` Sentinel-2 composited with baked 1944 buildings (`palettes/*.json` roofs + street-canyon AO), roads/rail, fused WorldCover+OSM forests, waterways, airfields, and smooth coastlines (`~2.4–2.8 GiB` Europe-wide, `+0 MiB` VRAM).
   - **Tier 2 (`8–10 m/px` Urban Baked LOD Overlay):** Generate `16 km` (`10 m/px`) or `8 km` (`8 m/px`) sun-neutral baked tiles for every dense settlement cell (`>= 2%` built footprint; `~1,500–2,500` tiles, `~1.1–1.5 GiB` Europe-wide) plus `--ortho-capture` hero-city captures, streamed via a zero-alloc `5×5` sliding `Texture2DArray` (`~33 MiB` VRAM, `<= +0.15 ms` GPU, `0 B/frame`) blending seamlessly from `4 km` out to `40–64 km`.

## Alternatives Considered

| Option | Why not |
| --- | --- |
| Increase 3D `StructureStreamer` draw radius (`21 km -> 60 km`) | Multiplies London/Paris/Ruhr triangle and draw counts beyond the 4K `High` `<= 8.0 ms` and `Ultra` `<= 16.0 ms` GPU budgets (Specs `0030`–`0033`, `0038`). |
| Uniform `10 m/px` baked imagery across all of Europe | Requires `~22–28 GiB` compressed storage, busting the `~10 GiB` ADR-0013 content distribution budget. |
| Direct Godot screenshots baked with directional midday sun shadows | Locks static shadow angles onto the ground at dawn, dusk, night, and under dynamic volumetric cloud shadows. |
| Raw OSM-only forests with `MIN_POLYGON_M2` lowered | Cannot invent unmapped copses, shaws, hedgerow trees, and estate parks absent from OSM; satellite canopy fusion solves unmapped tree cover uniformly across all 43+ regions. |
| Hardcoded Dover Cliffs special-case in shader | Violates "data, not code" (`AGENTS.md`); `coastal_cliffs.json` handles chalk, limestone, and granite cliffs cleanly across all European coasts. |

## Consequences

- **Package size & VRAM (full Europe):** Combined Tier 1 (`~2.4–2.8 GiB`) + Tier 2 (`~1.1–1.5 GiB`) + fused forest delta (`~0.3–0.5 GiB`) totals `~4.0–4.8 GiB`, staying cleanly inside the `~10 GiB` ADR-0013 release pack budget across regional `.tar.xz` bundles. Runtime VRAM impact is `~33 MiB` for the `5×5` urban LOD `Texture2DArray` and `~4–8 MiB` for the coastal cliff & smooth mask textures.
- **Performance & determinism:** Zero changes to `src/IronSkies.FlightModel` physics/determinism; `0 B/frame` steady-state allocations (`--only alloc`), Early-Z opaque city rendering preserved, and near-4K London `High` GPU budget maintained (`gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`).
- **Licensing (ADR-0005 / ADR-0015):** ESA WorldCover (CC BY 4.0), Copernicus CLMS HRL TCD (Copernicus open terms), and UK Forestry Commission NFI (OGL v3.0 validation) must be registered in `docs/assets-and-licensing.md` before building bundles; new coastal cliff procedural textures/generators are protected original assets under `LICENSE-ASSETS.md`.
- **Staged rollout gate:** Southern England (`Specs 0048–0050`) must pass visual comparison against all six owner flight viewpoints and near-4K pacing benchmarks before launching the three pan-European rollout waves (`Specs 0051–0053`).
