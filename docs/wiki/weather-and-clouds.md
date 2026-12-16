---
updated: 2026-12-16
covers:
  - "src/IronSkies.FlightModel/Atmosphere/**"
  - "game/scripts/World/VolumetricCloud*.cs"
  - "game/scripts/World/Cloud*.cs"
  - "game/scripts/World/Weather*.cs"
  - "game/assets/weather/**"
  - "game/assets/shaders/*cloud*"
  - "game/assets/shaders/*sky*"
related_adrs:
  - "0004"
  - "0005"
  - "0014"
related_specs:
  - "0024"
  - "0028"
---

# Weather, Monthly Continental Maps & Volumetric Clouds

Schema, runtime architecture, and visual invariants for drop-in European weather presets and 3D volumetric clouds.

## Non-Negotiable Invariants

- **External drop-in presets without rebuild:** Weather JSON files under `game/assets/weather/presets/` (standard + `monthly/`) load dynamically; content creators can add presets without recompiling. Absent optional keys (`visibilityKm`, `hazeTopM`, regions) keep the baseline output bit-identical.
- **Authoritative multiplayer weather sync:** In online sorties, the server broadcasts the selected preset / regional weather field via `NetProtocol.TypeWeather`, and clients respect it rather than their local launcher preset.
- **Synced volumetric clouds + ground shadows (spec 0028):** 3D clouds (`CompositorEffect` `PreTransparent` spherical shell) wind-advect deterministically and write into the shared `512x512` `CloudShadowMap` used across terrain, sea, rivers, airfields, structures, and forests.

## Owner Feedback & Lessons Learned

- **Regional continental weather vs tiny maps (spec 0024):** Simplified theatre-wide presets remain available for small theatres (e.g. `normandy-1944`), whereas `europe-1944` (`4000x4000 km`) selects rich, semi-fictional continental weather systems modeled after Windy (fronts, thunderstorms, wind gradients, rain/snowstorm cells, visibility) including **36 monthly ERA5-grounded presets** (`01`–`12`, 3 synoptic regimes per month).
- **Real 3D translucent clouds instead of flat grey fog (spec 0028 feedback):** Owner rejected uniform grey haze when flying through "cloudy" presets. Clouds must be true semi-transparent 3D objects with distinct bases and tops (`Windy` synoptic systems), move with wind, cast shadows on terrain below, and yield unobstructed blue-sky horizontal views once climbing above cloud tops.
- **Visibility & aerial perspective:** Weather presets drive atmospheric fog (`sigma = 3.912 / V`) and the polar `FarTerrainLod` outer band (30 km in storms up to 200 km in clear high-altitude air).
- **Light-cloud temporal stability & high-altitude stepping (`volumetric_clouds_*.glsl`):** On `CheckerboardSize = 2`, non-updated (`!is_updated`) pixels must skip the sparse `stride=2` `3×3` YCoCg/transmittance clamp during smooth camera motion (`uv_delta <= 0.012`) and use their own previous `cloud_dist` when the active checkerboard pixel hits clear sky so thin cumulus puffs do not blink on alternating frames. `volumetric_clouds_raymarch.glsl` bounds `dt_coarse` / `dt_fine` by vertical `rd.y` and shell `march_span` so steep high-altitude downward rays do not skip thin cumulus layers, and all three passes treat reverse-Z `raw_depth <= 1e-8` (with `2e-6` distant horizon tolerance) as sky so `Near = 0.05` cockpit views do not trigger a `50 km` sea/sky discontinuity.

## Key Entry Points

- Weather data & sampler: `src/IronSkies.FlightModel/Atmosphere/RegionalWeatherMap.cs`, `game/assets/weather/presets/`
- Volumetric clouds & shadows: `game/scripts/World/VolumetricCloudCompositor.cs`, `CloudShadowModel.cs`
- Weather map UI: `game/scripts/UI/WeatherMapPreview.cs`, [`docs/weather-presets.md`](../weather-presets.md)

## Verification

- `dotnet test --filter "FullyQualifiedName~Weather|FullyQualifiedName~Cloud"`
- `--globe` headless + GPU cloud/shadow checks and `net_smoke_test.sh` (verifies MP weather wire sync).
