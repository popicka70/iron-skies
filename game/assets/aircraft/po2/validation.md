# Polikarpov Po-2 (U-2VS "Night Witches") — Validation Record

## Historical Identity & Sources
- **Variant:** Polikarpov Po-2 / U-2VS (*Voiskovoy Samolet* night bomber & utility biplane), 46th Guards Night Bomber Aviation Regiment (*"Night Witches"*), Eastern Front 1943–44, white tactical `"18"`.
- **Powerplant:** Shvetsov M-11D (8.6 L 5-cylinder air-cooled radial, naturally aspirated / unsupercharged):
  - Sea level rated continuous power: 115 hp (116.6 PS @ 1,700 rpm)
  - 1,000 m: 103 hp (`101.9 hp` via naturally-aspirated lapse `decayExponent: 1.245`)
  - 2,000 m: 90 hp
  - 3,000 m (service ceiling): 76 hp
- **Propeller:** 2-blade laminated wooden fixed-pitch propeller (`2.40 m` diameter, direct drive `propellerGearRatio: 1.0`, CW rotation from cockpit).
- **Fixed Undercarriage & Flapless Biplane Wings:** Non-retractable V-strut wire-braced main gear (`retractable: false`, `gearTravelSeconds: 0.0`, `cdGear: 0.0`) with fixed wooden tail skid (`ThirdWheel = WheelSpec.Disabled`), upper & lower fabric-covered wings with linked 4-aileron deflection (`AileronL/R` + `AileronLowerL/R`), no wing flaps (`flapTravelSeconds: 0.0`, `vfeFlapsMs: 0.0`, `FlapMaxDeg = 0.0f`).
- **Armament:**
  - Forward: None (unarmed forward pilot station; `weapons: []`).
  - Rear defensive: Single 7.62 mm ShKAS flexible observer machine gun on Tur-8 scarf ring (`rear`, 500 rds, `vvs-shkas`, aft upper hemisphere with vertical-fin occlusion cone `-7°..+17°`, `startElevationDeg = 22.0°` clear of fin).
  - External bomb loadouts (`loadouts.json`, underwing `vvs-der` racks): `4x-fab50sv` (200 kg), `6x-fab50sv` (300 kg), `2x-fab100` (200 kg).
- **Mass & Geometry:** 11.40 m upper span, 8.17 m length, 33.15 m² total biplane wing area, 770 kg empty / 90 kg fuel / 170 kg crew & night-bomber fixed payload = 1,030 kg normal loaded (1,350 kg max takeoff with bombs).

## Performance Comparison (Model vs Published)

| Metric | Published Reference (U-2VS) | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL | ~152 km/h | **151.93 km/h** (`-0.05%`) | Passes `±3%` (`Po2DataTests`) |
| Max speed @ 2,000 m | ~140 km/h | **139.55 km/h** (`-0.32%`) | Passes `±3%` (`Po2DataTests`) |
| Sea-level climb (1,030 kg) | ~2.8–3.0 m/s (`2.9 m/s`) | **2.988 m/s** @ 81.9 km/h (`+3.03%`) | Passes `±5%` (`Po2DataTests`) |
| Clean stall (1,030 kg) | ~65–70 km/h (`67 km/h`) | **67.92 km/h** (`+1.37%`, `CLmax = 1.397`) | Passes `±5%` (`Po2DataTests`) |
| Dive speed limit (Vne) | 210 km/h (`58.3 m/s`) | **58.3 m/s** | Verified |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | `max|p| = 0.0061 deg/s`, `max|φ| = 0.186°`, `max|β| = 0.008°` | Passes `CruiseStabilityTests` & `FleetEnvelopeTests` |

