# 0082 — Weather data, cloud types and the shared cloud field

**Status:** done (one Windows run is still open)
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
- Since W0, the drawn cloud field follows simulation time, and fighters, gunners and flak ask one query,
  `WeatherCloudLineOfSight`. It still uses average layers, so it does not know single clouds.
- `TypeWeatherMap` (25) has `WireVersion` 1. `NetProtocol.cs` is above the file-size cap, so new network
  code needs its own file.

## Requirements and constraints

- `double` and `DeterministicMath` only; no allocation per query; same bits on Linux and Windows.
- Old JSON files (`version` 1 and 2) load unchanged. `calm` stays bit-identical in physics.
- Measured in Release with 64 regions and six layers (limits set by the prototype, step 4): point query
  at most 1 µs, column at most 3 µs, line of sight up to 15 km at most 15 µs, first question at a new
  place at most 0.5 ms.
- Map refresh runs on a worker and uses at most 10 % of one core on average; main thread at most 0.1 ms
  per frame.
- The complete weather message stays below 24 KiB and is sent only on joining or on change.

## Design

- **Catalogue** `game/assets/weather/catalog/cloud-types.json` (not directly in `weather/`, where every
  JSON file is read as a preset): the 18 types of ADR-0041 with vertical profile,
  cell size range, organisation (random, rows, closed cells, waves, sheet), extinction, water or ice,
  rain rate, updraught and turbulence. Every value names its source or says `estimate`
  ([research note](../research/cloud-type-properties.md)). Extinction follows from water content and drop size.
- **Layer, version 3:** `type`, `density`, `baseVariationM`, `topVariationM`, `cellSizeKm`,
  `alignmentDeg` besides today's fields; all optional. Up to six layers per place.
- **Profile:** optional list of height, temperature, humidity and wind per preset or region. Without it,
  today's formulas apply.
- **Cloud pattern:** seeded cell noise at about 500 m to 40 km, moved by the wind at the layer's height.
- **Decisions from the prototype:**
  - Positions are game grid metres, not latitude and longitude. Only the coarse nodes need degrees; they
    are rounded to 1e-7°, because `GlobeGeodesy` uses `System.Math`, whose last digit may differ between
    Windows and Linux.
  - A node every 8 km and 120 s holds the blended regions. A node depends only on its index, so caching
    never changes an answer. Each thread has its own cache.
  - Wind differs between places, so one pattern moved by the wind would be torn apart. Two generations
    with different seeds, each living 40 minutes, fade into each other. Clouds therefore also form and
    dissolve.
  - Pattern values are converted to a normal distribution, so the wanted cover gives the threshold and
    the fade does not change the cover.
  - Where regions with different types meet, the two strongest patterns blend. Choosing the nearest one
    leaves straight seams.
  - The server uses the values it has packed for the network, so both sides calculate with the same bits.
- **Storm cells:** position, radius, birth time and life cycle derive from seed, activity and a coarse
  grid square, so nothing has to be sent per cell.

```csharp
int    SampleColumn(double eastM, double northM, double timeSec, Span<CloudColumnLayer> result);
double ExtinctionAt(Vec3 gridPoint, double timeSec);
double OpticalDepth(Vec3 a, Vec3 b, double timeSec, double stopAt);
int    StormCellsNear(Vec3 gridPoint, double radiusM, double timeSec, Span<StormCell> result);
```

- **`CloudFieldModel` (steps 7 and 8):**
  - Six slots by height: fog, low, low heaps, middle, upper middle, high. Every layer of a region gets
    its slot when the preset is loaded, in the height band of today's weather (limits 2,500 and
    6,000 m). So layers of different regions meet by height, never by list position, and more than six
    cannot occur at one place. A region with more than six layers keeps the six with the most cloud.
  - Heights and wind are averages weighted by cover, as in `RegionalWeatherMap`. Fronts raise the cover
    of a band by the same rule and bring nimbostratus, altostratus or cirrostratus.
  - The low and middle storm layer of old files share pattern and wind, so they form one tower.
  - Altocumulus and cirrocumulus elements are smaller than 250 m. The field holds their patches, 20
    elements wide (estimate); spec 0083 draws the elements.
  - A line of sight is integrated column by column with the vertical profile of each type, so a vertical
    line gives exactly the sum of the column. Steps are 250 m, and 500 m for lines over 10 km.
  - Storm cells: one possible birth per 32 km square and generation, two overlapping generations, own
    clock per square, life 80 minutes. They drift with the wind at 3,000 m, at most 20 m/s. Each has a
    tower, an anvil and a rain area. A layer marked as storm in an old file counts as activity 0.5.

