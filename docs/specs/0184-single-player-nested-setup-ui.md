# 0184 — Single Player Era Selection & Nested Weather / Aircraft Setup Dialogs

**Status:** done
**Updated:** 2027-01-01
**Area:** UI, settings, localization, tests, docs

## Goal

Declutter the Single Player setup dialog by splitting it into a clean hierarchy of nested dialogs:

1. **Era selection (`WW1` / `WW2`):** Add a persisted era selector (`AircraftEra.Ww1` / `AircraftEra.Ww2`) at the top of Single Player setup (synced with the nested Aircraft Setup dialog and Settings/Online picks) that filters the playable aircraft roster by era and remembers the last selected aircraft per era.
2. **Nested Weather Setup dialog (`LauncherScreen.SinglePlayerWeather`):** Move month, weather/situation selection, semi-dynamic / reroll / evolving controls, time of day, local outlook details, the interactive Continental Weather Map (`WeatherMapPreview`), and `WeatherLayerDiagram` into a dedicated child dialog. The main Single Player screen keeps only a concise weather description card and a **Setup Weather** button.
3. **Nested Aircraft Setup dialog (`LauncherScreen.SinglePlayerAircraft`):** Replace the inline aircraft, loadout, and livery rows on the main Single Player screen with a concise aircraft description card and a **Setup Aircraft** button opening a dedicated hangar-style dialog featuring an interactive live 3D aircraft preview (orbit, zoom, quick camera angles, live modular camouflage/markings/immatriculation, and live attached external loadout stores/racks), aircraft specifications, fixed & defensive armament summary, selectable loadout with store breakdown, and full modular livery controls (historical filter, national markings, camouflage, immatriculation, custom code/colour, and reset).

## Current state

Before this spec (`Launcher.SinglePlayerUi.cs`, `1,097` lines):
- `LauncherScreen` has only a single `SinglePlayer` screen cramming aircraft, loadout, theatre, 4-control livery row (+ custom code row), month, weather, time of day, 3 weather-situation controls, conditions text, scenario, alternative, forces, altitude, search, mission date, country/location lists, and a 490 px continental weather map onto one dense `1220×760` panel.
- All 54 flyable aircraft (`5` WW1 + `49` WW2) appear in one flat dropdown with no era separation.
- Choosing camo, markings, immatriculation, or external loadouts in Single Player provides no visual preview before launching a flight.

## Requirements and constraints

- **Persisted settings (`user://settings.cfg`, Spec 0116 invariant):** Add `[single_player] era` (`ww2` default, `ww1` supported) while keeping all existing `[single_player]`, `[game]`, and `[livery]` keys intact and immediately persisted on change. Direct CLI launches stay isolated via `LaunchConfig`.
- **Clean Back/Escape history (`docs/ui.md`):** `LauncherNavigation` pushes `SinglePlayerWeather` and `SinglePlayerAircraft` above `SinglePlayer`; Back/Done buttons and `Escape` return cleanly to `SinglePlayer` (clearing active search text first on `SinglePlayerAircraft` and `SinglePlayer`) and restore focus to the opener button.
- **Live 3D preview safety & zero idle cost:** `AircraftPreviewViewport` uses an isolated `SubViewport` (`OwnWorld3D = true`), initializes studio midday atmosphere globals cleanly (`SkyAtmosphereApplier.ResetToMidday` + `PhysicalAtmosphere.Start(legacy: true)`), disables rendering (`UpdateMode.Disabled`) whenever hidden, lazy-loads only on opening Aircraft Setup, skips 3D viewport rendering in `--headless` runs, and frees cleanly on exit.
- **File size & code hygiene:** Keep every modified/new C# file strictly `<= 1,200` lines (`tools/check_file_sizes.py`), commit `.uid` files for all new Godot scripts, and keep all pure logic engine-free and unit-tested under `tests/IronSkies.FlightModel.Tests`.
- **29-language localization parity:** Every new UI string translated natively across all 29 locale files under `game/assets/locale/` (`tools/check_locales.py`, 0 missing glyphs in `NotoSans-Regular.ttf`).
- **Visual QA:** Verify zero clipping or overlap at both `1600×900` and `1280×720` across English and non-English locales (e.g. German/Slovak) for Single Player (WW2 & WW1), Weather Setup, Aircraft Setup (WW2 fighter with external stores, WW1 triplane, heavy bomber with defensive turrets), and Online dialog.

