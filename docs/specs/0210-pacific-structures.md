# 0210 — Pacific world structures (buildings, roads, railways & bridges)

- **Status:** done (2027-01-02)
- **ADR:** [ADR-0078](../adr/0078-universal-globe-regional-scenery-mounting.md)
- **Area:** `structures`, `world`, `mapgen`, `packaging`, `docs`

## Goal

Populate all 10 Pacific & Solomon Islands regional scenery zones mounted on `earth-globe`
with historically plausible 1941–1942 OSM buildings, road networks, railways, and bridges
(paired with Spec 0209 tropical vegetation), packaged additively without altering Europe's
`world-structures` packs or European `ISST v2` digests.

## Summary of Changes

1. **Multi-CRS & sparse-v2 geodetic tooling (`tools/mapgen/`):**
   - `structures_common.py`: added `projected_zone_bounds(crs, origin_e, origin_n, w, s, e, n)`
     (8 km grid snap for arbitrary projected CRS), optional `[region]` keys `crs`, `origin_e`,
     `origin_n`, and `registry` (`Theatre.registry_path`), and threaded `crs`/`origin_e`/`origin_n`
     through `poly_geometry`, `geographic_clip_geometry`, and `ownership_geometry`.
   - `height_source.py`: extended `_GeodeticSet` to support sparse `version: 2` catalogs
     (`pacific-geodetic-1942`, returning `0.0` on absent ocean pages) as well as non-Europe
     `version: 1` catalogs (`solomons-geodetic-1942`), added `[region] height_pack`, and
     restricted Europe's `polder-mask.json` strictly to `crs == "EPSG:32630"`.
   - `build_structures.py` (net `-8` lines) & `diagnose_rules.py`: honor `theatre.registry_path`
     and filter `region_entries` to regions sharing `(crs, origin_e, origin_n)` so independent
     Pacific UTM zones never collide on cell keys.
   - `check_structures.py`: group `sharedCells`/`sharedBlocks` in `--registry` checks by
     `(crs, easting, northing)` (handling both dict and list `origin` encodings).
   - `fetch_structure_sources.py`: added `_is_valid_ghsl_zip` validation and automatic fallback
     to JRC's official AWS Open Data S3 COG (`jrc-ghsl.s3.amazonaws.com/ghs-built-s/r2023a/54009/100m`,
     verified pixel-identical `MAX_DIFF = 0` against cached European JRC R2023A tiles) when
     `jeodpp.jrc.ec.europa.eu` returns an HTTP 200 maintenance HTML page.
2. **Pacific era rules, palettes & kit bindings:**
   - Added 3 TOML 1.0 era rules under `tools/mapgen/era/`:
     `pacific_colonial_1942.toml` (Singapore & Manila Bay),
     `pacific_island_1942.toml` (Solomons, Rabaul, Port Moresby, Leyte, Guam/Marianas, Iwo Jima),
     and `hawaii_1941.toml` (Pearl Harbor/Oahu & Midway).
   - Added 3 palettes under `game/assets/structures/palettes/`:
     `tropical_colonial.json`, `pacific_island.json`, and `hawaii_1941.json` (12 walls, 8 roofs,
     22 archetypes × 8 variants each), bound to the existing `mediterranean` kit in
     `game/assets/structures/kits/palette_bindings.json` (keeping 8 kit JSONs total).
   - Regenerated `game/export_presets.cfg` via `tools/gen_export_presets.py` so Minimal exports
     exclude the 9 new Pacific zone directories.
3. **Runtime universal-globe fixes (`game/scripts/World/RegionalZoneTerrainAdapter.cs`):**
   - Fixed a critical radian-vs-degree bug in `RegionalZoneTerrainAdapter.HeightAt`: it previously
     passed `geo.Latitude`/`geo.Longitude` in radians to `GeodeticTerrain.HeightAtLatLon(...)`
     with default `Coarse` density, seating mounted buildings and roads near `0 m MSL` beneath
     terrain; now passes degrees (`* GlobeTangentAnchor.RadToDeg`) with `GeodeticTerrain.Fine`.
   - Generalized `RegionalZoneTerrainAdapter.HalfExtent` per zone: `2,500 km` for `europe-1944`
     (loads all 49 Europe structure regions instead of 12), `650 km` for `solomons-1942`, and
     `250 km` for other Pacific hubs.
4. **Additive packaging (`tools/build_pck_packs.py`):**
   - Added `"pacific-structures"` to `GROUP_ORDER` (`world-pacific-structures`, role `sim`,
     compress `none`), excluding `theatres/pacific-structures-regions.toml` IDs from Europe's
     `world-structures` pack. No GitHub Release published in this PR.

## Built & Validated Zones (`theatres/pacific-structures-regions.toml`)

All 10 bundles are generated out-of-git under `game/assets/terrain/<zone>/structures/` (ODbL 1.0
derivative database; never committed) and validated with `check_structures.py` (`0 issue(s)` each)
plus cross-region `--registry theatres/pacific-structures-regions.toml`
(`10 region(s), 0 shared cell(s), 0 shared block(s), 0 duplicate object id issue(s)`).

