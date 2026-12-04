# Cockpit geometry calibration baseline — 2026-12-04 (round 2)

Generated after the orchestrator's main merge and Astra's rebuilt Spitfire IX exterior. The gate reports authored parts, not connected GLB islands: every red overlay belongs to one of the ranked historical defects below, and every aircraft has at most 20 crop links. The original calibration was a failing baseline; resolved row summaries and the preserved ranked evidence now show the subsequent measured fixes.

## Calibrated fleet table

| Aircraft | Authored-part defects | Glazing | Frames | Floating | Skin visibility | Pilot/view |
| --- | ---: | --- | --- | --- | --- | --- |
| spitfire-mk9 | **0 (8 baseline)** | PASS 4.61 mm | PASS 5.56 mm | PASS | PASS | PASS |
| spitfire-mk14 | **0 (20 baseline)** | PASS 9.07 mm | PASS 5.56 mm | PASS | PASS | PASS |
| tempest-v | **0 (19 baseline)** | PASS 5.62 mm | PASS 6.18 mm | PASS | PASS | PASS 23.19° |
| bf109-g6 | **0 (10 baseline)** | PASS 2.38 mm | PASS 7.73 mm | PASS | PASS | PASS |
| bf109-k4 | **0 (2 baseline)** | PASS 2.50 mm | PASS 9.28 mm | PASS | PASS | PASS |
| fw190-a8 | **0 (18 baseline)** | PASS 8.42 mm | PASS 17.56 mm | PASS | PASS | PASS 0.00/17.50 mm |
| fw190-d9 | **0 (18 baseline)** | PASS 0.00 mm | PASS 29.99 mm | PASS | PASS | PASS 0.00/17.50 mm |
| p51d-25 | **0 (18 baseline)** | PASS 1.90 mm | PASS 5.56 mm | PASS | PASS | PASS 10.00/2.50 mm |
| p47d-25 | **0 (11 baseline)** | PASS 0.00 mm | PASS 7.42 mm | PASS | PASS | PASS 16.88 deg |
| typhoon-1b | **0 (15 baseline)** | PASS 0.01 mm | PASS 6.80 mm | PASS | PASS | PASS 19.65° |

## What changed from round 1

- Export keeps an `_PART_ID` glTF vertex attribute and a compact `<id>_cockpit_parts.json` sidecar. The checker restores the pre-join authored name, then applies every gate per part. Rivets, screws, labels, needles and other TOML-declared detail are not standalone support failures.
- All ten rebuilt cockpit GLBs have identical pre/post `POSITION` and index accessor bytes. `python3 tools/check_cockpit_parts.py <before> <after>` prints `_PART_ID present`, identical SHA-256 values and zero unknown part names. After the Spitfire geometry fix, authored-part counts are 1,631 (IX), 1,628 (XIV), 1,621 (Tempest), 1,260/1,528 (G-6/K-4), 813 (A-8), 773 (D-9), 720 (P-51D), 694 (P-47D) and 483 (Typhoon).
- Glazing classification now follows the authored builder: A-8/D-9 `ArmourPane` is **internal** and measured to `Windscreen armour rebate`, while hood and quarter panes remain measured to LOD0 `Canopy`. The D-9 90.60 mm result is therefore the pane's real 100 mm offset from its own rebate, not a 104 mm canopy false positive.
- Skin tests no longer use parity on the open shells. Twenty-four exterior viewpoints (12 azimuths × two elevations) ray-cast to part samples; hits through `Canopy` are excluded and a view is a penetration only when the part remains visibly unoccluded outside the shell by >5 mm. The configured inner cockpit volume avoids treating the intended cutaway interior as an exterior sample. Frame/glazing objects are de-duplicated into their own gates.
- The console and JSON now report `defect_count` in authored parts. Red overlays are created only for the ranked defects. The refreshed crops use the authored-part bounding box from the forward/aft pilot eye, then dim everything except the red defect.
- Thresholds did not change. The calibration corrected provenance, target surfaces, detail classification and open-shell testing.

## Eye transform and reflector investigation

