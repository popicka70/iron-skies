# Bf 109 K-4 — data notes and validation

Late-production K-4, DB 605 DB with MW 50, Erla hood, tall wooden fin/rudder,
retractable tail wheel, MK 108 + 2 × MG 131. The aero table and the single power
curve are engineering estimates constrained to the published anchors below; the
geometry comes from the B. Huber K-4 three-view (see
`docs/art/reference/bf109-k4/`) and is validated by `tools/blueprint_score.py`.

## Variant

| Item | Value | Source |
| --- | --- | --- |
| Span | 9.92 m | DCS Bf 109 K-4 manual, p. 28 |
| Length | 9.02 m | DCS Bf 109 K-4 manual, p. 28 |
| Height (tail down) | 2.35 m published; 3.27 m model to fin top / prop with gear down | DCS manual p. 28; model measured |
| Wing area | 16.08 m² | DCS manual p. 28 |
| Empty / loaded | 2,800 / 3,362 kg | DCS manual p. 28 |
| Engine | DB 605 DB, 1,850 PS take-off with MW 50, 1,600 PS at 6,000 m | DCS manual p. 26–28; IL-2 K-4 data sheet |
| Propeller | VDM 9-12159A, 3.0 m, 3 blades | DCS manual p. 26 |
| Armament | MK 108 30 mm, 65 rpg; 2 × MG 131 13 mm, 300 rpg | DCS manual p. 28; IL-2 K-4 data sheet |
| Rotation | clockwise (swing left) | DB 605; G-6 trial data, see `game/assets/aircraft/bf109-g6/validation.md` |

Model data: `emptyMassKg 2,880 + fuelMassKg 482 = 3,362 kg`, span 9.92 m,
area 16.08 m², mean chord 1.62 m; gear main contacts `[1.0, ±1.2, 1.5]`, tail
`[-4.0, 0, 0.35]`; propeller 3.0 m, inertia 7 kg·m², efficiency 0.72.

## Measured vs published

Measured with the engine-free helpers in
`tests/IronSkies.FlightModel.Tests/Bf109K4DataTests.cs` at 3,362 kg, ISA:

| Quantity | Published | Measured | Delta | Verdict |
| --- | --- | --- | --- | --- |
| Max speed, sea level | 599 km/h (IL-2 K-4 data sheet, emergency) | 602.1 km/h | +0.5 % | pass (±3 %) |
| Max speed, 7,500 m | 710 km/h (DCS manual; IL-2 lists 702) | 718.9 km/h | +1.3 % vs 710 | pass (±3 %) |
| Climb, sea level | 20.5 m/s (IL-2, combat power) | 21.02 m/s | +2.5 % | pass (±5 %) |
| Climb, 3,000 m | 17.5 m/s | 16.78 m/s | −4.1 % | pass (±5 %) |
| Climb, 6,000 m | 13.4 m/s | 12.97 m/s | −3.2 % | pass (±5 %) |
| Clean stall | 167–190 km/h (IL-2), about 170 km/h at this weight | 170.1 km/h | +0.1 % | pass (±5 %) |
| Lift-limited turn, SL 270 km/h | 24.0 s published (sustained) | 20.79 s | −13 % | **not modelled**: the published figure is thrust-limited; the helper is lift-limited. Not a gate. |
| Take-off to 15 m AGL | no primary run-to-50-ft figure found | **753 m / 23 s / 60.0 m/s** | — | shared ground/prop model is conservative (Fw 190 A-8 880 m) |
| Propeller ground clearance | — | 0.22 m level (prop tip z −1.28, ground −1.50) | — | realistic; larger in the three-point attitude |

Take-off control: `max-bank 12.10°`, `max-heading-error 9.94°`, no ground loop,
physical-state hash `482DEED44A1D1157`. The take-off profile is
`rotateSpeedMs 50.0`, `takeoffPitchDeg 10.0`.

## Aero table

`tools/gen_bf109_k4_aero.py` writes `aero.csv`. AR 6.12, CD0 0.019, Oswald
efficiency 0.55 (a conservative estimate for the slatted wing and radiator
interference; it is tuned so the three climb points land in band), CLmax 1.50 at
15°, linear Cm static margin −0.55/rad. The table is an estimate, not
wind-tunnel data; every coefficient here is marked as such.

## Power curve compromise

The sim has one power curve. The shipped curve is
`0 m 1,810 PS; 3,000 m 1,600; 6,000 m 1,420; 7,500 m 1,500; 9,000 m 1,200;
12,000 m 700`. It is fitted to the 7,500 m emergency speed and the three
published climb points, not a measured DB 605 DB schedule: the 6,000 m value is
below the published 1,600 PS emergency rating and the 6,000→7,500 m segment has
a small positive slope (a fit artefact, not a supercharger schedule). A combat
power schedule would reproduce the climb at 6,000 m but miss the 710 km/h
emergency speed; the emergency schedule would add about 20 % to the climb. The
compromise and its two failure modes are recorded here rather than hidden.

## Sources

- DCS: Bf 109 K-4 Kurfürst Flight Manual (Eagle Dynamics, 2014–2015), pp. 26–28,
  <https://www.digitalcombatsimulator.com/upload/iblock/46e/DCS%20Bf%20109%20K-4%20Flight%20Manual%20EN.pdf>.
- IL-2 Sturmovik: Great Battles, Bf 109 K-4 data sheet,
  <https://il2sturmovik.com/museum/fighters/bf-109-k-4> (speeds, climb, stall,
  turn, armament).
- AirPages Bf 109K-4 specification, <https://airpages.ru/eng/lw/bf109k.shtml>
  (cross-check; its 10.00 m span / 8.85 m length / 3,100 kg are a different
  source and are not used).
- B. Huber three-view, `docs/art/reference/bf109-k4/` (CC BY-SA 2.0 de,
  recorded exception).

## Known gaps

- The sustained (thrust-limited) turn is not modelled by the lift-limited
  helper; 20.79 s vs the published 24.0 s is reported, not claimed.
- One power curve cannot reproduce both the emergency speed and the combat-power
  climb (above).
- The aero table, gear spring rates and control derivatives are estimates.
- The shared take-off pilot and ground model produce a conservative 753 m run;
  no primary K-4 run-to-50-ft figure was found to compare.
- The cockpit is a G-6-derived fit (column 7), not a full K-4 panel survey.
