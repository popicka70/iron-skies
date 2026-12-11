# 0028 — True 3D Volumetric Clouds and Synchronized Ground Shadows

**Status:** active
**Updated:** 2026-12-11
**Area:** atmosphere, weather, rendering, flight-model, packaging

> **Related specs, research & ADRs:** [`volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md) (approved Option C architecture), [`0024-regional-variable-weather.md`](0024-regional-variable-weather.md), [`0021-round-earth-world.md`](0021-round-earth-world.md), [`0015-view-range.md`](0015-view-range.md), [ADR-0006](../adr/0006-floating-origin.md), [ADR-0015](../adr/0015-open-code-protected-assets.md).

## Goal

Replace the sparse static billboard puffs (`Cloudscape`) and greyed-out sky dome (`SkyAtmosphereModel.ApplyWeather`) with a physically grounded **3D spherical-shell volumetric cloud renderer** (`CompositorEffect` at `PreTransparent`, Godot 4.7 Forward+ Vulkan compute) driven by `RegionalWeatherMap`, paired with a **synchronized 2D cloud shadow map** and **decoupled blue-sky / above-cloud visibility**. Pilots see continuous semi-transparent 3D clouds with flat bases, towering sunlit cauliflower tops, dark storm bellies, wind-driven drift, true in-cloud cockpit immersion, genuine blue sky through cloud breaks, and unobstructed `150–200 km` horizons above the cloud tops.

## Current state

- **Approved design:** [`docs/research/volumetric-3d-clouds.md`](../research/volumetric-3d-clouds.md) diagnosed the six root defects in `Cloudscape.cs`, `SkyAtmosphereModel.cs`, `WeatherVisualParams.cs`, `CloudShadowModel.cs`, and `ViewRangeController.cs`, and selected **Option C** (`CompositorEffect` `PreTransparent` compute volumetric renderer + sliding `400×400 km` regional weather texture + synchronized `512×512` 2D cloud shadow map).
- **Lane 1 (Phases 1 & 2):** Complete on `feature/0028-volumetric-clouds-core` — engine-free `VolumetricCloudModel`, sky/visibility decoupling, Godot 4.7 `CompositorEffect` (`PreTransparent`) compute volumetric clouds (`6` GLSL shaders + shared `volumetric_clouds_density.glslinc` + `water_plane.gdshader` sea-pass cloud compositing via persistent `Texture2Drd`), `6` verified `1280×720` `--globe` visual proofs in `docs/media/weather/volumetric-clouds/`, RX 9060 XT `--globe-profile` benchmarks (`+0.003 ms` `calm` early-out, `+0.125 ms` `gusty`, `+0.522 ms` `06-normandy-overlord-front`), and `2,617` passing unit tests.
- **Lane 2 (Phase 3):** Synchronized 2D `CloudShadowMap` wired into terrain, water, airfields, structures, and airframes — queued next, reusing `game/assets/shaders/volumetric_clouds_density.glslinc`.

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
3. [ ] **Phase 3 — Synchronized 2D `CloudShadowMap` & In-Cloud Cockpit Immersion (Lane 2):**
   - Add `512×512` R8 compute shadow-projection pass sharing `volumetric_clouds_density.glslinc` along `sun_dir`.
   - Bind shadow map into `terrain_common.gdshaderinc`, `water_plane.gdshader`, `airfield.gdshader`, `structure.gdshader`, and airframe direct-light attenuation.
   - Couple `VolumetricCloudModel` in-cloud optical density to subtle canopy condensation/mist (`CanopyWeatherFxModel`).
4. [ ] **Phase 4 — Polish, Night/Dawn/Arctic Parity & Full Release Gates:**
   - Verify dawn/dusk azimuthal scattering, moonlit silver linings, Arctic aurora cloud bounce, and sheet lightning across all 36 monthly + 5 curated + 4 local presets.
   - Run full `./tools/run_gates.sh` and exported Linux/Windows packaging checks.

## Acceptance and verification

```bash
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/gen_export_presets.py --check
./tools/run_gates.sh --jobs 2 --only build,unittest,python,licenses,mission
```

Visual proof suite (`1280×720` q88 JPEGs, `--globe` mode) under `docs/media/weather/volumetric-clouds/`:
- `01-scattered-cumulus-below.jpg`
- `02-broken-stratocumulus-below.jpg`
- `03-storm-front-wall.jpg`
- `04-above-clouds-sea.jpg`
- `05-inside-cloud-cockpit.jpg`
- `06-wind-advection-ab.jpg`

### Measured GPU performance (`--globe-profile`, RX 9060 XT, `1600×900`, `High` / `Msaa2X`, `vsync=Disabled`)

| Scenario | Run 1 `p50` | Run 2 `p50` | Run 3 `p50` | **3-Run Median `p50`** | **Delta vs `calm --no-clouds`** | Budget |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| `calm --no-clouds` (baseline) | `2.670 ms` | `2.670 ms` | `2.670 ms` | **`2.670 ms`** | `0.000 ms` | — |
| `calm` (volclouds early-out) | `2.673 ms` | `2.672 ms` | `2.683 ms` | **`2.673 ms`** | **`+0.003 ms`** | `<= 0.02 ms` PASS |
| `gusty` (`High`, `800×450` `2×2`, 48/6) | `2.795 ms` | `2.782 ms` | `2.798 ms` | **`2.795 ms`** | **`+0.125 ms`** | `<= 2.00 ms` PASS |
| `06-normandy-overlord-front` (`High` + rain/fog) | `3.192 ms` | `3.204 ms` | `3.192 ms` | **`3.192 ms`** | **`+0.522 ms`** | `<= 2.00 ms` PASS |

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

- Lane 2: Phase 3 (`CloudShadowMap` across terrain/water/airfields/structures/airframes + canopy mist, reusing `volumetric_clouds_density.glslinc`).
- Phase 4: Full parity sweep (dawn/dusk/night/aurora/lightning across all presets) and full release gates.

## Changelog

- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Created active spec 0028 for Option C volumetric 3D clouds and synchronized ground shadows (Phases 1–4).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Completed Lane 1 (Phases 1 & 2): added engine-free `VolumetricCloudModel` + tests (`AllocationProbe == 0L`, pure `double`/`DeterministicMath`), decoupled sky dome & above-cloud visibility (`WeatherVisualParams`, `SkyAtmosphereModel`, `ViewRangeController`), implemented `VolumetricCloudsCompositorEffect` (`PreTransparent`, startup GPU noise LUT baker, `400×400 km` sliding `VolumetricCloudWeatherField`, adaptive spherical-shell raymarcher + cirrus veil, 4 km rebase-safe temporal checkerboard reprojection, MSAA-safe bilateral composite), wired into `Main`/`MultiplayerMain`/`WeatherVisualController`, verified 6 `1280×720` `--globe` visual proofs and RX 9060 XT benchmarks (`+0.019 ms` calm early-out, `+0.105 ms` gusty, `+0.338 ms` overlord-front).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Visual quality & anti-slice refinement pass: upgraded detail LUT to `64³` RGBA8 (`1.0 MiB`), switched base LUT to Nubis Perlin-Worley and curl LUT to smooth low/mid-frequency potential, added wrap-invariant rotated multi-scale fields with diffeomorphic curl warp, width-coupled cumulus proportions, solid lower bellies with margin-only erosion, seamless storm-tower welding, noise-undulated cloud bases/tops, tighter anti-slice raymarching (`dt_fine` `20..200 m`, `max_iters` `96–156`, jittered step-back and sun-shadow marching, `18–68 km` detail distance fade), and persistent `Texture2Drd` sea-plane compositing in `water_plane.gdshader` eliminating in-cloud sea-horizon seams. Re-verified all 6 visual proofs and RX 9060 XT `--globe-profile` (`+0.001 ms` calm, `-0.025 ms` gusty, `+0.375 ms` overlord-front).
- 2026-12-11 — `feature/0028-volumetric-clouds-core` — Final visual polish pass: switched cloud base ramp and upper cauliflower sculpting in `volumetric_clouds_density.glslinc` to physical metres above base with `5120 m` wrap-invariant 3D Worley towers and extended `28–95 km` medium-detail fade + heightened dark-underbelly/sunlit-crest contrast in `volumetric_clouds_raymarch.glsl` (crisp billowing cumulus congestus in `03`), replaced anisotropic `vec2(1.0, 0.5)` stretch with isotropic distinct wrap-invariant orientations (`0°/-36.87°/+36.87°/90°`) eliminating diagonal chevron wedges (`02`, `06`), added neutral silver-grey skylight bounce for fair/stratocumulus bases plus continuous per-pixel Gaussian distance-weighted low-alpha stabilization in `volumetric_clouds_reproject.glsl` eliminating overhead stipple grain and `2×2` blockiness (`02`, `06`), and re-verified all 6 proofs + RX 9060 XT `--globe-profile` (`+0.003 ms` calm, `+0.125 ms` gusty, `+0.522 ms` overlord-front).
