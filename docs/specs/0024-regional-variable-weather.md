# 0024 — Regional variable weather and continental weather maps

**Status:** proposed  
**Updated:** 2026-12-08  
**Area:** atmosphere, weather, UI, net, rendering, audio, packaging

> **Related specs & ADRs:** [0012 — Flight-model realism pass](0012-flight-model-realism.md), [0015 — View range grows with altitude](0015-view-range.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0023 — Advanced flight characteristics and stability](0023-flight-handling-and-stability.md), [ADR-0002](../adr/0002-flight-model.md).

## Goal

Replace the single global uniform weather state with **continental European weather maps** loaded from standalone external **weather preset files**, selectable in the **single-mission dialog** and in **online multiplayer servers/lobbies**, so pilots flying across the 4,000 km theatre encounter realistically varying **wind, clouds, thunderstorms, fog, rain, and snowstorms** in different regions, and content creators or players can drop in new preset files without rebuilding the game.

## Current state

- Weather today is a single global `WeatherPreset` (`src/IronSkies.FlightModel/Atmosphere/Weather.cs`) loaded strictly from one bundled file `res://assets/weather/presets.json` (`Main.cs:6559`, `MultiplayerMain.cs`) containing 4 scalar presets (`calm`, `breezy`, `gusty`, `stormy`).
- Parameters are spatially uniform across the entire European theatre (no regional weather cells, fronts, localized cloud decks/ceilings, rain, snow, hail, localized fog banks, or storm cells).
- Weather is chosen via CLI (`--weather <name>`) or held in `LaunchConfig.Weather` (`Launcher.cs:907`), without a dedicated preset browser/selector in the single-mission dialog or an external user/modder preset directory scanned at runtime.
- `NetProtocol.NetWeather` (`TypeWeather = 11` in `src/IronSkies.FlightModel/Net/NetProtocol.cs`) syncs only the global scalar preset parameters and session seed.
- `Cloudscape.cs` / atmosphere shaders render global sky/cloud/fog parameters rather than sampling local meteorological state (cloud coverage/base/top, precipitation type/intensity, storm lightning, valley/coastal fog) by geodetic position.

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

1. [ ] **Phase 1 — External preset discovery & continental weather-map core (`IronSkies.FlightModel`):**
   - **Owned:** `src/IronSkies.FlightModel/Atmosphere/{Weather,WeatherPreset,WeatherVisibility,RegionalWeatherMap}.cs`, `tests/IronSkies.FlightModel.Tests/RegionalWeatherTests.cs`.
   - **Scope:** Define the versioned `WeatherPreset` schema extensions (optional `regions` / weather cells / fronts / seasonal temperature offset, cloud layers, precipitation kind/intensity, fog density/top, storm flags) with uniform legacy scalar fallback. Implement `RegionalWeatherMap.Sample(latDeg, lonDeg, altM, simTimeSec)` in pure deterministic `double`/`DeterministicMath` with zero per-step allocations, plus deterministic JSON loader/validator merging built-in and external drop-in preset directories.

2. [ ] **Phase 2 — Single-mission preset selector & authoritative multiplayer sync:**
   - **Owned:** `game/scripts/{Launcher,LaunchConfig,Main,MultiplayerMain}.cs`, `src/IronSkies.FlightModel/Net/NetProtocol.cs`, `game/scripts/Net/NetworkServer.cs`, `tests/IronSkies.FlightModel.Tests/NetWeatherMapTests.cs`, `tools/net_smoke_test.sh`.
   - **Scope:** Discover external preset files on startup (`res://assets/weather/`, `user://weather/`, `<exe_dir>/weather/`). Add weather preset selector UI to the single-mission dialog and host/server setup (`Launcher.cs`). Extend `NetProtocol` (`NetWeather` / versioned `TypeWeatherMap` message) so the server transmits the full selected weather-map definition + session seed to connecting clients, ensuring clients follow custom server-only presets seamlessly.

3. [ ] **Phase 3 — Regional clouds, fog, rain, snowstorms & storm visual/audio integration:**
   - **Owned:** `game/scripts/World/{Cloudscape,ViewRangeController,SkyAtmosphereApplier,Main}.cs`, precipitation/rain/snow particle & cockpit glass/sound effects (`game/assets/shaders/`, `game/scripts/Audio/`), telemetry/checks.
   - **Scope:** Drive local `Cloudscape` density/ceilings, `ViewRangeController` / shader distance fog & aerial perspective, rain/snowstorm particle & audio precipitation layers, and lightning/thunderstorm cells dynamically from `RegionalWeatherMap.Sample(...)` around the camera/aircraft as the player flies across Europe.

4. [ ] **Phase 4 — Curated European starter presets, creator documentation & verification:**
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

1. Queued behind Spec 0023 handling/stability phases; start **Phase 1** when a worker slot opens after Spec 0023 Phase 1/2 priorities.

## Changelog

- 2026-12-08 — `feature/0024-regional-weather-backlog` — Created proposed spec covering continental weather maps, drop-in external preset files (wind, clouds, storms, fog, rain, snowstorms), single-mission UI selector, and online client/server sync.
