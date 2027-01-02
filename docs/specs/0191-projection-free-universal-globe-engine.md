# 0191 — Projection-Free Universal Globe Engine

**Status:** implemented  
**Updated:** 2027-01-02  
**Area:** world, flight-model, physics, terrain, rendering, clouds, tools

> **Related specs & ADRs:** [ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0006](../adr/0006-floating-origin.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0190 — Global geoid, sparse v2 packs, ETOPO1 base, and antimeridian wrapping](0190-global-geoid-sparse-packs-and-antimeridian.md).

## Goal

Replace the regional Transverse Mercator projection dependency on the universal globe path with a projection-free, singularity-free ECEF ray-ellipsoid tangent frame (`GlobeTangentAnchor`), gated behind `GlobeCoordinateMode.UniversalTangent`, with zero-pop `320 km` super-anchor recentering and end-to-end transit verification across Eurasia, the South Pacific, the Antimeridian, and the North Pole.

## Current state

- `GlobeFlight` (`game/scripts/World/GlobeFlight.cs`), `GlobeContactSurface` (`game/scripts/World/GlobeContactSurface.cs`), `GlobeRender` (`game/scripts/World/GlobeRender.cs`), `RenderOrigin` (`game/scripts/World/RenderOrigin.cs`), `TerrainWorld`, `FarTerrainLod`, and `CloudFields` (`game/scripts/World/CloudFields.cs`) still convert through `GlobeGeodesy.Project` / `Unproject` (active UTM zone `EPSG:32630` or `EPSG:32757`).
- `RenderOrigin` uses a `16 km` planar cell with `2 km` hysteresis designed for local float32 precision inside a projected grid.
- Existing flat Normandy/Europe and `--globe` Europe takeoff goldens rely on the exact UTM projection path and must remain 100% bit-identical.

## Requirements and constraints

### Closed-form `GlobeTangentAnchor` equations

Given an ellipsoid-surface super-anchor frame `(Origin, East, North, Up)` on WGS84 (`A = 6,378,137 m`, `B = A * (1 - F)`):

- **Forward (`(x, y)` tangent meters → ellipsoid surface point `P0`):**
  ```text
  u = (Origin + East * x + North * y).Normalized()
  s = 1.0 / Sqrt((u.X * u.X + u.Y * u.Y) / (A * A) + (u.Z * u.Z) / (B * B))
  P0 = u * s
  ```
- **Inverse (ellipsoid surface point `P0` → tangent meters `(x, y)`):**
  ```text
  t = Origin.Dot(Up) / P0.Dot(Up)
  Q = P0 * t - Origin
  x = Q.Dot(East)
  y = Q.Dot(North)
  ```
- **Deterministic pole basis (`|lat| > 89.99°`):** Switch smoothly/deterministically to a fixed orthonormal `(East, North, Up)` basis aligned to the prime/90° meridians at `±90°` so `East` and `North` never degenerate (`0/0`) near either pole.
- **Operating window & accuracy:**
  - Tangent window: `±512 km` around the active super-anchor.
  - Super-anchor recenter hysteresis: `320 km` (keeps active world within `±512 km` while preventing boundary ping-pong).
  - Forward/inverse round-trip error: `< 1e-10 m` across the window, Date Line, and poles.
  - Tangential scale distortion: `< 0.32%` across the `±512 km` window.
  - Zero UTM calls anywhere inside `UniversalTangent` runtime paths.
- **Legacy preservation:** `GlobeCoordinateMode.RegionalUtm` remains the default mode for flat theatres, legacy `--globe` Europe, and `solomons-1942`, keeping takeoff goldens bit-identical. `GlobeCoordinateMode.UniversalTangent` activates only for `earth-globe` or `--universal-globe`.
- **Determinism & zero allocation:** `GlobeTangentAnchor` is pure `double` with zero heap allocations on per-tick transforms; `GlobeFlight` retains ECEF continuity during super-anchor recenters (`0` position/velocity/attitude pop).
- **File size hygiene:** Put new universal-globe terrain/far-LOD logic in dedicated partial files (`TerrainWorld.UniversalGlobe.cs`, `FarTerrainLod.UniversalGlobe.cs`) to stay well under the `1,200`-line cap.

## Plan