`AircraftVisual` still instantiates the cockpit at identity. `Main.cs` supplies no lateral eye offset for any fighter, and the checker converts Godot aft/up to Blender `(0, -aft, up)` with the existing unit test. In G-6/K-4 the 36.00 mm lateral sight error came from the authored reflector: the four corners were centred at x=+0.036 m, while the eye is x=0. It was sight placement, not the eye datum. The fix centres the complete Revi 16 B assembly at x=0, reducing lateral error to 0.00 mm. The Smithsonian G-6/R3 CC0 cockpit photograph by Eric Long shows the sight over the centre control column ([source record](../../art/aircraft-references.md#messerschmitt-bf-109-g-6)). The Fw 190 reflector is similarly at x=+0.017 m. The P-51D and Typhoon reflectors remain within the configured lateral/vertical tolerances.

## Calibration acceptance

- **Spitfire IX:** resolved 2026-12-04 at **0 defects**. The accepted
  exterior remains at **4.61 mm** glazing fit; the hood/armour bridge closes
  the historical 37.62 mm mount gap, the frame worst is **5.56 mm**, and all
  four control/support gaps now pass without a colour or layout change.
- **Spitfire XIVe:** resolved 2026-12-04 at **0 defects**. The retained
  clear-view exterior now fits armour/hood/quarters at **9.07 mm** worst, the
  mount gap is **0.00 mm**, frame worst is **5.56 mm**, and floating/skin gates
  pass. The former rectangular windscreen members are one swept bow.
- **D-9 armour false positive:** gone. `ArmourPane` is targeted at its own rebate, and frame-to-pane distance passes. The remaining 90.60 mm value is a real frame/glass displacement visible in the crop; the exterior-canopy comparison no longer exists.
- **Bf 109 G-6/K-4 fix round:** the two rows are now resolved with zero
  authored-part defects. G-6 glazing is 2.38 mm worst case and the armour
  mount gap is 0.00 mm; K-4 remains at 2.50 mm. Their reflector lateral
  error is 0.00 mm and every floating/frame gate passes. The links below are
  the regenerated *baseline* evidence, not current failures.
- **Human-agreement review:** each aircraft below names and links every top crop. Crops show specific rails, panes, supports, seals, dials or panel orientation. The gate no longer paints almost every frame and panel red.

## Ranked defects and reviewed crops

### spitfire-mk9 — 0 authored-part defects (8 baseline)

**Resolved 2026-12-04.** The owner-accepted look is unchanged. The
hood/armour bridge closes 37.62 → 0.00 mm, the armour extrusions close
21.03/15.72/15.72 → 5.56 mm worst, and the boot/brake/compass/radio supports
all pass. Historical crops remain below; the final gate has zero defects.

[pilot](geometry/spitfire-mk9-pilot.jpg) · [top](geometry/spitfire-mk9-top.jpg) · [side](geometry/spitfire-mk9-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `HoodPane / ArmourPane` | `glazing_fit` | 37.62 mm | 5.00 mm | [view](geometry/spitfire-mk9-defects/01-hoodpane-armourpane.jpg) |
| 2 | `Column boot` | `floating_parts` | 21.23 mm | 5.00 mm | [view](geometry/spitfire-mk9-defects/02-column-boot.jpg) |
| 3 | `Brake hand lever` | `floating_parts` | 11.17 mm | 5.00 mm | [view](geometry/spitfire-mk9-defects/03-brake-hand-lever.jpg) |
| 4 | `Windscreen armour extrusion` | `frames_hug_glass` | 21.03 mm | 10.00 mm | [view](geometry/spitfire-mk9-defects/04-windscreen-armour-extrusion.jpg) |
| 5 | `Compass bracket` | `floating_parts` | 8.39 mm | 5.00 mm | [view](geometry/spitfire-mk9-defects/05-compass-bracket.jpg) |
| 6 | `Windscreen armour extrusion.003` | `frames_hug_glass` | 15.72 mm | 10.00 mm | [view](geometry/spitfire-mk9-defects/06-windscreen-armour-extrusion-003.jpg) |
| 7 | `Windscreen armour extrusion.001` | `frames_hug_glass` | 15.72 mm | 10.00 mm | [view](geometry/spitfire-mk9-defects/07-windscreen-armour-extrusion-001.jpg) |
| 8 | `Braided radio lead` | `floating_parts` | 5.62 mm | 5.00 mm | [view](geometry/spitfire-mk9-defects/08-braided-radio-lead.jpg) |

### spitfire-mk14 — 0 authored-part defects (20 baseline)

**Resolved 2026-12-04.** Exterior-sampled armour and quarter panes reduce
the 65.13 mm mount and 64.38/64.22 mm glazing failures to 0.00 mm mount and
9.07 mm worst glazing. One continuous bow replaces the flat top beam and
pillars, frame worst is 5.56 mm, and all support/skin defects pass. Historical
crops remain below; the final gate has zero defects.

[pilot](geometry/spitfire-mk14-pilot.jpg) · [top](geometry/spitfire-mk14-top.jpg) · [side](geometry/spitfire-mk14-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `HoodPane / ArmourPane` | `glazing_fit` | 65.13 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/01-hoodpane-armourpane.jpg) |
| 2 | `ArmourPane` | `glazing_fit` | 64.38 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/02-armourpane.jpg) |
| 3 | `Perspex quarter` | `glazing_fit` | 64.38 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/03-perspex-quarter.jpg) |
| 4 | `Perspex quarter.001` | `glazing_fit` | 64.22 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/04-perspex-quarter-001.jpg) |
| 5 | `Sutton shoulder strap` | `floating_parts` | 29.06 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/05-sutton-shoulder-strap.jpg) |
| 6 | `Sutton shoulder strap.001` | `floating_parts` | 29.06 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/06-sutton-shoulder-strap-001.jpg) |
| 7 | `Column boot` | `floating_parts` | 21.23 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/07-column-boot.jpg) |
| 8 | `Cockpit sill.001` | `floating_parts` | 18.52 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/08-cockpit-sill-001.jpg) |
| 9 | `Brake hand lever` | `floating_parts` | 11.17 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/09-brake-hand-lever.jpg) |
| 10 | `Compass bracket` | `floating_parts` | 8.39 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/10-compass-bracket.jpg) |
| 11 | `Armour polished edges` | `skin_penetration` | 8.32 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/11-armour-polished-edges.jpg) |
| 12 | `Windscreen armour extrusion.003` | `frames_hug_glass` | 15.82 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/12-windscreen-armour-extrusion-003.jpg) |
| 13 | `Windscreen armour extrusion.001` | `frames_hug_glass` | 15.67 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/13-windscreen-armour-extrusion-001.jpg) |
| 14 | `Windscreen armour extrusion.002` | `frames_hug_glass` | 14.06 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/14-windscreen-armour-extrusion-002.jpg) |
| 15 | `Armour polished edges` | `floating_parts` | 6.98 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/15-armour-polished-edges.jpg) |
| 16 | `HoodPane` | `glazing_fit` | 13.36 mm | 10.00 mm | [view](geometry/spitfire-mk14-defects/16-hoodpane.jpg) |
| 17 | `Windscreen sill fairing.001` | `skin_penetration` | 6.44 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/17-windscreen-sill-fairing-001.jpg) |
| 18 | `Windscreen sill fairing` | `skin_penetration` | 6.44 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/18-windscreen-sill-fairing.jpg) |
| 19 | `Gyro sight range drum` | `floating_parts` | 6.00 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/19-gyro-sight-range-drum.jpg) |
| 20 | `Braided radio lead` | `floating_parts` | 5.62 mm | 5.00 mm | [view](geometry/spitfire-mk14-defects/20-braided-radio-lead.jpg) |

