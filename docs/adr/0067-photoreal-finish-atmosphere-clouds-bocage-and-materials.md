# ADR-0067: Photoreal finish — shadow-aware atmosphere, cloud underside relief, 3D bocage & layered aircraft materials

- **Status:** Accepted (extends [ADR-0040](0040-photoreal-rendering-architecture.md) and [ADR-0041](0041-living-weather-and-cloud-light.md); upholds [ADR-0007](0007-csharp-runtime.md), [ADR-0009](0009-aircraft-visual-review-loop.md), [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0015](0015-open-code-protected-assets.md), [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md), [ADR-0042](0042-photoreal-explosions-shockwaves-and-animated-destruction.md), and [ADR-0066](0066-online-multiplayer-smoothness-and-reconciliation.md); tracked by [Spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md), [Spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md), [Spec 0079](../specs/0079-vegetation-and-canopy.md), and [Spec 0080](../specs/0080-aircraft-and-cockpit-materials.md))
- **Date:** 2026-12-29
- **Area:** rendering, atmosphere, weather, terrain, vegetation, structures, aircraft art
- **Related:** [ADR-0025](0025-ground-photorealism-pipeline.md), [ADR-0040](0040-photoreal-rendering-architecture.md), [ADR-0041](0041-living-weather-and-cloud-light.md), [ADR-0043](0043-aerial-building-detail-and-regional-architecture.md), [Spec 0074](../specs/0074-photoreal-reference-review.md), [Spec 0075](../specs/0075-physical-atmosphere-and-exposure.md), [Spec 0076](../specs/0076-direct-shadows-and-aircraft-light.md), [Spec 0077](../specs/0077-composed-ground.md), [Spec 0083](../specs/0083-cloud-shapes-and-layers.md), [Spec 0084](../specs/0084-cloud-light-and-shadows.md), [Spec 0134](../specs/0134-cockpit-pbr-visual-overhaul.md), [Spec 0135](../specs/0135-vegetation-foliage-and-ground-clutter.md), [rendering & performance wiki](../wiki/rendering-and-performance.md), [weather & clouds wiki](../wiki/weather-and-clouds.md)

## Context

[ADR-0040](0040-photoreal-rendering-architecture.md) and [ADR-0041](0041-living-weather-and-cloud-light.md) replaced hand-picked lighting, fixed exposure, stained cloud shadows, plain terrain, and extruded cloud columns with a single physical atmosphere ([Spec 0075](../specs/0075-physical-atmosphere-and-exposure.md)), sunlight-only cloud shadows ([Spec 0076](../specs/0076-direct-shadows-and-aircraft-light.md)), composed ground plans and procedural fields ([Spec 0077](../specs/0077-composed-ground.md)), regional building kits ([Spec 0078](../specs/0078-regional-building-kits.md)), and volume-shaped clouds ([Specs 0082–0086](../specs/0083-cloud-shapes-and-layers.md)).

A forensic comparison between current in-game combat imagery (`mp-combat-tracers.jpg`) and a matched photorealistic target exposes six remaining, quantifiable gaps that make the frame read as soft CG rather than camera-captured wartime film:

