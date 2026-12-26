# 0130 — Six-Theatre Operation Playlist (1940–1945) & OIDC Pilot Logbook

**Status:** proposed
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

- All 47 flyable aircraft spanning 1940–1945 (RAF, USAAF, Luftwaffe, VVS), 49 structure regions
  across Europe and North Africa (`Spec 0025`, `Spec 0051`–`0053`), 96 monthly ERA5 weather
  presets + `WeatherSituations` (`Spec 0117`), and OIDC immutable player identity (`"{iss}|{sub}"`,
  `ADR-0062` / `Spec 0125`) are already shipped.
- Audit of existing catalog coverage across the 6 planned theatres:
  - *Normandy Breakout (1944-06-20)*: 32 airfields, facilities `2001`/`2002`, AAA/radars `1004`/`1005`/`1012` (shipped in `Spec 0127`).
  - *Battle of Britain (1940-08-15)*: 39 airfields (`raf-biggin-hill`, `raf-croydon`, `raf-hornchurch`, `raf-kenley`, `raf-manston`, `abbeville-drucat`, `be-koksijde-air-base`), facility `2006` (`london-battersea-power`), AAA/radars `1001`/`1002`/`1003`.
  - *El Alamein (1942-10-23)*: 7 airfields (`airfield-el-alamein-lg104`, `el-daba`, `fuka`, `eg-gebel-el-basur-air-base`, `eg-inshas-air-base`, `eg-jiyanklis-air-base`); needs Western Desert strategic depots & AAA/radar sites.
  - *Kursk / Belgorod Corridor (1943-07-10)*: only 5 Tier-3 airfields today in `airfields.json`; needs Tier-1/2 VVS & Luftwaffe operational airfields plus Eastern Front strategic depots & AAA/radar sites.
  - *Ardennes Winter Offensive (1944-12-20)*: 17 airfields (`brussels-melsbroek`, `florennes`, `venlo-herongen`, `cologne-butzweilerhof`, `be-beauvechain-air-base`, `de-buchel-air-base`, `de-geilenkirchen-air-base`); needs Ardennes fuel/rail depots & flak sites.
  - *Defense of the Reich — Ruhr & Rhine (1945-03-15)*: 9+ airfields (`cologne-butzweilerhof`, `venlo-herongen`, `volkel`, `nl-deelen-air-base`, `de-gutersloh-air-base`, plus Allied rear bases/air-spawn ingress gates), facilities `2003`/`2004`, AAA/radars `1007`–`1010`.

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

1. [ ] **Theatre catalog gap-fill (`airfields.json`, `strategic_facilities.json`, `aaa_sites.json`):**
       - Add historically dated Tier-1/2 Kursk/Belgorod operational airfields (re-running
         `python3 tools/check_airfields.py` to verify DEM/water/OSM clearance and zero collisions).
       - Add historically dated strategic depots/railyards and EWR/flak sites for El Alamein
         (1942), Kursk/Belgorod (1943), and Ardennes (1944) to `strategic_facilities.json` and
         `aaa_sites.json` (passing existing `check_licenses.py` and facility/AAA unit tests).
2. [ ] **Author remaining 5 operations + default playlist (`game/assets/online_operations/`):**
       - `battle-of-britain-1940.json` (`1940-08-15`, `spitfire-mk2a`/`hurricane-mk2b`/`wellington-bx`
         vs `bf109-f2`/`bf110-g4`/`he111-h16`/`ju88-a4`/`ju87d`, Dover Chain Home vs Calais Freya).
       - `el-alamein-1942.json` (`1942-10-23`, `hurricane-mk2b`/`spitfire-mk9`/`p47b`/`b25j`/`wellington-bx`/`c47`
         vs `bf109-g6`/`ju87d`/`ju88-a4`/`he111-h16`/`ju52-3m`, `desert-clear` / `khamsin-dust` weather).
       - `kursk-belgorod-1943.json` (`1943-07-10`, Soviet `yak1`/`yak9`/`la5fn`/`il2m3`/`pe2`/`p39q`/`po2`/`il4`
         vs Axis `bf109-g6`/`fw190-a8`/`ju87d`/`hs129`/`he111-h16`/`ju88-a4`/`ju52-3m`).
       - `ardennes-winter-1944.json` (`1944-12-20`, Allies `spitfire-mk9`/`tempest-v`/`p51d-25`/`p47d-25`/`typhoon-1b`/`p38j`/`a20g`/`b26b`/`c47`
         vs Axis `bf109-g6`/`bf109-k4`/`fw190-a8`/`fw190-d9`/`me262-a1a`/`ar234-b2`/`ju88-a4`/`ju52-3m`, winter snow/low-ceiling weather).
       - `defense-of-the-reich-1945.json` (`1945-03-15`, Allies `spitfire-mk14`/`tempest-v`/`p51d-25`/`p47d-25`/`mosquito-fb6`/`b17g`/`b24j`/`lancaster-b1`/`halifax-b3`
         with high-altitude heavy-bomber ingress gates vs Axis `me262-a1a`/`me163-b1a`/`ar234-b2`/`bf109-k4`/`fw190-d9`/`bf110-g4`, Ruhr flak/refinery/factory belt).
       - `default-playlist.json` ordering all 6 operations cleanly.
