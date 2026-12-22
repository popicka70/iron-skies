# 0063 — Destructible ground vehicles and articulated trains

**Status:** active
**Updated:** 2026-12-22
**Area:** vehicles, combat, world, rendering, net, art

## Goal

Deliver deterministic, zero-allocation, engine-free simulation, ballistic/blast damage,
analytic derailment, JSON catalogs, and procedural `MultiMeshInstance3D` renderers for WW2
ground vehicles and articulated steam/armoured trains riding the connected rail network
([Spec 0062](0062-continental-railway-network.md)). Strafing soft columns, puncturing
locomotive boilers, air-braking/derailing consists at cut rails or collapsed bridges, and
triggering fuel/ammo cook-offs work identically across single-player, authoritative
multiplayer, flat UTM, and `--globe` modes with zero `RigidBody3D`. Implements
[ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md).

## Current state

- Static buildings ([ADR-0016](../adr/0016-destructible-buildings-sync.md)) and multi-section
  bridges/dams ([ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md)) are
  destructible, but zero mobile ground vehicles or trains exist.
- `WeaponSystem` (`src/IronSkies.FlightModel/Combat/WeaponSystem.cs`), `BallisticHitResolver`
  (`src/IronSkies.FlightModel/Combat/BallisticHitResolver.cs`), and `StoreSystem`
  (`src/IronSkies.FlightModel/Combat/StoreSystem.cs`) already define `AmmunitionKind`,
  `ProjectileImpactEvent`, and `DetonationEvent` using `double` and `DeterministicMath`.
- `MissionDate` (`src/IronSkies.FlightModel/World/MissionDate.cs`), `IGroundSurface`
  (`src/IronSkies.FlightModel/Aircraft/GroundSurface.cs`), `IWaterSurfaceProvider`
  (`src/IronSkies.FlightModel/World/BridgeGeometry.cs`), and `RenderOrigin`
  (`game/scripts/World/RenderOrigin.cs`) are ready for direct reuse.

## Requirements and constraints

- **Engine-free determinism & zero allocation:** All files under
  `src/IronSkies.FlightModel/Vehicles/` use only `double`, `DeterministicMath`, and
  `DeterministicRandom` (SplitMix64) — zero `System.Math` transcendentals, zero `float`, zero
  LINQ/closures in step loops, zero per-tick allocations, and **zero Godot `RigidBody3D` /
  `VehicleBody3D`**.
- **Catalog loading:** `System.Text.Json` source generation (`[JsonSerializable]`, zero runtime
  reflection) reads `game/assets/vehicles/ground_vehicles.json` and
  `game/assets/vehicles/trains.json`, filtered by `MissionDate` and faction.
- **Step cadence:** Nominal `10 Hz` deterministic step driven from the `240 Hz` `simStep`
  (24 sub-ticks); automatically promoted to `30 Hz` (8 sub-ticks) while an entity is inside an
  active strafing, blast, or derailment window.
- **Rendering & licensing:** Procedural 3-LOD meshes + distinct burnt/derailed silhouettes in
  per-archetype `MultiMeshInstance3D` pools anchored to `RenderOrigin`
  ([ADR-0006](../adr/0006-floating-origin.md)), targeting `<= 0.5 ms` GPU overhead for `256`
  road vehicles plus `12` full trains (`~200` cars). All procedural assets are project-original
  under `LICENSE-ASSETS.md` ([ADR-0015](../adr/0015-open-code-protected-assets.md)).
- **Network compatibility:** Consist/vehicle replication flows through Channel 3
  `EntityNetProtocol` owned by [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)
  (`road`: `14–22 B`; 20-car `train`: `< 36 B` header + packed 2-bit per-car damage mask).
  This lane does **not** touch `NetProtocol.cs`, `NetworkServer.cs`, or `DestructionNetProtocol.cs`.
- **File size:** Every new C# file stays `<= 1,200` lines (`tools/check_file_sizes.py`).

### JSON schema: `ground_vehicles.json` and `trains.json`

