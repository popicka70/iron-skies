---
name: aircraft-geometry-pass
description: Fix aircraft geometry and detail in the Iron Skies Blender build scripts. Use when implementing a fix from spec 0005 (fin/rudder, wingtips, canopies, gear, spinners, exhausts, scoops), rebuilding a LOD0, rebaking textures, or validating an aircraft model. Covers builder conventions, contract nodes, validate/LOD/bake/reimport/gallery loop and budgets.
---

# Aircraft geometry pass

Source of truth for the current fix list:
[`docs/specs/0005-aircraft-visual-differences.md`](../../../docs/specs/0005-aircraft-visual-differences.md).
Review method: `aircraft-visual-review` skill.

## Never edit the models by hand

The `.blend` files under `art/aircraft/<id>/` and the GLBs under
`game/assets/aircraft/<id>/model/` are **outputs**. Edit the builder:

| Aircraft | Builder | Span | Length |
| --- | --- | --- | --- |
| Spitfire LF Mk IX | `tools/blender/build_spitfire.py` | 11.23 m | 9.47 m |
| Bf 109 G-6 | `tools/blender/build_bf109.py` | 9.92 m | 9.02 m |
| Ju 88 A-4 | `tools/blender/build_ju88.py` | 20.10 m | 14.36 m |
| P-51D-25 | `tools/blender/build_p51d.py` | 11.28 m | 9.83 m |

Conventions (all builders): metres, Blender **+Y nose / +Z up**, origin at the CoG;
export converts to Godot −Z forward. Shared helpers live in
`tools/blender/aircraft_common.py` (`loft`, `cylinder_between`, `box`, `tapered_tube`,
`airfoil_loop`, …). `cylinder_between` orients along its segment — do not reintroduce a
Z-only helper (it once built every barrel and strut vertical).

**Contract nodes must keep their names**: `Propeller` (`PropellerL`/`PropellerR` for the
Ju 88), `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`, `GearMainL/R`, `GearTail`,
`Canopy`, `CockpitInterior`, `DamageSmokeAnchor`, `FuselageCenter`.

## Loop (one logical fix per commit)

```bash
# 1. build LOD0 + rebake normal/AO (minutes per aircraft)
blender --background --python tools/blender/build_<id>.py

# 2. validate span/length/tris and contract nodes
blender --background --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --id <id> --span <s> --length <l>

# 3. review sheets (turntable + orthographic silhouettes)
blender --background --python tools/blender/render_turntable.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --prefix <id> --out docs/media/aircraft
blender --background --python tools/blender/render_silhouette.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --prefix <id> --out docs/media/aircraft --views side,top,front

# 4. LOD1/LOD2 from the same source
blender --background --python tools/blender/build_lods.py -- --aircraft <id>

# 5. MANDATORY reimport, then in-engine snapshots
godot --headless --path game --import
./tools/capture_aircraft_snapshots.sh
```

Then compare the new crops against the reference (review skill), update
`docs/specs/0005`/`docs/art/aircraft-references.md`, run the repo checks, commit, push.

Repo checks: `dotnet build game/IronSkies.Game.csproj`, `dotnet test`,
`python3 tools/check_licenses.py`,
`godot --headless --path game scenes/Main.tscn -- --takeoff-test` (expect 832 m).

## Recurring defects the builders produce

Check these first; they account for most of spec 0005:

- **Fin/rudder**: the fin loft ends short of the hinge line and the rudder is a
  constant-thickness flat plate placed aft → visible slit and two blades in side view.
  Build the rudder as a continuation of the fin airfoil sharing the hinge line (taper
  thickness toward the TE, round the top).
- **Wing/tailplane tips**: linear chord taper to a non-zero tip chord renders as a
  squared/clipped tip. Bf 109, Ju 88 and (slightly) the Spitfire need rounded tips; the
  P-51D needs squared tips with a small corner radius. Cap the loft with a tip
  station whose chord closes continuously.
- **Canopies**: too many arch frames + a top spine. The Spitfire should be a short
  Malcolm hood ending in a solid aft fairing; the Bf 109 Erla hood is shorter with
  fewer frames. Use a clear glass material (alpha, low tint) so the interior reads.
- **Landing gear**: oversized white door plates and thick legs. The Spitfire LF Mk IX
  has no main-leg doors; the Bf 109 doors are small; the Ju 88 legs retract into the
  nacelles. Add oleo/scissor/wheel and tail-wheel fork detail only at LOD0.
- **Nacelle fronts (Ju 88)**: flat annular face. Recess the radiator core, thin the
  cowl lip, enlarge the spinner cone.
- **Exhausts**: stubs too short/recessed; make six distinct ejector stacks per side
  visible in profile (Spitfire/Bf 109/P-51D).
- **Scoops/baths**: boxy boxes hanging below the wing; make them flush wedges with a
  rounded intake lip (Spitfire radiator/oil cooler, P-51D belly scoop is already close).
- **Paint/UV**: hard-edged random blotch camo and a straight bright underside band;
  keep the atlas/pack and adjust the generated masks, not the UV layout, unless the
  geometry needs new UV islands.

## Budgets and constraints

- LOD0 target ≤ ~22k tris (`--max-tris` guard is 60k for accidental blowups); current
  11.5k–15.7k. LOD1 starts at 140 m, LOD2 at 500 m; the gallery shows LOD0.
- Simulation core and determinism are untouched; no allocations work is relevant here.
- Keep the bake workflow (`bake_detail_normal`, `bake_ao`, `attach_occlusion`) and the
  exporter metadata (`aircraft_id`, `display_name`, `frame`).
- Reference photos stay out of git; log licences in `docs/art/aircraft-references.md`.

## Commit

One logical change per commit on a feature branch, e.g.
`art: Bf 109 continuous fin/rudder and rounded tips`. Include the rebuilt
GLB/LODs/`.blend`/textures, the refreshed review sheets and snapshots, and the spec/
register updates. State the validator result, tri count and takeoff-test result in the
commit body.
