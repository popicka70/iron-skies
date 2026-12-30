# ADR-0070: Photoreal rocky mountains, regional lithology, DEM sharpness & 3D alpine crags

- **Status:** Accepted (extends [ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md), [ADR-0040](0040-photoreal-rendering-architecture.md), and [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md); upholds [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0014](0014-round-earth-world.md), [ADR-0015](0015-open-code-protected-assets.md), and [ADR-0066](0066-online-multiplayer-smoothness-and-reconciliation.md); tracked by [Spec 0165](../specs/0165-mountain-lithology-and-procedural-rock-atlas.md), [Spec 0166](../specs/0166-mountain-dem-sharpness-lod-normals-and-shadows.md), and [Spec 0167](../specs/0167-alpine-treeline-krummholz-and-3d-crag-outcrops.md))
- **Date:** 2026-12-30
- **Area:** terrain, rendering, shaders, weather, vegetation, world, tools
- **Related:** [ADR-0008](0008-ortho-imagery-source.md), [ADR-0025](0025-ground-photorealism-pipeline.md), [ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md), [ADR-0040](0040-photoreal-rendering-architecture.md), [ADR-0041](0041-living-weather-and-cloud-light.md), [ADR-0067](0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md), [Spec 0074](../specs/0074-photoreal-reference-review.md), [Spec 0079](../specs/0079-vegetation-and-canopy.md), [Spec 0086](../specs/0086-precipitation-fog-and-storms.md), [Spec 0135](../specs/0135-vegetation-foliage-and-ground-clutter.md), [rendering & performance wiki](../wiki/rendering-and-performance.md), [owner preferences wiki](../wiki/owner-preferences.md)

## Context

Iron Skies spans the full European and Mediterranean theatre (flat `europe-1944` and round-Earth `--globe`), including the High Tatras, Western Alps (Mont Blanc, Matterhorn), Northern Calcareous Alps (Tyrol Nordkette, Karwendel), Dolomites, Pyrenees, Southern Carpathians (Făgăraș, Retezat, Piatra Craiului), Norwegian Fjords and Scandes (Trollveggen, Lysefjord), Scottish Highlands (Glencoe, Ben Nevis), Dinaric/Balkan Karst, and High Atlas.

A systematic code audit and evidence-based comparison of 12 baseline in-game mountain and cliff captures (`1920×1080` `Ultra`, `review-clear`, `1944-06-20`, raking morning/afternoon sun) against 94 open-licensed real photographs across all 10 ranges exposed **eight concrete, quantifiable root causes** explaining why bare exposed rocks and jagged mountain cliffs currently read as tame, rounded, over-snowed, or artefacted:

1. **Over-blanketing June snowline & frosted summer spruce (`WorldSurfaceWeatherModel.cs:31-32`, `GroundWeather.cs:87`, `ground_weather.gdshaderinc:22-23`, `terrain_common.gdshaderinc:1765,1799-1809`, `tree.gdshader:260-278`, `tree_impostor.gdshader:263-281`):**
   - `SnowLineMslM(freezingLevel)` subtracts `800 m` from the instantaneous `0°C` freezing level (`~2,761 m` under summer `review-clear.json`), placing permanent `old_snow` at `1,961 m MSL`. Combined with `smoothstep(-100, 400, ...)` and `±210 m` ragged noise, white snow begins at `1,651 m` and reaches `95%` blanket by `2,150–2,360 m` in mid-June — burying the High Tatras (`2,655 m`), Nordkette (`2,277 m`), Dolomites Sella, and Pyrenees Gavarnie under smooth white snow.
   - The `ground_snow` block runs *after* `TERRAIN_ROCK_SURFACE`, overwriting rock colour/strata/crevices with flat `vec3(0.76, 0.80, 0.86)` while `slope_hold = smoothstep(0.56, 0.90, wx_nw.y)` holds snow onto `56°` cliff walls.
   - Tree shaders call `ground_weather(v_world_pos, 0.0)`, frosting live June spruce canopies white from `1,861 m` and mismatching terrain's `±210 m` transition.
