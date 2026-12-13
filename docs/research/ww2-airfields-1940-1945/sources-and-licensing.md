# Sources, Licensing Audit & Automated QA Pipeline

Iron Skies maintains a strict open-data provenance boundary (`AGENTS.md` / `tools/check_licenses.py` / ADR-0015):
- **External geospatial/catalog inputs** must be Public Domain, CC0, ODbL 1.0, OGL v3.0, or CC BY (never NC/ND/All-Rights-Reserved).
- **Project-original 3D airfield models and Blender builders** (`game/assets/airfields/models/*.glb`, `tools/blender/airfields/*.py`) are protected under `LICENSE-ASSETS.md` (ADR-0015 — never labelled CC BY).

---

## 1. Source License Classification Matrix

### Tier A — Allowed for Automated Data Ingestion & Attribution

| Source | License | Geographic & Historical Coverage | Intended Use in Iron Skies Pipeline |
| --- | --- | --- | --- |
| **Wikidata SPARQL (`wdt:P31/wdt:P279* wd:Q1248784` / military airfields)** | **CC0 1.0 (Public Domain)** | Pan-European & North African historical airfields with WGS84 coordinates, country, opening/closing dates, ICAO/wartime names | Primary automated coordinate & metadata seed (`tools/airfields/build_airfield_catalog.py`) |
| **OurAirports (`airports.csv`, `runways.csv`)** | **Public Domain** | Global airports including surviving WW2 bases and closed historical fields with measured runway lengths, widths, surfaces, and true headings | Cross-matching exact historical runway headings/dimensions & surviving coordinates |
| **OpenStreetMap (`aeroway=aerodrome/runway/taxiway`, `historic=airfield`)** | **ODbL 1.0** | Continental Europe & North Africa | Extracting exact surviving wartime runway geometry (for intact bases like Duxford, Lechfeld, Aalborg, Foggia satellites) and verifying clear zones |
| **Historic England / UK National Archives (`National Monument Record` / Airfield heritage datasets)** | **OGL v3.0 (Open Government Licence)** | United Kingdom (300–700+ RAF/USAAF/FAA stations) | Authoritative UK Class A / Fighter Sector coordinates, opening/closure dates, and runway configurations |
| **USAAF / NARA / AFHRA Public Domain Histories** (e.g., *IX Engineer Command* ALG lists, *8th AF* Station list) | **Public Domain (U.S. Gov)** | UK, Normandy/France, Belgium, Netherlands, Germany (`A-`, `Y-`, `R-` ALGs), North Africa, Italy, Corsica | Authoritative unit/date/surface assignments (`SMT`/`PBS`/`PSP`) and `activeFrom`/`activeTo` windows |
| **Zenodo — *The WW2 Foggia Airfield Complex in the Bradford Archive*** | **CC BY 4.0** | ~30 Foggia/Apulia 1943–45 airfields (`GIS` shapefiles/CSV) | Exact spatial coordinates and runway orientations for the Foggia complex |
| **Copernicus GLO-90 / GLO-30 & Sentinel-2 / EGM2008** | **Copernicus Open / PD** | Already installed locally (`europe-geodetic-1944`) | Automated DEM slope checks, runway elevation validation, and coastline/waterway clearance |

### Tier B — Factual Cross-Check Only (Prohibited from Automated Scraping or Prose Copying)

| Source | Stated Terms / License | Permitted Usage Rule |
| --- | --- | --- |
| **WW2.dk — Henry L. deZeng IV (*Luftwaffe Airfields 1935–45*)** | Copyrighted compilation (personal research fair use only; redistribution prohibited) | **Do NOT scrape or bulk-ingest.** Permitted solely for manual human verification of a specific airfield's existence, wartime designation, or active year range, cited by fact only. |
| **Forgotten Airfields (`forgottenairfields.com`)** | **All Rights Reserved** ("Embedding or reproducing contents strictly prohibited") | **Do NOT scrape, embed, or bulk-harvest.** Already cited as factual coordinate reference on a handful of existing entries in `airfields.json`; new Wave entries should replace or back-verify coordinates via Wikidata/OSM/OurAirports/OGL/AFHRA. |
| **Allaces.ru / ABCT / Hobbyist Scenery Packs** | Unspecified / Copyrighted | **Do NOT ingest.** Use only primary PD/CC0/ODbL/OGL/CC BY datasets above. |

---

## 2. Proposed Reproducible Build & Automated QA Pipeline

To reliably scale from `27` to `~1,000` airfields without broken strips, submerged runways, cliffside ramps, or urban building collisions, Phase 4 introduces two pure-Python tools (tested in `tests/python/test_airfields.py`):

1. **`tools/airfields/build_airfield_catalog.py`**:
   - Reads curated regional TOML/CSV source tables + pinned open-data snapshots (`Wikidata CC0`, `OurAirports PD`, `OGL v3.0`, `AFHRA PD`) in deterministic sorted order.
   - Emits `game/assets/airfields/airfields.json` (v2 schema, compact formatted JSON, `< 1 MiB` uncompressed) and records source attribution in `docs/assets-and-licensing.md`.
   - Enforces stable ID preservation for all 27 legacy airfields (`airfield` Normandy Carpiquet remains byte-identical).

2. **`tools/check_airfields.py`** (automated spatial & physics sanity checker):
   - **Coordinate & Bounds Check:** Confirms every airfield falls within valid `europe-1944` / `--globe` bounds (`25°–72° N`, `25° W–45° E`) and flags entries outside `europe-geodetic-1944` (`26°–64° N`, `14° W–42° E`) as `continentalOnly` / outer-globe.
   - **DEM Slope & Relief Check:** Samples the local `europe-geodetic-1944` / `GLO-30` DEM along each runway centerline and cross-axis; fails if longitudinal grade exceeds `4.0%` (historical max usable bomber strip slope) or if ungraded lateral relief span exceeds threshold (`> 12 m` across 44 m width, catching fjord/mountain placement errors like Meiringen or Malta cliffs).
   - **Waterway & Coastline Check:** Checks runway endpoints and aprons against installed `water-*-1944` (`WS01`) tiles and bathymetry (`elevation <= 0.2 m` outside valid polders like Schiphol/Leeuwarden) to guarantee zero submerged runways.
   - **Minimum Separation & Collision Check:** Ensures non-complex airfields have `>= 6 km` centre-to-centre separation (allowing documented tight clusters like Malta or Foggia only via explicit `clusterId`), and checks that no airfield overlaps an authored landmark precinct in `start_locations_landmarks.json`.
   - **Schema & Profile Integrity:** Validates `profile` references, `runways[]` dimensions (`lengthMeters >= 600`, `widthMeters >= 20`), `activeFrom <= activeTo` in `[1940, 1945]`, and `docs/assets-and-licensing.md` registration for every GLB under `game/assets/airfields/models/`.
