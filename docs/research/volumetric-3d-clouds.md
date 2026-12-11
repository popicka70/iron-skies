# Research: True 3D Volumetric Clouds & Synchronized Ground Shadows

- **Date:** 2026-12-11
- **Status:** Complete (pre-spec technical diagnosis & architecture design)
- **Target Engine / Runtime:** Godot `4.7.2` Forward+ (Vulkan `1.4`, tested host GPU: AMD Radeon RX 9060 XT / RADV GFX1200)
- **Related Specs & Code:**
  - [`0024-regional-variable-weather.md`](../specs/0024-regional-variable-weather.md)
  - [`0021-round-earth-world.md`](../specs/0021-round-earth-world.md)
  - [`0015-view-range.md`](../specs/0015-view-range.md)
  - [`Cloudscape.cs`](../../game/scripts/World/Cloudscape.cs) · [`cloud_billboard.gdshader`](../../game/assets/shaders/cloud_billboard.gdshader)
  - [`SkyAtmosphereModel.cs`](../../game/scripts/World/SkyAtmosphereModel.cs) · [`WeatherVisualParams.cs`](../../src/IronSkies.FlightModel/Atmosphere/WeatherVisualParams.cs) · [`CloudShadowModel.cs`](../../game/scripts/World/CloudShadowModel.cs) · [`ViewRangeController.cs`](../../game/scripts/World/ViewRangeController.cs)

---

## Executive Summary

Owner flight testing on overcast/broken continental weather presets revealed six coupled defects in the current sky/cloud pipeline: *"We still do not have clouds. The weather only gets gray when I fly in a cloudy area... Clouds should be semitransparent objects. They cast shadow on ground. They move with wind. They have base and top. Flying above clouds one gets unobstructed view around and limited view below. Depending on situation one can see more or less blue sky. We only have tiny clouds but not the cloudy weather."*

Inspecting the live implementation confirms the exact root causes: the sky dome itself is repainted slate grey whenever `TotalCloudCoverage` rises, while `Cloudscape` only spawns sparse `128×128` radial-falloff `QuadMesh` billboards (`22` low-cloud slots per `256 km²` near tile) that are static (zero wind drift), flat-shaded at midday, detached from ground cloud shadows, fade out near the camera instead of permitting in-cloud flight, and allow sub-cloud visibility haze to leak above cloud tops.

The recommended solution is **Option C**: a Godot `4.7` **`CompositorEffect` (`PreTransparent`) compute-shader spherical-shell volumetric cloud renderer** with temporal checkerboard reprojection, fed by a player-centered **Regional Weather Field texture** and paired with a **synchronized 2D Cloud Shadow Map compute pass** across terrain, water, airfields, structures, and airframes — plus **sky/visibility decoupling** so blue sky remains physical behind real clouds and climbing above cloud tops reveals an unobstructed `150–200 km` horizon.

---

## 1. Problem Diagnosis — Why Clouds Currently Read as Tiny Puffs in a Grey Sky

Every visual complaint traces directly to six concrete mechanisms currently active on `main`:

1. **The sky dome itself is repainted grey (`SkyAtmosphereModel.ApplyWeather` L417–450 + `WeatherVisualParams.Compute` L57–75):**
   - `WeatherVisualParams.Compute` derives `OvercastFactor` up to `1.0` from `TotalCloudCoverage` (`SmoothStep(0.22, 0.98, sample.TotalCloudCoverage) * 0.85` plus storm boost).
   - `SkyAtmosphereModel.ApplyWeather` then lerps `SkyTopColor` (`92%` at `OvercastFactor = 1.0`) and `SkyHorizonColor` toward uniform slate grey (`stormTop = Rgb(0.26, 0.30, 0.36)`, `stormHorizon = Rgb(0.39, 0.43, 0.48)`).
   - Consequently, flying into a cloudy region turns the **entire background sky dome** grey before any cloud geometry is drawn. Worse, even when climbing above `HighestCloudTopMslM`, `underDeck = 1.0 - 0.72 * SmoothStep(150.0, 1100.0, aboveM)` leaves `28%` residual overcast factor, permanently greying out the sky above the cloud tops.

