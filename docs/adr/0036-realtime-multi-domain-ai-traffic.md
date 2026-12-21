# ADR-0036: Real-time multi-domain AI traffic director (aerial, ground and maritime)

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** world, ai, vehicles, maritime, net, performance, packaging
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic simulation),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0006](0006-floating-origin.md) (floating origin),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0011](0011-world-structures.md) (world structures `ISST` v2),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (~1,030 airfields & `MissionDate`),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) (blown bridge cuts),
  [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md) (distant aircraft silhouettes),
  [ADR-0027](0027-learned-ai-policy-inference-and-format.md) (learned RL pilots),
  [ADR-0028](0028-modular-pck-world-distribution.md) (modular `.pck` packs),
  [ADR-0031](0031-realistic-ai-tactical-flight-formations.md) (tactical flight formations),
  [ADR-0032](0032-continental-railway-network.md) (`ISRN` v1 rail graph & cuts),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md) (ground vehicles & trains),
  [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md) (vessels & submarines),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) (early-warning radar & flak),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) (strategic supply nodes),
  [owner preferences](../wiki/owner-preferences.md)

## Context

Iron Skies spans a `4,000 × 4,000 km` continental theatre (~1,030 airfields, 49 European + 4 North African structure regions, major seas, rivers, road corridors, and rail networks). Making that world feel alive with real-time aerial patrols, bomber streams, supply convoys, civilian/military cars, freight trains, river barges, coastal convoys, and U-boats faces a fundamental scale contradiction:

1. Running full 6-DOF flight models, multi-bogie trains, and compartmentalized ships continuously across a continent would overwhelm CPU, RAM, and network bandwidth.
2. Conversely, stateless player-radius random spawners destroy persistence (a damaged convoy vanishes behind the camera and resets), break early-warning radar continuity ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), ignore blown bridges and severed railways, and diverge across multiplayer clients.
3. Existing Channel 1 `30 Hz` snapshots (`1..17`) and Channel 2 destruction traffic (`18..25`) are already tightly budgeted for 64 players ([ADR-0004](0004-networking.md), [ADR-0016](0016-destructible-buildings-sync.md)); dynamic multi-domain traffic needs its own isolated, MTU-safe, interest-paced ENet channel.

## Decision

1. **Three-Tier Bubble-Promotion Simulation (`WorldTrafficDirector`):**
   - Implement engine-free `WorldTrafficDirector` under `src/IronSkies.FlightModel/Traffic/`, driven deterministically by `(SessionSeed, MissionDate, SimTick)` with zero per-tick heap allocations ([ADR-0007](0007-csharp-runtime.md)):
     - **Tier 2 — Continental Macro Schedule (`> 45 km` from all players, `0.1 Hz` / analytic):** Fixed `64 B` value-struct `TrafficActorRecord` entries (`ActorId`, `Domain`, `Faction`, `ArchetypeId`, `RouteId`, `ProgressMeters`, `SpeedMs`, `DepartureTick`, `AliveMask`, `CargoKind`, `DamageSummary`). Costs `0 B/s` network bandwidth while remaining queryable by [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) early-warning radars (`80–200 km`) and strategic recon.
     - **Tier 1 — Regional Proxy (`15–45 km`, `2 Hz` deterministic tick):** Advances along real route graphs (`AirfieldCatalog`, `ISRN`, `ISRD`, `ISML`), halts/reroutes for blown bridges ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)) and rail cuts ([ADR-0032](0032-continental-railway-network.md)), applies weather wind drift, and drives [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md) distant aircraft silhouettes with zero arcade HUD markers (`owner-preferences.md`).
     - **Tier 0 — Full-Fidelity Tactical Bubble (`0–15 km` ground/sea, `0–25 km` air, `+3 km` hysteresis):** Seamlessly promotes actors into trimmed full 6-DOF `AircraftSimulator` + `Formation` ([ADR-0031](0031-realistic-ai-tactical-flight-formations.md)) / `LearnedPilot` ([ADR-0027](0027-learned-ai-policy-inference-and-format.md)), `GroundVehicleSim` / `TrainConsistSim` ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)), or `MaritimeVesselSim` ([ADR-0034](0034-destructible-maritime-vessels-and-submarines.md)). After `>= 30 s` outside combat and bubble hysteresis, surviving state (HP, damaged cars, flooded compartments, fuel, remaining ammo) demotes cleanly back into `TrafficActorRecord`; destroyed actors stay permanently dead for the session.

2. **Hard Preallocated Budgets & Density Presets:**
   - Expose persisted `GameSettings` / `--traffic-density` presets: `Off`, `Low`, `Medium` (default), `High`, backed by fixed construction-time pools (`0 B/tick`):
     - **Tier-0 Air:** max `24` (`Low`) / `48` (`Medium`) / `72` (`High`) simultaneous full 6-DOF AI aircraft (`<= 2.5 ms/tick` server CPU headroom alongside 64 players).
     - **Tier-0 Ground:** max `96 / 192 / 320` road vehicles + `4 / 8 / 12` articulated trains.
     - **Tier-0 Maritime:** max `16 / 32 / 48` surface vessels and submarines.
   - Deterministic eviction prioritizes actors furthest from live players and longest outside combat; active combat participants are protected from eviction.