2. **No regional rock lithology & broken Sentinel-2 rock gating (`terrain_common.gdshaderinc:1410-1610`):**
   - One single `rock_cliff_detail.png` and one neutral charcoal tint (`vec3(0.09..0.145)`) serve every European range, ignoring the `3–4×` real albedo and structural divergence between dark Norwegian gneiss/Scottish gabbro (`0.14–0.30`), cool non-bedded Tatras/Mont Blanc granite (`0.34–0.52`), bright pale Dolomites/Nordkette/Karst limestone (`0.50–0.78`), warm ochre Pyrenean tiers, and terracotta High Atlas volcanics.
   - Relying on Sentinel-2 orthophoto greenness (`rock_veg_green`) and saturation (`sat_cap`) drops out `30–93%` of steep bare rock masks in Tatras, Nordkette, Dolomites, and Scotland, while `rock_base` multiplies stretched planar-XZ orthophotos directly onto cliffs.
3. **Orthogonal steep-slope "waffle / brickwork" grid, planar cliff streaking & un-bandlimited snow sparkle (`terrain_common.gdshaderinc:306-336,1482-1598,1800-1801`, `gen_terrain_rock_textures.py:139,151-162`):**
   - Full-res 2D FFT of `norway-trollveggen` (flat & `--globe`), `high-tatras-peaks`, and `pyrenees-gavarnie` matches shader constants to `0.0°–0.5°`: rigid world-locked sinusoidal strata (`sb2 = sin(sy * 2π/26.0)` + `strata_bevel`, dipped by `0.26*x - 0.18*z` -> `+14.6°` Tatras, `-10.8°` Gavarnie) intersect `rock_cliff_detail.png`'s periodic near-vertical `fissure_steep` (`11–12` cycles per `280 m` tile = `23–25 m @ -8°`) and horizontal `bench_shelf` seams, stamped a second time unrotated at `52 m` with a hard `step(0.08)` triplanar blend seam and low-quality BC1/BC3 normal compression (`compress/normal_map=0`).
   - Un-bandlimited `value_noise(source_pos * 0.11)` (`9.09 m` period) and `sb3` (`7.5 m`) alias below Nyquist (`< 2 px/cycle`) at `5–6 km`, causing pixelated snow-rock edges.
   - Planar-XZ `ground_detail` (`terrain_common.gdshaderinc:901-1215`) has zero slope fade, smearing vertically by `3×` down sheer walls like Lysefjord.
4. **Forest `crown_noise` polka-dot craters under snow & bumpy forested grids (`terrain_common.gdshaderinc:176-187,626-646,774-777,1806-1809`):**
   - Single-octave Cartesian `15 m` `crown_noise(fp_world / 15.0)` applies steep `±0.92` normal tilts and `0.42` `terrain_sun_occ` craters. When `ground_snow` overwrites valley forests (`matterhorn-alps` Zermatt floor) without clearing `crown_slope` or `terrain_sun_occ`, it punches crisp `15 m` dark grey-blue polka dots inside OSM forest polygons; on snow-free slopes (`tyrol-nordkette-close`) it reads as a regular dimpled grid.
5. **Dover Cliffs hyperbolic dark waterline arches (`terrain_common.gdshaderinc:49,758-773,1682`):**
   - Coarse `1,953 m/px` ETOPO1 `landcover.png` marks Dover's coastline as water (`R=255`). `mask_tex` (`125 m` `polder-mask.json`) is declared `filter_linear` (contradicting its line 48 comment) and thresholded with `step(0.5, mask.r)`, whose bilinear `0.5` isocontour is a curved hyperbola dipping inland across the vertical chalk cliff — turning the lower `30 m` of cliff into glossy blue-grey water and zeroing `chalk_w` via `water_suppress`.
