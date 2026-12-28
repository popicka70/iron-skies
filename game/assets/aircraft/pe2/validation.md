# Petlyakov Pe-2FT (`pe2`) — Validation Report

## Historical Baseline
- **Role:** Soviet VVS Eastern Front twin-engine dive bomber / fast light bomber (`"White 24"`, 1944 VVS Guards Bomber Aviation Regiment, NKAP 3-tone AMT-4 Green / AMT-12 Dark Grey / AMT-6 Black over AMT-7 Light Blue).
- **Powerplant:** 2× Klimov VK-105PF 12-cylinder liquid-cooled V-12 engines (`1,210 hp` takeoff / `1,260 hp` @ `700 m` 1st gear / `1,180 hp` 2nd gear, two-speed supercharger), driving 3-blade VISh-61B `3.13 m` propellers (`propellerGearRatio: 0.666`, CW rotation on measured nacelle axes `[3.355, ±2.280, 0.245] m`).
- **Dimensions & Mass:** Span `17.16 m`, length `12.66 m`, wing area `40.5 m²`, mean chord `2.36 m`, aspect ratio `7.271`; empty `5,870 kg`, fuel `1,086 kg`, fixed payload `744 kg` (normal loaded test mass `7,700 kg`; max takeoff `8,520 kg`).
- **Forward Fixed Armament (`aircraft.json`):** 1× `12.7 mm Berezin UB` (`vvs-ub-127`, `150` rpg, `1,000 rpm`, `850 m/s`) + 1× `7.62 mm ShKAS` (`vvs-shkas`, `450` rpg, `1,800 rpm`, `825 m/s`) in starboard/port nose troughs (`300 m` convergence), passing `check_gun_placement.py`.
- **Defensive Armament (`gunners.json`, S2):** 4 mounts with twin-fin/nacelle occlusion cutouts:
  - `dorsal`: FT dorsal blister 1× `12.7 mm Berezin UBT` (`vvs-ub-127`, `200` rds, aft arc).
  - `ventral`: lower-aft LU hatch 1× `12.7 mm Berezin UBT` (`vvs-ub-127`, `200` rds, aft-downward arc).
  - `beam_left` / `beam_right`: lateral waist 1× `7.62 mm ShKAS` each (`vvs-shkas`, `350` rds each).
- **Ordnance & Dive Brakes (`bombing.json` / `loadouts.json`):** Clamshell internal fuselage bomb bay (`BombBayVisual`) + underwing Venetian-blind dive brakes (`cd0Increment = 0.068`, `hasAutoPullout: false`), with 3 canonical VVS loadouts: `4x-fab100` (`4× FAB-100`), `4x-fab250sv` (`4× FAB-250sv`), and `2x-fab500sv+2x-fab100` (`2× FAB-500sv` external DER-21 + `2× FAB-100` internal).
- **Sources:** Public historical Soviet VVS Pe-2FT / VK-105PF flight manuals and specifications.

## Flight Model & Rig Calibration
- **Polar (`tools/gen_pe2_aero.py` -> `aero.csv`):** `cd0 = 0.0242` (`+0.0035 cdRadiator`), `oswaldEfficiency = 0.76`, `AR = 7.271`, `CLmax = 1.54`.
- **Measured Envelope (at `7,700 kg` normal loaded mass):**
  - Maximum level speed, sea level: **`460.5 km/h`** (published Pe-2FT `440–465 km/h`).
  - Maximum level speed, `3,700 m`: **`529.5 km/h`**.
  - Maximum level speed, `5,000 m`: **`546.6 km/h`** (published `540–580 km/h`).
  - Nominal radiators-open climb (`2,600 rpm` / 85% rating, `eta = 0.73`): SL **`7.68 m/s`**, `3,500 m` **`7.45 m/s`**, average **`7.56 m/s`** (published `~7.2 m/s` average to `5,000 m`).
  - Clean power-off stall: **`160.1 km/h`** (`CLmax = 1.54`, published `~160 km/h`).
  - One-engine-out (`engine 1` failed & feathered at `2,000 m`, `115 m/s`, 20 s): **`maxAltErr = 1.41 m`**, final heading **`+1.17°`** (bounded within `±3°`).
