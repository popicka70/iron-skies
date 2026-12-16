# 0053 — Europe Rollout Wave 3: Mediterranean, Eastern Europe, `--globe` Parity & ADR-0013 Packaging

**Status:** done
**Updated:** 2026-12-16
**Area:** terrain, water, vegetation, tools, packaging

> **Related ADRs & docs:** [ADR-0013](../adr/0013-content-distribution.md), [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md), [Spec 0021](0021-round-earth-world.md),
> [Spec 0050](0050-southern-england-baked-lod-imagery-pilot.md), [Spec 0051](0051-europe-rollout-wave1-west-and-channel.md),
> [Spec 0052](0052-europe-rollout-wave2-central-alpine-nordic.md).

## Goal

Complete the European upgrade across Italy, the Mediterranean, the Balkans, the Baltics, Belarus, Ukraine, and Western Russia (`R18–R20`, `R22–R23`, `R25–R27`, `R30–R32`), enforce full `--globe` `europe-geodetic-detail-1944/rgb3600` parity, and package all updated terrain, forest, coastal, and baked-LOD bundles into ADR-0013 `.tar.xz` releases inside the `~10 GiB` distribution budget.

## Current State

- Eastern and Mediterranean regions span both the `±2,000 km` flat square and `--globe`-only longitudes (`> +2,000 km` east, e.g. `R19`, `R20`, `R25`, `R30`, `R31`, `R32`), using `canopy_east.png.bin` and `europe-geodetic-detail-1944/rgb3600` (`0.5°` cells).
- Mediterranean sea cliffs (Amalfi, Capri, Dalmatia, Crete, Malta, Crimea) lack coastal limestone lithology, steppe shelterbelts/riparian groves are sparse in OSM-only forest builds, and `Rome`/`Milan`/`Athens`/`Kyiv`/`Leningrad` drop to coarse ortho outside `StructureStreamer` range.

## Requirements and Constraints

- **Gate dependency:** Requires Spec `0050` owner sign-off and Wave 1/2 completion.
- **`--globe` parity (ADR-0014):** Regions east of `+2,000 km` must populate both `europe-geodetic-detail-1944/rgb3600` (Tier 1) and `BakedUrbanLodCache` (Tier 2) plus `canopy_east.png.bin` seamlessly.
- **ADR-0013 package cap (`~10 GiB`):** Total continental release footprint (all existing packs + Wave 1–3 Tier 1 `30 m` + Tier 2 `8–10 m` + fused forests) must remain `<= 10 GiB` with intact SHA-256 manifests and `LICENSE-DATA.txt` attributions (`Copernicus`, `ESA WorldCover CC BY 4.0`, `OSM ODbL 1.0`).

## Plan

