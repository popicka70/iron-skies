# 0132 — Controls Rebinding Reliability, Daylight .303 Tracers, Engine Start/Stop & Ordnance Controls

**Status:** done
**Updated:** 2026-12-26
**Area:** input, combat, propulsion, UI, rendering, localization, net

## Goal

Fix five community-reported usability and combat-feedback gaps from Discussion `#1` (`#20663099`, `#20770047`): reliable keyboard-chord and HOTAS rebinding (including modifier chords and spring-centered throttle/rudder rocker paddles), daylight visibility of `.303` / `7.7 mm` wing-gun tracers on the Hurricane Mk IIb and early RAF fighters, pilot engine start/stop control, dedicated rocket launch and separate MG/cannon fire bindings, and manual canopy open/close toggle.

## Current state

- **Rebinding (`KeyRebindModel.cs`, `FlightInput.cs`, `HotasInput.cs`, `Launcher.ControlsOverlay.cs`):**
  - Previously, pressing `Ctrl`/`Shift`/`Alt` alone completed key capture as a standalone modifier, conflicts rejected bindings silently instead of confirming overwrite, uncustomized `Look*` defaults blocked numpad keys, and joystick rocker paddles exposed as spring-centered axes (e.g. Thrustmaster T-Flight HOTAS X rocker) could not bind to digital button slots like `TrimRudderRight`.
- **Daylight `.303` tracers (`TracerVisualModel.cs`, `tracer_streak.gdshader`, `WeaponSystem.cs`):**
  - `7.7 mm` tracers used `PxMinDay = 0.85 px` and `HdrMult = 1.00`, disappearing under MSAA 4× and AgX sky brightness, while all 12 Hurricane wing guns fired their 5-round belts in lockstep (creating synchronized 180 m gaps with a single clumped dot behind the gunsight reticle).
- **Engine, rockets, gun split, canopy:**
  - Engines started running with no ignition switch (and mixture cut-off left RPM at idle); rockets shared `T` (`Release store`) with bombs; `WeaponSystem.Step` was hardcoded to `WeaponFireMask.All`; canopy sliding existed in `AircraftVisual` (`SetCanopyOverride`) with no pilot toggle key.

## Requirements and constraints

- **Determinism & zero allocation:** `AircraftSimulator.Step`, `EngineModel`, `JetEngineModel`, `RocketEngineModel`, `WeaponSystem`, `StoreSystem`, `KeyRebindModel`, and `AxisDigitalTriggerModel` remain strictly engine-free (`double`, `DeterministicMath`, `0 B/step`).
- **1:1 keyboard/HOTAS parity & 29-locale parity:** every new `FlightAction` has a matching `HotasButton` and translations across all 29 `game/assets/locale/*.json` files passing `tools/check_locales.py`.
- **Multiplayer wire compatibility:** no breaking changes to `NetProtocol` packets; MP mirrors ignition off via `Mixture = 0` / `Throttle = 0` plus local startup/shutdown audio and mirrors dedicated rocket fire on rocket-equipped loadouts.
- **File-size cap (`<= 1,200` lines):** new simulator ignition API lives in `AircraftSimulator.Ignition.cs` so `AircraftSimulator.cs` does not grow above baseline (`1,583` lines).

## Plan

1. [x] Fix keyboard modifier-chord capture, two-step conflict reassignment, `Look*` auto-yield, spring-centered HOTAS axis-half digital button binding, and joypad UI button-release suppression (`KeyRebindModel.cs`, `JoystickButtonBindingModel.cs`, `FlightInput.cs`, `HotasInput.cs`, `Launcher.ControlsOverlay.cs`) — `54e2d09a0`.
2. [x] Raise `.303` / `7.7 mm` daylight tracer visibility floor while preserving strict caliber monotonicity, and stagger multi-gun belt phase by `slotIndex` (`TracerVisualModel.cs`, `tracer_streak.gdshader`, `WeaponSystem.cs`, `MultiplayerMain.Network.cs`) — `54e2d09a0`.
3. [x] Implement pilot engine ignition start/stop (`Ctrl+E`) with piston crank-and-catch / jet spool / rocket cutoff / mixture-cutoff coast to 0 RPM (`IEngineModel`, `EngineModel`, `JetEngineModel`, `RocketEngineModel`, `AircraftSimulator.Ignition.cs`, `AircraftSimulator.PropellerDrag.cs`, `EngineAudio.cs`).
4. [x] Add dedicated `FireRockets` (`Shift+Space`, symmetric pairs + bomb preservation), separate `FireMachineGuns` (`Ctrl+1`) / `FireCannons` (`Ctrl+2`) caliber split (`< 15 mm` vs `>= 15 mm`), manual `CanopyToggle` (`Ctrl+O` with `70 m/s` IAS guard), 29-locale translations (`1,075` keys), and unit tests (`EngineStartStopAndWeaponsTests.cs`).

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` — 0 warnings, 0 errors.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers` — all unit tests green including `KeyRebindModelTests`, `TracerVisualModelTests`, `EngineStartStopAndWeaponsTests` (including 0-byte `AircraftSimulator.Step` allocation check).
- `python3 tools/check_locales.py` — 29 locales, `1,075` keys each, 0 missing glyphs.
- `python3 tools/check_file_sizes.py` — all files within cap/baseline.
- GPU visual verification: Hurricane Mk IIb `--fire-burst` cockpit + chase captures confirming 12 continuous staggered crimson `.303` tracer streams visible in daylight.
- Full `tools/run_gates.sh` green on merged tree before PR merge.

