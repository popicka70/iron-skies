# 0130 — Six-Theatre Operation Playlist (1940–1945) & OIDC Pilot Logbook

**Status:** done
**Updated:** 2026-12-26
**Area:** multiplayer, mission, world, data, ui, tools, localization, docs

> **Related:** [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 4 decision),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [ADR-0041](../adr/0041-living-weather-and-cloud-light.md),
> [ADR-0062](../adr/0062-oidc-online-authentication.md),
> [Spec 0125](0125-oidc-core-server-and-deploy.md),
> [Spec 0127](0127-online-theatre-operations-and-ready-room.md) (Phase 1),
> [Spec 0128](0128-online-living-ai-tasks-and-gci.md) (Phase 2),
> [Spec 0129](0129-online-logistics-and-dynamic-front.md) (Phase 3).

## Goal

Ship the complete **6-operation curated WW2 playlist (1940–1945)** spanning Western Europe,
North Africa, and the Eastern Front — backed by an automated schema/referential CI validator —
together with an **OIDC-keyed Pilot & Squadron Logbook** and in-game Admin operation-rotation
controls so players build lasting cross-session career records across all theatres.

## Current state

- **Shipped (ADR-0063 Phase 4 complete):** All 6 historically dated WW2 theatre operations
  (`battle-of-britain-1940`, `el-alamein-1942`, `kursk-belgorod-1943`, `normandy-breakout-1944`,
  `ardennes-winter-1944`, `defense-of-the-reich-1945`) and `default-playlist.json` are authored,
  validated in CI (`tools/check_online_operations.py` + `tests/python/test_online_operations.py`),
  and playable on the standard Europe + North Africa world packs without new `.pck` releases.
- Catalog fill shipped across all 6 theatres (`1,036` airfields verified by `check_airfields.py`
  with 6 Kursk–Belgorod Tier-1/2 operational fields in `tools/airfields/regions/ukraine-russia.json`;
  strategic facilities `2008`–`2014` in `strategic_facilities.json`; integrated AAA/EWR sites
  `1013`–`1019` in `aaa_sites.json`).
- Engine-free pure-.NET-10 `OnlinePilotLogbook` (zero NuGet dependencies; schema-versioned atomic
  snapshot `ISLB` + IEEE CRC-32 WAL `LWAL`, coalescing background writer flushed on
  `TreeExiting`/`SIGTERM`/`ProcessExit`), `OperationPlaylist`, additive wire packets
  `TypeLogbookSnapshot = 54` & `TypeLogbookAction = 55` (`OnlineNetProtocol.Logbook.cs`),
  `OidcAdminOp.NextOperation = 9` / `SwitchOperation = 10` (`OidcNetProtocol.cs`), Ready Room
  **Logbook** tab (`ReadyRoomPanel.LogbookTab.cs`, `docs/media/ui/ready-room-logbook.png`),
  Admin **Operation Rotation** controls (`InGameMenu.AdminPanel.cs`), and 29-locale translations
  (`1,209` keys, `0` missing glyphs) are integrated and verified end-to-end.

## Requirements and constraints

- **Historical data integrity (`tools/check_online_operations.py`):** Every operation JSON under
  `game/assets/online_operations/*.json` MUST pass automated validation verifying:
  - Every `airfieldId` exists in `game/assets/airfields/airfields.json` and is active on `MissionDate`
    (respecting `activeFrom`/`activeTo`/`periods[]`), with runway length compatible with its tier.
  - Every `aircraftId` exists in `game/assets/aircraft/<id>/` and every allowed loadout exists in
    that aircraft's `loadouts.json`.
  - Every referenced `facilityId` exists in `strategic_facilities.json` and `aaaSiteId` exists in
    `aaa_sites.json` and is active on `MissionDate`.
  - Every weather preset/situation ID resolves cleanly for the operation's month/climate.
  - Wire `tools/check_online_operations.py` into `tests/python/test_online_operations.py` so
    `tools/run_gates.sh` (`python` gate) catches broken operation data automatically.
- **Privacy & OIDC identity (`ADR-0062`):**
  - Pilot logbooks are keyed strictly by canonical `"{iss}|{sub}"` (never raw email addresses).
  - Leaderboard/logbook packets broadcast only sanitized `callsign`, optional `squadronTag`
    (`1..6` alphanumeric chars), and gameplay stats — never emails or raw `sub` strings to
    non-admin players.
  - On `open` / `password` servers without OIDC, stats stay session-scoped in memory only.
- **File-size & localization caps:** Keep all new C# files `<= 1,200` lines; translate all new
  operation titles/briefings and Logbook/Leaderboard UI keys across all 29 locales
  (`tools/check_locales.py`, `0` missing glyphs).

## Plan

