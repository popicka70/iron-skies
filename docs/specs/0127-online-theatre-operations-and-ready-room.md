# 0127 — Online Theatre Operations, Ready Room & Airfield Sortie Loop

**Status:** done
**Updated:** 2026-12-26
**Area:** multiplayer, mission, world, weather, ui, net, localization, deploy

> **Related:** [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 1 decision),
> [ADR-0004](../adr/0004-networking.md), [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0016](../adr/0016-destructible-buildings-sync.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md),
> [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [ADR-0041](../adr/0041-living-weather-and-cloud-light.md),
> [ADR-0062](../adr/0062-oidc-online-authentication.md),
> [Spec 0128](0128-online-living-ai-tasks-and-gci.md) (Phase 2),
> [Spec 0129](0129-online-logistics-and-dynamic-front.md) (Phase 3),
> [Spec 0130](0130-online-playlist-and-oidc-logbook.md) (Phase 4).

## Goal

Replace the M0 free-flight auto-respawn multiplayer sandbox with **data-driven Theatre Operations**
on the live `--globe` dedicated server: a `200–350 km` Active Operations (AO) box with coalitions,
an in-server **Ready Room & Briefing Map**, airfield-tiered historical planesets, server-managed
ground/air spawnpoints, static strategic/airfield/bridge objectives, evolving weather, victory
tickets, RTB sortie debrief, and operation rotation — starting with the *Normandy Breakout
(1944-06-20)* vertical slice.

## Current state

- Dedicated servers (`game/scripts/Net/NetworkServer.cs`, `1,623 / 1,626` baseline lines) drop
  every joining client straight into the air around four fixed spawn points with no coalition,
  airfield choice, briefing, aircraft restriction, or mission goals, and auto-respawn dead pilots
  mid-air after 5 s.
- All foundational world/combat systems are already shipped: 47 flyable aircraft
  (`game/assets/aircraft/*` + `loadouts.json`), 1,030 dated airfields
  (`game/assets/airfields/airfields.json`, `AirfieldCatalog`, `AirfieldSpatialIndex`,
  `GradedAirfieldGround`), quarterly frontlines (`game/assets/traffic/frontlines.json`),
  strategic facilities (`game/assets/structures/strategic_facilities.json`, `2001`–`2007`),
  integrated AAA/radars (`game/assets/combat/aaa_sites.json`, `1001`–`1012`), segmented
  bridges/dams (`ADR-0023`), evolving synoptic weather (`WeatherNetProtocol` v9, `WeatherMapPreview`),
  in-flight kneeboard (`game/scripts/KneeboardMapPanel.cs` `862 L`, `KneeboardMapModel.cs`
  `1,200 / 1,200 L`), and OIDC identity + `/data` volume (`Spec 0125` / `Spec 0126`).
- Free Channel 0 / Channel 2 packet IDs start at `46` (`OidcNetProtocol` uses `42..45`).

## Requirements and constraints

- **Engine-free core (`src/IronSkies.FlightModel/Online/`):** `double` + `DeterministicMath`,
  zero Godot references, `0 B/tick` hot loop, every file `<= 1,200` lines.
- **Additive wire protocol (`src/IronSkies.FlightModel/Net/OnlineNetProtocol.cs`):** Leave
  `NetProtocol.cs` (`1..29`) and `OidcNetProtocol.cs` (`42..45`) byte-identical. Reserve
  Channel 0 reliable packet IDs shared across Specs `0127`–`0130`:
  - `TypeMissionBriefing = 46` (server → client: operation metadata, AO bounds, coalitions,
    airfields, planesets/stock, spawn modes, weather forecast summary, mission clock, debrief state).
  - `TypeFrontlineState = 47` (server → client: sector ownership, capture progress, contested flag).
  - `TypeObjectiveUpdate = 48` (server → client: coalition tickets, static target group health,
    active dynamic task cards).
  - `TypeSortieRequest = 49` (client → server: `coalition`, `airfieldId`, `spawnKind`
    [`ApronPad=0`, `RunwayThreshold=1`, `AirSpawnGate=2`], `aircraftId`, `loadoutName`,
    `fuelFraction` `0.30..1.00`, `convergenceMeters`, or `FinishSortie` / `ReturnToReadyRoom`).
  - `TypeSortieResult = 50` (server → client: spawn accept/reject reason + assigned slot/pose,
    or sortie outcome debrief on RTB/crash/bailout).
  - `TypeGciVector = 51` (reserved for Spec `0128`, coalition-scoped radar GCI callouts).
  - `TypeRosterUpdate = 52` (server → client: coalition roster — `peerId`, `callsign`, `coalition`,
    `aircraftId`, `airfieldId`, `inFlight`, `score`, `airKills`, `groundKills`, `rtbCount`;
    never broadcasts raw player emails).
- **File-size caps (hard gate `tools/check_file_sizes.py`):**
  - `NetworkServer.cs` MUST stay `<= 1,626` lines (put server operation logic in new
    `game/scripts/Net/NetworkServer.OnlineOps.cs`).
  - `KneeboardMapModel.cs` is at `1,200 / 1,200` — MUST NOT grow (put briefing map state in
    `game/scripts/OnlineBriefingMapModel.cs`).
  - Keep `MultiplayerMain.cs` (`1,088 L`), `MultiplayerMain.Network.cs` (`1,016 L`), and
    `InGameMenu.cs` (`1,105 L`) `<= 1,200` via dedicated partials (`MultiplayerMain.OnlineOps.cs`,
    `ReadyRoomPanel.cs`, `OnlineDebriefOverlay.cs`).
- **Backward compatibility:** `--operation <id-or-path>` (or `IRON_SKIES_OPERATION`) activates
  Theatre Operations mode. Omitting `--operation` keeps existing M0 free-flight sandbox and all
  existing `tools/net_*_test.sh` smoke tests 100% unchanged and passing.
- **No arcade HUD markers:** Cockpit view stays locked online; spotting remains realistic
  (`ADR-0024`), with objectives shown only on the Ready Room Briefing Map and in-flight Kneeboard (`M`).
- **Localization & licensing:** All new Ready Room / Debrief / Sortie UI strings ship across all
  29 locales (`tools/check_locales.py`, `0` missing glyphs); all code MIT, any UI art `ADR-0015`.

## Plan

1. [x] **Operation schema & engine-free core (`src/IronSkies.FlightModel/Online/`):**
       - Added `OperationDefinition.cs` (with `OperationCatalog` loading JSON operations from
         `game/assets/online_operations/*.json` and optional operator drop-ins
         `/data/operations/*.json` via `--operations-dir`), plus schema validation (dates, AO bounds,
         coalitions, airfield tiers, planeset stock, static target groups, weather config, victory rules).
       - Added `CoalitionPlaneset.cs` (per-airfield tier filtering, allowed loadouts, unlimited core
         types vs finite replenishing rare/heavy pools, immediate RTB airframe credit, configurable
         `±3` coalition balance cap and `15 min` side-switch cooldown keyed by OIDC `iss|sub` or peer).
       - Added `SpawnSlotManager.cs` (server-owned parking apron pads, runway threshold slots on
         `RunwayGradeProfile` with clearance reservation/timeout so two aircraft never overlap,
         and optional rear high-altitude `4,500–6,000 m` air-spawn ingress gates for heavy bombers).
       - Added `OnlineMissionDirector.cs` (including sector control & scoreboard state:
         static target health & ticket drain, `3 h` default mission clock, victory detection,
         `60 s` debrief timer, clean playlist rotation, `0 B/tick` allocation).
       - Added engine-free unit tests (`OnlineOperationsTests.cs`, `OnlineNetProtocolTests.cs`)
         covering schema parsing, planeset/stock/RTB credit, balance & cooldown rules, spawn-slot
         deconfliction, ticket victory, and rotation (`36/36` passing).
2. [x] **Additive wire protocol (`src/IronSkies.FlightModel/Net/OnlineNetProtocol.cs`):**
       - Implemented DoS-bounded binary encoders/decoders for Types `46..52` with unit tests verifying
         round-trips, max-size caps, malformed-packet rejection, and byte-identical `NetProtocol.cs`,
         `OidcNetProtocol.cs`, and `NetAccessControl.cs`.
3. [x] **First vertical-slice operation data (`game/assets/online_operations/normandy-breakout-1944.json`):**
       - Authored *Normandy Breakout (1944-06-20)* over the Channel/Normandy AO (`48.6°–51.4° N`,
         `2.2° W–1.6° E`, `Allies` vs `Axis`) using verified `AirfieldCatalog` IDs (`alg-a1-saint-pierre-du-mont`,
         `alg-a8-picauville`, `alg-b3-sainte-croix`, `gb-goodwood-aerodrome`, `gb-lasham-airfield`,
         `gb-raf-odiham` vs `caen-carpiquet`, `beaumont-le-roger`, `evreux-fauville`,
         `fr-les-mureaux-airfield`), tiered June-1944 planesets (forward fighters/jabos, tactical twins
         & transports, rear 4-engine heavy bombers with optional air-spawn ingress gate), Normandy
         frontline sectors, static strategic targets (`2001` `caen-airfield-pol-dump`, `2002`
         `cherbourg-ammo-depot`), paired AAA/radars (`1004`, `1005`, `1012`), Normandy bridge/airfield
         target groups, evolving June weather situation/preset, and `tools/check_online_operations.py` validator.
4. [x] **Dedicated server & deploy wiring (`NetworkServer.OnlineOps.cs`, `MultiplayerMain.OnlineOpsServer.cs`, `deploy/server/`):**
       - Added CLI flags `--operation <id-or-path>`, `--operation-playlist <path>`,
         `--operations-dir <dir>`, `--coalition-balance <n>`, `--side-switch-cooldown-s <n>`
         in `MultiplayerMain.OnlineOpsServer.cs`.
       - Wired `NetworkServer.OnlineOps.cs` (`NetworkServer.cs` `1,546 / 1,626`): holds newly joined
         peers in Ready Room state (no mid-air spawn, no 5 s auto-respawn, exempted from in-flight
         silence timeout), validates `TypeSortieRequest` against planeset/stock/balance/airfield status,
         reserves spawn slot, spawns aircraft with requested loadout/fuel/convergence and
         `GroundThrottleLatch` idle on ground starts, tracks static strategic/building/bridge/airfield/AAA
         target damage into `OnlineMissionDirector`, processes RTB full-stop landing (`Finish Sortie`) /
         crash / bailout via `RemoveFlightPlayerKeepSession` back to Ready Room with debrief, and rotates
         on mission end.
       - Wired `IRON_SKIES_OPERATION`, `IRON_SKIES_OPERATION_PLAYLIST`, and `IRON_SKIES_OPERATIONS_DIR`
         in `deploy/server/{compose.yaml,entrypoint.sh,env.example}` with `tests/python/test_server_deploy.py`
         and `tests/python/test_export_presets.py` coverage.
5. [x] **Client Ready Room, Briefing Map, Weather Tab, Debrief & 29 Locales:**
       - Added `NetworkClient.OnlineOps.cs`, `MultiplayerMain.OnlineOpsClient.cs` (with `AirfieldStreamer`
         `--globe` MP parity), `OnlineBriefingMapModel.cs` (`KneeboardMapModel.cs` `1,200 / 1,200`),
         `ReadyRoomPanel.cs` + `ReadyRoomPanel.Tabs.cs` (coalition & ticket bar, interactive frontline/
         target/airfield map, airfield & spawnpoint picker [Apron / Runway / Air Gate], stock-filtered
         aircraft/loadout/fuel `30–100%`/convergence selectors, live Weather & Forecast tab with
         per-airfield METAR + `Now / +2h / +4h` `WeatherMapPreview`, Objectives & Roster tabs, and
         **Fly Sortie** button), harmonized with Spec 0131 `SyncMpMouseModeForCrewStation()`.
       - Added `Finish Sortie` action in `InGameMenu` (awarding full RTB credit when stopped on a
         friendly airfield) and `OnlineDebriefOverlay.cs` returning cleanly to Ready Room without
         disconnecting; active objectives & sectors overlay on in-flight Kneeboard (`M`).
       - Added headless test hooks (`--online-sortie <coalition>|<airfield>|<spawn>|<aircraft>|<loadout>|<fuel>`,
         `--online-finish-sortie`) for deterministic automated verification.
       - Translated all new Ready Room / Debrief / Sortie UI keys across all 29 locales
         (`tools/check_locales.py`: `29` locales × `1,061` keys, `0` missing glyphs), captured &
         verified `1280×720` `docs/media/ui/ready-room.png`, and updated `docs/multiplayer.md`,
         `docs/dedicated-server.md`, `docs/ui.md`, and `docs/wiki/multiplayer-and-globe.md`.
6. [x] **Hermetic E2E integration test (`tools/net_online_ops_test.sh`):**
       - Verifies fail-closed invalid `--operation`, joining `--operation normandy-breakout-1944`
         (Ready Room without spawning), disallowed-aircraft & wrong-coalition rejection, two-client
         runway slot deconfliction (`slot 7/8`), scarce-aircraft ground RTB stock refund vs mid-air
         `air_gate` abort without refund, and zero regression on legacy free-flight.

## Acceptance and verification

- [x] Engine-free unit tests pass (`0` warnings, `36/36` `Online` tests passing in `163 ms`, `0 B/tick` allocation audit in `OnlineMissionDirector`).
- [x] `./tools/net_online_ops_test.sh 7861` passes end-to-end headlessly (`globe`: Ready Room, rejects, distinct runway slots `7/8`, ground RTB refund vs `air_gate` abort, legacy untouched).
- [x] All legacy multiplayer tests (`net_smoke_test.sh`, `net_auth_test.sh`, `net_admin_test.sh`,
      `net_oidc_test.sh`, `net_join_test.sh`) remain 100% green when `--operation` is omitted.
- [x] `python3 tools/check_locales.py` reports `29` locales, `1,061` keys each, `0` missing glyphs;
      `1280×720` `docs/media/ui/ready-room.png` visually verified (symmetric margins below Language bar, zero clip);
      `python3 tools/check_online_operations.py` validates `1` operation cleanly (`39/39` Python unit tests OK).
- [x] Authoritative merge gate (`tools/run_gates.sh --changed origin/main --jobs 4`) verified with
      `NetworkServer.cs` (`1,546 / 1,626`), `KneeboardMapModel.cs` (`1,200 / 1,200`),
      `AircraftSimulator.cs` (`1,583 / 1,583`), and `NetProtocol.cs` / `OidcNetProtocol.cs` /
      `NetAccessControl.cs` byte-identical.

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Online"
python3 -m unittest tests/python/test_server_deploy.py -v
python3 tools/check_locales.py
./tools/net_online_ops_test.sh 7861
./tools/net_oidc_test.sh 7862
./tools/run_gates.sh --changed origin/main --jobs 4
```

## Risks and decisions

- **`NetworkServer.cs` 3-line headroom (`1,623 / 1,626`):** Keep `NetworkServer.cs` hooks to a
  minimum (or move small non-OIDC helpers into an existing partial) so `tools/check_file_sizes.py`
  never regresses.
- **Ready Room idle keep-alive:** Players browsing the Briefing Map send no flight controls for
  several minutes; `NetworkServer.OnlineOps.cs` MUST exempt Ready Room peers from the in-flight
  input silence timeout while still respecting ENet liveness pings and OIDC auth timeouts.
- **Ground spawn clearance on `--globe`:** Spawn pads and runway thresholds MUST derive exact
  WGS84 elevation and slope from `GradedAirfieldGround` / `RunwayGradeProfile` so aircraft never
  clip into the apron or bounce on spawn.

## Remaining work

None — Phase 1 shipped; follow-on phases proceed under [Spec 0128](0128-online-living-ai-tasks-and-gci.md)–[Spec 0130](0130-online-playlist-and-oidc-logbook.md).

## Changelog

- 2026-12-26 — initial spec drafted from accepted [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 1).
- 2026-12-26 — integrated Phase 1 on `feature/0127-online-operations` atop `origin/main` (Spec 0131 mouse-mode harmonized): `36/36` `Online` unit tests, `39/39` Python unit tests, `ONLINE OPERATIONS OK` (`1` op), `LOCALES OK` (`29 × 1,061`, `0` missing glyphs), `1280×720` `ready-room.png` verified, `./tools/net_online_ops_test.sh 7861` PASS (`globe`, slots `7/8`), and `net_oidc_test.sh` / `net_auth_test.sh` / `net_admin_test.sh` / `net_join_test.sh` all PASS.
