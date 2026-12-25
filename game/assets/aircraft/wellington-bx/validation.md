# Vickers Wellington B Mk X (`wellington-bx`) — Validation Report

## Historical Baseline
- **Role:** RAF Bomber Command twin-engine medium/heavy night bomber (geodetic airframe, `HE239 / NA-Y` Night Scheme).
- **Powerplant:** 2x Bristol Hercules VI/XVI 14-cylinder sleeve-valve radials (1,675 hp TO / 1,500 hp @ 4,000 m), 3-blade De Havilland Hydromatic 3.56 m propellers (`propellerGearRatio: 0.444`).
- **Dimensions & Mass:** Span `26.26 m`, wing area `78.04 m²`, mean chord `2.97 m`, empty `8,417 kg`, fuel `2,450 kg`, fixed payload `3,433 kg` (loaded `14,300 kg`).
- **Defensive Armament (`gunners.json` / `crew.json`, Spec 0103 / ADR-0054):** 5-man Bomber Command crew (4 playable stations: `pilot`, `bombardier`, `nose`, `tail`; dual-role `air_bomber` links `bombardier` + `nose`). Two powered hydraulic Frazer-Nash turrets (6× `.303 Browning Mk II` total; phantom waist beam mounts removed per AP 2099 / AP 1578):
  - `nose`: FN.5/FN.5A twin `.303`, `1,150 rpm`, `600 rpg` (`1,200` total), `[-95, 95]` az, `[-45, 60]` el, `45/40°/s`, `computingSight = false` Mk II/III reflector, propeller disc aft-beam cutouts.
  - `tail`: FN.20/FN.20A quad `.303`, `1,150 rpm`, `2,500 rpg` (`10,000` total), `[90, 270]` az, `[-45, 60]` el, `35/35°/s`, `computingSight = false` Mk III reflector, tall single fin & tailplane cutouts.
- **Ordnance (`loadouts.json` / `bombing.json`):** RAF Mk XIV bombsight with internal clamshell bomb bay: `4000lb-cookie` (`uk-hc-4000`), `9x500lb` (`uk-mc-500`), `18x250lb` (`uk-mc-250`).
- **Sources:** Public historical RAF Pilot's Notes & Air Publication specifications for Vickers Wellington B Mk X / Hercules VI/XVI.

## Flight Model & Rig Calibration (`rig_cal`)
- Polar: `cd0 = 0.0294`, `oswaldEfficiency = 0.78`, `AR = 8.84` (`aero.csv` from `tools/gen_wellington_bx_aero.py`).
- Trims converged (`pDot = 0.0007`, `qDot = 0.0003`, `rDot = -0.0001 deg/s²`):
  - `finOffsetDeg = 0.0138`
  - `wingWashInDiffDeg = 0.0811`
  - `fixedElevatorTabBias = 0.03623`
- 60 s hands-off cruise @ 2,000 m (`V80 = 324.4 km/h`, `alpha = 1.74 deg`, `thr = 0.595`): `max|p| = 0.0031 deg/s`, `max|beta| = 0.0061 deg`, `dAlt = 0.7 m`.
- Level maximum speeds: SL `387.5 km/h`, 2,100 m `405.0 km/h`, 4,900 m `412.0 km/h`.
- Recorded trajectory hash: `0xD4BBCC99E48B45ADUL`.

## 3D Exterior & Cockpit Validation
- Exterior LOD0 (`wellington-bx_lod0.glb`): `47,262` tris, `size = [26.29, 18.86, 6.83] m` (repaired missing exterior Frazer-Nash FN.20 quad-`.303` tail turret cupola, framing, cast collar, and 4× `.303` barrels across `lod0/1/2.glb` with articulated `ExteriorTurretYaw/Pitch_{nose,tail}` & `ExteriorHideCap_{nose,tail,bombardier}`), `validate_aircraft.py` **0 missing, 0 warnings, 0 failures**.
- Non-pilot crew stations (`wellington-bx_stations.glb`, `tools/blender/build_wellington_bx_stations.py`, Protected ADR-0015): `18,608` tris, `970.0 KB` (`<= 3.8 MB`), 3 hero interior stations showcasing Barnes Wallis diagonal crisscross geodetic alloy-lattice interior walls/tail tunnel (FN.5 nose, FN.20 quad tail w/ night-ops cut-out slot & long geodetic tail tunnel, unobstructed prone Mk XIV chin blister); `check_crew_stations.py` **0 missing nodes, 0 raycast obstructions**.
- Symmetric `PropellerL/R` pivots (Godot frame): `(±2.930, -0.378, -5.751) m` (static Hercules cylinders separated from spinning blades; baked-in open bomb bay doors stripped so `BombBayVisual` handles animated doors cleanly).
- Gear contacts aligned to GLB tyres: main `[3.05, ±2.93, 2.97]`, steerable tail `[-6.98, 0.0, 1.54]` (tail spring `220,000 N/m`, damping `42,000 N·s/m` leaving healthy static compression travel).
- Cockpit (`wellington-bx_cockpit.glb`, `Fit.Mosquito`, `eye_m = [0.0, 0.45, -5.92]`): `check_cockpit_geometry.py --aircraft wellington-bx --strict-controls` **0 authored-part defects** across all 8 checks (133 parts; `glazing_fit 2.00 mm`, `frames_hug_glass 7.65 mm`).
- Licensing: `LICENSE` marks original project geometry/textures/cockpit/builders Protected (ADR-0015), adapted from CC0 1.0 reference (`mgg8`, Sketchfab `b4fa6f7ddbfa43798e79cabfdd142de3`). Zero swastikas.

## Takeoff Golden
- `distance_m = 953.0`, `tick = 6988`, `hash = D12DBDD622BC0506` (29 s, 59.1 m/s).
