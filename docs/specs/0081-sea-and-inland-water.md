# 0081 — Sea and inland water

**Status:** proposed
**Updated:** 2026-12-31
**Area:** water, rendering, maritime

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P5,
> [spec 0014](0014-water-and-rivers.md),
> [spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md),
> [spec 0064](0064-destructible-maritime-vessels-and-submarines.md). Needs specs 0075, 0076 and 0084.

## Goal

The sea shows the weather: calm and mirror-like, wind-streaked, or rough with breaking crests, with a
believable sun path and colour from 50 m to 8,000 m height.

## Current state

- `water_plane.gdshader` and `river.gdshader` now sample `512²` directional 2D IFFT wave normal maps
  (`WaterNormalSpectrumModel.cs` / `WaterNormals.cs`) through stochastic simplex wave-patch cascades
  and organic wind-gust/calm-slick fields (`water_surface_common.gdshaderinc`), with energy-conserving
  distance-adaptive roughness, 2D-warped whitecaps, and `river_mask_pages` lakebed field suppression
  in `terrain_common.gdshaderinc` (eliminating sea/lake carpet tiling and underwater farmland bleed).
- Full dynamic compute-generated sea spectra, regional water colour data, and unified overcast sky
  lighting (P5 steps below) remain open.
- Ship wakes, splashes, floods and shoreline surf exist and must keep working.

## Requirements and constraints

- At most +0.4 ms GPU over open sea (`High`).
- Wave shape is visual only. Ship motion and landing on water stay in the simulation as they are.
- No shimmer at grazing angles or from great height; no visible repetition from 4,000 m.

## Design

- **Waves:** three wave patterns of different length from a wind-driven spectrum. Wind speed, direction
  and distance to shore set the height. Small waves become roughness when they are smaller than a pixel.
- **Light:** reflection from the sky table, clouds and reflection cube; sun path from wave roughness;
  colour of the water body by depth and region (Channel, Atlantic, Mediterranean, river, lake).
- **Foam:** crests from about 6 m/s wind, wind streaks from about 14 m/s, surf at the shore.
- **Cloud light:** direct sun only is blocked by clouds, which gives bright and dark sea areas.

## Plan

1. [ ] Wind and distance to the shore as inputs; engine-free sea state function with tests.
2. [ ] Spectrum textures by compute, updated every second frame on `Medium` and `Low`.
3. [ ] New surface light for sea; remove own sky colours. Check at 50, 500, 4,000 and 8,000 m.
4. [ ] Foam, streaks and surf; match wakes and splashes.
5. [ ] Rivers and lakes on the same light code, small wind waves, correct brightness under overcast.
6. [ ] Regional water colour and turbidity as data.
7. [ ] Rain rings and ice edge inputs for spec 0086.

## Acceptance and verification

- "Dover cliffs and sea" and two extra captures (sun path at 19:00, sea in wind) win the review.
- Under full overcast a river is not brighter than the sky it reflects.
- `tools/mapgen/check_water_seams.py`, `review_rivers_in_flight.py`, frame dumps for shimmer.
- `tools/pacing_bench.sh`, full `tools/run_gates.sh`.

## Risks and decisions

- Wave geometry near the camera is only worth it below about 100 m. Start with normals and add geometry
  only if ships look wrong.
- The transparent-shader cloud include from spec 0058 must stay in all water shaders.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-31 — Replaced periodic value-noise tiling on sea and lakes with `512²` 2D IFFT directional
  wave spectra (`WaterNormalSpectrumModel`), stochastic simplex cascades + cat's-paw wind-gust/slick
  fields (`water_surface_common.gdshaderinc`), energy-conserving distance roughness, and lakebed
  farmland-field suppression in `terrain_common.gdshaderinc`.
- 2026-12-23 — Proposed.
