# 0032 — Zero Periodic Stalls, Sub-4 ms London GPU & Early-Z / Zero-GC Frame Pacing

**Status:** active
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0031-london-high-fps-and-zero-hitches.md`](0031-london-high-fps-and-zero-hitches.md), [`0030-megacity-frame-pacing.md`](0030-megacity-frame-pacing.md), [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0006](../adr/0006-floating-origin.md).

## Goal

Eliminate the remaining periodic `34–37 ms` in-flight stalls, `33–36 ms` `GeodeticImagery` RGB8 conversion / 125 MiB atlas upload stalls, `16.8 ms` synchronous 30 m tile main-thread stalls, `11–22 ms` Gen 1 GC pauses, and `8–9 ms` `PartitionQuadrants` commit spikes over dense cities (London `High`), while restoring hardware Early-Z and back-face culling on intact structures and flat roads/railways so London renders below `4 ms` GPU with flat frame pacing.

## Current state (Baseline `cd3b621c`)

14-second sub-millisecond instrumentation (`capital-london`, `p47d-25`, `High`, `1600×900`, VSync off) and 25 s Forward/Sideways baselines established:

- **Periodic `34.9–37.1 ms` stalls (`t=9.9s`, `t=11.6s`) caused by synchronous `StructureObstacleField.Prewarm` inside `Main._PhysicsProcess`:**
  - Every tick calls `obstacleField.Prewarm(east, north, 1000.0)`; crossing any `2 km` cell boundary triggers synchronous `.bin` read, decode, 4-corner `_ground.HeightAt` sampling across thousands of London buildings, and `ObstacleIndex` construction on the main thread (`t=0.00s`: `obs=160.70 ms`; `t=9.83s`: `obs=69.68 ms` → next frame `delta=35.94 ms`, `physCalls=8`; `t=11.58s`: `obs=95.62 ms` → next frame `delta=33.60 ms`, `physCalls=8`).
- **25 s London Chase Baseline (`cd3b621c`, `capital-london`, `p47d-25`, `500 m` MSL, `High`, `1600×900`, VSync off):**
  - Forward (`0°`): `frame` `5.798 / 6.315 / 6.433 ms` (`4,092` samples), `render-gpu` `5.692 / 5.881 / 5.906 / 6.033 ms`, `structures max=8.994 ms`, `draws=1,162–1,288`, `prims=9.44–11.68M`, `gcMax=21.8 ms`, `2` periodic `34.2–35.0 ms` in-flight stalls (`t=9.9s`, `t=11.6s`).
  - Sideways (`--look-yaw 90`): `frame` `5.803 / 6.309 / 6.423 ms` (`4,092` samples), `render-gpu` `5.695 / 5.880 / 5.907 / 6.044 ms`, `structures max=7.972 ms`, `draws=1,162–1,288`, `prims=9.44–11.68M`, `gcMax=22.4 ms`, `2` periodic `36.7–37.1 ms` in-flight stalls (`t=9.9s`, `t=11.6s`).
- **Secondary stalls & GPU costs from 335 s diagnostic trace:**
  - `GeodeticImagery`: `LoadDetail` creates `3600×3600` detail atlas as `Image.Format.Rgb8` (forcing main-thread CPU `RGB8→RGBA8` conversion on `_detailTexture.Update`, `33.5–36.2 ms`) and `Apply` uploads `125.9 MiB` in 1 frame.
  - `TiledDetailTerrain.SampleGlobeInset`: synchronous 30 m tile decompression on cache miss (`16.82 ms`).
  - `TerrainWorld.BuildGlobeGridData`: `8–11 MB` temporary arrays/lists per `2,000 m` shift (`11.7–22.4 ms` Gen 1 GC pauses).
  - `StructureStreamer.PartitionQuadrants` + `StructureNetwork`: `8.0–9.0 ms` main-thread commit spike and per-line heap allocations.
  - Shaders: unconditional `discard` disables Early-Z across all opaque-band structures/roads; `BakedMaterial` and `_networkMaterial` run `cull_disabled`; palette uniforms run per-pixel `pow(..., 2.2)`.

## Requirements and constraints

- **Determinism:** `StructureObstacleField` synchronous `Cell(key)` fallback and `Prewarm()` remain deterministic; terrain heights match bit-identically across all tests.
- **Bit-identical destruction:** `--destruction-test` (`hash=8B347858E8E216FF`) must remain unchanged; damaged blocks stay on `DamagedMaterial`.
- **Visual parity:** London screenshot parity `< 1.0 / 255` mean abs diff with zero back-face-culled walls, roofs, or roads.
- **Full `11/11` gates:** `./tools/run_gates.sh --jobs 2`, `--precision-test`, `--globe --globe-terrain-check`, and `python3 tools/check_licenses.py` must pass.

## Plan

1. [x] **Step 0 — Probe, baseline & spec:** Pinpoint `StructureObstacleField.Prewarm` (`69.7–95.6 ms`) as the periodic 2 km `_PhysicsProcess` stall cause, capture `/tmp/london_before_0032.png` and 25 s `cd3b621c` baselines, and open spec `0032`.
2. [ ] **Step 1a (`feature/0032-terrain-obstacles-imagery-hitches`) — Async obstacle prewarm, `GeodeticImagery` Rgba8/staged upload, `TerrainWorld` GC pooling & 30 m prefetch:**
   - Move `StructureObstacleField` prewarming onto a background thread (`QueuePrewarm` / `DrainPrewarmed`), prewarm spawn radius during startup, and keep synchronous `Cell` fallback + unit test coverage.
   - Build `GeodeticImagery` detail atlas as `Image.Format.Rgba8` on worker and stagger texture uploads (`<= 1`/frame).
   - Pool `TerrainWorld` chunk build scratch and output arrays (`BuiltChunkData` pool) and cap `FarTerrainLod` `Parallel.For` concurrency.
   - Prefetch surrounding 30 m detail tiles asynchronously on focus updates while keeping synchronous fallback.
3. [ ] **Step 1b (`feature/0032-structures-earlyz-cull-and-quads`) — Quadrant direct-emission / budgeted road split, opaque Early-Z shaders, `cull_back` canonical winding & linear palettes:**
   - Emit L2 `Kind.Block` prisms directly into 4 quadrant `NetMesh`es inside `AddBakedMesh`; budget `Kind.Block` road quadrant splitting (`8,192` tris/step); pool `[ThreadStatic]` scratch buffers in `StructureNetwork`.
   - Add opaque no-discard wrappers (`structure_cull_back_opaque`, `structure_opaque`, `network_cull_back`, `network_cull_back_opaque`, `network_opaque`), prewarm materials, and conservatively swap opaque materials via `StructureStreamingMath.IsStrictlyOpaque`.
   - Canonicalize Godot CW front-face winding in `AddBakedMesh` and `StructureNetwork` flat roads/rails/embankments for `cull_back`, pre-linearize palette uniforms on CPU, and verify with winding/opacity unit tests.
4. [ ] **Step 2 — Integration, visual parity, `11/11` gates, London 25 s / 60 s re-benchmarks & closeout.**

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
godot --headless --path game scenes/Main.tscn -- --precision-test
godot --headless --path game scenes/Main.tscn -- --globe --globe-terrain-check
./tools/run_gates.sh --jobs 2
```

## Remaining work

- Execute Steps 1a, 1b, and 2.

## Changelog

- 2026-12-12 — `feature/0032-spec` — Opened spec `0032` after pinpointing `StructureObstacleField.Prewarm` (`69.7–95.6 ms`) in `_PhysicsProcess` as the root cause of all periodic 2 km London stalls and capturing `cd3b621c` baselines.
