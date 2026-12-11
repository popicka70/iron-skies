# Phase 3 Tier 2 jets and heavy fighters — IL-2 geometry polish (2026-12-11)

Wave 3, lane 3A of the [IL-2 cockpit reference study](../../../research/il2-bos-cockpit-reference-study.md)
(§4 Phase 3, spec 0016). Branch `feature/0016-cockpit-polish-jets-twins`, base `15d8d5ed`.
Scope: the `me262-a1a`, `ar234-b2`, `mosquito-fb6` and `bf110-g4` cockpit builders and GLBs, the
`bf110-g4` tub refit (fleet card audit, *Blocked*), and the `spitfire-mk9` placard findings
(fleet card audit, *Protected cockpits*).

The IL-2 *Great Battles* screenshots used for the side-by-side review are proprietary. They stay
local under `reference-photos/il2-bos-cockpits/` and none of them is copied here. All geometry
and atlas art is original procedural project art (ADR-0015).

## Captures

In-engine, 1280×720, cockpit camera with locked look and an isolated Godot profile, from
`--air-start`. Day is `--sun-elevation 45`, night is `--sun-elevation -10`. Port/starboard shots
use `--look-yaw ±0.95 --look-pitch -0.45`. The before shots were taken after a
`godot --headless --import` of `HEAD` (`15d8d5ed`). The after shots were taken after the rebuild
and another reimport.

| Aircraft | Day | Night | Port | Starboard |
| --- | --- | --- | --- | --- |
| `me262-a1a` | [before](before-me262-a1a-day.jpg) / [after](after-me262-a1a-day.jpg) | [before](before-me262-a1a-night.jpg) / [after](after-me262-a1a-night.jpg) | [before](before-me262-a1a-left.jpg) / [after](after-me262-a1a-left.jpg) | [before](before-me262-a1a-right.jpg) / [after](after-me262-a1a-right.jpg) |
| `ar234-b2` | [before](before-ar234-b2-day.jpg) / [after](after-ar234-b2-day.jpg) | [before](before-ar234-b2-night.jpg) / [after](after-ar234-b2-night.jpg) | [before](before-ar234-b2-left.jpg) / [after](after-ar234-b2-left.jpg) | [before](before-ar234-b2-right.jpg) / [after](after-ar234-b2-right.jpg) |
| `mosquito-fb6` | [before](before-mosquito-fb6-day.jpg) / [after](after-mosquito-fb6-day.jpg) | [before](before-mosquito-fb6-night.jpg) / [after](after-mosquito-fb6-night.jpg) | [before](before-mosquito-fb6-left.jpg) / [after](after-mosquito-fb6-left.jpg) | [before](before-mosquito-fb6-right.jpg) / [after](after-mosquito-fb6-right.jpg) |
| `bf110-g4` | [before](before-bf110-g4-day.jpg) / [after](after-bf110-g4-day.jpg) | [before](before-bf110-g4-night.jpg) / [after](after-bf110-g4-night.jpg) | [before](before-bf110-g4-left.jpg) / [after](after-bf110-g4-left.jpg) | [before](before-bf110-g4-right.jpg) / [after](after-bf110-g4-right.jpg) |
| `spitfire-mk9` | [before](before-spitfire-mk9-day.jpg) / [after](after-spitfire-mk9-day.jpg) | [before](before-spitfire-mk9-night.jpg) / [after](after-spitfire-mk9-night.jpg) | [before](before-spitfire-mk9-left.jpg) / [after](after-spitfire-mk9-left.jpg) | [before](before-spitfire-mk9-right.jpg) / [after](after-spitfire-mk9-right.jpg) |

The Spitfire placards are too small to judge at 1280×720. There are two Blender Workbench close-up
sheets instead. They show `HEAD` on the left and this branch on the right, from the pilot eye,
with flat albedo, back-face culling on and a magenta background:

* [`spitfire-mk9-sidewall-placards.jpg`](spitfire-mk9-sidewall-placards.jpg): THROTTLE / AIRSCREW,
  OXYGEN SUPPLY, V.H.F. TR.1143 and HOOD JETTISON were culled blank plates (wound toward the
  wall) and now read. The GEAR GATE legend ran sideways and is now upright.
