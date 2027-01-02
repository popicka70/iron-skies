# 0200 — Aircraft: Savoia-Marchetti SM.79 Sparviero

**Status:** done
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, crew-stations, combat, bombing, torpedoes, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Savoia-Marchetti SM.79 Sparviero (*Silurante* / Medium & Torpedo Bomber)** (`sm79`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), delivering the Regia Aeronautica's iconic Mediterranean trimotor bomber and premier anti-shipping torpedo striker:

- Iconic **tri-motor propulsion**: `3×` Alfa Romeo 126 RC.34 9-cylinder air-cooled radials (`780 hp` each, `2,340 hp` combined, [ADR-0012](../adr/0012-multi-engine-propulsion.md) 3-engine array ordered `centre`, `left`, `right` with independent propeller feathering + [Spec 0187](0187-realistic-engine-damage-and-cannon-audio.md) tri-motor acoustic phase separation).
- Composite wood/fabric/metal airframe (`WoodMonocoque` 3-spar plywood wing + welded steel-tube fuselage, [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)), signature dorsal ***gobbo*** ("hunchback") housing a pilot-fired fixed forward `12.7 mm Breda-SAFAT` and rear flexible `12.7 mm Breda-SAFAT`, ventral gondola `12.7 mm` gunner + **`Jozza` bombsight** bombardier station, twin lateral waist `7.7 mm` guns (`sm79_stations.glb`, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md)), and twin semi-recessed external **`450 mm Siluro F200` aerial torpedoes** (`it-f200-torp`, [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) or `1,250 kg` internal vertical-cassette bombs.

## Historical Technical Data

| Parameter | Savoia-Marchetti SM.79-II Sparviero (`sm79`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Trimotor torpedo & medium bomber (Regia Aeronautica / ANR / ICBAF, 1940–1944) | Malta convoys (*Pedestal*, *Harpoon*, *Vigorous*), Crete, North Africa, Sicily |
| **Crew** | `5`–`6` (Pilot, Co-Pilot, Flight Engineer/Dorsal Gunner, Radio/Waist Gunner, Bombardier/Ventral Gunner) | `pilot` + `bombardier` + `4` gun stations (`RequiresLeavingPilotSeat = true`) |
| **Dimensions** | Span `21.20 m`, Length `16.20 m`, Height `4.10 m` (level) / `4.60 m` (tail down) | Stepped flight deck merging into dorsal *gobbo* fairing |
| **Wing Area / AR** | `61.70 m²` / Aspect Ratio `7.28` | Wing loading `~170.2 kg/m²` normal loaded; Handley Page leading-edge slots |
| **Masses** | Empty `7,600 kg`, Normal Loaded `10,500 kg`, MTOW `11,300 kg` | Trimotor structure + external torpedo crutches |
| **Powerplants** | **`3×` Alfa Romeo 126 RC.34** (9-cyl air-cooled radial, `28.6 L`) | `780 hp` takeoff SL / `750 hp` @ `3,400 m` each (`2,340 hp` total); `coolingType: "air"` |
| **Propellers** | `3×` `3.20 m` 3-blade SIAI / Alfa Romeo constant-speed (CW, feathering) | `propGovernorType: "hydromatic_double_acting"` (`Propeller`, `PropellerL`, `PropellerR`) |
| **Fuel & Tanks** | `3,460 L` (`~2,490 kg` avgas) in self-sealing Semape wing tanks | `selfSealing: true` on SM.79-II; `extinguisherType: "co2"`, `extinguisherCharges: 1` per engine |
| **Max Speed** | `434 km/h` (`234 kt`) @ `4,000 m` (clean); Cruise `360 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~5.4 m/s` SL (`4,000 m` in `13 min 15 s`); Ceiling `7,000 m` | `±5%` climb validation tolerance |
| **Stall & Limits** | Clean stall `~130 km/h` (`36.1 m/s`), Flaps/slots `~110 km/h`; `Vne 500 km/h` IAS | `+3.5 / -1.5 g` bomber envelope; `±5%` stall |
| **Fixed Armament** | `1× 12.7 mm Breda-SAFAT` fixed forward atop dorsal *gobbo* (`300 rds`, pilot-fired) | Spec 0194 `it-127-breda-safat` (`765 m/s`, `700 rpm`) |
| **Defensive Armament** | `1× 12.7 mm` rear dorsal *gobbo* (`500 rds`), `1× 12.7 mm` ventral gondola (`500 rds`), `2× 7.7 mm` lateral waist (`500 rpg` Lewis/Breda) | Spec 0194 `it-127-breda-safat` + `it-77-breda-safat` across `4` stations in `sm79_stations.glb` |
| **Ordnance** | **`1×` or `2×` external `450 mm Siluro F200` aerial torpedoes** (`it-f200-torp`, `900.0 kg` each, [ADR-0075](../adr/0075-maritime-damage-torpedoes-naval-aaa-and-convoy-spacing.md)) OR internal vertical bay (`1,250 kg`: `2× 500 kg` `it-500m`, `5× 250 kg` `it-250m`, or `12× 100 kg` `it-100m`) | Spec 0194 Italian torpedo & vertical-cassette bombs (`BombBayStyle.VerticalCells`, [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md)) |
| **Optics** | Ventral gondola **`Jozza` U.3** optical bombsight (`sightVariantId: "it-jozza-u3"`) + pilot torpedo-director sight | `RingAndBead` 3D iron sights across all 4 defensive gun mounts |
| **Structural Archetype** | `WoodMonocoque` (3-spar plywood wing + composite steel-tube/duralumin/fabric fuselage) | Authentic wood pyrolysis & combat survivability profile ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |

## Provenance & Licensing

- **Approved Donor:** *"Savoia-Marchetti SM.79 Sparviero — 27-2"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `b60a57a55e964bce8401ad999518e810` (`https://sketchfab.com/3d-models/savoia-marchetti-sm79-sparviero-27-2-b60a57a55e964bce8401ad999518e810`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/savoia-marchetti-sm-79` (`savoia-marchetti-sm-79.glb`, raw size `1,598,408` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `b0a4bcd93c0163dc`, `157,270` raw triangles, measured BBox `21.189 × 4.191 × 15.865 m` (`span × height × length`).
- **Excluded Upload (Never Ingested):** Sketchfab `3c7297bb44c949c8afda81f6f649e738` (`KojfDiscord`, War Thunder rip).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md).
  - Unconditionally strip 100% of bundled materials, embedded textures, UVs, floating 3D decals (`27-2`, markings), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, hero flight deck, and 5 non-pilot stations under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/sm79/LICENSE`.
  - Historical air-force markings per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md) with zero prohibited political emblems.

## Subsystem Implementation Plan

1. [x] **Historical Research & Validation Baseline:**
   - Authored `docs/research/savoia-marchetti-sm79-sparviero.md`, `docs/research/landing-gear/sm79.md`, and `game/assets/aircraft/sm79/validation.md` documenting `3×` Alfa Romeo 126 RC.34 curves, 2-engine failure/feathering trim, `Siluro F200` (`it-f200-torp`) drop envelope (`<= 92 m/s`, `<= 110 m` AGL, `<= 18°` pitch, `<= 20°` bank, `20.6 m/s` / `40 kt` run), dorsal *gobbo* + ventral gondola geometry, and composite wing durability.
2. [x] **Blender Exterior, Tri-Motor Nacelles, Gear & LODs (`tools/blender/build_sm79.py`):**
   - Leveled CC0 `mgg8` donor to flight datum (`Rz(180°)`, `Rx(-11.34°)`), normalized to `21.20 × 16.20 m`, stripped all bundled materials/textures/UVs/3D fasces & codes, separated `Propeller` (centre nose), `PropellerL`, `PropellerR`, `AileronL/R`, `FlapL/R`, `ElevatorL/R`, `Rudder`, dorsal *gobbo* sliding gun hatch & forward `12.7 mm` gun fairing, ventral gondola glazing & gun hatch, plane-bisected rectangular waist hatches with flush rims, semi-recessed external belly torpedo crutches, internal vertical bomb-bay doors, retractable main gear folding aft into wing nacelles + fixed tailwheel (`art/aircraft/sm79/gear.toml` via `tools/blender/build_gear.py`, `0` poke/clash/bay_top, `0` upper-wing holes), and 32 structural break pieces (`56,927` tris LOD0 `<= 58k`).
   - Exported `sm79_lod0.glb` (`56,927` tris), `sm79_lod1.glb` (`26,734` tris), `sm79_lod2.glb` (`11,063` tris), `imposter.png`, `sm79_pilot.glb` (`6,272` tris, 2 side-by-side pilots) / `sm79_pilot_lod1.glb` (`2,320` tris), and `art/aircraft/sm79/side_profile.toml` (`0 of 46` off).
3. [x] **Original 4K PBR Skin & Mediterranean Torpedo-Squadron Liveries (`tools/blender/build_sm79_skin.py`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Baked 100% original 4K Cycles (`POS_OFFSET=20.0`) albedo/normal/ORM/AO in BC7 GPU compression (zero baked duplicate bands/codes, zero prohibited symbols) plus modular liveries in `game/assets/aircraft/sm79/livery.json` consuming Spec 0194's `ra-1940` / `anr-1944` / `icbaf-1944` markings and `ra-278-1` (`278-1` placed cleanly ahead of the open waist hatches, single crisp white Mediterranean recognition band aft of the hatches).
4. [x] **Hero 3D Tri-Motor Flight Deck (`tools/blender/build_sm79_cockpit.py`):**
   - Built zero-defect side-by-side pilot/co-pilot cockpit (`sm79_cockpit.glb`, `63,432` tris, `art/aircraft/sm79/cockpit_geometry.toml`, `0` authored-part defects across all 8 geometry checks, `76` cards `0` problems, `0` gated `bar_ends` problems across 12 per-pane loops, `0/61` layout values off, `0.00 deg²` spine slits) with triple Alfa Romeo 126 manifold/RPM/oil-temp gauges, 3-lever central throttle/prop/mixture pedestal, San Giorgio forward optical sight, and clear 6-pane flight-deck glazing; registered hero eye `(-0.200, 1.075, -1.040)` in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum`.
5. [x] **5 Non-Pilot Crew & Gunner 3D Stations (`tools/blender/build_sm79_stations.py`, [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md), [ADR-0064](../adr/0064-crew-station-ui-mode-and-weapon-separation.md)):**
   - Authored `sm79_stations.glb` (`12,042` tris), `game/assets/aircraft/sm79/crew.json`, and `game/assets/aircraft/sm79/gunners.json` covering 5 canonical non-pilot stations (`bombardier` with `Jozza` U.3 optical bombsight, `dorsal` `12.7 mm Breda-SAFAT` `6%` occ, `ventral` `12.7 mm Breda-SAFAT` `0%` occ, `waist_l` & `waist_r` open lateral `7.7 mm Breda-SAFAT` `5%` occ, `0` self-hits, `--crew-station-test` PASS `18/21` `stations=6 shots=14`).
6. [x] **6-DOF Tri-Motor Flight Model, Composite Damage, Torpedoes & Bombing:**
   - Authored `tools/gen_sm79_aero.py`, `game/assets/aircraft/sm79/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}` with 3-engine `engines[]` (`centre`, `left`, `right`) + independent feathering, `WoodMonocoque` archetype (`57/57` `check_damage_data.py` PASS), `BombBayStyle.VerticalCells`, `it-jozza-u3` bombsight, and loadouts (`1xit-f200-torp`, `2xit-f200-torp`, `2xit-500m`, `5xit-250m`, `12xit-100m`).
7. [x] **C# Runtime, Tri-Motor Audio, Mediterranean Planesets & Unit Tests:**
   - Wired `sm79` across all C# registries (`AircraftNationality.Italy`, Gallery, `AircraftVisual*`, `BombBayVisual`, `FleetExteriorKinematicsModel*`, `FleetExhaustAndPropModel*`, `FleetCanopyGlassModel`, `FleetCockpitLifeModel`, `FighterCockpit`, `SpitfireCockpitMotionModel`, `SpitfireAudioMath` 3× `radial9`, `AircraftMaterialFinishModel`, `AircraftVisibilityModel`, `HeadTrackingModel`, `AirTrafficPlan`, `OnlineAiScaler`, `Main.WorldBuild`, `Main.TestCrewStations`, `game/export_presets.cfg`, 29-locale parity, `el-alamein-1942.json`) and added `tests/IronSkies.FlightModel.Tests/Sm79DataTests.cs`.
8. [x] **Reimport, Golden, Visual QA & Full Gate:**
   - Completed isolated-XDG BC7 Godot reimport (`0` wrong textures), pinned takeoff golden (`844 m`, `tick=7412`, `hash=402962E3A14FC623`, `30s`, `48.7 m/s`, `max-bank=0.12°`), captured & visually inspected all 9 Gallery exterior snapshots (`docs/media/aircraft/snapshots/sm79/*.jpg`), gear-up/upper-wing views, day/panel/night hero cockpit views, all 5 crew station views, and in-flight twin-torpedo chase view, and passed the full 15-check `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/savoia-marchetti-sm79-sparviero.md`, `game/assets/aircraft/sm79/validation.md`, `game/assets/aircraft/sm79/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_sm79{,_skin,_cockpit,_stations}.py`, `art/aircraft/sm79/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/sm79/{aircraft,damage,bombing,loadouts,crew,gunners,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/sm79_{lod0,lod1,lod2,cockpit,stations,pilot}.glb`, `tools/gen_sm79_aero.py` | `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json`, `game/assets/online_operations/el-alamein-1942.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/Sm79DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `BombBayVisual.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `Main.TestCrewStations.cs`, `AirTrafficPlan.cs`, `OnlineAiScaler.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors (verifying all 3 `Propeller`/`PropellerL`/`PropellerR` nodes), `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, BC7 `.import` verified, `damage.json` `>= 98%` hitbox coverage.
- **Cockpit & 5 Non-Pilot Stations:** `check_cockpit_geometry.py` `0` defects, `check_cockpit_parts.py` OK, `check_crew_stations.py --strict-starts` OK, `check_gun_arcs.py` `0` self-hits across all 4 mounts, `--crew-station-test` PASS, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Tri-Motor Flight, Torpedo & Fleet Gates:** `Sm79DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `it-f200-torp` drop envelope & hull detonation verified; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/sm79/model/sm79_lod0.glb --id sm79 --span 21.20 --length 16.20
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft sm79
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft sm79
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_gun_arcs.py && python3 tools/check_flap_kinematics.py
python3 tools/check_damage_data.py && python3 tools/check_crew_stations.py --strict-starts && python3 tools/check_locales.py && python3 tools/check_licenses.py
python3 tools/check_takeoffs.py --only sm79
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Tri-Motor Engine Indexing Parity:** Follow `ju52-3m`'s exact `engines[]` order (`0 = centre`, `1 = left`, `2 = right`) so `AircraftVisual`, `DamagePlumes`, `EngineAudio`, and `AirframeDamageState` (`Engine0..2` parenting to `FuselageFront` / `WingInnerL` / `WingInnerR`) work cleanly with zero custom special-casing.
- **Single vs Twin External Torpedo Asymmetry:** Operational *Aerosiluranti* squadrons usually flew with **one** `Siluro F200` on the port belly rack (`1xit-f200-torp`, `900 kg`) for speed and agility, using twin torpedoes (`2xit-f200-torp`, `1,800 kg`) for short-range mass convoy strikes; ship both loadouts and verify asymmetric single-torpedo lateral trim via `StoreSystem` mass/CoG coupling.
- **Fixed Pilot-Fired Dorsal Gun Alignment:** Place the fixed forward `12.7 mm Breda-SAFAT` muzzle cleanly above the upper windscreen fairing along the dorsal *gobbo* spine (`check_gun_placement.py` clean) so tracers clear the centre propeller disc authentically without needing synchronization gear.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
- 2027-01-02 — Implemented full Tier A Savoia-Marchetti SM.79 Sparviero (`sm79`): `56,927`-tri LOD0 (`26,734` LOD1, `11,063` LOD2), `POS_OFFSET=20.0` 4K BC7 skin & `ra-278-1` modular liveries, 0-defect `63,432`-tri tri-motor hero cockpit (`76` cards, `0` bar_ends, `0/61` layout), `12,042`-tri 5-station `sm79_stations.glb` (`5%` waist occ, `--crew-station-test` PASS `18/21`), `6,272`-tri side-by-side exterior pilots, `3×` Alfa Romeo 126 RC.34 6-DOF flight model + `it-f200-torp` torpedo & vertical-cell bomb loadouts, takeoff golden (`844 m`, `tick=7412`, `402962E3A14FC623`), 9-view Gallery & cockpit/station visual QA, and full 15-check gate PASS.
