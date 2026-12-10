# European Summer Aerial Ground Detail Research

**Status:** Complete · **Updated:** 2026-12-10 · **Owner:** world/terrain (`feature/europe-aerial-ground-detail-research`)

This study audits open-licensed European national orthophoto services, collects a verified summer (`leaf-on`, `0.50–1.00 m/px`) reference dataset outside git (`~/.cache/iron-skies/europe-aerial-samples/`), diagnoses why Iron Skies' low-altitude terrain currently looks upscaled outside the Normandy airfield sample, and defines a two-tier Phase 2 implementation plan.

---

## 1. Why Low-Altitude Terrain Currently Looks Upscaled

Inspection of [`game/assets/shaders/terrain_common.gdshaderinc`](../../game/assets/shaders/terrain_common.gdshaderinc), [`game/scripts/World/TerrainWorld.cs`](../../game/scripts/World/TerrainWorld.cs), [`game/scripts/World/GeodeticImagery.cs`](../../game/scripts/World/GeodeticImagery.cs), [`docs/architecture/ortho-sources.md`](../architecture/ortho-sources.md), and [`docs/architecture/terrain-and-maps.md`](../architecture/terrain-and-maps.md) shows the exact resolution gap:

1. **Macro base & regional tiers are 30–120 m/px (or coarser):**
   - **Planar path (`terrain_common.gdshaderinc` L428–L456):**
     - `ortho_tex`: continental Blue Marble / base (`4096²` across `4,000 km`, ~`976 m/px`; `8192²` ~`488 m/px`).
     - `mid_tex`: optional `400 km` regional Sentinel-2 inset (`~98 m/px`).
     - `detail_tex`: streamed `192 km` `3×3` Sentinel-2 `S2MSI_L3__MCQ` (`2024/Q3`) ring — `120 m/px` across continental Europe (`1,884` tiles) and `30 m/px` around the 17 mountain ranges and Rhine demo (`159` tiles), with the runtime stitching atlas capped at `60 m` minimum spacing (`29.4 MiB` RGB / `39.2 MiB` with mips).
     - `local_tex`: `10 m/px` only inside the `40 km` Normandy airfield sample (`normandy-1944`).
   - **Globe path (`geo_photo` in `terrain_common.gdshaderinc` L410–L427):**
     - `geo_wide_tex` (`225 px/deg`), `geo_near_tex` (`900 px/deg`, ~`124 m/px` N–S), and optional `geo_detail_tex` (`3,600 px/deg`, ~`31 m/px` N–S built by [`tools/build_globe_detail_ortho.py`](../../tools/build_globe_detail_ortho.py)).
2. **Close-range ground shader detail is only 2-octave scalar `value_noise`:**
   - Inside `terrain_common.gdshaderinc` L621–L631 (outside resolved `forest_pages` tree crowns), low-altitude surface detail consists solely of:
     - `value_noise(world_pos.xz * 0.25)` (`4.0 m` cell, `±5%` brightness, fading out over `1–16 m²` pixel footprint), and
     - `value_noise(world_pos.xz * 1.7)` (`~0.59 m` cell, `±2%` brightness, fading out over `0.025–0.35 m²`).
   - There is **no** photographic micro-albedo/chroma texture, **no** tangent-space micro-normal perturbation on lowlands/farmland/forest floors (`TERRAIN_ROCK_SURFACE` early-outs below `1,200 m` MSL and `< 12.8°` slope at L777, and `terrain_lowland.gdshader` omits rock textures completely), and **no** biome-driven roughness variation.
3. **Visual consequence at 50–1,500 m AGL:**
   - Each `30–120 m` Sentinel-2 pixel stretches across dozens of screen pixels as a soft colour blob, overlaid only by faint isotropic `value_noise` blotches. Even where `forest_pages` and OSM structures exist, the underlying ground between trees and buildings lacks field-furrow, meadow, hedgerow-verge, heath, scree, or Mediterranean scrub micro-structure.

---

## 2. Verified Open European Orthophoto Portal Matrix

All portals below were probed directly over anonymous HTTPS using the generic User-Agent:

```text
IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)
```

### 2.1 Accepted Portals (Anonymous HTTPS, Zero-Key, Commercially Compatible Open Licences)