6. **Flat-mode `50 m > 30 m` DEM priority inversion, aggressive near-LOD coarsening & diagonal ridge beveling (`TheatreCatalog.cs`, `MountainPatchManager.cs`, `TerrainLodMath.cs`, `TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.cs`):**
   - In flat `europe-1944`, legacy `50 m` `MountainPatchManager` wraps `30 m` `TiledDetailTerrain` and overrides it across the Alps, High Tatras, Dolomites, and Pyrenees, shaving `39–75 m` off sharp peaks and cutting `>= 45°` cliff area by `20–38%` even though `30 m` GLO-30 tiles are already installed on disk.
   - Aggressive near-chunk LOD switching (`25 m` starts morphing at `1.0 km` and switches to `50 m` at `2.5 km`; `100 m` at `5.0 km`) plus fixed quad diagonals bevel diagonal NE–SW / NW–SE arêtes, while `FarTerrainLod` (`400–6,400 m` rings) flattens vertex normals past `10 km` so distant cliffs lose steepness cues and snow-shedding contrast.
7. **Missing mountain self-shadowing beyond `2.5 km` (`TerrainWorld.Chunks.cs:523-525`):**
   - Only `LOD 0` (`< 2.5 km`) casts directional shadows (`CastShadow = On`); `LOD 1–3` and `FarTerrainLod` never cast shadows onto adjacent valleys, cirques, or opposing ridges under raking light, flattening macro mountain relief.
8. **Trees on sheer alpine cliffs & absence of 3D jagged crags/boulders (`ForestStreamer*.cs`, `GroundClutterRing.cs`, `ground_clutter_rock.gdshader`):**
   - `ForestStreamer` has no slope culling and no range/latitude treeline or krummholz dwarf-pine belt, placing full-height `20–33 m` trees onto `60°` cliff walls and treeless Scottish moorland summits.
   - Even at `25 m` mesh spacing, a single-valued heightfield cannot depict vertical overhanging dihedral ribs, sawtooth arête teeth, or angular cliff-base talus boulders, while `ground_clutter_rock.gdshader` currently sits unused for alpine formations.

## Decision

Adopt a coordinated **four-pillar, zero-terrain-rebuild photoreal mountain architecture** across both flat `europe-1944` and round-Earth `--globe`, implemented in three cleanly partitioned specs (`0165`, `0166`, `0167`) sharing explicit vertex and shadow-map contracts. All improvements operate on existing installed DEM/ortho data (zero mandatory world-pack rebuilds), keep flat lowlands (`London`, `Normandy`) at `~0.00 ms` added cost, and obey all ADR-0007, ADR-0015, ADR-0040, and ADR-0067 invariants.

### Pillar 1 & 2 — Regional Mountain Lithology, Multi-Archetype Procedural Rock Atlas, Physical Snowline & Baseline Shader Fixes ([Spec 0165](../specs/0165-mountain-lithology-and-procedural-rock-atlas.md))

1. **Engine-free regional lithology catalog (`MountainLithologyCatalog.cs` + `game/assets/terrain/rock/mountain_lithology.json` + `TerrainWorld.Mountains.cs`):**
   - Mirror `CoastalCliffCatalog` in `src/IronSkies.FlightModel/World/` (`double` + `DeterministicMath`, `0 B` steady-state) covering all 10 reference-verified European and High Atlas ranges (`high-tatras`, `western-alps-granite`, `northern-calcareous-alps`, `dolomites`, `pyrenees`, `carpathians-fagaras`, `norwegian-fjords-scandes`, `scottish-highlands`, `dinaric-balkan-karst`, `high-atlas`) plus an Alpine/European default fallback.
   - Each zone specifies geographic footprint, primary/crevice/scree linear albedos, 4 rock-archetype weights (crystalline granite/granodiorite, stratified limestone/dolomite, dark gneiss/gabbro/volcanic, arid rilled sedimentary/schist), strata strength (`0.0` on granite/gneiss; `0.65–0.90` on Dolomites/Nordkette/Pyrenees/Karst), strata dip, vertical water-streak intensity, snow-shed slope angle, and regional treeline elevation. Up to 8 active nearby zones upload to shared terrain/far materials for both flat and `--globe`.
