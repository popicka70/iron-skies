---
name: aircraft-geometry-pass
description: Fix aircraft geometry, paint and detail in the Iron Skies Blender build scripts. Use when changing an aircraft's shape or paint scheme (spec 0006), rebuilding a LOD0, rebaking textures, or validating an aircraft model. Covers blueprint profiles and silhouette scoring, paint scheme data, builder conventions, contract nodes, the validate/LOD/bake/reimport/gallery loop and budgets.
---

# Aircraft geometry pass

Source of truth for the current work:
[`docs/specs/0006-blueprint-driven-aircraft.md`](../../../docs/specs/0006-blueprint-driven-aircraft.md)
and [ADR-0010](../../../docs/adr/0010-blueprint-driven-aircraft.md). The older detail
list in spec 0005 is still a useful input. Review method: `aircraft-visual-review` skill.

## Shapes come from drawings, not from typed numbers

Primary shapes (fuselage, wing, tailplane, fin/rudder, canopy top line, spinner,
nacelles) loft from `art/aircraft/<id>/profiles.json`, which
`tools/blueprint_extract.py` generates from the CC0/public-domain 3-view named in
`art/aircraft/<id>/blueprint.json`. Use `tools/blender/aircraft_blueprint.py`
(`Blueprint.top_curve/bottom_curve/half_width_curve` with *windows* where the
silhouette belongs to another part, `planform`, `fin_outline`, `Planform`,
`egg_section`). Do not type new outline tables; if the drawing is wrong, fix the
blueprint config (crop, scale, `stretch`) and say why in it. Only CC0/PD drawings may
be traced; CC BY-SA drawings are visual cross-checks.

Every shape change is accepted by numbers first:
`python3 tools/blueprint_score.py --aircraft <id>` → side/top IoU ≥ 0.93 and an overlay
(`build/blueprint/<id>/<id>-overlay-*.png`: red = drawing only, blue = model only)
without systematic offsets. Screenshots come after that.

Each builder fixes the model frame with two numbers: spinner-tip Y and thrust-line Z.
Pick them so the cockpit eye point (0, +0.05, 0.72) sits under the canopy (hood top
~0.15–0.25 m above it) and the wheels stay on the gear contacts in `aircraft.json`.

## Paint is data

`art/aircraft/<id>/scheme.json` holds the scheme as smooth vector shapes in four
projections (plan upper/lower over x,y; side starboard/port over y,z; model metres).
`tools/blender/aircraft_paint.py` packs all textured airframe meshes into **one**
atlas (`split_detail` → `atlas_unwrap`), bakes panel-line normals and AO from joined
proxies, and bakes the projected scheme into the albedo (`bake_paint` → `weather`).
Never unwrap textured objects one by one: they share one image and would overlap.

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
# Put `flock /tmp/iron-skies-blender.lock` before every blender command; a time limit goes behind the lock.
# 0. (re)extract profiles when the blueprint config or drawing changes
python3 tools/blueprint_extract.py --aircraft <id> --profiles

# 1. build LOD0 + rebake normal/AO/paint (1–3 minutes per aircraft)
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/build_<id>.py

# 1b. silhouette score against the drawing (IoU >= 0.93)
python3 tools/blueprint_score.py --aircraft <id>

# 1c. Spec 0136 Stage 2 retractable gear (REQUIRED for any aircraft with art/aircraft/<id>/gear.toml):
#     Keep the Stage 1 base .blend committed in Git LFS, update `base` (sha256) and `base_size` in
#     art/aircraft/<id>/gear.toml to match it, then cut wells/doors/legs before build_lods.py —
#     skipping this wipes Stage 2 gear nodes (e.g. GearRestDoorL/R) on rebuild.
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/build_gear.py -- <id>
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- <id>

# 2. validate span/length/tris and contract nodes
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --id <id> --span <s> --length <l>

# 3. review sheets (turntable + orthographic silhouettes)
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/render_turntable.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --prefix <id> --out docs/media/aircraft
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/render_silhouette.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb \
  --prefix <id> --out docs/media/aircraft --views side,top,front

# 4. LOD1/LOD2 from the same source (after Stage 2 gear is baked into LOD0)
flock /tmp/iron-skies-blender.lock blender --background --threads 6 --python-exit-code 1 --python tools/blender/build_lods.py -- --aircraft <id>

# 5. MANDATORY reimport, then in-engine snapshots
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import
flock /tmp/iron-skies-gpu.lock ./tools/capture_aircraft_snapshots.sh
```

Then compare the new crops against the reference (review skill). Before the pull request, an agent that did
not write the change compares old and new pictures with the reference: do not tell it which is which, or what
you think. Repeat it after the fixes. On the P-51D (spec 0140) two such rounds found a dent, a slit into the
cockpit and a bright chip that every gate had passed. Turn each such defect into a check. Then update
`docs/specs/0005`/`docs/art/aircraft-references.md`, run the repo checks, commit, push.

Repo checks: `dotnet build game/IronSkies.Game.csproj`, `dotnet test`,
`python3 tools/check_licenses.py`,
`XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --takeoff-test` (expect 832 m).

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
- **Paint/UV**: edit `scheme.json` (shapes, demarcation, bands, flashes) and rebuild;
  the bake follows any geometry change. Material colours in builders are *linear*
  (sRGB 42/52/104 roundel blue is linear 0.023/0.034/0.138); scheme colours are sRGB.
- **Primary shape wrong** (fuselage depth, wing position, tail length): check the
  overlay first. Every one of these in the old builders came from typed station
  tables, not from the drawing.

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