| Region / Metric | In-Game Baseline (`main`) | Photoreal Target | Root Cause in Code / Data |
| --- | --- | --- | --- |
| Full-frame luminance range | `p1 = 0.223 .. p99 = 0.771`, `std = 0.170` | `p1 = 0.115 .. p99 = 0.902`, `std = 0.238` | High AgX white point (`PhotographicWhite = 10.0`), mild contrast (`1.55`), low-threshold milky glow (`1.00–1.05`), and unattenuated near-range in-scattering lift blacks and compress highlights. |
| Cloud-shadowed foreground ground (`ground_fg`) | `RGB = (0.283, 0.347, 0.370)`, `p1 = 0.215` (milky blue veil) | `RGB = (0.226, 0.264, 0.239)`, `p1 = 0.093` (clean darks, distance-only aerial perspective) | `atmo_air()` (`atmosphere.gdshaderinc`) injects full sunlit Rayleigh/Mie in-scattering even along shaded near-camera rays over cloud-shadowed ground, compounded by `AtmosphereModel` fine-haze blue bias (`1.0 + 0.30 * fine`) at `1–4 km`. |
| Overhead cloud undersides & sun-break (`sun_top_right`) | `std = 0.020`, `grad = 0.0005`, `p99 = 0.734` (flat grey slab) | `std = 0.086`, `grad = 0.0033` (`6.6×` detail), `p99 = 0.957` (luminous silver lining) | `volumetric_clouds_density.glslinc` leaves `St`/`Sc`/`Cu` undersides smooth; `depth_to_light` (`light_foot0 >= 135 m`, `detail = 0` on steps `>= 1`) erases billow self-shadowing; `vc_sun_phases` caps forward scatter at `g = 0.85` / `4.0`; Spec 0084 skylight map (step 6) & reflection-probe clouds (step 11) remain unimplemented. |
| Rural *bocage* hedgerows & canopy | Flat 2D painted stripes (`terrain_fields.gdshaderinc`) | Raised 3D lumpy hedgerows casting crisp directional shadows + deep multi-species canopy | Spec 0077 explicitly deferred 3D hedges to Spec 0079; `terrain_fields.gdshaderinc` outputs flat albedo darkening without 3D ridge normals or matching near-range 3D `MultiMesh` field hedges. |
| Exterior spinning propeller | Faint low-contrast grey smudge | Bold dark 4-blade camera-shutter spokes tapering to feathered tips | `spitfire_prop_blur.gdshader` cruise `strobe_amp` (`0.175`) and `sharpness` (`1.15`) over-soften exterior blades while optimizing for cockpit subtlety. |
| Exterior aircraft & village grounding | Uniform matte plastic (`spitfire p99 = 0.756`); soft village contact | Crisp sky/sun grazing sheen, panel breakup & weathering (`spitfire p99 = 0.882`); grounded village AO | Exterior airframes use generic `StandardMaterial3D` until damaged (`airframe_damaged.gdshader` swap); no stressed-skin micro-waviness, per-scheme finish differentiation, or cloud-bearing reflection probe; village roof specular/eave contact AO remain mild. |

These gaps cannot be solved by hand-tuning exposure or applying a stylised colour LUT (rejected by [ADR-0040](0040-photoreal-rendering-architecture.md)). They require closing four concrete physical and content layers on top of the ADR-0040 / ADR-0041 pipeline.

## Decision

Adopt a coordinated **four-pillar photoreal finish architecture** staying on Godot 4.7 Forward+ with zero engine forks, zero neural/AI runtime post-filters, and strict adherence to existing GPU, allocation, determinism, and ADR-0015 asset-licensing invariants.

### Pillar 1 — Shadow-Aware Atmosphere, Photographic AgX/Bloom, Optical Finish, Shutter Prop Blur & Urban Grounding ([Spec 0154](../specs/0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md))

1. **Shadow-aware foreground aerial perspective & near-range Mie calibration:**
   - Extend `game/assets/shaders/atmosphere.gdshaderinc` with `atmo_air_lit` and `vec4 atmo_fog_lit(vec3 to_point, inout vec3 albedo, float sun_lit)` (keeping existing `atmo_fog(...)` 100% backward-compatible). When `sun_lit < 1.0` inside cloud shadows, physically attenuate the direct-sun component of near-camera Rayleigh/Mie in-scattering while retaining ambient sky-lit haze (so shaded air never turns black), tapering smoothly back to full sunlit distant aerial perspective past `~12–20 km`.
   - Calibrate near-range (`1–4 km`) aerosol blue scattering and `air` LUT distance precision in `src/IronSkies.FlightModel/Atmosphere/AtmosphereModel.cs` while preserving exact `5%` Koschmieder visibility (`ContrastConstant`) and all `AtmosphereModelTests`.
2. **Photographic AgX curve & high-threshold HDR optical bloom:**
   - Refine `GraphicsQualityModel.PhotographicWhite` (from `10.0` into `~6.5–8.0`) and `PhotographicContrast` (from `1.55` into `~1.62–1.68`) and tune `Glow` (`GlowHdrThreshold` raised to `~1.5–1.9` with soft wide bloom levels) in `GraphicsQualityModel.cs` / `GraphicsQualityApplier.cs` so highlights reach `~0.90+` white, foreground blacks drop cleanly to `~0.10` without crushing night readability, and only true HDR radiances (sun disc, cloud sun-breaks, tracers, detonations) bloom without milky cloud washout. Verify `ExposureModel.cs` / `PhysicalAtmosphere.ViewExposure` stability against bright cloud gaps.
