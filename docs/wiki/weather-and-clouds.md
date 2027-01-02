---
updated: 2026-12-29
covers:
  - "src/IronSkies.FlightModel/Atmosphere/**"
  - "game/scripts/World/VolumetricCloud*.cs"
  - "game/scripts/World/Cloud*.cs"
  - "game/scripts/World/Weather*.cs"
  - "game/scripts/World/AircraftWeather.cs"
  - "src/IronSkies.FlightModel/Dynamics/Icing*.cs"
  - "game/assets/weather/**"
  - "game/assets/shaders/*cloud*"
  - "game/assets/shaders/*sky*"
related_adrs:
  - "0004"
  - "0005"
  - "0014"
  - "0040"
  - "0041"
  - "0067"
related_specs:
  - "0024"
  - "0028"
  - "0058"
  - "0082"
  - "0083"
  - "0084"
  - "0085"
  - "0086"
  - "0087"
  - "0117"
  - "0155"
---

# Weather, Monthly Continental Maps & Volumetric Clouds

Schema, runtime architecture, and visual invariants for drop-in European weather presets and 3D volumetric clouds.

## Non-Negotiable Invariants

- **Global ephemeris, Aurora Australis, biomes & Date-Line weather wrap ([ADR-0076](../adr/0076-single-universal-round-earth-globe.md), [Spec 0193](../specs/0193-global-ephemeris-biomes-weather-and-multiplayer.md)):** `WeatherVisualController.cs` updates observer `(lat, lon)` solar ephemeris throttled (`>= 0.05°` or `>= 0.5 s`) and passes `Math.Abs(observerLatDeg)` to `AuroraSkyModel` (keeping `AuroraSkyModel.cs`'s pre-existing negative-latitude contract noted in `AuroraSkyTests.cs:17`). `GlobalBiomeModel.cs` handles hemisphere-inverted seasons, latitude-driven `tropical_sea`, and longitude-gated arid/Mediterranean/*bocage* weights; `CloudFields` accepts `GlobeTangentAnchor` directly in `UniversalTangent` mode (`0` UTM calls); `SynopticFieldModel` and `RegionalWeatherMap` wrap longitude differences shortest-arc across `±180°`. Deferred: global ~60-station ERA5 weather fetch (awaiting owner approval) and pre-existing `build_weather_climate.py --check` 16-vs-19 station delta.
- **Weather presets & monthly coverage:** External drop-in presets under `game/assets/weather/presets/` (standard + `monthly/`) load dynamically without rebuild; absent optional keys keep the baseline output bit-identical.
- **Authoritative multiplayer weather sync:** In online sorties, the server sends preset, seed and its weather time with `WeatherNetProtocol` (type 25, version 9, at most 24 KiB; decodes legacy v1–v8 replays/sessions), and clients use it rather than their local launcher preset. Raise `WeatherNetProtocol.Version` when the layout changes **or** when the same message gives another sky or wind; the client refuses other versions. Online code uses `WeatherTimeSec`, never its own tick count.
- **Cloud light is calculated, never tinted (spec 0084):** extinction from the catalogue, light of sun, sky and ground from `AtmosphereFrame`, scattering fitted to `tools/cloud_light_reference`. No storm colour, powder or exposure constant in `volumetric_clouds_*.glsl*`; a wrong picture is a wrong depth or a wrong shape.
- **A storm tower is not a cylinder (spec 0086):** outline, turrets and taper come from `InsideTower` in `CloudFieldModel.Storms.cs`; the shader reads the same `TowerRim` / `TowerReach` / `TowerUnitM` (`vc_tower_inset`), and a test compares them. `InsideTower` must stay a **true distance** from the rim: where it rises faster, slope and heads shrink and a plain wall is left. In `CloudMapCache` a tower also keeps the texels up to `RimReach` outside of its rim; otherwise small clouds beside it cut its heads off along the texel edges. A dome made for small cumulus leans in by only 200 m and looks like a wall on an 8 km storm. Where the cloud map changes from one layer to another, heights must go on smoothly (the anvil continues over the tower), or the interpolation hangs a curtain there.
- **Cloud shadows, spatial skylight & reflection dome live in one double-buffered atlas ([Spec 0084](../specs/0084-cloud-light-and-shadows.md), [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) / [Spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md), PR #208):** two shadow maps (`VolumetricCloudModel.ShadowWindow`: `24.6 km`, `164 km`) plus a `128²` spatial skylight map (Tile 0, replacing flat 18 % bounce in `cloud_shadow_map.gdshaderinc`) and a `128²` seamless octahedral full-sphere cloud reflection dome (Tile 1) are packed into the bottom 128 rows of the existing double-buffered ping-pong `cloud_sun_map_a/b` atlas (`volumetric_clouds_shadow.glsl`, `VolumetricCloudsCompositorEffect.Shadows.cs`, `CloudSunlight.cs`) — zero new global uniforms, zero `project.godot` edits, and zero global-uniform texture-swap material rebuilds. `sky_physical.gdshader` (`AT_CUBEMAP_PASS`) samples Tile 1 for aircraft/canopy reflections, driven by strictly throttled/dirty-checked `ProbeRevision` in `SkyAtmosphereApplier.cs` (`0` rebakes in clear sky, `>= 2.5 s` or `>= 350 m` in clouds, `0 B/frame`). World shaders read cloud shadows/skylight only through `cloud_shadow_map.gdshaderinc` / `direct_sun.gdshaderinc`; clouds block only the direct sun.
- **Underside billow relief, local self-shadowing & dual-lobe silver lining ([Spec 0155](../specs/0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md), PR #208):** `volumetric_clouds_density.glslinc` adds 3-octave Nyquist-bandlimited Worley `vc_sheet_lump` + 3D-weighted `under_relief`/`sheet_pocket` (`Sc`/`St`/`Ns`), undulating heap bases + cauliflower outer-shell erosion (`Cu`/`TCu`/`Cb`), and `Ac` underside pockets strictly enclosed by coarse `search` margins and `rim_guard` (preserving `CloudFieldModel` hashes and `0.0002 / 255` repeat stability); `volumetric_clouds_raymarch.glsl` runs deterministic non-jittered billow-detail light steps 0–2 + macro `matter_at` step 3 + upward `p_up` / `cavity_ao` and calibrated forward-scatter `sunbeams()`; `volumetric_clouds_light.glslinc` adds bounded `g = 0.91` forward Mie silver-lining glare (`exp(-depth * 1.12)`). Verified on `c388a635d`: `stratocumulus-broken` sky `grad 2.66–2.79×`, 4K storm delta `+0.70 ms` High / `+1.04 ms` Ultra (`<= 3.0 / 4.0 ms` ceiling).
- **Transparent ground shader cloud occlusion (spec 0058):** Every transparent ground-plane shader drawn after `PreTransparent` (`water_plane.gdshader`, `river.gdshader` with `fog_disabled`, `flood_water.gdshader`, `aircraft_ground_shadow.gdshader`, `detonation_crater.gdshader`) must `#include "volumetric_cloud_overlay.gdshaderinc"` and premultiply `C_src * vc_t + vc.rgb` (scaling `SPECULAR *= vc_t` for `specular_schlick_ggx`) so rivers, craters, and shadows never bleed darkly onto white clouds.
- **Spiraling rotating synoptic fields with zero wire changes (spec 0058):** `SynopticFieldModel.BakeFromRegions` deterministically bakes up to 2 rotating NH Lows (CCW + 18° inflow, comma-cloud spiral, warm shield, occluded head, dry slot) and 2 Highs (CW + 14° outflow, subsidence clearing) from `WeatherRegion[]` whenever `regions.Length >= 5` — keeping `NetProtocol.cs` untouched while guaranteeing bit-identical server/client parity.

## Owner Feedback & Lessons Learned

- **Regional continental weather vs tiny maps (specs 0024, 0117):** Simplified theatre-wide presets come first on small theatres (e.g. `normandy-1944`); every theatre also offers the rich continental weather systems modeled after Windy (fronts, thunderstorms, wind gradients, rain/snowstorm cells, visibility) including **96 monthly ERA5-grounded presets** (`01`–`12`, 8 synoptic regimes per month — 36 legacy v2 + 60 expanded v3 presets covering all 18 cloud types).
- **Semi-dynamic predefined presets (spec 0117):** `preset:<id>:seed=N[:constant]` (`PresetWeatherCode`, `PresetWeatherGenerator`, `RegionalWeatherDynamics`) generates deterministic seeded synoptic variations and continuous flight-time evolution (advection, intensity breathing, wind veer, solar diurnal heating & fog burn-off for regional presets; 5-key 12h `WeatherTimeline` for uniform presets) anchored to any predefined or drop-in preset. Plain `<id>` presets keep `Dynamics.IsActive == false` and stay bit-identical. Launcher Single Player & Host & Play expose `Semi-dynamic`, `Other weather`, `Weather changes`, and `Forecast: Now / +2h / +4h` (`WeatherMapPreview.TimeControls.cs`).
- **Forecast-grade continental weather maps (spec 0058):** `WeatherMapPreview` renders a `104×72` grid over Public Domain Natural Earth 110 m land polygons (`EuropeanCoastlinesData`, 8 polygons / 454 vertices, skipping clip-frame boundary segments), continuous MSLP 4 hPa isobars with pill labels, WMO cold/warm/occluded front curves matching `SynopticFieldModel` spiral math, RK2 wind streamlines, WMO wind barbs, and Meteosat/MODIS-style satellite cloud shading.
- **Real 3D translucent clouds instead of flat grey fog (spec 0028, 0058):** Owner rejected uniform grey haze and shimmering/poorly-occluded clouds. Clouds must be true semi-transparent 3D objects with distinct genus shapes (St/Ns, Sc, Cu, welded Cb + downwind-sheared anvil, As/Ac, flow-aligned Ci/Cc/Cs), move with wind, cast shadows on terrain below, fully occlude ground/rivers, and yield unobstructed blue-sky views once climbing above tops.
- **Visibility & aerial perspective:** Weather presets drive atmospheric fog (`sigma = 3.912 / V`) and the polar `FarTerrainLod` outer band (30 km in storms up to 200 km in clear high-altitude air).
- **Anti-shimmering, sharpness & morphology (`volumetric_clouds_*.glsl`, `VolumetricCloudModel.cs`):** keep internal cloud buffers sharp on 4K displays (`MaxLowResExtent` 800/1280/1600/2048, scale 0.35/0.50/0.55/0.65 -> `0.99 ms` High / `1.50 ms` Ultra on 4K London storm) with clamped 5-tap Catmull-Rom open-sky compositing. Band-limit every Worley octave against its wavelength (`footprint_m` for 3D heaps; projected `footprint_m / max(abs(rd.y), 0.06)` for flat `Sc`/`Ac`/`Ci`/`Cc` sheets, fading toward the feature mean so grazing horizon layers never alias or collapse to flat discs). Smoothly fade density to 0 before `-VC_RIM_REACH` so detail knobs never clip on `CloudMap` texel walls. Keep foreground depth (`raw_depth > 0.002`, cockpit struts/wings) exact—use 2×2 conservative min depth only past foreground, store `clip_raw_depth` 1:1 in `out_raw_meta.g`, and discard unmatched background sky taps on foreground pixels in `composite.glsl` so clouds never bleed white dots onto canopy frames. In `reproject.glsl`, clamp all raw checkerboard taps to the active `[bayer, max_valid]` grid, center the 4-tap bilinear fallback and 3×3 YCoCg variance stencil on `px`, keep non-updated pixels on crisp reprojected history (no stride-2 Gaussian blur injection), and never clamp negative shadowed-haze radiance. Keep fine noise out of jittered light-march steps (step 0 uses deterministic medium detail only).
- **Contour lines, terraces or white specks on clouds:** the coarse search must find everything the knobs can reach (`detail_weight < 0` in `vc_sample_matter`); raise its margins with the knobs. Not a light or noise-resolution fault.
- **Noise hashes on the GPU are integer hashes.** `fract(sin(x) * 43758)` loses digits and draws rows. Dots or stripes in storms: use real blue noise for the first step, weight distances by transmittance, and let no ray stop in the coarse search.

- **More cloud types and living weather (owner, 2026-12-23):** current presets feel few and cloudy weather looks poor; weather must create varied light, shadows and skies, not only raindrops in cloud. Direction: [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) (accepted), specs 0082–0087. Do not add presets or tune cloud colours in the old format as an answer to this feedback.
- **AI never sees through cloud (owner, 2026-12-23):** every AI observer asks `WeatherCloudLineOfSight` (fighters, gunners, light flak, optical directors, searchlights). Never answer sight from the drawn cloud texture: it depends on the graphics setting. Radar is not affected.
- **One cloud for picture, AI and server:** `CloudFieldModel` decides where clouds are. The picture gets it through `CloudMapCache` (near map 128 km / 10 s, far map 512 km / 30 s, filled on a worker, uploaded in strips). Noise in the shader may only shape the surface around the rim; a second mask in the shader would hide or show aircraft at the wrong place. A change of the model changes the hashes in `CloudFieldModelTests` and needs a higher `WeatherNetProtocol.Version`.
- **Cloud maps hold the signed distance from the rim,** not "cloud or not": the latter gives cones with straight sides between places 250 m apart.
- **Flat grey patches or gaps below clouds are a ray march fault, not a light fault.** Never step back over ground already searched (`t_done`), and use `vc_smooth_density` for light samples far apart. Paint `density` and the light terms as colours to find the cause.
- **Do not move one cloud pattern with local wind for long:** wind differs between places and tears it apart. Fade between short-lived generations (spec 0082, step 4).

- **Files directly in `game/assets/weather/` are read as presets.** Other weather data goes into a subfolder such as `catalog/`, which must also be listed in `tools/gen_export_presets.py`.
- **Loaded presets are already in network numbers.** The loader and `ApplyOverrides` return `WeatherNetProtocol.Canonical` presets, so server and client calculate with the same bits. A preset built in code must go through it too before it is used online. Keep the numbers of `CloudType` fixed.
- **Generated weather is a text (spec 0085):** `situation:<id|typical>:seed=N[:month=M][:constant]` is input and preset name; same text, place and start time give the same weather. A change in the generator or in a shipped situation changes old codes, so it needs a higher `WeatherNetProtocol.Version`. The weather **changes** by default (owner): ask `preset.SampleAt(…, timeSec)`, never keep values of the start. The launcher starts with "typical", the command line with `calm`.
- **Spikes, stalks or fins at clouds:** two layers of one deck in neighbouring texels, whose heights the GPU mixes. `CloudMap.Separate` puts a gap there; it must reach as far as the noise (`RimReach` = `VC_RIM_REACH`). In a timeline a cloud family must keep its slot.
- **Weather moves and ices aircraft (spec 0087):** every aircraft gets wind, rough air, icing and runway grip through `WeatherPresetDiscovery.ApplyWeatherToSim` with an `AircraftWeather`, once per physics step. The server decides (`WeatherEffects`) and sends it; icing is on by default (owner), `--no-icing` or the settings switch it off. Unit tests, take-off goldens and `calm` have none of it. Numbers and sources: [`weather-flight-effects.md`](../research/weather-flight-effects.md).
- **Rain, snow and lightning have a place (spec 0086):** `CloudFieldModel.PrecipitationAt` and `LightningIn` rule picture, canopy, sound and thunder; `WeatherVisualController.AtObserver` puts them into the visual parameters. Never take them from the regional average again. The local query needs the same lean (`RainLean`) as the drawn shaft.
- **The ground remembers (spec 0086):** wetness, puddles and snow come only from `ground_weather()` in `ground_weather.gdshaderinc` (map of `GroundWeather.cs`, sums of `CloudFieldModel.GroundAt`); no uniforms per material. Runway grip reads the same sums.
- **Fog counts from the valley floor:** the height of a fog layer is added to `ValleyFloorMap.FloorAt` (`FogSlot`, `FogLift`). A model built without `CloudFields.Floors` puts fog at sea level, so AI and picture would differ.
- **A layer that stays while the weather changes must not thin out:** cross-fade states with `WeatherTimeline.FadeShare`, never with the bare share; two half layers have holes.
- **World materials must stay in the opaque pass.** `ALPHA_ANTIALIASING_EDGE`, `ALPHA` without scissor or a screen texture move them behind the clouds in drawing order: they then show no rain or fog in front of them, and with a `WorldDrawOrder` priority they cover smoke and glass.
- **Light variation inside cloud needs an eye in cloud** (`eye_in_cloud` in the ray march); from outside it looks like dirt.
- **Flashes are a health risk:** new flashing light must obey `GameSettings.ReduceFlashes`.
- **Clouds that vanish at one height:** the sea level under the camera is lower than at the render origin (`sea_y()` in the ray march). Compare camera and shell heights only with it.
- **Profile:** above `gradientHeightM` it rules wind and temperature; at the ground the surface wind does. `--wind` replaces the wind of the baseline profile and keeps its temperature; regions keep their own weather.
- **Catalogue values name their source.** Use `estimate` when there is none; never attach a source that does not contain the number.

## Key Entry Points

- Weather data, synoptic model & sampler: `src/IronSkies.FlightModel/Atmosphere/RegionalWeatherMap.cs`, `SynopticFieldModel.cs`, `RegionalWeatherDynamics.cs`, `PresetWeatherGenerator.cs`, `game/assets/weather/presets/`, `tools/weather_presets/`, `data/weather/` (`era5_synoptic_patterns.json`, `europe_coastlines_ne110m.json`)
- Cloud types: `game/assets/weather/catalog/cloud-types.json`, `CloudTypes.cs` (ids, mapping of old layers), `CloudTypeCatalog.cs`, `CloudLayerDetail.cs`, `WeatherProfile.cs`, `WeatherPresetLoader.Layers.cs`, [`cloud-type-properties.md`](../research/cloud-type-properties.md)
- Situations: `Atmosphere/WeatherSituation.cs`, `WeatherGenerator.cs`, `WeatherTimeline.cs`, `WeatherClimate.cs`, `WeatherOutlook.cs`; `game/scripts/World/WeatherSituations.cs`, `game/assets/weather/situations/`, `climate/stations.json` (`tools/build_weather_climate.py`)
- AI cloud sight: `src/IronSkies.FlightModel/Ai/WeatherCloudLineOfSight.cs`; shared cloud model: `Atmosphere/CloudFieldModel.cs` (`.Storms.cs`, `.Rain.cs`, `.Lightning.cs`, `.Ground.cs`), `ValleyFloorMap.cs` (`tools/build_valley_floors.py`), `LightningWatch.cs`, `CloudPattern.cs`
- Effects on aircraft: `Atmosphere/CloudFieldModel.LocalAir.cs`, `LocalAirSampler.cs`, `Dynamics/IcingModel.cs`, `AircraftSimulator.Weather.cs`, `Aircraft/RunwayCondition.cs`; `game/scripts/World/AircraftWeather.cs`, `Main.AircraftWeather.cs`, `Net/NetworkServer.Weather.cs`
- Volumetric clouds & shadows: `src/IronSkies.FlightModel/Atmosphere/VolumetricCloudModel.cs`, `game/scripts/World/CloudFields.cs`, `CloudMapCache.cs`, `CloudMapTextures.cs`, `VolumetricCloudsCompositorEffect.cs` (`.Uniforms.cs`, `.Shadows.cs`), `game/assets/shaders/volumetric_cloud_overlay.gdshaderinc`, `volumetric_clouds_*.glsl*`
- Weather forecast map UI: `src/IronSkies.FlightModel/Atmosphere/WeatherMapPreviewModel.cs`, `WeatherMapForecastGeometry.cs`, `EuropeanCoastlinesData.cs`, `game/scripts/UI/WeatherMapPreview.cs` (`.ForecastOverlays.cs`, `.TimeControls.cs`), [`docs/weather-presets.md`](../weather-presets.md)
- Reference pattern fetcher: `tools/fetch_weather_patterns.py` (`reference-photos/weather/` git-ignored)

## Verification

- A situation as a picture: `--weather situation:squall-line:seed=3:month=7 --weather-elapsed 3600`.
- Lightning: `--log-lightning` prints place and time; light, bolt and thunder follow. `--reduce-flashes` softens it. For fixed views use `--heading 0`, because the camera offsets turn with the start heading.
- Fixed camera: `--screenshot-offset-cam E,N,UP,FOV --screenshot-offset-target E,N,UP`; east and north from the aircraft, `UP` above the **sea**. Unknown flags are ignored without a word, so check the picture for the right height.
- One type in the whole sky: `--cloud-type <id>[:cover]` (`CloudTypeScene.cs`).
- `dotnet test --filter "FullyQualifiedName~Weather|FullyQualifiedName~Cloud|FullyQualifiedName~Synoptic"`
- `python3 tools/fetch_weather_patterns.py --self-test`
- `--globe` GPU captures (after clearing `game/.godot/imported/volumetric_clouds_*.{res,md5}` and running `godot --headless --path game --import`), `Launcher --open-singleplayer --launcher-shot`, `--globe-profile --globe-profile-stages --quit-after 8`, and `net_smoke_test.sh`.
