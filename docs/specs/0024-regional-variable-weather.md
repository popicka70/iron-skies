# 0024 — Regional variable weather and continental weather maps

**Status:** done  
**Updated:** 2026-12-11  
**Area:** atmosphere, weather, UI, net, rendering, audio, packaging

> **Related specs & ADRs:** [0012 — Flight-model realism pass](0012-flight-model-realism.md), [0015 — View range grows with altitude](0015-view-range.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0023 — Advanced flight characteristics and stability](0023-flight-handling-and-stability.md), [ADR-0002](../adr/0002-flight-model.md).

## Goal

Replace the single global uniform weather state with **continental European weather maps** loaded from standalone external **weather preset files**, selectable in the **single-mission dialog** and in **online multiplayer servers/lobbies**, so pilots flying across the 4,000 km theatre encounter realistically varying **wind, clouds, thunderstorms, fog, rain, and snowstorms** in different regions, and content creators or players can drop in new preset files without rebuilding the game.

## Current state

- **Phase 1 complete (`src/IronSkies.FlightModel/Atmosphere/`):** Added `PrecipitationKind`, `CloudLayerSpec`, `WeatherRegion`, `WeatherSample` (`RegionalWeatherTypes.cs`), `RegionalWeatherMap` (`RegionalWeatherMap.cs`), and `WeatherPresetLoader` (`WeatherPresetLoader.cs`), and extended `WeatherPreset` / `WeatherLibrary` (`Weather.cs`) with WGS84 regional weather cells, smooth cosine spatial blending + baseline fallback, freezing-level rain/snow auto-resolution, multi-band clouds, zero-allocation deterministic evaluation (`DeterministicMath` only), and layered single-preset / manifest JSON discovery with strict validation.
- **Phase 2 complete (`WeatherPresetDiscovery`, `Launcher`, `NetProtocol.TypeWeatherMap = 25`):** Added runtime preset discovery across `res://assets/weather/presets.json`, `res://assets/weather/*.json`, `res://assets/weather/presets/*.json`, `<exe_dir>/weather/*.json`, and `user://weather/*.json` (`WeatherPresetDiscovery.cs`, `WeatherPresetHelper.cs`); added Single Player & Host Weather `OptionButton` selectors with condition summaries/tooltips and dynamic refresh in `Launcher.cs` (passing `--weather` via `ServerProcessManager.cs`); extended `NetProtocol` with `TypeWeatherMap = 25` / `NetWeatherMap` (keeping `TypeWeather = 11` fallback compatible) and wired regional `SampleAt(...)` flight evaluation into `Main.cs`, `NetworkServer.cs`, `NetworkClient.cs`, and `MultiplayerMain.cs` in both flat and `--globe` modes.
- **Phase 3 complete (`WeatherVisualParams`, `SkyAtmosphereModel`, `ViewRangeController`, `Cloudscape`, `PrecipitationController`, `PrecipitationAudio`):** Derived overcast attenuation, sun dimming, low fog bank opacity, snow whiteout haze, and deterministic non-strobing lightning (`WeatherVisualParams.cs`) from spatial `WeatherSample`s with `0` allocations (`AllocationProbe == 0L`) and full `calm` invariance; extended `SkyAtmosphereModel`/`Applier`, `sky_atmosphere.gdshader`, and `ViewRangeController` for smooth visibility/fog/overcast transitions in `Main.cs` and `MultiplayerMain.cs`; upgraded `Cloudscape.cs` and `cloud_billboard.gdshader` to multi-layer `MultiMesh` regional clouds with per-cloud height/density/storm-darkness modulation and lightning glow; added camera-local toroidal rain/snow particles (`PrecipitationController.cs`, `precipitation.gdshader`) and 44.1 kHz stereo rain/snow/thunder ambience (`WeatherAudioSynth.cs`, `PrecipitationAudio.cs`). Visual evidence in `docs/media/weather/p3-effects/*.jpg` (`1280x720`).
- **Phase 4 complete (`game/assets/weather/presets/*.json`, `docs/weather-presets.md`, `docs/media/weather/`):** Shipped five curated European continental weather-map presets (`clear-summer`, `channel-front`, `alpine-winter-snowstorm`, `autumn-fog-and-squalls`, `north-sea-gale`) as standalone external JSON files loaded without rebuild; added `RegionalWeatherTests` covering all 5 presets across London/Normandy/Alps/Warsaw/Mediterranean, determinism, zero allocations, `NetProtocol.TypeWeatherMap` parity, and `calm` invariance; wrote creator/admin guide [`docs/weather-presets.md`](../weather-presets.md) and captured 1280×720 showcase screenshots in `docs/media/weather/`.
- **Phase 5 complete (ERA5 monthly continental weather catalog & Windy-style multi-layer preview map):** Added `tools/build_monthly_weather_presets.py` and compact ERA5 monthly climatology snapshot `data/weather/era5_europe_monthly_climatology.json` (16 European & North African stations × 12 months, Open-Meteo Copernicus ERA5 reanalysis, CC BY 4.0) generating **36 continental presets** (`3` synoptic patterns × `12` months) under `game/assets/weather/presets/monthly/`; extended `WeatherPreset` / `WeatherPresetLoader` with optional `month` (`1..12`) and `scope` (`local`/`continental`/`any`); added engine-free `WeatherMapPreviewModel` and custom Godot `WeatherMapPreview` (`Radar / Rain`, `Clouds`, `Wind`, `Temp / 0°C` layers + live hover/click inspector); added theatre-aware filtering (`europe-1944` shows Month selector + Continental presets + interactive map; smaller theatres `normandy-1944` / `france-northwest-1944` keep only simplified uniform weather and hide the monthly/map UI) in Single Player and Host Lobby; added localization across all 5 locales and `MonthlyWeatherAndPreviewTests`. Visual proof in `docs/media/weather/monthly-preview/`.