2. **Seasonal/climatic snowline & tree snow fix (`WorldSurfaceWeatherModel.cs`, `GroundWeather.cs`, `ground_weather.gdshaderinc`, `tree.gdshader`, `tree_impostor.gdshader`):**
   - Decouple permanent climatic snowline (`old_snow`) from instantaneous precipitation freezing level (`coldM`), parameterizing permanent snowpack by day-of-year and latitude (e.g., June Alps/Tatras/Pyrenees `~2,850–3,150 m`, Norway `~1,550–1,800 m`, Winter `~600–1,100 m`; fresh falling snow continues using freezing level).
   - Harmonize alpine snow with rock shading: shed cleanly off `> 42–50°` faces out to `40+ km`, retain snow in concave couloirs (`-curv` / `ridge_convexity < 0`) and ledges (`det.g`) with north-vs-south aspect offset (`±250 m`), preserve Sentinel-2 glaciers (`snow_photo`), and band-limit snow-edge noise by `rock_fp`.
   - Gate tree canopy snow strictly on active/recent falling snow (`ground_weather_map.b`) or winter — never frosting June spruce canopies via `old_snow()`.
3. **ADR-0015 multi-archetype Voronoi/fracture rock & scree atlas (`tools/textures/gen_terrain_rock_textures.py` + `game/assets/terrain/rock/*.png`):**
   - Generate 100% project-original procedural linear `1024²` BC7 detail (`R` albedo, `G` height, `B` cavity AO, `A` roughness) + `1024²` BC5 normal (`compress/normal_map=1`, `compress/high_quality=true`) texture sets across the 4 geological archetypes + `512²` directional scree/talus maps, eliminating periodic `freq_x=11` vertical picket-fence fissures in favour of organic Voronoi dihedral joints, vertical water-runoff streaks, and lithology-appropriate bedding.
4. **Extracted `terrain_rock.gdshaderinc` + zero-waffle 4-scale triplanar + close POM + baseline defect fixes:**
   - Extract rock/scree/lithology/coastal-cliff shading out of `terrain_common.gdshaderinc` into `game/assets/shaders/terrain_rock.gdshaderinc`.
   - Use 4-scale triplanar mapping (`12 m` close `< 1.8 km`, `48 m` near rotated `37°` + low-freq domain warp, `220 m` macro, `880 m` mega) with smooth `tri_w` blending (removing `step(0.08)` seams), lithology-driven strata (off on granite/gneiss), lithology-driven rock masking (eliminating ortho greenness/saturation dropouts), prominent concave cliff-base scree aprons (`24–38°`), wet glistening bare rock in rain (`ROUGHNESS 0.25–0.42`), and close-range (`< 1,400 m`, off on `Low`) 3-step steep-cliff POM + 1-tap sun-offset height self-shadow folded into `direct_sun.x`/`ALBEDO` so the `Ultra` pre-pass drops it.
   - Fix the 3 additional baseline shader defects: (a) replace single-octave Cartesian `15 m` `crown_noise` with two non-harmonic rotated octaves (`17 m @ 0°` + `29 m @ 37°`, softer gain) and damp canopy pits under snow; (b) fade planar-XZ `ground_detail` cleanly to `0` across `sin_slope = 0.45..0.70`; (c) gate coarse ETOPO1 `landcover.r` sea water by elevation and flatness (`sea_elev_gate = (1.0 - smoothstep(1.0, 3.5, elev_m)) * smoothstep(0.84, 0.96, world_normal.y)`) so Dover Cliffs never receive hyperbolic waterline cutouts.

