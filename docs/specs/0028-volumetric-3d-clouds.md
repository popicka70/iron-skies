# 0028 — True 3D Volumetric Clouds and Synchronized Ground Shadows

**Status:** done
**Updated:** 2026-12-11
**Area:** atmosphere, weather, rendering, flight-model, packaging

> **Related specs, research & ADRs:** [`volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md) (approved Option C architecture), [`0024-regional-variable-weather.md`](0024-regional-variable-weather.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [`0015-view-range.md`](0015-view-range.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Replace the sparse static billboard puffs (`Cloudscape`) and greyed-out sky dome (`SkyAtmosphereModel.ApplyWeather`) with a physically grounded **3D spherical-shell volumetric cloud renderer** (`CompositorEffect` at `PreTransparent`, Godot 4.7 Forward+ Vulkan compute) driven by `RegionalWeatherMap`, paired with a **synchronized 2D cloud shadow map** and **decoupled blue-sky / above-cloud visibility**. Pilots see continuous semi-transparent 3D clouds with flat bases, towering sunlit cauliflower tops, dark storm bellies, wind-driven drift, true in-cloud cockpit immersion, genuine blue sky through cloud breaks, and unobstructed `150–200 km` horizons above the cloud tops.

## Current state

- **Approved design:** [`docs/research/volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md) diagnosed the six root defects in `Cloudscape.cs`, `SkyAtmosphereModel.cs`, `WeatherVisualParams.cs`, `CloudShadowModel.cs`, and `ViewRangeController.cs`, and selected **Option C** (`CompositorEffect` `PreTransparent` compute volumetric renderer + sliding `400×400 km` regional weather texture + synchronized `512×512` 2D cloud shadow map).
- **Lane 1 (Phases 1 & 2):** Complete (`2ad1544d`) — engine-free `VolumetricCloudModel`, sky/visibility decoupling, Godot 4.7 `CompositorEffect` (`PreTransparent`) compute volumetric clouds (`6` GLSL shaders + shared `volumetric_clouds_density.glslinc` + `water_plane.gdshader` sea-pass cloud compositing via persistent `Texture2Drd`).
- **Lane 2 (Phases 3 & 4):** Complete on `feature/0028-volumetric-cloud-shadows` — synchronized `512×512` R8 (`256×256` every 2 frames on `Low`) GPU 2D `CloudShadowMap` (`volumetric_clouds_shadow.glsl` sharing `volumetric_clouds_density.glslinc`, persistent single-RID `PublishedShadowTex`, `140×140 km` world-locked sliding window with `0.80..0.97` radial horizon fade and `2°` twilight / `12 km` shift limits), bound via shared `cloud_shadow_map.gdshaderinc` across terrain (`terrain_common.gdshaderinc`), open sea (`water_plane.gdshader`), rivers (`river.gdshader`), airfields (`airfield.gdshader`), buildings/roads (`structure.gdshader`, `network.gdshader`), and forests (`tree.gdshader`, `tree_impostor.gdshader`, `tree_trunk.gdshader`), plus sun-projected aircraft/cockpit lighting (`WeatherVisualController` + `VolumetricCloudWeatherField.SampleAt`), in-cloud peripheral canopy condensation mist (`CanopyWeatherFxModel` + `spitfire_canopy_glass.gdshader` / `cockpit_passive_glass.gdshader`, crystal-clear reflector sightline), dawn/night/Arctic aurora parity polish (including between-deck clear-air coarse stepping and night ambient floor gating), `11` verified `1280×720` `--globe` visual proofs in `docs/media/weather/volumetric-clouds/`, RX 9060 XT `--globe-profile` benchmarks (`+0.002 ms` `calm` early-out, `+0.243 ms` `gusty`, `+0.743 ms` `06-normandy-overlord-front` WITH `512×512` `CloudShadowMap` active), and `2,620` passing unit tests.

## Requirements and constraints

