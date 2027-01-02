# 0208 — Global Spawn-Centered Weather Map

**Status:** done
**Updated:** 2027-01-02
**Area:** atmosphere, weather, ui, data

## Goal

Center the Launcher Weather Setup map preview dynamically on the selected spawn location worldwide (Europe default, Antimeridian-safe Mercator window globally), with real coastlines, WW2 hubs, dynamic graticule labels, Pacific climate stations, and spawn-centered regional weather shifting so non-European spawns (Singapore, Manila, Guadalcanal, Pearl Harbor, Midway) show local geography and weather instead of Europe.

## Current state

- `WeatherMapPreviewModel` and `WeatherMapPreview` previously hardcoded Europe bounds (`31..62°N`, `-11..30°E`), `EuropeanCoastlinesData`, `EuropeanHubs`, and fixed graticule lines.
- `PresetWeatherGenerator.GenerateRegional` rotated and clamped regional presets around Central Europe (`48.5°N, 8.0°E`), pulling even `solomons-trade-winds` regions into Europe bounds.
- `game/assets/weather/climate/stations.json` covered 16 European stations plus 3 Solomons stations.

## Requirements and constraints

- Pure `double` + `DeterministicMath` in `src/IronSkies.FlightModel` (no `System.Math`, no `float`, zero allocations).
- Keep Europe viewport framing, `EuropeanCoastlinesData` (8 polygons), and existing Europe preview tests bit-identical.
- Antimeridian (`±180°`) safe wrapping for projection, unprojection, polygons, coastlines, fronts, streamlines, and pinned probes (Midway Atoll, Fiji, Hawaii).
- Open/free input data only: Natural Earth 110m/50m Land (Public Domain) and Open-Meteo ERA5 reanalysis (CC BY 4.0); recorded in `docs/assets-and-licensing.md`.
- Keep generated `GlobalCoastlinesData.cs` well under the 1,200-line cap (`tools/check_file_sizes.py`).

## Plan

1. [x] Extend `tools/fetch_weather_patterns.py` with `--global-coastlines` and generate `data/weather/global_coastlines_ne110m.json` + `src/IronSkies.FlightModel/Atmosphere/GlobalCoastlinesData.cs` (153 polygons, 31 50m Pacific islands, 3,259 vertices, 172 lines).
2. [x] Add `WeatherMapViewport`, `GlobalCoastlines`, `GlobalHubs`, and Antimeridian-safe viewport overloads to `WeatherMapPreviewModel` and `WeatherMapForecastGeometry`.
3. [x] Update `PresetWeatherGenerator.GenerateRegional` to anchor on the preset's own region centroid and translate regional systems to non-European spawns when selected outside the preset's bounds.
4. [x] Add 8 ERA5 Pacific climate stations (`singapore`, `manila`, `pearl_harbor`, `guam`, `midway`, `rabaul`, `port_moresby`, `okinawa`) to `game/assets/weather/climate/stations.json`.
5. [x] Update `WeatherMapPreview.cs` and `WeatherMapPreview.ForecastOverlays.cs` to render viewport-centered coastlines, land fill, dynamic graticule, non-overlapping hubs, probes, and spawn pins across `±180°`.
6. [x] Add unit tests in `tests/IronSkies.FlightModel.Tests/TimeAndGlobalWeatherMapTests.cs`.
7. [x] Verify with `tools/run_gates.sh` and live Launcher screenshots (Normandy, Singapore, Midway/Pearl Harbor).

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` passes including `TimeAndGlobalWeatherMapTests`.
- `tools/check_licenses.py`, `tools/check_docs.py`, `tools/check_file_sizes.py`, and `tools/run_gates.sh` pass.
- Launcher screenshots confirm Europe stays unchanged while Singapore and Pearl Harbor / Midway render local coastlines, hubs, graticule, and shifted synoptic systems.

## Risks and decisions

- Using `ne_110m_land.geojson` globally plus `ne_50m_land.geojson` for 8 WW2 Pacific island groups keeps `GlobalCoastlinesData.cs` compact (50.8 KB, 172 lines) while ensuring Singapore, Oahu/Maui/Kauai, Guam/Saipan, Okinawa, Leyte, Rabaul, Guadalcanal, and Midway are clearly visible.

## Remaining work

- Complete verification & PR merge.

## Changelog

- 2027-01-02 — initial implementation on `feature/0207-local-time-and-global-weather-map`.
