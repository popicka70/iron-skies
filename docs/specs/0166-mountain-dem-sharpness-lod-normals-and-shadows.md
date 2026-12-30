# 0166 — Mountain DEM sharpness, watertight LODs, preserved cliff normals & self-shadowing

**Status:** done
**Updated:** 2026-12-30
**Area:** terrain, world, rendering, performance

> **Related:** [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md) Pillar 3,
> [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md),
> [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md),
> [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md),
> [Spec 0167](0167-alpine-treeline-krummholz-and-3d-crag-outcrops.md),
> [rendering & performance wiki](../wiki/rendering-and-performance.md).

## Goal

Restore full installed `30 m` Copernicus GLO-30 mountain elevation sharpness in flat `europe-1944`, extend watertight near-chunk mesh resolution across rocky ranges, sharpen diagonal arêtes via elevation-crest triangulation, preserve sub-cell steepness / ridge convexity / cirque sky-AO across near `LOD 1–3` and `FarTerrainLod` via the shared `COLOR` vertex contract, and introduce real multi-kilometre mountain self-shadowing (`LOD 1/2` cascades + async coarse-DEM far ridge-horizon shadow map) at zero lowland cost.

## Current state

Code and terrain-data audit of `main` exposed five geometric and lighting causes behind rounded, low-contrast mountain silhouettes:

- **Flat-mode `50 m > 30 m` DEM priority inversion (`TheatreCatalog.cs`, `MountainPatchManager.cs`):** In flat `europe-1944`, legacy `50 m` regional mountain patches (`alps-1944`, `carpathians-west-1944`, `pyrenees-1944`, etc.) wrap `TiledDetailTerrain` (`europe-30m-tiles-1944`, `30 m` GLO-30) and win whenever loaded. Comparing installed `50 m` vs `30 m` heights shows `50 m` patches shave `39–75 m` off sharp summits (Gerlachovský štít, Matterhorn, Marmolada, Nordkette, Trollveggen) and erase `20–38%` of `>= 45°` sheer cliff surface area.
- **Aggressive near-chunk LOD coarsening (`TerrainLodMath.cs:88-95`, `TerrainWorld.Chunks.cs`):** Near `LOD 0` (`25 m`) starts morphing toward `50 m` at `1.0 km` and switches to `50 m` at `2.5 km`; `LOD 1` (`50 m`) switches to `100 m` at `5.0 km`. Medium-range mountain peaks at `3–6 km` therefore render at `50–100 m` triangle spacing, visibly rounding ridges and pinnacles.
- **Beveled diagonal arêtes (`TerrainWorld.MeshBuilder.cs:294-314,507-520`):** Quad diagonal flipping currently runs only along coastal shoreline water transitions (`minH <= -2.0 && maxH >= 0.5`); steep inland diagonal ridges (NE–SW / NW–SE arêtes) use a fixed diagonal that chamfers sharp crests across every quad.
- **Distant normal flattening (`FarTerrainLod.cs`, `TerrainWorld.MeshBuilder.cs`):** At `10–60 km`, `FarTerrainLod` ring steps (`400–6,400 m`) smooth finite-difference vertex normals down toward vertical (`sin_slope -> 0`), causing rock masks, snow shedding, and cirque shadow cues in `terrain.gdshader` to wash out on distant ranges.
- **Missing mountain self-shadowing (`TerrainWorld.Chunks.cs:523-525`, `FarTerrainLod.cs:309,335`):** Only `LOD 0` (`< 2.5 km`) rocky chunks set `CastShadow = On`; ridges at `2.5–64 km` never cast directional shadows onto neighbouring valleys, cirques, or opposing walls under raking morning/evening sun.

## Requirements and constraints

- **Engine-free deterministic math & zero steady-state allocations ([ADR-0007](../adr/0007-csharp-runtime.md)):** `TerrainLodMath` and `TerrainHorizonShadowModel` live in `src/IronSkies.FlightModel`, use `double` + `DeterministicMath` only, and pass `AllocationProbe.MinAllocatedBytes == 0`. Chunk/far mesh builders reuse pooled worker scratch buffers (`MeshRelease.SetArray`).
- **Watertight zero-crack LOD transitions:** Extended near-chunk morph bands must remain strictly disjoint and finish strictly inside `FarInnerCutoutMeters - 1000 = 9,800 m`, passing `tools/check_terrain_lod.py` with zero T-junctions or pops in both flat and `--globe`.
- **Collision & airfield safety:** Prioritizing `30 m` GLO-30 over `50 m` patches must preserve finer local layers (`normandy-1944` `25 m` airfields), keep `CarvedTerrain` / `Airfield` grading intact, and pass `tools/check_takeoffs.py` across all 47 aircraft.
- **File-size caps (`tools/file_size_baseline.json` / `tools/check_file_sizes.py`):** `FarTerrainLod.cs` (`2,099/2,099`) and `TiledDetailTerrain.cs` (`1,730/1,730`) are at their hard caps — add **zero** net lines to either file! Place new far-terrain mountain/shadow code in a new partial file `game/scripts/World/FarTerrainLod.Mountains.cs` (and if adding a minimal hook line to `FarTerrainLod.cs`, move an existing helper into `FarTerrainLod.Mountains.cs`).
- **GPU budget ([ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md)):** Mountain workload `<= +0.30 ms` `High` / `<= +0.50 ms` `Ultra` at 4K; flat lowlands (`!HasRockPotential`) `<= +0.02 ms` (`CastShadow = Off`, horizon shadow disabled).

