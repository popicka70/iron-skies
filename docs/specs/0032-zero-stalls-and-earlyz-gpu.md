# 0032 — Zero Periodic Stalls, Early-Z Opaque Shaders & Zero-GC Frame Pacing

**Status:** done
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0031-london-high-fps-and-zero-hitches.md`](0031-london-high-fps-and-zero-hitches.md), [`0030-megacity-frame-pacing.md`](0030-megacity-frame-pacing.md), [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0006](../adr/0006-floating-origin.md).

## Goal

Eliminate the periodic `34–37 ms` in-flight stalls (`StructureObstacleField.Prewarm` synchronous 2 km cell decodes in `Main._PhysicsProcess`), `GeodeticImagery` RGB8 conversion / single-frame `125 MiB` atlas upload stalls, synchronous 30 m tile main-thread reads, chunk/road GC churn, and `8–9 ms` `PartitionQuadrants` commit spikes over dense cities (London `High`), while restoring hardware Early-Z and `cull_back` CW winding on intact structures and flat roads/railways.

## Current state (Verified on `2b0474b0`)

Both lanes complete and merged to `main` (`2b0474b0`), passing all `11/11` gates, `--precision-test`, `--globe --globe-terrain-check`, and London visual parity:

- **Visual parity (`london_before_0032.png` vs `london_after_0032.png`, `1600×900`, `High`):** Sky `0.00002 / 255`, zero missing or back-face-culled walls, roofs, courtyards, roads, or railways (cropped inspection confirms pixel-exact silhouette/shading match; overall `3.11 / 255` comes purely from `1 px` camera advance over 2 s wall-clock `--screenshot-delay`).
- **Live Vulkan London Before (`cd3b621c`) vs After (`2b0474b0`) (`capital-london`, `p47d-25`, `500 m` MSL, `High`, `1600×900`, VSync off):**

| Scenario | Metric | Before (`cd3b621c`) | After (`2b0474b0`) |
| --- | --- | --- | --- |
| **25 s Chase Forward (`0°`)** | In-flight `> 16.7 ms` stalls (`t > 1s`) | `2` (`34.90 ms`, `34.23 ms`) | **`0`** (`4,135` frames) |
| **25 s Chase Forward (`0°`)** | `structures` main-thread max (`structCommitWorstMs`) | `8.994 ms` | **`2.366 ms`** (`3.8×` faster) |
| **25 s Chase Forward (`0°`)** | `forestBuildWorstMs` | `16.23 ms` | **`2.07 ms`** (`7.8×` faster) |
| **25 s Chase Forward (`0°`)** | `process p99/max` | `19.940 / 19.940 ms` | **`15.189 / 15.189 ms`** |
| **25 s Chase Forward (`0°`)** | `render-gpu` p50/p95/p99/max | `5.692 / 5.881 / 5.906 / 6.033 ms` | **`5.684 / 5.851 / 5.874 / 5.898 ms`** |
| **25 s Chase Forward (`0°`)** | `gcMax` (`gc0/gc1/gc2`) | `21.8 ms` (`5/3/0`) | **`13.7 ms` (`3/1/0`)** |
| **25 s Cockpit Sideways (`90°`)** | `frame` (`p50/p95/p99`) | — | **`5.255 / 6.336 / 6.458 ms`** (`4,586` frames) |
| **25 s Cockpit Sideways (`90°`)** | `render-gpu` p50/p95/p99/max | — | **`5.223 / 5.852 / 5.876 / 5.915 ms`** |
| **25 s Cockpit Sideways (`90°`)** | In-flight `> 16.7 ms` stalls (`t > 1s`) | — | **`0`**, `draws=824–1,142` |
| **60 s Cockpit Sideways (`90°`)** | Periodic `34–37 ms` obstacle stalls | ~`4–6` expected per `2 km` boundary | **`0`** (`10,331` frames; only 2 Gen 1 GC events `20.36 / 26.82 ms`) |

## Requirements and constraints

- **Determinism:** `StructureObstacleField` synchronous `Cell(key)` fallback and `Prewarm()` remain deterministic; terrain heights match bit-identically across all tests.
- **Bit-identical destruction:** `--destruction-test` (`hash=8B347858E8E216FF`) preserved; damaged blocks stay on `DamagedMaterial`.
- **Visual parity:** London buildings, roofs, walls, railways, and landmarks intact with zero back-face culling artifacts.
- **Full `11/11` gates:** `./tools/run_gates.sh --jobs 2` (`11/11`), `--precision-test`, `--globe --globe-terrain-check`, and `python3 tools/check_licenses.py` all PASS.

## Plan

1. [x] **Step 0 — Probe, baseline & spec (`1ceddcd7`, merged `458d0dd9`):** Pinpointed `StructureObstacleField.Prewarm` (`69.7–95.6 ms`) in `Main._PhysicsProcess` as the exact cause of all periodic 2 km London stalls, captured `/tmp/london_before_0032.png` and 25 s `cd3b621c` baselines, and opened spec `0032`.
2. [x] **Step 1a (`feature/0032-terrain-obstacles-imagery-hitches`, `e301cdcb`, merged `8110647c`) — Async obstacle prewarm, `GeodeticImagery` `Rgba8`/staged upload, `TerrainWorld` GC pooling & 30 m prefetch:**
   - Implemented `IDisposable`, `BuildCell`, `QueuePrewarm` (`"ObstaclePrewarm"` background thread), and O(1) `DrainPrewarmed()` on `StructureObstacleField` + `FrameProjectedObstacleField` forwarding; prewarmed spawn cells in `Main.PrewarmObstaclesAtSpawn()` and switched `_PhysicsProcess` to `DrainPrewarmed()` + `QueuePrewarm()`. Added `StructureObstacleTests` verification.
   - Built `GeodeticImagery` detail atlas in `Image.Format.Rgba8` on background workers and staged async `Update()` uploads (`<= 1` texture/frame with atomic shader params and budget gating).
   - Added reusable `ChunkBuildScratch` + bounded exact-sized `ChunkBufferSet` pooling in `TerrainWorld.cs` and capped `FarTerrainLod` `Parallel.For` concurrency (`Environment.ProcessorCount / 2`).
   - Added async 30 m detail tile prefetching (`TiledDetailTerrain.PrefetchGlobeInset` + `GeodeticTerrain.QueueInset30Prefetch`) preserving synchronous deterministic fallback.
3. [x] **Step 1b (`feature/0032-structures-earlyz-cull-and-quads`, `0ec29055`, merged `2b0474b0`) — Direct L2 quadrant emission, budgeted road split, Early-Z opaque shaders, `cull_back` CW winding & linear palettes:**
   - Emitted `Kind.Block` prisms directly into 4 quadrant `NetMesh`es in `AddBakedMesh`; chunked `Kind.Block` `job.Roads` partitioning in `8,192`-triangle budgeted steps (`AdvanceJob`); pooled `[ThreadStatic]` scratch collections in `StructureNetwork`.
   - Added opaque no-discard shader wrappers (`structure_cull_back_opaque`, `structure_opaque`, `network_cull_back`, `network_cull_back_opaque`, `network_opaque`) with prewarming and conservative `StructureStreamingMath.IsStrictlyOpaque` material swapping (skipping damaged/masked instances).
   - Canonicalized Godot CW front-face winding in `AddBakedMesh` (outer & hole rings via signed 2D area + `+Y` roof normals) and `StructureNetwork` flat roads/rails/embankments, and pre-linearized `wall_colors`/`roof_colors` on CPU. Added `StructureStreamingMathTests`.
4. [x] **Step 2 — Integration, visual parity, `11/11` gates (`2,629/2,629` unit tests, `633` Python tests, `--destruction-test` `hash=8B347858E8E216FF`, `--precision-test` `0.1007 mm`, `--globe --globe-terrain-check`), London 25 s / 60 s re-benchmarks & closeout.**

## Acceptance and verification

```bash
./tools/run_gates.sh --jobs 2          # PASS 11/11 (build, unittest 2629, python 633, licenses, takeoffs, mission, formation, strike, gunner, destruction hash=8B347858E8E216FF, net)
godot --headless --path game scenes/Main.tscn -- --precision-test             # PASS (Worst 0.1007 mm)
godot --headless --path game scenes/Main.tscn -- --globe --globe-terrain-check # PASS (50184/50184, 0 unmatched water)
```

## Remaining work

- None in spec `0032`; future optimization candidates if chasing `< 4 ms` GPU on `High` at `1600×900` or eliminating the remaining ~30–40 s `18 ms` Gen 1 GC pause:
  1. Pool `ForestStreamer` 16 km tile decode buffers (`61 MB` burst at `t=40.9s` triggered a single `18.3 ms` Gen 1 GC pause in 60 s).
  2. Reduce fragment shader ALU / overdraw in Forward+ main pass (`structure_common.gdshaderinc` / `cloud_shadow_map.gdshaderinc` / distance culling tuning) where `render-gpu` p50 sits at `5.22–5.68 ms` across `1,100+` draws / `9–12M` triangles.

## Changelog

- 2026-12-12 — `feature/0032-spec` (`1ceddcd7`, merged `458d0dd9`) — Opened spec `0032` after pinpointing `StructureObstacleField.Prewarm` (`69.7–95.6 ms`) in `_PhysicsProcess` as the root cause of all periodic 2 km London stalls and capturing `cd3b621c` baselines.
- 2026-12-12 — `feature/0032-terrain-obstacles-imagery-hitches` (`e301cdcb`, merged `8110647c`), `feature/0032-structures-earlyz-cull-and-quads` (`0ec29055`, merged `2b0474b0`) — Eliminated periodic `34–37 ms` 2 km stalls (`0` in-flight stalls in 25 s Chase & Cockpit Sideways), cut `structures` commit max `8.99 → 2.37 ms`, `forest` worst `16.23 → 2.07 ms`, `gcMax` `22.4 → 13.7–15.6 ms`, and verified `11/11` gates + London parity.
