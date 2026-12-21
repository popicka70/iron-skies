# 0065 — Destructible Integrated AAA, Radars, Searchlights & Fire-Control

**Status:** active
**Updated:** 2026-12-21
**Area:** combat, ai, world, rendering, audio, net

> **Related:** [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0001](../adr/0001-engine-and-language.md),
> [ADR-0002](../adr/0002-flight-model.md),
> [ADR-0004](../adr/0004-networking.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [Spec 0034](0034-combat-simulation-and-structural-damage.md),
> [Spec 0036](0036-learned-ai-pilots.md).

## Goal

Replace purely visual-only ambient flak with an engine-free, deterministic, destructible
sensor-to-shooter air-defence simulation: early-warning radars, fire-control radars, optical
directors, night searchlight projectors, heavy timed-fuze guns, light automatic AAA, and
barrage balloons. Suppressing crews or destroying radars/directors degrades ballistic accuracy
authentically while maneuvering defeats timed-fuze predictions.

## Current state

- `game/scripts/FlakAndSearchlightModel.cs` and `game/scripts/World/FlakAndSearchlightFx.cs`
  provide visual-only flak puffs (`MaxActiveFlakPuffs = 48`) and night searchlight cones
  (`MaxActiveSearchlights = 10`, dusk gate `+3°..-5°`). Neither has hitboxes, sensors,
  destructibility, or lethality.
- `src/IronSkies.FlightModel/Ai/CloudLineOfSightQuery.cs` (`CloudSlabLineOfSight`) already
  evaluates Koschmieder optical extinction (`tau >= 3.0`) across low/mid/high cloud decks.
- `src/IronSkies.FlightModel/Aircraft/AirframeDamageState.cs` models 32-part structural
  integrity, fuel leaks, engine coolant/oil loss, fires, and pilot condition.
- `src/IronSkies.FlightModel/World/MissionDate.cs` filters 1940–1945 theatre availability.
- `NetProtocol.cs`, `DestructionNetProtocol.cs`, and `NetworkServer.cs` sit at grandfathered
  `tools/file_size_baseline.json` caps and remain untouched by this spec.

## Requirements and constraints

- **Engine-free & deterministic:** All core files under `src/IronSkies.FlightModel/` use
  `double` and `DeterministicMath` only (zero `System.Math` transcendentals, zero `float`,
  zero LINQ/closures/allocations in tick loops). Seeded with `DeterministicRandom` (SplitMix64).
- **Zero-alloc & CPU budget:** Active acquisition and ballistic solvers tick at **2 Hz** only
  for batteries within **25 km** of live aircraft (`<= 0.4 ms/tick` server CPU target for
  32 active batteries, `0 B/tick` steady-state allocations).
- **GPU & visual budget:** Procedural `MultiMeshInstance3D` emplacements, radar dishes,
  directors, projectors, balloons, and upgraded flak/beam visuals anchored to `RenderOrigin`
  (`--globe` WGS84 ENU and flat UTM parity), `<= 256` active flak puffs, `<= 0.5 ms` GPU target.
- **ADR-0015 licensing:** 100% original procedural meshes/materials in C#; zero external downloads.
- **File sizes:** Every new C# file `<= 1,200` lines (`tools/check_file_sizes.py`).
- **Backwards compatibility & opt-out:** Keep `FlakAndSearchlightModel` untouched; future wiring
  retains `--no-aaa` for visual-only benchmarks. All historical sites carry `MissionDate` windows.
- **No baseline growth:** Zero edits to `NetProtocol.cs`, `NetworkServer.cs`,
  `WorldDestructionState.cs`, `DestructionNetProtocol.cs`, or `AircraftSimulator.cs`.

## Owned files and architecture

- `src/IronSkies.FlightModel/Combat/AaaCatalog.cs` — `System.Text.Json` source-gen loader for
  equipment definitions and curated historical site belts (zero reflection).
- `src/IronSkies.FlightModel/Combat/AaaBallisticsSolver.cs` — deterministic 3D wind/gravity
  lead solver for heavy timed-fuze AAA (`ToF 8–18 s`) and light automatic tracer AAA, plus
  sensor-tier dispersion scaling and airburst shrapnel/turbulence evaluation.
- `src/IronSkies.FlightModel/Combat/AaaBatteryModel.cs` — per-site/unit state machine, 2 Hz
  active tick within 25 km, `CloudSlabLineOfSight` optical occlusion, DEM horizon LOS hook,
  MG crew suppression (`8–15 s`), revetment blast shielding, ready-ammo cook-offs, barrage
  balloon cable/bag kills, and damage output events for `AirframeDamageState`.
- `src/IronSkies.FlightModel/Net/AaaNetProtocol.cs` — standalone wire codec:
  - `TypeAaaSiteState = 32` (ENet **Channel 2**, unreliable, revision-acked, `<= 1,100 B/packet`,
    2 bits/unit: `Intact=0`, `Suppressed=1`, `Damaged=2`, `Destroyed=3`, plus ACK flag in header).
  - `TypeAaaFireEvent = 33` (ENet **Channel 3**, unreliable, exact **`18 B`** per event:
    type `1 B` + flags `1 B` + `SiteId 2 B` + `UnitIndex 1 B` + `Seed 1 B` + quantized
    `X/Y/Z` at `0.25 m` resolution `3 × 4 B` supporting both flat UTM and `--globe` ECEF).
- `game/assets/combat/aaa_catalog.json` — 23 equipment types: `freya`, `chain-home`,
  `chain-home-low`, `wurzburg`, `wurzburg-riese`, `scr-584`, `gl-mk2`, `kommandogeraet-40`,
  `kerrison-predictor`, `flakscheinwerfer-150`, `flak-88-36`, `flak-105-39`, `flak-128-40`,
  `qf-3-7in`, `qf-4in`, `90mm-m1`, `flak-38-20mm`, `flakvierling-20mm`, `flak-37mm`,
  `bofors-40mm`, `oerlikon-20mm`, `m45-quadmount`, and `barrage-balloon`.
- `game/assets/combat/aaa_sites.json` — curated historical belts (Atlantic Wall, Ruhr
  *Kammhuber* radar/flak belts, Dover/London, Normandy, major dams, strategic refineries/depots)
  filtered by `MissionDate` (`activeFrom` / `activeTo`).
- `game/scripts/World/AaaSiteRenderer.cs` — pooled `MultiMeshInstance3D` renderer for gun pits,
  revetments, rotating radar dishes, optical directors, searchlight projectors, barrage balloons,
  and permanent wreck swaps (`RenderOrigin` + `GlobeRender` tangent frames, ADR-0015).
- `tests/IronSkies.FlightModel.Tests/AaaBatteryTests.cs` — unit, determinism, and `0 B/tick` tests.

## Schemas and formulas

### Equipment schema (`aaa_catalog.json`)

```json
{
  "version": 1,
  "equipment": [
    {
      "id": "flak-88-36",
      "category": "heavy_gun",
      "faction": "axis",
      "activeFrom": "1940-01-01",
      "activeTo": "1945-05-08",
      "maxHp": 420.0,
      "armorMmRha": 8.0,
      "revetmentShielding": 0.45,
      "hitboxHalfExtentsM": [2.8, 2.8, 1.9],
      "suppressionSeconds": 11.0,
      "suppressionThreshold": 0.12,
      "detectRangeM": 0.0,
      "engagementMinRangeM": 900.0,
      "engagementMaxRangeM": 10500.0,
      "engagementMinAltM": 400.0,
      "engagementMaxAltM": 9800.0,
      "muzzleVelocityMs": 820.0,
      "dragPerMeter": 0.000042,
      "fireRateRpm": 15.0,
      "burstRadiusLethalM": 45.0,
      "burstRadiusLightM": 90.0,
      "directDamage": 0.42,
      "allWeather": false,
      "tracksOptical": false,
      "isIlluminator": false,
      "mountsOnMobile": false,
      "hasReadyAmmo": true
    }
  ]
}
```

Categories: `early_warning_radar`, `fire_control_radar`, `optical_director`, `searchlight`,
`heavy_gun`, `light_gun`, `barrage_balloon`.

### Site schema (`aaa_sites.json`)

Each site carries `id` (integer `SiteId`), `slug`, `name`, `theatre`, `faction`, `latitude`,
`longitude`, `exactLocalEast`/`exactLocalNorth` (optional), `activeFrom`, `activeTo`,
`sectorId`, `pairedFacilityId` (optional link to Spec 0066), and `units[]` (`equipmentId`,
`offsetEastM`, `offsetNorthM`, `headingDeg`, `revetment`).

### Ballistic lead & dispersion tiers

1. **Intercept solver (`AaaBallisticsSolver.SolveIntercept`):** Fixed-point iteration
   (6 iterations, zero alloc) solving `p_target + v_target * t = p_gun + (v_muzzle * u + w) * t + 0.5 * g * t^2`
   with drag-compensated average shell speed `v_eff(r) = v_0 * exp(-k_d * r * 0.5)` and clamped
   timed-fuze flight time (`8.0–18.0 s` for heavy AAA, `0.2–4.5 s` for light automatic AAA).
2. **Sensor-tier dispersion (`sigma` metres, strictly driven by surviving linked sensors):**
   - `FireControlRadar` (or night `SearchlightLock` illuminating the target): **`18–35 m`**.
   - `OpticalDirector` (clear-day line of sight via `CloudSlabLineOfSight`, blocked at night
     when unlit or when optical depth `tau >= 3.0`): **`35–55 m`**.
   - `DegradedBarrage` (no surviving radar/searchlight/director with LOS): **`90–160 m`**
     fixed-box pattern centered on predicted altitude/bearing.
3. **Evasion physics:** Because timed-fuze bursts detonate after `8–18 s`, lateral/vertical
   aircraft acceleration during flight time naturally opens miss distance past `45 m` / `90 m`,
   so weaving beats heavy flak with zero aimbot.
4. **Shrapnel & airframe damage:**
   - `d <= 45 m`: lethal/moderate fragmentation (`severity = (1 - d/45)^1.35 * directDamage`),
     emitting `AaaAirframeDamageEvent` records targeting `AirframePartId` entries.
   - `45 m < d <= 90 m`: light fragmentation (`severity = 0.28 * (1 - (d-45)/45) * directDamage`).
   - Direct light-AAA tracer impacts and barrage-balloon cable strikes emit targeted hit events
     plus bounded turbulence impulses (`<= 12 m/s` delta-V equivalent impulse parameter).
5. **Revetment shielding & crew suppression:** Splash/fragmentation damage multiplies by
   `(1 - revetmentShielding)` when `isDirectHit == false`; direct cannon/rocket/bomb hits bypass
   revetment reduction. Small-arms (`>= 7.62 mm`) hits accumulate suppression and silence exposed
   crews for `8–15 s` (`UnitState.Suppressed`); destroying a unit with `hasReadyAmmo` emits a
   minor secondary cook-off event (`12–65 kg` TNT equivalent).

## Plan

1. [x] Write Spec 0065 aligned with accepted ADR-0035.
2. [x] Author `game/assets/combat/aaa_catalog.json` and curated `game/assets/combat/aaa_sites.json`.
3. [x] Implement `AaaCatalog.cs`, `AaaBallisticsSolver.cs`, `AaaBatteryModel.cs`, and `AaaNetProtocol.cs`.
4. [x] Implement `game/scripts/World/AaaSiteRenderer.cs` (procedural `MultiMeshInstance3D`, ADR-0015).
5. [x] Write `tests/IronSkies.FlightModel.Tests/AaaBatteryTests.cs` covering sensor tiers, cloud
   occlusion, maneuvering defeat, crew suppression, radar/searchlight kills, revetment shielding,
   protocol round-trips, `MissionDate` filtering, bit-for-bit determinism, and `0 B/tick` alloc.
6. [x] Run targeted verification suite and hand off to `@verifier`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~AaaBatteryTests"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: all tests pass, `0` warnings/errors, all new files `<= 1,200` lines, `0` unregistered
assets, and `0` broken-link/cap issues in Spec 0065 (`orphan-spec` clears when `@integrator`
indexes `0065` in `docs/specs/README.md`).

## Risks and decisions

- **Standalone engine-free wave:** Wave 1 delivers the full simulation core, curated data, wire
  codec, procedural renderer, and unit tests without modifying grandfathered `NetworkServer.cs`,
  `NetProtocol.cs`, `Main*.cs`, or `AircraftSimulator.cs`. Wave 2 wires live servers, `--no-aaa`,
  procedural airfield rings, and `DetonationFxSystem`/`DetonationAudio` playback.
- **No raytraced EM propagation:** DEM horizon LOS + `CloudSlabLineOfSight` + all-weather flags
  capture WW2 sensor tactics cleanly within `<= 0.4 ms/tick` (see [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md)).

## Remaining work

- Wave 2 integration: wire `AaaBatteryModel` into `NetworkServer`, `Main`, AI scramble alerts
  ([ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)), mobile flak mounting on
  vehicles/trains ([ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md)) and ships
  ([ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md)), `--no-aaa` CLI flag,
  and deterministic seeded procedural rings around unauthored airfields.

## Changelog

- 2026-12-21 — Wave 2 runtime-wiring — Wired `AaaBatteryModel`/`AaaSiteRenderer`, `--no-aaa`, detonation blast forwarding, airframe shrapnel/turbulence damage, Channel 2/3 `AaaNetProtocol` (32/33), and `--living-world-test` sensor-degradation/fire checks. GPU visual showcase captures and unauthored airfield procedural rings remain deferred.
- 2026-12-21 — Phase 2 — Implemented catalog (`23` canonical kebab-case entries incl. `90mm-m1` & `qf-4in`), sites, solver, battery model, `AaaNetProtocol`, `AaaSiteRenderer`, and `AaaBatteryTests`.
- 2026-12-21 — initial draft — Spec 0065 written aligned with accepted ADR-0035.
