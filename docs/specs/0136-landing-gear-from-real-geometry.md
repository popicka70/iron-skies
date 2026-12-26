# 0136 — Landing gear from real geometry

**Status:** active
**Updated:** 2026-12-26
**Area:** aircraft art | rendering | flight-model data | tools

## Goal

Every retractable undercarriage has the layout, size and motion of the real aircraft: legs swing about their real trunnion, struts and
jacks keep or change their length as the real ones do, nothing comes through the wing, doors open and close in the right order, the
wells are real, and main, nose and tail wheels have the right size and place.

## Current state (before)

See [the evaluation](../research/landing-gear/README.md): 23 aircraft squash and hide the legs, the rest turn one block; most wells are plates or missing; several contact
points in `aircraft.json` do not match the real aircraft.

## Requirements and constraints

- [ADR-0065](../adr/0065-data-driven-landing-gear.md); guide and spec format in [`docs/landing-gear.md`](../landing-gear.md).
- Research with sources before geometry. Open data only; no source image or drawing goes into the repository.
- LOD0 ≤ 66 000 triangles; gear and wells ≤ 11 000. No allocation per frame.
- Physics changes only where a contact point was wrong; ground angle and take-off are measured again (`tools/check_takeoffs.py`).

## Plan

- [x] 1. Research brief and reference schema
- [x] 2. Tools: kinematics, builder, audit, probe; runtime `LandingGearRigModel` and its test
- [ ] 3. Research files for all aircraft
- [ ] 4. Evaluation: discrepancies per aircraft
- [ ] 5. Gear of each aircraft (table below)
- [ ] 6. Contact points, LODs, impostors, hit volumes, import, in-game check
- [ ] 7. Remove the old gear code, full gate, merge

## Acceptance

`audit_gear.py` passes for the whole fleet (or an exception with its reason is in the evaluation), the sheets match the photographs, and
the full gate is green.

## Changelog

- 2026-12-26: started; tools and runtime.
