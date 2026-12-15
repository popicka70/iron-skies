# 0047 — Ground Photorealism Milestone C2: Edge-Sharpened Rural Field Margins & Optional Airfield Ortho Packs

**Status:** done
**Updated:** 2026-12-15
**Area:** rendering, terrain, airfields, tools

> **Related ADRs & docs:** [ADR-0006](../adr/0006-floating-origin.md), [ADR-0008](../adr/0008-ortho-imagery-source.md),
> [ADR-0013](../adr/0013-content-distribution.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [Spec 0045](0045-ground-photorealism-milestone-b2.md),
> [Spec 0046](0046-ground-photorealism-milestone-c1.md), [Ortho Sources](../architecture/ortho-sources.md).

## Goal

Eliminate soft `30–120 m` Sentinel-2 field-to-field gradient blur across lowland European farmland (`vezins`, continental countryside) by treating Sentinel-2 as a regional tint beneath edge-sharpened agricultural parcels, and add an opt-in `2–4 m/px` open-portal airfield ortho pack pipeline + runtime loader that preserves the `~10 GB` base distribution and near-4K `High` GPU budget (`gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`, `0` Gen1/Gen2 GCs).

## Workstreams

1. **C2-W1 — Edge-sharpened rural agricultural parcels & regional `macro_tint` (`terrain_common.gdshaderinc`):**
   - Expand periodic `10,240 m` (`64 × 160 m`) Voronoi parcel evaluation across all lowland rural terrain (`idx0 <= 2`, skipping urban `urban_lot >= 0.18`).
   - Apply crop/pasture palette variation around regional Sentinel-2 colour (`coarse_rural`), promote alternating coarse parcels to `1_arable_furrows`, rotate furrows cleanly (`0°`, `90°`, `±36.87°`), and carve crisp `4–6 m` boundary ditches fading smoothly out to `7.5 km`.
2. **C2-W2 — Engine-free `AirfieldOrthoPackCatalog` & runtime opt-in loader (`AirfieldOrthoPackCatalog.cs`, `AirfieldOrthoPack.cs`, `AirfieldStreamer.cs`):**
   - Pure C# `manifest.json` parser & rect mapper with unit tests (`AirfieldOrthoPackCatalogTests`).
   - Lazy per-airfield `.jpg.bin` / `.png.bin` mipmapped loader (`res://assets/terrain/airfield-ortho-1944/` or `user://terrain/airfield-ortho-1944/`) wired ahead of `_terrainOrtho` in `AirfieldStreamer.OrthoFor` with clean eviction and zero overhead when absent.
3. **C2-W3 — Optional `2–4 m/px` open-portal airfield ortho pack builder (`tools/build_airfield_ortho.py`, `tests/python/test_build_airfield_ortho.py`, `docs/architecture/ortho-sources.md`):**
   - Curated open-licence sources (`ign-bdortho` Etalab Open Licence 2.0, `nrw-dop` dl-de/by-2-0, `s2gm` Copernicus fallback) with strict NC/ND/SA licence rejection, generic User-Agent headers, atomic `.jpg.bin` + SHA-256 `manifest.json` outputs, and offline `--self-test`.

## Plan

1. [x] Step 0 — Branch `feature/0047-ground-photorealism-c2`, author Spec 0047.
2. [x] Step 1 (C2-W1) — Upgrade lowland rural parcel segmentation, regional `macro_tint`, and crisp boundary ditches in `terrain_common.gdshaderinc`.
3. [x] Step 2 (C2-W2) — Add `AirfieldOrthoPackCatalog`, `AirfieldOrthoPackCatalogTests`, `AirfieldOrthoPack`, and wire into `AirfieldStreamer`.
4. [x] Step 3 (C2-W3) — Create `tools/build_airfield_ortho.py` (`--self-test`), `tests/python/test_build_airfield_ortho.py`, and update `docs/architecture/ortho-sources.md`.
5. [x] Step 4 — Capture & inspect `build/ground-photorealism-c2/{vezins,normandy,normandy_low,london}.png`, run near-4K London `High` `pacing_bench.sh`, update Spec/Wiki/ROADMAP, merge `--no-ff`, run `./tools/run_gates.sh --changed HEAD~1`, and push `main`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter AirfieldOrthoPackCatalogTests` -> `Passed: 2/2`.
- `python3 tools/build_airfield_ortho.py --self-test` -> `build_airfield_ortho self-test OK`.
- `python3 -m unittest tests/python/test_build_airfield_ortho.py` -> `Ran 4 tests in 0.008s OK`.
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` -> `0 Warning(s), 0 Error(s)`.
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py` -> PASS (`All assets are registered`, `DOCS OK: 0 issues`, `FILE SIZES OK: 862 files checked, 38 baselined`).
- Visual inspection of `build/ground-photorealism-c2/{vezins,normandy,normandy_low,london}.png` and `build/ground-photorealism-c2/ortho-pack/{normandy_low,normandy,caen_carpiquet}.png` (`1200×675` `High`, `0` shader errors): replaced early Voronoi hexagons with periodic `10,240 m` wavy staggered rectilinear cadastral field strips (`32 × 320 m` blocks with `80 m` lane warp, zero shader loops), wired `airfield_ortho_tex` (`AirfieldOrthoPackCatalog.FindNearestWithin` + regional Sentinel-2 tone harmonization in `terrain_common.gdshaderinc`), included `airfield-ortho-1944/` in full export presets (`gen_export_presets.py`), and verified a 13-airfield `2 m/px` local pack (`12 MiB`, `ign-bdortho` + `nrw-dop`).
- Near-4K London `High` sideways `tools/pacing_bench.sh` (`spit-side-london-clear`, `3608×2030`, `2134` frames, VSync off): **`gpu50 = 6.72 ms` (`<= 8.0 ms`), `p50/p95/p99/max = 7.02/7.47/7.91/9.09 ms` (`p99 <= 9.5 ms`), `fps = 142.2`, `spike = 0.45 ms`, `>1.5x = 0.0%`, `gc0/1/2 = 1/0/0`**.
- `./tools/run_gates.sh --changed HEAD~1` passes cleanly on merged `main`.

## Remaining Work

- None (Spec 0047 complete).

## Changelog

- 2026-12-15 — init — Created Spec 0047 on `feature/0047-ground-photorealism-c2` covering Ground Photorealism Milestone C2 (Option 2).
- 2026-12-15 — done — Implemented `AirfieldOrthoPackCatalog`, `AirfieldOrthoPack`, `build_airfield_ortho.py` (`--self-test` + 4 Python tests), and periodic staggered cadastral field strips + regional `macro_tint` in `terrain_common.gdshaderinc`; visual & near-4K benchmark verified (`gpu50=6.72 ms`, `142.2 fps`).
- 2026-12-15 — ortho-pack — Wired full 4 km `airfield_ortho_tex` terrain shader overlay + regional tone matching, added `airfield-ortho-1944/` to `gen_export_presets.py`, added `EPSG:32630` WMS warp + radiometric tone calibration + `LICENSE-DATA.txt`, and built the 13-airfield `2 m/px` Tier 1 France+NRW pack (`12 MiB`).
