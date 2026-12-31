# 0183 — Heinkel He 177 A-5 Greif & Mitsubishi A6M2 Model 21 Zero

**Status:** done
**Updated:** 2026-12-31
**Area:** aircraft art, flight-model, cockpit, combat, rendering, liveries, tools, docs

## Goal

Add two iconic World War II aircraft to Iron Skies at full Tier A fleet fidelity (expanding the flyable fleet from **52 to 54 aircraft**):

1. **Mitsubishi A6M2 Model 21 Zero ("Zeke")** (`a6m2`) — Imperial Japanese Navy carrier-based fighter (first Japanese aircraft in Iron Skies): 12.00 m span × 9.06 m length, 22.44 m² wing, Nakajima NK1C Sakae 12 14-cylinder air-cooled radial (940 hp takeoff / 950 hp @ 4,200 m), Sumitomo-Hamilton 2.90 m 3-blade CW constant-speed prop, ultra-low wing loading (`107 kg/m²`) with crisp low-speed agility and authentic high-speed aileron stiffening (`> 210 kt IAS`), twin synchronized 7.7 mm Type 97 cowling MGs (`500 rpg`) + twin wing-mounted 20 mm Type 99 Model 1 drum cannons (`60 rpg`), optional centerline 330 L drop tank or bombs (`2× 60 kg` / `1× 250 kg`), Type 98 reflector sight hero 3D cockpit, and IJN *Hinomaru* modular 3-layer liveries.
2. **Heinkel He 177 A-5 Greif** (`he177`, completing [Spec 0011](0011-aircraft-roster.md) row `W3-12`) — Luftwaffe long-range four-engine-coupled heavy bomber: 31.44 m span × 22.00 m length, 100.0 m² wing, twin coupled Daimler-Benz DB 610 power systems (2 × paired DB 605 inverted-V12s, 2,950 PS takeoff / 2,700 PS @ 5,700 m each) driving counter-rotating 4.50 m 4-blade VDM propellers with historically tight thermal headroom, dual-split 4-wheel main landing gear, 6-position defensive armament (`MG 81` nose, `MG 151/20` forward *Bola*, `MG 131` aft *Bola*, remote `FDL 131Z` twin `MG 131` forward dorsal barbette, manned `HDL 131` aft dorsal turret, `MG 151/20` tail *Heckstand*), internal & external heavy bomb loadouts (`SC 250`/`SC 500`/`SC 1000`/`SC 1800` up to 6,000 kg), `Lotfe 7` glazed-nose bombardier station, 3D crew/gunner stations (`he177_stations.glb`), and stepless-nose hero 3D cockpit.

## Provenance & Licensing (Owner-Approved, 2026-12-31)

- **Excluded:** User-supplied `heinkel_he_177.glb` (SHA-256 `0fca133a8a96cf72`, by `helijah`, Sketchfab `fY5DQaL5CKSxPd7uKRu8sXaeQcK`) failed forensic vetting under ADR-0015 & the Helijah FlightGear GNU GPL v2+ exclusion rule (bundles shared FlightGear cockpit instruments `DefaultWhite_ai.png`, `alt.png`, `asi.png`, `engine-ger.png`, `panel0..3.png`). Logged in [`art/reference-models/README.md`](../../art/reference-models/README.md) and never ingested.
- **He 177 A-5 donor:** Adapted from vetted **CC0 1.0 Public Domain** *"Heinkel He 177 A-5 Greif — TS439"* by `mgg8` (`airmuseums.co.uk/hangar/heinkel-he-177-greif`, Sketchfab `2d0ef69a0fdc401ba41d78cad6ae1c85`, SHA-256 `b921ecae1edf1c1f`, 293,622 faces). All bundled materials/textures/UVs stripped; 100% original ADR-0015 4K PBR `6./KG 40` `F8+AP` RLM 70/71/65/76 skin, hero cockpit, and 3D crew stations authored in Blender.
- **A6M2 Zero donor:** Adapted from forensically vetted **CC BY 4.0** *"Mitsubishi A6M2 ZERO - zeke"* by `Savinien B.` (`SavinienBerault`, Sketchfab `d701787b75fa4c979792b0c0c14221e2`, SHA-256 `050cad164c8cee4f`, SolidWorks 2018 original CAD, 187,441 faces). All bundled materials/textures/UVs and fixed drop tank stripped; 100% original ADR-0015 4K PBR IJN *Ameiro* (J3) Akagi `AI-101` skin & hero cockpit authored in Blender. Proper CC BY 4.0 attribution and ADR-0015 split recorded in `game/assets/aircraft/a6m2/LICENSE` and `docs/assets-and-licensing.md`.

## Requirements and Constraints

