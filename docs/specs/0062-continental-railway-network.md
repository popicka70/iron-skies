# 0062 — Connected continental railway network and destructible rail infrastructure

**Status:** active
**Updated:** 2026-12-21
**Area:** world, terrain, structures, tools, combat, net, packaging

## Goal

Provide a single connected, deterministic, zero-allocation continental railway graph (`ISRN` v1)
derived from the already-pinned regional Geofabrik OSM PBF extracts and `era/<region>.toml`
rules — without modifying `StructureCell.FormatVersion = 2` (`ISST` v2) or rebuilding the
existing `>100 GiB` continental structure bundles — plus destructible `250 m` track cuts,
automatic [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md) collapsed-bridge
coupling, tunnel continuity with portal nodes, gauge breaks, zero-allocation A* routing, and
revision-acked multiplayer cut replication (`TypeRailCut = 31` on ENet Channel 2). Implements
[ADR-0032](../adr/0032-continental-railway-network.md).

## Current state

- Railways exist only as disconnected visual ribbons inside `StructureCell` v2
  (`src/IronSkies.FlightModel/World/StructureCell.cs`, built by `tools/mapgen/network.py` and
  rendered by `game/scripts/World/StructureNetwork.cs`).
- `tools/mapgen/network.py` splits ways into `<= 600 m` chunks (`<= 1,200 m` for bridges) with
  no node/edge topology, no gauge metadata, no marshalling-yard/station/depot anchors, and
  explicitly drops `tunnel=yes` ways (`network.py:234`).
- `BridgeGeometry.ComputeCellBridgeId` (`src/IronSkies.FlightModel/World/BridgeGeometry.cs`)
  and `ISegmentedDamageReader` (`src/IronSkies.FlightModel/World/SegmentedDamage.cs`) already
  provide canonical 64-bit bridge IDs and per-span `SectionStage.Collapsed` queries without
  modifying `ISST` v2.
- `NetProtocol.cs`, `DestructionNetProtocol.cs`, and `WorldDestructionState.cs` sit at baseline
  size caps and must remain untouched. Message type `30` (`TypeInputBombing`) is the latest
  allocated ID (`src/IronSkies.FlightModel/Net/BombingNetProtocol.cs`).

## Requirements and constraints

- **Zero-rebuild sidecar:** `StructureCell.FormatVersion = 2` stays untouched. `ISRN` v1 files
  ship as standalone modular `.pck` sidecars (`~35–65 MiB` total for Europe + North Africa,
  [ADR-0013](../adr/0013-content-distribution.md), [ADR-0028](../adr/0028-modular-pck-world-distribution.md)).