- **Rigging Calibration (converged `pDot = 0.0000`, `qDot = 0.0000`, `rDot = -0.0000 deg/s²`):**
  - `finOffsetDeg = 0.0096`, `wingWashInDiffDeg = 0.0862`, `fixedElevatorTabBias = 0.02189`.
  - 60 s hands-off cruise @ `2,000 m` (`V80 = 386.0 km/h`, `alpha = 1.12°`, `thr = 0.577`): `max|p| = 0.0017°/s`, `max|phi| = 0.05°`, `max|beta| = 0.001°`, `dAlt = 1.4 m`.

## 3D Exterior & Hero Cockpit Validation
- **Exterior LOD0 (`pe2_lod0.glb`, `tools/blender/refine_pe2.py` on the frozen `pe2_base.blend` + `tools/blender/build_pe2_skin.py`, Protected ADR-0015):**
  - `63,391` geared triangles (`<= 66,000`; `59,250` Stage 1 pre-gear), dimensions `17.135 × 12.678 × 4.140 m` (expected `17.16 × 12.66 m`, within `0.14%`), `validate_aircraft.py` **0 missing contract nodes, 0 warnings, 0 failures**.
  - LOD1 (`pe2_lod1.glb`), LOD2 (`pe2_lod2.glb`), `damage.json` (`worst 99%`), and `imposter.png` (`88,661 px`) regenerated; Spec 0114 BC7 GPU texture compression verified (`aircraft_texture_import.py --check`: `0 file(s) wrong`, `test_aircraft_model_integrity.py` PASS).
  - Exact bisected control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, twin endplate `RudderL/R` under `Rudder` with `Pivot = Vec3F.Zero`), symmetric 3-blade `PropellerL/R`, carved nacelle wheel wells + articulated `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R`/`GearTail`, framed glazed nose, dorsal FT blister, and radio mast flush above canopy roof.
  - 4K procedural PBR VVS skin (`pe2_paint_albedo.png`, `pe2_camo_normal.png`, `pe2_camo_orm.png`, `pe2_camo_ao.png`): AMT-4/AMT-12/AMT-6 over AMT-7, upright NKAP stars with white/red borders, white `"24"` readable left-to-right on both flanks, red spinners, twin VK-105PF exhaust soot. **Spec 0138 P2 wing-root walkway audit:** removed the two ahistorical solid-black wing-root walkway rectangles (`COL_WALKWAY`) in `tools/blender/build_pe2_skin.py` after comparing against Warsaw museum Pe-2FT photos (`MWP 01/02`, `11055242535`), letting continuous 3-tone NKAP camo flow across the inner wings with subtle crew-step wear and flush recessed radiator-outlet louvres (`check_airframe_skin` `0` patches > 80 cm², `check_normal_maps` `+1.00 u +0.93 v +0.94`, `audit_gear` PASS, `check_station_arcs` `dorsal 2/61 [3%] ok, ventral 0/61 ok`, `check_takeoffs` bit-identical `909 m / 6202 / F11F9425C6BB1D2C`).
  - Licensing: Protected ADR-0015 original art/textures/cockpit/builders, adapted from vetted CC0 1.0 `mgg8` geometry base (Sketchfab `2d121f516ff04bb3808888cb35fed32b`, SHA-256 `e2545276876e47c1`). Zero swastikas.
