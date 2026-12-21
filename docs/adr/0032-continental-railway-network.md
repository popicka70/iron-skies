# ADR-0032: Connected continental railway network and destructible rail infrastructure

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** world, terrain, structures, tools, combat, net, packaging
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0003](0003-maps-and-persistence.md) (maps & persistence),
  [ADR-0005](0005-licensing-and-costs.md) (open geodata / MIT),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0011](0011-world-structures.md) (world structures `ISST` v2),
  [ADR-0013](0013-content-distribution.md) (out-of-git terrain packs),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0016](0016-destructible-buildings-sync.md) (Channel 2 destruction sync),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (`MissionDate` filtering),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) (canonical bridge IDs & water clearance),
  [ADR-0028](0028-modular-pck-world-distribution.md) (modular `.pck` packs),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md) (articulated trains),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (multi-domain AI traffic),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) (strategic hazard targets),
  [Spec 0040](../specs/0040-destructible-bridges-dams-and-flooding.md) (bridge/dam destruction)

## Context

Today, railways enter the runtime exclusively as disconnected visual ribbons inside `StructureCell` v2 (`c_X_Y.bin` / `b_X_Y.bin`, built by `tools/mapgen/network.py` and rendered by `StructureNetwork.cs`). Those visual products cannot support moving trains, continental logistics traffic, or rail interdiction because:

1. `tools/mapgen/network.py` splits ways into independent `<= 600 m` chunks (or `<= 1,200 m` bridge chunks) with no node IDs, edge adjacency, switch topology, directionality, or cross-region stitching.
2. Track gauge, double/single-track classification, historical electrification, marshalling yards, depots, and station anchors are discarded during ribbon generation.
3. Railway tunnels are explicitly dropped (`network.py:234`), creating fatal discontinuities along Alpine, Apennine, Ardennes, and coastal corridors.
4. Track segments have no damage/cut state and no topological coupling to collapsed bridge spans ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)).
5. All 49 European and 4 North African structure bundles (`>100 GiB` combined artifacts) use `StructureCell.FormatVersion = 2`. Bumping `ISST` to v3 would force a full continental rebuild and player re-download.

## Decision

1. **Zero-Rebuild Sidecar Graph Format (`ISRN` v1):**
   - Keep `StructureCell.FormatVersion = 2` completely unchanged so all installed `ISST` v2 bundles remain valid without rebuilding.
   - Add an offline generator `tools/mapgen/build_rail_network.py` reading the **already-pinned** regional Geofabrik OSM PBFs (ODbL 1.0, [ADR-0005](0005-licensing-and-costs.md)) and `tools/mapgen/era/<region>.toml` rules: drop `start_date > 1944` and post-war high-speed lines, retain period `rail` / `narrow_gauge` / `rail_service` plus `disused`/`abandoned` lines closed after 1944, and emit zlib-compressed little-endian `ISRN` v1 binary files (`~35–65 MiB` total for Europe + North Africa).
   - Ship `ISRN` v1 data as a compact standalone modular `.pck` world pack via `ContentPackLoader` ([ADR-0028](0028-modular-pck-world-distribution.md)).

2. **Canonical Graph Schema (`RailNode`, `RailEdge`, `RailYardRecord`):**
   - **`RailNode`:** deterministic 64-bit `NodeId` (FNV-1a over region-canonical quantized coordinates), UTM 30N `(EastM, NorthM)` (projected to WGS84 ECEF on `--globe` via `GlobeGeodesy`), `Kind` (`Endpoint`, `Switch`, `Station`, `MarshallingYard`, `TunnelPortal`, `Depot`, `BorderStitch`, `BridgeAbutment`), `TrackCount`, historical `GaugeMm` (`1435` standard, `1520` Soviet/Finnish broad, `1668` Iberian broad, `1000`/`750` narrow — enforcing authentic Eastern/Iberian gauge breaks so standard-gauge trains never seamlessly cross into broad-gauge corridors), and optional `MissionDate` active window (`activeFrom`/`activeTo`).
   - **`RailEdge`:** deterministic `EdgeId`, `(StartNode, EndNode)`, `LengthM`, `TrackClass` (`MainlineDouble`, `MainlineSingle`, `Branch`, `YardSiding`, `NarrowGauge`), `MaxGradePct`, `MinCurveRadiusM`, `BridgeStructureId` (exact canonical hash from `BridgeGeometry.ComputeCellBridgeId` or landmark bridge key per [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)), `Flags` (`Tunnel`, `Electrified1944`, `Bridge`, `DoubleTrack`, `Disused`), and simplified polyline control vertices (`<= 1.0 m` maximum lateral error from source OSM way).
   - **`RailYardRecord`:** spatial anchors for stations, marshalling yards, sidings, and engine depots (`YardId`, `Name`, entry/exit `EdgeId`s, staging capacity) consumed by train spawning ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)), regional logistics routing ([ADR-0036](0036-realtime-multi-domain-ai-traffic.md)), and strategic interdiction/AAA placement ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md), [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)).
   - **Cross-region border stitching:** Offline stitcher links boundary `BorderStitch` nodes across adjacent structure regions within `<= 15 m` distance and identical `GaugeMm` so continental rail routes run uninterrupted from Normandy to the Rhine, Alps, and Eastern Front.

