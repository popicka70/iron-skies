# 0073 — Online Continental Traffic

**Status:** active
**Updated:** 2026-12-23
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

- The server's `WorldTrafficDirector` has no actors, spawn messages are never sent, and clients draw
  nothing from Channel 3 state deltas.
- Single-player traffic works (spec 0072) but its seeding and stepping sit in `Main.LivingWorld*.cs`.
- The director and scheduler compare every actor with every player: 22 ms per tick at 50,000 actors
  and 64 players, 58 ms at 100,000.

## Requirements and constraints

- Everything under `src/IronSkies.FlightModel/` stays engine-free, uses `double` and
  `DeterministicMath`, and allocates `0 B/tick`.
- Single-player traffic must not visibly regress; `--living-world-test` stays green at every step.
- Per-peer traffic bandwidth `<= 6 KB/s` nominal, `10 KB/s` burst.
- `StructureCell.FormatVersion = 2` and `NetProtocol.cs` stay untouched; files `<= 1,200` lines.

## Plan

1. [ ] **Benchmark.** Add `tools/traffic_bench`: director and scheduler at 2,000 to 100,000 actors and
       1 to 64 players, uniform and clustered, with full pools. Record memory for all `ISRD` regions.
2. [ ] **Shared simulation.** Introduce `TrafficWorld` and move one domain per commit: sea, rail, road,
       air. Single-player uses it from the first domain on.
3. [ ] **Online, small.** The server seeds about 2,000 actors. Send spawn, despawn and event messages
       with repeat until acknowledged, add the position-based road delta and the rail graph checksum,
       fill in the air and vessel heading (sent as 0 today), and draw actors on the client.
4. [ ] **Grid.** Replace the all-pairs scans in director and scheduler; stagger Tier-2 updates; raise the
       population to 50,000.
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
- [ ] `0 B/tick` in `TrafficWorld`; per-peer Channel 3 traffic within budget with 64 clients.
- [ ] A new `tools/net_traffic_test.sh` covers spawn, movement, destruction, late join and packet loss.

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

All steps; step 1 is next.

## Changelog

- 2026-12-23 — ADR-0039 accepted by the owner; spec active.
- 2026-12-23 — initial draft — written from the C# architecture review and its measurements.