| Country / Coverage | Portal & Layer | Endpoint | CRS Tested | Native GSD | Seasonality (Verified) | Licence | Mandatory Attribution |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **France** (Normandy, Brittany, Loire, Provence, Ardennes, Pyrenees, Coast) | IGN Géoplateforme (`ORTHOIMAGERY.ORTHOPHOTOS`) | `https://data.geopf.fr/wms-r/wms` | `EPSG:3857` | `0.20–0.50 m` | **Summer leaf-on** (crisp foliage, dry Provençal scrub) | **Etalab Licence Ouverte 2.0** | `IGN - Géoplateforme (BD ORTHO), Licence Ouverte 2.0` |
| **Netherlands** (`low-countries-1944`) | PDOK Luchtfoto (`2024_ortho25`) | `https://service.pdok.nl/hwh/luchtfotorgb/wms/v1_0` | `EPSG:3857` (also `28992`, `4326`, `25831`, `25832`) | `0.25 m` | **Summer leaf-on** (`green_excess=+9.77` on Veluwe; `Actueel_orthoHR` / `2021_orthoHR` are spring leaf-off) | **CC BY 4.0** | `Beeldmateriaal.nl / PDOK (Luchtfoto 2024 25cm RGB), CC BY 4.0` |
| **Germany — NRW** (`rhine-ruhr-1944`) | Geobasis NRW (`nw_dop_rgb`) | `https://www.wms.nrw.de/geobasis/wms_nw_dop` | `EPSG:3857`, `EPSG:25832` | `0.20 m` | Mixed by flight district: **Summer leaf-on** in Lower Rhine & Sauerland (`g_ex=+4.2..+4.5`); Eifel (`50.56°N`) is spring leaf-off | **`dl-de/zero-2-0`** | None required (`Geobasis NRW (Bezirksregierung Köln), dl-de/zero-2-0` optional) |
| **Germany — Bavaria** (`germany-south-austria-1944`, `germany-central-1944`) | Bayerische Vermessungsverwaltung (`by_dop20c`) | `https://geoservices.bayern.de/od/wms/dop/v1/dop20` | `EPSG:3857`, `EPSG:25832`, `EPSG:4326` | `0.20 m` | **Summer leaf-on** (alpine pastures, Bavarian Forest, Franconia) | **CC BY 4.0** | `Datenquelle: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, CC BY 4.0` |
| **Germany — Brandenburg/Berlin** (`germany-north-1944`) | LGB Brandenburg (`bebb_dop20c`) | `https://isk.geobasis-bb.de/mapproxy/dop20c/service/wms` | `EPSG:3857` | `0.20 m` | Mostly **summer leaf-on** (Schorfheide); occasional flight-strip seasonality seam requires per-tile screening | **`dl-de/by-2-0`** | `© GeoBasis-DE/LGB, dl-de/by-2-0` |
| **Czechia** (`czechia-1944`) | ČÚZK Ortofoto ČR (`0`) | `https://ags.cuzk.cz/arcgis1/services/ORTOFOTO_WM/MapServer/WMSServer` | `EPSG:3857`, `EPSG:4326`, `CRS:84` | `0.125–0.20 m` | **Summer leaf-on** (Polabí, South Moravia, Bohemia) | **CC BY 4.0** | `ČÚZK – Ortofoto ČR, CC BY 4.0` |
| **Poland** (`poland-west-1944`, `poland-east-1944`) | GUGiK Geoportal (`StandardResolution`, layer `Raster`) | `https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution` | `EPSG:4326` (`lat,lon` order in WMS 1.3.0), `EPSG:2180` | `0.25–0.50 m` | **Summer leaf-on** (`green_excess=+9.21` in Wielkopolska; `HighResolution` is often spring leaf-off) | **Polish Open Data** (*Prawo geodezyjne i kartograficzne* 2020, fee-free, commercial reuse permitted) | `Źródło danych: Geoportal.gov.pl / GUGiK` |
| **Switzerland** (`switzerland-1944`, `alps-1944`) | swisstopo (`ch.swisstopo.swissimage`) | `https://wms.geo.admin.ch/` | `EPSG:3857`, `EPSG:2056`, `EPSG:4326` | `0.10–0.25 m` | **Summer leaf-on** (snow-free alpine valleys, summer pastures, scree ridges) | **swisstopo OGD** (commercial reuse allowed with attribution) | `© swisstopo (SWISSIMAGE)` |
| **Spain** (`iberia-central-1944`, `pyrenees-1944`) | IGN Spain PNOA (`OI.OrthoimageCoverage`) | `https://www.ign.es/wms-inspire/pnoa-ma` | `EPSG:3857`, `EPSG:4326` | `0.25–0.50 m` | **Summer** (dry Mediterranean hills, olive groves, scrub) | **CC BY 4.0** | `PNOA cedido por © Instituto Geográfico Nacional (scne.es), CC BY 4.0` |
| **Europe macro comparison** | Copernicus Sentinel-2 `S2MSI_L3__MCQ` (`2024/Q3`) | `https://data.source.coop/tge-labs/sentinel-2-quarterly-cloudless-mosaics` | UTM MGRS COG | `10 m` | **Q3 Summer (Jul–Sep 2024)** cloudless composite | **Copernicus terms** | `Contains modified Copernicus Sentinel data 2017-2025 (ESA S2MSI_L3__MCQ, mirrored by Taylor Geospatial Engine)` |

**Rate-limit / polite-fetch notes:** Sequential requests with `0.2 s` inter-request delay and 30 s timeout succeeded `30/30` with zero HTTP `429` or `503` responses. `tools/fetch_europe_aerial_samples.py` uses `GET` WMS 1.3.0 `GetMap` (`1024×1024`), validates `image/*` `Content-Type` and RGB variance (`max(std) > 5.0`), and retries transient errors up to 3 times.

### 2.2 Probed & Rejected Portals (Documented Exclusions)

