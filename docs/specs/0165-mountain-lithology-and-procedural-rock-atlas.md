# 0165 — Regional mountain lithology, procedural rock atlas, physical snowline & shader fixes

**Status:** implemented, vote open (2026-12-30)
**Updated:** 2026-12-30
**Area:** terrain, rendering, shaders, weather, tools, art

> **Related:** [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md) Pillars 1 & 2,
> [ADR-0006](../adr/0006-floating-origin.md), [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md),
> [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md),
> [Spec 0074](0074-photoreal-reference-review.md), [Spec 0086](0086-precipitation-fog-and-storms.md),
> [Spec 0166](0166-mountain-dem-sharpness-lod-normals-and-shadows.md),
> [Spec 0167](0167-alpine-treeline-krummholz-and-3d-crag-outcrops.md),
> [rendering & performance wiki](../wiki/rendering-and-performance.md).

## Goal

Transform bare alpine rock, cliff shading, scree aprons, and mountain snow cover across all 10 major European and High Atlas ranges from uniform, waffle-patterned, over-snowed slopes into geologically authentic, regionally differentiated photoreal rock surfaces — while fixing all four forensic baseline shader defects (June snowline blanketing + tree frosting, Zermatt `crown_noise` polka dots, steep-slope waffle grid + planar cliff streaking, and Dover Cliffs hyperbolic waterline arches) and establishing the shared `v_mountain_vtx` (`COLOR`) and `mountain_shadow_tex` shader contracts with [Spec 0166](0166-mountain-dem-sharpness-lod-normals-and-shadows.md).

## Current state

Forensic audit of `main` and 12 baseline `1920×1080` `Ultra` captures (`1944-06-20`, `review-clear`) confirmed six interlocking material and shader defects:

- **Over-blanketing June snowline & frosted summer trees:** `WorldSurfaceWeatherModel.SnowLineMslM` (`src/IronSkies.FlightModel/Atmosphere/WorldSurfaceWeatherModel.cs:31-32`, wired in `GroundWeather.cs:87`) computes `Max(freezingLevelMslM - 800.0, 600.0)` = `1,961 m` under summer `review-clear.json`. Together with `ground_weather.gdshaderinc:22-23` and `terrain_common.gdshaderinc:1765,1799-1809`, solid white `old_snow` begins at `1,651 m` and blankets peaks above `2,150 m` in mid-June, running *after* `TERRAIN_ROCK_SURFACE` and holding snow onto `56°` walls (`wx_nw.y >= 0.56`). `tree.gdshader:260-278` and `tree_impostor.gdshader:263-281` pass `ragged_m = 0.0`, frosting live June spruce canopies white from `1,861 m`.
- **Single rock texture & ortho-gated dropouts:** `terrain_common.gdshaderinc:1410-1610` uses one `rock_cliff_detail.png` and one neutral dark tint (`vec3(0.09..0.145)`) across all of Europe, and suppresses rock wherever Sentinel-2 orthophotos have mild green tint or chroma (`30–93%` bare-rock mask dropouts in Tatras, Nordkette, Dolomites, and Scotland).
- **Steep-slope orthogonal waffle grid & Nyquist sparkle:** Full-res 2D FFT matched live cliff stripes to `0.0°–0.5°` against `terrain_common.gdshaderinc:1492-1502,1594-1597` (`sb2 = sin(sy * 2π/26.0)` + `strata_bevel`, dipped by `0.26*x - 0.18*z`) intersecting `gen_terrain_rock_textures.py:139,151-162` (`fissure_steep` 11–12 vertical cracks/tile = `23–25 m @ -8°` crossing horizontal `bench_shelf` seams), stamped a second time unrotated at `S_NEAR = 52 m` with a hard `step(0.08)` triplanar cutoff (`:1484`) and low-quality BC1/BC3 normal compression (`compress/normal_map=0`). Un-bandlimited `value_noise(source_pos * 0.11)` (`9.09 m`, `:1801`) and `sb3` (`7.5 m`, `:1498`) alias at `5–6 km`.
- **Planar-XZ vertical cliff streaking:** `ground_detail` (`terrain_common.gdshaderinc:901-1215`) applies horizontal `32 m`/`136 m` textures with zero slope fade, stretching `3×` vertically down steep walls (`norway-lysefjord`).
- **Zermatt valley snow polka dots & Nordkette forest dimples:** Single-octave Cartesian `crown_noise(fp_world / 15.0)` (`terrain_common.gdshaderinc:176-187,626-646,774-777`) applies `-0.92` normal tilts and `0.42` `terrain_sun_occ` shadow pits; `ground_snow` (`:1806-1809`) paints half-alpha white over forest polygons without damping `crown_slope` or `terrain_sun_occ`.
- **Dover Cliffs hyperbolic dark waterline arches:** Coarse `1,953 m/px` ETOPO1 `landcover.png` marks Dover's coastline as water (`R=255`); `mask_tex` (`terrain_common.gdshaderinc:49`) uses `filter_linear` (contradicting line 48's comment) with `step(0.5, mask.r)` (`:760`), creating bilinear hyperbolic water cutouts up to `+35 m` on the vertical chalk face that zero `chalk_w` via `water_suppress`.