- **Network, saves and replays (step 11):**
  - `WeatherNetProtocol` version 2 packs layers (8 bytes plus 2 per optional value) and profile levels
    (10 bytes) in decimal steps, so ordinary file values stay exact. The preset loader refuses a map over
    24 KiB and returns every preset in these numbers.
  - The version covers the result too: raise it when the same message gives another sky or wind. The
    client refuses another version by name. Version 1 is still read from saved sessions.
  - The message carries the server's weather time; snapshots correct a drift over 0.5 s.
  - Replay version 7 stores the message, and a replay flies in that weather unless `--weather` is given.
  - Profile: at the ground the surface wind formula, above the gradient height the profile, smooth
    between. Without a freezing level in the file, the profile gives it.
  - `--wind` replaces the wind of the baseline at all heights, keeps its temperature, and leaves
    regions alone.

## Plan

**W0, small fixes on today's code**

1. [x] Sample the drawn cloud field at simulation time. A worker rebuilds it every 30 s and the main
   thread swaps the buffers; the image history stays valid. Test: clouds and rain area agree after
   two hours.
2. [x] One cloud query for enemy fighters, bomber gunners and flak, in single-player and on the server
   (`WeatherCloudLineOfSight`). Light flak is aimed by eye and stops behind cloud; heavy flak follows
   radar or fires a blind barrage. Wingmen hold fire at a target behind cloud.
3. [x] Offer all regional maps in every theatre. The four uniform presets stay first in the list.

**W1, new model**

4. [x] **Prototype** (`tools/cloud_field_bench`, results below)**:** cost of the query and of filling 128 km at 250 m on a worker; message size with
   64 regions and six layers. Record the numbers here and adjust the limits before going on.
5. [x] Cloud catalogue, loader, validation and mapping from old layers to types (`CloudTypeCatalog`,
   `CloudTypeClassifier`). A test compares the types of all shipped layers with today's classification.
6. [x] Version 3 layers and profile in `WeatherPresetLoader` (`.Layers.cs`); `docs/weather-presets.md`
   updated. The new fields are read and checked but not used yet, except that a storm type sets
   `isStormCell`.
7. [x] `CloudFieldModel` pattern part with seed and wind at height, including the rotating pressure
   systems. The benchmark measures this class; the prototype is deleted.
8. [x] Storm cells with life cycle and rain area (`CloudFieldModel.Storms.cs`).
9. [x] Query tests (`CloudFieldModelTests`): agreement between `ExtinctionAt`, `OpticalDepth` and `SampleColumn`; average cover
   within 0.05 of the requested cover over 200 km; no jumps in time.
10. [x] Client map cache (`CloudMapCache`, `CloudMapTextures`): two sliding maps, cross-fade between two
    time steps, upload in strips. No partial refresh: every value changes with each time step.
11. [x] Network version 2 in a new `WeatherNetProtocol.cs`, with layer detail and profile, which version 1
    drops; use the profile for wind and temperature from then on, on both sides at once; clear error for a version mismatch;
    session save and replay store the seed and version.
12. [x] Switch AI line of sight, canopy moisture and aircraft sun shading to the new queries; remove
    `CloudSlabLineOfSight` averages and the sine-based shading pattern.

## Results of the drawn maps (steps 10 and 12, 2026-12-23)

- **Maps:** 512 × 512 places each. Near 128 km at 250 m, a new time step every 10 s; far 512 km at 1 km,
  every 30 s. A worker fills them; the picture fades from one step to the next. About 33 MB of video
  memory (calculated).
- **Content:** per deck the distance from the rim of the nearest cloud, base and full top, also in the
  gaps. Plain "cloud or not" between places 250 m apart gave cones with straight sides.
- **Shapes:** the cloud model got round tops and heaps as wide as they are tall, so the fixed hashes
  changed and the network version is now 3. Noise in the shader frays the surface around the rim.
- **Two faults of the ray march, both older than this spec:** it stepped back into the same frayed rim until
  its last steps jumped deep into the cloud (flat grey patches, gaps below clouds), and light samples far
  apart found either cloud or none (two flat greys). Both fixed.

| 3608×2030, 49.3° N 0.4° W, 1,900 m | GPU median before | after |
| --- | ---: | ---: |
| `Ultra`, `stormy` | 16.0 ms | 15.6 to 15.7 ms |
| `Ultra`, `breezy` | 16.6 ms | 15.2 ms |
| `High`, `stormy` | 6.9 ms | 6.9 ms |
| `High`, `calm` | 5.8 ms | 5.8 ms |

- Main thread: process time at p99 3.4 ms before and after (`High`, `stormy`). One of five new runs had a frame of
  108 ms while waiting for the processor; the repeated run did not (24 ms).
- Worker: 0.12 to 0.41 s per fill, at most 5 % of one core.

## Results of the finished field (steps 7 to 9, 2026-12-23)

Same machine, with other work running. Worst case: 64 regions, six layers each, rotating pressure systems.

| Question | Worst case | Shipped alpine map | Limit |
| --- | ---: | ---: | ---: |
| Point | 0.38 µs | 0.28 µs | 1 µs |
| Column | 2.9 µs | 1.3 µs | 3 µs |
| Line of sight 15 km, full line | 14 to 16 µs | 11 to 13 µs | 15 µs |
| First question at a new place, worst | 0.29 ms | 0.21 ms | 0.5 ms |
| Fill 128 km at 250 m / 512 km at 1 km | 0.7 / 0.8 s | 0.34 / 0.33 s | – |
| `RegionalWeatherMap.SampleAt`, for comparison | 15 µs | 4.2 µs | – |

