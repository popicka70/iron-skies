# 0190 — Global Geoid, Sparse v2 Packs, ETOPO1 Base, and Antimeridian Wrapping

**Status:** implemented  
**Updated:** 2027-01-02  
**Area:** world, terrain, geodesy, rendering, tools, packaging

> **Related specs & ADRs:** [ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0013](../adr/0013-content-distribution.md), [ADR-0005](../adr/0005-licensing-and-costs.md), [0021 — Round-Earth world](0021-round-earth-world.md), [0182 — Solomon Islands globe theatre](0182-solomon-islands-globe-theatre.md).

## Goal

Provide the global vertical datum, compact coarse landmass fallback, unified multi-pack sparse `1°×1°` terrain/imagery indexing, and `±180°` Antimeridian/Date-Line wrapping required for [ADR-0076](../adr/0076-single-universal-round-earth-globe.md) without breaking existing v1 regional catalogs or committing binary terrain bundles to Git.

## Current state

- `GlobeDatum` (`game/scripts/World/GlobeDatum.cs`) loads only two fixed rectangular crops: `egm2008-europe.gz` (`2403×1131`, `-50..+50° E, 24.92..72.0° N`) and `egm2008-solomons.gz` (`387×315`, `150..166° E, -15..-2° S`), throwing outside their bounds.
- `GeodeticTerrain` (`game/scripts/World/GeodeticTerrain.cs`) and `GeodeticImagery` (`game/scripts/World/GeodeticImagery.cs`) load a single `Version: 1` `catalog.json` rectangular `bounds` array per theatre (`europe-geodetic-1944` or `solomons-geodetic-1942`).
- `GeodeticDetailGrid` (`game/scripts/World/GeodeticDetailGrid.cs`) computes `0.5°` half-degree cell indices (`NearestCorner`, `WindowCell`, `WindowShaderRect`, `TrySampleCell`) without `±180°` longitude wrap, and globe terrain shaders sample unwrapped longitudes that seam at the Date Line.
- `tools/build_globe_terrain.py` and `tools/check_globe_terrain.py` build and validate dense rectangular bounds with no sparse page mask or ocean/land exclusion support.

## Requirements and constraints

- **Global geoid bit-identity:** `egm2008-global.gz` covers the full `[-180..+180, -90..+90]` 2.5′ grid (public-domain NGA `us_nga_egm08_25.tif`), delta-encoded in centimetres matching `GlobeDatum`, with a pinned SHA-256 hash. Inside Europe and Solomon Islands crop bounds, evaluated undulations must match `egm2008-europe.gz` and `egm2008-solomons.gz` bit-identically.
- **Coarse fallback DEM:** `etopo1-global-coarse.gz` provides a compact `1/6°` (`2160×1081`) global DEM base (approximate nominal MSL per [ADR-0014](../adr/0014-round-earth-world.md) — never a runway/wheel-contact reference for paved strips). Passing `--empty-globe-ocean` disables ETOPO1 land sampling and forces a flat `-10 m` sea surface.
- **Sparse `catalog.json` v2 compatibility:** Version 2 catalogs add an explicit sparse `pages` list or mask so open ocean and unbuilt regions (e.g., Australia, China, deep Pacific) are omitted from disk and packs. Existing `Version: 1` rectangular `bounds` catalogs remain fully supported and unchanged.
- **Licensing & Git hygiene:** Record NGA EGM2008 and NOAA ETOPO1 attribution in `docs/assets-and-licensing.md` and pass `tools/check_licenses.py`. No `1°×1°` binary terrain/imagery packs enter Git ([ADR-0013](../adr/0013-content-distribution.md)).
- **Determinism & zero allocation:** All longitude wrapping and multi-pack lookups stay pure `double`, thread-safe, and allocation-free on hot sampling paths.

## Plan

