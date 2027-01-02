# 0193 — Global Ephemeris, Biomes, Weather, Charts, and Multi-AO Multiplayer

**Status:** proposed  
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

1. [ ] **Live observer ephemeris:** Wire throttled (`>= 0.05°` or `>= 0.5 s`) observer `(lat, lon)` celestial updates in `WeatherVisualController.cs` (and client/MP parity) so flying London → Guadalcanal or across the Date Line shifts solar elevation, azimuth, twilight, and local solar time continuously.
2. [ ] **Aurora Australis:** Switch `AuroraSkyModel.cs` latitude evaluation to `Math.Abs(observerLatDeg)` and add unit tests covering `+67°`, `-67°`, `+45°`, `-45°`, and `0°`.
3. [ ] **`GlobalBiomeModel.cs`:** Create the engine-free global biome/season helper covering hemisphere-flipped seasons, latitude-driven `tropical_sea`, and longitude-gated arid/Mediterranean/*bocage* weights; wire into terrain/water/weather uniform updates while verifying `0.0` change for existing Europe/North Africa and Solomons reference points.
4. [ ] **`±180°` weather & chart wrapping + global climate stations:** Update `SynopticFieldModel`, `RegionalWeatherMap`, and `NavigationChart*` for shortest-arc Date-Line wrapping (cyclones, streamlines, viewport pan, geodesic route rendering). Expand global climate stations for trans-Eurasian, Pacific, Arctic, and Southern Hemisphere coverage.
5. [ ] **Multi-AO Universal Globe multiplayer:** Add `NetworkServer.UniversalGlobe.cs` (decoupled from single-theatre `NetworkServer` files to respect file-size caps), wire multi-AO observer zone tracking into `RegionalZoneManager` ([0192](0192-dynamic-regional-scenery-zones.md)), and extend `ServerModeProbe` with universal-globe mode + pack-coverage reporting and graceful missing-pack fallback handling.
6. [ ] **E2E verification & GPU proof screenshots:** Author hermetic `tools/net_universal_globe_test.sh` (verifying dedicated universal-globe server, `ServerModeProbe`, two clients in separate AOs — e.g., Europe and Guadalcanal — plus cross-Date-Line replication and missing-pack client fallback). Capture and inspect live GPU proof screenshots (London, Eurasia/Arctic or polar aurora, Guadalcanal, Date-Line crossing).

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

Not started — pure ephemeris/aurora/biome/wrap slices can run in parallel with [0191](0191-projection-free-universal-globe-engine.md) and [0192](0192-dynamic-regional-scenery-zones.md); multi-AO MP (`NetworkServer.UniversalGlobe.cs`, `tools/net_universal_globe_test.sh`) integrates after [0191](0191-projection-free-universal-globe-engine.md)–[0192](0192-dynamic-regional-scenery-zones.md).

## Changelog

- 2027-01-02 — `feature/0190-universal-globe-adr-specs` — Initial spec authored for ADR-0076.
