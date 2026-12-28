# Tupolev Tu-2S (`tu2`) — Validation Report

## Historical Baseline
- **Role:** Soviet VVS Eastern Front late-war twin-engine fast medium/dive bomber (`"White 08"`, 1944–45 VVS 6th Bomber Aviation Corps / Bomber Aviation Division, NKAP 3-tone AMT-4 Green / AMT-12 Dark Grey / AMT-1 Light Brown upper over AMT-7 Light Blue undersides).
- **Powerplant:** 2× Shvetsov ASh-82FN 14-cylinder twin-row air-cooled radial engines with direct fuel injection (`1,850 hp` takeoff / `1,650 hp` @ `1,650 m` 1st gear / `1,460 hp` @ `4,650 m` 2nd gear, two-speed supercharger), driving 3-blade AV-5-167A `3.80 m` propellers (`propellerGearRatio: 0.6875`, CW rotation on measured nacelle axes `[3.005, ±2.615, 0.108] m`).
- **Dimensions & Mass:** Span `18.86 m`, length `13.80 m`, wing area `48.52 m²`, mean chord `2.573 m`, aspect ratio `7.331`; empty `7,601 kg`, fuel `1,937 kg`, fixed payload `1,000 kg` (normal loaded test mass `10,538 kg`; max takeoff `11,768 kg`).
- **Forward Fixed Armament (`aircraft.json`):** 2× wing-root `20 mm ShVAK` cannons (`vvs-shvak`, `200` rpg, `700 rpm`, `800 m/s`, `projectileMass: 0.096 kg`, `300 m` convergence at `|Y| = 0.660 m` strictly inboard of the `3.80 m` prop arcs), passing `check_gun_placement.py`.
- **Defensive Armament (`gunners.json`, S2):** 3× `12.7 mm Berezin UBT` (`vvs-ub-127`, `250` rpg each) mounts with twin-fin/nacelle occlusion cutouts and clear initial elevation angles:
  - `dorsal_fwd`: navigator-gunner behind pilot canopy (`vvs-ub-127`, `250` rds, aft-upward arc).
  - `dorsal_aft`: radio-operator upper dorsal hatch (`vvs-ub-127`, `250` rds, aft-upward arc).
  - `ventral`: LU-68 lower-aft belly hatch (`vvs-ub-127`, `250` rds, aft-downward arc).
- **Ordnance (`bombing.json` / `loadouts.json`):** Internal clamshell fuselage bomb bay (`BombBayVisual`, `zMin=-1.45, zMax=1.65`) plus inner-wing `vvs-der` racks with 3 canonical VVS loadouts: `4x-fab250sv` (`4× FAB-250sv` internal), `2x-fab500sv` (`2× FAB-500sv` internal), and `4x-fab500sv` (`2× FAB-500sv` internal + `2× FAB-500sv` external DER).
- **Sources:** Public historical Soviet VVS Tu-2S / ASh-82FN flight manuals and NII VVS trials data.

## Flight Model & Rig Calibration
- **Polar (`tools/gen_tu2_aero.py` -> `aero.csv`):** `cd0 = 0.0246` (`+0.0032 cdRadiator`), `oswaldEfficiency = 0.76`, `AR = 7.331`, `CLmax = 1.76`.
- **Measured Envelope (at `10,538 kg` normal loaded mass, `Tu2DataTests`):**
  - Maximum level speed, sea level: **`486.25 km/h`** (published Tu-2S `482 km/h`, **`+0.88%`**, within `±3%`).
  - Maximum level speed, `5,400 m`: **`548.91 km/h`** (published `547–550 km/h`, **`+0.17%`** vs `548 km/h`, within `±3%`).
  - Nominal climb rate: SL **`8.65 m/s`**, `2,500 m` **`7.67 m/s`**, average **`8.16 m/s`** (published `~8.2 m/s`, **`-0.49%`**, within `±5%`).
  - Clean power-off stall: **`160.09 km/h`** (`CLmax = 1.76`, published `~160 km/h`, **`+0.06%`**, within `±5%`).
  - One-engine-out (`engine 1` failed & feathered at `2,000 m`, `20 s`): **`maxAltErr = 1.52 m`**, final heading **`+0.46°`** (bounded within `±3°`).
