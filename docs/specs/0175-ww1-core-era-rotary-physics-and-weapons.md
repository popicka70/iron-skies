# 0175 — WW1 era foundation, rotary engine physics, blip switch, brakeless gear & WW1 armament

**Status:** active
**Updated:** 2026-12-31
**Area:** flight-model, propulsion, combat, input, audio, ui, localization, docs

## Goal

Lay the clean, backward-compatible engine, physics, control, audio, armament, and era-isolation foundation for World War I aircraft in Iron Skies ([ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)) so WW1 fighters fly with authentic rotary gyroscopic mechanics, blip-switch ignition control, brakeless tail-skid ground handling, period machine-gun belts, and WW1 opponent pairing while keeping all 47 WW2 aircraft and 48 existing takeoff goldens 100% bit-identical.

## Current state

- `AircraftSimulator.cs` already solves exact rigid-body Euler gyroscopic precession ($I\dot{\omega} = M - \omega \times (I\omega + L_{\text{prop}})$), but `EngineModel` has no `isRotary` / momentary `BlipSwitch` cut-and-catch path, no total-loss castor-oil consumption, and `EngineSoundData` has no `"rotary9"` layout.
- `AirframeContactModel`, `TakeoffPilot`, `AirTrafficPilot`, and `AircraftSimulator.GroundContact` classify main vs. auxiliary gear via `GearLeg.Braked`, preventing brakeless main wheels (`braked: false`) with wooden tail skids.
- `AircraftFactionResolver` lacks `AircraftEra` (`Ww2`/`Ww1`) and `AircraftNationality.France`; `Main.WorldBuild.EnemyAircraftFor` defaults unknown fighters to `bf109-g6`; `ammunition.json` has no 1916–1918 `lMG 08/15`, `Vickers Mk I`, or `Lewis` belts.

## Requirements and constraints

- **Determinism & zero allocation:** All core changes in `src/IronSkies.FlightModel` must use `double` + `DeterministicMath`, zero allocations in `AircraftSimulator.Step`, and keep all 48 existing WW2 takeoff goldens bit-identical.
- **29-locale parity:** New `FlightAction.BlipSwitch` and era labels must be added across all 29 locale files (`tools/check_locales.py` clean).
- **HOTAS parity:** `FlightAction.BlipSwitch` must map 1-to-1 to `HotasButton.BlipSwitch` across SP and MP.
- **File size & docs gates:** Pass `tools/check_file_sizes.py`, `tools/check_docs.py`, `tools/check_licenses.py`, `dotnet test`, and `tools/run_gates.sh`.

## Plan

1. [x] Complete primary historical & engineering research archive ([`docs/research/ww1-aircraft-and-rotary-physics.md`](../research/ww1-aircraft-and-rotary-physics.md)), forensic 3D provenance log (`art/reference-models/README.md`), [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md), Specs 0175–0177, and `docs/ROADMAP.md` WW1 roadmap.
2. [ ] Implement engine-free WW1 core in `src/IronSkies.FlightModel`:
   - `AircraftEra` (`Ww2`, `Ww1`), `AircraftDefinition.Era`, `AircraftNationality.France`, and WW1 nationality/era mapping in `AircraftFactionResolver`.
   - `GearLegRole` (`Auto`, `Main`, `Tail`, `Nose`) + `GearLeg.IsMainLeg` wired across `AircraftLoader`, `AirframeContactModel`, `TakeoffPilot`, `AirTrafficPilot`, and `AircraftSimulator.GroundContact` while keeping wheel braking gated on `leg.Braked`.
   - `EngineDefinition.IsRotary`, `Controls.BlipSwitch`, instant windmilling blip-switch cut/refire & total-loss castor-oil burn in `EngineModel`, and `AircraftSimulator` rotary/blip wiring.
3. [ ] Add WW1 cartridges and belts (`imperial-792-lmg0815`, `entente-303-vickers-ww1`, `entente-303-lewis-ww1`) to `game/assets/weapons/ammunition.json` and support `"rotary9"` layout in `EngineSoundData.cs`, `EngineSynth.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, and `tools/check_damage_data.py`.
4. [ ] Wire `FlightAction.BlipSwitch` (`Shift+E`) & `HotasButton.BlipSwitch` in `FlightInput.cs`, `HotasInput.cs`, `Main.InputAndMenu.cs`, `MultiplayerMain.InputAndMenu.cs`, `AircraftCatalog.cs` era parsing, `Main.WorldBuild.cs` WW1 enemy pairings, and 29-locale parity (`game/assets/locale/*.json`).
5. [ ] Add comprehensive C# unit tests (`Ww1RotaryAndGroundTests.cs`, faction/era/ammo/audio tests), run full `tools/run_gates.sh`, open PR, and merge when green.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (all existing + new WW1 rotary/blip/gyro/brakeless-gear/era/ammo tests pass, `0 B` step allocation verified).
- `python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_locales.py && python3 tools/check_damage_data.py && python3 tools/check_file_sizes.py`.
- Full `tools/run_gates.sh` (`GATE PASSED`, 48/48 existing takeoff goldens unchanged).

## Risks and decisions

- Linked decision: [ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md).
- Keep `GearLegRole.Auto` as the default so zero existing WW2 `aircraft.json` files need migration and takeoff hashes stay bit-identical.

## Remaining work

- Execute Plan steps 2–5 on `feature/0175-ww1-era-rotary-physics-and-core`, then proceed to [Spec 0176](0176-ww1-central-powers-fokker-dr1-and-albatros-dva.md) and [Spec 0177](0177-ww1-entente-nieuport17-sopwith-triplane-and-camel.md).

## Changelog

- 2026-12-31 — Initial spec created alongside ADR-0072 and WW1 research archive.