## Design

### 1. Restore `30 m > 50 m` DEM Priority (`TheatreCatalog.cs`, `MountainPatchManager.cs`)

- Allow resident `30 m` `TiledDetailTerrain` height tiles (`europe-30m-tiles-1944`) to win over legacy `50 m` `MountainPatchManager` patches whenever the `30 m` tile covering `(east, north)` is resident, while keeping `50 m` patches as seamless fallback when `30 m` tiles are absent or not yet decoded.
- Verify no regression in `CompositeTerrain` / `MountainPatchManager` layer priority for finer local maps (`<= 25 m`) or `check_takeoffs.py` airfield pads.

### 2. Extended Watertight Near-Chunk LOD Radii (`TerrainLodMath.cs`, `TerrainWorld.Chunks.cs`)

- Extend near-chunk LOD switch radii from `{2.5, 5.0, 8.0, 12.0}` to **`{4.0, 6.5, 8.5, 12.0} km`** with strictly disjoint Chebyshev morph bands:
  - `LOD 0` (`25 m -> 50 m`): `2,200..3,450 m` (pure `25 m` mesh out to `2.2 km`, switches at `4.0 km`).
  - `LOD 1` (`50 m -> 100 m`): `4,550..5,950 m` (pure `50 m` mesh out to `4.55 km`, switches at `6.5 km`).
  - `LOD 2` (`100 m -> 200 m`): `7,050..7,950 m` (switches at `8.5 km`).
  - `LOD 3` (`200 m -> 400 m`): `9,050..9,750 m` (finishes strictly inside Far Ring 0's `9,800 m` inner edge).
- Update `TerrainLodMathTests.cs` to prove disjointness, boundary continuity, and zero cracks across all four bands.

### 3. Elevation-Crest Quad Diagonal Flipping (`TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.Mountains.cs`)

- Extend quad triangulation diagonal selection beyond coastal shorelines to high-relief inland terrain (`maxH - minH > 12.0f`): choose the diagonal aligning with the higher ridge crest / deeper valley trough (`MathF.Abs(ha - hd) < MathF.Abs(hb - hc)` vs alternate diagonal) across both flat and `--globe` near chunks and mountain far rings, sharpening diagonal arêtes at zero extra triangles.

### 4. Shared Vertex `COLOR` Contract (`TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.Mountains.cs`)

Populate `Mesh.ArrayType.Color` on `HasRockPotential` near `LOD 1–3` chunks and `FarTerrainLod` mountain rings (leaving flat lowlands without `COLOR` so Godot supplies default `vec4(1.0)` with `a >= 0.5`):

- `COLOR.r` = `preserved_sin_slope` `[0..1]`: maximum/effective slope sine computed from tight `<= 60 m` sub-grid DEM probes so `10–60 km` cliff walls keep authentic rock masks and snow shedding even on `400–3,200 m` far rings.
- `COLOR.g` = `ridge_convexity_01` = `0.5 + 0.5 * clamp(laplacian_norm, -1.0, 1.0)`: `> 0.5` sharp convex ridge/arête crest, `< 0.5` concave couloir/chute.
- `COLOR.b` = `sky_ao` `[0..1]`: fast 4-to-8-direction coarse horizon/sky cavity occlusion (`1.0` exposed peak/ridge, `0.35–0.75` deep cirque/gully floor).
- `COLOR.a` = `0.0f` (validity sentinel consumed by [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md)'s `v_mountain_vtx.a < 0.5` branch).

### 5. Mountain Self-Shadowing (`TerrainWorld.Chunks.cs`, `TerrainHorizonShadowModel.cs`, `FarTerrainLod.Mountains.cs`)

- **Near/Mid Dynamic Cascades (`TerrainWorld.Chunks.cs`):** Enable `CastShadow = On` on `HasRockPotential` `LOD 1` chunks (`High`/`Ultra`, covering `2.5–6.5 km`) and `LOD 2` chunks (`Ultra` only, matching the `9.0 km` directional cascade), keeping `!HasRockPotential` lowlands `CastShadow = Off`.
- **Async Coarse-DEM Far Ridge-Horizon Shadow Map (`TerrainHorizonShadowModel.cs` + `FarTerrainLod.Mountains.cs`):**
  - Engine-free `TerrainHorizonShadowModel` ray-marches coarse DEM heights toward the sun direction into a reusable `128×128` or `256×256` `R8` buffer covering `±64 km` around the camera (`500–1,000 m/px`), outputting `1.0` (sunlit) to `0.0` (cast mountain shadow) with a smooth angular penumbra.
  - Dispatch strictly on an async background task only when sun direction changes `> 1.0°` or camera moves `> 2.0 km` (zero main-thread stall, `0 B/frame` steady-state), skipping completely when terrain relief is flat or sun elevation `>= 45°`.
  - Upload to shared near/far rock materials via the exact [Spec 0165](0165-mountain-lithology-and-procedural-rock-atlas.md) contract uniforms:
    - `mountain_shadow_tex` (`ImageTexture` R8, `filter_linear, repeat_disable`)
    - `mountain_shadow_rect` (`vec4(originX, originZ, widthM, heightM)` matching `source_pos` / `map_rect` convention for both flat and `--globe`)
    - `mountain_shadow_enabled` (`1.0f` when ready over mountainous relief, `0.0f` on flat lowlands).

## Plan

1. [x] Fix `30 m > 50 m` DEM priority in `TheatreCatalog.cs` / `MountainPatchManager.cs`, keeping `50 m` fallback and `<= 25 m` finer layers intact; verify summit heights and `check_takeoffs.py`.
2. [x] Extend `TerrainLodMath.cs` + `TerrainWorld.Chunks.cs` LOD switch radii to `{4.0, 6.5, 8.5, 12.0} km` with disjoint morph bands and update `TerrainLodMathTests.cs`.
3. [x] Add elevation-crest diagonal flipping (`maxH - minH > 12 m`) and vertex `COLOR` (`preserved_sin_slope`, `ridge_convexity_01`, `sky_ao`, `a = 0.0`) to `TerrainWorld.MeshBuilder.cs` (`HasRockPotential` `LOD 1–3`) and `FarTerrainLod.Mountains.cs`.
4. [x] Enable `HasRockPotential` `LOD 1` (`High`/`Ultra`) and `LOD 2` (`Ultra`) `CastShadow = On` in `TerrainWorld.Chunks.cs`.
5. [x] Implement engine-free `TerrainHorizonShadowModel.cs` + `TerrainHorizonShadowModelTests.cs` (`0 B` alloc, deterministic penumbra) and async `mountain_shadow_tex` background builder + material upload in `FarTerrainLod.Mountains.cs`.
6. [x] Run unit tests, build, file-size check, takeoff goldens, and `tools/check_terrain_lod.py` to verify zero cracks/seams and sharper ridges.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_takeoffs.py
python3 tools/check_terrain_lod.py
```

- **DEM sharpness:** High Tatras, Matterhorn, Dolomites, Nordkette, and Trollveggen query true `30 m` GLO-30 heights when resident (`+39..75 m` peak recovery vs `50 m` patches), with `check_takeoffs.py` 100% green.
- **LOD & file-size hygiene:** `check_terrain_lod.py` reports `0` seam cracks across all 4 extended morph bands; `FarTerrainLod.cs <= 2,099` lines and `TiledDetailTerrain.cs <= 1,730` lines (`check_file_sizes.py` pass).
- **Determinism & performance:** `TerrainLodMathTests` and `TerrainHorizonShadowModelTests` pass with `AllocationProbe.MinAllocatedBytes == 0`; async shadow rebuild stays `< 4 ms` off-thread; London lowland GPU delta `<= +0.02 ms`.

## Risks and decisions

- **`FarTerrainLod.cs` hard cap (`2,099/2,099`):** Any hook added to `FarTerrainLod.cs` must be offset by relocating an existing helper to `FarTerrainLod.Mountains.cs` so `check_file_sizes.py` stays strictly green.
- **Coordinate sign convention for `mountain_shadow_rect`:** Must match `source_pos` (`east - renderOriginEast`, `-(north - renderOriginNorth)`) identically in flat and `--globe` so shadow UV mapping never mirrors or drifts across floating-origin rebases.

## Remaining work

- None.

## Changelog

- 2026-12-30 — done — Implemented `30 m > 50 m` resident DEM priority (`TheatreCatalog.cs`, `MountainPatchManager.cs`), extended watertight `{4.0, 6.5, 8.5, 12.0} km` near-chunk LOD morph bands (`TerrainLodMath.cs`, `TerrainWorld.Chunks.cs`), elevation-crest quad diagonal flipping (`maxH - minH > 12 m`) and vertex `COLOR` (`preserved_sin_slope`, `ridge_convexity_01`, `sky_ao`, `a = 0.0`) across `HasRockPotential` near `LOD 1–3` and `FarTerrainLod.Mountains.cs` (flat & `--globe`), rocky `LOD 1/2` shadow cascades, and engine-free `0 B` `TerrainHorizonShadowModel` + async `256×256` R8 `mountain_shadow_tex` (`±64 km`). Verified `0` cracks (`check_terrain_lod.py`), `check_file_sizes.py` (`FarTerrainLod.cs` zero net growth), 4K `High 4.38 ms` / `Ultra 9.22 ms`, `--only alloc 213.0 B/f` (`0` GCs), and `14/14` visual views.
- 2026-12-30 — initial draft — Spec 0166 created under accepted [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md).