3. **Lightweight exterior optical finish compositor (`OpticalFinishCompositorEffect.cs` + `optical_finish.glsl`):**
   - Add a `PostTransparent` compute compositor effect following [ADR-0042](0042-photoreal-explosions-shockwaves-and-animated-destruction.md)'s `ShockwaveRefractionCompositorEffect` pattern (MSAA compute copy, `< 256×144` rear-view mirror skip, 6-frame deferred RID retirement, `0 B/frame` steady allocation): apply halo-clamped perceptual contrast-adaptive sharpening (CAS) with an anti-shimmer threshold (protecting 1-px aircraft silhouettes and hedges from ringing) plus a subtle exterior-only optical lens vignette (`~5–7%`, fading to `0%` in cockpit view). Disabled on `Low` (`0 ms` idle cost) and toggleable via `--no-optical-finish`.
4. **Camera-shutter exterior propeller blur (`spitfire_prop_blur.gdshader`):**
   - Keep `cockpit_view == 1.0` subtlety untouched while strengthening exterior (`cockpit_view == 0.0`) N-blade shutter spokes, mid-span paddle opacity (`r = 0.15..0.70`), feathered tips, and grazing sheen across all 24 propeller aircraft.
5. **Urban contact AO & roof finish (`structure_common.gdshaderinc`):**
   - Deepen ground-contact and eave ambient occlusion plus slate/terracotta roof-plane roughness, patina, and ridge contrast while strictly preserving the Early-Z opaque invariant (`0` `discard` on opaque building shaders).

### Pillar 2 — Volumetric Cloud Underside Relief, Local Self-Shadowing, Silver Lining, Skylight & Reflections ([Spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md))

Extends [Spec 0083](../specs/0083-cloud-shapes-and-layers.md) and [Spec 0084](../specs/0084-cloud-light-and-shadows.md) while strictly upholding ADR-0041's rule that cloud light is physically calculated (zero hand-picked storm colours):

1. **Underside billow & optical-thickness relief (`volumetric_clouds_density.glslinc`):**
   - Sculpt Nyquist-bandlimited lumpy underside turbulence and internal optical-thickness pockets on convective heaps (`Cu`/`TCu`/`Cb`, `h < 0.35`) and multi-scale cellular/undulatus underside billows on flat sheets (`St`/`Sc`/`Ac`) without clipping `CloudMap` texel walls (`-VC_RIM_REACH`). Strictly enclose all new underside/rim displacement inside coarse `search` margins (`detail_weight < 0`) so zero terraces, contour lines, or white specks return.
2. **Local billow self-shadowing (`volumetric_clouds_raymarch.glsl`):**
   - Tighten deterministic, non-jittered step 0 billow sampling in `depth_to_light` (`light_foot0` down from `135 m` toward `~72 m`) and add lightweight band-limited upward/near-step local occlusion so individual lobes and underside pockets self-shadow crisply even at noon without temporal shimmer.
3. **Dual-lobe forward-scatter silver lining & sun-gap shafts (`volumetric_clouds_light.glslinc` + `volumetric_clouds_raymarch.glsl`):**
   - Extend `vc_sun_phases(cos_theta)` with a bounded narrow forward-scatter Mie peak (`g ~ 0.90–0.92`, NaN/firefly-safe) weighted by thin optical depth (`exp(-depth)`) so thinning sun-facing rims and gaps climb genuinely into HDR (`1.5–4.0+`) and feed AgX + Pillar 1 bloom; calibrate `sunbeams()` so sunlit crepuscular shafts read through cloud breaks without lifting shadowed air.
4. **Spatial skylight map & reflection-probe clouds (completing Spec 0084 steps 6 & 11):**
   - Pack a `128²` spatial skylight map and a `128²` overhead cloud reflection dome into the existing double-buffered ping-pong `cloud_sun_map_a/b` atlas (`volumetric_clouds_shadow.glsl` / `VolumetricCloudsCompositorEffect*.cs` / `CloudSunlight.cs`, requiring zero new global shader uniforms or `project.godot` edits and zero material-rebuild stalls) so ground and clouds darken beneath thick storm cores, brighten near cloud breaks, and pick up warm evening underside bounce (`cloud_shadow_map.gdshaderinc`).
   - Sample the packed cloud reflection dome inside `sky_physical.gdshader` (`AT_CUBEMAP_PASS`), driven by strictly throttled / dirty-checked cubemap refreshes in `SkyAtmosphereApplier.cs` (preserving the zero per-frame sky cubemap re-bake invariant), so polished metal, satin paint, and canopy glass mirror the real overhead cloudscape.

