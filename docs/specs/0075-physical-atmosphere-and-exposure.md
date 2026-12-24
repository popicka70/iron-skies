# 0075 — Physical atmosphere, haze and exposure

**Status:** implemented, owner vote open
**Updated:** 2026-12-24
**Area:** rendering, atmosphere, flight-model (engine-free code)

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P1,
> [spec 0074](0074-photoreal-reference-review.md) (needed first),
> [spec 0076](0076-direct-shadows-and-aircraft-light.md), [spec 0084](0084-cloud-light-and-shadows.md),
> [Hillaire 2020](https://diglib.eg.org/handle/10.1111/cgf14050).

## Goal

Sun, sky, haze, ambient light and exposure come from one calculated atmosphere, so that every hour,
height and visibility gives a believable picture without hand-picked colours.

## Current state

- `SkyAtmosphereModel.cs` (593 lines) holds midday constants "preserved verbatim" (`MiddayLightEnergy`
  1.40, ambient contribution 0.80) and blends to hand-picked dusk and night values.
- `sky_atmosphere.gdshader` draws a gradient. Haze is Godot depth fog set by `AtmosphericFogModel` and
  `ViewRangeController`. The two do not share colours.
- 38 files read `SkyAtmosphereModel` or `SkyAtmosphereState`.
- Exposure is constant. Baseline mean ground luminance: storm 0.19, evening 0.13.

## Requirements and constraints

- No Godot fork. Table updates at most 0.3 ms GPU per frame on `High`; no blocking GPU readback.
- `SkyAtmosphereState` stays the interface, so its readers keep working while values change.
- Engine-free parts use `double` and `DeterministicMath` and do not allocate per frame.
- Visibility from the weather preset keeps its meaning (5 % contrast).
- Must work in `--globe` mode, at 0 to 12 km height, with render-origin shifts, in the gallery and in
  the rear-view mirror.

## Design

- **Tables** (starting sizes from the paper): transmittance 256×64, multiple scattering 32×32, sky view
  about 200×100 per frame, aerial perspective 32×32×32 in the view volume.
- **Air model:** Rayleigh, Mie and ozone. Mie density follows preset visibility and haze top, so the
  weather controls haze physically.
- **CPU reference:** the same integrals in an engine-free `AtmosphereModel` give sun colour, sky
  illuminance and exposure input, and verify the GPU tables.
- **Exposure:** `ExposureModel` calculates a base value from sun and sky illuminance under the current
  cloud cover and from the view (cockpit or outside). Measured image brightness corrects it by at most
  one stop, over about two seconds. Night has a lower limit so that it stays dark.

## Plan

1. [x] **Haze method.** Chosen: the shader include everywhere. A full-screen pass sees one depth per
   pixel after MSAA, so roof edges against the sky would get the haze of only one side. The include has
   no such error and also serves transparent materials. This was decided by reasoning; the full-screen
   pass was not built or measured.
2. [x] `AtmosphereModel`, `AtmosphereFrame` and 25 tests.
3. [x] Tables. **Different from the design:** they are calculated on a CPU worker, not on the GPU, and
   uploaded as four small textures (sky 64×48, air 48×32, half floats). Cost: no GPU time, no readback,
   no second implementation to compare. A new sky takes about 10 ms of a worker, new air 40 to 200 ms.
   The main thread never waits, except in frame dumps, which must repeat exactly.
4. [x] `sky_physical.gdshader`; stars, moon and aurora moved to `sky_celestial.gdshaderinc`.
5. [x] `atmosphere.gdshaderinc` in 18 opaque shaders, both water shaders and the cloud march. Effects,
   vehicles and aircraft keep Godot's exponential fog, set from the same values.
6. [x] Sun, moon, sky light and cloud light come from the model through `SkyAtmosphereState`.
7. [x] `ExposureModel`. Brightness of the view comes from the calculated sky in nine directions instead
   of a GPU readback. Values on `F11`.
8. [x] `AgX` white 10 and contrast 1.70 on all presets (before: 2 and 1.18), compared with photographs
   in three views and five settings. Contrast is 1.55 since spec 0076.
9. [x] Effects checked, not retuned one by one: their own light keeps its strength because exposure is
   applied to natural light, not to the picture. Smoke, dust and rain read the new sun values.
10. [x] Spotting: the ADR-0024 model and its tests are unchanged; silhouettes take the new haze colour.
11. [x] Tests. `--legacy-light` gives the old picture; remove it after one release.

## Acceptance and verification

- Review set L (spec 0074): at least 9 of 12 wins together with spec 0076, no view clearly worse.
- GPU sky, haze and exposure together: at most +0.8 ms (`High`) and +1.0 ms (`Ultra`) at 3608×2030,
  measured with `tools/gpu_attribution.sh`.
- No brightness jump above 5 % per frame when looking from cockpit to sky or crossing a cloud edge.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`; full `tools/run_gates.sh` before merge.
- Captures at 05:00, 08:00, 12:00, 19:30 and 23:00 UTC, at 100 m, 4,000 m and 10,000 m.

## Results (2026-12-24)

GPU time over London at 3608×2030, cockpit sideways, median:

| Scene | Before | After |
| --- | --- | --- |
| Clear, `High` | 7.16 ms | 6.95 ms |
| Clear, `Ultra` | 14.81 ms | 14.47 ms |
| Storm, `High` | 8.24 ms | 7.95 ms |
| Storm, `Ultra` | 16.81 ms | 16.31 ms |

The new light is slightly faster, because volumetric fog is off: world shaders calculate haze
themselves and bypass it. 99th percentile of frame time: 11.1 ms and 19.2 ms in clear weather (before
11.1 and 19.7). Two frame dumps agree to 97.9 dB, the same as before.

- **Visibility:** a dark object at the reported visibility now keeps 5 % contrast. The old constant
  3.912 stands for 2 %, although its comment said 5 %. Game logic (AI sight) keeps the old constant.
- **Haze layer:** full strength up to the haze top, or the cloud base when there are clouds, then
  thinning by e per 1,000 m.
- **Night:** starlight shows the ground at 17 % and a full moon at 23 % of midday brightness. Colour
  fades to blue-grey in the dark.

## Risks and decisions

- Largest hidden cost: step 9 touches many effects. Each group is its own commit with before/after
  images.
- Aerial perspective in transparent shaders costs time per layer. Smoke and tracers may use one sample
  per object.
- Pure image metering is rejected: a dark cockpit would brighten the whole world.

## Remaining work

- Owner's blind vote, together with spec 0076. Pictures: `tools/photoreal_review.sh capture`.
- Top side of cloud sheets looks grey, shaded storm sides look too transparent (spec 0084).
- Bare soil is too red in evening light (ground colours, spec 0077).

## Changelog

- 2026-12-24 — Implemented.
- 2026-12-23 — Proposed.
