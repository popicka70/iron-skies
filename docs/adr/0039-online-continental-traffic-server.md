# ADR-0039: online continental traffic — shared C# simulation, spatial grid and regional budgets

- **Status:** Proposed (extends [ADR-0036](0036-realtime-multi-domain-ai-traffic.md); confirms [ADR-0001](0001-engine-and-language.md) and [ADR-0007](0007-csharp-runtime.md))
- **Date:** 2026-12-23
- **Area:** world, ai, vehicles, net, performance, server
- **Related:** [ADR-0002](0002-flight-model.md), [ADR-0004](0004-networking.md),
  [ADR-0028](0028-modular-pck-world-distribution.md), [ADR-0032](0032-continental-railway-network.md),
  [spec 0068](../specs/0068-realtime-multi-domain-ai-traffic.md),
  [spec 0072](../specs/0072-singleplayer-300km-ambient-traffic.md),
  [spec 0073](../specs/0073-online-continental-traffic.md)

## Context

The online server is to carry computer-controlled air, road, rail and sea traffic across all of
Europe. That raised the question whether C# is still the right language. A review of `332c9feb`
found that the language is not the limit; the current structure is.

**What the code does today**

1. **Online traffic is empty.** `NetworkServer.LivingWorld.cs` creates a 512-slot
   `WorldTrafficDirector` and never registers an actor. Nothing calls the spawn, despawn or event
   writers of `EntityNetProtocol`, and `MultiplayerMain.LivingWorld.cs` acknowledges state deltas
   without decoding or drawing them.
2. **Seeding, promotion and stepping live in the single-player scene.** `Main.LivingWorld*.cs`
   (about 6,700 lines without showcase, test and visual files) fills a 300 km zone around one player, with at most
   2,048 actors, and re-seeds the zone when that player moves. Few of those lines call Godot.
3. **Every actor is compared with every player**, in both the director and
   `EntityInterestScheduler`. When a Tier-0 pool is full, each further candidate also scans all
   actors for one to evict.
4. **Tier-0 pools are per server.** `Medium` allows 48 aircraft and 192 road vehicles in total,
   under one AI aircraft per player when 64 players are spread out.
5. **Road and rail deltas carry a route ID and progress, but no position.** A client can place the
   vehicle only if it holds exactly the same route table as the server.
6. **The server tick is single-threaded** inside a Godot node.

**Measurements** (Ryzen 7 5800X3D, .NET 10, Release, tiered compilation off, one thread, actors
and players spread uniformly over 4,000 × 4,000 km, `High`, medians, `0 B/tick`):

| Actors, 64 players | Director tick | Scheduler tick | Sum (33 ms server tick) |
| ---: | ---: | ---: | ---: |
| 2,048 | 0.4 ms | 0.4 ms | 0.8 ms |
| 10,000 | 1.8 ms | 2.0 ms | 3.8 ms |
| 50,000 | 12.4 ms | 10.1 ms | 22.4 ms |
| 100,000 | 37.7 ms | 20.8 ms | 58.5 ms |

| Nearest-player search, 50,000 actors | C# all pairs | C++ `-O2` all pairs | C# 50 km grid |
| --- | ---: | ---: | ---: |
| 16 players | 3.4 ms | 1.7 ms | 0.20 ms |
| 64 players | 9.3 ms | 6.7 ms | 0.25 ms |
| 256 players | 30.3 ms | 26.7 ms | 0.53 ms |

C++ gains 1.1–2×; the grid gains 17–57×. C++ reached about 4× (at 64 players) only with
`-march=native -ffast-math`, which breaks the determinism rules. One flight-model step costs
1.3–1.75 µs (`tools/sim_bench`); with a simple pilot that is about 40% of one core for 1,000
aircraft, before terrain, obstacles and weapons.

These figures come from a throwaway benchmark. Uniform placement is the favourable case: clustered
players and full pools cost more. Spec 0073 step 1 adds a committed benchmark with both cases.

## Decision

