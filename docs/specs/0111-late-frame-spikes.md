# 0111 — Late frame spikes and the cost of air traffic

**Status:** done
**Updated:** 2026-12-25
**Area:** performance, rendering, living world, flight model, tools

> **Related:** [spec 0109](0109-aircraft-preload-stutter.md), [spec 0038](0038-cockpit-frame-pacing.md)

## Goal

Remove what spec 0109 left: frames of 25-44 ms at about 6.7 and 12.9 s of a flight, single frames of
53-91 ms without a cause, and the frame time that 14 traffic aircraft cost. Same pictures, same physics.

## Cause and solution

| Found | Solution |
| --- | --- |
| About 12.9 s: the first vehicle of a type in range loaded its model, read it back from the GPU and rebuilt it in one frame (19-62 ms) | All 26 road and rail models load in parallel behind the loading screen. Road, rail and ships share `VertexColorModelLoader` |
| About 6.7 s, globe only: `Airfield.ProjectRunway` read the runway meshes back and projected 11,000 vertices (12-15 ms) | A worker projects them before the first upload (`Airfield.Drape.cs`) |
| Every aircraft converted 14 points from earth to map coordinates per tick for the building collision test, also at 3,000 m | `IObstacleField.MayHitWithin`: one conversion, then a comparison with the known roof heights around the aircraft. It answers "no" only when no segment can hit |
| Every ground height query took a lock in `WaterwayData` | The tile cache is read without a lock |
| Nothing recorded whether the game had to wait for a CPU core | New trace column `cpu_queue_ms` (Linux) and hitch cause `cpu_queue` in `pacing_report.py` |

## Result

London, 500 m, Spitfire cockpit, two bandits, one wingman, living world on, 14 s, two runs each,
alternating between `main` and this branch. Frames from 0.5 s.

| | Before | After |
| --- | ---: | ---: |
| `--globe`, High, 1080p: mean frame | 13.4 / 13.5 ms | 10.6 / 10.4 ms |
| worst frame; frames over 25 ms | 31 / 36 ms; 8 / 6 | 22 / 22 ms; 0 / 0 |
| `--globe`, Ultra, 4K: mean frame | 17.1 / 17.4 ms | 16.5 / 16.6 ms |
| worst frame; frames over 25 ms | 43 / 40 ms; 15 / 17 | 32 / 28 ms; 8 / 7 |
| Flat map, High, 1080p: mean frame | 7.3 / 7.6 ms | 7.5 / 8.0 ms |
| worst frame | 32 / 27 ms | 20 / 19 ms |
| Traffic, per physics step, `--globe` | 1.39 ms | 0.89 ms |

- The flat map gains nothing in the mean, because it has no conversion to skip; 0.3 ms is the difference
  between two runs of the same build.
- 69 road, rail and ship meshes are bit-identical to the old ones. The vertices of 29 runway, apron and
  track meshes are equal; the normals differ by at most 0.03 degrees, because they are no longer quantised twice.
- `GlobeStructureObstacleTests` compares `MayHitWithin` with the real test for 4,000 segments at each of
  four places in Europe.

### Single frames of 53-91 ms

Not reproduced in 10 runs made for it, so the cause is not proven. What was measured: with 16 other busy
processes, frames of 60-190 ms appear and most of that time is spent waiting for a CPU core. One 48 ms frame
of an ordinary run had 14 ms of it. The long frames of spec 0109 were seen while another session was building
on the same computer. `cpu_queue_ms` now answers the question for the next one.

### `MergeTest`

The merged meshes were right and the test was out of date. It compared materials by instance, but every
aircraft has its own copies since the damage work, and it expected 0.7 rad for the Spitfire's split flaps,
which open 85 degrees. It passes again.

## Remaining work

- At 4K Ultra a type first met in flight still costs about 14 frames of about 30 ms, because every frame with
  a readback waits for the GPU. Mesh data stored next to the aircraft would avoid it, but makes the package
  larger. That needs an ADR and the owner's decision.
- `CheckForestCanopy` still looks up the ground height for every aircraft and tick.

## Changelog

- 2026-12-25 — measured, fixed.