3. **Zero-Rebuild Continental Route Graphs & Historical Front-Line Awareness:**
   - Keep `StructureCell.FormatVersion = 2` completely untouched ([ADR-0011](0011-world-structures.md)).
   - Reuse `ISRN` v1 ([ADR-0032](0032-continental-railway-network.md)) for rail logistics and marshalling-yard dispatch.
   - Add two compact offline-generated sidecar packs distributed via `ContentPackLoader` ([ADR-0028](0028-modular-pck-world-distribution.md)):
     - **`ISRD` v1 major-road corridor graph** (`~40 MiB` Europe + North Africa from pinned Geofabrik OSM PBFs, linked to canonical [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) bridge IDs so blown bridges sever road convoys cleanly).
     - **`ISML` v1 maritime & inland-waterway lane catalog** (`< 5 MiB`, validated against `WaterMask`, `WaterwayData`, and ETOPO1 bathymetry).
   - Author **`game/assets/traffic/frontlines.json`**: quarterly `1940–1945` historical faction-control polygons driving `MissionDate`-aware ([ADR-0022](0022-continental-multi-runway-airfields.md)) traffic assignment — opposing airfield CAP/scramble patrols, liaison/transport hops, recon flights, bomber streams, supply convoys feeding active fronts and strategic complexes ([ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)), and coastal convoy/U-boat patrol lanes.

4. **Dedicated ENet Channel 3 & Unified `EntityNetProtocol` (`34..38`):**
   - Leave Channel 1 (`1..17`, `30`) and capped `NetProtocol.cs` (`2,397` lines) byte-identical. Add standalone `src/IronSkies.FlightModel/Net/EntityNetProtocol.cs` (`<= 1,100 B/packet` MTU cap) on a new unreliable **ENet Channel 3**:
     - `TypeEntitySpawnBatch = 34` (server -> client: archetype, faction, initial route/pose, damage mask).
     - `TypeEntityStateDelta = 35` (server -> client: compact domain-specific quantized deltas — road vehicle `14–22 B`, full 20-car train `< 36 B`, vessel/submarine `20–28 B`, proxy aircraft `18 B`).
     - `TypeEntityDespawnBatch = 36` (server -> client: demoted/exited actor IDs).
     - `TypeEntityEvent = 37` (server -> client: one-shot hits, derailments, boiler bursts, dive vents, kills).
     - `TypeEntityAck = 38` (client -> server: highest applied sequence/epoch for interest recovery).
   - **Distance-tiered cadence & hard token bucket:** `0–5 km` at `5 Hz`, `5–15 km` at `1–2 Hz`, `15–45 km` air-only at `0.5 Hz`; hard per-peer ceiling **`<= 6 KB/s` nominal (`10 KB/s` burst)**, keeping total 64-client downstream (Channels 1 + 2 + 3) `<= 35 KB/s` per peer.

5. **Single-Player, Replay & `--globe` Parity:**
   - Single-player instantiates the exact same `WorldTrafficDirector` in-process (zero separate SP spawner).
   - Replays persist `(SessionSeed, MissionDate, TrafficDensity)` plus discrete combat/damage deltas rather than dumping thousands of actor poses per tick.
   - Coordinates stay frame-agnostic across flat UTM and `--globe` WGS84 ([ADR-0014](0014-round-earth-world.md)) with `RenderOrigin` rebasing ([ADR-0006](0006-floating-origin.md)).

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Stateless player-radius random spawner** | Kills persistence, contradicts early-warning radar plots ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), causes pop-in/despawn exploits, and breaks shared multiplayer battles. |
| **Continuous full 6-DOF / vehicle physics across the entire continent** | Exceeds server CPU/RAM budgets by orders of magnitude across `~1,030` airfields and thousands of kilometres of road/rail/sea. |
| **Piggybacking traffic state onto Channel 1 (`30 Hz` `NetSnapshot`)** | Crowds latency-critical player flight reconciliation packets past MTU limits and couples low-rate ground/sea updates to `30 Hz` aircraft traffic. |

## Consequences

- Delivers a persistent, historically grounded, living WW2 continent across air, road, rail, river, and sea that reacts dynamically to destroyed bridges, severed tracks, bombed refineries, and radar alerts.
- Hard preallocated pools, three-tier simulation, and a dedicated `<= 6 KB/s` Channel 3 bucket keep CPU, RAM, and 64-player bandwidth predictable and bounded.
- Total new static route-graph footprint is compact (`~45 MiB` across `ISRD` v1 + `ISML` v1 + `frontlines.json`, on top of `ADR-0032` `ISRN` v1) with zero rebuilds of existing `ISST` v2 bundles.
- Provides a clean foundation for post-1.0 dynamic campaigns where destroyed convoys, trains, tankers, and strategic sites visibly throttle regional sortie rates and supply flow.
