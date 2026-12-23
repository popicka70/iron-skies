# 0086 — Rain, snow, fog, storms and optical effects

**Status:** proposed
**Updated:** 2026-12-23
**Area:** rendering, weather, audio, terrain, aircraft

> **Related:** [ADR-0041](../adr/0041-living-weather-and-cloud-light.md) step W5,
> [spec 0083](0083-cloud-shapes-and-layers.md), [spec 0084](0084-cloud-light-and-shadows.md) (needed
> first), [spec 0044](0044-ground-photorealism-milestone-b1.md).

## Goal

Weather is visible from far away and convincing from inside: a shower can be seen, avoided, entered and
left. Fog lies in valleys, lightning belongs to a cloud, and the ground remembers the rain.

## Current state

- `PrecipitationController` draws particles in a box around the camera with a fixed fall speed. There
  are no rain shafts in the distance. In the 6,500 m thunderstorm view snow appears as a few white dots.
- Rain colour is mixed by hand and drops appear in clear gaps of the average layer.
- Lightning brightens the whole sky by a time-based value; it has no position.
- Low fog is a global haze below a height; it does not follow terrain.
- Wetness, puddles and snow are one value for the whole world. In the Christmas blizzard view the
  mountains around Innsbruck have no snow.
- The London storm costs 6.0 ms more on `Ultra` than clear weather even with clouds switched off. The
  cause is not known yet.

## Requirements and constraints

- Rain, fog and effects add at most 0.8 ms (`High`) to the cloud limit.
- Particle count and memory stay constant; no allocation per frame.
- Rain area, storm position and lightning time come from `CloudFieldModel`, equal for all players.
- Flash brightness is limited, with a "reduce flashes" option.

## Design

- **Shafts:** rain and snow below a cloud are part of the ray march, as streaked density that falls,
  bends with the wind and may dry out before the ground (virga). Snow turns to rain at the melting level.
- **Near the aircraft:** streak length from real relative speed; drops only where the field says rain;
  density follows the rain rate; snow, sleet and hail as own looks.
- **Glass:** drops run back with the air flow, clear with speed, mist in cloud, ice from spec 0087.
- **In cloud:** visibility from real extinction, with uneven density so that speed can be felt and
  other aircraft fade in and out.
- **Fog:** a height field over terrain fills valleys and coasts and burns off with the sun.
- **Lightning:** start point and time from the storm cell; light inside the cloud, visible channel when
  outside it, thunder after distance divided by the speed of sound.
- **Ground memory:** a 1 km map of water and snow collected per place, with drying and melting, feeds
  terrain, roads, roofs, trees, airfields and wheel friction display.
- **Optical effects:** rainbow opposite the sun in rain, 22° halo in cirrostratus, glory around the
  aircraft's shadow on cloud, sun pillar in ice haze. Cheap formulas, only where conditions fit.

## Plan

1. [ ] Find the extra 6 ms in the storm with `gpu_attribution.sh profile` and reduce it first.
2. [ ] Rain and snow shafts, virga and melting level, visible from 60 km.
3. [ ] Particles from the local rain rate, correct streaks, sleet and hail.
4. [ ] In-cloud view with uneven density; remove the average-layer mist.
5. [ ] Canopy drops and run-back for both cockpit glass shaders.
6. [ ] Terrain-following fog and its interaction with airfield lights and smoke.
7. [ ] Lightning with position, cloud light and thunder delay; flash limit option.
8. [ ] Ground memory map; snow line on mountains from freezing level and past snowfall.
9. [ ] Rainbow, halo, glory and sun pillar.
10. [ ] Rain, hail and wind sound by rate, speed and canopy position.

## Acceptance and verification

- Review views "shower with rain shaft", "thunderstorm with anvil", "valley fog", "warm front with
  halo" and "rain under nimbostratus" win.
- Flying through a shower: rain starts and stops within 300 m of the drawn shaft edge.
- Thunder delay within 0.1 s of distance divided by 340 m/s.
- After a 20-minute shower the ground is wet only along its path and dries later.
- December blizzard view shows snow above the calculated snow line.
- Two clients see the same lightning (`net_smoke_test.sh` with a log check); full `tools/run_gates.sh`.

## Risks and decisions

- Shafts lengthen rays below the cloud. Limit them to the 30 nearest cells; farther ones use a low
  number of steps.
- Real wheel friction on wet or icy runways changes physics and belongs to spec 0087.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
