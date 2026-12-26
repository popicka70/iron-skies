# 0123 — Launcher Single Player / Online split, always-available Language bar & Online ADRs

**Status:** done
**Updated:** 2026-12-26
**Area:** UI, multiplayer, localization, docs

## Goal

Refactor the game dialogs to clearly separate Single Player and Online play, move UI language
selection into an always-available control separate from Settings, remove in-session Host & Play
server hosting in favour of dedicated online servers, and propose architectural decisions for
OIDC online authentication ([ADR-0062](../adr/0062-oidc-online-authentication.md)) and online
server gameplay content ([ADR-0063](../adr/0063-online-server-gameplay-content.md)).

## Current state

Before this spec:
- `Launcher.cs` placed Single Player buttons, Host & Play, Host Weather, LAN/Internet server
  browser, direct-connect fields, Join Server, Settings, and Quit all on one crowded root screen.
- UI language selection was nested near the bottom of Settings in both `Launcher.SettingsUi.cs`
  and `InGameMenu.cs`.
- `ServerProcessManager.cs` spawned a local `--hosted` server subprocess from user sessions.
- [ADR-0061](../adr/0061-server-access-with-invites-and-player-keys.md) (local keypairs +
  invite links) was on hold as overly complex, and no ADR specified online server gameplay
  content (missions, planesets, airfields, spawnpoints, targets, weather, and living AI).

## Requirements and constraints

- Main menu clearly separates **Single Player** (Single Player, Missions, Duel) from
  **Online** (dedicated Online dialog), plus Aircraft Gallery, Settings, and Quit.
- Dedicated **Online** dialog (`LauncherScreen.Online`, `Launcher.OnlineUi.cs`) houses Aircraft
  and Loadout selection (synced with `GameSettings`), server browser (LAN + Internet registry),
  direct connect (remembering last server address/port), password, status, Back, Settings, and
  Join Server.
- Leaving an online server or failing authentication returns directly to the Online dialog
  (`LaunchConfig.OpenOnlineSetup`).
- Always-available top-right **Language** selector bar floats cleanly above every Launcher
  screen and In-Game Menu screen, separate from Settings (Radio/ATC language stays in Settings).
- Remove Host & Play (`ServerProcessManager.cs`, `--host`, `--hosted`, Host Weather) while
  keeping dedicated `--server` hosting and `--join` CLI dispatch intact (`tools/net_join_test.sh`).
- Full 29-locale parity (`tools/check_locales.py`) and zero missing glyphs in `NotoSans-Regular.ttf`.
- Zero layout overlaps at `1280×720` verified by isolated `XDG_DATA_HOME` screenshots.

## Plan

1. [x] Refactor `LauncherNavigation`, `LaunchConfig`, `GameSettings`, `Launcher*`, `InGameMenu`,
   `MultiplayerMain*`, and `NetworkServer` (separate Online dialog, always-visible Language bar,
   remove Host & Play / `ServerProcessManager`).
2. [x] Update all 29 locale JSON bundles and unit tests (`LauncherNavigationTests`,
   `LocalizationModelTests`).
3. [x] Propose [ADR-0062](../adr/0062-oidc-online-authentication.md) (OIDC authentication,
   superseding ADR-0061) and [ADR-0063](../adr/0063-online-server-gameplay-content.md) (online
   server gameplay content).
4. [x] Update `docs/ui.md`, `docs/dedicated-server.md`, `docs/multiplayer.md`, `docs/ROADMAP.md`,
   and L2 wiki pages (`owner-preferences.md`, `multiplayer-and-globe.md`).
5. [x] Verify build, unit tests, locale/doc/size/license checks, `--lang-selftest`,
   `--single-settings-selftest`, `tools/net_join_test.sh`, 1280×720 UI screenshots, and
   `tools/run_gates.sh --changed origin/main`.

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj` (0 errors, 0 warnings)
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`
- `python3 tools/check_locales.py` (29 locales, 0 missing glyphs)
- `python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py`
- `./tools/net_join_test.sh 7841`
- Isolated `--lang-selftest`, `--single-settings-selftest`, `--single-settings-verify`
- Visual inspection of 1280×720 captures (`MainMenu`, `Online`, `SinglePlayer`, `Settings`)
- `tools/run_gates.sh --changed origin/main` reports `GATE PASSED`

## Risks and decisions

- **Radio/ATC language stays in Settings** because it is an optional historical audio preference
  defaulting to `"Follow UI language"` ([ADR-0029](../adr/0029-multilingual-localization-and-radio-comms.md)),
  whereas UI Language belongs in the always-available top-right bar so players can switch the
  interface language immediately from any dialog.
- **ADR-0062 and ADR-0063 are Proposed** awaiting owner approval before implementation specs are
  started.

## Remaining work

- Implement [ADR-0062](../adr/0062-oidc-online-authentication.md) (OIDC login + server JWKS
  verification) once approved by owner.
- Implement [ADR-0063](../adr/0063-online-server-gameplay-content.md) Phase 1 (Theatre
  Operations + in-server Ready Room & Briefing Map) once approved by owner.

## Changelog

- 2026-12-26 — initial — split Single Player and Online dialogs, added always-available Language
  bar, removed Host & Play, updated 29 locales, and authored ADR-0062 & ADR-0063.
