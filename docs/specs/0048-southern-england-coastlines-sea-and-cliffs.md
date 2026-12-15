# 0048 — Southern England Pilot: Smooth Coastlines, Sea Triangles & Chalk Cliffs

**Status:** done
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

1. [x] **Step 1 — Polder-only sea discard & smooth coastal mask (`WaterMask.cs`, `WaterMaskLoader.cs`, `TerrainWorld*.cs`, `water_plane.gdshader`):** Added `WaterMask.IsInteriorLand` / `IsWaterForMesh` and `WaterMaskLoader.CreateSeaDiscardTexture` so `water_plane.gdshader` (`_seaMaterial` with `filter_linear`) only discards sea over true eroded `< 2 m MSL` inland polders (`mask.r`) and exact 1944 water (`mask.g`), eliminating the coarse `125 m` nearest-mipmap staircasing in Portsmouth, Chichester, Solent, and Thames harbours.
2. [x] **Step 2 — Contour-aligned coastal quads, offshore spike guard, `surf_foam` gate & near-chunk curvature parity (`TerrainWorld*.cs`, `FarTerrainLod.Coastal.cs`, `water_plane.gdshader`):** Added shoreline contour-aligned diagonal selection (`EmitRingQuad`, `BuildChunkData`, `BuildGlobeGridData`), coarse `>= 400 m` 1-vertex coastal spike sinking (`SanitizeCoarseCoastalSpikes`), `depth_slope` gating on `surf_foam`, and matching `curvature = 1.0` (`10.5..18.5 km` ramp) on `ApplyChunk` near chunks so LOD 3 `24×24 km` square corners (`17 km` radial) curve identically with `WaterPlane` and `FarTerrainLod` instead of slicing through the sea as offshore triangles.
3. [x] **Step 3 — Conformal `<= 300 m` `.water` refinement & Southern England rebuild (`tools/mapgen/build_waterways.py`, `tests/python/test_waterways_refine.py`):** Added conformal longest-edge bisection (`refine_long_edges`, preserving `.quays` vertices and `<= 40 m` tile borders) and rebuilt `water-england-southeast-1944` (`460` `.water` tiles, `1,464,231` triangles, max edge `299.98 m`, `0` triangles `> 300.5 m`).
4. [x] **Step 4 — Data-driven coastal cliff lithology & White Cliffs of Dover (`CoastalCliffCatalog.cs`, `coastal_cliffs.json`, `gen_coastal_cliff_textures.py`, `TerrainWorld*.cs`, `terrain_common.gdshaderinc`):** Added `CoastalCliffCatalog`, authored 5 Southern England chalk corridors (`dover-white-cliffs`, `seven-sisters-beachy-head`, `isle-of-wight-needles`, `isle-of-wight-culver`, `thanet-chalk-cliffs`), generated seamless `512×512` `chalk_cliff_{detail,normal}.png` (ADR-0015), lowered coastal chunk/ring rock gating, and added chalk triplanar strata blending in `terrain_common.gdshaderinc`.
5. [x] **Step 5 — Pilot verification, visual capture & pacing:** Verified 5 `1200×675` `High` viewpoints (`portsmouth_solent`, `channel_coast_sea`, `dover_cliffs_far`, `dover_cliffs_close`, `seven_sisters`), near-4K London `High` sideways pacing, and `--only alloc`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` -> all pass (`0` failures; `WaterMaskTests` `5/5`, `CoastalCliffCatalogTests` `1/1`).
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` -> `0 Warning(s), 0 Error(s)`.
- `python3 -m unittest tests/python/test_waterways_refine.py` (`2/2` OK) + `python3 tools/textures/gen_coastal_cliff_textures.py --self-test` (`PASS`).
- `python3 tools/mapgen/check_water_seams.py` + `water-england-southeast-1944` edge audit (`460` tiles, `max_edge=299.98 m`, `0` triangles `> 300.5 m`) -> `0` seam/width/height/spill regressions.
- Visual inspection of `build/se-pilot-0048/shots/*.png` -> smooth Solent/Portsmouth/Chichester harbours, `0` offshore sea triangles in Channel sea view, bright stratified White Cliffs of Dover and Seven Sisters with green downland caps.
- Near-4K London `High` sideways (`3608×2030`) `tools/pacing_bench.sh` -> `p50=6.97 ms`, `gpu50=6.65 ms`, `p99=7.85 ms`, `143.5 fps`, `gc0/1/2=1/0/0`.
- `./tools/run_gates.sh --only alloc` -> `PASS avg_b_per_frame=745.7`.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §1–3.
- **Polder invariance:** Preserved 1944 `Flevoland` / `Markerwaard` water overrides and dry `Fens` / `Romney Marsh` / Dutch polders (`WaterMaskTests` 5/5).

## Remaining Work

- None — Spec `0048` complete; ready for Spec `0049` (`feature/0049-se-satellite-forests`).

## Changelog

- 2026-12-15 — done — Implemented polder-only sea discard, contour-aligned coastal quads, near-chunk curvature parity (`curvature=1.0`), `<= 300 m` SE `.water` refinement, and Dover/Sussex/IoW chalk cliff lithology; visually and benchmark verified.
- 2026-12-15 — init — Created Spec 0048 defining the Southern England coastline, offshore-triangle, and chalk-cliff pilot fixes.
