# B-17G Flying Fortress — validation

**Variant:** Boeing B-17G-30-BO, serial 42-31909 "Nine-O-Nine", 323rd Bomb
Squadron / 91st Bomb Group, 8th Air Force, June 1944. Four Wright R-1820-97
Cyclone, Bendix chin turret, standard "stinger" tail turret (the Cheyenne
turret entered factory production at the -80-BO block), no invasion stripes.
**Tier B** (AI-flown): no 3D cockpit; the gallery/preset/damage/impostor chain
is shared with the C-47 and B-26B.

## Geometry and weights

| Item | Value | Source |
| --- | --- | --- |
| Span | 31.62 m (103 ft 9 in) | SAC 1949; T.O. 01-20EF-2 prints 103'-9.36" |
| Length | 22.78 m (74 ft 9 in) with the standard tail turret | T.O. 01-20EF-2 prints 74'-8.90"; the 74 ft 4 in figure is the later Cheyenne-tail length |
| Height (three-point) | 5.82 m (19 ft 1 in) to the fin top | SAC 1949; T.O. 01-20EF-2 prints 19'-1" |
| Wing area | 131.9 m² (1,420 ft²) | SAC 1949 |
| Aspect ratio | 7.58 | SAC 1949 |
| MAC | 4.51 m (177.5 in) | SAC 1949 |
| Empty / fuel / test mass | 16,400 / 8,600 / 25,000 kg | published empty 36,135 lb; the 55,000 lb test weight is below the 67,860 lb SAC take-off weight |
| Maximum take-off | 29,710 kg (65,500 lb) | published |
| Engines | 4 × R-1820-97, 1,200 hp take-off, turbosupercharged | SAC 1949 |
| Propellers | Hamilton Standard 3-blade, 3.53 m (11 ft 7 in) | published |
| Three-point ground angle | 6.5° nose-high | B. Schiff, "Flying the Fort", AOPA Pilot, June 2012; EAA B-17 flight training manual |

## Performance

Published anchors are the USAF Air Materiel Command *Standard Aircraft
Characteristics: B-17G*, 27 April 1949 (67,860 lb take-off weight, 89.0 kn
power-off stall, 3,780 ft ground run, 630 ft/min initial climb) and the
contemporary 287 mph at 25,000 ft figure. The flight model is evaluated at
25,000 kg (55,116 lb), the test weight used by the data tests; the SAC weight
is quoted where the published figure is weight-specific.

| Quantity | Model | Published | Delta | Note |
| --- | --- | --- | --- | --- |
| Max level speed at 7,620 m (25,000 ft) | 458.3 km/h (284.8 mph) | 462 km/h (287 mph) | −0.8 % | within ±3 %; CD0 0.023 / e 0.82 are estimates fitted to this anchor |
| Initial climb at sea level, 25,000 kg, 90 m/s | 4.43 m/s (872 ft/min) | 630 ft/min (3.20 m/s) at 67,860 lb | +38 % at the lighter weight | at 30,780 kg the same model gives ≈3.2 m/s (630 ft/min); the weight scaling accounts for the difference |
| Power-off stall, 25,000 kg | 149.9 km/h | 89.0 kn (164.9 km/h) at 30,780 kg; 148.6 km/h scaled to 25,000 kg | +0.9 % | CLmax 1.75 is an estimate calibrated to the SAC stall |
| Take-off ground run, 25,000 kg | 1,180 m | 3,780 ft (1,152 m) at 30,780 kg | +2.4 % vs the heavier published run | the shared power/propeller model is conservative; the lighter test weight should be shorter than the published heavy run |
| Service ceiling | not claimed | 35,600 ft | — | the turbo power curve is a fit, not a measured schedule |
| One engine out (right inner), 20 t, 105 m/s | finite; heading drift within 30° over 20 s | — | — | neutral rudder trim; the simple test autopilot does not hold heading |
| Two engines out on the same side (left inner + left outer), 20 t, 115 m/s | finite; heading drift within 70° over 20 s | — | — | records bounded behaviour; no two-engine ceiling is claimed |

## Aero and power model