1. **Keep C#/.NET for the client, the server and the traffic simulation.** Client prediction runs
   the same flight model as the server; a second language would mean two physics implementations
   that must agree. Native code stays limited to a single function that still exceeds its budget in
   a profile after points 3 and 5 are in place.

2. **One engine-free traffic simulation for single-player and server.** Seeding, macro movement,
   promotion, Tier-0 stepping, demotion and damage write-back move from `Main.LivingWorld*.cs` to
   `src/IronSkies.FlightModel/Traffic/` behind one `TrafficWorld` class. Its inputs are catalogs,
   route graphs, ground and water queries, player positions and damage events; its outputs are actor
   states and events. Godot scripts keep file access, visuals and audio. Single-player is the same
   world with one player.

3. **Spatial grid instead of all-pairs scans.** Actors are kept in a preallocated 50 km grid. Only
   cells near a player are examined each tick by the director and the scheduler. Actors in all other
   cells are Tier 2: their position is computed from the departure tick when queried or in staggered
   batches, never all in one tick. Eviction picks from the promoted actors only.

4. **Population belongs to the world, not to a player.** The server derives traffic once from
   `(SessionSeed, MissionDate, density)`. Players only change the detail level; they never cause
   actors to be re-seeded or moved. Destroyed actors stay destroyed (ADR-0036).

5. **Tier-0 budgets per area with a server cap.** Players whose bubbles overlap form one area, and
   each area gets the preset's pool from ADR-0036. A server-wide cap per domain bounds CPU; when it
   is reached, areas shrink proportionally, and actors in combat are never evicted.
   Per-peer bandwidth stays `<= 6 KB/s` nominal and `10 KB/s` burst.

6. **Parallel by area, with an identical result.** Areas may be stepped on worker threads. Work that
   crosses areas (hits, area merges, network output) runs afterwards on one thread, ordered by area
   and actor index. The state hash must not depend on the thread count. `AircraftSimulator.Step`
   itself stays single-threaded and allocation-free.

7. **Positions on the wire.** Road deltas replace `RouteId` + `ProgressDm` with quantised east and
   north, and the lateral byte with heading, keeping 18 B. Clients then need no road graph. Trains
   keep edge and progress because their cars follow the track; the server sends the rail graph's
   checksum at join, and a client without a matching graph shows no trains and logs the reason.
   `EntityNetProtocol` gets a new version byte. Spawn and despawn batches are repeated until
   acknowledged, because Channel 3 is unreliable.

8. **Godot stays the server host for now.** Networking uses Godot's `SceneMultiplayer`, so leaving
   it changes the transport on both sides. That needs its own ADR and a measured reason.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Rewrite the server in C++ or Rust | Gains 1.1–2× where the grid gains 17–57×, and splits the flight model that client prediction depends on. |
| Go server | Same split of the flight model, with a garbage collector and no measured speed advantage. |
| C# game with a native traffic library now | Adds per-platform builds and a data boundary before any profile shows a need. Remains the fallback of point 1. |
| Several server processes, each owning part of Europe | Needs handover of players and combat across borders. Not justified at the 64-player limit. |
| Seed traffic around each player, as single-player does | Overlapping zones conflict, and actors would vanish or move when a player leaves. |
| Ship the road graph to every client | About 340 MB of `ISRD` files on disk, plus a version match, to save no bytes per delta. |

## Consequences

- The largest cost is moving the single-player code without changing how its traffic behaves; it is
  done one domain at a time.
- Online and single-player share one traffic implementation and one set of tests.
- Single-player traffic becomes persistent across Europe instead of re-seeding every 150 km.
- The server needs route data for all regions. Its memory use is not measured yet; if it is too high,
  geometry is loaded only for cells near players and Tier 2 uses a coarse path.
- The wire change breaks nothing in use, because no online traffic is sent today.

## When to revisit

- A profile shows one function over its budget after points 3 and 6: port that function.
- Garbage collection pauses on the server exceed 10 ms: tune the server separately from the client,
  whose `DOTNET_GCgen0size` value it currently shares.
- The player limit is to rise well above 64: reconsider the transport and splitting the world.
