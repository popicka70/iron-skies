# Phase 3 Tier 1 Axis fighters — IL-2 geometry polish (2026-12-11)

Wave 2, lane 2A of the [IL-2 cockpit reference study](../../../research/il2-bos-cockpit-reference-study.md)
(§4 Phase 3, spec 0016). Branch `feature/0016-cockpit-polish-axis-t1`, base `e7e5ac32`.
Scope: `bf109-g6`, `bf109-k4`, `fw190-a8`, `fw190-d9` cockpit builders and their GLBs only.

The IL-2 *Great Battles* screenshots used for the side-by-side review are proprietary. They stay
local under `reference-photos/il2-bos-cockpits/` and none of them is copied here. All geometry
is original procedural project art (ADR-0015).

## Captures

In-engine, 1280×720, cockpit camera with locked look and an isolated Godot profile, from
`--air-start`. Day is `--sun-elevation 45`, night is `--sun-elevation -10`. Port/starboard shots
use `--look-yaw ±0.95 --look-pitch -0.45`. The before shots were taken after a
`godot --headless --import` of `HEAD` (`e7e5ac32`). The after shots were taken after the rebuild
and another reimport.

| Aircraft | Day | Night | Port | Starboard |
| --- | --- | --- | --- | --- |
| `bf109-g6` | [before](before-bf109-g6-day.jpg) / [after](after-bf109-g6-day.jpg) | [before](before-bf109-g6-night.jpg) / [after](after-bf109-g6-night.jpg) | [before](before-bf109-g6-left.jpg) / [after](after-bf109-g6-left.jpg) | [before](before-bf109-g6-right.jpg) / [after](after-bf109-g6-right.jpg) |
| `bf109-k4` | [before](before-bf109-k4-day.jpg) / [after](after-bf109-k4-day.jpg) | [before](before-bf109-k4-night.jpg) / [after](after-bf109-k4-night.jpg) | [before](before-bf109-k4-left.jpg) / [after](after-bf109-k4-left.jpg) | [before](before-bf109-k4-right.jpg) / [after](after-bf109-k4-right.jpg) |
| `fw190-a8` | [before](before-fw190-a8-day.jpg) / [after](after-fw190-a8-day.jpg) | [before](before-fw190-a8-night.jpg) / [after](after-fw190-a8-night.jpg) | [before](before-fw190-a8-left.jpg) / [after](after-fw190-a8-left.jpg) | [before](before-fw190-a8-right.jpg) / [after](after-fw190-a8-right.jpg) |
| `fw190-d9` | [before](before-fw190-d9-day.jpg) / [after](after-fw190-d9-day.jpg) | [before](before-fw190-d9-night.jpg) / [after](after-fw190-d9-night.jpg) | [before](before-fw190-d9-left.jpg) / [after](after-fw190-d9-left.jpg) | [before](before-fw190-d9-right.jpg) / [after](after-fw190-d9-right.jpg) |

There are two after-only detail shots, each with `--look-pitch -0.80`:

* [`after-bf109-g6-detail-port.jpg`](after-bf109-g6-detail-port.jpg) (`--look-yaw 1.25`): the
  knurled trim and flap wheels, the relocated HÖHENFLOSSE placard, and the clipped wall looms.
* [`after-fw190-a8-detail-starboard.jpg`](after-fw190-a8-detail-starboard.jpg)
  (`--look-yaw -1.25`): the knurled hood-crank wheel, the corrugated oxygen hose and the console
  loom.

## What changed

The new helpers live in `tools/blender/build_bf109_cockpit.py` under "Phase 3 polish helpers".
The K-4 and both Fw 190 builders import them from there. Each helper builds a closed manifold,
so `mesh_object()`'s normal recalculation stays unambiguous. The helpers are `lathe`,
`sweep_closed`, `smooth_path`, `padded_roll`, `corrugated_hose`, `knurled_handwheel`,
`pull_handle`, `cable_loom`, `rounded_strut`, `hex_bolt` and `bezel_code_ring`.

### All four types

* **Recessed bezels.** There is a new 9-step lathe profile with a back flange, a rounded
  shoulder, a flat face band, a crest and a chamfered inner lip. The dial sits 10.5 mm behind the
  crest. Steel wear shows only on the crest and the inner lip; the rest of the bezel is matte
  black. The 4 slotted mounting screws used to sit underneath the bezel and could not be seen.
  They now sit in the corners of the square flange.
* **Luftwaffe colour code.** Engine dials carry a raised painted band on the bezel face,
  following `LUFTWAFFE_BEZEL_CODE`:
  * yellow: fuel and fuel pressure;
  * blue: oxygen;
  * red: boost, RPM and prop pitch;
  * green: coolant;
  * brown primer: oil.

  The blind-flying flanges are now matte black instead of the rust-brown primer squares.
* **Revi 16 B.**
  * The casting has rounder 4-segment edges.
  * The sun filter is folded back almost flat (≈9°). Its frame is ≈2.3 mm instead of 4–4.5 mm,
    and it has a ≈1.8 mm hinge with three knuckles. It now reads as a thin sliver above the
    combiner instead of a framed slab.
  * On the Bf 109s only, the offset swing arm is slimmer: 7 mm and smoothed, where it was
    11 mm. The pivot is smaller and the clamp thumbwheel is now knurled.
