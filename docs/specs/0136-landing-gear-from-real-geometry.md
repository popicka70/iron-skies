# 0136 — Landing gear from real geometry

**Status:** done
**Updated:** 2026-12-27
**Area:** aircraft art | rendering | flight-model data | tools

## Goal

Every retractable undercarriage has the layout, size and motion of the real aircraft: legs swing about their real trunnion, struts and
jacks keep or change their length as the real ones do, nothing comes through the wing, doors open and close in the right order, the
wells are real, and main, nose and tail wheels have the right size and place.

## State before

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
- [x] 3. Research files for all aircraft
- [x] 4. Evaluation: discrepancies per aircraft
- [x] 5. Gear of each aircraft ([result table](../research/landing-gear/README.md#measured-after-the-work-metres))
- [x] 6. Contact points, LODs, impostors, hit volumes, import, in-game check
- [x] 7. Remove the old gear code, full gate, merge

## Acceptance

`audit_gear.py` passes for the whole fleet (or an exception with its reason is in the evaluation), the sheets match the photographs, and
the full gate is green.

## Changelog

- 2026-12-26: started; tools and runtime.
- 2026-12-27: all 45 aircraft built, audited and checked in the game; old gear code removed; contact points, take-off goldens, ground contact baseline,
  hit volumes and gun stops follow the new geometry. An aircraft with a low nose wheel (A-20, B-24, P-38, P-39) now starts on all its wheels, and the
  gallery shows parked aircraft on their wheels (`--gallery-parked` for batch pictures).

## Remaining work

Airframe faults that the gear work found are listed in [the evaluation](../research/landing-gear/README.md#faults-of-the-airframe-that-the-gear-work-found-and-did-not-change)
and in the [roadmap](../ROADMAP.md).