Top-level object:
- `schemaVersion`: `1`
- `archetypes`: array of objects:
  - `id` (string), `name` (string), `domain` (`"Road" | "Rail"`), `category` (string:
    `"CivilianCar" | "StaffCar" | "UtilityTruck" | "FuelTanker" | "PrimeMover" | "HalfTrack" |
    "ArmoredCar" | "LightTank" | "MediumTank" | "HeavyTank" | "Spaa" | "SteamLocomotive" |
    "Tender" | "Boxcar" | "PassengerCoach" | "Flatbed" | "FuelTankCar" | "AmmoWagon" |
    "FlakFlatcar" | "ArmoredLocomotive" | "ArmoredGunCar"`), `faction` (`"Axis" | "Allies" |
    "Neutral"`), `activeFrom` (`"YYYY-MM-DD"`), `activeTo` (`"YYYY-MM-DD"`).
  - Kinematics: `lengthM`, `widthM`, `heightM`, `massKg`, `maxSpeedMs`, `powerKw`,
    `maxAccelMs2`, `maxBrakeDecelMs2` (rail adds `tractiveEffortN`, `airBrakeDecelMs2`,
    `bogieHalfWheelbaseM`, `couplerGapM`, `gaugeMm`).
  - Armour & HP: `armor` `{ frontMm, sideMm, rearMm, topMm }`, `structuralHp`, `engineHp`,
    `wreckVariant` (string).
  - Cargo / hazard / AAA hooks: `cargoHazard` (`"None" | "Fuel" | "Ammunition" | "Troops" |
    "FlakMount"`), optional `aaaMountId` (kebab-case canonical IDs from
    [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md), e.g. `flakvierling-20mm`,
    `flak-38-20mm`, `m45-quadmount`), optional `hazardProfile` `{ hazardProfileId, equivalentTntKg,
    bleveDelayMinS, bleveDelayMaxS, cookoffRadiusM, smokePlumeKind, allowCannonIncendiary }`
    using kebab-case IDs (`fuel-depot`, `ammo-depot`) matching
    [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md).
  - Hitboxes (`1..3`): `{ zone: "EngineOrBoiler" | "HullOrCargo" | "TurretOrAa",
    centerX, centerY, centerZ, halfX, halfY, halfZ, armorScale }`.

### Damage, physics & derailment invariants

1. **Directional RHA obliquity penetration:** `effectiveRha = zoneRhaMm / max(0.25, |cosTheta|)`.
   Oblique ricochet occurs when `|cosTheta| < 0.309` (`72°`) and `zoneRhaMm >= 3.0`.
   - `7.62–7.92 mm`: shreds canvas/wood/troops/exposed flak crews; bounces off armoured hulls.
   - `12.7–20 mm` AP/HEI: penetrates locomotive boilers, fuel tanks, half-tracks, light armour.
   - `30–37 mm`, rockets (`RP-3`, `HVAR`), bombs: destroys heavy tanks, armoured trains, and
     imparts blast derailment impulse to rolling stock.
2. **State machine:** `Intact (0) -> Immobilized (1) -> Burning (2) -> Wrecked (3)`.
3. **Train longitudinal physics:** `F_net = F_tractive - F_roll - F_grade - F_airBrake`
   with continuous air-brake deceleration tuned so mainline trains (`16–28 m/s`) stop in
   `400–900 m`. Dual-bogie sampling (`s +/- bogieHalfWheelbaseM`) seats every car cleanly on
   curves. Boiler rupture kills tractive effort, emits a steam jet event, and coasts to halt.
4. **Blockage & derailment:** Track cut or collapsed bridge `>= 600 m` ahead triggers emergency
   air braking; severance inside stopping distance, bridge collapse under consist, or mid-train
   destruction at speed splits the consist deterministically at the severed coupler and runs
   `DerailmentSolver` (analytic lateral slide, jackknife yaw, terrain-slope rollover).
5. **Road evasion:** Soft trucks/cars brake and scatter `+-12..35 m` laterally onto verges under
   air attack; armoured/flak columns close spacing or halt to return fire; collapsed bridges halt
   or plunge vehicles based on stopping distance.

### Owned files

- `game/assets/vehicles/ground_vehicles.json`
- `game/assets/vehicles/trains.json`
- `src/IronSkies.FlightModel/Vehicles/GroundVehicleTypes.cs`
- `src/IronSkies.FlightModel/Vehicles/GroundVehicleCatalog.cs`
- `src/IronSkies.FlightModel/Vehicles/GroundVehicleDamage.cs`
- `src/IronSkies.FlightModel/Vehicles/GroundVehicleSim.cs`
- `src/IronSkies.FlightModel/Vehicles/TrainConsistSim.cs`
- `src/IronSkies.FlightModel/Vehicles/DerailmentSolver.cs`
- `game/scripts/World/GroundVehicleRenderer.cs`
- `game/scripts/World/TrainRenderer.cs`
- `tests/IronSkies.FlightModel.Tests/GroundVehicleAndTrainTests.cs`

## Plan