3. [ ] **Automated operation validator (`tools/check_online_operations.py` + `tests/python/test_online_operations.py`):**
       - Validate JSON schema, AO bounds, `MissionDate` airfield/facility/AAA activity, aircraft &
         loadout existence, weather preset validity, supply-link referential integrity, and balanced
         coalition spawn slots across all shipped operations.
4. [ ] **OIDC Pilot & Squadron Logbook (`src/IronSkies.FlightModel/Online/OnlinePilotLogbook.cs`):**
       - Persist per-pilot career and per-operation stats in `/data/campaign.sqlite` keyed by
         OIDC `"{iss}|{sub}"`: display callsign, optional squadron tag (`1..6` chars), sorties,
         RTB count & rate, flight seconds, air/ground/maritime/strategic kills, supply kg delivered,
         sectors captured, and per-aircraft breakdown.
       - Add additive logbook query/summary payload inside `OnlineNetProtocol` (`TypeRosterUpdate`
         extension or `TypeLogbookSnapshot = 53` if > 4 KB) with strict DoS length caps and zero
         email exposure.
       - Add unit tests for OIDC logbook persistence, anonymous-mode session-only isolation,
         squadron tag sanitization, and leaderboard ranking.
5. [ ] **Ready Room Logbook Tab, Admin Operation Rotation & 29 Locales:**
       - Add a **Pilot Logbook & Leaderboard** tab to `ReadyRoomPanel` (career summary, per-aircraft
         table, theatre leaderboard, editable squadron tag).
       - Extend `InGameMenu.AdminPanel` / `OidcAdminOp` with Owner/Admin **Next Operation** and
         **Switch Operation** controls so operators rotate theatres in-game with zero SSH.
       - Translate all 6 operation titles/briefings and Logbook/Admin rotation keys across all
         29 locales (`tools/check_locales.py`), capture 1280×720 UI screenshots, and update
         `docs/multiplayer.md`, `docs/dedicated-server.md`, `docs/ui.md`, `docs/ROADMAP.md`, and
         `docs/wiki/multiplayer-and-globe.md`.
6. [ ] **End-to-end playlist & logbook verification (`tools/net_online_playlist_test.sh`):**
       - Boot server with `--operation-playlist default-playlist.json` + OIDC auth, fly/complete
         sorties, trigger Owner admin operation rotation across theatres, restart server, and
         verify OIDC-keyed logbook persistence and clean theatre switching.

## Acceptance and verification

- [ ] `python3 tools/check_online_operations.py` passes with 0 errors across all 6 operations and
      `default-playlist.json`.
- [ ] `python3 tools/check_airfields.py` passes after any Kursk/Belgorod airfield additions.
- [ ] `./tools/net_online_playlist_test.sh` passes end-to-end (OIDC logbook persistence across
      restart + admin theatre rotation across operations).
- [ ] `python3 tools/check_locales.py` reports 29 locales, 0 missing glyphs;
      `./tools/run_gates.sh --changed origin/main --jobs 4` reports `GATE PASSED`.

```bash
python3 tools/check_online_operations.py
python3 tools/check_airfields.py
python3 -m unittest tests/python/test_online_operations.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Online"
python3 tools/check_locales.py
./tools/net_online_playlist_test.sh 7865
./tools/run_gates.sh --changed origin/main --jobs 4
```

## Risks and decisions

- **Eastern Front Kursk airfield density:** Adding Tier-1/2 Kursk/Belgorod fields must follow
  `ADR-0022` sourcing (open historical coordinates, zero proprietary data, attribution recorded in
  `docs/assets-and-licensing.md`) and pass `tools/check_airfields.py` DEM/water checks.
- **Heavy-bomber pack compatibility on `--globe`:** Every operation in the 6-theatre playlist MUST
  work on the standard server pack profile (`deploy/server/setup.sh`, 23.49 GiB Europe + North
  Africa packs) without requiring new `.pck` releases (`ADR-0028`).
- **Leaderboard stat-padding / friendly fire:** Friendly kills MUST NOT increment pilot kills or
  coalition score (deducting team-kill penalty instead), consistent with always-on physical
  friendly fire (`ADR-0038` / `Spec 0071`).

## Remaining work

Depends on [Spec 0127](0127-online-theatre-operations-and-ready-room.md),
[Spec 0128](0128-online-living-ai-tasks-and-gci.md), and
[Spec 0129](0129-online-logistics-and-dynamic-front.md).

## Changelog

- 2026-12-26 — initial spec drafted from accepted [ADR-0063](../adr/0063-online-server-gameplay-content.md) (Phase 4).
