---
updated: 2026-12-12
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
---

# Rendering, Frame Pacing & London High Budgets

Streaming, GPU Early-Z, shader material consolidation, and GC-elimination rules learned across specs 0029–0033.

## Non-Negotiable Invariants

- **Zero per-frame LOH or scene-graph hitches:** Streamed structures, forests, landmarks, waterways, terrain chunks, and obstacle prewarm work run asynchronously off the main thread; pool scratch lists and decompression/rasterization buffers (`ArrayPool<byte>` / value structs) so GC Gen2/LOH bursts never cause multi-ms hitches.
- **Early-Z opaque rendering:** Opaque buildings/L2 blocks must use opaque shaders (`structure_block_opaque.gdshader` — zero `ALPHA_SCISSOR` / `discard` on opaque geometry) with canonical clockwise `cull_back` winding and `GIMode.Disabled` across world meshes. Never enable SDFGI on the `High` quality preset.
- **Bounded material count:** Consolidated landmark/building packs prewarm a small shared `ShaderMaterial` set cleanly at startup instead of compiling pipeline variants mid-flight.
- **16 km floating origin & staggered evictions:** Keep `RenderOrigin` cell rebases spaced cleanly (`16 km`) and stagger chunk/tile evictions per frame.

## Owner Feedback & Lessons Learned

- **London/Prague sideways-look stutter diagnosis (specs 0029–0033):** Flying low over Prague/London looking 90° sideways initially produced severe periodic frame stalls and >14 ms GPU times caused by synchronous GLB landmark instantiation, main-thread `StructureObstacleField` prewarm at 2 km cells, LOH `61 MB` `ForestStreamer` gzip/raster allocations, un-culled building draw counts, and `High` SDFGI / oversize 5 km shadow cascades.
- **Carpathians 4K landscape stutter fixes:** Heavily forested Carpathian tiles contain single polygons with up to 60.5k vertices, and 4K storm flights hit volumetric cloud scaling + per-frame `RDUniform`/`RDFramebufferPass` GC pressure plus 122 MB synchronous mountain patch reads. Fixed via 64 m Y-banded `PolygonEdgeIndex` (`ForestTileData.cs`), background `ForestStreamer` Near/Mid placement workers + pooled `MultiMesh.Buffer` bulk uploads + `DecodePool` + reused canopy `Image`, cached RIDs + longest-edge cap (`960 px` `High` via `VolumetricCloudModel.ComputeLowResolution`) in `VolumetricCloudsCompositorEffect`, async `MountainPatchManager` loading, and `lod == 0` mountain chunk shadow casting (4K High `carpathians-west` sideways landscape `mean`: `12.19 -> 10.14 ms`, `p99`: `13.45 -> 11.30 ms`, `spawn streamers`: `6,956 -> 1,490 ms`, `forestWorkFrames`: `~1,700–4,100 -> 91`).
- **Sideways-look benchmark discipline:** Always benchmark London and high-relief theatres on `High` (`1600x900` and `3840x2160`) in BOTH Chase Forward AND **Cockpit Sideways `90°` looking at the landscape** (`--look-yaw -1.5708 --look-pitch -0.18` radians, NOT degrees and never angled up at empty sky!) over 15–60 s runs, measuring `render-gpu p50`, `frame p99`, draw calls, stalls, and GC pauses. `--benchmark` automatically locks camera look against live HOTAS/OpenTrack/mouse input; capture and inspect a verification screenshot whenever setting up new benchmark routes to confirm landscape framing.
- **CPU-side constant pre-linearization:** Pre-linearizing structure palette/material colours on CPU eliminated repeated pow/sRGB work inside hot fragment shaders (`structure_common.gdshaderinc`).

## Key Entry Points

- Streaming & GPU pacing: `game/scripts/World/StructureStreamer.cs`, `ForestStreamer.cs`, `TerrainWorld.cs`, `FarTerrainLod.cs`
- Shaders & quality presets: `game/assets/shaders/`, `game/scripts/GraphicsQualityModel.cs`
- Detailed design: [`docs/architecture/rendering.md`](../architecture/rendering.md)

## Verification

- `./tools/run_gates.sh --jobs 2` (`--forests-test` requires bounded duration/route)
- London `High` (`--perf-trace` / telemetry) confirms zero stalls/hitches and `render-gpu p50 <= 4–5 ms`.
