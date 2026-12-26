# Spec 0121 — Yak-1 damage states, retracted undercarriage and stores: review

- **Status:** done (all 12 findings fixed; the hit volumes of the other 46 aircraft followed in [spec 0122](0122-fleet-hit-volumes.md))
- **Area:** aircraft art, aircraft data, combat hit volumes
- **Date:** 2026-12-26

> **Related:** [Spec 0120](0120-yak1-visual-review.md) (shape, detail and paint of the `yak1`),
> [Spec 0071](0071-advanced-damage-and-friendly-fire.md) (damage model),
> [Aircraft pipeline](../wiki/aircraft-pipeline.md).

## Goal

Spec 0120 left three states of the `yak1` out: damage, retracted undercarriage, stores. This spec lists
what is wrong in them and how it was fixed.

## Result

One P0, six P1, five P2. The worst finding is not cosmetic: the volumes that decide a hit do not lie on
the visible wing and tailplane. They come from a generic formula that all aircraft share.

## Findings

Axes are those of the game: x right, y up, z aft, metres. "Confidence" is for the finding, not the fix.

### P0

- [x] **S0-1 Hit volumes miss the visible wing and tailplane.** 0 % of the skin of the inner wing, the
  outer wing and the tailplane is inside its volume. Inner wing: skin y -0.67 to -0.20, volume y -0.19
  to 0.09. Outer wing: skin y -0.45 to -0.07, volume -0.055 to 0.155. Tailplane: skin z 3.80 to 4.96,
  volume 3.35 to 4.39, and too low. `BallisticHitResolver` has no fallback, so a level shot through the
  drawn wing does no damage, and a shot just above it does. Cause:
  `AirframeHitboxLayout.FromDefinition` puts every wing at the height of the origin, and the override
  file can change armour and strength but not position. Confidence: high for the `yak1`; other low-wing
  and high-wing aircraft use the same formula but are not measured.

### P1

- [x] **S1-1 Bullet holes hover or are hidden.** The `yak1` uses the anchors of the Bf 109. The four wing
  holes float 318 to 371 mm above the skin, four fuselage holes are 63 to 102 mm inside, and the two nose
  holes (also the scorch mark) lie ahead of the cowling. No anchor is within 40 mm. Confidence: high.
- [x] **S1-2 Spar stubs float.** After a wing loss the broken spar hangs above the wing as a separate box
  (stub centre y 0.05, wing below -0.07). The tailplane stub is outside the fuselage. Same cause as S0-1.
  Confidence: high.
- [x] **S1-3 Tail cuts are in the wrong place.** The cut starts at z 3.35, the tailplane at 3.80. Loss of
  the port tailplane opens the fuselage side in front of it. Loss of the fin (cut at y 0.255) also cuts
  the tailplane, so an elevator flies along with a gap. Same cause as S0-1. Confidence: high.
- [x] **S1-4 Retracted undercarriage leaves empty wells.** The model has no `GearStowedL/R`. With the
  gear up both wells are open, without leg, wheel or doors. On the real aircraft the leg doors close, and
  the wheel stays partly visible: a period report names full closing of the wells as an extra measure
  for speed. Confidence: high for the empty wells, medium for how much of the wheel shows.
- [x] **S1-5 The legs shrink instead of folding.** `yak1` has no entry in `ResolveGearKinematics`, so the
  default squashes legs, doors and wheels vertically: the wheel is an oval at half travel. The real legs
  fold inward. Confidence: high.
- [x] **S1-6 RS-82 rails sit wrongly.** The rockets are 0.45 m apart at mid-chord. The one photograph that
  shows them has three long rails close together, starting at the leading edge, inboard of the star.
  Spacing there is about 0.2 m, scaled from the leg and the star. Confidence: high for the
  position along the chord, medium for the spacing (one oblique photograph).

### P2

- [x] **S2-1 Undercarriage pins stay up.** The red pins on the wing show "down" also with the gear up.
  Confidence: high for the model, medium for the real travel (no close photograph).
- [x] **S2-2 The tailwheel bay is an open hole in flight.** The tailwheel shrinks into it. Sources say a
  retractable tailwheel came back with series 87, so on this early aircraft it may have to stay down.
  Confidence: low for which is right. Decide it before any work on the bay.
- [x] **S2-3 Wheels and bullet holes do not reset.** When a torn-off undercarriage is reset, legs and
  doors come back without tyres and hubs, because `ClearDamageVisualState` skips all `Gear*` nodes.
  Holes are never removed. A mission restart loads a new scene and is not affected. Confidence: high in
  the test harness; not reproduced in multiplayer.
- [x] **S2-4 FAB-100 is tight against the leg door.** The bomb is 0.28 m wide at x 1.95, so its side is at
  1.81; the open door reaches 1.86. The nose tapers there, so it may just clear. Confidence: low.
- [x] **S2-5 Bomb fit has no source.** The FAB-50 and FAB-100 fits name "DZ-40" racks. The references at
  hand name only six RS-82 for the Yak-1. Confidence: low that the fit is wrong, high that it is unproven.

### In order

Torn wing edges, loss of single control surfaces, loss of the propeller, smoke, fuel mist and glycol
trails, the wreck fall, and the RS-82 and bomb racks (they touch the wing, no gap).

## Same faults on other aircraft