## Rigging & Stability Calibration
Solved via 3×3 Newton trim equilibrium at 2,000 m, 80% `Vmax` (`116.4 km/h`):
- `finOffsetDeg`: `1.9364`
- `wingWashInDiffDeg`: `0.0617`
- `fixedElevatorTabBias`: `0.01022`
- `slipstreamTorqueRecovery`: `0.60`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0xAD3FC88742E96ADDUL`
- **Takeoff golden (`tests/data/takeoff_goldens.json`):** lift-off `133 m` (`21.0 m/s`), cleared 15 m AGL `316.0 m` (`19 s`, `26.2 m/s`), `tick = 4679`, `hash = E1BD16D053428929`, `max-bank = 0.62°`, `max-heading-error = 5.71°`.

## 3D Model, Cockpit, Crew Station & Licensing
- **Exterior GLB:** `po2_lod0.glb` (**55,811 tris**, span `11.372 m`, length `8.178 m`, height `3.434 m`, `validate_aircraft.py` PASS: 0 missing contract nodes, 0 warnings, 0 failures; Spec 0138 procedural watertight tailplane + sealed center root deck, straight-hinge elevators [`audit_control_surfaces.py` PASS: `hinge_bow_mm = 0`, `overlay = 0.0`, `boundary = 0`, `nonmanifold = 0`], vertical fin, and horn-balanced rudder [`check_fin_tip.py` `0.0 / 0.0 / 0.0 mm` across LOD0–2]; `build_hit_volumes.py` `worst 100%`; `check_airframe_skin.py` `0` patches; `check_normal_maps.py` `ok curl +0.93 u +0.72 v +0.81`); LOD1/LOD2 generated via `build_lods.py` + `951×951` `imposter.png`.
- **Paint scheme:** Original ADR-0015 procedural 4K PBR 1943–44 46th Guards Night Bomber Aviation Regiment (*"Night Witches"*, white tactical `"18"` readable L→R on both flanks): AMT-4 Camouflage Green / AMT-6 Matte Black wavy night-camo upper over AMT-7 Light Blue undersides, pronounced doped-linen wing & tail rib scalloping, varnished birch-plywood forward fuselage, and 1943–45 outlined Soviet Red Stars; Spec 0114 BC7 compressed (`aircraft_texture_import.py --check` `0 file(s) wrong`).
- **Hero open cockpit:** `po2_cockpit.glb` (**21,998 tris**, 244 parts) built via `tools/blender/build_po2_cockpit.py` (`open_cockpit = true`, padded brown leather coaming, compact 3-panel triplex wrap windscreen `25.29°` rake, varnished birch-plywood tub + spruce longerons/truss wires, `Fit.VvsFighter` Cyrillic metric M-11D dials + `KI-11` compass, `CockpitLightingNation.Vvs`, animated stick/rudder bar/throttle/mixture/trim wheel, starboard DER-31 bomb release rack, eye datum Godot `(0.0, 0.720, 0.140)`). `check_cockpit_geometry.py --aircraft po2 --strict-controls` **8/8 PASS (0 defects)**, `check_cockpit_parts.py` PASS (`_PART_ID` stripped), `measure_windscreen_geometry.py --check po2` PASS (`headroom 483.4 mm`, `refl Δy = -0.0 mm`, `W 0°/-2° = 1.000`).
- **Rear gunner station GLB:** `po2_stations.glb` (**220.5 KB**, **4,456 tris**, 11 nodes) built via `tools/blender/build_po2_stations.py` (open rear birch-plywood observer cockpit, Tur-8 steel scarf ring, flexible 7.62 mm ShKAS machine gun, 500-rd belt box, ring-and-bead sight, slipstream Perspex windscreen); `check_crew_stations.py --require-all` **PASS** (0 pending warnings) and headless `--crew-station-test --aircraft po2` **PASS** (`stations=2 gun=1 shots=7 roe=True reload=True rigs=True returnPilot=True`).
- **Provenance:** Exterior geometry base adapted from CC0 1.0 Public Domain *Polikarpov Po-2* (`polikarpov_po-2.glb`) by `mgg8` ("airmuseums", Sketchfab `e0e5b6f650ef498e8dde1b8a5d3b8f0b`, SHA-256 `1ac159f5c16eabdb`; all bundled materials/textures/UVs, 24 floating 3D decals, and raw forward-stowed rear MG stripped; levelled `-13.11°`, aligned to datum). Original 4K PBR textures, `imposter.png`, hero cockpit, rear gunner station, and builder scripts are Protected ADR-0015 (`LICENSE-ASSETS.md`).
