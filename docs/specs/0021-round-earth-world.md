# 0021 — Round-Earth world

**Status:** active
**Updated:** 2026-12-05
**Area:** world, rendering, simulation boundary, tools

## Goal

Extend Europe through Romania, Crete and the eastern front without flat-map
scale stretch or theatre transitions. Preserve landing/contact precision and
regional assets. The two-region experiment tests Normandy and northern Italy;
it does not add new coverage or replace the default world.

## Current state

Theatre assets use EPSG:32630 offsets; see [0001](0001-continental-terrain.md)
for the height stack and [0010](0010-europe-structures.md) for the existing
2 km cells and 8 km blocks. Render rebasing uses a 4 km cell. The far terrain
and water use visual curvature but simulation and map queries are planar.

## Requirements and constraints

- `--globe` is opt-in until flat **and** globe gates pass. Do not alter flight-model
  physics, existing region data, its installed bundles, or take-off goldens.
- Adopt [ADR-0014](../adr/0014-round-earth-world.md): WGS84 ECEF doubles for state,
  local-level doubles at the flight-model boundary, camera-cell tangent floats
  for rendering. Convert orthometric GLO-30 EGM2008 heights with `h = H + N`
  before authoritative placement. An experiment using `N = 0` is not valid
  datum evidence and must not ship as a replacement.
- No full world rebuild, new networking protocol, campaign, or replay conversion
  in the experiment. Do not conflate grid north, true north and magnetic north.

## Plan

| Step | Work | Acceptance |
| --- | --- | --- |
| 1 — in progress | Pure geodesy and two-region placement/route probe | Compare with PROJ; report similarity residuals and adjacent-edge gaps in mm for actual unit sizes and bounds. |
| 2 | Opt-in terrain and structure placement; preserve source imagery coordinates; replace visual curvature on migrated geometry | Compare identical Normandy/Milan autopilot routes, cell commit and frame p50/p95, four matched captures plus 8 km horizon; no precision jump at cell shifts. |
| 3 | ECEF state bridge, local-level flight/ground queries and runway plane | Preserve body-frame model; transform pose, velocity, wind and contact; measure re-anchor error; report Normandy take-off distance/tick vs flat. |
| 4 | Tiled geodetic height/imagery, water, forests, OSM, structures and obstruction queries | Common edges, bounded caches, full eastern coverage; use exact edges for continuous roads/water; check offsets and datum per source; retain current mapgen inputs. |
| 5 | Geodesic AI/navigation, waypoints, missions/spawns, map/HUD/compass | Geodesic distance and bearings on WGS84, local true north for instruments; end-to-end Normandy–Milan route and scenario conversions. |
| 6 | Version multiplayer snapshots, telemetry, replays and metadata/tooling | ECEF references/quantisation and frame tags; reject mixed protocols, play legacy recordings, deterministic replay/hash per mode, isolated two-client headless run. |
| 7 | Release gates and default decision | Validate all aircraft, terrains, seasons, starts and platforms; compare memory/frame budgets, contact and origin shifts; no default flip without review. |

## Acceptance and verification

Run `tools/run_gates.sh` in default flat mode and retain the existing take-off
hashes. On the globe path record projection references, max/mean edge and
vertex errors, content load/commit and frame timings, great-circle flight
continuity, and a datum-labelled take-off comparison. Capture matched views
in isolated user data, downscale to ≤1200 px before inspection, and keep
images/logs in lane scratch.

## Risks and decisions

A similarity is a first-order approximation: variation in grid scale and
convergence and Earth sagitta produce second-order errors. Small horizontal
relative error is not a seam guarantee, particularly for roads or water.
Distinguish data tiles from render meshes: a large UTM raster can continue to
supply height samples after its geometry is split. Independently agree on
vertical reference and surface normals before measuring ground handling.
Pose and velocity must be transformed together; subtracting an origin
without rotating the basis is not a re-anchor.

## Findings

Pending measurements.

## Remaining work

Complete the two-region experiment before choosing the edge and data paging
strategy. Do not enable globe by default.

## Changelog

- 2026-12-05 — this change — Record the owner decision and prototype gates.