- **Hero 3D Cockpit (`pe2_cockpit.glb`, `tools/blender/build_pe2_cockpit.py`, `art/aircraft/pe2/cockpit_geometry.toml`, Protected ADR-0015):**
  - `47,540` triangles, `689` authored parts, `Fit.VvsTwin`, `CockpitLightingNation.Vvs`, runtime eye `(0.000, 1.045, -2.080)` (Blender `[0.0, 2.080, 1.045]`), 2048×2048 VVS metric dial atlas (`83` cards, `0` problems), Pe-2 spectacle `ControlColumn`, twin VK-105PF quadrant, starboard ESBR-3P bomb release & RSI-4 radio console, and PBP-1B reflector sight (`0.00 mm` lateral/vertical boreline alignment).
  - `check_cockpit_geometry.py --aircraft pe2 --strict-controls`: **0 defects, 0 warnings** across all 8 checks (`glazing_fit 4.50 mm`, `frames_hug_glass 8.08 mm`, `floating_parts 0`, `skin_penetration 0`, `pilot_clearance_view 184.37 mm`, `bezel_overlaps 0`).
  - `check_cockpit_parts.py`: `_PART_ID missing`, identical geometry hash, `661` part names, `0` unknown.
  - `measure_windscreen_geometry.py --check pe2`: `55.0 mm` glass, **`50.4°` rake**, `194.9 mm` roof headroom, `refl Δy = 0.0 mm` (`on glass`), `W 0° = 1.000`, `W -2° = 1.000`, `nose' = -15.68°` (PASS).
- **Non-Pilot Defensive Crew Stations (`pe2_stations.glb`, `tools/blender/build_pe2_stations.py`, Protected ADR-0015):**
  - `688.0 KB` (`<= 2.5 MB` budget), `13,430` triangles, `44` nodes across all 4 defensive mounts (`dorsal` FT semi-turret 12.7 mm UBT, `ventral` MV-2/LU hatch bay 12.7 mm UBT, `beam_left` & `beam_right` oval waist window 7.62 mm ShKAS bays, K-8T ring sights, RPK-10/RSB-bis radio bays).
  - `check_crew_stations.py --require-all` & `--glb`: **0 missing nodes, 0 raycast obstructions** across all 8 `EyeTrack`/`EyeAds` sightlines.

### Shape corrections (spec 0119, series 350 drawing and photographs)
| Item | Before | After | Reference |
| --- | --- | --- | --- |
| Nacelle width | 1.36 m | 0.87 m | 0.85 to 0.88 m, two drawings |
| Spinner diameter | 0.72 m | 0.55 m | 0.56 to 0.58 m, drawing |
| Nacelle tail end | y -2.74 m | y -2.17 m | y -2.17 m, drawing |
| Inner wing height | z -0.20 to +0.35 m | z -0.37 to +0.18 m | z -0.33 to +0.15 m, two drawings; tips unchanged |
| Endplate height / width | 1.77 / 1.70 m (1.04) | 1.81 / 1.54 m (1.18) | 1.80 to 1.83 / 1.51 to 1.52 m, two drawings |
| Tailplane | 46 % up the endplate | 34 % up the endplate | about 33 %, fitting on the side drawing |
| Main axle | z -1.395 m | z -1.695 m | estimate, see below |

- **Main gear length is an estimate (+0.30 m, uncertainty 0.10 m):** no drawing shows the gear down. With the 0.90 m tyre as the scale, the distance from the bay edge to the axle is 0.83 (Warsaw museum), 0.95 and 1.05 (one period photograph, both wheels) and 0.97 tyre diameters (a second one); the model has 0.97. The open doors end level with the top of the tyre, as photographed. Contacts moved with the wheels (`z 1.8451` to `2.1451`).

## Takeoff Golden & Snapshots
- **Takeoff Golden (`tests/data/takeoff_goldens.json`, `check_takeoffs.py --only pe2`):** 15 m screen **`distance_m = 909.0`**, **`tick = 6202`**, **`hash = F11F9425C6BB1D2C`** (`25 s`, `63.1 m/s`). Before the longer main gear of spec 0119: `932.0 m`, tick `6219`, hash `79C30F3C27482E51`, `64.1 m/s`.
- **Inspected Snapshots:** 9 Gallery views in `docs/media/aircraft/snapshots/pe2/` plus `cockpit_smoke_test.sh pe2` (0 frustum/shader errors).
