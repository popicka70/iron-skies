# 0155 — Volumetric cloud underside relief, local self-shadowing, silver lining & spatial skylight

**Status:** implemented, owner blind vote open
**Updated:** 2026-12-29
**Area:** rendering, atmosphere, weather, shaders

> **Related:** [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) Pillar 2,
> [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) steps W2 & W3,
> [Spec 0083](0083-cloud-shapes-and-layers.md) (extended),
> [Spec 0084](0084-cloud-light-and-shadows.md) (extended; completes steps 6 & 11),
> [Spec 0075](0075-physical-atmosphere-and-exposure.md), [Spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [Spec 0154](0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md).

## Goal

Replace flat, smooth stratocumulus and cumulus undersides with turbulent, multi-scale billowing relief and crisp local self-shadowing, add physically motivated forward-scatter silver-lining glare and sun-gap crepuscular shafts that feed AgX + HDR optical bloom, deliver the spatial skylight map (Spec 0084 step 6), and mirror overhead clouds in the aircraft reflection probe (Spec 0084 step 11) — all inside the existing `3.0 / 4.0 ms` cloud GPU budget with zero shimmer and preserved AI/server cloud parity.

## Current state

Specs 0083 and 0084 shipped volume-shaped cloud families, integer noise hashes, physical scattering fitted to `tools/cloud_light_reference`, two world-fixed layered shadow maps (`24.6 km` / `164 km`), and basic sunbeams, while explicitly leaving open items confirmed by forensic comparison of `mp-combat-tracers.jpg`:

- **Flat cloud undersides (6.6× detail gap):** `sun_top_right` measures `std = 0.020`, `grad = 0.0005`, `p99 = 0.734` vs photoreal target `std = 0.086`, `grad = 0.0033`, `p99 = 0.957`. Spec 0083 explicitly noted: *"Stratocumulus seen from close below is still plain; lit sides of heaps have little contrast at noon."*
- **Washed-out local self-shadowing:** `depth_to_light` in `game/assets/shaders/volumetric_clouds_raymarch.glsl` sets `light_foot0 = max(footprint_m * 1.5, 135.0)` on step 0 and `detail = 0.0` on steps `>= 1`, smoothing away billow-scale shadows on undersides and noon cumulus heads.
- **Capped forward-scatter silver lining:** `vc_sun_phases(cos_theta)` in `game/assets/shaders/volumetric_clouds_light.glslinc` caps single-scatter Henyey-Greenstein at `g = 0.85` / `4.0`, so thin cloud rims and gaps near the sun do not climb into true HDR (`> 1.5–4.0`) to trigger luminous silver-lining glare.
- **Open Spec 0084 items:** step 6 (spatial skylight map — currently a uniform `18%` shadow fill in `cloud_shadow_map.gdshaderinc`) and step 11 (overhead clouds mirrored in the sky/reflection probe — `sky_physical.gdshader` currently mixes only flat uniform `atmo_ceiling`).

## Requirements and constraints

- **GPU budget ([ADR-0041](../adr/0041-living-weather-and-cloud-light.md)):** clouds plus shadow and skylight maps stay `<= 3.0 ms` on `High` and `<= 4.0 ms` on `Ultra` in the worst storm view at `3608×2030` (`0 ms` clear sky; shadow + skylight compute `<= 0.5 ms` `High`).
- **Physical light only ([ADR-0041](../adr/0041-living-weather-and-cloud-light.md)):** no hand-picked storm colours, powder hacks, or per-preset tints in `volumetric_clouds_*.glsl*`.
- **Zero shimmer, specks, or terraces:** every added underside or rim octave must be Nyquist-bandlimited against `footprint_m` / `sheet_footprint_m`, stay inside `-VC_RIM_REACH`, and remain strictly enclosed by the coarse `search` margin (`detail_weight < 0`). Keep step 0 of `depth_to_light` deterministic (non-jittered).
- **AI & server parity:** do not alter `CloudFieldModel` deterministic placement hashes or `WeatherCloudLineOfSight` unless explicitly version-bumped; GPU sculpting remains strictly around the shared `CloudMap` rim.
- **Zero material-rebuild stalls & zero allocations:** global cloud shadow/skylight textures stay bound via double-buffered ping-pong uniforms (Spec 0084 invariant); `0 B/frame` steady-state allocations on C# compositor/sunlight paths.
- **Licensing & size:** all `volumetric_clouds_*.glsl*` and `.gdshaderinc` files carry `Protected project-original shader (ADR-0015)`; C# files stay `<= 1,200` lines (`tools/check_file_sizes.py`).
- **Mandatory Godot SPIR-V cache clear:** whenever any `volumetric_clouds_*.glsl*` file changes, delete `game/.godot/imported/volumetric_clouds_*.{res,md5}` before `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import`.

## Design

### 1. `St`/`Sc`/`Cu` underside billow & optical-thickness relief (`volumetric_clouds_density.glslinc`)

- **Convective heaps (`Cu`/`TCu`/`Cb`):** keep the macro condensation-level flat base height, but sculpt realistic undulating/lumpy underside relief across `h < 0.35` using already-fetched Nyquist-bandlimited Worley/curl detail (`dn`/`fn`, avoiding flat `upper = 0` suppression) and modulate internal optical thickness (`ext` pockets) so light breaking through thin seams creates bright crevices beside thick dark cores. Preserve crisp upper cauliflower lobes without clipping `CloudMap` texel borders (`-VC_RIM_REACH`).
- **Stratiform/cellular sheets (`St`/`Sc`/`Ac`):** add multi-scale underside billow and *undulatus* sculpting — modulating both base height relief and internal density/thickness from `lump`, `dn`, and `fn` band-limited against `sheet_footprint_m` — so overhead stratocumulus decks read as turbulent dark-and-bright billowing ceilings rather than flat grey slabs.
- **Coarse-search enclosure:** expand `search` (`detail_weight < 0`) base and rim margins to strictly enclose all new underside/rim sculpting so zero contour lines, terraces, or white edge specks appear.

### 2. Local billow self-shadow occlusion (`volumetric_clouds_raymarch.glsl`)

- Refine `depth_to_light` so deterministic (non-jittered) step 0 resolves billow-scale detail (`light_foot0 = max(footprint_m * 1.15, 72.0)` instead of `135.0`) and add a lightweight local directional/vertical occlusion term leveraging existing upward sample `p_up` plus near-camera band-limited step 1 medium detail. Individual cumulus lobes and underside pockets self-shadow crisply even under high noon sun with zero temporal shimmer.

### 3. Dual-lobe forward-scatter silver lining & sun-gap shafts (`volumetric_clouds_light.glslinc` + `volumetric_clouds_raymarch.glsl`)

- Extend `vc_sun_phases(cos_theta)` with a physically motivated narrow Mie forward-scatter silver-lining peak (`g ~ 0.90–0.92`, smoothly clamped against NaN/fireflies) weighted by thin optical depth (`exp(-depth)`). Looking near the sun through thinning cloud edges or gaps drives genuine HDR radiance (`1.5–4.0+`) so `AgX` + [Spec 0154](0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md) high-threshold optical bloom render realistic sunlit silver linings and glowing breaks.
- Calibrate `sunbeams()` so sunlit crepuscular shafts through cloud gaps read naturally toward the sun without lifting shadowed foreground haze.

### 4. Spatial skylight map (`VolumetricCloudsCompositorEffect*.cs` + `volumetric_clouds_shadow.glsl` + `CloudSunlight.cs` + `cloud_shadow_map.gdshaderinc`)

- Complete [Spec 0084](0084-cloud-light-and-shadows.md) step 6: pack a `128²` spatial skylight / cloud-base bounce map into the existing double-buffered ping-pong `cloud_sun_map_a/b` atlas during the cloud shadow compute pass (capturing local sky occlusion and cloud-base radiance per column — dark beneath thick storm cores, bright near cloud breaks/edges, warm evening bounce under low sun).
- Reuse the existing double-buffered `cloud_sun_map_a/b` bindings in `CloudSunlight.cs` (zero new global uniforms, zero `project.godot` edits, zero material-rebuild stalls, zero per-frame allocations) and consume in cloud and world ambient fill via `cloud_shadow_map.gdshaderinc`.

### 5. Overhead clouds mirrored in aircraft reflection probe (`sky_physical.gdshader` + `SkyAtmosphereApplier.cs`)

- Complete [Spec 0084](0084-cloud-light-and-shadows.md) step 11: pack a `128²` full-sphere overhead cloud reflection dome alongside the skylight map in `cloud_sun_map_a/b` and sample it inside `sky_physical.gdshader` (`AT_CUBEMAP_PASS`, Spec 0076's sky/irradiance reflection probe), with strictly throttled and dirty-checked refreshes in `SkyAtmosphereApplier.cs` so Forward+ daytime sky cubemaps never re-bake per frame while exterior polished metal, satin paint ([Spec 0080](0080-aircraft-and-cockpit-materials.md)), and cockpit glazing mirror the real overhead cloudscape.

## Plan

1. [x] Sculpt `St`/`Sc`/`Cu` underside billow and internal thickness relief in `volumetric_clouds_density.glslinc` (3-octave Worley `vc_sheet_lump`, 3D-weighted `under_relief`/`sheet_pocket`, undulating heap bases + cauliflower erosion, `Ac` underside pockets) with strictly matching `search` margins (`detail_weight < 0`) and `rim_guard`.
2. [x] Tighten local billow self-shadowing in `depth_to_light` and `light_at` (`volumetric_clouds_raymarch.glsl`, deterministic non-jittered steps 0–2 + macro `matter_at` step 3 + upward `p_up` / `cavity_ao` + spatial skylight bounce), preserving zero shimmer in motion.
3. [x] Add bounded dual-lobe Mie silver-lining forward scatter (`g = 0.91`, `exp(-depth * 1.12)`) in `volumetric_clouds_light.glslinc` / `volumetric_clouds_rain.glslinc` and calibrate sun-gap crepuscular shafts in `sunbeams()`.
4. [x] Pack the `128²` spatial skylight map (Tile 0) into the bottom 128 rows of the double-buffered `cloud_sun_map_a/b` atlas across `volumetric_clouds_shadow.glsl`, `volumetric_clouds_params.glslinc`, `VolumetricCloudsCompositorEffect.Shadows.cs`, `CloudSunlight.cs`, and `cloud_shadow_map.gdshaderinc` (Spec 0084 step 6).
5. [x] Pack the `128²` seamless octahedral full-sphere cloud reflection dome (Tile 1) into `cloud_sun_map_a/b`, read it in `sky_physical.gdshader` (`AT_CUBEMAP_PASS`), and gate refreshes in `SkyAtmosphereApplier.cs` with strict throttled/dirty-checked `ProbeRevision` (`0` rebakes clear sky, `>= 2.5 s` or `>= 350 m` in clouds; Spec 0084 step 11).
6. [x] Clear `game/.godot/imported/volumetric_clouds_*.{res,md5}`, reimport, run tests (`CloudMapCacheTests.cs`), and verify before/after weather/cloud `photoreal_review.sh` views, repeat stability, and GPU budget (PR #208 `d865d0a99`; integrated verification on `c388a635d`).

## Results (2026-12-29, PR #208 & integrated `c388a635d`)

- **Tests, parity & stability:** `dotnet test` `5,048 / 5,048` passed (incl. new `CloudMapCacheTests.cs` covering `CLOUD_SKYLIGHT_EXTENT_M`/`VC_SKYLIGHT_DIM` parity, dual-lobe silver-lining bounds, and octahedral wrap continuity; `CloudFieldModel` hashes unchanged), `dotnet build` 0 warnings/0 errors, `check_licenses.py` / `check_file_sizes.py` / `check_docs.py` 0 issues; `photoreal_review.sh repeat --only stratocumulus-broken` -> **`mean luma difference 0.0002 of 255`** (limit `0.1`, zero shimmer).
- **Standalone verification (Ultra `1920×1080` vs baseline `1cb65c526`):**
  - `stratocumulus-broken`: sky `std 0.0438 -> 0.0664` (`1.51×`), `grad 0.00073 -> 0.00204` (**`2.79×`**; **`2.66×`** integrated), `p99 0.882 -> 0.926` (`0.910` full-frame integrated), GPU `4.58 -> 4.83 ms` (`+0.25 ms`), `0%` crush/clip.
  - `cumulus-below`: sky `grad 0.00111 -> 0.00141` (`1.27×`; `1.32×` integrated), sculpted undulating bases and noon cauliflower self-shadowing, GPU `4.36 -> 4.66 ms` (`+0.30 ms`).
  - `storm-anvil`: sky `grad 0.00137 -> 0.00168` (`1.22×`; `1.27×` integrated), GPU `4.00 -> 4.16 ms` (`+0.16 ms`).
  - `evening-broken-deck`: sky `std 0.0996 -> 0.1185` (`1.19×`), `grad 0.00257 -> 0.00330` (`1.28×`; `1.26×` integrated), deep backlit undersides, silver-gold rims & crepuscular shafts, GPU `4.75 -> 5.11 ms` (`+0.36 ms`).
  - Reflection probe check (`probe-spitfire` under `review-broken-stratocumulus` + integrated `aircraft-closeup`/`showcase-spitfire-normandy`): overhead cloud pattern cleanly reflected in exterior airframe satin sheen and cockpit glazing.
- **Integrated 4K GPU check (`c388a635d`, `3616×2034` London sideways):** storm `High` `gpu50 = 5.60 ms` (storm delta **`+0.70 ms`** vs `<= 3.0 ms` ceiling), storm `Ultra` `gpu50 = 9.92 ms` (storm delta **`+1.04 ms`** vs `<= 4.0 ms` ceiling), `gc0/1/2 = 1/0/0`.

## Acceptance and verification

- **Unit & build checks:**
  - `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (including `CloudFieldModelTests` hash parity and weather/cloud tests).
  - `dotnet build --disable-build-servers game/IronSkies.Game.csproj`.
  - `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, `python3 tools/check_docs.py`.
- **Visual & metric gates (`tools/photoreal_review.sh` + `tools/photoreal_review.py stats` under `/tmp/iron-skies-gpu.lock`):**
  - Overhead `Sc`/`Cu` underside `std` and local detail gradient (`grad`) increase sharply over the flat `main` baseline (`std ~ 0.020`, `grad ~ 0.0005`), with zero terraces, contour lines, white edge specks, or temporal shimmer in straight flight and rolls.
  - Sun-facing thin cloud breaks reach HDR `p99` peak luminance (`~0.90–0.96` displayed under AgX + bloom) with natural silver linings and crepuscular shafts.
  - Spatial skylight map visibly darkens storm cores while keeping cloud-edge transitions bright and smooth (`<= 3%` frame-to-frame step across ping-pong swaps).
  - Exterior aircraft reflections visibly mirror overhead cloud/sky contrast.
  - Cloud + shadow + skylight GPU cost remains `<= 3.0 ms` `High` / `<= 4.0 ms` `Ultra` at `3608×2030` (`gpu_attribution.sh`), `0 ms` clear sky, `0 B/frame` steady allocation.
- **Full merge gate:** `tools/run_gates.sh` green before merge.

## Risks and decisions

- **Underside sculpting causing coarse-search misses (white specks/terraces):** if `search` (`detail_weight < 0`) does not fully enclose downward/inward underside displacement, rays skip cloud rims and produce bright specks. Always raise `search` margins whenever underside displacement grows.
- **Forward-scatter fireflies near sun disc:** bound the narrow `g ~ 0.90–0.92` Mie lobe smoothly and verify with MSAA 4× + Spec 0154 bloom so bright rims never flicker between frames.
- **Texture-swap material rebuild stalls:** never swap a global uniform `Texture2D` RID at runtime; keep both ping-pong buffers bound and toggle only a float sign/selector uniform (Spec 0084 invariant).
- **ADR-0041 stop rule:** if underside sculpting + local self-shadowing fails to win the blind weather review (`>= 9/12`), fall back to sparse near-camera voxel clouds per [ADR-0041](../adr/0041-living-weather-and-cloud-light.md).

## Remaining work

- Owner blind vote across the integrated weather captures (if desired under ADR-0041):
  `python3 tools/photoreal_review.py vote --set W --old ~/.cache/iron-skies/photoreal-leap/baseline --new ~/.cache/iron-skies/photoreal-leap/integrated --out build/review/vote155-W`.
- Night moon/city-glow cloud illumination and lightning interior scattering remain tracked under [Spec 0084](0084-cloud-light-and-shadows.md) steps 8–9 and [Spec 0086](0086-precipitation-fog-and-storms.md).

## Changelog

- 2026-12-29 — Created under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md), extending [Spec 0083](0083-cloud-shapes-and-layers.md) and [Spec 0084](0084-cloud-light-and-shadows.md) (PR #206).
- 2026-12-29 — Implemented and merged in PR #208 (`d865d0a99`) and verified integrated on `c388a635d`.
