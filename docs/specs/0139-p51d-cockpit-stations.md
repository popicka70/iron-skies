# 0139 — P-51D cockpit on measured stations

**Status:** active
**Updated:** 2026-12-27
**Area:** aircraft art, cockpit, tools

## Goal

The owner reported that the instrument panel of the P-51D-25 stands too far back and too high, and that the pilot
position may be wrong. Done means: the pilot's eye and the main parts stand where drawings and photos of the real
aircraft put them, a gate keeps them there, and an independent comparison with the photos finds no large difference.

## Current state

Before: eye 0.57 m behind the windscreen bow; the panel in the bow, 0.37 m too far aft and 0.13 m too high, with
landscape on both sides of it; a padded coaming that no photo shows; floor 0.25 m too high. All eight geometry checks
passed, because none of them compared a position with a reference.

## Requirements and constraints

- References are measured only; none ships (`reference-photos/p51d-25/`, git-ignored).
- Over-nose line through the armour glass at or below -1.0 deg, boreline on the reflector glass, no hull holes.
- Package size: the cockpit file grows from 6.32 to 7.09 MB (budget note, no texture change).
- The exterior model stays as it is: its windscreen and hood set the frames of the cockpit.

## Plan

1. [x] Metric for part positions: `tools/cockpit_geometry/layout.py`, loop `cockpit-layout`
   ([PR 117](https://github.com/popicka70/iron-skies/pull/117)).
2. [x] Stations with source and tolerance in `art/aircraft/p51d-25/cockpit_geometry.toml` `[layout]`; eye at
   `(0, 0.71, -0.74)` in every mirror.
3. [x] Gate: `[skin] inside_boxes` (each box is proved to be inside the hull), `[thresholds] panel_angle_deg` for a
   measured panel tilt.
4. [x] Builder: panel under the windscreen, open well, crash bar, K-14A at its real size, centre switch panel, fuel
   selector, floor and footwell, firewall, seat, armour, harness, consoles, release bar, black frames.
5. [x] Independent comparison with the photos (reviewers who did not know which version was new), corrections: slit
   ahead of the windscreen, posts that flow into the arch, domed sight pad, cords, white panel line, hood rail,
   throttle grip, belts, seat sides, pedals at x 0.23, round oxygen regulator, night lamp under the sight.
6. [ ] Gate, pull request, rebuild of the owner's checkout.

## Acceptance and verification

```bash
flock /tmp/iron-skies-blender.lock blender --background --python tools/blender/check_cockpit_geometry.py -- --aircraft p51d-25 --strict-controls
python3 tools/measure_windscreen_geometry.py --check
flock /tmp/iron-skies-gpu.lock ./tools/cockpit_smoke_test.sh p51d-25
```

## Risks and decisions

- **Frame of reference.** The windscreen bow of the exterior model stands 6-8 cm ahead of the one on NAA drawing
  109-00-109. The cockpit follows the model's bow, so distances between pilot, bow, panel and sight are right and the
  whole station is 0.08 m ahead of the drawing.
- **Panel angle.** The general limit of 25 deg between panel normal and eye does not fit this aircraft: the real panel
  leans 5.4 deg and the eye is 0.38 m above its middle, which gives 28 deg. The limit is 30 deg here, and the tilt
  itself is now checked against the reference.
- **Width of the black frame.** From the seat the frame looks heavy. The drawing gives about 5 cm of windscreen frame
  and 5 cm of hood frame; the model has 8.5 cm together, so it stays. The photos were taken with the hood open.
- **Wall colour.** The J 26 is yellow-olive after an overhaul; the cockpit keeps Interior Green FS 34151.
- **Interior mirror removed.** No reference shows one inside; restored aircraft carry it outside on the bow.

## Remaining work

- Exterior against NAA 109-00-109: bow 6-8 cm too far forward, windscreen foot at y 1.49 instead of 1.36, hood crown
  0.08 m too high, spine behind the hood 0.11-0.14 m too low, lower corner of the windscreen side pane 7 cm too high
  (this makes the black wall under the glass). A separate change; the cockpit then moves with the bow.
- Placards on the port sill (diving speeds, flap limits, maker's plate) and lettering on the trim wheels.
- The pedals are in place but hidden behind the lower edge of the panel from the normal eye point; the photos that show
  them were taken 0.25 m lower.
- `[layout]` for the other aircraft.

## Changelog

- 2026-12-27 — stations, gate, rebuilt cockpit.
