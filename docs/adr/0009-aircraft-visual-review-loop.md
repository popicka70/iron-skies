# ADR-0009: In-engine gallery and photo-referenced visual review loop

- **Status:** Accepted
- **Date:** 2026-11-28

## Context

The aircraft art passes (specs 0002 and 0003) were reviewed from Blender turntables and
silhouette sheets. When the first in-game gallery captures were taken (spec 0004), the
game showed the **pre-hero-pass** P-51D — framed canopy, 0.42 m vertical gun barrels,
boxed exhausts — while the committed GLBs and the Blender sheets were correct. Godot
serves `game/.godot/imported/*.scn` for a plain `godot --path game` run and does not
reimport rebuilt sources, so a month of art work had never been seen in the engine. The
same review also showed that per-view screenshot launches (`--air-start --screenshot`
with chase flags) were slow and lost their angles to a yaw unit bug, so differences were
being judged from thumbnails.

The project needs a review loop that (a) shows exactly what ships, (b) can photograph any
angle/distance in one run, (c) keeps reference photo licences clean, and (d) makes the
evidence reproducible for later sessions.

## Decision

Adopt the **in-engine gallery as the authoritative visual review surface**, with a
photo-referenced, evidence-linked review process:

1. **Gallery scene** (`scenes/Gallery.tscn`, `scripts/Gallery.cs`, menu entry and
   `--gallery`) shows every aircraft on an apron with a nine-view preset list,
   right-mouse orbit, wheel/slider zoom and per-view snapshot capture.
2. **Batch snapshots** (`--gallery-shot-all`, driven by
   `tools/capture_aircraft_snapshots.sh`) render all aircraft × views in one run into
   `docs/media/aircraft/snapshots/`; those JPEGs are committed review artefacts.
3. **Mandatory reimport.** Any in-engine visual claim must be preceded by
   `godot --headless --path game --import`. The capture script enforces it; the rule is
   also recorded in `AGENTS.md` and the review skill.
4. **Licence-filtered references.** Photos are downloaded with
   `tools/fetch_reference_photos.py`, kept in git-ignored `reference-photos/<id>/` with a
   `manifest.json`, and logged in `docs/art/aircraft-references.md`. Only CC0, CC BY,
   CC BY-SA, public domain or no-known-restriction sources are accepted.
5. **Differences live in numbered specs.** The current list is
   [`../specs/0005-aircraft-visual-differences.md`](../specs/0005-aircraft-visual-differences.md)
   with severity P0–P2 and per-item evidence (snapshot path + reference filename).
6. **The loop is codified as project skills** for future sessions:
   `.opencode/skills/aircraft-visual-review/` (compare, capture, classify) and
   `.opencode/skills/aircraft-geometry-pass/` (edit builders, validate, bake, reimport,
   verify).

## Alternatives considered

- **Blender turntables only** — rejected: they cannot catch runtime import/material/LOD
  problems and are not what ships; kept as the fast authoring check.
- **`--air-start --screenshot` per view** — rejected: one process per image, angle state
  split between CLI parsing and camera code (the yaw radian bug), and terrain/HUD noise.
  The gallery replaces it.
- **Committing the reference photos** — rejected: licence and size risk; the register +
  manifest keep provenance without redistributing the images.
- **Letting CI catch visual regressions** — not adopted: CI has no GPU; the loop stays a
  local/reviewer step, enforced by the script and the skill checklist.
- **A custom in-engine turntable renderer** — rejected: the gallery already uses the
  shipping `AircraftVisual`, which is the point.

## Consequences

- Every art change now has a two-stage check: Blender sheets for shape iteration, then a
  reimported in-engine capture for acceptance. The stale-cache failure mode is named in
  the docs and the capture script.
- Snapshot images and review sheets are part of the repo history (~2 MB per batch);
  terrain bundles remain git-ignored.
- The difference list is an ordered backlog, not a redesign: fixes stay procedural lofts
  within the existing triangle budgets and contract nodes.
- Future sessions should load the two skills before touching aircraft art; the skills and
  this ADR are the durable hand-off, the specs carry the current state.