1. [x] Draft Spec 0063 aligned with accepted [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md).
2. [x] Author `game/assets/vehicles/ground_vehicles.json` and `game/assets/vehicles/trains.json` covering all road and rolling-stock classes with `MissionDate`, armour, hazard profiles, and `aaaMountId` hooks.
3. [x] Implement engine-free `GroundVehicleTypes.cs`, `GroundVehicleCatalog.cs` (source-gen JSON), and `GroundVehicleDamage.cs` (directional RHA, state progression, fuel/ammo hazard events, boiler rupture).
4. [x] Implement `GroundVehicleSim.cs` (arc-length road traversal, convoy spacing, attack scatter/halt, bridge collapse handling), `DerailmentSolver.cs` (coupler split + analytic jackknife/rollover), and `TrainConsistSim.cs` (`1..24` cars, dual-bogie seating, tractive/grade/air-brake `400–900 m` stopping, steam chuff/boiler kill).
5. [x] Implement `GroundVehicleRenderer.cs` and `TrainRenderer.cs` (procedural 3-LOD `MultiMeshInstance3D` pools anchored to `RenderOrigin`, burnt/derailed variants).
6. [x] Implement `tests/IronSkies.FlightModel.Tests/GroundVehicleAndTrainTests.cs` and run all checks.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter GroundVehicleAndTrainTests
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: directional RHA penetration matrix verified, `400–900 m` air-braking stopping range,
boiler rupture + steam jet event, coupler split + analytic derailment, fuel/ammo sympathetic
hazard events, bit-for-bit determinism across repeated runs, and `0 B/tick` steady-state
allocations.

## Risks and decisions

- **Self-contained hazard/AAA metadata:** To avoid compile-time coupling to unmerged sibling
  lanes, `hazardProfile` and `aaaMountId` are modeled cleanly as value structs/IDs matching
  [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md) and
  [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md) so Wave 2
  integration wires events directly without refactoring catalogs or solvers.
- **No `RigidBody3D`:** Analytic slope-aware jackknife/rollover guarantees cross-platform
  bit-exact determinism and eliminates 20-car joint jitter/tunneling.
- **Adaptive `10 Hz` / `30 Hz` stepping:** Saves CPU across `256+` background vehicles while
  keeping strafing, blast, and derailment motion smooth.
- **Deferred follow-ups:** Articulated suspension bounce, locomotive night headlights, cargo
  manifest mission scoring, and full Blender 4K PBR hero mesh replacements.

## Remaining work

- Wave 2 wiring into `Main*.cs`, `NetworkServer.cs`, `EntityNetProtocol` (`ISRD` v1 road graph
  from [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)), `DetonationFxSystem`, and
  `DetonationAudio`.

## Changelog

- 2026-12-22 — Authored 16 ground-vehicle GLBs, GLB `GroundVehicleRenderer` & promo video polish — Added 16 colour-only PBR GLBs under `game/assets/vehicles/ground/` (3.2 MB total; 4 forensically vetted CC BY 4.0 adaptations via `adapt_ccby_ground.py` + 12 original ADR-0015 procedural vehicles via `build_ww2_ground_vehicles.py`, logging 7 excluded downloads in `art/reference-models/README.md`), wired `modelPath` for all 16 `ground_vehicles.json` archetypes, added `GroundVehicleRenderer.ModelLoader.cs` (`SrgbToLinear()` vertex colours, `--globe` tangent frames, 3D wrecks up to `1200 m`), smoothed `TrainRenderer` coal-steam plume & sculpted `RailDamageVisual` track-cut craters, and regenerated 1080p60 showcase clips `02-railway-train-busting` and `03-ground-convoy-interdiction` (plus rolling train traffic clips `04`/`05`).
- 2026-12-21 — Authored train GLBs, `--globe` framing & FR/EN live rail traffic — Added 10 colour-only PBR GLBs under `game/assets/vehicles/trains/` (2.61 MB total; 5 clean CC BY 4.0 adaptations via `adapt_ccby_trains.py` + 5 original ADR-0015 procedural rolling stock via `build_ww2_rolling_stock.py` replacing 4 excluded train downloads), wired `VehicleArchetype.ModelPath` across all 13 `trains.json` archetypes (incl. `shunter_steam`), added `IsParked` (zero-drift destructible station idling) & zero-alloc `LoopShuttle` turnaround in `TrainConsistSim`, built `TrainRenderer.ModelLoader.cs` + `--globe` tangent frames + `elevM + 0.62` railhead seating + idling steam wisps vs moving coal smoke, and wired real-time FR/EN moving + parked station train traffic in `Main.LivingWorld.Trains.cs` and showcase modes (`france-trains`, `england-trains`, `station-idling`).
- 2026-12-21 — Wave 2 runtime-wiring — Wired `GroundVehicleSim`/`TrainConsistSim` + renderers into `Main.LivingWorld.cs` (detonation blast forwarding, `--living-world-test`) and replaced hardcoded `CarCount=20` in `EntityInterestScheduler` with live `TrainConsist.CarCount` lookup. Continental `ISRD`/`ISRN` `.pck` baking and GPU showcase captures remain deferred.
- 2026-12-21 — impl — Implemented catalogs (with canonical kebab-case AAA/hazard IDs), engine-free solvers/simulators, procedural 3-LOD renderers, and unit tests.
- 2026-12-21 — initial draft — Authored Spec 0063 implementing accepted [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md).
