# 0030 — Megacity Frame Pacing (London Visibility, Culling, Roads & Double-Buffered Terrain/Water)

**Status:** active
**Updated:** 2026-12-12
**Area:** rendering, streaming, world, flight-model

> **Related specs & ADRs:** [`0029-rendering-frame-pacing.md`](0029-rendering-frame-pacing.md), [`0009-world-structures-normandy.md`](0009-world-structures-normandy.md), [`0010-europe-structures.md`](0010-europe-structures.md), [`0014-water-and-rivers.md`](0014-water-and-rivers.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Eliminate remaining GPU load spikes, discarded-triangle overdraw, and synchronous render-queue stalls over dense European megacities such as London — without degrading high/ultra visual detail or cutting landmark view ranges — by tightening structure visibility bounds to match shader fade bands, enabling back-face culling on intact closed kit buildings, adaptively simplifying flat straight terrain-draped roads, double-buffering `FarTerrainLod` ring `ArrayMesh`es, and budgeting `WaterwayStreamer` commits.

## Current state

Measured live Vulkan London baseline (`1600×900`, `High`, VSync off, P-47D-25, `500 m` MSL, 25 s runs with `--globe-profile --globe-profile-stages --perf-trace --telemetry`):

- **London Forward (`0°`):** `frame p50/p95/p99 = 4.742 / 6.816 / 10.090 ms`, `render-gpu p50/p95/max = 4.615 / 6.395 / 11.707 ms`, `water max = 5.557 ms`, `draws = 1,112–1,836`, `prims = 8.96–14.05M`.
- **London Sideways (`90°`, `--lock-cockpit-look`):** `frame p50/p95/p99 = 6.929 / 8.144 / 9.261 ms`, `render-gpu p50/p95/max = 6.749 / 7.819 / 15.581 ms`, `water max = 5.223 ms`, `draws = 1,739–1,846`, `prims = 12.8–14.03M`, `structMb = 967.6 MB` across `52` near cells + `39` blocks (`3.77M` instanced + `3.79M` baked + `4.09M` road/railway/bridge tris), plus one `34.33 ms` frame stall at `t=13.1s` coinciding with `FarTerrainLod` `ring=0` surface clear/replace (`far=1.73 ms`, `gcPause=6.6 ms`, `main=0.18 ms`).

## Requirements and constraints

- **Engine-free determinism:** `GraphicsQualityModel` and any pure geometry/math helpers in `src/IronSkies.FlightModel` remain engine-free and deterministic (`dotnet test` must pass).
- **Zero visual regression at `High`/`Ultra`:** Tightened `VisibilityRangeEnd`, `cull_back` intact kit buildings, and adaptive road draping must produce visually equivalent London renders (before/after screenshot check: zero missing building faces, zero floating/sunk roads, intact horizon blocks).
- **Watertight terrain continuity:** `--globe --globe-terrain-check` must pass (`50184/50184` shared samples, `n=194/194`).
- **Licensing (ADR-0015):** All new `.gdshader` / `.gdshaderinc` files are registered cleanly; `python3 tools/check_licenses.py` passes.

## Plan

1. [x] **Step 0 — Baseline & spec:** Capture pre-change central London screenshot (`build/perf_0030/london_before.png`) and open spec `0030`.
2. [ ] **Step 1 — Double-buffered `FarTerrainLod` & budgeted `WaterwayStreamer` (`feature/0030-far-water-pacing`):**
   - Ping-pong per-ring `ArrayMesh` pairs in `FarTerrainLod` with 4-frame deferred `ClearSurfaces()` on replaced meshes so active GPU buffers are never cleared in flight.
   - Gate `WaterwayStreamer` tile commits under `StreamBudget` and split river mesh creation from quay child mesh creation across frames.
3. [ ] **Step 2 — Structure visibility tightening, `cull_back` intact buildings, adaptive roads & quality scaling (`feature/0030-structures-culling-roads`):**
   - Replace hardcoded `+4,500 m` visibility buffer in `StructureStreamer.cs` with altitude-aware `ComputeVisibilityRangeEnd(...)`, separate minor-road `NetworkNearFadeEnd` cutoff, and AGL-triggered refresh.
   - Extract `structure_common.gdshaderinc`, add `structure_cull_back.gdshader` (`render_mode cull_back`), canonicalize outward winding in `StructureKit.BuildAll()`, and keep `structure.gdshader` (`cull_disabled`) for open damaged overlays and baked polygons.
   - Add slope/chord-error adaptive simplification (`SimplifyDrapedSamples`) to flat straight road/railway runs in `StructureNetwork.cs`.
   - Add `StructureDetailScale` to `GraphicsQualityModel.cs` (`Low: 0.55`, `Medium: 0.75`, `High: 1.00`, `Ultra: 1.00`) wired through `GraphicsQualityApplier.cs` and `StructureStreamer.cs`.
4. [ ] **Step 3 — Integration, full gates, visual check & London re-benchmark:**
   - Verify London before/after visual parity, run `./tools/run_gates.sh --jobs 2` (`11/11`) and `--globe --globe-terrain-check`, re-benchmark live Vulkan London forward/sideways, close spec `0030`, push `main`, and sync.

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

- Complete Steps 1–3 and record measured before/after London numbers.

## Changelog

- 2026-12-12 — `feature/0030-spec` — Opened spec `0030` with measured live Vulkan London baseline and two-lane plan.
