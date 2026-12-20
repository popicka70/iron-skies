# 0058 — Realistic Shimmer-Free Multi-Genus Clouds & Synoptic Forecast Weather Maps

**Status:** done  
**Updated:** 2026-12-20  
**Area:** atmosphere, weather, rendering, UI, tools, docs

> **Related specs, research & ADRs:** [0024 — Regional variable weather](0024-regional-variable-weather.md), [0028 — True 3D volumetric clouds](0028-volumetric-3d-clouds.md), [`volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Elevate Iron Skies' clouds and continental weather maps from clean baseline volumetrics to **photorealistic, shimmer-free, meteorologically authentic multi-genus 3D clouds** and **real forecast-grade synoptic weather maps**:

1. **Zero ground/river bleed-through over clouds:** Transparent ground-plane shaders drawn after `PreTransparent` (`river.gdshader`, `flood_water.gdshader`, `aircraft_ground_shadow.gdshader`, `detonation_crater.gdshader`) must composite the live volumetric cloud radiance/transmittance buffer just like `water_plane.gdshader`, preventing dark rivers, shadows, and craters from showing sharply on top of white clouds.
2. **Real-world meteorological reference grounding:** Fetch open-licensed NASA GIBS MODIS/VIIRS satellite cyclone/front/high-pressure imagery (reference-only in git-ignored `reference-photos/weather/`), real ERA5 gridded synoptic snapshots (`data/weather/era5_synoptic_patterns.json`), and Natural Earth 110 m land polygons (`data/weather/europe_coastlines_ne110m.json`).
3. **Eliminate shimmering & expand WMO cloud morphology:** Stabilize temporal checkerboard reprojection and distance detail filtering, and distinguish realistic WMO cloud genera (cumulus humilis/mediocris/congestus, stratocumulus rolls, stratus/nimbostratus sheets, altocumulus/altostratus, cumulonimbus anvils, cirrus filaments) with physically calibrated optical depth and scattering.
4. **Spiraling rotating synoptic systems:** Model extratropical cyclone comma-cloud spirals, warm/cold/occluded frontal bands, dry slots, and anticyclone clearing rings deterministically in `IronSkies.FlightModel`.
5. **Forecast-grade continental weather maps:** Upgrade `WeatherMapPreviewModel` / `WeatherMapPreview` with accurate Natural Earth European coastlines, mean sea-level pressure isobars, synoptic frontal curves, curved wind streamlines/barbs, and satellite-style cloud shading while preserving `NetProtocol` backward compatibility.
6. **Full GPU visual & performance verification:** Confirm shimmer-free motion, complete river occlusion, authentic rotating spirals, and preserved frame budgets across `calm` and active storm presets.

## Requirements and constraints

- **Engine-free deterministic simulation core:** `src/IronSkies.FlightModel/Atmosphere/` uses `double` and `DeterministicMath` exclusively (no `float`, no `System.Math`, no Godot types, `AllocationProbe == 0L`).
- **GPU & frame-time budgets (`1600×900`, `High`):**
  - Clear-sky (`calm`) early-out delta `<= +0.02 ms`.
  - Active cloud + shadow GPU delta `<= +2.00 ms` over `calm --no-clouds`.
- **Backward compatibility:** Preserve `NetProtocol` wire compatibility, default uniform behavior on `river.gdshader` / `flood_water.gdshader` / `aircraft_ground_shadow.gdshader` / `detonation_crater.gdshader` when `cloud_vol_enabled = 0.0`, and `calm` baseline invariance.
- **File-size ratchet (`tools/check_file_sizes.py`):** All non-grandfathered C#/Python files stay `<= 1,200` lines; do not grow grandfathered `VolumetricCloudsCompositorEffect.cs` (`1,603`) or `tools/build_monthly_weather_presets.py` (`1,654`).
- **Licensing & privacy (ADR-0015):** All new GLSL shaders/includes are project-original protected assets (`LICENSE-ASSETS.md`). Third-party datasets are open-licensed and recorded in `docs/assets-and-licensing.md`. External fetch scripts send `IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)` with zero personal data. Never commit `reference-photos/`.

## Plan

1. [x] **Phase 1 — Meteorological pattern research & reference downloader (`tools/fetch_weather_patterns.py`):**
   - Fetch 8 NASA GIBS MODIS/VIIRS European synoptic satellite reference images into git-ignored `reference-photos/weather/` + `manifest.json`.
   - Fetch 5 gridded ERA5 synoptic snapshots (63 points each) into `data/weather/era5_synoptic_patterns.json` (CC BY 4.0).
   - Fetch and clip Natural Earth 110 m land polygons covering Europe + North Africa into `data/weather/europe_coastlines_ne110m.json` (Public Domain).
   - Record all datasets in `docs/assets-and-licensing.md` and pass `--self-test`.
2. [x] **Phase 2 — Eliminate transparent ground/river bleed-through over clouds:**
   - Extract shared `game/assets/shaders/volumetric_cloud_overlay.gdshaderinc` and reuse it in `water_plane.gdshader`, `river.gdshader` (plus matching fog uniforms + `fog_disabled`), `flood_water.gdshader`, `aircraft_ground_shadow.gdshader`, and `detonation_crater.gdshader`.
   - Bind live `cloud_vol_tex` / `cloud_vol_enabled` across terrain/sea/rivers (`TerrainWorld.Materials.cs`), flood water (`DamReservoirAndFloodRenderer`), aircraft ground shadows (`AircraftVisibilityFx`), and craters (`DetonationFxSystem`).
   - Verify with `--globe` capture above Normandy clouds over rivers (`build/gates/phase2-river-check.jpg`).
3. [x] **Phase 3 — Anti-shimmering & WMO multi-genus volumetric cloud realism:**
   - Added pure-`double` zero-alloc `CloudMorphologyParams` / `ClassifyMorphology` in `VolumetricCloudModel.cs`, upgraded `VolumetricCloudWeatherField.cs` to `128×128` coarse grid + `256×256` RGBA8 `tex_weather2` (circular `cos/sin` flow angle interpolation), and extracted `VolumetricCloudsCompositorEffect.Uniforms.cs` (`VolumetricCloudsCompositorEffect.cs` reduced `1,603 -> 1,390` lines, UBO `496 -> 512` bytes ending in `adv_delta_and_cone`).
   - Updated all 5 GLSL shaders for WMO genus morphology (St/Ns, Sc, Cu, welded Cb + sheared anvil, As/Ac, flow-aligned Ci/Cc/Cs), Nyquist pixel-footprint band-limiting (`VC_DETAIL_MED_M = 1280`, `VC_DETAIL_FINE_M = 512`), conservative 2×2 reverse-Z depth fetch, shimmer-free sun march, softened 1-tap `sky_ao`, gentle Beer-Powder (zero dark ink rims), 4-octave multiple scattering, wind-advected Catmull-Rom + Salvi YCoCg reprojection, and sky-disocclusion clearing.
   - Note: Godot's `.glsl` importer does not track `#include "*.glslinc"` changes; clear `game/.godot/imported/volumetric_clouds_*.{res,md5}` before `godot --headless --path game --import`.
   - Verified on RX 9060 XT (`1600×900`, `High`, `Msaa4X`, 8 s steady flight, zero SPIR-V/shader errors, 6 visual views + `--chase-sway 18,6,4`):
     - `calm --no-clouds`: `render-gpu` p50/p95 `3.595 / 3.726 ms`, `frame` p50/p95 `3.692 / 3.995 ms` (1,898 samples).
     - `calm` early-out: `render-gpu` p50/p95 `3.615 / 3.743 ms` (**`+0.020 ms` p50 / `+0.017 ms` p95** — within `<= +0.02 ms` budget).
     - `06-normandy-overlord-front`: `render-gpu` p50/p95 `5.430 / 5.661 ms` (**`+1.835 ms` p50 / `+1.935 ms` p95** — within `<= +2.00 ms` budget), `frame` p50/p95 `5.576 / 6.020 ms` (1,250 samples).