- **Historical research & validation:** Document all published specifications, speed/altitude curves, climb rates, stall/turn/aileron-stiffening/thermal characteristics, armaments, ammunition, and bomb loads in [`docs/research/he177-and-a6m2-zero.md`](../research/he177-and-a6m2-zero.md) and per-aircraft `validation.md` (`±3%` speed, `±5%` climb, `±5%` stall).
- **First Japanese (IJN) foundation:** Add `AircraftNationality.Japan` (Axis faction in `AircraftFactionResolver`), IJN `7.7 mm Type 97` and `20 mm Type 99 Model 1` cartridges/belts (`ijn-77-type97`, `ijn-20-type99-mk1`) in `game/assets/weapons/ammunition.json`, IJN stores (`ijn-type97-60`, `ijn-type98-250`, `tank-330l-ijn`) in `game/assets/stores/stores.json`, and IJN *Hinomaru* national markings (`ijn-1941`, `ijn-1943`) + IJN carrier/land immatriculations (`AI-101`, `BII-124`, `V-103`) in the modular 3-layer livery catalog (Spec 0179/0180 zero-dead-end & zero-orphan invariants).
- **Full fleet gate compliance:** `validate_aircraft.py`, `check_side_profile.py`, `check_airframe_skin.py`, `check_normal_maps.py`, `check_gun_placement.py`, `check_gun_arcs.py`, `check_flap_kinematics.py`, `check_damage_data.py`, `check_cockpit_geometry.py`, `check_crew_stations.py`, `check_licenses.py`, `check_takeoffs.py`, `test_livery_assets.py`, `dotnet test`, BC7 reimport, Gallery exterior & cockpit snapshots, and full `tools/run_gates.sh`.

## Plan

1. [x] Complete forensic provenance vetting, historical web research (`docs/research/he177-and-a6m2-zero.md`), and register Spec 0183 and donor records in `art/reference-models/README.md`.
2. [x] Build `a6m2` exterior (`tools/blender/build_a6m2.py`, `build_a6m2_skin.py`), LOD0–2, impostor, `gear.json`, `side_profile.toml`, `damage.json`, `bombing.json`, `loadouts.json`, `aircraft.json`, `aero.csv`, `validation.md`, and hero 3D cockpit (`build_a6m2_cockpit.py`, `cockpit_geometry.toml`).
3. [x] Build `he177` exterior (`tools/blender/build_he177.py`, `build_he177_skin.py`), LOD0–2, impostor, `gear.json`, `side_profile.toml`, `damage.json`, `bombing.json`, `gunners.json`, `crew.json`, `loadouts.json`, `aircraft.json`, `aero.csv`, `validation.md`, hero 3D cockpit (`build_he177_cockpit.py`, `cockpit_geometry.toml`), and 3D crew/gunner stations (`build_he177_stations.py`).
4. [x] Wire IJN nationality/ballistics/stores/markings + both aircraft across all C# runtime registries, kinematics, audio, materials, modular 3-layer liveries (54/54 fleet), export presets, Python audit lists, and C# data/fleet unit tests (`A6m2DataTests.cs`, `He177DataTests.cs`).
5. [x] Run `godot --headless --path game --import` + `aircraft_texture_import.py` (BC7), record takeoff goldens, capture & inspect Gallery exterior and cockpit snapshots for both aircraft, pass full `tools/run_gates.sh`, open PR, merge when green, and rebuild `main`.

## Acceptance and Verification

- **Exteriors & Skins:** `a6m2` LOD0 `52,805` tris (`12.010 × 9.059 × 3.556 m`, `0` warnings/failures, `check_airframe_skin` `0` patches, `check_side_profile` `0/57` off, `damage.json` `99%`, BC7 VRAM compressed); `he177` LOD0 `56,516` tris (`31.452 × 22.312 × 6.487 m`, watertight stepless glazed nose, `0` warnings/failures, `check_airframe_skin` `0` patches, `check_side_profile` `0/47` off, `damage.json` `99%`, BC7 VRAM compressed).
- **Hero Cockpits & Crew Stations:** `a6m2_cockpit.glb` (`57,542` tris, `53` cards `0` problems, `0` geometry defects, `glazing_fit 8.56 mm`); `he177_cockpit.glb` (`57,338` tris, `83` cards `0` problems, `0` geometry defects, `glazing_fit 3.54 mm`); `he177_stations.glb` (`18,630` tris, `941.9 KB`, `7` non-pilot stations, `check_crew_stations --strict-starts` OK, `check_gun_arcs` `0/2,928` self-hits, headless `--crew-station-test` `19/19` PASS); `fleet_audit.py --static` `54/54, 0 errors`.
- **Flight Model, Weapons, Liveries & Takeoffs:** `dotnet test` `5,645/5,645 PASS` (`0` failed, incl. `A6m2DataTests`, `He177DataTests`, `LandingGearRigTests` `64/64`, `CruiseStabilityTests`, `StallAndSpinTests`, `FleetEnvelopeTests`); `check_damage_data.py` `54/54 PASS`; `test_livery_assets.py`, `test_flap_kinematics.py`, `test_aircraft_model_integrity.py`, `test_export_presets.py`, `check_licenses.py`, `check_docs.py`, `check_file_sizes.py` all PASS; takeoff goldens `a6m2` (`612 m / 5542 / 9402012EB886EB32`) & `he177` (`1179 m / 7440 / 8ACA5C1BE6C2F116`).
- **Visual QA:** In-engine Godot Gallery 9-view exterior snapshots (`docs/media/aircraft/snapshots/{a6m2,he177}/*.jpg`) and day/night hero cockpit panel captures visually inspected clean for both aircraft.

## Changelog

- 2026-12-31 — Created Spec 0183 after forensic vetting and owner approval of CC0 `mgg8` He 177 A-5 Greif + CC BY 4.0 `SavinienBerault` A6M2 Model 21 Zero.
- 2026-12-31 — Completed full Tier A implementation of both aircraft (`a6m2` and `he177`, 54-aircraft fleet), IJN nationality/ballistics/stores/Hinomaru modular liveries, 0-defect hero cockpits, 7-station He 177 crew interior, verified takeoff goldens, Gallery snapshots, and all automated gates.
