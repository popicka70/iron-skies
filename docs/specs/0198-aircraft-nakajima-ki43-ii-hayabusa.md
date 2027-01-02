# 0198 — Aircraft: Nakajima Ki-43-II Hayabusa ("Oscar")

**Status:** planned
**Updated:** 2027-01-02
**Area:** aircraft art, flight-model, cockpit, combat, rendering, audio, liveries, tools, docs
**Depends on:** [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md), [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)

## Goal

Add the **Nakajima Ki-43-II Hayabusa ("Oscar", Army Type 1 Fighter)** (`ki43`) to Iron Skies as a standalone **single-aircraft Tier A PR** (strictly one aircraft per spec/PR under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md)), introducing the **first Imperial Japanese Army Air Service (IJAAS / IJA)** aircraft in Iron Skies:

- Nakajima Ha-115 14-cylinder twin-row air-cooled radial (`1,150 hp` takeoff, two-speed supercharger), `10.84 m` clipped wing (`21.40 m²`), ultra-light wing loading (`~121 kg/m²`), and Nakajima's signature **Fowler "butterfly" combat flaps** granting exceptional sustained turning agility at low-to-medium speeds.
- Twin synchronized **`12.7 mm Ho-103`** (Type 1) cowling heavy MGs (`250 rpg`, `ija-127-ho103` from [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md)), underwing `2× 200 L` drop tanks or `2× 250 kg` bombs, zero-defect hero 3D cockpit (`ki43_cockpit.glb`) with Type 100 reflector sight, and IJA natural-metal & dark-green *Sentai* modular liveries (`ija-1942`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)).

## Historical Technical Data

