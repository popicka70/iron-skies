# 0005 — Aircraft accuracy round 2: differences against the references

**Status:** superseded by [0006](0006-blueprint-driven-aircraft.md)
**Updated:** 2026-11-28
**Area:** rendering, art, tools

## Goal

Record, from evidence, where the four shipped aircraft still differ from their
historical counterparts, and turn that into an ordered, per-aircraft fix list for the
next geometry pass. The comparison uses the in-engine gallery snapshots (spec 0004)
against the licence-cleared reference photos in the git-ignored `reference-photos/`
tree, so every item can be re-checked without leaving the repo.

## Current state

- The gallery (`scenes/Gallery.tscn`, `scripts/Gallery.cs`) renders every aircraft on an
  apron with a 9-view preset list, right-mouse orbit, wheel/`--gallery-distance` zoom and
  a `--gallery-shot-all` batch mode.
- Snapshot set: `docs/media/aircraft/snapshots/<aircraft>/{front,rear,port-side,
  starboard-side,top,front-3-4-high,rear-3-4-high,front-3-4-low,rear-3-4-low}.jpg`
  (36 images, regenerated 2026-11-28).
- References: `reference-photos/<aircraft>/` with `manifest.json` provenance; the
  photo-level notes live in `docs/art/aircraft-references.md`.
- The loop is codified: [`../adr/0009-aircraft-visual-review-loop.md`](../adr/0009-aircraft-visual-review-loop.md)
  and the project skills `.opencode/skills/aircraft-visual-review/` (capture + compare)
  and `.opencode/skills/aircraft-geometry-pass/` (build + validate + reimport). Load
  them before starting a fix; they contain the exact commands and recurring defects.
- **Pipeline finding:** Godot caches imported GLBs under `game/.godot/imported/`. A plain
  `godot --path game` run does not reimport rebuilt sources, so until 2026-11-28 the game
  showed the *pre-hero-pass* P-51D (framed canopy, 0.42 m vertical gun barrels, boxed
  exhausts) even though the hero pass had shipped. All four aircraft had imports older
  than their GLBs. `tools/capture_aircraft_snapshots.sh` now runs
  `godot --headless --path game --import` first; CI and exports import through the
  editor/export path, so packaged builds were not affected.
- Known good after reimport: P-51D frameless bubble hood, six angled exhaust stubs, belly
  scoop, dorsal fillet; Spitfire ejector stubs, chin intake, radiator/oil-cooler baths;
  Bf 109 chin bath, MG 131/MG 151 bulges; Ju 88 annular radiator faces, stepped
  greenhouse, Bola gondola, nacelle gear.

## Requirements and constraints

- Geometry stays procedural Blender lofts (`tools/blender/build_*.py`), LOD0 ≤ ~22k tris,
  same contract nodes (`Rudder`, `Elevator*`, `Gear*`, `Canopy`, …).
- No new licences; fixes use the existing photo set. Photos stay git-ignored.
- Determinism and the sim are untouched. Rebuild + rebake + validate after each change.
- Keep the current 832 m takeoff baseline and the fleet tri budget.

## Differences (evidence: snapshot vs reference)

Severity: **P0** = reads as an error at normal viewing distance; **P1** = recognisably
wrong shape; **P2** = detail/dress-level.

### Shared across the fleet

1. **P0 — rudder is a separate flat plate, not a continuation of the fin.** In every
   builder the fin is a lofted airfoil whose trailing edge stops short, and the rudder is
   a constant-thickness (0.07–0.08 m) plate placed aft of it, so the side view shows two
   blades with a slit and mismatched edges. Visible on Spitfire and Bf 109 side views;
   less obvious on the Ju 88 and P-51D. Evidence: `spitfire-mk9/starboard-side.jpg`,
   `bf109-g6/starboard-side.jpg` vs `PH-OUQ_11`, `Messerschmitt_Bf_109_G-6.jpg`
   (line drawing), `Junkers_Ju_88_SA-kuva_50530_.jpg`.
2. **P1 — wingtip and tailplane planforms.** Bf 109 and Ju 88 builders taper linearly to
   a straight-cut tip, which renders as a clipped square tip; the real G-6 and Ju 88 A-4
   have rounded tips. The P-51D is the opposite: its linear/`^0.75` taper plus smoothing
   reads as a fully elliptical tip, while the D-model should be squared with a small
   corner radius. Evidence: `bf109-g6/top.jpg`, `ju88-a4/top.jpg`, `p51d-25/top.jpg`.
3. **P1 — canopy glass is opaque and over-lit.** The baked glass material reads as a
   solid light-blue shell; the cockpit and frame structure are barely visible. The
   Spitfire and Bf 109 hoods also carry too many arch frames + a top spine (Spitfire: six
   arches; real Malcolm hood: windscreen bow, hood rear frame, at most one mid frame).
   Evidence: `spitfire-mk9/front-3-4-high.jpg`, `bf109-g6/starboard-side.jpg` vs
   `PH-OUQ_11`, `Hispano_HA1112_M1L_Buchon…jpg`.
