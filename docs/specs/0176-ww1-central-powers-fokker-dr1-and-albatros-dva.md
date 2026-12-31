# 0176 — WW1 Central Powers Wave 1 fighters: Fokker Dr.I & Albatros D.Va

**Status:** proposed
**Updated:** 2026-12-31
**Area:** aircraft art, flight-model, cockpit, combat, rendering, tools

## Goal

Integrate the first two Imperial German World War I fighter scouts — **Fokker Dr.I** (`fokker-dr1`) and **Albatros D.Va** (`albatros-dva`) — into Iron Skies to full fleet fidelity: adapted CC0 `mgg8` exteriors with 100% original ADR-0015 4K PBR skins, articulated control surfaces & spinning Oberursel rotary cylinder star, LOD0–2 meshes & impostors, historically validated 6-DOF flight/damage/gear/weapon models, open-cockpit 3D hero cockpits, and full gate/snapshot verification ([ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)).

## Current state

- Clean CC0 1.0 `mgg8` donor meshes are verified and cached (`fokker-dr-i.glb` SHA-256 `9c9578e93c740447`, `albatros-d-va.glb` SHA-256 `b6dcdf6e224193e0`).
- Historical specifications, climb/speed tables, rotary inertia, and structural flutter limits are documented in [`docs/research/ww1-aircraft-and-rotary-physics.md`](../research/ww1-aircraft-and-rotary-physics.md).
- Depends on [Spec 0175](0175-ww1-core-era-rotary-physics-and-weapons.md) merging first.

## Requirements and constraints

- **ADR-0015 & zero swastikas:** Strip 100% of bundled donor materials/textures/UVs/decals; author original 4K PBR textures (Imperial German 1917–1918 *Eisernes Kreuz* / *Balkenkreuz* only, zero swastikas) and record provenance in `docs/assets-and-licensing.md` and `docs/art/aircraft-references.md`.
- **Flight fidelity:** Match published speeds (`±3%`), climb (`±5%`), stall (`±5%`), Oberursel Ur.II CW rotary gyroscopics (`8.8 kg·m²`) on `fokker-dr1`, Mercedes D.IIIaü 180 hp liquid-cooled inline + lower-wing dive-flutter limit (`vneIasMs = 66.7 m/s`) on `albatros-dva`, brakeless main wheels + ash tail skids, and twin synchronized `7.92 mm lMG 08/15` (`imperial-792-lmg0815`, `500 rpg`).
- **Full fleet gate compliance:** `validate_aircraft.py`, `check_side_profile.py`, `check_normal_maps.py`, `check_gun_placement.py`, `check_flap_kinematics.py`, `check_damage_data.py`, `check_cockpit_geometry.py`, `check_takeoffs.py`, `dotnet test`, and Gallery snapshots.

## Plan

1. [ ] Build `fokker-dr1` exterior (`tools/blender/build_fokker_dr1.py`, `build_fokker_dr1_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_fokker_dr1_cockpit.py`).
2. [ ] Build `albatros-dva` exterior (`tools/blender/build_albatros_dva.py`, `build_albatros_dva_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_albatros_dva_cockpit.py`).
3. [ ] Wire both aircraft into `Gallery.Roster.cs`, `AircraftVisual*.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCockpitLifeModel.cs`, `FighterCockpit.cs`, `SpitfireCockpitMotionModel.cs`, `SpitfireAudioMath.cs`, `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `export_presets.cfg`, and Python/C# audit lists.
4. [ ] Add `FokkerDr1DataTests.cs` & `AlbatrosDvaDataTests.cs`, reimport Godot assets (`aircraft_texture_import.py` BC7), record takeoff goldens, capture Gallery & cockpit snapshots, run full `tools/run_gates.sh`, open PR, and merge when green.

## Acceptance and verification

- `python3 tools/check_takeoffs.py --only fokker-dr1 && python3 tools/check_takeoffs.py --only albatros-dva`
- `python3 tools/check_damage_data.py && python3 tools/check_gun_placement.py && python3 tools/check_side_profile.py && python3 tools/check_normal_maps.py --kind all`
- Full `tools/run_gates.sh` (`GATE PASSED`) + inspected Gallery & cockpit renders.

## Risks and decisions

- Fokker Dr.I's finless balanced rudder and high-drag tail skid require careful ground-roll yaw damping calibration so both `TakeoffPilot` and human pilots can take off cleanly while preserving authentic ground-loop sensitivity when mishandled.
- Albatros D.Va's `coolingType: "liquid"` uses unpressurized WW1 water cooling (`coolantCapPressureKpa: 35.0`, `coolantMaxC: 98.0`), distinguishing it from air-cooled rotaries.

## Remaining work

- Implement after [Spec 0175](0175-ww1-core-era-rotary-physics-and-weapons.md) lands on `main`.

## Changelog

- 2026-12-31 — Initial spec created under ADR-0072.
