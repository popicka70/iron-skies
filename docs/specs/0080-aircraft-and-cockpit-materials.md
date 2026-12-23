# 0080 — Aircraft and cockpit materials

**Status:** proposed
**Updated:** 2026-12-23
**Area:** aircraft art, rendering, tools

> **Related:** [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P5,
> [ADR-0010](../adr/0010-blueprint-driven-aircraft.md), [aircraft playbook](../aircraft-playbook.md),
> [spec 0056](0056-cockpit-geometry-and-visual-accuracy.md). Needs spec 0076.

## Goal

Paint, bare metal, fabric, rubber and glass look like different materials in every light, on the
outside and in the cockpit.

## Current state

- All flyable aircraft have 4K textures and data-authored paint (`scheme.json`). They use standard
  materials with one roughness response, so they look like plain plastic.
- Panels are perfectly smooth and reflections come only from the plain sky.
- Damage replaces materials with `airframe_damaged.gdshader`, so a new material must include it.

## Requirements and constraints

- No geometry changes. The owner's rule stands: exterior rebuilds only collect data until released.
- Colours, codes and markings stay data-authored and historically checked.
- At most +0.3 ms GPU in a cockpit view and in a six-aircraft formation (`High`).
- No more than 10 % texture memory growth per aircraft.

## Design

- **One exterior shader** with layers: metal, primer, paint, dirt, exhaust, oil, rain. A mask per layer
  is baked from panel edges, handling areas and air flow.
- **Paint:** service camouflage was mostly matt or satin. Gloss is a value per scheme, not a general
  clear coat. Polished bare metal gets panel-to-panel differences in direction and brightness.
- **Skin:** a small bend in the normal between ribs and rivet lines breaks up straight reflections.
- **Cockpit:** painted metal, worn edges, leather, webbing, dial glass and painted labels as material
  classes, lit by the reflection cube and own shadow of spec 0076.
- **Canopy:** thin scratches only visible towards the sun, frame reflections, moisture input for
  spec 0086.

## Plan

1. [ ] Material reference board from licensed photographs of restored and period aircraft, with date
   and finish. Mark restored gloss finishes as not representative.
2. [ ] Shader and mask format; damage and wetness included from the start; gallery comparison mode.
3. [ ] Mask baker in `tools/blender/` from existing panel and rivet data.
4. [ ] Pilot aircraft: Spitfire Mk IX (paint) and P-51D (bare metal). Owner review before going on.
5. [ ] Cockpit classes on the same two aircraft.
6. [ ] Rest of the fleet in groups of five, using baked masks and per-scheme values.
7. [ ] Squadron wear levels (new, used, worn) chosen by mission seed.
8. [ ] Update the aircraft playbook and `.opencode/skills/` recipe.

## Acceptance and verification

- "Aircraft close-up" and "parked on grass" win the review; ADR-0009 snapshots for each aircraft.
- Under a white test sky, paint reflectance stays within 5 % of the scheme colours.
- `tools/capture_aircraft_snapshots.sh`, `check_all_cockpits.sh`, damage test, full
  `tools/run_gates.sh`.

## Risks and decisions

- Heavy wear quickly looks like a toy model. Default is "used", judged against period photographs.
- Bakes can run on Colab under the existing offload rules.

## Remaining work

Everything; not started.

## Changelog

- 2026-12-23 — Proposed.