`tools/gen_b17g_aero.py` writes `aero.csv` from a NACA 0018/0010 wing at
AR 7.58: CL0 0.20, CLα 4.60/rad, CLmax 1.75 at 15°, CD0 0.023, e 0.82,
Cmα −0.52/rad. The four engines use one turbo power curve per engine:
1,200 hp to 3,000 m, 1,150 hp at 5,000 m, 1,000 hp at 7,620 m, then falling to
500 hp at 11,000 m and 150 hp at 13,000 m. The curve is a **fit** to the
published speed and climb; the sim has no separate take-off/military/war-
emergency ratings, and no turbo overshoot or critical-altitude detail.
`maxStaticThrustN` 13,500 per engine, propeller efficiency 0.80, fuel burn
0.28 kg/s per engine at full throttle are estimates.

## Gear and stance

Main contacts `[+1.0, ±3.22, 3.75]` m (sim body, z down) under the
inboard nacelle axes, tail `[−10.5, 0, 2.40]`; spring 500/150 kN/m, travel
0.55/0.45 m. The static compression is
0.22 m main and 0.14 m tail, well inside the 75 % limit; full throttle rolls
the aircraft in under 10 s. The springs settle at a **6.7° nose-high**
three-point stance, matching the published 6.5° (the test band is 5–9°).
The visual main legs are long (the wheel axle is 3.04 m below the thrust
line) and the tail leg is short, as on the real aircraft.

## Known gaps

- **Drawing.** The masks are traced from the T.O. 01-20EF-2 page-2 general
  arrangement, not from the FM 30-30 card. The card is a halftone silhouette
  whose white star/codes punch through the fill (its side mask lost the fin
  and tailplane, IoU 0.543); the T.O. sheet's outer skin is continuous and its
  internal cockpit/engine/tailplane cutaways are inked inside the drawn
  outlines. The side view is 22.78 x 6.04 m at the printed 74'-8.90" length;
  the plan is 22.78 x 31.63 m. The side is drawn
  on the fuselage datum: the dash-dot datum runs horizontally through the nose
  (no `rotate_deg`) and the sloped line below it is the 6 deg 33 min ground
  line. Measured model vs drawing: **side IoU 0.940, top 0.949** (front 0.403,
  reported only: the sheet draws four 11 ft 7 in propeller discs and the gear
  down, which the score hides). No variant-exclusion band is used; the Bendix
  chin turret is the only G delta on the F sheet and it is small enough to
  score inside the 0.93 target rather than being excluded.
- **Wing and nacelle stations.** The card pass put the wing root at s 8.8-13.7
  and the nacelles at ±2.72/±8.10 m. The T.O. plan measures the root chord
  s 4.55-10.62, the LE sweepback 8.2 deg and the trailing edge swept 5 deg
  forward; the printed nacelle axes are 21'-1.52" (6.44 m) for the inner pair
  and 11'-5.82" (3.50 m) to the outers, i.e. ±3.22/±6.72 m, with the outer
  pair 0.5 m further aft. The rebuilt model follows those stations.
- **No gunners or bombs.** The 13 × .50 are turret/flexible mounts and the
  bomb load is a data loadout; both wait for S2 and S5. Column 6 is unticked
  and `weapons` is empty.
- **No AI bomber mission.** Tier B AI/formation work waits for S4.
- **Take-off** uses the shared propeller/thrust model; the measured run is
  conservative (see above).
- The 2D cockpit panel stays imperial for every aircraft; tier B has no
  cockpit camera, so this does not apply.

## Sources

- USAF Air Materiel Command, *Standard Aircraft Characteristics: B-17G Flying
  Fortress*, Wright Field, 27 April 1949.
- US Army Air Forces, T.O. 01-20EF-2, page 2, B-17F general arrangement (PD).
- US Departments of the Army, Navy and Air Force, FM 30-30 / OPNAV 32P-1200 /
  AFM 50-40, June 1954, p. 153, B-17G recognition card (PD).
- B. Schiff, "Flying the Fort", AOPA Pilot, June 2012 (6.5° ground angle);
  EAA B-17 flight training manual (three-point attitude).
- IWM American Air Museum record for 42-31909; *The B-17 Flying Fortress
  Story* (Freeman) via b17flyingfortress.de; 91st BG association marking
  notes. See `docs/art/aircraft-references.md` for the full source register.
