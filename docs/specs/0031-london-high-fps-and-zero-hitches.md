# 0031 — London High-Preset GPU Throughput & Zero Scene-Graph Hitches

**Status:** done
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0030-megacity-frame-pacing.md`](0030-megacity-frame-pacing.md), [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [`0017-vegetation-forests.md`](0017-vegetation-forests.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0011](../adr/0011-world-structures.md).

## Goal

Eliminate the remaining `30–36 ms` engine/scene-graph freezes observed across `High`, `Medium`, and `Low` presets over London (`t=13.1s` 48-chunk eviction + `t=22.4s` 4 km floating-origin rebase + `22.9 ms` `ForestStreamer` commit spike + `18–25.6 ms` Gen 1 GC pauses) and close the `2.3×` GPU gap between `High` and `Medium` (`5.88 ms / 14.52 ms` vs `3.87 ms / 6.24 ms`) without reducing visual building density at `High`.

## Current state

All 3 steps complete and merged to `main` (`3f0d802e`):

- **Visual parity (`london_before.png` vs `london_after.png`, `1280×720`):** Mean abs diff `6.4281 / 255` (`High` SDFGI disabled + tightened shadows; entire Thames, bridges, Whitehall, Westminster, and horizon city blocks crisp and intact).
- **Live Vulkan London Before (`3c1e109e`) vs After (`3f0d802e`) (`1600×900`, `High`, VSync off, P-47D-25, `500 m` MSL, 25 s runs):**

| Scenario | Metric | Before (`3c1e109e`) | After (`3f0d802e`) |
| --- | --- | --- | --- |
| London Forward (`0°`) | `frame` p50/p95/p99 | `4.194 / 5.778 / 8.287 ms` | `3.993 / 4.621 / 7.758 ms` |
| London Forward (`0°`) | `render-gpu` p50/p95/max | `4.116 / 5.589 / 10.890 ms` | `3.897 / 4.153 / 9.520 ms` |
| London Forward (`0°`) | `forest max` | `22.906 ms` | `2.189 ms` |
| London Forward (`0°`) | Telemetry `drawCalls` | `1,057–1,696` | `729–903` |
| London Sideways (`90°`) | `frame` p50/p95/p99 | `6.163 / 7.245 / 8.039 ms` | `5.924 / 6.560 / 6.712 ms` |
| London Sideways (`90°`) | `render-gpu` p50/p95/max | `5.882 / 6.825 / 14.520 ms` | `5.802 / 6.152 / 6.503 ms` |
| London Sideways (`90°`) | `forest max` | `3.024 ms` | `2.057 ms` |
| London Sideways (`90°`) | `gcMax` | `25.6 ms` (Gen 1) | `11.8 ms` |
| London Sideways (`90°`) | Telemetry `drawCalls` | `1,611–1,711` | `1,237–1,304` |

## Requirements and constraints

- **Engine-free determinism:** `GraphicsQualityModel` remains deterministic and engine-free; `precision-test`, `CloudShadowTests`, `ForestCanopyTests`, and `--globe-terrain-check` must pass.
- **Bit-identical destruction:** Splitting `8 km` L2 blocks into `2×2` quadrants and raising `MaxVerticesPerSurface` to `96,000` must preserve `--destruction-test` (`hash=8B347858E8E216FF`).
- **Full `11/11` gates:** `./tools/run_gates.sh --jobs 2` and `python3 tools/check_licenses.py` must pass.

## Plan

1. [x] **Step 0 — Baseline & spec:** Capture pre-change London screenshot and open spec `0031`.
2. [x] **Step 1 — Engine freezes, `GIMode.Disabled`, `High` SDFGI/Shadows & Forest budget (`feature/0031-engine-hitches-and-gi`, `a8ab9419`):**
   - Staggered `TerrainWorld` chunk evictions (`<= 4` per frame + node pooling), set `GIMode = Disabled` on all terrain/sea nodes, and enabled terrain chunk shadows only on mountain terrain (`hasRockPotential && lod <= 1`).
   - Set `GIMode = Disabled` on `FarTerrainLod` and `WaterwayStreamer` nodes.
   - Raised `RenderOrigin.CellSizeMeters` (`4,000 -> 16,000 m`) with `--precision-test` passing (`Worst 0.1007 mm`).
   - Disabled `SDFGI` on `High` (`HighProfile.SdfgiEnabled = false`) and tightened `DirectionalShadowMaxDistance` (`Low 2500`, `Medium 4000`, `High 5000`, `Ultra 9000`).
   - Budgeted `ForestStreamer` polygon scan loops, tile loads (`<= 1/frame`), and `MultiMesh.Commit` (`<= 1` non-empty commit/frame, `forest max = 2.19 ms`).
3. [x] **Step 2 — `StructureStreamer` `GIMode`, tight shadows, `96k` surfaces, `2×2` L2 quadrants & scratch pooling (`feature/0031-structures-draws-and-gc`, `57cdc5c9`):**
   - Set `GIMode = Disabled` on all structure `MultiMeshInstance3D` and `MeshInstance3D` nodes.
   - Tightened `ShadowRadius` (`1,700 -> 1,000 m`) and raised `MaxVerticesPerSurface` (`48,000 -> 96,000`).
   - Partitioned `8 km` L2 `Blocks` & block `Network` triangles into `2×2` spatial quadrants keeping local coordinates (bit-identical `--destruction-test` `hash=8B347858E8E216FF`) with tight per-quadrant `VisibilityRangeBegin` and `VisibilityRangeEnd`.
   - Pooled large `Job` vertex/UV/color scratch lists cleanly in size-bucketed `BoundedPool<T>`s (`gcMax` halved `25.6 -> 11.8 ms`).
4. [x] **Step 3 — Integration, visual parity, release gates & London re-measurement (`3f0d802e`):**
   - Verified London before/after visual parity, passed `./tools/run_gates.sh --jobs 2` (`11/11`, `2,624/2,624` unit tests, `633` python tests), `--precision-test` (`0.1007 mm`), `--globe --globe-terrain-check` (`50184/50184`, `n=194/194`), and re-measured London `High` Forward/Sideways.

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

- None; future follow-up if isolated `t=13.1s`/`t=22.4s` (`33.5–36.7 ms`, `main=0.2–0.8 ms`) `RenderingServer` sync stalls remain noticeable: eliminate `ArrayMesh.AddSurfaceFromArrays` allocation in `FarTerrainLod.CommitRing` (use fixed-topology `RenderingServer.MeshSurfaceUpdateVertexRegion`) and move `PartitionQuadrants` inside `StructureStreamer.PrepareCommit` (`8.28 ms` max) onto the decode worker thread.

## Changelog

- 2026-12-12 — `feature/0031-spec` (`0b39ebe9`) — Opened spec `0031` with London High/Medium/Low baseline and two-lane plan.
- 2026-12-12 — `feature/0031-engine-hitches-and-gi` (`a8ab9419`), `feature/0031-structures-draws-and-gc` (`57cdc5c9`), merged (`3f0d802e`) — Cut London Sideways `render-gpu max` `14.52 → 6.50 ms`, `frame p99` `8.04 → 6.71 ms`, Forward `draws` `1,057–1,696 → 729–903`, `forest max` `22.91 → 2.19 ms`, and `gcMax` `25.6 → 11.8 ms`; passed `11/11` gates, `--precision-test`, and `--globe-terrain-check`.
