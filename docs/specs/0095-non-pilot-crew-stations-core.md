# 0095 — Non-Pilot Crew Stations Core Engine, Controls, Autopilot Handoff, Shared 3D Kit & MP Protocol

**Status:** done
**Updated:** 2026-12-25
**Area:** combat, flight-model, cameras, aircraft art, rendering, audio, input, UI, net, localization

> **Related:** [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0045](../adr/0045-realistic-weapon-fire-visualization-and-ballistics.md),
> [Spec 0061](0061-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [Spec 0069](0069-ground-roll-flight-aids-and-rail-bed.md),
> [Spec 0090](0090-mouse-bombsight-and-gunners.md),
> [Spec 0091](0091-fleet-gun-placement-audit-and-alignment.md),
> downstream aircraft specs [0096](0096-b17g-non-pilot-stations.md)–[0108](0108-unarmed-multicrew-observer-stations.md).

## Goal

Deliver the shared engine-free simulation, Spec 0069 pilot-leave autopilot handoff, first-person 3D crew-station camera/optics/rigid-view pipeline, unified multi-station switching & schematic UI, modular ADR-0015 3D weapon/sight/turret kit, station-aware acoustics/recoil, multiplayer solo crew-hopping protocol, and automated CI checks so that all 14 multi-crew aircraft ([Specs 0096–0108](0096-b17g-non-pilot-stations.md)) plug into one deterministic, photoreal, zero-arcade-crosshair foundation.

## Current state

Measured across all 33 fleet aircraft by the Phase 1 codebase and 37-capture visual audits:

- **Gunner visuals & camera:** `GunnerCameraRig.cs` (`138 / 1,200`) floats the eye `0.58–2.31 m` outside the hull (`ComputeExteriorHullClearance`, placing `28 / 47` eyes ahead of the muzzles in empty air); `AircraftVisual.CockpitView.cs` (`490 / 1,200`) hides hero interiors in `CameraMode.Gunner`/`Bombardier`; `GunnerVisual.cs` (`571 / 1,200`) draws only muzzle flashes & cordite puffs; `47 / 47` mounts have zero animated exterior `Turret_*`/`Gun_*` nodes (only `b24j` translate-only `BallTurretLift`); `GunnerSightOverlay.cs` (`412 / 1,200`) draws an arcade 2D crosshair + bore pip + colliding top-right plaque.
- **Bombardier interiors:** `10 / 10` dedicated bombardier views (`BombardierCameraRig.cs`) are broken (`8 / 10` obstructed 40–100% by uncarved hulls/dummy blocks, `2 / 10` floating primitive `BoxMesh`/`CylinderMesh`/`TorusMesh` shapes). `HasDedicatedBombardierStation` (`Main.Bombing.cs:1009-1016`) misclassifies single-seat `ar234-b2` (`posture = "single-seat-lean"`) as a dedicated crew station.
- **Autopilot handoff:** Neither `Main.PlayerGunner.cs` (`517 / 1,200`) nor `Main.Bombing.cs` (`1,083 / 1,200`) engages `FlightAssist` (`F6`) on leaving the pilot seat; unattended bombers immediately roll/dive.
- **Switching & HUD leaks:** `F7` toggles exit instead of cycling mounts; bottom key legend omits `F7`/`V`/`Ctrl+C`; `Main.InputAndMenu.cs:583` leaks pilot engine gauges (`ENGINES ×4`) and the pilot flight key-bar into Gunner/Bombardier views.
- **Simulation & data bugs:** `GunnerSystem.cs:826-838` `IsWithinArc` silently drops the port half (`-180°..-100°`) of all `14` rear-wrapping `[100..260]` mounts for AI gunners; `ju52-3m` dorsal starts occluded at `az = 0°`; `game/assets/weapons/ammunition.json` has no `20mm-mgff` cartridge/`lw-mgff` belt; `GunnerSystem` lacks powered inertia, hand-held slipstream/G drag, elevation lift cams, drum/pan reload, barrel overheat, and AI ROE/range controls.
- **Audio & MP:** `Main.FrameLoop.cs:204` and `Main.AudioAndMapEditor.cs:139` apply interior attenuation only when `_cameraMode == CameraMode.Cockpit`; `MultiplayerMain` (`1,087 / 1,200`) has zero gunner/bombardier modes.
- **File-size headroom (`tools/check_file_sizes.py`):** Tight files requiring `partial` splits — `Main.PhysicsLoop.cs` (`1,165 / 1,200`, `+35`), `NetProtocol.cs` (`1,801 / 1,833`, `+32`), `NetworkServer.cs` (`1,633 / 1,692`, `+59`), `GunnerSystem.cs` (`1,086 / 1,200`, `+114`), `Main.Bombing.cs` (`1,083 / 1,200`, `+117`), `MultiplayerMain.cs` (`1,087 / 1,200`, `+113`).

## Requirements and constraints

- **Determinism & zero allocation ([ADR-0007](../adr/0007-csharp-runtime.md)):** All new simulation code under `src/IronSkies.FlightModel/` uses `double` and `DeterministicMath` only (`0 B/step` in `GunnerSystem.Step`, `FlightAssist.Apply`, and `CrewManifest` queries).
- **File-size ratchet (`tools/check_file_sizes.py`):** Every new C#/Python file (outside single-asset `tools/blender/**/build_*.py`) stays `<= 1,200` lines; grandfathered files (`NetProtocol.cs`, `NetworkServer.cs`, `AircraftSimulator.cs`) never exceed baseline.
- **Spec 0069 simplicity & owner taste ([owner-preferences.md](../wiki/owner-preferences.md)):** Autopilot flies straight and level and nothing else; zero 2D HUD crosshairs in hero 3D stations; zero arcade enemy radar markers on the schematic; `CockpitCameraShakeEnabled == false` locks camera rigidly with zero recoil jolt; online missions disallow all outside views (`Chase`/`Fly-By`/`Track`/`Top`).
- **ADR-0015 licensing:** C# core, Godot gameplay scripts, and Python validators (`tools/check_crew_stations.py`) are MIT; `tools/blender/gunner_station_kit.py`, shared/aircraft `.glb` assets, and shaders remain Protected (`LICENSE-ASSETS.md`).
- **29-locale & 1:1 HOTAS parity:** Every new `FlightAction` and UI string mirrors across all 29 locale bundles (`tools/check_locales.py`) and `HotasButton` (`game/scripts/Input/HotasInput.cs`).

## Frozen Core Contracts (Shared by Specs 0096–0108)

### 1. Engine-Free Data & State Contracts (`src/IronSkies.FlightModel/Combat/`)

```csharp
public enum CrewStationKind : byte { Pilot = 0, Bombardier = 1, Gunner = 2, Observer = 3 }
public enum GunFeedKind : byte { Belt = 0, Drum = 1 }
public enum GunSightKind : byte {
    RingAndBead = 0, SpiderSight = 1, WeathervaneRing = 2,
    IronPost = 3, ReflectorFixed = 4, ComputingGyro = 5
}
public enum GunnerRoe : byte { FireAtWill = 0, HoldFire = 1 }
public enum GunnerRangeBand : byte { Close = 0, Normal = 1, Long = 2 } // 350 / 650 / 1000 m
public enum AutopilotOrigin : byte { None = 0, ManualF6 = 1, AutoCrewHandoff = 2 }
```

- **Additive `gunners.json` per-mount fields (all optional with safe defaults):** `crewMemberId` (`string`), `feedKind` (`"belt" | "drum"`), `magazineCapacity` (`int`), `reserveMagazines` (`int`), `reloadDurationSec` (`double`), `sightKind` (`string`), `turretKit` (`string?`), `isOpenSlipstream` (`bool`), `startAzimuthDeg` (`double?`), `startElevationDeg` (`double?`), `profileCamMinElDeg` (`double[]?`, 36 azimuth samples every `10°`), `planformNormPos` (`[x, y]`), `slewAccelDegPerSec2` (`double?`).
- **Optional `crew.json` per aircraft:** Declares non-gun non-pilot stations (`Observer` / `Radar` / `CoPilot` / `Astrodome`) and overrides `planformNormPos` / `crewMemberId` linking bombardier and gunner mounts cleanly without duplicating `bombing.json` or `gunners.json`.

### 2. Blender / Godot 3D Node Naming Contract (`*_stations.glb` & `*_lod0.glb`)

Every per-aircraft station builder (`tools/blender/build_<id>_stations.py`) and exterior builder (`tools/blender/build_<id>.py`) follows one canonical hierarchy bound automatically by `AircraftVisual` and `GunnerCameraRig`:

- **Interior (`<id>_stations.glb`, shaded with `cockpit_rigid.gdshaderinc`):**
  - `Station_<id>_Root` — station visibility group (e.g., `Station_top_Root`, `Station_bombardier_Root`, `Station_radar_Root`).
  - `TurretYaw_<id>` -> `TurretPitch_<id>` — live azimuth/elevation pivot hierarchy driven from `GunnerSystem` (`AzimuthDeg`, `ElevationDeg`) with gimbal-safe mount-frame orientation.
  - `BarrelRecoil_<id>_<n>` — axial `-Z` spring-damped recoil slide per barrel (`15–35 mm`).
  - `MagazineDrum_<id>` & `ChargingHandle_<id>` — reload animation targets when `FeedKind == Drum`.
  - `EyeTrack_<id>` & `EyeAds_<id>` — authored first-person camera datums (Tracking vs. Nestle-to-Sight ADS).
  - `SightCombiner_<id>` — collimated 3D reflector/gyro combiner quad (uniform `gyro_lead_rad` & `wingspan_stadia_rad` for `ComputingGyro`).
- **Exterior (`<id>_lod0.glb`):**
  - `ExteriorTurretYaw_<id>` -> `ExteriorTurretPitch_<id>` — articulated exterior turret/gun nodes driven by live `GunnerSystem` angles (preserving `b24j` `BallTurretLift` parent).
  - `ExteriorHideCap_<id>` — exterior dome cap / dummy gunner head / interior blocker hidden **only** while the player occupies `<id>`, leaving exterior wings, engines, props, and tailplane visible.

### 3. Conflict-Free Input & Network Wire Contracts

- **New `FlightAction` / `HotasButton` defaults (verified conflict-free in `FlightInput.cs`; no `Alt` mnemonics, preserves `R = Reset`, `T = Release`):**
  - `CrewStationSchematic` = `Ctrl+C`, `GunnerPrevMount` = `Ctrl+F7`, `GunnerReload` = `Shift+R`, `GunnerRoeCycle` = `Shift+G`, `GunnerRangeCycle` = `Ctrl+G`.
  - Updated `GunnerStation` (`F7`): enters active/first gunner station from Pilot and cycles through stations on multi-gunner aircraft; `F1` always returns directly to Pilot.
- **Multiplayer wire packet (`src/IronSkies.FlightModel/Net/CrewNetProtocol.cs`):** Standalone static encoder/decoder with **`TypeInputGunner = 41`** (first globally free byte after `HazardNetProtocol.TypeStrategicCascadeEvent = 40`; avoids collision with `RailNetProtocol.TypeRailCut = 31` in `NetworkServer.cs:1003`). Carries `StationIdx` (`byte`), quantized body-frame `Azimuth`/`Elevation` (`short`×2), and packed flags (`Trigger`, `Reload`, `Roe`, `RangeBand`) = `<= 12 B`.

## Plan

1. [x] **Engine-free `CrewManifest`, `IsWithinArc` fix & `20mm-mgff` ammo — commit 1:**
   - Add `CrewStationDefinition.cs` / `CrewManifest.cs` (`StationKind`, `RequiresLeavingPilotSeat`, `CrewMemberId`, `PlanformNormPos`, optional `crew.json` loader) and fix `ar234-b2` `single-seat-lean` classification (`RequiresLeavingPilotSeat = false`).
   - Fix `GunnerSystem.IsWithinArc` (`GunnerSystem.cs:826-838`) using wrap-safe `IsWithinMountArc`, add un-occluded `StartAzimuthDeg`/`StartElevationDeg` initialization, and add `20mm-mgff` + `lw-mgff` belt to `game/assets/weapons/ammunition.json`.
   - Unit tests: `CrewManifestTests.cs`, `GunnerArcWrapTests.cs`, `AmmunitionMgFfTests.cs`.
2. [x] **Deterministic gunner kinematics, drum reload, barrel heat & AI ROE — commit 2:**
   - Add zero-alloc partials `GunnerSystem.Kinematics.cs` (powered turret acceleration/damping inertia, hand-held slipstream `qbar` drag & load-factor G degradation, `ProfileCamMinElDeg[]` elevation lift cams), `GunnerSystem.AmmoHeat.cs` (`Belt` vs `Drum` reload + convective airspeed-cooled barrel overheat), and `GunnerSystem.Roe.cs` (`FireAtWill`/`HoldFire`, `Close`/`Normal`/`Long` range bands, `CrewMemberId` casualty propagation).
   - Extend `GunnerDefinition.cs` & `GunnerLoader.cs` with additive JSON schema fields (backward-compatible defaults).
   - Unit tests: `GunnerKinematicsTests.cs`, `GunnerAmmoHeatTests.cs`, `GunnerRoeTests.cs` (including `0 B/step` allocation assertion).
3. [x] **Spec 0069 pilot-leave autopilot handoff — commit 3:**
   - Add `AutopilotOrigin` (`None`, `ManualF6`, `AutoCrewHandoff`) and stick-noise breakout lockout (while away from pilot seat) to `FlightAssistController.cs` / `FlightAssist.cs`.
   - Add persisted `GameSettings.AutoLevelOnCrewStation` (default `true`, exposed in Settings UI) and wire automatic engagement in `Main.PlayerGunner.cs`, `Main.Bombing.cs`, and observer transitions for every `RequiresLeavingPilotSeat == true` station, with Option B smooth stick breakout on returning to `F1`.
   - Add headless verification harness (`--crew-autopilot-test`) and xUnit `CrewAutopilotHandoffTests.cs`.
4. [x] **Two-mode first-person camera, `CockpitRigidView` extension, controls & OpenTrack — commit 4:**
   - Upgrade `GunnerCameraRig.cs` to bind `EyeTrack_<id>` / `EyeAds_<id>` with smooth `0.12 s` `RMB` Nestle-to-Sight ADS, gimbal-safe mount-frame basis (ball-turret `-90°` safe), `MMB` free-look, `b24j` `BallTurretLift` height sync, and zero-conflict OpenTrack decoupling (local look in Tracking, `±2.5 cm` clamped eye-box parallax in ADS).
   - Extend `CockpitRigidView.cs` to `CameraMode.Gunner`, `CameraMode.Bombardier`, and `CameraMode.Observer`.
   - Wire `F7` cycling, `F1` instant Pilot return, `Ctrl+C`, `Ctrl+F7`, `Shift+R`, `Shift+G`, `Ctrl+G`, and `1–0` direct jump in `FlightInput.cs`, `HotasInput.cs`, `Main.PlayerGunner.cs`, and `Main.InputAndMenu.cs`.
5. [x] **Crew Station Schematic UI, 2D crosshair retirement, HUD hygiene & 29 locales — commit 5:**
   - Build zero-alloc `CrewStationSchematicOverlay.cs` (`Ctrl+C` + `3.5 s` auto-flash on switch, bottom-right procedural top-down bomber silhouette, numbered clickable nodes `1–0`, live crew health/ammo/AI firing pulse, zero enemy radar).
   - Retire `GunnerSightOverlay`'s 2D reticle/bore pip in hero 3D stations (fallback only when no hero station GLB exists); move status plaque clear of `BombingHudStrip`; suppress pilot engine gauges (`ENGINES ×4`) and pilot key-bar outside `CameraMode.Cockpit`; update bottom key legend.
   - Mirror all new `input.action.*` and `crew.*` strings across all `29` locale JSONs (`tools/check_locales.py`).
6. [x] **Shared ADR-0015 3D weapon/sight/turret kit & `AircraftVisual` crew-station driver — commit 6:**
   - Author `tools/blender/gunner_station_kit.py` generating the `7` weapon families, `6` physical/collimated sight families (including real angular-rate `ComputingGyro` Sperry K-3/K-4 shader uniforms), and `9` parameterized powered turret enclosure kits (Protected art, ADR-0015).
   - Add `AircraftVisual.CrewStations.cs` (`partial`): load/prewarm `<id>_stations.glb`, implement `SetActiveCrewStation(string?)` (hiding only `ExteriorHideCap_<id>` and `ExteriorTurretYaw/Pitch_<id>` while preserving exterior wings/props/tailplane and disabling pilot `HullLiner` in independent stations), animate interior `TurretYaw`/`TurretPitch`/`BarrelRecoil`/`MagazineDrum`/`SightCombiner` and exterior `ExteriorTurretYaw`/`ExteriorTurretPitch` from live `GunnerSystem` state.
   - Author `tools/check_crew_stations.py` CI gate verifying canonical node contracts, `EyeTrack`/`EyeAds` unobstructed sightlines, non-occluded spawn azimuths, and `gunners.json` / `crew.json` / GLB consistency; wire into `tools/run_gates.sh` (`python` tier with `--require-all`).
7. [x] **Station-aware audio, weather attenuation & recoil feedback — commit 7:**
   - Route `Main.FrameLoop.cs` (`_weatherVisual.Update`) and `Main.AudioAndMapEditor.cs` (`_audio.UpdateFrom`) through station interior/open-slipstream metadata rather than `CameraMode.Cockpit` alone.
   - Extend `EngineAudio.cs` / `SpitfireAudioMath` (zero-alloc) with station proximity/pan, open-slipstream wind roar, breech clatter, spent brass clinks, powered turret motor hum, diegetic interrupter solenoid dead-click, and drum-reload/bolt-rack cues; gate camera recoil strictly on `GameSettings.CockpitCameraShakeEnabled`.
8. [x] **Multiplayer solo crew-hopping (`CrewNetProtocol.cs`, `TypeInputGunner = 41`) — commit 8:**
   - Add engine-free `src/IronSkies.FlightModel/Net/CrewNetProtocol.cs` (`TypeInputGunner = 41`), `game/scripts/Net/NetworkServer.Crew.cs`, and `game/scripts/MultiplayerMain.Crew.cs`.
   - Enable interior `Bombardier`, `Gunner`, and `Observer` stations in `MultiplayerMain` while strictly preserving the online no-outside-views lock (`Chase`/`Fly-By`/`Top` remain blocked).
   - Add `CrewNetProtocolTests.cs` and extend `./tools/net_smoke_test.sh` coverage.
9. [x] **Golden re-pin, E2E verification, wiki delta & full gate sweep — commit 9:**
   - Re-verified and re-pinned `--gunner-test` deterministic golden (`rounds=682 hits=0 deterministic`) across ADR-0046/0047; expanded `--crew-station-test` across all 14 multi-crew aircraft (`74` stations, `351` shots) + `ar234-b2` pilot-only.
   - Updated `docs/wiki/camera-and-hud.md`, `docs/wiki/cockpits-and-optics.md`, `docs/wiki/pitfalls-and-gotchas.md`, and `docs/assets-and-licensing.md` (all 26 Protected ADR-0015 fleet station assets); verified `26/26` Round 2 live GPU visual QA PASS (`0` blockers, `0` majors) and full `./tools/run_gates.sh`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_gun_placement.py
python3 tools/check_crew_stations.py
python3 tools/check_locales.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
python3 tools/check_takeoffs.py
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --gunner-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --flight-assist-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --bombing-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --crew-autopilot-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --crew-station-test
./tools/net_smoke_test.sh 7801
./tools/run_gates.sh
```

Required quantitative acceptance criteria:
- **Zero-alloc determinism:** `0 B/step` in `GunnerSystem.Step` and `FlightAssist.Apply`; `0` GCs in `--only alloc` soak.
- **Autopilot handoff:** Entering any `RequiresLeavingPilotSeat == true` station while airborne holds altitude within `<= 1.0 m` and bank within `<= 2.0°` over `60 s` even with `15%` synthetic joystick noise; returning via `F1` hands back smoothly on `>20%` stick deflection; `ar234-b2` never triggers non-pilot handoff.
- **Visual & optics bar:** Zero 2D crosshairs in hero stations; zero camera-ahead-of-muzzle eyes; gimbal-safe ball turret at `-90°` pitch with zero flip; zero float32 jitter at `--spawn-east 7000 --spawn-north 7000`; `0` pilot engine gauges or pilot key-bars visible in Gunner/Bombardier views.
- **Non-regression:** All `33 / 33` takeoff goldens bit-identical; `net_smoke_test.sh` and online no-outside-views lock remain green.

## Risks and decisions

- All architectural trade-offs (retiring 2D crosshairs, Option B smooth breakout on `F1`, pure Spec 0069 straight-and-level without gunner-seat rudder steering, immediate gun grab + `RMB` ADS, real 3D gyro Sperry K-3/K-4 sights, dual-role `CrewMemberId` lockout, modular kit vs bespoke GLBs, and `TypeInputGunner = 41`) are locked in [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md).
- **`--gunner-test` golden shift:** Fixing `GunnerSystem.IsWithinArc` enables the port half of rear-wrapping arcs for AI gunners, changing the pinned `rounds=1248 hits=2` golden in `Main.TestGunnerAndFormation.cs`; Commit 1/9 must inspect trajectory logs and explicitly re-pin the deterministic count.
- **Tight file-size caps:** `Main.PhysicsLoop.cs` (`+35`), `NetProtocol.cs` (`+32`), and `NetworkServer.cs` (`+59`) must receive `<= 10`-line hookups only, keeping all new code in dedicated `partial` files (`<= 1,200` lines each).
- **Sequencing:** Specs [0096](0096-b17g-non-pilot-stations.md)–[0108](0108-unarmed-multicrew-observer-stations.md) depend on Steps 1–6 of this spec; once Step 6 lands, all 13 aircraft specs can execute in parallel worktrees with zero file overlap.

## Remaining work

- None (all 9 core steps and all 14 multi-crew aircraft Specs [0096](0096-b17g-non-pilot-stations.md)–[0108](0108-unarmed-multicrew-observer-stations.md) completed and verified). Low-priority cosmetic polish noted during Round 2 live GPU QA (`26/26 PASS`): widen rectangular interior USAAF waist-panel flanges slightly to seal thin peripheral sky slivers at extreme left/right frame edges, and trim one upper-left angled exterior rib corner on `b26b` waist.

## Changelog

- 2026-12-25 — `feature/0095-non-pilot-stations-docs` — Proposed core specification aligned with [ADR-0046](../adr/0046-non-pilot-crew-stations-architecture.md) and Phase 1 fleet audits.
- 2026-12-25 — `feature/0096-0108-fleet-stations` — Completed Steps 1–9 (`CrewManifest`, Spec 0069 `AutoCrewHandoff`, `GunnerSystem` kinematics/reload/heat/ROE, `CockpitRigidView` stations, `CrewStationSchematicOverlay`, `gunner_station_kit.py`, `AircraftVisual.CrewStations.cs`, `CrewStationAudio`, MP `TypeInputGunner = 41`, 29-locale parity, `4,043/4,043` unit tests, `--crew-autopilot-test` `3/3`, `--crew-station-test` `14/14` + `ar234-b2`, `--gunner-test` `rounds=682 hits=0 deterministic`, Round 2 live GPU QA `26/26 PASS`); marked **done**.
