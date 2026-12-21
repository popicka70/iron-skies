# ADR-0033: Destructible ground vehicles and articulated trains

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** vehicles, combat, world, rendering, net, art
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic simulation),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0006](0006-floating-origin.md) (floating origin),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0015](0015-open-code-protected-assets.md) (open code, protected art),
  [ADR-0016](0016-destructible-buildings-sync.md) (building vs vehicle weapon rules),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md) (ballistics & payloads),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (`MissionDate` filtering),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) (bridge seating & collapse),
  [ADR-0032](0032-continental-railway-network.md) (continental rail graph & cuts),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) (embarked mobile/flak AAA),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (traffic director & Channel 3),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) (cargo hazard curves),
  [Spec 0057](../specs/0057-realistic-bomb-explosions.md) (blast visuals),
  [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md) (blast acoustics),
  and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) (WW2 bombing systems)

## Context

Low-level tactical ground attack — strafing supply columns, locomotives, fuel tankers, staff cars, and armoured trains — is a core pillar of WW2 combat flight simulation. Currently Iron Skies has destructible static buildings ([ADR-0016](0016-destructible-buildings-sync.md)) and bridges/dams ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)), but zero moving, combat-reactive, destructible ground vehicles or trains.

Unlike generic masonry buildings (bombs and rockets only per owner decision in [ADR-0016](0016-destructible-buildings-sync.md)), soft and lightly armoured mobile targets must respond authentically to aircraft machine guns, autocannons, rockets, and bombs while scaling cleanly to hundreds of active units across single-player, multiplayer, and `--globe` without introducing non-deterministic engine physics (`RigidBody3D`/`VehicleBody3D`).

## Decision

1. **Data-Driven Vehicle & Rolling-Stock Catalog:**
   - Define `game/assets/vehicles/ground_vehicles.json` and `game/assets/vehicles/trains.json`, parsed by engine-free `GroundVehicleCatalog` in `src/IronSkies.FlightModel/Vehicles/` (`System.Text.Json` source-gen, zero runtime reflection).
   - Cover period WW2 archetypes filtered by `MissionDate` ([ADR-0022](0022-continental-multi-runway-airfields.md)) and faction:
     - **Road vehicles:** civilian/staff passenger cars, utility trucks, fuel tankers, prime movers, half-tracks, armoured cars, light/medium/heavy tanks, and mobile SPAA vehicles.
     - **Rail rolling stock:** steam locomotives (freight/express classes), coal tenders, boxcars, passenger coaches, flatbed cargo cars, fuel tank cars, ammunition wagons, flak flatcars, and armoured train cars.
   - Each archetype specifies physical dimensions, mass, max speed/power/braking, directional RHA armour (`front`, `side`, `rear`, `top` in mm), structural HP, cargo hazard class (`None`, `Fuel`, `Ammunition`, `Troops`, `FlakMount`), optional embarked light-AAA mount reference ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), and wreck variant metadata.

