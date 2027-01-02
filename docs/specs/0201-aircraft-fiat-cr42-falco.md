# 0201 — Aircraft: Fiat CR.42 Falco

**Status:** planned
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, combat, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Fiat CR.42 Falco** (`cr42`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), delivering WW2's most widely produced and longest-serving combat biplane fighter across Battle of Britain (*Corpo Aereo Italiano*, 1940), Malta, Greece, North Africa, and Italian night-fighter/ground-attack theatres:

- Fiat A.74 RC.38 14-cylinder twin-row air-cooled radial (`840 hp` rated / `870 hp` takeoff), crisp sesquiplane wing layout (`9.70 m` upper / `6.50 m` lower, `22.40 m²`) braced by rigid alloy **Warren-truss interplane struts** (zero flying wire clutter), and fixed spatted cantilever main gear + tailwheel (`gear.toml`, [ADR-0065](../adr/0065-data-driven-landing-gear.md)).
- Zero-defect **open hero 3D cockpit** (`cr42_cockpit.glb`) with wrap-around windscreen, **San Giorgio** reflector sight, and open-cockpit slipstream acoustics ([Spec 0187](0187-realistic-engine-damage-and-cannon-audio.md)), twin synchronized `12.7 mm Breda-SAFAT` cowling heavy MGs (`400 rpg`), optional `2× 100 kg` AS ground-attack bombs, and Regia Aeronautica mottled Mediterranean & CAI Battle of Britain modular liveries (`ra-1940`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)).

## Historical Technical Data

