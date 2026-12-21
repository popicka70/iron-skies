# Messerschmitt Me 163 B-1a Komet (`me163-b1a`) — Validation Report

## Historical Baseline
- **Role:** Late-war German tailless swept-wing liquid-bipropellant rocket interceptor (`JG 400`, "White 14").
- **Powerplant:** 1x Walter HWK 109-509A-2 liquid rocket (`16.7 kN` max static thrust, `4.46 kg/s` full-throttle propellant burn, T-Stoff / C-Stoff, `rocketMinThrustFraction = 0.09`, `rocketCutoffThrottle = 0.04`, `rocketVacuumThrustGain = 0.08`, `rocketLagSeconds = 0.5`).
- **Dimensions & Mass:** Span `9.33 m`, length `6.03 m`, wing area `19.60 m²`, mean chord `2.10 m`, empty `1,905 kg`, propellant `2,010 kg`, fixed payload `395 kg` (loaded `4,310 kg`).
- **Armament:** 2x 30 mm MK 108 cannon (`60` rpg).
- **Note on Drag Polar:** Compact tailless interceptor with thick reflex airfoil, nose wind-generator, and fixed tailwheel (`cd0 = 0.0225`, effective drag area `~0.44 m²`).

## Flight Model & Rig Calibration (`rig_cal`)
- Polar: `cd0 = 0.0225`, `oswaldEfficiency = 0.80`, `AR = 4.44` (`aero.csv` from `tools/gen_me163_b1a_aero.py`).
- Trims converged (`fin = 0.0000`, `wash = 0.0000`, `elevTab = 0.01702`): `pDot = 0.0000`, `qDot = 0.0000`, `rDot = 0.0000 deg/s²`, `V80 = 790.0 km/h`, `thr = 0.636`, `max|p| = 0.0000 deg/s`, `max|beta| = 0.0000 deg`, `dAlt = 111.5 m` (60 s propellant burn).
- Level maximum speeds (`rig_cal`): SL `887.2 km/h`, 2,100 m `992.9 km/h`, 4,900 m `1,008.0 km/h` (`rig_cal` clamp).
- Recorded trajectory hash: `0x34DE1C79DA3B5A02UL`.

## 3D Exterior & Cockpit Validation
- Exterior LOD0 (`me163-b1a_lod0.glb`): `23,170` tris, `size = [9.298, 6.027, 2.872] m`, `validate_aircraft.py --tolerance 0.12` **0 missing, 0 warnings, 0 failures**.
- Catmull-Clark subdivided egg fuselage & swept wings, single-walled procedural bubble canopy, jettisonable 2-wheel takeoff dolly, ventral skid, fixed rubber tailwheel, nose wind-generator `Propeller` (`[−0.012, 0.088, −2.965]`).
- Landing gear contacts aligned to GLB tyres: main dolly `[0.45, ±0.78, 1.22]`, steerable tail `[-2.50, 0.0, 0.90]`.
- Cockpit (`me163-b1a_cockpit.glb`, `Fit.Bf109K4` RLM 66, `eye_m = [0.0, 0.82, -0.88]`, windscreen rake `54.6°`): `check_cockpit_geometry.py --aircraft me163-b1a --strict-controls` **0 authored-part defects** across all 8 checks (`pilot_clearance_view = 206.84 mm`).
- Licensing: `LICENSE` marks original PBR textures, cockpit, and builder scripts Protected (ADR-0015), adapted from CC BY 4.0 reference (`vonBerlichingen`, Sketchfab `efd3765279bf44209917c88c0c794875`). Zero swastikas.

## Takeoff Golden
- `distance_m = 1141.0`, `tick = 6706`, `hash = 319F76A8A28035EB` (27 s, 80.6 m/s).
