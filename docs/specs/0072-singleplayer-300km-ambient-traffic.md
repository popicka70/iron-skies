# 0072 — Singleplayer 300 km Ambient Multi-Domain Traffic

**Status:** done
**Updated:** 2026-12-22
**Area:** world, ai, vehicles, maritime, flight-model, rendering, tools, docs

> **Related:** [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md),
> [ADR-0032](../adr/0032-continental-railway-network.md),
> [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
> [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md),
> [Spec 0068](0068-realtime-multi-domain-ai-traffic.md),
> [Spec 0071](0071-advanced-damage-and-friendly-fire.md).

## Goal

Populate singleplayer free-flight and quick-start missions anywhere across Europe and North Africa (`~300 km` radius around the player's resolved spawn, flat UTM and `--globe`) with living, historically factioned (`FrontlineCatalog` + `MissionDate`), physically destructible multi-domain ambient traffic under `WorldTrafficDirector`: moving and parked road vehicles, station-to-station and yard-parked trains, continental maritime convoys/naval patrols/diving submarines and docked harbour vessels, and real 6-DOF ambient AI air traffic flying takeoffs, training circuits, point-to-point ferry legs, and landings — all at `0 B/tick` steady-state simulation allocation and `<= 0.5 ms` tick cost.

## Current state

Baseline audit of `main` (`d143ab63`):

- **Bootstrap & director:** `BuildLivingWorld()` runs in `Main.Bootstrap.cs` before `_geodeticSpawn` / `_sim` exist, uses `maxActors: 512` and `LivingWorldActiveRadiusM = 150 km`, and only seeds maritime actors. `WorldTrafficDirector.Tick` drives non-Road/non-Sea actors in straight lines and lacks zero-alloc pose/route/damage write-back APIs for external multi-edge route tables or flight planners.
- **Road & parked ground:** Zero moving or parked road vehicles exist in standard singleplayer (`GroundVehicleSim` is initialized with an empty road array and only supports a single contiguous route). Zero `.isrd` files are baked on disk despite 49 installed structure regions (`95,538` blocks, `6.6M+` roads, `648k` rail segments, `39,823` station buildings) and 16 ready ground-vehicle GLBs. Gun/cannon bullets are not forwarded to ground vehicles or trains.
- **Rail:** `rail_france_england.isrn` (`2.62 MiB`) covers Normandy/Brittany/S. England only; `Main.LivingWorld.Trains.cs` uses a stateless `45 km` random-walk bubble that calls `trains.Clear()` every `15 km` and picks faction via `lat >= 49.8` instead of `FrontlineCatalog`.
- **Maritime:** 19 Channel/Biscay lanes and 48 berths in 13 harbours work, but everywhere else across Europe/Mediterranean/North Africa/Black Sea has 0 berths and 6 legacy non-Channel lanes (`1003`, `2002`, `2003`, `3001`–`3004`) sit on dry land. `FrontlineCatalog` is unused, U-boats never crash-dive on hostile aircraft, demoted ships do not write pose back to `WorldTrafficDirector`, and 8 `vessels.json` archetypes lack `modelPath`.
- **Ambient AI air:** Zero singleplayer ambient AI air traffic exists despite 1,030 date-filtered airfields (`airfields.json`), 33 takeoff-verified aircraft with LODs, `AircraftVisibilityFx`, and `FleetContrailFx`. No AI pattern/landing autopilot exists yet.

## Requirements and constraints

- **300 km spawn-anywhere coverage:** Seed lazily after player spawn coordinates resolve (both flat UTM and `--globe`, re-scoping on `> 150 km` focus jump) using `FrontlineCatalog.ResolveFaction(MissionDate, lon, lat)` and active date filters across all 49 regions.
- **Five ambient domains:**
  1. *Moving road traffic:* multi-edge A* road routes (`RoadRoutePlanner` + `TrafficRouteTable`) between towns, railway stations, airfields, ports, and depots; draped on `RoadBed` (`spec 0070`); collapsed-bridge avoidance and hub dwells.
  2. *Moving rail traffic:* `RailRoutePlanner` routes between real stations/yards/ports (`ISRN` built from existing 49 structure packs + runtime fallback) with arrival dwells and persistent Tier-0 damage/derailment.
  3. *Parked ground & rail assets:* airfield apron/dispersal trucks/tankers/staff cars/SPAA clear of runways, station/port/town-verge vehicles verified dry (`NavigableWaterQuery`) and building-clear, plus idling/parked yard consists on rail sidings (`SpeedCmS == 0`, zero drift, fully destructible).
  4. *Maritime convoys, patrols & docked ships:* water-validated continental `maritime_ports.json`, fixed/expanded `maritime_lanes.json` and berths (`0` land violations, `0` overlapping berths), port turnarounds, offshore picket loops, U-boat crash-dive on hostile aircraft (`<= 7 km`, `depth >= 20 m`), and GLB coverage for all spawned archetypes.
  5. *Ambient AI air traffic:* `AirTrafficPlanner` (300 km point-to-point ferry/transport legs + rectangular training circuits) and `AirTrafficPilot` flying real 6-DOF `AircraftSimulator` through `Controls` (centerline-tracked takeoff, climb/gear/flap retraction, cruise, pattern, `3°` final, flare, touch-and-go or full-stop + apron vacate, automatic go-around), strict player runway deconfliction, and Tier-1 `AircraftVisibilityFx` horizon specks (`25–45 km`).
- **Director & performance invariants:** Keep `sizeof(TrafficActorRecord) == 64`, `double` + `DeterministicMath` only, `0 B/tick` steady-state simulation allocation (`AllocationProbe`), prewarmed visual/GLB pools before `CompactHeapForFlight()`, `MultiMesh <= 512` instances/pool, `<= 0.5 ms` SP tick budget, `<= 1,200` lines/file (`check_file_sizes.py`), Spec 0071 physical friendly fire and gun/bomb damage forwarding, bit-identical `check_takeoffs.py` (33 goldens), legacy test harnesses untouched, and `StructureCell` v2 / `NetProtocol.cs` untouched.

## File ownership across Waves 1–3

| Wave | Owner | Exclusive files |
| --- | --- | --- |
| **Wave 1** | `core-foundation` | `docs/specs/0072-singleplayer-300km-ambient-traffic.md`, `docs/specs/README.md`, `src/IronSkies.FlightModel/Traffic/TrafficActorRecord.cs`, `src/IronSkies.FlightModel/Traffic/WorldTrafficDirector.cs`, `tests/IronSkies.FlightModel.Tests/WorldTrafficDirectorTests.cs` |
| **Wave 2A** | Ground / Rail / Parked | `tools/mapgen/build_traffic_graphs_from_structures.py`, `tools/gen_export_presets.py`, `src/IronSkies.FlightModel/Traffic/RoadRoutePlanner.cs`, `src/IronSkies.FlightModel/Traffic/TrafficRouteTable.cs`, `src/IronSkies.FlightModel/Vehicles/GroundVehicleSim*.cs`, `src/IronSkies.FlightModel/Vehicles/TrainConsistSim.cs`, `game/scripts/World/StructureStreamer.TrafficExtract.cs`, `game/scripts/World/StructureStreamer.RoadRoute.cs`, `game/scripts/Main.LivingWorld.Roads.cs`, `game/scripts/Main.LivingWorld.Trains.cs`, `tests/IronSkies.FlightModel.Tests/RoadRoutePlannerTests.cs`, `tests/python/test_traffic_graphs_from_structures.py` |
| **Wave 2B** | AI Air Traffic | `src/IronSkies.FlightModel/Traffic/AirTrafficPlan.cs`, `src/IronSkies.FlightModel/Control/AirTrafficPilot.cs`, `game/scripts/Main.LivingWorld.Air.cs`, `tests/IronSkies.FlightModel.Tests/AirTrafficTests.cs` |
| **Wave 2C** | Maritime & Docked | `src/IronSkies.FlightModel/Traffic/MaritimePortCatalog.cs`, `src/IronSkies.FlightModel/Traffic/MaritimeLaneCatalog.cs`, `src/IronSkies.FlightModel/Vehicles/MaritimeRouteAutopilot.cs`, `tools/build_maritime_world.py`, `tools/check_maritime_lanes.py`, `game/assets/traffic/maritime_ports.json`, `game/assets/traffic/maritime_lanes.json`, `game/assets/traffic/maritime_berths.json`, `game/assets/vehicles/vessels.json`, `game/scripts/Main.LivingWorld.MaritimeSeeding.cs`, `game/scripts/Main.LivingWorld.Maritime.cs`, `game/scripts/World/MaritimeVesselRenderer.cs`, `game/scripts/World/LivingWorldCatalogs.cs` |
| **Wave 3** | Integration & QA | `game/scripts/Main.LivingWorld.cs`, `game/scripts/Main.PhysicsLoop.cs`, `game/scripts/Main.FrameLoop.cs`, `game/scripts/Main.RenderPose.cs`, `game/scripts/Main.ResetFlight.cs`, `game/scripts/Main.TestLivingWorld.cs`, `game/scripts/Main.LivingWorldShowcase*.cs`, `docs/wiki/*.md` |

## Plan

1. [x] **Wave 1 — Core director contract & Spec 0072:** Add `TrafficActorFlags.ExternalMacro` (bit 7 = `128`), `IsExternalMacro`/`IsParked`, O(1) zero-alloc ID lookup (`GetActorIndexById`/`FindActorIndex`), `TrySetActorPose`, `TrySetActorRouteState`, `TrySyncActorDamage`, `TrySetExternalMacro`, `TryGetActorHeadingRad`/`TryGetActorReverse`, and unit/allocation tests.
2. [x] **Wave 2A — Ground, rail & parked traffic:** Offline `ISRD`/`ISRN` extraction from 49 structure regions + runtime fallback, `RoadRoutePlanner`, `TrafficRouteTable`, multi-route + parked `GroundVehicleSim`, station-dwell `TrainConsistSim`, `Main.LivingWorld.Roads.cs`, and `WorldTrafficDirector`-backed `Main.LivingWorld.Trains.cs`.
3. [x] **Wave 2B — Ambient 6-DOF AI air traffic:** `AirTrafficPlan.cs` (300 km ferry legs + circuits + runway reservation), `AirTrafficPilot.cs` (takeoff, pattern, 3° final, flare, touch-and-go / full-stop + vacate, go-around), `Main.LivingWorld.Air.cs`, and full 6-DOF golden tests (`AirTrafficTests.cs`).
4. [x] **Wave 2C — Continental maritime & docked ships:** `MaritimePortCatalog`, water-verified continental `maritime_ports.json` / `maritime_lanes.json` / `maritime_berths.json` (`check_maritime_lanes.py` 0 violations across all regions), port turnarounds + U-boat crash-dive AI, `vessels.json` GLB coverage, and lazy 300 km `Main.LivingWorld.MaritimeSeeding.cs`.
5. [x] **Wave 3 — Runtime integration, gun strafing & verification:** Wire all three domains into `Main.LivingWorld.cs`, `Main.PhysicsLoop.cs` (`<= 1,200 L`), `Main.FrameLoop.cs`, `Main.RenderPose.cs`, `Main.ResetFlight.cs`, gun/cannon projectile forwarding, expanded `--living-world-test` across continental spawns, showcase camera modes (`road-traffic`, `med-maritime`, `air-traffic`), and local 49-region `.isrd`/`.isrn` bake (`422 MiB`).
6. [x] **Wave 4 — GPU visual verification, full gate sweep & merge:** Captured flat + `--globe` showcase clips (`road-traffic`, `med-maritime`, `air-traffic`, Berlin `france-trains`), fixed `--globe` focus, road sub-route window/reverse, near-spawn road/rail bias, `FindNearestNode` 4 km CSR spatial grid, `BridgeGeometry.SampleBridgeDeckTopElevation` bridge deck seating (`Z=25.3m -> 29.9m` on Berlin Spree truss bridge), and `road-traffic` rooftop clearance; verified all 5 screenshots clean, updated `docs/wiki/pitfalls-and-gotchas.md`, and passed full 14-check `tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_takeoffs.py
python3 tools/check_maritime_lanes.py -v
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --living-world-test
./tools/run_gates.sh --only alloc
./tools/run_gates.sh
```

- [x] Every unit test suite green (`3,627 / 3,627`) with `0 B/tick` `AllocationProbe` across `WorldTrafficDirector`, `RoadRoutePlanner`, `TrafficRouteTable`, `GroundVehicleSim`, `TrainConsistSim`, `MaritimeRouteAutopilot`, `AirTrafficPlanner`, and `AirTrafficPilot`.
- [x] `check_maritime_lanes.py` reports `0` violations across `63,003` samples (`88` continental ports, `118` lanes / `440` cruising vessels, `419` docked berths across `14` sea regions, `0` skipped lanes, `27/27` vessel GLBs).
- [x] Local regional traffic sidecars (`game/assets/terrain/*/traffic/{roads.isrd,rail.isrn}`, git-ignored) baked across all `49 / 49` structure regions (`422 MiB` total disk footprint; zero package size growth on Minimal builds).
- [x] `--living-world-test` PASS across continental road/parked (`16` ground GLBs, `5` ISRD probes / `266,291` edges, `0.0 m` parked drift, strafe+bomb kill propagation), continental rail (`5` ISRN probes / `3` non-FR/EN, `138,425` edges, `4,077` yards), continental maritime (Channel/Med/Tunisia/North Sea/Baltic + U-boat crash-dive), and 300 km 6-DOF air (`956` airfields, `5` probes / `550` plans, player runway exclusion, C-47 6-DOF takeoff, Spec 0071 damage).
- [x] Windowed GPU captures (`flock /tmp/iron-skies-gpu.lock`, `--globe`) visually inspected clean across `road_traffic_v3.png`, `road_traffic.png`, `med_maritime.png`, `air_traffic.png`, and `berlin_trains_v3.png`; normal SP locked `159–160 FPS` (`6.25 ms`, `0` GC pauses, `0` errors) and full `./tools/run_gates.sh` `14 / 14` PASS (`alloc avg_b_per_frame=862.8`).

## Risks and decisions

- **Single authority via `ExternalMacro`:** Adding `TrafficActorFlags.ExternalMacro = 1 << 7` (`128`) keeps `TrafficActorRecord` at exactly `64 B` and lets `WorldTrafficDirector` remain the sole authority for Tier 2/1/0 promotion, `+3 km` hysteresis, `>= 30 s` combat-free demotion, pool eviction, and permanent death while Road/Rail route tables and `AirTrafficPlanner` drive exact multi-edge or flight-plan poses.
- **No PBF re-download needed for continental roads/rails:** All 49 installed structure regions already contain era-filtered `1944` roads, bridges, rail lines, sidings, and `39,823` station buildings; compiling compact `ISRD`/`ISRN` sidecars from them avoids multi-gigabyte re-downloads while keeping `StructureCell` v2 untouched.
- **Bootstrap timing:** Deferring 300 km seeding until post-spawn focus resolution guarantees `--spawn-lat/--spawn-lon` and `--globe` spawns seed around the actual player location instead of `(0, 0)`.
- **SP Air Tier-0 CPU cap:** Cap simultaneous SP Tier-0 6-DOF ambient aircraft (`Low: 8`, `Medium: 14`, `High: 22`) while projecting up to `48–72` Tier-1 horizon silhouettes via `AircraftVisibilityFx` so SP stays comfortably within `<= 0.5 ms` per tick.
- **File-size headroom:** `Main.PhysicsLoop.cs` (`1,172 L`) is close to the `1,200 L` hard gate; Wave 3 must keep additions to single-line delegate calls into `Main.LivingWorld.*.cs`.

## Remaining work

- None. Spec 0072 is complete and verified across all 14 release gates and GPU visual captures; optional future polish (e.g., packing regional `.isrd`/`.isrn` into `world-structures.pck` on the next world-pack release) is tracked in the release-publish checklist.

## Changelog

- 2026-12-22 — Wave 1 foundation: created Spec 0072 and extended `TrafficActorRecord` (`ExternalMacro = 128`, `IsExternalMacro`, `IsParked`) + `WorldTrafficDirector` (O(1) ID lookup, zero-alloc pose/route/damage sync, and external-macro guard) with unit & `0 B/tick` allocation tests.
- 2026-12-22 — Wave 2A/2B/2C & Wave 3 integration: merged ground/rail/parked (`8086473a`), continental maritime (`1c333112`), and 6-DOF AI air traffic (`d767c6a1`); wired shared runtime glue (`Main.LivingWorld.cs`, `Main.PhysicsLoop.cs`, `Main.FrameLoop.cs`, `Main.RenderPose.cs`, `Main.ResetFlight.cs`, `LivingWorldCatalogs.cs`, `gen_export_presets.py`); fixed `frontlines.json` UK polygon precedence (`1940-Q2..1944-Q2`); baked all 49 regional `roads.isrd` + `rail.isrn` sidecars (`422 MiB`, git-ignored); added expanded `--living-world-test` (`Main.TestLivingWorld.Traffic.cs`) and `road-traffic`/`med-maritime`/`air-traffic` showcase cameras (`Main.LivingWorldShowcase.AirAndRoad.cs`).
- 2026-12-22 — Wave 4 verification & closeout (`89f5a9da`, `15dd0494`, `849be0a6`): fixed `--globe` player/aircraft focus coordinate passthrough, Tier-0 road sub-route window/reverse ordering, near-spawn road/rail bias + showcase cockpit guard, 4 km CSR spatial grid for `FindNearestNode`, and `BridgeGeometry.SampleBridgeDeckTopElevation` bridge deck seating for rail/road bridges; all 14 gates + `--living-world-test` + `--bombing-test` + 5/5 GPU visual captures PASS; updated `docs/wiki/pitfalls-and-gotchas.md` and closed Spec 0072.
- 2026-12-23 — Ground-traffic density, rolling bubble, right-hand lane & aerial readability pass (`5e295e88`, `3cc47538`): fixed coastal/frontline hub-pair starvation via pre-filtered destination candidates, explicit near/mid/far radial seeding rings, and zero-alloc `RoadRoutePlanner.TryWalkCorridor` multi-edge corridors (`ee-rakvere-airfield` moving road `33 -> 221`, Tier-0 moving `0/15 -> 73–77` on frame 1 via `WorldTrafficDirector.EvaluateTiersNow`, Normandy `39 -> 221`, rail `18 -> 36`); added bounded rolling local-bubble top-up (`TopUpLocalRoadTraffic`) recycling distant non-combat Tier-2 road actors with zero director pool growth and fixed the `150 km` rescope slot leak; sorted parked seeding nearest-first while reserving `>= 60%` of Tier-0 `RoadCap` for moving traffic; added `1.65 m` right-hand `LaneOffsetM` + Ring-1 corridor de-overlap/jitter so opposing convoys pass cleanly side-by-side without clipping; fixed double-darkened `GroundVehicleRenderer` fallback albedo, raised GLB `Lod1DistanceM` to `2400 m` (LOD2 to `6500 m`), and added speed-scaled earthy road dust trails (`0` extra draw calls, `0 B/frame`). Verified via GPU visual QA (Rakvere flat/aerial + Normandy flat/`--globe`) and full 14/14 gates (`3,627` unit tests, `alloc=862.8 B/frame`).
