# 0031 — London High-Preset GPU Throughput & Zero Scene-Graph Hitches

**Status:** active
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0030-megacity-frame-pacing.md`](0030-megacity-frame-pacing.md), [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [`0017-vegetation-forests.md`](0017-vegetation-forests.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0011](../adr/0011-world-structures.md).

## Goal

Eliminate the remaining `30–36 ms` engine/scene-graph freezes observed across `High`, `Medium`, and `Low` presets over London (`t=13.1s` 48-chunk eviction + `t=22.4s` 4 km floating-origin rebase + `22.9 ms` `ForestStreamer` commit spike + `18–25.6 ms` Gen 1 GC pauses) and close the `2.3×` GPU gap between `High` and `Medium` (`5.88 ms / 14.52 ms` vs `3.87 ms / 6.24 ms`) without reducing visual building density at `High`.

## Current state

Measured live Vulkan London Sideways (`90°`, `1600×900`, VSync off, P-47D-25, `500 m` MSL, 25 s runs on `main @ 3c1e109e`):

- **`High` (`SdfgiEnabled=true`, `4096²` shadow `8 km`):** `frame p50/p95/p99 = 6.163 / 7.245 / 8.039 ms`, `render-gpu p50/p95/max = 5.882 / 6.825 / 14.520 ms`, `draws = 1,611–1,711`, `prims = 11.5–12.49M`, `3,618` frames; freezes at `t=13.1s` (`30.81 ms`), `t=22.4s` (`36.31 ms`), plus `london_fwd` `forest max = 22.91 ms` and Gen 1 `gc = 18.1–25.6 ms`.
- **`Medium` (`SdfgiEnabled=false`, `2048²` shadow `6.5 km`):** `frame p50/p95/p99 = 3.963 / 4.394 / 5.674 ms`, `render-gpu p50/p95/max = 3.866 / 4.068 / 6.237 ms`, `draws = 1,558`, `prims = 11.53M`, `5,653` frames; same freezes at `t=13.1s` (`35.83 ms`) and `t=22.4s` (`35.36 ms`).
- **`Low` (`StructureDetailScale=0.55`, shadows off):** `frame p50/p95/p99 = 3.059 / 3.607 / 4.036 ms`, `render-gpu p50/p95/max = 2.973 / 3.195 / 3.524 ms`, `draws = 1,185`, `prims = 8.78M`, `7,701` frames; same freezes at `t=13.1s` (`36.63 ms`) and `t=22.4s` (`36.17 ms`).

## Requirements and constraints

- **Engine-free determinism:** `GraphicsQualityModel` remains deterministic and engine-free; `precision-test`, `CloudShadowTests`, `ForestCanopyTests`, and `--globe-terrain-check` must pass.
- **Bit-identical destruction:** Splitting `8 km` L2 blocks into `2×2` quadrants and raising `MaxVerticesPerSurface` to `96,000` must preserve `--destruction-test` (`hash=8B347858E8E216FF`).
- **Full `11/11` gates:** `./tools/run_gates.sh --jobs 2` and `python3 tools/check_licenses.py` must pass.

## Plan

1. [x] **Step 0 — Baseline & spec:** Capture pre-change London screenshot and open spec `0031`.
2. [ ] **Step 1 — Engine freezes, `GIMode.Disabled`, `High` SDFGI/Shadows & Forest budget (`feature/0031-engine-hitches-and-gi`):**
   - Stagger `TerrainWorld` chunk removals (`<= 4` per frame + node pooling), set `GIMode = Disabled` on all terrain/sea nodes, and cast chunk shadows only on mountain terrain (`hasRockPotential && lod <= 1`).
   - Set `GIMode = Disabled` on `FarTerrainLod` and `WaterwayStreamer` nodes.
   - Raise `RenderOrigin.CellSizeMeters` (`4,000 -> 16,000 m`) to cut scene-wide globe rebases by `4×`.
   - Disable `SDFGI` on `High` (`HighProfile.SdfgiEnabled = false`, keeping `SSAO`, `MSAA 2x`, `VolumetricFog`) and tighten `DirectionalShadowMaxDistance` (`Low 2500`, `Medium 4000`, `High 5000`, `Ultra 9000`) cleanly with updated unit test expectations.
   - Budget all `ForestStreamer` main-thread work (`forest max < 4 ms`).
3. [ ] **Step 2 — `StructureStreamer` `GIMode`, tight shadows, `96k` surfaces, `2×2` L2 quadrants & scratch pooling (`feature/0031-structures-draws-and-gc`):**
   - Set `GIMode = Disabled` on all structure `MultiMeshInstance3D` and `MeshInstance3D` nodes.
   - Tighten `ShadowRadius` (`1,700 -> 1,000 m`) and raise `MaxVerticesPerSurface` (`48,000 -> 96,000`).
   - Partition `8 km` L2 `Blocks` & block `Network` triangles into `2×2` spatial quadrants keeping local coordinates (preserving `block_damage_mask` UVs) with tight per-quadrant `VisibilityRangeBegin`.
   - Pool large `Job` vertex/UV/color scratch lists cleanly in a bounded bag to curb Gen 1 GC pauses.
4. [ ] **Step 3 — Integration, visual parity, release gates & London re-measurement:**
   - Verify London before/after visual parity, run `./tools/run_gates.sh --jobs 2` (`11/11`), `--globe-terrain-check`, `--precision-test`, re-benchmark London `High` Forward/Sideways, close spec `0031`, push, and sync.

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

- Complete Steps 1–3 and record before/after London numbers.

## Changelog

- 2026-12-12 — `feature/0031-spec` — Opened spec `0031` with London High/Medium/Low baseline and two-lane plan.