2. **Clouds are sparse, soft-edged 2D billboards ("tiny clouds", `Cloudscape.cs` L711–801, L1220–1250):**
   - In `--globe` regional mode, `BuildRegionalGlobeTile` allocates only `22` low-cloud slots, `10` mid-cloud slots, and `6` high-cloud slots per `16×16 km` (`256 km²`) near tile (and `12 / 5 / 3` per `32×32 km` far tile).
   - Each slot emits `2–4` spherical camera-facing `QuadMesh` billboards textured with a single `128×128` Simplex FBM texture whose alpha is attenuated by `radial * radial`. Even at `coverage = 0.99`, opaque cores occupy only ~`12–18%` of the solid angle of the sky vault, reading as tiny isolated tufts floating against the artificially greyed sky.
   - Because `QuadMesh` has planar `NORMAL = vec3(0, 0, 1)` facing the camera (`cloud_billboard.gdshader` L94), rolling or banking rotates all puffs around the view axis and offers zero true 3D stratocumulus sheet continuity or flat condensation bases.

3. **Flat midday lighting without cauliflower tops vs. dark bases (`cloud_billboard.gdshader` L124–128):**
   - On `main`, midday cloud scattering is intentionally suppressed for `cos_theta < 0.60` (`midday_near_sun = smoothstep(0.60, 0.96, cos_theta) * 0.24`), and per-vertex albedo is uniform across a puff cluster (`RegionalPuffData.Modulate`). There is no vertical optical-depth integration, sun-march self-shadowing, or Beer-Powder crest contrast to separate dazzling sunlit tops from heavy dark bases.

4. **Zero wind advection & disconnected ground shadows (`Cloudscape.cs` + `CloudShadowModel.cs` + `terrain_common.gdshaderinc` L159–178):**
   - `simTimeSec` is never passed to `Cloudscape`: tile hashes and puff world coordinates remain frozen regardless of wind speed or sortie duration.
   - Meanwhile, terrain and sea shadows (`sample_cloud_shadow()` in `terrain_common.gdshaderinc` L159–178 driven by `CloudShadowModel.Compute`) evaluate a synthetic 2-octave 2D `value_noise` field drifting at `windSpeed * 1.25`. Shadows glide across hills and rivers with **zero geometric correspondence** to visible clouds overhead.

5. **Surface rain/cloud visibility haze leaks into high-altitude air (`ViewRangeController.cs` L160–187):**
   - `ViewRangeController` clamps `outer` (`ViewRangeForAltitude` / `ClearViewRangeForAltitude`) against `1.5 * effectiveVisibilityKm * 1000.0`, and `WeatherVisualController.Update` applies volumetric/depth fog up to that range.
   - When a regional preset or sub-cloud rain belt has `visibilityKm = 4–8 km` without an explicit `FogTopMslM`, sub-cloud boundary haze persists above the clouds, muting both the cloud sea below and the distant horizon above.

6. **Billboard proximity fade prevents real in-cloud immersion (`cloud_billboard.gdshader` L101):**
   - Near-camera puffs dissolve cleanly at `alpha *= smoothstep(20.0, 75.0, cam_dist)` so hard quad intersections against the cockpit camera are invisible. Flying into a thick cumulus head simply makes nearby clouds vanish while leaving the pilot inside uniform environment fog instead of continuous semi-transparent billowing vapor.

---

## 2. Target Visual & Simulation Requirements

Synthesizing physical atmospheric optics with the four owner reference scenes produces six concrete behavioural contracts:

1. **Continuous semi-transparent 3D cloud volumes across the sky:**
   - Support the full meteorological spectrum from clear blue sky, through scattered fair-weather *cumulus humilis* (`20–40%` cover with large sunlit gaps), broken/overcast *stratocumulus* sheets (`70–95%` cover showing blue windows between billowing lobes), up to dense multi-kilometre *cumulus congestus* and *cumulonimbus* storm walls with dark flat bases and sunlit anvil/cauliflower crowns.
2. **Physical base and top altitudes driven by `RegionalWeatherMap`:**
   - Respect `SampleAt` layer bands (`LowCloud`, `MidCloud`, `HighCloud` `BaseMslM` and `TopMslM`, plus `IsStormCell` vertical towers) continuously across terrain tiles — no discrete billboard pop-in or altitude discontinuities.
3. **Wind-driven motion (`simTimeSec` deterministic advection):**
   - Each deck drifts cleanly along local/regional `WindVelocityEnu` (with optional altitude wind shear across low/mid/high layers and slow internal convective boil/erosion), wrapped in double precision modulo a large periodic world domain (`WrapPeriodMeters`) so 4 km floating-origin rebases (`RenderOrigin` / `GlobeRender`) never snap or jitter.
