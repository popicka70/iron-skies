# 0048 — Southern England Pilot: Smooth Coastlines, Sea Triangles & Chalk Cliffs

**Status:** proposed
**Updated:** 2026-12-15
**Area:** terrain, rendering, water, tools

> **Related ADRs & docs:** [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [Spec 0014](0014-water-and-rivers.md), [Spec 0015](0015-view-range.md).

## Goal

Eliminate blocky harbour/estuary shorelines, sawtooth cliff coastlines, offshore sea triangles, and green-grey Dover cliffs across the Southern England pilot (`england-southeast-1944` + Solent/Dover Strait approaches) while keeping `0 B/frame` steady-state allocations, deterministic flight physics untouched, and 4K `High` London GPU budgets intact.

## Current State

- `game/assets/water/polder-mask.json` stores a `125 m/px` (`5157×3162`) 3-class grid (`-1.5° E..7.5° E, 50.5° N..53.6° N`); `WaterMaskLoader.CreateTexture` generates mipmaps and `game/assets/shaders/water_plane.gdshader` samples `mask_tex` with `filter_nearest_mipmap`, discarding sea-plane pixels in coarse binary square blocks across Portsmouth, Solent, Chichester Harbour, and the Thames Estuary.
- `TerrainWorld.MeshBuilder.cs` (`MeshWaterHeight`) snaps `seaHeight <= 0.5 m` vertices discontinuously to `-10.0 m` and splits every quad on one fixed diagonal (`b-c`), creating sawtooth teeth along Dover cliffs outlined by `water_plane.gdshader` `surf_foam` (`0.03 < vertical_depth < 3.4 m`), and turning coarse `FarTerrainLod` / LOD 2–3 coastal triangles straddling low spits or isolated DSM pixels into bright foaming sea triangles.
- `water-england-southeast-1944` contains coastal `.water` tiles extending past OSM `natural=coastline` with oversized Delaunay triangles (`6_31.water` `1,961 m` / `1.217 km²`, `-5_21.water` `1,116 m`, `-10_22.water` `1,059 m`, `7_32.water` ~408 offshore vertices).
- `TerrainWorld.MeshBuilder.cs` sets `rock_chunk_enable = 0` below `250 m MSL` when `normal.Y > 0.955` (`< 17.2°`); `terrain_common.gdshaderinc` gates `steep_rock` at `sin_slope > 0.52` (`31°`) × `ortho_bare` and renders only dark alpine granite (`vec3(0.090, 0.095, 0.105)`), leaving `~105 m` Dover chalk cliffs green-grey.

## Requirements and Constraints

- **Zero-alloc runtime & Early-Z preserved:** No per-frame heap allocations (`--only alloc` `< 1,024 B/f`, `0` GCs); `FarTerrainLod` / `TerrainWorld` pools remain bounded.
- **ADR-0015 & open data:** New coastal cliff procedural textures (`tools/textures/gen_coastal_cliff_textures.py` -> `game/assets/terrain/cliffs/`) must be project-original protected assets registered in `docs/assets-and-licensing.md`; coastal SDF/waterway inputs use existing Copernicus DEM/WBM and pinned OSM extracts only.
- **Data, not code:** Cliff lithology regions, chalk tints, and slope thresholds live in `game/assets/terrain/cliffs/coastal_cliffs.json` rather than hardcoded coordinate branches.
- **Performance:** Near-4K London `High` sideways `gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`.

## Plan

1. [ ] **Step 1 — Smooth `30 m` coastal mask & polder-only sea discard (`build_water_mask.py`, `WaterMaskLoader.cs`, `water_plane.gdshader`):** Separate true below-sea-level polders (`DEM <= 0.0 m` and WBM land) from coastal normal-elevation land so `water_plane.gdshader` only discards sea over true polders; generate a `30 m` linear coastal land-distance/SDF texture (`filter_linear_mipmap`) for anti-aliased shoreline transitions without `250–500 m` nearest-mipmap staircasing.
2. [ ] **Step 2 — Smooth bathymetric shelf, contour-aligned diagonals & offshore spike guard (`TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.cs`, `water_plane.gdshader`):** Replace the hard `-10.0 m` `MeshWaterHeight` step with a smooth coastal shelf ramp (`0 m -> -10 m`), flip quad diagonals along the shoreline contour, filter isolated 1–2 pixel offshore DEM/WBM outliers, clamp coarse `FarTerrainLod` shoreline vertices cleanly, and gate `surf_foam` against the smooth coastal SDF so offshore triangles cannot foam.
3. [ ] **Step 3 — Clip coastal `.water` meshes & cap triangle edge length (`tools/mapgen/build_waterways.py`):** Clip coastal `.water` polygons strictly inside OSM `natural=coastline` land buffers, subdivide long open-estuary edges to `<= 300 m`, add unit/tile QA checks in `tools/mapgen/check_water_seams.py`, and rebuild `water-england-southeast-1944`.
4. [ ] **Step 4 — Data-driven coastal cliff lithology & White Cliffs of Dover (`coastal_cliffs.json`, `gen_coastal_cliff_textures.py`, `TerrainWorld.MeshBuilder.cs`, `terrain_common.gdshaderinc`):** Add `coastal_cliffs.json` (`chalk_white`, `limestone_pale`, `granite_dark`), generate seamless chalk strata/flint-band albedo+normal maps, lower coastal chunk `rock_chunk_enable` gating (`normal.Y <= 0.975`), preserve OSM `natural=cliff` scarp steepness in the 30 m mesh builder, and blend coastal chalk faces without `ortho_bare` green-averaging suppression.
5. [ ] **Step 5 — Pilot verification & visual capture:** Capture Southern England verification pairs matching owner Images 1–5 (Portsmouth/Solent, Selsey/Channel sea view, Cliffs of Dover `045°` & `061°`) across flat and `--globe`, run `tools/check_licenses.py`, `tools/check_docs.py`, `dotnet test`, and near-4K London `High` `tools/pacing_bench.sh`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` -> all pass (`0` failures).
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` -> `0 Warning(s), 0 Error(s)`.
- `python3 tools/mapgen/check_water_seams.py` + coastal triangle audit -> `0` `.water` triangles `> 300 m` edge or `> 0.1 km²` offshore in `water-england-southeast-1944`.
- Visual inspection of `build/se-pilot-0048/` captures: smooth harbour shorelines around Portsmouth/Solent/Thames, zero offshore foaming sea triangles, smooth wave-swept Dover shoreline, and bright stratified white chalk cliffs along Dover/Seven Sisters/Needles.
- Near-4K London `High` sideways `tools/pacing_bench.sh` -> `gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`, `0` Gen1/Gen2 GCs.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §1–3.
- **Polder invariance:** Must preserve 1944 `Flevoland` / `Markerwaard` water overrides and dry `Fens` / `Romney Marsh` / Dutch polders (`build_water_mask.py --check` all pass).

## Remaining Work

- Steps 1–5 (pending ADR-0026 approval).

## Changelog

- 2026-12-15 — init — Created Spec 0048 defining the Southern England coastline, offshore-triangle, and chalk-cliff pilot fixes.
