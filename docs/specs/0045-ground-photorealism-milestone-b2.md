# 0045 — Ground Photorealism Milestone B2: OSM/Structure Ground Mask Splatting & Per-Parcel Furrows

**Status:** done
**Updated:** 2026-12-15
**Area:** rendering, terrain, structures, textures, tools

> **Related ADRs & docs:** [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [Spec 0031](0031-london-high-fps-and-zero-hitches.md),
> [Spec 0043](0043-ground-photorealism-milestone-a.md), [Spec 0044](0044-ground-photorealism-milestone-b1.md).

## Goal

Eliminate blurry `30–120 m` Sentinel-2 urban ground under cities (and pale modern warehouse/concrete ghosts inside 1944 London/Cologne/Paris), anchor every building onto the terrain with soft contact-AO skirts, soften road/rail corridor terrain shoulders, and break coarse satellite field blur with world-locked rotated per-parcel agricultural furrows — while keeping offline geodata bundles unchanged, steady-state allocations at `0 B/frame`, and 4K `High` London sideways GPU inside budget (`gpu50 <= 8.0 ms`).

## Current State

- Under dense cities (`london.png`), buildings sit directly over `30–120 m` regional Sentinel-2 ortho pixels, exposing soft grey/white modern roof ghosts beneath historical building footprints and lacking courtyard paving or building ground-contact AO outside shadow cascade range.
- Outside Normandy's `10 m` sample, arable fields share one uniform furrow orientation (`1_arable_furrows`) across 64 km regions, making neighbouring fields blend together at `300–4,500 m` altitude.
- Structure cells (`2,000 m × 2,000 m` `StructureCell.Data`) already stream asynchronously on `StructureStreamer`'s worker thread (`Records`, `Meshes`, `Lines`) and already include residential/industrial/farm archetypes.

## Requirements and Constraints

- **Engine-free `src/IronSkies.FlightModel`:** `GroundSurfaceMaskRasterizer` must have zero Godot dependencies, use pooled `ArrayPool<byte>` scratch buffers, and return `null` on empty cells so rural/sea regions consume zero GPU memory.
- **Zero-alloc steady state:** `TerrainGroundMaskCache` reuses pre-allocated `Texture2DArray` (`7×7` × `512×512` mipmapped `RGBA8`, `~65 MiB` VRAM, disabled on headless / `--no-ground-mask`) and a pre-allocated `byte[49]` lookup upload buffer (`0 B/frame` steady state).
- **Zero `2,000 m` cell seam artifacts:** Rasterize with a 4-pixel wrap-safe apron (or cell-clamped coordinates mapped strictly inside `[0.5/512 .. 511.5/512]`, no bleed across neighbors; building aprons stay inside cell margins) and verify visually across city blocks in London and villages in Normandy.
- **ADR-0015 & Licensing (`tools/check_licenses.py`):** New urban ground textures (`ground_detail_8_urban_residential{,_normal}.png`, `ground_detail_9_urban_industrial{,_normal}.png`) and `tools/textures/gen_urban_ground_textures.py` are protected original assets (`LICENSE-ASSETS.md`), registered in `docs/assets-and-licensing.md`.
- **Budgets:** London near-4K (`3608×2030`) `High` sideways `gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`, `0` Gen1/Gen2 GCs, `alloc` gate `< 1,024 B/f`, all source files `<= 1,200` lines (`check_file_sizes.py`).

## Plan

1. [x] Step 0 — Branch `feature/0045-ground-photorealism-b2`, author Spec 0045.
2. [x] Step 1 (B2-W1) — Implement engine-free `GroundSurfaceMaskRasterizer` (`512×512` mipmapped `RGBA8`, pooled buffers, `R` = building footprint + 8 m contact AO, `G` = urban courtyard lot density, `B` = road/rail verge corridor, `A` = industrial/rail-yard subtype) + `GroundSurfaceMaskRasterizerTests`.
3. [x] Step 2 (B2-W2) — Implement `TerrainGroundMaskCache` (`7×7` sliding `Texture2DArray` + `R8` lookup) and wire worker-thread cell mask rasterization + commit/evict hooks in `StructureStreamer` and `TerrainWorld` / `Main` / `MultiplayerMain`.
4. [x] Step 3 (B2-W3) — Create `tools/textures/gen_urban_ground_textures.py` (`--self-test`) producing `ground_detail_8_urban_residential` & `ground_detail_9_urban_industrial` + normals under ADR-0015, expand `GroundDetailSliceNames` to 10 slices, and integrate urban ground splatting, Sentinel-2 ghost suppression, building contact-AO, road verges, and world-locked per-parcel rotated furrows in `terrain_common.gdshaderinc`.
5. [x] Step 4 — Capture Milestone B2 screenshots (`normandy`, `normandy_low`, `london`, `vezins`, `normandy_rain`), inspect via `read_file`, run `pacing_bench.sh` on near-4K London `High` sideways, update Spec/Wiki/ROADMAP, run `./tools/run_gates.sh --changed HEAD~1` on merged `main`, and push.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "GroundSurfaceMaskRasterizerTests|FleetEnvelopeTests"` -> `Passed: 188/188` (`GroundSurfaceMaskRasterizerTests` 4/4).
- `python3 tools/textures/gen_urban_ground_textures.py --self-test` -> PASS (`8_urban_residential`: `dc_err=0.0000`, `std=0.110`, `seam_excess=-4.33/255`, `smooth_seam=2.16/255`, `nlen_err=0.0063`; `9_urban_industrial`: `dc_err=0.0000`, `std=0.108`, `seam_excess=-3.08/255`, `smooth_seam=2.07/255`, `nlen_err=0.0064`).
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` -> `0 Warning(s), 0 Error(s)`.
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py` -> PASS (`0` doc issues, all assets registered, `857` files checked `<= 1200` cap / `38` baselined).
- Visual inspection of `build/ground-photorealism-b2/{normandy,normandy_low,london,vezins,normandy_rain}.png` (`1200×675` `High`, `0` shader errors, `10-biome ground micro-detail atlas` loaded): grounded building contact-AO cradles in London and Vezins/Normandy farms, cobble/flagstone residential & industrial town courtyards (`slices 8–9`), Sentinel-2 modern white-roof suppression inside cities with runway aprons guarded, road/rail verge shoulders (`slice 7`), and distinct rotated per-parcel agricultural furrows across Normandy.
- Near-4K London `High` sideways `tools/pacing_bench.sh` (`spit-side-london-clear`, `3608×2030`, `2145` frames, VSync off): **`gpu50 = 6.69 ms` (`<= 8.0 ms`), `p50/p95/p99/max = 6.99/7.41/7.88/8.89 ms` (`p99 <= 9.5 ms`), `fps = 143.0`, `spike = 0.42 ms`, `>1.5x = 0.0%`, `gc0/1/2 = 1/0/0`** (`+0.02 ms` over Milestone A `6.67 ms`).

## Risks and Decisions

- `StructureStreamer` workers run off-thread: `GroundSurfaceMaskRasterizer` must remain pure static/pooled (`ArrayPool<byte>.Shared`), returning an exact mipmapped byte buffer that the main thread wraps briefly in `Image.CreateFromData` and disposes immediately after `Texture2DArray.UpdateLayer` so LOH churn stays zero.
- Neighboring Voronoi agricultural parcels near `10,240 m` wrap boundaries use exact periodic modulo offsets `(mod(ix + 64.0, 64.0))` in `terrain_common.gdshaderinc` so origin rebases every `16 km` produce zero discontinuity.

## Remaining Work

- None (Milestone B2 complete; optional `2–4 m/px` airfield ortho packs remain separate/deferred).

## Changelog

- 2026-12-15 — init — Created Spec 0045 on `feature/0045-ground-photorealism-b2` to deliver Milestone B2 of [ADR-0025](../adr/0025-ground-photorealism-pipeline.md).
- 2026-12-15 — done — Implemented `GroundSurfaceMaskRasterizer`, `TerrainGroundMaskCache` + `StructureStreamer`/`TerrainWorld` hooks, urban slices 8–9 (`gen_urban_ground_textures.py`), shader urban splatting/ghost suppression/contact-AO/road verges/rotated `10,240 m` Voronoi arable furrows (`terrain_common.gdshaderinc`), visual capture review, and near-4K London `High` benchmark (`gpu50=6.69 ms`, `143.0 fps`).