| Zone | CRS | Extract | GHSL tile(s) | Cells | Blocks | Footprints | Kept | Kept % | Records | Meshes | Block meshes | Lines | Bridges | Cells MiB | Blocks MiB |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `singapore-1942` | `EPSG:32648` | `asia/malaysia-singapore-brunei` | `R9_C29` | 1,117 | 106 | 286,060 | 154,533 | 54.0% | 168,556 | 2,194 | 32,504 | 139,417 | 1,723 | 5.93 | 2.96 |
| `manila-1942` | `EPSG:32651` | `asia/philippines` | `R8_C30`, `R8_C31` | 4,714 | 412 | 4,687,151 | 3,330,717 | 71.1% | 3,409,905 | 5,840 | 234,655 | 396,618 | 6,755 | 80.56 | 29.32 |
| `leyte-1942` | `EPSG:32651` | `asia/philippines` | `R8_C31` | 2,065 | 215 | 517,025 | 398,578 | 77.1% | 414,353 | 996 | 32,007 | 29,052 | 852 | 9.94 | 3.22 |
| `pearl-harbor-1942` | `EPSG:32604` | `north-america/us/hawaii` | `R7_C3` | 338 | 40 | 100,027 | 82,794 | 82.8% | 102,020 | 870 | 17,167 | 20,582 | 481 | 2.70 | 1.74 |
| `midway-1942` | `EPSG:32601` | `north-america/us/hawaii` | `R6_C2` | 4 | 3 | 91 | 62 | 68.1% | 78 | 0 | 39 | 30 | 0 | 0.00 | 0.00 |
| `solomons-1942` | `EPSG:32757` | `australia-oceania/solomon-islands` | `R10_C34`, `R10_C35`, `R11_C34`, `R11_C35` | 2,693 | 482 | 120,271 | 92,812 | 77.2% | 97,386 | 239 | 9,292 | 7,824 | 129 | 2.65 | 0.67 |
| `rabaul-1942` | `EPSG:32756` | `australia-oceania/papua-new-guinea` | `R10_C34` | 618 | 73 | 52,925 | 43,038 | 81.3% | 44,994 | 81 | 3,815 | 5,452 | 39 | 1.24 | 0.30 |
| `port-moresby-1942` | `EPSG:32755` | `australia-oceania/papua-new-guinea` | `R11_C33` | 530 | 89 | 16,885 | 14,933 | 88.4% | 16,178 | 62 | 3,524 | 7,485 | 80 | 0.67 | 0.32 |
| `guam-marianas-1942` | `EPSG:32655` | `australia-oceania/american-oceania` | `R8_C33` | 263 | 38 | 44,893 | 42,406 | 94.5% | 47,948 | 265 | 15,542 | 8,655 | 46 | 1.36 | 0.88 |
| `iwo-jima-1942` | `EPSG:32654` | `asia/japan/kanto` | `R6_C32`, `R7_C32` | 8 | 4 | 165 | 155 | 93.9% | 172 | 2 | 48 | 70 | 0 | 0.01 | 0.00 |
| **Total** | | | | **12,350** | **1,462** | **5,825,493** | **4,160,028** | **71.4%** | **4,301,590** | **10,549** | **348,593** | **615,185** | **10,105** | **105.05** | **39.41** |

Total bundle size: **144.46 MiB** (`world-pacific-structures`, additive optional pack).

## Verification

- Unit tests: `tests/python/test_pacific_structures.py` (6/6), `tests/python/test_height_source.py` (20/20), `tests/python/test_pck_packs.py` (5/5), `tests/python/test_export_presets.py` (7/7), `BuildingDetailTests` (7/7), full Python suite (`1,171/1,171`), C# suite (`5,830/5,830`).
- Live GPU captures on `--theatre earth-globe` (`spitfire-mk9`, daylight UTC, `UTM30=0/0.00MiB`, 0 Godot errors / 0 missing-palette warnings):
  - **Singapore Downtown** (`1.295, 103.852`): dense `tropical_colonial` clay-tile/zinc buildings, street grid, tree-lined boulevards, waterfront (after fixing `HeightAtLatLon` radian bug; before fix only 3 buildings + harbour bridge peeked above `-10 m` sea).
  - **Singapore Seletar / Johor Strait** (`1.416, 103.868`): forested tropical islands and coastal buildings across the strait.
  - **Manila Bay / Intramuros** (`14.595, 120.98`): dense colonial blocks, avenues, Rizal Park tropical canopy, Manila Bay shoreline, distant horizon L2 blocks.
  - **Pearl Harbor / Oahu** (`21.355, -157.955`): `hawaii_1941` buildings, Ford Island causeway/bridge, Ko'olau mountain backdrop, clear airfields.
  - **Guadalcanal / Henderson Field** (`-9.425, 160.015`, facing inland): `pacific_island` buildings, roads, tropical rainforest, clear Henderson Field.
- Resolves the pending ADR-0078 documentation link warning (`../specs/0210-pacific-structures.md`).

## Known Limitations / Follow-ups

- `singapore-1942`, `manila-1942`, and `pearl-harbor-1942` have no authored hero landmarks (`landmarks.toml`) yet; all bridges and notable structures use generic era-filtered OSM records.
- `build_structures.py` labels outlying districts far from OSM `place=city` nodes as `farmhouse`/`barn` archetypes (still rendered with each zone's tropical/colonial/Hawaii palette).
- `midway-1942` and `iwo-jima-1942` have sparse modern OSM footprints (`62` and `155` kept buildings); WorldCover v200 returns 404 over both tiny atolls (Spec 0209).