- **Licensing:** Input PBFs are pinned ODbL 1.0 extracts ([ADR-0005](../adr/0005-licensing-and-costs.md));
  procedural tunnel portals and damaged-rail visuals are project-original art under
  `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)).
- **Engine-free determinism & zero allocation:** `src/IronSkies.FlightModel/World/RailNetwork*.cs`
  and `src/IronSkies.FlightModel/Net/RailNetProtocol.cs` compile without Godot, use only `double`
  and `DeterministicMath` (no `System.Math` transcendentals, no `float`, no LINQ/closures on hot
  paths), and allocate `0 B` per query/step ([ADR-0001](../adr/0001-engine-and-language.md),
  [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md)).
- **Round-Earth parity:** Coordinates store UTM 30N local metres (`EastM`, `NorthM`) matching
  `tools/mapgen/structures_common.py` (`ORIGIN_EASTING = 691506.364`,
  `ORIGIN_NORTHING = 5455241.9`); `--globe` converts via `GlobeGeodesy`
  ([ADR-0014](../adr/0014-round-earth-world.md)).
- **Wire budget:** Standalone `RailNetProtocol` uses `TypeRailCut = 31` on ENet **Channel 2**
  (unreliable, revision-acked), `<= 1,100 B/packet`, inside the existing `<= 4 KB/s` Channel 2
  destruction budget (`0 B/s` when no rails are cut).
- **File size:** Every new C# and Python file stays `<= 1,200` lines (`tools/check_file_sizes.py`).

### Binary schema: `ISRN` v1 (little-endian)

Envelope (`12 B`):
- `0..3`: ASCII magic `"ISRN"` (`0x49 0x53 0x52 0x4E`)
- `4..5`: `uint16 Version = 1`
- `6..7`: `uint16 Flags` (`bit 0 = ZlibCompressed`, RFC 1950)
- `8..11`: `uint32 UncompressedLength`
- `12..`: payload bytes (zlib-deflated when `Flags & 1 != 0`)

Uncompressed payload layout:
1. **Header (`32 B`):** `uint32 NodeCount`, `uint32 EdgeCount`, `uint32 VertexCount`,
   `uint32 YardCount`, `uint32 CsrOffsetCount` (`NodeCount + 1`), `uint32 CsrEdgeRefCount`
   (`2 * EdgeCount`), `uint64 SourcePinFingerprint` (FNV-1a 64-bit).
2. **`RailNode[NodeCount]` (`36 B` each):** `ulong NodeId`, `double EastM`, `double NorthM`,
   `byte Kind` (`0=Endpoint, 1=Switch, 2=Station, 3=MarshallingYard, 4=TunnelPortal, 5=Depot,
   6=BorderStitch, 7=BridgeAbutment`), `byte TrackCount`, `ushort GaugeMm`
   (`1435, 1520, 1668, 1000, 750`), `int ActiveFromYmd` (`YYYYMMDD`, `0`=open),
   `int ActiveToYmd` (`YYYYMMDD`, `0`=open).
3. **`RailEdge[EdgeCount]` (`60 B` each):** `ulong EdgeId`, `uint StartNodeIndex`,
   `uint EndNodeIndex`, `uint FirstVertexIndex`, `ushort VertexCount`, `byte TrackClass`
   (`0=MainlineDouble, 1=MainlineSingle, 2=Branch, 3=YardSiding, 4=NarrowGauge`), `byte Flags`
   (`1=Tunnel, 2=Electrified1944, 4=Bridge, 8=DoubleTrack, 16=Disused`), `ushort GaugeMm`,
   `ushort MaxGradeBasisPoints` (grade `% * 100`), `double LengthM`, `double MinCurveRadiusM`,
   `ulong BridgeStructureId` (exact `BridgeGeometry.ComputeCellBridgeId` mirror or `0`),
   `int ActiveFromYmd`, `int ActiveToYmd`.
4. **`Vertex[VertexCount]` (`8 B` each):** `int DeltaEastMm`, `int DeltaNorthMm` relative to
   the owning edge's `StartNode` (`1 mm` exact resolution, decoded directly to `double`).
5. **`RailYardRecord[YardCount]` (`36 B + NameLength` each):** `ulong YardId`,
   `uint AnchorNodeIndex`, `double EastM`, `double NorthM`, `ushort SidingCount`,
   `ushort CapacityCars`, `byte Kind` (`0=Station, 1=MarshallingYard, 2=Depot, 3=PortTerminal`),
   `byte NameLength`, `ushort Reserved`, UTF-8 name bytes.
6. **CSR adjacency:** `uint CsrOffsets[NodeCount + 1]` and
   `CsrEdgeRef[2 * EdgeCount]` (`uint EdgeIndex`, `uint NeighborNodeIndex`, `8 B` each).

Canonical `BridgeStructureId` coupling: mirrors `BridgeGeometry.ComputeCellBridgeId` verbatim
(FNV-1a over `(uint)cellX`, `(uint)cellY`, `(byte)lineKind`, `(byte)bridgeType`,
`(uint)(2 * pointCount)`, plus start/mid/end points quantized with `floor(v * 2.0 + 0.5)` in
cell-relative coordinates: `8,000 m` block cells for `rail`/`narrow_gauge`, `2,000 m` cells for
`rail_service`), ORed into `0xB000_0000_0000_0000UL`.

### Wire schema: `RailNetProtocol` (`TypeRailCut = 31`, ENet Channel 2)

- Packet header (`12 B`): `byte Type = 31`, `byte SubKind` (`0=Delta, 1=FullChunk, 2=Ack`),
  `uint16 EntryCount`, `uint32 Revision`, `byte ChunkIndex`, `byte ChunkCount`, `uint16 Reserved`.
- Each cut entry (`20 B`): `ulong EdgeId`, `uint DistanceMm`, `ushort RadiusCm`,
  `ushort SegmentIndex` (`floor(DistanceM / 250.0)`), `uint CutTick`.
- Maximum entries per packet: `54` (`12 + 54 * 20 = 1,092 B <= 1,100 B`).
- `SubKind = Ack`: `12 B` header only (acknowledges `Revision`).

### Owned files

- `tools/mapgen/build_rail_network.py`
- `tests/python/test_rail_network.py`
- `src/IronSkies.FlightModel/World/RailNetworkTypes.cs`
- `src/IronSkies.FlightModel/World/RailNetworkCodec.cs`
- `src/IronSkies.FlightModel/World/RailNetworkGraph.cs`
- `src/IronSkies.FlightModel/World/RailNetworkState.cs`
- `src/IronSkies.FlightModel/World/RailRoutePlanner.cs`
- `src/IronSkies.FlightModel/Net/RailNetProtocol.cs`
- `game/scripts/World/RailDamageVisual.cs`
- `tests/IronSkies.FlightModel.Tests/RailNetworkTests.cs`

## Plan

1. [x] Draft Spec 0062 aligned with accepted [ADR-0032](../adr/0032-continental-railway-network.md).
2. [x] Implement `tools/mapgen/build_rail_network.py` (OSM PBF reader, era filter, tunnel preservation with `TunnelPortal`, gauge tags `1435/1520/1668/1000/750`, `<= 15 m` border stitching, canonical `BridgeStructureId`, `<= 1.0 m` simplification, `ISRN` v1 zlib writer) and `tests/python/test_rail_network.py`.
3. [x] Implement engine-free `RailNetworkTypes.cs`, `RailNetworkCodec.cs`, `RailNetworkGraph.cs` (CSR adjacency + arc-length sampling + grade smoothing), `RailNetworkState.cs` (sparse `250 m` cut table + automatic `ISegmentedDamageReader` collapsed-bridge coupling), `RailRoutePlanner.cs` (preallocated zero-alloc A*), and `RailNetProtocol.cs` (`TypeRailCut = 31`, Channel 2, `<= 1,100 B/packet`).
4. [x] Implement `game/scripts/World/RailDamageVisual.cs` (procedural tunnel portals + instanced cut rails/sleepers/ballast craters anchored to `RenderOrigin`).
5. [x] Implement `tests/IronSkies.FlightModel.Tests/RailNetworkTests.cs` (codec round-trip, golden cross-language `BridgeStructureId`, gauge breaks, tunnel continuity, bridge-collapse coupling, A* routing, `RailNetProtocol` MTU/round-trip, determinism, `0 B` query/step allocations) and pass all checks.

## Acceptance and verification

```bash
python3 -m unittest tests/python/test_rail_network.py
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter RailNetworkTests
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: all unit tests pass, `0` new warnings, `0` issues in `check_file_sizes.py`,
`check_licenses.py`, and `check_docs.py` (excluding pre-existing unrelated gaps if any).

