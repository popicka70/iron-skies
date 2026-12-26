# ADR-0065: The undercarriage is built and moved from data, with real pivots and lengths

- **Status:** Accepted
- **Date:** 2026-12-26
- **Area:** aircraft art, rendering, tools
- **Related:** [spec 0136](../specs/0136-landing-gear-from-real-geometry.md), [landing gear guide](../landing-gear.md),
  [ADR-0010](0010-blueprint-driven-aircraft.md), [ADR-0015](0015-open-code-protected-assets.md)

## Context

Most aircraft drew retraction by squashing the leg in height and hiding it. Others turned one rigid block about a guessed axis,
so struts came out of the wing. Wells were painted plates or missing, doors were loose boxes, and the geometry was written by hand
in 46 build scripts with the motion a second time in C#. Nothing measured the result.

## Decision

1. One build spec per aircraft (`art/aircraft/<id>/gear.toml`) holds the trunnion, the wheel up and down, struts, doors, wells and links.
   `tools/blender/build_gear.py` makes the geometry **and** the motion (`game/assets/aircraft/<id>/gear.json`) from it.
2. A leg is a chain of rigid parts that turn and slide. Nothing is ever scaled. Jacks and braces are *links*: their angle and length
   follow from their two ends (telescope or two bars with a knee).
3. `LandingGearRigModel` (engine-free C#) and `tools/gear_kinematics.py` contain the same mathematics; a test compares stored poses.
4. `tools/blender/audit_gear.py` measures every aircraft over the whole travel: parts through the skin, doors, wells, contact points,
   and sizes against `gear_reference.toml`, which carries the sources.
5. The builder starts from the `.blend` that existed before the gear work (named by its Git LFS id), so a gear can be rebuilt at any time.

## Alternatives

- **Animation clips in the GLB:** no separate C# maths, but the sequence cannot react to damage, oleo load or a stopped gear without
  more code, clips are lost in LOD export, and nothing checks them.
- **Repair each build script:** 46 different code paths stay, and each has its own errors.
- **IK in Godot (SkeletonIK, modifiers):** engine code per frame and per LOD, not testable without the engine.

## Consequences

- The build scripts of the aircraft no longer own the undercarriage: after a run of a build script, `build_gear.py` must run again with
  the new base.
- The oleo now moves on the ground, so wheels no longer sink into the runway.
- Contact points in `aircraft.json` follow the real geometry; take-off goldens change where they were wrong.
- The LOD0 guard goes from 60 000 to 66 000 triangles, because wells, doors and links are real geometry now.