| Portal | Endpoint Probed | Reason Rejected |
| --- | --- | --- |
| **Austria — basemap.at** (`bmaporthofoto30cm`) | `https://mapsneu.wien.gv.at/basemap/1.0.0/WMTSCapabilities.xml` | `CC BY 4.0`, *but* visual inspection confirmed faint white `"2025"` text watermarks baked every `256 px` across tiles. |
| **Belgium — Flanders** (`OMWRGBMRVL`) | `https://geo.api.vlaanderen.be/OMWRGBMRVL/wms` | Capabilities explicitly label layer `winteropnamen` (winter leaf-off). |
| **Belgium — Wallonia** (`ORTHO_LAST`) | `https://geoservices.wallonie.be/arcgis/services/IMAGERIE/ORTHO_LAST/MapServer/WMSServer` | `CC BY 4.0`, *but* visual inspection of Ardennes probe confirmed early-spring leaf-off trees (`g_ex = -9.97`). |
| **Denmark — Dataforsyningen** | — | `CC BY 4.0`, *but* strictly requires an account token (`apikey`), not anonymous HTTPS. |
| **Norway — Kartverket** (`Norge i bilder`) | `https://wms.geonorge.no/skwms1/wms.nib` | Returned OGC service exception (requires partner/authenticated access for high-res orthophotos). |
| **Finland — NLS** | `https://avoin-karttakuva.maanmittauslaitos.fi/avoin/wmts/1.0.0/WMTSCapabilities.xml` | Returned `HTTP 401 Unauthorized` (API key required). |
| **Italy — PCN / Regione Toscana** | `http://wms.pcn.minambiente.it/ogc?...` | Mixed/legacy AGEA blocks carry NC-ND / view-only restrictions on bulk raster reuse. |

---

## 3. Collected Summer Reference Dataset

Generated by [`tools/fetch_europe_aerial_samples.py`](../../tools/fetch_europe_aerial_samples.py) and stored outside git at:

- **Images:** `/home/pavel/.cache/iron-skies/europe-aerial-samples/images/*.jpg` (`30` × `1024×1024` RGB JPEG, `7,341.4 KiB` / `7.17 MiB` total)
- **Provenance manifest:** `/home/pavel/.cache/iron-skies/europe-aerial-samples/manifest.json`
- **Coverage:** **30 samples**, **9 open portals**, **19 theatre regions**, **14 biome tags** (`0.50–1.00 m/px` GSD)

### 3.1 Sample Inventory

