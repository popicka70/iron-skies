# 0068 — Real-Time Multi-Domain AI Traffic Director

**Status:** active
**Updated:** 2026-12-20
**Area:** world, ai, vehicles, maritime, net, performance, tools

> **Related:** [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [ADR-0001](../adr/0001-engine-and-language.md),
> [ADR-0002](../adr/0002-flight-model.md),
> [ADR-0004](../adr/0004-networking.md),
> [ADR-0006](../adr/0006-floating-origin.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md),
> [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md),
> [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md),
> [ADR-0032](../adr/0032-continental-railway-network.md),
> [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
> [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md).

## Goal

Build the engine-free deterministic multi-domain continental traffic simulation (`WorldTrafficDirector`), offline/runtime sidecar route-graph codecs (`ISRD` v1 roads with canonical bridge IDs, `ISML` v1 maritime/inland-waterway lanes), quarterly `1940–1945` historical frontline faction resolver (`FrontlineCatalog` + `frontlines.json`), and isolated ENet Channel 3 wire codec (`EntityNetProtocol`, types `34..38`) with hard per-peer token-bucket scheduling (`EntityInterestScheduler`, `<= 6 KB/s` nominal / `10 KB/s` burst) — keeping `StructureCell.FormatVersion = 2`, `NetProtocol.cs`, and `NetworkServer.cs` untouched.

## Current state

- `game/assets/airfields/airfields.json` (~1,030 airfields) and `src/IronSkies.FlightModel/World/MissionDate.cs` already provide mission-date-filtered bases.
- `src/IronSkies.FlightModel/World/BridgeGeometry.cs` defines canonical `ComputeCellBridgeId` (`0xB000_0000_0000_0000UL` namespace) for zero-rebuild bridge coupling.
- `src/IronSkies.FlightModel/Net/DestructionNetProtocol.cs` (`Channel 2`, `18..25`, `<= 1,100 B/packet`) and `DestructionInterestScheduler.cs` establish the MTU-safe token-bucket pattern.
- No continental traffic director, `ISRD` v1 road graph, `ISML` v1 maritime catalog, frontline catalog, or Channel 3 entity protocol exists yet.

## Exact File Ownership

- `docs/specs/0068-realtime-multi-domain-ai-traffic.md` (this spec)
- `src/IronSkies.FlightModel/Traffic/TrafficActorRecord.cs` (64 B value struct + domain/faction/tier/density enums)
- `src/IronSkies.FlightModel/Traffic/WorldTrafficDirector.cs` (three-tier bubble promotion, hysteresis, demotion, permanent death, preallocated pools)
- `src/IronSkies.FlightModel/Traffic/RoadNetworkGraph.cs` (`ISRD` v1 binary reader/writer + `BridgeStructureId` cuts + CSR adjacency)
- `src/IronSkies.FlightModel/Traffic/MaritimeLaneCatalog.cs` (`ISML` v1 binary codec + JSON catalog loader for coastal/river lanes & vessel rosters)
- `src/IronSkies.FlightModel/Traffic/FrontlineCatalog.cs` (quarterly `1940–1945` polygon faction resolver, zero-alloc point-in-polygon)
- `src/IronSkies.FlightModel/Net/EntityNetProtocol.cs` (Channel 3, message types `34..38`, `<= 1,100 B/packet`)
- `src/IronSkies.FlightModel/Net/EntityInterestScheduler.cs` (distance-tiered `5 / 1–2 / 0.5 Hz`, `<= 6 KB/s` nominal / `10 KB/s` burst)
- `game/assets/traffic/frontlines.json` (1940–1945 quarterly Europe & North Africa polygons)
- `game/assets/traffic/maritime_lanes.json` (coastal convoy, U-boat patrol, and major river barge lanes)
- `tools/mapgen/build_road_network.py` (offline OSM -> `ISRD` v1 generator reusing `structures_common.py` UTM 30N origin)
- `tests/python/test_road_network.py` (Python unit test for `build_road_network.py` & `ISRD` v1 codec)
- `tests/IronSkies.FlightModel.Tests/WorldTrafficDirectorTests.cs`
- `tests/IronSkies.FlightModel.Tests/EntityNetProtocolTests.cs`

## Binary & JSON Schemas

### `TrafficActorRecord` (`64` bytes, `[StructLayout(LayoutKind.Explicit, Size = 64)]`)

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| `0` | `8` | `ActorId` (`ulong`) | Deterministic session-unique ID |
| `8` | `4` | `RouteId` (`uint`) | Index/ID into `ISRD`, `ISRN`, `ISML`, or air corridor table |
| `12` | `4` | `ArchetypeId` (`uint`) | Data catalog archetype hash/index |
| `16` | `8` | `ProgressMeters` (`double`) | Arc-length position along assigned route |
| `24` | `8` | `EastMeters` (`double`) | Current theatre-local east coordinate (or WGS84 X proxy) |
| `32` | `8` | `NorthMeters` (`double`) | Current theatre-local north coordinate |
| `40` | `4` | `AltitudeMeters` (`int`) | MSL altitude (or negative depth proxy) |
| `44` | `4` | `SpeedMs` (`int`) | Quantized speed (`0.01 m/s` units) |
| `48` | `4` | `DepartureTick` (`uint`) | Session tick when scheduled departure began |
| `52` | `4` | `LastCombatTick` (`uint`) | Last tick involved in combat (`0` if never) |
| `56` | `2` | `AliveMask` (`ushort`) | Bitmask of surviving sub-elements (cars/members/compartments) |
| `58` | `2` | `DamageSummary` (`ushort`) | Packed damage/flood/fuel/fire summary |
| `60` | `1` | `Domain` (`byte`) | `Air=0`, `Road=1`, `Rail=2`, `Sea=3` |
| `61` | `1` | `Faction` (`byte`) | `Neutral=0`, `Allies=1`, `Axis=2`, `Soviet=3` |
| `62` | `1` | `Tier` (`byte`) | `Tier2=2`, `Tier1=1`, `Tier0=0` |
| `63` | `1` | `Flags` (`byte`) | `Dead=1`, `CargoKind` (bits 1–3), `InCombat=16`, `Promoted=32`, `Evading=64` |

### `ISRD` v1 Road Network Binary Format (little-endian)

- Header (`32 B`): magic `"ISRD"`, `ushort version = 1`, `ushort flags`, `uint nodeCount`, `uint edgeCount`, `uint vertexCount`, `uint bridgeLinkCount`, `uint reserved`, `uint crc32` (over uncompressed payload bytes after header).
- Node record (`24 B`): `ulong nodeId` (`8`), `double eastM` (`8`), `double northM` (`8`), plus parallel `byte[nodeCount] nodeKind` array and CSR `uint[nodeCount + 1] edgeOffsets` array.
- Edge record (`40 B`): `ulong edgeId`, `uint startNode`, `uint endNode`, `uint lengthMm`, `uint vertexStart`, `ushort vertexCount`, `ushort widthCm`, `byte roadClass` (`Primary=0`, `Secondary=1`, `Tertiary=2`), `byte flags` (`Bridge=1`, `OneWay=2`, `Tunnel=4`, `Disused=8`), `ushort reserved`, `ulong bridgeStructureId` (`0` unless bridge; canonical `BridgeGeometry.ComputeCellBridgeId` when bridge).
- Vertices (`16 B` each): `double eastM`, `double northM` — exact match between Python `build_road_network.py` and C# `RoadNetworkGraph.cs` (optional `zlib` payload wrapping when `flags & 1 != 0`).
- CSR adjacency arrays rebuilt on load in `O(V + E)` with zero per-query allocations. Blown bridges (`MarkBridgeCollapsed(ulong bridgeId)`) mark matching edges severed immediately; `IsEdgePassable(int edgeIndex)` runs in `O(1)`.

### `ISML` v1 Maritime Lane Binary Format & `maritime_lanes.json`

- Binary header (`24 B`): magic `"ISML"`, `ushort version = 1`, `ushort flags`, `uint laneCount`, `uint waypointCount`, `uint reserved`, `uint crc32`.
- Lane record (`32 B`): `uint laneId`, `uint waypointStart`, `ushort waypointCount`, `ushort minDepthM`, `byte laneKind` (`CoastalConvoy=0`, `UBoatPatrol=1`, `RiverBarge=2`, `NavalPatrol=3`), `byte defaultFaction`, `ushort reserved`, `uint activeFromPacked`, `uint activeToPacked`, `ulong nameHash`.
- Waypoint record (`24 B`): `double eastM`, `double northM`, `int maxSpeedCmS`, `int channelWidthM` (pure `double` + `int`, zero `float`).
- `game/assets/traffic/maritime_lanes.json`: authored European + North African coastal convoys (English Channel, North Sea, Atlantic U-boat patrol, Mediterranean, Baltic), river barge corridors (Rhine, Seine, Danube, Thames), parsed by `MaritimeLaneCatalog` with `MissionDate` filtering.

### `game/assets/traffic/frontlines.json`

- Quarterly `1940–1945` snapshots (`1940-Q1` through `1945-Q2`, plus exact `effectiveFrom`/`effectiveTo` dates) containing simple closed `[lonDeg, latDeg]` polygons (or theatre-local fallback bounds) tagged with `faction` (`Allies`, `Axis`, `Soviet`, `Neutral`).
- `FrontlineCatalog.ResolveFaction(MissionDate date, double lonDeg, double latDeg)` runs deterministic zero-alloc ray-casting point-in-polygon over the active snapshot; falls back to `Neutral` when outside control polygons.

## Three-Tier Bubble Budgets & Lifecycle

- **Tier 2 — Macro (`> 45 km` from all players):** analytic `ProgressMeters` advance (`0.1 Hz` or batched); `0 B/s` wire cost; queryable by early-warning radars (`80–200 km`).
- **Tier 1 — Regional Proxy (`15–45 km` ground/sea, `25–45 km` air, `2 Hz`):** advances along route graphs, stops/reroutes on collapsed bridges or severed edges, replicates air-only proxies at `0.5 Hz`.
- **Tier 0 — Full-Fidelity Bubble (`0–15 km` ground/sea, `0–25 km` air, `+3 km` hysteresis):**
  - Promote when nearest player enters `<= 15 km` (ground/sea) or `<= 25 km` (air) and pool has capacity (or evict furthest non-combat actor).
  - Demote back to `Tier 1`/`Tier 2` ONLY after distance exceeds `radius + 3 km` (`18 km` ground/sea, `28 km` air) **AND** `>= 30 s` combat-free (`simTick - LastCombatTick >= 30 * tickRateHz`), writing surviving `AliveMask` and `DamageSummary` back into `TrafficActorRecord`.
  - **Permanent death:** destroyed actors set `Flags |= Dead` and never respawn or promote again during the session.
- **Density Presets (preallocated construction-time pools, `0 B/tick`):**

| Preset | Tier-0 Air | Tier-0 Road | Tier-0 Trains | Tier-0 Sea |
| --- | ---: | ---: | ---: | ---: |
| `Off` | `0` | `0` | `0` | `0` |
| `Low` | `24` | `96` | `4` | `16` |
| `Medium` (default) | `48` | `192` | `8` | `32` |
| `High` | `72` | `320` | `12` | `48` |

## ENet Channel 3 — `EntityNetProtocol` & `EntityInterestScheduler`

All packets carry a `byte messageType` + `byte version (= 1)` header and stay strictly `<= 1,100` bytes (`EntityChannel = 3`, unreliable):

- `TypeEntitySpawnBatch = 34` (server -> client): `uint sequence`, `ushort count`, repeating entries `(ulong actorId, uint archetypeId, uint routeId, byte domain, byte faction, byte flags, ushort aliveMask, ushort damageSummary, int eastM, int northM, int altM, short headingCdeg, short speedDmS)`.
- `TypeEntityStateDelta = 35` (server -> client): `uint sequence`, `ushort count`, domain-tagged compact entries (low 2 bits of `tag`: `0=Air, 1=Road, 2=Train, 3=Sea`; `uint actorId32` maps to `ulong actorId` from `TypeEntitySpawnBatch`):
  - **Proxy Air (`18 B` exact):** `tag(1) + actorId32(4) + eastM(4) + northM(4) + altM(2) + headingByte(1) + speedByte(1) + flags(1)` = **`18 B`**.
  - **Road (`18 B`, within `14–22 B`):** `tag(1) + actorId32(4) + routeId(4) + progressDm(4) + speedCmS(2) + lateralDm(1) + flags(1) + damage(1)` = **`18 B`**.
  - **20-car Train (`27 B`, strictly `< 36 B`):** `tag(1) + actorId32(4) + edgeId(4) + progressDm(4) + speedCmS(2) + flags(1) + carCount(1) + damageMask24(6) + couplerAndBrake(2) + pitchCdeg(2)` = **`27 B`** (supports up to 24 coupled cars via 2-bit damage mask).
  - **Vessel / Submarine (`24 B`, within `20–28 B`):** `tag(1) + actorId32(4) + eastM(4) + northM(4) + courseCdeg(2) + speedCmS(2) + depthDm(2) + floodMask(2) + flags(1) + listTrimByte(1) + fireByte(1)` = **`24 B`**.
- `TypeEntityDespawnBatch = 36` (server -> client): `uint sequence`, `ushort count`, `uint actorId32[]`.
- `TypeEntityEvent = 37` (server -> client): `uint sequence`, `ulong actorId`, `byte eventKind` (`Hit`, `Derail`, `BoilerBurst`, `DiveVent`, `Kill`, `FireStart`), `uint param0`, `ushort param1`.
- `TypeEntityAck = 38` (client -> server): `uint highestAppliedSequence`, `uint epoch`.

### `EntityInterestScheduler` Rules

- **Distance-tiered cadence:** `0–5 km` at `5 Hz` (`0.20 s`), `5–15 km` at `1.5 Hz` (`0.67 s`, within `1–2 Hz`), `15–45 km` **air-only** at `0.5 Hz` (`2.0 s`).
- **Hard per-peer token bucket:** default `NominalBytesPerSecond = 6_144` (`6 KB/s`), `BurstBytes = 10_240` (`10 KB/s`). Never emits a packet whose length exceeds remaining bucket tokens or `1,100` bytes.
- Priority sorts closer / higher-urgency actors (`Event` > `Despawn` > `Spawn` > `0–5 km Delta` > `5–15 km Delta` > `15–45 km Air Proxy`).

## Requirements and Constraints

- `double` + `DeterministicMath` only under `src/IronSkies.FlightModel/` (zero `float`, zero `System.Math` transcendentals, zero per-tick allocations).
- `StructureCell.FormatVersion = 2`, `NetProtocol.cs`, `DestructionNetProtocol.cs`, `WorldDestructionState.cs`, `NetworkServer.cs`, and `AircraftSimulator.cs` untouched.
- Every new file `<= 1,200` lines (`tools/check_file_sizes.py`).
- All OSM-derived input data remains ODbL 1.0 compliant (`tools/check_licenses.py`).

## Plan

1. [x] Merge `main` (ADRs 0031–0037) and author Spec 0068.
2. [x] Implement `TrafficActorRecord.cs`, `RoadNetworkGraph.cs`, `MaritimeLaneCatalog.cs`, `FrontlineCatalog.cs`, and `WorldTrafficDirector.cs`.
3. [x] Author `game/assets/traffic/frontlines.json`, `game/assets/traffic/maritime_lanes.json`, and `tools/mapgen/build_road_network.py`.
4. [x] Implement `EntityNetProtocol.cs` and `EntityInterestScheduler.cs`.
5. [x] Add `WorldTrafficDirectorTests.cs`, `EntityNetProtocolTests.cs`, and `tests/python/test_road_network.py`.
6. [x] Run all verification checks and commit cleanly.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 -m unittest tests/python/test_road_network.py
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: `TrafficActorRecord` size `== 64 B`, `Tier 2/1/0` hysteresis & `>= 30 s` combat-free demotion verified, permanent death persists, density caps enforced, frontline resolution matches historical 1940–1945 snapshots, `ISRD` v1 Python<->C# and `ISML` v1 round-trips succeed, delta payload sizes meet spec (`road 18 B`, `20-car train 27 B < 36 B`, `vessel 24 B`, `air 18 B`), token bucket holds `<= 6 KB/s` nominal / `10 KB/s` burst, bit-for-bit determinism and `0 B/tick` allocation pass.

## Risks and Decisions

- **Trade-off:** Channel 3 uses `uint actorId32` mapped in `TypeEntitySpawnBatch` (`ulong -> uint`) so individual state deltas stay strictly within `18–29 B` even with rich quantized pose/damage fields.
- **Rejected:** Stateless player-radius spawners, full continental 6-DOF ticks, and piggybacking onto Channel 1 snapshots (see [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)).

## Remaining work

- Offline continental `ISRD` v1 generation over all pinned Geofabrik PBFs and modular `.pck` packaging via `ContentPackLoader`.
- Server/client Godot wiring connecting `WorldTrafficDirector` Tier-0 slots to `AircraftSimulator`, `GroundVehicleSim`, `TrainConsistSim`, `MaritimeVesselSim`, and `EntityNetProtocol` over ENet Channel 3.

## Changelog

- 2026-12-21 — Convoys, FR/EN train traffic & showcase videos — Shipped 9 merchant/fishing/torpedo boat GLBs, 10 train GLBs, multi-column `CoastalConvoy` formations + group promotion, 48 docked berths, `rail_france_england.isrn` live FR/EN moving (`LoopShuttle`) + parked station idling trains (`IsParked`), Section 10 `--living-world-test`, and 6 real-traffic showcase modes (`channel-convoy`, `biscay-convoy`, `harbour-docked`, `france-trains`, `england-trains`, `station-idling`).
- 2026-12-21 — Channel & Biscay maritime POC — Extended `MaritimeLaneCatalog` (backward-compatible with `ISML` v1) with `vesselCount`/`vesselIds`/`loop`, added `MaritimeBerthCatalog` (`maritime_berths.json`, 25 berths) and `MaritimeRouteAutopilot`, wired sea lane ping-pong/loop progression & docked hold (`SpeedCmS == 0`) in `WorldTrafficDirector`, fixed `--globe` player focus via `GlobeStructureImpactAdapter.TryEcefToTheatreLocal`, and validated all 14 Channel/Biscay lanes + 25 berths via `tools/check_maritime_lanes.py` (0 violations).
- 2026-12-21 — Wave 2 runtime-wiring — Wired `WorldTrafficDirector`, `EntityInterestScheduler` (with live `TrainConsist.CarCount` lookup), ENet 4-channel `EntityNetProtocol` (34..38), persisted `[general] traffic_density` + Launcher Settings UI across all 29 locales, `--traffic-density`, and `--living-world-test`. Note: `tools/mapgen/build_road_network.py` real PBF ingestion and continental `ISRD` `.pck` baking remain deferred.
- 2026-12-20 — initial draft — authored Spec 0068 from accepted ADR-0036.
