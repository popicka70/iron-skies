# 0211 — Complete Pacific Theatre Scenery Coverage (Remaining 22 Zones, Detail Ortho & Atoll Vegetation Fallback)

- **Status:** done (2027-01-02)
- **ADR:** [ADR-0078](../adr/0078-universal-globe-regional-scenery-mounting.md)
- **Area:** `world`, `structures`, `vegetation`, `terrain`, `mapgen`, `packaging`, `docs`

## Goal

Close the scenery gap across the Pacific Theatre expansion ([Spec 0206](0206-pacific-theatre-sparse-expansion.md),
[Spec 0209](0209-universal-globe-scenery-and-pacific-vegetation.md), [Spec 0210](0210-pacific-structures.md))
so **100%** of shipped Pacific/Solomons start locations (`28/28`) and airfields (`58/58`) have:

1. Non-overlapping native-CRS regional scenery zones mounted on `earth-globe` (`RegionalZoneRegistry.cs`).
2. Non-empty 3D forest bundles (`forests/`), including previously empty WorldCover-404 remote islands
   (`midway-1942`, `iwo-jima-1942`, `truk-1942`, `wake-1942`) via an OpenStreetMap woodland/scrub fallback.
3. Era-filtered 1941–1942 OSM world structures (`structures/`: buildings, roads, railways, bridges)
   passing per-zone and 32-zone cross-region `--registry` checks with `0 issue(s)`.
4. High-resolution `30 m` Sentinel-2 `rgb3600` detail ortho (`pacific-geodetic-detail-1942`) covering all
   32 battlefields.

## Summary of Changes

1. **22 new Pacific regional scenery zones (`RegionalZoneRegistry.cs`, 34 total registered zones):**
   - Added 22 non-overlapping native-UTM zones via `PacificHub(...)`: `okinawa-1942`, `surabaya-1942`,
     `batavia-1942`, `balikpapan-1942`, `kota-bharu-1942`, `kuantan-1942`, `cebu-1942`, `mindanao-1942`,
     `palawan-1942`, `lae-1942`, `dobodura-1942`, `milne-bay-1942`, `kavieng-1942`, `peleliu-1942`,
     `truk-1942`, `eniwetok-1942`, `kwajalein-1942`, `tarawa-1942`, `wake-1942`, `kauai-1942`,
     `maui-1942`, and `hawaii-big-island-1942`.
   - Regression-tested in `RegionalZoneTests.ConcretePacificZonesDoNotOverlapAndCoverAllPacificStartLocationsAndAirfields`:
     asserts `32` concrete non-overlapping Pacific/Solomons zones covering `58/58` Pacific airfields and
     `28/28` Pacific start locations with `DistanceToZoneKm == 0.0`.
2. **OSM vegetation fallback for WorldCover-404 remote Pacific islands (`tools/build_zone_forests.py`):**
   - When ESA WorldCover 10 m v200 returns 404 for all overlapping 3°×3° tiles (`midway-1942`,
     `iwo-jima-1942`, `truk-1942`, `wake-1942`), automatically resolves the zone's locked Geofabrik PBF
     from `theatres/<zone>/structures.lock.json` and rasterizes OSM `natural=wood|scrub|heath|mangrove`,
     `natural=wetland` (`wetland=mangrove|swamp`), and `landuse=forest|orchard` polygons into the standard
     `ISF1` tile format and `canopy.png.bin` with ODbL 1.0 attribution (`manifest.json` & `LICENSE-DATA.txt`).
   - Added `--only-missing` and repeatable `--zone` flags; extended `theatres/pacific-1942/forest_zones.json`
     to `31` zones (`32` total with `solomons-1942`).
3. **22 new Pacific OSM structure configs & snapped-bounds non-overlap guard:**
   - Added `theatres/<zone>/structures.{toml,lock.json}` for all 22 new zones and registered all `32`
     regions in `theatres/pacific-structures-regions.toml`.
   - Trimmed `cebu-1942` east bound (`40000`) and `dobodura-1942` west bound (`-48000`) so outward
     8 km grid-snapped `bounds_m` never overlap adjacent `leyte-1942` or `port-moresby-1942`, and added
     a WGS84 snapped-bounds non-overlap assertion in `tests/python/test_pacific_structures.py`.
   - Regenerated `game/export_presets.cfg` via `tools/gen_export_presets.py` so Minimal exports exclude
     all 22 new zone directories.
