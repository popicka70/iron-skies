# 0138 — Bomber shape review

**Status:** done
**Updated:** 2026-12-28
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
- [x] 2. Fix each aircraft in its builder, worst first; LODs, hit volumes, impostor, gear and gun checks after each
- [x] 3. Review by an agent that did not make the change; repeat until no P0 or P1 is left
- [x] 4. Snapshots, provenance, wiki, full gate, merge

## Outcomes

All 17 bombers and strike aircraft landed on `main`, independently reviewed with 0 P0/P1 remaining, and passed post-0138 `--cockpit-audit` (**17/17 PASS**, 13/17 at `0.000 %` `unlined`, max `0.008 %` on open-cockpit `po2`, all `< 0.03 %`, 0 see-through hull holes across 21 poses/aircraft; run on `main` @ `92b534111` for the first 15 and `3b62f1875` for `halifax-b3` and `pe2`).

| Aircraft | PR | Merge SHA | Key fixes & verified metrics | Post-0138 `--cockpit-audit` |
| --- | --- | --- | --- | --- |
| `a20g` | #146 | `c4cb6dac9` | Continuous C¹ fin/rudder (`fin_tip` `1.2 mm`), raised Martin 250CE-10 dorsal turret (`+0.565 m`), slimmed teardrop aft nacelles (`s = 9.14 m`, 6-source verified); BP side/top `0.936`/`0.936`, LE `1.2` / TE `3.0 cm` | PASS (`0.000%` unlined) |
| `ar234-b2` | #148 | `38b213edc` | Continuous sternpost (`s = 11.976 m`) & full-height rudder closing P0 notch (`fin_tip` `2.7 mm`), analytic C¹ double-taper wing/tail tips (LE `2.1` / TE `2.3 cm`); BP side/top `0.948`/`0.979`; Spec 0136 glass-nose audited | PASS (`0.000%` unlined) |
| `b17g` | #145 | `f2d9eeeff` | Fixed T.O. 01-20EF-2 masks, blunt blown-Perspex nose, true low-wing root (`z = -1.29 m`, eliminating 0.9 m Spec 0136 rear-belly offset), full 44-in ball turret, tall S-fin (`fin_tip` `0.7 mm`), C¹ tips (LE `2.4` / TE `2.2 cm`); BP side/top `0.940`/`0.953` | PASS (`0.000%` unlined) |
| `b24j` | #150 | `093942911` | Closed twin-rudder lower oval cutout, removed 4 dark matte wing rectangles; BP side/top `0.980`/`0.971`, LE `2.2` / TE `2.8 cm`; Spec 0136 wing-height audited & preserved | PASS (`0.000%` unlined) |
| `b25j` | #143 | `e2eca6c4e` | Added upper 3-bay tail-gunner greenhouse + Bell M-7 turret, lowered stabilizer, factory notch-free TE (`56.7 m²` `+0.0%`, LE `1.2` / TE `2.6 cm`), blunt R-2600 nacelle domes, lengthened glass nose | PASS (`0.000%` unlined) |
| `b26b` | #144 | `349f7bce7` | Continuous C¹ oval fin/rudder (`fin_tip` `175.9 -> 0.0 mm`), `+0.59 m` tail cone, notch-free TE (`61.2 m²` `+0.2%`, LE `2.2` / TE `2.2 cm`), smooth wing-root fillet & unobstructed `X2-A` flank codes; BP side/top `0.941`/`0.907` | PASS (`0.000%` unlined) |
| `halifax-b3` | #158 | `3b62f1875` | Deepened inner nacelles (`Z_bot = -1.36 m`, 68 bolt-on plates replaced by skin-cut clamshell doors, Spec 0136), conical Hercules XVI gearcases + matte-black Hydromatic hubs, outer TE smoothed (TE `3.3 -> 2.1 cm`); BP side/top `0.970`/`0.976` | PASS (`0.000%` unlined) |
| `he111-h16` | #149 | `f2f3d2e0b` | Analytic straight-tapered wing & Karman root (`area 91.3 -> 86.2 m²`, LE `2.5` / TE `1.7 cm`), slimmed fuselage (`2.04 -> 1.64 m`), tailplane `+0.34 m` aft (`16.40 m`), C¹ fin/rudder (`fin_tip` `92.5 -> 0.0 mm`); overlay top `0.861 -> 0.952` | PASS (`0.000%` unlined) |
| `il4` | #152 | `8ac3004a9` | Un-swept outer wing (`sweep 5.0 -> 1.9°`, `65.8 m²`, LE `2.0` / TE `2.7 cm`), raised/slimmed glazed nose, nacelles shifted inward (`2.75 -> 2.60 m`), rounded fin/rudder closing 27 cm under-rudder gap (`fin_tip` `194.0 -> 0.4 mm`) | PASS (`0.003%` unlined) |
| `ju87d` | #154 | `92b534111` | Shortened rear *Bordfunker* greenhouse `-0.65 m` & lowered rear turtledeck to D-5 profile (`C¹` watertight seam, 0 holes), refitted cockpit & rear B-Stand; 3-view side `0.830 -> 0.851` (excess blue `-40%`) | PASS (`0.000%` unlined) |
| `ju88-a4` | #151 | `4e193dd52` | Analytic C¹ wing/tailplane (LE `6.2 -> 2.9`, TE `5.1 -> 2.4 cm`), rounded fin/rudder (`fin_tip` `150.5 -> 1.4 mm`), lowered *Steilkanzel* `-125 mm` + refitted cockpit/stations, blunt teardrop nacelle domes | PASS (`0.001%` unlined) |
| `lancaster-b1` | #147 | `edbc64bb6` | Fixed FM 30-30 side card (`span_m 5.21 -> 4.40 m`), lowered twin fins/spine/canopy/FN.50 turret, rounded nose & flush bomb-aimer blister, deepened inner nacelles (`Z_bot = -1.45 m`, 70 plates -> skin-cut doors, Spec 0136); LE `2.4` / TE `2.4 cm` | PASS (`0.000%` unlined) |
| `mosquito-fb6` | #141 | `4d8e4f98d` | Lofted 5-bay wing-root Merlin radiators, full-length boat-tail nacelle cones (`Y = -2.338 m`), closed elevator tip slots (`~8 mm` clearance); BP side/top `0.933`/`0.926` (`p95 109.9 -> 85.9 cm`), LE `1.3` / TE `3.0 cm` | PASS (`0.004%` unlined) |
| `pe2` | #158 | `3b62f1875` | Audited Warsaw museum Pe-2FT photos; removed oversized black wing-root walkway slabs for continuous 3-tone NKAP camo & flush radiator louvres, preserving `ExteriorHideCap_dorsal`; LE `2.3` / TE `2.8 cm` | PASS (`0.000%` unlined) |
| `po2` | #142 | `0982a1e6f` | Replaced raw decimated tail with watertight airfoil fin, C¹ horn-balanced rudder (`7 mm` gap, `fin_tip` `0.0 mm` LOD0–2), sealed under-tail root deck, and clean AMT-7 underside paint | PASS (`0.008%` unlined) |
| `tu2` | #153 | `0753df0f9` | Lowered canopy `-0.150 m`, flattened dorsal spine/inner-wing ridge, lowered twin endplate fins `-0.285 m`, removed black wing-root rectangles, refitted cockpit/stations; OKB 103VS side `0.941 -> 0.947` (excess blue `-56%`) | PASS (`0.000%` unlined) |
| `wellington-bx` | #138 | `3791afe61` | Stowed retracted flaps flush in wing contour, shortened nacelle tails `0.5 m`, rounded geodetic oval hull, smooth paint edges, `fin_tip` `27.5 -> 0.8 mm`; LE `2.4` / TE `2.8 cm` (was `5.4 cm`), overlay top `0.944 -> 0.952` | PASS (`0.000%` unlined) |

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
- 2026-12-28: **done** — all 17 bombers and strike aircraft fixed in their builders across PRs #138, #141–#154, and #158 (rebuilt LOD0–2,
  4K PBR skins, hit volumes, gear, crew stations, and gallery snapshots), independently reviewed with 0 P0/P1 left, and verified 17/17 PASS
  in post-0138 `--cockpit-audit` (`main` @ `92b534111` & `3b62f1875`, 13/17 at `0.000%` `unlined`, max `0.008%` on `po2`, all `< 0.03%`).