### Pillar 3 — DEM Priority Fix, Watertight Near LODs, Ridge Diagonal Flipping, Preserved Slope/AO Vertices & Mountain Self-Shadowing ([Spec 0166](../specs/0166-mountain-dem-sharpness-lod-normals-and-shadows.md))

1. **Fix flat-mode `30 m > 50 m` DEM priority (`TheatreCatalog.cs`, `MountainPatchManager.cs`):**
   - Let resident `30 m` GLO-30 `TiledDetailTerrain` tiles take priority over legacy `50 m` `MountainPatchManager` patches (retaining `50 m` patches cleanly as fallback where `30 m` tiles are absent or still loading), immediately restoring `+39..75 m` peak sharpness and `+20–38%` sheer cliff area across the Alps, Tatras, Dolomites, and Pyrenees with zero disk rebuilds.
2. **Extended watertight near-chunk LOD radii & elevation-crest diagonal flipping (`TerrainLodMath.cs`, `TerrainWorld.Chunks.cs`, `TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.Mountains.cs`):**
   - Extend near-chunk LOD switch radii from `{2.5, 5.0, 8.0, 12.0}` to `{4.0, 6.5, 8.5, 12.0} km` with disjoint Chebyshev morph bands (`LOD 0`: `2,200..3,450 m`; `LOD 1`: `4,550..5,950 m`; `LOD 2`: `7,050..7,950 m`; `LOD 3`: `9,050..9,750 m`, strictly inside `FarInnerCutoutMeters - 1000 = 9,800 m`).
   - Align quad triangulation diagonals along steep mountain ridge/valley crests (`maxH - minH > 12 m`) on both near and far mountain meshes to eliminate beveled diagonal arêtes at zero extra triangles.
3. **Sub-cell slope, convexity & cirque sky-AO preservation (`COLOR` contract) + mountain self-shadowing (`TerrainHorizonShadowModel.cs`, `FarTerrainLod.Mountains.cs`):**
   - Bake preserved steepness, ridge convexity, and horizon sky-AO into vertex `COLOR` on `HasRockPotential` near `LOD 1–3` chunks and `FarTerrainLod` mountain rings (see Shared Contracts below).
   - Enable `CastShadow = On` on `HasRockPotential` `LOD 1` (`High`/`Ultra`) and `LOD 2` (`Ultra`) chunks while keeping flat lowlands `CastShadow = Off`.
   - Compute a lightweight async coarse-DEM far ridge-horizon shadow map (`mountain_shadow_tex`, `128×128` or `256×256` R8 over `±64 km`) on a background thread whenever sun direction moves `> 1.0°` or camera shifts `> 2.0 km`, feeding genuine multi-kilometre ridge-onto-valley cast shadows into `direct_sun.x` across `10–64 km`.

### Pillar 4 — Alpine Treeline, Krummholz Transition & 3D Faceted Crag/Boulder Outcrops ([Spec 0167](../specs/0167-alpine-treeline-krummholz-and-3d-crag-outcrops.md))

1. **Engine-free `AlpineTreelineModel` + `ForestStreamer.Alpine.cs`:**
   - Enforce hard slope culling (`sin_slope <= 0.53` full, `0.53..0.67` rapid density + height taper, `> 0.67` / `~42°` zero trees) and range/latitude-calibrated timberline + *krummholz* dwarf-pine belts (*kosodrevina* `1,550–1,800 m` in High Tatras, *Latschen* `1,800–2,050 m` in Nordkette, `400 m` treeless ceiling in Scottish Highlands, `350–850 m` Norway coast-to-inland, valley-only High Atlas) across all `ForestStreamer` near/mid/far rings with zero net line growth in `ForestStreamer.cs`.
