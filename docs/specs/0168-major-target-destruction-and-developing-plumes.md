# 0168 — Major Target Destruction, Developing Wind-Advected Plumes, Fuel Trains & Ammo Depots

**Status:** done
**Updated:** 2026-12-30
**Area:** combat, world, rendering, shaders, mission, multiplayer, vehicles, tools, docs

> **Related:** [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
> [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md),
> [ADR-0063](../adr/0063-online-server-gameplay-content.md),
> [Spec 0066](0066-strategic-property-buildings-and-hazard-destruction.md),
> [Spec 0088](0088-photoreal-explosions-shockwaves-and-animated-destruction.md),
> [Spec 0169](0169-ww2-european-and-romanian-refineries-plan.md) (WW2 Romanian & European Refineries plan).

## Goal

Upgrade major strategic target destruction (oil refineries, ammunition depots, and fuel/munition trains) from static looping smoke columns into physically developing, wind-advected fire-and-smoke spectacles visible from tens of kilometers (`<= 60 km`), add destructible ammunition depots and major targets across single-player and all online operations with full multiplayer visual parity, and verify the end-to-end explosion, fire, changing-distance pullback, and long-distance smoke development in a rendered showcase video.

## Current state

- [Spec 0066](0066-strategic-property-buildings-and-hazard-destruction.md) shipped `StrategicHazardResolver`, `HazardPropertyCatalog` (12 profiles), `strategic_facilities.json` (14 complexes), `StrategicFacilityKit`, `StrategicPlumeRenderer`, and Channel 2 `HazardNetProtocol` (`39`/`40`).
- **Visual & physics gaps:**
  - `StrategicPlumeRenderer` renders only 16 puffs per plume on a fixed looping phase conveyor (`age = (k/16 + phase/16) % 1`), popping instantaneously to full height instead of developing from `0 m` over time and streaming kilometers downwind. It lacks Spec 0088 6-way/flow atlas bindings, ADR-0040 aerial perspective (`atmo_air_lit`), raging multi-tongue base fires (`structure_fire.gdshader`), and fire illumination, and updates at 20 Hz instead of native frame rate.
  - `TrainConsistSim.DrainHazardEvents` and `GroundVehicleSim.DrainHazardEvents` are never drained at runtime, and `RailConsistTemplates` lacks dedicated fuel-train and munitions-train consists.
  - Cannon incendiary strafing (`ApplyCannonHit`) is not forwarded from `WeaponSystem` to `StrategicHazardResolver`.
  - `MultiplayerMain.LivingWorld.cs` decodes `HazardNetProtocol` packets but never instantiates or renders `StrategicFacilityKit` or `StrategicPlumeRenderer`, and `NetworkServer.LivingWorld.cs` never sends initial burning/damaged facility state to late-joining peers.
  - Single-player missions (`game/assets/missions/*.json`) only spawn small `StrikeTruck` clusters without real strategic ammo depots, fuel trains, or refineries; several online operations (e.g. `caen-scramble-1944` and Allied sectors in Normandy/Channel/Ruhr/Ardennes/Alamein/Kursk) lack dedicated ammo depots.

## Requirements and constraints

- **Engine-free & zero-alloc (`ADR-0001`, `ADR-0007`):** Plume physics (`StrategicPlumeSimulation`) lives in `src/IronSkies.FlightModel/Combat/` using `double` and `DeterministicMath` with fixed-size value-struct buffers (`0 B/tick` steady-state, bit-deterministic).
- **Visible from tens of kilometers & dynamically developing:** Plumes start at `0 m` on ignition, rise via buoyant thermal updrafts to capping equilibrium (`1.2–3.0 km`), bend and shear with altitude-dependent wind (`U(z)` + Ekman turning) to trail kilometers downwind, blend into `PhysicalAtmosphere` aerial perspective (`atmo_air_lit`), and remain readable out to `60 km` in both flat and `--globe` modes.
- **Zero regressions:** Existing `ISST v2` structure packs, `NetProtocol.cs` caps, `tools/check_file_sizes.py` (`<= 1,200` lines), `tools/check_online_operations.py`, and `--living-world-test` remain green.
- **Outbound art protection (`ADR-0015`):** All procedural meshes, shaders, and visual showcase assets remain project-original (`LICENSE-ASSETS.md`).

## Plan

1. [x] Write Specs `0168` and `0169` (WW2 Romanian & European Refineries plan), index in `docs/specs/README.md` and `docs/ROADMAP.md`.
2. [x] Implement engine-free `StrategicPlumeSimulation.cs` (Lagrangian developing wind-advected parcels, wind shear, fire intensity/surges, warm-start for late-joining MP peers) and extend `StrategicHazardResolver` (`ElapsedSeconds`, `FireRadiusM`, `TryApplyWeaponSegmentHit`).
3. [x] Upgrade `smoke_plume.gdshader` (opt-in `apply_aerial_perspective` via `atmosphere.gdshaderinc` with dense-soot contrast preservation), `StrategicPlumeRenderer.cs` (60 km smoke / 28 km fire range, 60–160 FPS updates, Spec 0088 6-way/flow atlases, `structure_fire.gdshader` raging ground/tank fires + omni-lights, `RenderingServer.MultimeshSetBuffer`), and `StrategicFacilityKit.cs` (revetted magazines, tank berms, distillation stacks, `landmark_zone` overlays).
4. [x] Wire Fuel Trains & Munitions Trains (`RailConsistTemplates`, `Main.LivingWorld.StrategicTargets.cs` draining `TrainConsistSim`/`GroundVehicleSim` hazard events into `DetonationFxSystem` + `StrategicPlumeSimulation`, and cannon incendiary strafing into `StrategicHazardResolver`).
5. [x] Add dedicated Ammo Depots (plus Ploiești Astra Română & Concordia Vega strategic hazard overlays) to `strategic_facilities.json` (`28` complexes total), wire Ammo Depots into all 12 online operations (`game/assets/online_operations/*.json`) and single-player missions (`game/assets/missions/*.json` — 13 total incl. `11-cherbourg-ammo-depot`, `12-normandy-fuel-train`, `13-gelsenkirchen-refinery-raid` + `ScriptedMissionCatalog.cs`), and add full MP client/server visual & late-join parity (`MultiplayerMain.StrategicTargets.cs`, `NetworkServer.LivingWorld.cs`).
6. [x] Add unit & zero-alloc tests (`StrategicPlumeSimulationTests.cs`, extended `StrategicHazardTests.cs` & `ScriptedMissionTests.cs`), run full `tools/run_gates.sh`, and verify online operations + MP smoke/destruction tests.
7. [x] Build `Main.LivingWorldShowcase.MajorTargets.cs` & `tools/render_major_target_demo.py`, capture the 1080p60 demo video (`build/youtube-clips/major-target-destruction-demo.mp4`, `88.02 s`, `1920x1080@60`, stereo AAC audio), and visually inspect contact sheets and key frames.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~StrategicPlume|FullyQualifiedName~StrategicHazard|FullyQualifiedName~ScriptedMission"
dotnet build game/IronSkies.Game.csproj
python3 tools/check_online_operations.py
python3 tools/check_file_sizes.py
python3 tools/check_docs.py
python3 tools/check_licenses.py
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --living-world-test
./tools/run_gates.sh --changed origin/main
```

Visual acceptance: rendered 1080p60 MP4 demo video (`build/youtube-clips/major-target-destruction-demo.mp4`) inspected via contact sheets and key frames confirming explosion, raging fires, developing wind-carried smoke cloud from close/changing distance and from >20 km long distance.

## Risks and decisions

- **Aerial perspective on unshaded smoke (`smoke_plume.gdshader`):** Kept opt-in via `apply_aerial_perspective` (enabled on `StrategicPlumeRenderer`, off by default) so existing `DetonationFxSystem` and `StructureDamageFx` snapshots remain unchanged.
- **File-size caps (`tools/check_file_sizes.py`):** New SP/MP wiring lives in clean partial files (`Main.LivingWorld.StrategicTargets.cs`, `Main.LivingWorldShowcase.MajorTargets.cs`, `MultiplayerMain.StrategicTargets.cs`) so `Main.LivingWorld.cs` (`1,183` lines) stays strictly `<= 1,200` lines.

## Remaining work

- None for Spec 0168. Follow-on WW2 Romanian Ploiești & European refinery expansion is tracked in [Spec 0169](0169-ww2-european-and-romanian-refineries-plan.md).

## Changelog

- 2026-12-30 — initial spec — Created Spec 0168 for major target destruction, developing 60 km wind-advected fire/smoke plumes, fuel trains, and SP/MP ammo depots.
- 2026-12-30 — complete — Shipped `StrategicPlumeSimulation` (`0 B/tick`, bit-deterministic), upgraded `smoke_plume.gdshader` + `StrategicPlumeRenderer` (`60 km` smoke, `28 km` fire, 6-way/flow atlases, `atmo_air_lit` dense-soot blending), `StrategicFacilityKit` magazines/stacks/`landmark_zone`, fuel-train hazard draining + cannon strafing, `28` strategic complexes (`13` ammo/bomb depots + Ploiești Astra Română/Concordia Vega overlays), all `12` online operations & `13` SP missions, full MP client/server late-join parity, and verified 1080p60 3-chapter demo video (`build/youtube-clips/major-target-destruction-demo.mp4`).
