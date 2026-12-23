# 0075 — Physical atmosphere, haze and exposure

**Status:** proposed
**Updated:** 2026-12-23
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

1. [ ] **Prototype haze.** Compare (a) one compositor pass for opaque pixels plus a shader include for
   transparent ones and (b) the include everywhere. Measure edge errors with MSAA 4× and GPU time.
   Record the choice here.
2. [ ] `AtmosphereModel` and tests: transmittance against sun height, bluer zenith than horizon, redder
   sun at low height, energy never above input, zero allocation.
3. [ ] GPU tables in a new `AtmosphereLutEffect.cs` with an automatic comparison against step 2.
4. [ ] Sky shader reads the sky table: sun disc, horizon at any height, stars, moon and aurora on top.
5. [ ] Aerial perspective replaces depth fog on terrain, structures, trees, networks, water, aircraft,
   effects and far terrain. Remove the duplicated haze constants.
6. [ ] Sun, moon and ambient light values come from the model through `SkyAtmosphereState`.
7. [ ] `ExposureModel`, brightness measurement with delayed readback, debug overlay on `F11`.
8. [ ] Set `AgX` contrast and white level from the reference photographs, once, for all scenes.
9. [ ] Retune what was adjusted by eye: night lights, tracers, fire, smoke, glint, glass, HUD and map.
10. [ ] Check aircraft spotting distances of ADR-0024 against its tests and correct silhouettes.
11. [ ] Replace "midday unchanged" tests with physical checks. Keep `--legacy-light` for one release,
    then remove it.

## Acceptance and verification

- Review set L (spec 0074): at least 9 of 12 wins together with spec 0076, no view clearly worse.
- GPU sky, haze and exposure together: at most +0.8 ms (`High`) and +1.0 ms (`Ultra`) at 3608×2030,
  measured with `tools/gpu_attribution.sh`.
- No brightness jump above 5 % per frame when looking from cockpit to sky or crossing a cloud edge.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`; full `tools/run_gates.sh` before merge.
- Captures at 05:00, 08:00, 12:00, 19:30 and 23:00 UTC, at 100 m, 4,000 m and 10,000 m.

## Risks and decisions

- Largest hidden cost: step 9 touches many effects. Each group is its own commit with before/after
  images.
- Aerial perspective in transparent shaders costs time per layer. Smoke and tracers may use one sample
  per object.
- Pure image metering is rejected: a dark cockpit would brighten the whole world.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
