# 0029 — Rendering Frame Pacing, Async Landmarks & Material Consolidation

**Status:** done
**Updated:** 2026-12-11
**Area:** rendering, streaming, world, tools

> **Related specs & ADRs:** [`0010-europe-structures.md`](0010-europe-structures.md), [`0015-view-range.md`](0015-view-range.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Eliminate low-altitude frame-time hitches over dense landmark cities (such as Prague) and across all of Europe during round-Earth (`--globe`) flight by fixing three distinct bottlenecks measured in live Vulkan profiling: periodic `FarTerrainLod` GPU buffer upload stalls (`18–37 ms`), synchronous `.glb` landmark streaming spikes (`22–25 ms`), and landmark material/draw-call proliferation (`109` color-only PBR materials on `prague-castle.glb` alone, causing `1,084–1,599` draw calls and a `455 ms` cold first-look shader/pipeline hitch).

## Current state

All 4 steps complete and merged to `main` (`1e7b1d4c`):

- **Landmark GLB consolidation:** `297` authored `.glb` files consolidated from `7,712 → 451` materials (`prague-castle.glb`: `109 → 2`), encoding `COLOR_0` as normalized u16 `VEC4` and `TEXCOORD_0` as normalized u16 `VEC2`. Total landmark package size changed from `645.32 MiB → 928.27 MiB` (`cairo-citadel.glb` `3.4 MiB`, `NorthAfricaTheatreTests.cs` cap updated `2.5 MB → 4.0 MB`). Prague Castle in-game screenshot comparison before vs after shows `0.0493/255` full-frame mean diff and `0.2905/255` castle-crop mean diff (`p95 = 1.0`, `p99 = 3.0`).
- **Live Vulkan Before vs After (`1600×900`, `High`, VSync off, P-47D-25, `500 m` MSL, `--globe-profile --globe-profile-stages --perf-trace --telemetry`, 25 s runs):**

| Scenario | Metric | Before (`3743d0bf`) | After (`1e7b1d4c`) |
| --- | --- | --- | --- |
| Prague Forward (`0°`) | `frame` p50/p95/p99 | `4.07 / 5.80 / 6.88 ms` | `3.18 / 4.58 / 6.48 ms` |
| Prague Forward (`0°`) | `far max` / `structures max` | `19.8–36.7 ms` / `24.81 ms` | `1.73 ms` / `2.43 ms` |
| Prague Forward (`0°`) | Telemetry `drawCalls` | `1,083–1,599` | `837–860` |
| Prague Sideways (`90°`, warm) | `frame` p50/p95/p99 | `3.67 / 4.83 / 5.90 ms` | `3.93 / 4.94 / 5.89 ms` |
| Prague Sideways (`90°`, warm) | `far max` / `structures max` | `18.5–35.1 ms` / `22.06 ms` | `2.61 ms` / `2.38 ms` |
| Prague Sideways (`90°`, cold cache) | `render-cpu` p50/p95/p99 | `454.9 ms` cold first-look hitch | `0.73 / 0.86 / 0.98 ms` |
| Paris Sideways (`90°`) | `frame` p50/p95/p99 | `6.34 / 8.23 / 9.52 ms` | `7.00 / 8.20 / 9.81 ms` |
| Paris Sideways (`90°`) | `far max` / `structures max` | `17.0–36.2 ms` / `2.47 ms` | `2.53 ms` / `2.28 ms` |

## Requirements and constraints

- **Engine-free determinism:** `TerrainLodMath.cs` in `src/IronSkies.FlightModel` must remain deterministic, allocation-free, and engine-free (no `System.Math` transcendentals or Godot types).
- **Watertight terrain continuity:** `Near/Far` globe seam overlap (`--globe --globe-terrain-check`) must keep `0.000 mm` crack/poke-through tolerance and exact parent-grid alignment.
- **Zero visual degradation:** Consolidating landmark materials must preserve exact triangle counts, AABBs, normals, base albedo colors, roughness, metallic factors, double-sided faces, `far` silhouette contrast adjustment (`LandmarkSilhouette.ComputeFarContrastLinear`), and scorch tinting (`ApplyModelScorchMaterials`).
- **Frame-time budgets (`1600×900`, `High`, `--globe-profile`):**
  - Far-terrain rebuild frame spike: from `18–37 ms` down to `< 10–12 ms`.
  - Landmark streaming spike (`structures max`): from `22–25 ms` down to `< 4 ms`.
  - Cold first-look `render-cpu` hitch: from `455 ms` down to `< 15 ms`.
- **Licensing (ADR-0015):** All new shaders and tool scripts follow project-original/open-code conventions; `python3 tools/check_licenses.py` must pass.

## Plan

1. [x] **Step 0 — Baseline & spec:** Capture pre-change Prague Castle screenshot and open spec `0029`.
2. [x] **Step 1 — `FarTerrainLod` frame pacing (`feature/0029-far-terrain-pacing`, `8b2bb7a8`):**
   - Increase `TerrainLodMath.SnapCenter` stride to `4 * step` (`1,600 m` on Ring 0) and adjust `RingMorphEndSteps` (`68.0 -> 65.0`) so parent alignment and watertight morph bounds hold with wider snap offsets.
   - Move `ArrayMesh` surface upload off the worker thread, split monolithic land/sea `ArrayMesh` into per-ring meshes rebuilt/committed independently (`<= 1` ring upload per frame), and pool worker scratch arrays (`ArrayPool<T>.Shared`).
3. [x] **Step 2 — Async landmark `.glb` loading (`feature/0029-async-landmarks`, `21460e2f`):**
   - Cache `ResourceLoader.Exists` results, replace synchronous `ResourceLoader.Load<PackedScene>` in `StructureStreamer.TryBuildLandmarkModel` with non-blocking `ResourceLoader.LoadThreadedRequest` prefetch (`BuildRadius + 4 km`), offload `WarmLandmarkTerrain` height sampling to the `structures-io` worker thread, poll per frame, and commit `<= 1` landmark per frame inside `StreamBudget`.
4. [x] **Step 3 — Landmark GLB material consolidation & shader prewarm (`feature/0029-landmark-material-pack`, `397400f5`, `5a2b1875`):**
   - Add `tools/optimize_landmark_glbs.py` (with `--check` and `--verify-against-git`) to bake opaque untextured PBR `(r, g, b, 1.0)` into `COLOR_0` (`VEC4` normalized u16) and `(roughness, metallic)` into `TEXCOORD_0` (`VEC2` normalized u16), merging all primitives per LOD into `<= 2` surfaces (`LandmarkPackedSingle`, `LandmarkPackedDouble`) across all `297` `.glb` files and reimporting (`godot --headless --path game --import`).
   - Add `game/assets/shaders/landmark_packed_common.gdshaderinc` + 4 cull/diffuse variant shaders + 4 globally shared `ShaderMaterial`s in `StructureStreamer.cs`, `scorch_factor` instance uniform, `LandmarkPipelinePrewarm` startup prewarm, and before/after Prague Castle visual parity verification.
5. [x] **Step 4 — Integration, full release gates, and before/after Vulkan benchmark (`1e7b1d4c`):**
   - Merged all lanes via `--no-ff`, passed `optimize_landmark_glbs.py --check`, `godot --headless --path game --import`, `tools/run_gates.sh --jobs 2` (`11/11` checks PASS, `2,621/2,621` unit tests, `633` python tests), `--globe --globe-terrain-check` (`50184/50184`, `n=194/194`), and verified live Prague/Paris Vulkan profiles.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/optimize_landmark_glbs.py --check
godot --headless --path game --import
godot --headless --path game scenes/Main.tscn -- --globe --globe-terrain-check
./tools/run_gates.sh --jobs 2
```

## Risks and decisions

- **Per-ring `FarTerrainLod` uploads vs `RenderingServer` worker lock:** Calling `ArrayMesh.AddSurfaceFromArrays` from a background worker thread serialized Vulkan buffer uploads and stalled rendering for `18–37 ms`. Computing raw CPU arrays on the worker and committing `<= 1` ring per frame on the main thread (preferring in-place vertex/attribute region updates when topology is unchanged) removes the multi-millisecond hitch.
- **Vertex-color/UV packing vs triangle decimation:** Paris already draws `8–9M` triangles in `6.1 ms` GPU time, proving GPU rasterization of triangles is not the Prague bottleneck; material count (`109` on Prague Castle alone) and draw-call state switches are. Packing flat PBR parameters into `COLOR_0` + `TEXCOORD_0` preserves 100% of geometric detail while cutting draw calls by up to `41×`.
- **Linear vs sRGB color space in `COLOR_0`:** Verify before/after Prague Castle rendered pixels match within `< 2/255` to guarantee Godot 4.7 glTF import and shader color math agree in linear space.

## Remaining work

- None; spec complete and all release gates verified on `main`.

## Changelog

- 2026-12-11 — `feature/0029-spec` (`0016e19b`) — Opened spec `0029` with live Prague/Paris Vulkan baseline metrics and three-lane plan.
- 2026-12-11 — `feature/0029-far-terrain-pacing` (`8b2bb7a8`), `feature/0029-async-landmarks` (`21460e2f`), `feature/0029-landmark-material-pack` (`397400f5`, `5a2b1875`), merged (`1e7b1d4c`) — Implemented per-ring `FarTerrainLod` pacing, async `.glb` landmark streaming & worker terrain warmup, and normalized u16 landmark GLB material packing (`7,712 -> 451` materials, `645.32 -> 928.27 MiB`) with prewarmed shared `ShaderMaterial`s; passed `11/11` release gates and `--globe-terrain-check`.
