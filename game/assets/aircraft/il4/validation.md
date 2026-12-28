# Ilyushin Il-4 (DB-3F) (`il4`) — Validation Report

## Historical Baseline
- **Role:** Soviet VVS ADD (Long-Range Aviation) Eastern Front twin-engine medium / long-range bomber (`"White 15"`, 1943–44 night-camo AMT-4 Green / AMT-6 Black upper over AMT-7 Light Blue undersides, outlined Red Stars on wings, fuselage, and tall single fin).
- **Powerplant:** 2× Tumansky M-88B 14-cylinder twin-row air-cooled radial engines (`1,100 hp` / `820,270 W` 5-min takeoff rating @ `2,400 rpm`, `920 hp` SL rated, `1,000 hp` @ `6,000–6,700 m`, two-speed supercharger), driving 3-blade VISh-23 `3.40 m` propellers (`propellerGearRatio: 0.666`, CW rotation on measured nacelle axes `[2.820, ±2.600, 0.300] m`; Spec 0138 inward shift from `±2.750 m`, main gear track `5.20 m` = `-2.8%` vs `5.35 m` reference).
- **Dimensions & Mass:** Span `21.44 m`, length `14.80 m` (overall `15.063 m` including glazed-nose ShKAS muzzle), wing area `66.7 m²`, mean chord `3.11 m`, aspect ratio `6.892`; empty `5,800 kg`, fuel `2,200 kg`, fixed payload `1,470 kg` (normal loaded test mass `9,470 kg`; max takeoff `11,300 kg`).
- **Forward Fixed Armament (`aircraft.json`):** None (`weapons: []`, matching `b17g` / `he111-h16` / `wellington-bx`).
- **Defensive Armament (`gunners.json` + `crew.json`, S2 / Spec 0095):** 3 mounts operated by 4 crew members across 5 playable stations (`pilot`, `bombardier`, `nose`, `dorsal`, `ventral`), with single-fin and fuselage occlusion cutouts:
  - `nose` (`navigator`): glazed nose ball-mount 1× `7.62 mm ShKAS` (`vvs-shkas`, `500` rds, forward hemisphere).
  - `dorsal` (`radio_operator`): UTK-1 turret blister 1× `12.7 mm Berezin UBT` (`vvs-ub-127`, `250` rds, `360°` upper arc, `startElevationDeg = 26°` clear of tall single fin occlusion cone).
  - `ventral` (`ventral_gunner`): lower-aft LU belly hatch 1× `7.62 mm ShKAS` (`vvs-shkas`, `500` rds, aft-downward arc, `startElevationDeg = -18°`).
- **Ordnance (`bombing.json` / `loadouts.json`):** Internal belly clamshell bomb bay (`BombBayVisual`) + inner-wing `vvs-der` racks, glazed-nose prone `opb-1r` (`GoerzGv219`) bombardier station, with 3 canonical VVS loadouts: `10x-fab100` (`10× FAB-100`), `4x-fab250sv` (`4× FAB-250sv`), and `2x-fab500sv+4x-fab100` (`2× FAB-500sv` + `4× FAB-100`).
- **Sources:** Public historical Soviet VVS Il-4 (DB-3F) / Tumansky M-88B flight manuals and specifications.

## Flight Model & Rig Calibration
- **Polar (`tools/gen_il4_aero.py` -> `aero.csv`):** `cd0 = 0.0280` (`+0.0032 cdRadiator`), `oswaldEfficiency = 0.78`, `AR = 6.892`, `CLmax = 1.62`.
- **Measured Envelope (at `9,470 kg` normal loaded mass):**
  - Maximum level speed, sea level: **`339.76 km/h`** (published `340 km/h`, **`-0.07%`**, within `±3%`).
  - Maximum level speed, `6,700 m`: **`430.55 km/h`** (published `430 km/h`, **`+0.13%`**, within `±3%`).
  - Nominal radiators-open climb (`92%` rated power, `eta = 0.73`): SL **`4.29 m/s`**, `3,000 m` **`4.39 m/s`**, average **`4.34 m/s`** (published `~4.5 m/s`, **`-3.60%`**, within `±5%`).
  - Clean power-off stall: **`134.85 km/h`** (`CLmax = 1.62`, published `135 km/h`, **`-0.11%`**, within `±5%`).
  - One-engine-out (`engine 1` failed & feathered at `2,000 m`, `88 m/s`, 20 s): holds level flight with bounded altitude error (`< 35 m`) and bounded heading drift (`within ±3°`; `Il4DataTests.OneEngineOut_HoldsLevelFlightWithBoundedHeadingDrift` PASS).
