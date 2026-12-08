# Mosquito FB Mk VI Series 2 validation

The exterior depicts RNZAF No. 487 Squadron's MM417 “EG-T” in February 1944.
See the [drawing and paint evidence](../../../../docs/art/aircraft-references.md#de-havilland-mosquito-fb-mk-vi-2026-12-04).
The performance comparisons use HJ679, not MM417.

| Parameter | Source and implementation |
|---|---|
| Geometry | FB VI nominal span 16.51 m, length 12.47 m and wing area 42.18 m²; see the drawing notes and [D.H.98 data](https://www.flugzeuginfo.net/acdata_php/acdata_dh98_en.php). The 4.66 m overall figure is not a confirmed three-point measurement. The model measures 4.366 m to a parked prop tip on uncompressed three-point gear (8.604° nose up), 6.3% below that figure; the unpitched gear-down AABB is 5.025 m high. |
| Mass | 6,500 kg empty and about 10,100 kg at maximum takeoff, nominal. The game uses 1,650 kg internal fuel (estimate), for 8,150 kg at clean spawn. Test weights below are separate. |
| Propulsion | Two Merlin 25s, each with a three-bladed Hydromatic propeller ([A.P. 2019E & F](https://stephentaylorhistorian.com/wp-content/uploads/2020/04/mosqito-fb-6.pdf), §1). The model uses two same-hand propellers, 3.81 m diameter as lofted; a type survey lists 3.66 m, so the exact MM417 diameter is unverified. Both engine assets and the dynamic rotation use the same handedness. A.P. §40 reports little swing with the engines synchronized, not zero swing. |
| Power | [A&AEE HJ679](https://www.wwiiaircraftperformance.org/mosquito/hj679.pdf), §§2–4: +18 lb/in² / 3,000 rpm all-out and takeoff; +9 / 2,850 rpm nominal climb. All-out full-throttle heights 4,700 ft MS (tanks on) and 12,000 ft FS (tanks off). The two modeled gears retain those heights and use fitted 1,620/1,510 hp plateaus and 0.65/0.47 density-decay exponents. The takeoff setting is 1,620 hp per engine, capped at 300 s and 304.8 m (the engine limit uses MSL, not height above the runway). |
| Aero and mass properties | `tools/gen_mosquito_aero.py` produces the estimated clean polar (C_D0 0.0205, efficiency 0.82, C_Lmax 1.400); moment slopes, inertia, radiator drag, prop efficiency and gear spring/damping are estimates. Origin is the modeled CoG, 3.40 m aft of the nose; gear contacts and engine stations come from the mesh. |

| Quantity | Reference and condition | Model | Difference |
|---|---|---:|---:|
| Clean level speed | HJ679 §4.2, 368 mph TAS at 12,000 ft, 20,000 lb corrected, FS, +18/3,000 | 369.6 mph | +0.4% |
| Clean level speed, factory check | [Hatfield HJ679](https://www.wwiiaircraftperformance.org/mosquito/hj679-dh.pdf), Fig. 2 April 1943 no-tanks curve, approximately 383 mph TAS at 14,000 ft; 19,100 lb figure datum, FS | 374.0 mph | −2.3% |
| MS climb | HJ679 Table I, 1,740 ft/min at 10,400 ft, 200 mph TAS, 21,020 lb, tanks on and radiators open | 1,747 ft/min | +0.4% |
| FS climb | HJ679 Table I, 1,440 ft/min at 17,000 ft, 221 mph TAS, same loading | 1,485 ft/min | +3.1% |
| Power-off clean stall | A.P. §43, ~105 mph (91.2 kt) at 18,000 lb (Spec 0023 Phase 3 corrected unit mix-up from 105 kt) | 91.5 kt (105.2 mph) | +0.3% |
| Feathered-engine handling | 20 s at 1,200 m, initial 85 m/s, 8,150 kg, feedback controls, each side in turn | 5.9 m maximum altitude loss; ≤2.1° heading; ≤1.8° bank; 91.4 m/s final | Sanity check, not a measured OEI limit |
| Takeoff | A.P. §40 allows flaps up or 15° down. No comparable measured distance at this weight and endpoint was located. | Flaps up, 8,150 kg (Normandy airfield): 15 m AGL at 816 m, 22 s, 64.3 m/s (tick 5,411, hash `39D694AF5BE13BF2`) | Historical ±10% not verified |

The speed and climb rows are equilibrium calculations using the loaded polar
and engine gears, not timed simulator climbs. The climb check selects the
report's gear and applies a 0.89 power fraction and 0.001 additional tank C_D
as estimates; it does not validate boost scheduling or automatic gear-change
height. Hatfield reports about 15 mph higher speeds than Boscombe; the model
does not treat the two curves as duplicate tests. The HJ679 climb ceiling is
29,800 ft with tanks; ceiling, turn rate and critical-engine speed are not
validated. The takeoff trace shows an early bounce at about 11 s followed by
ground contact; it is not counted as lift-off. Max bank is 2.29°, max heading
error 1.41°, and the finish is tick 5,025, hash `375A4B1DF94FBA46`.

The before/after Normandy run (`--start-location airfield`, calm, 54 m runway
elevation, 8,150 kg, flaps up) produced the same distances and hash with
sustained lift-off reporting. No take-off tuning was applied. A.P. 2019E & F
§40 gives the flap settings and procedure but not a distance. A&AEE HJ679
reports level speed and climb at 21,020 lb with tanks, 20,900 lb without them,
and 21,985 lb overload; its take-off power limit is not a recorded take-off
run. [A&AEE HX809](https://www.wwiiaircraftperformance.org/mosquito/hx809.pdf)
gives 21,430 lb but measures level speed, and the Hatfield HJ679 report is
also a speed check. The
[AFDU tactical trial](https://wwiiaircraftperformance.org/mosquito/Mosquito-VI-tactical.pdf)
does not supply a run with the distance, weight, flap, and conditions
needed for the column 5 comparison. The ±10% distance gate remains open.

The game's Series 2 fit uses the A.P. configuration: four upper-nose Brownings,
four lower forward Hispanos, two internal and two wing-mounted 500 lb stores.
The game's ammunition counts are 750/150 rounds per gun respectively. The
[Series 2 survey](https://cyberaerobreton.fr/monographie/calibre/angleter/mosq_6.htm)
agrees on 150 for the Hispano but gives 500 for the Browning; the requested 750
is a game-fit choice, not a confirmed MM417 loading. The closed bay is indicated
by seams; the engine does not model animated bay doors.

```sh
python3 tools/gen_mosquito_aero.py
dotnet test --filter FullyQualifiedName~MosquitoFb6
godot --headless --path game scenes/Main.tscn -- --takeoff-test --takeoff-trace --aircraft mosquito-fb6 --start-location airfield
```
