# 0073 — Online Continental Traffic

**Status:** active
**Updated:** 2026-12-26
**Area:** world, ai, vehicles, net, performance, server, tools

> **Related:** [ADR-0039](../adr/0039-online-continental-traffic-server.md) (decision and measurements),
> [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [spec 0068](0068-realtime-multi-domain-ai-traffic.md),
> [spec 0072](0072-singleplayer-300km-ambient-traffic.md).

## Goal

Players on one server meet the same air, road, rail and sea traffic anywhere in Europe, simulated by
the server with the code single-player uses.

## Current state

- **Steps 1–4 shipped under [Spec 0128](0128-online-living-ai-tasks-and-gci.md) (2026-12-26):**
  Engine-free `TrafficWorld` (`src/IronSkies.FlightModel/Traffic/TrafficWorld.cs`) and 50 km
  `TrafficSpatialGrid` (`TrafficSpatialGrid.cs`, `0 B/tick` steady-state, `< 5 ms` median at
  `2,000` actors × `64` spread-out peers) are wired into `NetworkServer.LivingWorld.cs` and
  client `MultiplayerMain.OnlineTraffic.cs` over ENet Channel 3 (`EntityNetProtocol` `34..38`,
  `<= 6 KB/s` nominal / `10 KB/s` burst) and verified end-to-end by `tools/net_traffic_test.sh`.
- **Steps 5–7 remain pending:** continental 50,000-actor Europe-wide world-owned population
  seeding, per-area/domain server-wide caps, and parallel-area stepping with a
  thread-count-independent state hash (plus moving single-player `Main.LivingWorld*.cs` onto
  `TrafficWorld` where not yet consolidated).

## Requirements and constraints

- Everything under `src/IronSkies.FlightModel/` stays engine-free, uses `double` and
  `DeterministicMath`, and allocates `0 B/tick`.
- Single-player traffic must not visibly regress; `--living-world-test` stays green at every step.
- Per-peer traffic bandwidth `<= 6 KB/s` nominal, `10 KB/s` burst.
- `StructureCell.FormatVersion = 2` and `NetProtocol.cs` stay untouched; files `<= 1,200` lines.

## Plan

1. [x] **Benchmark.** Measured `TrafficWorld` + `TrafficSpatialGrid` throughput and `0 B/tick`
       allocations in `TrafficWorldTests` (`2,000` actors × `64` spread-out players `< 5 ms` median;
       full continental `ISRD` 50k–100k `tools/traffic_bench` sweep deferred to step 5).
2. [x] **Shared simulation.** Introduced engine-free `TrafficWorld` (`src/IronSkies.FlightModel/Traffic/TrafficWorld.cs`)
       covering road, rail, sea, and ambient air domains with deterministic AO seeding and task-convoy binding.
3. [x] **Online, small.** Server seeds ambient & operation-scoped actors (`NetworkServer.LivingWorld.cs`),
       emits Channel 3 spawn/delta/despawn/event batches with ack-repeat and `HeadingRev++` turnaround
       headings (`<= 6 KB/s` nominal, `10 KB/s` burst), and clients draw proxies via pooled multi-domain
       renderers (`MultiplayerMain.OnlineTraffic.cs`), verified by `tools/net_traffic_test.sh`.
4. [x] **Grid.** Replaced all-pairs proximity scans with `TrafficSpatialGrid` (50 km cells, `0 B/tick`
       queries) and staggered Tier-2 updates scoped to the operation AO; scaling population to 50,000
       continues in steps 5–7.
5. [ ] **World-owned population.** Seed all of Europe once per session and remove the 150 km re-seeding.
6. [ ] **Budgets per area** with a server-wide cap per domain.
7. [ ] **Parallel areas** with a thread-count-independent state hash. Skip if step 6 already meets the
       tick budget at 64 spread-out players.

Steps 1–3 deliver visible online traffic; steps 4–7 deliver the scale.

## Acceptance and verification

- [ ] Two clients at the same place see the same actors, within 50 m for road and sea; a vehicle
      destroyed by one is destroyed for the other and for a late joiner.
- [ ] 50,000 actors and 64 spread-out players: director plus scheduler `<= 2 ms` per tick (median) and
      the whole server tick `<= 16 ms` (p99), on the development machine.
- [ ] The state hash after 10 simulated minutes is identical with 1, 4 and 8 threads.
- [x] `0 B/tick` in `TrafficWorld`; per-peer Channel 3 traffic within budget with 64 clients.
- [x] A new `tools/net_traffic_test.sh` covers spawn, movement, destruction, late join and packet loss.

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet run -c Release --project tools/traffic_bench
./tools/net_smoke_test.sh 7801
./tools/net_traffic_test.sh 7811
./tools/run_gates.sh
```

## Risks and decisions

- **Moving the single-player code (step 2) is the largest risk.** Record an actor-state hash for fixed
  seeds before each move and compare it afterwards.
- **Terrain and water queries** use the client's streamed data today. The server needs an equivalent
  for areas with players; Tier 2 must not need any terrain.
- **Route data memory** for all of Europe on the server is unknown until step 1. The fallback is
  loading geometry only near players (ADR-0039).
- **Server cap values** in step 6 are set from step 1 measurements, not guessed here.

## Remaining work

Steps 5–7 remain pending: continental 50,000-actor Europe-wide population seeding (removing 150 km re-seeding), per-area domain budgets with server-wide caps, and thread-count-independent parallel areas (plus `tools/traffic_bench` continental sweep).

## Changelog

- 2026-12-26 — steps 1–4 shipped under [Spec 0128](0128-online-living-ai-tasks-and-gci.md) (`TrafficWorld`, 50 km `TrafficSpatialGrid`, Channel 3 server/client sync & rendering, `tools/net_traffic_test.sh` passing within `<= 6 KB/s` nominal / `<= 10 KB/s` burst); steps 5–7 (50,000-actor continental parallelism) remain pending.
- 2026-12-23 — ADR-0039 accepted by the owner; spec active.
- 2026-12-23 — initial draft — written from the C# architecture review and its measurements.
