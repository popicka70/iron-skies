# 0199 — Aircraft: Macchi C.202 Folgore

**Status:** planned
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, combat, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Macchi C.202 Folgore** (`mc202`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), introducing the **first Italian (`AircraftNationality.Italy`, [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)) fighter** in Iron Skies for Mediterranean, North Africa (El Alamein), Malta, and Italian Campaign operations:

- Alfa Romeo RA.1000 RC.41-I *Monsone* (license-built Daimler-Benz DB 601Aa inverted 60° V-12, `1,175 PS`, liquid-cooled pressurized water-glycol system under [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) in a sleek, aerodynamically refined Macchi airframe capable of `600 km/h` and high-speed structural dives (`Vne 750 km/h` IAS).
- Authentic **asymmetric wingspan** — port wing `20 cm` longer than starboard (`5.39 m` port vs `5.19 m` starboard, `10.58 m` total span) to counter propeller torque aerodynamically — armed with `2× 12.7 mm Breda-SAFAT` synchronized nose MGs (`400 rpg`) + Serie VII+ `2× 7.7 mm Breda-SAFAT` wing MGs (`500 rpg`), zero-defect hero 3D cockpit (`mc202_cockpit.glb`) with **San Giorgio Tipo B** reflector sight, and Regia Aeronautica *Nocciola Chiaro* + olive-green ***anelli di fumo*** ("smoke rings") modular liveries (`ra-1940`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)).

## Historical Technical Data