* [`spitfire-mk9-panel-placards.jpg`](spitfire-mk9-panel-placards.jpg): the reflector-sight,
  magneto and main fuel cock plates, the oil-pressure strip and the undercarriage indicator
  are at plate aspect.

Two more Workbench sheets show shape only (studio light, untextured), `HEAD` left and this
branch right:

* [`details-me262-ar234-workbench.jpg`](details-me262-ar234-workbench.jpg): Me 262 engine bank
  bezels and Revi, Ar 234 thrust grips, periscope eyepiece and greenhouse node gussets.
* [`details-mosquito-bf110-workbench.jpg`](details-mosquito-bf110-workbench.jpg): Mosquito P.8
  compass, Merlin quadrant and ribs, Bf 110 windscreen arch bends and Revi sun filter.

## What changed

### Shared Tier 2 helpers (`build_me262_cockpit.py`)

The helpers live in `tools/blender/build_me262_cockpit.py` under "Phase 3 Tier 2 polish helpers".
The Ar 234, Mosquito and Bf 110 builders import them from there. They build on the Axis Tier 1
helpers in `build_bf109_cockpit.py`: `lathe`, `padded_roll`, `corrugated_hose`, `cable_loom`,
`bezel_code_ring` and `smooth_path`.

* **`tier2_instrument()`** is now behind every builder's `instrument()`:
  * a recessed 9-step lathe bezel (48 segments, was 28–30), with the dial 10.5 mm behind the
    crest;
  * steel wear only on the crest and the chamfered inner lip;
  * four slotted screws moved into the square flange corners, where they can be seen (they used
    to sit under the bezel at 0.79 r).

  Dial, cover glass, needle and live-node positions are unchanged, so the `FighterCockpit`
  bindings and the needle spin axes are untouched.
* **Luftwaffe colour code** (`TIER2_BEZEL_CODE`), on the Me 262, Ar 234 and Bf 110:
  * red: RPM, exhaust-gas temperature, nozzle position and boost;
  * yellow: fuel contents and fuel pressure;
  * brown: oil;
  * green: coolant;
  * blue: oxygen.

  The rust-brown primer flange squares behind airspeed, altimeter, RPM and boost are now matte
  black: IL-2 shows no primer squares. The Mosquito keeps RAF black bezels with no colour band.
* **Other helpers:** `rivet_polyline` and `dome_rivet` (domed rivets along a frame's inner
  face), `node_gusset` (rounded-square doubler with 4 rivets where a bow meets a rail),
  `hinged_sun_filter` (Revi filter folded nearly flat, 2.3 mm frame, 3-knuckle hinge) and
  `yellow_mushroom_knob`.

### `me262-a1a`

* Engine bank bezels are red (RPM, exhaust-gas temperature, nozzle) and yellow (fuel contents
  and pressure), as in IL-2 `me262-a1a/01`. The oil-pressure gauge is brown.
* **Coaming and Revi.** The plain coaming tube is replaced by a stitched, welted leather roll.
  The Revi forehead pad changes from a box to a stitched roll. The sun filter now has a slim
  frame and a hinge (it was a 3.8 mm framed slab).
* **Fasteners.** Domed rivet rows run along all four inner canopy bows between the existing
  screws, and along both armoured-windscreen posts.
* **Hoses and looms.** The oxygen hose is now a true corrugated hose with end clamps (it was a
  tube with 14 stacked discs). Clipped 4-strand looms run along the inboard faces of both
  consoles.

### `ar234-b2`

* **Greenhouse.** Domed rivets run along every bow and rail inner flange, and 24 rounded node
  gussets with 4 rivets each sit where the mid and upper rails cross the bows. The rings were
  already 33-point samples of the exterior glass, so no arch re-sampling was needed.
* **Twin Jumo quadrant.** The black barrel grips with red caps are replaced by yellow
  mushroom-cap thrust grips on steel collars, after IL-2 `ar234-b2/02`.
* **RF 2C periscope.** The prism housing has rounder edges, and there is a new knurled focus
  ring on the barrel, a steel eyepiece bezel and a flared rubber eyecup (it was a flat disc).
* **Sidewalls.** Two riveted longitudinal stringers per side tie the five frame ribs together.
* Engine and fuel bezels carry the colour code.

### `mosquito-fb6`

* **Coaming.** The plain coaming tube is replaced by a stitched, welted leather roll.
* **Wooden side frames.** The laminated birch ribs have a soft rectangular section (they were
  round tubes), with a plywood corner fillet at each rib foot. Rib vertices are clamped 3 mm
  inside the skin where the hull pinches in at the lip.
* **Type P.8 compass.** The compass hangs under the pilot's side of the panel, as in IL-2
  `mosquito-fb6/01`. It has a black bowl, a knurled grid ring with a lubber mark, red and white
  grid wires and a glass top. The glass joins the gauge-glazing batch, so there is no extra
  surface.
* **Merlin quadrant.** The housing is rounder, and the throttle grips are moulded, waisted
  Bakelite grips on steel ferrules.

### `bf110-g4`

* **Tub refit (fleet card audit, *Blocked*).** The 2026-12-10 exterior has a sill ledge: the
  skin half-width drops by more than 20 mm within a few mm of z, just under the canopy rail.
  `tub_half_ring()` sampled the skin at one height, so the solidified shell crossed the ledge
  (3.32 mm at y = 0.781, z = 0.639). The tub now samples a ±15 mm z window and keeps the
  narrowest width. The builder's exterior check reports 0 vertices, and the card fixes from the
  fleet audit now ship with it.
* **Greenhouse.** The real Bf 110 canopy is flat-pane, so the bays stay angular, but every hoop
  now has rounded pressed bends. Each of the 10 chord kinks of the 11-point exterior ring
  becomes a quadratic Bézier fillet, which lies inside the polygon and so inside the glazing;
  each hoop is about 50 stations. Domed rivets run along the bows and the roof-corner rails.
  Node gussets sit where the roof-corner rails meet the windscreen arch and both hood bows; the
  aft partition bow has none, because it sits on a hull seam.
* **Leather.** The glare-shield brow and the Revi forehead pad are stitched rolls.
* **Revi and oxygen.** The Revi sun filter uses `hinged_sun_filter`, and the oxygen hose is
  corrugated.
* Engine bezels carry the colour code: red RPM/boost, green coolant, brown oil, yellow fuel.

### `spitfire-mk9` placards (fleet card audit, *Protected cockpits*)

* **Atlas** (`spitfire_dial_atlas.py`).
  * Every placard the cockpit mounts is painted at its measured plate aspect (`PLACARD_ASPECTS`,
    width/height in mm) with `strip_size` + `letterbox_square`. This covers 16 plates, including
    the portrait main fuel cock plate (24 × 54 mm), whose words are stacked.
  * The oil-pressure strip (21 × 51 mm) and the undercarriage indicator (40 × 62 mm) are painted
    at face aspect (`FACE_ASPECTS`). They keep their layout fractions, and lettering is set at
    true proportions.
  * The UP/DOWN windows sit at `CHASSIS_LAMP_WINDOWS`, the same fractions the live lamp quads
    use.
  * The booster coil and starter captions sit over their buttons.
  * Dial art is unchanged.
* **Builder** (`build_spitfire_cockpit.py`).
  * Every placard, rectangular face and lamp window is built with `create_card()`, which keeps
    the authored winding. UVs are written per vertex and sample only the aspect band
    (`placard_band`).
  * The swapped `placard_side()` branches are fixed: port-wall plates face +X and starboard
    plates face −X, and both read left to right from the seat. This fixes the 6 wall plates
    that faced the skin and the 2 sideways labels (`RudderTrim`, `GearGate`).
  * `audit_cards(..., fail=True)`.
* **Geometry.**
  * Every one of the 36 nodes has the same vertex-position multiset as `HEAD`, and the triangle
    count is unchanged (179,378).
  * Only card winding and UVs changed. The index hash therefore moves (`c8804eb3…` →
    `b3a7463f…`); vertex positions do not.
  * No structure, seat, glazing or spine closure moved.
  * The GLB shrinks from 13.04 to 12.42 MB because the letterboxed atlas compresses better.

## Verification

| Check | me262-a1a | ar234-b2 | mosquito-fb6 | bf110-g4 | spitfire-mk9 |
| --- | --- | --- | --- | --- | --- |
| `audit_cards()` | 71 cards, **0** | 67, **0** | 77, **0** | 74, **0** | 51, **0** (was 21, report-only) |
| Builder exterior-penetration check | n/a | 0 vertices | 0 vertices | **0 vertices** (was 4, 3.32 mm) | n/a |
| `check_cockpit_geometry.py` defects, before → after | 244 → 235 | **0 → 0** | 340 → 353 | **0 → 0** | **0 → 0** |
| Triangles, before → after | 76,968 → 100,092 | 59,553 → 88,041 | 67,955 → 95,073 | 59,951 → 95,837 | 179,378 → 179,378 |
| Surfaces | 50 → 50 | 52 → 52 | 53 → 53 | 54 → 55 | unchanged |
| GLB size, MB | 9.57 → 10.96 | 9.21 → 11.17 | 9.39 → 10.85 | 9.49 → 11.34 | 13.04 → 12.42 |
| `cockpit_smoke_test.sh` | pass | pass | pass | pass | pass |

* **Baselines.** The `HEAD` Me 262, Ar 234 and Mosquito builders rebuilt their committed GLBs
  byte-for-byte, so the before → after gate numbers above are entirely from this change. `HEAD`'s
  Bf 110 builder cannot export (the tub penetration), so its "before" gate run is the tub refit
  alone, with no polish.
* **`me262-a1a` and `mosquito-fb6`.** Every remaining failure is the pre-existing "cockpit part
  is visible outside the exterior skin" class (`floating_parts` for the Me 262 `ReflectorPane`).
  These cockpits' `cockpit_geometry.toml` intrusion boxes cover only part of the cabin. The
  Me 262 box stops at |x| = 0.264 m while the consoles reach 0.35 m; the Mosquito box starts at
  z = 0.698 m, above the whole instrument panel. As a result every console, bezel and rib outside
  the box already failed on `HEAD`, and parts added there join the same class:
  * Me 262: the OilPressure colour ring, the Revi pad welts, the RudderTrim bezel (1.14 r rim)
    and the hose end clamps;
  * Mosquito: the P.8 compass, the rib-foot fillets and the coaming roll welts.

  The new Me 262 looms were moved inside the box. Totals are 244 → 235 and 340 → 353, and there
  is no new failure of any other kind. Two existing failures moved: the Me 262 `ReflectorPane`
  floating gap went from 35.5 to 36.9 mm (the slimmer sun-filter frame sits further from it),
  and the Mosquito `Sidewall control conduit.005` gap went from 7.4 to 9.4 mm (the rib section
  changed). The builders' own skin-penetration checks report 0 vertices. The intrusion boxes
  belong in those `cockpit_geometry.toml` files, outside this lane.
* **Fleet card audit.** Every other builder was run to a scratch output (nothing shipped)
  and reports 0 problems: `a20g` 78 cards, `b17g` 109, `b24j` 109, `b25j` 85, `b26b` 85,
  `bf109-g6` 67, `bf109-k4` 70, `c47` 91, `fw190-a8` 61, `fw190-d9` 63, `halifax-b3` 102,
  `he111-h16` 78, `ju52-3m` 93, `ju88-a4` 78, `lancaster-b1` 102, `p38j` 75, `p47d-25` 72,
  `p51d-25` 56, `spitfire-mk14` 65, `tempest-v` 66, `typhoon-1b` 65. With the five above, all
  26 cockpits pass the audit with `fail=True`.
* **Imports.** Every `*_cockpit.glb.import` keeps `meshes/generate_lods=false` and
  `gltf/embedded_image_handling=2`, followed by `godot --headless --path game --import`.
* **Parts sidecars.** `_cockpit_parts.json` was regenerated for the four polished types; the
  Spitfire sidecar is unchanged.
* **Repo checks.** `python3 tools/check_licenses.py` reports all assets registered, and
  `dotnet test` passes 2620 of 2620.

## Not done / follow-ups

* **Intrusion boxes.** The Me 262 and Mosquito `cockpit_geometry.toml` boxes should cover the
  real open cabin. That is the gate-config fix for their pre-existing visibility failures.
* **Exterior frames.** The heavy faceted greenhouse bars on the Bf 110 and the dark Me 262 arch
  come partly from the exterior LOD0 glazing frames, which this lane does not own.
* **Mosquito panel and windscreen.** IL-2 shows a compact, mostly green panel with a pedestal
  sight. Our black full-width board and bright square windscreen bars are layout and exterior
  issues, not a polish pass.
* **Bf 110 rear cockpit.** The IL-2 references cover the G-2 radio-operator and gunner stations.
  This lane polished only the pilot cockpit, which is the hero view.
