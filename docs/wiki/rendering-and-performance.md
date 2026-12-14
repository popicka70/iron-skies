---
updated: 2026-12-14
covers:
  - "game/assets/shaders/**"
  - "game/scripts/World/Structure*.cs"
  - "game/scripts/World/Forest*.cs"
  - "game/scripts/World/FarTerrainLod.cs"
  - "game/scripts/World/TerrainWorld*.cs"
  - "game/scripts/World/WaterwayStreamer.cs"
  - "game/scripts/GraphicsQuality*.cs"
  - "game/scripts/Main*.cs"
related_adrs:
  - "0006"
  - "0007"
  - "0011"
  - "0014"
  - "0024"
related_specs:
  - "0015"
  - "0029"
  - "0030"
  - "0031"
  - "0032"
  - "0033"
  - "0037"
  - "0038"
  - "0041"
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
- **Render-time poses (spec 0038 L1):** never place a visual from `_sim.State` directly. Aircraft, cameras and everything derived from them use the render pose (`RenderPoseTrack`, `_viewPosition`/`_viewOrientation` in `Main.RenderPose.cs`); tracers and falling stores use `RenderTimeOffsetSeconds`. The pose is evaluated at Godot's fixed-step remainder with physics jitter fix `0` (default `--pose-mode extrapolate`; `latest` reproduces the tick-quantised frames, headless runs always use `latest`). The simulation state is only read.
- **Frame clock (spec 0038 L8):** `FrameClockGovernor` owns `OS.DeltaSmoothing` — on only while the frame rate holds a whole-number cadence (the refresh rate or a held cap). Left on while GPU-bound between divisors, Godot's smoothing rounds the rate to whole fps and the game clock, simulation included, runs up to `1.3 %` fast. Never set `OS.DeltaSmoothing` or `Engine.MaxFps` elsewhere; go through `DisplayPacingApplier`.
- **Distant aircraft visibility (ADR-0024 / spec 0041):** `AircraftVisibilityFx` renders resolution/FOV-independent 3D oriented far silhouettes (`aircraft_silhouette.gdshader`), analytical canopy/wing sun glint (`aircraft_glint.gdshader`), and extended `4–480 m` AGL cruciform ground shadows (`aircraft_ground_shadow.gdshader`) from engine-free `AircraftVisibilityModel` via preallocated `MultiMesh` pools (`0 B/frame`, `Visible = false` when empty, `Scale.X` dirty-checked after `GlobalTransform`).

## Owner Feedback & Lessons Learned