- **Engine-free deterministic core:** `VolumetricCloudModel` (`src/IronSkies.FlightModel/Atmosphere/VolumetricCloudModel.cs`) uses `DeterministicMath` and `double` exclusively (no `float`, no `System.Math`, no Godot types, `AllocationProbe == 0L`). Wind advection wraps in double precision modulo `WrapPeriodMeters = 819_200.0 m` (synchronized with `CloudShadowModel.WrapPeriodMeters`) so 4 km floating-origin rebases never snap clouds.
- **Zero-cost clear-sky (`calm`) early-out:** When local sliding weather-field maximum cloud coverage `<= 0.01`, skip volumetric raymarch, reprojection, and composite passes (`<= 0.02 ms` delta on `--globe-profile` calm baseline).
- **Headless / server safety:** `VolumetricCloudsCompositorEffect` cleanly no-ops when `RenderingServer.GetRenderingDevice() == null`, `--no-clouds` is passed, or `--legacy-clouds` selects legacy `Cloudscape` fallback. Zero impact on headless tests (`--takeoff-test`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, dedicated server).
- **GPU & VRAM budgets (RX 9060 XT, `1600×900` / `1920×1080`):**
  - Startup procedural GPU noise LUTs: `~9.1 MiB` VRAM (`128³` base + `64³` detail + `128²` curl + `64²` blue noise), zero committed binary assets on disk (ADR-0015 Protected).
  - Total cloud VRAM (LUTs + weather field + ping-pong history): `<= 24 MiB`.
  - Quality tiers mapped from `GraphicsQualityPreset`:
    - `Low`: `0.25×` res, `2×2` checkerboard, `28` primary / `4` light steps (`~0.45 ms` target)
    - `Medium`: `0.5×` res, `2×2` checkerboard, `36` primary / `5` light steps (`~0.85 ms` target)
    - `High` (default): `0.5×` res, `2×2` checkerboard, `48` primary / `6` light steps (`<= 2.0 ms` added cost over baseline; `~1.15 ms` target)
    - `Ultra`: `0.5×` res, `1×1` full half-res, `64` primary / `6` light steps (`~1.95 ms` target)
- **Cockpit & MSAA integrity:** Running at `PreTransparent` ensures clouds render behind `canopy_glass`, `ArmourPane`, gunsight reticle, prop blur, tracers, and rain, with reverse-Z opaque depth occlusion and MSAA (`Disabled`/`2x`/`4x`) compositing compatibility.
- **Licensing (ADR-0015):** All new GLSL shaders and GPU baker sources are project-original protected assets (`LICENSE-ASSETS.md`); `python3 tools/check_licenses.py` must pass.

## Plan

1. [x] **Phase 1 — Engine-free `VolumetricCloudModel` + Sky & Above-Cloud Visibility Decoupling (Lane 1):**
   - Add `src/IronSkies.FlightModel/Atmosphere/VolumetricCloudModel.cs` (wrapped wind advection, altitude band classifier, overhead optical transmittance, `VolumetricCloudQualityConfig`, fallback uniform cloud profiles for `breezy`/`gusty`/`stormy` while keeping `calm` clear).
   - Update `WeatherVisualParams.Compute` so `underDeck` decays smoothly to `0.0` above `HighestCloudTopMslM`.
   - Decouple `SkyAtmosphereModel.ApplyWeather` so overcast cloud cover no longer paints the upper Rayleigh sky dome slate grey.
   - Update `ViewRangeController` to cap sub-cloud haze below `LowCloud.TopMslM` / `HighestCloudTopMslM` when `FogTopMslM` is unset so above-cloud flight restores `150–200 km` horizon clarity.
   - Add `tests/IronSkies.FlightModel.Tests/VolumetricCloudModelTests.cs` (advection wrap, rebase invariance, altitude band, quality presets, `AllocationProbe == 0L`, IL purity).
2. [x] **Phase 2 — Godot 4.7 `CompositorEffect` (`PreTransparent`) Compute Volumetric Clouds (Lane 1):**
   - Add shared GLSL density helper (`game/assets/shaders/volumetric_clouds_density.glslinc`) cleanly structured for Lane 2's 2D shadow projection.
   - Add startup GPU compute LUT bakers (`128³` Nubis Perlin-Worley + Worley FBM, `64³` multi-octave Worley + wispy Perlin detail erosion, `128²` smooth curl warp, `64²` blue noise).
   - Add `VolumetricCloudWeatherField` (`256×256` RGBA16F × 2 sliding `400×400 km` window sampled from `RegionalWeatherMap`).
   - Add `VolumetricCloudsCompositorEffect` + spherical-shell raymarch (with high cirrus veil, multi-scattering sun march, dual-HG phase, Beer-Powder, dawn/dusk/night/aurora/lightning parity), rebase-safe temporal checkerboard reprojection (`3×3` YCoCg clamp + depth-edge rejection + angular-velocity decay), and MSAA-safe depth-aware bilateral upsample composite.
   - Wire into `Main.cs`, `MultiplayerMain.cs`, `WeatherVisualController.cs`, and `GraphicsQualityApplier.cs`; suppress legacy `Cloudscape` quad puffs when active (preserving `--no-clouds` and `--legacy-clouds`).
   - Capture and verify 6-scene visual proof suite in `docs/media/weather/volumetric-clouds/` and record `--globe-profile` GPU timings.
