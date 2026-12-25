# 0112 — Local aircraft mesh cache

**Status:** done
**Updated:** 2026-12-25
**Area:** performance, rendering, menu

> **Related:** [spec 0109](0109-aircraft-preload-stutter.md), [spec 0111](0111-late-frame-spikes.md),
> [ADR-0013](../adr/0013-content-distribution.md)

## Goal

An aircraft type first met in flight must not wait for the GPU at 4K Ultra, and the download must not grow.

## Solution

The preload reads every mesh surface of a type back from the GPU, up to 477 for one type. The result depends
only on the model, so the game keeps it on disk and makes it itself; nothing is distributed.

- **`AircraftMeshCache`:** one file per type in `user://cache/aircraft-mesh/`. The preload reads it on a worker
  and skips the readback. Without a valid file it works as before and then writes the file.
- **`AircraftMeshCacheBuilder`:** makes the missing files while the player is in the menu, 3 ms a frame.
  Leaving the menu stops it; the next visit goes on.
- **`ArrayCacheFile`:** the file format, free of the engine. The key is a hash of the imported models, so a new
  model or new import settings make a new file. A checksum finds damage. Every problem means "not cached".
- `--no-mesh-cache` turns it off for comparisons. The folder may be deleted at any time.

## Result

RX 9070 XT, London, `--globe`, Ultra, 4K. One type requested 6 s into the flight; frames until it is ready, three
runs each.

| | Without cache | With cache |
| --- | ---: | ---: |
| B-24J: readbacks | 477 in about 31 frames | 0 |
| frames over 25 ms | 19 / 23 / 23 | 3 / 3 / 2 |
| time until ready | 1.9 s | 1.1 s |
| Lancaster B.I: readbacks | 196 in 14 frames | 0 |
| frames over 25 ms | 9 / 7 / 9 | 3 / 2 / 2 |
| time until ready | 1.3 s | 1.0 s |

- All 33 types: 58 MB on disk, made in 29 s in the menu (1080p window), 8 of about 4,500 frames over 25 ms, at
  most 220 MB more video memory while it runs.
- The cached surfaces of all 33 types are bit-identical to a new readback. A damaged file was found and made again.
- Checked in an exported Linux build (models inside the pack): all 33 files are made, and the next start keeps them.
- The time of the loading screen does not change measurably.

### The single frames of 53-91 ms (spec 0111)

They came back during these measurements, and `cpu_queue_ms` explains them. While another program ran a test
suite on about ten cores, the mean of the frames over 40 ms was 56-58 ms, and the main thread waited 21-23 ms
of it for a CPU core. The physics steps that have to catch up make up much of the rest. The runs were repeated
without the other program and had none.

## Remaining work

- Two or three frames of 26-42 ms per type remain. They come about 0.7-0.9 s after the request, before the
  preload does its own work, with and without the cache: Godot's loading of the files, probably the upload of
  the large textures. Not investigated.

## Changelog

- 2026-12-25 — tested with one type, then built for all.