## Requirements and constraints

- **Engine-free, deterministic & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** `MountainLithologyCatalog` and `WorldSurfaceWeatherModel` live in `src/IronSkies.FlightModel`, use IEEE 754 `double` + `DeterministicMath`, and pass `AllocationProbe.MinAllocatedBytes == 0`.
- **Flat & `--globe` parity ([ADR-0014](../adr/0014-round-earth-world.md)):** Lithology zone selection, triplanar coordinates, elevation/latitude snowline, and water gating must work identically in flat `europe-1944` and `--globe`.
- **GPU & `Ultra` pre-pass budget ([ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md)):** Mountain shader delta `<= +0.35 ms` `High` / `<= +0.55 ms` `Ultra` at 4K; flat lowland (`rock_chunk_enable == 0`) delta `<= +0.02 ms`. Gate close high-frequency `NORMAL`/`ROUGHNESS` taps inside `< 2.0 km`, and fold POM self-shadowing into `direct_sun.x`/`ALBEDO` (never `NORMAL`/`ROUGHNESS`) so Godot's `Ultra` depth-normal-roughness pre-pass skips it.
- **Asset licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** C# code, JSON catalogs, and `gen_terrain_rock_textures.py` (data/pipeline code) follow repo licensing, while generated `game/assets/terrain/rock/*.png` textures and `.gdshader`/`.gdshaderinc` shaders are 100% project-original procedural assets protected under `LICENSE-ASSETS.md` (zero pixel copying from reference photos; documented in `docs/assets-and-licensing.md` in this lane's PR).
- **File ownership & size ratchet (`tools/check_file_sizes.py`):** Extract rock shading cleanly into `game/assets/shaders/terrain_rock.gdshaderinc` and keep all new C# files `<= 1,200` lines.

## Design

### 1. Regional Mountain Lithology Catalog (`MountainLithologyCatalog.cs`, `mountain_lithology.json`, `TerrainWorld.Mountains.cs`)

Mirror `CoastalCliffCatalog.cs` with an engine-free catalog defining 10 reference-grounded mountain lithology zones plus a neutral Alpine default fallback, uploaded (up to 8 nearest active zones) to shared terrain and far-terrain materials:

| Zone ID | Archetype Mix | Bedrock / Crevice / Scree Character (Linear Target) | Strata Strength | Vertical Streaks | Snow-Shed Angle | Treeline (m) |
| --- | --- | --- | --- | --- | --- | --- |
| `high-tatras` | Crystalline granite/granodiorite | Cool neutral-silver grey (`0.34–0.52`), dark charcoal dihedrals, pale grey angular scree | `0.00` | Low | `48°` | `1,550` |
| `western-alps-granite` | Crystalline granite + gneiss | Medium-dark cool slate/charcoal gneiss (`0.28–0.46`) & silver protogine ribs | `0.10` | Low–Med | `46°` | `1,980` |
| `northern-calcareous-alps` | Stratified pale limestone | Bright silver/ash-grey limestone (`0.50–0.68`), steel-grey chutes, bright scree cones | `0.75` | Medium | `48°` | `1,800` |
| `dolomites` | Stratified dolomite | High-albedo pale cream/ivory/buff (`0.55–0.74`), cool weathered upper towers, pale *ghiaioni* | `0.85` | High | `50°` | `2,000` |
| `pyrenees` | Dual ochre limestone + dark horn | Warm ochre-tan lower tiers (`0.46–0.62`), pale grey upper beds, dark charcoal metamorphic core | `0.80` | Medium | `48°` | `2,050` |
| `carpathians-fagaras` | Foliated schist + granite/karst | Weathered olive/charcoal schist (`0.26–0.42`) & cool Retezat granite; broad pale talus | `0.35` | Low–Med | `48°` | `1,700` |
| `norwegian-fjords-scandes` | Dark gneiss & gabbro | Dark charcoal-slate / blue-grey gneiss (`0.18–0.34`), pale rockfall scars, strong black runoff | `0.05` | Very High | `52°` | `850` (coast `350`) |
| `scottish-highlands` | Dark volcanic rhyolite/gabbro | Wet charcoal-grey / slate-purple (`0.16–0.30`), blocky buttresses, narrow scree chutes | `0.20` | High | `46°` | `400` |
| `dinaric-balkan-karst` | Sun-bleached karst limestone | Highest European albedo — chalky white/pale ash/cream (`0.60–0.78`), blinding white scree | `0.75` | Medium | `50°` | `1,750` |
| `high-atlas` | Arid volcanic + red sedimentary | Deep chocolate-maroon volcanics (`0.22–0.36`) + terracotta/burnt-ochre rilled slopes (`0.42–0.60`) | `0.45` | Low | `48°` | `0` (oasis only) |

### 2. Seasonal / Climatic Snowline & Tree Snow Fix (`WorldSurfaceWeatherModel.cs`, `GroundWeather.cs`, `ground_weather.gdshaderinc`, `tree*.gdshader`)

- Separate permanent climatic `SnowLineMslM(dayOfYear, latitudeDeg, freezingLevelMslM)` from instantaneous precipitation `coldM = freezingLevel - SnowBelowFreezingM` (retaining a backward-compatible overload for existing tests):
  - Compute seasonal snowpack elevation smoothly from day-of-year and latitude: in mid-June (`DOY ~172`), Central/Southern Europe (`42–50°N`) sits at `~2,850–3,150 m`, Scandes (`60–64°N`) at `~1,550–1,800 m`, and High Atlas (`31°N`) at `~3,600+ m`; in mid-winter (`DOY ~15`), drops to `~600–1,100 m` (clamped to never exceed `freezingLevel + 600 m` during cold outbreaks).
- In `ground_weather.gdshaderinc`, return or expose fresh precipitation snow separately from `old_snow` (or gate `tree.gdshader` / `tree_impostor.gdshader` on precipitation/winter snow rather than summer `old_snow`), eliminating frosted June spruce canopies while keeping winter/snowstorm tree frosting intact.
- Harmonize alpine terrain snow inside `terrain_rock.gdshaderinc`: shed cleanly off faces steeper than the zone's `snow_shed_angle` (`42–52°`) at all view distances (`0–50 km`), accumulate snow in concave couloirs (`ridge_convexity < 0` / `-curv`) and horizontal bedding shelves (`det.g`), apply a north-vs-south solar aspect offset (`±250 m` via world normal Z), preserve Sentinel-2 glaciers (`snow_photo`), and band-limit snow-edge breakup noise by `rock_fp`.

### 3. ADR-0015 Multi-Archetype Procedural Rock & Scree Atlas (`gen_terrain_rock_textures.py`)

- Generate 4 seamless `1024×1024` rock archetypes (packed into `Texture2DArray` or individual textures wired in `TerrainWorld.Materials.cs` and `tools/gen_export_presets.py`):
  1. `0` — Crystalline granite / granodiorite (Voronoi-faceted angular blocks, sharp conjugate dihedrals, zero periodic horizontal beds or picket-fence vertical lines).
  2. `1` — Stratified limestone / dolomite (horizontal/inclined bedding shelves `cenge`, vertical chimneys, fluted karst joints, clean pale weathering).
  3. `2` — Dark gneiss / gabbro / volcanic (sheer glacially scoured dark slabs, irregular vertical water/algae runoff streaks, pale fracture scars).
  4. `3` — Foliated schist / arid rilled sedimentary (steep cleavage planes, dendritic erosion rills, warm/olive mineral variation).
- Plus seamless `512×512` slope-aligned angular scree/talus detail + normal maps.
- Channel packing: `detail` (`R` albedo modulation, `G` angular heightfield, `B` fracture cavity AO, `A` roughness `0.72–0.98`, BC7 `compress/high_quality=true`); `normal` (`RGB` tangent normal derived via Sobel from exact heightfield, BC5 `compress/normal_map=1`, `compress/high_quality=true`).