3. [x] **Phase 3 — Synchronized 2D `CloudShadowMap` & In-Cloud Cockpit Immersion (Lane 2):**
   - Added `game/assets/shaders/volumetric_clouds_shadow.glsl` (`512×512` R8 on Medium/High/Ultra, `256×256` every 2 frames on Low) sharing `volumetric_clouds_density.glslinc` along `sun_dir` across a world-locked `140×140 km` sliding window (`546.875 m` snap, `0.80..0.97` radial edge fade, `2°` twilight cutoff, `12 km` projection shift cap, `0.00 ms` `calm`/night early-out) into persistent single-RID `PublishedShadowTex` (`Texture2Drd`).
   - Added shared `game/assets/shaders/cloud_shadow_map.gdshaderinc` and bound `CloudShadowMap` across `terrain_common.gdshaderinc`, `water_plane.gdshader`, `river.gdshader`, `airfield.gdshader`, `structure.gdshader`, `network.gdshader`, `tree.gdshader`, `tree_impostor.gdshader`, and `tree_trunk.gdshader` (preserving legacy `sample_cloud_shadow()` as fallback when `cloud_shadow_map_enabled < 0.5`), plus sun-projected aircraft/cockpit direct-light transmittance in `WeatherVisualController`.
   - Coupled `VolumetricCloudModel` in-cloud optical immersion density to subtle peripheral canopy condensation/mist in `CanopyWeatherFxModel`, `PrecipitationController`, `SpitfireCockpit.CanopyWeatherRig`, `spitfire_canopy_glass.gdshader`, and `cockpit_passive_glass.gdshader` (strictly `0.0` outside clouds/calm; center reflector reticle stays 100% unobstructed).
