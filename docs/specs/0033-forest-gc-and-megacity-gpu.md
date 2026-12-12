# 0033 — ForestStreamer GC Burst Elimination & London Forward+ GPU Throughput

**Status:** done
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0032-zero-stalls-and-earlyz-gpu.md`](0032-zero-stalls-and-earlyz-gpu.md), [`0031-london-high-fps-and-zero-hitches.md`](0031-london-high-fps-and-zero-hitches.md), [`0017-vegetation-forests.md`](0017-vegetation-forests.md), [ADR-0011](../adr/0011-world-structures.md).

## Goal

Eliminate the `~61 MB` `ForestStreamer` decode/canopy allocation burst responsible for `18.3–26.8 ms` Gen 1 GC pauses during 60 s London traversal, and cut Forward+ fragment/shadow GPU cost over dense megacities (`High`, `1600×900`) below Spec `0032`'s `5.22–5.68 ms` baseline without any visual regression or loss of determinism.

## Current state (Verified on `feature/0033-forest-gc-and-gpu`)

Both optimization passes are complete and verified (`2,632/2,632` unit tests, `IronSkies.Game` build clean, `check_licenses.py` PASS, `--destruction-test` `hash=8B347858E8E216FF`, `--precision-test` `0.1007 mm`, `--forests-test` `0` hitches, and visual parity verified between `/tmp/london_before_0033.png` and `/tmp/london_after_laneA.png`):

- **Live Vulkan London Before (Spec `0032` `2b0474b0`) vs After (`feature/0033-forest-gc-and-gpu`) (`capital-london`, `p47d-25`, `500 m` MSL, `High`, `1600×900`, VSync off):**

| Scenario | Metric | Before (`2b0474b0`) | After (`0033`) |
| --- | --- | --- | --- |
| **25 s Chase Forward (`0°`)** | `render-gpu` p50/p95/p99/max | `5.684 / 5.851 / 5.874 / 5.898 ms` | **`3.502 / 4.921 / 5.077 / 7.197 ms`** (`-38.4%` p50) |
| **25 s Chase Forward (`0°`)** | `frame` p50/p95/p99 (`samples`) | `~6.0 ms` (`4,135`) | **`3.638 / 5.998 / 12.253 ms`** (`5,959`) |
| **25 s Chase Forward (`0°`)** | `gcMax` (`gc0/gc1/gc2`) / stalls | `13.7 ms` (`3/1/0`) / `0` | **`13.30 ms` (`3/2/0`) / `0`** (`steady alloc 0.27–0.30 MB/s`) |
| **25 s Chase Forward (`0°`)** | `--benchmark` (`22 s` + `2 s` warmup) | — | **`p50 3.56 / p95 3.92 / p99 4.14 / max 8.25 ms` (`280.6 FPS`, `4,096` frames)** |
| **25 s Chase Sideways (`90°`)** | `render-gpu` p50/p95/p99/max | `5.223 / 5.852 / 5.876 / 5.915 ms` | **`3.044 / 3.661 / 4.674 / 6.848 ms`** (`-41.7%` p50) |
| **25 s Chase Sideways (`90°`)** | `frame` p50/p95/p99 (`samples`) | `5.255 / 6.336 / 6.458 ms` (`4,586`) | **`3.310 / 4.681 / 6.633 ms`** (`7,002`) |
| **25 s Chase Sideways (`90°`)** | `draws` / `gcMax` / stalls | `824–1,142` / — / `0` | **`625–1,091` / `13.80 ms` (`3/2/0`) / `0`** |
| **25 s Cockpit Sideways (`90°`)** | `render-gpu` p50/p95/p99/max | — | **`1.250 / 1.375 / 1.439 / 1.798 ms`** (`13,534` frames) |
| **25 s Cockpit Sideways (`90°`)** | `frame` p50/p95/p99 / `draws` | — | **`1.455 / 3.501 / 4.642 ms`** / `167–600` |
| **60 s Cockpit Sideways (`90°`)** | `render-gpu` p50/p95/p99/max | — | **`1.128 / 1.284 / 1.339 / 1.809 ms`** (`38,983` frames) |
| **60 s Cockpit Sideways (`90°`)** | Forest `~61 MB` burst / stalls | `~61 MB` burst (`2` Gen1 `20.36/26.82 ms`) / `0` | **`0` forest bursts** (`t=40s` `9.0 MB`; `0` stalls) |

## Requirements and constraints

- **Bit-identical forest placement & canopy:** Flattening `ForestPolygon` and pooling buffers must produce 100% bit-identical polygon placement, species selection, and `RasterizeCanopy` RG8 output; `--forests-test` must pass.
- **Bit-identical destruction:** `--destruction-test` must remain deterministic with `hash=8B347858E8E216FF`; damaged blocks keep `DamagedMaterial`.
- **Precision & terrain:** `--precision-test` must stay green (`Worst 0.1007 mm`).
- **Visual parity:** `/tmp/london_before_0033.png` vs `/tmp/london_after_laneA.png` (`1600×900`, `High`) verified with zero missing/broken geometry or shadow regression.
- **No regressions:** `dotnet test`, `dotnet build game/IronSkies.Game.csproj`, `godot --headless --path game --import` all green.

## Plan

1. [x] **Open Spec `0033` & register in `docs/specs/README.md`** with Spec `0032` baseline metrics (plus armoured windscreen refraction second-pass backlog entry in `docs/ROADMAP.md`).
2. [x] **Eliminate `ForestStreamer` `~61 MB` allocation burst & `StructureStreamer.ApplyFocus` scratch:**
   - Moved `ForestPolygon`, `ForestTile`, `ForestCanopyScratch`, and `ForestTileCodec` to pure-C# [`game/scripts/World/ForestTileData.cs`](../../game/scripts/World/ForestTileData.cs); flattened `ForestPolygon` to a value `struct` (`MinX/MinY/MaxX/MaxY`, `RingStart/RingCount`, `ulong WeightsPacked` with `WeightAt(s)`, `Leaf`, `IsSwamp`) backed by contiguous `int[] RingStarts` and `Vector2[] Points`.
   - Pooled `DecodeFromGzipStream` decompression buffers via `ArrayPool<byte>.Shared` (returned in `finally`) and added zero-copy `ReadOnlySpan<byte>` overload + `IsPolygonSwamp` on `ForestSwampRules.TryReadSwampExtension` preserving the existing public signature.
   - Moved compressed forest tile disk I/O off the main thread in `ForestStreamer.StartLoads` (`ProjectSettings.GlobalizePath` + `File.Exists` → `Task.Run(() => ForestTileCodec.DecodeFromFile(...))`, keeping `FileAccess.GetFileAsBytes` fallback for `.pck`/virtual paths).
   - Pooled `RasterizeCanopy`'s `~10 MB` LOH scratch (`Samples`, `Weights`, `Crossings`, `Output`) in `ForestCanopyScratch` and released cleanly in `ForestStreamer._ExitTree`.
   - Replaced per-call list allocations in `StructureStreamer.ApplyFocus` (`_wantedScratch`) and `UnloadOutside` (`_dropScratch`, `_staleRequestsScratch`).
   - Added 3 unit tests in `ForestCanopyTests.cs` verifying zero-copy `TryReadSwampExtension`, flat `ForestTile` decode/file parity/hole exclusion, and deterministic `ForestCanopyScratch` reuse/release.
3. [x] **Optimize Forward+ GPU throughput over London `High` (`1600×900`):**
   - Pre-computed linear `const vec3` colour constants in `game/assets/shaders/structure_common.gdshaderinc` (eliminating runtime `pow(..., 2.2)` on literals).
   - Created `game/assets/shaders/structure_block_opaque.gdshader` (`render_mode cull_back, diffuse_burley, specular_schlick_ggx;`, `#define STRUCTURE_NO_DITHER`, `#define STRUCTURE_MERGED_BLOCK_INTACT`) and `#ifndef STRUCTURE_MERGED_BLOCK_INTACT` guards in `structure_common.gdshaderinc`; wired `BlockMaterialOpaque` and `OpaqueMaterialKind.Block` into `StructureStreamer.cs` (including `PrewarmLandmarkPipelines`, `UpdateNightBlackout`, `SetVolumetricCloudShadowMap`, `SetLodDebug`, and `UpdateOpaqueMaterials`), preserving `DamagedMaterial` for `--destruction-test` (`hash=8B347858E8E216FF`).
   - Tightened `HighProfile.DirectionalShadowMaxDistance` (`5000.0 → 3500.0`, covering `StructureStreamer.ShadowRadius = 1000 m` and `LandmarkShadowRadius = 3000 m` with higher cascade texel density) and set `sun.DirectionalShadowBlendSplits = profile.Preset >= GraphicsQualityPreset.Ultra;` in `GraphicsQualityApplier.cs`. Evaluated `DirectionalShadowFilterQuality` `3 → 2` on 25 s Chase Forward (`3.502 → 3.497 ms` p50 — negligible `0.005 ms` difference, so kept `3` for shadow softness on `High`). Updated `GraphicsQualityModelTests.cs`.