| # | Sample ID | Region ID | Biome | Location | Lat, Lon | GSD | Size | Portal | RGB Mean | RGB Std |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 01 | `normandy_villers_bocage` | `normandy-1944` | `bocage_hedgerows` | Villers-Bocage countryside, Calvados, France | 49.0730, -0.6650 | 0.50 m | 218.5 KiB | `fr_ign` | `[110.8, 119.4, 108.5]` | `[51.0, 46.3, 40.3]` |
| 02 | `normandy_bayeux_pastures` | `normandy-1944` | `bocage_hedgerows` | South of Bayeux rural pastures, Calvados, France | 49.2420, -0.7300 | 0.75 m | 187.8 KiB | `fr_ign` | `[97.1, 106.2, 98.9]` | `[43.8, 37.6, 30.5]` |
| 03 | `cotentin_carentan_marshes` | `seine-cotentin-1944` | `wet_meadow_hedgerows` | Carentan-Baupte marsh meadows, Manche, France | 49.2950, -1.3200 | 1.00 m | 210.5 KiB | `fr_ign` | `[108.6, 113.1, 96.3]` | `[48.6, 42.2, 39.6]` |
| 04 | `brittany_fougeres_bocage` | `brittany-1944` | `bocage_hedgerows` | Louvigné-du-Désert bocage, Ille-et-Vilaine, France | 48.4750, -1.1150 | 0.75 m | 173.4 KiB | `fr_ign` | `[89.8, 96.6, 89.4]` | `[37.1, 29.2, 25.7]` |
| 05 | `nl_flevoland_polder` | `low-countries-1944` | `polder_farmland` | Noordoostpolder rectilinear fields, Flevoland, NL | 52.6850, 5.7900 | 1.00 m | 179.2 KiB | `nl_pdok_2024` | `[131.1, 144.9, 119.7]` | `[45.4, 27.1, 25.0]` |
| 06 | `nl_zeeland_polders` | `low-countries-1944` | `polder_farmland` | Zuid-Beveland polders and dikes, Zeeland, NL | 51.4950, 3.8450 | 0.75 m | 210.5 KiB | `nl_pdok_2024` | `[121.0, 141.4, 121.2]` | `[49.1, 32.6, 28.2]` |
| 07 | `nl_friesland_meadows` | `low-countries-1944` | `polder_farmland` | Friesland wet meadows and canals, NL | 53.0450, 5.7150 | 0.75 m | 174.1 KiB | `nl_pdok_2024` | `[107.5, 132.1, 112.8]` | `[15.1, 9.4, 8.3]` |
| 08 | `cz_polabi_strip_fields` | `czechia-1944` | `open_grain_fields` | Polabí lowland near Poděbrady, Czechia | 50.1650, 15.1450 | 1.00 m | 116.0 KiB | `cz_cuzk` | `[91.9, 105.8, 89.4]` | `[12.4, 12.7, 10.0]` |
| 09 | `cz_south_moravia_fields` | `czechia-1944` | `open_grain_fields` | South Moravia cropland near Hustopeče, Czechia | 48.9550, 16.7550 | 1.00 m | 323.4 KiB | `cz_cuzk` | `[78.5, 87.5, 71.5]` | `[38.1, 29.6, 28.9]` |
| 10 | `pl_wielkopolska_grain` | `poland-west-1944` | `open_grain_fields` | Wielkopolska grain/rapeseed near Kostrzyn, Poland | 52.3500, 17.2000 | 1.00 m | 100.8 KiB | `pl_gugik` | `[99.6, 112.1, 84.9]` | `[55.6, 44.8, 36.9]` |
| 11 | `pl_lublin_strip_plots` | `poland-east-1944` | `open_grain_fields` | Lublin upland strip plots near Puławy, Poland | 51.3500, 22.1500 | 1.00 m | 220.5 KiB | `pl_gugik` | `[117.0, 125.6, 120.7]` | `[35.7, 28.3, 24.2]` |
| 12 | `fr_beauce_loire_grain` | `loire-1944` | `open_grain_fields` | Beauce open grain plain near Châteaudun, France | 48.0950, 1.3850 | 1.00 m | 177.7 KiB | `fr_ign` | `[119.9, 124.9, 107.2]` | `[43.6, 42.0, 31.1]` |
| 13 | `nl_veluwe_heath_wood` | `low-countries-1944` | `heath_forest_clearing` | Veluwe heathland and pine-oak woodland, NL | 52.1650, 5.8350 | 0.75 m | 192.9 KiB | `nl_pdok_2024` | `[86.2, 101.1, 91.1]` | `[11.7, 9.3, 7.5]` |
| 14 | `de_bb_schorfheide_forest` | `germany-north-1944` | `forest_clearings` | Schorfheide pine/beech forest, Brandenburg, DE | 52.9350, 13.6950 | 0.75 m | 451.3 KiB | `de_brandenburg` | `[66.7, 79.8, 81.1]` | `[27.2, 24.5, 18.9]` |
| 15 | `de_nrw_niederrhein_fields` | `rhine-ruhr-1944` | `hedgerow_farmland` | Lower Rhine pastures and woodlot near Xanten, DE | 51.6800, 6.3200 | 0.75 m | 173.4 KiB | `de_nrw` | `[114.7, 128.1, 114.8]` | `[48.2, 32.2, 30.7]` |
| 16 | `de_by_bavarian_forest` | `germany-central-1944` | `forest_clearings` | Bavarian Forest conifer clearings, Bodenmais, DE | 49.0850, 13.1850 | 0.75 m | 264.0 KiB | `de_bayern` | `[69.3, 75.0, 68.1]` | `[28.3, 26.2, 19.2]` |
| 17 | `fr_ardennes_meuse_woods` | `champagne-lorraine-1944` | `forest_clearings` | French Ardennes broadleaf plateau, Revin, France | 49.9350, 4.6850 | 0.75 m | 381.1 KiB | `fr_ign` | `[64.6, 74.3, 63.6]` | `[29.9, 33.9, 25.3]` |
| 18 | `ch_haslital_alpine_valley` | `switzerland-1944` | `alpine_valley_pastures` | Haslital/Gadmental steep forest & rock, CH | 46.7250, 8.2750 | 0.50 m | 374.5 KiB | `ch_swisstopo` | `[60.4, 66.9, 57.6]` | `[38.4, 40.0, 34.4]` |
| 19 | `ch_engadin_scree_rock` | `alps-1944` | `alpine_rock_scree` | Upper Engadin scree and moraine, Julier, CH | 46.4720, 9.7280 | 0.50 m | 399.9 KiB | `ch_swisstopo` | `[120.8, 122.0, 100.3]` | `[39.3, 35.8, 37.1]` |
| 20 | `ch_emmental_upland_pastures` | `switzerland-1944` | `alpine_valley_pastures` | Emmental upland meadows & spruce ridges, CH | 46.9450, 7.9450 | 0.75 m | 372.1 KiB | `ch_swisstopo` | `[81.7, 92.0, 70.8]` | `[38.5, 43.7, 33.0]` |
| 21 | `de_by_karwendel_foothills` | `germany-south-austria-1944` | `alpine_valley_pastures` | Jachenau / Karwendel valley pastures, Bavaria, DE | 47.6150, 11.4350 | 0.50 m | 246.2 KiB | `de_bayern` | `[59.5, 71.7, 53.2]` | `[28.5, 25.5, 17.1]` |
| 22 | `fr_provence_luberon_scrub` | `provence-1944` | `mediterranean_hills_scrub` | Luberon limestone hills & garrigue, Provence, FR | 43.8050, 5.3650 | 0.50 m | 236.3 KiB | `fr_ign` | `[53.6, 69.4, 61.5]` | `[15.9, 14.5, 14.3]` |
| 23 | `fr_alpilles_olives` | `provence-1944` | `mediterranean_orchards` | Alpilles scrub and olive groves, Eygalières, FR | 43.7550, 4.9550 | 0.50 m | 308.4 KiB | `fr_ign` | `[108.0, 109.1, 104.5]` | `[53.2, 45.1, 41.2]` |
| 24 | `es_castile_olives_hills` | `iberia-central-1944` | `mediterranean_dry_hills` | Montes de Toledo dry hills & olive groves, Spain | 39.6850, -4.1950 | 0.75 m | 225.8 KiB | `es_pnoa` | `[154.3, 139.6, 119.0]` | `[21.9, 22.2, 22.8]` |
| 25 | `es_aragon_foothills` | `pyrenees-1944` | `mediterranean_dry_hills` | Somontano de Barbastro dry terraces, Huesca, Spain | 42.1450, -0.1250 | 0.75 m | 213.8 KiB | `es_pnoa` | `[187.0, 170.6, 148.3]` | `[28.6, 24.3, 20.4]` |
| 26 | `fr_somme_estuary_saltmarsh` | `pas-de-calais-1944` | `coastal_dunes_saltmarsh` | Baie de Somme dunes and tidal flats, France | 50.2250, 1.5650 | 0.75 m | 114.6 KiB | `fr_ign` | `[130.6, 148.5, 140.5]` | `[19.0, 11.3, 13.7]` |
| 27 | `nl_texel_dunes_coast` | `low-countries-1944` | `coastal_dunes_saltmarsh` | Texel North Sea sand dunes and wet slacks, NL | 53.0650, 4.7350 | 0.75 m | 313.7 KiB | `nl_pdok_2024` | `[95.1, 104.9, 97.0]` | `[25.1, 19.8, 14.3]` |
| 28 | `fr_normandy_rural_village` | `normandy-1944` | `rural_historic_village` | Balleroy rural stone village & orchards, Normandy | 49.1800, -0.8380 | 0.50 m | 262.5 KiB | `fr_ign` | `[89.1, 100.9, 95.0]` | `[37.3, 35.4, 34.7]` |
| 29 | `de_by_franconia_village` | `germany-central-1944` | `rural_historic_village` | Historic Franconian village at Seinsheim, Bavaria | 49.6410, 10.2210 | 0.50 m | 284.2 KiB | `de_bayern` | `[126.1, 129.7, 106.5]` | `[52.3, 40.9, 38.4]` |
| 30 | `cz_bohemia_village_pond` | `czechia-1944` | `rural_historic_village` | South Bohemian village green & pond, Milevsko, CZ | 49.4150, 14.3450 | 0.50 m | 234.2 KiB | `cz_cuzk` | `[74.8, 89.2, 78.4]` | `[20.8, 20.7, 13.1]` |