1. [x] **Theatre catalog gap-fill (`airfields.json`, `strategic_facilities.json`, `aaa_sites.json`):**
       - Added 6 historically dated Tier-1/2 Kursk–Belgorod operational airfields
         (`kursk-vostochny`, `oboyan-steppe`, `shchigry-field`, `korocha-steppe`,
         `belgorod-mikoyanovka`, `kharkiv-rogan`) in `tools/airfields/regions/ukraine-russia.json`
         -> `game/assets/airfields/airfields.json` (`1,036` airfields, `check_airfields.py --landmarks --water`
         and `build_airfield_catalog.py --check` PASS with `0` errors).
       - Added historically dated strategic depots/railyards (`2008`–`2014`) and EWR/flak sites
         (`1013`–`1019`) for El Alamein (1942), Kursk/Belgorod (1943), and Ardennes (1944) to
         `strategic_facilities.json` and `aaa_sites.json`, registered in `docs/assets-and-licensing.md`.
2. [x] **Author remaining 5 operations + default playlist (`game/assets/online_operations/`):**
       - `battle-of-britain-1940.json` (`1940-08-15`, `08-postfront-convective-streets`, 10 airfields, 11 targets).
       - `el-alamein-1942.json` (`1942-10-23`, `desert-clear`, 8 airfields, 10 targets).
       - `kursk-belgorod-1943.json` (`1943-07-10`, `07-fair-cumulus-cloud-streets`, 10 airfields, 10 targets).
       - `ardennes-winter-1944.json` (`1944-12-20`, `12-continental-freezing-fog`, 10 airfields, 10 targets).
       - `defense-of-the-reich-1945.json` (`1945-03-15`, `03-continental-spring-high`, 10 airfields, 14 targets).
       - `default-playlist.json` ordering all 6 operations cleanly (`loop: true`).
3. [x] **Automated operation validator (`tools/check_online_operations.py` + `tests/python/test_online_operations.py`):**
       - Validates JSON schema, AO bounds, `MissionDate` airfield/facility/AAA activity, aircraft &
         loadout existence, weather preset validity, supply-link referential integrity, playlist
         ordering, and balanced coalition spawn slots (`19/19` Python unit tests PASS).
4. [x] **OIDC Pilot & Squadron Logbook (`src/IronSkies.FlightModel/Online/OnlinePilotLogbook.cs`, `OperationPlaylist.cs`, `OnlineNetProtocol.Logbook.cs`):**
       - Implemented zero-NuGet pure-.NET-10 `OnlinePilotLogbook` persisting per-pilot career and
         per-operation stats in `<campaign-db>.logbook` (or `--logbook-db`) via schema-versioned
         atomic snapshot (`ISLB`) + IEEE CRC-32 WAL (`LWAL`) keyed strictly by OIDC `"{iss}|{sub}"`
         (matching `Spec 0129` `OnlineCampaignStore` architecture with zero external SQLite NuGet
         dependency): display callsign, optional squadron tag (`1..6` `[A-Z0-9]`), sorties, RTB
         count & rate, flight seconds, air/ground/maritime/strategic kills, supply kg delivered,
         sectors captured, ADR-0038 friendly-fire anti-padding (`-250` score, zero kill inflation),
         and per-aircraft breakdown.
       - Added standalone additive Channel 0 packets `TypeLogbookSnapshot = 54` and
         `TypeLogbookAction = 55` (`OnlineNetProtocol.Logbook.cs`) with strict DoS length caps and
         zero email/raw-`sub` exposure, plus `OidcAdminOp.NextOperation = 9` / `SwitchOperation = 10`
         (`OidcNetProtocol.cs`) and `OnlineLogbookAndPlaylistTests.cs` unit suite.
5. [x] **Ready Room Logbook Tab, Admin Operation Rotation & 29 Locales:**
       - Added **Logbook** tab (`ReadyRoomPanel.LogbookTab.cs`, dynamic rows excluded from
         `_scaledControls`) displaying OIDC Career vs Session-Only badge, `All Operations` /
         `Current Operation` filter, editable OIDC `[TAG]`, 10 career stat cards, Per-Aircraft
         Breakdown, and Theatre Leaderboard; captured & verified `1280×720`
         `docs/media/ui/ready-room-logbook.png`.
       - Extended `InGameMenu.AdminPanel.cs` & `NetworkServer.OnlineLogbook.cs` with Owner/Admin
         **Operation Rotation** (**Next Operation** and **Switch Operation**) for zero-SSH live
         theatre switching without dropping ENet/OIDC sessions.
       - Translated all 6 operation titles/briefings and Logbook/Admin rotation keys across all
         29 locales (`1,209` keys, `0` missing glyphs) and updated `docs/multiplayer.md`,
         `docs/dedicated-server.md`, `docs/ui.md`, `docs/ROADMAP.md`, `docs/specs/README.md`,
         `docs/assets-and-licensing.md`, and `docs/wiki/multiplayer-and-globe.md`.
