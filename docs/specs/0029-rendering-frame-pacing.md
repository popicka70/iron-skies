# 0029 — Rendering Frame Pacing, Async Landmarks & Material Consolidation

**Status:** active
**Updated:** 2026-12-11
**Area:** rendering, streaming, world, tools

> **Related specs & ADRs:** [`0010-europe-structures.md`](0010-europe-structures.md), [`0015-view-range.md`](0015-view-range.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Eliminate low-altitude frame-time hitches over dense landmark cities (such as Prague) and across all of Europe during round-Earth (`--globe`) flight by fixing three distinct bottlenecks measured in live Vulkan profiling: periodic `FarTerrainLod` GPU buffer upload stalls (`18–37 ms`), synchronous `.glb` landmark streaming spikes (`22–25 ms`), and landmark material/draw-call proliferation (`109` color-only PBR materials on `prague-castle.glb` alone, causing `1,084–1,599` draw calls and a `455 ms` cold first-look shader/pipeline hitch).

## Current state

Measured live Vulkan baseline (`1600×900`, `High`, VSync off, P-47D-25, `500 m` MSL, 25 s runs with `--globe-profile --globe-profile-stages --perf-trace --telemetry`):

- **Prague Forward (`0°`):** `frame p50/p95/p99 = 4.07 / 5.80 / 6.88 ms`, `render-gpu p50/p95/max = 3.91 / 4.92 / 7.59 ms`, `draws = 1,083–1,599`, `prims = 3.1–4.7M`, `structures max = 24.81 ms` (`kokorin-castle.glb` synchronous load), `far` rebuild frame stalls `19.8–36.7 ms` (`main = 0.1–0.9 ms`), GC `0–4.6 ms` (`0` Gen 2).
- **Prague Sideways (`90°`, `--lock-cockpit-look`):** `frame p50/p95/p99 = 3.67 / 4.83 / 5.90 ms`, `render-gpu p50/p95/max = 3.55 / 4.47 / 6.70 ms`, `render-cpu max = 1.51 ms` (`454.9 ms` cold first-look hitch in uncached run), `draws = 1,084–1,320`, `structures max = 22.06 ms`, `far` rebuild frame stalls `18.5–35.1 ms`.
- **Paris Sideways (`90°`, `--lock-cockpit-look`):** `frame p50/p95/p99 = 6.34 / 8.23 / 9.52 ms`, `render-gpu p50/p95/max = 6.09 / 6.95 / 14.16 ms`, `draws = 1,128–1,207`, `prims = 8.0–9.0M`, `structures max = 2.47 ms`, `far` rebuild frame stalls `17.0–36.2 ms`.
- **Landmark `.glb` audit:** All `297` authored landmarks under `game/assets/landmarks/*.glb` are untextured (`with_imgs=0`, `with_alpha=0`, `with_emissive=0`, `with_uv=0`, `with_vcolor=0`), totaling `7,712` materials (average `26.0` per landmark). `prague-castle.glb` alone contains `109` materials (`41` LOD0 + `37` LOD1 + `31` LOD2) across `41` draw calls/pass on LOD0.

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

1. [x] **Step 0 — Baseline & spec:** Capture pre-change Prague Castle screenshot (`build/perf_0029/prague_castle_before.png`) and open spec `0029`.
2. [ ] **Step 1 — `FarTerrainLod` frame pacing (`feature/0029-far-terrain-pacing`):**
   - Increase `TerrainLodMath.SnapCenter` stride to `4 * step` (`1,600 m` on Ring 0) and adjust `RingMorphEndSteps` (`68.0 -> 65.0`) so parent alignment and watertight morph bounds hold with wider snap offsets.
   - Move `ArrayMesh` surface upload off the worker thread, split monolithic land/sea `ArrayMesh` into per-ring meshes rebuilt/committed independently (`<= 1` ring upload per frame with persistent/dynamic GPU buffer updates), and pool worker scratch arrays (`ArrayPool<T>.Shared`).
3. [ ] **Step 2 — Async landmark `.glb` loading (`feature/0029-async-landmarks`):**
   - Cache `ResourceLoader.Exists` results and replace synchronous `ResourceLoader.Load<PackedScene>` in `StructureStreamer.TryBuildLandmarkModel` with non-blocking `ResourceLoader.LoadThreadedRequest` prefetch (`BuildRadius + 4 km`), cheap per-frame polling, and `<= 1` landmark commit per frame inside `StreamBudget`.
4. [ ] **Step 3 — Landmark GLB material consolidation & shader prewarm (`feature/0029-landmark-material-pack`):**
   - Add `tools/optimize_landmark_glbs.py` (with `--check`) to bake opaque untextured PBR `(r, g, b, 1.0)` into `COLOR_0` and `(roughness, metallic)` into `TEXCOORD_0`, merging all primitives per LOD into `<= 2` surfaces (`LandmarkPackedSingle`, `LandmarkPackedDouble`) across all `297` `.glb` files and reimporting (`godot --headless --path game --import`).
   - Add `game/assets/shaders/landmark_packed.gdshader` + 4 globally shared `ShaderMaterial`s in `StructureStreamer.cs` (Near/Mid vs Far Contrast × Single vs Double cull), `scorch_factor` instance uniform, startup pipeline prewarm, and before/after Prague Castle visual parity inspection.
5. [ ] **Step 4 — Integration, full release gates, and before/after Vulkan benchmark:**
   - Merge all lanes via `--no-ff`, run `optimize_landmark_glbs.py --check`, `godot --headless --path game --import`, `tools/run_gates.sh --jobs 2`, `--globe --globe-terrain-check`, and re-run live Prague/Paris Vulkan profiles.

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

- Complete Steps 1–4 and record measured before/after metrics before closing spec `0029`.

## Changelog

- 2026-12-11 — `feature/0029-spec` — Opened spec `0029` with live Prague/Paris Vulkan baseline metrics and three-lane plan.
