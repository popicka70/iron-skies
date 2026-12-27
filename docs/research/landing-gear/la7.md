# Landing gear: Lavochkin La-7 (1944-45) (`la7`)

Tags [S1]..[S7] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source.
Photos used: La-7 "27 white" at Monino [S6] and "77 white" at Kbely [S7] (gear down; detail crops of the leg and inner door).

## Main gear (one oleo leg per side, hydraulic)
- **One straight oleo-pneumatic leg** per side (oleo stroke 180 mm on the La-5, 220 mm on the La-5FN; La-7 same family)
  [S1]. Wheel **650 x 200 mm** semi-balloon, one per leg, air-chamber drum brakes (10 shoes), double pneumatic brake
  system on the La-7 [S1][S2].
- Wheel on the **inboard** side of the leg; the leg runs slightly raked forward at the top (photo [S6]).
- A thin tube runs from the wing underside to the leg's upper collar (crop of [S6]). Its job (jack, drag rod or lock link)
  is **not confirmed**; I found no drawing of the jack mounting.
- Leg length: the La-7 legs are **80 mm shorter** than the La-5 according to airwar.ru [S2], but en.wikipedia (Gunston)
  says "longer main struts" [S5]. Repo La-7 contact z = 1.84 m vs La-5FN 1.746 m follows the second. (conflict, not resolved;
  both agree the numbers differ by about 0.1 m)
- Track: **not found.** Repo 2.80 m (la5fn 2.76 m). Plausible for the narrow Lavochkin gear (estimate).

## Retraction
- **Legs retract by hydraulic jacks into niches in the wing leading edge, toward the fuselage** (spanwise, inward); the supports
  and the wheels are **completely covered by doors** [S1][S3]. The wheel turns flat to fit the wing nose (it ends lying
  in the leading edge bay beside the fuselage) (estimate).
- Swing about 83 degrees (repo 83.4; real value not found). No documented leg shortening.
- Hydraulic: MSh-3A pump on the engine; hydraulic and mechanical **up-locks and down-locks**; emergency extension by air from
  an 8 litre bottle (140-150 atm) [S1].
- Timing: not found (repo 9.5 s).

## Doors (photos [S6][S7], high confidence for the La-7 shown)
- **Leg door**: one long, narrow, blade-shaped plate on the outboard face of the leg, bolted to the leg collar at the top and
  curving at the bottom into a **wheel cover** that sits outboard of the tyre; moves with the leg.
- **Inner door** (airframe): a broad, flat, sail-shaped plate hanging **open from the wing root** inboard of the wheel when the gear
  is down, held by a bent tube bracket from the wing; it swings shut after retraction to fill the inboard half of the bay.
  So `airframe_doors_closed_when_down = false` for the La-7.
- Wheel is mostly covered when retracted: leg door + wheel cover outboard, inner door inboard.

## Tail wheel
- Tyre **300 x 125 mm**, self-castoring, oil-pneumatic shock absorber [S1][S2]. Retracts **into the fuselage**
  by a hydraulic cylinder on the strut [S3]; hydraulic and mechanical locks.
- Direction: forward/up into the fuselage? **not found**. Photos and drawings of a retracted tail wheel were not found.
  Leave the animation to the existing default until a photo is found; but the tail wheel must be a visible
  separate part, not a scale-to-zero blob (estimate).
- On the La-5 the tail wheel was often **disconnected from the hydraulics and left extended and locked** because of frequent
  failures [S4] (service practice; applies to the La-7 too, from memory).
- Position: in the photo [S7] the wheel hangs from the last fuselage frame below the stabiliser trailing edge, only slightly below
  the keel line (small, short strut). Repo x = -4.658 m, z = 0.542 m.

## Traps
- La-7 is hydraulic with a 650 x 200 wheel; Yakovlev fighters are pneumatic with 600 x 180.
- The La-5FN and La-7 share the gear layout; the leg length differs (see above). Check the inner door shape on a La-5FN
  photo before copying it (see `la5fn.md`).
- The tail wheel sits right at the rear fuselage end, under the stabiliser trailing edge (photo [S7]), not under the cockpit.

## Corrections while building
- **Phase 3:** track 2.82 m (drawing). "Legs 80 mm shorter" (airwar.ru) contradicts the drawing; 1.84 m kept.

## Sources
- [S1] ru.wikipedia, La-5 (Shassi: hydraulic, 650 x 200, tail 300 x 125, 8 l emergency air bottle), https://ru.wikipedia.org/wiki/Ла-5
- [S2] airwar.ru, La-7 (La-7 legs 80 mm shorter), https://www.airwar.ru/enc/fww2/la7.html
- [S3] ru.wikipedia, La-7 (from Shavrov: niches along the leading edge, supports covered, tail strut retracts into the fuselage),
  https://ru.wikipedia.org/wiki/Ла-7
- [S4] de.wikipedia, Lawotschkin La-5 (tail wheel often disconnected from the hydraulics, extended and locked),
  https://de.wikipedia.org/wiki/Lawotschkin_La-5
- [S5] en.wikipedia, Lavochkin La-7 (Gunston: longer main struts, shorter tail strut), https://en.wikipedia.org/wiki/Lavochkin_La-7
- [S6] Wikimedia Commons, "Lavochkin La-7 27 white (9705756668)" Central Air Force Museum, Monino. Local copy in
  ~/.cache/iron-skies/gear/photos/la7/ (with crops).
- [S7] Wikimedia Commons, "Lavochkin La-7 77 white (8238008376)" (Prague Aviation Museum, Kbely, gear down, side view
  with tail wheel); same folder.
