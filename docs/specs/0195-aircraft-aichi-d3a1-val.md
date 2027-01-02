# 0195 — Aircraft: Aichi D3A1 Model 11 ("Val")

**Status:** done
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, crew-stations, combat, bombing, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Aichi D3A1 Model 11 ("Val", Type 99 Carrier Bomber)** (`d3a1`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), delivering Japan's premier early-to-mid-war Imperial Japanese Navy carrier dive bomber for the Solomon Islands theatre ([ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [Spec 0182](0182-solomon-islands-globe-theatre.md)) and Pacific anti-shipping operations ([ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)):

- Distinctive elliptical low cantilever wing (`34.90 m²`), fixed spatted main undercarriage + tailwheel (`gear.toml`, [ADR-0065](../adr/0065-data-driven-landing-gear.md)), and underwing perforated hydraulic dive brakes (`diveBrakes` in `bombing.json`, [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)).
- Mitsubishi MK8D Kinsei 44 14-cylinder twin-row air-cooled radial (`1,070 hp` takeoff), twin synchronized `7.7 mm Type 97` upper-nose MGs, centerline swinging propeller-clearance bomb trapeze (`1× 250 kg`) + `2× 60 kg` underwing bombs, two-seat zero-defect hero 3D cockpit (`d3a1_cockpit.glb`) with telescopic/Type 98 dive sight, and a first-person 3D rear flexible `7.7 mm Type 92` gunner station (`d3a1_stations.glb`, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md)).

## Historical Technical Data

