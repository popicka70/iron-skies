# 0154 — Photoreal atmosphere foreground haze, AgX/bloom, optical finish, prop blur & urban grounding

**Status:** implemented, owner blind vote open
**Updated:** 2026-12-29
**Area:** rendering, atmosphere, shaders, structures, aircraft visuals

> **Related:** [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) Pillar 1,
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P1,
> [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md) (compute compositor pattern),
> [Spec 0075](0075-physical-atmosphere-and-exposure.md), [Spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [Spec 0078](0078-regional-building-kits.md), [Spec 0079](0079-vegetation-and-canopy.md),
> [Spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md).

## Goal

Eliminate the milky blue foreground haze veil over cloud-shadowed ground, expand displayed dynamic range and high-threshold HDR sun-break bloom under `AgX`, add a lightweight exterior optical finish pass, make exterior spinning propellers read with real camera-shutter motion blur, and deepen urban contact AO and roof-plane contrast so daylight combat scenes match photographic contrast and clarity without breaking dusk, storm, night, or cockpit readability.

## Current state

Forensic comparison of in-game combat frames (`mp-combat-tracers.jpg` on `main`) against a matched photoreal target identifies five specific defects:

- **Compressed dynamic range:** full-frame luminance spans `p1 = 0.223 .. p99 = 0.771` (`std = 0.170`) vs target `p1 = 0.115 .. p99 = 0.902` (`std = 0.238`). `GraphicsQualityModel.cs` currently sets `PhotographicWhite = 10.0`, `PhotographicContrast = 1.55`, and low `GlowHdrThreshold` (`1.10` Medium, `1.05` High, `1.00` Ultra), causing broad mid-tone cloud washout while capping highlight punch.
- **Milky blue foreground veil in cloud shadow:** foreground shadowed ground measures `ground_fg RGB = (0.283, 0.347, 0.370)`, `p1 = 0.215` vs target `RGB = (0.226, 0.264, 0.239)`, `p1 = 0.093`. `atmo_air()` in `game/assets/shaders/atmosphere.gdshaderinc` adds full sunlit Rayleigh/Mie in-scattering regardless of whether the foreground air column lies inside a cloud shadow, and `AtmosphereModel.cs` boosts fine-aerosol blue (`1.0 + 0.30 * fine`) even at `1–4 km` slant range.
- **No exterior optical finish:** rendered frames lack subtle exterior lens framing and gentle perceptual detail recovery after MSAA/AgX without introducing temporal AA blur (rejected in [Spec 0037](0037-temporal-aa-experiment.md)).
- **Faint exterior propeller blur:** `game/assets/shaders/spitfire_prop_blur.gdshader` uses conservative cruise `strobe_amp = 0.175` and `sharpness = 1.15` for both exterior and cockpit views, leaving the exterior disc a soft grey smudge rather than distinct shutter-blurred paddle spokes.
- **Mild village grounding:** `game/assets/shaders/structure_common.gdshaderinc` leaves ground-contact cradles, eave shadowing, and slate/terracotta roof-plane specular contrast softer than reference aerial photographs.

## Requirements and constraints

- **Budgets:** stay inside [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) whole-frame ceilings (`<= 8.5 ms` `High`, `<= 16.0 ms` `Ultra` at `3608×2030`); `OpticalFinishCompositorEffect` must cost `<= 0.15 ms` on `High`/`Ultra`, `0 ms` on `Low`, and `0 ms` when `--no-optical-finish` is passed.
- **Zero-alloc & determinism ([ADR-0007](../adr/0007-csharp-runtime.md)):** `AtmosphereModel`, `AtmosphereFrame`, `ExposureModel`, and `GraphicsQualityModel` remain engine-free, `double`-only, `DeterministicMath`-only, and `0 B/frame`. Preserve `AtmosphereModel.ContrastConstant` (`5%` Koschmieder visibility) and `AtmosphereModelTests`.
- **Backward compatibility:** keep `atmo_fog(vec3 to_point, inout vec3 albedo)` unchanged so unmigrated world shaders continue working identically; expose `atmo_fog_lit(...)` for shadow-aware callers (starting with `terrain_common.gdshaderinc` in [Spec 0079](0079-vegetation-and-canopy.md)).
- **Early-Z & compositor safety:** `structure_common.gdshaderinc` must keep `0` `discard` on opaque building paths (`structure_opaque.gdshader`, `structure_block_opaque.gdshader`, `structure_cull_back_opaque.gdshader`). `OpticalFinishCompositorEffect` must mirror `ShockwaveRefractionCompositorEffect.cs`: MSAA compute copy, skip `< 256×144` rear-view mirror `SubViewport`s, 6-frame deferred RID retirement, and zero per-frame allocations.
- **Cockpit & spotting preservation:** `spitfire_prop_blur.gdshader` must preserve subtle, clean `cockpit_view == 1.0` pilot visibility; optical vignette fades cleanly to `0%` in cockpit view; anti-shimmer CAS must never ring on 1-px [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md) aircraft silhouettes or distant hedges; night, dusk, tracers, and detonations must not crush or clip.
- **Licensing & size:** `optical_finish.glsl` carries `Protected project-original shader (ADR-0015)`; all C# files stay `<= 1,200` lines (`tools/check_file_sizes.py`).

## Design

### 1. Shadow-aware foreground haze & near-range Mie calibration

- **`game/assets/shaders/atmosphere.gdshaderinc`:**
  - Add `atmo_air_lit(vec3 to_point, float sun_lit, out vec3 tint)` and `vec4 atmo_fog_lit(vec3 to_point, inout vec3 albedo, float sun_lit)` alongside existing `atmo_air` / `atmo_fog`.
  - Split near-camera atmospheric in-scattering into its sunlit direct component and ambient sky-lit component: when `sun_lit < 1.0`, physically attenuate the direct-sun component in the near range (keeping ambient sky-lit air so shadows never collapse to unnatural black) and smoothly taper attenuation back to `1.0` past `~12–20 km` so horizon aerial perspective remains intact.
- **`src/IronSkies.FlightModel/Atmosphere/AtmosphereModel.cs` & `AtmosphereFrame.cs`:**
  - Audit near-range (`1–4 km`) clear-air blue lift (`fine` aerosol wavelength exponent `1.0 + 0.30 * fine`, `HazeTopM`, and `air` LUT `sqrt` near-distance grid precision) and calibrate near-slant Mie scattering so clear foreground ground retains clean natural colour and blacks while distant visibility keeps exact `5%` Koschmieder contrast.

### 2. Photographic AgX curve, HDR optical bloom & exposure stability

- **`src/IronSkies.FlightModel/Control/GraphicsQualityModel.cs` & `game/scripts/GraphicsQualityApplier.cs`:**
  - Refined `PhotographicWhite = 6.8` (from `10.0`) and `PhotographicContrast = 1.64` (from `1.55`) so sunlit whites and silver linings approach `~0.90+` while shadows settle cleanly without crushing darks or night readability.
  - Raised `GlowHdrThreshold` (`1.60–1.75`), enabled `GlowNormalized = true`, and shaped wide `Screen` bloom levels so only genuine HDR peaks — sun disc, Spec 0155 cloud sun-breaks (`> 1.5–4.0`), tracers, and explosions — produce photographic halation without milky mid-tone cloud glow.
- **`src/IronSkies.FlightModel/Atmosphere/ExposureModel.cs` & `game/scripts/World/PhysicalAtmosphere.cs`:**
  - Upgraded `ExposureModel.MeterViewLuminance` to a weighted geometric mean so bright cloud gaps do not over-darken foreground terrain while preserving smooth temporal adaptation and dark nights.

### 3. Lightweight exterior optical finish compositor

- **New `game/scripts/World/OpticalFinishCompositorEffect.cs` & `game/assets/shaders/optical_finish.glsl`:**
  - Registered alongside `ShockwaveRefractionCompositorEffect` in `game/scripts/Main.WorldBuild.cs` and `game/scripts/MultiplayerMain.WorldAndDestruction.cs`.
  - Runs at `CompositorEffect.EffectCallbackTypeEnum.PostTransparent` on `Medium`/`High`/`Ultra` (disabled on `Low` and under `--no-optical-finish`, `0 ms` idle cost; skips `< 256×144` rear-view mirror `SubViewport`s; 6-frame deferred RID retirement).
  - Caches color-layer `RDTextureFormat` / copy capability flags keyed on `(colorLayer, fullSize)` with `using` disposal (reset in `DisposeGpuResources()`) so steady-state windowed execution allocates `0 B/frame`.
  - Performs gentle contrast-adaptive local sharpening (CAS) in perceptual/log space with a strict halo clamp and anti-shimmer threshold so 1-px silhouettes, wires, and hedgerows stay clean, plus a subtle exterior-only optical lens vignette (`~6.3%`, smoothly `0%` in cockpit view).

### 4. Camera-shutter exterior propeller blur

- **`game/assets/shaders/spitfire_prop_blur.gdshader`:**
  - Keep `cockpit_view == 1.0` path untouched for pilot clarity.
  - In exterior view (`cockpit_view == 0.0`), raise cruise N-blade shutter contrast (`strobe_amp` and `sharpness`), strengthen dark paddle opacity across spinner-to-mid-span (`r = 0.15..0.70`) tapering cleanly into feathered tips, and refine dark charcoal blade core + grazing anisotropic sheen across all 24 propeller aircraft.

### 5. Urban contact AO & roof finish

- **`game/assets/shaders/structure_common.gdshaderinc`:**
  - Deepen subtle ground-contact AO aprons and eave overhang self-shadowing, and heighten slate vs terracotta roof-plane roughness/patina/ridge contrast so villages read crisp and grounded from medium altitude with zero `discard` / Early-Z regressions.

## Plan

1. [x] Add `atmo_air_lit` / `atmo_fog_lit` / `atmo_apply_lit` in `atmosphere.gdshaderinc` and calibrate near-range Mie scattering in `AtmosphereModel.cs` / `PhysicalAtmosphere.cs` with unit tests.
2. [x] Refine `PhotographicWhite` (`6.8`), `PhotographicContrast` (`1.64`), `GlowHdrThreshold` (`1.60–1.75`, `Screen`, `GlowNormalized = true`) in `GraphicsQualityModel.cs` / `GraphicsQualityApplier.cs` and weighted geometric-mean metering in `ExposureModel.cs` / `PhysicalAtmosphere.cs` with unit tests.
3. [x] Implement `OpticalFinishCompositorEffect.cs` + `optical_finish.glsl` (ADR-0015 header, cached `RDTextureFormat`, MSAA compute copy, mirror skip, 6-frame RID retirement, `--no-optical-finish`) and register in `Main.WorldBuild.cs` & `MultiplayerMain.WorldAndDestruction.cs`.
4. [x] Upgrade exterior camera-shutter prop blur in `spitfire_prop_blur.gdshader` (preserving cockpit subtlety).
5. [x] Deepen urban ground/eave contact AO, roof-plane roughness/ridge contrast, and `atmo_fog_lit` in `structure_common.gdshaderinc` (Early-Z safe, `0` `discard`).
6. [x] Verify tests, reimport, capture before/after `photoreal_review.sh` views across midday, storm, dusk, cockpit, and Spitfire chase, and check luminance/GPU metrics (PR #207 `72fac4ebb`; integrated verification on `c388a635d`).

## Results (2026-12-29, PR #207 & integrated `c388a635d`)

- **Tests & gates:** `dotnet test` `5,049 / 5,049` passed (incl. 3 new atmosphere/exposure/quality tests), `dotnet build` 0 warnings/0 errors, `check_licenses.py` / `check_file_sizes.py` / `check_docs.py` 0 issues; integrated `--only alloc` `57.4 B/f`, `0` GCs.
- **Standalone verification (Ultra `1920×1080` vs baseline `1cb65c526`):**
  - `stratocumulus-broken`: `p99 0.861 -> 0.874`, `std 0.179 -> 0.185`, `gfg B-R +0.0290 -> +0.0061` (`-79%` blue veil pre-terrain wire-up; `-100%` after [Spec 0079](0079-vegetation-and-canopy.md) PR #209 wired `atmo_fog_lit` into terrain/foliage), GPU `4.58 -> 4.64 ms`, `0%` crush/clip.
  - `aircraft-closeup`: `gfg p1 0.216 -> 0.190`, `B-R +0.0275 -> +0.0047` (`-83%` standalone; `-> -0.0001` integrated), bold 4-blade exterior shutter prop spokes, zero silhouette halos, GPU `4.17 -> 4.26 ms`.
  - `london-suburb-150`: crisper roofs and ground/eave AO, `grad 0.03020 -> 0.03161`, uncontended GPU `5.05 -> 5.06 ms` (`--no-optical-finish` A/B `5.08 ms`, confirming `<= 0.05 ms` compositor cost vs `0.15 ms` ceiling).
  - `caen-cockpit`: clean unobstructed cockpit prop, `0%` vignette, readable gauges, GPU `4.40 -> 4.56 ms`.
  - `evening-broken-deck`: `p1 0.191 -> 0.167`, `std 0.206 -> 0.219`, GPU `4.75 -> 4.62 ms`, zero dusk building cutouts.
- **Integrated 4K GPU check (`c388a635d`, `3616×2034` London sideways, all 4 pillars active):** clear `High` `gpu50 = 4.90 ms` (`180.7 fps`), `Ultra` `8.88 ms` (`105.6 fps`); storm `High` `5.60 ms`, `Ultra` `9.92 ms`; `gc0/1/2 = 1/0/0`; `repeat` luma diff `0.0002 / 255`.

## Acceptance and verification

- **Unit & build checks:**
  - `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (0 failures, including `AtmosphereModelTests`, `ExposureModelTests`, `GraphicsQualityModelTests`).
  - `dotnet build --disable-build-servers game/IronSkies.Game.csproj`.
  - `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, `python3 tools/check_docs.py`.
- **Visual & metric gates (`tools/photoreal_review.sh` + `tools/photoreal_review.py stats` under `/tmp/iron-skies-gpu.lock`):**
  - Full-frame dynamic range expands toward `p1 ~ 0.10–0.14`, `p99 ~ 0.88–0.92`, `std >= 0.21` without crushing darks or breaking night readability.
  - Shadowed foreground blue veil drops measurably (`ground_fg` blue excess reduced, `p1` lowered toward `~0.09–0.13`) while distant horizon aerial perspective remains natural.
  - Exterior spinning propeller shows unmistakable 4-blade shutter spokes while cockpit view stays unobstructed.
  - `OpticalFinishCompositorEffect` costs `<= 0.15 ms` on `High`/`Ultra`, `0 ms` on `Low` and `--no-optical-finish`, with zero MSAA/mirror/shimmer artefacts and `0 B/frame` steady allocations (`./tools/run_gates.sh --only alloc`).
- **Full merge gate:** `tools/run_gates.sh` green before merge.

## Risks and decisions

- **AgX + Glow interactions across lighting extremes:** raising contrast and lowering `PhotographicWhite` can clip snow/clouds or darken dusk/night if pushed too far; verify midday, storm, dusk, and night views together before locking constants.
- **CAS ringing on distant spotting silhouettes:** keep sharpening gentle in perceptual space with strict local-extrema clamping and anti-shimmer threshold so 1-px [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md) silhouettes never develop bright halos.
- **Deferred wire-up in `terrain_common.gdshaderinc`:** keeping `atmo_fog(...)` backward-compatible avoids cross-lane merge conflicts with [Spec 0079](0079-vegetation-and-canopy.md); `terrain_common.gdshaderinc` connects `atmo_fog_lit(...)` once both lanes integrate.

## Remaining work

- Owner blind vote across the integrated captures (if desired under ADR-0040 §1):
  `python3 tools/photoreal_review.py vote --set L --old ~/.cache/iron-skies/photoreal-leap/baseline --new ~/.cache/iron-skies/photoreal-leap/integrated --out build/review/vote154-L`.

## Changelog

- 2026-12-29 — Created under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) (PR #206).
- 2026-12-29 — Implemented and merged in PR #207 (`72fac4ebb`), wired across terrain/foliage in PR #209, and verified integrated on `c388a635d`.