4. **30 m detail ortho expansion (`pacific-geodetic-detail-1942`):**
   - Added `22` new `detailBattlefields` entries to `theatres/pacific-1942/pacific_pages_config.json`
     (`32` total, `80` land-bearing `0.5°` cells) and added `--detail-only` to `tools/build_pacific_terrain.py`.
   - Built `51` new `rgb3600` detail cells (`29` cached -> `80` total, `39.38 MiB`, `0` empty).

## Built & Validated Totals (32 Pacific & Solomons Zones)

All `32` bundles are generated out-of-git under `game/assets/terrain/<zone>/{forests,structures}/` and
validated with `check_structures.py --registry theatres/pacific-structures-regions.toml`
(`32 region(s), 0 shared cell(s), 0 shared block(s), 0 duplicate object id issue(s)`).

| Metric | Spec 0209/0210 (10 zones) | Spec 0211 Total (32 zones) |
| --- | ---: | ---: |
| Concrete Pacific/Solomons zones | 10 (2 empty forests) | **32 (0 empty forests)** |
| Covered Pacific start locations | 20 full / 2 partial / 6 unpopulated | **28 / 28 (100%)** |
| Covered Pacific airfields | 32 full / 2 partial / 24 unpopulated | **58 / 58 (100%)** |
| Forest tiles / polygons / size | 1,006 tiles / 64,566 polys / 19.08 MiB | **2,077 tiles / 167,602 polys / 49.36 MiB** |
| Structure cells / blocks | 12,350 cells / 1,462 blocks | **32,714 cells / 3,658 blocks** |
| Structure records / meshes / lines | 4,301,590 / 10,549 / 501,328 | **10,751,197 / 20,404 / 1,444,726** |
| Structure bundle size (`pacific-structures`) | 144.46 MiB | **364.07 MiB** (`368.8 MiB` PCK raw) |
| Detail `rgb3600` ortho cells | 29 cells (15.01 MiB) | **80 cells (39.38 MiB)** |
| `world-pacific-visual` PCK raw | ~1.20 GiB | **1,246.7 MiB** (single PCK, `< 1.85 GB` cap) |

### New / Updated Zone Highlights