4. **Geometrically synchronized ground & airframe shadows:**
   - Every cumulus puff and overcast deck must cast its exact shadow onto terrain, forests, water, runways, buildings, and aircraft along `sun_dir` (softened proportionally by cloud base height and solar elevation).
5. **Above-cloud unobstructed flight:**
   - Climbing above `TopMslM` must restore pure unobstructed blue sky, solar disc brightness, and `150–200 km` horizontal visibility around the horizon, while looking *down* onto a three-dimensional carpet of sunlit cloud tops that obscures or breaks views of the ground proportionally to layer coverage and optical thickness.
6. **True semi-transparent in-cloud transit & cockpit integrity:**
   - Flying inside `[BaseMslM, TopMslM]` integrates optical transmittance continuously from `0.05 m` ahead of the cockpit camera (`_camera.Near = 0.05f`), reducing forward visibility gradually while keeping cockpit instruments, `ArmourPane`, reflector reticle, prop blur, tracers, and canopy raindrops properly composited over/in front of exterior clouds with zero alpha-sort popping.

---

## 3. Architecture Evaluation (Godot 4.7 Forward+ Vulkan 1.4)

Three rendering architectures were evaluated against Iron Skies' constraints (`forward_plus`, Vulkan `1.4`, `msaa_3d = 0`, `Camera3D.Near = 0.05 m`, `Far >= 120–215 km`, curved Earth `--globe` radius `6,371,000 m`, cockpit glass & HUD/reticle transparency, headless Linux server & CI safety):

### Option A — Upgraded 3D Billboard / Volumetric Particle Clusters
- **Concept:** Increase `Cloudscape` puff count `10×`–`20×`, use 6-way normal/lightmap impostor sheets (`R/G/B` directional lighting + alpha) oriented around world up.
- **Pros:** Low conceptual departure from current `Cloudscape.cs`; minimal shader complexity.
- **Cons (fatal):**
  - Achieving a continuous `85–100%` stratocumulus overcast out to `160 km` requires `15–40×` transparent overdraw across the entire screen, blowing up fill-rate bandwidth when inside or skimming cloud bases.
  - Camera roll during dogfight manoeuvres causes visible billboard card rotation/popping and broken depth-sorting against adjacent puffs.
  - Cannot natively cast accurate, continuous 2D shadows along `sun_dir`, and still fails true continuous optical density when flying inside clouds.
- **Verdict:** **Rejected.** Keep `Cloudscape` only as an isolated legacy fallback if `--legacy-clouds` were ever desired, or retire cleanly once Option C ships.

### Option B — Fullscreen Transparent Spatial Quad (`hint_depth_texture`)
- **Concept:** Attach a camera-space `QuadMesh` in the transparent pass (`depth_draw_never`), sample `hint_depth_texture`, and raymarch per full-resolution fragment.
- **Pros:** Can sit in the existing `.gdshader` ecosystem without `RenderingDevice` boilerplate.
- **Cons (fatal):**
  - Full-resolution volumetric raymarching (`1920×1080` or `2560×1440` × `48–80` steps) without compute-shader half-res/checkerboard reprojection consumes `8–18 ms` per frame.
  - Adding temporal reprojection to a spatial shader requires managing secondary `SubViewport` ping-pong render targets, camera matrices, and reverse-Z depth mismatch manually.
  - Transparent pass ordering between the cloud quad, `spitfire_canopy_glass.gdshader`, `ArmourPane`, gunsight reticle, `spitfire_prop_blur.gdshader`, tracers, and rain particles is fragile (`render_priority` battles when flying *into* clouds).
- **Verdict:** **Rejected.**

### Option C — Godot 4.7 `CompositorEffect` (`PreTransparent`) Compute Shader + Regional Weather Texture + 2D Shadow Map (**Recommended**)
- **Concept:** Implement a C# `CompositorEffect` (hooked at `EffectCallbackTypeEnum.PreTransparent`) using Godot's Vulkan `RenderingDevice` compute pipeline:
  - Runs **after** opaque geometry (terrain, far curved mesh, forests, structures, aircraft fuselages, opaque cockpit frames/dashboard) and sky dome rendering, and **before** any transparent pass (`canopy_glass`, K-14/Revi reticle, prop blur discs, precipitation, tracers, volumetric smoke).
  - Guarantees automatic opaque terrain/aircraft/cockpit occlusion via the scene depth buffer (`RenderSceneBuffersRD.GetDepthTexture()`), automatic sky compositing behind clouds, and **zero** transparency sorting bugs with cockpit glass or gunsight reticles.

