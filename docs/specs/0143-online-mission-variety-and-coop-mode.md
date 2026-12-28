# 0143 — Online Mission Variety, Airborne Combat, Long-Range Bombers, AI Bomber Swarms & Co-op / PvP Modes

**Status:** done
**Updated:** 2026-12-28
**Area:** multiplayer, mission, ai, ui, net, localization, deploy, docs

## Goal

Expand Iron Skies Online Theatre Operations ([ADR-0063](../adr/0063-online-server-gameplay-content.md)) beyond combined-arms 3-hour PvP operations by adding four distinct online mission archetypes — **Fast-Paced Air Combat** with multi-altitude airborne spawn options, **Long-Range Strategic Bomber Raids**, **Defense Against Multi-Wave AI Bomber Swarms**, and classic **Theatre Operations** — alongside selectable **Competitive (PvP)** and **Co-op (Players vs AI)** play modes configurable via operation defaults, CLI/Docker environment, and live in-game Server Admin switching.

## Current state

- `game/assets/online_operations/` ships 6 combined-arms Theatre Operations (`battle-of-britain-1940`, `el-alamein-1942`, `kursk-belgorod-1943`, `normandy-breakout-1944`, `ardennes-winter-1944`, `defense-of-the-reich-1945`) in `default-playlist.json` ([Spec 0130](0130-online-playlist-and-oidc-logbook.md)).
- Only a single rear `strategic` airfield per coalition enables `air_gate`; forward and tactical airfields only offer apron/runway ground spawns, and every operation runs exclusively in symmetric PvP mode with 1 concurrent 4-plane AI bomber flight (`OnlineTaskGenerator`) and PvP-tapered AI CAP (`OnlineAiScaler`, tapering from 12 down toward 0 CAP at high human counts).
- There is no Co-op mode locking human players onto one coalition against an AI-only opposing side, no multi-wave AI bomber swarm defense archetype, no fast-paced air-combat operation with multi-altitude airborne ingress gates, and no dedicated long-range East Anglia → Ruhr heavy-bomber operation.

## Requirements and constraints

- **Backward-compatible operation schema (`version: 1`):** New optional JSON fields (`missionProfile`, `defaultPlayMode`, `defaultCoopCoalition`, `aiTuning`) default to `theatre_ops` / `pvp` / `""` / profile defaults so all 6 existing operation files remain 100% valid and behavior-identical.
- **Additive wire compatibility:** Extend `OnlineBriefingPacket` (`TypeMissionBriefing = 46`) with an optional backward-compatible magic trailer (`0xB4 0x01`, omitted when all new fields equal defaults so existing wire bytes stay bit-identical). Add `SortieRejectReason.CoalitionAiOnly = 17` and `OidcAdminOp.SetPlayMode = 11`. Leave `NetProtocol.cs` untouched.
- **Zero-allocation hot paths & bounded server tick:** Steady-state `OnlineMissionDirector.Tick`, `OnlineTaskGenerator.Tick`, `OnlineAiScaler.Tick`, and `NetworkServer` AI combat loops allocate `0 B/tick` and keep tick shedding intact (`SoftThrottleTickMs = 10`, `HardOverloadTickMs = 22`, `SevereOverloadTickMs = 28`) even during 16-bomber swarm waves.
- **Safe airborne Air-Gate envelope:** `OnlineMissionModeHelpers.ResolveSafeAirborneSpeedMs` clamps air-gate spawn airspeed into each aircraft's ISA-density-adjusted safe cruise band (`[1.45 * V_rot * sqrt(rho0/rho), 0.72 * V_ne * sqrt(rho0/rho)]`) so slow bombers, fighters, and jets all spawn trimmed and intact.
- **Authenticity & VFR weather:** Cockpit view remains locked online, zero arcade HUD icons, radar-driven GCI callouts remain coalition-isolated (`foreign=0`), and every new operation passes `tools/check_online_operations.py` + VFR weather flyability checks (`>= 12 km` vis, `>= 600 m` ceiling, `<= 11 m/s` wind).
- **29-locale parity & file-size cap:** All new Ready Room, Admin Panel, rejection, mode, profile, and operation strings are localized across all 29 European locales (`tools/check_locales.py`), and every touched file stays within `<= 1,200` lines (`tools/check_file_sizes.py`).

## Plan

