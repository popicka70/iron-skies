# Spec 0120 — Yak-1 visual review and fixes

- **Status:** done
- **Area:** aircraft art, aircraft data
- **Date:** 2026-12-26

> **Related:** [Spec 0119](0119-vvs-aircraft-visual-review-fixes.md) (the same review for six other
> Soviet aircraft), [Spec 0118](0118-eastern-front-phase2.md) (added the `yak1`),
> [ADR-0010](../adr/0010-blueprint-driven-aircraft.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [Aircraft pipeline](../wiki/aircraft-pipeline.md).

## Goal

The `yak1` merged on 2026-12-25, after the review of spec 0119, so nobody had compared it with
photographs. This spec lists what was wrong. The owner saw the list and asked for all of it to be fixed
in the proposed order. The findings below describe the aircraft **before** the fixes; see "Fixes".

## Result

The Yak-1 is much closer to the real aircraft than the `yak3` was. There is no P0: nothing looks broken
at chase distance. There are eight P1 and eleven P2 findings. The largest errors in shape are a fuselage 12 cm
too wide and wing and tail surfaces that reach about 0.2 m too far aft. The most visible invented parts
are the slatted plates in front of both coolers and the cage-like canopy.

## Method

- The LOD0 outline was drawn over three scaled drawings, scaled by the 10.00 m span: **A** airwar.ru
  `yak1-1.gif`, **B** airpages.ru `draw/yak1.gif`, **C** airpages.ru `yak1_winter_drawing_01.gif`. The
  structural side view **D** (airwar.ru `yak1-2.gif`) served as a cross-check. A, B and C may share an
  origin, so their agreement is not three independent proofs.
- Photographs: airwar.ru `yak1-1.jpg` to `yak1-25.jpg` (called ph1 to ph25 below) and airpages.ru
  `yak1_1941_02.jpg`.
- In-game gallery captures at LOD0 after a reimport; the import record matches the GLB's MD5.
- None of these references has an open licence. They were looked at and measured only; none is in the
  repository.
- Coordinates are the model's: x to starboard, y up, z aft, in metres. Drawings are good to about 0.03 m.

## Findings

P0 looks broken at chase distance, P1 is recognisably the wrong shape or an invented part, P2 is detail.

### P1

- [x] **Y1-1** Oil cooler intake is a flat dark plate with three bright slats, standing in front of the
  chin (z -2.28, 0.28 m wide). The real one is an open, crescent-shaped mouth with the core deep inside
  (ph15, ph19, `yak1_1941_02`). Confidence: high.
- [x] **Y1-2** Belly radiator has the same slatted plate (z 0.67 to 0.76) where the real one is an open
  duct (ph19; A and C front views). The bath is also 0.06 to 0.12 m too deep (bottom at y -0.91; drawings
  -0.79 to -0.86) and ends about 0.3 m too far aft (z 2.04; D 1.72 with the flap). Its front is right.
  Confidence: high for the plate, medium for the size.
- [x] **Y1-3** Canopy is a cage: extra hoops at mid-hood and mid-rear glazing plus lengthwise bars. The
  real one has a framed windscreen, a sliding hood with a frame only at each end, and a plain rear part
  (ph13, ph8). The rear part also ends in a full-height flat hoop; A, B, C and ph8 show one D-shaped window
  per side under a solid roof. Confidence: high.
- [x] **Y1-4** Fuselage about 0.12 m too wide: 0.98 m from the cowling to the cockpit, against 0.85 to
  0.87 m in the front views of A, B and C. Confidence: high.
- [x] **Y1-5** Wing chord about 9% too long. The leading edge is right; the trailing edge is 0.13 to
  0.24 m too far aft over the whole span. Cross-check: the model's planform is 18.8 m², the
  published area (and `aircraft.json`) is 17.15 m², and B and C measure 17.0 and 17.5 m².
  Confidence: high.
- [x] **Y1-6** Tailplane 0.1 to 0.25 m too far aft. At x 1.0 the model runs from z 4.15 to 5.08; B and C
  give 3.93 to 4.01 and 4.80 to 4.89. The span is right. Confidence: high.
- [x] **Y1-7** Tailwheel doors are two slabs, 0.55 m long and up to 0.23 m deep, that hang from the tail
  and hide most of the leg. ph6, ph8, ph11 and ph13 show a bare leg, and no drawing has such doors.
  Confidence: high.
- [x] **Y1-8** Wing-root air intakes are ragged tears in the leading edge with a dark box behind them,
  and one loose sliver of skin floats beside the starboard one (6 triangles near x 0.3, y -0.6, z -1.2).
  The real ones are clean oval openings (ph15, ph19). Confidence: high.

### P2

- [x] **Y1-9** Six thin exhaust stubs on a rail per side. Every photograph and drawing shows four
  separate flattened outlets, the middle two longer (ph3, ph5, ph13). Confidence: high.
- [x] **Y1-10** Two small see-through gaps in the skin beside the rear lower corner of the canopy (seen
  on the port side, a few cm² each, below the limit of the skin check). Confidence: high.
- [x] **Y1-11** The two inside-out patches of 170 cm² at x ±0.57 to ±0.80, z 1.00 to 1.11, in front of the
  inner flap corner. In the game they show only as a slightly darker rectangle, not as a hole.
  Confidence: high.
- [x] **Y1-12** Camouflage boundary is baked as a black zigzag across the inside of both wheel wells.
  Confidence: high.
- [x] **Y1-13** Rudder is grey-blue against a green fin, with a hard change at the hinge; the photographs
  show one scheme across both. The fin star sits on the fixed fin only; ph6 and ph14 show it across the
  hinge. Confidence: high.
- [x] **Y1-14** Propeller blade tips have a jagged white edge (ph5 and ph15 show clean blades).
  Confidence: high.
- [x] **Y1-15** Tail lamp is a loose white cube behind the rudder, and the wingtip lamps are boxes that
  stick out; A and B show flush lamps. Confidence: high.
- [x] **Y1-16** Nose gun troughs about 0.3 m too short of the spinner (z -2.16 to -1.74; A -2.50 to
  -1.93), and shorter than drawn. Moving them also moves the muzzles in `aircraft.json`.
  Confidence: medium.
- [x] **Y1-17** Pitot tube tip 0.25 m too far forward and the tube 0.17 m too far inboard (B and C agree).
  The side, port, is right. Aerial mast about 0.15 m too far aft (C, ph13). Confidence: medium.
- [x] **Y1-18** Main legs have a ribbed rubber bellows; ph5 and ph12 show a plain leg.
  Confidence: medium.
- [x] **Y1-19** Paint details: pale hard-edged rectangle on the cowling side; red outline around the white
  "12" (ph11 and ph18 show plain white numbers); bright bare-metal spinner (ph5, ph13 and ph15 show it painted,
  ph12 and ph18 a light one); fabric ribbing drawn as soft wide bands. Confidence: medium.

## Checked and right

These were wrong on the `yak3` or `yak9` and are right here:

| Item | Model | Drawings |
| --- | --- | --- |
| Main wheel bottom, thrust line level | y -1.76 | -1.70 to -1.74 |
| Level propeller clearance | 0.36 m | 0.30 to 0.34 m |
| Main wheel track and position | x ±1.64, z -0.76 | same within 0.03 m |
| Tailwheel position | z 4.43, bottom y -0.71 | z 4.35, y -0.70 |
| Fin top | y 1.48 | 1.46 to 1.54 |
| Rudder bottom | reaches the lower edge of the tail | same |
| Canopy position | windscreen foot z -0.37 | -0.35 |
| Pitot side, aerial wires | port, two wires to the fin | same |

The canopy top is 0.04 to 0.10 m high (y 0.86; drawings 0.76 to 0.82); correct it with Y1-3. LOD1 and
LOD2 have no hole or inside-out patch over 80 cm². A pilot is present.

## Proposed order

The donor mesh that `tools/blender/build_yak1.py` reads is no longer on disk. Either download it again (its
SHA-256 is in `validation.md`) and change the builder, or freeze `yak1.blend` as `yak1_base.blend` and add a
`refine_yak1.py`, as spec 0119 did for the `yak3`. The refine stage is the proposal: it needs no download.

1. Invented parts and tears: Y1-1, Y1-2, Y1-3, Y1-7, Y1-8, Y1-10, Y1-11.
2. Shape: Y1-4, Y1-5, Y1-6. The fuselage width touches the cockpit fit, the canopy and the wing root;
   the wing and tail move the hinge axes in `FleetExteriorKinematicsModel`, so both need the
   control-surface audit and the cockpit checks.
3. Detail and paint: Y1-9 and Y1-12 to Y1-19, then one new bake.

Flight data should not change: the wing area in `aircraft.json` is already the real one and the
undercarriage stays. Only Y1-16 touches data (gun muzzles).

## Acceptance

- `python3 tools/check_airframe_skin.py`: `yak1` joins `LIMITS_CM2` with the same 150 cm² limit.
- Planform within 2% of 17.15 m²; fuselage width 0.85 to 0.88 m.
- Every finding is looked at again in the game from the angle that showed it.
- Full `tools/run_gates.sh`; the `yak1` take-off golden stays unchanged.

## Fixes

`tools/blender/refine_yak1.py` changes the frozen `yak1_base.blend`; `yak1_canopy_shape.py` is the canopy
shape that the exterior and the cockpit share.

| Item | Before | After | Drawings |
| --- | --- | --- | --- |
| Fuselage width | 0.98 m | 0.86 m | 0.85 to 0.87 m |
| Wing planform | 18.8 m² | 16.93 m² (-1.3%) | 17.15 m² published |
| Tailplane at x 1.0 | z 4.15 to 5.08 | z 3.96 to 4.86 | 3.93-4.01 to 4.80-4.89 |
| Radiator bath bottom, end | y -0.91, z 2.04 | y -0.85, z 1.72 | -0.79 to -0.86, 1.72 |
| Canopy crown | y 0.86 | y 0.82 | 0.76 to 0.82 |
| Exhaust outlets per side | 6 | 4 | 4 |
| Inside-out skin | 2 patches, 170 cm² each | none over 80 cm² | - |
| LOD0 | 50,927 triangles | 59,445 triangles (limit 60,000) | - |

- The donor's port wing root was torn, so the port wing is the mirrored starboard one (Y1-8).
- The narrower wing moved the hinges: new axes for flaps and ailerons in `ProfileYak1`.
- The ShKAS muzzles moved to `[2.2150, ±0.2475, -0.4180]` (Y1-16); exhaust flames, soot, the outlet count of the
  engine sound and the lamp glow follow the new parts.
- The cockpit has the same canopy: no hoops at mid-hood or aft, and a solid rear roof with two D windows.
- Y1-7: the tailwheel bay stays open, because the tailwheel retracts and the photographs show no doors.
- Y1-13: the star sits across the hinge at z 4.62.

## Not reviewed

Damage states, cockpit against references, retracted undercarriage, stores on the racks.

## Changelog

- 2026-12-26: Created from the review. No change to the aircraft.
- 2026-12-26: Owner approved the list and the order. All 19 findings fixed; status done.
