# ADR-0010: Blueprint-driven aircraft geometry, silhouette scoring and data-authored paint

- **Status:** Accepted
- **Date:** 2026-11-28
- **Amends:** [ADR-0009](0009-aircraft-visual-review-loop.md) (the gallery stays the
  acceptance surface; this ADR changes how shapes and paint are produced and judged)

## Context

Specs 0002, 0003 and 0005 iterated the four aircraft by hand-tuning station tables in
the Blender builders and comparing screenshots with photos. Each pass fixed details
(canopy bows, gear, exhausts) but the primary shapes stayed wrong, because nothing
measured them. Against a CC0 3-view the Spitfire LF Mk IX scored a side-view IoU of
0.786 and a top-view IoU of 0.621: the fuselage was a symmetric ±0.5 m cigar around the
thrust line, the wing root sat 1.3 m too far aft, the tail cone was short and the
tailplane was a trapezoid 0.6 m forward of its true position. Photo comparison by an
LLM could not see errors of that size reliably.

Two pipeline defects made the models look worse than their geometry:

- every exterior object was smart-projected into the full 0..1 UV square while all of
  them shared one albedo/normal/AO image, so fuselage and control surfaces showed
  random pieces of the wing's panel lines and AO;
- the camouflage was tileable random noise in UV space, unrelated to the airframe, so
  it could not express a real pattern, demarcation line, band or flash.

## Decision

1. **Drawings are the shape source of truth.** Each aircraft has
   `art/aircraft/<id>/blueprint.json` naming a public-domain or CC0 3-view (kept in the
   git-ignored `reference-photos/<id>/blueprints/`), the view crops, orientation and
   the dimensions used for scale, plus optional `stretch` edits for sub-type
   differences (e.g. Mk V drawing → Mk IX nose). `tools/blueprint_extract.py`
   flood-fills each view into a metric silhouette and writes the committed
   `art/aircraft/<id>/profiles.json` (side top/bottom per station, side runs per
   height, plan half-width per station, leading/trailing edges per span station).
2. **Builders loft from profiles.** `tools/blender/aircraft_blueprint.py` maps the
   profiles into the model frame with two numbers per aircraft (spinner-tip Y and
   thrust-line Z, chosen so the fixed cockpit eye point and the sim gear contacts
   still fit) and provides fuselage curves with bridged windows, planforms and fin
   outlines. Hand-typed outline tables are not used for primary shapes any more.
3. **Shape changes are accepted by numbers.** `tools/blueprint_score.py` renders the
   shipped LOD0 orthographically and reports side/top IoU and outline error against
   the drawing, with an overlay image. Target: IoU ≥ 0.93 in side and top view
   (≥ 0.90 when only a low-resolution drawing exists), no systematic offset in the
   overlay. Gallery snapshots remain the acceptance check for everything a
   silhouette cannot show.
4. **Paint is data.** `art/aircraft/<id>/scheme.json` holds the scheme as smooth
   vector shapes in plan (upper/lower) and side (port/starboard) projections in model
   metres. `tools/textures/gen_paint_scheme.py` rasterises it;
   `tools/blender/aircraft_paint.py` unwraps all textured airframe meshes into **one**
   packed atlas, bakes panel-line normals and AO from joined proxies, and bakes the
   projected scheme into the albedo.
5. **Licences for traced data.** Only CC0/public-domain drawings may be traced into
   profiles, because the models ship as CC BY 4.0. CC BY-SA drawings and photos stay
   visual references. A builder that has to fall back to a CC BY-SA drawing marks
   `licence_flag` in its blueprint.json and needs an explicit owner decision.
   Decided 2026-11-28: the Bf 109 G-6 is traced from B. Huber's CC BY-SA 2.0 de
   3-view (no PD/CC0 alternative exists) and ships as CC BY-SA 4.0
   (`game/assets/aircraft/bf109-g6/LICENSE`); the other aircraft stay CC BY 4.0.

## Alternatives considered

- **Keep hand-tuned lofts with photo review** — rejected: four passes did not fix
  primary shapes; errors of 0.5–1.3 m survived because nothing measured them.
- **Import third-party CC BY models (e.g. Sketchfab)** — rejected for now: quality,
  topology and licence provenance vary per model, they break the contract-node and
  budget conventions, and `game/assets/aircraft/LICENSE` promises original geometry.
  Remains an option per aircraft if a clean CC0/CC BY model exists.
- **Manual modelling by an artist in Blender** — best quality, not available; the
  profile data and scores make a later artist hand-off easier, not harder.
- **Photogrammetry / fitting to photos** — rejected: perspective, unknown camera
  parameters and museum airframes' non-standard details make it unreliable.
- **Hand-painted UV textures** — rejected: not reproducible by builders and lost on
  every re-unwrap; world-space projection survives geometry changes.

## Consequences

- Primary shapes are only as good as the drawing; drawing errors (Marek Cel's Mk Vb is
  ~4 % long against the published 9.12 m) are handled by scaling to the published
  dimensions and documented in blueprint.json.
- The model frame is still anchored to the sim (eye at 0.72 m above the CoG, gear
  contacts in aircraft.json). Where real geometry disagrees with those numbers (the
  Spitfire's main wheels sit ~0.85 m aft of their real position relative to the
  cockpit), the mismatch is recorded in the spec instead of bending the shape.
- LOD0 GLBs grow because the 4K normal map now covers the whole airframe (Spitfire
  4.1 → 11 MB); AO is baked at 2K and denoised to compensate.
- Builders take ~1–3 minutes (CPU bakes); a full rebuild of four aircraft is
  ~10 minutes.
