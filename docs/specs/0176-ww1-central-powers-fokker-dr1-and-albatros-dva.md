# 0176 — WW1 Central Powers Wave 1 fighters: Fokker Dr.I & Albatros D.Va

**Status:** done
**Updated:** 2026-12-31
**Area:** aircraft art, flight-model, cockpit, combat, rendering, tools

## Goal

Integrate the first two Imperial German World War I fighter scouts — **Fokker Dr.I** (`fokker-dr1`) and **Albatros D.Va** (`albatros-dva`) — into Iron Skies to full fleet fidelity: adapted CC0 `mgg8` exteriors with 100% original ADR-0015 4K PBR skins, articulated control surfaces & spinning Oberursel rotary cylinder star, LOD0–2 meshes & impostors, historically validated 6-DOF flight/damage/gear/weapon models, open-cockpit 3D hero cockpits, and full gate/snapshot verification ([ADR-0072](../adr/0072-ww1-era-rotary-physics-and-aircraft-foundation.md)).

## Current state

- **Complete (49 flyable aircraft in fleet):** Both `fokker-dr1` (`57,696` tris LOD0, `14,672` tris hero cockpit) and `albatros-dva` (`56,313` tris LOD0, `14,564` tris hero cockpit) are built, textured with original 4K PBR skins (BC7 GPU-compressed `.import`), validated, wired across C# runtime & Python audit tools, and visually inspected in-engine via Gallery exterior and cockpit captures.
- Historical specifications, climb/speed tables, rotary inertia, and structural flutter limits are documented in [`docs/research/ww1-aircraft-and-rotary-physics.md`](../research/ww1-aircraft-and-rotary-physics.md).
- Built on [Spec 0175](0175-ww1-core-era-rotary-physics-and-weapons.md).

## Requirements and constraints

- **ADR-0015 & zero swastikas:** Strip 100% of bundled donor materials/textures/UVs/decals; author original 4K PBR textures (Imperial German 1917–1918 *Eisernes Kreuz* / *Balkenkreuz* only, zero swastikas) and record provenance in `docs/assets-and-licensing.md` and `docs/art/aircraft-references.md`.
- **Flight fidelity:** Match published speeds (`±3%`), climb (`±5%`), stall (`±5%`), Oberursel Ur.II CW rotary gyroscopics (`8.8 kg·m²`) on `fokker-dr1`, Mercedes D.IIIaü 180 hp liquid-cooled inline + lower-wing dive-flutter limit (`vneIasMs = 66.7 m/s`) on `albatros-dva`, brakeless main wheels + ash tail skids, and twin synchronized `7.92 mm lMG 08/15` (`imperial-792-lmg0815`, `500 rpg`).
- **Full fleet gate compliance:** `validate_aircraft.py`, `check_side_profile.py`, `check_normal_maps.py`, `check_gun_placement.py`, `check_flap_kinematics.py`, `check_damage_data.py`, `check_cockpit_geometry.py`, `check_takeoffs.py`, `dotnet test`, and Gallery snapshots.

## Plan

1. [x] Build `fokker-dr1` exterior (`tools/blender/build_fokker_dr1.py`, `build_fokker_dr1_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_fokker_dr1_cockpit.py`).
2. [x] Build `albatros-dva` exterior (`tools/blender/build_albatros_dva.py`, `build_albatros_dva_skin.py`), LOD0–2, impostor, `side_profile.toml`, `gear.json`, `damage.json`, `bombing.json`, `aircraft.json`, `aero.csv`, `validation.md`, and open-cockpit hero cockpit (`build_albatros_dva_cockpit.py`).
3. [x] Wire both aircraft into `Gallery.Roster.cs`, `AircraftVisual*.cs`, `FleetExteriorKinematicsModel.cs`, `FleetExhaustAndPropModel*.cs`, `FleetCockpitLifeModel.cs`, `FighterCockpit.cs` (`Fit.Ww1Scout`), `SpitfireCockpitMotionModel.cs`, `SpitfireAudioMath.cs`, `EngineAudio.cs`, `AircraftMaterialFinishModel.cs`, `AircraftVisibilityModel.cs`, `SingleMissionScenarioModel.cs`, `FlightAssist.cs`, and Python/C# audit lists.
4. [x] Add `FokkerDr1DataTests.cs` & `AlbatrosDvaDataTests.cs`, reimport Godot assets (`aircraft_texture_import.py` BC7), record takeoff goldens (`fokker-dr1`: `274 m`, `albatros-dva`: `426 m`), capture & inspect Gallery exterior and cockpit snapshots, and pass full `tools/run_gates.sh`.

## Acceptance and verification

- `python3 tools/check_takeoffs.py --only fokker-dr1,albatros-dva`: OK (`fokker-dr1` 274 m / 18 s, `albatros-dva` 426 m / 24 s).
- `python3 tools/check_damage_data.py` (`49/49 PASS`), `check_gun_placement.py` (`49 aircraft, 157 fixed slots`), `check_side_profile.py` (`0/28`, `0/30`), `check_normal_maps.py`, `check_cockpit_geometry.py --strict-controls` (`0` defects, `0/53` layout off, `0` bar ends).
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`: `5,460/5,460` passed; `dotnet build game/IronSkies.Game.csproj`: `0` warnings, `0` errors.
- Full `tools/run_gates.sh` (`GATE PASSED`) + visually inspected Gallery multi-angle exterior & open-cockpit instrument renders.

## Risks and decisions

- Fixed brakeless WW1 main-gear misclassification across `EngineAudio.cs`, `SpitfireAudioMath.cs`, and landing test harnesses by switching `!Braked` checks to `!IsMainLeg`.
- Lowered `FlightAssist.AirRudder` minimum activation speed to `10.0 m/s` (keeping autopilot at `20.0 m/s`) so slow-liftoff WW1 scouts (`16–20 m/s`) retain rudder coordination through liftoff without altering WW2 aircraft.
- Updated `EngineThermalsDamage.cs` rotary oil depletion threshold to `< 0.15` so healthy total-loss castor oil burn does not falsely trigger damaged-oil boundary friction after 100 s, and scaled WW1 airborne spawn cruise factor to `0.70` in `SingleMissionScenarioModel.cs` for realistic ~65% cruise-throttle spawns.

## Remaining work

- None — proceed to [Spec 0177](0177-ww1-entente-nieuport17-sopwith-triplane-and-camel.md) for WW1 Entente Wave 1 (`nieuport-17`, `sopwith-triplane`, `sopwith-camel`) and dedicated WW1 SP adversary pairings in `Main.WorldBuild.cs`.

## Changelog

- 2026-12-31 — Initial spec created under ADR-0072.
- 2026-12-31 — Implemented, visually verified, and gated `fokker-dr1` and `albatros-dva` (49-aircraft fleet); marked `done`.
