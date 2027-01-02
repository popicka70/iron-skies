# 0209 — Universal Globe Scenery Mounting and Pacific Vegetation

**Status:** done
**Updated:** 2027-01-02
**Area:** world, geodesy, vegetation, rendering, tools, packaging

## Goal

Enable real 3D forests, buildings, roads, bridges, and low-altitude ground clutter on `earth-globe`
(`UniversalTangent` mode, ADR-0076) using a zero-re-bake regional zone adapter (ADR-0078), and
generate ESA WorldCover 10 m tropical/subtropical forest packs for all 9 new Pacific WW2 hubs so
Singapore, Manila, Leyte, Rabaul, Port Moresby, Guam/Marianas, Iwo Jima, Midway, and Pearl Harbor
all render lush vegetation alongside existing Solomons and European packs.

## Current state

- `Main.WorldBuild.cs` (`BuildUniversalGlobeTerrain`) previously disabled `_structures`, `_forests`,
  and `_groundClutter` on `earth-globe`.
- `solomons-1942/forests/` (4.4 MiB) exists from `tools/build_solomons_forests.py` (ESA WorldCover
  10 m v200, CC BY 4.0) in `EPSG:32757`.
- `GlobeGeodesy.ProjectionForCrs` only supported `EPSG:32630` and `EPSG:32757`.

## Requirements and constraints

- Preserve `utmCalls == 0` in `--universal-globe-transit-check` (regional zone projections do not
  count as universal flight/terrain UTM leaks).
- Keep `ForestStreamer.cs`, `StructureStreamer.cs`, and `Main.WorldBuild.cs` at or below their
  `tools/check_file_sizes.py` baselines by putting new logic in partial files.
- Open/free data only: ESA WorldCover 10 m v200 (CC BY 4.0). Generated `game/assets/terrain/**`
  forest tiles remain git-ignored local packs packaged via `tools/build_pck_packs.py`.
- Do NOT publish GitHub Releases.

## Plan

1. [x] Extend `GlobeGeodesy` to parse `EPSG:32601–32660` / `32701–32760` and add non-leak regional
   zone projection/unprojection/anchor helpers (`TryProjectRegionalZone`, `TryUnprojectRegionalZone`,
   `AnchorRegionalZone`).
2. [x] Register the 9 Pacific scenery zones in `RegionalZoneRegistry` (exact UTM origins matching
   `rasterio`) and enable `SupportsStructures = true` on `SolomonsZone`.
3. [x] Add `GlobeRender.ZoneUnitAt`, `ZoneSurfaceAt`, `ZoneGridPosition`, `ProjectZoneMesh`, and
   `PlaceAtUnit`.
4. [x] Add `RegionalZoneTerrainAdapter.cs` (+ `RegionalZoneAirfieldClearance`),
   `ForestStreamer.UniversalZone.cs`, `StructureStreamer.UniversalZone.cs`,
   `GroundClutterRing.OnUniversalAnchorRebased`, and `Main.UniversalGlobeScenery.cs` (commit `.uid`s).
5. [x] Create `theatres/pacific-1942/forest_zones.json`, `tools/build_zone_forests.py`, and
   `tests/python/test_zone_forests.py`; generate WorldCover forests for all 9 Pacific zones.
6. [x] Include Pacific zone `forests/` dirs in `tools/build_pck_packs.py` (`pacific-visual`).
7. [x] Verify full `tools/run_gates.sh`, `--universal-globe-transit-check`,
   `./tools/net_universal_globe_test.sh 7831`, and live GPU captures over Singapore, Pearl Harbor,
   Normandy, and Guadalcanal.

## Acceptance and verification

- `tools/run_gates.sh` reports `GATE PASSED`.
- `--universal-globe-transit-check` reports `utmCalls=0` and `result=PASS`.
- `./tools/net_universal_globe_test.sh 7831` passes.
- GPU captures verify 3D vegetation & clutter in Singapore & Pearl Harbor, Solomons forests in
  Guadalcanal, and existing European buildings/roads/forests in Normandy inside `earth-globe`.

## Risks and decisions

- See [ADR-0078](../adr/0078-universal-globe-regional-scenery-mounting.md).
- WorldCover shrubland (class 20) is enabled as sparse cover for volcanic/atoll zones (`iwo-jima-1942`,
  `midway-1942`) so islands with scrub cover are not left bare.

## Remaining work

- Complete Steps 4–7 and merge PR 2.

## Changelog

- 2027-01-02 — initial ADR-0078 + core multi-UTM geodesy and zone registry on
  `feature/0209-universal-globe-scenery-and-pacific-vegetation`.