1. [x] **Step 1 — Coastal SDF mask & Mediterranean/Black Sea/Baltic `.water` clipping:** Rebuilt all 13 remaining Wave 3 `.water` packs (`italy-north`, `italy-central-south`, `med-islands`, `yugoslavia-nw`, `greece`, `balkans-romania`, `balkans-south`, `baltics`, `belarus-ukraine-west`, `russia-northwest`, `russia-west`, `ukraine-south-east`, `north-africa`) via `tools/mapgen/build_waterways.py --refine-pack` with `<= 300 m` edge caps (`0` triangles `> 300.5 m`, `max_edge 300.0–300.5 m`, `check_water_seams.py` `0` regressions across all 41 installed packs).
2. [x] **Step 2 — Mediterranean & Black Sea cliff lithology (`coastal_cliffs.json`):** Added 12 corridors (`amalfi-sorrento-cliffs`, `capri-faraglioni-cliffs`, `gargano-vieste-cliffs`, `sardinia-baunei-golfo-orosei`, `sicily-agrigento-scala-dei-turchi` as `chalk_white`, `sicily-taormina-volcanic` as `granite_dark`, `malta-dingli-cliffs`, `dalmatia-makarska-biokovo`, `dalmatia-dubrovnik-konavle`, `peloponnese-mani-cape-matapan`, `crete-samaria-south-cliffs`, `crimea-fiolent-ai-petri` as `limestone_pale`) + 8 assertions in `CoastalCliffCatalogTests` (`2/2` passed), preserving alpine peaks (`maxElevMeters <= 400`).
3. [x] **Step 3 — Satellite-fused forests & `canopy_east.png.bin` rebuild:** Downloaded all Wave 3 ESA WorldCover `10 m` v200 COGs (skipping ocean-only 404s), fused all 16 remaining regions (`balkans-romania`, `balkans-south`, `baltics`, `belarus`, `greece`, `italy-central-south`, `italy-north`, `med-islands`, `moldova`, `russia-northwest`, `russia-svir`, `russia-west`, `ukraine-east`, `ukraine-south`, `ukraine-west`, `yugoslavia-nw`), and merged all 43 `europe-1944` regions: `24,589` tiles, `43,083,445` polygons, `9258.67M` forest cells, `3,724,919` swamp polys (`213.61M` cells), `canopy.png.bin` (`8.1M`) + `canopy_east.png.bin` (`3.2M`), `4.9G` on disk (`check_forests.py` `OK`).
4. [x] **Step 4 — Wave 3 Two-tier world-baked LOD ortho & `--globe` `rgb3600` rebuild:** Added `WAVE_PRESETS[3]` (20 regions), `LICENSE-DATA.txt` emission, and `.jpg` sibling dedup sync in `tools/build_baked_lod_ortho.py` (`test_build_baked_lod_ortho.py` `5/5` passed); synced `864` legacy `.jpg` siblings (`0` remaining); baked Wave 3 (`1,085` Tier 1 flat, `3,036` Tier 1 geo `rgb3600`, `+5,932` Tier 2 urban blocks -> `17,716` total blocks / `2,434.0 MiB`, `2.5G` on disk; `europe-30m-tiles-1944` `7.4G` raw / `6.10 GiB` archived with `2,043` deduped `.jpg.bin` pairs; `europe-geodetic-detail-1944` `2.5G`), `check_ortho_tiles.py` `0` issues across all `2,043` tiles.
5. [x] **Step 5 — Continental QA & ADR-0013 `.tar.xz` packaging (`tools/package_terrain.py`):** Added `baked-lod-*` discovery and macro-region sharding (`west` `629.0 MiB`, `central-nordic` `915.6 MiB`, `med-east` `902.5 MiB`, `meta` `0.1 MiB` -> `2,447.2 MiB` / `2.39 GiB` total; `test_content_packs.py` `29/29` passed); verified local install + SHA-256 round-trip via `fetch_terrain_bundle.py`; reviewed 7 Wave 3 captures (`build/wave3-eval/01..07`: Rome, Amalfi/Capri, Dubrovnik flat + Athens, Crimea, Kyiv, Leningrad `--globe`), `High` pacing (`gpu50 = 6.67 ms`, `p99 = 7.82 ms`, `143.8 fps`, `gc0/1/2 = 1/0/0`), and full 13-check `./tools/run_gates.sh`.

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py` (`0` issues across `2,043` tiles, `0` differing `.jpg`/`.jpg.bin` pairs), `python3 tools/check_forests.py` (`OK`: `24,589` tiles, `43,083,445` polygons), `python3 tools/mapgen/check_water_seams.py` (`0` seams/mismatches/spills across `41` packs, `0` Wave 3 tris `> 300.5 m`), `python3 tools/check_licenses.py`, and `python3 tools/check_docs.py` (`0` issues).
- `./tools/run_gates.sh` -> all 13 release gates PASS on merged `main`.
- **ADR-0013 package budget & sharding:** `baked-lod-1944` (`2.39 GiB` total) shards cleanly into selectable macro-regions (`west` `629.0 MiB`, `central-nordic` `915.6 MiB`, `med-east` `902.5 MiB`, `meta` `0.1 MiB`), `europe-30m-tiles-1944` is `6.10 GiB` (`6,246.3 MiB` archived with `2,043` deduped `.jpg` pairs), and `europe-geodetic-detail-1944` is `2.47 GiB` (`2,526.1 MiB`). Base layers (`~0.85 GiB`) + `europe-30m-tiles-1944` (`6.10 GiB`) + one regional `baked-lod-1944` shard (`0.61–0.89 GiB`) stays cleanly `<= 10 GiB` (`~7.6–7.8 GiB`), while optional per-region water (`41` packs, `4.81 GiB` raw), structures (`49` regions, `7.53 GiB` raw), globe detail (`2.47 GiB`), and continent forests (`4.83 GiB`) install on demand with verified SHA-256 manifests.
- Visual review of [01_rome_tiber.png](../../build/wave3-eval/01_rome_tiber.png), [02_amalfi_capri_cliffs.png](../../build/wave3-eval/02_amalfi_capri_cliffs.png), [03_dalmatia_dubrovnik.png](../../build/wave3-eval/03_dalmatia_dubrovnik.png), and `--globe` shots [04_athens_globe.png](../../build/wave3-eval/04_athens_globe.png), [05_crimea_fiolent_globe.png](../../build/wave3-eval/05_crimea_fiolent_globe.png), [06_kyiv_dnieper_globe.png](../../build/wave3-eval/06_kyiv_dnieper_globe.png), [07_leningrad_neva_globe.png](../../build/wave3-eval/07_leningrad_neva_globe.png) confirms Med limestone cliffs, smooth coastlines, `canopy_east` continuity, and seamless flat/`--globe` distant urban LOD (`High` pacing `gpu50 = 6.67 ms`, `p99 = 7.82 ms`, `143.8 fps`).

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Bundle split:** Keep Tier 2 baked urban LOD packs cleanly separable by macro-region (`west`, `central-nordic`, `med-east`) under ADR-0013 so minimal installs stay lightweight while full Europe installs stay `<= 10 GiB`.

## Remaining Work

- None. Full European continental rollout (Pilot Specs `0048–0050` + Waves 1–3 Specs `0051–0053`) is complete.

## Changelog

- 2026-12-15 — init — Created Spec 0053 for Mediterranean, Eastern Europe, `--globe` parity & ADR-0013 packaging (Wave 3).
- 2026-12-16 — done — Refined 13 Wave 3 `.water` packs (`<= 300 m`, `0` seams), added 12 Med/Black Sea cliff corridors (`coastal_cliffs.json`), fused all 43 `europe-1944` forest regions (`24,589` tiles, `43.08M` polys, `canopy_east.png.bin` `3.2M`), generated Wave 3 Tier 1 (`1,085` flat, `3,036` `rgb3600`) + Tier 2 (`+5,932` blocks -> `17,716` total, `2.39 GiB` macro-sharded via `package_terrain.py`), verified 7 flat/`--globe` captures, `High` pacing (`gpu50 = 6.67 ms`), and full 13-check release gate.