4. **P1 — landing gear is a boxout.** Legs are thick white posts; doors are large flat
   plates (the Spitfire LF Mk IX has **no** main-leg doors); wheels are simple cylinders;
   no oleo/scissor link, brake line or tail-wheel fork. Evidence: all side/low shots vs
   `PH-OUQ_05`, `Duxford…4582855.jpg`.
5. **P2 — paint scheme and weathering.** Hard-edged random blotch camo, a straight and
   very bright underside band, uniform dark panel-line grid and rivets over every surface
   (including fabric/fillet areas). Generic roundels/Balkenkreuz only; no codes/serials.
   Reads "sticker-like" next to the references. Evidence: all snapshots vs the silver
   museum airframes and period photos.
6. **P2 — propellers/spinners.** Spitfire and P-51 blades are too broad at the tip;
   spinners are oversized rounded cones (Spitfire especially) and the Ju 88 spinners are
   too small inside the annular cowls. Evidence: front/3-4 shots vs reference nose shots.
7. **P2 — exhausts.** Stubs are short and recessed; in side views they read as a dark bar
   or slots rather than six distinct ejector stacks. Evidence: nose crops vs
   `PH-OUQ_11`, `Hispano_HA1112…`.

### Supermarine Spitfire LF Mk IX

Resolved in the 2026-11-28 accuracy pass; evidence is the regenerated
`snapshots/spitfire-mk9/` set and `spitfire-mk9-silhouette.jpg`, compared with
`PH-OUQ_05/11/14/15/16` and `Kbely_museum_spitfire_310.jpg`.

1. **P0 — fixed:** fin/rudder now share two exact hinge points per station of one airfoil;
   the slit and flat plate are gone and the upper outline is rounded.
2. **P1 — fixed:** the 2.51 m glazed teardrop is now a 1.84 m Malcolm hood with three
   bows, no top spine and a solid aft fairing; glass alpha is 0.28 rather than 0.55.
3. **P1 — fixed:** slimmer pointed spinner with a cowl-matched base; propeller tips taper
   to 0.09 m chord instead of the former broad 0.22 m.
4. **P1 — fixed:** main-leg door plates removed; legs slimmed, separate oleos, torque
   scissors, brake lines, detailed hubs and tailwheel forks added.
5. **P2 — fixed:** radiator/oil-cooler baths use deeper-cornered, tapered wedge lofts;
   maximum radiator depth is reduced by 0.065 m and the rear washes out into the wing.
6. **P2 — fixed:** wingtip cap reduced from 0.28 m to 0.015 m at the unchanged exact
   11.23 m span; tailplane tips close to 0.012 m.
7. **P2 — fixed:** tailplane raised 0.06 m and thickness ratio reduced from 0.085 to
   0.065; fin/rudder outline rounded as in item 1.

### Messerschmitt Bf 109 G-6

1. **P0** fin/rudder slit (shared item 1); the rudder horn/outline is also missing.
2. **P1** squared wingtips and tailplane tips; the G-6 is rounded.
3. **P1** Erla hood is too long and carries too many transverse frames; windscreen too
   upright; rear fairing too tall/stepped.
4. **P1** gear doors are oversized flat plates; legs too thick; wheel size wrong relative
   to the reference.
5. **P1** spinner too long/pointed for the DB 605 installation.
6. **P2** exhaust stacks need six distinct ejector stubs (currently a recessed strip).
7. **P2** supercharger intake is a box; should be a rounded scoop; tailwheel needs a fork.

### Junkers Ju 88 A-4

1. **P0** fin/rudder slit (shared item 1).
2. **P1** wingtips/tailplane tips squared; the A-4 is rounded.
3. **P1** Bola gondola: currently a white bulbous pod under the nose with a round hole;
   should be a deeper, darker streamlined gondola with a stepped glazed lower front and a
   rear fairing, blended into the nose glazing.
4. **P1** canopy glazing: frames too thin/faint and glass too bright; the greenhouse needs
   darker glass and clearly stepped frame bars (it currently reads as a white blister
   from mid distance).
5. **P1** nacelle fronts: flat annular faces; need a recessed radiator core, a rounded
   cowl lip and a larger spinner cone.
6. **P2** dive brakes still read as dark slabs under the inner wings; make them flush
   pads or remove (A-4 airframes often flew without them).
7. **P2** nacelle/wing-root junction shows a step and the antenna mast is too tall/thin.
8. **P2** nacelle gear lacks bay doors; wheels are small relative to the 1.0 m reference.

### North American P-51D-25