2. **Deterministic Constrained Kinematics (`GroundVehicleSim`, `TrainConsistSim`):**
   - Implement pure C# simulation under `src/IronSkies.FlightModel/Vehicles/` using `double` and `DeterministicMath` with zero heap allocations per tick ([ADR-0007](0007-csharp-runtime.md)), running at a nominal `10 Hz` deterministic step derived from the `240 Hz` `simStep` (automatically promoted to `30 Hz` when inside an active strafing, bomb-blast, or derailment window).
   - **Road vehicles:** Traverse arc-length parameter `s` along road edges from [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (`ISRD` v1), conform pitch/roll smoothly to `ITerrainSource.HeightAt` or intact `IWaterSurfaceProvider` bridge decks ([ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md)), maintain deterministic convoy spacing, stop/plunge cleanly at collapsed bridge gaps, and execute tactical evasive responses under air attack (soft trucks/cars brake and scatter `±12–35 m` onto verges; armoured/flak columns close spacing or halt to return fire).
   - **Articulated trains:** Model each `TrainConsist` (`1..24` coupled `RailCar`s) along `RailNetworkGraph` ([ADR-0032](0032-continental-railway-network.md)) with longitudinal locomotive tractive effort, rolling/grade resistance, and continuous air-brake physics (realistic `400–900 m` stopping distance). Seat every car using dual-bogie arc-length queries (`s_front`, `s_rear`) so long coaches track tight curves cleanly without sliding sideways. Drive rhythmic steam-chuff audio cadence and boiler-pressure steam plumes from tractive load; killing a locomotive triggers a dramatic boiler rupture/steam jet and coasting deceleration.
   - **Coupler splits & analytic derailment (`DerailmentSolver`):** When track is cut inside stopping distance ([ADR-0032](0032-continental-railway-network.md)), a bridge collapses beneath the consist, or a mid-train car is destroyed at speed, split the consist deterministically at the severed coupler and resolve seeded jackknife/lateral-slide/rollover tumbling analytically against local terrain slope — **zero Godot `RigidBody3D`**.

3. **Calibrated Multi-Weapon Ballistic & Blast Damage:**
   - Integrate directly with `WeaponSystem` ([ADR-0019](0019-weapons-ballistics-and-payloads.md)) and `StoreSystem` ([ADR-0019](0019-weapons-ballistics-and-payloads.md) / [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)) via `1..3` oriented hitboxes per vehicle/car (`Engine/Boiler`, `Hull/Cargo`, `Turret/AA`).
   - Evaluate projectile penetration using impact obliquity against directional RHA thickness:
     - `7.62–7.92 mm` rifle-calibre AP/ball shreds passenger cars, canvas trucks, wooden coaches, and exposed flak crews, while bouncing harmlessly off armoured hulls.
     - `12.7–20 mm` AP/HEI penetrates locomotive boilers, fuel tanks, half-tracks, and light armoured cars.
     - `30–37 mm` cannon, rockets (`RP-3`, `HVAR`), and bombs destroy heavy tanks, armoured trains, and derail intact rolling stock via blast impulse.
   - Discrete state progression: `Intact` -> `Immobilized` -> `Burning` -> `Wrecked` (permanent blackened hull/derailed carcass for the remainder of the session).
   - Embarked `FlakMount` units delegate firing, suppression, and turret destruction to [ADR-0035](0035-destructible-integrated-aaa-and-radars.md).
   - `Fuel` and `Ammunition` cargo classes reuse [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) `HazardPropertyProfile` curves to emit fuel-tanker BLEVE fireballs and sympathetic ammo-wagon chain cook-offs along adjacent cars.

4. **Instanced Rendering, FX & Protected Art ([ADR-0015](0015-open-code-protected-assets.md)):**
   - Author project-original 3-LOD vehicle/rolling-stock meshes plus distinct burnt/wreck silhouettes via Blender/procedural builders protected under `LICENSE-ASSETS.md` (zero GPL/NC/ND inputs).
   - Batch active vehicles and railcars into per-archetype `MultiMeshInstance3D` pools anchored to `RenderOrigin` ([ADR-0006](0006-floating-origin.md)), targeting `<= 0.5 ms` GPU overhead for `256` road vehicles plus `12` full trains (`~200` cars).
   - Reuse pooled `DetonationFxSystem` / `StructureDamageFx` shaders and `DetonationAudio` ([Spec 0057](../specs/0057-realistic-bomb-explosions.md), [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md)) for dust trails, coal smoke, boiler steam bursts, secondary fires, and explosions.

5. **Authoritative Multiplayer Sync (Channel 3):**
   - Simulation runs solely on the server ([ADR-0004](0004-networking.md)) across flat UTM and `--globe` WGS84 ([ADR-0014](0014-round-earth-world.md)).
   - Replicate compactly via [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) `EntityNetProtocol` on ENet **Channel 3** (types `34..38`): road vehicles serialize `(routeId, s, v, flags)` in `14–22 B`; an entire 20-car train serializes as **one** consist header `(edgeId, s, v, flags)` plus a packed per-car 2-bit damage mask (`< 36 B` total per update), with clients reconstructing every car's dual-bogie curve pose deterministically against the shared `RailNetworkGraph`.

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Godot `VehicleBody3D` / `RigidBody3D` physics** | Breaks cross-platform bit-exact determinism ([ADR-0002](0002-flight-model.md)), couples `IronSkies.FlightModel` to Godot, risks tunnel/jitter explosions on 20-car trains, and wastes CPU/allocations. |
| **Extending [ADR-0016](0016-destructible-buildings-sync.md) bomb/rocket-only restriction to vehicles** | Prevents classic WW2 fighter strafing of trucks, staff cars, locomotives, and unarmoured rolling stock. |
| **Replicating every train wagon as an independent networked entity** | Inflates bandwidth `10–20×` and introduces visible inter-car rubber-banding/detachment gaps during interpolation. |

## Consequences

- Authentic strafing, interdiction, and train-busting missions across Europe and North Africa using realistic armour penetration, locomotive boiler kills, air-braking distances, analytic derailments, and cargo cook-offs.
- Zero per-tick heap allocations and tight CPU/GPU/network budgets (`< 36 B` per 20-car train snapshot on Channel 3; `<= 0.5 ms` GPU instanced draw cost).
- Reuses `RailNetworkGraph` ([ADR-0032](0032-continental-railway-network.md)), `AaaBatteryModel` ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), `HazardPropertyProfile` ([ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)), and `EntityNetProtocol` ([ADR-0036](0036-realtime-multi-domain-ai-traffic.md)) with zero duplication.
- Follow-up work can add animated suspension bounce, locomotive headlight cones at night, and cargo manifest mission scoring on top of the fixed catalog schema.
