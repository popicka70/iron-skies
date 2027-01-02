# 0192 — Dynamic Regional Scenery Zones & `earth-globe` Theatre

**Status:** implemented  
**Updated:** 2027-01-02  
**Area:** world, terrain, structures, vegetation, airfields, ui, localization

> **Related specs & ADRs:** [ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [ADR-0013](../adr/0013-content-distribution.md), [ADR-0022](../adr/0022-continental-multi-runway-airfields.md), [0190 — Global geoid, sparse v2 packs, ETOPO1 base, and antimeridian wrapping](0190-global-geoid-sparse-packs-and-antimeridian.md), [0191 — Projection-free universal globe engine](0191-projection-free-universal-globe-engine.md).

## Goal

Keep every existing high-detail regional bundle (Normandy heightmap, `30 m` UTM30 tiles, European OSM structures/waterways/rivers, Europe & Solomon Islands `ISF1` forests, airfields, and Living World catalogs) in its native CRS with **zero re-baking**, dynamically mounting and unmounting those "Scenery Islands" inside `~250 km` of the observer(s) under a single selectable `earth-globe` theatre.

## Current state

- `TheatreCatalog` (`game/scripts/World/TheatreCatalog.cs`) lists `europe-1944`, `france-northwest-1944`, `normandy-1944`, and `solomons-1942`; there is no `earth-globe` theatre entry or alias mapping.
- Europe-only subsystems (structures, waterways, Normandy heightmap, `30 m` UTM30 tiles, `ISF1` forests, airfields, AAA/strategic/rail/road/maritime catalogs) are bound once at world startup for the chosen theatre rather than dynamically mounted/unmounted by proximity during flight.
- `solomons-1942` skips Europe-only subsystems statically via `IsGlobeNativeTheatre` / `IsWithinProjection`.

## Requirements and constraints

- **Zero re-baking:** Existing regional assets remain strictly in their native CRS (`EPSG:32630` for Europe/Normandy, `EPSG:32757` for Solomon Islands). Coordinate adaptation happens at mount/render boundaries (`zone CRS → ECEF → active GlobeRender frame`).
- **Proximity activation radius:** `RegionalZoneRegistry` declares zone bounds, native CRS, geodetic pack priorities, and feature capabilities; `RegionalZoneManager` activates zones within `~250 km` of the observer(s) (with hysteresis to avoid thrashing at boundaries) and cleanly disposes/unmounts zones left far behind.
- **Git & pack hygiene (ADR-0013):** `theatres/earth-globe/theatre.toml` and `game/assets/terrain/earth-globe/meta.json` commit only lightweight metadata; zero binary terrain/structure/forest bundles enter Git.
- **Unified global airfields & starts:** Merge Europe/North Africa and Solomon Islands airfields and start locations into one global catalog usable on `earth-globe`, while preserving existing theatre-scoped views for legacy theatre ids and `--theatre` CLI flags.
- **Launcher & 29-locale parity:** Display installed vs missing optional pack coverage cleanly in the Launcher for `earth-globe` (and degrade gracefully when a zone's local pack is absent). Any newly added UI strings must be translated across all 29 locales and pass `tools/check_locales.py`.
- **No frame hitches / leak freedom:** Mounting and unmounting zones must reuse existing async worker pipelines and release meshes/RIDs/pools cleanly when exiting a zone.

## Plan

1. [x] **Theatre metadata & `TheatreCatalog` aliases:** Create `theatres/earth-globe/theatre.toml` and `game/assets/terrain/earth-globe/meta.json` declaring `UniversalTangent` mode, global geoid (`egm2008-global.gz`), coarse fallback (`etopo1-global-coarse.gz`), and sparse pack references. Register `earth-globe` in `TheatreCatalog` with backward-compatible aliases so existing `--theatre europe-1944` / `solomons-1942` CLI calls continue unchanged.
2. [x] **`RegionalZoneRegistry.cs`:** Define the data/registry schema describing regional scenery zones (Europe `EPSG:32630`, Solomon Islands `EPSG:32757`, and future zones): geographic envelope, native CRS projection, activation/deactivation radius (`~250 km` + hysteresis), installed-pack detection, and attached subsystem flags (Normandy heightmap, `30 m` UTM30 tiles, OSM structures/waterways/rivers, `ISF1` forests, airfields, Living World).
3. [x] **`RegionalZoneManager.cs`:** Implement dynamic zone mount/unmount driven by observer ECEF distance(s), transforming zone CRS coordinates through `zone CRS → ECEF → active GlobeRender frame`. Ensure leaving Europe toward Guadalcanal unmounts European structure/river/UTM30 pools cleanly and entering the `~250 km` Solomon Islands zone mounts Solomons `ISF1` forests, airfields, and detail imagery without restarting or re-baking.
4. [x] **Unified global airfield & start catalog:** Expose a merged global airfield/start query for `earth-globe` (preserving `RunwayGradeProfile`, `AirfieldSpatialIndex`, and legacy regional filtering). Ensure starts work whether spawning directly inside Europe, inside Solomons, or over open ocean/ETOPO1 fallback terrain.
5. [x] **Launcher pack coverage UI:** Update Launcher theatre selection to present `earth-globe` with per-zone installed/missing coverage badges (e.g., Europe high-detail pack, Solomons high-detail pack, global coarse ETOPO1 base). Add 29-locale entries for any new UI keys and verify with `tools/check_locales.py`.
6. [x] **Unit & integration checks:** Add tests verifying zone activation/deactivation hysteresis, CRS → ECEF → tangent-frame placement accuracy across both `EPSG:32630` and `EPSG:32757` zones, unified airfield lookup, and clean unmount/remount cycles with zero retained leaks.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
python3 tools/check_airfields.py
python3 tools/check_locales.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
```

Expected:
- `RegionalZoneRegistry` detects Europe (`EPSG:32630`) and Solomons (`EPSG:32757`) independently, activating within `~250 km` and unmounting cleanly past the hysteresis exit distance.
- Airfield/structure/forest anchors transform from native CRS into the active `GlobeRender` frame within existing placement tolerances with zero asset re-baking.
- Launcher shows `earth-globe` cleanly even on clean clones with only `egm2008-global.gz` + `etopo1-global-coarse.gz` (or `--empty-globe-ocean`), clearly indicating which optional regional scenery zones are installed.
- `check_locales.py` passes `29/29` locales with `0` missing keys or glyphs.

## Risks and decisions

- **Dual-zone overlap & multiplayer servers:** `RegionalZoneManager` accepts a list of observer/AO positions rather than one global camera so a multiplayer server hosting simultaneous AOs in Europe and the South Pacific can keep both zones active independently ([0193](0193-global-ephemeris-biomes-weather-and-multiplayer.md)).
- **Shared global shader/material state:** When switching between temperate Europe and tropical Solomons zones in one flight, zone-specific shader parameters must transition smoothly via `GlobalBiomeModel` ([0193](0193-global-ephemeris-biomes-weather-and-multiplayer.md)) rather than snapping on zone mount/unmount.
- **No silent Normandy/Europe regressions:** Legacy `RegionalUtm` theatre launches continue mounting their static single-zone setup identically.

## Remaining work

`RegionalZoneRegistry`, `RegionalZoneManager` dynamic activation/deactivation (wired in both `Main.UniversalGlobe.cs` and multi-AO `NetworkServer.UniversalGlobe.cs`), `earth-globe` Launcher selection (`Launcher.SinglePlayerUi.cs`), and `tools/gen_export_presets.py` Minimal inclusion (`assets/terrain/earth-globe/meta.json`) are implemented. Note: `theatres/earth-globe/theatre.toml` still specifies `default_weather = "broken"` (not a bundled preset ID; falls back to `calm`).

## Changelog

- 2027-01-02 — `feature/0190-universal-globe-adr-specs` — Initial spec authored for ADR-0076.
- 2027-01-02 — `feature/0193-universal-globe-multiplayer` — Wired `RegionalZoneManager` into interactive `earth-globe` (`Main.UniversalGlobe.cs`, `Main.Camera.cs`), preserved `earth-globe` selection in `Launcher.SinglePlayerUi.cs`, and added `earth-globe/meta.json` to `tools/gen_export_presets.py`.