| Zone | CRS | Forest source | F.Tiles | F.Polys | S.Cells | Records | Lines | S.MiB |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `midway-1942` (forests added) | `EPSG:32601` | OSM fallback | 4 | 20 | 4 | 78 | 30 | 0.01 |
| `iwo-jima-1942` (forests added) | `EPSG:32654` | OSM fallback | 4 | 12 | 8 | 172 | 36 | 0.01 |
| `okinawa-1942` | `EPSG:32652` | WorldCover | 30 | 1,865 | 494 | 183,077 | 52,108 | 8.21 |
| `surabaya-1942` | `EPSG:32749` | WorldCover | 33 | 16,160 | 1,188 | 1,569,441 | 144,163 | 47.54 |
| `batavia-1942` | `EPSG:32748` | WorldCover | 32 | 16,493 | 1,080 | 3,067,672 | 450,217 | 94.09 |
| `balikpapan-1942` | `EPSG:32750` | WorldCover | 39 | 1,862 | 667 | 206,067 | 20,330 | 7.13 |
| `kota-bharu-1942` | `EPSG:32648` | WorldCover | 58 | 3,102 | 981 | 15,969 | 47,965 | 2.92 |
| `kuantan-1942` | `EPSG:32648` | WorldCover | 70 | 2,896 | 918 | 14,627 | 25,626 | 1.75 |
| `cebu-1942` | `EPSG:32651` | WorldCover | 87 | 3,753 | 1,822 | 175,806 | 42,665 | 7.99 |
| `mindanao-1942` | `EPSG:32651` | WorldCover | 287 | 25,048 | 9,414 | 1,003,209 | 148,336 | 40.61 |
| `palawan-1942` | `EPSG:32650` | WorldCover | 32 | 898 | 543 | 48,956 | 6,524 | 1.80 |
| `lae-1942` | `EPSG:32755` | WorldCover | 86 | 5,830 | 683 | 5,849 | 4,435 | 0.67 |
| `dobodura-1942` | `EPSG:32755` | WorldCover | 45 | 902 | 490 | 22,343 | 1,949 | 0.70 |
| `milne-bay-1942` | `EPSG:32756` | WorldCover | 42 | 666 | 307 | 5,195 | 1,212 | 0.26 |
| `kavieng-1942` | `EPSG:32756` | WorldCover | 25 | 237 | 119 | 2,272 | 519 | 0.13 |
| `peleliu-1942` | `EPSG:32653` | WorldCover | 15 | 273 | 95 | 4,297 | 457 | 0.21 |
| `truk-1942` | `EPSG:32656` | OSM fallback | 14 | 80 | 75 | 8,981 | 173 | 0.29 |
| `eniwetok-1942` | `EPSG:32658` | WorldCover | 8 | 103 | 7 | 234 | 11 | 0.01 |
| `kwajalein-1942` | `EPSG:32658` | WorldCover | 25 | 161 | 30 | 2,819 | 117 | 0.11 |
| `tarawa-1942` | `EPSG:32659` | WorldCover | 12 | 386 | 47 | 14,338 | 255 | 0.46 |
| `wake-1942` | `EPSG:32658` | OSM fallback | 4 | 12 | 7 | 158 | 42 | 0.01 |
| `kauai-1942` | `EPSG:32604` | WorldCover | 15 | 1,572 | 186 | 7,237 | 2,828 | 0.48 |
| `maui-1942` | `EPSG:32604` | WorldCover | 39 | 6,542 | 366 | 20,672 | 4,096 | 1.13 |
| `hawaii-big-island-1942` | `EPSG:32605` | WorldCover | 65 | 14,163 | 845 | 70,388 | 9,524 | 3.09 |

## Verification

- Unit tests: `RegionalZoneTests` (`9/9`, incl. `ConcretePacificZonesDoNotOverlapAndCoverAllPacificStartLocationsAndAirfields`),
  `test_zone_forests.py` (`3/3`, incl. OSM vegetation fallback), `test_pacific_structures.py` (`6/6`, incl. snapped-bounds
  non-overlap across all 32 regions), `test_pacific_terrain.py` (`9/9`), `test_export_presets.py` (`7/7`), `test_pck_packs.py` (`5/5`).
- `check_structures.py --registry theatres/pacific-structures-regions.toml`: `32 region(s), 0 shared cell(s), 0 shared block(s), 0 duplicate object id issue(s)`.
- `--universal-globe-transit-check`: `roundTripMax=4.693E-010m tangDist@320km=0.1256% result=PASS`, `UTM calls in UniversalTangent mode=0`.
- Live GPU captures on `--theatre earth-globe` (`spitfire-mk9`, `installed=34 total=34`, `0` Godot errors):
  - **Okinawa (`city-okinawa-naha`)**: harbor piers, dense `pacific_island` buildings/streets, WorldCover forest ridges, 30 m detail ortho.
  - **Surabaya (`city-surabaya-strait`)**: Tanjung Perak harbor, sprawling `tropical_colonial` city grid, tropical coastal trees, Madura Strait.
  - **Truk Lagoon (`truk-1942`)**: OSM-fallback tropical forest canopy & mangroves seated flush on volcanic slopes.
  - **Midway Atoll (`city-midway-atoll`)**: OSM-fallback coral-atoll trees + `hawaii_1941` barracks (previously 0 forest tiles).
  - **Iwo Jima (`iwo-jima-1942`)**: OSM-fallback coastal woodland/scrub on volcanic slopes (previously 0 forest tiles).

## Known Remaining Non-Hub Scope

- Off-hub broad landmasses without shipped airfields/starts (e.g. Taiwan, Sumatra, Sulawesi, Timor,
  Johnston Atoll) remain geodetic terrain + Sentinel-2 ortho only.
- Authored 3D Pacific hero landmarks (`landmarks.toml` / custom GLBs) and universal-globe inland
  vector waterway bundles (`SupportsWaterways`) remain separate future specs.
