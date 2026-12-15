# 0047 — Ground Photorealism Milestone C2: Edge-Sharpened Rural Field Margins & Optional Airfield Ortho Packs

**Status:** active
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
2. [ ] Step 1 (C2-W1) — Upgrade lowland rural parcel segmentation, regional `macro_tint`, and crisp boundary ditches in `terrain_common.gdshaderinc`.
3. [ ] Step 2 (C2-W2) — Add `AirfieldOrthoPackCatalog`, `AirfieldOrthoPackCatalogTests`, `AirfieldOrthoPack`, and wire into `AirfieldStreamer`.
4. [ ] Step 3 (C2-W3) — Create `tools/build_airfield_ortho.py` (`--self-test`), `tests/python/test_build_airfield_ortho.py`, and update `docs/architecture/ortho-sources.md`.
5. [ ] Step 4 — Capture & inspect `build/ground-photorealism-c2/{vezins,normandy,normandy_low,london}.png`, run near-4K London `High` `pacing_bench.sh`, update Spec/Wiki/ROADMAP, merge `--no-ff`, run `./tools/run_gates.sh --changed HEAD~1`, and push `main`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter AirfieldOrthoPackCatalogTests`
- `python3 tools/build_airfield_ortho.py --self-test && python3 -m unittest tests/python/test_build_airfield_ortho.py`
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers`
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py`
- Visual A/B review (`build/ground-photorealism-c2/{vezins,normandy,normandy_low,london}.png`, `0` shader errors) & near-4K London `High` `pacing_bench.sh` (`gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`, `gc1/2 == 0`).
- `./tools/run_gates.sh --changed HEAD~1` passes cleanly on merged `main`.

## Remaining Work

- Steps 1–4 above.

## Changelog

- 2026-12-15 — init — Created Spec 0047 on `feature/0047-ground-photorealism-c2` covering Ground Photorealism Milestone C2 (Option 2).
