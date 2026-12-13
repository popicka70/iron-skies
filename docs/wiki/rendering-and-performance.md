---
updated: 2026-12-13
covers:
  - "game/assets/shaders/**"
  - "game/scripts/World/Structure*.cs"
  - "game/scripts/World/Forest*.cs"
  - "game/scripts/World/FarTerrainLod.cs"
  - "game/scripts/World/TerrainWorld.cs"
  - "game/scripts/World/WaterwayStreamer.cs"
  - "game/scripts/GraphicsQuality*.cs"
related_adrs:
  - "0006"
  - "0007"
  - "0011"
  - "0014"
related_specs:
  - "0015"
  - "0029"
  - "0030"
  - "0031"
  - "0032"
  - "0033"
  - "0037"
---

# Rendering, Frame Pacing & London High Budgets

Streaming, GPU Early-Z, shader material consolidation, and GC-elimination rules learned across specs 0029–0033.

## Non-Negotiable Invariants

- **Zero per-frame LOH or scene-graph hitches:** Streamed structures, forests, landmarks, waterways, terrain chunks, and obstacle prewarm work run asynchronously off the main thread; pool scratch lists and decompression/sample buffers (`ArrayPool<byte>` / `ConcurrentBag<short[]>` / value structs), compact multi-million-entry structure catalogs into reference-free flat arrays (`CompactStructureCatalog`), build large polygon `PolygonEdgeIndex` lazily with `8 B` `short` edges, run `GC.Collect(2, ...)` in `Main.CompactHeapForFlight()` *after* all spawn streamers finish, and hold `GCLatencyMode.SustainedLowLatency` during flight.
- **Zero idle uniform/cubemap churn:** Dirty-check `WeatherVisualController`, `SkyAtmosphereApplier`, `ProceduralSkyMaterial`, and `TerrainWorld` cached `StringName` uniforms; only update daytime `time_sec` on `sky_atmosphere.gdshader` at night/aurora so Godot Forward+ never re-bakes sky cubemaps per frame.
- **4K UHD `High` GPU budget:** `GraphicsQualityApplier.IsUhdHighViewport` (`>= 4.5M` px on `High`) switches `Automatic` AA from MSAA to FXAA (`-1.71 ms` measured against MSAA 2×), disables SSAO (`-2.30 ms`), and caps directional soft shadow filtering to `SoftMedium` (`-0.11 ms`) while preserving full 4K shadow maps (`4096 px`), clouds, forests, structures, and alpine rock shading. Volumetric clouds discard clear pixels in composite (`volumetric_clouds_composite.glsl`) and throttle Pass 2b `512×512` shadow dispatches to `>= 0.12 s`/change; `terrain_common.gdshaderinc` culls ground-detail normal taps past `1.8 km` and raises triplanar rock axis cutoffs to `0.08`.
- **Early-Z opaque rendering:** Opaque buildings/L2 blocks must use opaque shaders (`structure_block_opaque.gdshader` — zero `ALPHA_SCISSOR` / `discard` on opaque geometry) with canonical clockwise `cull_back` winding and `GIMode.Disabled` across world meshes. Never enable SDFGI on the `High` quality preset.
- **Bounded material count:** Consolidated landmark/building packs prewarm a small shared `ShaderMaterial` set cleanly at startup instead of compiling pipeline variants mid-flight.
- **16 km floating origin & staggered evictions:** Keep `RenderOrigin` cell rebases spaced cleanly (`16 km`) and stagger chunk/tile evictions per frame.

## Owner Feedback & Lessons Learned

