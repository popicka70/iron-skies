# ADR-0022: continental multi-runway airfields, mission-date availability & spatial indexing

- **Status:** Accepted
- **Date:** 2026-12-13
- **Area:** world, terrain, flight-model, rendering, ui, net
- **Related:** [ADR-0002](0002-flight-model.md) (deterministic core),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0011](0011-world-structures.md) (1940s-filtered OSM structures),
  [ADR-0014](0014-round-earth-world.md) (WGS84 `--globe` world),
  [ADR-0015](0015-open-code-protected-assets.md) (open code / protected art),
  [ADR-0018](0018-inertial-translational-integration.md) (graded C¹ runway decks),
  [WW2 airfields research](../research/ww2-airfields-1940-1945/README.md),
  [spec 0035](../specs/0035-ww2-military-airfields-1940-1945.md)

## Context

The baseline airfield system (`AirfieldCatalog.cs`, `GradedAirfieldGround.cs`, `AirfieldStreamer.cs`, `KneeboardMapModel.cs`, `game/assets/airfields/airfields.json`) was built around 27 single-runway airfields (`headingDeg`, `lengthMeters`, `widthMeters`) using linear `O(N)` scans (`IsInAnyClearZone`, `StripBlendAt`, `AirfieldPlacementSelector.Evaluate`, `KneeboardMapModel.ProjectAirfields`) and eager construction of `RunwayGradeProfile.Build(...)` for every airfield at startup.

Scaling across the full Iron Skies continental & `--globe` map (`25°–72° N`, `50° W–50° E`) to ~1,030 historical 1940–1945 military airfields across all belligerents and neutral nations introduces four architectural requirements:
1. **Multi-runway airfields:** RAF Bomber Command Class A 3-runway triangles (`2,000 / 1,400 / 1,400 yd × 50 yd`), USAAF 8th AF bases, and major 2-runway continental hubs cannot be represented as a single heading/length pair.
2. **1940–1945 timespan availability:** Airfields opened, expanded, changed operators, and closed across 1940–1945 (e.g., 1941–43 Western Desert LGs vs June–August 1944 Normandy ALGs vs 1945 *Autobahn-Notlandeplätze*). Availability must adjust dynamically to the active mission date.
3. **`O(1)` runtime & `0 B` step allocation:** Linear scans and eager DEM grading across `1,000+` airfields would stall startup, sample unstreamed 30 m geodetic DEM pages, and slow down `StructureStreamer` / `ForestStreamer` / `KneeboardMapModel` queries.
4. **Post-war urbanized sites & neutral coverage:** Major wartime airfields built over after 1945 (e.g., Munich-Riem, Vienna-Aspern, RAF Croydon/Hendon, Berlin-Tempelhof, Kraków-Rakowice) and neutral military airfields (Switzerland, Sweden, Spain, Portugal, Ireland) are included whenever active on the mission date.

## Decision

1. **Airfield Schema v2 & Multi-Runway Geometry (`runways[]`):**
   - `AirfieldSpec` supports an optional `runways[]` array (`1–3` strips per airfield: `{ id, lat, lon, headingDeg, lengthMeters, widthMeters, surfaceOverride? }`). When `runways` is omitted (v1 entries), `AirfieldCatalog.Load` synthesizes a 1-element array from the top-level coordinates and dimensions.
   - Default legacy `airfield` (Normandy Carpiquet at local ENU `700, 5900`, `1200×44 m`, heading `0°`) remains bit-identical so all existing take-off goldens and test hashes are preserved.
   - Where two or three runways intersect, `StripBlendAt` deterministically selects the runway with highest blend weight (tie-broken by lowest runway index) and `RunwayGradeProfile` enforces continuous elevation across intersections.
   - `AirfieldStructureLayout.PlanProps` validates obstacle clearance against all runways of the airfield.

2. **Mission-Date Timespan Availability (`activeFrom` / `activeTo` / `periods[]`):**
   - Every airfield carries explicit 1940–1945 availability bounds (`activeFrom`, `activeTo` in ISO `YYYY-MM-DD`, defaulting to `1940-01-01`..`1945-09-02` if omitted) and optional `periods[]` entries (`{ from, to, operator, profile?, role? }`) recording operator/surface transitions (e.g., 1940 grass fighter station upgraded to 1942 tarmac, or Luftwaffe *Fliegerhorst* captured as an Allied `B-`/`A-`/`Y-` ALG in 1944).
   - `MissionDate` (nullable `DateOnly` / packed `int` `YYYYMMDD`) is part of mission launch & authoritative multiplayer session configuration (`LaunchConfig` / server session header).
   - `AirfieldCatalog.FilterForDate(MissionDate?)` returns the immutable active airfield slice for that session (`null` / sandbox enables all 1940–1945 airfields). Rendered airfields, graded physics decks, active `IsInAnyClearZone` OSM structure/tree suppression, Kneeboard markers, and Launcher/mission spawns all read from that active set—so an airfield outside the mission date does not flatten terrain, suppress OSM buildings, or appear on the map.
   - `AirfieldAvailability.IsActiveOn` is pure engine-free integer arithmetic (`0 B` heap allocation).