1. [x] **Global EGM2008 geoid (`egm2008-global.gz`):** Add a builder/verification script path producing the full `[-180..+180, -90..+90]` 2.5′ delta-encoded gzip asset under `game/assets/geodesy/egm2008-global.gz` with pinned SHA-256; extend `GlobeDatum` with a global loader and prove bit-identical undulation agreement across Europe and Solomon Islands crop bounds.
2. [x] **Compact global coarse DEM (`etopo1-global-coarse.gz`):** Package the `1/6°` (`2160×1081`) ETOPO1 coarse fallback DEM and loader; integrate `--empty-globe-ocean` to force `-10 m` sea height for minimal/clean-clone and open-ocean tests.
3. [x] **Sparse `catalog.json` v2 schema & `GeodeticTerrain.MultiPack`:** Extend `GeodeticTerrain.Catalog` and `GeodeticImagery` to parse v2 `pages` lists/masks while retaining full v1 backward compatibility. Implement `GeodeticTerrain.MultiPack` (new partial/helper file) to resolve `1°×1°` pages across multiple mounted packs in priority order, falling back cleanly to `etopo1-global-coarse.gz` (or `-10 m` sea).
4. [x] **`±180°` Antimeridian wrapping:** Add `WrapLonDeg` (normalizing longitudes cleanly into `[-180, +180)`) and `GeodeticDetailGrid.WrapHalfDeg` (`[-360, +360)` half-degree cell indices for `WindowCell` / `TrySampleCell`), and update globe imagery/detail shader UV evaluation to unwrap across the Date Line without stretching a `360°` stripe.
5. [x] **Sparse tooling flags:** Add sparse page/mask generation and validation flags to `tools/build_globe_terrain.py` and `tools/check_globe_terrain.py` so pack builders can skip open ocean or excluded landmass rectangles while checking all present shared edges.
6. [x] **Unit tests & license registration:** Add C# tests verifying global geoid bit-identity vs Europe/Solomons crops, v1/v2 catalog parsing, `MultiPack` priority/fallback, `--empty-globe-ocean`, and `±180°` wrap continuity; add Python tests for sparse build/check flags; register datasets in `docs/assets-and-licensing.md`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 -m unittest tests/python/test_globe_terrain.py -v
python3 tools/check_globe_terrain.py <bundle>   # v1 and sparse v2 bundles
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
```

Expected:
- `egm2008-global.gz` matches `egm2008-europe.gz` and `egm2008-solomons.gz` with `0.0 m` (`0 cm`) difference at every overlapping sample, and returns finite values at `(-180, 0)`, `(+180, 0)`, `(0, +90)`, and `(0, -90)`.
- `etopo1-global-coarse.gz` loads `2160×1081` (`1/6°`) cells cleanly and honors `--empty-globe-ocean` (`-10 m`).
- `GeodeticTerrain.MultiPack` resolves Europe, Solomons, and fallback cells seamlessly across v1 and sparse v2 catalogs with zero exceptions.
- `GeodeticDetailGrid` `2×2` windows spanning `179.5° E` / `-179.5° W` wrap seamlessly with zero UV seam artefacts.

## Risks and decisions

- **Global geoid file size:** Measured lossless gzip sizes are `9,521,234 B` (`9.08 MiB`) for `egm2008-global.gz` (periodic `8640×4321` 2.5′ grid encoded losslessly with `<i2` origin seed + `int8` 2D-cross cm residuals in `[-99, +74]`, bit-identical to regional crops) plus `1,117,825 B` (`1.07 MiB`) for `etopo1-global-coarse.gz` (`1/6°` `2160×1081`, ocean-clamped to `-100 m`, delta-1 `<i2` m) = `10,639,059 B` (`10.15 MiB`) combined in regular Git (`*.gz binary`), loaded lazily only in `UniversalTangent` mode so flat/legacy startup is unaffected.
- **v1 backward compatibility:** Legacy `europe-geodetic-1944` and `solomons-geodetic-1942` installations must keep working unmodified without requiring a rebuild.
- **ETOPO1 vertical accuracy:** ETOPO1 is strictly coarse visual/fallback relief (~18 km spacing at the equator), never a precision runway surface; paved airfields live inside regional `1°×1°` packs or regional scenery zones ([0192](0192-dynamic-regional-scenery-zones.md)).
- **Tooling note:** Sparse page masks may omit ocean-only cells; `check_globe_terrain.py` checks shared edges only between pairs of present pages rather than treating omitted ocean cells as missing-file errors.

## Remaining work

Core global geoid, ETOPO1 coarse base, sparse v2 multi-pack indexing, and Antimeridian wrapping are implemented and verified (Wave 1 + Wave 3 GPU proof captures under [`docs/media/universal-globe/`](../media/universal-globe/)). Sentinel-2 global imagery outside mounted regional packs (`europe-geodetic-1944`, `solomons-geodetic-1942`) remains deferred under ADR-0013 (east of `42° E` renders continuous ETOPO1 landmass with neutral fallback albedo and zero ocean cliff).

## Changelog

- 2027-01-02 — `feature/0190-universal-globe-adr-specs` — Initial spec authored for ADR-0076.
- 2027-01-02 — `feature/0193-universal-globe-multiplayer` — Marked implemented after Wave 1 merge and Wave 3 GPU proof captures (`01-london.jpg`, `02-europe-asia-transition.jpg`, `03-guadalcanal.jpg`, `04-dateline.jpg`); added `assets/terrain/earth-globe/meta.json` to `COMMON_DATA_INCLUDE` in `tools/gen_export_presets.py`.
