# 0044 — Ground Photorealism Milestone B1: Foliage PBR/SSS, Organic Bocage, Weather-Reactive Surfaces & Low-AGL Clutter

**Status:** done
**Updated:** 2026-12-15
**Area:** rendering, terrain, weather, vegetation, tools

> **Related ADRs & docs:** [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [Spec 0017](0017-vegetation-forests.md),
> [Spec 0024](0024-regional-variable-weather.md), [Spec 0028](0028-volumetric-3d-clouds.md),
> [Spec 0043](0043-ground-photorealism-milestone-a.md).

## Goal

Close the close-up, vegetation, hedgerow, and all-weather ground photorealism gaps remaining after Milestone A ([Spec 0043](0043-ground-photorealism-milestone-a.md)), while preserving Early-Z opaque passes, `0 B/frame` steady-state allocations, and near-4K `High` GPU budgets:

1. **B1-W1 — Foliage PBR Normals & Backlit Subsurface Translucency (SSS):** Replace flat `diffuse_lambert, specular_disabled` spherical tree shading with matched procedural leaf-cluster normal/thickness maps, `diffuse_burley` + `specular_schlick_ggx`, warm sun-backlit `BACKLIGHT` translucency, interior-to-tip crown AO, and organic per-tree variation.
2. **B1-W2 — Organic *Bocage* Hedgerows & Natural Roadside Avenues:** Evolve `RoadsideAvenuePlanner` and `ForestStreamer` / `ForestAssets` so rigid dotted roadside tree rows give way to irregular mixed-height avenues and continuous low *bocage* shrub/hedgerow banks along rural roads.
3. **B1-W3 — Weather-Reactive Ground, Roads, Roofs & Trees:** Extend the surface wetness/puddle/snow pipeline from airfields onto `terrain_common.gdshaderinc`, `network_common.gdshaderinc`, `structure_common.gdshaderinc`, `tree.gdshader`, and `tree_impostor.gdshader` via an engine-free `double`-only `WorldSurfaceWeatherModel`.
4. **B1-W4 — Low-Altitude 3D Ground Clutter Ring (`< 260 m AGL`):** Add a camera-snapped, zero-alloc GPU-instanced `MultiMesh` ring scattering biome-routed 3D grass tufts, meadow scrub, and stones around the aircraft below `260 m AGL`.

## Current State

- Foliage (`game/assets/shaders/tree.gdshader`, `tree_impostor.gdshader`) uses `diffuse_lambert, specular_disabled`, uniform `ROUGHNESS = 0.90`, no normal maps, and no backlit leaf translucency.
- Roadside vegetation (`src/IronSkies.FlightModel/World/RoadsideAvenuePlanner.cs`, `game/scripts/World/ForestStreamer.cs`) emits evenly spaced single-species poplars (`Kind = 0`), reading as regular dots across fields.
- Only `airfield.gdshader` reacts to `weather_wetness`, `weather_puddles`, and `weather_snow`; terrain, roads, roofs, and forests remain dry and snow-free during rainstorms and winter snowstorms.
- Ground below `250 m AGL` has zero 3D grass/scrub/rock geometry.
- Baseline Milestone A near-4K (`3608×2030`) London `High` sideways benchmark: `gpu50=6.67 ms`, `fps=143.5`, `gc0/1/2=1/0/0`.

## Requirements and Constraints

- **Engine-free `src/IronSkies.FlightModel`:** strictly `double` only (`0` `float` fields/locals in `Atmosphere`, zero `System.Math` transcendentals — use `DeterministicMath` or algebraic smoothstep curves) and `0 B/call`.
- **File-size ratchet (`tools/check_file_sizes.py`):** `ForestStreamer.cs` (`2,423` lines) must not grow; extract new hedgerow/surface-weather wiring into `ForestStreamer.Bocage.cs` (`partial`). Keep `ForestAssets` under `1,200` lines by splitting `ForestAssets.Bocage.cs` (`partial`). Keep all new C#/Python files `<= 1,200` lines.
- **ADR-0015 & Licensing (`tools/check_licenses.py`):** new procedural PNGs (`leaf_normal_atlas.png`, `impostor_normal_atlas.png`, `clutter_atlas.png`) and generator scripts (`tools/textures/gen_clutter_textures.py`) are protected original assets (`LICENSE-ASSETS.md`), registered in `docs/assets-and-licensing.md`.
- **Early-Z & GI discipline:** zero `discard`/`ALPHA` in `NETWORK_NO_DITHER` and `STRUCTURE_MERGED_BLOCK_INTACT`; `GIMode.Disabled` on all new `MultiMeshInstance3D` nodes.
- **Dry-day baseline invariance & GPU/GC budget:** zero shader/CPU overhead when `weather_wetness == 0 && weather_snow == 0` and when `AGL > 260 m`; near-4K London `High` sideways `gpu50 <= 8.0 ms`; `alloc` gate `< 1,024 B/f`.

## Plan

1. [x] Step 0 — Sync `main`, create `feature/0044-ground-photorealism-b1`, author Spec 0044.
2. [x] Step 1 (B1-W1) — Generate `leaf_normal_atlas.png` & `impostor_normal_atlas.png` (`gen_forest_textures.py --normals-only --self-test`), upgrade `tree.gdshader` / `tree_impostor.gdshader`, wire `ForestAssets.Bocage.cs` / `ForestStreamer.Bocage.cs`.
3. [x] Step 2 (B1-W2) — Extend `RoadsideAvenuePlanner` with mixed broadleaf + low *bocage* hedgerow segments (`Kind = 0/1/2`), add `RoadsideAvenuePlannerTests`, build hedgerow meshes & zero-alloc `ForestLayer`s.
4. [x] Step 3 (B1-W3) — Add `WorldSurfaceWeatherModel` (`double`-only) + `WorldSurfaceWeatherTests`, wire weather wetness/puddles/snow into `terrain_common.gdshaderinc`, `network_common.gdshaderinc`, `structure_common.gdshaderinc`, `tree*.gdshader`, and `WeatherVisualController.cs`.
5. [x] Step 4 (B1-W4) — Add `GroundClutterModel` + tests, generate `clutter_atlas.png`, add `ground_clutter.gdshader` & zero-alloc `GroundClutterRing.cs`, wire into `Main` / `MultiplayerMain` / `WeatherVisualController`.
6. [x] Step 5 — Run `godot --headless --path game --import`, capture Normandy (mid & low), London, Rain/Snow verification images, verify with `read_file`, run `run_gates.sh --changed main`, update wiki/spec, merge to `main`.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — all tests passing (`RoadsideAvenuePlannerTests` 9/9, `WorldSurfaceWeatherTests` + `RegionalWeatherTests` + `FleetEnvelopeTests` 202/202, `GroundClutterModelTests` 3/3).
- `dotnet build game/IronSkies.Game.csproj --disable-build-servers` — 0 warnings, 0 errors.
- `python3 tools/textures/gen_forest_textures.py --normals-only --self-test` — PASS (`leaf_normal_atlas.png` `1024×1024`, `impostor_normal_atlas.png` `1792×1280`).
- `python3 tools/textures/gen_clutter_textures.py --self-test` — PASS (`clutter_atlas.png` `512×512`, `alpha_mean=0.298`).
- `python3 tools/check_licenses.py && python3 tools/check_docs.py && python3 tools/check_file_sizes.py` — PASS (`0` issues).
- Visual verification (`build/ground-photorealism-b1/{normandy,normandy_low,normandy_field_low,london,normandy_rain,alps_snow}.png`): `0` shader compilation errors; organic *bocage* hedgerows & sunlit SSS forest relief in Normandy, glossy wet roads/fields in rain, mottled snow dusting on Munich roofs/rivers/evergreens in winter snowstorm, and `< 270 m AGL` 3D ground clutter ring active below cutoff.
- `./tools/run_gates.sh --changed main` passes cleanly on merged `main` (including `alloc` gate).

## Risks and Decisions

- `tree.gdshader` / `tree_impostor.gdshader` `BACKLIGHT` must scale with `night_gain`, cloud shadows (`1.0 - cs_w`), and winter leaf-off (`1.0 - winter_amount * v_is_deciduous`) so trees never glow at night or in heavy overcast.
- Hedgerow and clutter layers must strictly exclude airfields, water, bridges, roads, and urban footprints to avoid protruding bushes on runways or city streets.

## Remaining Work

- None — Milestone B1 complete; continuing directly to Spec 0045 (Milestone B2).

## Changelog

- 2026-12-15 — init — Created Spec 0044 on `feature/0044-ground-photorealism-b1` to deliver Milestone B1 of [ADR-0025](../adr/0025-ground-photorealism-pipeline.md).
- 2026-12-15 — done — Implemented B1-W1..W4 (`gen_forest_textures.py --normals-only`, `tree*.gdshader` Burley/SSS/normals/AO, `RoadsideAvenuePlanner` bocage hedgerows + `Forest*.Bocage.cs`, `WorldSurfaceWeatherModel` + wet/puddle/snow shading across terrain/roads/roofs/trees, `GroundClutterModel` + `GroundClutterRing.cs`); fixed L2 merged-block `hash12` snow mottle in `structure_common.gdshaderinc`, tuned conifer snow mottling, verified visual captures & full gates.
