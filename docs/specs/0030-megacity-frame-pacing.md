# 0030 — Megacity Frame Pacing (London Visibility, Culling, Roads & Double-Buffered Terrain/Water)

**Status:** done
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [`0009-world-structures-normandy.md`](0009-world-structures-normandy.md), [`0010-europe-structures.md`](0010-europe-structures.md), [`0014-water-and-rivers.md`](0014-water-and-rivers.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Eliminate remaining GPU load spikes, discarded-triangle overdraw, and synchronous render-queue stalls over dense European megacities such as London — without degrading high/ultra visual detail or cutting landmark view ranges — by tightening structure visibility bounds to match shader fade bands, enabling back-face culling on intact closed kit buildings, adaptively simplifying flat straight terrain-draped roads, double-buffering `FarTerrainLod` ring `ArrayMesh`es, and budgeting `WaterwayStreamer` commits.

## Current state

All 3 steps complete and merged to `main` (`05efb458`):

- **London visual parity:** Central London screenshot before vs after shows `0.0615 / 255` mean abs pixel diff (`pct_gt_20 = 0.041%`), zero missing roofs/walls, and intact horizon L2 blocks.
- **Live Vulkan Before vs After (`1600×900`, `High`, VSync off, P-47D-25, `500 m` MSL, 25 s runs with `--globe-profile --globe-profile-stages --perf-trace --telemetry`):**

| Scenario | Metric | Before (`c67a1b4d`) | After (`05efb458`) |
| --- | --- | --- | --- |
| London Forward (`0°`) | `frame` p50/p95/p99 | `4.742 / 6.816 / 10.090 ms` | `4.194 / 5.778 / 8.287 ms` |
| London Forward (`0°`) | `render-gpu` p50/p95/max | `4.615 / 6.395 / 11.707 ms` | `4.116 / 5.589 / 10.890 ms` |
| London Forward (`0°`) | `water max` | `5.557 ms` | `0.000 ms` |
| London Forward (`0°`) | `commit` (cell jobs) | `83.24 / 121.67 / 154.06 ms` | `35.45 / 68.80 / 115.67 ms` |
| London Sideways (`90°`) | `frame` p50/p95/p99 | `6.929 / 8.144 / 9.261 ms` | `6.163 / 7.245 / 8.039 ms` |
| London Sideways (`90°`) | `render-gpu` p50/p95/max | `6.749 / 7.819 / 15.581 ms` | `5.882 / 6.825 / 14.520 ms` |
| London Sideways (`90°`) | `water max` | `5.223 ms` | `0.000 ms` |
| London Sideways (`90°`) | `structMb` / `structTrisNetwork` | `967.6 MB` / `4.09M` | `848.9 MB` / `3.26M` |
| London Sideways (`90°`) | `draws` / `prims` | `1,739–1,846` / `12.8–14.03M` | `1,611–1,711` / `11.5–12.49M` |

## Requirements and constraints

- **Engine-free determinism:** `GraphicsQualityModel` and any pure geometry/math helpers in `src/IronSkies.FlightModel` remain engine-free and deterministic (`dotnet test` must pass).
- **Zero visual regression at `High`/`Ultra`:** Tightened `VisibilityRangeEnd`, `cull_back` intact kit buildings, and adaptive road draping must produce visually equivalent London renders (before/after screenshot check: zero missing building faces, zero floating/sunk roads, intact horizon blocks).
- **Watertight terrain continuity:** `--globe --globe-terrain-check` must pass (`50184/50184` shared samples, `n=194/194`).
- **Licensing (ADR-0015):** All new `.gdshader` / `.gdshaderinc` files are registered cleanly; `python3 tools/check_licenses.py` passes.

## Plan

1. [x] **Step 0 — Baseline & spec:** Capture pre-change central London screenshot and open spec `0030`.
2. [x] **Step 1 — Double-buffered `FarTerrainLod` & budgeted `WaterwayStreamer` (`feature/0030-far-water-pacing`, `413b732a`):**
   - Ping-pong per-ring `ArrayMesh` pairs in `FarTerrainLod` with 4-frame deferred `ClearSurfaces()` on replaced meshes so active GPU buffers are never cleared in flight.
   - Gate `WaterwayStreamer` tile commits under `StreamBudget` and split river mesh creation from quay child mesh creation across frames.
3. [x] **Step 2 — Structure visibility tightening, `cull_back` intact buildings, adaptive roads & quality scaling (`feature/0030-structures-culling-roads`, `a5742844`):**
   - Replace hardcoded `+4,500 m` visibility buffer in `StructureStreamer.cs` with altitude-aware `StructureStreamingMath.ComputeVisibilityRangeEnd(...)`, separate minor-road `NetworkNearFadeEnd` cutoff, and AGL-triggered refresh.
   - Extract `structure_common.gdshaderinc`, add `structure_cull_back.gdshader` (`render_mode cull_back`), canonicalize outward winding in `StructureKit.BuildAll()`, and keep `structure.gdshader` (`cull_disabled`) for open damaged overlays and baked polygons.
   - Add slope/chord-error adaptive simplification (`SimplifyDrapedSamples`) to flat straight road/railway runs in `StructureNetwork.cs`.
   - Add `StructureDetailScale` to `GraphicsQualityModel.cs` (`Low: 0.55`, `Medium: 0.75`, `High: 1.00`, `Ultra: 1.00`) wired through `GraphicsQualityApplier.cs` and `StructureStreamer.cs`.
4. [x] **Step 3 — Integration, full gates, visual check & London re-benchmark (`05efb458`):**
   - Verified London before/after visual parity (`0.0615/255` mean diff), passed `./tools/run_gates.sh --jobs 2` (`11/11`, `2,624/2,624` unit tests, `633` python tests) and `--globe --globe-terrain-check` (`50184/50184`, `n=194/194`), and re-benchmarked live Vulkan London forward/sideways.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --globe --globe-terrain-check
./tools/run_gates.sh --jobs 2
```

## Risks and decisions

- **Shader culling safety:** Only intact closed unit prisms (`StructureKit.BuildAll()`) switch to `cull_back` after explicit outward winding verification per triangle; damaged open-shell overlays and extruded arbitrary OSM footprints stay on `cull_disabled` (`structure.gdshader`) so no inner roof or polygon wall disappears.
- **Road simplification tolerances:** Restrict chord spans to `<= 120 m` (cells) / `<= 250 m` (blocks) with `<= 0.15 m` horizontal error and `<= 0.15 m` / `<= 0.35 m` vertical error so curved streets and hilly roads retain exact terrain hugging.

## Remaining work

- None; future micro-optimization candidate if still wanted: switch `FarTerrainLod` Ring 0 from `AddSurfaceFromArrays` to fixed-topology `MeshSurfaceUpdateVertexRegion` to remove the single remaining `t=13.1s` `30.8 ms` surface swap, and budget `ForestStreamer` `t=3.4s` (`22.9 ms`) tile upload.

## Changelog

- 2026-12-12 — `feature/0030-spec` (`6a2750b2`) — Opened spec `0030` with measured live Vulkan London baseline and two-lane plan.
- 2026-12-12 — `feature/0030-far-water-pacing` (`413b732a`), `feature/0030-structures-culling-roads` (`a5742844`), merged (`05efb458`) — Tightened visibility ranges, enabled `cull_back` on intact closed kit buildings, simplified flat road runs, double-buffered `FarTerrainLod` ring meshes, budgeted `WaterwayStreamer`, and added `StructureDetailScale`; passed `11/11` gates and `--globe-terrain-check`.