4. [x] **Phase 4 — Polish, Night/Dawn/Arctic Parity & Full Release Gates (Lane 2):**
   - Verified dawn/golden hour, moonlit night + Arctic aurora cloud bounce, storm shadow boundaries, above-clouds shadow alignment, and in-cloud cockpit clarity across `11` `--globe` proofs (`01`–`11`); fixed between-deck clear-air stepping and night ambient floor gating in `volumetric_clouds_raymarch.glsl`.
   - Re-benchmarked RX 9060 XT `1600×900` `High` `--globe-profile` with `512×512` `CloudShadowMap` active (`+0.002 ms` calm, `+0.243 ms` gusty, `+0.743 ms` overlord-front; all well inside `<= 2.00 ms`), extended `VolumetricCloudModelTests` (`2,620` unit tests), and passed release gates (`build`, `unittest`, `python`, `licenses`, `mission`, `destruction`, `check_takeoffs.py` for `spitfire-mk9`/`p51d-25`, `gen_export_presets.py --check`).

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/gen_export_presets.py --check
./tools/run_gates.sh --jobs 2 --only build,unittest,python,licenses,mission
```

Visual proof suite (`1280×720` q88 JPEGs, `--globe` mode) under `docs/media/weather/volumetric-clouds/`:
- `01-scattered-cumulus-below.jpg` (refreshed with synchronized shadows across Normandy fields, villages, poplar rows, and 1944 ALG runway)
- `02-broken-stratocumulus-below.jpg`
- `03-storm-front-wall.jpg`
- `04-above-clouds-sea.jpg`
- `05-inside-cloud-cockpit.jpg`
- `06-wind-advection-ab.jpg`
- `07-cumulus-ground-shadows.jpg` (cumulus street casting synchronized cool sky-lit shadows seamlessly across fields, towns, forests, and Channel sea)
- `08-storm-shadow-boundary.jpg` (cold-front storm deck & blue-sky rift casting synchronized storm shadow and sunlit corridor across Normandy coast, villages, and sea)
- `09-dawn-golden-clouds.jpg` (golden-hour sunrise cumulus lit warm gold-apricot against cobalt zenith with long synchronized low-sun ground shadows)
- `10-night-moonlit-clouds.jpg` (Bergen Arctic night with stars, emerald/violet Aurora Borealis, searchlights, blackout city, and moonlit/aurora-lit broken volumetric clouds)
- `11-above-clouds-shadows.jpg` (above-clouds cumulus sea at 3,800 m showing exact synchronized ground & English Channel shadows through blue-sky openings)

### Measured GPU performance (`--globe-profile`, RX 9060 XT, `1600×900`, `High` / `Msaa2X`, `vsync=Disabled`, Phases 1–4 with `512×512` `CloudShadowMap` active)

| Scenario | Run 1 `p50` | Run 2 `p50` | Run 3 `p50` | **3-Run Median `p50`** | **Delta vs `calm --no-clouds`** | Budget |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `calm --no-clouds` (baseline) | `2.737 ms` | `2.752 ms` | `2.743 ms` | **`2.743 ms`** | `0.000 ms` | — |
| `calm` (volclouds + shadow early-out) | `2.752 ms` | `2.744 ms` | `2.745 ms` | **`2.745 ms`** | **`+0.002 ms`** | `<= 0.02 ms` PASS |
| `gusty` (`High`, `800×450` `2×2` + `512²` shadow) | `2.993 ms` | `2.986 ms` | `2.984 ms` | **`2.986 ms`** | **`+0.243 ms`** | `<= 2.00 ms` PASS |
| `06-normandy-overlord-front` (`High` + rain/fog + `512²` shadow) | `3.489 ms` | `3.486 ms` | `3.463 ms` | **`3.486 ms`** | **`+0.743 ms`** | `<= 2.00 ms` PASS |

Notes:
- In `calm`, the early-out skips GPU LUT initialization and all compute/draw dispatches completely (`[volclouds]` never allocates Vulkan buffers until an active cloud preset is loaded).
- Secondary tiny viewports (`< 256×144`, e.g., `192×64` Spitfire cockpit rear-view mirror) are skipped so they never thrash or reset the primary viewport's temporal history buffers.

## Risks and decisions

- **MSAA compositing at `PreTransparent`:** `High` (`Msaa2X`) and `Ultra` (`Msaa4X`) render opaques, sky, and transparents into the MSAA color layer (`GetColorLayer(0, msaa: true)`). Writing volumetric output via a compute `image2D` into the resolved non-MSAA color buffer would be overwritten when Godot resolves MSAA after the transparent pass. Instead, all heavy raymarching and temporal reprojection run in compute shaders on single-sample half-res buffers (reading resolved depth via `AccessResolvedDepth = true`), and the final depth-aware bilateral upsample composites via a 3-vertex fullscreen triangle graphics pass with hardware blend (`ONE`, `SRC_ALPHA`, outputting `vec4(inscatter, transmittance)`) directly onto the active color layer (MSAA when MSAA > 1, single-sample otherwise).
- **Detail 3D LUT format:** Vulkan storage images (`image3D`) require `RGBA8` (`R8G8B8A8_UNORM`) rather than `RGB8` on RADV/Vulkan drivers; `64×64×64` `RGBA8` costs `1.0 MiB` (`~10 m` texels at `VC_DETAIL_FINE_M = 640 m`) with multi-octave Worley billows (RGB) and wispy Perlin turbulence (A).
- **Sea-plane transparent compositing (`water_plane.gdshader`):** Because `water_plane.gdshader` uses `blend_mix` (Transparent pass) for shallow shoreline fades, it renders after `PreTransparent`. Publishing the reprojected cloud radiance/transmittance into a single persistent `Texture2Drd` (`_publishedCloudTex`, updated via GPU `TextureCopy`) and applying distance depth fog before Beer-Lambert cloud compositing in `water_plane.gdshader` prevents the ocean from overwriting volumetric clouds during in-cloud, storm-front, and above-cloud over-water flight while keeping clouds cleanly behind cockpit glass, gunsight reticle, prop blur, and rain.
- **Legacy `presets.json` invariance:** Built-in `calm`, `breezy`, `gusty`, and `stormy` in `presets.json` keep their existing JSON untouched so `WeatherVisualParamsTests` and `RegionalWeatherTests` stay invariant; `VolumetricCloudModel` provides deterministic volumetric fallback decks for `breezy`/`gusty`/`stormy` while keeping `calm` strictly `0.0` coverage (`0.00 ms` early-out).
- **Alternatives rejected:** Upgraded 3D billboard clusters (Option A — excessive fill-rate overdraw, camera-roll quad popping, no true in-cloud optical depth) and full-res transparent spatial quad (Option B — `8–18 ms` cost and fragile cockpit glass sort order). See [`volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md).

## Remaining work

