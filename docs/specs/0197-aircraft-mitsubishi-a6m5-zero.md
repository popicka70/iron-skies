# 0197 — Aircraft: Mitsubishi A6M5 Model 52 Zero

**Status:** done
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, combat, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Mitsubishi A6M5 Model 52 Zero ("Zeke")** (`a6m5`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), delivering the definitive late-war 1943–1945 Imperial Japanese Navy fighter counterpart to Iron Skies' existing early-war `a6m2` ([Spec 0183](0183-he177-greif-and-a6m2-zero.md)) for late-Solomons (Rabaul / Bougainville) and Central Pacific operations ([ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md)):

- Nakajima NK1F Sakae 21 14-cylinder twin-row radial (`1,130 hp` takeoff, two-speed supercharger) with signature **individual rearward-facing thrust-augmenting exhaust stacks** (distinct visual and Spec 0187 acoustic signature vs `a6m2`'s collector ring).
- Shortened, non-folding rounded `11.00 m` wing (`21.30 m²`) with thicker outer-wing skinning raising dive limit `Vne` (`665 km/h` IAS vs `629 km/h` on `a6m2`) and markedly improving high-speed roll rate (`aileronStiffeningQPa`), armed with `2× 7.7 mm Type 97` cowling MGs + `2×` long-barrel belt-fed **`20 mm Type 99 Model 2`** wing cannons (`125 rpg`), hero 3D Type 98 cockpit (`a6m5_cockpit.glb`), and late-war IJN dark-green-over-grey modular liveries.

## Historical Technical Data

| Parameter | Mitsubishi A6M5 Model 52 (`a6m5`) Target | Notes / Source Basis (Delta vs `a6m2`) |
| --- | --- | --- |
| **Role & Era** | Carrier & island-defense air-superiority fighter (IJN, late 1943–1945) | Rabaul, Bougainville, Marianas, Leyte, Iwo Jima, Okinawa |
| **Crew** | `1` (Single-seat pilot-only) | `RequiresLeavingPilotSeat = false` (no non-pilot stations) |
| **Dimensions** | Span `11.00 m`, Length `9.12 m`, Height `3.51 m` | Clipped rounded wingtips (`-1.00 m` span vs `a6m2`) |
| **Wing Area / AR** | `21.30 m²` / Aspect Ratio `5.68` | Wing loading `~128.3 kg/m²` normal loaded (vs `107 kg/m²` on `a6m2`) |
| **Masses** | Empty `1,876 kg`, Normal Loaded `2,733 kg`, MTOW `2,955 kg` | Heavier Sakae 21 + thicker wing skin + `125 rpg` cannon belts |
| **Powerplant** | `1×` Nakajima NK1F Sakae 21 (14-cyl twin-row radial, `27.86 L`) | `1,130 hp` takeoff SL / `1,100 hp` @ `2,850 m` / `980 hp` @ `6,000 m`; 2-speed supercharger; `coolingType: "air"` |
| **Propeller** | `3.05 m` 3-blade Sumitomo-Hamilton constant-speed (CW) | `propGovernorType: "counterweight_hydraulic"` |
| **Fuel & Tanks** | `570 L` (`~410 kg` avgas) internal + optional `330 L` centerline drop tank | Wing-tank CO2 fire extinguisher system on Model 52 (`extinguisherType: "co2"`, `extinguisherCharges: 1`, [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| **Max Speed** | `565 km/h` (`305 kt`) @ `6,000 m`; Cruise `370 km/h` | Thrust exhaust stacks add `~18–25 km/h`; `±3%` tolerance |
| **Climb & Ceiling** | `~15.7 m/s` SL (`6,000 m` in `7 min 01 s`); Ceiling `11,740 m` | `±5%` climb validation tolerance |
| **Stall & Dive Limits** | Clean stall `~133 km/h` (measured `134.5 km/h` at `2,733 kg`), Flaps `~116 km/h` (measured `118.0 km/h`); `Vne 665 km/h` IAS (`184.7 m/s`) | `+7.5 / -3.5 g`; improved high-speed roll vs `a6m2` (`aileronStiffeningQPa 11,500 Pa` vs `8,200 Pa`) |
| **Fixed Armament** | `2× 7.7 mm Type 97` synchronized cowl MGs (`500 rpg`, `ijn-77-type97`) + **`2× 20 mm Type 99 Model 2`** wing cannons (`125 rpg`, `ijn-20-type99-mk2` from Spec 0194) | High-velocity (`750 m/s`) long-barrel belt-fed Model 2 cannons replacing Model 1 `60`-rd drums |
| **Ordnance** | `1× 330 L` centerline drop tank (`tank-330l-ijn`), `1× 250 kg` (`ijn-type98-250`), or `2× 60 kg` (`ijn-type97-60`) | Existing IJN stores in `game/assets/stores/stores.json` |
| **Optics** | Type 98 reflector gunsight (`ReflectorDive`) | Hero 3D collimated reticle (`a6m5_cockpit.glb`) |
| **Structural Archetype** | `SingleSparMetal` (reinforced thicker-skin A6M5 wing panels) | Higher flutter/dive threshold than `a6m2` under [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) |

## Provenance & Licensing

- **Approved Donor:** *"Mitsubishi A6M5 Zero — 61-120"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `d4c7c301d2754e9da0a37e9992886a2a` (`https://sketchfab.com/3d-models/d4c7c301d2754e9da0a37e9992886a2a`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/mitsubishi-zero-and-nakajima-kate` (`mitsubishi-zero-and-nakajima-kate.glb`, raw size `9,884,580` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `138db6fe53fb5157`, `211,584` triangles (`213,048` Sketchfab API faces), measured BBox `10.994 × 3.571 × 8.938 m` (`span × height × length`).
- **Excluded Uploads (Never Ingested):** War Thunder rips by `KojfDiscord` (`7dfe7511ab9c4342b5d157d426b7c11f`, `86d3dfce89564abd8b23b4fc4bf865c4`, `d83f1360263a4a089b0aff704f1e65ea`, `c5ec9b405bdf4252b4512014566a7cf0`, `da54fa62640046c1b2adcc798ea8e263`) and low-poly `d8465f8f59904567830629dbd87d4bb0`.
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md).
  - Unconditionally strip 100% of bundled materials, embedded textures, UVs, floating 3D decals (`61-120`, hinomaru polygons), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, and hero 3D cockpit under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/a6m5/LICENSE`.
  - Historical IJN air-force insignia only (zero prohibited political emblems).

## Subsystem Implementation Plan

1. [x] **Historical Research & Validation Baseline:**
   - Authored `docs/research/mitsubishi-a6m5-zero.md`, `docs/research/landing-gear/a6m5.md`, and `game/assets/aircraft/a6m5/validation.md` documenting Sakae 21 2-speed supercharger curves, individual exhaust-stack thrust increment, clipped-wing roll & Vne deltas versus `a6m2`, and `Type 99 Model 2` long-barrel ballistics.
2. [x] **Blender Exterior, Exhaust Stacks, Gear & LODs (`tools/blender/build_a6m5.py`):**
   - Leveled CC0 `mgg8` donor (`Rz(180°)` + `Rx(-11.20°)`), normalized to `11.000 × 9.120 m`, stripped 100% of donor materials/UVs/floating 3D Hinomaru/`61-120` decals/crew, modeled 8 individual rearward thrust exhaust stacks, protruding long `20 mm Type 99 Model 2` wing barrels, articulated zero-pivot control surfaces, Stage 2 inward-retracting main gear + retractable tailwheel (`art/aircraft/a6m5/gear.toml` -> `gear.json`, `audit_gear.py` `PASS` with `0` clashes/pokes/holes), and 32 structural break pieces (`57,459` tris LOD0, `validate_aircraft.py` `OK`).
   - Exported `a6m5_lod0.glb`, `a6m5_lod1.glb` / `a6m5_lod2.glb`, `imposter.png`, `a6m5_pilot*.glb` (`4,078`/`1,549` tris), and `art/aircraft/a6m5/side_profile.toml` (`0 of 53` points off).
3. [x] **Original 4K PBR Skin & Modular 3-Layer Liveries (`tools/blender/build_a6m5_skin.py`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Baked 100% original unmarked 4K PBR IJN *D1* Mitsubishi dark-green-over-*J3*-grey skin (`a6m5_paint_albedo.png`, `a6m5_camo_normal.png`, `a6m5_camo_orm.png`, `a6m5_camo_ao.png`) with yellow IFF leading edges and heat-blued exhaust staining + modular `game/assets/aircraft/a6m5/livery.json` (`defaultMarkings: "ijn-1943"`, `defaultImmatriculation: "ijn-v-103"`).
4. [x] **Hero 3D Pilot Cockpit (`tools/blender/build_a6m5_cockpit.py`):**
   - Built zero-defect late-war Model 52 hero cockpit (`a6m5_cockpit.glb`, `art/aircraft/a6m5/cockpit_geometry.toml`, `8/8 PASS`, `0` defects, `56` cards `0` problems, `glazing_fit 4.95 mm`, `see-through 0.0 / 0.0 deg²`, `bar_ends 0/19`, `layout 0/76 off`, hollow Type 98 D/F loop, 45 mm sloped `ArmourPane`, `measure_windscreen_geometry.py --check` `PASS`), wired to `SpitfireCockpitMotionModel` & `FighterCockpit.cs` (`Fit.IjnFighter`).
5. [x] **Single-Seat Crew Verification:**
   - Verified `CrewManifest` classifies `a6m5` strictly as single-seat pilot-only (`RequiresLeavingPilotSeat = false`, zero non-pilot stations).
6. [x] **6-DOF Flight Model, Damage & Loadouts:**
   - Authored `tools/gen_a6m5_aero.py`, `game/assets/aircraft/a6m5/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}` (`100%` worst hitbox coverage, 2-stage `superchargerGears` `2,850 m` / `6,000 m`, `vneIasMs = 184.7`, `aileronStiffeningQPa = 11500.0`, `extinguisherType: "co2"`, `2× 20 mm Type 99 Model 2` `125 rpg` `750 m/s`, loadouts `1x330l-tank` / `1x250kg` / `2x60kg`).
7. [x] **C# Runtime, Audio, Solomons/Pacific Planesets & Unit Tests:**
   - Wired `a6m5` across all C# flight-model & game registries (`AircraftFactionResolver`, `ArmoredWindscreenOptics`, `Gallery.Roster`, `AircraftVisual*`, `FighterCockpit`, `SpitfireCockpitMotionModel`, `FleetExteriorKinematicsModel.Wave3`, `FleetExhaustAndPropModel.Wave3`, `FleetCanopyGlassModel`, `FleetCockpitLifeModel`, `SpitfireAudioMath`, `AircraftMaterialFinishModel`, `AircraftVisibilityModel`, `AirTrafficPlan`, `Main.WorldBuild`), `game/export_presets.cfg`, 29-locale parity (`1,483` keys each), and late-Solomons Blitz operations (`blitz-munda-lagoon-1943.json`, `blitz-vila-kolombangara-1943.json`).
   - Added `tests/IronSkies.FlightModel.Tests/A6m5DataTests.cs` (`6/6 PASS`, `0 B/step` via `AllocationProbe`).
8. [x] **Reimport, Golden, Visual QA & Full Gate:**
   - Completed BC7 Godot reimport (`aircraft_texture_import.py --check` `0` wrong), pinned takeoff golden (`701 m`, `24 s`, `54.1 m/s`, tick `5867`, hash `9F2E7254C7135E87`), captured and visually inspected all 9 Gallery exterior snapshots (`docs/media/aircraft/snapshots/a6m5/*.jpg`), gear-up belly, day/night hero cockpit panels, and 21-pose `--cockpit-audit` (`0.000%` interior, `0.000%–0.004%` unlined, `0.000%–0.025%` side/aft sill & rear-deck hull), and passed full 15-check `./tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/mitsubishi-a6m5-zero.md`, `game/assets/aircraft/a6m5/validation.md`, `game/assets/aircraft/a6m5/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_a6m5{,_skin,_cockpit}.py`, `art/aircraft/a6m5/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py`, `tools/measure_windscreen_geometry.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/a6m5/{aircraft,damage,bombing,loadouts,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/a6m5_{lod0,lod1,lod2,cockpit,pilot}.glb`, `tools/gen_a6m5_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/blitz-{munda-lagoon-1943,vila-kolombangara-1943}.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/A6m5DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `AirTrafficPlan.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors, `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 `.import` verified, `damage.json` `>= 98%` hitbox coverage.
- **Cockpit & Canopy Fit:** `check_cockpit_geometry.py` `0` authored-part defects, `check_cockpit_parts.py` OK, `measure_windscreen_geometry.py --check` OK, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, Ballistics & Fleet Gates:** `A6m5DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `Type 99 Model 2` `750 m/s` ballistics & `125 rpg` ammo verified; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/a6m5/model/a6m5_lod0.glb --id a6m5 --span 11.00 --length 9.12
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft a6m5
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft a6m5
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_flap_kinematics.py && python3 tools/check_damage_data.py
python3 tools/check_locales.py && python3 tools/check_licenses.py && python3 tools/check_takeoffs.py --only a6m5
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Distinct Handling vs `a6m2` (Zero Copy-Paste):** Do not clone `a6m2`'s `aero.csv` or `aircraft.json` unchanged; generate a dedicated `a6m5` polar reflecting the `21.30 m²` clipped wing, higher wing loading, reduced high-speed aileron stiffening, higher `Vne`, and Sakae 21 two-stage altitude curve so pilots immediately feel the historical 1941 vs 1944 Zero evolution.
- **Exhaust Stack Emitters & Visual Silhouette:** The `mgg8` donor's `10.994 × 8.938 m` proportions match the shortened Model 52 wing closely; preserve the visible protruding `Type 99 Model 2` wing barrels and perimeter exhaust stubs in LOD0 and `FleetExhaustAndPropModel*.cs` so `a6m5` is immediately distinguishable from `a6m2` in combat.
- **Single-Seat Modular Livery Parity:** Keep `a6m5` default markings on `ijn-1943` (white-bordered *Hinomaru* over dark green) while allowing `ijn-1941` and `none` per [Spec 0179](0179-fleet-wide-modular-camouflages-markings-and-immatriculation.md) / [Spec 0180](0180-livery-historical-combination-filtering.md) zero-orphan and zero-dead-end rules.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
- 2027-01-02 — Implemented full Tier A `a6m5` exterior (`57,459` tris LOD0, Stage 2 `gear.toml`, 4K BC7 IJN D1 skin + modular `livery.json`), zero-defect hero cockpit (`8/8 PASS`, `0.0/0.0 deg²` see-through, `45 mm` `ArmourPane`, hollow Type 98 D/F loop), 6-DOF Sakae 21 flight model & Type 99 Model 2 cannons, Solomons Blitz planesets, 29-locale parity, takeoff golden (`701 m`, tick `5867`), visual QA, and full 15-check gate.
