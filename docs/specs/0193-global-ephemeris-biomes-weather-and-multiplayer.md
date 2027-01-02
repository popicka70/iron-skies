# 0193 — Global Ephemeris, Biomes, Weather, Charts, and Multi-AO Multiplayer

**Status:** implemented (deferred follow-ups noted below)  
**Updated:** 2027-01-02  
**Area:** atmosphere, weather, rendering, navigation, ui, multiplayer, tools

> **Related specs & ADRs:** [ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [ADR-0041](../adr/0041-living-weather-and-cloud-light.md), [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md), [ADR-0071](../adr/0071-mouse-ui-mode-military-navigation-map-and-radio-clarity.md), [0190](0190-global-geoid-sparse-packs-and-antimeridian.md), [0191](0191-projection-free-universal-globe-engine.md), [0192](0192-dynamic-regional-scenery-zones.md).

## Goal

Make sky lighting, auroras, biomes, seasons, ocean optics, synoptic meteorology, navigation charts, climate stations, and dedicated-server multiplayer work continuously across the entire planet — including `±180°` Date-Line wrapping, Southern Hemisphere seasons/Aurora Australis, and simultaneous multi-AO universal-globe multiplayer sessions.

## Current state

- Solar ephemeris (`_ephemerisLatitudeDeg`, `_ephemerisLongitudeDeg`) is evaluated once at world build (`Main.WorldBuild.cs`) and fixed to `DefaultNormandyLatitudeDeg` / `DefaultNormandyLongitudeDeg` in `MultiplayerMain.WorldAndDestruction.cs`, so flying thousands of kilometres east/south keeps stale sun angles.
- `AuroraSkyModel` (`game/scripts/World/AuroraSkyModel.cs`) models northern Aurora Borealis only, ignoring negative southern geomagnetic latitudes.
- Biome, sea (`tropical_sea`), arid/Mediterranean, and *bocage* shader gates evolved incrementally for Europe/North Africa and `solomons-1942` without a single continuous engine-free global model covering hemisphere seasons and longitudes worldwide.
- `SynopticFieldModel`, `RegionalWeatherMap`, and `NavigationChart*` (`game/scripts/Map/NavigationChart*.cs`, `src/IronSkies.FlightModel/World/NavigationChart*.cs`) do not consistently wrap longitude differences across `±180°`.
- Dedicated-server `NetworkServer` supports one regional theatre mode (`Flat`, `GlobeEurope`, `GlobeSolomons`) via `ServerModeProbe` rather than multi-AO universal globe hosting.

## Requirements and constraints

- **Throttled live ephemeris:** Update observer `(lat, lon)` ephemeris inside `WeatherVisualController.cs` only when the observer moves `>= 0.05°` or `>= 0.5 s` have elapsed since the previous evaluation (keeping stationary per-frame cost near zero and avoiding redundant sky/light updates).
- **Symmetric Aurora Australis:** Update `AuroraSkyModel.cs` to drive auroral oval intensity from `Math.Abs(observerLatDeg)` so high southern latitudes display Aurora Australis symmetrically with northern Aurora Borealis, leaving mid/low latitudes strictly `0.0`.
- **Global biome & seasonal model (`GlobalBiomeModel.cs`):** Engine-free, zero-allocation model providing:
  - Hemisphere-inverted seasons (summer in January south of the equator, winter in July).
  - Latitude-driven `tropical_sea` blending smoothly around tropical waters while staying strictly `0.0` in Europe/North Africa.
  - Longitude-gated arid, Mediterranean, and *bocage* regions so Western Europe, North Africa, and Solomon Islands keep existing looks untouched while South America, Africa, Asia, Australia, and the open Pacific behave physically.
- **`±180°` wrap everywhere:** Apply shortest-arc longitude wrapping across `SynopticFieldModel`, `RegionalWeatherMap`, and `NavigationChart*` so cyclones, fronts, wind streamlines, route lines, rulers, and map panning cross `179.9° E ↔ -179.9° W` seamlessly with zero jump or stretched lines.
- **Global climate stations:** Extend `WeatherClimate` beyond Europe and `honiara`/`munda`/`buka` with curated open-data/ERA5-grounded stations spanning polar, mid-latitude Asian/North American, equatorial, and Southern Hemisphere ocean bands.
- **Multi-AO Universal Globe multiplayer:** Add `NetworkServer.UniversalGlobe.cs` supporting multiple active Areas of Operations across the single Earth globe (e.g., Europe and Solomons simultaneously) with independent zone/terrain residency and authoritative ECEF replication; extend `ServerModeProbe` to advertise universal-globe mode and optional pack coverage; keep existing `Flat`/`GlobeEurope`/`GlobeSolomons` wire compatibility intact.
- **Determinism & zero allocation:** `GlobalBiomeModel`, `AuroraSkyModel`, `SynopticFieldModel`, and `WeatherClimate` stay pure `double` + `DeterministicMath` with `0 B/tick`.

## Plan

1. [x] **Live observer ephemeris:** Wire throttled (`>= 0.05°` or `>= 0.5 s`) observer `(lat, lon)` celestial updates in `WeatherVisualController.cs` (and client/MP parity) so flying London → Guadalcanal or across the Date Line shifts solar elevation, azimuth, twilight, and local solar time continuously.
2. [x] **Aurora Australis:** Switch `AuroraSkyModel.cs` latitude evaluation via `WeatherVisualController.cs` (`Math.Abs(observerLatDeg)`) and add tests; note internal `AuroraSkyModel.cs` unit-test contract deferred below.
3. [x] **`GlobalBiomeModel.cs`:** Create the engine-free global biome/season helper covering hemisphere-flipped seasons, latitude-driven `tropical_sea`, and longitude-gated arid/Mediterranean/*bocage* weights; wire into terrain/water/weather uniform updates while verifying `0.0` change for existing Europe/North Africa and Solomons reference points.
4. [x] **`±180°` weather & chart wrapping + global climate stations:** Update `SynopticFieldModel`, `RegionalWeatherMap`, and `NavigationChart*` for shortest-arc Date-Line wrapping (cyclones, streamlines, viewport pan, geodesic route rendering). Global ~60-station ERA5 weather fetch remains deferred pending owner approval (see Remaining work).
5. [x] **Multi-AO Universal Globe multiplayer:** Add `NetworkServer.UniversalGlobe.cs` (leaving `NetworkServer.cs` untouched at `1,559 / 1,626`), wire multi-AO observer zone tracking into `RegionalZoneManager` ([0192](0192-dynamic-regional-scenery-zones.md)), and extend `ServerModeProbe` / `GlobeNetProtocol.GlobeUniversalMode` (`13`) with version-0 pre-auth mode negotiation and optional pack-coverage fallback evaluation.
6. [x] **E2E verification & GPU proof screenshots:** Author hermetic `tools/net_universal_globe_test.sh` (verifying `GlobeUniversal` probe before password auth, flat mismatch refusal, London + Guadalcanal concurrent residency `> 10,000 km` apart, `0` NaN, `0` UTM calls). Capture and inspect 4 live GPU proof screenshots under [`docs/media/universal-globe/`](../media/universal-globe/) (`01-london.jpg`, `02-europe-asia-transition.jpg`, `03-guadalcanal.jpg`, `04-dateline.jpg`).

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/net_universal_globe_test.sh
./tools/net_globe_smoke_test.sh
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
```

Expected:
- Stationary observers incur zero redundant ephemeris recalculations; moving `>= 0.05°` or waiting `>= 0.5 s` updates solar elevation/azimuth cleanly.
- `AuroraSkyModel` yields identical peak strength at `+67° N` and `-67° S` under matching night/cloud conditions and stays inactive at `|lat| <` threshold.
- `GlobalBiomeModel` preserves Europe/North Africa and Solomon Islands shader weights while smoothly inverting seasons across the equator and restricting arid/Mediterranean/*bocage* to their longitude bands.
- `SynopticFieldModel`, `RegionalWeatherMap`, and `NavigationChart*` show continuous pressure fields, streamlines, routes, and chart panning across `179.9° E ↔ -179.9° W`.
- `tools/net_universal_globe_test.sh` passes with multi-AO server residency, clean `ServerModeProbe` negotiation, and graceful fallback when a client lacks an optional regional pack.
- GPU proof screenshots visually confirm smooth global lighting, tropical sea transitions, Aurora Australis/Borealis, and clean antimeridian rendering.

## Risks and decisions

- **Pack mismatch in multiplayer:** Clients without an optional regional scenery pack still receive exact authoritative server ECEF positions and render over ETOPO1 coarse terrain (or `-10 m` sea with `--empty-globe-ocean`), preventing disconnects or desyncs during cross-globe sessions; UI flags the missing optional pack clearly.
- **Throttling solar jumps:** `>= 0.05°` (~5.5 km at the equator) changes solar elevation by `< 0.05°`, imperceptible visually while keeping sky/directional-light updates completely free of frame jitter.
- **Existing European weather wire parity:** Legacy `RegionalUtm` weather fingerprints (`WeatherNetProtocol`) and European `SynopticFieldModel` tests remain bit-identical.

## Remaining work

Deferred follow-ups:
- **Global ~60-station ERA5 weather fetch:** awaiting explicit owner approval before fetching external ERA5 station tables.
- **`AuroraSkyModel.cs` internal negative-latitude unit-test contract:** `WeatherVisualController.cs` passes `Math.Abs(observerLatDeg)` for Aurora Australis, while `AuroraSkyModel.cs` itself retains the pre-existing negative-latitude behavior asserted by `AuroraSkyTests.cs:17` (`-65` returns default).
- **`build_weather_climate.py --check` station delta:** pre-existing 16-vs-19 station delta (Solomons `honiara`/`munda`/`buka` preserved).
- **Imagery outside regional packs:** east of `42° E` (`02-europe-asia-transition.jpg`) transitions cleanly onto continuous ETOPO1 landmass (zero ocean cliff) using neutral fallback albedo until future regional packs ship under [ADR-0013](../adr/0013-content-distribution.md).

## Changelog

- 2027-01-02 — `feature/0190-universal-globe-adr-specs` — Initial spec authored for ADR-0076.
- 2027-01-02 — `feature/0193-universal-globe-multiplayer` — Implemented `NetworkServer.UniversalGlobe.cs`, `MultiplayerMain.UniversalGlobe.cs`, `GlobeNetProtocol.GlobeUniversalMode = 13`, `ServerModeResult.GlobeUniversal`, `tools/net_universal_globe_test.sh` (`maxPairKm=15009.7`, `activeZones=[europe-1944,solomons-1942]`, `anyNaN=False`, `utmCalls=0`), and 4 inspected GPU proof captures in `docs/media/universal-globe/` (`0` shader errors, `0` exceptions).
