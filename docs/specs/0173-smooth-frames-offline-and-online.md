# 0173 — Smooth frames offline and online

**Status:** done
**Updated:** 2026-12-31
**Area:** performance, rendering, living world, multiplayer, tools

> **Related:** [spec 0111](0111-late-frame-spikes.md), [spec 0112](0112-local-aircraft-mesh-cache.md), [spec 0137](0137-online-multiplayer-smoothness-and-reconciliation.md)

## Goal

No stutter and the highest frame rate the picture allows, in single flights and online. Prove that a bad
network cannot cause long frames. Same pictures, same physics, same wire protocol.

## Cause and solution

| Found | Solution |
| --- | --- |
| A ground photograph of 4096 x 4096 went up from the main thread: one frame of 35-45 ms. From a worker still 22 ms, because the card waits for every upload of a frame before it draws | `SlicedTexture`: a worker sends 4 MB a frame and the card joins the pieces. Used for photographs of regions and airfields and for the globe atlases |
| Water tiles of 8 km were read from disk on the main thread, for tunnel portals up to 75 km away (16-18 ms) and for the route of a vehicle that comes into range (9-13 ms) | Portals (to 30 km) and routes are laid on workers. A vehicle or train waits as a distant record until its ground is loaded, at most about 2 s |
| Such a burst of far queries pushed the tiles under the aircraft out of the cache, and the next frame read them again. The height caches renewed the age of a tile only every 256 loads | All three caches drop the tile that is unused the longest |
| The runtime compiled methods at their first call: 88 at the first hit on the own aircraft (6 ms), 99 at the first radio packet (5 ms) | `JitWarmup` compiles all 45,000 methods on three workers at launch, in 0.8 s. Not on the server, where it would cost 80 MB |
| The shader of the hit marks compiled at the first hit (21 ms) | Part of the prewarm behind the loading screen, now also online |
| A traffic aircraft that came into range was put together in one frame (7 ms) although its meshes were in memory | One build stage a frame |

## Result

Ryzen 7 9700X, RX 9070 XT, 3840 x 2160, `Ultra` unless noted, VSync off, 20 s each. A hitch is a frame
longer than 1.5 times the median and at least 4 ms above it.

| Flight | Worst frame before | after | Hitches before | after | Frame rate after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Monte Cassino, building cumulus | 45.0 ms | 20.6 ms | 5 | 1 | 107 |
| Tatra, 900 m, sideways | 18.1 ms | 10.0 ms | 5 | 0 | 123 |
| Turning fight over London | 29.3 ms | 15.1 ms | 1 | 0 | 95 |
| London, sideways | 13.5 ms | 13.0 ms | 0 | 0 | 104 |
| London, sideways, `High` | 9.8 ms | 8.5 ms | 1 | 0 | 180 |
| London, storm | 26.4 ms (other work on the computer) | 15.9 ms | 11 | 0 | 94 |
| Bomber interception | 13.0 ms | 10.7 ms | 3 | 0 | 123 |
| Strike | 12.5 ms | 15.2 ms | 0 | 1 | 114 |
| Caen with flak | 15.8 ms | 15.0 ms | 1 | 0 | 98 |
| Monte Cassino on the globe | not measured | 12.6 ms | - | 0 | 104 |

- The 20.6 ms frame at Monte Cassino had 10.6 ms of `cpu_queue_ms`: the main thread waited for a core. An
  earlier run with the same fixes had 13.5 ms and no hitch.
- Full screen with VSync at 60 Hz, 40 s at Monte Cassino: 60.0 frames a second, no hitch.
- Pictures with and without slices have the same mean and deviation to 0.01 of 255.
- Traffic with and without the background loading: the same numbers over London, and over the Tatra at most
  3 vehicles of 68 fewer in 2 of 14 samples, because they arrive up to 2 s later.

### Online

`tools/online_pacing_bench.sh`, Normandy operation, 4K `Ultra`, 40 s, one bot, after the merge of real air
traffic models (pull request 244). Before: 25 s without those models.

| Connection | p99 before | p99 after | Worst frame before | after | Hitches before | after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LAN | 11.5 ms | 11.4 ms | 27.8 ms | 15.0 ms | 11 | 1 |
| 20 ms each way, 0.5 % loss | not measured | 11.2 ms | - | 13.5 ms | - | 0 |
| 45 ms, 20 ms jitter, 3 % loss, 200 ms stalls | not measured | 11.3 ms | - | 18.4 ms | - | 1 |

Network quality does not reach the frame time. The remaining long frames contain a garbage collection of
6-7 ms. The server used 5.0 ms of the 33.3 ms of a tick on one core, 5.6 ms with seven players connected.

### Where the graphics card spends an `Ultra` frame

London sideways, 9.1 ms (`tools/gpu_attribution.sh sweep`): ambient occlusion and indirect light 2.65 ms
together, buildings 2.1 ms, MSAA 4x 1.8 ms (FXAA costs 0.1 ms), shadows 0.7 ms, glow 0.6 ms. Clouds, fog,
forests and rain are below 0.1 ms there. Everything that saves time changes the picture, so `Ultra`
stays as it is; `High` gives 72 % more frames.

## Tried and dropped

- **Server garbage collection** (`DOTNET_gcServer=1`, four heaps): no pause for 80 s, then one of 53 ms.
- **Lower priority for loader threads** (`nice 10`, `SCHED_IDLE`): .NET ignores `Thread.Priority` on Linux, but
  three runs each showed no fewer waits for a core.

## Remaining work

- Garbage collections of 2-7 ms every few seconds. Over London about 60 % of the allocations come from
  `structures-io` (3 MB/s), most of them vertex arrays; Godot needs arrays of the exact length, so a pool by
  length is the likely way. Recorded in the [roadmap](../ROADMAP.md).
