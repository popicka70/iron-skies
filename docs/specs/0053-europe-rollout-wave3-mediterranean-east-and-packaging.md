# 0053 — Europe Rollout Wave 3: Mediterranean, Eastern Europe, `--globe` Parity & ADR-0013 Packaging

**Status:** proposed (blocked on Spec 0050 Southern England owner sign-off and Waves 1–2)
**Updated:** 2026-12-15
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

1. [ ] **Step 1 — Coastal SDF mask & Mediterranean/Black Sea/Baltic `.water` clipping:** Extend the smooth `30 m` coastal mask and rebuild coastal `.water` packs (`water-italy-north-1944`, `water-italy-central-south-1944`, `water-med-islands-1944`, `water-yugoslavia-nw-1944`, `water-greece-1944`, `water-balkans-romania-1944`, `water-balkans-south-1944`, `water-baltics-1944`, `water-russia-northwest-1944`, `water-ukraine-south-east-1944`) with `<= 300 m` edge caps and coastline clipping.
2. [ ] **Step 2 — Mediterranean & Black Sea cliff lithology (`coastal_cliffs.json`):** Add `limestone_pale` and warm volcanic coastal cliff profiles for Amalfi, Capri, Sardinia, Sicily, Malta, Dalmatia, Peloponnese/Crete, and Crimea.
3. [ ] **Step 3 — Satellite-fused forests & `canopy_east.png.bin` rebuild:** Run `build_forests.py` v3 (`worldcover,tcd` + OSM) across `R18–R20`, `R22–R23`, `R25–R27`, `R30–R32` (capturing steppe windbreaks, riverine woodlands, and Mediterranean macchia/pine cover), rebuild continental `canopy.png.bin` + `canopy_east.png.bin`, and validate via `check_forests.py`.
4. [ ] **Step 4 — Wave 3 Two-tier world-baked LOD ortho & `--globe` `rgb3600` rebuild:** Generate Wave 3 Tier 1 (`30 m/px` `64 km` tiles + `europe-geodetic-detail-1944/rgb3600`) and Tier 2 (`8–10 m/px` urban tiles + `--ortho-capture` hero passes for Rome, Milan, Naples, Athens, Belgrade, Bucharest, Kyiv, Minsk, Leningrad/St. Petersburg), and run `check_ortho_tiles.py`.
5. [ ] **Step 5 — Continental QA & ADR-0013 `.tar.xz` packaging (`tools/package_terrain.py`):** Run full continental checkers (`check_ortho_tiles.py`, `check_forests.py`, `check_water_seams.py`, `check_licenses.py`, `check_docs.py`), build regional `.tar.xz` archives, verify total package footprint `<= 10 GiB`, and run full `tools/run_gates.sh`.

## Acceptance and Verification

- `python3 tools/check_ortho_tiles.py`, `python3 tools/check_forests.py`, `python3 tools/mapgen/check_water_seams.py`, `python3 tools/check_licenses.py`, `python3 tools/check_docs.py` -> all `0` issues across 100% of Europe.
- `./tools/run_gates.sh` -> all 13 release gates PASS on both flat and `--globe` flights.
- `tools/package_terrain.py` manifest totals confirm all continental packs fit comfortably within `~10 GiB` with complete SHA-256 verification and attributions.
- Visual review of Rome, Amalfi/Capri, Athens, Dalmatian coast, Crimea, Kyiv, and Leningrad (`<= 1200 px`).

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md).
- **Bundle split:** Keep Tier 2 baked urban LOD packs cleanly separable by macro-region (`west`, `central-nordic`, `med-east`) under ADR-0013 so minimal installs stay lightweight while full Europe installs stay `<= 10 GiB`.

## Remaining Work

- Blocked on Spec `0050` evaluation gate and Waves 1–2.

## Changelog

- 2026-12-15 — init — Created Spec 0053 for Mediterranean, Eastern Europe, `--globe` parity & ADR-0013 packaging (Wave 3).