| Parameter | Nakajima Ki-43-II Hayabusa (`ki43`) Target | Notes / Source Basis |
| --- | --- | --- |
| **Role & Era** | Land-based air-superiority fighter & escort (IJA, 1942–1945) | Burma/CBI, China, New Guinea, Rabaul, Philippines, Home Islands |
| **Crew** | `1` (Single-seat pilot-only) | `RequiresLeavingPilotSeat = false`; `13 mm` pilot back/head armor (Ki-43-II) |
| **Dimensions** | Span `10.84 m`, Length `8.92 m`, Height `3.27 m` | Slim circular fuselage, slightly tapered low cantilever wing |
| **Wing Area / AR** | `21.40 m²` / Aspect Ratio `5.49` | Wing loading `~121.0 kg/m²` normal loaded |
| **Masses** | Empty `1,910 kg`, Normal Loaded `2,590 kg`, MTOW `2,925 kg` | `fixedPayloadKg` covers pilot + armor plate + radio + ammo |
| **Powerplant** | `1×` Nakajima Ha-115 (Army Type 1 14-cyl radial, `27.86 L`) | `1,150 hp` takeoff SL / `1,130 hp` @ `2,850 m` / `980 hp` @ `6,000 m`; `coolingType: "air"` |
| **Propeller** | `2.90 m` 3-blade constant-speed (CW) | `propGovernorType: "counterweight_hydraulic"` |
| **Fuel & Tanks** | `544 L` (`~392 kg` avgas) in self-sealing rubber-coated wing tanks | `selfSealing: true` on Ki-43-II (major survivability upgrade over Ki-43-I & A6M2 per [ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |
| **Max Speed** | `530 km/h` (`286 kt`) @ `4,000 m` (`548 km/h` IIb @ `5,400 m`); Cruise `400 km/h` | `±3%` validation tolerance in `validation.md` |
| **Climb & Ceiling** | `~16.5 m/s` SL (`5,000 m` in `5 min 49 s`); Ceiling `11,200 m` | `±5%` climb validation tolerance |
| **Stall & Dive Limits** | Clean stall `~115 km/h` (`31.9 m/s`), Butterfly combat flaps `~98 km/h`; `Vne 620 km/h` IAS (`172.2 m/s`) | `+7.0 / -3.0 g`; lower structural dive limit than USAAF boom-and-zoom fighters |
| **Combat Flaps** | Signature Nakajima Fowler **"butterfly" combat flaps** | High `clFlapsPerUnit` (`~0.56`), modest `cdFlapsPerUnit`, higher `vfeFlapsMs` (`~83.3 m/s` / `300 km/h` combat setting) |
| **Fixed Armament** | **`2× 12.7 mm Ho-103`** synchronized upper-nose MGs (`250 rpg`) | Spec 0194 `ija-127-ho103` belt (`760 m/s`, `~780 rpm` sync, Ma-102/Ma-103 HEI & API) |
| **Ordnance** | `2× 200 L` underwing drop tanks (`tank-200l-ija` *(new)*) OR `2× 250 kg` (`ija-250kg`) OR `2× 100 kg` (`ija-100kg`) | Spec 0194 IJA bombs + underwing drop-tank store |
| **Optics** | Type 100 reflector gunsight (`ReflectorDive`, telescopic early-fit noted in `validation.md`) | Hero 3D collimated reticle (`ki43_cockpit.glb`) |
| **Structural Archetype** | `LightAlloy` (ultra-lightweight stressed-skin IJA fighter construction) | Authentic agility vs dive-flutter/battle-damage trade-off ([ADR-0068](../adr/0068-damage-coupled-flight-dynamics-systems-and-fire.md)) |

## Provenance & Licensing

- **Approved Donor:** *"Nakajima Ki-43-II Hayabusa — 6430"* by **`mgg8`** (`airmuseums.co.uk`), **CC0 1.0 Public Domain**:
  - **Sketchfab UID:** `39680b038f75498d9266ab4016e7e14e` (`https://sketchfab.com/3d-models/39680b038f75498d9266ab4016e7e14e`)
  - **Direct Source:** `https://airmuseums.co.uk/hangar/nakajima-ki-43-hayabusa` (`nakajima-ki-43-hayabusa.glb`, raw size `1,226,148` bytes)
  - **Forensic Audit:** Verified **`CLEAN`** (visual grade `A`), SHA-256 prefix `3194bb548e45660e`, `222,786` raw triangles, measured BBox `10.857 × 3.515 × 8.838 m` (`span × height × length`).
- **Excluded Uploads (Never Ingested):** Sketchfab `145d0a108fd042199f966a5a98bc6f24` (`42manako`, SketchUp 3D Warehouse re-upload), `f40831a7dd404e6ab50e796aec15e22f` (`KojfDiscord`, War Thunder rip), and `4aa8d9ed70634aeb955da61067a4119f` (`Niko-Beleg`, incomplete mesh).
- **Clean-Room & ADR-0015 Rules ([ADR-0015](../adr/0015-open-code-protected-assets.md)):**
  - Keep raw downloads strictly outside Git; unpack `EXT_meshopt_compression` offline before Blender import per [Spec 0194](0194-axis-pacific-and-italian-airwar-foundation.md).
  - Unconditionally strip 100% of bundled materials, embedded textures, UVs, floating 3D decals (`6430`, `"13"`, hinomaru polygons), and raw interior placeholders on import.
  - Author 100% project-original 4K PBR skins, normal/ORM/AO maps, and hero 3D cockpit under **Protected (`LICENSE-ASSETS.md`)**; record provenance in [`art/reference-models/README.md`](../../art/reference-models/README.md), [`docs/assets-and-licensing.md`](../assets-and-licensing.md), and `game/assets/aircraft/ki43/LICENSE`.
  - Historical IJA air-force insignia only (zero prohibited political emblems).

## Subsystem Implementation Plan

1. [ ] **Historical Research & Validation Baseline:**
   - Author `docs/research/nakajima-ki43-ii-hayabusa.md` *(new)* and `game/assets/aircraft/ki43/validation.md` *(new)* documenting Ha-115 altitude power curves, butterfly combat flap `CL`/`CD` & turning-radius advantage, Ki-43-II armor/self-sealing tank updates, and `12.7 mm Ho-103` ballistics.
2. [ ] **Blender Exterior, Butterfly Flaps, Gear & LODs (`tools/blender/build_ki43.py` *(new)*):**
   - Level donor to flight datum, normalize to `10.84 × 8.92 m`, model slender Ha-115 radial cowl & twin upper-deck Ho-103 troughs, articulated `Propeller`, `AileronL/R`, rearward-extending Fowler **"butterfly" `FlapL/R`** (verified by `check_flap_kinematics.py`), `ElevatorL/R`, `Rudder`, sliding `Canopy`, inward-retracting main gear + wells (`art/aircraft/ki43/gear.toml` via `tools/blender/build_gear.py`), and 32 break pieces (`<= 60,000` tris LOD0).
   - Export `ki43_lod0.glb`, generate `ki43_lod1.glb` / `ki43_lod2.glb` (`tools/blender/build_lods.py`), side impostor (`tools/make_imposter.py`), `ki43_pilot.glb` (`tools/blender/build_fleet_pilots.py`), and `art/aircraft/ki43/side_profile.toml`.
3. [ ] **Original 4K PBR Skin & First IJA Modular Liveries (`tools/blender/build_ki43_skin.py` *(new)*, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Bake 100% original 4K albedo/normal/ORM/AO plus unmarked modular base camos in `game/assets/aircraft/ki43/livery.json` consuming Spec 0194's **`ija-1942`** national markings and curated presets (`ija-64-sentai-1`, `ija-50-sentai-24`): bare natural aluminum (50th / 64th *Sentai*), IJA dark-green-over-bare-metal (New Guinea / Burma 1943–44), mottled jungle green over grey-green, and yellow IFF wing leading-edge strips.
4. [ ] **Hero 3D Pilot Cockpit (`tools/blender/build_ki43_cockpit.py` *(new)*):**
   - Build zero-defect hero cockpit (`ki43_cockpit.glb`, `art/aircraft/ki43/cockpit_geometry.toml`) featuring compact framed canopy, **Type 100 reflector sight** (aligned to hero eye), IJA metric dial layout (km/h, m, ata/mmHg boost, Ha-115 CHT), butterfly combat-flap handle, and `13 mm` seat armor; register hero eye in `SpitfireCockpitMotionModel.GetHeroPilotEyeDatum` (`FighterCockpit.cs`).
5. [ ] **Single-Seat Crew Verification:**
   - Verify `CrewManifest` classifies `ki43` strictly as single-seat pilot-only (`RequiresLeavingPilotSeat = false`).
6. [ ] **6-DOF Flight Model, Butterfly Flaps, Damage & Loadouts:**
   - Author `tools/gen_ki43_aero.py` *(new)*, `game/assets/aircraft/ki43/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`.
   - Tune light wing loading, high-lift/low-drag combat-flap polar, `selfSealing: true` wing tanks, `LightAlloy` archetype (`tools/aircraft_damage_metadata.json`), twin `12.7 mm Ho-103` (`ija-127-ho103`, `250 rpg`), and underwing loadouts (`2x200l-tank` using `tank-200l-ija` *(new)*, `2x100kg`, `2x250kg`).
7. [ ] **C# Runtime, Audio, Theatre Planesets & Unit Tests:**
   - Wire `ki43` into `AircraftFactionResolver` (`AircraftNationality.Japan`, Axis), `Gallery.Roster.cs`, `SinglePlayerAircraftSummaryModel.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs`, `FleetCockpitLifeModel.cs`, `SpitfireAudioMath.cs` / `EngineAudio.cs` (Spec 0187 `radial14` Ha-115), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `Main.WorldBuild.cs` (paired against `p39q` / `p38j` / `spitfire-mk9`), `game/export_presets.cfg`, 29-locale strings, and Solomons/New Guinea Blitz planesets.
   - Add `tests/IronSkies.FlightModel.Tests/Ki43DataTests.cs` *(new)* verifying speed/climb/stall, butterfly-flap turn-rate/stall reduction, `Ho-103` ballistics, and `0 B/step`.
8. [ ] **Reimport, Golden, Visual QA & Full Gate:**
   - Run BC7 reimport (`godot --headless --path game --import` + `aircraft_texture_import.py`), pin takeoff golden in `tests/data/takeoff_goldens.json`, capture & inspect 9-view Gallery exterior + day/night hero cockpit snapshots, and pass full `tools/run_gates.sh`.

## File & Registry Touch-List

| Area | New Files `*(new)*` | Existing Files Updated |
| --- | --- | --- |
| **Research & Provenance** | `docs/research/nakajima-ki43-ii-hayabusa.md`, `game/assets/aircraft/ki43/validation.md`, `game/assets/aircraft/ki43/LICENSE` | `art/reference-models/README.md`, `docs/assets-and-licensing.md` |
| **Blender & Art Specs** | `tools/blender/build_ki43{,_skin,_cockpit}.py`, `art/aircraft/ki43/{gear,gear_reference,side_profile,cockpit_geometry}.toml` | `tools/blender/build_lods.py`, `tools/blender/validate_aircraft.py`, `tools/blender/build_fleet_pilots.py`, `tools/blender/check_cockpit_geometry.py`, `tools/blender/cockpit_card_audit.py`, `tools/measure_windscreen_geometry.py` |
| **Aircraft Data & Models** | `game/assets/aircraft/ki43/{aircraft,damage,bombing,loadouts,gear,livery}.json`, `aero.csv`, `aero.csv.import`, `model/ki43_{lod0,lod1,lod2,cockpit,pilot}.glb`, `tools/gen_ki43_aero.py` | `game/assets/stores/stores.json` (if `tank-200l-ija` added here), `tools/aircraft_damage_metadata.json`, `tools/textures/fleet_livery_rules.py`, `game/export_presets.cfg`, `game/assets/locale/*.json` |
| **C# Runtime & Tests** | `tests/IronSkies.FlightModel.Tests/Ki43DataTests.cs` | `AircraftFactionResolver.cs`, `Gallery.Roster.cs`, `AircraftVisual*.cs`, `DamageDecals.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `Main.WorldBuild.cs`, `AirTrafficPlan.cs`, `tests/data/takeoff_goldens.json` |

## Acceptance and Verification

- **Exterior & Skin Budgets:** LOD0 `<= 60,000` tris, `validate_aircraft.py` `0` warnings/errors, `audit_gear.py` clean, `check_side_profile.py` `0` off-profile, `check_airframe_skin.py` `0` patches, `check_fin_tip.py` & `check_spine_slits.py` OK, `check_flap_kinematics.py` & `test_flap_kinematics.py` PASS for Fowler butterfly flaps, BC7 `.import` verified, `damage.json` `>= 98%` hitbox coverage.
- **Cockpit Fit:** `check_cockpit_geometry.py` `0` authored-part defects, `check_cockpit_parts.py` OK, `measure_windscreen_geometry.py --check` OK, `tools/cockpit_geometry/fleet_audit.py --static` `0` errors.
- **Flight, IJA Liveries & Fleet Gates:** `Ki43DataTests` within `±3%` speed / `±5%` climb / `±5%` stall; `test_livery_assets.py` PASS with `ija-1942` markings; `check_locales.py` 29-locale parity; `0 B/step` in `AircraftSimulator.Step`; full 15-check gate passes (`GATE PASSED`):

```bash
blender --background --threads 6 --python-exit-code 1 --python tools/blender/validate_aircraft.py -- \
  --glb game/assets/aircraft/ki43/model/ki43_lod0.glb --id ki43 --span 10.84 --length 8.92
blender --background --threads 6 --python-exit-code 1 --python tools/blender/audit_gear.py -- --aircraft ki43
blender --background --threads 6 --python-exit-code 1 --python tools/blender/check_cockpit_geometry.py -- --aircraft ki43
python3 tools/check_cockpit_parts.py && python3 tools/check_side_profile.py && python3 tools/check_airframe_skin.py
python3 tools/check_normal_maps.py && python3 tools/check_fin_tip.py && python3 tools/check_spine_slits.py
python3 tools/check_gun_placement.py && python3 tools/check_flap_kinematics.py && python3 tools/check_damage_data.py
python3 tools/check_locales.py && python3 tools/check_licenses.py && python3 tools/check_takeoffs.py --only ki43
python3 -m unittest tests/python/test_livery_assets.py tests/python/test_flap_kinematics.py tests/python/test_aircraft_model_integrity.py tests/python/test_export_presets.py -v
dotnet test tests/IronSkies.FlightModel.Tests -c Release
./tools/run_gates.sh
```

## Risks and Decisions

- **Butterfly Flap Articulation vs Protrusion Gate:** Fowler butterfly flaps translate aft as well as deflecting down; verify hinge/track geometry against `tools/check_flap_kinematics.py` and `tests/python/test_flap_protrusions.py` so retracted flaps sit flush inside the trailing-edge fairing with zero skin poke-through.
- **Underwing `200 L` Drop Tank Store:** If Spec `0194` does not already register `tank-200l-ija` in `game/assets/stores/stores.json`, add it cleanly in this PR with matching ADR-0015 procedural mesh/texture and `StoreLoader` unit test update.
- **Historical Firepower Balance (`2× 12.7 mm Ho-103`):** Preserve authentic Ki-43-II armament (`2× 12.7 mm`, `250 rpg`) rather than substituting 20 mm cannons; its combat identity is extreme sustained turn authority and quick climb paired with disciplined close-range gunnery.

## Changelog

- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
