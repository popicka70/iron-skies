# Landing gear: Yakovlev Yak-1 / Yak-1B (`yak1`)

Tags [S1]..[S8] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source.
Repo note: `aircraft.json` describes the id as the early razorback (series 1-69), the brief says Yak-1B. The gear is the
same design; the differences by series are listed below.

## Main gear (one oleo leg per side, side brace, half fork)
- Each leg: oil-air oleo strut with rebound damping, a **folding side brace** (podkos, knee) and a steel pivot pin
  (shkvoren) fixed on the **front spar** of the wing [S1]. Wheel on a **half fork** (a milled duralumin half fork on the
  piston rod, welded from series 49, with the brake flange) and a **cantilever axle** pressed in and held with cone
  bolts [S1]. The wheel sits on the **inboard side** of the leg (photos of the same Yakovlev layout [S6][S7]), the leg door
  on the outboard side (estimate, from La-7/Yak-3 photos).
- Wheel: **600 x 180 mm** semi-balloon tyre, shoe type air brake [S1]. Tyre diameter 0.60 m, width 0.18 m.
- Legs differ left to right in length and rake by production tolerance; assembly adjusted the brace and lock
  position [S1][S8]. Do not expect a perfect mirror.
- Track: **not found** in any source. Repo uses 3.28 m (y = +/-1.641); the repo Yak-9 has 2.99 m (its validation.md
  cites a drawing) and the Yak-3 3.20 m, although the Yak-1 and Yak-9 share wing centre section and legs. The three
  values cannot all be right: re-check them against one drawing. My own guess from wing root geometry is 2.6 to 2.9 m
  (low confidence).

## Retraction
- Legs retract **into the wing nose (leading edge) toward the fuselage**, i.e. inward and up, by **folding the braces**
  with pneumatic cylinders [S1][S2]. The leg swings about 85 to 90 degrees (the repo uses 84 deg, spec 0121); the wheel
  ends lying flat in the leading edge bay beside the fuselage (rigid swing, so no extra twist about the leg).
- No leg shortening is mentioned in the description (the oleo only compresses). Direction of the brace knee and the
  attachment points of the cylinder (does it lengthen or shorten): **not found**.
- Actuator: pneumatic cylinder on each leg (air system 50 kg/cm2, main bottle 12 l, emergency bottle 3 l); the compressor
  was changed AK-30 to AK-50 because AK-30 could not retract the gear after take-off [S1]. An early hydraulic damper on
  the lift cylinder was removed later and replaced by an unloading cylinder on the leg [S1].
- Locks: up-lock released pneumatically with an emergency cable; down-lock on the folding brace [S1]. Emergency
  extension by compressed air from a separate bottle, tap under the right console [S1].
- Position lights and mechanical indicators in the cockpit [S1].
- Timing: not found (pneumatic; repo 9 s). Both legs move together.

## Doors (cut-out closed by two doors, three on early aircraft)
- **Leg door**: fixed to the leg and to the wing with a pin hinge ("shompolnaya petlya"; strengthened with an outer
  duralumin strap from Sept 1943) [S1].
- **Wheel door**: fixed to the wheel axle and to the half fork [S1]. Both ride with the leg.
- **Third door** on the wing (covers the lower part of the wheel, closed by the wheel on retraction) only on plant 301
  aircraft and the first series of plant 292 [S1].
- With the gear down the wing cut-out is open on the inboard side; there are no airframe doors that close again
  (estimate, no photo of an original Yak-1 gear down was found that shows otherwise).

## Tail wheel
- Wheel **255 x 110 mm**, self-castoring, oil-air shock absorber, lever from the cockpit locks it neutral for take-off
  and landing; automatic lock that frees it above 20 degrees pedal from series 127 [S1].
- **Retractable by the air system** on plant 301 aircraft, the first series of plant 292 and **from series 87** on [S1]; the
  front door of the tail support was closed by the shock absorber (first aircraft), the side doors by the wheel itself
  during retraction (from series 87) [S1]. Emergency extension only from series 143 [S1]. The Yak-1B has a "retractable
  tail wheel" [S3][S5]. Other pages say "non-retractable" for the basic Yak-1 [S4]: the early 292 series.
  **Owner decision: in the game the tail wheel stays down on the Yak-1.** Direction on a real aircraft: aft/up into the
  fuselage (the Yak-9 sources say "back along the flight direction" [S2]) (estimate for Yak-1).
- Position: not measured. Repo x = -4.43 m, z = 0.71 m.
- A tail fork hit the lower fuselage tube when the tail pin axle was not square; the fork was fitted by hand [S1].

## Traps
- Yak-1 is the **pneumatic** family (not hydraulic like Lavochkin): it has the folding brace, not a jack that
  rotates the whole leg.
- 600 x 180 is the Yak-1 wheel; the Lavochkin fighters use 650 x 200.
- Early aircraft (301 and first 292) have the third wing door and a retractable tail with a frontal door.
- Skis (1650 x 620 mm) and tail ski exist for winter: not for this variant.

## Corrections while building
- **Phase 3:** track 3.24 m, see Yak-9. The 1943 film shows a small inner door. The tail wheel stays down by decision of the owner.

## Sources
- [S1] airwar.ru, Yak-1 technical description (Shassi, Hvostovaya opora), https://www.airwar.ru/enc/fww2/yak1.html
- [S2] ru.wikipedia, Yak-9 (legs fold into the wing nose toward the axis; tail strut retracts aft), https://ru.wikipedia.org/wiki/Як-9
- [S3] IL-2 Great Battles museum, Yak-1B ser.127 ("retractable tail wheel"), https://il2sturmovik.com/museum/fighters/yak-1b-ser127/
- [S4] ru.wikipedia, Yak-1 (tail support non-retractable; Yak-1B retractable), https://ru.wikipedia.org/wiki/Як-1
- [S5] en.wikipedia, Yak-1 (Yak-1B "retractable tailwheel"), https://en.wikipedia.org/wiki/Yakovlev_Yak-1
- [S6] Wikimedia Commons, Yak-3 at the Zadorozhny Museum, e.g. "Yakolev Yak-3 (115450123) (25073819848)"
- [S7] Wikimedia Commons, Lavochkin La-7 at Monino and Yak-1 "22 white" (Zadorozhny); local copies in ~/.cache/iron-skies/gear/photos/
- [S8] en.wikipedia, Yak-1 (left and right legs could differ in length and angle)
