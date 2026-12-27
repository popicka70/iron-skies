# Landing gear: Supermarine Spitfire LF Mk IX (`spitfire-mk9`)

Tags [S1]..[S9] are sources at the end. (estimate) = reasoned or photo-based by me. (from memory) = no source found.
Best-documented Spitfire: AAIB reports describe the system, and a PH-OUQ Mk IX walkaround plus two Commons close-ups show
the leg and door. The sister files `spitfire-mk2a.md` and `spitfire-mk14.md` carry the differences.

## Main gear (one oleo-pneumatic leg per side, half fork, D-shaped door on the leg)
- **One leg per side**, oleo-pneumatic strut hinged on a **pintle built into the inner rear section of the main spar**
  [S3]. **No side brace.** The leg is a cantilever; retraction jack lever and a locking pin hold it in each position [S1].
- **Wheel on a stub axle on the OUTBOARD side of the leg's lower end** (half fork); the leg stands about 0.15 to 0.2 m
  inboard of the wheel centre (estimate, [S6][S7]).
- **D-shaped leg door (fairing) bolted to the INBOARD face of the leg**, moves with the leg [S6][S7]. On C-wing aircraft
  (most Mk IX) this door is **bowed (concave)** so the leg sits lower in the well [S3].
- Leg **raked forward** (about 2 deg side view, estimate) and **splayed outward** (about 8 to 10 deg, front view,
  estimate from [S7]).
- **Scissor / torque links:** a leg with **external V-shaped scissor links** was introduced during VIII/IX production
  ("some mid to late Mk IXs and all Mk XVIs") [S3]; they face forward on VII/VIII [S3] (side not re-checked on the
  photos). Early IX keeps the old leg with internal links. Either is correct for an LF IX; check the chosen airframe
  against its photos.
- Wheel: four-spoke Dunlop AH10019 type (five-spoke AH2061 on Mk I/II/V) [S3]. Tyre about **24 in (0.61 m) x 6 to 7 in
  (0.17 m)** (low; dealer listing 24x7.25x12 [S8]; photo scale on PH-OUQ gives 0.57 to 0.61 m [S7]).
- Track: **1.73 m (5 ft 8 in)** (from memory, no web figure). Repo has 1.70 m. Low confidence, difference 3 cm.

## Retraction (outward and up, wheel lies flat)
- The leg swings **OUTWARD and slightly BACKWARD** into the wing well [S3]. **About 87 to 90 deg** about an almost
  fore-and-aft axis. The existing `SpitfireExteriorMotionModel` uses 87.5 deg about a canted axis (left
  (-0.059, 0.148, -0.987), right mirrored, Godot axes, forward = -Z) and that matches the photos (estimate).
- Wheel ends with **axle pointing up, tread facing down**, part of the same rigid swing, **no extra twist** (0 deg).
- **The leg does not shorten** [S3] (Mk 21 only). Oleo compresses only.
- Actuator: **hydraulic jack, one per leg, mounted inside the fuselage on the engine firewall** [S1]. Not visible; the
  rod crosses the wing root to a lever on the leg. Whether it extends or retracts when the gear goes up: not found.
- Each leg is held by a **locking pin in the up and in the down position** [S1]; the pin can fail to seat if airflow
  presses the leg door, so one leg can lag [S1]. Emergency lowering by a gas bottle [S1]. Selector lever right of the
  seat, held forward about 2 s [S4]. Early IX still has mechanical indicator rods through the upper wing; later
  aircraft have electric lights [S4].
- Timing: not in the manuals. About 5 to 8 s (estimate). Repo: 12 s, probably too slow. Both legs move together.

## Stowed
- Wheel flat in the wing well outboard of the pivot, axle up. The bowed leg door lies under it and **covers most of the
  tyre** from below; a narrow slot of tyre may still show at the outer edge (medium). `stowed = "flush"` is a good
  approximation for the IX, but earlier marks show more tyre.
- Radiator housing sits just outboard of the leg under the wing [S6], close to the stowed wheel: no part of the swing path
  may cut it.

## Doors
- **Leg door** (D shape): on the leg, inboard face. When gear is down it hangs vertically on the inboard side of the leg,
  **open**. On retraction it turns to the horizontal and becomes the well's floor.
