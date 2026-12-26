# Lavochkin La-5FN — Validation Notes

Engineering flight-model data set for the **Lavochkin La-5FN** (1943–1944 VVS Eastern
Front air-superiority fighter powered by the direct-injection Shvetsov ASh-82FN 14-cylinder
twin-row radial with 2-speed supercharger, 3-blade 3.10 m VISh-105V propeller, automatic
leading-edge slats, and 2× 20 mm ShVAK synchronised cowl cannons). Geometry, weights,
powerplant ratings, and published flight-test anchors are drawn from NII VVS state trials
and standard historical references (Gordon & Khazanov, *Soviet Combat Aircraft of the
Second World War Vol. 1*; Shavrov; NII VVS La-5FN trials 1943); aerodynamic polar
coefficients are engineering estimates calibrated to those anchors.

## Published Reference Figures vs Model

| Metric | Published (NII VVS 1943) | Model (3,265 kg ISA) | Delta |
| --- | --- | --- | --- |
| Wing span | 9.80 m | 9.80 m | 0.0% |
| Length | 8.67 m | 8.67 m | 0.0% |
| Wing area | 17.50 m² | 17.50 m² | 0.0% |
| Empty weight | 2,605 kg | 2,605 kg | 0.0% |
| Normal loaded weight | 3,265 kg | 3,265 kg | 0.0% |
| Engine rating (ASh-82FN) | 1,850 hp SL (forsazh) / 1,650 hp @ 1,650 m / 1,460 hp @ 4,650 m | 1,850 hp SL / 1,657 hp @ 1,650 m / 1,460 hp @ 4,650 m | +0.0% / +0.4% / 0.0% |
| Max level speed (SL, forsazh) | 593 km/h | 590.8 km/h | -0.38% |
| Max level speed (6,250 m, 2nd gear) | 648 km/h | 645.7 km/h | -0.36% |
| Initial rate of climb (SL, forsazh) | 22.7 m/s | 22.38 m/s | -1.39% |
| Clean stall speed (SL, 3,265 kg) | ~160 km/h | 160.1 km/h | +0.07% |
| Armament | 2× 20 mm ShVAK (170–200 rpg, 800 m/s) | 2× 20 mm ShVAK (170 rpg, 700 rpm sync, 800 m/s) | Exact |
| External ordnance | 2× FAB-50sv or 2× FAB-100 (DZ-40) | `2xFAB-50sv`, `2xFAB-100` | Exact |

## Engine & Aerodynamic Calibration

- **Supercharger gears (`superchargerGears`):** Two-speed mechanical supercharger
  modelling the ASh-82FN direct-injection 10-minute *forsazh* sea-level boost (`1,850 hp`
  at SL, decaying smoothly to `1,657 hp` at `1,650 m` in 1st gear) and 2nd gear rated
  `1,460 hp` up to `5,300 m` critical altitude (`1,345 hp` at `6,250 m`).
- **Polar (`tools/gen_la5fn_aero.py` -> `aero.csv`):** `CD0 = 0.0188` plus
  `cdRadiator = 0.0040` (combined zero-lift drag `0.0228`), `oswaldEfficiency = 0.56`,
  `CLmax = 1.51` at `16°` reflecting the Handley-Page automatic leading-edge slats, and
  `propellerEfficiency = 0.85` (3.10 m VISh-105V).
- **Ground stance & gear geometry:** Main wheel tyres at Blender `(±1.380, +0.593, -1.746)`
  (`R = 0.321 m`) and tail wheel at `(0.0, -4.668, -0.496)` (`R = 0.152 m`), yielding a
  `13.38°` 3-point attitude, `11.3%` static tail load, and `0.196 m` level-attitude prop
  tip ground clearance.

## Verification

- `dotnet build game/IronSkies.Game.csproj`: 0 warnings, 0 errors.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`: `La5fnDataTests` + full flight-model suite green, including 2,000 m hands-off cruise rigging (`finOffsetDeg = 1.3580`, `wingWashInDiffDeg = 0.1310`, `fixedElevatorTabBias = -0.00625`, `max|p| = 0.0050 deg/s`, `max|beta| = 0.0027 deg`, `dAlt = +2.4 m` over 60 s).
- `python3 tools/check_gun_placement.py`: 2× 20 mm ShVAK cowl muzzles `[1.926, ±0.260, -0.526]` verified flush with cowling.
- Exterior (`tools/blender/build_la5fn.py` + `la5fn_refine.py` + `build_la5fn_skin.py`): `validate_aircraft.py` OK (`59,461` tris LOD0, `9.7976 × 8.6796 × 3.3668 m`, 0 missing nodes/warnings/failures).
- Hero cockpit (`tools/blender/build_la5fn_cockpit.py`, `34,287` tris): `check_cockpit_geometry.py --aircraft la5fn --strict-controls` PASS (**0 authored-part defects**, `glazing_fit 4.99 mm`, `frames_hug_glass 32.90 mm`), `check_cockpit_parts.py` PASS (`295` parts, `0` unknown, `_PART_ID` stripped), `measure_windscreen_geometry.py` PASS (`55.0 mm` glass @ `48.0°`, `140.5 mm` headroom, `-4.05°` PBP-1A sight, `W 0° = 1.000`, `W -2° = 1.000`, `nose' = -1.87°`).
- Headless take-off (`--takeoff-test --aircraft la5fn --start-location airfield`): lift-off `497 m` (`51.3 m/s`), 15 m AGL at **`792.0 m`** (`24 s`, `62.2 m/s`, `max-bank 0.55°`, `max-heading-error 2.54°`, `tick 5789`, hash `571812B3AC3244DC`; recorded in `tests/data/takeoff_goldens.json`). Default `spitfire-mk9` golden (`648 m / 5483 / 61A9FB5739948190`) bit-identical.