None — Spec 0028 (Phases 1–4) is complete.

## Changelog

- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Created active spec 0028 for Option C volumetric 3D clouds and synchronized ground shadows (Phases 1–4).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Completed Lane 1 (Phases 1 & 2): added engine-free `VolumetricCloudModel` + tests (`AllocationProbe == 0L`, pure `double`/`DeterministicMath`), decoupled sky dome & above-cloud visibility (`WeatherVisualParams`, `SkyAtmosphereModel`, `ViewRangeController`), implemented `VolumetricCloudsCompositorEffect` (`PreTransparent`, startup GPU noise LUT baker, `400×400 km` sliding `VolumetricCloudWeatherField`, adaptive spherical-shell raymarcher + cirrus veil, 4 km rebase-safe temporal checkerboard reprojection, MSAA-safe bilateral composite), wired into `Main`/`MultiplayerMain`/`WeatherVisualController`, verified 6 `1280×720` `--globe` visual proofs and RX 9060 XT benchmarks (`+0.019 ms` calm early-out, `+0.105 ms` gusty, `+0.338 ms` overlord-front).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Visual quality & anti-slice refinement pass: upgraded detail LUT to `64³` RGBA8 (`1.0 MiB`), switched base LUT to Nubis Perlin-Worley and curl LUT to smooth low/mid-frequency potential, added wrap-invariant rotated multi-scale fields with diffeomorphic curl warp, width-coupled cumulus proportions, solid lower bellies with margin-only erosion, seamless storm-tower welding, noise-undulated cloud bases/tops, tighter anti-slice raymarching (`dt_fine` `20..200 m`, `max_iters` `96–156`, jittered step-back and sun-shadow marching, `18–68 km` detail distance fade), and persistent `Texture2Drd` sea-plane compositing in `water_plane.gdshader` eliminating in-cloud sea-horizon seams. Re-verified all 6 visual proofs and RX 9060 XT `--globe-profile` (`+0.001 ms` calm, `-0.025 ms` gusty, `+0.375 ms` overlord-front).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Final visual polish pass: switched cloud base ramp and upper cauliflower sculpting in `volumetric_clouds_density.glslinc` to physical metres above base with `5120 m` wrap-invariant 3D Worley towers and extended `28–95 km` medium-detail fade + heightened dark-underbelly/sunlit-crest contrast in `volumetric_clouds_raymarch.glsl` (crisp billowing cumulus congestus in `03`), replaced anisotropic `vec2(1.0, 0.5)` stretch with isotropic distinct wrap-invariant orientations (`0°/-36.87°/+36.87°/90°`) eliminating diagonal chevron wedges (`02`, `06`), added neutral silver-grey skylight bounce for fair/stratocumulus bases plus continuous per-pixel Gaussian distance-weighted low-alpha stabilization in `volumetric_clouds_reproject.glsl` eliminating overhead stipple grain and `2×2` blockiness (`02`, `06`), and re-verified all 6 proofs + RX 9060 XT `--globe-profile` (`+0.003 ms` calm, `+0.125 ms` gusty, `+0.522 ms` overlord-front).
- 2026-12-11 — `feature/0028-volumetric-cloud-shadows` — Completed Lane 2 (Phases 3 & 4) and closed Spec 0028: added synchronized `512×512` R8 (`256×256` every 2 frames on `Low`) GPU `CloudShadowMap` (`volumetric_clouds_shadow.glsl` sharing `volumetric_clouds_density.glslinc`, persistent `PublishedShadowTex`, `140×140 km` world-locked sliding window with `0.80..0.97` radial edge fade and `2°` twilight / `12 km` shift limits), bound via shared `cloud_shadow_map.gdshaderinc` across terrain, sea, rivers, airfields, structures/networks, and forests (keeping legacy `sample_cloud_shadow()` as fallback), wired sun-projected aircraft/cockpit transmittance (`VolumetricCloudWeatherField.SampleAt` + `VolumetricCloudModel.EvaluateLocalSunTransmittance`) and subtle peripheral in-cloud canopy condensation mist (`CanopyWeatherFxModel` + cockpit glass shaders), fixed between-deck clear-air stepping and night ambient floor gating in `volumetric_clouds_raymarch.glsl`, verified 6 new/refreshed `--globe` proofs (`01`, `07`–`11`), RX 9060 XT `--globe-profile` (`+0.002 ms` calm, `+0.243 ms` gusty, `+0.743 ms` overlord-front), `2,620` unit tests, and release gates.