## Plan

1. [x] Reserve Spec 0184 and create `feature/0184-single-player-nested-setup-ui`.
2. [x] Extend `LauncherNavigation`, `AircraftCatalog`, `SinglePlayerMissionSettingsModel`, `GameSettings`, and add engine-free `SinglePlayerAircraftSummaryModel` (linked into `IronSkies.FlightModel.Tests`).
3. [x] Implement `game/scripts/UI/AircraftPreviewViewport.cs` (isolated 3D preview with live livery & external ordnance, orbit/zoom, view presets, turntable, headless safety).
4. [x] Refactor `Launcher.SinglePlayerUi.cs` (era selector + compact Aircraft & Weather cards) and build `Launcher.SinglePlayerWeatherUi.cs`, `Launcher.SinglePlayerAircraftUi.cs`, and vertical-card support in `Launcher.LiveryUi.cs`, plus CLI flags & selftest updates.
5. [x] Add 29-language translations for all new UI keys (`tools/check_locales.py`).
6. [x] Add unit tests (`LauncherNavigationTests`, `SinglePlayerMissionSettingsTests`, `SinglePlayerAircraftSummaryTests`), generate `.uid` files, run isolated `--single-settings-selftest` / `--single-settings-verify` / `--single-fly-selftest`, and visually inspect GPU captures.
7. [x] Update `docs/ui.md` (with refreshed `1280×720` captures), `docs/wiki/owner-preferences.md`, run merge gate (`tools/run_gates.sh --changed origin/main`), open and merge PR, and rebuild owner checkout.

## Acceptance and verification

- `dotnet build game/IronSkies.Game.csproj` (0 errors, 0 warnings)
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (including 18 targeted tests across `LauncherNavigationTests`, `SinglePlayerMissionSettingsTests`, and `SinglePlayerAircraftSummaryTests`)
- `python3 tools/check_locales.py` (`29` locales, `1,420` keys each, `0` missing glyphs in `NotoSans-Regular.ttf`)
- `python3 tools/check_docs.py && python3 tools/check_licenses.py && python3 tools/check_file_sizes.py`
- Isolated cross-process `--single-settings-selftest` + `--single-settings-verify` + `--lang-selftest sk:auto` + `--single-fly-selftest` (WW2 Spitfire & WW1 Fokker Dr.I)
- Isolated GPU visual review at `1600×900` and `1280×720` across English, German, and Slovak: Single Player (WW2/WW1), Weather Setup, Aircraft Setup (Bf 109 G-6 w/ WGr 21 stores, Fokker Dr.I, B-17G w/ defensive turrets, Spitfire Mk IX, Me 262 A-1a w/ custom immatriculation row), and Online regression check
- `tools/run_gates.sh --changed origin/main` reports `GATE PASSED`

## Risks and decisions

- **Per-era remembered aircraft:** Switching `WW2 -> WW1 -> WW2` remembers the last picked aircraft per era so players do not lose their Spitfire/Bf 109 selection when browsing WW1 scouts.
- **Online & Settings compatibility:** Online (`Launcher.OnlineUi.cs`) and Settings (`Launcher.SettingsUi.cs`) keep their full-fleet aircraft/loadout selectors and stay bidirectionally synchronized with `GameSettings` and Single Player's active era.
- **Studio preview lighting & Online checkbox fix:** Visual review caught backlit shadow-side lighting on the 3D preview (fixed by aligning the key sun to front-3/4 camera side with soft shadow opacity and cool fill bounce) and clipped checkbox text in Online's compact horizontal livery row (`ClipText` gated to the vertical expanded card only).

## Remaining work

- None (all implementation, tests, localization, visual QA, docs, and wiki complete; ready for merge gate & PR).

## Changelog

- 2027-01-01 — initial — reserved Spec 0184 on `feature/0184-single-player-nested-setup-ui`.
- 2027-01-01 — implemented — added persisted WW1/WW2 era selection, nested Weather Setup and Aircraft Setup dialogs with live 3D `AircraftPreviewViewport` (sunlit livery + external stores), vertical livery card, 29-locale translations (`1,420` keys), unit tests, headless selftests, visual QA (`1600×900` & `1280×720`), `docs/ui.md` captures, and `docs/wiki/owner-preferences.md` update.