| Parameter | Fiat CR.42 Falco (`cr42`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Biplane fighter, night fighter (`CN`) & ground-attack (`AS`) (Regia Aeronautica, 1939–1944) | France, Battle of Britain (CAI Belgium), Greece, Malta, North Africa, East Africa |
| **Crew** | `1` (Single-seat pilot-only, open cockpit) | `RequiresLeavingPilotSeat = false` |
| **Dimensions** | Span `9.70 m` (upper) / `6.50 m` (lower), Length `8.27 m`, Height `3.30 m` (level) | Metal-frame Warren-truss sesquiplane (no bracing wires) |
| **Wing Area / AR** | `22.40 m²` (combined sesquiplane) | Ultra-low wing loading (`~102.5 kg/m²` normal loaded) -> tight turning radius |
| **Masses** | Empty `1,720 kg`, Normal Loaded `2,295 kg`, MTOW `2,495 kg` | `fixedPayloadKg` covers pilot + parachute + oxygen + ammo |
| **Powerplant** | `1×` Fiat A.74 RC.38 (14-cyl twin-row air-cooled radial, `31.25 L`) | `870 hp` takeoff SL / `840 hp` @ `3,800 m`; `coolingType: "air"` |
| **Propeller** | `2.90 m` 3-blade Fiat-Hamilton constant-speed (CW) | `propGovernorType: "counterweight_hydraulic"` |
| **Fuel & Tanks** | `460 L` (`~331 kg` avgas: `350 L` main + `110 L` auxiliary fuselage tanks) | Self-sealing Semape tank lining (`selfSealing: true`) on wartime CR.42s |
| **Max Speed** | `441 km/h` (`238 kt`) @ `6,100 m` (`430 km/h` @ `5,300 m`); Cruise `340 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~11.8 m/s` SL (`6,000 m` in `9 min 00 s`); Ceiling `10,210 m` | `±5%` climb validation tolerance |
| **Stall & Dive Limits** | Clean stall `~105 km/h` (`29.2 m/s`, no flaps); `Vne 550 km/h` IAS (`152.8 m/s`) | `+8.0 / -3.5 g` rigid Warren-truss structural strength; `±5%` stall |
| **Fixed Armament** | **`2× 12.7 mm Breda-SAFAT`** synchronized upper-cowling MGs (`400 rpg`) | Spec 0194 `it-127-breda-safat` (`765 m/s`, `~650–700 rpm` sync) |
| **Ordnance** | Clean fighter default; optional CR.42AS ground-attack fit `2× 100 kg` bombs (`it-100m`) on underwing racks | Spec 0194 Italian stores in `game/assets/stores/stores.json` |
| **Undercarriage** | Fixed cantilever oleo main legs in streamlined wheel spats + fixed tailwheel | `retractable: false`, data-driven `art/aircraft/cr42/gear.toml` |
| **Optics** | **San Giorgio** reflector / tubular sight (`ReflectorDive`) behind open wrap windscreen | Open-cockpit hero 3D sight (`cr42_cockpit.glb`) |
| **Structural Archetype** | `GeodeticFabric` (light-alloy Warren-truss structure + doped linen fabric skin) | Models authentic fabric burn-off degrading lift while metal truss holds ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |

## Provenance & Licensing

- **Approved Donor:** *"Fiat CR.42 Falco"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `92016bf987b94d7e996899153012bdf8` (`https://sketchfab.com/3d-models/fiat-cr42-falco-92016bf987b94d7e996899153012bdf8`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/fiat-cr-42-falco` (`fiat-cr-42-falco.glb`, raw size `1,086,336` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `26656faacbf7a937`, `132,070` raw triangles, measured BBox `9.704 × 2.979 × 8.093 m` (`span × height × length`).
- **Excluded Upload (Never Ingested):** Sketchfab `dab3ebd51723445aa18e3b3b3565cb43` (`CarbonaraFreak`, Minecraft voxel block build).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md).
  - Unconditionally strip 100% of bundled materials, embedded textures, UVs, floating 3D decals, and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, and open hero 3D cockpit under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/cr42/LICENSE`.
  - Historical air-force markings per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md) with zero prohibited political emblems.

## Subsystem Implementation Plan

1. [ ] **Historical Research & Validation Baseline:**
   - Author `docs/research/fiat-cr42-falco.md` *(new)* and `game/assets/aircraft/cr42/validation.md` *(new)* documenting Fiat A.74 RC.38 power/altitude tables, sesquiplane biplane induced-drag polar (`e_eff`), low-speed turning radius vs early monoplanes, and CR.42AS bomb-rack drag penalties.
2. [ ] **Blender Exterior, Sesquiplane Struts, Spatted Gear & LODs (`tools/blender/build_cr42.py` *(new)*):**
   - Level donor to flight datum, normalize to `9.70 × 8.27 m`, preserve crisp Warren-truss interplane and cabane struts, scalloped fabric-over-rib wing relief, bumped A.74 radial cowling, articulated `Propeller`, upper-wing `AileronL/R` (CR.42 carried ailerons on the upper wing only, with no flaps), `ElevatorL/R`, `Rudder`, fixed spatted `GearMainL/R` + `GearTail` (`art/aircraft/cr42/gear.toml` via `tools/blender/build_gear.py`), and 32 structural break pieces (`<= 60,000` tris LOD0).
   - Export `cr42_lod0.glb`, generate `cr42_lod1.glb` / `cr42_lod2.glb` (`tools/blender/build_lods.py`), side impostor (`tools/make_imposter.py`), `cr42_pilot.glb` (`tools/blender/build_fleet_pilots.py`), and `art/aircraft/cr42/side_profile.toml`.
3. [ ] **Original 4K PBR Skin & Regia Aeronautica / CAI Modular Liveries (`tools/blender/build_cr42_skin.py` *(new)*, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Bake 100% original 4K albedo/normal/ORM/AO (capturing corrugated nose aluminum sheets vs taut doped-linen fuselage/wing ribbing) plus unmarked modular base camos in `game/assets/aircraft/cr42/livery.json` consuming Spec 0194's **`ra-1940`** markings:
     - **Mediterranean / North Africa mottled sand/green/brown** (*Giallo Mimetico 3* with *Verde Mimetico* & *Bruno Mimetico* blotches over *Grigio Mimetico*)
     - **CAI Battle of Britain 1940** (18° Gruppo / 56° Stormo, Ursel Belgium — 3-tone camouflage with yellow cowling band & white cross/theatre stripes)
     - **Night Fighter (`CR.42CN`)** overall matte black (*Nero*) over *Grigio Azzurro*.
4. [ ] **Open Hero 3D Pilot Cockpit (`tools/blender/build_cr42_cockpit.py` *(new)*):**
   - Build zero-defect open-cockpit hero interior (`cr42_cockpit.glb`, `art/aircraft/cr42/cockpit_geometry.toml`, following the proven `i16` / `po2` / WW1 open-cockpit pattern) with leather coaming, wrap-around multi-pane windscreen, **San Giorgio** reflector sight, OMI/Salmoiraghi metric dials, upper-wing centre-section cut-out & cabane struts in pilot FOV, and metal seat/harness; register hero eye in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum`.
5. [ ] **Single-Seat Crew Verification:**
   - Verify `CrewManifest` classifies `cr42` strictly as single-seat pilot-only (`RequiresLeavingPilotSeat = false`) with open-cockpit slipstream acoustics enabled (`EngineAudio.cs`).
6. [ ] **6-DOF Biplane Flight Model, Fabric-Truss Damage & AS Bomb Loadouts:**
   - Author `tools/gen_cr42_aero.py` *(new)*, `game/assets/aircraft/cr42/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`.
   - Configure flapless sesquiplane polar (`clFlapsPerUnit: 0.0`, `cdGear: 0.0` folded into baseline spatted-gear `cd0`), crisp low-speed stall/turn agility, `GeodeticFabric` structural archetype (`tools/aircraft_damage_metadata.json`, modeling fabric skin fire burn-off independently of the rigid Warren-truss alloy spar), twin synchronized `12.7 mm Breda-SAFAT` (`400 rpg`), and optional `2x100kg` (`it-100m`) AS loadout.
7. [ ] **C# Runtime, Audio, Battle of Britain / North Africa Planesets & Unit Tests:**
   - Wire `cr42` into `AircraftFactionResolver` (`AircraftNationality.Italy`, Axis default with `ResolveAaaFactionForMission` post-Armistice ICBAF support), `Gallery.Roster.cs`, `Gallery.Localization.cs`, `SinglePlayerAircraftSummaryModel.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FleetExteriorKinematicsModel.cs` (upper-wing ailerons, no flaps), `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs` (open wrap windscreen), `FleetCockpitLifeModel.cs`, `FighterCockpit.cs`, `SpitfireAudioMath.cs` / `EngineAudio.cs` (Spec 0187 `radial14` Fiat A.74 + open-cockpit wind mix), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `Main.WorldBuild.cs` (paired against `hurricane-mk2b` / `spitfire-mk2a`), `game/export_presets.cfg`, 29-locale strings, and Battle of Britain / North Africa operations (`game/assets/online_operations/battle-of-britain-1940.json`, `el-alamein-1942.json`, `blitz-dover-convoy-1940.json`).
   - Add `tests/IronSkies.FlightModel.Tests/Cr42DataTests.cs` *(new)* verifying speed/climb/stall, `GeodeticFabric` damage response, fixed spatted gear stance, and `0 B/step`.
8. [ ] **Reimport, Golden, Visual QA & Full Gate:**
   - Run BC7 reimport (`godot --headless --path game --import` + `aircraft_texture_import.py`), pin takeoff golden in `tests/data/takeoff_goldens.json`, capture & inspect 9-view Gallery exterior + day/night open hero cockpit snapshots, and pass full `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/fiat-cr42-falco.md`, `game/assets/aircraft/cr42/validation.md`, `game/assets/aircraft/cr42/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_cr42{,_skin,_cockpit}.py`, `art/aircraft/cr42/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/cr42/{aircraft,damage,bombing,loadouts,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/cr42_{lod0,lod1,lod2,cockpit,pilot}.glb`, `tools/gen_cr42_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/{battle-of-britain-1940,el-alamein-1942,blitz-dover-convoy-1940}.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/Cr42DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `AirTrafficPlan.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors, `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 `.import` verified, `damage.json` `>= 98%` hitbox coverage.
- **Open Cockpit Fit:** `check_cockpit_geometry.py` `0` authored-part defects, `check_cockpit_parts.py` OK, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, Livery & Fleet Gates:** `Cr42DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `test_livery_assets.py` PASS with `ra-1940`; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/cr42/model/cr42_lod0.glb --id cr42 --span 9.70 --length 8.27
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft cr42
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft cr42
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_flap_kinematics.py && python3 tools/check_damage_data.py
python3 tools/check_locales.py && python3 tools/check_licenses.py && python3 tools/check_takeoffs.py --only cr42
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **No Flaps / Upper-Wing-Only Ailerons (`check_flap_kinematics.py`):** Like WW1 scouts (`fokker-dr1`, `sopwith-camel`), the CR.42 had **no landing flaps** and mounted ailerons solely on the upper wing; register `cr42` explicitly in flap-less aircraft lists so `check_flap_kinematics.py` and `validate_aircraft.py` treat absent `FlapL/R` cleanly instead of flagging missing nodes.
- **Warren-Truss Strut Decimation Preservation:** During LOD0–2 decimation from `132,070` raw tris to `<= 60,000` tris, protect thin interplane/cabane strut tubes and spatted-gear fairings with seam/crease preservation so struts never pinch or disappear at LOD1/LOD2.
- **Open-Cockpit Glazing & Rain/Wind Acoustics:** Route `cr42` through the existing open-cockpit acoustic & weather-attenuation profile (`i16` / WW1 scouts) so the pilot hears realistic A.74 radial bark and open-air slipstream wind while the wrap windscreen shields forward rain cleanly.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
