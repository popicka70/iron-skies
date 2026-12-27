# Landing gear: Yakovlev Yak-3 (1944, VK-105PF2) (`yak3`)

Tags [S1]..[S7] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source.
The Yak-3 uses the Yak-1/Yak-9 gear design (see `yak1.md`) on a smaller wing (span 9.2 m). Photos: the Yak-3 "12 grey" in
the Zadorozhny museum, Moscow [S5] (gear down, all doors visible).

## Main gear
- Single oleo-pneumatic ("telescopic air-oil") leg per side [S1], folding side brace, half fork with a cantilever axle,
  one wheel per leg, pneumatic brake [S1][S2]. The photo shows the oleo with a **scissor link** and an arc-shaped
  fender plate behind the wheel [S5].
- Wheel on the **inboard side** of the leg; the leg door and wheel door are on the **outboard** side (photo [S5]).
- Tyre: **600 x 180 mm** is the Yak-1 family size [S2]; the Yak-3 size itself is not stated anywhere I found
  (estimate: 0.60 x 0.18 m).
- Track: **not found.** Repo 3.20 m (y = +/-1.60) is wider than the repo Yak-9 (2.99 m) on a smaller wing (9.2 m span);
  re-check against a drawing. My guess: 2.6 to 2.9 m (low confidence).
- The Yak-3 is the "reinforced gear" version of the Yak-1M [S3]. It shares the folding-brace principle.

## Retraction
- Pneumatic: gear, flaps and brakes are all on the air system on every Yakovlev fighter [S2][S4]. The legs retract
  **toward the fuselage** into the wing roots, wheels held in the up position by locks [S1]. Swing about 77 degrees in
  the repo; real value not found (the wheel finishes lying flat in the wing nose, estimate 80 to 90).
- No leg shortening. Brace knee direction, jack mount: not found.
- Locks: up-lock plus emergency release; down-lock on the folding brace (as Yak-1) [S2].
- Timing: not found (pneumatic; repo 10 s).

## Doors (photo [S5], high confidence for the Yak-3 shown)
- **Outer cover in two pieces on the leg**: a narrow flat upper **leg door** (blade, attached to the leg and wing)
  and, hinged below it, a broad curved **wheel door** (attached to the wheel half fork). Together they sit on the
  outboard face of the wheel when the gear is down and make the lower wing skin once retracted.
- **Two inner doors per side** hang open below the wing root when the gear is down: swept triangular fins, between
  the fuselage and the wheel [S5]. They swing shut after the leg is up (estimate: two small plates close the inboard
  half of the cut-out). So: `airframe_doors_closed_when_down = false`.
- Oil-cooler intake in the wing root sits right behind/inboard of the inner doors [S5].

## Tail wheel
- Tyre about **255 x 110 mm** as on the Yak-1B (estimate for the Yak-3); self-castoring, lockable from the cockpit [S2].
- Retraction: the Yak-1B, Yak-1M and Yak-9 have a retractable tail wheel (aft into the fuselage) [S2][S6][S7]; de.wikipedia calls
  the Yak-3 gear "completely retractable" [S6]. ru.wikipedia says only "the tail wheel was in the extended position"
  [S1]. Treat the real Yak-3 as retractable with doors (medium); the in-game Yak-1 stays down by owner decision.
- Position: far aft, under the rear fuselage ahead of the fin; measured position not found (the repo has
  x = -4.10 m, z = 0.625 m from the centre of gravity).

## Traps
- Yak-3 is not a Yak-9: the main gear covers differ in shape [S7].
- The outer cover is two parts, not one flat door.
- With the gear down the **inner doors are open**; the wing cut-out is not closed from below.
- Do not use Lavochkin sizes (650 x 200, 300 x 125 tail) for any Yakovlev fighter.
- Repo comment says the inner doors and braces "hang under GearTail"; in the photo they belong to the main legs and the wing root.

## Corrections while building
- **Phase 3:** track 3.24 m, see Yak-9; photos show no smaller track. One inner door per side is built.

## Sources
- [S1] ru.wikipedia, Yak-3 (Shassi), https://ru.wikipedia.org/wiki/Як-3
- [S2] airwar.ru, Yak-1 technical description (shared Yakovlev gear: braces, pneumatic cylinders, 600x180, 255x110), https://www.airwar.ru/enc/fww2/yak1.html
- [S3] ru.wikipedia, Yak-3 (Yak-1M no. 2 with reinforced gear), https://ru.wikipedia.org/wiki/Як-3
- [S4] airwar.ru, Yak-3 (pneumatic system on all Yakovlev fighters), https://www.airwar.ru/enc/fww2/yak3.html
- [S5] Wikimedia Commons, Yak-3 at the Zadorozhny Museum: "Yakolev Yak-3 (115450123) (25073819848)" and
  "Yakolev Yak-3 12 grey (8451912578)", (8451914858). Local copies in ~/.cache/iron-skies/gear/photos/yak3/.
- [S6] de.wikipedia, Jakowlew Jak-3 ("komplett einziehbares Fahrwerk"), https://de.wikipedia.org/wiki/Jakowlew_Jak-3
- [S7] en.wikipedia, Yak-9 (Yak-9U differs from the Yak-3 by main gear covers); ru.wikipedia, Yak-9 (tail strut retracts aft),
  https://ru.wikipedia.org/wiki/Як-9
