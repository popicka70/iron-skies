# 0018 — Pause menus and Back navigation

**Status:** done
**Updated:** 2026-12-10
**Area:** UI, input, multiplayer

## Goal

Add a deterministic single-player pause menu, a non-pausing multiplayer in-game menu,
and consistent Back/Escape navigation for every UI screen that has a previous screen.

## Current state

The launcher builds its screens programmatically in `game/scripts/Launcher.cs`.
Settings, missions, single-player, key bindings and HOTAS already use modal overlays,
but their Close buttons do not consistently return to the screen that opened them and
Escape is not handled globally. The gallery has a Back button and Escape handling.
`Main.cs` and `MultiplayerMain.cs` have no in-game menu. Single-player advances a fixed
240 Hz accumulator; multiplayer independently advances prediction and continues sending
controls to the server.

## Requirements and constraints

- Single-player pause uses `SceneTree.Paused`; only the menu subtree processes while
  paused. The fixed-step accumulator is preserved and neither simulation nor recorded
  replay frames advance.
- Restart and every return-to-menu action must unpause before changing scenes.
- Multiplayer never pauses. It holds the last sampled complete `Controls` frame while
  the menu is open, because neutralising the stick can cause an avoidable crash.
- The menu style matches the launcher panel, typography and colours.
- Every non-root screen has a visible Back action and Escape returns to its previous
  screen. Confirmation dialogs use No/Escape to return to their parent menu.
- Do not modify flight-model, aircraft data, terrain/water/structure streaming or shaders.

## Plan

1. [x] Specify the work and the verification gates.
2. [x] Add testable fixed-step pause and UI back-navigation state.
3. [x] Add the single-player pause menu, restart and preselected launcher return.
4. [x] Add the multiplayer menu, held controls and clean disconnect.
5. [x] Complete the launcher/gallery Back audit and document `docs/ui.md`.
6. [x] Capture all screens at 1280×720 and run the required gates.

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj`
- `dotnet test`
- `python3 -m unittest discover -s tests/python`
- `python3 tools/check_licenses.py`
- Single-player pause test: no fixed-step ticks during pause and replay state hash is
  identical after an inserted pause.
- Launcher navigation tests cover each screen's Back target.
- `godot --headless --path game scenes/Main.tscn -- --takeoff-test` reports 612 m and
  hash `CA807B7A96EA1777`.
- Mission, formation, strike and gunner gates keep their existing verdicts.
- `tools/net_smoke_test.sh <port>` passes with a client menu open/close interval when
  practical.
- Headless test flags route through the launcher, and every test mode takes a fixed
  simulation step within 30 process frames.
- Each screen/menu has a reviewed 1280×720 PNG under `docs/media/ui/`, captured with an
  isolated `user://` path and without changing the owner's settings.

## Risks and decisions

- Scene-tree pause is preferable to a second simulation pause flag: it freezes AI,
  projectiles, timers, stream processing and audio on the same boundary. The menu uses
  `ProcessMode.Always`; the root gameplay node remains pausable.
- Multiplayer holds all controls at the last sampled value. Resetting them to neutral
  would change aerodynamic state while the player is navigating, potentially crashing
  the aircraft while the connection continues.
- Confirmation is required for Restart, Main menu and Exit. Multiplayer Leave server
  receives the same confirmation because it abandons the live flight.

## Remaining work

None.

## Changelog

- 2026-12-04 — uncommitted — define pause menus, back-navigation audit and proof gates.
- 2026-12-04 — 021496d — define pause menus, back-navigation audit and proof gates.
- 2026-12-04 — 7f1fb03 — add pause-aware fixed-step and launcher navigation state.
- 2026-12-04 — 7be86ad — add the deterministic single-player pause menu.
- 2026-12-04 — 1ead8d0 — add the non-pausing multiplayer menu and held controls.
- 2026-12-04 — 080f354 — make launcher Back and Escape follow the actual screen history.
- 2026-12-04 — 89be001 — route all headless modes through Main and preserve
  cumulative fixed-step progress for forced single-step test frames.
- 2026-12-04 — uncommitted — add menu capture hooks, fit Settings Back at 720 px and
  commit the reviewed UI evidence.
- 2026-12-10 — **done**: status updated to `done` (`Remaining work: None`, all 6 plan steps verified).