2. **Zero-alloc `AlpineOutcropStreamer.cs` & upgraded `ground_clutter_rock.gdshader`:**
   - Procedurally build 5 ADR-0015 sharp-bevel faceted 3D rock meshes (`~60–140` tris each: `CliffButtress`, `RidgeTooth`, `StratifiedLedge`, `TalusBoulder`, `MoorCrag`) embedded into steep bare cliffs, high-convexity ridges, and cliff-base scree aprons to physically break smooth `25 m` heightfield silhouettes into jagged crags and boulder fields out to `1.9–3.5 km`.
   - Follow `GroundClutterRing`'s cached-cell + `IThreadPoolWorkItem` + cached-RID `RenderingServer.MultimeshSetBuffer` architecture, Early-Z opaque `cull_back` (`WorldDrawOrder.Terrain - 2`) with vertex shrink-fade (zero `discard`/`ALPHA_SCISSOR`), `0.00 ms` fast skip on flat lowlands, both flat and `--globe` tangent frames, strict exclusion from airfields, roads, railways, landmarks, and water, and regional lithology tinting (`INSTANCE_CUSTOM`) matching Spec 0165.

## Shared Cross-Lane Shader Contracts

Specs [0165](../specs/0165-mountain-lithology-and-procedural-rock-atlas.md) and [0166](../specs/0166-mountain-dem-sharpness-lod-normals-and-shadows.md) lock two additive GPU interfaces so either lane works standalone and combines seamlessly when merged:

### 1. Vertex `COLOR` Contract (`v_mountain_vtx`)

- **Producer (`Spec 0166` — `TerrainWorld.MeshBuilder.cs`, `FarTerrainLod.Mountains.cs`):** Populates `Mesh.ArrayType.Color` on `HasRockPotential` near `LOD 1–3` chunks and `FarTerrainLod` mountain rings:
  - `COLOR.r` = `preserved_sin_slope` in `[0.0, 1.0]` (true steepness from tight `<= 60 m` sub-grid DEM probes, preserving steep cliff rock masks and snow shedding at `10–60 km`).
  - `COLOR.g` = `ridge_convexity_01` = `0.5 + 0.5 * clamp(laplacian_norm, -1.0, 1.0)` (`> 0.5` sharp convex ridge/arête crest, `< 0.5` concave couloir/chute).
  - `COLOR.b` = `sky_ao` in `[0.0, 1.0]` (4–8 direction coarse horizon cavity occlusion: `1.0` exposed crest, `0.35–0.75` deep shaded cirque/gully).
  - `COLOR.a` = `0.0` (validity sentinel).
- **Consumer (`Spec 0165` — `terrain_common.gdshaderinc`, `terrain_rock.gdshaderinc`):** Passes `varying vec4 v_mountain_vtx;` from `COLOR` in `vertex()`.
  - When `v_mountain_vtx.a < 0.5`:
    - `effective_sin_slope = max(sin_slope, v_mountain_vtx.r)`
    - `ridge_convexity = v_mountain_vtx.g * 2.0 - 1.0`
    - `mountain_sky_ao = v_mountain_vtx.b`
  - When `v_mountain_vtx.a >= 0.5` (unset Godot default white `vec4(1.0)` on lowland or legacy meshes), falls back cleanly to mesh normal `sin_slope`, `dFdx` curvature, and `mountain_sky_ao = 1.0`.

### 2. Async Far Ridge-Horizon Shadow Map Contract (`mountain_shadow_tex`)

- **Shader uniforms (declared by `Spec 0165` in `terrain_common.gdshaderinc`, uploaded by `Spec 0166` in `FarTerrainLod.Mountains.cs` onto shared terrain/far rock materials):**
  ```glsl
  uniform sampler2D mountain_shadow_tex : filter_linear, repeat_disable;
  uniform vec4 mountain_shadow_rect = vec4(0.0, 0.0, 1.0, 1.0);
  uniform float mountain_shadow_enabled = 0.0;
  ```
