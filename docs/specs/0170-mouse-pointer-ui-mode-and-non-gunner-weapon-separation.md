# 0170 — Mouse-Pointer UI Input Policy & Non-Gunner Weapon Separation

**Status:** done
**Updated:** 2026-12-30
**Area:** input, UI, cameras, combat, multiplayer, docs

## Goal

Enforce [ADR-0071](../adr/0071-mouse-ui-mode-military-navigation-map-and-radio-clarity.md) Pillar 1 so that **left mouse click (`LMB`) never fires weapons outside an active defensive Gunner station**, dedicating the mouse pointer and left-click to clickable in-flight UI across Single-Player and Multiplayer while preserving smooth right-click (`RMB`) camera look/orbit and full ADR-0064 gunner weapon safety.

## Current state

- `CrewStationControlModel.CanFirePilotMouseWeapons` (`src/IronSkies.FlightModel/Control/CrewStationControlModel.cs`) still returns `true` for Pilot when not hovering the crew schematic or bombsight.
- `Main.InputAndMenu.cs` and `MultiplayerMain.InputAndMenu.cs` poll `Input.IsMouseButtonPressed(MouseButton.Left)` to trigger forward pilot guns.
- `MultiplayerMain.InputAndMenu.cs` does not capture/release the mouse on `RMB` press/release in `_UnhandledInput` (unlike `Main.InputAndMenu.cs`), causing inconsistent cursor behavior during right-drag cockpit look online.
- `KneeboardMapPanel` uses `MouseFilterEnum.Ignore` and cannot receive clicks, drags, hovers, or wheel zoom.

## Requirements and constraints

- **Zero pilot LMB weapon fire:** `CrewStationControlModel.CanFirePilotMouseWeapons` must unconditionally return `false`; forward pilot weapons fire exclusively via `FlightAction.Fire`, `FireMachineGuns`, `FireCannons`, `FireRockets`, `Release`, and matching `HotasButton` inputs.
- **Gunner parity preserved:** `CameraMode.Gunner` in `CrewControlMode.WeaponControl` retains captured mouse aiming, `LMB` turret firing (after release latch), `RMB` ADS sight zoom, `MMB` free-look, and `~`/`Ctrl+C` safe `StationSelect` mode.
- **RMB camera look parity (SP & MP):** Holding `RMB` on the 3D view captures the mouse for unbounded look/orbit in both `Main` and `MultiplayerMain` and restores `Input.MouseModeEnum.Visible` on release (or whenever a modal/large map is open).
- **Large map modal safety:** Opening the Large Military Navigation Map forces `MouseModeEnum.Visible`, inhibits gunner capture/aiming/firing, and arms the LMB release latch on close so clicking Close can never fire a turret.
- **Zero-allocation hot path:** All control-state checks remain `0 B/frame`.

## Plan

1. [x] Update `CrewStationControlModel` (`CanFirePilotMouseWeapons => false`, `OnUiOverlayPointerPressed`, `ShouldCaptureMouse` modal-map handling) and xUnit tests in `CrewStationControlModelTests.cs`.
2. [x] Wire Single-Player (`Main.InputAndMenu.cs`, `Main.PlayerGunner.cs`, `Main.CrewStations.cs`) and Multiplayer (`MultiplayerMain.InputAndMenu.cs`, `MultiplayerMain.Crew.cs`, `MultiplayerMain.CrewInput.cs`) for pointer-first UI, SP/MP `RMB` look parity, wheel isolation, and `Esc` closing Large Map before pause/in-game menu.
3. [x] Update `Main.TestCrewStations.cs`, `docs/ui.md`, `docs/wiki/camera-and-hud.md`, and `docs/wiki/owner-preferences.md`.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~CrewStationControlModelTests"`
- Headless `--crew-station-test` passes with pilot LMB fire always `false` and gunner LMB fire active strictly in `WeaponControl` + captured + unlatched.
- Live SP & MP verification: left-clicking anywhere in Pilot cockpit/chase/external views fires 0 rounds; `Space` fires guns; `RMB` drag orbits smoothly and restores visible cursor on release.

## Risks and decisions

- See [ADR-0071](../adr/0071-mouse-ui-mode-military-navigation-map-and-radio-clarity.md) for rejected alternatives (keeping optional LMB pilot fire).

## Remaining work

- None.

## Changelog

- 2026-12-30 — created Spec 0170 under ADR-0071.
- 2026-12-30 — implemented unconditional non-gunner LMB weapon separation, SP/MP RMB camera look parity, modal map cursor & gunner LMB latch safety, unit tests (`CrewStationControlModelTests` 10/10), `--crew-station-test` verification, and docs/wiki updates.
