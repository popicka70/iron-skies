# 0141 — P-51D below the canopy: wheels, scoop, exhausts, belly

**Status:** done
**Updated:** 2026-12-27
**Area:** aircraft art, landing gear, flight data, tools

## Goal

Spec [0140](0140-p51d-exterior-outline.md) corrected the aircraft from the canopy up and listed what was left. Done means:
every difference on that list is within 2 cm of NAA drawing 109-00-109 or explained here, the wheels of the picture and of
the physics stand in the same place, and the outline above the wing does not move.

## Current state

Before this spec: main wheels 31 cm too far aft on a nearly upright leg, scoop inlet upright, exhaust row 22 cm too long and
4 cm low, belly too deep, no rudder trim tab, aerial mast a round rod, corners in the edge of the windscreen side pane.

## Requirements and constraints

- Sources are measured only; none ships. **D** is the drawing. **P** is a side photo and **C** a photo from below with the
  gear down (N357FG in flight), both with a camera solved on the outline. Frame as in spec 0140: y forward, z up, metres.
- No tolerance gets looser. New points of the outline have 1 to 2 cm, the points of spec 0140 keep theirs.
- At most 66,000 triangles in LOD0.

## Plan

1. [x] Main wheel station from two sources that agree, then model, contact points and golden together.
2. [x] Body: `tools/blender/p51d_lower_body.py`, called by `build_p51d_shape.py`: maps for belly, scoop and pane edge; new exhaust
   stubs with fairing, blade mast, exit shutter and tab rod.
3. [x] `side_profile.toml` has 99 points (was 65); the check can now measure single parts (`[[part]]`).
4. [x] Gear: raked leg, new wells and doors, tail wheel; exhaust flames and soot at the new stubs.
5. [x] LODs, cockpit, hit volumes, distant picture, snapshots.
6. [x] Independent comparison of 22 pairs of pictures, without telling which set is new: nothing serious in the new set, four serious
   errors in the old one (wheels, scoop, belly, side pane). Its smaller points are under "Remaining work".
7. [x] Full gate on the tree merged with `main`, pull request.

## Acceptance and verification

```bash
python3 tools/check_side_profile.py
python3 tools/check_airframe_skin.py --aircraft p51d-25
python3 tools/check_gun_placement.py
python3 tools/check_takeoffs.py --only p51d-25
flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/audit_gear.py -- p51d-25
flock /tmp/iron-skies-blender.lock blender -b --python tools/blender/check_cockpit_geometry.py -- --aircraft p51d-25 --strict-controls
```

| Measure | Before | After |
|---|---|---|
| Points of the profile off | 27 of 99 | 0 of 99 |
| Of these, the 65 points of spec 0140 | 0 | 0 |
| Gear audit: wheel, leg, door clashes; roof out of the wing; contact error | - | 0, 0, 0; 0 cm²; 0.5 mm |
| Cockpit defects / stations off / see-through | 0 / 0 of 94 / 0 | 0 / 0 of 94 / 0 |
| Skin patches inside out over 80 cm² | 0 | 0 |
| Hit volumes: wing, tailplane, fin inside | 100 % | 100 % |
| Triangles in LOD0 (limit 66,000) | 60,637 | 65,963 |
| Take-off run / tick / hash | 585 m / 4578 / `6EDD2F4651A01EDA` | 585 m / 4582 / `DEC53F88BFE35D84` |
| Touchdown at 3 m/s: load / stroke | 5.401 W / 31.85 % | 5.389 W / 31.76 % |
| Full-rudder rolls at 5, 15, 30 m/s: heading | 83.0, 219.8, 126.5 deg | 82.6, 220.0, 125.4 deg |

**Why there is a new golden:** the tail wheel as drawn stands 3.8 cm higher in the airframe than the old contact point. The aircraft
therefore stands at 12.1 deg instead of 11.8 and lifts off 17 ms later. Distance and lift-off speed (58.9 m/s) are the same. Only
the P-51D entries changed, and no tolerance did.

## Findings