### tempest-v — 0 authored-part defects (19 baseline)

The crops localize mirror/runner and hood-seal visibility, quarter/armour glazing offsets, loose controls/supports, and an 84.67° panel normal. The panel issue is visible as the face turned away from the eye, not a threshold ambiguity.

**Resolved 2026-12-04.** The exterior Series-2 bubble remains unchanged and
proved correct. Exact bubble-ring quarters reduce 32.14/31.99 mm to
3.21/3.07 mm, armour glazing reduces 25.74 to 0.59 mm, the mount gap is
0.00 mm and the worst classified frame section is 6.18 mm. Mirror, hood-seal,
runner and control/strap/radio parts now stay inside supported structure.
The isolated black panel face changes 84.67° to 23.19° and the Gyro Gunsight
Mk II remains centred at 0.00 mm lateral / 0.00 mm vertical. The final gate
has zero defects. Historical ranked rows remain below.

[pilot](geometry/tempest-v-pilot.jpg) · [top](geometry/tempest-v-top.jpg) · [side](geometry/tempest-v-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Mirror casting` | `skin_penetration` | 48.72 mm | 5.00 mm | [view](geometry/tempest-v-defects/01-mirror-casting.jpg) |
| 2 | `Mirror silvered face` | `skin_penetration` | 38.05 mm | 5.00 mm | [view](geometry/tempest-v-defects/02-mirror-silvered-face.jpg) |
| 3 | `Sutton shoulder strap` | `floating_parts` | 29.06 mm | 5.00 mm | [view](geometry/tempest-v-defects/03-sutton-shoulder-strap.jpg) |
| 4 | `Sutton shoulder strap.001` | `floating_parts` | 29.06 mm | 5.00 mm | [view](geometry/tempest-v-defects/04-sutton-shoulder-strap-001.jpg) |
| 5 | `Sliding runner.001` | `skin_penetration` | 27.19 mm | 5.00 mm | [view](geometry/tempest-v-defects/05-sliding-runner-001.jpg) |
| 6 | `Column boot` | `floating_parts` | 21.23 mm | 5.00 mm | [view](geometry/tempest-v-defects/06-column-boot.jpg) |
| 7 | `instrument_panel` | `pilot_clearance_view` | 84.67 deg | 25.00 deg | [view](geometry/tempest-v-defects/07-instrument-panel.jpg) |
| 8 | `Perspex quarter.001` | `glazing_fit` | 32.14 mm | 10.00 mm | [view](geometry/tempest-v-defects/08-perspex-quarter-001.jpg) |
| 9 | `Perspex quarter` | `glazing_fit` | 31.99 mm | 10.00 mm | [view](geometry/tempest-v-defects/09-perspex-quarter.jpg) |
| 10 | `ArmourPane` | `glazing_fit` | 25.74 mm | 10.00 mm | [view](geometry/tempest-v-defects/10-armourpane.jpg) |
| 11 | `Windscreen sealing strip` | `frames_hug_glass` | 25.56 mm | 10.00 mm | [view](geometry/tempest-v-defects/11-windscreen-sealing-strip.jpg) |
| 12 | `Rudder pedal crossbar` | `floating_parts` | 12.62 mm | 5.00 mm | [view](geometry/tempest-v-defects/12-rudder-pedal-crossbar.jpg) |
| 13 | `Hood seal` | `skin_penetration` | 11.49 mm | 5.00 mm | [view](geometry/tempest-v-defects/13-hood-seal.jpg) |
| 14 | `Brake hand lever` | `floating_parts` | 11.17 mm | 5.00 mm | [view](geometry/tempest-v-defects/14-brake-hand-lever.jpg) |
| 15 | `HoodPane / ArmourPane` | `glazing_fit` | 10.17 mm | 5.00 mm | [view](geometry/tempest-v-defects/15-hoodpane-armourpane.jpg) |
| 16 | `Armour polished edges` | `floating_parts` | 8.85 mm | 5.00 mm | [view](geometry/tempest-v-defects/16-armour-polished-edges.jpg) |
| 17 | `ArmourPane` | `floating_parts` | 8.85 mm | 5.00 mm | [view](geometry/tempest-v-defects/17-armourpane.jpg) |
| 18 | `Sliding runner` | `floating_parts` | 6.20 mm | 5.00 mm | [view](geometry/tempest-v-defects/18-sliding-runner.jpg) |
| 19 | `Braided radio lead` | `floating_parts` | 5.62 mm | 5.00 mm | [view](geometry/tempest-v-defects/19-braided-radio-lead.jpg) |

### bf109-g6 — 10 authored-part defects in the pre-fix baseline (resolved: 0)

The crops show the G-6 flat canopy defect directly: 61.99 mm quarter glazing, a 101.81 mm Erla/armour mount gap, a 22.22 mm bow gap, fuel line and rear-armour support offsets. The 36 mm sight error is the sight casting at x=+0.036 m; Main.cs supplies x=0.

**Resolved:** the 65-point panelled Erla exterior ring is now shared by the
glass, bows and quarters. The final gate reports 2.38 mm worst glazing,
0.00 mm mount gap, 0.69 mm worst bow gap, 0.14 mm seal gap and zero
floating/pilot defects.

[pilot](geometry/bf109-g6-pilot.jpg) · [top](geometry/bf109-g6-top.jpg) · [side](geometry/bf109-g6-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Erla glazing / ArmourPane` | `glazing_fit` | 101.81 mm | 5.00 mm | [view](geometry/bf109-g6-defects/01-erla-glazing-armourpane.jpg) |
| 2 | `FuelLine` | `floating_parts` | 34.79 mm | 5.00 mm | [view](geometry/bf109-g6-defects/02-fuelline.jpg) |
| 3 | `ArmourPane` | `glazing_fit` | 61.99 mm | 10.00 mm | [view](geometry/bf109-g6-defects/03-armourpane.jpg) |
| 4 | `Flat windscreen quarter` | `glazing_fit` | 61.99 mm | 10.00 mm | [view](geometry/bf109-g6-defects/04-flat-windscreen-quarter.jpg) |
| 5 | `Flat windscreen quarter.001` | `glazing_fit` | 61.99 mm | 10.00 mm | [view](geometry/bf109-g6-defects/05-flat-windscreen-quarter-001.jpg) |
| 6 | `Erla glazing` | `glazing_fit` | 59.20 mm | 10.00 mm | [view](geometry/bf109-g6-defects/06-erla-glazing.jpg) |
| 7 | `Bow seal.004` | `frames_hug_glass` | 33.21 mm | 10.00 mm | [view](geometry/bf109-g6-defects/07-bow-seal-004.jpg) |
| 8 | `RearArmourPane` | `floating_parts` | 11.11 mm | 5.00 mm | [view](geometry/bf109-g6-defects/08-reararmourpane.jpg) |
| 9 | `Straight Erla bow.004` | `frames_hug_glass` | 22.22 mm | 10.00 mm | [view](geometry/bf109-g6-defects/09-straight-erla-bow-004.jpg) |
| 10 | `ReflectorPane` | `pilot_clearance_view` | 36.00 mm | 25.00 mm | [view](geometry/bf109-g6-defects/10-reflectorpane.jpg) |

### bf109-k4 — 2 authored-part defects in the pre-fix baseline (resolved: 0)

The K-4 canopy BVH reproduces 2.50 mm and every frame member passes. The only two ranked defects are the 34.79 mm FuelLine support gap and the 36 mm reflector lateral offset. The crop confirms that the sight, not the eye datum, is displaced.

**Resolved:** the placard is on the starboard enclosure and the complete Revi
assembly is on x=0. The final gate remains at 2.50 mm canopy fit with zero
floating or pilot-view defects.

[pilot](geometry/bf109-k4-pilot.jpg) · [top](geometry/bf109-k4-top.jpg) · [side](geometry/bf109-k4-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `FuelLine` | `floating_parts` | 34.79 mm | 5.00 mm | [view](geometry/bf109-k4-defects/01-fuelline.jpg) |
| 2 | `ReflectorPane` | `pilot_clearance_view` | 36.00 mm | 25.00 mm | [view](geometry/bf109-k4-defects/02-reflectorpane.jpg) |

### fw190-a8 — 0 authored-part defects (18 baseline)

The internal ArmourPane now passes at 0.00 mm to its own rebate (the old exterior false positive is gone). Ranked crops show the 66 mm Power label/support issue, cable saddle gaps, a 25.52 mm liner outside view, 35.13 mm sliding sill frame sections, and the 17.50 mm reflector offset.

The fix narrows the liner to remove the 25.52 mm exterior intrusion, carries
the internal armour on measured retainer straps, places the hydraulic conduit
on its seat rail and clamps every saddle on the tube, attaches the grip guard
and tank selector, densifies the continuous sill/track members to a 17.56 mm
section, and centres the Revi assembly. Final glazing is 8.42 mm, floating and
skin checks pass, and the reflector is 0.00 mm lateral / 17.50 mm vertical.
No TOML exception or threshold change was added. The historical ranked rows
below preserve the calibration evidence.

[pilot](geometry/fw190-a8-pilot.jpg) · [top](geometry/fw190-a8-top.jpg) · [side](geometry/fw190-a8-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Continuous formed cockpit liner` | `skin_penetration` | 25.52 mm | 5.00 mm | [view](geometry/fw190-a8-defects/01-continuous-formed-cockpit-liner.jpg) |
| 2 | `ArmourPane` | `floating_parts` | 16.21 mm | 5.00 mm | [view](geometry/fw190-a8-defects/02-armourpane.jpg) |
| 3 | `Cable saddle.010` | `floating_parts` | 11.38 mm | 5.00 mm | [view](geometry/fw190-a8-defects/03-cable-saddle-010.jpg) |
| 4 | `Cable saddle.004` | `floating_parts` | 11.35 mm | 5.00 mm | [view](geometry/fw190-a8-defects/04-cable-saddle-004.jpg) |
| 5 | `Cable saddle.012` | `floating_parts` | 11.30 mm | 5.00 mm | [view](geometry/fw190-a8-defects/05-cable-saddle-012.jpg) |
| 6 | `Cable saddle.005` | `floating_parts` | 10.57 mm | 5.00 mm | [view](geometry/fw190-a8-defects/06-cable-saddle-005.jpg) |
| 7 | `Seat rail hydraulic conduit` | `floating_parts` | 10.44 mm | 5.00 mm | [view](geometry/fw190-a8-defects/07-seat-rail-hydraulic-conduit.jpg) |
| 8 | `Grip guard` | `floating_parts` | 8.10 mm | 5.00 mm | [view](geometry/fw190-a8-defects/08-grip-guard.jpg) |
| 9 | `Cable saddle.014` | `floating_parts` | 7.59 mm | 5.00 mm | [view](geometry/fw190-a8-defects/09-cable-saddle-014.jpg) |
| 10 | `Cable saddle.009` | `floating_parts` | 7.14 mm | 5.00 mm | [view](geometry/fw190-a8-defects/10-cable-saddle-009.jpg) |
| 11 | `Cable saddle.006` | `floating_parts` | 6.31 mm | 5.00 mm | [view](geometry/fw190-a8-defects/11-cable-saddle-006.jpg) |
| 12 | `Cable saddle.011` | `floating_parts` | 5.18 mm | 5.00 mm | [view](geometry/fw190-a8-defects/12-cable-saddle-011.jpg) |
| 13 | `Tank selector` | `floating_parts` | 5.16 mm | 5.00 mm | [view](geometry/fw190-a8-defects/13-tank-selector.jpg) |
| 14 | `Sliding canopy sill` | `frames_hug_glass` | 35.13 mm | 35.00 mm | [view](geometry/fw190-a8-defects/14-sliding-canopy-sill.jpg) |
| 15 | `Sliding canopy sill.001` | `frames_hug_glass` | 35.13 mm | 35.00 mm | [view](geometry/fw190-a8-defects/15-sliding-canopy-sill-001.jpg) |
| 16 | `Canopy track` | `frames_hug_glass` | 35.00 mm | 35.00 mm | [view](geometry/fw190-a8-defects/16-canopy-track.jpg) |
| 17 | `Canopy track.001` | `frames_hug_glass` | 35.00 mm | 35.00 mm | [view](geometry/fw190-a8-defects/17-canopy-track-001.jpg) |
| 18 | `ReflectorPane` | `pilot_clearance_view` | 17.50 mm | 25.00 mm | [view](geometry/fw190-a8-defects/18-reflectorpane.jpg) |

### fw190-d9 — 0 authored-part defects (18 baseline)

ArmourPane is no longer compared to the exterior: its 90.60 mm distance is measured to its own `Windscreen armour rebate`. The crop shows a real 100 mm aft-shifted pane/frame mismatch; the frame members themselves pass the glass fit after target correction. Other crops localize dial and support placement plus the 17.50 mm reflector offset.

The D-9 translation wrapper now shifts `strip`, screw and instrument helper
output exactly once; the armour and rebate use the unshifted D-9 canopy
coordinate. The hood samples the exterior's 16×21 ring grid, while continuous
frame rings remain dense enough to hold a 29.99 mm section. Dials, bracing,
controls, conduit and starboard looms are attached to their structure. The
90.60 mm armour fit and 11.26 mm hood fit are both 0.00 mm; floating/skin checks
pass and the Revi is 0.00 mm lateral / 17.50 mm vertical. No exception or
threshold change was added. The historical ranked rows below preserve the
calibration evidence.

[pilot](geometry/fw190-d9-pilot.jpg) · [top](geometry/fw190-d9-top.jpg) · [side](geometry/fw190-d9-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `OilTemp dial` | `floating_parts` | 159.59 mm | 5.00 mm | [view](geometry/fw190-d9-defects/01-oiltemp-dial.jpg) |
| 2 | `Fuel dial` | `floating_parts` | 156.33 mm | 5.00 mm | [view](geometry/fw190-d9-defects/02-fuel-dial.jpg) |
| 3 | `Climb dial` | `floating_parts` | 100.20 mm | 5.00 mm | [view](geometry/fw190-d9-defects/03-climb-dial.jpg) |
| 4 | `ArmourPane` | `glazing_fit` | 90.60 mm | 10.00 mm | [view](geometry/fw190-d9-defects/04-armourpane.jpg) |
| 5 | `Airspeed dial` | `floating_parts` | 22.84 mm | 5.00 mm | [view](geometry/fw190-d9-defects/05-airspeed-dial.jpg) |
| 6 | `Pressure dial` | `floating_parts` | 19.25 mm | 5.00 mm | [view](geometry/fw190-d9-defects/06-pressure-dial.jpg) |
| 7 | `Armour bracing arm.001` | `floating_parts` | 14.94 mm | 5.00 mm | [view](geometry/fw190-d9-defects/07-armour-bracing-arm-001.jpg) |
| 8 | `PropPitch dial` | `floating_parts` | 13.03 mm | 5.00 mm | [view](geometry/fw190-d9-defects/08-proppitch-dial.jpg) |
| 9 | `Tank selector` | `floating_parts` | 13.03 mm | 5.00 mm | [view](geometry/fw190-d9-defects/09-tank-selector.jpg) |
| 10 | `Armour bracing arm` | `floating_parts` | 11.25 mm | 5.00 mm | [view](geometry/fw190-d9-defects/10-armour-bracing-arm.jpg) |
| 11 | `Cable saddle.008` | `floating_parts` | 11.05 mm | 5.00 mm | [view](geometry/fw190-d9-defects/11-cable-saddle-008.jpg) |
| 12 | `Grip guard` | `floating_parts` | 8.10 mm | 5.00 mm | [view](geometry/fw190-d9-defects/12-grip-guard.jpg) |
| 13 | `Loom behind console.003` | `floating_parts` | 6.32 mm | 5.00 mm | [view](geometry/fw190-d9-defects/13-loom-behind-console-003.jpg) |
| 14 | `ArmourPane` | `floating_parts` | 5.97 mm | 5.00 mm | [view](geometry/fw190-d9-defects/14-armourpane.jpg) |
| 15 | `Boost dial` | `floating_parts` | 5.67 mm | 5.00 mm | [view](geometry/fw190-d9-defects/15-boost-dial.jpg) |
| 16 | `HoodPane` | `glazing_fit` | 11.26 mm | 10.00 mm | [view](geometry/fw190-d9-defects/16-hoodpane.jpg) |
| 17 | `Loom behind console.004` | `floating_parts` | 5.34 mm | 5.00 mm | [view](geometry/fw190-d9-defects/17-loom-behind-console-004.jpg) |
| 18 | `ReflectorPane` | `pilot_clearance_view` | 17.50 mm | 25.00 mm | [view](geometry/fw190-d9-defects/18-reflectorpane.jpg) |

### p51d-25 — 0 defects (18 baseline)

The crops isolate trim/release/control support gaps, the windscreen seal/rail skin view, 29.03 mm armour glazing, 48.21 mm rail sections and the 50.60 mm instrument visor. Pilot clearance, sight and panel checks pass.

[pilot](geometry/p51d-25-pilot.jpg) · [top](geometry/p51d-25-top.jpg) · [side](geometry/p51d-25-side.jpg)

**Resolved 2026-12-04.** The final gate has zero failures: glazing 1.90 mm,
frame section worst 5.56 mm, floating/skin PASS, sight 10.00/2.50 mm. The
historical ranking remains below with the exact source of each fix.

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Instrument visor` | `skin_penetration` | 50.60 mm | 5.00 mm | [view](geometry/p51d-25-defects/01-instrument-visor.jpg) |
| 2 | `Windscreen rubber seal` | `skin_penetration` | 26.43 mm | 5.00 mm | [view](geometry/p51d-25-defects/02-windscreen-rubber-seal.jpg) |
| 3 | `HoodPane / ArmourPane` | `glazing_fit` | 17.53 mm | 5.00 mm | [view](geometry/p51d-25-defects/03-hoodpane-armourpane.jpg) |
| 4 | `ArmourPane` | `glazing_fit` | 29.03 mm | 10.00 mm | [view](geometry/p51d-25-defects/04-armourpane.jpg) |
| 5 | `Emergency hood release` | `floating_parts` | 12.94 mm | 5.00 mm | [view](geometry/p51d-25-defects/05-emergency-hood-release.jpg) |
| 6 | `Release` | `floating_parts` | 12.94 mm | 5.00 mm | [view](geometry/p51d-25-defects/06-release.jpg) |
| 7 | `Sliding track.001` | `skin_penetration` | 11.45 mm | 5.00 mm | [view](geometry/p51d-25-defects/07-sliding-track-001.jpg) |
| 8 | `HoodPane` | `glazing_fit` | 22.66 mm | 10.00 mm | [view](geometry/p51d-25-defects/08-hoodpane.jpg) |
| 9 | `Oxygen hose` | `floating_parts` | 10.27 mm | 5.00 mm | [view](geometry/p51d-25-defects/09-oxygen-hose.jpg) |
| 10 | `Flat windscreen channel` | `frames_hug_glass` | 18.98 mm | 10.00 mm | [view](geometry/p51d-25-defects/10-flat-windscreen-channel.jpg) |
| 11 | `ArmourPane` | `floating_parts` | 8.62 mm | 5.00 mm | [view](geometry/p51d-25-defects/11-armourpane.jpg) |
| 12 | `Quadrant control knob` | `floating_parts` | 8.29 mm | 5.00 mm | [view](geometry/p51d-25-defects/12-quadrant-control-knob.jpg) |
| 13 | `Quadrant control knob.002` | `floating_parts` | 7.25 mm | 5.00 mm | [view](geometry/p51d-25-defects/13-quadrant-control-knob-002.jpg) |
| 14 | `Canopy rail inner face.001` | `frames_hug_glass` | 48.21 mm | 35.00 mm | [view](geometry/p51d-25-defects/14-canopy-rail-inner-face-001.jpg) |
| 15 | `Canopy rail inner face` | `frames_hug_glass` | 48.19 mm | 35.00 mm | [view](geometry/p51d-25-defects/15-canopy-rail-inner-face.jpg) |
| 16 | `Rudder pedal rib.009` | `floating_parts` | 5.52 mm | 5.00 mm | [view](geometry/p51d-25-defects/16-rudder-pedal-rib-009.jpg) |
| 17 | `Rudder pedal rib.001` | `floating_parts` | 5.52 mm | 5.00 mm | [view](geometry/p51d-25-defects/17-rudder-pedal-rib-001.jpg) |
| 18 | `Console wire bundle.003` | `floating_parts` | 5.09 mm | 5.00 mm | [view](geometry/p51d-25-defects/18-console-wire-bundle-003.jpg) |

| Rank(s) | What was wrong / change | Final |
| --- | --- | --- |
| 1 | Visor reached outside the shell; shorten its sweep (`build_p51d_cockpit.py:78`) | 0 skin failures |
| 2 | Rubber seal was double-offset at the windscreen sill; seat and terminate it above the sill (`:34`) | 0 skin failures |
| 3, 4, 8 | Coarse smooth hood and flat armour corners were not on the same 18 loft stations; sample exact ring corners (`:34`) | mount 17.53 → 1.57 mm; armour 29.03 → 1.90 mm; hood 22.66 → 0.00 mm |
| 5, 6 | Release badge/lever were unsupported; add a boss, pin and link (`:236`) | 12.94 mm gap → 0 floating offenders |
| 7 | Sliding track sat outside the shell; move the continuous swept member to the glass edge (`:34`) | 11.45 mm penetration → 0 skin failures |
| 9 | Hose was detached from the starboard wall; add a saddle/pin (`:242`) | 10.27 mm gap → 0 floating offenders |
| 10 | Flat channel missed the curved glazing; sample the exact ring (`:34`) | 18.98 → 0.68 mm worst frame gap |
| 11 | Armour pane was unsupported; sample it on and connect the perimeter channels (`:34`) | 8.62 mm gap → 0 floating offenders |
| 12, 13 | Control knobs stopped short of their levers; enlarge the crossing spindles (`:201`) | 8.29/7.25 mm gaps → 0 floating offenders |
| 14, 15 | Deep rail sheets exceeded the section budget; replace with continuous swept members (`:34`) | 48.21/48.19 → 4.66 mm depth |
| 16, 17 | Pedal ribs only grazed the plate; overlap the rib and plate depth (`:169`) | 5.52 mm gaps → 0 floating offenders |
| 18 | Console loom had no saddle; add six sidewall saddles/clamps (`:252`) | 5.09 mm gap → 0 floating offenders |

### p47d-25 — 0 defects (11 baseline)

The crops show inner flange/seal/closure visibility, detached pedal and wiring pieces, a 12.61 mm hood offset and 41.70 mm canopy-rail sections. The 55.14° panel angle is visible in the eye crop.

[pilot](geometry/p47d-25-pilot.jpg) · [top](geometry/p47d-25-top.jpg) · [side](geometry/p47d-25-side.jpg)

**Resolved 2026-12-04.** The final gate has zero failures: glazing 0.00 mm,
frame section worst 7.42 mm, floating/skin PASS, panel normal 16.88°. The
historical ranking remains below with the exact source of each fix.

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Inner flange.002` | `skin_penetration` | 13.73 mm | 5.00 mm | [view](geometry/p47d-25-defects/01-inner-flange-002.jpg) |
| 2 | `instrument_panel` | `pilot_clearance_view` | 55.14 deg | 25.00 deg | [view](geometry/p47d-25-defects/02-instrument-panel.jpg) |
| 3 | `Braced lower wiring.004` | `floating_parts` | 10.61 mm | 5.00 mm | [view](geometry/p47d-25-defects/03-braced-lower-wiring-004.jpg) |
| 4 | `Glazing seal.002` | `skin_penetration` | 10.60 mm | 5.00 mm | [view](geometry/p47d-25-defects/04-glazing-seal-002.jpg) |
| 5 | `Braced lower wiring` | `floating_parts` | 9.60 mm | 5.00 mm | [view](geometry/p47d-25-defects/05-braced-lower-wiring.jpg) |
| 6 | `HoodPane` | `glazing_fit` | 12.61 mm | 10.00 mm | [view](geometry/p47d-25-defects/06-hoodpane.jpg) |
| 7 | `Cockpit closure` | `skin_penetration` | 6.25 mm | 5.00 mm | [view](geometry/p47d-25-defects/07-cockpit-closure.jpg) |
| 8 | `Braced lower wiring.001` | `floating_parts` | 6.15 mm | 5.00 mm | [view](geometry/p47d-25-defects/08-braced-lower-wiring-001.jpg) |
| 9 | `Canopy rail inner face` | `frames_hug_glass` | 41.70 mm | 35.00 mm | [view](geometry/p47d-25-defects/09-canopy-rail-inner-face.jpg) |
| 10 | `Canopy rail inner face.001` | `frames_hug_glass` | 41.70 mm | 35.00 mm | [view](geometry/p47d-25-defects/10-canopy-rail-inner-face-001.jpg) |
| 11 | `Quadrant handle` | `floating_parts` | 5.37 mm | 5.00 mm | [view](geometry/p47d-25-defects/11-quadrant-handle.jpg) |

| Rank(s) | What was wrong / change | Final |
| --- | --- | --- |
| 1 | Rear flange protruded at the bubble closure; move it inward and classify the real `Inner flange*` (`build_p47d_cockpit.py:47`) | 13.73 mm penetration → 0.01 mm frame gap |
| 2 | Floorboard, horizon ball and upper deck contaminated the panel normal; separate structure from a single forward panel face (`:101`) | 55.14 → 16.88° |
| 3, 5, 8 | Lower wiring looms lacked clips; add saddles and crossing clamps (`:267`) | 10.61/9.60/6.15 mm gaps → 0 floating offenders |
| 4 | Rear rubber seal was duplicated and the front seal was double-offset; remove the rear duplicate and seat the remaining seal (`:47`) | 10.60 mm penetration → 0 skin failures |
| 6 | Hood and flat armour chord missed the coarse bubble triangles; interpolate the pane between exterior stations (`:23`) | 12.61 → 0.00 mm |
| 7 | Rear closure projected through the shell; inset the closure laterally (`:173`) | 6.25 mm penetration → 0 skin failures |
| 9, 10 | Deep rail sheets exceeded the section budget; replace with continuous swept members (`:47`) | 41.70 → 4.66 mm depth |
| 11 | Quadrant handle stopped short of its lever; add a larger crossing spindle (`:225`) | 5.37 mm gap → 0 floating offenders |

**Round-1 material rework.** The first zero-defect P-47 export placed the new
black one-sided face behind an olive support. `build_p47d_cockpit.py:101-106`
now carries a black `CockpitCrackle` face on a 2 mm support web in front of the
green backing. All five owner-eye pairs were regenerated and show the panel
black with gauges seated ahead of it. The parent/final `_PART_ID` material audit
found no P-51D shared-part colour changes. The only P-47D shared changes are
`Deep heelboard` (Crackle → Paint), `Forged instrument support` (Blind → Paint)
and `Upper deck under windscreen` (Crackle → Paint); the stepped black panel is
the restored visible finish.

### typhoon-1b — 0 authored-part defects (15 baseline)

The crops localize sliding rail/sill visibility, detached lines/control parts, 14.99 mm armour glazing and the 35.09° panel angle. The reflector itself remains on the eye line.

**Resolved 2026-12-04.** The late sliding bubble was retained; no exterior
builder or LOD changed. Exact 20-station hood glass and windscreen corners
reduce 14.99 mm armour and 10.28 mm hood fit to 0.01/0.00 mm with a 0.00 mm
mount gap. Continuous inner webs replace the deep duplicate rail/sill
objects and the worst classified frame section is 6.80 mm. Spindles, the
column base, sight pedestal, lever bosses and line retainers support all
formerly floating parts. The isolated black panel face changes 35.09° to
19.65°; the RAF Mk II stays at 4.50 mm lateral / 4.50 mm vertical. The final
gate has zero defects. Historical ranked rows remain below.

[pilot](geometry/typhoon-1b-pilot.jpg) · [top](geometry/typhoon-1b-top.jpg) · [side](geometry/typhoon-1b-side.jpg)

| Rank | Part | Check | Measured | Threshold | Crop |
| ---: | --- | --- | ---: | ---: | --- |
| 1 | `Rudder reach adjuster` | `floating_parts` | 107.95 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/01-rudder-reach-adjuster.jpg) |
| 2 | `Sliding rail web.001` | `skin_penetration` | 30.76 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/02-sliding-rail-web-001.jpg) |
| 3 | `Cabin sill roll.001` | `skin_penetration` | 21.30 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/03-cabin-sill-roll-001.jpg) |
| 4 | `Glazing flange.002` | `skin_penetration` | 15.01 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/04-glazing-flange-002.jpg) |
| 5 | `Clipped control and fluid line.004` | `floating_parts` | 13.76 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/05-clipped-control-and-fluid-line-004.jpg) |
| 6 | `Clipped control and fluid line` | `floating_parts` | 10.89 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/06-clipped-control-and-fluid-line.jpg) |
| 7 | `Clipped control and fluid line.001` | `floating_parts` | 9.84 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/07-clipped-control-and-fluid-line-001.jpg) |
| 8 | `Bent control column` | `floating_parts` | 9.38 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/08-bent-control-column.jpg) |
| 9 | `Reflector bracket` | `floating_parts` | 7.85 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/09-reflector-bracket.jpg) |
| 10 | `ArmourPane` | `glazing_fit` | 14.99 mm | 10.00 mm | [view](geometry/typhoon-1b-defects/10-armourpane.jpg) |
| 11 | `Clipped control and fluid line.003` | `floating_parts` | 7.26 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/11-clipped-control-and-fluid-line-003.jpg) |
| 12 | `instrument_panel` | `pilot_clearance_view` | 35.09 deg | 25.00 deg | [view](geometry/typhoon-1b-defects/12-instrument-panel.jpg) |
| 13 | `Lever handle.002` | `floating_parts` | 6.20 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/13-lever-handle-002.jpg) |
| 14 | `HoodPane / ArmourPane` | `glazing_fit` | 5.81 mm | 5.00 mm | [view](geometry/typhoon-1b-defects/14-hoodpane-armourpane.jpg) |
| 15 | `HoodPane` | `glazing_fit` | 10.28 mm | 10.00 mm | [view](geometry/typhoon-1b-defects/15-hoodpane.jpg) |

## Re-run

```bash
python3 -m unittest discover -s tests/python
./tools/check_all_cockpits.sh
```

Expected baseline exit: 1 after all ten have written JSON, pilot/top/side diagnostics and at most 20 crops each. Rebuild provenance with the aircraft builder's export path, then prove geometry with `tools/check_cockpit_parts.py`; this lane's proof found byte-identical position/index hashes for all ten.