- **London/Prague sideways-look stutter diagnosis (specs 0029–0033):** Flying low over Prague/London looking 90° sideways initially produced severe periodic frame stalls and >14 ms GPU times caused by synchronous GLB landmark instantiation, main-thread `StructureObstacleField` prewarm at 2 km cells, LOH `61 MB` `ForestStreamer` gzip/raster allocations, un-culled building draw counts, and `High` SDFGI / oversize 5 km shadow cascades.
- **Carpathians 4K landscape stutter fixes:** Heavily forested Carpathian tiles contain single polygons with up to 60.5k vertices, and 4K storm flights hit volumetric cloud scaling + per-frame `RDUniform`/`RDFramebufferPass` GC pressure plus 122 MB synchronous mountain patch reads, ~8–10M Gen2 structure-catalog heap objects (`28–38 ms` Gen1 pauses), daytime sky cubemap re-bakes, and `4.01 ms` 4K SSAO+MSAA 2× overhead. Fixed across Rounds 1–3 via lazy `short` `PolygonEdgeIndex`, background `ForestStreamer` Near/Mid workers + paced `MultiMesh.Buffer` uploads + `DecodePool` + reused canopy `Image`, `CompactStructureCatalog`, `TiledDetailTerrain` sample pooling + zero-copy stream reads, weather/sky dirty-checking, cloud composite clear discard + shadow dispatch throttle, ground-detail/rock shader pruning, post-spawn `Main.CompactHeapForFlight()` + `SustainedLowLatency`, and 4K UHD `High` resolution-aware FXAA/SSAO/`SoftMedium` (`carpathians-west` 30 s 4K `High` sideways `08-rhine-elba-thunderstorms`: `12.19 ms / 82.0 fps` -> **`6.29 ms / 159.0 fps`**, `p50=6.30 ms`, `p99=7.13 ms`, `max_ms=11.61 ms`, **`0` GCs / `0.00 ms` GC pause**).
- **Sideways-look benchmark discipline:** Always benchmark London and high-relief theatres on `High` (`1600x900` and `3840x2160`) in BOTH Chase Forward AND **Cockpit Sideways `90°` looking at the landscape** (`--look-yaw -1.5708 --look-pitch -0.18` radians, NOT degrees and never angled up at empty sky!) over 15–60 s runs, measuring `render-gpu p50`, `frame p99`, draw calls, stalls, and GC pauses. `--benchmark` automatically locks camera look against live HOTAS/OpenTrack/mouse input; capture and inspect a verification screenshot whenever setting up new benchmark routes to confirm landscape framing.
- **Anti-aliasing defaults (spec 0037, owner decision 2026-12-13):** `High` defaults to MSAA 4× below `4.5M` px (`+0.62 ms` over MSAA 2×, lowest error, no temporal artefacts); `GameSettings.AntiAliasing` (`Automatic` by default) lets the player override it, and every AA change must go through `GraphicsQualityModel.ResolveAntiAliasing` so TAA/FSR2 state is cleared when switching back.
- **Temporal AA is not a free upgrade (spec 0037):** Godot TAA halves image detail in motion (`sharp 0.45–0.63` vs supersampled reference) and FSR2 native, while the best image at `1600×900` for MSAA 2× cost, loses its history for `~100 ms` on every 16 km `RenderOrigin` rebase and costs `+45 %` GPU at 4K. Compare AA techniques only with `tools/aa_experiment.sh` (fixed-timestep `--frame-dump`, identical camera paths, A/A noise `0.000`) scored by `tools/aa_experiment_metrics.py`, never by eye on separate real-time runs.
- **CPU-side constant pre-linearization:** Pre-linearizing structure palette/material colours on CPU eliminated repeated pow/sRGB work inside hot fragment shaders (`structure_common.gdshaderinc`).
- **Benchmark the owner's configuration (spec 0038):** the owner plays `Ultra` in a near-4K window on a 160 Hz display from the Spitfire cockpit with OpenTrack; specs 0029–0037 measured `High`. Every pacing change is measured with `tools/pacing_bench.sh` (`--pacing-trace`, one CSV row per frame) on `Ultra` **and** `High`, and judged on spike (p95 − p50), motion against a held refresh (`pacing_report.py` "judder vs refresh") and the modelled on-screen cadence — frame-time percentiles alone hid a 15 Hz hitch and tick-quantised motion.
- **Pacing measurement traps (spec 0038):** `frame_ms` in the trace is CPU-side (end of the idle pass) and carries `0.7–0.8 ms` of pre-draw variation that never reaches the screen, so judge motion against a held refresh, not against `frame_ms`. `[globe-stages] process` is not per-frame main-thread time (use the trace's `process_ms`). `--altitude` is metres MSL (Sofia needs `1106`, or the aircraft spawns underground). Repeat any surprising run: this desktop has a `~1 Hz` `+4 ms` frame from outside the game and occasional load bursts. Per-viewport GPU timing of a `SubViewport` rendered with `UpdateMode.Once` reads `0`.
- **VSync, caps and variable refresh on KWin/Wayland (spec 0038 L4/L8):** windowed, VSync on is only a 160 fps rate cap — frames are not held to refresh multiples, so a game between divisors mixes on-screen durations (London `Ultra`: 2×/3×/4× at 21/72/7 %). A cap at a refresh divisor the GPU holds makes the cadence uniform (`third_refresh`: 3× at 92 %); a cap it cannot hold does nothing. `adaptive` behaves like `on`, `mailbox` like `off`. Fullscreen engages variable refresh (`tools/drm_vrr_probe.py` reads `VRR_ENABLED`). Settings `display/vsync_mode` (default `on`) and `display/frame_rate_cap` (default `auto`: largest divisor currently held, parked uncapped in fullscreen VRR) apply through `DisplayPacingApplier`.
- **`Ultra` GPU anatomy at 4K (spec 0038 L3):** SSAO and SSIL share a normal-roughness pre-pass — either alone saves `1.2–1.5 ms`, both `6.1 ms`; MSAA 4× is `4.0 ms`, London structures `5.1 ms`, storm clouds `6.0 ms` (ray count, not `CloudDetailScale`, which volumetric clouds ignore). The preset's 8192 shadow atlas is capped to 4096 at run time. `Ultra` SSAO is half resolution and its cloud march checkerboard 2 (revert flags `--ssao-full`, `--cloud-checker 1`); the 4K `Ultra` budget rule is behind `--uhd-ultra-budget` (owner decision). Attribute per feature with `tools/gpu_attribution.sh`, and compare PSNR against an A/A pair (paused views `61–70 dB`), not against infinity.
- **Never build scene content in one piece inside the physics tick (spec 0038 L6):** the `55–60 ms` stall logged as `[stream] OSM focus update` was `AirfieldStreamer.SetFocus` building a whole airfield (`25–55 ms`, clear weather too); airfields now build in `1.5 ms` slices outside the tree (`Airfield.BuildSteps`). World-streamer `SetFocus` (`_terrain`, `_forests`, `_structures`, `_waterways`, `_airfields`) runs once per rendered frame (`UpdateWorldStreamerFocus` in `Main.cs` / `MultiplayerMain.cs`), not every physics tick. Offload `ForestStreamer.StepRoadside` to `Task.Run` (`RoadsideExclusionSnapshot`), keep `TiledDetailTerrain.HeightAt` sample reads outside `_fullLock`, and pool `StructureCell.Decode`/`WaterwayData` buffers (`4.72 → 4.16 MB/s` total alloc on 60 s Ultra; exported `.runtimeconfig.json` sets `System.GC.Concurrent=true`). Linux/Windows launch wrappers (`tools/launch.sh`, `tools/launch.cmd`, `tools/launchers/iron-skies*`, `Dockerfile`) export `DOTNET_GCgen0size=0x400000` by default, eliminating `13–21 ms` Gen1 pauses (`>10 ms` pauses `3 → 0`, max frame `25.64 → 11.14 ms` High / `34.91 → 22.91 ms` Ultra over 120 s, `0` Gen2 over 240 s).
- **Avoid `MultiMesh.SetInstanceTransform` on populated multimeshes (`ForestStreamer.cs`):** Calling `SetInstanceTransform` even for `<= 512` instances triggers Godot Forward+ `_multimesh_make_local -> RD::buffer_get_data` (`12–15 ms` stall). Always bulk-upload via `MultiMesh.Buffer = _sharedBuffer` and cap large layers (`count > 512 || cap >= 16384`) to `1/frame` (`st_forest_ms` max `15.05 → 0.51–1.45 ms`).
- **London structure GPU budget (spec 0038 follow-ups):** At `3608×2030`, London structures add `+5.16 ms` `Ultra` (`Depth +2.59`, `Opaque +1.64`, `Shadows +0.89`; `1228` vs `564` draws) and `+2.81 ms` `High`; top buckets on `Ultra` are `Bridges` (`-2.13 ms`), instanced `Roof*` (`-1.13 ms`), and baked `Blocks_Q*` (`-1.03 ms`). Bridges never cast shadows (`shadows: false`, `12.1M → 6.43M` primitives) and 8 km block `Bridges` partition into 2×2 `BridgeQuadrants` (`Ultra gpu50` `16.03 → 15.10 ms`, `High` `7.14 → 6.51 ms`, PSNR `63.1 dB`). Moving `network_common.gdshaderinc` sRGB linearization to `vertex()` was noise (`+0.06 ms` `Ultra`) and reverted.
- **Do not enable Godot's `separate` rendering thread (spec 0038 L5):** A/B tested on Godot 4.7.2 (`--render-thread separate`): Godot marks it experimental, `ViewportGetMeasuredRenderTime*` forces per-frame `RenderingServer` thread sync (`_Process` `0.41 → 17.50 ms` on storm Ultra VSync on), `VolumetricCloudsCompositorEffect` leaks RD RIDs at exit (`free_rid` must run on render thread), and p50/p99/max all regressed (`19.5 → 27.4 ms` clear Ultra max, `64.0 ms` hitch on High VSync on). Keep `Safe` (default).
- **`flock … dotnet build` keeps the lock (spec 0038):** the Roslyn compiler server started by a build inherits the lock descriptor. Build and test with `--disable-build-servers`, and run the gate with `UseSharedCompilation=false MSBUILDDISABLENODEREUSE=1` when it must hold `/tmp/iron-skies-gpu.lock`.
- **Turning + camera-swing city stutter with bandits (2026-12-14, [city-stutter-assessment-2026-12-14.md](../perf/city-stutter-assessment-2026-12-14.md)):** Direct `godot` launches (bypassing `tools/launch.sh` / `DOTNET_GCgen0size=0x400000`) hit `36 ms` Gen1 pauses (`50–52 ms` frames) across London/Brussels on `Medium`; `SyncVisualsAndCameraAfterTick` runs visuals/FX/camera/weather on every `240 Hz` physics tick (2 bandits double `physics_ms/tick` `0.392 → 0.77 ms`, driving `4–8`-tick `70–100 ms` catch-up cascades); `StructureObstacleField.QueuePrewarm` only covers the player (`3 km`), so bandits/bullets entering un-prewarmed city cells trigger synchronous `Cell()` `File.ReadAllBytes` + `Decode` inside `_PhysicsProcess`; and `±120°` camera swings cause `6×–9×` draw-call swings (`170 → 1,734`) and `>2×` GPU swings (`3.7–8.7 ms` even on `Low` at 4K).

## Key Entry Points

- Streaming & GPU pacing: `game/scripts/World/StructureStreamer.cs`, `ForestStreamer.cs`, `TerrainWorld.cs`, `FarTerrainLod.cs`
- Shaders & quality presets: `game/assets/shaders/`, `game/scripts/GraphicsQualityModel.cs`
- Frame pacing (spec 0038): `game/scripts/Main.RenderPose.cs`, `game/scripts/FrameClockGovernor.cs`, `game/scripts/DisplayPacingApplier.cs`, `game/scripts/World/PacingTrace.cs`, `tools/pacing_bench.sh`, `tools/pacing_report.py`
- Detailed design: [`docs/architecture/rendering.md`](../architecture/rendering.md)

## Verification

- `./tools/run_gates.sh --jobs 2` (`--forests-test` requires bounded duration/route)
- London `High` (`--perf-trace` / telemetry) confirms zero stalls/hitches and `render-gpu p50 <= 4–5 ms`.
- `tools/pacing_bench.sh <out-dir>` (default matrix, `Ultra` and `High`, ~30 min) for anything that can change frame pacing; compare with `tools/pacing_report.py --table`.
