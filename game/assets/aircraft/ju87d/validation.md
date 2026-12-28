# Junkers Ju 87 D-5 Stuka — Validation Record

## Historical Identity & Sources
- **Variant:** Junkers Ju 87 D-5 Stuka (1943–44 Eastern Front dive bomber, `2./SG 2 "Immelmann"`, `T6+CK`, W.Nr. `130946`).
- **Powerplant:** Junkers Jumo 211J-1 (35.0 L inverted V-12, 2-speed single-stage supercharger):
  - Sea level continuous combat rating: 1,210 hp (1,227 PS; 1,420 PS 1-min takeoff)
  - Low blower rated altitude (1,500 m): 1,230 hp
  - High blower rated altitude (4,100–4,900 m): 1,190 hp → 1,174 hp (1,190 PS @ 4,900 m)
- **Propeller:** 3-blade Junkers VS-11 broad wooden constant-speed (3.40 m diameter, gear ratio `0.645`, CW rotation from cockpit).
- **Fixed Undercarriage:** Non-retractable spatted trouser main gear (`retractable: false`, `gearTravelSeconds: 0.0`, `cdGear: 0.0`) with leading-edge Jericho Trumpet dive sirens (`hasDiveSiren: true`) and fixed steerable tailwheel.
- **Dive Brakes & Release:** Underwing slatted dive brakes (`cd0Increment: 0.088`, `transitSeconds: 1.5 s`), automatic pull-out (`hasAutoPullout: true`, `pulloutG: 4.5 g`, default release 450 m AGL), Revi C/12D reflector dive sight (`ReflectorDive`), and ventral dive-sight floor window (`Bodenfenster`).
- **Armament:**
  - Forward: 2× 20 mm MG 151/20 wing-root cannons (500 rpg, 700 rpm, 795 m/s, `lw-mg151-mgeschoss`).
  - Rear defensive: Twin 7.92 mm MG 81Z flexible mount (`rear`, 1,000 rpg / 2,000 total, `lw-mg81-def`, aft upper hemisphere with vertical-fin occlusion cutout).
  - External loadouts (`loadouts.json`): `sc-500`, `sc-1000`, `sc-250+4x-sc50`, `sc-500+4x-sc50`.
- **Mass & Geometry:** 15.00 m long-span D-5 inverted gull wing, 11.50 m length, 33.60 m² wing area, 4,350 kg empty / 800 kg fuel / 700 kg combat fixed payload = 5,850 kg combat mass (6,600 kg max takeoff).

## Performance Comparison (Model vs Published)

| Metric | Published Reference | Measured (Model) | Status |
|---|---|---|---|
| Max speed @ SL | ~355 km/h | **348.2 km/h** (`-1.9%`) | Passes `±3%` (`Ju87dDataTests`) |
| Max speed @ 4,100 m | ~402 km/h | **390.1 km/h** (`-2.96%`; 396.3 km/h @ 4,900 m) | Passes `±3%` (`Ju87dDataTests`) |
| Sea-level climb (combat) | ~6.0–6.5 m/s @ 6,600 kg MTOW (~7.3 m/s clean 5,850 kg) | **7.32 m/s** @ 181.8 km/h (clean 5,850 kg) | Passes `Ju87dDataTests` |
| Clean stall (5,850 kg) | ~130 km/h | **133.8 km/h** (`+2.9%`) | Passes `±5%` (`Ju87dDataTests`) |
| Dive speed limit (Vne) | 600 km/h (166.7 m/s) | **166.7 m/s** (dive brakes hold terminal dive well below Vne) | Verified |
| Hands-off cruise (2,000 m, 60 s) | `|p| ≤ 0.055 deg/s`, `|φ| ≤ 3°`, `|β| ≤ 0.3°` | Passes `CruiseStabilityTests` & `FleetEnvelopeTests` | Passes |

## Rigging & Stability Calibration
Solved via 3×3 Newton trim equilibrium at 2,000 m, 80% `Vmax`:
- `finOffsetDeg`: `2.1838`
- `wingWashInDiffDeg`: `0.0937`
- `fixedElevatorTabBias`: `0.03354`
- `slipstreamTorqueRecovery`: `0.62`

## Determinism & Goldens
- **`MultiEngineTests` 10 s airborne trajectory hash:** `0x9901B723F2516714UL`
- **Takeoff golden (`tests/data/takeoff_goldens.json`):** lift-off `556 m` (`45.1 m/s`), cleared `872.0 m` (`29 s`, `51.3 m/s`), `tick = 7049`, `hash = 514DE8243E3BFE1E`, `max-bank = 0.28°`, `max-heading-error = 1.67°`.

