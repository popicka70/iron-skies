# Lavochkin La-7 — Validation Notes

Engineering flight-model data set for the **Lavochkin La-7** (1944–1945 VVS Eastern Front
late-war air-superiority fighter powered by the direct-injection Shvetsov ASh-82FN
14-cylinder twin-row radial with 2-speed supercharger, 3-blade 3.10 m VISh-105V propeller,
aerodynamic cleanup relocating the carburettor intake to the port wing root and the oil
cooler aft under the mid-fuselage belly, automatic leading-edge slats, and 2× 20 mm ShVAK
synchronised upper-nose cannons). Geometry, weights, powerplant ratings, and published
flight-test anchors are drawn from NII VVS state trials and standard historical references
(Gordon & Khazanov, *Soviet Combat Aircraft of the Second World War Vol. 1*; Shavrov;
NII VVS La-7 production trials 1944–1945); aerodynamic polar coefficients are engineering
estimates calibrated to those anchors.

## Published Reference Figures vs Model

| Metric | Published (NII VVS 1944–45) | Model (3,265 kg ISA) | Delta |
| --- | --- | --- | --- |
| Wing span | 9.80 m | 9.80 m | 0.0% |
| Length | 8.67 m | 8.67 m (model 8.705 m) | +0.4% |
| Wing area | 17.59 m² | 17.59 m² | 0.0% |
| Empty weight | 2,638 kg | 2,638 kg | 0.0% |
| Normal loaded weight | 3,265 kg | 3,265 kg | 0.0% |
| Engine rating (ASh-82FN) | 1,850 hp SL (forsazh) / 1,650 hp @ 1,650 m / 1,460 hp @ 4,650 m | 1,850 hp SL / 1,652 hp @ 1,650 m / 1,460 hp @ 4,650 m | +0.0% / +0.1% / 0.0% |
| Max level speed (SL, forsazh) | ~600 km/h | 605.2 km/h | +0.86% |
| Max level speed (6,000 m, 2nd gear) | 661–680 km/h (ref 668 km/h) | 664.2 km/h | -0.57% |
| Initial rate of climb (SL, forsazh) | 18.3–20.0 m/s (ref 19.3 m/s) | 19.62 m/s | +1.66% |
| Clean stall speed (SL, 3,265 kg) | ~158 km/h | 158.15 km/h | +0.09% |
| Armament | 2× 20 mm ShVAK (200 rpg, 700 rpm sync, 800 m/s) | 2× 20 mm ShVAK (200 rpg, 700 rpm sync, 800 m/s) | Exact |
| External ordnance | 2× FAB-50sv or 2× FAB-100 (DZ-40) | `2xFAB-50sv`, `2xFAB-100` (`vvs-der`) | Exact |

## Engine & Aerodynamic Calibration

- **Supercharger gears (`superchargerGears`):** Two-speed mechanical supercharger
  modelling the ASh-82FN direct-injection 10-minute *forsazh* sea-level boost (`1,850 hp`
  at SL, decaying smoothly to `1,652 hp` at `1,650 m` in 1st gear) and 2nd gear rated
  `1,460 hp` up to `5,700 m` critical altitude (`1,406 hp` at `6,000 m`).
- **Polar (`tools/gen_la7_aero.py` -> `aero.csv`):** `CD0 = 0.0182` plus
  `cdRadiator = 0.0036` (combined zero-lift drag `0.0218`, reflecting La-7's sealed wheel
  bays, wing-root carburettor intake, and cleaner aft belly oil cooler vs La-5FN's `0.0228`),
  `oswaldEfficiency = 0.58`, `CLmax = 1.54` at `16°` with automatic leading-edge slats,
  and `propellerEfficiency = 0.85` (3.10 m VISh-105V).
- **Ground stance & gear geometry:** Main wheel tyres at Blender `(±1.4024, +0.6156, -1.5147)`
  (`R = 0.325 m`, contact `Z = -1.8403 m`) and tail wheel at `(0.0, -4.6577, -0.3873)`
  (`R = 0.155 m`, contact `Z = -0.5424 m`), yielding a `13.83°` 3-point attitude, `11.7%`
  static tail load, and `0.290 m` level-attitude prop tip ground clearance.

## Verification

- `dotnet build game/IronSkies.Game.csproj`: 0 warnings, 0 errors.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`: **4,376 / 4,376 passed** (`La7DataTests`, `MultiEngineTests` golden `0x4A10B308999665C7UL`, and full fleet suite green), including 2,000 m 60 s hands-off cruise rigging (`finOffsetDeg = 1.3400`, `wingWashInDiffDeg = 0.1245`, `fixedElevatorTabBias = -0.00755`, `max|p| = 0.0460 deg/s`, `end|p| = 0.0040 deg/s`, `max|phi| = 1.12 deg`, `max|beta| = 0.021 deg`, `dAlt = +17.3 m`).
- `python3 tools/check_gun_placement.py`: 2× 20 mm ShVAK cowl muzzles `[2.305, ±0.130, -0.431]` verified flush with smooth upper cowling (`GUN PLACEMENT OK: 41 aircraft`).
- Exterior (frozen base `art/aircraft/la7/la7_base.blend` from `tools/blender/build_la7.py`, then `refine_la7.py` + `build_la7_skin.py`; stowed gear: spec 0124): `validate_aircraft.py` OK (`61,176` tris LOD0, `9.8000 × 8.7049 × 3.3598 m`, 0 missing nodes/warnings/failures), `audit_control_surfaces.py` OK (`overlay = 0.0`, `boundary = 0`, `nonmanifold = 0`, `0 mm` axis residual on `AileronL`/`FlapL`/`ElevatorL`). The shipped scene comes from `build_gear.py` with `art/aircraft/la7/gear.toml`; its `[[lay]]` step brings the aft edge of the fairing behind the canopy from 2 to 13 mm above the hull down to 2 mm and closes it with a lip (2026-12-27, `check_spine_slits.py`: 3.38 -> 0.03 square degrees of sky; side outline moves by at most 2.5 mm). Its `[[tip]]` step gives fin and rudder one round outline (2026-12-27, `check_fin_tip.py`: notch 37 -> 0.5 mm in LOD0 to LOD2; textures unchanged).
- Hero cockpit (`tools/blender/build_la7_cockpit.py`, `70,553` tris): `check_cockpit_geometry.py --aircraft la7 --strict-controls` PASS (**0 authored-part defects**, `glazing_fit 4.05 mm`, `frames_hug_glass 20.64 mm`), `check_cockpit_parts.py` PASS (`608` parts, `0` unknown, `_PART_ID` stripped), `measure_windscreen_geometry.py --check la7` PASS (`55.0 mm` glass @ `48.5°`, `133.5 mm` headroom, `-0.0 mm` PBP-1A reticle offset, `W 0° = 1.000`, `W -2° = 1.000`, `nose' = -3.09°`).
- Headless take-off (`--takeoff-test --aircraft la7 --start-location airfield`): lift-off `561 m` (`49.8 m/s`), 15 m AGL at **`854.0 m`** (`27 s`, `58.9 m/s`, `max-bank 0.53°`, `max-heading-error 2.28°`, `tick 6554`, hash `97C7E6BC4DA91488`; recorded in `tests/data/takeoff_goldens.json`). Default `spitfire-mk9` golden (`648 m / 5483 / 61A9FB5739948190`) bit-identical.