### 3.2 Direct Visual Inspection Findings

Direct inspection of 16+ final `1024×1024` images confirmed:
- **True leaf-on summer canopy & crops:** Rich deep greens in Normandy bocage (`normandy_villers_bocage`), Bavarian/Swiss spruce and beech canopies (`de_by_karwendel_foothills`, `ch_haslital_alpine_valley`), French Ardennes (`fr_ardennes_meuse_woods`), Brandenburg (`de_bb_schorfheide_forest`), and Veluwe heath/pine (`nl_veluwe_heath_wood`).
- **Diagnostic micro-patterns missing from Sentinel-2:**
  - *Temperate fields (`nl_flevoland_polder`, `cz_polabi_strip_fields`, `pl_wielkopolska_grain`, `pl_lublin_strip_plots`, `fr_beauce_loire_grain`):* tractor tramlines, plough/harvest furrows, soil moisture mottling, narrow grass verges, and hedgerow shadow bands at `1–6 m` scales.
  - *Mediterranean (`es_castile_olives_hills`, `fr_provence_luberon_scrub`):* dotted olive/almond grid orchards on pale ochre soil, eroded limestone outcrop bands, and scrub garrigue texture.
  - *Alpine & Coastal (`ch_engadin_scree_rock`, `nl_texel_dunes_coast`, `fr_somme_estuary_saltmarsh`):* sorted talus/scree aprons, wind-sculpted dune hollows, and dendritic tidal mud-ripple channels.
  - *Historic rural fabric (`fr_normandy_rural_village`, `de_by_franconia_village`, `cz_bohemia_village_pond`):* slate vs terracotta roof clusters embedded in orchard gardens and narrow lane networks.
- **Zero watermarks, zero cloud cover, zero blank borders** across all 30 final images (initial NRW Eifel leaf-off, Łowicz/Środa urban hits, and Austria `2025`-watermarked tiles were caught and replaced/excluded).

---

## 4. Phase 2 Design & Implementation Plan

We evaluated two complementary approaches against Iron Skies' `~10 GB` export cap, `512 MB` ortho VRAM budget, determinism contract, and ADR-0015 asset licensing rules.

### Approach A — Seamless Photographic Summer Biome Micro-Detail Atlas (Primary Continental Upgrade)

Build a compact `sampler2DArray` ground micro-detail pack in `game/assets/terrain/detail/` derived from verified open-licensed summer aerial crops, applied in `terrain_common.gdshaderinc` on top of the existing `30–120 m` Sentinel-2 base.

#### 1. Texture Set & Licensing Strategy
- **8 biome detail classes (`512×512` tileable swatches, 2 layers per biome or 2 `Texture2DArray` assets):**
  1. `temperate_pasture` (clover/meadow grass, mowing lines, soil patches — from `fr_ign` / `nl_pdok_2024`)
  2. `arable_furrows` (plough/grain tramlines & directional crop grain — from `cz_cuzk` / `pl_gugik` / `fr_ign`)
  3. `bocage_verge` (hedgerow-edge scrub, grass banks, dappled tree verge — from `fr_ign` / `de_nrw`)
  4. `forest_floor_temperate` (needle/leaf litter, moss, understory mottling — from `de_bayern` / `fr_ign`)
  5. `alpine_meadow_scree` (short subalpine turf + rocky gravel mottling — from `ch_swisstopo` / `de_bayern`)
  6. `mediterranean_dry` (ochre dry earth, sparse garrigue tufts, terraced stones — from `es_pnoa` / `fr_ign`)
  7. `coastal_dune_marsh` (marram dune sand, tidal silt ripples — from `nl_pdok_2024` / `fr_ign`)
  8. `rural_soil_track` (compacted gravel/dirt, orchard lawn, garden plots — from `de_bayern` / `cz_cuzk`)