### 4. Extracted `terrain_rock.gdshaderinc`, Zero-Waffle Triplanar, Close POM & Baseline Fixes

- Extract the `#ifdef TERRAIN_ROCK_SURFACE` block out of `terrain_common.gdshaderinc` into `game/assets/shaders/terrain_rock.gdshaderinc`.
- **Lithology-driven rock & scree masking:** Derive bare rock primarily from slope (`effective_sin_slope`), elevation relative to regional treeline, and curvature, modulated by low-frequency ortho macro tint — removing brittle greenness/saturation dropouts. Place prominent scree/talus aprons on `24–38°` concave foot slopes below cliffs.
- **Zero-waffle 4-scale triplanar:** Sample at `12 m` close (`< 1.8 km`, normal-gated `< 2.0 km`), `48 m` near (rotated `37°` + low-freq domain warp), `220 m` macro, and `880 m` mega with smooth `tri_w` (`smoothstep` instead of `step(0.08)`). Drive strata strictly from the zone's `strataStrength` (`0.0` on Tatras/Norway/Western Alps granite!) with organic domain-warped folds rather than raw periodic `26 m` sine stripes.
- **Close-range steep-cliff POM & self-shadow:** Inside `< 1,400 m` (disabled on `Low`), perform 3-step parallax offset using detail `G` height along the tangent view ray + 1-tap sun-direction height offset for crisp micro-ledge self-shadowing, folded into `direct_sun.x` / `ALBEDO` so the `Ultra` pre-pass skips it.
- **Wet rock response:** Make exposed bedrock/scree impermeable (`ROUGHNESS 0.25–0.42`, darkened wet stone) when `weather_wetness > 0`.
- **Shared contracts with [Spec 0166](0166-mountain-dem-sharpness-lod-normals-and-shadows.md):**
  - Vertex `COLOR` (`varying vec4 v_mountain_vtx`): when `v_mountain_vtx.a < 0.5`, use `effective_sin_slope = max(sin_slope, v_mountain_vtx.r)`, `ridge_convexity = v_mountain_vtx.g * 2.0 - 1.0`, and `mountain_sky_ao = v_mountain_vtx.b`; fall back cleanly when `v_mountain_vtx.a >= 0.5`.
  - Far mountain shadow uniforms: declare `mountain_shadow_tex`, `mountain_shadow_rect`, and `mountain_shadow_enabled`, multiplying `direct_sun.x` by the edge-feathered sample when enabled.
- **Three extra baseline shader defect fixes (`terrain_common.gdshaderinc`):**
  1. Replace single-octave Cartesian `15 m` `crown_noise` (`:627-645`) with two non-harmonic rotated octaves (`17 m @ 0°` + `29 m @ 37°`, softer gain) and properly damp canopy pits/normals where snow covers forest floor.
  2. Fade planar-XZ `ground_detail` (`:901-1215`) cleanly to `0` on steep slopes (`1.0 - smoothstep(0.45, 0.70, gd_sin_slope)`).
  3. Gate coarse ETOPO1 `landcover.r` sea water (`:765-773`) by elevation and flatness: `sea_elev_gate = (1.0 - smoothstep(1.0, 3.5, elev_m)) * smoothstep(0.84, 0.96, world_normal.y)`, eliminating Dover Cliffs' hyperbolic dark waterline arches while keeping chalk strata sharp.

## Plan

