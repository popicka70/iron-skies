# 0198 — Aircraft: Nakajima Ki-43-II Hayabusa ("Oscar")

**Status:** done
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
| **Stall & Dive Limits** | Clean stall `~115 km/h` (sim `116.8 km/h`), Butterfly combat flaps `~98 km/h` (sim `108.1 km/h` @ 50% / `101.0 km/h` @ 100%); `Vne 620 km/h` IAS (`172.2 m/s`) | `+7.0 / -3.0 g`; lower structural dive limit than USAAF boom-and-zoom fighters |
| **Combat Flaps** | Signature Nakajima Fowler **"butterfly" combat flaps** | High `clFlapsPerUnit` (`0.62`), modest `cdFlapsPerUnit` (`0.068`), higher `vfeFlapsMs` (`83.3 m/s` / `300 km/h` combat setting); `-15.0%` instantaneous turn radius (`110.1 m -> 93.6 m` @ `250 km/h` SL) |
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

1. [x] **Historical Research & Validation Baseline:**
   - Authored `docs/research/nakajima-ki43-ii-hayabusa.md`, `docs/research/landing-gear/ki43.md`, and `game/assets/aircraft/ki43/validation.md` documenting Ha-115 altitude power curves, butterfly combat flap `CL`/`CD` & turning-radius advantage (`110.1 m -> 93.6 m` @ `250 km/h`), Ki-43-II `13 mm` seat armor / `544 L` self-sealing wing tanks, and `12.7 mm Ho-103` ballistics.
2. [x] **Blender Exterior, Butterfly Flaps, Gear & LODs (`tools/blender/build_ki43.py`):**
   - Leveled CC0 `mgg8` donor (`pitch=12.69°`) to flight datum, normalized to exact `10.840 × 8.920 m`, rescaled 3-blade prop to `2.900 m`, stripped all 77 donor decal/gear/cockpit-junk islands, built articulated `Propeller`, `AileronL/R`, Fowler **"butterfly" `FlapL/R`** (`check_flap_kinematics.py` PASS: `max=40°`, `ax=0.02°`, `det=0.15 cm`, `poke=-0.06 cm`, `0` protrusions), `ElevatorL/R`, `Rudder`, sliding `Canopy`, and Stage 2 inward-retracting wide-track main gear (`3.406 m` track, two-zone Aotake wells) + fixed tailwheel (`art/aircraft/ki43/gear.toml`, `audit_gear.py` PASS: `0` pokes/clashes/bay_out/open_cm2, `0.0 mm` contact; LOD0 `56,365` tris `<= 58,000`).
   - Exported `ki43_lod0.glb` (`validate_aircraft.py` `0` warnings/errors), generated `ki43_lod1.glb` / `ki43_lod2.glb` (`build_lods.py`), `imposter.png` (`make_imposter.py`), `ki43_pilot.glb` + `_lod1.glb` (`4,078`/`1,548` tris, `0` pokes), and `art/aircraft/ki43/side_profile.toml` (`0/48` off-profile).
3. [x] **Original 4K PBR Skin & First IJA Modular Liveries (`tools/blender/build_ki43_skin.py`, [ADR-0073](../adr/0073-modular-aircraft-livery-markings-and-immatriculation.md)):**
   - Baked 100% original Protected (ADR-0015) 4K unmarked IJA #1 Dark Green over natural bare Alclad aluminum + yellow IFF wing leading-edge strips (`check_airframe_skin.py` `0` patches, `check_normal_maps.py` `curl +0.96 u +0.81 v +0.94`, BC7 `aircraft_texture_import.py --check` `0` wrong) with `game/assets/aircraft/ki43/livery.json` consuming Spec 0194's **`ija-1942`** national markings (`13` IJA camos, presets `ija-64-sentai-1` & `ija-50-sentai-24`, `test_livery_assets.py` PASS).
4. [x] **Hero 3D Pilot Cockpit (`tools/blender/build_ki43_cockpit.py`):**
   - Built zero-defect hero cockpit (`ki43_cockpit.glb`, `58,254` tris, `art/aircraft/ki43/cockpit_geometry.toml`) featuring Nakajima Interior Grey-Green tub, compact framed sliding canopy, **Type 100 reflector sight** dead on hero eye `(0.000, 0.835, 0.600)`, IJA metric dial layout (`Fit.IjaFighter`: `0–700 km/h`, `0–3000 RPM`, `-400..+400 mmHg` boost, `0–300 °C` CHT), butterfly combat-flap handle, `13 mm` steel seatback/head armor, and full-width shoulder sill combing. `check_cockpit_geometry --strict-controls --strict-bar-ends --require-extended-see-through`: `0` defects, `0.0 deg²` see-through, `53` cards `0` problems, `0/75` layout, `19` bar ends `0` problems; `measure_windscreen_geometry.py --check` `1/1` pass; live 21-pose `--cockpit-audit` `<= 0.022%` hull across all 14 primary views, `<= 0.009%` unlined, `0.000%` interior backfaces.
