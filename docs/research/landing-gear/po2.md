# Landing gear: Polikarpov Po-2 (U-2) (`po2`)

**Fixed gear: nothing retracts.** This file records the layout, tyre sizes, track and the tail skid only.
Tags [S1]..[S4] are sources at the end. (estimate) = my own reasoning. (from memory) = no source.

## Main gear (fixed, one axle between two V-struts)
- Two-strut tail-dragger gear, **non-retractable**, shock absorption by **rubber cord** [S1].
- Each side is **two V-shaped steel-tube legs** (round tube), hinged at the top to the underside of the front fuselage and fixed at the bottom to the axle; the two tubes of the pair make an angle of **49 deg 50 min**
  and are braced with tapes/wires [S1].
- The **rear leg of each pair is telescopic**: two tubes slide inside each other; a rubber shock cord is wound on the tubes, and
  the upper tube slides into the lower one on landing and stretches the cord. Rubber buffers take the rebound. A stopper
  pin in the rear tube relieves the cord when parked or towed by the tail [S1]. The front leg is a fixed tube.
- A **step/scraper plate** is on the front leg of the left side [S1].
- Wheels: spoked, with a pneumatic tyre. Size **700 x 100 mm** (0.70 m diameter, 0.10 m wide), pressure 2.5 to 4 atm [S1].
  Wheels have no spats on the standard aircraft. (estimate; none described)
- **Track 1.65 m** for the trainer U-2 and **1.674 m** for the later Po-2 [S1]. The repo has y = +/-0.835 (1.67 m): correct.
- Axle position and rake: not found (estimate: wheel centre ahead of the centre of gravity, as for any tail-dragger).
- Skis (2.2 m long, 0.334 m wide, runner of larch or ash, wooden frame covered with fabric) can replace the wheels in
  winter [S1]. Not the default.

## Tail skid (not a wheel)
- **A steerable wooden skid with rubber shock cord** at the rear of the fuselage [S1]. It is connected with levers and springs
  to the rudder cables and **turns together with the rudder** [S1].
- In winter a ski-shoe ("tail ski") is clamped on the skid [S1].
- For moving the aircraft on the airfield a **two-wheel trolley with a drawbar** was slid under the skid [S1].
- Skid size: not found (estimate: about 0.5 m long, very short, ahead of the sternpost; not a wheel).
- Repo `aircraft.json` has a steerable third contact at x = -4.479 m, z = 0.513 m, `retractable = false`.
  A real skid does not roll (estimate: it drags with friction); check what the contact model does with `steerable`.

## Retraction
- None. `retracts = false`. No doors, no actuator, no timing.

## Traps
- Po-2 has **no tail wheel**; the tail contact is a skid.
- The main legs are **V-struts of round tube with rubber cord**, not oleo struts: do not model chrome pistons.
- Only the rear leg of each side shortens (telescopic), the front leg is rigid.
- Dimension table lists two track values (1.65 m U-2 and 1.674 m Po-2): both in the same range, pick 1.67 m.
- Length 8.17 m, height 2.9 m, upper wing span 11.4 m [S1].

## Sources
- [S1] ru.wikipedia, "У-2 (самолёт)" (Shassi, Hvostovaya opora, dimensions), https://ru.wikipedia.org/wiki/У-2_(самолёт)
- [S2] en.wikipedia, Polikarpov Po-2 (fixed conventional landing gear), https://en.wikipedia.org/wiki/Polikarpov_Po-2
- [S3] Wikimedia Commons, Polikarpov Po-2 category (photos not examined for this file), https://commons.wikimedia.org/wiki/Category:Polikarpov_Po-2
- [S4] Repo `game/assets/aircraft/po2/aircraft.json` (contacts, track 1.67 m).
