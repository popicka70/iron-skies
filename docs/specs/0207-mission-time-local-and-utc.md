# 0207 — Mission Time: Local Time and UTC

**Status:** done
**Updated:** 2027-01-02
**Area:** flight-model, ui, localization

## Goal

Let Single Player pilots choose mission time in either **Local** time (solar timezone offset for the selected spawn location) or **UTC**, while ensuring **Dawn, Morning, Midday, Dusk, and Night** presets always represent real solar times at the spawn latitude, longitude, and mission month rather than Western European UTC hours.

## Current state

- `TimeOfDayModel` (`src/IronSkies.FlightModel/Control/TimeOfDayModel.cs`) previously stored presets as fixed UTC hours (`midday=12.0`, `dawn=5.5`, `morning=9.0`, `dusk=19.5`, `night=23.5`).
- `Launcher.SinglePlayerUi.cs` carried a Solomons-only `-11.0h` offset hack that did not handle Singapore (`UTC+7`), Manila (`UTC+8`), Guam/Rabaul (`UTC+10`), Pearl Harbor/Midway (`UTC-10/-12`), or any other globe location.
- `Main.WorldBuild.cs` already evaluates solar position using `CelestialEphemeris.Evaluate(utcHours, lat, lon, dayOfYear)`.

## Requirements and constraints

- Pure `double` + `DeterministicMath` in `src/IronSkies.FlightModel` (no `System.Math`, no `float`, zero allocations).
- Backwards-compatible CLI `--time-of-day` (remains UTC hours) and existing `time_of_day_hours` setting in `settings.cfg`.
- 29-locale parity for all new UI keys (`single.time_mode.local`, `single.time_mode.utc`, `single.time_preset_name.*`), keeping existing `single.time_preset.*` keys intact.

## Plan

1. [x] Extend `TimeOfDayModel` with `TimeReferenceMode`, longitude-based `LocalTimeOffsetHours`, `FormatDualTime`, and `CelestialEphemeris`-backed `ComputeSolarSchedule` / `ResolvePreset*` / `FindLocalPresetIndex`.
2. [x] Persist `time_reference` and `time_preset` in `GameSettings`.
3. [x] Add Local/UTC toggle, dynamic local solar preset dropdown labels, `0.25h` SpinBox conversion, and live dual readout in `Launcher.SinglePlayerWeatherUi.cs` / `Launcher.SinglePlayerCatalog.cs`, removing the Solomons-only `-11.0h` hack.
4. [x] Add localized `single.time_mode.*` and `single.time_preset_name.*` keys across all 29 locale JSON files.
5. [x] Add unit tests in `tests/IronSkies.FlightModel.Tests/TimeAndGlobalWeatherMapTests.cs`.
6. [x] Verify with `tools/run_gates.sh` and live Launcher screenshots (Normandy, Singapore, Midway).

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` passes including `TimeAndGlobalWeatherMapTests`.
- `tools/run_gates.sh` reports `GATE PASSED`.
- Launcher Weather Setup screenshots confirm Local/UTC toggle, dynamic Dawn/Dusk local hours, and dual readout (`HH:MM Local (UTC±X) · HH:MM UTC`) across Europe and Pacific spawns.

## Risks and decisions

- Whole-hour solar timezone offset (`round(lon / 15°)` clamped to `[-12, +12]`) avoids any external tzdb dependency and remains deterministic worldwide.
- Polar day/night falls back cleanly to standard local solar hours (`5.5 / 9.0 / 12.0 / 19.5 / 23.5`).

## Remaining work

- Complete verification & PR merge.

## Changelog

- 2027-01-02 — initial implementation on `feature/0207-local-time-and-global-weather-map`.
