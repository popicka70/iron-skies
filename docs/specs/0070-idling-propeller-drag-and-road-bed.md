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

## Remaining work

- [ ] A *dead* engine still uses the plain 0.12 coefficient without the friction limit, so at high
  speed it drags more than an idling one. Changing it moves the engine-out validation figures.
- [ ] The displayed rpm follows the throttle only; a real governor would hold rpm in a dive.
- [ ] Convoy vehicles stand at raw ground height (`GroundVehicleSim.SampleDeckOrGround`), not on the
  road surface, so their wheels can be slightly sunk; in showcase clip 03 several stand off the road.
- [ ] Where a road crosses a stream without a mapped bridge it still dips below the water (at most
  0.1 % of the road surface in the places measured).
- [ ] Some roads have short holes in the line data, for example 25 m near 4475, -4915.

## Changelog

- 2026-12-22 — Implemented on `feature/0070-road-bed-prop-drag`.
