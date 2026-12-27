# Il-4 (DB-3F) — landing gear research (spec 0136, phase 1)

Body frame: x forward, y right, z down. Tags: [S#] = source below; (estimate) = derived by the researcher;
(from memory) = not found in a source, treat as unverified.

## Summary
Twin-strut main legs (two shock struts with a cross-brace, wheel between them, plus a rear drag strut), one per M-88B
nacelle. PNEUMATIC retraction aft into the nacelle; the lower part of the wheel stays OUT below the nacelle. The tail wheel
is FIXED (it never retracts).

## Main gear
- Two main legs, one wheel each [S1]. Each leg has TWO struts with hydropneumatic shock absorbers, joined by a
  cross-brace, plus a rear strut (drag brace) [S1]. The wheel hangs between the two struts. Photos [S2, S3] show a pair of
  struts above each wheel.
- Tyre: 1000 x 350 mm, later 1000 x 370 mm, 3 +/- 0.2 atm [S1]. About 1.0 m diameter, 0.35-0.37 m wide.
- Brakes: pneumatic, twin-shoe, from the pedals; differential braking [S1].
- Track: about 5.35 m if the leg is on the nacelle centre line (estimate from the GVG two-view [S4], nacelle centres
  ±2.7 m, stylised). The repo has 5.5 m (±2.75), within 3 %.
- Axle position: about 4.6 m behind the nose tip in the side silhouette [S4] (estimate). In the 1943 changes the
  forward offset of the gear ("вынос шасси") was reduced by 120 mm [S1].

## Retraction
- Direction: aft into the engine nacelle [S1]. Axis: lateral (y) at the top of the legs. Swing about 85-90 deg (estimate).
- Wheel twist: none reported; the wheel stays upright in the nacelle (estimate).
- Leg length: not reported to shorten.
- Actuator: PNEUMATIC: 12 L bottle at 150 atm, reduced to 35 atm; emergency lowering by a winch in the pilot's cabin [S1].
  The exact jack position was not found.
- Position indication: two red and two green cockpit lights, two mechanical indicators on the top of the nacelles,
  and a siren when the gear is up and throttles are closed [S1].
- Timing: not found. The repo uses 12 s.

## Stowed
- PARTLY EXPOSED: "the lower part of the wheel stuck out below the nacelle, protecting it in a belly landing" [S1].
  Show about the lower quarter to third of the tyre below the nacelle line (estimate).

## Doors
- The main legs retract aft into the nacelles "and are closed by doors". The doors are opened and closed by levers that the
  legs push as they move [S1]. They are airframe doors driven by the leg, not fixed to the leg (estimate).
- Number of door panels, hinge lines and the exact state with the gear down: NOT found. Because the wheel stays
  partly exposed, the doors leave a cut-out for the tyre when shut (estimate).

## Tail wheel
- FIXED, on a non-retractable shock-absorbing strut: "the tail wheel was not retracted" [S1]. Non-braking, self-centring,
  locked by the pilot for take-off and landing [S1].
- Size: 400 x 150 mm, 4-4.5 atm [S1] (about 0.40 m diameter, 0.15 m wide).
- Position: right at the tail end, under the rear fuselage below the fin, about 0.6 m ahead of the tail tip in the
  stylised side silhouette [S4] (estimate).
- Wheelbase: about 9.5 m (estimate from [S4]); the repo has 9.64 m.

## Traps
- The repo's gear code has no entry for the Il-4. The default scales and hides BOTH legs and the tail wheel. The tail wheel
  must stay fixed and visible.
- Wheel must stay partly visible in flight. A fully hidden wheel is wrong.
- Twin-strut legs: the wheel is between two struts, not on a one-sided fork.
- The repo builder (build_il4.py) appears to model twin tubes and a cross tube, which fits; the animation must fold both
  struts and the rear strut together aft.
- The early DB-3 had a tail skid and different gear. Use DB-3F/Il-4 data only.

## Gaps
- Door count and sequence, true wheel twist (none assumed), jack position, retraction time, rake angle of the legs.

## Sources
- [S1] Russian Wikipedia, Ил-4 (section Шасси) — https://ru.wikipedia.org/wiki/Ил-4
- [S2] Il-4 night photo, 1941 — https://commons.wikimedia.org/wiki/File:Ilyushin_Il-4_(14260323519).jpg
- [S3] Il-4 at the museum in Safonovo (photo) — https://commons.wikimedia.org/wiki/File:Ил4Сафоново.jpg
- [S4] Ilyushin Il-4 two-view silhouette (GVG, public domain) —
  https://commons.wikimedia.org/wiki/File:Ilyushin_Il-4_two-view_silhouette.png
