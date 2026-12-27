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

## Spec 0023 Handling & Envelope Validation

Verified by `FleetEnvelopeTests` (`240 Hz`, ISA calm air, clean config unless noted):

| Category | Measured | Target / Acceptance |
| --- | --- | --- |
| Hands-off cruise (`2,000 m`, `60 s`, `80% Vmax` = `428.8 km/h`) | `max|p| = 0.0145 °/s`, `max|phi| = 0.612°`, `max|beta| = 0.004°` | `|p| <= 0.05 °/s`, `|phi| <= 3.0°`, `|beta| <= 0.3°` |
| Modal damping (`2,000 m`, `85% Vmax` = `455.6 km/h`) | Dutch roll `ζ_d = 0.231` (`ζ_d·ω_nd = 0.979 rad/s`), short period `ζ_sp = 0.504` | `ζ_d >= 0.19`, `ζ_d·ω_nd >= 0.35`, `ζ_sp ∈ [0.35, 1.30]` |
| Hard turn (`3.0 G` / `4.0 G` coord, `3.0 G` uncoord) | `3G` coord `|β_max| = 0.21°`, `p_p2p = 0.38 °/s`, `q_p2p = 0.05 °/s` (`4.0G`: `|β_max| = 0.23°`) | `|β_max| <= 2.5°`, `p_p2p <= 1.5 °/s`, `q_p2p <= 0.5 °/s` |
| Roll rate (`1,000 m`, `300/450/600/700 km/h` IAS) | `49.1 / 67.2 / 69.7 / 64.0 °/s` (`700 km/h` = `64.0 °/s`) | Dynamic-pressure stiffening + class envelope |
| Stall & spin (`3,000 m`) | Buffet margin `2.2°` (`12.8°` vs `15.0°` stall), `1G/3G` pre-stall `|p| = 1.1/0.0 °/s`, spin `max|r| = 38.8 °/s`, recovery loss `117.0 m` | Pre-stall buffet `1°–3°`, smooth break, loss `<= 300 m` |
| Landing, trim & flat takeoff | `3 m/s` rebound `0.000 m`, rollout `Δhdg = 0.03°`, flap+gear `maxUpVz = 0.96 m/s`, takeoff `822 m` (`tick 5428`, hash `4C59918FF8E2B154`) | Rebound `< 0.50 m`, `Δhdg < 5.0°`, `maxUpVz <= 3.0 m/s` |

## Spec 0138 Exterior Shape Validation

All three Spec 0138 Step 2 P0 exterior defects fixed in `tools/blender/build_mosquito_fb6.py` and `tools/blender/build_mosquito_fb6_skin.py`, with untouched cockpit glazing (`CANOPY_SECTIONS` / `mosquito-fb6_cockpit.glb`):

- **Swept wing-root Merlin 25 leading-edge radiators:** Watertight lofted radiator housings (`|X| = 0.56..2.08 m`, forward overhang upper lip `Y = +1.638 m`, lower lip `Y = +1.602 m`) with recessed open 5-bay intakes, dark honeycomb cores, vertical cooling fins, horizontal splitter shelves, and 4 vertical divider vanes per wing, seamlessly integrated into the 4K RAF Day Fighter camo atlas.
- **Full-length Merlin nacelle tail cones:** Replaced the stubby `Y = -1.62 m` aft fairing and trimmed the pinched raw lower-aft nacelle behind `Y = -0.92 m` with streamlined U-to-circular boat-tail cones (`Y = -0.84..-2.338 m`) matching `gear.toml` `[[loft]] "lower nacelle"` seamlessly at `Y = -0.92 m` and tapering past the wing trailing edge (`Y = -1.91 m`) between `FlapIn` and `FlapOut`, with rising Medium Sea Grey belly demarcation.
- **Closed elevator tip slots:** Corrected `trim_tailplane_elevator_overlap()` horn-balance cutout from `|X| = 2.66 m` to `|X| = 2.808 m` (matching `ElevatorSurfL/R` horn start at `|X| = 2.815 m`, leaving a crisp ~8 mm clearance gap and zero open slots).

| Check | Result |
|---|---|
| `validate_aircraft.py` (`mosquito-fb6_lod0.glb`) | `59,806` tris (`<= 66,000`), `0` missing nodes, `0` warnings, `0` failures |
| `measure_planform.py --aircraft mosquito-fb6` | `span 16.51`, `length 12.36`, `area 40.3` (`-4.5%` of `42.18`), `ripple LE 1.3 TE 3.0 L/R 2.5 cm` |
| `blueprint_score.py --aircraft mosquito-fb6` (MAP No. 336) | `side IoU 0.933` (`p95 81.9 cm`), `top IoU 0.926` (up from `0.915`, `p95 109.9 -> 85.9 cm`), `front IoU 0.671` (`p95 24.0 cm`) |
| Independent 3-view overlay (`De Havilland Mosquito Mk IX` SVG, measure-only) | `top overlap 0.913` (up from `0.904`, `red 6.58 -> 5.79 m²`), `side overlap 0.891` (Mk IX drawing has longer glazed bomber nose & two-stage Merlin cowls) |
| `audit_gear.py -- mosquito-fb6` | `PASS` (`poke=0`, `side=0`, `clash=0`, `bay_out=0`, `hollow_cm2=5` down from `85`, `contact_mm=0.4`) |
| `check_airframe_skin` / `check_normal_maps` / `check_fin_tip` | `0` patches `>80 cm²` / `ok curl +0.99` / `0.0 mm` (LOD0/1/2) |
| `build_hit_volumes.py` (`damage.json`) | `worst 100%` coverage across all zones |
| `check_takeoffs.py --only mosquito-fb6` | `825 m`, tick `5506`, hash `AF9271CDE0B16D6B OK` (bit-identical) |
