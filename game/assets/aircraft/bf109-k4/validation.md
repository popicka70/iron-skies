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

## Canopy, cockpit and surface detail

The K-4 carries the Erla-Haube: a panelled sliding hood with flat side panels,
a crowned flat roof, the heavy armoured-windscreen bow, the hood rear bow and
the sill rails. The five-bar G-6 birdcage and the fixed rear glazing are gone;
the metal rear fairing starts at the hood rear bow at full canopy height and
slopes to the spine, as the drawing's side view shows. The hood sill width was
narrowed from `0.720 m` to **`0.5900 m`** (roof band **`0.3626 m`**) to match
the K-4 three-view (~0.58–0.59 m sill inside the `0.732 m` fuselage) with
smooth camouflaged upper fuselage shoulders (`add_cockpit_sill_shoulder`) and
refitted windscreen skirts and cockpit sills/cheek liners/hinges/latch. The
geared LOD0 (`58,536` tris, `9.92 × 9.0096 × 3.2467 m`, 0 validation
warnings/failures, hit volumes `worst 100%`) and hero cockpit pass
`check_cockpit_geometry.py --strict-controls --strict-bar-ends --require-extended-see-through`
(8/8 PASS, 0 authored-part defects, `glazing_fit 1.52 mm`, `frames_hug_glass 22.00 mm`,
`see-through 0.0 / 0.0 deg²`, `bar_ends 0/14`), `--cockpit-audit` (`0.000%`
unlined across 21 poses), `measure_windscreen_geometry.py --check` (`39.9°`
rake, `69.8 mm` glass, `W = 1.000`), `check_airframe_skin.py` (`0` patches > 80 cm²),
`check_normal_maps.py` (OK), and bit-identical takeoff golden (`815 m`,
`tick 5768`, hash `5133D440A99A864B`). The internal rear armour pane is
106.6–114.4 mm inboard by design, not a glazing edge.

The windscreen's first pass paired the starboard quarter pane's foot with the
port sill (and the port outer with the starboard ring); the two base channels
crossed behind the windscreen and read as an X-brace. Each pane now uses its
own side's sill/outer point and the X is gone. The windscreen, hood and rear
bow are the only transverse frames; there is no roof seam or intermediate
hoop.

The K-4 MW 50 feed-pressure gauge is added on the panel's upper left. The
surviving-panel/DCS evidence puts it on the left; the K-4 handbook's Part 9A
places it on "the upper right of the instrument panel frame", so the two
positions conflict and the left is modelled. The needle is parked at the
0.7 kg/cm² normal reading because no MW 50 feed pressure is simulated (INOP).
The panel is otherwise the shared G-6/K-4 fit; other late K-4 panel
differences may remain.

Fuselage panel lines are deliberately omitted (the brief's "or none"): the
frame-ring and waterline tubes, plus the full-span wing lines, produced a false
diagonal X across the rear fuselage that does not match any Bf 109 seam. The
wing/tail panel lines remain. The drawing's frame spacing is recorded in
`docs/art/aircraft-references.md`. A normal-map-free copy of the airframe
material is used on the three fuselage lofts (paint, AO and ORM remain): the
fuselage smart-project normal islands carried a tangent/seam X that survived
removing every fuselage panel line, so the fuselage deliberately has no
normal-map detail. The normal bake uses a 2 cm cage / 3 cm ray.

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
- Bf 109 K-4 Flugzeug-Handbuch, Part 9A (General Equipment), §I.10,
  English translation,
  <https://aviationarchaeology.gr/wp-content/uploads/2014/07/Bf-109k-4_english.pdf>
  (MW 50 feed-pressure gauge; the cockpit equipment list).
- Wikimedia Commons, `File:Messerschmitt Bf-109G-10 Full Scale Mockup.jpg`
  (Eric Friedebach, CC BY 2.0), visual reference for the Erla hood framing and
  rear metal fairing.

## Known gaps

- The sustained (thrust-limited) turn is not modelled by the lift-limited
  helper; 20.79 s vs the published 24.0 s is reported, not claimed.
- One power curve cannot reproduce both the emergency speed and the combat-power
  climb (above).
- The aero table, gear spring rates and control derivatives are estimates.
- The shared take-off pilot and ground model produce a conservative 753 m run;
  no primary K-4 run-to-50-ft figure was found to compare.
- The MW 50 pressure gauge is a static/INOP instrument (no feed-pressure
  telemetry in the sim); its left-hand position conflicts with the handbook's
  "upper right of the instrument panel frame" and follows the surviving panel.
- The cockpit is a K-4 fit from the G-6 panel geometry, not a full late-K-4
  panel survey; other panel differences may remain.

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `484.2 km/h`) | `max|p| = 0.0169 °/s`, `max|phi| = 0.458°`, `max|beta| = 0.002°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `514.5 km/h`) | Dutch roll `ζ_d = 0.225` (`ζ_d·ω_nd = 1.212 rad/s`), short period `ζ_sp = 0.430` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.27°`, `p_p2p = 0.39 °/s`, `q_p2p = 0.04 °/s` (`4.0G`: `|β_max| = 0.27°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `51.6 / 72.9 / 71.0 / 63.7 °/s` (`700 km/h` = `63.7 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.0°` (`13.0°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 2.5/6.1 °/s`, spin `max|r| = 73.5 °/s`, recovery loss `280.5 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.392 m`, rollout `Δhdg = 0.69°`, flap+gear `maxUpVz = 2.00 m/s`, takeoff `764 m` (`tick 5597`, hash `6A4694689225C100`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |
