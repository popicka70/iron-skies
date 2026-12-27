# 0140 — P-51D exterior on the outline of the factory drawing

**Status:** done
**Updated:** 2026-12-27
**Area:** aircraft art, cockpit, tools

## Goal

Spec [0139](0139-p51d-cockpit-stations.md) put the parts of the cockpit at the right distances from each other, but the hull
around them was wrong. Done means: canopy, spine, fin and tailplane follow NAA drawing 109-00-109, no other view gets
worse, the cockpit moves with the hull and passes the same gates as before, and a check keeps the outline.

## Current state

Before this spec, against the drawing: hood crown 17 cm too high, canopy 11 cm too far forward, fin 33 cm too tall,
tailplane 18 cm too high, aerial mast slanted at the end of the hood instead of upright 1 m behind it, hood glazed down to
the sill where the aircraft has a metal skirt 13 cm deep. 49 of 65 measured points were off (5.68 m in total). The overlap
score of the side view had not shown it.

## Requirements and constraints

- References are measured only; none ships. Two sources: the drawing (D) and a side photo with a solved camera (P).
- The CC BY 3.0 base mesh, its texture coordinates, node names, wing, guns, gear and lower line stay as they are.
- Flight model and take-off goldens do not change.

## Plan

1. [x] Frame: the model is drawn on the thrust line, the drawing counts from the fuselage reference line. They differ by
   1.5 deg (1 deg 45' printed). `art/aircraft/p51d-25/side_profile.toml` has the formula and every point with its source.
2. [x] Check: `tools/check_side_profile.py`, a step of the `python` gate.
3. [x] Shape pass: `tools/blender/build_p51d_shape.py` moves the points of the finished mesh and of the paint buffers with
   one function. It also repairs corner normals that drew bright lenses along the rudder hinge.
   - The body keeps its width at every height (`Width`): a point that goes down a leaning side also goes out. The first
     version did not do that and cut a dent of 2.5 cm under the side pane; an independent reviewer found it.
     The width is not usable near the crown, where 1 mm of height is 1 cm of width: there the section stays as it is.
     Beside the windscreen the skin reaches 5 to 12 cm above the sill line (`LIP`); a second dent of 2 cm came from there.
     The rail under the side pane of the base mesh ended 4 cm ahead of the bow and left a slit of 12 mm into the cockpit;
     it now ends inside the foot of the bow.
   - The posts of the windscreen move along a straight line, or their two layers cut through each other.
   - The base mesh had the metal skirt of the hood; `build_p51d.py` had moved it into the glass, with a slit all round.
     It goes back to the frame and its edge moves 2 to 6 cm to the line of D. Glass and frame go through the same map, or
     their common edge opens (the cockpit gate found both gaps). The skirt in the cockpit has the same depth.
4. [x] Exterior tub and pilot at the measured stations; LODs, textures and hit volumes rebuilt.
5. [x] Cockpit: 0.095 m aft and 0.115 m down with the hull (`STATIONS_FROM_AIRCRAFT`), eye at `(0, 0.595, -0.645)`; the
   side panes of the windscreen reach down to the sill like the ones outside, the bow is one smooth section. A flange
   closes the slit of 13 to 23 mm between the glass and the skin, where the pilot saw the ground through the hull.
6. [x] Fleet tests: every gauge needle turns about its own hub (`tests/python/test_needle_pivots.py`), the cockpit hit volume
   is where the pilot sits (`tests/python/test_hit_volumes.py`; the one of the P-51D was 19 cm behind since spec 0139).
7. [x] Two independent comparisons of old and new pictures without naming the old one. The second found the slit beside the
   windscreen, a sunlit end cap at the foot of the bow and the crease under the side pane; all three are fixed.
8. [x] Full gate and [pull request 122](https://github.com/popicka70/iron-skies/pull/122).

## Acceptance and verification

```bash
python3 tools/check_side_profile.py
python3 tools/check_airframe_skin.py --aircraft p51d-25
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/check_cockpit_geometry.py -- --aircraft p51d-25 --strict-controls
python3 tools/measure_windscreen_geometry.py --check
flock /tmp/iron-skies-gpu.lock ./tools/cockpit_smoke_test.sh p51d-25
```

| Measure | Before | After |
|---|---|---|
| Points of the outline and the hood width off | 49 of 65 | 0 of 65 |
| Sum of the distances | 5.68 m | 0.26 m |
| Plan and front view: wing, tailplane edges, body width | - | unchanged within 2 mm |
| Cockpit defects / stations off / see-through | 0 / 0 of 94 / 0 | 0 / 0 of 94 / 0 |

`blueprint_score.py --aircraft p51d-25` needs a second drawing that is not on this machine; the point check replaces it here.
In plan view the body is within 3 cm of D and the wing about 5 cm ahead of it, as before. D draws that view about 1 % larger
than the side view, so it is not used for the check.

## Risks and decisions

- **Move points, no new loft.** A new body would lose the panel lines, rivets and markings of the texture atlas. The map is
  tested for folds and for parts that must stand still (`tests/python/test_side_profile.py`).
- **Windscreen line from D alone.** P shows it up to 2 cm lower, but then the K-14A, placed from cockpit photos, goes
  through the armour glass.
- **Skirt of the hood.** Spec 0016 took it off, because its cockpit had glass down to the sill. D, a museum photo and a
  period photo of 44-72843 (a D-25-NA) show the skirt; the photos of open cockpits do not show the closed hood. The pilot
  sees 7 cm less at the side: the edge is 36 deg below the horizon, it was 41. It has the colour of the frame, as on 44-72843.
- **Top of the windscreen, 2 cm below D at y 1.00.** The armour glass is flat; D draws the line slightly curved.
- **The radiator scoop stays.** D draws its inlet 21 cm further forward than the model, P 8 cm (upper lip) to -12 cm (lower
  lip). The sources do not agree, and the model lies between them.
- **Parting line of the hood** (3-4 mm) lets two sight lines of the skin check through; the parts behind it are in
  `inside_boxes`, which the gate proves to be inside the hull.

## Remaining work

Found by the reviewer in the old and the new model alike. All of it is below the canopy and was not part of this spec:

- Main wheels 31 cm further aft than on D, with a nearly upright leg. This needs the contact points in `aircraft.json` and
  new take-off goldens, so it is work for a spec of its own.
- The inlet of the scoop stands upright; the real one is raked, upper lip about 20 cm ahead of the lower one.
- Exhaust row 22 cm too long and 4 cm low; belly under the wing 6 cm too deep; no rudder trim tab; mast is a rod, not a blade.
- `side_profile.toml` for the other aircraft.
- Small, on the canopy: the lower edge of the side pane has corners where the real one is round, and the lower edge of the
  hood skirt has a step of a few millimetres behind its front corner.
- The dark inner face of the hull in cockpit view and `--cockpit-audit` see only `FuselageCenter` on this aircraft: the
  static merge renames the other parts. By the model files this concerns 36 aircraft (ROADMAP).

## Changelog

- 2026-12-27 — targets, check, shape pass, cockpit moved.