1. **P1** wingtips too rounded; the D-model tip is squared with a small radius.
2. **P1** tailplane is a rounded oval; the real unit is tapered with squared tips.
3. **P1** windscreen frame too thick and the hood sits on a visible plinth; the bubble
   should flow into the spine.
4. **P2** fin shape: too pointed at the top, rudder trailing edge too straight; the dorsal
   fillet is a constant-thickness slab (should be an airfoil).
5. **P2** spinner is chrome and very rounded; blades could use more tip taper.
6. **P2** belly scoop outlet/flap shape; gun-port and exhaust detail is otherwise good.

## Plan

0. [x] Tooling and method: gallery, batch capture with mandatory reimport, reference
       register, difference rubric and the two project skills. *(done 2026-11-28)*
1. [ ] Shared: rebuild the fin/rudder as one continuous airfoil (fin loft ending on the
       hinge line, rudder sharing it and thickening smoothly) in all four builders.
2. [ ] Bf 109 + Ju 88: rounded wingtips and tailplane tips; P-51D: squared tips.
3. [ ] Canopies: Spitfire short Malcolm hood with solid aft fairing; Bf 109 shorter Erla
       hood with fewer frames; Ju 88 darker greenhouse with stepped frames; clear glass
       material shared by all four (alpha + interior visibility).
4. [ ] Landing gear: Spitfire doorless legs; Bf 109 slim legs/smaller doors; Ju 88 nacelle
       bay doors; common wheel/oleo/tailwheel detail pass.
5. [x] Spitfire accuracy pass: continuous fin/rudder, rounded wing and tailplane tips,
       short Malcolm hood with solid aft fairing and clearer glass, doorless detailed
       gear, slimmer spinner, and wing-following radiator/oil-cooler baths. LOD0 is
       16,192 triangles; span 11.23 m and length 9.47 m are exact. *(2026-11-28)*
6. [ ] Ju 88: Bola gondola and nacelle cowl/spinner; flush dive brakes.
7. [ ] P-51D: windscreen/fillet/rudder outline polish.
8. [ ] Paint/weathering pass: scheme-accurate demarcation, panel-line placement, exhaust
       staining; keep the generic markings.
9. [ ] Rebuild LODs + bakes, validate, re-run the gallery batch, update this spec's
       evidence and `docs/art/aircraft-references.md`.

## Acceptance and verification

- `godot --headless --path game --import` then
  `godot --path game -- --gallery --gallery-shot-all /tmp/shots` renders 36 fresh images
  with no blank frames.
- Per aircraft: `blender --background --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/<id>/model/<id>_lod0.glb --id <id> --span <s> --length <l>`
  → OK, no missing contract nodes, tris ≤ ~22k.
- `dotnet test` 115/115, `dotnet build game/IronSkies.Game.csproj`,
  `python3 tools/check_licenses.py`, takeoff test ~832 m.
- Visual check: the fin/rudder junction is a single continuous outline in side view; tips
  match the reference planform; canopy framing matches the type.
- Spitfire pass verified 2026-11-28: validator OK (16,192 tris, no warnings), 115/115
  tests, clean game build and licence check, 36 fresh non-blank snapshots, takeoff 832 m.

## Risks / decisions

- These are still procedural lofts; the fixes target silhouette and read-at-distance
  errors, not photogrammetry.
- The import-cache trap is a workflow risk: any art change must be reimported before
  in-engine review. The capture script enforces it; a CI visual check is out of scope.
- Rounded tips cost a few hundred triangles; the budget has room (11.5k–16.2k after the
  Spitfire pass).
- Paint work is baked into the atlas; re-bakes are minutes per aircraft.
- The Spitfire pass reduces shipped model/texture size by 0.416 MiB (6.430 → 6.014 MiB
  across LOD0/1/2 and the normal/AO maps), despite the added gear detail.

## Remaining work

Steps 1–4 and 6–9 above, in order. The Spitfire portion of steps 1, 3 and 4 is complete;
the other three airframes still need those shared fixes. Step 5 is complete. The gallery,
camera fix and snapshot pipeline are complete (spec 0004).

## Changelog

- 2026-11-28 — superseded by spec 0006 / ADR-0010: a CC0 3-view showed the "resolved"
  Spitfire still scored side IoU 0.786 / top 0.621 (wing root 1.3 m aft, symmetric
  cigar fuselage, misplaced tailplane). Primary shapes now loft from drawings and are
  scored; the detail items above remain valid inputs for the 0006 passes.

- 2026-11-28 — spec created from the first gallery snapshot review; recorded the stale
  import-cache finding and the per-aircraft difference list.
- 2026-11-28 — Spitfire geometry pass completed; all seven Spitfire differences resolved,
  with a public-domain Malcolm-hood reference, rebuilt LODs/bakes and fresh gallery shots.
