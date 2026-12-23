# 0090 — Mouse Control for Bombing Sights & Machine Gunners

**Status:** done
**Updated:** 2026-12-23
**Area:** combat, cameras, input, UI, audio, localization

> **Related:** [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0011](0011-aircraft-roster.md),
> [Spec 0060](0060-multilingual-european-localization-and-atc-comms.md).

## Goal

Give players direct, tactile mouse control over both WW2 bombing sights and aircraft defensive
machine-gun stations: every bombsight dial, switch, and optical aperture is clickable and
mouse-controllable, and defensive machine gunners can be aimed and triggered directly with the
mouse while remaining deterministic and zero-allocation.

## Current State

- **Engine-free core (`src/IronSkies.FlightModel/Combat/`):**
  - `GunnerSystem.Manual.cs` (`partial class GunnerSystem`) adds deterministic, zero-alloc manual
    control per mount (`TakeManualControl`, `ReleaseManualControl`, `SetManualAim`,
    `ApplyManualAimDelta`, uniform center+half-span arc clamping across normal, full-360°, and
    rear-wrapping arcs such as `[100, 260]`, arc-safe slewing that never crosses forbidden fuselage
    zones, zero AI bias/wobble under player aim, own-airframe interrupter cutout flagging, and
    seamless AI takeover on unmanned mounts).
  - `BombsightUiModel.cs` (`BombsightUiHitTable`) provides zero-alloc clickable button/stepper
    and optical aperture hit-testing shared by the overlay and unit tests.
- **Clickable & mouse-controlled bombsight (`game/scripts/BombsightOverlay*.cs`, `Main.Bombing.cs`, `BombardierCameraRig.cs`):**
  - All 7 sights (`NordenM9`, `RafMk14`, `RafSabs`, `Lotfe7`, `Lotfe7K`, `Stuvi5B`, `GoerzGv219`,
    `ReflectorDive`) expose clickable dials/lamps (left/right click steppers, wheel scroll, right-click
    reset, hover glow) plus a compact bottom bombardier switch bar (`BAY`, `MODE`, `GRP`, `FUZE`,
    `STICK -/+`, `AP`, `AUTO`, `DROP`, `RESET`, `EXIT`).
  - Optical aperture supports short LMB click to raycast-designate a ground target (`TGT LOCK`
    inside the 2D sight, enabling interactive auto-release and PDI steering), LMB drag to slew
    course/rate/autopilot, RMB drag to pan stabilized optics, and mouse wheel to adjust eyepiece FOV.
  - Clicking bombsight controls suppresses accidental pilot forward-gun fire.
- **Mouse-controlled machine gunners (`game/scripts/Main.PlayerGunner.cs`, `GunnerCameraRig.cs`, `GunnerSightOverlay.cs`, `GunnerVisual.cs`, `EngineAudio.cs`):**
  - `FlightAction.GunnerStation` (`F7`) and `FlightAction.GunnerNextMount` (`Shift+F7`) with 1:1
    `HotasButton` parity, plus mouse wheel and digit keys `1`–`9` to switch turrets.
  - Mouse movement aims smoothly (captured cursor, FOV-scaled sensitivity), LMB pulls the trigger
    (suppressing pilot forward guns), and RMB zooms the sight (`68° <-> 34°`).
  - `GunnerSightOverlay` renders a zero-alloc WW2 deflection ring crosshair, live slewing physical
    bore pip, traverse/elevation arc bars, airframe interrupter cutout badge, and station/ammo HUD.
  - Fixed `GunnerVisual.cs` muzzle-flash `-pivot.X` body-to-local sign and added player turret
    shot audio in `EngineAudio.cs`.
- **29-locale parity:** 13 new keys mirrored across all 29 locale JSON bundles (`check_locales.py`).

## Requirements and Constraints

- Zero allocations and `DeterministicMath` only in `GunnerSystem.Manual.cs` and `BombsightUiModel.cs`.
- All modified and added C# files remain `<= 1,200` lines (`tools/check_file_sizes.py`).
- No floating 3D arcade CCIP markers; bombsight target lock stays strictly inside the 2D optical view.
- Existing AI gunner tests, bombing tests, takeoff goldens, and multiplayer net smoke tests remain green.

## Plan

1. [x] Engine-free `GunnerSystem.Manual.cs`, `BombsightUiModel.cs`, and xUnit tests (`GunnerManualControlTests`, `BombsightUiModelTests`).
2. [x] Clickable & mouse-controlled `BombsightOverlay` (`BombsightOverlay.Interaction.cs`, `.Reticles.cs`, `Main.Bombing.cs`, `BombardierCameraRig.cs`).
3. [x] Mouse-controlled machine gunner station (`CameraMode.Gunner`, `GunnerCameraRig.cs`, `GunnerSightOverlay.cs`, `Main.PlayerGunner.cs`, `FlightInput.cs`, `HotasInput.cs`, `GunnerVisual.cs`, `EngineAudio.cs`).
4. [x] 29-locale updates, L2 wiki delta (`docs/wiki/camera-and-hud.md`), and verification gates.

## Acceptance and Verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_locales.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
./tools/run_gates.sh --changed main
```

## Risks and Decisions

- Kept manual gunner control inside `Main` (single-player) without altering `NetProtocol.cs` or
  `NetworkServer.cs` (both grandfathered near size caps); server-authoritative multiplayer manual
  turret control remains tracked with shared-crew MP seat UI from Spec 0061.

## Remaining Work

- None for single-player mouse bombsight and machine gunner control; multiplayer manual turret
  network protocol remains a future multiplayer crew-station task.

## Changelog

- 2026-12-23 — `feature/0090-mouse-bombsight-and-gunners` — Added engine-free manual gunner control, clickable/mouse-controlled bombsight UI, mouse-aimed/triggered machine gunner stations with sight overlay and audio, 29-locale translations, and unit tests.