1. [x] Implement engine-free `MountainLithologyCatalog.cs`, `game/assets/terrain/rock/mountain_lithology.json`, `MountainLithologyCatalogTests.cs` (`0 B` alloc + 10-range coverage), and `TerrainWorld.Mountains.cs` uniform uploader (flat + `--globe`).
2. [x] Implement seasonal/latitude climatic snowline in `WorldSurfaceWeatherModel.cs`, `GroundWeather.cs`, `ground_weather.gdshaderinc`, and precipitation/winter tree snow gating in `tree.gdshader` / `tree_impostor.gdshader` + unit tests.
3. [x] Upgrade `tools/textures/gen_terrain_rock_textures.py` to generate the 4 Voronoi/fracture rock archetypes + scree maps with BC7/BC5 `.import` settings, wire into `TerrainWorld.Materials.cs` / `tools/gen_export_presets.py`, and add ADR-0015 rows to `docs/assets-and-licensing.md`.
4. [x] Extract `game/assets/shaders/terrain_rock.gdshaderinc`, implement lithology-driven rock/scree/snow-shedding, zero-waffle 4-scale rotated triplanar, close POM + self-shadow, wet rock, and the `v_mountain_vtx` / `mountain_shadow_tex` contracts.
5. [x] Apply the rotated 2-octave `crown_noise` fix, `ground_detail` steep-slope fade, and Dover sea-elevation gate in `terrain_common.gdshaderinc`.
6. [x] Reimport textures, run unit/build/license/file-size checks, and verify all 14 mountain/cliff/winter/photoreal views visually before/after (`14/14` verified clean; repeat luma diff `0.0001 / 255`; High Tatras 4K `High 4.38 ms` / `Ultra 9.22 ms`; `--only alloc 213.0 B/f`, `0` GCs).

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers
dotnet build --disable-build-servers game/IronSkies.Game.csproj
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
```

- **Visual gates (before/after `1920×1080` `Ultra` captures):**
  - June High Tatras, Nordkette, Dolomites Sella, and Pyrenees Gavarnie show bare geologically distinct rock faces with snow strictly in shaded couloirs/high elevations (zero whipped-cream blanketing, zero frosted June spruce trees).
  - Zero orthogonal brickwork/waffle grid on Trollveggen (flat & `--globe`), Tatras, and Gavarnie; zero planar vertical streaking on Lysefjord; zero polka-dot craters on Zermatt valley floor; zero hyperbolic dark waterline arches on Dover Cliffs.
  - Distinct regional palettes visible across Tatras granite, Dolomites pale cream-buff, Norway dark wet gneiss, Scotland dark volcanic crags, and Pyrenean warm ochre/grey tiers.
- **Performance & hygiene:** `AllocationProbe.MinAllocatedBytes == 0`, `<= +0.35 ms` `High` / `<= +0.55 ms` `Ultra` mountain GPU delta, `<= +0.02 ms` London lowland delta.

## Risks and decisions

- **Pre-pass shader cost on `Ultra`:** Adding close triplanar taps or POM inside `NORMAL`/`ROUGHNESS` runs twice on `Ultra` (pre-pass + forward pass); gating close normals `< 2.0 km` and keeping POM self-shadow strictly in `direct_sun.x`/`ALBEDO` caps `Ultra` cost cleanly.
- **Backward compatibility with Spec 0166:** Before [Spec 0166](0166-mountain-dem-sharpness-lod-normals-and-shadows.md) lands, `v_mountain_vtx.a == 1.0` and `mountain_shadow_enabled == 0.0`, so Spec 0165 renders cleanly standalone and automatically picks up preserved far steepness, convexity, sky-AO, and far ridge shadows once Spec 0166 merges.

## Remaining work

- Owner blind photoreal vote per [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) and [Spec 0074](0074-photoreal-reference-review.md).

## Changelog

- 2026-12-30 — implemented (vote open) — Shipped 13-zone `MountainLithologyCatalog` + `mountain_lithology.json` + `TerrainWorld.Mountains.cs` (zero-decompress BC7/BC5 `Texture2DArray` atlas of 4×1024² rock archetypes + 2×1024² scree variants), seasonal/latitude `WorldSurfaceWeatherModel.ClimaticSnowLineMslM` + `CanopyWinterSnowFactor` + `ground_weather_canopy`, extracted `terrain_rock.gdshaderinc` (zero-waffle 4-scale triplanar, granite dihedral macro ribs, June high-alpine couloir snow pockets, unflipped close steep-cliff POM + self-shadow, pre-curvature `elev_m`, `v_mountain_vtx` & `mountain_shadow_tex` contracts), rotated 2-octave `crown_noise`, slope-faded `ground_detail`, and pre-curvature Dover `sea_elev_gate`. Verified `14/14` views (`repeat 0.0001 / 255`), High Tatras 4K `High 4.38 ms` / `Ultra 9.22 ms`, `--only alloc 213.0 B/f` (`0` GCs), and `0 B` unit alloc tests.
- 2026-12-30 — initial draft — Spec 0165 created under accepted [ADR-0070](../adr/0070-photoreal-rocky-mountains-and-alpine-cliffs.md).
