# 0129 — Persistent Dynamic Front, Supply Logistics & Transport Sorties

**Status:** done
**Updated:** 2026-12-26
**Area:** multiplayer, world, mission, traffic, net, persistence, ui, localization

> **Related:** [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 3 decision),
> [ADR-0003](../adr/0003-maps-and-persistence.md),
> [ADR-0016](../adr/0016-destructible-buildings-sync.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md),
> [ADR-0032](../adr/0032-continental-railway-network.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [Spec 0127](0127-online-theatre-operations-and-ready-room.md) (Phase 1),
> [Spec 0128](0128-online-living-ai-tasks-and-gci.md) (Phase 2).

## Goal

Upgrade online Theatre Operations from rotating standalone `3 h` matches into an optional
**multi-day Persistent Dynamic Front**: SQLite persistence across mission cycles and server
restarts, a live rear-to-front supply chain coupling bridges/rail/convoys/depots to airfield
readiness and rare-aircraft stock, and playable `C-47` / `Ju 52/3m` **resupply and paratroop
sector-capture sorties** that physically shift the frontline and advance the campaign date.

## Current state

- `src/IronSkies.FlightModel/World/SessionPersistenceModel.cs` (`2,419 L`, baselined) and
  `game/scripts/World/SessionPersistenceHost.cs` already provide CRC-32 delta-journal and SQLite
  world persistence for single-player/M4 sessions, including `AirfieldSessionState` (`FuelStockKg`,
  `MunitionsStockKg`, `ReadinessPercent`, `ActiveSorties`, `CompletedSorties`).
- Dedicated servers in `deploy/server/compose.yaml` mount a writable `/data` volume (`0700`,
  UID `1654`) alongside `read_only: true` rootfs (shipped in `Spec 0125`).
- Transport aircraft `c47` and `ju52-3m` are flyable with full 3D cockpits and crew stations
  (`ADR-0058`, `ADR-0059`), and bridge collapses (`ADR-0023`), rail cuts (`ADR-0032`), and
  strategic facility destruction (`ADR-0037`) already replicate across multiplayer.

## Requirements and constraints

- **Zero growth of baselined `SessionPersistenceModel.cs` (`2,419 L`):** Implement online campaign
  persistence in a new engine-free class `src/IronSkies.FlightModel/Online/OnlineCampaignStore.cs`
  (with SQLite WAL database under `/data/campaign.sqlite` or `--campaign-db <path>`). Keep
  `NetworkServer.cs <= 1,626` via new `game/scripts/Net/NetworkServer.OnlineLogistics.cs`.
- **Two server progression modes using the same operation JSON:**
  - `--campaign-mode rotating` (default from `Spec 0127`): fresh state on each operation rotation.
  - `--campaign-mode dynamic` (enabled by this spec): persists sector ownership, facility/airfield/
    bridge/rail/EWR state, and rare-plane stock across cycles and container restarts, shifting
    frontline sectors and advancing `MissionDate` on cycle completion.
- **No punitive pay-to-fly grind (`ADR-0063` §2):** Core workhorse fighters/attackers remain
  unlimited even when a forward strip is damaged; supply cuts throttle rare/heavy aircraft
  replenishment and close heavily damaged spawn pads until repaired or resupplied.
- **Deterministic & crash-safe:** SQLite runs in WAL mode with periodic atomic checkpoints
  (every `60 s`, on sector capture, and on clean shutdown), never blocking the `30 Hz` simulation
  thread (writes queued to a background writer with bounded snapshot payloads).
- **29-locale parity:** New transport-cargo, paratroop-drop, airfield-repair, and frontline-shift
  UI/radio strings ship across all 29 locales (`tools/check_locales.py`).

## Plan

1. [x] **Rear-to-front supply chain model (`src/IronSkies.FlightModel/Online/OnlineLogisticsModel.cs`):**
       - Model directed supply links defined in operation JSON (rear strategic factories/depots →
         road `ISRD` / rail `ISRN` / maritime `ISML` convoy corridors → forward depots → airfields).
       - Couple world damage directly to throughput:
         * Destroying strategic facility components (`ADR-0037`) proportionally lowers depot output.
         * Dropping bridge spans (`ADR-0023`) or cutting rail tracks (`ADR-0032`) stalls or reroutes
           AI supply trains/convoys on affected links until automated engineer repair timers elapse.
         * Surviving AI supply convoys (`Spec 0128`) deliver fuel/munitions/spare-parts ticks that
           accelerate damaged airfield repair and rare-aircraft pool replenishment.
         * Airfield infrastructure damage (`ADR-0016`) reduces `ReadinessPercent`, throttles rare-
           plane replenishment, and closes damaged spawn pads below configurable readiness thresholds
           (e.g. `< 30%`).
       - Unit-test depot output scaling, bridge/rail cut stalling, convoy delivery credit, airfield
         pad closure/reopening, and `0 B/tick` steady-state stepping.
2. [x] **Transport resupply & paratroop sector-capture sorties (`OnlineTransportModel.cs` + server/client):**
       - Add cargo/paratroop loadouts for `c47` and `ju52-3m` in their `loadouts.json` (e.g.
         `Airfield Supply Crate` and `Paratroop Stick`, mass-accurate in the 6-DOF flight model).
       - **Airfield Resupply:** Landing a cargo-loaded `c47`/`ju52-3m` at a friendly airfield below
         100% readiness or below max rare-plane stock and stopping (`Finish Sortie` or ramp unload)
         immediately restores readiness (+25%), repairs damaged EWR/pad slots, and replenishes
         scarce aircraft pools.
       - **Paratroop Sector Capture:** Dropping paratroopers (using existing ordnance/release trigger
         with parachute drop validation: altitude `180–900 m AGL`, IAS `<= 240 km/h`) inside a
         softened contested frontline sector (`<= 35%` garrison strength) spawns deterministic chute
         drops, shifts capture progress, flips sector control on completion, updates frontline
         polygons (`TypeFrontlineState = 47`), and unlocks captured forward airfields for the
         capturing coalition's Ready Room.
3. [x] **Campaign store (`OnlineCampaignStore.cs` + `NetworkServer.OnlineLogistics.cs`):**
       - Implement schema-versioned atomic snapshot + IEEE CRC-32 WAL persistence (`/data/campaign.db` +
         `.wal`) storing: `campaign_meta` (operation ID, cycle number, `MissionDate`, coalition tickets,
         supply elasticity, weather seed), `sectors` (owner coalition, capture progress, garrison
         strength), `airfields` (readiness, damaged pads, per-aircraft stock), `targets` (facility
         component masks, bridge span masks, rail cuts, EWR radar health), and `logistics_links`
         (repair timers, throughput).
       - Wire background writer queue so DB checkpoints never stall the `30 Hz` server tick.
       - On cycle victory or `3 h` expiry in `--campaign-mode dynamic`: compute frontline sector
         advance/retreat, advance `MissionDate` by `+1 day` (updating `AirfieldCatalog.FilterForDate`
         and historical weather month automatically), checkpoint to disk, and open the next cycle.
4. [x] **Ready Room logistics overlay, `deploy/server/` & 29 locales:**
       - Show airfield readiness bars, supply-line status (intact / bridge-cut / convoy en route),
         damaged-pad status, and transport/paratroop task icons on `OnlineBriefingMapModel` /
         `ReadyRoomPanel` and in-flight Kneeboard (`M`).
       - Wire `IRON_SKIES_CAMPAIGN_MODE` (`rotating` | `dynamic`) and `IRON_SKIES_CAMPAIGN_DB`
         (`/data/campaign.db`) in `deploy/server/{compose.yaml,entrypoint.sh,env.example}` +
         `tests/python/test_server_deploy.py`.
       - Localize all new logistics/transport/capture strings across all 29 locales.
5. [x] **Hermetic campaign & restart persistence E2E test (`tools/net_online_campaign_test.sh`):**
       - Verify bridge/depot damage throttles supply, `c47` resupply restores airfield readiness &
         rare-plane stock, paratroop drop captures a softened sector and flips its airfield to the
         capturing coalition, and restarting the server from `--campaign-db` restores exact sector
         ownership, damage masks, airfield stock, and `MissionDate`.

## Acceptance and verification

- [x] Engine-free logistics, transport, paratroop, and persistence round-trip unit tests pass (`0` warnings).
- [x] `./tools/net_online_campaign_test.sh` passes end-to-end including clean server restart restore.
- [x] Background checkpoints add `<= 0.5 ms` to the main server tick (`0 B/tick` steady state).
- [x] `python3 tools/check_locales.py` and `./tools/run_gates.sh --changed origin/main --jobs 4`
      report `GATE PASSED`.

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Online"
python3 -m unittest tests/python/test_server_deploy.py -v
python3 tools/check_locales.py
./tools/net_online_campaign_test.sh 7864
./tools/run_gates.sh --changed origin/main --jobs 4
```

## Risks and decisions

- **Stalemate or snowball prevention:** In `dynamic` mode, cap maximum frontline shift per `3 h`
  cycle to adjacent contested sectors and grant the outnumbered/retreating side shortened rear
  supply lines (natural historical elasticity) so a campaign spans multiple days rather than
  ending in one off-peak night.
- **Unrecoverable map wipe:** Never allow 100% of a coalition's rear strategic airfields to be
  permanently closed; rear bases retain a minimum baseline readiness floor (`>= 50%`) and
  unlimited workhorse fighters.
- **Zero-NuGet persistence format (`OnlineCampaignStore`):** Rather than adding an external SQLite
  NuGet dependency to the engine-free `IronSkies.FlightModel` core, `OnlineCampaignStore` ships with
  Iron Skies' zero-NuGet pure-.NET-10 schema-versioned atomic snapshot (`ISOC`, temp-file +
  `Flush(flushToDisk: true)` + atomic `File.Move`) + append-only IEEE CRC-32 WAL (`CWAL`) format
  (`/data/campaign.db` + `/data/campaign.db.wal`), meeting every crash-safety, torn-tail truncation,
  coalescing background-checkpoint (`<= 0.5 ms` enqueue, `0 B/tick` idle), and idempotent forward
  schema-migration requirement of this spec without altering any `.csproj` package graph.

## Remaining work

None — shipped.

## Changelog

- 2026-12-26 — **shipped (Phase 3 integration on `feature/0129-logistics-dynamic-front`):** landed engine-free `OnlineLogisticsModel` (`0 B/tick` steady-state), `OnlineTransportModel`, `OnlineCampaignStore` (zero-NuGet pure-.NET-10 schema-versioned atomic snapshot + IEEE CRC-32 WAL under `/data/campaign.db` + `.wal`, coalescing background writer `<= 0.5 ms` enqueue), `OnlineLogisticsNetProtocol` (`TypeLogisticsState = 53`), `StoreKind.Cargo`/`StoreKind.Paratroop` bomb-bay interlock exemption (`c47`/`ju52-3m` `supply-cargo` & `paratroop-stick` loadouts), Normandy `logisticsLinks` & validator coverage, dedicated server `--campaign-mode rotating|dynamic` & `--campaign-db` wiring (`NetworkServer.OnlineLogistics.cs`, `deploy/server/`), client packet `53` / Ready Room / Briefing Map / Kneeboard overlays (`MultiplayerMain.OnlineLogistics.cs`, `KneeboardMapPanel.Online.cs`), and 29-locale parity (`1,154` keys each, `0` missing glyphs). Verified: `4,876/4,876` FlightModel Release unit tests (`61/61` Online, `0 B/tick` AllocationProbe), `52/52` Python deploy/operation/colab tests, `check_docs.py` / `check_locales.py` / `check_file_sizes.py` (`1,493` files) / `check_licenses.py` / `check_online_operations.py` / `retro.py check`, `./tools/net_online_campaign_test.sh 7864` (globe: CLI fail-closed, damage throttle, `AirfieldClosed` pad rejection, C-47 resupply `50.4%` `+4` stock `+1` pad reopened, softened `caen-sector` paratroop capture flipping `caen-carpiquet -> allies`, cycle `2` / `1944-06-21`, clean `SIGTERM` flush, lossless cold restart restore=`EXACT`, client `[online-logistics-client]` packet `53` decode), `./tools/net_online_ai_test.sh 7863`, `./tools/net_online_ops_test.sh 7865`, `./tools/net_traffic_test.sh 7866`, and full 15-check `./tools/run_gates.sh --changed origin/main --jobs 4`.
- 2026-12-26 — initial spec drafted from accepted [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 3).