3. **Tunnel Portals & Continuous Grade Smoothing:**
   - Retain `tunnel=yes` railway ways inside `ISRN` v1 as `Tunnel` edges bounded by `TunnelPortal` nodes. At runtime, render lightweight procedural masonry/concrete tunnel portals at entry/exit coordinates (no terrain heightfield punching required); trains traversing `Tunnel` edges are clamped to the tunnel polyline and smoothly hidden inside the hillside.
   - Surface edges sample `ITerrainSource.HeightAt` plus `IWaterSurfaceProvider` bridge-deck heights ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)) and apply a deterministic moving-average longitudinal grade filter along each edge so locomotive and wagon bogies never snap or clip across DEM quantization steps.

4. **Destructible Track Cuts & Automatic Bridge Coupling:**
   - Partition rail edges logically into `250 m` track segments (`(EdgeId, SegmentIndex)`) without extra static memory.
   - Maintain sparse authoritative cuts in `RailNetworkState` (`0 B` for intact track). Bomb and rocket detonations (including sympathetic blasts from [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)) intersecting an edge within `1.2 × craterRadius` record a `RailCutEntry` (`EdgeId`, `DistanceM`, `RadiusM`, `CutTick`) that severs the logical segment.
   - **Zero-duplication bridge coupling:** Any `RailEdge` carrying `BridgeStructureId != 0` automatically becomes impassable whenever any span of that bridge enters `SectionStage.Collapsed` inside `WorldDestructionState.Segmented` ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)).
   - Visual cut feedback renders instanced twisted/upturned rails, splintered sleepers, and ballast craters anchored to `RenderOrigin`. Trains ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)) apply emergency braking if alerted `>= 600 m` before a cut/collapsed bridge, or derail if severed inside stopping distance.

5. **Engine-Free Routing & Wire Sync (`RailNetProtocol`):**
   - Load `ISRN` v1 via engine-free `RailNetworkGraph` in `src/IronSkies.FlightModel/World/` with CSR adjacency arrays and a preallocated zero-allocation A* `RailRoutePlanner` respecting gauge compatibility, cut segments, and collapsed bridges.
   - Keep `NetProtocol.cs`, `DestructionNetProtocol.cs`, and `WorldDestructionState.cs` untouched at their file-size baseline caps. Replicate sparse track cuts in a standalone `src/IronSkies.FlightModel/Net/RailNetProtocol.cs` using **`TypeRailCut = 31`** on ENet **Channel 2** (unreliable, revision-acked, `<= 1,100 B/packet`, matching [ADR-0016](0016-destructible-buildings-sync.md) MTU and pacing rules). Bridge collapses replicate through existing `TypeStructSegmented = 25`.

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Bump `StructureCell` `FORMAT_VERSION` to 3 and embed graph topology in `c_X_Y.bin`** | Invalidates `>100 GiB` of existing Europe + North Africa structure bundles across 53 packs and blocks incremental shipping. |
| **Runtime stitching of existing `b_X_Y.bin` rail ribbons** | `b_X_Y.bin` ribbons are simplified visual strips lacking tunnels, gauges, switches, marshalling yards, and stable edge IDs, and runtime stitching causes 2 km/8 km streaming hitches. |
| **Hand-authored per-mission rail splines** | Does not scale to a 4,000 × 4,000 km continent, duplicates OSM data, and breaks authentic follow-the-iron navigation and real-time continental traffic. |
| **Per-sleeper or per-rail-section physics rigidbodies** | Unacceptable CPU/memory/network overhead with no benefit over sparse `(EdgeId, DistanceM)` logical cuts. |

## Consequences

- Every installed `ISST` v2 bundle works unmodified; the connected continental railway graph adds only `~35–65 MiB` as an optional/standard modular `.pck`.
- Single-player, multiplayer, flat UTM, and `--globe` modes share one deterministic, zero-allocation `RailNetworkGraph` and A* router.
- Gauge breaks (`1435` vs `1520` vs `1668` mm), tunnel continuity, yard anchors, and automatic bridge-collapse coupling support authentic WW2 rail interdiction and rolling-stock simulation ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md), [ADR-0036](0036-realtime-multi-domain-ai-traffic.md)).
- Wire traffic for rail cuts stays strictly inside the existing Channel 2 `<= 4 KB/s` budget via `TypeRailCut = 31` (`0 B/s` when no rails are cut).
- Deferred follow-ups include railway signalling/block semaphores, repair-crew restoration timers for persistent multi-day campaigns, and armoured turntable/roundhouse depot interiors.
