# ADR-0074 — Multi-Region Round-Earth Globe Theatres and the Solomon Islands

- **Status:** Accepted (partially superseded by [ADR-0076](0076-single-universal-round-earth-globe.md) for global coordinate framing; retains regional `EPSG:32757` scenery zone and Solomon Islands nature/sea/weather decisions)
- **Date:** 2026-12-31
- **Extends:** [ADR-0014](0014-round-earth-world.md) (Round-Earth `--globe`), [ADR-0013](0013-content-distribution.md) (Out-of-git content packs), [ADR-0022](0022-continental-multi-runway-airfields.md) (Airfields), [ADR-0041](0041-living-weather-and-cloud-light.md) (Living weather), [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) (Vegetation & canopy), [ADR-0070](0070-photoreal-rocky-mountains-and-alpine-cliffs.md) (Mountain lithology & treeline)

## Context

`--globe` (ADR-0014) runs flight dynamics, combat, and navigation in WGS84 ECEF, but its raster/vector local tangent frame was previously bound to a single European region:

1. `GlobeGeodesy` hardcoded extended UTM Zone 30N (`EPSG:32630`, central meridian `-3° E`, valid only within `±55°` longitude).
2. `GlobeDatum` loaded only `egm2008-europe.gz` (`-50..+50° E, 24.92..72.0° N`) and threw outside Europe.
3. `GeodeticTerrain` and `GeodeticImagery` loaded only `europe-geodetic-1944` and `europe-geodetic-detail-1944`.
4. Terrain shaders, forest species, ground clutter, water optics, and weather climatology/synoptics assumed Northern Hemisphere European/North African latitudes (e.g., `arid_lat = 1.0 - smoothstep(36.8, 37.6, gd_lat)` classified the entire Southern Hemisphere as Sahara desert, sea shading used cold North Atlantic hues, and `SynopticFieldModel` used Northern Hemisphere CCW Low rotation everywhere).

Adding the **Solomon Islands** (`5°–12° S, 154°–163° E`, South Pacific — ~160° east of Europe in the Southern Hemisphere, where EGM2008 geoid undulation reaches `+62..+74 m`) requires generalizing the `--globe` stack to support multiple independent round-Earth theatres worldwide without breaking European/Normandy invariance.

## Decision

1. **Per-theatre Transverse Mercator projection (`GlobeProjection`):** Parameterize `GlobeGeodesy` and `AirfieldCatalog.Wgs84Projection` by a `GlobeProjection` value (`Crs`, `CentralMeridianDeg`, `FalseEasting`, `FalseNorthing`), defaulting to `EuropeUtm30N` (`EPSG:32630`, `-3° E`, `FE=500,000`, `FN=0`) and adding `SolomonsUtm57S` (`EPSG:32757`, `+159° E`, `FE=500,000`, `FN=10,000,000`). All existing Europe/Normandy code paths and tests remain bit-identical.
2. **Per-theatre EGM2008 geoid crops (`GlobeDatum`):** Retain `egm2008-europe.gz` and its pinned SHA-256 unchanged; support additional compact delta-encoded EGM2008 crops with explicit grid bounds (e.g. `egm2008-solomons.gz` covering `150..166° E, -15..-2° S` from NGA `us_nga_egm08_25.tif`).
3. **Globe-native theatre packaging (ADR-0013 compliant):** Non-European globe theatres (starting with `solomons-1942`) commit only lightweight metadata (`meta.json`, `theatre.toml`, `LICENSE-DATA.txt`, `egm2008-*.gz`, starts/airfields/climate/situations) and stream local/pack-distributed geodetic terrain (`solomons-geodetic-1942`), 30 m detail imagery (`solomons-geodetic-detail-1942`), and satellite-fused forests (`solomons-1942/forests/`), keeping zero binary terrain bundles in Git.
4. **Latitude- & theatre-aware tropical nature, sea, and weather:**
   - **Nature:** Add `ForestRegion.TropicalPacific` with 4 evergreen procedural tropical tree archetypes (`CoconutPalm`, `TropicalEmergent`, `TropicalCanopy`, `TropicalMangrove`) with zero autumn/winter leaf drop; fix Southern Hemisphere `arid_lat` leakage in `terrain_common.gdshaderinc` and `GroundClutterRing`; add `tropical_lat` lush jungle floor, coral-sand beaches, zero tropical snowline, volcanic basalt mountain lithology (`solomons-volcanic`), and tropical peak-reaching treeline (`> 3,200 m`).
   - **Sea:** Add `tropical_sea` regional ocean optics in `water_plane.gdshader` and `river.gdshader` (deep cobalt Pacific pelagic water, luminous turquoise/aquamarine coral reef lagoons & shoals, extended shallow clarity, and crisp reef surf) while remaining strictly `0.0` (bit-identical) in Europe and North Africa.
   - **Weather & Solar Time:** Add South Pacific ERA5-grounded climate stations (`honiara`, `munda`, `buka`, zone `tropical_pacific`), zone-gated tropical weather situations (`tropical-trades`, `tropical-squalls`, `equatorial-monsoon`, `volcanic-cloud-cap`), curated presets (`solomons-trade-winds`, `solomons-tropical-squalls`), Southern Hemisphere Coriolis rotation in `SynopticFieldModel` (`CenterLatDeg < 0`), and longitude-aware default solar time so launching without `--time-of-day` in UTC+11 starts in tropical daylight rather than midnight.

## Alternatives Considered

- **Single global equirectangular / cubemap terrain mesh:** Rejected because existing terrain chunks, structures, forests, airfields, and obstacle queries rely on conformal local metric grids; per-theatre UTM zones preserve sub-0.2% metric conformity and reuse the entire streaming/rendering stack with minimal risk.
- **Zero geoid undulation (`N = 0`) outside Europe:** Rejected (violates ADR-0014): in the Solomon Islands EGM2008 `N` is `+62..+74 m`, so `N = 0` would displace sea level and GLO-90 orthometric island elevations by ~70 m.

## Consequences

- Any future WW2/WW1 theatre anywhere on Earth (Midway, Okinawa, Burma, Coral Sea, Arctic) can follow the exact `solomons-1942` template (one UTM zone + compact EGM2008 crop + geodetic pack + regional biome/sea/climate data).
- `Europe` and `Normandy` flat and `--globe` modes remain 100% bit-identical (`0` golden drift, `0` wire-protocol breaks).
- Clean clones without the local `solomons-geodetic-1942` pack still pass all unit tests and gracefully show the theatre as requiring its terrain pack in the Launcher.