1. [x] **`GlobeCoordinateMode` & `GlobeTangentAnchor.cs`:** Add `GlobeCoordinateMode` (`RegionalUtm` default, `UniversalTangent` opt-in) and implement pure-`double` closed-form `GlobeTangentAnchor` with forward/inverse ray-ellipsoid projection, deterministic pole basis for `|lat| > 89.99°`, and `±512 km` / `320 km` anchor constants.
2. [x] **Simulation & contact boundary:** Update `GlobeFlight` and `GlobeContactSurface` to accept `UniversalTangent` mode — querying `GeodeticTerrain.MultiPack` / global datum ([0190](0190-global-geoid-sparse-packs-and-antimeridian.md)) directly by geodetic `(lat, lon)` without UTM projection, retaining exact ECEF pose across anchor recenters.
3. [x] **Render frame & `320 km` super-anchor recenter:** Extend `GlobeRender` and `RenderOrigin` to host a `UniversalTangent` super-anchor with `320 km` hysteresis recenter (`Epoch` bump, rebasing registered nodes and terrain/imagery rects with zero visual pop and zero ECEF drift).
4. [x] **Terrain, far LOD & clouds:** Add `TerrainWorld.UniversalGlobe.cs` and `FarTerrainLod.UniversalGlobe.cs` to sample height/imagery via `GlobeTangentAnchor` + `MultiPack` / ETOPO1 (unwrapped across `±180°`). Update `CloudFields.cs` so cloud column, precipitation, and lightning queries accept geodetic/ECEF coordinates directly in `UniversalTangent` mode.
5. [x] **Automated transit verification (`--universal-globe-transit-check`):** Add a headless/deterministic CLI verification route stepping through:
   - London (`51.5° N, 0.1° W`) → Moscow → Central Asia → Equator → Guadalcanal (`9.4° S, 160.0° E`) → `179.9° E` / `-179.9° E` (Antimeridian crossing) → Pearl Harbor → `89.5° N` (near-polar cap), verifying finite ECEF/frame bases, `< 1e-10 m` round-trip error, zero UTM usage, smooth `320 km` recenters, and valid geoid/terrain height sampling at every leg.
6. [x] **Regression & gate checks:** Confirm all existing flat and `--globe` Europe/Solomons takeoff goldens remain untouched and green under `RegionalUtm`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 tools/check_takeoffs.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
godot --headless --path game -- --universal-globe --universal-globe-transit-check
```

(Run Godot with isolated absolute `XDG_DATA_HOME="$PWD/build/gates/xdg"`.)

Expected:
- Round-trip `GlobeTangentAnchor` error `< 1e-10 m` across `±512 km`, `±180°`, and `|lat| > 89.99°`; tangential scale distortion `< 0.32%`.
- `--universal-globe-transit-check` passes every waypoint (London → Moscow → Central Asia → Equator → Guadalcanal → `179.9° E`/`-179.9° E` → Pearl Harbor → `89.5° N`) with zero NaNs, zero UTM calls, zero pops across `320 km` recenters, and expected geoid undulations.
- `check_takeoffs.py` shows `0` drift on all legacy flat and `--globe` goldens.

## Risks and decisions

- **Float32 precision at `±512 km` super-anchor edges:** The super-anchor owns the `±512 km` tangent parameterization and `320 km` recenter cadence, while `RenderOrigin`'s existing `16 km` floating-origin cell keeps GPU float32 vertices near the camera inside the ADR-0006 `10 mm` precision budget.
- **Polar heading convention:** At `|lat| > 89.99°`, the deterministic basis prevents singular meshes and physics vectors; instruments retain True North outside the pole cap per [ADR-0076](../adr/0076-single-universal-round-earth-globe.md).
- **Zero-pop recenter ordering:** Update `GlobeRender`'s super-anchor, rebase registered nodes, refresh terrain/detail shader rects, and preserve `GlobeFlight`'s ECEF state within one atomic frame transition so aircraft, projectiles, and clouds never shift relative to each other.

## Remaining work

Core engine, interactive spawn wiring (`Main.UniversalGlobe.cs`, `Main.ResetFlight.cs`, `Main.Camera.cs`), and `TheatreCatalog.EarthGlobeId` unification are implemented and verified (`--universal-globe-transit-check`: `roundTripMax=4.693e-10 m`, `tangDist@320km=0.1256%`, `UTM calls=0`, `posDrift=0.0 m`).

## Changelog

- 2027-01-02 — `feature/0190-universal-globe-adr-specs` — Initial spec authored for ADR-0076.
- 2027-01-02 — `feature/0191-projection-free-universal-globe` — Implemented `GlobeTangentAnchor`, `GlobeRender.CreateUniversal`, `UniversalGlobeTerrainSource`/`Imagery`, `FarTerrainLod.UniversalGlobe.cs`, `CloudFields`, and `--universal-globe-transit-check` (PR #291).
- 2027-01-02 — `feature/0193-universal-globe-multiplayer` — Wired interactive `Main.ResetFlight.cs` `UniversalTangent` spawns, `Main.UniversalGlobe.cs`, `GlobeRender.TryGridAtEcef`, and unified `"earth-globe"` literals with `TheatreCatalog.EarthGlobeId`.