- **Seamless synthesis & DC-neutral normalization (`tools/textures/build_ground_detail_atlas.py`):**
  - Extract clean, road-free `256×256`–`512×512` nadir patches (`0.50–0.75 m/px`), tile seamlessly via Poisson / FFT toroidal cross-fade (`periodic_fft_noise`-style frequency-band preservation from [`tools/textures/gen_terrain_rock_textures.py`](../../tools/textures/gen_terrain_rock_textures.py)).
  - **High-pass DC normalization:** store each swatch's RGB detail ratio around neutral `(0.5, 0.5, 0.5)` (`detail_rgb = clamp(0.5 + (src_rgb - local_mean) * gain, 0.0, 1.0)`) so mipmaps converge strictly to `0.5` (`1.0×` multiplier) at distance!
  - Pack `ground_detail_albedo.png` (or 8-slice atlas / `Texture2DArray`: `RGB = high-pass detail`, `A = roughness` in `[0.65..0.98]`) and `ground_detail_normal.png` (derived tangent-space RG normal map via Sobel, matching `normal_from_height` in `gen_terrain_rock_textures.py`).
- **Licensing / `check_licenses.py` compliance (critical):**
  - Because `tools/check_licenses.py` enforces ADR-0015 (`own_licence_violations()` rejects `CC BY 4.0` in `LICENSE` files under `game/assets/`), third-party derived aerial swatches in `game/assets/terrain/detail/` must be registered via `game/assets/terrain/detail/LICENSE-DATA.txt` (which `is_registered()` accepts and `own_licence_violations()` skips) and listed under `## Geodata` in [`docs/assets-and-licensing.md`](../assets-and-licensing.md) with all upstream attributions (`IGN Etalab 2.0`, `PDOK CC BY 4.0`, `ČÚZK CC BY 4.0`, `Bayern CC BY 4.0`, `Geobasis NRW dl-de/zero-2-0`, `GUGiK`, `swisstopo OGD`, `IGN PNOA CC BY 4.0`). Alternatively, using exclusively `dl-de/zero-2-0` (NRW) + procedural FFT synthesis from extracted spectral statistics avoids attribution strings altogether if desired.

#### 2. Shader Integration in `terrain_common.gdshaderinc`
- **World-locked UVs (rebase-safe):** reuse a `4096 m` wrapped origin uniform (`detail_origin_wrap` or existing `rock_origin_wrap` moved outside `#ifdef TERRAIN_ROCK_SURFACE`) so `vec2 det_xz = source_pos + rock_origin_wrap;` stays stationary across `4 km` floating-origin rebases.
- **Anti-tiling dual-octave stochastic / rotated sampling:**
  - Near octave (`28 m` tile, `0.055 m/texel` at `512²`): resolves grass blades, furrows, scrub tufts, scree gravel at `20–500 m AGL`.
  - Mid octave (`135 m` tile, rotated by `37°` + `hash12` cell offset, `0.26 m/texel`): breaks up `30–120 m` Sentinel-2 grid blocks at `300–2,000 m AGL`.
  - Early-out cleanly via `float detail_fp = sqrt(max(dot(dx, dx), dot(dy, dy)));` and `cam_dist`: fade out completely by `cam_dist > 3,500 m` or `detail_fp > 8.0 m/px`, keeping cruise altitude cost at **0 extra texture taps**.
- **Biome weight routing from existing inputs (zero extra map textures):**
  - `water` suppresses detail (`* (1.0 - water)`).
  - `rock_mask` / `scree_mask` on steep alpine slopes (`TERRAIN_ROCK_SURFACE`) keep rock/scree dominant.
  - `canopy_edge` / `forest_pages` routes woodland pixels to `forest_floor_temperate`.
  - `landcover.b` (urban/bare) routes toward `rural_soil_track` / `arable_furrows`.
  - `photo` greenness (`p_srgb.g - max(p_srgb.r, p_srgb.b)`) + luma + latitude (`geographic_pos.y` / `source_pos.y`) blend between `temperate_pasture`, `arable_furrows`, and `mediterranean_dry` (`< 44.5° N` dry warm ochre).
- **Neutral-mean overlay & normal/roughness modulation:**
  ```glsl
  albedo *= clamp(vec3(1.0) + (det_rgb - vec3(0.5)) * (2.0 * micro_strength), vec3(0.45), vec3(1.65));
  ROUGHNESS = mix(ROUGHNESS, det_rough, micro_strength * 0.75);
  // Orthogonal world-space normal perturbation projected to view space (same pattern as L1043-1047)
  ```
- **Memory & Frame Budget:**
  - `8` layers × `512×512` × `4 B` × `1.33` (mips) × `2` arrays (`albedo+rough`, `normal`) = `~22.4 MiB` uncompressed (`~5.6 MiB` VRAM-compressed BC7/RGTC2) — `< 5%` of the `512 MB` ortho budget.
  - Runtime GPU cost: `4` `textureGrad` taps inside `< 3.5 km` camera radius (`~0.15–0.25 ms` at 1080p; `0.00 ms` beyond `3.5 km`).

