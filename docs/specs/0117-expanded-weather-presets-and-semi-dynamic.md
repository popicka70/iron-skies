# Spec 0117 — Expanded Monthly Weather Presets & Semi-Dynamic Preset Generation

- **Status:** done
- **Area:** weather, flight-model, net, UI, settings, tools, localization, tests
- **Date:** 2026-12-25

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md),
> [Spec 0024](0024-regional-variable-weather.md),
> [Spec 0058](0058-realistic-clouds-and-synoptic-weather-maps.md),
> [Spec 0082](0082-weather-data-and-shared-cloud-field.md),
> [Spec 0085](0085-weather-situations-and-evolution.md),
> [Spec 0116](0116-single-player-mission-settings.md),
> [Weather Presets Guide](../weather-presets.md).

## Goal

1. **Expand the "Fixed weather" monthly continental presets from 3 to 8 per month (36 → 96 monthly maps)**, preserving all 36 existing preset IDs verbatim while adding 5 meteorologically distinct, ERA5-grounded schema-v3 continental patterns per month (convective cloud streets & showers, marine/valley fog & low stratus, Eastern Front / Baltic / Carpathian regimes, Mediterranean / Iberian / North African regimes, and high-altitude jet / mountain-wave / multi-deck frontal systems) with explicit 18-type cloud catalogue entries and sub-synoptic local cells.
2. **Add semi-dynamic weather generation based on any selected predefined preset** (continental regional maps, curated maps, uniform presets, or external drop-in JSONs):
   - **Coherent seeded variation** (`preset:<id>:seed=<n>[:constant]`) that preserves the meteorological character and identity of the chosen preset while varying synoptic centre positions, pressure/wind intensity, wind direction, temperatures/freezing levels, visibility, cloud decks, precipitation/storm cores, and procedural sub-synoptic mesoscale cells.
   - **Continuous dynamic evolution over flight time** (`RegionalWeatherDynamics` for regional continental maps + multi-key `WeatherTimeline` for uniform presets): realistic steering-flow synoptic advection, smooth cyclogenesis/intensity breathing, wind veer, and solar diurnal heating / morning fog burn-off / afternoon convective growth — synchronized bit-for-bit across `RegionalWeatherMap`, `CloudFieldModel`, `WeatherMapPreview`, `WeatherLayerDiagram`, `WeatherOutlook`, ATC radio (`WeatherWatch`), and multiplayer (`WeatherNetProtocol` v9).
   - **Seamless Launcher & Host & Play controls:** enable `Semi-dynamic`, `Other weather` (reroll seed), `Weather changes` (evolving vs constant), and `+0h / +2h / +4h` forecast map preview for predefined presets, persisted cleanly in `user://settings.cfg` and localized across all 29 European languages.

## Requirements & Constraints

- **100% backward compatibility:** all 36 existing monthly preset slugs, 7 curated continental presets, 4 uniform presets (`calm`, `breezy`, `gusty`, `stormy`), plain `--weather <name>` CLI flags, replays, and take-off goldens remain untouched and bit-identical when `RegionalWeatherDynamics.IsActive == false`.
- **Determinism & zero hot-path allocations:** `RegionalWeatherDynamics`, `RegionalWeatherMap.SampleAt`, and `CloudFieldModel` remain strictly `double` + `DeterministicMath` with 0 B/call allocation.
- **Authoritative multiplayer & replay parity:** raise `WeatherNetProtocol.Version` (`8 → 9`), preserve backward decoding of versions `1..8`, fit every preset + semi-dynamic realization well within `WeatherNetProtocol.MaxMessageBytes` (`24 KiB`), and keep all preset slugs `<= 32` characters for `ServerRegistryModel`.
- **File size discipline:** split `tools/build_monthly_weather_presets.py` into modular files under `tools/weather_presets/` (`<= 1,200` lines/file) and verify `tools/check_file_sizes.py`.
- **29-language localization parity:** translate all new UI strings across all 29 European locales (`tools/check_locales.py`, 0 missing glyphs).

## Plan

1. [x] Refactor monthly preset builder into `tools/weather_presets/` (`<= 1,200` lines/file), preserve all 36 existing presets, and add 60 new ERA5-grounded schema-v3 presets (5 new per month → 8/month = 96 total).
2. [x] Implement `RegionalWeatherDynamics`, `PresetWeatherCode`, and `PresetWeatherGenerator` in `IronSkies.FlightModel.Atmosphere`, wired into `WeatherPreset`, `RegionalWeatherMap`, `CloudFieldModel`, `WeatherMapPreviewModel`, `WeatherMapForecastGeometry`, `WeatherNetProtocol` (v9), and `WeatherPresetHelper`.
3. [x] Wire Launcher Single Player + Host & Play UI (`Semi-dynamic` toggle, `Other weather`, `Weather changes`, `WeatherMapPreview` `Now/+2h/+4h` forecast tabs), `GameSettings` persistence (`[single_player] weather_semi_dynamic`), runtime resolution (`WeatherSituations`, `Main`, `MultiplayerMain`, `SessionPersistenceHost`), and all 29 locales.
4. [x] Add comprehensive C# and Python unit tests (`PresetWeatherGeneratorTests`, `MonthlyWeatherAndPreviewTests`, `WeatherNetProtocolTests`, `SinglePlayerMissionSettingsTests`, `LocalizationModelTests`, `test_monthly_weather_presets.py`).
5. [x] Run Godot headless persistence/selftest QA, GPU Launcher captures (EN/DE/RU, preset dropdown, semi-dynamic reroll, `+0h/+2h/+4h` forecast progression), and in-flight `--globe` visual captures.
6. [x] Update `docs/weather-presets.md`, `docs/wiki/weather-and-clouds.md`, `docs/wiki/owner-preferences.md`, run full `tools/run_gates.sh` + `replay_smoke_test.sh`, open PR, merge, and rebuild owner's checkout.

## Changelog

- 2026-12-25 — initial spec created on `feature/0117-expanded-weather-presets-and-semi-dynamic`.
- 2026-12-25 — expanded monthly presets 36 → 96 (`8/month`, 18/18 cloud types), implemented `RegionalWeatherDynamics` + `PresetWeatherGenerator` + `WeatherNetProtocol` v9, wired Launcher/Host/runtime/29 locales (`896` keys each, 0 missing glyphs), verified persistence QA, replay smoke test, and EN/DE/RU + in-flight GPU visual QA.