- **Coordinate convention:** `mountain_shadow_rect` uses the exact `source_pos` / `map_rect` `(originX, originZ, widthM, heightM)` convention for both flat `europe-1944` and `--globe` (`uv = (source_pos - mountain_shadow_rect.xy) / mountain_shadow_rect.zw`), feathering smoothly to `1.0` near `[0, 1]` edges so terrain outside the `±64 km` shadow window has zero seam.
- **Lighting application:** When `mountain_shadow_enabled > 0.5`, `terrain_common.gdshaderinc` multiplies `direct_sun.x` (direct sunlight only, preserving cool sky ambient fill via `direct_sun.gdshaderinc`) by the sampled shadow factor (`1.0` sunlit, `0.0` cast ridge shadow).

## Alternatives Considered

| Option | Why Rejected |
| --- | --- |
| Rebuilding continental world `.pck` packs with `5–10 m` national LiDAR DEMs | Multi-gigabyte package growth (`> 10 GiB`, violating [ADR-0013](0013-content-distribution.md)), heterogeneous national licences across 30+ European countries (risking [ADR-0005](0005-licensing-and-costs.md) / [ADR-0015](0015-open-code-protected-assets.md)), and months of offline pipeline work before solving the root shader, snowline, lithology, priority, and silhouette issues that already hold back installed `30 m` GLO-30 data. |
| GPU hardware tessellation + displacement mapping on terrain chunks | Not natively supported cleanly across Forward+ mobile/desktop Vulkan shaders without complex crack-fixing against `TerrainWorld` CDLOD geomorphing and `FarTerrainLod` clipmap rings, and risks visual-vs-physics height divergence (`CarvedTerrain.HeightAt`) for low-altitude flight and landing. Close-range POM + 3D embedded `AlpineOutcropStreamer` crags achieve crisp jagged silhouettes while leaving collision heights 100% deterministic. |
| Extending directional shadow cascades to `35–60 km` | Collapses shadow texel density across cascades 2–4 (re-introducing severe blocky shadow acne on steep cliffs) and blows the `High`/`Ultra` shadow-pass GPU budget. Restricting dynamic `CastShadow` to rocky `LOD 1`/`LOD 2` (`<= 9 km`) paired with a lightweight async `R8` coarse-DEM horizon shadow map (`±64 km`) delivers clean far mountain shadows at `< 0.1 ms` GPU cost. |
| Keeping a single universal rock texture and tinting it solely from Sentinel-2 orthophotos | Orthophotos stretch vertically `3–5×` on `60–80°` cliffs, bake in snapshot shadows/snow/cloud haze, and vary wildly across satellite passes (`120 m` in flat Norway vs `30 m` in Alps). Data-driven regional lithology modulated by low-frequency ortho macro variation delivers true geological fidelity across all 10 ranges at every distance. |

## Budgets & Invariants

### GPU, Memory & Packaging Budgets (`3608×2030` 4K, Radeon RX 9060 XT / 9070 XT)

| Scope | `High` Ceiling | `Ultra` Ceiling | Notes |
| --- | --- | --- | --- |
| Whole frame (clear / standard daylight, [ADR-0040](0040-photoreal-rendering-architecture.md)) | `<= 8.5 ms` median | `<= 16.0 ms` median | London flat lowlands delta must remain `<= +0.05 ms` (`rock_chunk_enable == 0`, outcrops & mountain shadows idle). |
| Spec 0165 — Rock/lithology shader & close POM | `<= +0.35 ms` mountain | `<= +0.55 ms` mountain | Gate close normal/roughness taps `< 2.0 km` to protect `Ultra` double-paid pre-pass; POM self-shadow omitted from pre-pass. |
| Spec 0166 — Extended LODs, `COLOR` & mountain shadows | `<= +0.30 ms` mountain | `<= +0.50 ms` mountain | `mountain_shadow_tex` raymarching runs strictly on a background worker (`0 ms` main thread); `CastShadow = Off` on lowlands. |
| Spec 0167 — 3D alpine outcrops (`AlpineOutcropStreamer`) | `<= +0.35 ms` mountain | `<= +0.55 ms` mountain | `0.00 ms` on lowlands; `MaxButtresses = 2,800`, `MaxCrags/Ledges = 2,200`, `MaxBoulders = 4,000`; opaque Early-Z, zero `discard`. |
| New rock atlas VRAM & package size | `<= 16 MiB` VRAM | `<= 16 MiB` VRAM | 4 BC7/BC5 rock archetypes + scree (`<= 12 MiB` packaged); zero mandatory terrain `.pck` rebuilds. |