### Approach B — On-Demand Open-Portal 2–5 m Airfield & Showcase Ortho Tiles (Optional Phase 2b)

- **Feasibility & Scope:**
  - Extending [`tools/build_globe_detail_ortho.py`](../../tools/build_globe_detail_ortho.py) / `tools/build_ortho_batch.py` to fetch `2–5 m/px` WMS tiles from our 9 verified portals for **specific airfields and showcase zones** (`16×16 km` at `4 m/px` = `4096²` JPEG, `~6–12 MiB` on disk) fits directly into the existing `local_tex` (`40 km` slot) or a `2–4 m` tier in `GeodeticImagery`.
  - **Continental limit:** Covering Europe's `~10 M km²` land area at `2 m/px` would require `~2.5 × 10¹²` pixels (`~2.5–4 TB` compressed) and violate the `~10 GB` export size cap (`AGENTS.md`). Additionally, national portals only cover individual countries (leaving UK, Ukraine, Belarus, Balkans, and Nordics without anonymous WMS coverage).
- **Verdict:** **Do NOT attempt continental 2 m ortho streaming.** Use **Approach A** everywhere across Europe first (solves the blurry Sentinel-2 upscaling across 100% of theatres for `< 25 MiB`), and optionally layer **Approach B** as a lightweight airfield/showcase enhancement in supported countries (Normandy, Low Countries, Rhine-Ruhr, Bavaria, Czechia, Poland, Alps, Provence, Iberia).

### Recommended Phase 2 Execution Checklist

1. **Step 1 — Offline atlas generator (`tools/textures/build_ground_detail_atlas.py`):** implement deterministic seamless extraction/high-pass normalization from the verified aerial cache (plus `--self-test` verifying zero-mean DC invariance and seamless wrap error `< 2/255`), writing `game/assets/terrain/detail/` (`8` biome albedo+roughness & normal slices + `LICENSE-DATA.txt`).
2. **Step 2 — Licensing registration:** add the verified source entries to [`docs/assets-and-licensing.md`](../assets-and-licensing.md) and confirm `python3 tools/check_licenses.py` passes cleanly.
3. **Step 3 — Shader & `TerrainWorld.cs` binding:** add `ground_detail_albedo` / `ground_detail_normal` `Texture2DArray` uniforms to [`game/assets/shaders/terrain_common.gdshaderinc`](../../game/assets/shaders/terrain_common.gdshaderinc) (and expose `rock_origin_wrap` unconditionally as `terrain_origin_wrap`) and bind in `TerrainWorld.cs` (skipping on headless servers just like `ApplyRockTextures`).
4. **Step 4 — Visual A/B & Gate Verification:** capture before/after screenshots at `100 m`, `400 m`, and `1,200 m` AGL across Normandy, Flevoland polders, Czech/Polish grain plains, Bavarian/Swiss Alps, and Provence scrub; run `tools/run_gates.sh --quick` and verify `--takeoff-test` (`642 m`, hash `158A6D94A28E7DF9`) and `--precision-test` remain unchanged.
5. **Step 5 (Optional Phase 2b) — Local `4 m/px` airfield pack builder:** add an opt-in `tools/build_airfield_ortho.py` targeting `16×16 km` airfields in the 9 open-portal countries feeding `local_tex`.

---

## 5. Phase 2 Approach A — Implementation & Verification Results

**Status:** Implemented (`feature/europe-ground-detail-atlas`, 2026-12-10)

### 5.1 Atlas Generator & Texture Verification

[`tools/textures/build_ground_detail_atlas.py`](../../tools/textures/build_ground_detail_atlas.py) deterministically extracts visually audited, road-free and building-free natural sub-crops from 19 verified samples across 8 open European national portals, synthesizes 8 toroidally seamless `512×512` swatches via Heitz–Neyret variance-preserving stochastic patch splatting + periodic FFT high-pass DC normalization + YCbCr chroma denoising, and derives Sobel tangent-space normal maps (`game/assets/terrain/detail/`):

