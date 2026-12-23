# 0076 — Shadows that block only sunlight, and light on the aircraft

**Status:** proposed
**Updated:** 2026-12-23
**Area:** rendering, aircraft

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P1,
> [spec 0075](0075-physical-atmosphere-and-exposure.md) (needed first),
> [spec 0084](0084-cloud-light-and-shadows.md), [spec 0038](0038-cockpit-frame-pacing.md).

## Goal

A cloud shadow looks like missing sun, not like a dark stain. The aircraft and cockpit get sharp own
shadows and reflect the sky and ground around them.

## Current state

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

- **Shader include `direct_sun.gdshaderinc`:** one function returns how much sunlight reaches a point.
  Two candidates: a custom `light()` function, or correcting `ALBEDO` by
  `(sun × (1 − shadow) + sky) / (sun + sky)` with the real light values. The second is cheap and exact
  for matt surfaces, but too dark where a building already blocks the sun.
- **Aircraft shadow map:** a tight box around the player's aircraft with its own depth map, about 1 to
  2 cm per pixel, used by exterior and cockpit. Distant aircraft keep the normal cascades.
- **Reflection cube:** 128² per face, one face per frame. Upper half from the sky table and clouds,
  lower half from average ground colour below. It does not render the scene again.

## Plan

1. [ ] **Prototype** both sunlight candidates on terrain and structures. Measure GPU time and compare
   with a reference where the sun is really switched off. Record the choice here.
2. [ ] Add the include to every shader that reads `cloud_shadow_map.gdshaderinc`; remove the tints and
   the separate specular factors.
3. [ ] **Prototype** the aircraft shadow map: a second directional light limited to aircraft layers, or
   an own depth pass. Check that terrain and buildings still shade the aircraft.
4. [ ] Ship the chosen aircraft shadow map with bias tests on wing, canopy frame and cockpit panel.
5. [ ] Aircraft and cockpit read the cloud shadow at their own height. The global sun no longer changes
   with the aircraft position.
6. [ ] Reflection cube and its use in exterior, canopy glass, gunsight glass and cockpit metal.
7. [ ] Contact shadow under parked aircraft; remove the old blob where the new shadow covers it.
8. [ ] Set the world cascade splits again, now without the aircraft as a constraint.

## Acceptance and verification

- Review set L together with spec 0075. "Aircraft close-up", "parked on grass" and both cockpit views
  must be wins.
- A test scene with one sunlit and one shadowed plane matches the calculated sun and sky values within
  5 %.
- `tools/check_all_cockpits.sh`, `tools/capture_aircraft_snapshots.sh` after a fresh import.
- 360° slow roll at low sun: no crawling or striped shadow in the frame dump.
- `tools/pacing_bench.sh` within the limits of spec 0038; full `tools/run_gates.sh`.

## Risks and decisions

- A custom `light()` function replaces Godot's built-in shading and may be slower. That is why step 1
  decides by measurement.
- A second directional light may take shadow atlas space from the world. Step 3 must measure this.
- SDFGI and screen-space reflections stay off (reasons in ADR-0040).

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
