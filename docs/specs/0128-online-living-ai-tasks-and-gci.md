# 0128 — Online Living AI Traffic, Dynamic EC Task Board & Radar-Driven GCI

**Status:** proposed
**Updated:** 2026-12-26
**Area:** multiplayer, ai, traffic, combat, mission, net, audio, localization

> **Related:** [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 2 decision),
> [ADR-0027](../adr/0027-learned-ai-policy-inference-and-format.md),
> [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md),
> [ADR-0031](../adr/0031-realistic-ai-tactical-flight-formations.md),
> [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
> [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [ADR-0039](../adr/0039-online-continental-traffic-server.md),
> [Spec 0073](0073-online-continental-traffic.md) (prerequisite `TrafficWorld`),
> [Spec 0127](0127-online-theatre-operations-and-ready-room.md) (Phase 1).

## Goal

Make every online Theatre Operation feel alive from `1` solo player up to `64` humans by wiring
the shared engine-free `TrafficWorld` ([Spec 0073](0073-online-continental-traffic.md)), an
Enduring-Confrontation-style **Dynamic Task Board** (AI bomber streams, frontline ground battles,
road/rail/maritime convoys, recon sorties, and air-superiority zones), population-responsive
6-DOF AI combat scaling (`LearnedPilot` + `PilotPerception`), and authentic **EWR radar-coupled
GCI radio callouts** (zero arcade HUD markers, real SEAD value).

## Current state

- [Spec 0073](0073-online-continental-traffic.md) (`active`) defines the engine-free `TrafficWorld`
  extraction, 50 km spatial grid, Channel 3 spawn/delta sync (`EntityNetProtocol` `34..38`,
  `<= 6 KB/s` per peer), and client rendering. Today the server's `WorldTrafficDirector` still
  registers zero actors.
- Tactical AI formations (`Formation`, `FormationTacticsController`, `ADR-0031`), human-like
  perception (`PilotPerception`, `WeatherCloudLineOfSight`), learned fighter policies
  (`LearnedPilot`, `fighter_v1.ispn`, `8.2 µs/decision`), integrated AAA/radars
  (`AaaBatteryModel`, `AaaNetProtocol` `32`/`33`), and 29-language structured radio comms
  (`RadioCommsModel`, `RadioCommsService`) are all shipped and engine-free/client-wired.
- [Spec 0127](0127-online-theatre-operations-and-ready-room.md) establishes `OnlineMissionDirector`
  and reserves `TypeObjectiveUpdate = 48` (dynamic task cards) and `TypeGciVector = 51`.

## Requirements and constraints

- **Prerequisite:** [Spec 0073](0073-online-continental-traffic.md) steps 1–4 (`TrafficWorld`
  shared road/rail/sea/air simulation, Channel 3 client rendering, and 50 km spatial grid) MUST be
  complete before wiring online convoys and ambient air/ground/maritime traffic — never build a
  duplicate server-only spawner (`ADR-0039`).
- **Simulation & performance budgets:**
  - Server `30 Hz` tick `<= 12 ms` target (`<= 16 ms` p99) at 64 clients with living traffic and AI.
  - Per-peer downstream bandwidth `<= 35 KB/s` combined across all 4 ENet channels (Channel 3
    traffic strictly `<= 6 KB/s` nominal, `10 KB/s` burst).
  - `0 B/tick` heap allocation in `OnlineTaskGenerator`, `OnlineAiScaler`, and `OnlineGciDirector`.
  - AI combat aircraft MUST fly the real 6-DOF flight/damage/G-physiology model (`PilotPerception`
    cloud LOS + sun glare ON; no omniscient vision through clouds).
- **Authentic GCI (zero arcade markers):**
  - Never display enemy HUD markers or exact real-time GPS pins on the kneeboard.
  - GCI vectors originate strictly from intact coalition EWR radars (`chain-home`, `chain-home-low`,
    `freya`, `wurzburg`, `wurzburg-riese`, `scr-584` in `AaaBatteryModel`) with altitude/horizon
    line-of-sight and radar-range checks; destroying a radar creates a real detection blind zone.
- **File-size caps:** Put new server/client code in dedicated partials (`NetworkServer.OnlineAi.cs`,
  `NetworkClient.OnlineGci.cs`, `MultiplayerMain.OnlineGci.cs`); keep `NetworkServer.cs <= 1,626`
  and all new files `<= 1,200` lines.

## Plan

1. [ ] **Dynamic EC Task Board engine (`src/IronSkies.FlightModel/Online/OnlineTaskGenerator.cs`):**
       - Maintain `3–5` simultaneous timed tasks per coalition, seeded deterministically from the
         operation's AO box, active sectors, airfields, road/rail/sea corridors, and target catalog:
         1. *Bomber Stream (Escort / Intercept):* spawns a coalition AI bomber `Formation` (`ADR-0031`)
            plus optional escort fighters from a rear airfield targeting an enemy strategic facility
            or airfield; emits opposing Escort and Intercept tasks on `TypeObjectiveUpdate = 48`.
         2. *Frontline Ground Battle (CAS):* activates opposing armored/vehicle columns in a
            contested frontline sector; player & AI kills shift sector capture progress.
         3. *Logistics Interdiction:* spawns a trackable road truck column, articulated freight
            train (`ISRN`), or coastal maritime convoy (`ISML`) en route to a forward depot/airfield;
            destroying `>= 70%` cancels the delivery and awards coalition tickets.
         4. *Aerial Reconnaissance:* designates an unrevealed enemy depot, radar, or marshalling
            yard (plus optional AI recon plane to intercept); overflying within camera altitude/cone
            and landing safely (RTB) reveals exact target coordinates on the coalition kneeboard.
         5. *Air Superiority (CAP):* opens a timed contested airspace zone over a frontline sector;
            coalition presence & air kills drain enemy theatre strength.
       - Unit-test deterministic task lifecycle, completion/expiry rewards, recon visibility gating
         (enemy coalition never receives friendly recon reveals), and `0 B/tick` steady-state stepping.
2. [ ] **Population-responsive AI combat director (`src/IronSkies.FlightModel/Online/OnlineAiScaler.cs`):**
       - Implement smooth population scaling curve:
         * `1–12` human players → up to `16–24` Tier-0 AI combat aircraft (CAP flights, bomber/escort
           packages, recon flights) using `LearnedPilot` (`fighter_v1.ispn`) + `PilotPerception`.
         * `13–23` humans → linear taper of AI fighter CAP slots.
         * `24–64` humans → `0–4` AI fighter CAP slots (PvP center stage) while bomber streams,
           recon, ground convoys, trains, ships, and AAA remain active within server tick budgets.
       - Wire AI combat aircraft into `NetworkServer.OnlineAi.cs` using existing multiplayer snapshot
         replication and lag-compensated hitboxes (no separate ad-hoc client renderer).
3. [ ] **Operation-scoped `TrafficWorld` coupling (`NetworkServer.OnlineAi.cs`):**
       - Connect `OnlineMissionDirector` and `OnlineTaskGenerator` to `Spec 0073`'s `TrafficWorld`:
         anchor higher Tier-0 road/rail/maritime/air density inside the AO box, bind task convoys/
         trains/ships to real `TrafficWorld` actor IDs so Channel 3 deltas and `EntityEvent`
         destruction drive task progress directly, and respect `--traffic-density` caps.
4. [ ] **Radar-coupled GCI director & 29-language radio vectors (`OnlineGciDirector.cs` + client):**
       - Add `src/IronSkies.FlightModel/Online/OnlineGciDirector.cs`: scan intact coalition EWR
         units from `AaaBatteryModel` (checking radar range, Earth curvature horizon on `--globe`,
         and sector coverage), cluster enemy aircraft into raids (`single`, `flight`, `large formation`),
         and emit rate-limited coalition-scoped `TypeGciVector = 51` messages (`bearingDeg`, `rangeKm`,
         `altitudeAngels`, `headingOctant`, `contactSize`, `sectorId`).
       - Extend `RadioCommsModel.cs` with structured GCI event IDs (e.g. `GciBanditVector`,
         `GciBomberRaid`, `GciRadarLost`, `GciTaskAssigned`) and translate all new radio & kneeboard
         task/GCI strings across all 29 locales (`tools/check_locales.py`).
       - Wire `NetworkClient.OnlineGci.cs` → `RadioCommsService` (captions/audio) and coarse pulsing
         sector alerts on `KneeboardMapPanel` / `OnlineBriefingMapModel` (never exact HUD markers).
5. [ ] **SEAD feedback & headless E2E verification (`tools/net_online_ai_test.sh`):**
       - Verify destroying an EWR radar unit immediately removes that sector from enemy GCI
         broadcasts and triggers `GciRadarLost` for the defending coalition.
       - Add `tools/net_online_ai_test.sh` verifying bomber-stream spawn & intercept scoring,
         `TrafficWorld` convoy interdiction (`>= 70%` destruction), recon overfly + RTB reveal,
         pop-scaling AI CAP budget at 1 vs 24 simulated players, GCI callouts + EWR blind-zone
         degradation, and `<= 12 ms` tick / `<= 35 KB/s` downstream bandwidth.

## Acceptance and verification

- [ ] Solo player joining `--operation normandy-breakout-1944` immediately receives `3–5` live
      tasks, sees `TrafficWorld` road/rail/sea/air actors, hears GCI vectors, and encounters
      6-DOF AI patrols/bombers flying with `PilotPerception`.
- [ ] Destroying an opposing `Freya` / `Chain Home` radar silences GCI reporting in that radar's
      coverage cone until repaired.
- [ ] 64-client synthetic load test stays `<= 16 ms` p99 tick and `<= 35 KB/s/client` combined.
- [ ] `./tools/net_online_ai_test.sh`, `./tools/net_traffic_test.sh`, and
      `./tools/run_gates.sh --changed origin/main --jobs 4` report `GATE PASSED`.

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Online"
python3 tools/check_locales.py
./tools/net_online_ai_test.sh 7863
./tools/run_gates.sh --changed origin/main --jobs 4
```

## Risks and decisions

- **Dependency on Spec 0073 (`TrafficWorld`):** If `Spec 0073` steps 5–7 (continental 50,000-actor
  parallelism) are still in progress, Spec `0128` only requires steps 1–4 (`TrafficWorld` domain
  extraction, Channel 3 rendering, and 50 km grid scoped to the `200–350 km` AO box).
- **AI CPU spike on large bomber raids:** Cap simultaneous Tier-0 AI formations per AO (default
  1 active bomber stream of 4–6 aircraft + 2–4 escorts) so 6-DOF + turret gunners stay inside the
  `12 ms` tick budget alongside human players.
- **No spy leaks:** `TypeGciVector` and recon-revealed `TypeObjectiveUpdate` fields MUST be
  filtered per recipient coalition on the server before encoding.

## Remaining work

Blocked on [Spec 0073](0073-online-continental-traffic.md) steps 1–4 and
[Spec 0127](0127-online-theatre-operations-and-ready-room.md); Step 1 (`OnlineTaskGenerator`
engine-free core) can begin once Spec `0127` Step 1 lands.

## Changelog

- 2026-12-26 — initial spec drafted from accepted [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 2).