6. [x] **End-to-end playlist & logbook verification (`tools/net_online_playlist_test.sh`):**
       - Boots server with `--operation-playlist default-playlist.json` + OIDC auth, verifies
         fail-closed invalid playlist and `--operation kursk-belgorod-1943` start override, flies
         & completes a real `spitfire-mk2a` RTB sortie, tests `RAF303` tag update + invalid-tag
         rejection + FF anti-padding (`airKills=0`, `score=-250`), enforces RBAC `AccessDenied`
         vs Owner live theatre rotation (`BoB 1940 -> El Alamein 1942 -> Defense of the Reich 1945`)
         broadcast to 2 live clients, verifies client Packet `54` decode (`[online-logbook-client]`),
         clean `SIGTERM` flush -> Run 2 lossless restart restore, and zero email/raw-`sub` leaks.

## Acceptance and verification

- [x] `python3 tools/check_online_operations.py` passes with 0 errors across all 6 operations and
      `default-playlist.json`.
- [x] `python3 tools/check_airfields.py --landmarks --water` passes after Kursk–Belgorod airfield
      additions (`1,036` airfields, `440` landmarks, `0` errors).
- [x] `./tools/net_online_playlist_test.sh 7865` passes end-to-end (OIDC logbook persistence across
      restart + client Packet `54` decode + admin theatre rotation across operations).
- [x] `python3 tools/check_locales.py` reports 29 locales (`1,209` keys), `0` missing glyphs;
      `./tools/run_gates.sh --changed origin/main --jobs 4` reports `GATE PASSED`.

```bash
python3 tools/check_online_operations.py
python3 tools/check_airfields.py --landmarks --water
python3 -m unittest tests/python/test_online_operations.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Online|FullyQualifiedName~Oidc"
python3 tools/check_locales.py
./tools/net_online_playlist_test.sh 7865
./tools/run_gates.sh --changed origin/main --jobs 4
```

## Risks and decisions

- **Zero-NuGet pure-.NET-10 logbook persistence (`ISLB` + `LWAL`):** Following `Spec 0129`
  `OnlineCampaignStore`, `OnlinePilotLogbook` uses a self-contained schema-versioned atomic
  snapshot (`ISLB`) + IEEE CRC-32 WAL (`LWAL`) file (`--logbook-db` or default
  `<campaign-db>.logbook`, e.g. `/data/campaign.db.logbook`) instead of pulling a native SQLite
  NuGet dependency into the engine-free core. Coalesced background checkpoints keep main-thread
  enqueue sub-millisecond and flush cleanly on `TreeExiting`/`SIGTERM`/`ProcessExit`.
- **Single-field scoreboard baseline advancement:** `NetworkServer.OnlineLogbook.cs` uses
  `AdvanceSyncedScoreboardCounter` to advance only the single recorded kill counter (clamped to
  scoreboard totals) rather than overwriting all scoreboard fields on direct kills or non-FF
  strategic hits, preventing same-tick sibling kills from ever being clobbered.
- **Eastern Front Kursk airfield density:** The 6 Kursk–Belgorod fields follow `ADR-0022` sourcing
  (Wikidata CC0 / OurAirports PD / OSM ODbL coordinates, attributed in `docs/assets-and-licensing.md`)
  and pass `tools/check_airfields.py --landmarks --water` with `0` errors.
- **Heavy-bomber pack compatibility on `--globe`:** All 6 operations run on the standard server
  pack profile (`deploy/server/setup.sh`, Europe + North Africa packs) without requiring new `.pck`
  releases (`ADR-0028`).
- **Leaderboard stat-padding / friendly fire:** Friendly kills and friendly strategic hits never
  increment pilot kills or coalition score (`FriendlyFireKills++`, `-250` score penalty, negative
  totals allowed), consistent with always-on physical friendly fire (`ADR-0038` / `Spec 0071`).

## Remaining work

None — shipped.

## Changelog

- 2026-12-26 — initial spec drafted from accepted [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 4).
- 2026-12-26 — integrated Phase 4 on `feature/0130-playlist-oidc-logbook`: 6-theatre WW2 playlist (`default-playlist.json`), Kursk/desert/Ardennes catalog fill (`1,036` airfields, facilities `2008`–`2014`, AAA/EWR `1013`–`1019`), zero-NuGet pure-.NET-10 `OnlinePilotLogbook` (`ISLB`/`LWAL`, `"{iss}|{sub}"`), `TypeLogbookSnapshot = 54`/`TypeLogbookAction = 55`, `OidcAdminOp` `9`/`10`, Ready Room **Logbook** tab (`1280×720` `ready-room-logbook.png`), Admin **Operation Rotation**, `29` locales (`1,209` keys, `0` missing glyphs), and full static/E2E/merge-gate verification.