4. [x] **Verify gates, visual parity, and London `High` 25 s / 60 s benchmarks; update Spec `0033` with measured before/after tables.**

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests/IronSkies.FlightModel.Tests.csproj   # 2,632/2,632 PASS
dotnet build game/IronSkies.Game.csproj                                           # 0 warnings, 0 errors
python3 tools/check_licenses.py                                                   # PASS
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --destruction-test               # PASS hash=8B347858E8E216FF
godot --headless --path game scenes/Main.tscn -- --precision-test                 # PASS Worst 0.1007 mm
godot --headless --path game scenes/Main.tscn -- --theatre europe-1944 --forests-test paths.json
```

## Risks and decisions

- **Shadow cascade distance on `High` (`5000 → 3500 m`):** Covers `StructureStreamer.ShadowRadius = 1000 m` and `LandmarkShadowRadius = 3000 m` while increasing texel density; `Medium` (`4000 m`) exceeds `High` (`3500 m`), and `GraphicsQualityModelTests` was updated to assert `High == 3500.0` and `Low < High < Ultra`.
- **`DirectionalShadowFilterQuality` on `High`:** Measured `3` (`3.502 ms` p50) vs `2` (`3.497 ms` p50); kept `3` because the `0.005 ms` median delta does not justify reducing `High` shadow filter quality.
- **Intact L2 merged-block specialization:** `structure_block_opaque.gdshader` applies only to intact `Blocks_Q*` meshes (`VisibilityGroup.BlockBuilding`, `OpaqueMaterialKind.Block`) strictly inside the opaque band and without an active damage mask; damaged blocks always switch to `DamagedMaterial` (`structure_cull_back.gdshader`).

## Remaining work

- None in Spec `0033`. Note: `--forests-test` over Normandy remains clean on `forestBuildWorstMs` (`2.1 ms` / `8.0 ms`) and `hitches` (`0`), while total run `gcPausePerMinMs` (`33.3 / 20.0 ms`) reflects initial post-spawn terrain/structure/canopy warmup allocations (`25.2 + 18.3 MB` in `t = 1..2 s`) outside `ForestStreamer` decode.

## Changelog

- 2026-12-12 — `feature/0033-forest-gc-and-gpu` — Opened spec `0033`, eliminated `ForestStreamer` GC burst (`ForestPolygon` value struct, `ArrayPool` decode, off-thread file I/O, pooled `ForestCanopyScratch`, `StructureStreamer` scratch lists), optimized London Forward+ GPU (`structure_block_opaque.gdshader`, pre-linearized shader constants, `3500 m` `High` shadow cascade, split-blending Ultra-only; `render-gpu p50` `5.684 → 3.502 ms` Forward, `5.223 → 3.044 ms` Chase Sideways, `280.6 FPS` benchmark), and verified all checks.
