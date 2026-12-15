# 0046 — Ground Photorealism Milestone C1: Airfield Blending, Rooftop Weathering, Water Cohesion & Atmosphere Polish

**Status:** done
**Updated:** 2026-12-15
**Area:** rendering, airfields, structures, water, weather, clutter

> **Related ADRs & docs:** [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md),
> [Spec 0014](0014-water-and-rivers.md), [Spec 0043](0043-ground-photorealism-milestone-a.md),
> [Spec 0044](0044-ground-photorealism-milestone-b1.md), [Spec 0045](0045-ground-photorealism-milestone-b2.md).

## Goal

Remove the remaining "CG overlay" visual tells observed after Milestone B2 without rebuilding offline geodata packs or exceeding the near-4K `High` GPU budget (`gpu50 <= 8.0 ms`, `p99 <= 9.5 ms`, `0` Gen1/Gen2 GCs): blend airfield shoulders seamlessly into local ground micro-detail, weather and articulate large flat and pitched rooftops, enrich river/reservoir depth absorption and shorelines, and soften rain streaks and low-AGL grass clutter cohesion.

## Workstreams

1. **C1-W1 — Airfield-to-terrain seamless shoulder blending (`TerrainWorld.Materials.cs`, `Airfield.cs`, `airfield.gdshader`):**
   - Share `TerrainWorld`'s already-cached 10-slice `ground_detail_{albedo,normal}_arr` `Texture2DArray`s with `Airfield` surface materials (`0` extra VRAM).
   - Sample pasture (`0`) + rural soil (`7`) dual-octave world-locked micro-detail (`1/6.4 m`, `1/32 m`) on outer airfield shoulders (`1.0 - deck_blend`) using `enu_pos`, broaden organic edge jitter, match terrain specular (`0.46`), and keep outer grass shoulders matte when wet per the owner's surface-permeability rule.
2. **C1-W2 — Large-building rooftop weathering & detail (`structure_common.gdshaderinc`):**
   - On L0/L1 buildings (`else if (is_roof)`), add multi-scale roof soot/water patina, procedural skylight/bay seams + vent strip normal/roughness modulation on large flat roofs (`< 1.8 km`), and ridge-cap weathering + moss/soot streaks on pitched roofs, keeping `0` `discard`/`ALPHA` (Early-Z intact).
3. **C1-W3 — Water Beer-Lambert depth absorption, shoreline fringe & sun-glint (`river.gdshader`):**
   - Upgrade shallow-to-deep body colour via Beer-Lambert exponential absorption (`exp(-eff_depth * vec3(1.05, 0.50, 0.36))`), break up natural bank edges with patchy reed/silt noise, and sharpen dual-lobe wind-rippled daytime sun glint.
4. **C1-W4 — Soft sky-matched rain streaks & low-AGL clutter variety (`precipitation.gdshader`, `PrecipitationController.cs`, `ground_clutter.gdshader`):**
   - Narrow and feather rain streaks with overcast-sky luminance matching instead of harsh white lines while keeping lightning bounce crisp.
   - Add world-space dry-straw / meadow-green / tip variation and matte wet grass roughness (`0.68`) in `ground_clutter.gdshader`.

## Plan

1. [x] Step 0 — Branch `feature/0046-ground-photorealism-c1`, author Spec 0046.
2. [x] Step 1 (C1-W1) — Bind cached `ground_detail` arrays in `Airfield.cs` + `TerrainWorld.Materials.cs` and upgrade `airfield.gdshader` shoulders & matte wet grass verges.
3. [x] Step 2 (C1-W2) — Add rooftop patina, flat-roof skylight/seam relief, and pitched ridge weathering in `structure_common.gdshaderinc`.
4. [x] Step 3 (C1-W3) — Add Beer-Lambert depth absorption, patchy reed/silt banks, and dual-lobe sun glint in `river.gdshader`.
5. [x] Step 4 (C1-W4) — Soften rain streaks in `precipitation.gdshader` / `PrecipitationController.cs` and enrich meadow/stubble variety & matte wetness in `ground_clutter.gdshader`.
6. [x] Step 5 — Build, check licenses/docs/sizes, capture & inspect `normandy_low`, `london`, `vezins`, `normandy_rain`, `normandy_dusk`, run near-4K London `High` benchmark, update Spec/Wiki/ROADMAP, merge `--no-ff`, run merge gates, and push `main`.

## Acceptance and Verification

- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` -> `0 Warning(s), 0 Error(s)`.
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py` -> PASS (`All assets are registered`, `DOCS OK: 0 issues`, `FILE SIZES OK: 857 files checked, 38 baselined`).
- Visual inspection of `build/ground-photorealism-c1/{normandy_low,london,vezins,normandy_rain,normandy_dusk}.png` (`1200×675` `High`, `0` shader errors): seamless airfield perimeter grass blending (`airfield.gdshader`), weathered industrial skylights/seams on large London flat roofs & pitched roof ridges (`structure_common.gdshaderinc`), Beer-Lambert shallow-to-deep gradients & patchy shorelines on Vezins reservoir (`river.gdshader`), restrained sky-matched rain streaks (`precipitation.gdshader`), and varied meadow/straw low-AGL grass clutter (`ground_clutter.gdshader`).
- Near-4K London `High` sideways `tools/pacing_bench.sh` (`spit-side-london-clear`, `3608×2030`, `2150` frames, VSync off): **`gpu50 = 6.72 ms` (`<= 8.0 ms`), `p50/p95/p99/max = 6.95/7.48/7.89/8.82 ms` (`p99 <= 9.5 ms`), `fps = 143.3`, `spike = 0.53 ms`, `>1.5x = 0.0%`, `gc0/1/2 = 1/0/0`**.
- `./tools/run_gates.sh --changed HEAD~1` on merged `main` passes cleanly.

## Remaining Work

- None (Milestone C1 complete; Milestone C2 queued next for rural field margins & optional airfield ortho packs).

## Changelog

- 2026-12-15 — init — Created Spec 0046 on `feature/0046-ground-photorealism-c1` covering Ground Photorealism Milestone C1 (Option 1 + Option 3).
- 2026-12-15 — done — Implemented C1-W1..W4, passed build/licenses/docs/sizes, verified 5 visual captures, and benchmarked near-4K London `High` (`gpu50=6.72 ms`, `143.3 fps`).