- Worst cover error over 200 km, five covers and three seeds per type: 0.048 (lenticularis), 0.034
  (cirrostratus), at most 0.028 for the others.
- 0.2 % (6 km) and 0.5 % (14 km) of line-of-sight answers differ from steps of 150 to 175 m.
- Average cover of the alpine map: low 0.484 against 0.495 in today's weather, middle 0.393 against 0.396.
- The comparison found a fault in today's weather: outside all regions `SampleAt` ignored the pressure
  systems, so a front with 80 % cloud and its wind ended at an invisible wall. Fixed.

## Prototype results (step 4, 2026-12-23)

Ryzen 7 5800X3D, .NET 10, Release, one thread, worst case: 64 regions with six active layers each.
Repeat with `dotnet run -c Release --project tools/cloud_field_bench -- --images <dir>`.

| Question | Result |
| --- | --- |
| Point query | 0.21 µs |
| Column, all six layers | 2.5 µs (first limit was 1 µs) |
| Line of sight, stop at optical depth 3: 5 km / 11 km / 15 km | 2.5 / 2.3 / 4.5 µs |
| Full line: 5 km / 11 km / 15 km | 4.9 / 10.2 / 13.5 µs |
| First question at a new place | median 62 µs, worst 0.31 ms |
| Fill 128 km at 250 m / 512 km at 1 km | 0.63 / 0.69 s on one worker |
| Memory allocated by queries | 0 |
| Worst error of the average cover over 200 km | 0.048 (waves), 0.044 (sheet), at most 0.032 for the others |
| Same after two hours with uneven wind, cover 0.5 | at most 0.035 |
| Line of sight in 250 m steps against 25 m steps | 0.8 % of answers differ |
| Message, 64 regions, six layers, 8-level profiles | 56.7 KB as doubles, **22.5 KB** with packed layers (limit 24 KiB) |
| Message today, shipped map with 14 regions | 3.5 KB |

Meaning:

- The design is fast enough. Filling the near map every 10 s and the far map every 30 s uses about 9 %
  of one core in this worst case.
- Heights and new fields must be packed (17 bytes per layer, 10 per profile level). Only about 2 KB stay
  free, so the encoder must refuse a map that is too large.
- Uploading today's cloud map (1.3 MB) takes 0.13 ms (median of 41, worst 0.5 ms). Six layers for 512²
  points are about ten times larger, so they have to be uploaded in strips.
- Today's cloud map takes 67 ms to fill (200 ms with 64 regions). It did so on the main thread whenever
  the aircraft had moved 45 km. This now runs on the worker.

Not covered: the rotating pressure systems (all of today's `SampleAt` takes 3.8 µs with them), sources
for the type values, and a run on Windows.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` including fixed hash values for 1,000
  sample points per type.
- Server and client report the same column values at 100 positions in `./tools/net_smoke_test.sh 7801`.
- All 43 shipped preset files load and show the same layer heights as before.
- `check_takeoffs.py`, `replay_smoke_test.sh`, `session_persistence_test.sh`, full `tools/run_gates.sh`.

## Risks and decisions

- The GPU adds detail below 250 m that the server does not know. An aircraft at a cloud edge can be
  slightly visible although the model says hidden. Accepted. The noise moves the rim by up to half a unit
  of the pattern, which can be a few hundred metres on large heaps (estimate, not measured).
- GPU field with readback is rejected in ADR-0041.
- Steps 1 to 3 change how existing flights look. They ship as separate commits with captures.

## Remaining work

- Of two clouds of one deck above the same place, only the thicker one is drawn.
- Cirrus patches and the light on shaded sides are still plain; spec 0083 goes on with shapes.
- One run on Windows.
- Half of the catalogue values are estimates, mostly base and top variation and the vertical profile.
- Server flak uses a fixed sun height of 35° and no wind.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-23 — W0 done. Bomber gunners also ignored cloud, and enemy pilots' sight depended on the
  graphics setting; both fixed with step 2.
- 2026-12-23 — Step 4: prototype measured, limits and design adjusted. Moving the drawn cloud map no
  longer blocks the main thread.
- 2026-12-23 — Steps 5 and 6: catalogue of 18 types with sources, mapping of old layers, file format
  version 3. All 43 preset files and the manifest load with the layers they contain.
- 2026-12-23 — Steps 7 to 9: `CloudFieldModel` with storm cells and tests; prototype removed. Fronts and
  their wind no longer end at the edge of the regions.
- 2026-12-23 — Step 11: network version 2, profile in wind and temperature, server time, replay with
  weather. The smoke test compares clouds, wind and temperature at 100 places on both sides.
- 2026-12-23 — Steps 10 and 12: the drawn clouds come from the shared field, and AI sight, canopy
  moisture and sun shading ask it directly. Rounder clouds, network version 3. Done.