- **Rigging Calibration (`CruiseStabilityTests` / `FleetEnvelopeTests.Category1`):**
  - `finOffsetDeg = 0.0085`, `wingWashInDiffDeg = 0.0825`, `fixedElevatorTabBias = 0.0300`.
  - 60 s hands-off cruise @ `2,000 m`: `max|p| = 0.0126°/s` (`end p = 0.0016°/s`), `max|phi| = 0.34°`, `max|beta| = 0.005°`, `dAlt = 11.8 m`.
  - Bounded 15 s cruise @ `500 m` (`max|p| = 0.0850°/s`, `max|phi| = 0.578°`, `max|beta| = 0.015°`) and `5,000 m` (`max|p| = 0.1194°/s`, `max|phi| = 0.748°`, `max|beta| = 0.020°`).

## 3D Exterior, Hero Cockpit & Crew Stations Validation
- **Exterior LOD0 (`tu2_lod0.glb`, `tools/blender/build_tu2.py` + `tools/blender/build_tu2_skin.py`, Protected ADR-0015):**
  - `62,898` geared triangles (pre-gear `57,423`, geared budget `<= 66,000`), dimensions `18.820 × 13.801 × 4.531 m` (expected `18.86 × 13.80 m`, within `0.21%`), `validate_aircraft.py` **0 missing contract nodes, 0 warnings, 0 failures**.
  - **Spec 0138 shape & skin rework:**
    - Lowered pilot greenhouse rigidly `-0.150 m` (`+1.205 -> +1.055 m`), shaved the post-war bulbous navigator dorsal blister (`-0.293 m` peak) and aft gunner ramp (`-0.115 m`) flush into a ruler-flat `+0.81 m` mid-spine and `+0.52 m` tailcone, leveled the oversized inner-wing gull-roof ridge (`|X| < 2.22 m`) to a straight horizontal `+0.62 m` center section, and lowered twin endplate vertical fins above the tailplane from `+2.135 m` to `+1.850 m` (`-0.285 m`), keeping all control surfaces, nacelles, and gear wells untouched.
    - Independent 3-view overlays (`overlay_drawing.py`, measure-only; `blueprint_score.py` N/A as CC0 base mesh): OKB Tupolev 103VS side (`59.1 px/m`) **`0.941 -> 0.947`** (blue model over-height cut `0.86 -> 0.38 m²`, `-56%`), GVG front **`0.692 -> 0.722`** (blue `2.59 -> 2.16 m²`), GVG top **`0.941 -> 0.942`**; `measure_planform.py`: `span 18.82, length 13.80, area 52.2 (+7.6%), sweep 3.0°, tail 5.53, ripple LE 2.6 TE 3.1 L/R 5.0 cm`.
    - Removed the oversized solid `#222424` black wing-root rectangles in `build_tu2_skin.py`, letting the 3-tone AMT-4/AMT-12/AMT-1 camo flow continuously across the center section with subtle narrow weathered crew-step scuffing and recentered twin-fin Red Stars (`check_airframe_skin.py`: `0` patches `> 80 cm²`; `check_normal_maps.py`: airframe `curl +1.00`, all 7/7 cockpit maps `+0.99/+1.00`).
  - LOD1 (`tu2_lod1.glb`), LOD2 (`tu2_lod2.glb`), `damage.json` (`build_hit_volumes.py`: `worst 99%`, `WingInnerR 99%`, `WingOuterR 99%`, `TailplaneR 100%`, `Fin 100%`, `body 0.59`), and `imposter.png` (`83,164` px) regenerated; Spec 0114 BC7 GPU texture compression verified (`aircraft_texture_import.py --check`: `0 file(s) wrong`).
  - `audit_gear.py -- tu2`: **PASS** (`poke=0, side=0, clash_wheel/leg/door=0, bay_out=0, bay_top_cm2=0, hollow_cm2=110, open_cm2=0, contact_mm=0.4, exposed=0.0, struts=0`).
  - Exact plane-bisected zero-pivot control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, twin endplate `RudderL/R` under `Rudder` with `Pivot = Vec3F.Zero`; `audit_control_surfaces.py` `span 3.516 m, hinge_bow 8 mm, overlay 0.0, axis_z [-2, 2] mm, boundary 0, nonmanifold 0, suggest_resid_mm 0`), symmetric 3-blade `3.80 m` AV-5-167A `PropellerL/R` + static 14-cyl ASh-82FN radial cylinder stars, articulated landing gear, framed glazed nose & lowered pilot greenhouse, 2× wing-root 20 mm ShVAK barrels, and radio mast flush above canopy roof.
  - 4K procedural PBR VVS skin (`tu2_paint_albedo.png`, `tu2_camo_normal.png`, `tu2_camo_orm.png`, `tu2_camo_ao.png`): AMT-4/AMT-12/AMT-1 over AMT-7, outlined Red Stars on outer wings, fuselage flanks & twin fins, white `"08"` readable left-to-right on both flanks, red spinners, and radial exhaust stains.
  - Licensing: Protected ADR-0015 original art/textures/cockpit/stations/builders, adapted from vetted CC0 1.0 `mgg8` geometry base (Sketchfab `043f87569bd54dad98859bc8b796f9bc`, SHA-256 `8b12d1d10dff3d65`). Zero swastikas.