## 3D Model, Cockpit & Licensing
- **Exterior GLB:** `ju87d_lod0.glb` (**54,229 tris**, span `14.993 m`, length `11.502 m`, height `4.084 m`, `validate_aircraft.py` PASS: 0 missing contract nodes, 0 warnings, 0 failures; `check_airframe_skin.py` PASS: 0 patches > 80 cm²; `check_fin_tip.py` PASS: `0.2 / 0.1 / 0.2 mm`; `build_hit_volumes.py` PASS: worst `99%`); LOD1/LOD2 generated via `build_lods.py` + `951×951` `imposter.png`. Spec 0138 rear-canopy/turtledeck pass (`reshape_rear_canopy_and_turtledeck` in `tools/blender/build_ju87d.py`) shortened the aft Bordfunker greenhouse by `0.65 m` (`Y = -3.015 -> -2.365`), sloped the dorsal roofline smoothly down to the lowered rear turtledeck via one shared `C¹` flank/deck diffeomorphism, recessed the dorsal radio mast (`Y = -1.46`), and compacted the rear MG 81Z mount collar inside `RearGunStatic` bounds — improving independent Ju 87 D-5 3-view side overlap from **`0.830` to `0.851`** (`-40%` model-only excess blue, `1.17 -> 0.70 m²`; top overlap `0.942`).
- **Paint scheme:** Original ADR-0015 procedural 4K PBR 1943–44 Eastern Front `2./SG 2 "Immelmann"` (`T6+CK`, W.Nr. `130946`): RLM 70/71 geometric splinter upper over RLM 65 undersides, RLM 04 yellow lower wingtips, chin band, spinner tip, and rear fuselage theatre band, generic Balkenkreuz only (zero banned tail emblems); Spec 0114 BC7 compressed (`aircraft_texture_import.py --check` 0 wrong, `check_normal_maps.py` PASS airframe + 5/5 cockpit materials).
- **Hero cockpit:** `ju87d_cockpit.glb` (**41,741 tris**, 364 parts) built via `tools/blender/build_ju87d_cockpit.py` (`Fit.Ju87` fixed-gear Luftwaffe RLM 66 Jumo 211J panel, Revi C/12D reflector sight, ventral `Bodenfenster` dive-sight floor window, framed greenhouse with 50 mm flat `ArmourPane` @ `42.2°` rake, eye datum Godot `(0.0, 0.935, 0.450)` untouched; aft rollover pylon, shadow plate, and rear `HoodPane` seeds matched to the Spec 0138 roofline). `check_cockpit_geometry.py --strict-controls` **8/8 PASS (0 defects, `glazing_fit` 2.40 mm, `frames_hug_glass` 11.09 mm, `bar_ends` 0/31)**, `check_cockpit_parts.py` PASS (`_PART_ID` stripped), `measure_windscreen_geometry.py --check ju87d` PASS (`190.0 mm` headroom, `W 0°/-2° = 1.000`).
- **Crew station GLB:** `ju87d_stations.glb` (**218.9 KB**, **4,152 tris**, 12 nodes) built via `tools/blender/build_ju87d_stations.py` (rear B-Stand GSL-K 81Z curved rail refitted at `[-2.42, 0, -0.68]`, crew `[-1.82, 0, -0.50]`, sloped aft greenhouse bow, `EyeTrack_rear` `0.31 m` eye-to-sight relief, twin MG 81Z, rectangular 1,000-rd belt boxes, Kreiskorn ring-and-bead sight, FuG 16ZY radio rack); `check_crew_stations.py --require-all` **PASS** (0 warnings), `check_gun_arcs.py --aircraft ju87d` **PASS** (0 airframe hits, 396 free aims), `check_station_arcs.py --aircraft ju87d` **PASS** (7/57 = 12% blocked, `<= 17%`).
- **Provenance:** Exterior geometry base adapted from CC0 1.0 Public Domain *Junkers Ju 87 G-2 Stuka* (`junkers-ju-87-stuka.glb`) by `mgg8` ("airmuseums", Sketchfab `909abc3e4407401c87b32a6d63f259b1`, archive SHA-256 `113cec5e7832b890`; all floating 3D decals/tail emblems, bundled materials/textures/UVs, and baked static bomb stripped; leveled `-9.00°`, aligned to datum, fitted with Jericho sirens and 2× MG 151/20 wing cannons). Original 4K PBR textures, hero cockpit, and builder scripts are Protected ADR-0015 (`LICENSE-ASSETS.md`).
