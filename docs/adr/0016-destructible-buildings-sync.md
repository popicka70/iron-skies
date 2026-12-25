# ADR-0016: cell-versioned sparse state sync for destructible buildings

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [ADR-0003](0003-maps-and-persistence.md), [ADR-0004](0004-networking.md), [ADR-0011](0011-world-structures.md), [ADR-0014](0014-round-earth-world.md), [spec 0022](../specs/0022-destructible-buildings.md), [research report](../research/destructible-buildings/README.md)

## Context

The European theatre contains 44 installed world-structure bundles totalling 919,571 2 km
cells (171.7 M instanced records, 1.70 M extruded meshes), 76,546 8 km L2 blocks
(28.5 M merged prisms, 244 k church towers), and 264 named landmarks.

Multiplayer runs an authoritative server at 240 Hz sim / 30 Hz snapshots for up to 64
players (ADR-0004). Existing 64-client aircraft snapshots average ~25 KB/s per client
against a 32 KB/s per-client target. Building destruction must:

1. Stay strictly server-authoritative for bombs and rockets (owner decision 2026-12-07:
   guns and cannons do not damage buildings; state is session-only in v1; bridges and
   dams are deferred to Phase 7).
2. Leave the existing 30 Hz aircraft protocol (message types `1..17`) byte-identical and
   free of MTU fragmentation or jitter.
3. Bound memory and wire size even under heavy carpet bombing of dense cities (12,000+
   buildings per 2 km cell).
4. Support late-joiners and players flying into areas bombed earlier without unbounded
   event replay or main-thread hitches.
5. Tolerate cross-host offline bundle build differences (cross-host vs local ~1 in 300k box-fit
   variations) without state divergence or false kicks.
6. Work identically in flat UTM and `--globe` WGS84 ECEF multiplayer sessions.

## Decision

Adopt **Cell-Versioned Sparse State Replication with Razed-Sector Saturation (Option A)**
on a dedicated unreliable ENet channel (**Channel 2**) with explicit application-level
revision acknowledgements:

1. **Canonical whole-building identity:** Key generic buildings by
   `StructureIdentity.CanonicalId` (`record.Id & ~7UL` for OSM boxes and extruded meshes,
   keeping generated church towers distinct via `| 7UL`, and preserving full 64-bit IDs
   with bit 63 set for procedural fill). Store named landmarks in a separate uncapped
   table keyed by `landmarks.json` key. Because whole-building IDs are invariant to box
   decomposition splits, cross-host and local builds address identical buildings.
2. **Sparse per-cell state & razed-sector cap:** Store only non-default buildings in
   `WorldDestructionState` (default `Intact` = 0 B in RAM and on wire), replicating a
   1-byte `BuildingDamageFlags` bitfield (`DamageStage`, `FireState`, `BreachVariant`).
   Cap individually tracked buildings at **1,024 per 2 km cell** (owner decision) and
   65,536 server-wide, with all landmarks exempt. At cap, evict oldest sub-threshold /
   `Light`-only entries first, then promote the most-destroyed 125 m sub-sector into a
   fixed 32-byte (`16 × 16`) `RazedSectorMask` bitmap — never repairing a `Gutted` or
   `Rubble` ruin.