| Part | Sources | Built | Difference to D |
|---|---|---|---|
| Main wheel, y | D 2.017; C 1.96–2.03 on both sides | 2.015 | 0.2 cm |
| Main wheel, z | C −1.77 to −1.81 | −1.780 | - |
| Tail wheel, y / z | D −3.123 / −0.874; photos −2.98 and −3.02, the wheel castors | −3.120 / −0.870 | 0.4 cm |
| Scoop, upper lip y | D 0.82–0.85; P 0.675; C 0.624 | 0.708 | **12 cm**, see below |
| Scoop, rake of the inlet | D 6–10 cm; P 13.5; C 14 | 14.5 cm | see below |
| Exhaust fairing, y | D stubs 3.60 to 2.64; P 3.778 to 2.745; C 3.725 to 2.673 | 3.735 to 2.700 | see below |
| Aerial mast, foot y / tip z | D −1.95 / 0.868; P −2.05 to −2.13 / 0.904 | −2.055 / 0.885 | 10 cm / 1.7 cm |
| Side pane, lowest point z | D 0.213; P 0.273 | 0.245 | 3.2 cm, P 2.8 cm |
| Rudder tab | D and P agree within 7 cm in y, 5 cm in z | mean of both | up to 4 cm |

## Risks and decisions

- **Contact x stays 0.8 m.** It counts from the centre of gravity, not from the model. With the wheel at y 2.015 the centre
  of gravity lies at y 1.215, that is 30.7 % of the mean aerodynamic chord; the approved range is 21 to 31 % (FAA LTC-11).
  The wheel as drawn before would have meant 46 %. So the physics was right and the picture was wrong. New in the physics are the
  heights and the tail wheel, which follow the ground line through the drawn tyres:

  | Contact | Before (x, z) | After (x, z) |
  |---|---|---|
  | Main wheels | 0.800, 1.858 | 0.800, 1.864 |
  | Tail wheel | −4.300, 0.797 | −4.335, 0.759 |

- **Belly: 5 cm, not 6, and not everywhere.** D draws the lower line 5 to 6 cm thick. The old measurement took its middle; the
  outer edge agrees with P within 1 cm. The body behind the scoop was up to 14 cm too deep. That was not on the list, but it is
  the same surface.
- **Upper scoop lip 12 cm behind D.** Both photos show it 14 to 20 cm further aft than D draws it, and both show more rake. The
  model follows the photos to within 9 cm and leans towards D.
- **Exhausts.** The pitch of the stubs is the bore spacing of the engine (6.1 in, 0.154 m). D's row is 13 cm further aft than P's
  and has the same length; the model stands between P and C.
- **Mast.** D has it 10 cm further forward than P. P is the photograph of an aircraft, so it decides.
- **Height of the wing stays.** D prints 26½ in (0.673 m) between fuselage and wing reference line and draws 0.567 m. The model
  lies between the two.
- **Tail bottom** is 5 to 7 cm higher in P than in D. D stays, as in spec 0140.
- **The edge of the pane does not move at the bow.** The first build moved it there by a millimetre. That widened the parting line of the
  hood, and the cockpit gate saw the map case through it.
- **Shadows under reversed twins.** Cutting the belly changed the order of the faces, and the shadow bake kept the inside of 87 of 189 doubled
  faces: a dark wedge ahead of the code letters and flecks on the scoop. The twins are marked before the cut now;
  `tests/python/test_twin_shadows.py` checks the shipped map (0 of 189).
- **Guns are measured without the wheels.** `check_gun_placement.py` takes the front 35 cm of the section at a gun as the leading
  edge. The tyre now stands in front of the wing there, so `Gear*` nodes are left out. This is stricter: a muzzle near a tyre no
  longer counts as placed.

## Remaining work

None of these is new, except the first two:

- The leg door is cut from the wing skin near its leading edge and carries the shading of that edge: a darker wedge at its upper front corner.
- The gap round the trim tab is drawn in the 4K atlas and looks slightly stepped from close by.
- Edge of the patch in front of the tail wheel bay: the normals turn by 4.5 deg (4.3 before). `ring` in `gear.toml` does not cure it (five
  values tried); the patch would have to take the normals of the skin at its edge, for the whole fleet.
- Gun soot is painted at 1.25, 1.70 and 2.15 m from the centre line, the guns stand at 1.88, 2.12 and 2.35 m.
- `ElevatorL/R` are only 0.80 m wide and 0.20 m deep: the trim tabs, not the elevators, move with the stick.
- The radiator face does not fill the duct; splinters at the foot of the windscreen bow; a dark zigzag on the tail wheel doors.

## Changelog

- 2026-12-27 — sources, body, gear, contact points, checks, comparison.
