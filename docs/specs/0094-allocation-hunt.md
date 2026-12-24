# 0094 — Unwanted allocations in flight

**Status:** done, follow-ups open
**Updated:** 2026-12-24
**Area:** performance, streaming, structures, rendering, tools

> **Related:** [ADR-0007](../adr/0007-csharp-runtime.md),
> [spec 0042](0042-turn-fight-stutter-and-runtime-verdict.md),
> [spec 0089](0089-startup-load-time-optimization.md)

## Goal

Find and remove memory the game allocates without need in flight: managed garbage, buffers far larger
than their content, and native memory that is kept after its owner is gone.

## Method

`dotnet-trace` (AllocationTick) attached to the real game, plus heap dumps and Godot's own memory
counters. London, 500 m, Spitfire cockpit, `High`, 1080p, two bandits, one wingman, living world on;
flat and `--globe`.

## Findings and fixes

| Problem | Effect before | Fix |
| --- | --- | --- |
| `StructureObstacleField.EnsurePrewarmWorker` made a closure on entry, before its early return | 230–280 KB/s, half of the main thread's garbage | start code in a method of its own |
| Same trap in canopy, cloud map, imagery, terrain inset and chunk sampler code | 5–30 KB/s each | same |
| `Enum.CompareTo` in the roof sort (and the server's interest sort) boxes both sides | about 750 KB/s on workers | compare as bytes |
| Obstacle cells copied three to four times | about 1.6 MB/s on workers | one list, one exact array |
| 4,000 vertices reserved per bridge; roads of blocks counted before simplification | 278 MB for one city block | `BridgeVertexCapacity`, block roads / 3 |
| `GlobeContactSurface` dictionary grew to 4,096 patches per aircraft | 34 KB/s and 0.5 MB each | fixed 16 x 16 cache, same results |
| C# mesh wrappers kept vertex data after `QueueFree` | video buffers grew 926 to 1,268 MB in 3 min | `MeshRelease` |
| Road graph merge: three copies per file, lists that double | 0.5 GB of load garbage | one buffer per file, exact sizes |
| `gate_alloc` budget of 900 B hid the first problem (832 B) | recorded as a pass in specs 0078 and 0089 | 300 B, and a second run with the living world |

## Result

One run each; same flags, same machine.

| | Before | After |
| --- | ---: | ---: |
| Main thread, `--globe`, same 250 s of flight | 0.513 MB/s | 0.129 MB/s |
| Workers, `--globe`, same 250 s | 2.29 MB/s | 1.29 MB/s |
| GC pauses, `--globe`, same 250 s | 74 | 37 |
| Main thread, flat, 60 s | 0.513 MB/s | 0.340 MB/s |
| Workers, flat, 60 s | 5.32 MB/s | 3.51 MB/s |
| Managed heap at the hand-off, `--globe` | 2.94 GB | 2.20 GB |
| Process memory at the hand-off, `--globe` | 5.91 GB | 5.40 GB |
| Video buffers after 3 min, `--globe` | 1,268 MB | 893 MB |
| Main-thread garbage of the last 9 s of loading, flat | 1.80 GB | 1.28 GB |
| Allocation gate | 832 B/frame (with the closure) | 188 B/frame |

The flat traces were attached at slightly different moments, so their rows are less exact than the
globe rows. Single GC pauses are not shorter, only fewer. The frame rate did not change measurably.

## Remaining work

- [ ] `StartJob` allocates `ResidentRecordRef[]` on the main thread (10–37 KB/s); could move to the worker.
- [ ] Baked block quadrants still grow pooled lists on the main thread in the first minute (about 95 KB/s, flat).
- [ ] About 2,000 native resources and 0.6 GB of dead heap from loading stay until the first Gen2 in
      flight. One non-blocking Gen2 about 20 s after the hand-off frees them (call 0.7 ms); not done,
      because the pause on slower machines is unmeasured.
- Inherent, left alone: Godot's marshalling in `VolumetricCloudsCompositorEffect` (about 30 KB/s).

## Changelog

- 2026-12-24 — profiled, fixed, gate tightened.