4. [x] **Phase 4 — Rotating spiraling synoptic weather fields (`IronSkies.FlightModel`):**
   - Added pure-`double`, zero-alloc `SynopticFieldModel` (`SynopticSystem`, `SynopticFieldSample`, `BakeFromRegions`, `EvaluateAt`, `ComputePressureHpa`) integrated into `RegionalWeatherMap` and `WeatherPreset` with zero `NetProtocol.cs` wire-format changes (bit-identical server/client bake from `WeatherRegion[]`).
   - Verified NH CCW/CW Rankine-Ekman wind rotation, logarithmic comma-cloud spirals + warm shield + occluded head + crisp dry slots, zero heap allocations, pure-double IL purity, and `169/169` weather/cloud/synoptic tests green.
5. [x] **Phase 5 — Forecast-grade continental weather map UI (`WeatherMapPreview`):**
   - Added Public Domain Natural Earth 110 m polygons (`EuropeanCoastlinesData.cs`, 8 polygons / 454 vertices, `IsClipBoundarySegment`), pure-`double` `WeatherMapForecastGeometry.cs` (logarithmic-spiral cold/warm/occluded fronts, marching-squares 4 hPa MSLP isobars + spaced labels, RK2 curved wind streamlines), `104×72` grid + satellite-style `EvaluateCloudsColor` in `WeatherMapPreviewModel.cs`, and `WeatherMapPreview.ForecastOverlays.cs` (land polygon fill, isobar pills, WMO fronts, streamlines + WMO wind barbs, centered `L`/`H` badges).
   - Verified visually via `Launcher --open-singleplayer --launcher-shot` across `01-atlantic-bomb-cyclone` (`weather_month=1`: Clouds/Radar/Wind) and `06-normandy-overlord-front` (`weather_month=6`: Clouds) with tightened `SpiralTightness = 1.05 + 0.35 * bestScore`.
