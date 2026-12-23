# 0082 — Weather data, cloud types and the shared cloud field

**Status:** proposed
**Updated:** 2026-12-23
**Area:** atmosphere, weather, flight-model, net, tools

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) steps W0 and W1,
> [weather presets](../weather-presets.md), [spec 0024](0024-regional-variable-weather.md),
> [spec 0058](0058-realistic-clouds-and-synoptic-weather-maps.md). Can start now.

## Goal

One engine-free, deterministic function knows which cloud is at any place, height and time. Picture,
shadow, rain, AI, flak, physics, client and server all use it.

## Current state

- `CloudLayerSpec` has base, top, coverage and `IsStormCell`. `WeatherSample` has one low, one mid and
  one high layer. Real layers are averaged between regions.
- `ClassifyMorphology` guesses the cloud type. The drawn cloud pattern exists only in GPU noise, has no
  seed and cannot be asked by the server.
- `VolumetricCloudWeatherField` samples the weather at time 0, while wind and rain use the real time.
- Flak in `Main.LivingWorld.cs` and `NetworkServer.LivingWorld.cs` gets empty cloud layers.
- `TypeWeatherMap` (25) has `WireVersion` 1. `NetProtocol.cs` is above the file-size cap, so new network
  code needs its own file.

## Requirements and constraints

- `double` and `DeterministicMath` only; no allocation per query; same bits on Linux and Windows.
- Old JSON files (`version` 1 and 2) load unchanged. `calm` stays bit-identical in physics.
- Point query at most 1 µs, one line-of-sight test at most 20 µs, measured in Release.
- Map refresh runs on a worker; main thread at most 0.1 ms per frame.
- The complete weather message stays below 24 KiB and is sent only on joining or on change.

## Design

- **Catalogue** `game/assets/weather/cloud-types.json`: the 18 types of ADR-0041 with vertical profile,
  cell size range, organisation (random, rows, closed cells, waves, sheet), extinction, water or ice,
  rain rate, updraught and turbulence. Values cite their source.
- **Layer, version 3:** `type`, `density`, `baseVariationM`, `topVariationM`, `cellSizeKm`,
  `alignmentDeg` besides today's fields; all optional. Up to six layers per place.
- **Profile:** optional list of height, temperature, humidity and wind per preset or region. Without it,
  today's formulas apply.
- **Cloud pattern:** seeded cell noise at about 500 m to 40 km, moved by the wind at the layer's height.
- **Storm cells:** position, radius, birth time and life cycle derive from seed, activity and a coarse
  grid square, so nothing has to be sent per cell.

```csharp
CloudColumn  CloudFieldModel.SampleColumn(in CloudFieldState s, double lat, double lon, double time);
double       CloudFieldModel.ExtinctionAt(in CloudFieldState s, Vec3Geo point, double time);
double       CloudFieldModel.OpticalDepth(in CloudFieldState s, Vec3Geo a, Vec3Geo b, double time);
int          CloudFieldModel.StormCellsNear(in CloudFieldState s, Vec3Geo p, double radiusKm, Span<StormCell> o);
```

The names are a proposal; the four questions are the contract.

## Plan

**W0, small fixes on today's code**

1. [ ] Sample the drawn cloud field at simulation time and refresh it when it has moved by one texel,
   without resetting the image history each time. Test that clouds and rain area stay together after
   two hours.
2. [ ] Pass the real layers to the AAA model in single-player and on the server, with a test.
3. [ ] Offer all regional maps in every theatre. The four uniform presets stay first in the list.

**W1, new model**

4. [ ] **Prototype:** cost of the query and of filling 128 km at 250 m on a worker; message size with
   64 regions and six layers. Record the numbers here and adjust the limits before going on.
5. [ ] Cloud catalogue, loader, validation and mapping from old layers to types.
6. [ ] Version 3 layers and profile in `WeatherPresetLoader`; update `docs/weather-presets.md`.
7. [ ] `CloudFieldModel` pattern part with seed and wind at height.
8. [ ] Storm cells with life cycle and rain area.
9. [ ] Query tests: agreement between `ExtinctionAt`, `OpticalDepth` and `SampleColumn`; average cover
   within 0.05 of the requested cover over 200 km; no jumps in time.
10. [ ] Client map cache: two sliding maps, partial refresh, cross-fade between two time steps.
11. [ ] Network version 2 in a new `WeatherNetProtocol.cs`; clear error for a version mismatch;
    session save and replay store the seed and version.
12. [ ] Switch AI line of sight, canopy moisture and aircraft sun shading to the new queries; remove
    `CloudSlabLineOfSight` averages and the sine-based shading pattern.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` including fixed hash values for 1,000
  sample points per type.
- Server and client report the same column values at 100 positions in `./tools/net_smoke_test.sh 7801`.
- All 43 shipped preset files load and show the same layer heights as before.
- `check_takeoffs.py`, `replay_smoke_test.sh`, `session_persistence_test.sh`, full `tools/run_gates.sh`.

## Risks and decisions

- The GPU adds detail below 250 m that the server does not know. An aircraft at a cloud edge can be
  slightly visible although the model says hidden. Accepted; the edge band is about 100 m.
- GPU field with readback is rejected in ADR-0041.
- Steps 1 to 3 change how existing flights look. They ship as separate commits with captures.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
