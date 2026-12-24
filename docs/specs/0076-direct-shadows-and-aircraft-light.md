# 0076 — Shadows that block only sunlight, and light on the aircraft

**Status:** implemented, owner vote open
**Updated:** 2026-12-24
**Area:** rendering, aircraft

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P1,
> [spec 0075](0075-physical-atmosphere-and-exposure.md) (needed first),
> [spec 0084](0084-cloud-light-and-shadows.md), [spec 0038](0038-cockpit-frame-pacing.md).

## Goal

A cloud shadow looks like missing sun, not like a dark stain. The aircraft and cockpit get sharp own
shadows and reflect the sky and ground around them.

## Current state before this spec

- World shaders multiply `ALBEDO` by a fixed blue-grey tint inside a cloud shadow (terrain, airfield,
  river, structures, trees, networks, clutter). Skylight is darkened too.
- The aircraft receives no cloud shadow map. `EvaluateLocalSunTransmittance` changes the global sun
  instead, so the ground brightness changes with the aircraft's position.
- Shadow cascades use Godot's default splits: the first one is 900 m deep on `Ultra`, 350 m on `High`.
  Moving it to 36 m caused striped errors on the wing in the ADR-0040 experiment.
- No `ReflectionProbe` is used and screen-space reflections are off.

## Requirements and constraints

- At most +0.7 ms GPU (`High`) and +1.2 ms (`Ultra`) at 3608×2030 in the cockpit.
- No new managed allocation per frame; frame pacing limits of spec 0038 stay.
- Works for all aircraft, in the gallery, in replays and with several aircraft nearby.

## Design

- **Clouds block only the sun.** `CloudSunlight` publishes one cloud shadow map and two numbers as global
  shader uniforms. The light node carries the sun **at the camera**, behind the clouds above it. That is
  right for aircraft, cockpit, vehicles and everything with an ordinary material. World shaders replace
  that share by the one of their own position.
- **`direct_sun.gdshaderinc`** contains `light()`: Godot's own shading (Burley or Lambert, Schlick-GGX)
  with this one factor. A clear day looks the same as with the built-in shading (mean difference 0.1 to
  0.2 of 255). Chosen over a correction of `ALBEDO`, because the correction is too dark where a building
  already blocks the sun, and because `light()` costs nothing measurable.
- **Aircraft shadow without a second light:** the first shadow cascade ends just behind the aircraft in
  view (`GraphicsQualityModel.FirstShadowCascade`, 12 to 120 m), so a texel is 2 to 5 cm. The stripes
  of the ADR-0040 experiment came from a bias that was four times too small, not from the cascade.
- **Reflections:** the sky cube map of spec 0075 already has the calculated sky above and the average
  ground below, so a second cube is not needed. Clouds are in it only as an average; single clouds
  come with spec 0084.

## Plan

1. [x] Prototype of both sunlight candidates; `light()` chosen.
2. [x] The include is in every world shader; tints, own specular factors and the old procedural cloud
   shadow are gone, and so are 350 lines that copied the map to each material.
3. [x] Prototype of the aircraft shadow: no second light, no own depth pass.
4. [x] Bias checked on wing, canopy frame and panel of nine aircraft.
5. [x] Aircraft and cockpit get the clouds at their own height. The ground no longer changes with the
   position of the aircraft.
6. [x] Reflections: existing cube map, see Design.
7. [x] The spots under parked aircraft now stand only for blocked sky light (60 % of their strength).
8. [x] World cascades: 400 m, 2,000 m and the distance of the preset.

## Acceptance and verification

- Review set L together with spec 0075. "Aircraft close-up", "parked on grass" and both cockpit views
  must be wins.
- A test scene with one sunlit and one shadowed plane matches the calculated sun and sky values within
  5 %.
- `tools/check_all_cockpits.sh`, `tools/capture_aircraft_snapshots.sh` after a fresh import.
- 360° slow roll at low sun: no crawling or striped shadow in the frame dump.
- `tools/pacing_bench.sh` within the limits of spec 0038; full `tools/run_gates.sh`.

## Results (2026-12-24)

GPU time over London at 3608×2030, cockpit sideways, median:

| Scene | Before | After |
| --- | --- | --- |
| Clear, `High` | 6.95 ms | 6.87 ms |
| Clear, `Ultra` | 14.47 ms | 14.26 ms |
| Storm, `High` | 7.95 ms | 7.83 ms |
| Storm, `Ultra` | 16.31 ms | 16.06 ms |

99th percentile of frame time: 11.5 ms (`High`) and 19.5 ms (`Ultra`) in clear weather.


- **Contrast:** real shadows next to sunlit ground showed that contrast 1.70 (spec 0075) makes them
  almost black. It is now 1.55. Calculated light in the shadow of the clear 42° sun is 1 to 7.4.
- **Overcast:** the mean direct sun now follows cloud cover (`WeatherVisualParams.DirectSunShare`) and
  reaches zero under a closed sheet. Before, 28 % always remained.
- Not done: the test scene with two planes and the 5 % limit, and the 360° roll dump. The cockpit
  geometry check was not needed, because no model changed.

## Risks and decisions

- Panels in the shade of the canopy are darker than before. If the owner finds them hard to read, raise
  the cockpit's own light, not the exposure.
- SDFGI and screen-space reflections stay off (reasons in ADR-0040).

## Remaining work

- Owner's blind vote, together with spec 0075.
- Roll at low sun and the two-plane test (above).

## Changelog

- 2026-12-24 — Implemented.
- 2026-12-23 — Proposed.