* **Headrests.** The box is replaced by a sculpted superellipsoid cushion with a piped welt and
  saddle-stitch seams that follow the crown.
* **Pull handles.** There is a new black primer-pump T-handle on the port lower panel and a red
  fuel shut-off pull on the starboard side.
* **Hoses and looms.**
  * The oxygen breathing hose is now a corrugated hose: a rippled section with end clamps.
  * The loose wire tubes are replaced by clipped multi-strand looms with P-clips.
  * Bf 109: the looms run along the port and starboard sill ribs.
  * Fw 190: the looms run along the inboard faces of both consoles.

### Bf 109 G-6 / K-4

* **Triangular windscreen corner gussets.** Each has 3 hex bolts with washers and sits wholly
  ahead of the y = 0.330 hood seam. On the G-6 this removes the gate's `skin_penetration`
  defect, a 20 mm overhang of the old square plate.
* **Trim and flap handwheels.** The rims are now knurled grip rims with one tooth per ≈5 mm,
  replacing the 24 rubber "flute" discs. They also have a steel hub cap.
* **Trim placard (fleet card audit note).** HÖHENFLOSSE was hidden behind the canopy-latch
  bracket. It moves aft to y = −0.150, z = 0.350, between the wall stiffeners and clear of the
  longerons. It is now readable from the eye; see the port detail shot.
* **Revi crash pad.** The block is replaced by a stitched, welted padded roll.
* **Fuel sight line.** The Kraftstoff-Schauglas is slimmer (7.8 mm glass, 5.6 mm fuel column)
  and follows a smoothed path. The glass is tinted, so the amber fuel reads where it used to
  look like a white pole.

### Fw 190 A-8 / D-9

* **Tan crash-pad arch** (IL-2 Pillar 1). The thin 10 mm brow tube is replaced by a plump
  stitched roll around the upper panel: 34 mm × 24 mm section, side welts, double crown stitch
  and tapered sewn ends. It uses `Fw190TanHide`, a name chosen to avoid the shared dark-brown
  `*Leather` finish. Its placement:
  * the top runs inside the Revi casting;
  * in the pilot's view it stays above the SZKK title plate;
  * its legs clear the Altitude and RPM bezels.

  Because the arch is now the forehead pad, the separate Revi pad block is removed. The
  REVI 16 B plate moves up above the arch.
* **Windscreen struts.** The bevelled box strips (shoulder struts, and the A-8 lower braces) are
  replaced by soft rounded pressed members with domed rivet rows.
* **Hood crank.** The canopy hand-crank disc is now a knurled spoked handwheel.

## Verification

| Check | bf109-g6 | bf109-k4 | fw190-a8 | fw190-d9 |
| --- | --- | --- | --- | --- |
| `audit_cards()` | 67 cards, **0 problems** | 70, **0** | 61, **0** | 63, **0** |
| `check_cockpit_geometry.py` defects, before → after | 3 → **2** | 2 → 2 | 18 → 18 | 11 → 11 |
| New defects (part-by-part diff) | none (gusset removed) | none | none | none |
| Triangles, before → after | 83,582 → 109,858 | 81,069 → 107,817 | 75,732 → 98,448 | 78,116 → 99,916 |
| Surfaces | 52 → 53 | 54 → 55 | 50 → 51 | 51 → 52 |
| GLB size, MB | 9.33 → 10.83 | 9.92 → 11.43 | 8.62 → 9.99 | 9.13 → 10.45 |
| `cockpit_smoke_test.sh` | pass | pass | pass | pass |

* **Remaining gate failures.** They are all pre-existing on `HEAD` and unchanged:
  * the Erla `glazing_fit` measurement;
  * "eye point outside the hood volume";
  * the Fw 190 tub and liner `skin_penetration` failures against the December exterior refits.

  The fleet card audit records the same failures.
* **Budgets.** Triangles stay under the 150k–300k hero budget and the extra surface stays under
  the 80-draw limit.
* **Imports.** Every `*_cockpit.glb.import` keeps `meshes/generate_lods=false` and
  `gltf/embedded_image_handling=2`, followed by `godot --headless --path game --import`.
* **Repo checks.** `python3 tools/check_licenses.py` reports all assets registered, and
  `dotnet test` passes 2620 of 2620.
* **Determinism.** Rebuilding the HEAD builders before any edit reproduced the committed GLBs
  byte-for-byte, so the before/after deltas are entirely from this change.

## Not done / follow-ups

* **Exterior frame bars.** The dark Erla and blown-hood frame bars that dominate the forward
  view belong to the exterior `ExteriorStatic` LOD0. This lane does not own them.
* **IL-2 G-6/AS tubular corner braces.** These were not added: without a period source for our
  Erla fit they would be guesswork.
* **MW 50 gauge.** The K-4 gauge has no colour band, because no colour convention for it is
  sourced.
* **Fw 190 SZKK title plate.** The plate stays visible only because the arch sits on the panel
  brow. In IL-2 the arch sits further aft and is fatter, which would need the SZKK box and Revi
  mounted lower. That is out of scope here because the needle and ReflectorPane positions are
  bound to `FighterCockpit.cs` and the sight gate.
