# 0196 — Aircraft: Mitsubishi G4M1 Model 11 ("Betty")

**Status:** done
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, crew-stations, combat, bombing, torpedoes, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Mitsubishi G4M1 Model 11 ("Betty", Type 1 Land Attack Bomber)** (`g4m1`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), delivering the Imperial Japanese Navy's signature twin-engine long-range maritime torpedo and level bomber for Guadalcanal, Rabaul, and Solomon Islands operations ([ADR-0074](../adr/0074-multi-region-globe-theatres-and-solomon-islands.md), [Spec 0182](0182-solomon-islands-globe-theatre.md), [Spec 0185](0185-blitz-wave-defense-solomons-online-and-aaa-toning.md)):

- Twin Mitsubishi MK4A Kasei 11 14-cylinder radials (`1,530 hp` each, [ADR-0012](../adr/0012-multi-engine-propulsion.md) asymmetric thrust & propeller feathering), voluminous circular "cigar" fuselage (*Hamaki*), retractable main undercarriage (`gear.toml`, [ADR-0065](../adr/0065-data-driven-landing-gear.md)), and unarmored integral wet-wing fuel tanks delivering authentic [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md) combat fire vulnerability.
- Internal bomb bay with `>= 0.90` door-open release interlock ([ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)) carrying the **`Type 91 Mod 2` aerial torpedo** (`ijn-type91-mod2`, [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) or `800 kg` / `4× 250 kg` / `12× 60 kg` bombs, plus a 7-man crew modeled via a two-pilot hero cockpit (`g4m1_cockpit.glb`) and `5` first-person 3D non-pilot stations (`g4m1_stations.glb`, including the iconic **tail-cone `20 mm Type 99 Model 1` cannon**, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md)).

## Historical Technical Data