- **No separate airframe doors** on the standard IX (those came on Mk III trials [S3] and the Mk 21) .
- Sequence: one motion, no door ballet.

## Tail wheel (FIXED on the Mk IX)
- **Fixed, castoring** tail wheel on a short oleo leg. **Mk IX tail wheels do not retract** (all IX/XVI examples in the
  Duxford sampler have fixed tail wheels [S5]; Mk IX photos [S7]). The retractable tail wheel is on VII, VIII, PR X/XI
  and XIV [S5][S9].
- Position: **about 0.8 m ahead of the rudder tip**, under the rear fuselage (photo scale on PH-OUQ, length 9.54 m
  overall; low). Axle height about 0.12 m.
- Tyre: about **0.24 m dia x 0.06 m** (photo estimate; low). Repo radius 0.128 m (0.256 dia) is fine.
- Wheelbase main axle to tail axle: **5.8 to 6.4 m** from two PH-OUQ photos (low). Repo 5.75 m (0.85 + 4.9) is at the low end
  but acceptable.

## Traps
- **Door side.** The door sits on the inboard face. The leg swings outward-up, so the door ends under the wheel. A door on
  the outboard face would end in the wing.
- **Tail wheel stays down** (unlike VIII and XIV). Fixed. No doors.
- **Do not give the leg a side brace, a knee or a shortening stroke.** Those are Hurricane / Tempest / Mk 21 features.
- Leg splay is small, so the retraction axis is nearly horizontal. Make sure the swing keeps the wheel inside the wing
  outline: the stub axle on the outboard side means the tyre lies outboard of the leg pivot, not on top of the fuselage.
- Four-spoke vs five-spoke wheel (see above): LF IX is four-spoke.
- A.P.1565J (the only public-domain manual found) says nothing of leg geometry or tyre sizes [S4]. Do not cite it for numbers.

## Corrections while building
- **Phase 3:** stowed wheel is **partly exposed**: photo of PL983 (G-PRXI) from straight below shows the outer half of the tyre and the hub open, the door ends on
  a straight 45 degree cut 0.12 m from the hub. Wheelbase 6.17 m from a side photo of MK732 (6.0 m was low). The blister over the tail wheel of the old model is removed.

## Sources
- [S1] AAIB Bulletin 6/2019, Spitfire T IX G-CTIX: https://assets.publishing.service.gov.uk/media/5f467defd3bf7f5d8cf6ae9f/Spitfire_Mk_T_IX__Modified__G-CTIX_06-19.pdf
- [S2] AAIB Spitfire IXT G-LFIX 07/17: https://assets.publishing.service.gov.uk/media/593ff799ed915d20f8000221/Spitfire_IXT_G-LFIX_07-17.pdf
- [S3] Wikipedia Supermarine Spitfire (and late Merlin variants page): https://en.wikipedia.org/wiki/Supermarine_Spitfire , https://en.wikipedia.org/wiki/Supermarine_Spitfire_(late_Merlin-powered_variants)
- [S4] A.P.1565J Pilot's Notes IX/XI/XVI: https://stephentaylorhistorian.com/wp-content/uploads/2020/04/spitfire-ix-xi-xvi.pdf
- [S5] Richard Seaman Duxford 2002 Spitfire sampler: https://richard-seaman.com/Aircraft/AirShows/Duxford2002/Spitfires/Sampler/index.html
- [S6] Commons "Legs of a Spit" (CC BY 2.0) https://commons.wikimedia.org/wiki/File:Legs_of_a_Spit_(6064894688).jpg ; BBMF Spitfire
  undercarriage and radiator detail, file 30788334820 on Commons (CC BY-SA 2.0).
- [S7] Commons PH-OUQ Spitfire Mk IX Antwerp walkaround, CC BY-SA 4.0 (local copies in `reference-photos/spitfire-mk9/`; names in `docs/art/aircraft-references.md`).
- [S8] Warbird Information Exchange (tyre listing): https://warbirdinformationexchange.org/phpBB3/viewtopic.php?p=158174
- [S9] airpages.ru Spitfire XIV page: https://www.airpages.ru/eng/uk/spitf14.shtml