| Slice | Biome | Mean RGB | Std | Seam Excess | Smoothed Seam | Roughness `[min,max]` | Normal Err | PNG Size (Alb + Nrm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0 | `temperate_pasture` | `(0.500, 0.500, 0.500)` | `0.090` | `+0.05/255` | `2.69/255` | `[177, 243]` | `0.0066` | `602 + 585 KiB` |
| 1 | `arable_furrows` | `(0.500, 0.500, 0.500)` | `0.099` | `-0.65/255` | `3.36/255` | `[175, 246]` | `0.0065` | `586 + 579 KiB` |
| 2 | `bocage_verge` | `(0.500, 0.500, 0.500)` | `0.100` | `+1.83/255` | `3.57/255` | `[192, 248]` | `0.0064` | `589 + 600 KiB` |
| 3 | `forest_floor_temperate` | `(0.500, 0.500, 0.500)` | `0.104` | `+1.85/255` | `3.86/255` | `[181, 248]` | `0.0065` | `593 + 586 KiB` |
| 4 | `alpine_meadow_scree` | `(0.500, 0.500, 0.500)` | `0.110` | `+1.32/255` | `3.68/255` | `[185, 248]` | `0.0065` | `631 + 610 KiB` |
| 5 | `mediterranean_dry` | `(0.500, 0.500, 0.500)` | `0.107` | `-0.18/255` | `3.26/255` | `[175, 244]` | `0.0066` | `653 + 642 KiB` |
| 6 | `coastal_dune_marsh` | `(0.500, 0.500, 0.500)` | `0.098` | `+1.81/255` | `3.22/255` | `[175, 243]` | `0.0065` | `635 + 616 KiB` |
| 7 | `rural_soil_track` | `(0.500, 0.500, 0.500)` | `0.091` | `-1.77/255` | `1.85/255` | `[175, 247]` | `0.0065` | `646 + 617 KiB` |

- **Total on-disk footprint:** `9.54 MiB` across all 16 PNGs.
- **Licensing:** Upstream open-data provenance and attributions recorded in [`game/assets/terrain/detail/LICENSE-DATA.txt`](../../game/assets/terrain/detail/LICENSE-DATA.txt) and `## Geodata` of [`docs/assets-and-licensing.md`](../assets-and-licensing.md); `python3 tools/check_licenses.py` passes with 0 ADR-0015 violations.

### 5.2 Runtime & Shader Integration

- **`TerrainWorld.cs` + `Main.cs`:** Added `--no-ground-detail` A/B opt-out flag (`EnableGroundDetail`, default `true`), static cached `Texture2DArray` upload with guaranteed RGBA8 mipmaps (skipped cleanly on headless servers), and `ground_detail_origin_wrap` (`10,240 m` exact wrap period) bound to **both** `terrain.gdshader` and `terrain_lowland.gdshader` across `CreateMaterials` and `SetRenderOrigin`.
- **`terrain_common.gdshaderinc`:**
  - Early-outs with 0 texture taps when `ground_detail_enabled < 0.5` (falling back bit-identically to legacy `value_noise`), `crown_grain >= 0.99`, `water >= 0.95`, or `cam_dist > 3,500 m`.
  - Routes existing shader inputs (`photo` sRGB greenness/warmth/luma/sat, `canopy_edge`, `landcover`, `water`, elevation MSL, slope, and latitude) to the top 1–2 dominant slices with C1-continuous dual-slice blending across transitions.
  - Dual world-locked octaves (`32.0 m` near + `136.533 m` mid rotated by the exact 3–4–5 Pythagorean `36.87°` matrix so both wrap cleanly with zero swim across `10,240 m` origin wraps), with `transpose(ROT_MID)` normal-tangent unrotation, view-space orthogonal normal perturbation, roughness modulation, and clean attenuation over alpine/winter snow, night scenes, water edges, and concrete runways inside `local_tex`.

### 5.3 Performance (`--globe-profile` A/B Benchmark)

Measured on AMD Radeon RX 9060 XT (RADV Vulkan Forward+, `1280×720`, vsync off, `--globe`, `270 m` AGL over open Czechia plains `50.165, 15.145` for 8 s — worst-case low-altitude full-screen ground coverage):

| Metric | Before (`--no-ground-detail`) | After (Ground Detail ON) | Delta |
| --- | --- | --- | --- |
| `render-cpu` p50 / p95 / p99 | `0.408 / 0.602 / 0.759 ms` | `0.408 / 0.603 / 0.755 ms` | `+0.000 ms` p50 |
| `render-gpu` p50 / p95 / p99 | `1.595 / 2.481 / 2.938 ms` | `1.824 / 2.729 / 3.309 ms` | `+0.229 ms` p50 |
| Total frame p50 / p95 / p99 | `1.843 / 3.083 / 4.129 ms` | `2.091 / 3.344 / 4.283 ms` | **`+0.248 ms` p50** (budget `<= +0.35 ms`) |

### 5.4 Visual A/B Evidence (`1280×720`)

All matched before (`--no-ground-detail`) vs after captures live under [`docs/media/terrain/europe-ground-detail/`](../media/terrain/europe-ground-detail/):

- **Normandy farmland & bocage (`49.242, -0.730`, ~264 m AGL):** [before](../media/terrain/europe-ground-detail/normandy_before.png) vs [after](../media/terrain/europe-ground-detail/normandy_after.png), plus [1,500 m AGL anti-tiling check](../media/terrain/europe-ground-detail/normandy_1500m_after.png)
- **Netherlands Flevoland polders (`52.685, 5.790`, ~280 m AGL):** [before](../media/terrain/europe-ground-detail/nl_polders_before.png) vs [after](../media/terrain/europe-ground-detail/nl_polders_after.png)
- **Czechia Polabí strip plains (`50.165, 15.145`, ~270 m AGL):** [before](../media/terrain/europe-ground-detail/czechia_before.png) vs [after](../media/terrain/europe-ground-detail/czechia_after.png)
- **Alps Karwendel foothills (`47.615, 11.435`, ~420 m AGL):** [before](../media/terrain/europe-ground-detail/alps_before.png) vs [after](../media/terrain/europe-ground-detail/alps_after.png)
- **Provence Luberon dry hills (`43.735, 5.380`, ~250 m AGL):** [before](../media/terrain/europe-ground-detail/provence_before.png) vs [after](../media/terrain/europe-ground-detail/provence_after.png)