## Requirements and constraints

- **Determinism & zero-allocation stepping:** Spatial weather evaluation (`WeatherMap` / `RegionalWeatherField` in `src/IronSkies.FlightModel/Atmosphere/`) must use strictly `double` and `DeterministicMath` (no `System.Math`, `float`, or Godot types) with **zero heap allocations** during simulation ticks (`AllocationProbe == 0L`). Identical `(lat, lon, alt, time)` queries on client and server return identical deterministic atmospheric values.
- **External drop-in preset files (zero rebuild):**
  - Support one-preset-per-file (`<id>.json`) as well as multi-preset manifests loaded dynamically at runtime from both built-in shipped presets (`game/assets/weather/presets/*.json` + `presets.json`) and external runtime directories (`user://weather/*.json` and `<executable_dir>/weather/*.json`) without recompiling or re-exporting `.pck` archives.
  - Invalid or unreadable external JSON files must log a clear warning and never crash the launcher or server.
- **UI & multiplayer workflow:**
  - Single-mission launch dialog (`Launcher.cs`) includes a weather preset selector populated dynamically from all discovered valid built-in and external preset files, showing preset title, brief weather summary, and region coverage.
  - Authoritative multiplayer host/server (`NetworkServer.cs`, `--weather`, dedicated-server CLI/config, or lobby UI) selects a weather preset; clients receive the complete preset / regional weather-map definition over `NetProtocol` and must apply the server's weather map regardless of whether that custom JSON file exists locally on the client (respecting client backward/legacy compatibility per ADR-0012 packet versioning).
- **Rich meteorological phenomena:** Each weather map encodes regional stations/cells/fronts (WGS84 `lat`/`lon`, influence radius / falloff, wind vector & shear, turbulence/gust intensity, visibility & fog ceiling/top, multi-layer cloud coverage/base/top, precipitation type `none`/`rain`/`snow`, precipitation intensity, and thunderstorm/lightning activity) smoothly blended across space and altitude.
- **Offline/calm baseline unchanged:** Built-in `calm` remains uniform clear ISA zero-wind so existing flight-model tests, takeoff goldens, `--mission-test`, `--strike-test`, `--formation-test`, and `--gunner-test` stay bit-identical.

## Plan