## Risks and decisions

- **Quantized `int32` millimetre polyline deltas vs `float32`:** `int32` mm deltas avoid
  `float` in `src/IronSkies.FlightModel`, provide exact `1 mm` precision over `+-2,147 km`,
  and compress cleanly under zlib while decoding straight into `double`.
- **Preallocated fixed-capacity cut table:** `RailNetworkState` caps sparse active cuts at
  `1,024` entries (`0 B` when intact, zero per-tick allocations). If a single session exceeds
  that cap, existing cuts remain authoritative and new insertions return `false`.
- **No `ISST` v2 modification:** Keeps all 53 installed structure bundles compatible.
  Canonical bridge ID matching ensures a bombed bridge immediately severs any linked `RailEdge`
  with zero duplicate state.
- **No runtime terrain punching for tunnels:** Lightweight procedural masonry/concrete portals
  frame `TunnelPortal` nodes; trains traversing `Tunnel` edges stay clamped to the tunnel
  polyline and smoothly hide beneath the hillside.
- **Cross-lane note:** Trains ([Spec 0063](0063-destructible-ground-vehicles-and-trains.md))
  and AI traffic ([ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)) share this
  graph read-only. Deferred follow-ups: block semaphores, multi-day repair timers, roundhouses.

## Remaining work

- Continental batch generation & modular `.pck` packaging once regional PBF builds are scheduled.

## Changelog

- 2026-12-21 — France & England `ISRN` sidecar & `--globe` rail tracks — Built compact real OSM `game/assets/traffic/rail_france_england.isrn` (2.62 MB, 30,436 nodes, 26,940 edges, 772 stations/yards across FR `lat < 49.8` and EN `lat > 50.2`, bbox `-4.6, 47.9, 1.9, 51.35`, ODbL 1.0), added fallback loading in `Main.LivingWorld.TryLoadTheatreRailGraph()`, and upgraded `RailDamageVisual` with `--globe` curved-Earth tangent frames + `RebuildAroundFocus(..., radiusM = 12_000)` priority track rendering beneath live trains.
- 2026-12-21 — Wave 2 runtime-wiring — Added `RailNetworkCodec` remaining-length/index bounds checks (+ unit test), documented `RailDamageVisual.ComputeTangentYaw` convention, wired `RailNetworkState`/`RailDamageVisual` & Channel 2 `RailNetProtocol` (31) into `Main.LivingWorld.cs`, `NetworkServer.LivingWorld.cs`, `NetworkClient.LivingWorld.cs`, `MultiplayerMain.LivingWorld.cs`, and `--living-world-test`. Continental `ISRN` PBF `.pck` baking and GPU showcase captures remain deferred.
- 2026-12-21 — impl — Implemented Python builder/tests, engine-free `ISRN` v1 codec/graph/state/A* router, `RailNetProtocol` (31), `RailDamageVisual`, and unit tests.
- 2026-12-21 — initial draft — Authored Spec 0062 implementing accepted [ADR-0032](../adr/0032-continental-railway-network.md).
