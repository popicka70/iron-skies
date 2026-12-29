# 0084 — Light in, under and between clouds

**Status:** implemented, vote open (steps 6 & 11 completed in [0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md))
**Updated:** 2026-12-29
**Area:** rendering, atmosphere

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W3,
> [spec 0075](0075-physical-atmosphere-and-exposure.md),
> [spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [spec 0083](0083-cloud-shapes-and-layers.md) (all needed first).

## Goal

The weather sets the light. Broken cloud gives moving bright and dark fields, overcast is soft and
bright rather than black, a storm is dark with a bright edge, and evening sun enters below the deck.

## Current state

See Results. Before this spec, cloud colours were hand-made constants and one 512² shadow map of 140 km
ignored the height of the receiver and went out below 12° of sun.

## Requirements and constraints

- Part of the cloud limit of spec 0083 (3.0 / 4.0 ms); shadow maps at most 0.4 ms of it on `High`.
- Uses only sun, sky and exposure of spec 0075. No separate storm colour or storm exposure.
- Shadow edges must not swim when the render origin moves.

## Design

- **Inside the cloud:** extinction from the catalogue, forward and backward scattering, and an
  approximation of multiple scattering with a few falling octaves. Light from below uses ground colour,
  so clouds over snow or sea look different.
- **Layered shadow map:** a texel belongs to one ray towards the sun, found by the point where the ray
  leaves sea level. It stores the share of sun behind the low deck and behind everything above, and the top
  and base of the low deck on that ray. Any receiver height gets the right shadow. Two maps of 1024²: 24.6 km
  at 24 m and 164 km at 160 m. A new pair is drawn over 32 frames into a second picture and then shown; both
  drift with the clouds in between.
- **Skylight map:** how much sky is hidden and what light arrives from cloud bases, per 1 km. It gives
  darkness under a storm, brightness at its edge and warm light below an evening deck.
- **Low sun:** no 12 km limit. Shadow direction follows the real sun down to the horizon, fading with
  the sun itself.
- **Sunbeams:** the haze table of spec 0075 multiplies its sunlight by the layered shadow map.

## Plan

1. [x] Extinction per type and physical scattering; powder, storm tint and exposure constants are gone.
2. [x] Reference: `tools/cloud_light_reference` follows single light paths through round clouds and layers
   (instead of Blender Cycles: exact for these shapes and finished in seconds). The formula of the shader was
   fitted to it.
3. [x] Haze from the shared table on clouds at every distance (spec 0075).
4. [x] Layered shadow map, two levels, world-fixed texels.
5. [x] World shaders use it with height through `cloud_shadow_map.gdshaderinc`. The aircraft keeps the exact
   share of the CPU (`CloudFieldModel.OpticalDepth`) in the main light.
6. [x] Skylight map: completed in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208; `128²` spatial skylight map packed in `cloud_sun_map_a/b` Tile 0, replacing flat 18 % bounce).
7. [x] Sunbeams: 12 looks along the view into the shadow maps change the direct light of the haze (refined in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md)).
8. [ ] Night: the moon lights clouds with the same formula; city glow and searchlights on bases are open.
9. [ ] Lightning light inside clouds (with spec 0086).
10. [x] Nothing tuned by preset.
11. [x] Clouds in reflections and in the sky light probe: completed in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208; `128²` octahedral full-sphere cloud reflection dome packed in `cloud_sun_map_a/b` Tile 1, sampled in `sky_physical.gdshader` `AT_CUBEMAP_PASS` with throttled `ProbeRevision`).

## Results

- Formula against reference, optical depth 3 to 160, sun 8° to 60°: mean light within 25 % (thin round clouds
  under a high sun are the worst case, most cases within 12 %); error between directions 0.02 to 0.12.
- Shadows: sharp outlines on ground, forest and town; none on terrain above a fog layer; they reach to the
  horizon at sunset. Largest change of one frame when a new pair is shown: 0.27 of 255 over the ground
  (evening, sun 6°), 0.06 at noon.
- Cost of shadow maps and beams: about 0.4 ms at 1080p; see spec 0083 for the whole frame.
- A new texture in a global shader parameter makes Godot rebuild all materials that use it: 10 to 14 ms
  frames ten times a second. Both pictures therefore stay bound and a number says which one is finished.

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

- Owner: blind vote for set W (updated captures including [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md):
  `python3 tools/photoreal_review.py vote --set W --old ~/.cache/iron-skies/photoreal-leap/baseline --new ~/.cache/iron-skies/photoreal-leap/integrated --out build/review/vote155-W`).
- Night (8), lightning (9); skylight map (6) and clouds in reflections (11) are now implemented in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208).
- Time series at one fixed spot under broken cloud from 60° to 2° of sun was not recorded.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-24 — Physical light, reference tool, two layered shadow maps and sunbeams.
- 2026-12-29 — Spatial skylight map (step 6), cloud reflection dome (step 11), dual-lobe silver lining, and local billow self-shadowing implemented in [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md) (PR #208).