- **Hero 3D Cockpit (`tu2_cockpit.glb`, `tools/blender/build_tu2_cockpit.py`, `art/aircraft/tu2/cockpit_geometry.toml`, Protected ADR-0015):**
  - `47,243` triangles, `689` authored parts, `Fit.VvsTwin` dual-ASh-82FN Cyrillic metric panel, `CockpitLightingNation.Vvs`, runtime eye `(0.000, 0.855, -2.240)` (Blender `[0.0, 2.240, 0.855]`, lowered `-0.150 m` in lockstep with pilot canopy), 2048×2048 VVS metric dial atlas (`83` cards, `0` problems), spectacle `ControlColumn`, dual throttle/prop/mixture quadrant, and PBP-1/OPB-1 sight (`0.00 mm` lateral/vertical boreline alignment).
  - `check_cockpit_geometry.py --aircraft tu2 --strict-controls`: **8/8 PASS, 0 authored-part defects, 0 bar-end problems** (`glazing_fit 4.50 mm`, `frames_hug_glass 9.36 mm`, `floating_parts 0`, `skin_penetration 0`, `pilot_clearance_view 181.02`, `symmetry 0`, `sight_armour_clearance 0`, `bezel_overlaps 0`).
  - `measure_windscreen_geometry.py --check tu2`: `55.0 mm` glass, **`53.2°` rake**, `194.5 mm` roof headroom, `refl Δy = -0.0 mm` (`on glass`), `margin 0°/-2° = 291.9 / 291.9 mm`, `W 0° = 1.000`, `W -2° = 1.000`, `nose' = -15.64°` (`gain = 1.79°`) (PASS).
- **Non-Pilot Defensive Crew Stations (`tu2_stations.glb`, `tools/blender/build_tu2_stations.py`, Protected ADR-0015):**
  - `583.0 KB` (`<= 2.5 MB` budget), `11,742` triangles, `33` nodes across all 3 defensive 12.7 mm UBT mounts synced to the lowered spine (`dorsal_fwd` `[0.50, 0.0, -0.89]`, `dorsal_aft` `[-4.65, 0.0, -0.60]`, `ventral` `[-6.60, 0.0, 0.62]`).
  - `check_gun_placement.py`, `check_gun_arcs.py` (`0` airframe hits), `check_crew_stations.py --require-all` (`0` warnings), and `check_station_arcs.py --aircraft tu2` (`dorsal_fwd 1/61 = 2%`, `dorsal_aft 0/55 = 0%`, `ventral 0/62 = 0%`, all `ok`); headless `--crew-station-test` **PASS** (`18/18`, `tu2 stations=4 gun=3 bomb=0 shots=12`).

## Takeoff Golden & Snapshots
- **Takeoff Golden (`tests/data/takeoff_goldens.json`, `check_takeoffs.py --only tu2,spitfire-mk9`):** lift-off `476 m` (`51.6 m/s`), 15 m screen **`distance_m = 809.0`**, **`tick = 5640`**, **`hash = 133D16DEB781AFDE`** (`23 s`, `62.0 m/s`, `max-bank = 0.14°`, `max-heading-error = 0.47°`).
- **Inspected Snapshots:** 9 Gallery views in `docs/media/aircraft/snapshots/tu2/` plus `cockpit_smoke_test.sh tu2` (0 frustum/shader errors).