3. **`O(1)` Deterministic Spatial Index (`AirfieldSpatialIndex`):**
   - `AirfieldCatalog` builds a compact, immutable Compressed Sparse Row (CSR) spatial bucket index (`0.5°` WGS84 geodetic cells for `--globe` and `32 km` UTM Zone 30N cells for flat mode) at load time (`< 5 ms` for `2,000` airfields).
   - `IsInAnyClearZone`, `StripBlendAt`, `AirfieldPlacementSelector` (`28 km` load / `34 km` unload hysteresis), `KneeboardMapModel.ProjectAirfields`, and nearest-airfield AI/navigation lookups query only the 1–4 intersecting spatial buckets in `O(1)` time with `0 B` per-query heap allocation.

4. **Lazy On-Demand `RunwayGradeProfile` Caching (`GradedAirfieldGround`):**
   - `GradedAirfieldGround` pre-allocates a fixed-size `RunwayGradeProfile?[][]` slot table indexed by `(airfieldIndex, runwayIndex)` (`0 B` per-tick allocation) instead of calling `RunwayGradeProfile.Build(...)` for every catalog entry at startup.
   - A runway's `RunwayGradeProfile` is built lazily on first `HeightAt` / streaming activation inside its `StripBlendAt` footprint (or explicitly pre-warmed when `AirfieldStreamer` activates an airfield within `28 km`), guaranteeing zero startup stall and zero reads from unstreamed DEM tiles.

5. **Full Continental Scope & Post-War OSM Suppression:**
   - The catalog covers all 12 macro-regions (`~1,030` airfields across Tiers 1, 2, and 3), including neutral nations (Switzerland, Sweden, Spain, Portugal, Ireland) and historically authentic 1940–1945 sites later built over (Munich-Riem, Vienna-Aspern, RAF Croydon/Hendon, Berlin-Tempelhof, Kraków-Rakowice, Stockholm-Barkarby).
   - For airfields active on the selected `MissionDate`, `IsInAnyClearZone` suppresses post-war OSM buildings and trees across all runways and approach corridors of the airfield.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Keep eager `RunwayGradeProfile.Build` at startup | Samples DEMs for 1,000+ unstreamed tiles across Europe and North Africa at boot, spiking startup time and forcing coarse-DEM grades on distant airfields. |
| Keep `O(N)` linear loops in `AirfieldCatalog` and `KneeboardMapModel` | Runs inside high-frequency 240 Hz physics, structure/forest decoding, and Kneeboard rendering; `O(1)` CSR buckets guarantee constant-time performance regardless of catalog size. |
| Fixed mid-1944 static roster without `MissionDate` | Causes historical anachronisms (e.g., Normandy ALGs present in 1940, abandoned 1941–42 desert LGs active in 1945) and blocks era-accurate missions and dynamic campaigns. |
| Encode multi-runway stations as 2–3 separate airfields | Breaks single-station identity in Launcher/Kneeboard, duplicates tower/hangar buildings inside intersecting runways, and leaks per-airfield streaming caps (`<= 8` active). |

## Consequences

- **Performance & determinism:** Startup stays `< 5 ms` for `2,000` airfields; 240 Hz `AircraftSimulator.Step`, `GradedAirfieldGround.HeightAt`, and `StructureStreamer` clear-zone checks stay strictly `0 B` allocation and deterministic across flat, `--globe`, and multiplayer.
- **UI & multiplayer sync:** Multiplayer servers replicate `MissionDate` in session metadata so server and all clients derive the exact same active airfield set, graded ground surfaces, and clear zones.
- **Validation requirement:** `tools/check_airfields.py` must verify `activeFrom`/`activeTo`, `periods[]` continuity, multi-runway DEM slope (`<= 4.0%`), and non-overlap against `WaterwayData` (`WS01`) and authored landmarks across all ~1,030 airfields.