- **Rigging Calibration (`CruiseStabilityTests` & `FleetEnvelopeTests.Category1` PASS):**
  - `finOffsetDeg = 0.037`, `wingWashInDiffDeg = 0.064`, `fixedElevatorTabBias = 0.050`.
  - 60 s hands-off cruise @ `2,000 m`: `max|p| = 0.0267°/s` (`<= 0.055°/s`), `max|phi| = 1.25°` (`<= 3.0°`), `max|beta| = 0.077°` (`<= 0.30°`), `dAlt = +13.1 m`.

## 3D Exterior, Hero Cockpit & Crew Stations Validation
- **Exterior LOD0 (`il4_lod0.glb`, `tools/blender/build_il4.py` + `tools/blender/build_il4_skin.py`, Protected ADR-0015):**
  - `60,828` triangles (budget `<= 66,000`, `13.0 MiB` GLB; down from `64,662` actual tris pre-Spec 0138), bounds `21.441 × 15.063 × 5.368 m`, `validate_aircraft.py` **0 missing contract nodes, 0 warnings, 0 failures**, `audit_control_surfaces.py` OK (`span 3.67 m, hinge_bow 4 mm, overlay 0.0, axis_vs_le 0.54°`).
  - LOD1 (`il4_lod1.glb`, `1.1 MiB`), LOD2 (`il4_lod2.glb`, `487 KiB`), `damage.json` hit volumes (`worst 99%`), and `imposter.png` (`11 KiB`, `99,254 px`) regenerated; Spec 0114 BC7 GPU texture compression verified (`aircraft_texture_import.py --check`: **`0 file(s) wrong`**).
  - **Spec 0138 shape rework:**
    - Outer wing un-swept and chord-mapped (`measure_planform.py`: sweep `5.0° -> 1.9°`, area `63.5 (-4.8%) -> 65.8 m² (-1.3% of 66.7 m²)`, LE ripple `2.6 -> 2.0 cm`, TE ripple `3.6 -> 2.7 cm <= 3.0 cm`, L/R `2.5 cm`); `FlapL/R`, `AileronL/R`, `WingLeadingEdgeLouvers`, pitot, wingtip nav lights, and hinge axes synced.
    - Glazed nose chin raised `+0.135 m` and width slimmed `-13%` ahead of `Y = +1.80` (pilot cockpit aperture `Y <= +1.80`, `Canopy`, `CanopyHoodGlass`, `glazing_fit 4.50 mm`, `skin_penetration 0`, and `measure_windscreen_geometry` unchanged); nacelles, radials, props, wheel wells, and main gear shifted `-0.15 m` inward (`±2.75 -> ±2.60 m`, `audit_gear.py -- il4` PASS: `poke=0, clash=0, hollow_cm2=5, contact_mm=0.0, track 5.20 m [-2.8%]`).
    - Replaced raw `kil` + `Loft02` with continuous rounded procedural fin + sloped-bottom full-height `Rudder` hugging `FuselageRear` tail cone (`+12 mm`, eliminating `27 cm` under-rudder wedge gap) and added `[[tip]]` in `art/aircraft/il4/gear.toml`: `check_fin_tip.py` reduced from `194.0 / 193.8 / 193.2 mm` to **`0.4 / 0.7 / 2.3 mm`** across LOD0/1/2 (hard-gated `<= 5.0 mm`); tailplane shifted `-0.16 m` aft.
    - Independent drawing overlays (`overlay_drawing.py`, measure-only; no `blueprint.json` because exterior base mesh is Sketchfab CC BY 4.0): Wikimedia `Iljusin_Il-4.svg` top `0.866 -> 0.947` (blue `9.39 -> 2.11 m²`), side `0.895 -> 0.917` (blue `1.88 -> 0.53 m²`); GVG PD two-view silhouette top `0.824 -> 0.915`, side `0.806 -> 0.834`.
  - Plane-bisected zero-pivot control surfaces (`AileronL/R`, `FlapL/R`, `ElevatorL/R`, tall single `Rudder` with `Pivot = Vec3F.Zero`), symmetric 3-blade `3.40 m` `PropellerL/R`, twin 14-cylinder M-88B radial engines, carved nacelle wheel wells + articulated semi-retracting extended `GearMainL/R`/`GearOleoL/R`/`GearWheelL/R`/`GearDoorsL/R`/`GearTail`, multi-pane glazed navigator nose with dark interior, stepped pilot greenhouse, UTK-1 dorsal turret blister, and dorsal aerial mast + wire.
  - 4K procedural PBR VVS ADD skin (`il4_paint_albedo.png`, `il4_camo_normal.png`, `il4_camo_orm.png`, `il4_camo_ao.png`): AMT-4 Green / AMT-6 Black night-camo upper over AMT-7 Light Blue undersides, outlined Red Stars on wings, fuselage, and tall single fin, white tactical `"15"` readable left-to-right on both flanks, radial collector exhaust soot.
  - Licensing: Combined-provenance `game/assets/aircraft/il4/LICENSE` — exterior geometry adapted from vetted CC BY 4.0 `"Il-4"` by `manilov.ap` (Sketchfab `0a41d326f797462e87c35a434a2183f0`, SHA-256 `a749ef6db57a806e`; root transform reset, all 59 bundled materials, 14 JPEGs, UVs, and Poser crew stripped); original 4K PBR skin, hero cockpit, 3D crew stations, and builders Protected (ADR-0015). Zero swastikas.
- **Hero 3D Cockpit (`il4_cockpit.glb`, `tools/blender/build_il4_cockpit.py`, `art/aircraft/il4/cockpit_geometry.toml`, Protected ADR-0015):**
  - `44,030` triangles (`7.46 MiB`), `672` authored parts, `Fit.VvsTwin` (with `0–300 °C` M-88B radial CHT scaling), `CockpitLightingNation.Vvs`, runtime eye `(0.000, 1.380, -0.920)` (Blender `[0.000, 0.920, 1.380]`), 2048×2048 VVS metric dial atlas (`83` cards, `0` problems), bomber spectacle `ControlColumn`, twin M-88B throttle/prop/mixture pedestal, starboard ESBR-3P bomb release / cowl-shutter / radio console, and hidden bomber eye-line reference quad (`ReflectorPane` hidden at runtime in `FighterCockpit.cs`).
  - `check_cockpit_geometry.py --aircraft il4 --strict-controls`: **0 defects, 0 warnings** across all 8 checks (`glazing_fit 4.50 mm`, `frames_hug_glass 7.86 mm`, `floating_parts 0`, `skin_penetration 0`, `pilot_clearance_view 122.44 mm`, `bezel_overlaps 0`).
  - `check_cockpit_parts.py`: `_PART_ID missing`, identical geometry hash `8951c09f72de3504...`, `644` part names, `0` unknown.
  - `measure_windscreen_geometry.py --check il4`: `55.0 mm` K-4 glass, **`44.1°` rake**, `134.8 mm` roof headroom, `refl Δy = 0.0 mm` (`on glass`), `W 0° = 1.000`, `W -2° = 1.000`, `nose' = -5.0°` (PASS).
- **Non-Pilot Defensive Crew Stations (`il4_stations.glb`, `tools/blender/build_il4_stations.py`, Protected ADR-0015):**
  - `663.7 KiB` (`<= 2.5 MB` budget), `13,390` triangles, `38` nodes across all 4 non-pilot stations (glazed-nose prone OPB-1R bombardier, glazed-nose 7.62 mm ShKAS ball mount, dorsal UTK-1 turret 12.7 mm UBT, ventral LU belly hatch 7.62 mm ShKAS).
  - `check_crew_stations.py --require-all` & `--glb`: **0 missing nodes, 0 raycast obstructions**; headless `--crew-station-test` PASS (`stations=5 (gun=3 bomb=1 obs=0) shots=18 roe=True reload=True rigs=True returnPilot=True`).

## Takeoff Golden & Snapshots
- **Takeoff Golden (`tests/data/takeoff_goldens.json`, `check_takeoffs.py --only il4`):** 15 m screen **`distance_m = 873.0`**, **`tick = 6804`**, **`hash = A6A228FBCD27E924`** (`28 s`, `52.3 m/s`). Spec 0138 inward engine/gear shift (`±2.750 -> ±2.600 m`) preserved exact takeoff distance (`873.0 m`), tick (`6804`), duration (`28 s`), and speed (`52.3 m/s`) while shifting only the deterministic state hash (`0E5F58E845273806 -> A6A228FBCD27E924`).
- **Inspected Snapshots:** 9 Gallery views in `docs/media/aircraft/snapshots/il4/` plus `cockpit_smoke_test.sh il4` (PASS, 0 frustum/shader errors) and in-gallery cockpit panel view.