### Simulation, Safety, Hygiene & Licensing Invariants

- **Determinism & zero allocation ([ADR-0007](0007-csharp-runtime.md)):** `MountainLithologyCatalog`, `WorldSurfaceWeatherModel`, `TerrainLodMath`, `TerrainHorizonShadowModel`, `AlpineTreelineModel`, and `AlpineOutcropModel` live in `src/IronSkies.FlightModel`, use `double` + `DeterministicMath` only, and pass `AllocationProbe.MinAllocatedBytes == 0` (`./tools/run_gates.sh --only alloc <= 300 B/f`, `0` GCs).
- **Collision & takeoff safety:** Visual POM, `COLOR` shading attributes, and `AlpineOutcropStreamer` outcrops never alter `CarvedTerrain` / `HeightAt` physics heights; 3D outcrops strictly exclude airfields (`AirfieldSpatialIndex`), roads/railways (`RoadsideExclusionSnapshot`), `LandmarkPrecincts`, and water/rivers; `tools/check_takeoffs.py` stays 100% green after the `30 m > 50 m` DEM priority fix.
- **File-size ratchet (`tools/check_file_sizes.py`):** All new C#/Python files stay `<= 1,200` lines; existing capped files (`FarTerrainLod.cs <= 2099`, `TiledDetailTerrain.cs <= 1730`, `ForestStreamer.cs <= 2381`, `GroundClutterRing.cs <= 1200`) incur zero net line growth via clean partial classes (`TerrainWorld.Mountains.cs`, `FarTerrainLod.Mountains.cs`, `ForestStreamer.Alpine.cs`, `AlpineOutcropStreamer.cs`).
- **Licensing ([ADR-0015](0015-open-code-protected-assets.md)):** C# code, JSON catalogs, and Python generators are MIT (`LICENSE`); project-original rock textures, procedural 3D crag meshes, and `.gdshader`/`.gdshaderinc` shaders are all rights reserved (`LICENSE-ASSETS.md`, carrying `Protected project-original` headers, never pixel-copied from reference photos, never labeled CC BY).

## Verification

1. **Mandatory clean import & automated gates:** Run `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` before every GPU capture (reverting stray `game/default_bus_layout.tres` / `game/assets/terrain/*.import`), execute full `tools/run_gates.sh`, `tools/check_takeoffs.py`, and `tools/check_terrain_lod.py` (verifying zero T-junctions/seams across `{4.0, 6.5, 8.5, 12.0} km` LODs).
2. **Multi-range before/after visual verification:** Re-capture all 10 multi-range mountain views (High Tatras close & wide, Matterhorn/Zermatt, Dolomites Sella, Tyrol Nordkette, Trollveggen flat & `--globe`, Pyrenees Gavarnie, Scotland Glencoe, Norway Lysefjord) plus `dover-cliffs` and `tyrol-valley`, inspecting downscaled (`<= 1200 px`) side-by-side comparisons against the baseline captures and reference photography traits.
3. **Performance verification:** Measure 1080p and 4K `High` / `Ultra` frame times over both `high-tatras` (worst-case steep alpine workload) and `london` (confirming `<= +0.05 ms` lowland non-regression) plus `0` GC pauses.