### Pillar 3 — 3D *Bocage* Hedgerow Relief, Multi-Species Foliage & Continuous Forest Canopy ([Spec 0079](../specs/0079-vegetation-and-canopy.md))

Builds on [Spec 0077](../specs/0077-composed-ground.md) and [Spec 0135](../specs/0135-vegetation-foliage-and-ground-clutter.md) with a two-tier hedgerow strategy and full foliage depth:

1. **Tier A — Shader-space 3D hedgerow relief (`terrain_fields.gdshaderinc` + `terrain_common.gdshaderinc`):**
   - Emit hedge ridge normal direction and lumpy bush/tree-crown height variation from `field_at()` (repeating cleanly every `10,240 m` wrap period); perturb terrain `NORMAL` inside `~4 km` (distance-gated for `Ultra` pre-pass efficiency) for sunlit/shaded hedge flanks and `fd.tree` domes, deepen directional ragged bush cast shadows, and sharpen foliage-vs-furrow tonal contrast.
2. **Tier B — Zero-alloc `MultiMesh` 3D *bocage* hedges (`FieldBocageModel.cs` + `ForestStreamer.FieldBocage.cs` + `ForestStreamer.Bocage.cs` + `ForestAssets.Bocage.cs`):**
   - Add an engine-free deterministic `FieldBocageModel` (`src/IronSkies.FlightModel/World/FieldBocageModel.cs`) mirroring `terrain_fields.gdshaderinc`'s `10,240 m` field-edge geometry on worker threads to place continuous 3D hedge strips (with natural gaps, farm gates, and emergent oak/elm trees) inside `~1.5–2.2 km`, excluding airfields (`AirfieldSpatialIndex` / `field_gap`), roads, buildings, water, and woods, uploaded strictly via `RenderingServer.MultimeshSetBuffer` (`0 B/frame`), and handing off seamlessly to Tier A via IGN fade (`<= 3%` luminance delta).
3. **Expanded species crowns, leaf-cluster shading & continuous far canopy:**
   - Deliver Spec 0079's 11 European tree species (multiple crown forms, regional & seasonal mixes), leaf-cluster normal/crown-depth AO/backlit SSS lighting and multi-angle depth-shaded impostors (`tree.gdshader`, `tree_impostor.gdshader`), plus a bumpy continuous mid/far forest canopy surface (`ForestStreamer.Canopy.cs` + `terrain_common.gdshaderinc`) from `~1.5 km` outward.

### Pillar 4 — Unified Layered Aircraft & Cockpit PBR Materials ([Spec 0080](../specs/0080-aircraft-and-cockpit-materials.md))

Builds on [Spec 0134](../specs/0134-cockpit-pbr-visual-overhaul.md) with zero 3D geometry edits across all 47 flyable aircraft:

1. **Engine-free `AircraftMaterialFinishModel` (`src/IronSkies.FlightModel/Aircraft/AircraftMaterialFinishModel.cs`):**
   - Deterministically maps each aircraft and surface finish class (satin/matte service camouflage, doped linen fabric control surfaces, anisotropic bare metal, night matte, clear-coat/waxed sheen) and mission-seed squadron wear (`New` / `Used` [default] / `Worn`) with zero allocations.
2. **Unified layered exterior PBR shader core (`airframe_pbr_core.gdshaderinc`, `airframe_exterior_pbr.gdshader`, `airframe_damaged.gdshader`):**
   - Share one layered PBR core (`airframe_pbr_core.gdshaderinc`) across intact Early-Z `airframe_exterior_pbr.gdshader` (`cull_back` LOD0 + `NextPass` hull inside) and pre-warmed `airframe_damaged.gdshader` (`cull_disabled` + `AIRFRAME_FRACTURE_CUTS`, eliminating mid-flight material-swap hitches when taking hits), preserving 4K scheme albedo/ORM/normal textures (`<= 5%` reflectance drift under neutral white sky) while adding per-scheme satin/fabric/bare-metal response, object-space stressed-skin micro-waviness (oil-canning between ribs/stringers), subtle airflow exhaust/oil/edge wear, rain wetness (`ground_weather()`), sky/cloud Fresnel reflections (`atmo_mirrored` + reflection probe), and full battle-damage compatibility.