1. [x] Create feature branch `feature/online-mission-variety-and-coop` and author Spec 0143.
2. [x] Implement engine-free `OnlinePlayMode`, `OnlineMissionProfile`, `OperationAiTuning`, `OnlineMissionModeHelpers.ResolveSafeAirborneSpeedMs`, `OperationDefinition` optional fields, `CoalitionPlaneset` Co-op enforcement (`CoalitionAiOnly`, imbalance bypass, Co-op↔PvP cooldown reset), `OnlineMissionDirector` mode switching & air-kill ticket drain, profile/mode-aware `OnlineAiScaler` & `OnlineTaskGenerator` (multi-wave AI bomber swarms, fast air combat tempo, long-range bomber streams), and backward-compatible `OnlineNetProtocol` / `OidcNetProtocol` wire support.
3. [x] Wire dedicated server (`MultiplayerMain.OnlineOpsServer.cs`, `NetworkServer.OnlineOps.cs`, `NetworkServer.OnlineAi*.cs`, `NetworkServer.OnlineLogbook.cs`, `NetworkServer.Oidc.cs`), `--play-mode` / `--coop-side` CLI flags, live Owner/Admin `OidcAdminOp.SetPlayMode` switching, and Docker/VPS deploy scripts (`deploy/server/`).
4. [x] Author 5 new curated operations (`channel-fighter-sweep-1944`, `kursk-air-supremacy-1943`, `big-week-strategic-raids-1944`, `blitz-london-swarm-defense-1940`, `ruhr-bomber-swarm-defense-1945`), update `default-playlist.json` (11 operations, preserving indices `0..5`) plus 4 themed playlists (`fast-combat-playlist.json`, `bomber-ops-playlist.json`, `coop-bomber-defense-playlist.json`, `all-coop-playlist.json`), and extend `tools/check_online_operations.py`.
5. [x] Update Ready Room (`ReadyRoomPanel*.cs`) with Play Mode / Mission Profile badges, AI-only Co-op coalition state, preferred airborne Air-Gate pre-selection & altitude badges, Briefing Map (`OnlineBriefingMapModel.cs`) Air-Gate directional marker, Server Admin live PvP/Co-op mode selector (`InGameMenu.AdminPanel.cs`), and all 29 locale files.
6. [x] Add comprehensive C# unit tests (`OnlineMissionVarietyAndCoopTests.cs`), Python validator & deploy tests, headless Godot E2E suite (`tools/net_online_variety_coop_test.sh`), Ready Room UI captures (`--ready-room-shot`), and run all existing MP E2E suites.
7. [x] Update wiki/docs (`docs/wiki/multiplayer-and-globe.md`, `docs/dedicated-server.md`, `docs/multiplayer.md`), run full `tools/run_gates.sh`, open & merge PR, and rebuild owner checkout.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — all unit tests pass including `OnlineMissionVarietyAndCoopTests`.
- `python3 tools/check_online_operations.py` — validates all 11 operations and 5 playlists with 0 errors.
- `python3 tools/check_locales.py` — 29/29 locales with 100% key/placeholder parity and 0 missing glyphs.
- `python3 -m unittest tests/python/test_online_operations.py tests/python/test_server_deploy.py -v` — all pass.
- `./tools/net_online_variety_coop_test.sh 7880` — verifies CLI fail-closed guards, Co-op AI-only rejection (`CoalitionAiOnly`), multi-wave AI bomber swarms, live Admin `SetPlayMode` PvP ↔ Co-op switching, Fast Air Combat airborne gate spawns, and Long-Range Heavy Bomber `b17g` airborne gate spawns.
- `./tools/net_online_ops_test.sh`, `./tools/net_online_ai_test.sh`, `./tools/net_online_campaign_test.sh`, `./tools/net_online_playlist_test.sh` — all pass with zero regressions.
- Full `tools/run_gates.sh` (`15/15` checks) green on merged `origin/main`.

## Risks and decisions

- **Multi-wave AI bomber swarm CPU budget:** Spawning up to 16–20 6-DOF bombers + escorts uses existing `combat-box` formation slots (`formations.json`, up to 36 slots) and shared `AltitudeGatedGroundSurface` ([Spec 0137](0137-online-multiplayer-smoothness-and-reconciliation.md)); `OnlineAiScaler` retains `SoftThrottleTickMs`/`HardOverloadTickMs` shedding so server tick never exceeds 33.33 ms.
- **Preserving legacy playlist indices:** Appending the 5 new operations at indices `6..10` in `default-playlist.json` gives every server running `default-playlist.json` immediate access to all 11 operations (both in rotation and in the Admin Switch Operation dropdown) while keeping indices `0..5` unchanged for the original 6 historical theatres.

## Remaining work

- None (all acceptance criteria met; future themed operations/playlists can drop directly into `game/assets/online_operations/` or `--operations-dir`).

## Changelog

- 2026-12-28 — Spec 0143 created on `feature/online-mission-variety-and-coop`.
- 2026-12-28 — Implemented all 4 online mission profiles, Co-op vs Competitive play modes, multi-wave AI bomber swarms, ISA-safe airborne Air Gates, 5 new operations (`11` total) + 4 themed playlists (`5` total), Ready Room/Map/Admin UI with 29-locale parity, `CoalitionPlaneset` Co-op↔PvP cooldown reset, unit/Python/5× headless `--globe` MP E2E suites, and 1280×720 Ready Room/Admin visual verification.
