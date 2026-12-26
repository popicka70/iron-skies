# Spec 0124 — Stowed undercarriage of `yak9`, `la5fn` and `la7`

- **Status:** done
- **Area:** aircraft art, exterior kinematics
- **Date:** 2026-12-26

> **Related:** [Spec 0121](0121-yak1-damage-gear-stores-review.md) (the same fix on the `yak1`),
> [Aircraft pipeline](../wiki/aircraft-pipeline.md).

## Goal

In flight, the three aircraft showed open wells: the legs shrank and vanished, and nothing closed the bays. The legs
must fold into their wells, and the doors must close flush.

## Before

| Aircraft | Main wells | Tail bay |
| --- | --- | --- |
| `yak9` | open, doors gone with the leg | open, doors fixed to the fuselage |
| `la5fn` | open, with a second, misplaced liner cutting through as a dark crescent | open |
| `la7` | ragged, white (lost material), 0.3 m too far outboard for the wheel; no main leg, only the side brace | no bay; four loose plates under a closed belly |

## Changes

- [x] `tools/blender/gear_doors.py`: shared module. A surface is fitted to the skin around the opening, the doors are
  cut from it and turned back into the gear-down pose with the fold of the leg.
- [x] `yak9`, `la5fn`, `la7`: leg door, inner door (`GearInnerDoorL/R`), folding side brace (`GearBraceL/R`), closed
  tail doors (`GearStowedTail`).
- [x] `la5fn`: misplaced liner removed; the wells of the donor model stay.
- [x] `la7`: frozen scene `la7_base.blend` + `refine_la7.py`. Lower wing skin closed, new wells and liners cut, oleo leg
  with axle and scissor link built, real tail bay.
- [x] `FoldingDoorSpec` has three new values: `YawAftDeg`, `ShiftFrom`, `HideFrom`.
- [x] Test `FoldingDoorNumbersMatchTheBuilder`: game and builder must hold the same fold numbers.

| Fold | Angle | Yaw aft | Shift out / up | Leg hidden from |
| --- | --- | --- | --- | --- |
| `yak9` | 77.0° | 16° | -0.150 / 0 m | 0.90 |
| `la5fn` | 83.0° | -2° | 0.030 / -0.030 m | 0.96 |
| `la7` | 83.4° | 6° | 0.040 / 0.040 m | 0.96 |

## Limits

- The wheels are thicker than the wells are deep. The leg therefore disappears in the last part of the swing, and just
  before that the tyre cuts through the closing inner door. On the `yak9`, with the thinnest wing, this starts earlier.
- The fold is fitted to the models. It is not measured on a real aircraft.
- The tailwheel still shrinks and vanishes; then the closed doors appear.
