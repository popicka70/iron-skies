# 0070 — Idling propeller drag and road bed

**Status:** done
**Updated:** 2026-12-22
**Area:** flight model, world

> **Related:** [spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [ADR-0012](../adr/0012-multi-engine-propulsion.md).

## Goal

Two follow-ups from spec 0069 that the owner asked for on 2026-12-22: a closed throttle must slow the
aircraft, and roads must stop sinking into the ground.

## Idling propeller drag

`EngineModel.IdlingPropellerDragN`, applied by `AircraftSimulator` along the thrust axis:

- `0.12 * q * disc area`, the ADR-0012 windmill coefficient. [NACA TR 464](https://ntrs.nasa.gov/api/citations/19930091538/downloads/19930091538.pdf)
  (Hartman 1933, fig. 4) measures 0.07-0.09 for two blades in fine pitch; more blades give more.
- Factor `1 - (20 / V)^3`: none below 20 m/s, where an idling propeller neither pulls nor drags
  (`V = 1.1 n D`). It matches the throttled-engine column of the TR 464 table.
- At speed the governor coarsens the blades, so the drag power cannot exceed what the engine absorbs:
  13 % of rated power (Merlin and V-1710 friction and pumping, about 210 hp at 3,000 rpm,
  [analysis](https://enginehistory.org/members/articles/ACEnginePerfAnalysisR-R.shtml)) through a
  turbine efficiency of 0.6 (estimate).
- It fades to zero as engine power replaces that friction (13 % of rated power).

| Measure | Before | After |
|---|---|---|
| Power-off L/D at 80 m/s: Spitfire IX / Bf 109 G-6 / P-51D / B-17G | 7.9 / 8.2 / 12.5 / 8.4 | 4.4 / 4.8 / 6.1 / 6.3 |
| Unbraked runway roll-out from 40 m/s: B-25J / Spitfire IX / Lancaster | 1,608 / 929 / 1,671 m | 1,467 / 851 / 1,504 m |
| Take-off goldens (33 aircraft) | – | bit-identical |
| Jets and the Me 163 | – | unchanged |

No measured power-off glide for these types was found; the glide figures are model output.

## Road bed

Roads used the terrain height at the centre line every 25 m, simplified by up to 0.15 m, with
0.08-0.20 m of clearance. `RoadBed` puts each road *edge* on the drawn triangles (`DrawnTerrain`,
shared with `RailBed`), with samples where the road crosses a triangle edge. A road leans with the
ground because, unlike a railway, it has no embankment to hide a gap. Junction aprons, level-crossing
ramps and bridge ends use the same surface.

| Road surface below the drawn ground, full detail | Before | After |
|---|---|---|
| France, near cells / far blocks | 16.6 % / 16.0 % | 0.01 % / 0.03 % |
| England, near cells / far blocks | 21.3 % / 21.7 % | 0.00 % / 0.01 % |

Three more globe places and the flat map also pass. The median road surface is 0.11 m above the drawn
ground. About 1 % stands metres higher, as before: beside waterways the terrain *mesh* is cut up to
6 m below the real ground (`WaterwayData.MaxBankShoulder`) so banks do not poke through the water.
Roads keep the real ground height there, or quayside roads would be under water.

Cost over London at 1080p High (two runs each): frame p50 5.70 to 5.79 ms, p99 9.0 to 9.15 ms; road
vertices up 1.5-2 times; a cell commits about 22 ms later, inside the same per-frame budget.
`--rail-bed-check` now measures roads, far blocks, height above ground and build time as well.

Two tests failed at random in the gate and were made stable without touching their limits:
`LearnedPilotTests` runs in a non-parallel collection, and the store detonation test uses
`AllocationProbe`.

## Stream crossings

A terrain corner in a stream took the road down to the stream bed. Now `DrawnTerrain` counts corners in
mapped water (`IMappedWater`: permanent water only, no floods) at the water surface, for roads and
rails. A road over water without a mapped bridge stays 0.9 m clear of it, with ramps of at most 10 %,
and is drawn as a slab. Beside water, side walls (`StructureNetwork.RoadWalls`) close the gap wherever
the road stands more than 0.5 m above the drawn ground. In six places on the globe, road and rail
samples below water fell from 3,272 to 1. Roads near water take longer to build, up to
about twice, so road and rail geometry is now built on the streaming worker; only bridges, which show
live damage, stay on the main thread. Trains remember which track sections are near water.

Measured over London (45 s, High, 1080p, before -> after): main-thread work per cell 102 -> 72 ms
(p50), worker 88 -> 123 ms, frame time p50 5.75 -> 5.78 ms, p95 8.2 -> 8.4-8.5 ms. The remaining
0.2-0.3 ms at p95 is mostly the water check for trains beside rivers.

## Road convoys

Only the showcase has road convoys; normal play starts `GroundVehicleSim` with no roads. The convoy
showcase drove along an invented straight line that crossed a real road at an angle. Now
`StructureStreamer.TryBuildRoadRoute` picks the nearest mapped road in open country, and `RoadRoute`
builds the route from the same draped and simplified points as the road mesh, so wheels meet the
surface; vehicles on the verge stand on the drawn terrain. Spacing, steering and scatter now work along
the whole route instead of one edge. Soft vehicles still leave the road under attack (spec 0063).
The scene also keeps full terrain detail under its camera, which had hidden 18 m of road.

## Remaining work

- [ ] A *dead* engine still uses the plain 0.12 coefficient without the friction limit, so at high
  speed it drags more than an idling one. Changing it moves the engine-out validation figures.
- [ ] The displayed rpm follows the throttle only; a real governor would hold rpm in a dive.
- [ ] Some roads have short holes in the line data, for example 25 m near 4475, -4915.

## Changelog

- 2026-12-22 — Implemented on `feature/0070-road-bed-prop-drag`.
- 2026-12-22 — Stream crossings and road convoys on `feature/0070-convoys-and-stream-crossings`.