| Parameter | Mitsubishi G4M1 Model 11 (`g4m1`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Long-range land-based torpedo & level bomber (IJN, 1941–1944) | Force Z, Rabaul, Guadalcanal, Solomons anti-shipping & airfield raids |
| **Crew** | `7` (Pilot, Co-Pilot, Nose Bombardier/Gunner, Dorsal, L/R Waist, Tail) | `pilot` + `bombardier` + `5` gun stations (`RequiresLeavingPilotSeat = true`) |
| **Dimensions** | Span `24.89 m`, Length `19.97 m`, Height `4.90 m` (tail down) | Cigar fuselage (`2.0 m` diameter) + thick mid-wing wet-wing box |
| **Wing Area / AR** | `78.13 m²` / Aspect Ratio `7.93` | Wing loading `~121.6 kg/m²` normal loaded (`164.6 kg/m²` MTOW) |
| **Masses** | Empty `6,741 kg`, Normal Loaded `9,500 kg`, MTOW `12,860 kg` | `fixedPayloadKg` accounts for 7 crew + life rafts + radio/sights |
| **Powerplants** | `2×` Mitsubishi MK4A Kasei 11 (14-cyl twin-row radial, `42.1 L`) | `1,530 hp` takeoff SL / `1,410 hp` @ `2,000 m` / `1,340 hp` @ `4,000 m` each; `coolingType: "air"` |
| **Propellers** | `2×` `3.40 m` 3-blade Hamilton-Sumitomo constant-speed (CW, feathering) | `propGovernorType: "hydromatic_double_acting"`, independent feathering |
| **Fuel & Tanks** | `4,900 L` (`~3,528 kg` avgas) in **unarmored integral wet-wing tanks** | `selfSealing: false`, `hasUllageInerting: false`, `extinguisherCharges: 0` (Model 11 fire vulnerability per [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| **Max Speed** | `428 km/h` (`231 kt`) @ `4,200 m`; Cruise `315 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~7.2 m/s` SL (`3,000 m` in `~6 min 45 s`); Ceiling `8,500 m` | `±5%` climb validation tolerance |
| **Stall & Limits** | Clean stall `~128 km/h` (`35.6 m/s`), Flaps `~105 km/h`; `Vne 510 km/h` IAS | `+3.5 / -1.5 g` medium-bomber envelope; `±5%` stall |
| **Defensive Armament** | `4× 7.7 mm Type 92` (`nose`, `dorsal`, `waist_left`, `waist_right`, `97`-rd pan drums) + **`1× 20 mm Type 99 Model 1`** (`tail`, `60`-rd drums) | Spec 0194 `ijn-77-type92-flex` + existing `ijn-20-type99-mk1` (`feedKind: "drum"` with timed drum reloads) |
| **Bomb Bay & Ordnance** | Clamshell internal bay (`>= 0.90` open interlock, [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)): **`1× Type 91 Mod 2` torpedo** (`ijn-type91-mod2`, `838 kg`), `1× 800 kg` AP/HE (`ijn-type99-800-ap` / `ijn-type80-800-he`), `4× 250 kg` (`ijn-type98-250`), or `12× 60 kg` (`ijn-type97-60`) | Existing `ijn-type91-mod2` ([ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) + Spec 0194 `800 kg` bombs |
| **Optics** | Glazed-nose `Type 90 Model 2` optical level bombsight (`sightVariantId: "ijn-type90-mod2"`) | `RingAndBead` on `7.7 mm` blisters; `ReflectorFixed` / ring sight on tail `20 mm` |
| **Structural Archetype** | `LightAlloy` (thin unarmored monocoque fuselage & wet-wing skin) | Authentic low armor + rapid thermal spar softening under wing-tank fire |

## Provenance & Licensing

- **Approved Donor:** *"Mitsubishi G4M — T1-323"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `52df65347ae54a028586dbf90e2492a3` (`https://sketchfab.com/3d-models/52df65347ae54a028586dbf90e2492a3`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/mitsubishi-g4m` (`mitsubishi-g4m.glb`, raw size `1,235,800` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `7fcf39dd17fadba8`, `194,720` raw triangles, measured BBox `25.010 × 4.893 × 20.580 m` (`span × height × length`).
- **Excluded Upload (Never Ingested):** Sketchfab `acfcb29bbd2d4d758e10ae7fe2123c73` (`Niko-Beleg`, crude incomplete geometry).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md) and [`docs/aircraft-playbook.md`](../aircraft-playbook.md).
  - Strip 100% of bundled materials, embedded textures, UVs, floating 3D decals (`T1-323`, hinomaru polygons), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, hero cockpit, and 6 non-pilot stations under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/g4m1/LICENSE`.
  - Historical IJN air-force insignia only (zero prohibited political emblems).

## Subsystem Implementation Plan

1. [x] **Historical Research & Validation Baseline:**
   - Author `docs/research/mitsubishi-g4m1-betty.md` *(new)* and `game/assets/aircraft/g4m1/validation.md` *(new)* documenting Kasei 11 altitude ratings, single-engine climb/feathering margins, integral wet-wing fuel distribution, `Type 91 Mod 2` torpedo drop envelope (`<= 135 m/s`, `<= 180 m` AGL), and 5-gun firing arcs.
2. [x] **Blender Exterior, Bomb Bay, Gear & LODs (`tools/blender/build_g4m1.py` *(new)*):**
   - Level donor to flight datum, normalize to `24.89 × 19.97 m`, cut articulated `PropellerL/R`, `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`, clamshell bomb-bay doors (`BombBayDoorL/R` with interior structural bay & torpedo/bomb shackles), articulated exterior gun barrels (`ExteriorTurretYaw_*`/`Pitch_*`), retractable main gear + wheel wells (`art/aircraft/g4m1/gear.toml` via `tools/blender/build_gear.py`), and 32 structural break pieces (`<= 60,000` tris LOD0).
   - Export `g4m1_lod0.glb`, generate `g4m1_lod1.glb` / `g4m1_lod2.glb` (`tools/blender/build_lods.py`), side impostor (`tools/make_imposter.py`), `g4m1_pilot.glb` (`tools/blender/build_fleet_pilots.py`), and `art/aircraft/g4m1/side_profile.toml`.
3. [x] **Original 4K PBR Skin & Modular 3-Layer Liveries (`tools/blender/build_g4m1_skin.py` *(new)*, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Bake 100% original 4K albedo/normal/ORM/AO plus unmarked modular base camos in `game/assets/aircraft/g4m1/livery.json`: *Kanoya* / *Takao* / *4th Kokutai* (Rabaul 1942, curated preset `ijn-k-310` from [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)) IJN *D1* dark green over *J3* light grey, mottled green-brown field camouflage (Solomons 1942–43), and late-war dark-green-over-grey with white-bordered hinomaru (`ijn-1941`, `ijn-1943`).
4. [x] **Hero 3D Pilot/Co-Pilot Flight Deck (`tools/blender/build_g4m1_cockpit.py` *(new)*):**
   - Build zero-defect two-pilot greenhouse flight deck (`g4m1_cockpit.glb`, `art/aircraft/g4m1/cockpit_geometry.toml`) with dual control yokes, twin Kasei 11 manifold/RPM/CHT gauges, central throttle/prop/mixture pedestal, bomb-bay door & torpedo-arming switches, and clear forward/downward glazing; register hero eye in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum`.
5. [x] **5 Non-Pilot Gunner & Glazed-Nose Bombardier 3D Stations (`tools/blender/build_g4m1_stations.py` *(new)*, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md)):**
   - Author `g4m1_stations.glb`, `game/assets/aircraft/g4m1/crew.json`, and `game/assets/aircraft/g4m1/gunners.json` covering `6` non-pilot views across `5` crew compartments:
     - `bombardier` + `nose` (dual-role `crew_bombardier`): glazed nose interior with `Type 90 Model 2` optical bombsight & flexible `7.7 mm Type 92`.
     - `dorsal`: upper fuselage blister with flexible `7.7 mm Type 92` + vertical-fin occlusion cones.
     - `waist_left` & `waist_right`: side blister hatches (`isOpenSlipstream: true`) with flexible `7.7 mm Type 92` & propeller-disc/tailplane occlusion cones.
     - `tail`: glazed tail-cone compartment with flexible **`20 mm Type 99 Model 1`** cannon (`60`-rd drum reload animation, recoil kickback, clear rear hemisphere cone).
6. [x] **6-DOF Twin-Engine Flight Model, Unarmored Fuel Fire, Bombing & Torpedo Loadouts:**
   - Author `tools/gen_g4m1_aero.py` *(new)*, `game/assets/aircraft/g4m1/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`.
   - Configure twin `engines[]` (`left`, `right`) with feathering, 4 non-self-sealing integral wing fuel tanks (`zoneIndex` 1/2, `selfSealing: false`) so incendiary hits reliably ignite realistic wing-spar fires ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)), `BombBayStyle.Clamshell` (`>= 0.90` release interlock), `BombsightKind.Lotfe7` (or new `Type90` enum if optical lead differs) with `sightVariantId: "ijn-type90-mod2"`, and loadouts (`1xtype91-torp` using existing `ijn-type91-mod2`, `1x800kg-ap`, `1x800kg-he`, `4x250kg`, `12x60kg`).
7. [x] **C# Runtime, Audio, Solomons Blitz/Theatre Ops & Unit Tests:**
   - Wire `g4m1` into `AircraftFactionResolver` (`AircraftNationality.Japan`, Axis), `Gallery.Roster.cs`, `SinglePlayerAircraftSummaryModel.cs`, `AircraftVisual*.cs` (incl. `AircraftVisual.BombBay.cs` & `AircraftVisual.CrewStations.cs`), `DamageDecals.cs`, `BombBayVisual.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs`, `FleetCockpitLifeModel.cs`, `FighterCockpit.cs`, `SpitfireAudioMath.cs` / `EngineAudio.cs` (Spec 0187 twin `radial14` Kasei 11), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `OnlineAiScaler.cs`, `Main.WorldBuild.cs`, `Main.TestCrewStations.cs`, `game/export_presets.cfg`, 29-locale strings, and Solomons Blitz & Theatre Ops planesets (`blitz-guadalcanal-henderson-1942.json`, `blitz-munda-lagoon-1943.json`, `blitz-vila-kolombangara-1943.json`).
   - Add `tests/IronSkies.FlightModel.Tests/G4m1DataTests.cs` *(new)* covering speed/climb/stall, single-engine feathering, bomb-bay interlock, `ijn-type91-mod2` torpedo release, unarmored wet-wing fire ignition, and 6-station `CrewManifest` tests.
8. [x] **Reimport, Golden, Visual QA & Full Gate:**
   - Run BC7 reimport (`godot --headless --path game --import` + `aircraft_texture_import.py`), record takeoff golden in `tests/data/takeoff_goldens.json`, capture & inspect 9-view Gallery exterior, flight-deck cockpit, and all 6 non-pilot station views, and pass full `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/mitsubishi-g4m1-betty.md`, `game/assets/aircraft/g4m1/validation.md`, `game/assets/aircraft/g4m1/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_g4m1{,_skin,_cockpit,_stations}.py`, `tools/blender/g4m1_cockpit_atlas.py`, `art/aircraft/g4m1/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/g4m1/{aircraft,damage,bombing,loadouts,crew,gunners,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/g4m1_{lod0,lod1,lod2,cockpit,stations,pilot}.glb`, `tools/gen_g4m1_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/blitz-{guadalcanal-henderson-1942,munda-lagoon-1943,vila-kolombangara-1943}.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/G4m1DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `BombBayVisual.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `Main.TestCrewStations.cs`, `AirTrafficPlan.cs`, `OnlineAiScaler.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior, Bomb Bay & Skin:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors, `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 VRAM compressed, `damage.json` `>= 98%` hitbox coverage.
- **Cockpit & 6 Non-Pilot Stations:** `check_cockpit_geometry.py` `0` defects, `check_cockpit_parts.py` OK, `check_crew_stations.py --strict-starts` OK, `check_gun_arcs.py` `0` self-hits across all 5 mounts, headless `--crew-station-test` PASS, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, Torpedo, Fire & Fleet Gates:** `G4m1DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `ijn-type91-mod2` underwater run & ship hit verified; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/g4m1/model/g4m1_lod0.glb --id g4m1 --span 24.89 --length 19.97
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft g4m1
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft g4m1
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_gun_arcs.py && python3 tools/check_flap_kinematics.py
python3 tools/check_damage_data.py && python3 tools/check_crew_stations.py --strict-starts && python3 tools/check_locales.py && python3 tools/check_licenses.py
python3 tools/check_takeoffs.py --only g4m1
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Authentic "Type 1 Lighter" Vulnerability vs Playability:** Do **not** artificially armor the G4M1 Model 11; model its true unarmored integral wet-wing tanks (`selfSealing: false`) so escort protection and evasive flying matter, while keeping its tail `20 mm Type 99` cannon a genuine lethal deterrent to careless dead-six fighter attacks.
- **Torpedo Carriage & Bomb-Bay Interlock:** Real G4M1 torpedo-strike units frequently removed or opened the clamshell bomb-bay doors to clear the `5.27 m` `Type 91 Mod 2`; enforce the ADR-0030 `>= 0.90` door-open interlock and verify clean belly clearance without clipping `BombBayDoorL/R` meshes.
- **Multi-Station Complexity Budget:** Reuse `tools/blender/gunner_station_kit.py` shared weapon/sight primitives to keep `g4m1_stations.glb` compact (`<= 25k` tris, `<= 1.5 MB`, [ADR-0013](../adr/0013-content-distribution.md)).

## Verification Results

- **Exterior & Geometry:** `g4m1_lod0.glb` `57,190` tris (`24.8995 × 20.3400 × 6.0984 m`, `0` missing nodes/warnings/failures; forward aerial mast base seated strictly above dorsal nose skin `Z_min = +1.1267 m` / `+1.1404 m` at `y = 5.335`), `g4m1_lod1.glb` `25,708` tris, `g4m1_lod2.glb` `9,869` tris, `imposter.png` `101,325` px, `g4m1_pilot.glb` `5,988` tris / `g4m1_pilot_lod1.glb` `2,275` tris (`crew=2, outH=0, outS=0, belly=0`). `audit_gear.py`: PASS (`poke=0, clash_wheel=0, clash_leg=0, clash_door=0, exposed=0.0, contact_mm=0.0`). `check_side_profile.py`: `0/53 off, 14 mm`. `check_airframe_skin.py`: `0 patches`. `check_normal_maps.py`: PASS (`+0.91..+1.00`). `check_fin_tip.py`: `5.1 mm`. `check_spine_slits.py`: `0.00 deg2`. `check_flap_kinematics.py` & `check_flap_protrusions.py`: PASS (`max=45deg, ax=0.02deg, det=0.54cm, 0 protrusions`). `damage.json`: worst `99%` hitbox coverage (`57/57 PASS`). All 3 LOD0 sidecars BC7 (`compress/mode=2`).
- **Hero Cockpit & 6 Non-Pilot Stations:** `g4m1_cockpit.glb` (`53,084` tris): `check_cockpit_geometry.py --strict-controls` `0` defects (`glazing_fit 4.56 mm`, `frames_hug_glass 16.00 mm`, `floating_parts 0`, `skin_penetration 0`, `bar_ends 0/15`, `see-through 0.0 deg2` baseline & extended, `layout 0/53, 0.0 mm`, `card audit 86/86`), `measure_windscreen_geometry.py --check g4m1` PASS (`-5.65°` cowl clearance, `162.4 mm` @ 0°, `230.4 mm` @ -2°), `--cockpit-audit` `21/21` views `hull=0.000%` / `interior=0.000%`. `g4m1_stations.glb` (`18,762` tris, `879.6 KB`): `check_crew_stations --strict-starts --require-all` PASS, `check_gun_placement` PASS, `check_gun_arcs` `0` self-hits across all 5 mounts, `check_station_arcs` PASS (`nose 0%, dorsal 8%, waist_left 0%, waist_right 0%, tail 2%`), headless `--crew-station-test` PASS (`21/21`, `g4m1 stations=7 gun=5 bomb=1 shots=15`).
- **Visual QA & Merge Fix:** Inspected all 9 Gallery exterior snapshots (`docs/media/aircraft/snapshots/g4m1/*.jpg`), retracted-gear view, all `--cockpit-audit` gap views (`0.000%` hull backfaces across all 21 views), and day/panel/night hero cockpit captures. Visual inspection caught Godot 4.7 `instance_index` wet-chrome sheen on `Fin`/`FuselageFront` caused by `MergeNode` merging uncontracted `TurretGlass` (`spitfire_canopy_glass.gdshader`, `CastShadow=Off`) into opaque `ExteriorGearBay_wheel_well_merged`; fixed in `AircraftVisual.LoadingAndLods.cs` by excluding `_exteriorCanopyMaterial` meshes from static airframe merges (`MergeTest.tscn` PASS, re-verified matte Fin/Nose across all 9 snapshots). Sealed forward horseshoe windscreen cowl, recessed glare deck behind panel face, bridged port/starboard sill coaming & full-arch aft bulkhead, flushed sidewall formers, and raised forward aerial mast base cleanly onto `FuselageFront` dorsal skin.
- **Flight Model, Locales & Gate:** `check_takeoffs.py --only g4m1` PASS (`628 m`, `18 s`, `57.4 m/s`, `tick=4501`, `hash=B1DCA03313079CDB`), `check_locales.py` `29` locales × `1,483` keys (`0` missing glyphs), `check_licenses.py` OK, `check_docs.py` `0` issues, `check_file_sizes.py` OK (`<= 1200`), `gen_export_presets.py --check` OK; full 15-check gate PASS (`GATE PASSED`).

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
- 2027-01-02 — Full Tier A implementation, visual QA (incl. `MergeNode` transparent-glass separation fix, watertight horseshoe cowl/sill/aft-bulkhead sealing `see-through 0.0 deg2` & `21/21` `hull=0.000%`, and flush forward aerial mast base), merge with `origin/main` (`57/57` fleet), and full 15-check gate verification completed.
