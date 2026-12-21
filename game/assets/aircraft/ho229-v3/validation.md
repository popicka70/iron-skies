# Horten Ho 229 V3 (`ho229-v3`) — Validation Report

## Historical Baseline
- **Role:** Late-war German swept flying-wing twin-turbojet fighter-bomber prototype (Go 229 A-0 lineage).
- **Powerplant:** 2x Junkers Jumo 004B axial turbojets (`8.83 kN` static thrust each, `idleRpm = 3,000`, `maxRpm = 8,700`).
- **Dimensions & Mass:** Span `16.76 m`, length `7.15 m`, wing area `50.20 m²`, mean chord `3.00 m`, empty `4,600 kg`, fuel `1,700 kg`, fixed payload `612 kg` (loaded `6,912 kg`).
- **Armament & Ordnance:** 2x 30 mm MK 103 cannon (`120` rpg); `2xsc500` external fighter-bomber rack (`Revi 16B` reflector dive sight).
- **Note on Drag Polar:** Blended plywood flying wing has low wetted-area-to-wing-area ratio (`cd0 = 0.0068` -> effective drag area `~0.34 m²`, vs podded Me 262 `0.37 m²`).

## Flight Model & Rig Calibration (`rig_cal`)
- Polar: `cd0 = 0.0068`, `oswaldEfficiency = 0.82`, `AR = 5.60` (`aero.csv` from `tools/gen_ho229_v3_aero.py`).
- Trims converged (`fin = 0.0000`, `wash = 0.0000`, `elevTab = 0.01068`): `max|p| = 0.0000 deg/s`, `max|beta| = 0.0000 deg`.
- Level maximum speeds: SL `860.1 km/h`, 2,100 m `889.6 km/h`, 4,900 m `896.4 km/h`.
- Recorded trajectory hash: `0xE8D3D75EF7BA6A9CUL`.

## 3D Exterior & Cockpit Validation
- Exterior LOD0 (`ho229-v3_lod0.glb`): `36,052` tris, `size = [16.762, 7.155, 2.795] m`, `validate_aircraft.py --tolerance 0.12` **0 missing, 0 warnings, 0 failures**.
- Double-walled canopy inner shells deduplicated; center beaver-tail `Rudder` and swept elevons/flaps cleanly separated.
- Tricycle gear aligned to GLB tyres: main `[-0.75, ±1.63, 1.59]`, steerable nose `[2.54, 0.0, 1.60]`.
- Cockpit (`ho229-v3_cockpit.glb`, `Fit.Me262`, `eye_m = [0.0, 0.90, -2.50]`, windscreen rake `66.3°`): `check_cockpit_geometry.py --aircraft ho229-v3 --strict-controls` **0 authored-part defects** across all 8 checks (`head_clearance_mm = 205.88 mm`).
- Licensing: `LICENSE` marks original PBR textures, cockpit, and builder scripts Protected (ADR-0015), adapted from CC BY 4.0 reference (`vit4ce`, Sketchfab `3b3683869d484aa9b559cc1ab461524b`). Zero swastikas.

## Takeoff Golden
- `distance_m = 823.0`, `tick = 8843`, `hash = 030FCAFBB70F813E` (36 s, 52.6 m/s).