```
[Terrain / Structures / Aircraft Opaques + Blue Sky Dome]
                         │ (Scene HDR Color + Reverse-Z Depth + Velocity)
                         ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ CompositorEffect :: PreTransparent (C# + Vulkan Compute, ~8.5–18 MiB)    │
│                                                                            │
│  1. Weather Field Stream (256x256 RGBA16F x2, 400x400 km sliding window)   │
│     └─ Samples RegionalWeatherMap.SampleAt incrementally around camera     │
│                                                                            │
│  2. 2D Cloud Shadow Map Compute Pass (512x512 R8, 120x120 km)              │
│     └─ Projects exact advected density field along sun_dir                 │
│     └─ Bound to terrain_common, water_plane, airfield, structure, airframe │
│                                                                            │
│  3. Half-Res Volumetric Raymarch + Checkerboard Temporal Reprojection      │
│     ├─ Concentric WGS84 shells (R_earth = 6,371 km) clipped by scene depth │
│     ├─ Blue-noise jitter + dual-HG phase + multi-scattering sun march       │
│     ├─ Prev-frame reprojection (4 km rebase-aware) + 3x3 YCoCg AABB clamp  │
│     └─ Depth-aware bilateral upsample & Beer-Lambert blend into Color HDR  │
└────────────────────────────────────────────────────────────────────────────┘
                         │ (Real clouds already composited behind glass!)
                         ▼
[Transparent Pass: Cockpit Glass, Reticle, Prop Blur, Rain, Tracers, Fire]
```

#### Core Subsystems of Option C

1. **Startup Procedural GPU LUT Bake (`~8.5 MiB` VRAM, zero committed binary assets, ADR-0015 Protected):**
   - Compute shaders run once at startup to synthesize four seamless wrap-around textures:
     - **Base Shape (`128×128×128` RGBA8, `8.0 MiB`):** Channel `R` = Perlin-Worley FBM (broad billow envelope); `G/B/A` = 3 Worley FBM octaves for height-shaped cumuliform cauliflower lobes.
     - **Detail Erosion (`32×32×32` RGB8, `0.1 MiB`):** High-frequency Worley FBM for crisp wispy margins and internal boil.
     - **Turbulence / Curl (`128×128` RG8, `32 KiB`):** 2D curl-noise domain warp preventing straight-line grid repetition.
     - **Spatiotemporal Jitter (`64×64` R8, `4 KiB`):** Blue-noise scalar offset rotated with the golden ratio (`0.61803398875`) per frame so temporal reprojection converts coarse raymarch stepping into smooth volumetric grain.

2. **Sliding `400×400 km` Regional Weather Field Texture (`256×256` RGBA16F × 2):**
   - Bridges C# continental presets (`RegionalWeatherMap`, up to `64` blended centres across `4,000×4,000 km`) to GPU raymarching cleanly without uploading 64 region structs per ray step:
   - Budgeted incremental/dirty ring update (~`1.56 km/texel` resolution) storing per-texel `(low_cov, low_base_km, low_top_km, storm_weight)` and `(mid_cov, high_cov, dark_atten, wind_warp_bias)`.
   - Sampling bilinearly inside the compute shader allows distant cold fronts, clear corridors, and storm anvil walls `150 km` away to appear physically in 3D space on the horizon.

