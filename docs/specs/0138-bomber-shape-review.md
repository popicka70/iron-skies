# 0138 — Bomber shape review

**Status:** active
**Updated:** 2026-12-27
**Area:** aircraft art | tools

## Goal

All 17 bombers and strike aircraft have the outline of the real aircraft from above, from the side and from the front, and no shape or
feature that the real aircraft does not have.

## State before

`blueprint_score.py` was green for most of them and still did not see the faults, because it compares a model with the drawing it was
lofted from. A drawing that was cropped, stretched or misread gives a wrong model with a good score. Two new tools look from outside:

- `tools/measure_planform.py`: span, chords, sweep, area against `wingAreaM2`, waves in the wing edges, left against right.
- `tools/overlay_drawing.py`: fits the outline onto a **second** drawing at any angle; the side view uses the scale of the plan of the
  same sheet. The second drawings are measured only: they are not in the repository and nothing is traced from them.

## Findings

Evidence: O = overlay on the second drawing, R = bright render, M = measured, P = photograph. P0 reads as wrong at chase distance,
P1 is a wrong shape up close, P2 is detail.

| Aircraft | Finding |
| --- | --- |
| `a20g` | P0 fin cut flat at the top and too broad at the front (O, R); P0 nacelle tails about 1 m too long (O); P1 rudder step, dorsal turret almost flush |
| `ar234-b2` | P0 square notch between rudder and tail cone (O, R); P1 polygonal wing tips, blunt tail end |
| `b17g` | P0 nose a long low cone, ball turret sunk in the belly, fin 0.3 m short (O, M); P0 clipped polygonal wing and tail tips (O, R); P1 wavy belly, tail gunner's position too low |
| `b24j` | P1 cut in the lower rudder edge, dark rectangles on the wing (R); outline good (O) |
| `b25j` | P0 upper tail gunner's position missing, trailing edge 0.2 m short along the whole wing with notches between flap and aileron, nacelle tails pointed (O, R); P1 glass nose 0.25 m short |
| `b26b` | P0 rudder does not follow the fin, tail cone 0.4 m short (O, R); P1 notches at the nacelles in the trailing edge, ragged paint at the wing root |
| `halifax-b3` | P2 shallow inner nacelles, bare propeller shafts to check; outline good (O) |
| `he111-h16` | P0 chords 5 to 7 % too large, tailplane 0.4 m too far forward, fuselage too wide, bumps in the leading edge (O, M): the plan of the card is compressed and was stretched |
| `il4` | P1 outer wing swept too far back, nose too deep, nacelles 0.15 m too far out, gap under the rudder (O) |
| `ju87d` | P1 rear canopy too high and too long (O) |
| `ju88-a4` | P0 wing edges wavy (M), ragged tailplane tips, fin cut flat (R, O); P1 canopy too high, nacelle tails end in spikes |
| `lancaster-b1` | P0 fins about 1 m too tall, mid-upper turret and canopy too high, nose cut square with loose glass (O, R): the side of the card was stretched 27 % in height |
| `mosquito-fb6` | P0 leading-edge radiators missing, nacelles stop short of their tail cones, slots at the elevator tips (O, R) |
| `pe2` | outline good (O); P2 wing root walkways to check |
| `po2` | P0 torn hole between fin and rudder, open cut-out under the tail (R); outline good (O) |
| `tu2` | P1 canopy, spine and fins about 0.15 to 0.25 m too high (O); P2 black root rectangles |
| `wellington-bx` | P0 flaps modelled drooped behind the wing (R, O); P1 nacelle tails 0.5 m too long, saw-tooth paint, slab-sided fuselage |

## Plan

- [x] 1. Tools and the independent comparison for all 17
- [ ] 2. Fix each aircraft in its builder, worst first; LODs, hit volumes, impostor, gear and gun checks after each
- [ ] 3. Review by an agent that did not make the change; repeat until no P0 or P1 is left
- [ ] 4. Snapshots, provenance, wiki, full gate, merge

## Acceptance

For each aircraft: the overlay on the second drawing shows no strip or part that is only in one of the two (gear, propellers and variant
differences excepted), wing edges have no wave above 3 cm outside kinks of the real wing, `blueprint_score.py` is at 0.93 or better and not
worse than before unless the drawing itself was corrected here with a reason, `check_airframe_skin.py`, `audit_gear.py`, gun and station
checks pass, and an independent reviewer finds no P0 or P1.

## Changelog

- 2026-12-27: started; tools and findings.
- 2026-12-27: daylight through the hull closed for the whole fleet in the game code (`AddHullInside`, `exterior_hull_inside.gdshader`):
  the skin is single-sided, so canopies, waist windows and wheel wells showed the sky from outside. Checked with 423 gallery pictures of
  47 aircraft with and without the pass, and with the pass painted magenta: 0 pixels in 63 cockpit views and 5 gunner stations. GPU time
  is unchanged (2.97 ms median both ways, six aircraft); draw calls +6 %, submitted triangles +16 % in that scene.