- **Bullet holes:** a coarse ray test against LOD2 found at least four anchors more than 40 mm off the
  skin on 43 of 47 aircraft. The test can overstate it where a ray meets a nacelle or the tail first.
- **Stowed gear:** 35 aircraft have no `GearStowed*` node. Some have fixed gear or their own rig, so this
  is a list to check, not a list of faults. `yak9`, `la5fn` and `la7` also use the default.

## Proposed order

1. S0-1 with S1-2 and S1-3: let the data file set centre and size of each volume, and fill them for the
   `yak1` from its mesh. This changes who gets hit, so it needs the full gate. Then measure the fleet.
2. S1-1 and S2-3: compute hole positions from the skin instead of a table per aircraft, and clear them on
   reset. This repairs all aircraft at once.
3. S1-4, S1-5, S2-1: stowed gear, folding legs, pins. The `yak1` has 555 triangles left under its
   60,000 limit, so the stowed parts must reuse meshes or save triangles elsewhere.
4. S1-6, S2-4, S2-5: rails and bombs in `loadouts.json`.
5. S2-2: the owner decided on 2026-12-26 that the tailwheel stays down.

## Fixes

| Finding | What changed | Check |
| --- | --- | --- |
| S0-1 | `game/assets/aircraft/yak1/damage.json` sets centre and size of 21 volumes, measured on LOD0 by `tools/blender/build_hit_volumes.py`. `AircraftLoader` reads it. Without the file an aircraft keeps the generic boxes. | skin of wing, tailplane and fin inside the volumes: 0 / 0 / 0 / 63 % before, 99 % now; `AirframeHitVolumeDataTests` |
| S1-2 | Stubs get their size from the skin section at the cut (`FitStubToSkin`), on all aircraft where the cut meets the skin. | captures of all eight cuts |
| S1-3 | Cuts follow from the measured volumes. The inner wing starts 90 mm outboard of the fuselage, so the ragged edge no longer opens the cabin side. | captures: fuselage, tailplane and fin stay whole |
| S1-1 | `SkinAnchorModel` finds 40 to 52 places on the skin of each of the 47 models. The tables are gone. Holes were also stretched about five times along the fuselage (scaled in model axes); now they are round. | `SkinAnchorModelTests`, run on 47 models |
| S2-3 | Holes and the scorch mark go when the damage is reset, holes on a lost panel are hidden, tyres and hubs come back. | captures after gear loss and reset |
| S1-4, S1-5 | The legs swing 84 degrees into the wells. The outer door is pressed to the wing skin, a new inner door closes the rest of the opening. The wheel is 40 to 60 mm thicker than the wing allows, so the leg disappears behind the shut doors in the last 4 % of the travel. | 0 mm above the wing up to that point; 59,653 triangles (limit 60,000) |
| S2-1 | The pins sink 105 mm into the wing with the leg. | captures |
| S1-6 | Rails at y 2.45, 2.65 and 2.85, front at the leading edge, on their struts. | captures; spacing from one oblique photograph |
| S2-4 | Bombs at y 2.10: 0.10 m between the FAB-100 and the open door. | computed |
| S2-5 | Bomb holders are sourced (below); the name "DZ-40" is not and is gone. | - |
| S2-2 | `HasFixedTailwheel` and the gear entry keep the wheel down. | captures, `FleetExteriorKinematicsTests` |

Sources for the stores: GKO resolution 1663 of 26 April 1942 on bomb holders for the Yak-1 and Yak-7
([prlib.ru](https://www.prlib.ru/en/item/1346743)); six RS-82 on series 43 to 65 and bomb holders from
spring 1942 ([airpages.ru](https://airpages.ru/eng/ru/yak1.shtml)).

The fully closed wells are a choice. A period report names full closing as an extra measure, so on many
aircraft part of the wheel showed. The model has no room for the wheel in the wing.

As on the Bf 109, the fixed tailwheel is visual only. With `"retractable": false` in the physics, a belly
landing no longer strikes the propeller, which is wrong.

## Hit volumes of the fleet (measured, not changed)

Done since in [spec 0122](0122-fleet-hit-volumes.md); the tool is now `tools/build_hit_volumes.py`.

Share of the drawn skin inside a hit volume, other 46 aircraft, `build_hit_volumes.py -- --report`:

| Panel | Median | Best | Aircraft with 0 % |
| --- | --- | --- | --- |
| Inner wing | 9 % | 49 % | 11 |
| Outer wing | 15 % | 61 % | 14 |
| Tailplane | 0 % | 87 % | 28 |

So S0-1 is a fault of the whole fleet. `--write` works for single-engined fighters; other types need a
segmentation with nacelles and two fins. This changes who gets hit, so it needs its own spec and gate.
The stowed gear of `yak9`, `la5fn` and `la7` followed in [spec 0124](0124-vvs-stowed-gear.md).

## Method

- Temporary shot list in the damage showcase (removed again), flown at 72 m/s, because at 135 m/s the
  lowered gear is torn off. Three loadouts, 17 damage and gear states, and the standard showcase.
- Hole anchors, store positions and hit volumes compared with `yak1_lod0.glb` by ray casts.
- Photographs have no open licence: looked at and measured only, not stored in the repository.

## Not covered

Remote aircraft in multiplayer, LOD1 and LOD2 in these states, belly landing, cockpit view of damage.

## Changelog

- 2026-12-26: review done, findings listed.
- 2026-12-26: all findings fixed; hit volumes of the fleet measured.
