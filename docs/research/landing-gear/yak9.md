# Landing gear: Yakovlev Yak-9 (Yak-9D, 1944) (`yak9`)

Tags [S1]..[S6] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source.
The Yak-9 gear is the Yak-1/Yak-7 design (see `yak1.md` for the technical-description details) with a retractable tail
wheel. Photos: Yak-9 at the Zadorozhny museum, Moscow [S4].

## Main gear
- One oleo-pneumatic leg per side, **folding side brace**, half fork with cantilever axle, one wheel per leg with a
  pneumatic brake; the shock absorber is oil-air [S1][S2].
- Wheel on the inboard side of the leg, covers outboard (same installation as the Yak-3, photo [S5]).
- Tyre: the Yak-1 description gives 600 x 180 mm [S2]; the repo validation.md says a Yak-9 drawing gives a **0.65 m**
  main tyre (spec 0119, Y9-6). Use 0.60 to 0.65 m diameter, 0.18 to 0.20 m width; I found no text source for the
  Yak-9 itself. (conflict: 600 vs 650)
- Track: **not found.** Repo 2.99 m (y = +/-1.495). The repo Yak-1 has 3.28 m and the Yak-3 3.20 m on the same
  design; re-check the three with one drawing. Guess 2.6 to 2.9 m (low).

## Retraction
- **Main legs fold into the wing nose toward the aircraft axis** (inward and up), by folding the braces with pneumatic
  cylinders; **tail strut retracts aft** along the flight direction; gear and tail wheel on the pneumatic system;
  emergency extension by hand [S1].
- Swing about 77 degrees in the repo (spec 0124 fitted it to the model); the real swing is not found (estimate 80 to
  90 degrees; the wheel ends flat in the wing nose). No leg shortening is documented.
- Locks: pneumatic up-lock with emergency cable, down-lock on the brace [S2].
- Timing: not found (pneumatic; repo 9 s). Both legs go together.

## Doors
- **Leg door** (flat blade on the leg and wing) and **wheel door** (on the half fork) ride on the leg, outboard of
  the wheel (as in the Yak-1 description [S2] and the Yak-3 photo [S5]).
- **Inner doors**: the Yak-3 photo [S5] shows two swept inner doors hanging open under the wing root with the gear down;
  I did not find a gear-down photo of a Yak-9 wing root that shows them [S4]. Spec 0124 gives the Yak-9 an inner door
  (`GearInnerDoorL/R`). (estimate: same as Yak-3, open when down)
- **Tail wheel doors**: with the tail wheel down, a flat door hangs under the rear fuselage next to the wheel (photo
  [S4], medium); on the Yak-1 the front door of the tail support is moved by the shock absorber and the side doors by
  the wheel [S2]. The doors close after the wheel is in.

## Tail wheel
- **Retractable, aft/up** along the flight direction [S1].
- Tyre: 255 x 110 mm as on the Yak-1 [S2]; Yak-9 value not found (estimate).
- Position: repo x = -4.4145 m, z = 0.615 m; the repo validation.md says the Yak-9 drawing has the tail wheel centre at
  y = -4.42 m and photos give -4.25 to -4.45 m.
- Direction aft/up, wheel turns in the fork plane (no twist) (estimate).

## Traps
- Yak-9D is not Yak-9U (different gear covers [S6]).
- Yak-9 is **pneumatic**, so no hydraulic jack on the leg. The Lavochkin fighters are hydraulic.
- Owner rule: the in-game **Yak-1** keeps the tail wheel down; the **Yak-9** tail wheel retracts and closes doors (spec 0124).
- The wheel is thicker than the thin Yak-9 wing nose (spec 0124 limits): the doors must hide the tyre; check the leg does
  not visibly cut through the inner door.
- Left and right legs of one aircraft can differ in length and rake [S3].

## Corrections while building
- **Phase 3:** track 3.24 m for the whole family (Yak-1 three-view; 1943 Soviet film; a Yak-3 photo). Wheel bottom 1.66 m below the thrust line.

## Sources
- [S1] ru.wikipedia, Yak-9 (Shassi, from Shavrov), https://ru.wikipedia.org/wiki/Як-9
- [S2] airwar.ru, Yak-1 technical description, https://www.airwar.ru/enc/fww2/yak1.html
- [S3] en.wikipedia, Yak-1 (legs of different length and angle), https://en.wikipedia.org/wiki/Yakovlev_Yak-1
- [S4] Wikimedia Commons, Yak-9 at the Zadorozhny Museum: "Yakolev Yak-9 (ID unknown) (8450827273)" (tail down, door hanging),
  (38908911472), (8450829493). Local copies in ~/.cache/iron-skies/gear/photos/yak9/.
- [S5] Wikimedia Commons, Yak-3 at the Zadorozhny Museum (115450123), see `yak3.md`.
- [S6] en.wikipedia, Yak-9 (differences of Yak-9U from Yak-3: main gear covers), https://en.wikipedia.org/wiki/Yak-9