1. [x] **Phase 1 — External preset discovery & continental weather-map core (`IronSkies.FlightModel`):**
   - **Owned:** `src/IronSkies.FlightModel/Atmosphere/{Weather,RegionalWeatherTypes,RegionalWeatherMap,WeatherPresetLoader}.cs`, `tests/IronSkies.FlightModel.Tests/RegionalWeatherTests.cs`.
   - **Scope:** Define the versioned `WeatherPreset` schema extensions (`WeatherRegion` cells/fronts, temperature offset, freezing level, `CloudLayerSpec`, `PrecipitationKind` rain/snow auto-resolution, fog top, thunderstorm activity) with uniform legacy scalar fallback. Implement `RegionalWeatherMap.SampleAt(latDeg, lonDeg, altM, simTimeSec)` in pure deterministic `double`/`DeterministicMath` with zero per-step allocations, plus `WeatherPresetLoader` merging single-preset and manifest JSON files across built-in and external drop-in preset directories with strict validation.

2. [x] **Phase 2 — Single-mission preset selector & authoritative multiplayer sync:**
   - **Owned:** `game/scripts/{Launcher,Main,MultiplayerMain,ServerProcessManager}.cs`, `game/scripts/World/{WeatherPresetDiscovery,WeatherPresetHelper}.cs`, `src/IronSkies.FlightModel/Atmosphere/WeatherPresetLoader.cs`, `src/IronSkies.FlightModel/Net/NetProtocol.cs`, `game/scripts/Net/{NetworkServer,NetworkClient}.cs`, `game/export_presets.cfg`, `tests/IronSkies.FlightModel.Tests/NetWeatherMapTests.cs`.
   - **Scope:** Discover external preset files on startup (`res://assets/weather/`, `user://weather/`, `<exe_dir>/weather/`). Add weather preset selector UI to the single-mission dialog and host/server setup (`Launcher.cs`). Extend `NetProtocol` (`TypeWeatherMap = 25` / `NetWeatherMap` with `TypeWeather = 11` legacy fallback) so the server transmits the full selected weather-map definition + session seed to connecting clients, ensuring clients follow custom server-only presets seamlessly.

3. [x] **Phase 3 — Regional clouds, fog, rain, snowstorms & storm visual/audio integration:**
   - **Owned:** `game/scripts/World/{Cloudscape,ViewRangeController,SkyAtmosphereApplier,Main}.cs`, precipitation/rain/snow particle & cockpit glass/sound effects (`game/assets/shaders/`, `game/scripts/Audio/`), telemetry/checks.
   - **Scope:** Drive local `Cloudscape` density/ceilings, `ViewRangeController` / shader distance fog & aerial perspective, rain/snowstorm particle & audio precipitation layers, and lightning/thunderstorm cells dynamically from `RegionalWeatherMap.Sample(...)` around the camera/aircraft as the player flies across Europe.

4. [x] **Phase 4 — Curated European starter presets, creator documentation & verification:**
   - **Owned:** `game/assets/weather/presets/*.json`, `docs/weather-presets.md` (creator schema guide), visual captures in `docs/media/weather/`, full `tools/run_gates.sh` + multi-region verification script.
   - **Scope:** Ship curated starter European weather-map presets covering the required phenomena without needing rebuilds to add more: e.g. `clear-summer` (mild Europe, light valley haze), `channel-front` (windy/overcast/rain across Channel & Normandy, clearing inland), `alpine-winter-snowstorm` (Alps/Central Europe snowstorm & low ceiling vs dry Po Valley), `autumn-fog-and-squalls` (morning river/coastal fog banks & isolated showers), and `north-sea-gale` (heavy gusts, low storm clouds, rain squalls). Verify drop-in custom preset loading on exported build, single-mission dialog, multiplayer client sync, and before/after visual captures across Normandy/Alps/North Sea.

## Acceptance and verification

```bash
./tools/run_gates.sh
godot --headless --path game scenes/Main.tscn -- --weather channel-front --takeoff-test
./tools/net_smoke_test.sh 7801
```

