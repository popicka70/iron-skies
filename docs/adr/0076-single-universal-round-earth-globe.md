# ADR-0076 — Single Universal Round-Earth Globe Architecture

- **Status:** Accepted
- **Date:** 2027-01-02
- **Extends:** [ADR-0014](0014-round-earth-world.md) (Round-Earth `--globe`), [ADR-0006](0006-floating-origin.md) (Floating origin), [ADR-0013](0013-content-distribution.md) (Out-of-git content packs), [ADR-0005](0005-licensing-and-costs.md) (Open data & licensing), [ADR-0015](0015-open-code-protected-assets.md) (Open code, protected assets)
- **Partially supersedes:** [ADR-0074](0074-multi-region-globe-theatres-and-solomon-islands.md) (replaces per-theatre global UTM framing with projection-free ECEF + ray-ellipsoid tangent frames; retains `EPSG:32757` as a regional scenery zone and retains Solomon Islands nature, sea, and weather decisions)

## Context

[ADR-0014](0014-round-earth-world.md) established WGS84 ECEF doubles for authoritative flight physics and combat on `--globe`, and [ADR-0074](0074-multi-region-globe-theatres-and-solomon-islands.md) proved multi-region round-Earth operation by adding `solomons-1942` (`EPSG:32757`). However, tying the global coordinate frame to one regional Transverse Mercator projection per theatre still prevents a single continuous Earth world:

1. **Regional UTM singularities:** Transverse Mercator (`EPSG:32630` or `EPSG:32757`) diverges beyond `±55°` from its central meridian and cannot bridge Europe (`~0° E`), the South Pacific (`160° E`), the `±180°` Antimeridian/Date Line, and the poles (`±90°`) in one frame.
2. **Regional geoid crops:** `GlobeDatum` loads only `egm2008-europe.gz` or `egm2008-solomons.gz` and fails outside those rectangular windows.
3. **Disconnected theatre terrain & scenery:** Launching in `europe-1944` or `solomons-1942` restricts `GeodeticTerrain`/`GeodeticImagery` to one rectangular `bounds` catalog per theatre, with no fallback DEM over unbaked land/ocean and no dynamic handoff between regional high-detail scenery bundles.
4. **Hard-coded observer assumptions:** Ephemeris, auroral latitude, biome gating, synoptic meteorology, navigation charts, and multiplayer Area-of-Operations (AO) hosting assume a single regional window without `±180°` longitude wrap.

A single universal round-Earth globe lets players fly continuously from London (`51.5° N, 0.1° W`) to Guadalcanal (`9.4° S, 160.0° E`), across the `±180°` Antimeridian/Date Line, and over either pole — without re-baking existing European or Solomon Islands assets and without perturbing existing flat or legacy `--globe` goldens.

## Decision

Adopt a **two-layer universal globe architecture** gated by `GlobeCoordinateMode` (`RegionalUtm` legacy default vs. `UniversalTangent` for `earth-globe` / `--universal-globe`):

### 1. Global Layer (zero UTM anywhere)

- **Authoritative ECEF simulation & wire state:** `GlobeFlight`, `GlobeCombatFrame`, and multiplayer wire messages (`GlobeNetProtocol`) remain in WGS84 ECEF doubles with Somigliana normal gravity, `-2 Ω × v` Coriolis, and geopotential ISA altitude ([ADR-0014](0014-round-earth-world.md)).
- **Projection-free local tangent frame (`GlobeTangentAnchor`):** Replace Transverse Mercator projection in `UniversalTangent` mode with a closed-form ray-ellipsoid tangent frame anchored in ECEF:
  - Window span: `±512 km` around the active super-anchor.
  - Hysteresis recenter: `320 km` super-anchor recenter hysteresis with ECEF-retained state and zero visual pop.
  - Accuracy & distortion: `< 1e-10 m` forward/inverse round-trip accuracy and `< 0.32%` scale distortion within the `±512 km` window.
  - Zero polar or Date-Line singularity via a deterministic orthonormal pole basis for `|lat| > 89.99°` and normalized longitude wrapping (`WrapLonDeg`).
- **Global EGM2008 geoid (`egm2008-global.gz`):** Full `[-180..+180, -90..+90]` 2.5′ delta-encoded EGM2008 grid from public-domain NGA data, bit-identical to `egm2008-europe.gz` and `egm2008-solomons.gz` inside their respective crop bounds, keeping `h = H + N` exact everywhere on Earth.
- **Unified multi-pack sparse `1°×1°` terrain & imagery:** Extend `GeodeticTerrain` / `GeodeticImagery` with sparse `catalog.json` v2 (`pages` list/mask omitting open ocean and unbuilt regions such as Australia or China while staying backward-compatible with v1) and `GeodeticTerrain.MultiPack` across multiple installed regional packs.
- **Compact global coarse fallback DEM (`etopo1-global-coarse.gz`):** Ship a compact `1/6°` (`2160×1081`) ETOPO1 global base layer for approximate nominal MSL terrain relief outside high-resolution `1°×1°` packs. Consistent with [ADR-0014](0014-round-earth-world.md), ETOPO1 is never a runway reference; `--empty-globe-ocean` forces a flat `-10 m` sea floor for clean-clone or open-ocean testing.