3. **Wire protocol (`DestructionNetProtocol`, version 1):** Allocate new type-tagged
   messages `18..24`, leaving `1..17` byte-identical:
   - `18` `TypeStructCellDelta` (server → client, Channel 2 unreliable): incremental cell
     revision delta (`fromRev → toRev`) with optional 32 B razed mask.
   - `19` `TypeStructCellFull` (server → client, Channel 2 unreliable): chunked full
     cell snapshot for first entry, late join, or ring wraparound.
   - `20` `TypeStructBlockSummary` (server → client, Channel 2 unreliable): coarse 8 km
     L2 block damage grid + destroyed church tower IDs for the 8–24 km ring.
   - `21` `TypeStructLandmarks` (server → client, Channel 2 unreliable): chunked damaged
     landmark table for the 0–42 km ring.
   - `22` `TypeStructAck` (client → server, Channel 2 unreliable): applied cell, block,
     and landmark revisions (validated against the peer's interest set and rate-limited).
   - `23` `TypeStructDetonation` (server → client, Channel 2 unreliable): 35 B cosmetic
     detonation event (position + frame flag, radius, explosive mass) for VFX/SFX only;
     never mutates authoritative building state.
   - `24` `TypeStructCompat` (bidirectional, Channel 0 reliable): protocol version hard
     check plus a 64-bit **source-pin fingerprint** computed from each installed region's
     `manifest.json` source pins (`era`, `year`, OSM PBF and GHSL tile SHA-256s) and
     sorted landmark keys — explicitly excluding binary cell digests so cross-host and local
     builds match. Protocol version mismatch rejects the connection; source-pin mismatch
     logs a warning and continues, ignoring unknown building IDs.
   - Encode OSM IDs as sorted unsigned LEB128 delta-varints over `CompactOsmId`
     (`(fp_id << 1) | isTower`) + 1 B flags (2.1–3.5 B/building, no zlib required) and
     procedural-fill IDs in a separate sorted section. Cap every packet at **≤ 1,100 B**
     so ENet never fragments it.
4. **Unreliable Channel 2 with app-level revision acks:** Prefer unreliable delivery with
   explicit cell/block/landmark revision acks over ENet's reliable queue. When an
   aircraft exits a cell's interest ring (with hysteresis: 8 km + 2 km = 10 km for cells,
   24 km + 3 km = 27 km for blocks), the server evicts the cell from that peer's sync
   map and cancels any in-flight chunks immediately — zero head-of-line blocking and zero
   wasted retransmissions. Re-entering the cell later naturally triggers a fresh chunked
   full-cell sync ("next area load").
5. **Interest-prioritised scheduler & pacing (`DestructionInterestScheduler`):**
   - Rings: 0–3 km immediate (10 Hz), 3–8 km L0/L1 prefetch (5 Hz), 8–24 km L2 block
     summaries (2 Hz), 0–42 km landmarks (5 Hz); beyond 42 km = 0 B/s.
   - Priority weights distance, velocity look-ahead (`+v · 10 s`, clamped 2 km), forward
     cone alignment, and AGL altitude (> 3,000 m AGL halves Tier 1 weight; < 1,500 m AGL
     boosts Tier 0).
   - Hard per-peer token bucket: **4 KB/s nominal, 8 KB/s burst**.
   - Cross-peer packet cache keyed by `(cellKey, fromRev, toRev)` / `(cellKey, toRev)` /
     `(blockKey, blockRev)` / `landmarkRev` so 64 peers over one target share one encode.
6. **Coordinate-frame agnosticism (`--globe`):** Wire messages carry cell coordinates and
   canonical IDs, never world positions (except frame-tagged cosmetic detonations). On
   `--globe` servers, a thin `IStructureImpactHandler` adapter converts ECEF impact
   segments and detonation coordinates once into theatre-local UTM/orthometric metres via
   `GlobeGeodesy` and `GlobeDatum`.

## Alternatives considered

| Option | Why not |
| --- | --- |
| **Option B: Deterministic detonation event-log replay** | Requires storing and replaying every historical bomb event on late-join/area-load (CPU hitches and unbounded log unless compacted into Option A snapshots anyway); any 1-in-300k remote-host box-fit difference near a blast edge causes permanent client/server divergence. |
| **Option C: Piggybacked 30 Hz `NetSnapshot` delta extension** | Couples bulk world state to latency-critical 30 Hz aircraft packets, pushing 64-player packets past the 1,200 B MTU; snapshot history is only 3 s (90 ticks), so late-join/area-load still requires a separate bulk channel. |
| **ENet Reliable Channel 2 (without app-level acks)** | Queued chunks for cells an aircraft has already flown past cause head-of-line blocking and cannot be cancelled by ENet once enqueued. |
| **Binary bundle SHA-256 compatibility check** | Rejects valid cross-host vs local builds that differ in 1-in-300k box fits despite sharing identical canonical whole-building IDs and OSM source pins. |

## Consequences

- Existing 30 Hz flight snapshots (`1..17`) and single-player deterministic goldens remain
  byte-identical.
- Worst-case 64-client destruction bandwidth is hard-bounded to ≤ 4 KB/s nominal (8 KB/s
  burst) per client, keeping total 64-client downstream inside the 32 KB/s budget.
- Dedicated servers raise `StructureObstacleField` LRU capacity to 256 cells (client
  default remains 48).
- Phase 4 and Phase 5 renderers consume the exact same client `WorldDestructionState` and
  received L2 block summaries with zero protocol changes.
