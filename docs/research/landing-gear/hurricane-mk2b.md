# Landing gear: Hawker Hurricane Mk IIB (`hurricane-mk2b`)

Tags [S1]..[S8] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source found.
The IIB uses the same undercarriage as the Mk I and IIC. Best evidence: a CC0 three-view (gear down), RAF Museum Cosford
photos of Hurricane IIC LF738 (front and side, gear down), AAIB report on G-HHII. No source describes the stowed
geometry in detail; that part is partly reasoning (marked).

## Main gear (one leg per side, wheel INBOARD of the leg, side brace to the wing)
- **One telescopic (oleo-pneumatic) leg per side**, Vickers-built, hinged to the **bottom boom of the wing's front spar**
  [S3]. The hinge axis is angled so that the leg stands **square to the thrust line** when down and **swings rearward to
  clear the front spar** when up [S3].
- **Leg is nearly vertical in front view, raked FORWARD about 5 to 8 deg in side view** (photo [S6]; three-view [S5]).
  Very small splay (0 to 3 deg).
- **The wheel hangs on the INBOARD side of the leg** (cantilever stub axle, half fork) [S5][S6]. A large **leg fairing plate**
  is bolted to the **OUTBOARD side** of the leg and runs almost its full length (about 0.6 to 0.7 m tall, 0.25 m wide, raked
  with the leg) [S5][S6].
- **Side brace:** a triangulated **V/A brace of tubes** runs from the wing underside **near the fuselage** out to the upper
  third of the leg [S5][S6]. It folds at a knuckle for retraction, **knee pointing down and inboard, toward the
  fuselage** in the retracted position (estimate: the brace must fold toward the pivot; no drawing of the folded brace
  found). There is no separate drag brace; the front-spar hinge carries drag.
- **Tyre (best estimate): 0.62 m (7.50-10 tyre [S7]; two front photos scaled by the track give 0.52 and 0.63 m; an earlier estimate was 0.52 m) x 0.19 m (7.5 in)** (low). Photo of LF738: tyre height is 0.21 of the wheel
  track in the front view and about 0.5 m on the side view scaled from the aircraft length [S6] (estimate); a forum
  snippet quotes **7.50-10** [S7] (about 0.58 m, from memory). **The three-view [S5] draws the wheel much larger
  (about 0.7 m): do not trust it for size.** Repo uses 0.68 m.
- Track: **2.39 m (7 ft 10 in)** (from memory; the three-view scale gives 2.25 m). Repo 2.44 m is close enough
  (low confidence).

## Retraction (inward and aft)
- Hydraulic jack per leg; the leg pivots about an angled axis so it moves **inward (toward the fuselage) and aft** [S3].
  About **85 deg** inward plus a 10 to 15 deg aft sweep (estimate; the aft sweep is from the swept hinge axis [S3]).
- The wheel is on the inboard side, so after the swing it lies **above** the leg end, deeper in the wing, and the
  leg fairing plate on the outboard side ends **underneath** the wheel and forms the bay floor (estimate by geometry).
- **Leg shortening:** [S3] calls the legs "telescopic". The coordinator brief says they shorten as they fold, but no
  source gives a stroke. If you model it, 0.1 to 0.2 m (estimate). The wheel bay is in the wing root between the front and
  rear spars, so the leg and wheel must fit inside the wing root depth: the modeller has to check the stowed pose against the wing section.
- Jack: attached to the leg's upper end and to the wing structure inside the bay (estimate). It cannot be visible from
  outside the bay. Whether it lengthens or shortens on retraction: not found.
- Hydraulic system: engine-driven pump, hand pump back-up; selector is an H-gate shared with the flaps; the up-lock is released
  hydraulically; emergency release (red foot pedal) lets the legs fall and lock under their own weight [S1][S4].
- Timing: not found. Repo uses 10.5 s (hand-operated selector, engine pump): plausible; low confidence. Left and right
  legs are plumbed together; asymmetry is possible if a lock sticks (estimate).

## Stowed
- Wheels lie in the inboard wing bays between the spars, flat, behind the fuselage side; the leg fairing plates form
  the bay floor. **Part of the tyre / hub can show** (estimate, low) because the plate is narrower than the wheel; the
  TOML therefore says `partly-exposed`.
- Nothing may protrude above the upper wing surface: check the stowed wheel and axle against the wing section.

## Doors
- **Leg fairing plate** on the leg, outboard face: it moves with the leg [S5][S6].
- No separate wheel bay doors are drawn in the three-view or visible in the photos. The inner part of the bay stays
  open behind the leg (estimate).
- When the gear is down the plate hangs beside the leg, **open**. No airframe door closes again.

## Tail wheel (FIXED)
- **Fixed, castoring tail wheel** with a short leg; it does not retract [S1][S8]. It is under the rear fuselage, about
  **1.5 to 1.6 m ahead of the rudder trailing edge** (three-view [S5], photo scale [S6]). Axle height about 0.13 m.
- Tyre about **0.26 m x 0.07 m** (photo scale, low). Wheelbase main axle to tail axle about **5.8 to 6.0 m** (repo 5.84 m: OK).

## Traps
- **The repo has no Fleet entry for the Hurricane: legs squash and the tail wheel hides.** The tail wheel is **fixed**. Never hide it.
- **Direction:** inward and aft, not outward (Spitfire) and not straight aft (Mosquito).
- **Wheel and plate sides:** the wheel is inboard, the plate outboard. A plate on the inboard side would end on top of
  the wheel.
- Do not copy the three-view's big tyre. Repo 0.68 m is about 10 percent too big (low-medium confidence).
- The V brace is attached **to the wing underside near the fuselage** [S5]: its fold must not cut through the wheel bay roof.

## Corrections while building
- **Phase 3:** the fairing plate is about 0.77 m wide at the bottom (side photo of LF738), not 0.25 m; it covers the outboard half of the wheel, the inboard half
  stays open. The ends of the brace on the airframe and the exact shape of the belly opening are estimates.

## Sources
- [S1] AAIB Hurricane IIB G-HHII 03/12: https://assets.publishing.service.gov.uk/media/5422fae9e5274a13140007a9/Hawker_Hurricane_IIB_G-HHII_03-12.pdf
- [S3] Wikipedia Hawker Hurricane (undercarriage text): https://en.wikipedia.org/wiki/Hawker_Hurricane
- [S4] A.P.1564B Pilot's Notes Hurricane IIA-IV (airpages.ru): https://airpages.ru/eng/uk/hur_03.shtml
- [S5] Commons "Hawker Hurricane 3-view.svg" (CC0, MLWatts): https://commons.wikimedia.org/wiki/File:Hawker_Hurricane_3-view.svg
- [S6] Commons photos of Hurricane IIC LF738, RAF Museum Cosford (CC BY-SA 2.0 Hugh Llewelyn, CC BY-SA 3.0 Rept0n1x):
  https://commons.wikimedia.org/wiki/Category:Hawker_Hurricane_II_(LF738)_at_RAF_Museum_Cosford
- [S7] Forum snippet quoting a 7.50-10 Dunlop tyre (low): web search result, no stable URL.
- [S8] Hawker Hurricane fixed tail wheel: same as [S1] and [S6].
