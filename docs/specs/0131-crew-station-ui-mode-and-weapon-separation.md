# 0131 — Multi-Crew UI Mode Separation, Weapon Safety & Always-Visible Non-Pilot Schematic

**Status:** done
**Updated:** 2026-12-26
**Area:** UI, input, cameras, combat, multiplayer, localization, tests

> **Related:** [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md),
> [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [Spec 0095](0095-non-pilot-crew-stations-core.md),
> [camera and HUD policy](../wiki/camera-and-hud.md),
> [owner preferences](../wiki/owner-preferences.md).

## Goal

Separate crew station selection cleanly from weapon operation across Single-Player and Multiplayer so clicking any crew position never fires weapons, make it immediately obvious at a glance whether the player is operating a weapon or selecting a station, make switching between modes effortless (single key, clickable mode pill, or click-in-view grab), and keep the aircraft crew silhouette always visible in non-pilot stations with hover/click safety.

## Current state

Measured from the 2026-12-26 review of `CrewStationSchematicOverlay.cs`, `GunnerSightOverlay.cs`, `Main.CrewStations.cs`, `Main.PlayerGunner.cs`, `Main.InputAndMenu.cs`, `MultiplayerMain.Crew.cs`, and `MultiplayerMain.InputAndMenu.cs`:

- **Accidental weapon fire on position clicks:** Clicking a station node switches `Input.MouseMode` to `Captured` (Gunner) or switches to `Cockpit` (Pilot) while `LMB` is still physically held for `~70–150 ms`; the next `240 Hz` physics tick polls `Input.IsMouseButtonPressed(MouseButton.Left)` without a release latch and fires a burst. Panel clicks outside the `15 px` dot radius fall through to `_UnhandledInput`; Pilot mode ignores unpinned (auto-flashing) schematic clicks; and Multiplayer's `MpCrewInputHook._Input` preempts `_GuiInput` and never gates pilot/bombardier mouse fire.
- **No weapon-operating vs. safe-selection visual indicator:** `GunnerSightOverlay` displays the same `TRACK`/`SIGHT` badge and `LMB Fire` hint whether mouse capture is active or pinned cursor mode is open, and clicking outside the schematic while pinned still fires blind.
- **Mode switching friction:** Only `Ctrl+C` toggles schematic/cursor mode; there is no single-key toggle, no clickable mode button on the schematic, and no safe click-in-view transition into weapon operation.
- **Schematic disappears in non-pilot views:** `CrewStationSchematicOverlay` hides after `3.5 s` unless pinned via `Ctrl+C`, and draws 2 wing nacelles for single-engine multi-crew aircraft (`ju87d`, `po2`).
- **MP menu-resume cursor bug:** `MultiplayerMain.InputAndMenu.cs` (`OnInGameMenuContinued`) hardcodes `Input.MouseMode = Captured` instead of syncing to the active crew mode.

## Requirements and constraints

- **Zero accidental gunfire:** Clicking any station dot, schematic panel area, mode button, or `StationSelect -> WeaponControl` grab click must emit `0` shots in Pilot, Gunner, Bombardier, and Observer seats across both SP and MP until `LMB` is fully released and freshly pressed in `WeaponControl`.
- **Zero-allocation hot path ([ADR-0007](../adr/0007-csharp-runtime.md)):** `CrewStationControlModel`, `CrewStationSchematicOverlay.SyncFrom`, and `GunnerSightOverlay.SetState` perform `0 B` steady-state per-frame heap allocations.
- **Clean HUD & colorblind accessibility:** Zero 2D crosshairs in hero 3D stations; dual shape + hue + text indicators (`AccessibilityModel` `FocusHighlight` solid dot for `WEAPON LIVE` vs. `Accent` hollow ring for `SAFE · CURSOR`); zero overlap with `BombsightOverlay` dials/bottom bar at `1280×720`.
- **1:1 HOTAS & 29-locale parity:** New `FlightAction.CrewControlMode` (`Key.Quoteleft`, displayed as `~`) mirrors `HotasButton.CrewControlMode` and all new UI strings translate genuinely across all `29` locale bundles (`tools/check_locales.py`).
- **File-size budget (`tools/check_file_sizes.py`):** Every modified/new file stays strictly `<= 1,200` lines.

## Frozen Contracts

1. **Engine-free control state machine (`src/IronSkies.FlightModel/Control/CrewStationControlModel.cs`):**
   - `CrewControlMode { WeaponControl = 0, StationSelect = 1 }`
   - `CrewStationRole { Pilot = 0, Gunner = 1, Bombardier = 2, Observer = 3 }`
   - `CrewControlSnapshot` & query methods: `UpdatePointerButtonState(bool lmbDown)`, `OnSchematicPointerPressed()`, `OnStationEntered(CrewStationRole role, bool fromSchematicClick)`, `ToggleControlMode(CrewStationRole role, bool hasNonPilotStations, bool fullScreenBombsightActive)`, `EnterWeaponControl(bool latchLmbRelease)`, `EnterStationSelect(CrewStationRole role, bool pinSchematic)`, `OnMenuClosed(bool lmbCurrentlyDown)`, `CanFirePilotMouseWeapons(...)`, `CanFireGunnerMouseWeapons(...)`, `CanFireGunnerKeyboardWeapons(...)`, `CanAimGunnerWithMouse(...)`, `CanAdsGunner(...)`, `ShouldCaptureMouse(...)`, `ShouldShowSchematic(...)`.
2. **Input & HOTAS bindings (`FlightInput.cs`, `HotasInput.cs`):**
   - `FlightAction.CrewControlMode` / `HotasButton.CrewControlMode` defaulting to `Key.Quoteleft` (formatted as `~`), preserving `FlightAction.CrewStationSchematic` (`Ctrl+C`) as a compatible alias.
3. **Overlay contracts (`CrewStationSchematicOverlay.cs`, `GunnerSightOverlay.cs`):**
   - `CrewStationSchematicOverlay`: `SyncFrom(...)` accepts `CrewControlMode controlMode`, `bool inGunnerStation`, `bool alwaysVisibleInStation`, `string modeKeyLabel`; emits `PointerInteractionStarted`, `StationClicked(int)`, and `ModeButtonClicked`.
   - `GunnerSightOverlayState`: adds `bool IsWeaponOperating = true`, `string ModeToggleKeyLabel = "~"`.

## Plan

1. [x] **ADR-0064 & Spec 0131 documentation — commit 1:** Author [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md) and Spec `0131`, and index both in `docs/adr/README.md` and `docs/specs/README.md`.
2. [x] **Engine-free `CrewStationControlModel` & xUnit suite — commit 2:** Implement zero-alloc `CrewStationControlModel.cs` under `src/IronSkies.FlightModel/Control/` and exhaustive `CrewStationControlModelTests.cs` (`9/9` passing, `0 B` steady-state allocations).
3. [x] **Input binding, HOTAS parity & 29-locale rollout — commit 3:** Add `FlightAction.CrewControlMode` (`Key.Quoteleft` / `~`) & `HotasButton.CrewControlMode` (`TryGetHotasButton` 1:1 parity) and translate all 15 new `input.action.*` / `crew.hud.*` keys across all `29` locale JSONs (`970` keys each, `0` missing glyphs).
4. [x] **Crew Silhouette & Gunner HUD overlay upgrades — commit 4:** Upgrade `CrewStationSchematicOverlay.cs` (`1,000` lines; always-visible non-pilot mode, clickable mode bar with keycap badge, dual-coded `LIVE`/`SAFE` framing, full panel click absorption, 1/2/3/4-engine silhouettes) and `GunnerSightOverlay.cs` (`1,068` lines; dual-coded `LIVE · TRACK` / `LIVE · SIGHT` vs. `SAFE · SELECT`, `WEAPONS SAFE` action banner, `OBSERVER` badge, accessibility palette support, dynamic mode key hints).
5. [x] **Single-Player & Multiplayer wiring + E2E tests — commit 5:** Wire `CrewStationControlModel` into `Main.CrewStations.cs`, `Main.PlayerGunner.cs`, `Main.InputAndMenu.cs`, `MultiplayerMain.Crew.cs`, `MultiplayerMain.CrewInput.cs` (`_UnhandledInput` parity), and `MultiplayerMain.InputAndMenu.cs` (fixing MP mouse-fire suppression and menu-resume cursor sync), and extend `--crew-station-test` (`18/18` + `ar234-b2` + `mode-ui-separation` PASS, `0` accidental shots).
6. [x] **Visual GPU verification, L2 wiki delta & full gate sweep — commit 6:** Verified live `1280×720` Vulkan captures across `b17g` (`LIVE · TRACK`, `LIVE · SIGHT`, `SAFE · SELECT`, `Bombardier` compartment) and `ju87d` (`SAFE · SELECT` single-engine silhouette); updated `docs/wiki/camera-and-hud.md` and `docs/wiki/owner-preferences.md`; full `./tools/run_gates.sh` verified green.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_locales.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --crew-autopilot-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --crew-station-test
./tools/net_smoke_test.sh 7801
./tools/run_gates.sh
```

Required acceptance criteria:
- **Zero accidental shots:** Automated unit and headless E2E checks prove `0` shots fired when clicking any station dot, panel area, mode button, or click-to-operate transition, even with `LMB` held across multiple `240 Hz` physics ticks after the click.
- **Unmistakable live vs. safe presentation:** Live GPU captures on `b17g` verify crisp, non-overlapping, non-clipped presentation of `LIVE · TRACK`, `LIVE · SIGHT`, `SAFE · CURSOR` (+ `WEAPONS SAFE` banner + bright interactive silhouette), `Bombardier` compartment (always-visible silhouette), and `Pilot` pinned schematic.
- **SP/MP & 29-locale parity:** Both SP and MP route schematic `_GuiInput` before gun input, use identical `CrewStationControlModel` arbitration, and pass `check_locales.py` (`29/29`, `0` missing glyphs).
- **Full 15-check gate green:** `./tools/run_gates.sh` exits `0` (`GATE PASSED`).

## Risks and decisions

- All UX and architectural decisions are locked in [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md).
- **File-size headroom:** `Main.Bombing.cs` (`1,126 / 1,200`) and `MultiplayerMain.Crew.cs` (`1,075 / 1,200`) have limited headroom; keeping all shared state-machine logic in engine-free `CrewStationControlModel.cs` keeps SP/MP wiring deltas small and well below `1,200` lines.

## Remaining work

- None. All 6 steps completed, visually verified on live GPU captures, and gated.

## Changelog

- 2026-12-26 — `feature/0131-crew-station-ui-weapon-separation` — Proposed and accepted [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md) and Spec `0131` following multi-crew UI review.
- 2026-12-26 — `feature/0131-crew-station-ui-weapon-separation` — Implemented `CrewStationControlModel` (`9/9` xUnit tests, `0 B` steady-state alloc), `FlightAction.CrewControlMode` (`~` / `Key.Quoteleft`) + `HotasButton` parity, `29×970` locale strings, upgraded `CrewStationSchematicOverlay` & `GunnerSightOverlay`, wired SP/MP parity (`MultiplayerMain.CrewInput.cs` `_UnhandledInput`), verified `--crew-station-test` (`18/18` + `ar234-b2` + `mode-ui-separation`), `--crew-autopilot-test` (`3/3`), and 5 live `1280×720` Vulkan captures; marked **done**.
