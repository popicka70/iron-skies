# 0109 — Aircraft preload stutter at the start of a flight

**Status:** done
**Updated:** 2026-12-25
**Area:** performance, rendering, living world, multiplayer

> **Related:** [ADR-0044](../adr/0044-startup-load-time-architecture.md),
> [spec 0094](0094-allocation-hunt.md)

## Goal

No frames of 40-150 ms in the first seconds of flight, when the types of the air traffic near the spawn are
prepared and the first aircraft appear. No longer loading, and the same pictures.

## Cause

| Work, all on the main thread | Cost |
| --- | ---: |
| `Mesh.SurfaceGetArrays`: up to 170 reads per type. It is a GPU readback; the first one in a frame also waits for the GPU (3-8 ms at 1080p, about 20 ms at 4K Ultra) | 26-47 ms per type |
| Vertex arithmetic of the merged meshes | 10-25 ms per type |
| Wheels measured twice more for every aircraft, with readbacks | 7-14 ms per aircraft |
| Trim of the new aircraft (`AirborneSpawnTrimmer`) | 10-58 ms per aircraft |
| Runway grading and the first terrain query | about 24 ms per aircraft |
| Obstacle cells of a new area, read by the first physics step | 17-50 ms per area |

## Solution

- **Near the spawn: behind the loading screen.** All types in range are loaded in parallel
  (`AircraftVisual.FinishAsyncPreloads`), and every aircraft in range is made there.
- **Later in the flight: spread over frames.** `AircraftVisual.StepAsyncPreload` reads meshes for 3 ms a
  frame, counted from the second read because the first one only waits. Merging runs on a worker
  (`MergedMeshPlan`), and the build has five stages, one per frame.
- **New aircraft:** `AirPromotion` grades, places and trims on a worker, with
  `AircraftSimulator.ObstacleCheckSuspended`, because the obstacle field belongs to the main thread. The
  aircraft appears once its obstacle cells are loaded (`StructureObstacleField.IsPrewarmed`), or after 2 s.
- **Nothing is read twice:** `MeshReadback`, `TyreContactProbe`, and caches for propeller radius and bomb bay.
- **Multiplayer** uses the same preload for types that are announced by the server.
- The collection of [spec 0094](0094-allocation-hunt.md) runs 0.5 s after the hand-off instead of 5 s. It
  frees the same number of resources (about 1,300).

## Result

London, 500 m, Spitfire cockpit, two bandits, one wingman, living world on. First number: the worst frame
from 0.5 to 6 s. Second: frames over 30 ms in that time.

| | Before | After |
| --- | ---: | ---: |
| `--globe`, High, 1080p (two runs each) | 157 / 149 ms; 12 / 11 | 33 / 28 ms; 1 / 0 |
| `--globe`, Ultra, 4K (one run each) | 168 ms; 12 | 32 ms; 1 |
| Flat map, High, 1080p (one run each) | 97 ms; 6 | 31 ms; 1 |
| All types forced through the in-flight way, `--globe`, 1080p (two runs) | - | 30 / 27 ms; 0 / 0 |
| Hand-off, `--globe` | 14.6 / 14.7 s | 14.5 / 14.6 s |

- 14 aircraft fly from the first frame instead of 4, so the median frame from 0.5 to 6 s went from 10.6 to
  about 12.7 ms at 1080p. It is the load that used to be reached a few seconds later.
- Gallery, 297 pictures of 33 aircraft: 284 identical, the largest mean difference of the others is 0.0002
  of 255. Two runs of the old build differ in 9 pictures. Triangles and surfaces of `MergeTest` are the same.
- Two of six runs of an earlier build had single frames of 53-91 ms, waiting outside the game's own code.
  The three runs of the final build with the living world at London had none.

## Remaining work

None planned. Known:

- At 4K Ultra a type first met in flight still costs about 14 frames of about 30 ms, because every frame with
  a readback waits for the GPU. Only mesh data stored with the aircraft would avoid it.
- Frames of 25-44 ms at about 6.7 and 12.9 s are not from aircraft; they were there before.
- `MergeTest` reports `MISMATCH` for all six types and `FAIL` for the Spitfire's moving parts. The same on
  `main` before this work. It is not part of the gate.

## Changelog

- 2026-12-25 — measured, fixed.
