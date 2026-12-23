# 0084 — Light in, under and between clouds

**Status:** proposed
**Updated:** 2026-12-23
**Area:** rendering, atmosphere

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W3,
> [spec 0075](0075-physical-atmosphere-and-exposure.md),
> [spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [spec 0083](0083-cloud-shapes-and-layers.md) (all needed first).

## Goal

The weather sets the light. Broken cloud gives moving bright and dark fields, overcast is soft and
bright rather than black, a storm is dark with a bright edge, and evening sun enters below the deck.

## Current state

- Cloud colours, storm darkness and exposure are constants in `volumetric_clouds_raymarch.glsl`. Light
  steps reach only about 2.2 km into a cloud. Every type has almost the same density.
- The 512² shadow map covers 140 km, so one pixel is 273 m. It stores one value per place, is off when
  the sun is below 2°, and limits the shadow offset to 12 km.
- Haze on clouds starts only at 16 km.
- Fronts and showers are nearly black (mean luminance 0.24 to 0.30), fog tops nearly white (95th
  percentile 0.92).

## Requirements and constraints

- Part of the cloud limit of spec 0083 (3.0 / 4.0 ms); shadow maps at most 0.4 ms of it on `High`.
- Uses only sun, sky and exposure of spec 0075. No separate storm colour or storm exposure.
- Shadow edges must not swim when the render origin moves.

## Design

- **Inside the cloud:** extinction from the catalogue, forward and backward scattering, and an
  approximation of multiple scattering with a few falling octaves. Light from below uses ground colour,
  so clouds over snow or sea look different.
- **Layered shadow map:** each pixel stores front height, mean extinction and total optical depth, as in
  Unreal Engine's "Beer shadow map". Any receiver height gets the right shadow, including an aircraft
  between two layers. Two levels: 24 km at about 24 m, 160 km at about 160 m, refreshed in turns.
- **Skylight map:** how much sky is hidden and what light arrives from cloud bases, per 1 km. It gives
  darkness under a storm, brightness at its edge and warm light below an evening deck.
- **Low sun:** no 12 km limit. Shadow direction follows the real sun down to the horizon, fading with
  the sun itself.
- **Sunbeams:** the haze table of spec 0075 multiplies its sunlight by the layered shadow map.

## Plan

1. [ ] Extinction per type and physical scattering; remove powder, storm tint and exposure constants.
2. [ ] Reference images: slow path-traced render of three simple clouds in Blender Cycles from the same
   density. Fit the multiple-scattering approximation to them.
3. [ ] Haze from the shared table on clouds at every distance; sky and cloud meet without a hard line.
4. [ ] Layered shadow map, two levels, world-fixed pixels.
5. [ ] World and aircraft shaders use it through `direct_sun.gdshaderinc` (spec 0076), including height.
6. [ ] Skylight map and its use in ambient light of world, aircraft and cockpit.
7. [ ] Sunbeams through gaps and in the haze layer.
8. [ ] Night: moonlit clouds, city glow and searchlights on cloud bases, aurora behind clouds.
9. [ ] Lightning light inside clouds uses the same scattering (position comes from spec 0086).
10. [ ] Retune nothing by preset. Any weather that looks wrong is fixed in data or model, not with a
    colour override.

## Acceptance and verification

- Review set W: at least 9 of 12 wins, none clearly worse.
- Calculated overcast light under stratus of known optical depth agrees within 20 % between the game
  and the Cycles reference.
- Shadow test: a 300 m cumulus throws a recognisable shadow on ground, sea, forest and wing; an
  aircraft above the cloud gets none.
- Time series at one spot under broken cloud, sun 60° to 2°: no jumps between frames above 3 %.
- `gpu_attribution.sh` storm: the whole frame is not slower than today (13.3 ms `High`, 24.9 ms `Ultra`).

## Risks and decisions

- The skylight map is an approximation without real bounces between clouds. The Cycles images show
  whether it is enough.
- Shadow map alone for light inside the cloud is cheaper but looks flat. Near clouds keep light steps.
- If specs 0083 and 0084 together lose the review, the ADR stop rule applies before spec 0086.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
