---
name: aircraft-visual-review
description: Compare the in-game aircraft models against the reference photos and produce an evidence-based difference list. Use when reviewing aircraft visual fidelity, validating an art/geometry pass, regenerating the review snapshots, or updating spec 0005. Covers the mandatory Godot reimport, the gallery batch capture, crop/measurement method and the severity rubric.
---

# Aircraft visual review

You are reviewing the four shipped airframes (Spitfire LF Mk IX, Bf 109 G-6, Ju 88 A-4,
P-51D-25) against licence-cleared reference photos. The output is a prioritised,
evidence-linked difference list — not opinions. Current work:
[`docs/specs/0006-blueprint-driven-aircraft.md`](../../../docs/specs/0006-blueprint-driven-aircraft.md)
(older list: spec 0005). **Measure silhouettes before judging photos:**
`python3 tools/blueprint_score.py --aircraft <id>` gives side/top IoU and an overlay
against the CC0/PD drawing; a screenshot review cannot see 0.5 m errors reliably.
Fix loop: `aircraft-geometry-pass` skill.

## Hard rules

1. **Reimport before any in-engine claim.** Godot serves cached imports for a plain
   `godot --path game` run. A rebuilt GLB without
   `godot --headless --path game --import` renders the previous geometry. This exact trap
   made the whole hero pass invisible in-game (ADR-0009).
2. **Reference photos and drawings never enter git.** They live in git-ignored
   `reference-photos/aircraft/<id>/{blueprints,exterior,cockpit,details}/` (or
   `$IRON_SKIES_REFERENCE_DIR`) with a `manifest.json` (URL + licence). Only measurements
   and observations go into the repo. Use `tools/fetch_reference_photos.py` for new photos;
   allow only CC0, CC BY, CC BY-SA, public domain or "no known copyright restrictions".
3. **Compare like with like.** Use the gallery's standard views (or matched custom
   yaw/pitch/distance) against a reference photo at a similar angle. Perspective,
   lens distortion, museum vs wartime configuration and lighting differences are not
   model errors. State the reference photo filename with every finding.
4. **Never change physics, tests or contract nodes to make a review pass.**

## Capture the snapshots

```bash
# One run, all aircraft, all nine views -> docs/media/aircraft/snapshots/ (JPEG)
./tools/capture_aircraft_snapshots.sh
```

The script runs the reimport itself, drives `--gallery-shot-all` and downsizes the PNGs
to the committed JPEG set. It needs a graphical session (it renders for real).

Interactive: **Menu → Aircraft Gallery**, or `godot --path game -- --gallery`.
Right-mouse drag orbits, wheel/slider zooms, `S` snapshots, `Esc` returns to the menu.

Scripted single views (use these for close-ups; UI is hidden by default):

```bash
export XDG_DATA_HOME="$PWD/build/gates/xdg"   # never the settings of the owner
godot --headless --path game --import                     # always first after a rebuild
flock /tmp/iron-skies-gpu.lock godot --path game -- --gallery --gallery-aircraft p51d-25 \
  --gallery-yaw 120 --gallery-pitch 25 --gallery-distance 7 \
  --gallery-shot /tmp/p51_close.png
# --gallery-view "Front 3/4 high" selects a preset; --gallery-keep-ui shows the UI.
```

Yaw is degrees from dead astern (0 rear, 180 nose-on, 90 starboard, 270 port); pitch is
degrees, clamped −12…85; distance in metres, clamped 4…80.

## Compare

1. Pick the snapshot view that matches the reference (side for profile, front for
   intake/spinner/gear track, top for planform, low 3/4 for scoop/gondola).
2. Crop and scale with Pillow to inspect details (canopy frames, fin/rudder junction,
   wingtips, exhausts, intakes, gear):
   ```python
   from PIL import Image
   im = Image.open(src); w, h = im.size
   im.crop((int(0.3*w), int(0.25*h), int(0.7*w), int(0.7*h))).resize((1280, 720)).save(out)
   ```
   Work from the crop, not the thumbnail: 1600×900 full-frame shots hide 2–5 cm errors.
3. Measure where possible: span/length from the silhouette sheets
   (`docs/media/aircraft/<id>-silhouette.jpg`), or known dimensions (wheel diameter,
   exhaust pitch, canopy length, radiator depth). A measurement beats "looks off".
4. Check the silhouette/planform separately from the detail: tips, fin, tailplane,
   canopy footprint, nacelle outline.
5. Classify severity:
   - **P0** — reads as an error at normal chase distance (e.g. split fin/rudder).
   - **P1** — recognisably the wrong shape (squared vs round tips, over-framed hood).
   - **P2** — detail/dress level (exhaust stubs, gear doors, paint demarcation).

## What the standard pictures do not show

The snapshots show a still aircraft, LOD0, offline. On 2026-12-30 the owner found five defects that no review had
reported: four in states without a snapshot, and one pair of cockpit wheels on two shafts instead of one. A fleet
review also covers:

| State | Look | Measure |
| --- | --- | --- |
| Parts in operation: flaps, gear, ailerons | `--gallery-gear <0..1>`, `--gallery-aileron <-1..1>`; flaps only in flight | `tools/check_flap_kinematics.py`, `tools/check_flap_protrusions.py`, `tools/blender/audit_gear.py` |
| Controls on one shaft or linkage | the control group next to its reference photo | `tests/python/test_bf109_handwheels.py` as the pattern |
| New or edited cockpit & exterior canopy | live cockpit camera view + exterior side/3/4 crop (checks pilot eye & floating plates) | `HullSkinModelTests`, `tools/measure_windscreen_geometry.py --check`, `tools/blender/check_cockpit_geometry.py -- --aircraft <id>` |
| Far away with the engine running (LOD1, LOD2) | another aircraft beyond 140 m, not the gallery | `FleetExhaustAndPropTests`, `tests/python/test_aircraft_model_integrity.py` |
| Online: own cockpit and other aircraft in motion | `tools/online_pacing_bench.sh <dir> --seconds 45` | `RenderPoseModelTests`, `RemotePoseInterpolatorTests` |

A defect that the owner reports gets a check that runs in the gate, covers all aircraft and fails on the old state.

## Where the findings go

- Record every difference in **spec 0005** with: aircraft, severity, symptom, evidence
  (snapshot path + reference filename), and the intended fix. Update `Last updated` and
  the changelog in the same commit.
- Add a photo's provenance to `docs/art/aircraft-references.md` **before** it informs a
  committed asset; log new photo groups in the "Hero pass intake" / "In-engine snapshot
  review" sections.
- New durable workflow decisions → `docs/adr/` (see ADR-0009). Do not create a new
  architecture doc for a review.

## Pitfalls checklist

- [ ] Reimport ran after the last GLB/texture change.
- [ ] Snapshot and reference are roughly the same angle and focal length.
- [ ] Museum airframe differences (bare metal, restored canopy, non-standard gear
      doors) are called out as such, not modelled blindly.
- [ ] The finding is not explainable by LOD switching (LOD1 starts at 140 m; the gallery
      shows LOD0), glass opacity, or the camera framing.
- [ ] The finding is reproducible in a fresh capture, not a one-off blank/black frame
      (batch mode now waits two frames per view).
- [ ] Evidence paths are committed and the photo remains untracked.

## Done

A review is complete when spec 0005 has current evidence for every open item, the
snapshot set was regenerated from the reimported GLBs, and every new claim names its
reference photo.