- Adding a new `.json` file into `user://weather/` or `<exe_dir>/weather/` makes it appear in the single-mission weather selector on next launch without rebuilding the game.
- Spatial sampling across Europe transitions smoothly between regions (no hard chunk pops in fog, wind, clouds, or precipitation) with `AllocationProbe == 0L` and full bit-for-bit determinism.
- Online client connected to a host running a custom weather preset receives and simulates the exact server weather map (matching client/server winds, precipitation, visibility, and cloud regions).
- `calm` and all existing takeoff goldens / smoke tests remain invariant.

## Risks / decisions

- **Packet size for rich weather maps:** A European map with 8–24 weather regions fits cleanly in a compact reliable binary packet (`~1–3 KB`) on join alongside the welcome/weather handshake; chunking or gzip is unnecessary unless creators define hundreds of nodes (cap/validate reasonable region counts such as `<= 64` regions per preset).
- **Precipitation & lighting visual cost:** Rain/snow shaders and particle emitters must stay camera-local and respect frame-time budgets so overcast/storm/snowstorm presets do not drop below target frame rates.
- **Custom preset authoring:** Keep JSON human-readable, self-documenting, and strictly schema-validated with clear line/field error messages for content creators (`docs/weather-presets.md`).

## Remaining work

None.

## Changelog

- 2026-12-08 — `feature/0024-regional-weather-backlog` — Created proposed spec covering continental weather maps, drop-in external preset files (wind, clouds, storms, fog, rain, snowstorms), single-mission UI selector, and online client/server sync.
- 2026-12-08 — `feature/0024-p1-regional-weather-core` — Completed Phase 1: implemented `WeatherRegion`, `CloudLayerSpec`, `PrecipitationKind`, `WeatherSample`, `RegionalWeatherMap`, `WeatherPresetLoader`, `WeatherPreset.SampleAt`, and `RegionalWeatherTests` with zero allocations and zero `System.Math`/`float`/`Godot` in `Atmosphere`.
- 2026-12-08 — `feature/0024-p2-ui-and-net-sync` — Completed Phase 2: implemented runtime external weather preset discovery (`WeatherPresetDiscovery`, `WeatherPresetHelper`), Single Player & Host weather selectors (`Launcher`, `ServerProcessManager`), authoritative `TypeWeatherMap = 25` multiplayer sync (`NetProtocol`, `NetworkServer`, `NetworkClient`, `MultiplayerMain`, `Main`), and `NetWeatherMapTests`.
- 2026-12-08 — `feature/0024-p3-visuals-and-precip` — Completed Phase 3: implemented `WeatherVisualParams`, overcast/fog/whiteout/lightning modulation (`SkyAtmosphereModel`, `SkyAtmosphereApplier`, `ViewRangeController`, `sky_atmosphere.gdshader`), multi-layer regional `MultiMesh` clouds (`Cloudscape`, `cloud_billboard.gdshader`), camera-local rain/snow particles (`PrecipitationController`, `precipitation.gdshader`), procedural weather/thunder audio (`WeatherAudioSynth`, `PrecipitationAudio`), `WeatherVisualController`, `WeatherVisualParamsTests`, and `1280x720` captures in `docs/media/weather/p3-effects/`.
- 2026-12-08 — `feature/0024-p4-presets-and-docs` — Completed Phase 4: shipped the 5 curated European weather-map presets (`game/assets/weather/presets/*.json`), `docs/weather-presets.md`, `1280x720` showcase captures in `docs/media/weather/`, and cross-Europe unit tests (`RegionalWeatherTests`).
- 2026-12-11 — `feature/continental-monthly-weather-map` — Completed Phase 5: added ERA5-grounded 12-month × 3 continental weather catalog (`game/assets/weather/presets/monthly/*.json`, `tools/build_monthly_weather_presets.py`, `data/weather/era5_europe_monthly_climatology.json`), `month`/`scope` schema extensions, theatre-aware filtering (`europe-1944` continental map + month selector vs uniform-only small theatres), Windy-style 4-layer `WeatherMapPreviewModel` / `WeatherMapPreview` UI, 5-locale translations, `MonthlyWeatherAndPreviewTests`, and `1280x720` UI captures under `docs/media/weather/monthly-preview/`.