3. **Cockpit material classes & canopy micro-scratches:**
   - Refine painted metal, chipped edges, leather/webbing, rubber, anodized bezels, and dial glass across `cockpit_finish.gdshader`, `cockpit_rigid_pbr.gdshaderinc`, `spitfire_cockpit_finish.gdshader`, and optical canopy shaders (`cockpit_glass.gdshader`, `cockpit_passive_glass.gdshader`, `spitfire_canopy_glass.gdshader`) with ultra-subtle sun-facing Perspex micro-scratches that never hinder ADR-0024 air-to-air spotting.

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Real-time AI / neural image-to-image or diffusion post-filter over the finished frame | Re-confirmed rejected (extending [ADR-0040](0040-photoreal-rendering-architecture.md)): introduces temporal flicker/swimming between frames, can hallucinate, smear, or erase 1–2 px distant aircraft silhouettes and tracers critical to [ADR-0024](0024-realistic-aircraft-visibility-and-spotting.md) spotting, adds heavy vendor-dependent GPU/VRAM overhead, and breaks deterministic reproducibility across AMD/NVIDIA Linux & Windows builds. Offline AI assistance for PBR textures remains allowed strictly under [ADR-0015](0015-open-code-protected-assets.md) open-weights rules. |
| Hand-tuned colour-grading LUTs or per-preset dark storm tints | Violates ADR-0040 and ADR-0041's single physical light model; looks plausible on one midday view while breaking dusk, overcast, storm, and night scenes. |
| Full-screen depth-buffer aerial perspective pass | Rejected in [Spec 0075](../specs/0075-physical-atmosphere-and-exposure.md): post-MSAA single depth per pixel causes bright haloing along canopy struts, wings, and roof silhouettes against the sky. Shadow-aware `atmo_fog_lit` inside `atmosphere.gdshaderinc` handles MSAA 4× and transparent geometry cleanly. |
| Require 47 manual 4K wear/roughness texture rebakes before shipping Spec 0080 | Adds hundreds of MiB of VRAM/package growth (violating Spec 0080's `<= 10%` VRAM cap) and delays fleet-wide parity. Procedural object-space + ORM/cavity + `AircraftMaterialFinishModel` upgrades all 47 aircraft immediately while supporting optional baked masks where warranted. |
| Switch immediately to sparse voxel cloud volumes (Nubis Cubed) | Remains the ADR-0041 stop-rule fallback if underside sculpting + local self-shadowing fails the blind review; avoids large 3D volume memory and a bespoke authoring pipeline while keeping clouds inside `3.0 / 4.0 ms`. |
| Place 3D `MultiMesh` hedges out to `15 km` across all fields | Exceeds draw, instance-buffer, and RAM budgets on `High`. Combining near-range `MultiMesh` (`<= 2.2 km`) with shader 3D normal/shadow relief (`terrain_fields.gdshaderinc` / `terrain_common.gdshaderinc`) achieves continuous depth within `+0.5 ms`. |

## Budgets & Invariants

### GPU & Memory Budgets (`3608×2030`, London sideways, Radeon RX 9060 XT)

| Scope | `High` Ceiling | `Ultra` Ceiling | Notes |
| --- | --- | --- | --- |
| Whole frame (clear / standard daylight, ADR-0040) | `<= 8.5 ms` median | `<= 16.0 ms` median | Must not regress `frame p99` or pacing ([Spec 0038](../specs/0038-cockpit-frame-pacing.md)). |
| Volumetric clouds + shadow/skylight maps (worst storm, ADR-0041) | `<= 3.0 ms` | `<= 4.0 ms` | `0 ms` clear sky; shadow + skylight pass `<= 0.5 ms` `High`. |
| Pillar 1 — `OpticalFinishCompositorEffect` | `<= 0.15 ms` | `<= 0.15 ms` | `0 ms` on `Low` and under `--no-optical-finish`; skips `< 256×144` mirror `SubViewport`. |
| Pillar 3 — 3D *bocage*, foliage & canopy ([Spec 0079](../specs/0079-vegetation-and-canopy.md)) | `<= +0.5 ms` | `<= +0.8 ms` | Package growth `<= 40 MiB`; direction-card VRAM `<= 96 MiB`. |
| Pillar 4 — Unified aircraft & cockpit PBR ([Spec 0080](../specs/0080-aircraft-and-cockpit-materials.md)) | `<= +0.3 ms` | `<= +0.4 ms` | Measured in cockpit and 6-aircraft formation; `<= 10%` texture VRAM growth/aircraft. |

### Zero-Allocation, Determinism & Engine Hygiene Invariants

- **Engine-free simulation core ([ADR-0007](0007-csharp-runtime.md)):** `AtmosphereModel`, `ExposureModel`, `GraphicsQualityModel`, `FieldBocageModel`, and `AircraftMaterialFinishModel` live in `src/IronSkies.FlightModel`, use `double` + `DeterministicMath` only, and produce bit-identical results on Linux and Windows with `0 B/frame` steady-state simulation/combat/HUD allocations (`./tools/run_gates.sh --only alloc <= 300 B/f`, `0` Gen1/Gen2 pauses).
- **AI & server cloud parity ([ADR-0041](0041-living-weather-and-cloud-light.md)):** `CloudFieldModel` deterministic placement hashes and `WeatherCloudLineOfSight` remain untouched; GPU cloud detail stays strictly inside `VC_RIM_REACH` and coarse `search` bounds.
- **No Forward+ stalls ([ADR-0042](0042-photoreal-explosions-shockwaves-and-animated-destruction.md), [ADR-0066](0066-online-multiplayer-smoothness-and-reconciliation.md)):** All streamed `MultiMesh` layers upload via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances` (never `SetInstanceTransform`); global cloud shadow/skylight textures stay double-buffered ping-pong (zero material-rebuild hitches); compute compositor effects use 6-frame deferred RID retirement; all C# and Python files obey the `<= 1,200`-line hard gate (`tools/check_file_sizes.py`).

### Asset Licensing ([ADR-0015](0015-open-code-protected-assets.md))

- Engine/simulation C# code and Python tools ship under MIT (`LICENSE`).
- Project-original shaders (`optical_finish.glsl`, modified `.gdshader`/`.gdshaderinc`/`.glsl*`), original vegetation/canopy textures/cards, and single-asset builder scripts are all rights reserved (`LICENSE-ASSETS.md`, carrying `Protected project-original shader (ADR-0015)` headers and never labeled CC BY).
- External photographic references and third-party texture inputs must be strictly open/free (CC0, CC BY, MIT/BSD/Apache, PD, or Copernicus/Sentinel; never NC/ND/SA/GPL; `reference-photos/` stays git-ignored) and pass `python3 tools/check_licenses.py`.

## Verification (`photoreal_review`)

Acceptance follows [ADR-0040](0040-photoreal-rendering-architecture.md) §1 and [Spec 0074](../specs/0074-photoreal-reference-review.md):

1. **Mandatory clean import before every GPU capture:** clear `game/.godot/imported/volumetric_clouds_*.{res,md5}` whenever any `.glsl*` file changes, run `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import`, and run captures exclusively under `flock /tmp/iron-skies-gpu.lock`.
2. **Quantitative forensic gate (`tools/photoreal_review.py stats`):** compare before/after captures against the clean `main` baseline on luminance dynamic range (`p1`, `p5`, `p50`, `p95`, `p99`, `std`), cloud-shadowed foreground ground RGB/blue-veil reduction, cloud underside detail gradient (`grad`), aircraft specular peak (`p99` with `<= 5%` neutral-sky albedo drift), shimmer stability in motion, and median GPU frame time (`gpu_attribution.sh` / `pacing_bench.sh`).
3. **Visual & blind-vote acceptance:** inspect downscaled (`<= 1200 px`) side-by-side comparison sheets per lane and run the owner blind vote (`tools/photoreal_review.py vote`) across sets `L` and `W` (`>= 9/12` wins, zero clearly worse views).
4. **Full repository gates:** `dotnet test tests/IronSkies.FlightModel.Tests -c Release`, `dotnet build --disable-build-servers game/IronSkies.Game.csproj`, `python3 tools/check_docs.py`, `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, and `tools/run_gates.sh` (including `--only alloc`) must pass before merge.

## Consequences

- Existing `main` photoreal review baselines (`before75`/`after84`) are superseded once all four pillars integrate; fresh `before`/`after` pairs from `1cb65c526` serve as the comparison baseline.
- Changing `PhotographicWhite`, `PhotographicContrast`, and `GlowHdrThreshold` affects every daylight, storm, dusk, night, tracer, and explosion frame, so Spec 0154 must verify all four lighting regimes plus tracers/explosions before merge.
- Because `terrain_common.gdshaderinc` wires Spec 0154's `atmo_fog_lit` alongside Spec 0079's 3D hedgerow relief, `atmo_fog(...)` remains backward-compatible so Pillar 1 and Pillar 3 can develop and verify cleanly in parallel and integrate with a single call-site hook.
- All flight physics, deterministic simulation outcomes, take-off goldens, aircraft 3D geometry, and network wire protocols remain untouched.