| Parameter | Macchi C.202 Folgore (`mc202`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Air-superiority interceptor & fighter (Regia Aeronautica / ANR / ICBAF, 1941–1944) | Malta, Western Desert / El Alamein, Tunisia, Sicily, Italy |
| **Crew** | `1` (Single-seat pilot-only) | `RequiresLeavingPilotSeat = false` |
| **Dimensions** | Span `10.58 m` (**port `5.39 m` / stbd `5.19 m`, +20 cm port asymmetry**), Length `8.85 m`, Height `3.49 m` | Authentic Castoldi torque-countering wing asymmetry |
| **Wing Area / AR** | `16.82 m²` / Aspect Ratio `6.65` | High wing loading (`~174.2 kg/m²` normal loaded) with crisp high-speed control |
| **Masses** | Empty `2,350 kg`, Normal Loaded `2,930 kg`, MTOW `3,010 kg` | Compact all-metal two-spar airframe |
| **Powerplant** | `1×` Alfa Romeo RA.1000 RC.41-I *Monsone* (DB 601Aa inverted V-12, `33.9 L`) | `1,175 PS` (`1,159 hp`) takeoff SL / `1,075 PS` @ `4,000 m`; `coolingType: "liquid"`, `coolantCapPressureKpa: 95.0` |
| **Propeller** | `3.05 m` 3-blade Piaggio P.1001 constant-speed (CW) | `propGovernorType: "electric"` |
| **Fuel & Tanks** | `430 L` (`~310 kg` avgas) in self-sealing fuselage + center-wing tanks | `selfSealing: true` ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| **Max Speed** | `600 km/h` (`324 kt`) @ `5,600 m`; Cruise `480 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~18.0 m/s` SL (`6,000 m` in `5 min 55 s`); Ceiling `11,500 m` | `±5%` climb validation tolerance |
| **Stall & Dive Limits** | Clean stall `~135 km/h` (`37.5 m/s`), Flaps `~118 km/h`; `Vne 750 km/h` IAS (`208.3 m/s`) | `+8.0 / -3.5 g` renowned Macchi dive strength; `±5%` stall |
| **Fixed Armament** | **`2× 12.7 mm Breda-SAFAT`** synchronized nose MGs (`400 rpg`, `it-127-breda-safat`) + **`2× 7.7 mm Breda-SAFAT`** wing MGs (`500 rpg`, `it-77-breda-safat`, Serie VII+ standard / removable option) | Spec 0194 Italian ammunition belts (`765 m/s` 12.7 mm HEI/API; `730 m/s` 7.7 mm) |
| **Ordnance** | Clean fighter default; optional Serie IX+ underwing `2× 50 kg` (`it-50t`) or `2× 100 kg` (`it-100m`) bombs | Spec 0194 Italian stores in `game/assets/stores/stores.json` |
| **Optics** | **San Giorgio Tipo B** reflector gunsight (`ReflectorDive`) | Hero 3D collimated reticle (`mc202_cockpit.glb`) |
| **Structural Archetype** | `MultiSparMetal` (robust Macchi twin-spar stressed-skin aluminum wing) | High dive/G resistance + authentic ventral glycol radiator vulnerability ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |

## Provenance & Licensing

- **Approved Donor:** *"Macchi C.202 Folgore — MM 9476"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `3c078c6a7488484b99ed8406a35764db` (`https://sketchfab.com/3d-models/macchi-c202-folgore-mm-9476-3c078c6a7488484b99ed8406a35764db`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/macchi-c-202-folgore` (`macchi-c-202-folgore.glb`, raw size `1,128,920` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `2ed1330ae1f60737`, `166,700` raw triangles, measured BBox `10.573 × 3.049 × 8.652 m` (`span × height × length`).
- **Excluded Uploads (Never Ingested — Replaced Cleanly by CC0 Donor):** Sketchfab `940a914ac88b4bc38e77110735fbb285` (`42manako`, SketchUp 3D Warehouse re-upload) and its duplicate re-upload `68ef37f04c1b474391c4b58713afc70e` (`A350-900HQS`).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md).
  - Unconditionally strip 100% of bundled materials, embedded textures, UVs, floating 3D decals (`MM 9476`, fuselage/wing markings), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, and hero 3D cockpit under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/mc202/LICENSE`.
  - Historical air-force markings per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md) with zero prohibited political emblems.

## Subsystem Implementation Plan

1. [ ] **Historical Research & Validation Baseline:**
   - Author `docs/research/macchi-c202-folgore.md` *(new)* and `game/assets/aircraft/mc202/validation.md` *(new)* documenting RA.1000 RC.41-I altitude power/cooling curves, Castoldi `+20 cm` port-wing asymmetry aerodynamics, Serie VII+ 4-gun vs early 2-gun mass delta, and Breda-SAFAT ballistics.
2. [ ] **Blender Exterior, Asymmetric Wing, Gear & LODs (`tools/blender/build_mc202.py` *(new)*):**
   - Level donor to flight datum, normalize length to `8.85 m` and preserve authentic `+0.20 m` port wingspan extension (`-5.39 m` port / `+5.19 m` starboard, `10.58 m` total), model ventral glycol radiator bath, chin oil cooler, tropical sand filter intake option, 12 inline exhaust stubs, articulated `Propeller`, `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`, side-hinged `Canopy`, inward-retracting main gear + wells (`art/aircraft/mc202/gear.toml` via `tools/blender/build_gear.py`), and 32 structural break pieces (`<= 60,000` tris LOD0).
   - Export `mc202_lod0.glb`, generate `mc202_lod1.glb` / `mc202_lod2.glb` (`tools/blender/build_lods.py`), side impostor (`tools/make_imposter.py`), `mc202_pilot.glb` (`tools/blender/build_fleet_pilots.py`), and `art/aircraft/mc202/side_profile.toml`.
3. [ ] **Original 4K PBR Skin & Regia Aeronautica Modular Liveries (`tools/blender/build_mc202_skin.py` *(new)*, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Bake 100% original 4K albedo/normal/ORM/AO plus unmarked modular base camos in `game/assets/aircraft/mc202/livery.json` consuming Spec 0194's **`ra-1940`** / **`anr-1944`** / **`icbaf-1944`** markings and curated presets (`ra-90-4`, `anr-1-12`, `icbaf-51-4`):
     - *Nocciola Chiaro 4* with airbrushed *Verde Oliva Scuro 2* ***anelli di fumo*** ("smoke rings") over *Grigio Azzurro Chiaro 1* (4° Stormo, Libya/Sicily 1942–43)
     - *Tavola 10* North Africa sand & green blotch mottle (1° / 51° Stormo, El Alamein / Malta)
     - Continental *Verde Oliva Scuro 2* over *Grigio Azzurro Chiaro 1* (1943–44 ANR / ICBAF).
4. [ ] **Hero 3D Pilot Cockpit (`tools/blender/build_mc202_cockpit.py` *(new)*):**
   - Build zero-defect hero cockpit (`mc202_cockpit.glb`, `art/aircraft/mc202/cockpit_geometry.toml`) featuring Italian *Grigio Azzurro* interior, OMI/Salmoiraghi metric instrument panel (km/h, m, ata boost, glycol/oil temperatures), **San Giorgio Tipo B** reflector gunsight, Italian reversed-sense throttle quadrant note (documented in `validation.md` while keeping standard sim throttle binding), and armored windscreen/headrest; register hero eye in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum` (`FighterCockpit.cs`).
5. [ ] **Single-Seat Crew Verification:**
   - Verify `CrewManifest` classifies `mc202` strictly as single-seat pilot-only (`RequiresLeavingPilotSeat = false`).
6. [ ] **6-DOF Flight Model, Asymmetric Torque Compensation, Liquid Cooling & Loadouts:**
   - Author `tools/gen_mc202_aero.py` *(new)*, `game/assets/aircraft/mc202/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`.
   - Model RA.1000 pressurized glycol cooling (`coolingType: "liquid"`, ventral radiator & chin oil cooler hitboxes in `damage.json` per [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)), calibrated `wingWashInDiffDeg` reflecting the `+20 cm` port-wing anti-torque bias, `2× 12.7 mm` + `2× 7.7 mm Breda-SAFAT` weapons, and optional light-bomb loadouts (`2x50kg`, `2x100kg`).
7. [ ] **C# Runtime, Audio, Mediterranean/North Africa Planesets & Unit Tests:**
   - Wire `mc202` into `AircraftFactionResolver` (`AircraftNationality.Italy`, Axis default with `ResolveAaaFactionForMission` post-Armistice ICBAF support from Spec 0194), `Gallery.Roster.cs`, `Gallery.Localization.cs`, `SinglePlayerAircraftSummaryModel.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs`, `FleetCockpitLifeModel.cs`, `SpitfireAudioMath.cs` / `EngineAudio.cs` (Spec 0187 inverted `v12` DB 601 / RA.1000 supercharger whine + 12 exhaust stubs), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `Main.WorldBuild.cs` (paired against `spitfire-mk9` / `hurricane-mk2b` / `p47d-25`), `game/export_presets.cfg`, 29-locale strings, and North Africa / Mediterranean online operations (`game/assets/online_operations/el-alamein-1942.json`).
   - Add `tests/IronSkies.FlightModel.Tests/Mc202DataTests.cs` *(new)* verifying speed/climb/stall, RA.1000 liquid-coolant thermal leak survival, `Vne 750 km/h` dive margin, and `0 B/step`.
8. [ ] **Reimport, Golden, Visual QA & Full Gate:**
   - Run BC7 reimport (`godot --headless --path game --import` + `aircraft_texture_import.py`), pin takeoff golden in `tests/data/takeoff_goldens.json`, capture & inspect 9-view Gallery exterior (explicitly verifying `+20 cm` port-wing asymmetry and smoke-ring mottle readability) + day/night hero cockpit snapshots, and pass full `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/macchi-c202-folgore.md`, `game/assets/aircraft/mc202/validation.md`, `game/assets/aircraft/mc202/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_mc202{,_skin,_cockpit}.py`, `art/aircraft/mc202/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py`, `tools/measure_windscreen_geometry.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/mc202/{aircraft,damage,bombing,loadouts,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/mc202_{lod0,lod1,lod2,cockpit,pilot}.glb`, `tools/gen_mc202_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/el-alamein-1942.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/Mc202DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `AirTrafficPlan.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors (explicitly tolerating the authentic `20 cm` port-wing asymmetry without flagging a false symmetry error), `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 `.import` verified, `damage.json` `>= 98%` hitbox coverage.
- **Cockpit Fit:** `check_cockpit_geometry.py` `0` authored-part defects, `check_cockpit_parts.py` OK, `measure_windscreen_geometry.py --check` OK, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, Liquid Cooling & Fleet Gates:** `Mc202DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `test_livery_assets.py` PASS with `ra-1940` / `anr-1944` / `icbaf-1944`; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/mc202/model/mc202_lod0.glb --id mc202 --span 10.58 --length 8.85
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft mc202
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft mc202
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_flap_kinematics.py && python3 tools/check_damage_data.py
python3 tools/check_locales.py && python3 tools/check_licenses.py && python3 tools/check_takeoffs.py --only mc202
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Authentic `+20 cm` Port-Wing Asymmetry in Validators:** `validate_aircraft.py` and `build_gear.py` must preserve the deliberate `-5.39 m` port vs `+5.19 m` starboard wingtip asymmetry while keeping main landing gear tracks symmetric (`±1.55 m`) about the fuselage centerline.
- **Smoke-Ring (*Anelli di Fumo*) Procedural Quality:** Author smooth airbrushed hollow ring strokes in `build_mc202_skin.py` rather than hard-edged opaque blobs so the signature Macchi desert finish reads photoreal at both hangar close-up and combat range.
- **Serie VII+ Wing Guns vs Lightweight Early Serie:** Ship the full Serie VII–XII `2× 12.7 mm + 2× 7.7 mm` gun fit as canonical `mc202` (matching the majority of 1942–43 North Africa/Malta Folgores) and document the early 2-gun Serie I–VI weight delta (`~60 kg`) in `validation.md`.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