## Risks and decisions

- **Caliber threshold (`15.0 mm`) for MG vs. Cannon:** rifle-caliber (`7.62–7.92 mm`) and heavy machine guns (`12.7–13 mm`) map to `WeaponFireMask.Primary`; `15 mm` (`MG 151/15`) through `40 mm` autocannons (or explicit `WeaponGroup.Secondary`) map to `WeaponFireMask.Secondary`. `Fire` (`Space` / LMB) continues to pass `WeaponFireMask.All` so single-trigger pilots see identical behavior.
- **Symmetric rocket pairs:** `StoreSystem.ReleaseRockets` picks one port (`Y < -0.05`) and one starboard (`Y > 0.05`) rocket station under `ReleaseMode.Pairs` to avoid asymmetric wing roll on rail-grouped loadouts (`8xRP3`, `10xHVAR`).
- **Staggered multi-gun belt phase:** offsetting `(roundIndex + slotIndex) % belt.Rounds.Length` is deterministic and preserves exact round-type totals across sustained bursts while eliminating synchronized 180 m gaps on 8- and 12-gun wings.

## Remaining work

None — ready for gate verification and merge. Follow-on flight-model flap drag and fleet handling differentiation continue in Spec `0133`.

## Changelog

- 2026-12-26 — `54e2d09a0` — Fix modifier/HOTAS axis-half rebinding, conflict confirmation, and daylight staggered `.303` tracers.
- 2026-12-26 — `1684626df` — Add engine start/stop (`Ctrl+E`), dedicated rocket fire (`Shift+Space`), MG/cannon split (`Ctrl+1`/`Ctrl+2`), manual canopy toggle (`Ctrl+O`), 29-locale parity, and unit tests.
- 2026-12-26 — Follow-up visual pass — Verified live cockpit/chase GPU captures across `hurricane-mk2b`, `spitfire-mk9`, `bf109-g6`, and `bf109-k4` (day + night); normalized tracer `px_min` to 1080p angular scale (`max(1.0, VIEWPORT_SIZE.y / 1080.0)`) so 1440p/4K displays keep full readability, added `120–600 m` far-range perspective taper (`1.0 → 0.48`), raised eye-persistence shutter `0.015 → 0.024 s`, deepened linear RGB pyrotechnic saturation (`Red = (1.0, 0.05, 0.01)`) against AgX peach washout, and trimmed smoke alpha so fiery crimson/gold/green/amber darts dominate daylight sky.
- 2026-12-28 — Follow-up rebinding fixes (Discussion `#1` `#20829140`) — Wired `InputEventJoypadMotion` into `_rebindAction` (`KLÁVESNICE` column) and `awaitingDigitalJoy`, allowed binding unmodified `Delete`/`Backspace` on the keyboard (clearing via **Clear binding** button; kept `Del`/`Backspace` clear shortcut for joystick-only slots), relaxed `AxisDigitalTriggerModel` (`BindDeltaThreshold = 0.40`, `BindDeflectionThreshold = 0.55`) with `ResolveFallbackBaseline` and `AxisHalfCaptureLatch` for biased rockers and two-step conflict confirmation, fixed Windows standalone modifier chord preview (`ModifiersIncludingKey`), rejected reserved screenshot keys (`Print`/`F12`) with localized `settings.keys.reserved`, gated gamepad `Start`/`Back` menu navigation on `Input.IsJoyKnown`, and documented all unmappable inputs in `docs/ui.md` and `README.md`.