6. [x] **Phase 6 — Visual & performance verification, wiki delta & release gates:**
   - Final 3D in-sky proof capture (`build/gates/phase6-checks/01-overlord-spiral-above-rivers.png`) and RX 9060 XT `--globe-profile` re-check with Phase 4 synoptic spiral active:
     - `06-normandy-overlord-front`: `render-gpu` p50/p95/p99 `5.374 / 5.599 / 5.792 ms` (**`+1.779 ms` p50 / `+1.873 ms` p95** vs `calm --no-clouds` `3.595 / 3.726 ms`, `frame` p50/p95 `5.509 / 5.973 ms`, 1,267 samples, ~181.5 FPS).
   - Distilled wiki updates into `docs/wiki/weather-and-clouds.md`, `docs/wiki/pitfalls-and-gotchas.md`, and `docs/wiki/owner-preferences.md`; updated `docs/specs/README.md` status to `done`.

## Acceptance and verification

```bash
python3 tools/fetch_weather_patterns.py --self-test
dotnet build game/IronSkies.Game.csproj
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~Weather|FullyQualifiedName~Cloud"
python3 tools/check_licenses.py
python3 tools/check_docs.py
python3 tools/check_file_sizes.py
```

- Phase 1: 8 non-trivial satellite reference JPEGs (`> 30 KB` each) under git-ignored `reference-photos/weather/`, valid compact `era5_synoptic_patterns.json` and `europe_coastlines_ne110m.json` (`< 300 KB` each), `--self-test` passes.
- Phase 2: Above-cloud `--globe` capture confirms rivers/shadows/craters are cleanly occluded by white clouds with zero dark bleed-through.
- Phases 3–6: Shimmer-free volumetric clouds, spiraling rotating synoptic cloud cover on both 3D sky and forecast map UI, zero-alloc deterministic tests, GPU perf within budget.

## Risks and decisions

- **Exactness of `blend_mix` cloud overlay:** Because `PreTransparent` already writes `C_terrain * T + L_cloud` to the framebuffer, premultiplying each transparent ground shader's outgoing color as `C_src * T + L_cloud` yields `((1 - alpha) * C_terrain + alpha * C_src) * T + L_cloud` algebraically for all `alpha` and `T` in `[0, 1]`. Adding `fog_disabled` on `river.gdshader` ensures Godot's post-fragment fog never re-tints the already-composited cloud radiance.
- **Grandfathered file sizes:** `VolumetricCloudsCompositorEffect.cs` (`1,603`) and `tools/build_monthly_weather_presets.py` (`1,654`) must not grow; keep new runtime plumbing in helper classes/partial files and shared `.gdshaderinc` includes.

## Remaining work

None.

## Changelog

- 2026-12-20 — `feature/0058-realistic-clouds-and-synoptic-weather-maps` — Completed Phase 6 (final 3D proof capture, RX 9060 XT perf re-check `+1.779 ms` p50 / `+1.873 ms` p95 on `06-normandy-overlord-front` with synoptic spirals active, wiki delta across `weather-and-clouds.md` / `pitfalls-and-gotchas.md` / `owner-preferences.md`, marked `done`).
- 2026-12-20 — `7bbd3697` — Completed Phase 5 (Natural Earth 110 m land polygons, `104×72` grid, marching-squares 4 hPa MSLP isobars + pills, WMO cold/warm/occluded fronts, RK2 streamlines + WMO wind barbs, centered `L`/`H` badges, tightened `SpiralTightness`, visually verified on Jan Bomb Cyclone & Jun Overlord Front).
- 2026-12-20 — `6f2c332d` — Completed Phase 4 (`SynopticFieldModel` rotating NH CCW/CW cyclones & anticyclones, comma-cloud spirals, dry slots, zero-alloc pure-double parity with zero `NetProtocol.cs` changes; `169/169` weather/cloud/synoptic tests green).
- 2026-12-20 — `20f4ea5a` — Completed Phase 3 (WMO multi-genus morphology, Nyquist band-limiting, anti-shimmer Catmull-Rom + Salvi YCoCg reprojection, shader polish pass, clean reimport, visual verification, and RX 9060 XT GPU profiling: `calm` `+0.020 ms`, `06-normandy-overlord-front` `+1.835 ms` p50). Also restored dropped `TickQuitAndGlobeProfile(delta)` call in `Main.FrameLoop.cs` (`1ee415d5`).
- 2026-12-20 — `feature/0058-realistic-clouds-and-synoptic-weather-maps` — Created Spec 0058 covering satellite/ERA5/coastline references, transparent ground/river cloud occlusion fix, anti-shimmering multi-genus volumetric clouds, rotating synoptic weather fields, and forecast-grade weather map UI.