- **London/Prague sideways-look stutter diagnosis (specs 0029–0033):** Flying low over Prague/London looking 90° sideways initially produced severe periodic frame stalls and >14 ms GPU times caused by synchronous GLB landmark instantiation, main-thread `StructureObstacleField` prewarm at 2 km cells, LOH `61 MB` `ForestStreamer` gzip/raster allocations, un-culled building draw counts, and `High` SDFGI / oversize 5 km shadow cascades.
- **Carpathians 4K landscape stutter fixes:** Heavily forested Carpathian tiles contain single polygons with up to 60.5k vertices, and 4K storm flights hit volumetric cloud scaling + per-frame `RDUniform`/`RDFramebufferPass` GC pressure plus 122 MB synchronous mountain patch reads, ~8–10M Gen2 structure-catalog heap objects (`28–38 ms` Gen1 pauses), daytime sky cubemap re-bakes, and `4.01 ms` 4K SSAO+MSAA 2× overhead. Fixed across Rounds 1–3 via lazy `short` `PolygonEdgeIndex`, background `ForestStreamer` Near/Mid workers + paced `MultiMesh.Buffer` uploads + `DecodePool` + reused canopy `Image`, `CompactStructureCatalog`, `TiledDetailTerrain` sample pooling + zero-copy stream reads, weather/sky dirty-checking, cloud composite clear discard + shadow dispatch throttle, ground-detail/rock shader pruning, post-spawn `Main.CompactHeapForFlight()` + `SustainedLowLatency`, and 4K UHD `High` resolution-aware FXAA/SSAO/`SoftMedium` (`carpathians-west` 30 s 4K `High` sideways `08-rhine-elba-thunderstorms`: `12.19 ms / 82.0 fps` -> **`6.29 ms / 159.0 fps`**, `p50=6.30 ms`, `p99=7.13 ms`, `max_ms=11.61 ms`, **`0` GCs / `0.00 ms` GC pause**).
- **Sideways-look benchmark discipline:** Always benchmark London and high-relief theatres on `High` (`1600x900` and `3840x2160`) in BOTH Chase Forward AND **Cockpit Sideways `90°` looking at the landscape** (`--look-yaw -1.5708 --look-pitch -0.18` radians, NOT degrees and never angled up at empty sky!) over 15–60 s runs, measuring `render-gpu p50`, `frame p99`, draw calls, stalls, and GC pauses. `--benchmark` automatically locks camera look against live HOTAS/OpenTrack/mouse input; capture and inspect a verification screenshot whenever setting up new benchmark routes to confirm landscape framing.
- **Anti-aliasing defaults (spec 0037, owner decision 2026-12-13):** `High` defaults to MSAA 4× below `4.5M` px (`+0.62 ms` over MSAA 2×, lowest error, no temporal artefacts); `GameSettings.AntiAliasing` (`Automatic` by default) lets the player override it, and every AA change must go through `GraphicsQualityModel.ResolveAntiAliasing` so TAA/FSR2 state is cleared when switching back.
- **Temporal AA is not a free upgrade (spec 0037):** Godot TAA halves image detail in motion (`sharp 0.45–0.63` vs supersampled reference) and FSR2 native, while the best image at `1600×900` for MSAA 2× cost, loses its history for `~100 ms` on every 16 km `RenderOrigin` rebase and costs `+45 %` GPU at 4K. Compare AA techniques only with `tools/aa_experiment.sh` (fixed-timestep `--frame-dump`, identical camera paths, A/A noise `0.000`) scored by `tools/aa_experiment_metrics.py`, never by eye on separate real-time runs.
- **CPU-side constant pre-linearization:** Pre-linearizing structure palette/material colours on CPU eliminated repeated pow/sRGB work inside hot fragment shaders (`structure_common.gdshaderinc`).

## Key Entry Points

- Streaming & GPU pacing: `game/scripts/World/StructureStreamer.cs`, `ForestStreamer.cs`, `TerrainWorld.cs`, `FarTerrainLod.cs`
- Shaders & quality presets: `game/assets/shaders/`, `game/scripts/GraphicsQualityModel.cs`
- Detailed design: [`docs/architecture/rendering.md`](../architecture/rendering.md)

## Verification

- `./tools/run_gates.sh --jobs 2` (`--forests-test` requires bounded duration/route)
- London `High` (`--perf-trace` / telemetry) confirms zero stalls/hitches and `render-gpu p50 <= 4–5 ms`.