### 2. Regional Scenery Zones ("Scenery Islands")

- **Zero re-baking of existing assets:** Existing high-detail packs keep their native regional CRS untouched:
  - Europe (`EPSG:32630`): Normandy heightmap, `30 m` UTM30 tiles, European OSM structures, waterways, rivers, Europe `ISF1` forests, airfields, and Living World catalogs.
  - Solomon Islands (`EPSG:32757`): Solomons `ISF1` forests, airfields, starts, and future regional packs.
- **Dynamic lifecycle (`RegionalZoneRegistry`):** Zones activate and deactivate dynamically within `~250 km` of the observer(s) (or each server AO), transforming native zone CRS coordinates via `zone CRS → ECEF → active GlobeRender frame`. No global re-projection or single world-wide CRS migration is required.

### 3. Compatibility & Rollout

- `GlobeCoordinateMode.RegionalUtm` remains the default for flat Normandy/Europe, `solomons-1942`, and legacy `--globe` Europe runs, preserving **100% bit-identical takeoff goldens and existing multiplayer behavior**.
- `GlobeCoordinateMode.UniversalTangent` activates on `--theatre earth-globe` or `--universal-globe`, documented across specs [0190](../specs/0190-global-geoid-sparse-packs-and-antimeridian.md)–[0193](../specs/0193-global-ephemeris-biomes-weather-and-multiplayer.md).
- Headings remain **True North** everywhere on the globe ([ADR-0014](0014-round-earth-world.md)); magnetic declination remains deferred.

## Alternatives Considered

| Option | Why rejected |
| --- | --- |
| **Single expanded UTM zone** | Transverse Mercator distortion explodes past `±55°` from the central meridian, fails catastrophically near the poles and `±180°` Date Line, and cannot represent Europe and the South Pacific simultaneously. |
| **Separate disconnected theatre maps** | Retains hard loading-screen walls, blocks uninterrupted London–Guadalcanal or trans-polar transit, and prevents multi-AO shared-Earth multiplayer sessions. |
| **Cube-sphere rewrite from scratch** | Invalidates existing `1°×1°` geodetic terrain/imagery packs, shader UVs, `GeodeticDetailGrid` addressing, and tooling for marginal benefit over closed-form tangent anchors on integer-degree sparse pages. |
| **Empty ocean without ETOPO1 base** | Leaves continents outside installed `1°×1°` packs submerged during long transits (e.g., Eurasia/Central Asia/Arctic islands). Retaining `etopo1-global-coarse.gz` keeps silhouettes and landmasses believable while `--empty-globe-ocean` remains available as an explicit test/minimal override. |

## Consequences

- **Positive:** Uninterrupted global flight across hemispheres, the Antimeridian, and poles; zero re-baking of European or Solomon Islands assets; compact sparse packs omit vast open-ocean/unbuilt tiles; clean isolation preserves all legacy flat and `--globe` goldens.
- **Polar singularity mitigation:** For `|lat| > 89.99°`, `GlobeTangentAnchor` uses a deterministic fixed orthonormal basis so meshes, cameras, and physics never encounter `0/0` tangent degeneracy. True North compass headings remain intrinsically undefined precisely at `±90°` and smoothly re-align outside the pole cap.
- **Multiplayer pack mismatch handling:** Dedicated servers and clients on `earth-globe` negotiate installed pack coverage via `ServerModeProbe` / catalog metadata; clients missing an optional regional high-detail pack degrade gracefully to ETOPO1 coarse terrain (or `-10 m` sea with `--empty-globe-ocean`) while keeping ECEF flight physics authoritative on the server.
- **Time compression & ferry-fuel realism:** Great-circle transits such as London–Guadalcanal (`~13,000+ km`) exceed single-leg WW2 fighter fuel capacity. The universal globe supports uninterrupted physics transits without silent fuel cheats; multi-leg ferry stops, airfields along transits, and optional future time-compression belong to mission/UX follow-ups rather than hidden coordinate hacks.
- **Deferred work:** Global high-res `1°×1°` packs beyond Europe and Solomons, magnetic declination tables, and mid-transit refueling airfields/OSM structures outside existing regional zones remain follow-on content expansions under [ADR-0013](0013-content-distribution.md).
- **Licensing & privacy:** All new global datum/DEM inputs (`egm2008-global.gz`, `etopo1-global-coarse.gz`) must use open/public-domain sources recorded under [ADR-0005](0005-licensing-and-costs.md) and pass `tools/check_licenses.py`. No raw binary terrain bundles enter Git ([ADR-0013](0013-content-distribution.md)).

## Related Specs

- [0190 — Global geoid, sparse v2 packs, ETOPO1 base, and antimeridian wrap](../specs/0190-global-geoid-sparse-packs-and-antimeridian.md)
- [0191 — Projection-free universal globe engine](../specs/0191-projection-free-universal-globe-engine.md)
- [0192 — Dynamic regional scenery zones and `earth-globe` theatre](../specs/0192-dynamic-regional-scenery-zones.md)
- [0193 — Global ephemeris, biomes, weather, charts, and multi-AO multiplayer](../specs/0193-global-ephemeris-biomes-weather-and-multiplayer.md)