| Parameter | Aichi D3A1 Model 11 (`d3a1`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Carrier-borne dive bomber (IJN, 1940–1943) | Pearl Harbor, Coral Sea, Midway, Eastern Solomons, Santa Cruz |
| **Crew** | `2` (Pilot + Observer / Radio Operator / Rear Gunner) | Multi-crew; `RequiresLeavingPilotSeat = true` for rear gunner |
| **Dimensions** | Span `14.36 m`, Length `10.20 m`, Height `3.85 m` | Elliptical wing with upturned outer dihedral |
| **Wing Area / AR** | `34.90 m²` / Aspect Ratio `5.91` | Low wing loading (`~104.6 kg/m²` normal loaded) |
| **Masses** | Empty `2,408 kg`, Normal Loaded `3,650 kg`, MTOW `3,800 kg` | `fixedPayloadKg` covers 2 crew + radio/oxygen/trapeze gear |
| **Powerplant** | `1×` Mitsubishi MK8D Kinsei 44 (14-cyl twin-row radial, `32.3 L`) | `1,070 hp` takeoff SL / `1,075 hp` @ `2,000 m`; `coolingType: "air"` |
| **Propeller** | `3.10 m` 3-blade Sumitomo-Hamilton constant-speed (CW) | `propGovernorType: "counterweight_hydraulic"` |
| **Fuel & Tanks** | `926 L` (`~667 kg` avgas) in center + wing root tanks | Non-self-sealing early-war tanks (`selfSealing: false`, [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| **Max Speed** | `389 km/h` (`210 kt`) @ `3,000 m`; Cruise `296 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~7.7 m/s` SL (`3,000 m` in `6 min 27 s`); Ceiling `9,300 m` | `±5%` climb validation tolerance |
| **Stall & Dive Limits** | Clean stall `~112 km/h` (`31.1 m/s`), Flaps `~96 km/h`; Dive `~450 km/h` brakes / `Vne 550 km/h` IAS | `+7.5 / -3.0 g` dive-pullout structural envelope; `±5%` stall |
| **Dive Brakes** | Underwing perforated twin-panel hydraulic dive brakes | `diveBrakes` (`cd0Increment ~0.095`, `transitSeconds: 2.0`, `hasAutoPullout: false`, `hasDiveSiren: false`) |
| **Fixed Armament** | `2× 7.7 mm Type 97` synchronized cowling MGs (`500 rpg`) | Existing `ijn-77-type97` belt (`750 m/s`, `850 rpm` sync) |
| **Defensive Armament** | `1× 7.7 mm Type 92` flexible rear dorsal gun (`97`-rd pan drums, `7` drums / `679 rds`) | Spec 0194 `ijn-77-type92-flex` belt (`feedKind: "drum"`, `ReloadDurationSec: 4.0`) |
| **Ordnance** | `1× 250 kg` (`ijn-type98-250`) centerline trapeze + `2× 60 kg` (`ijn-type97-60`) wing shackles | Standard `370 kg` carrier strike fit + clean / `1× 250 kg` fits |
| **Undercarriage** | Fixed cantilever spatted main legs + fixed tailwheel | `retractable: false`, data-driven `art/aircraft/d3a1/gear.toml` |
| **Structural Archetype** | `SingleSparMetal` (semi-monocoque alloy airframe, fabric control surfaces) | `tools/aircraft_damage_metadata.json` + `damage.json` ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |

## Provenance & Licensing

- **Approved Donor:** *"Aichi D3A1 Type 99 Carrier Bomber — AI-208"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `de101e23e4e044b2909135416d8755d8` (`https://sketchfab.com/3d-models/de101e23e4e044b2909135416d8755d8`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/aichi-d3a` (`aichi-d3a.glb`, raw size `1,151,824` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `62c1394c154063b7`, `207,830` raw triangles, measured BBox `14.367 × 4.023 × 9.995 m` (`span × height × length`).
- **Excluded Uploads (Never Ingested):** Sketchfab `a4c0ce9aaa4e4317bdb9e70180da7d5b` (`42manako`, SketchUp 3D Warehouse re-upload) and `6f47d38de28b4a879481850b68bca501` (`helijah`, FlightGear GNU GPL v2+).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md) and [`docs/aircraft-playbook.md`](../aircraft-playbook.md).
  - Unconditionally strip 100% of bundled donor materials, embedded textures, UVs, floating 3D decals (`AI-208`, hinomaru polygons), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, hero 3D cockpit, and rear gunner interior under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/d3a1/LICENSE`.
  - Historical IJN air-force insignia only (zero prohibited political emblems).

## Subsystem Implementation Plan

1. [x] **Historical Research & Validation Baseline:**
   - Author `docs/research/aichi-d3a1-val.md` *(new)* and `game/assets/aircraft/d3a1/validation.md` *(new)* documenting Kinsei 44 power/altitude tables, elliptical-wing polar, dive-brake terminal speed (`~240 kt` in `60°–70°` dive), swinging trapeze clearance, and Type 97 / Type 92 ballistics.
2. [x] **Blender Exterior, Gear, Dive Brakes & LODs (`tools/blender/build_d3a1.py` *(new)*):**
   - Level donor to flight datum, normalize to `14.36 × 10.20 m`, separate articulated `Propeller`, `AileronL/R`, `FlapL/R`, `DiveBrakeL/R`, `ElevatorL/R`, `Rudder`, fixed spatted `GearMainL/R` + `GearTail` (`art/aircraft/d3a1/gear.toml` + `gear_reference.toml` via `tools/blender/build_gear.py`), sliding rear canopy deck, centerline swinging bomb trapeze, and 32 structural break pieces (`<= 60,000` tris LOD0).
   - Export `d3a1_lod0.glb`, generate `d3a1_lod1.glb` / `d3a1_lod2.glb` (`tools/blender/build_lods.py`), side impostor (`tools/make_imposter.py`), `d3a1_pilot.glb` (`tools/blender/build_fleet_pilots.py`), and `art/aircraft/d3a1/side_profile.toml`.
3. [x] **Original 4K PBR Skin & Modular 3-Layer Liveries (`tools/blender/build_d3a1_skin.py` *(new)*, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Bake 100% original 4K albedo/normal/ORM/AO (`<= 0` skin patches) plus unmarked modular base camos in `game/assets/aircraft/d3a1/livery.json`: Pearl Harbor / Coral Sea *J3 Ameiro* light grey-green (carrier *Akagi* `ijn-ai-208` from [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md), *Kaga* `AII-205`, *Shokaku* `EI-201`), *Zuikaku* Coral Sea / Solomons scheme, and late-1942 *D1* dark-green-over-grey Solomons field repaint (`ijn-1941`, `ijn-1943` markings).
4. [x] **Hero 3D Pilot Cockpit (`tools/blender/build_d3a1_cockpit.py` *(new)*):**
   - Build zero-defect two-seat greenhouse hero cockpit (`d3a1_cockpit.glb`, `art/aircraft/d3a1/cockpit_geometry.toml`) featuring Kinsei radial metric gauges, dive-angle windscreen graticule lines, telescopic/Type 98 reflector dive sight (`ReflectorDive`), bomb-trapeze selector, dive-brake lever, and pilot seat/harness; register hero eye in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum` and add `FighterCockpit.cs` fit mapping.
5. [x] **Rear Gunner 3D Station (`tools/blender/build_d3a1_stations.py` *(new)*, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md)):**
   - Author `d3a1_stations.glb`, `game/assets/aircraft/d3a1/crew.json`, and `game/assets/aircraft/d3a1/gunners.json` for the rear observer/gunner station (`rear`): articulated flexible `7.7 mm Type 92` mount with `97`-rd pan drum reload animation, `RingAndBead` 3D sight, fold-down turtledeck framing, open-slipstream acoustics (`isOpenSlipstream: true`), and vertical tail-fin occlusion cones (`0` self-hits).
6. [x] **6-DOF Flight Model, Damage, Dive Bombing & Loadouts:**
   - Author `tools/gen_d3a1_aero.py` *(new)*, `game/assets/aircraft/d3a1/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`.
   - Configure `diveBrakes` drag & dive-recovery trim response, non-self-sealing wing tanks (`selfSealing: false`), `SingleSparMetal` damage overrides in `tools/aircraft_damage_metadata.json`, and loadouts (`1x250kg+2x60kg`, `1x250kg`, `2x60kg`).
7. [x] **C# Runtime, Audio, Solomons Planeset & Unit Tests:**
   - Wire `d3a1` into `AircraftFactionResolver` (`AircraftNationality.Japan`, Axis), `Gallery.Roster.cs`, `SinglePlayerAircraftSummaryModel.cs`, `AircraftVisual*.cs` (incl. `AircraftVisual.CrewStations.cs`), `DamageDecals.cs`, `FleetExteriorKinematicsModel.cs` (incl. `DiveBrakeL/R` deflection), `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs`, `FleetCockpitLifeModel.cs`, `SpitfireAudioMath.cs` / `EngineAudio.cs` (Spec 0187 `radial14` Kinsei 44), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `Main.WorldBuild.cs`, `Main.TestCrewStations.cs`, `game/export_presets.cfg`, 29-locale display/station strings, and Solomons Blitz/online operations (`game/assets/online_operations/blitz-guadalcanal-henderson-1942.json`, `blitz-munda-lagoon-1943.json`).
   - Add `tests/IronSkies.FlightModel.Tests/D3a1DataTests.cs` *(new)* verifying speed, climb, stall, dive-brake deceleration, zero-alloc step, and crew manifest integrity.
8. [x] **Reimport, Golden, Visual QA & Full Gate:**
   - Run `XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game --import` + `python3 tools/aircraft_texture_import.py` (BC7 VRAM compression) + second import; pin takeoff golden in `tests/data/takeoff_goldens.json`; capture & inspect 9-view Gallery exterior + day/night pilot cockpit + rear gunner station snapshots; pass full `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/aichi-d3a1-val.md`, `game/assets/aircraft/d3a1/validation.md`, `game/assets/aircraft/d3a1/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_d3a1{,_skin,_cockpit,_stations}.py`, `art/aircraft/d3a1/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/d3a1/{aircraft,damage,bombing,loadouts,crew,gunners,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/d3a1_{lod0,lod1,lod2,cockpit,stations,pilot}.glb`, `tools/gen_d3a1_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/blitz-{guadalcanal-henderson-1942,munda-lagoon-1943}.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/D3a1DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `Main.TestCrewStations.cs`, `AirTrafficPlan.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `0` warnings/errors in `validate_aircraft.py`, `audit_gear.py` clean, `0` off-profile points in `check_side_profile.py`, `0` patches in `check_airframe_skin.py`, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 `.import` verified, `damage.json` hitbox coverage `>= 98%`.
- **Cockpit & Rear Station Budgets:** `0` authored-part defects in `check_cockpit_geometry.py`, `0` `_PART_ID` leaks in `check_cockpit_parts.py`, `check_crew_stations.py --strict-starts` OK, `check_gun_arcs.py` `0` self-hits, `--crew-station-test` PASS, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, Dive-Brake & Fleet Gates:** `D3a1DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; dive-brake speed cap verified; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; existing fleet takeoff goldens untouched; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/d3a1/model/d3a1_lod0.glb --id d3a1 --span 14.36 --length 10.20
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft d3a1
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft d3a1
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_gun_arcs.py && python3 tools/check_flap_kinematics.py
python3 tools/check_damage_data.py && python3 tools/check_crew_stations.py --strict-starts && python3 tools/check_locales.py && python3 tools/check_licenses.py
python3 tools/check_takeoffs.py --only d3a1
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Swinging Centerline Bomb Trapeze Clearance:** Unlike fixed racks, the D3A1's centerline `250 kg` bomb swings clear of the `3.10 m` propeller arc during steep dives (`60°–70°`); align the `loadouts.json` belly release offset and `rackStyle` so dive releases clear the nose cone cleanly without phantom self-collision.
- **Fixed Spatted Gear Stance & Ground Drag:** Because main gear legs are non-retractable (`retractable: false`), fold spat parasite drag cleanly into baseline `cd0` (`cdGear = 0.0`) following the `ju87d` precedent while keeping oleo compression animated inside the fairing boots via `gear.toml`.
- **Rear Gunner Open-Deck Acoustics & Blind Spots:** Folding the aft canopy exposes the rear gunner to slipstream wind (`isOpenSlipstream: true`, ADR-0046 Pillar 6) while the tall fin imposes a real dead-aft occlusion cone enforced by `check_gun_arcs.py`.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
- 2027-01-02 — Completed full Tier A `d3a1` implementation: LOD0 (`57,604` tris, `14.361 × 10.200 × 4.012 m`, `0` skin patches, `0` side-profile errors, `0` gear audit issues, `99%` hitbox coverage), hero 3D cockpit (`56,014` tris, `0` authored-part defects, `0.0/0.0 deg²` see-through, `0/76` layout errors), rear flexible 7.7 mm Type 92 station (`rear` ID aligned with `ju87d`/`po2` and 29-locale `"crew.station.rear"`, `4,666` tris, `0/398` gun self-hits, `--crew-station-test` PASS), tandem exterior crew (`5,988`/`2,274` tris), 4K BC7 PBR *Ameiro* skin + modular liveries (*Akagi* `AI-208`, *Kaga* `AII-205`, *Shokaku* `EI-201`), calibrated Kinsei 44 6-DOF FDM (`max|p|=0.003 deg/s` hands-off cruise, `816 m` pinned takeoff golden), Solomons Blitz ops, and full 15-check gate green.