5. [x] **Single-Seat Crew Verification:**
   - Verified `CrewManifest.LoadFromDirectory` classifies `ki43` strictly as single-seat pilot-only (`StationCount = 1`, `RequiresLeavingPilotSeat = false`) in `Ki43DataTests`.
6. [x] **6-DOF Flight Model, Butterfly Flaps, Damage & Loadouts:**
   - Authored `tools/gen_ki43_aero.py`, `game/assets/aircraft/ki43/{aircraft.json,aero.csv,aero.csv.import,damage.json,bombing.json,loadouts.json}`, and new underwing drop-tank store `tank-200l-ija` (`game/assets/stores/stores.json` + `OrdnanceTextureFactory.cs` `"ija-aluminum-tank"` + `StoreLoaderTests.cs`).
   - Tuned Ha-115 speed (`530.7 km/h` @ `4,000 m`, `545.1 km/h` @ `5,400 m`, `548.0 km/h` @ `6,000 m`), climb (`16.60 m/s` SL), clean/butterfly-flap stalls (`116.8` / `108.1` / `101.0 km/h`), calibrated hands-off 2 km cruise rigging (`finOffsetDeg = 1.5288`, `wingWashInDiffDeg = 0.0800`, `fixedElevatorTabBias = -0.04967` -> `|p| = 0.0026 deg/s`, `|phi| = 0.521 deg`, `|beta| = 0.0009 deg`), `selfSealing: true` wing tanks, `LightAlloy` archetype (`100%` hitbox coverage), and `2× 12.7 mm Ho-103` (`ija-127-ho103`, `250 rpg`).
7. [x] **C# Runtime, Audio, Theatre Planesets & Unit Tests:**
   - Wired `ki43` across `AircraftFactionResolver` (`Japan`/Axis), `Gallery.Roster.cs`, `GalleryShowcaseModel.cs`, `AircraftVisual*.cs`, `FighterCockpit.cs` (`Fit.IjaFighter`), `SpitfireCockpitMotionModel.cs`, `FleetExteriorKinematicsModel*.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCanopyGlassModel.cs`, `FleetCockpitLifeModel.cs`, `SpitfireAudioMath.cs` (`Radial14` Ha-115), `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `AirTrafficPlan.cs`, `Main.WorldBuild.cs` (paired vs `p39q`), `game/export_presets.cfg`, 29-locale strings, and Solomons Blitz planesets (`blitz-munda-lagoon-1943.json`, `blitz-vila-kolombangara-1943.json`).
   - Added `tests/IronSkies.FlightModel.Tests/Ki43DataTests.cs` verifying speed/climb/stall, butterfly-flap turn authority, `Ho-103` ballistics, single-seat crew manifest, and `0 B/step`.
8. [x] **Reimport, Golden, Visual QA & Full Gate:**
   - Completed BC7 reimport (`aircraft_texture_import.py --check` `0` wrong), pinned takeoff golden in `tests/data/takeoff_goldens.json` (`583.0 m`, tick `5343`, hash `C07A3D5A2F948869`), captured & visually inspected all 9 Gallery exterior snapshots (`docs/media/aircraft/snapshots/ki43/*.jpg`), gear-up belly, day/night hero cockpit, live cockpit smoke test, and 21-pose `--cockpit-audit`, and passed full 15-check `./tools/run_gates.sh`.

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

- 2027-01-02 — Implemented full Tier A Nakajima Ki-43-II Hayabusa (`ki43`): CC0 `mgg8` clean-room LOD0/LOD1/LOD2 (`56,365` tris), Stage 2 inward-retracting gear (`audit_gear.py` all-zero PASS), original 4K BC7 PBR skin + `ija-1942` modular liveries, zero-defect hero 3D cockpit (`58,254` tris, `0.0 deg²` see-through, Type 100 sight, IJA metric dials), Ha-115 6-DOF flight model + butterfly combat flaps + `tank-200l-ija`, full C# runtime/tests, takeoff golden (`583.0 m`), and 9-view + 21-pose visual QA.
- 2027-01-02 — Initial single-aircraft Tier A spec created under [ADR-0077](../adr/0077-ww2-global-airwar-asset-expansion.md).