3. **Engine-Free Deterministic Model (`VolumetricCloudModel.cs`, `DeterministicMath` only, `0 B` alloc):**
   - Computes per-frame double-precision wrapped wind advection offsets `WrapPeriod(rawDrift, WrapPeriodMeters)` per cloud deck (matching `TerrainWorld`'s world-locked origin so `RenderOrigin` 4 km rebases are invisible).
   - Evaluates overhead cloud transmittance and in-cloud immersion factor at aircraft altitude `[0..TopMslM]` so physics/cockpit systems (windscreen misting, canopy ice/rain, HUD sky contrast, AI visual acquisition range) share one truth with the shader.

4. **Spherical-Shell Raymarch & Optical Shading:**
   - **Geometry:** Concentric spherical shells around Earth center matching `--globe` curvature (`R = 6,371,000 m`) and flat-mode far curvature (`d² / 2R`), marching from `t_start` to `min(t_end, t_scene_depth)` out to `outerMeters` (`100–200 km`).
   - **Density Shaping:** Vertical gradient profile normalized inside `[BaseMslM, TopMslM]` gives sharp flat condensation bases (`smoothstep(0.0, 0.14, h)`) and rounded towering tops (`1 - smoothstep(top_taper, 1.0, h)`), controlled by anvil spread (`TopFactor` from `IsStormCell` / storm coverage) and detailed via curled 3D Worley erosion (`max(0, base - erosion * (1 - base))`).
   - **Sunlight & Multiple Scattering:**
     - `5–6` exponential light-march steps toward `sun_dir` (sampling coarser base mipmaps for speed) plus a 3-octave Wrenninge / Oz *Multiple Scattering Approximation* (`atten += weight * exp(-tau * a^oct) * phase(g * c^oct)`), eliminating black charcoal mid-tones while preserving stark dark storm bases and luminous white tops.
     - **Dual-lobe Henyey-Greenstein:** forward lobe `g1 = +0.78` (silver linings around the solar disc) + back-scatter lobe `g2 = -0.30` (bright white sunlit fronts opposite the sun), multiplied by Beer-Powder (`1 - 0.85 * exp(-2.0 * density)`) for crisp cumulus edge creases.
     - **Ambient Sky & Ground Bounce:** Interpolates `sky_top` (`TopMslM`) against warm terrain/sea bounce (`BaseMslM`), keeping un-eroded cloud bellies natural cool slate-blue/grey rather than pure black.
     - **Aerial Perspective Fade:** Blends distant horizon cloud columns cleanly into `sky_horizon` / `fog_light_color` beyond `120–190 km` so the outer shell merges smoothly into the horizon without hard rings.

5. **Temporal Checkerboard Reprojection & Filtering:**
   - Render volumetric raymarching at **half resolution** (`960×540` for `1080p`; `800×450` for `900p`), updating **1 pixel per `2×2` Bayer block per frame** (`Medium`/`High`) or **1×2 / full half-res** (`Ultra`). Total new ray evaluations per frame drop by **`16×`** compared to native resolution.
   - Compute previous-frame screen UVs explicitly from `prevViewProj` **transformed into the current floating-origin rebase frame** (eliminating any 1-frame smudge when `RenderOrigin` jumps by `4,000 m`), validate against current-frame vs. previous-frame scene depth (`abs(z_cur - z_prev)` rejection), and apply a `3×3` YCoCg neighborhood AABB clamp (`min..max`) plus angular-velocity history decay so rapid WW2 fighter rolls produce zero ghost trails.
   - Composite into the HDR scene color buffer via a **4-tap depth-aware bilateral upsample** (`PreTransparent` output) weighted by integrated Beer-Lambert transmittance `T` (`color_out = color_scene * T + cloud_inscatter`), keeping semi-transparent wisps genuinely translucent over blue sky or sunlit terrain.

6. **Synchronized 2D Cloud Shadow Map (`512×512` R8):**
   - A small compute pass projects integrated vertical optical depth along `sun_dir` over a `120×120 km` window centered near the camera (`~234 m/texel`, bilinearly filtered cleanly with low-frequency density matching physical cumulus lobes).
   - Bound into `terrain_common.gdshaderinc`, `water_plane.gdshader`, `airfield.gdshader`, `structure.gdshader`, and optional aircraft/cockpit direct-light attenuation — replacing the decoupled `sample_cloud_shadow()` noise while honoring `CloudShadowModel`'s `MinSunElevationDeg = 2.0°` twilight fade.

7. **Sky & Visibility Decoupling (`SkyAtmosphereModel` + `ViewRangeController`):**
   - **Stop painting the sky grey behind clouds:** Remove broad sky-dome greying from `OvercastFactor` (`ApplyWeather`). A sky visible through cloud breaks must stay Rayleigh-blue (`SkyTopColor` / `SkyHorizonColor`), tinted slightly only by true sub-cloud aerosol humidity or surface mist.
   - **Sun & Ambient Decoupling by Altitude:** Modulate `DirectionalLightEnergy` smoothly from overhead cloud transmittance at observer altitude `altMsl` — shadowed beneath an unbroken cloud deck (`alt < BaseMslM`), ramping smoothly across `[BaseMslM, TopMslM]`, and **100% unobstructed solar intensity + clear blue sky** above `TopMslM`.
   - **Cap Sub-Cloud Haze Below `FogTopMslM` / `LowCloud.TopMslM`:** Ensure low rain/overcast surface visibility (`4–8 km`) decays above the cloud top (`SmoothStep` band) so climbing on top restores `150–200 km` mountain-to-horizon clarity (`ClearViewRangeForAltitude`), looking down over opaque/semi-transparent white cloud tops that hide or dapple the ground below.

---

## 4. Performance Budget & Quality Tiers

Targets assume `1600×900` (default `project.godot`) / `1920×1080` on the project's GPU tier (**AMD RX 9060 XT RADV GFX1200**) and mid-range DX12/Vulkan desktop GPUs (`RTX 3060 / RX 6600`):

| Quality Tier | Raymarch Buffer | Checkerboard Cadence | Primary / Light Steps | Shadow Map (`512²` / `256²`) | Target GPU Cost (`RX 9060 XT`, `1080p`) | Target GPU Cost (`Mid-Range`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Low** | Quarter (`480×270`) | `2×2` | `28 / 4` | `256×256` every 2 frames | `~0.45 ms` | `~0.85 ms` |
| **Medium** | Half (`960×540`) | `2×2` | `36 / 5` | `512×512` | `~0.85 ms` | `~1.65 ms` |
| **High** (default) | Half (`960×540`) | `2×2` | `48 / 6` | `512×512` | `~1.15 ms` | `~2.25 ms` |
| **Ultra** | Half (`960×540`) | `1×1` (or `2×1`) | `64 / 6` | `512×512` | `~1.95 ms` | `~3.80 ms` |

- **VRAM footprint:** ~`8.5 MiB` static 3D/2D noise LUTs + ~`8–14 MiB` ping-pong half-res HDR history + weather & shadow textures (`<= 24 MiB` total).
- **Clear-sky (`calm`) early-out:** When the local sliding `WeatherField` maximum cloud coverage `<= 0.01`, skip both shadow-map and raymarch dispatches completely (`0.00 ms` frame overhead, 100% bit-identical clear-sky baseline).
- **Headless / Server / Deterministic Physics Safety:**
  - `CompositorEffect` initializes only when `RenderingServer.GetRenderingDevice() != null` and `!Main.HasUserFlag("--no-clouds")`.
  - Headless unit tests, `--takeoff-test`, `--mission-test`, `--formation-test`, `--strike-test`, `--gunner-test`, `--destruction-test`, and dedicated Linux server incur zero GPU/CPU overhead and zero physics determinism delta.

---

## 5. Godot 4.7 Forward+ Engineering Risks & Mitigations

1. **Reverse-Z Depth & `RenderSceneBuffersRD` Y-Orientation:**
   - Godot Forward+ uses **reverse-Z** (`1.0` at near plane `0.05 m`, `0.0` at far plane / infinity). Reconstructing world ray exit distance requires transforming NDC `(uv * 2 - 1, raw_depth)` through `inv_projection` and testing `raw_depth <= 1e-6` as infinite sky ray (`t_max`).
   - Vulkan `RenderSceneBuffersRD` compute texture coordinates vs. screen UVs must be verified with an early debug-depth visualizer pass (drawing reconstructed linear distance + cockpit nose silhouette) to catch Y-flips before implementing lighting.
2. **4 km Floating-Origin Rebases (`RenderOrigin` / `GlobeRender`) in Temporal History:**
   - Reprojection via `prev_clip = prev_vp * cur_world` breaks for 1 frame whenever `RenderOrigin` shifts by `4,000 m` or `--globe` updates the tangent frame!
   - **Mitigation:** Store previous frame's **absolute ENU / ECEF camera-cell origin** alongside `prev_view_proj` in C# and bake the exact 1-frame rebase offset vector into the history matrix (`prev_vp_shifted`) before uploading to the compute push-constants — guaranteeing **zero frame glitch** across 4 km rebases.
3. **Rapid Dogfight Roll/Pitch Ghosting:**
   - Standard `0.90` history blend streaks clouds during `180°/s` snap-rolls.
   - **Mitigation:** Pair `3×3` YCoCg min/max neighborhood variance clamping with an angular-velocity blend decay (`alpha_blend = mix(0.08, 0.45, smoothstep(0.01, 0.12, prev_uv_delta))`) plus depth-discontinuity history reset near the cockpit canopy frame (`0.05–5 m`).
4. **Cockpit Transparency & Thin Windscreen Frame Edges:**
   - Running in **`PreTransparent`** automatically draws clouds behind `spitfire_canopy_glass.gdshader`, `ArmourPane`, gunsight reticle, `spitfire_prop_blur.gdshader`, tracers, and rain.
   - Opaque cockpit dash, stick, and windscreen bars already write reverse-Z depth before `PreTransparent`; reading nearest-max depth within the bilateral upsample prevents halo bleeding around windscreen struts and wing leading edges (`AircraftVisual`).
5. **`--globe` Curvature Consistency (`R_earth = 6,371,000 m`):**
   - Ray-sphere intersections against concentric Earth shells (`(R_earth + alt)^2`) match `GlobeRender` and `FarTerrainLod`'s `d² / 2R` curvature analytically out to `200 km`, eliminating horizon gaps or floating cloud skirts at `6,000–10,000 m` altitude.

---

## 6. Proposed Phased Implementation Plan (Future Spec `0028`)

1. **Phase 1 — Sky/Visibility Decoupling & Engine-Free `VolumetricCloudModel`:**
   - Decouple `SkyAtmosphereModel.ApplyWeather` so sky dome remains Rayleigh-blue through overcast/broken cloud decks; modulate overhead sun/ambient transmittance strictly by altitude relative to `[BaseMslM, TopMslM]`.
   - Cap low rain/overcast haze in `ViewRangeController` at `LowCloud.TopMslM` / `FogTopMslM` so climbing above clouds restores `150–200 km` clear view.
   - Add engine-free deterministic zero-alloc `VolumetricCloudModel.cs` (`DeterministicMath`, wind wrap, in-cloud density/optical query, unit tests + `AllocationProbe == 0L`).
2. **Phase 2 — GPU Noise LUTs, Regional Weather Stream & `PreTransparent` Volumetric `CompositorEffect`:**
   - Implement startup compute shaders baking `128³` Perlin-Worley base, `32³` detail Worley, `128²` curl, and `64²` blue noise.
   - Implement `WeatherFieldTexture` (`256×256` sliding `400×400 km` `RegionalWeatherMap` sampler).
   - Implement `VolumetricCloudsCompositorEffect.cs` (`PreTransparent`) + GLSL compute shaders (spherical-shell raymarch, multi-scattering, dual-HG phase, checkerboard temporal reprojection with rebase-safe motion vectors & `3×3` YCoCg clamp, bilateral upsample, `Low/Medium/High/Ultra` presets).
   - Retire/disable legacy `Cloudscape` quad puffs when volumetric clouds are active (`--legacy-clouds` or graceful removal once visual/perf gates pass).
3. **Phase 3 — Synchronized 2D Cloud Shadow Map & In-Cloud Cockpit Immersion:**
   - Implement `512×512` `CloudShadowMap` compute pass projecting the exact advected cloud density along `sun_dir`, wired into `terrain_common.gdshaderinc`, `water_plane.gdshader`, `airfield.gdshader`, `structure.gdshader`, and directional airframe/cockpit illumination.
   - Couple `VolumetricCloudModel` in-cloud optical density to subtle canopy condensation/mist (`CanopyWeatherFxModel`) and reduced sub-cloud visibility without greying out above-cloud air.
4. **Phase 4 — Multi-Layer High Cirrus/Altostratus, Nocturnal/Dawn Parity & Benchmark Gates:**
   - Add analytical single-step high `HighCloud` cirrus/cirrostratus veil above `7,000 m` (`0.1 ms` cheap layer) and verify dawn/dusk azimuthal scattering + night moonlit silver lining / Arctic aurora / storm lightning parity.
   - Verify `--globe-profile` within quality-tier budgets on RX 9060 XT, capture matched `1280×720` visual proofs (below clouds, inside cloud, above clouds looking down + blue horizon, scattered fair-weather cumulus, broken stratocumulus with blue gaps, dark-base storm front + synchronized ground shadows), and pass full `./tools/run_gates.sh`.
