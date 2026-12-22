# 0064 — Destructible Maritime Vessels & Submarines

**Status:** active (Phase 2 core & renderer complete; Wave 2 wiring pending)
**Updated:** 2026-12-21
**Area:** vehicles, maritime, combat, water, rendering, net, art

> **Related:** [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md),
> [ADR-0001](../adr/0001-engine-and-language.md),
> [ADR-0002](../adr/0002-flight-model.md),
> [ADR-0004](../adr/0004-networking.md),
> [ADR-0006](../adr/0006-floating-origin.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md),
> [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [Spec 0014](0014-water-and-rivers.md),
> [Spec 0057](0057-realistic-bomb-explosions.md),
> [Spec 0059](0059-realistic-bomb-blast-acoustics.md).

## Goal

Deliver deterministic, engine-free, destructible maritime vessels and submarines across rivers, canals, harbours, fjords, and open seas: data-driven WW2 archetypes filtered by `MissionDate` and faction, navigable-water keel/depth gating, analytical weather-swell kinematics and Kelvin wake parameters, compartmentalized armour/flooding damage with underwater near-miss mining shock and progressive sinking, timed submarine crash-dives (`25–45 s`), oil slicks, hazard detonation event outputs, unified Godot water querying, and `RenderOrigin`-anchored instanced procedural rendering under `<= 0.5 ms` GPU.

## Current state

- **Water & bathymetry foundation:** `WaterMask` (`src/IronSkies.FlightModel/World/WaterMask.cs`), `WaterMaskLoader` / `FarWaterMask` / `WaterwayData` (`game/scripts/World/`), `CarvedTerrain` implementing `IWaterSurfaceProvider`, and NOAA ETOPO1 continental bathymetry fallback (nominal MSL, PD).
- **Ordnance & impact mediums:** `StoreDefinition` (`src/IronSkies.FlightModel/Combat/StoreDefinition.cs`) carries `ImpactMediumKind.Water`, `ExplosiveMassKg`, `DamageRadiusM`, `WarheadClass`, `ExplosiveFiller`, and `SkipCapable`; `AmmunitionDefinition` carries `PenetrationMmRha`; `DetonationFxModel` scales water plumes via Hopkinson–Cranz.
- **Missing today:** No `src/IronSkies.FlightModel/Vehicles/` maritime types, no `game/assets/vehicles/vessels.json`, no unified `INavigableWaterQuery` implementation in Godot, and no procedural `MultiMeshInstance3D` vessel/wake/turret renderer.
- **Owned files (exclusive lane slice):**
  - `docs/specs/0064-destructible-maritime-vessels-and-submarines.md`
  - `src/IronSkies.FlightModel/Vehicles/INavigableWaterQuery.cs`
  - `src/IronSkies.FlightModel/Vehicles/MaritimeVesselCatalog.cs`
  - `src/IronSkies.FlightModel/Vehicles/MaritimeVesselSim.cs`
  - `src/IronSkies.FlightModel/Vehicles/MaritimeDamageModel.cs`
  - `game/assets/vehicles/vessels.json`
  - `game/scripts/World/NavigableWaterQuery.cs`
  - `game/scripts/World/MaritimeVesselRenderer.cs`
  - `tests/IronSkies.FlightModel.Tests/MaritimeVesselTests.cs`

## Requirements and constraints

- **Engine-free deterministic core (`ADR-0001`, `ADR-0002`, `ADR-0007`):** Everything under `src/IronSkies.FlightModel/Vehicles/` uses strictly `double`, `Vec3`, `Quat`, `DeterministicMath`, and `DeterministicRandom`. Zero `float`, zero `System.Math` transcendentals, zero LINQ/closures/heap allocations per step (`0 B/tick` measured via `AllocationProbe`).
- **Simulation cadence & budgets:** Nominal `10 Hz` fixed tick (`dt = 0.1 s`, arbitrary positive `dt` supported stably); zero GPU wave readbacks; max `48` active Tier-0 vessels/submarines (`ADR-0036`); Channel 3 vessel delta target `20–28 B` (pose, course, speed, `depthM`, packed compartment flood/list/fire bits; protocol owned by `EntityNetProtocol` in Spec 0068).
- **Rendering & licensing (`ADR-0006`, `ADR-0015`):** Procedural original hull, superstructure, turret, and wake `ArrayMesh` geometry batched via per-archetype `MultiMeshInstance3D` anchored to `RenderOrigin` (`16 km` cell snap). Budget: `<= 0.5 ms` GPU for `48` active vessels/submarines. Zero external downloaded assets; all new original geometry/shaders are protected under `LICENSE-ASSETS.md`.
- **File size & zero warnings:** Every C# file `<= 1,200` lines (`tools/check_file_sizes.py`); `TreatWarningsAsErrors` enabled in `IronSkies.FlightModel.csproj`.
- **Boundary preservation:** Does not modify `docs/specs/README.md`, `NetProtocol.cs`, `NetworkServer.cs`, `WorldDestructionState.cs`, `AircraftSimulator.cs`, or `DestructionNetProtocol.cs`.

## Data schema (`game/assets/vehicles/vessels.json`)

Parsed by `MaritimeVesselCatalog` using `System.Text.Json` source generation (`JsonSerializerContext`, zero reflection). Root object: `{ "version": 1, "vessels": [ ... ] }`.

```json
{
  "id": "type-viic-uboat",
  "displayName": "Type VIIC U-Boat",
  "vesselClass": "Submarine",
  "faction": "Axis",
  "nation": "DE",
  "activeFrom": "1940-04-01",
  "activeTo": "1945-05-08",
  "inlandAllowed": false,
  "lengthM": 67.1,
  "beamM": 6.2,
  "freeboardM": 3.0,
  "draftM": 4.7,
  "displacementTonnes": 769.0,
  "maxSpeedMs": 9.1,
  "maxReverseSpeedMs": 3.9,
  "submergedSpeedMs": 3.9,
  "accelMs2": 0.18,
  "decelMs2": 0.16,
  "turningCircleDiameterM": 260.0,
  "maxRudderAngleDeg": 35.0,
  "compartmentCount": 4,
  "beltArmorMmRha": 18.0,
  "deckArmorMmRha": 18.0,
  "superstructureArmorMmRha": 14.0,
  "deckArmamentArmorMmRha": 10.0,
  "hullStrength": 180.0,
  "superstructureStrength": 75.0,
  "deckArmamentStrength": 40.0,
  "reserveBuoyancyFactor": 0.42,
  "naturalRollPeriodSec": 7.5,
  "naturalPitchPeriodSec": 5.8,
  "deckAaaMountIds": ["flak-38-20mm"],
  "cargoHazardClass": "Munitions",
  "hazardProfileId": "ammo-depot",
  "hazardEquivalentTntKg": 1200.0,
  "hazardFuelMassKg": 113500.0,
  "submarine": {
    "periscopeDepthM": 13.0,
    "snorkelDepthM": 9.0,
    "patrolDepthM": 45.0,
    "minSafeDiveDepthM": 20.0,
    "maxOperatingDepthM": 150.0,
    "crushDepthM": 250.0,
    "crashDiveDurationSec": 30.0,
    "crashDivePitchDeg": -15.0,
    "normalDiveRateMs": 0.9,
    "surfaceRateMs": 1.1,
    "emergencyBlowRateMs": 2.4,
    "pressureHullStrength": 220.0,
    "gunImmuneDepthM": 6.0,
    "cannotDiveIntegrityFraction": 0.60
  }
}
```

### Required 16-vessel catalog

| ID | Class | Faction | Inland | Compartments | AAA mount IDs (`ADR-0035`) | Hazard (`ADR-0037`) |
| --- | --- | --- | --- | --- | --- | --- |
| `river-barge` | `InlandCraft` | `Neutral` | yes | 2 | none | `None` |
| `harbour-tug` | `InlandCraft` | `Neutral` | yes | 2 | none | `None` |
| `fishing-trawler` | `CoastalCraft` | `Allied` | no | 2 | none | `None` |
| `coastal-steamer` | `CoastalCraft` | `Allied` | yes | 3 | `oerlikon-20mm` | `Fuel` |
| `landing-craft` | `CoastalCraft` | `Allied` | yes | 2 | `oerlikon-20mm` | `None` |
| `e-boat` | `FastAttack` | `Axis` | no | 3 | `flak-38-20mm`, `flak-37mm` | `Fuel` |
| `mtb-mgb` | `FastAttack` | `Allied` | no | 3 | `oerlikon-20mm`, `bofors-40mm` | `Fuel` |
| `vorpostenboot` | `PatrolEscort` | `Axis` | no | 4 | `flakvierling-20mm`, `flak-37mm`, `flak-88-36` | `Munitions` |
| `freighter` | `Merchant` | `Allied` | no | 5 | `oerlikon-20mm`, `bofors-40mm` | `Munitions` |
| `oil-tanker` | `Merchant` | `Allied` | no | 6 | `oerlikon-20mm` | `FuelTanker` (`fuel-depot`) |
| `corvette` | `Combatant` | `Allied` | no | 4 | `oerlikon-20mm`, `bofors-40mm`, `qf-4in` | `Magazine` (`ammo-depot`) |
| `destroyer` | `Combatant` | `Allied` | no | 5 | `oerlikon-20mm`, `bofors-40mm`, `qf-4in` | `Magazine` (`ammo-depot`) |
| `light-cruiser` | `Combatant` | `Axis` | no | 6 | `flakvierling-20mm`, `flak-37mm`, `flak-105-39` | `Magazine` (`ammo-depot`) |
| `type-viic-uboat` | `Submarine` | `Axis` | no | 4 | `flak-38-20mm` | `Munitions` |
| `type-ixc-uboat` | `Submarine` | `Axis` | no | 5 | `flak-38-20mm`, `flak-37mm` | `Munitions` |
| `rn-s-class-sub` | `Submarine` | `Allied` | no | 4 | `oerlikon-20mm` | `Munitions` |

`MissionDate` filtering (`activeFrom` / `activeTo`) reuses `IronSkies.FlightModel.World.MissionDate`.

## Hydrostatics, maneuvering, swell & submarine formulas

### 1. Navigable water & keel clearance (`INavigableWaterQuery`)

`NavigableWaterQuery.SampleWater(eastM, northM, out WaterSample)` returns:
- `IsWater`: true iff inland waterway triangle (`WaterwayData`), sea/1944 water override (`WaterMask` / `FarWaterMask`), or fallback bathymetry (`terrainHeight < 0` outside `WaterMask.Land`).
- `SurfaceElevationM`: river/canal surface elevation from `WaterwayData`, else `0.0 m` MSL (open sea).
- `BedElevationM`: carved channel bed or terrain/ETOPO1 elevation.
- `WaterDepthM`: `max(0, SurfaceElevationM - BedElevationM)`.
- `ShoreClearanceM`: conservative SDF shoreline distance (`>= 0` in water, `< 0` on land) from `WaterMask` / `WaterwayData`.
- `IsInlandWaterway`: true when covered by inland `WaterwayData` rather than open sea.

Grounding check: `keelClearanceM = waterDepthM - (spec.DraftM + extraDraftM + currentDepthM)`. A surface vessel grounds (speed clamped toward `0`, grounding flag set) when `!IsWater`, `keelClearanceM < 0.0`, or (!`spec.InlandAllowed` && `IsInlandWaterway`). A submarine requires `waterDepthM >= max(20.0, spec.Submarine.MinSafeDiveDepthM)` to dive; shallower water keeps it surfaced or forces emergency surfacing.

### 2. Rudder turning circles & inertia

- Target speed `v_cmd = clamp(throttle, -1, 1) * (throttle >= 0 ? v_max_eff : v_rev_eff)`, where `v_max_eff = maxSpeed * (1 - 0.55 * midshipsFlood) * (submerged ? submergedRatio : 1)` and stern damage clamps rudder authority.
- Stopping/backing inertia: `v` integrates smoothly toward `v_cmd` bounded by `accelMs2` (ahead), `decelMs2` (braking/reversing), and hydrodynamic drag `0.015 * |v| * v`.
- Turning circle radius: `R_turn = 0.5 * turningCircleDiameterM`. Signed yaw rate:
  `omega = (rudderCmd * rudderAuth * v) / R_turn` (heading integrates in radians, `0` = North, clockwise `+` matching ENU heading helpers; position updates `east += v * sin(hdg) * dt`, `north += v * cos(hdg) * dt`).
- Rudder angle rate is limited smoothly so a ship takes realistic distance to establish and stop a turn; `speed == 0` yields `omega == 0` (no zero-speed spinning).

### 3. Analytical weather swell (zero GPU readback)

Coupled directly to `WeatherPreset.SurfaceWindSpeedMs` and `SurfaceWindDirectionDeg` (Beaufort-like Pierson–Moskowitz approximation):
- Significant wave height `H_s = min(6.5, 0.0246 * U_10^2)` (m), clamped `0.0` for calm inland waterways (`0.15x` fetch attenuation on inland water).
- Encounter wave phase combines primary swell heading (`windFrom + 180°`) and secondary cross-swell (`+37°`), scaled by vessel `naturalRollPeriodSec` / `naturalPitchPeriodSec`, vessel length attenuation `exp(-L / 260)`, and submergence damping (`exp(-depth / 12)`): submerged submarines feel negligible swell.
- Analytical pitch `theta_swell` and roll `phi_swell` add directly to hydrostatic trim/list from flooding.

### 4. Kelvin V-wake geometry

Exposed as a zero-alloc `WakeParams` value struct for shader consumption:
- Kelvin wedge half-angle: `alpha_K = asin(1 / 3) ≈ 19.4712°` (`0.3398 rad`).
- Froude number: `Fn = |v| / sqrt(9.80665 * L)`.
- Wake length `L_w = clamp(|v| * 18.0, 0, 450)` m, intensity `clamp(|v| / maxSpeed, 0, 1) * surfaceVisibility` (`0` when `depth > 4 m`).

### 5. Submarine submergence state machine

Explicit enum `SubmarineState`: `Surfaced`, `SnorkelOrPeriscope`, `CrashDiving`, `Submerged`, `Surfacing`, `Sinking`, `Sunk`.
- Hostile aircraft alert (`alertActive`) triggers `Surfaced`/`SnorkelOrPeriscope` -> `CrashDiving` iff `CanDive` (`pressureHullIntegrity >= 0.60`, `waterDepthM >= 20.0`, no fatal flood).
- `CrashDiving`: `crashDiveDurationSec` in `[25, 45] s`, bow-down pitch `-12°..-18°`, ballast-vent foam emission flag active, deck AAA silenced immediately, target depth = `min(patrolDepthM, waterDepthM - 5.0)`. Transitions to `Submerged` when `depthM >= periscopeDepthM` and dive timer reaches target depth (or `depthM >= max(periscopeDepthM, targetDepthM - 0.5)`).
- Gun immunity: projectiles (`MG` / `20 mm` / cannon) deal `0` hull/pressure-hull damage once `depthM > 6.0 m` (`gunImmuneDepthM`). Underwater bomb/depth-charge mining shocks remain lethal at all submerged depths and emit rising oil slick + air-bubble plume flags on kill.
- Pressure hull `< 60%` (`0.60`): sets `CannotDive = true`; if currently `CrashDiving` / `Submerged` / `SnorkelOrPeriscope`, forces immediate `Surfacing` (emergency blow at `emergencyBlowRateMs`, ballast-vent flag active, steep bow-up pitch).

## Damage model, progressive sinking & hazards (`MaritimeDamageModel`)

- **5 hitboxes:** `Bow`, `Midships`, `Stern`, `Superstructure`, `DeckArmament`. Each maps to deck/belt RHA and `1..6` watertight compartments (`Bow -> 0`, `Stern -> N-1`, `Midships -> interior`, `Superstructure/DeckArmament -> localized + fire/AAA suppression`).
- **Weapon calibration:**
  - **MG / 20 mm cannon:** suppresses `DeckArmament` (crews/mounts), penetrates light timber/plating (`penMm >= armorMm * 0.75` or overmatch) on barges/MTBs/E-boats/superstructures and surfaced/shallow (`<= 6 m`) submarine pressure hulls (`pressureHullIntegrity` drop; `< 60%` triggers `CannotDive` / emergency blow). Negligible effect on heavy armoured cruiser belts.
  - **Rockets (`RP-3`, `HVAR`):** waterline/side hits punch severe compartment breaches (`FloodRatePerSec` spike + immediate `Flood01` jump).
  - **Skip-bombs (`ADR-0030`) & direct bombs:** skip-bomb waterline hits apply full hull breach + heavy flooding + fire; direct deck hits check `PenetrationMmRha` vs `deckArmorMmRha` and damage `Midships/Machinery`, `Superstructure`, or trigger magazine/cargo hazard rolls.
  - **Underwater near-miss mining shock:** detonation in `ImpactMediumKind.Water` at distance `d <= 1.5 * damageRadiusM` transmits attenuated shock pressure:
    `shockFactor = clamp(1 - d / (1.5 * damageRadiusM), 0, 1)^1.6`, `effectiveKg = explosiveKg * reFactor * shockFactor * 1.35`, breaching submerged hulls, crushing pressure hulls (scaled by `depthM / crushDepthM`), and damaging rudder/stern compartments.
- **Progressive sinking:** Each compartment holds `Flood01` in `[0, 1]`, integrating `FloodRate` scaled by breach area and capped at `1.0`. Weighted across hull length stations `s_i in [-1, +1]`:
  - `totalFlood = sum(Flood01[i]) / N`
  - `extraDraftM = totalFlood * (freeboardM + draftM * 0.55)`
  - `trimPitchDeg = clamp(sum(s_i * Flood01[i]) / max(1, N * 0.35) * 18.0, -24.0, 24.0)` (bow `+s_i` -> bow-down negative pitch or consistent sign convention documented in code)
  - `listRollDeg = clamp(asymmetry * 28.0, -45.0, 45.0)`
  - Reserve buoyancy crosses zero when `totalFlood >= reserveBuoyancyFactor + 0.12` (or `>= 1.0` for damaged vessels), entering `Sinking` (accelerated flooding + vertical plunge past `waterDepthM`) -> `Sunk` (resting on seabed / invisible beneath water).
- **Oil slick & catastrophic hazards (`ADR-0037`):** Leaking/damaged compartments emit spreading `OilSlickRadiusM` (ignitable by incendiary hits). Tankers (`FuelTanker`) and warship magazines (`Magazine` / `Munitions`) emit a zero-alloc `MaritimeHazardEvent` ring entry (`VesselId`, `HazardProfileId`, `HazardClass`, `EquivalentTntKg`, `FuelMassKg`, `Position`, `CompartmentIndex`, `IsCatastrophic`) so the host invokes `DetonationFxModel` / `StrategicHazardResolver` without cross-lane compile coupling.

## Plan

1. [x] Merge `main` (`c91d8a46`, accepted ADRs 0031–0037) and write Spec 0064 (`check_docs.py` clean).
2. [x] Author `game/assets/vehicles/vessels.json` with all 16 WW2 vessel/submarine archetypes, `MissionDate`, AAA mount IDs, and hazard metadata.
3. [x] Implement engine-free `INavigableWaterQuery.cs`, `MaritimeVesselCatalog.cs` (source-gen JSON), and `MaritimeVesselSim.cs` (hydrostatics, turning circles, swell, Kelvin wake, grounding/depth gating, submarine state machine).
4. [x] Implement engine-free `MaritimeDamageModel.cs` (5 hitboxes, weapon calibration, mining shocks, pressure-hull `< 60%` gating, progressive sinking, oil slicks, hazard event ring).
5. [x] Implement Godot `NavigableWaterQuery.cs` (unifying `WaterMask`, `FarWaterMask`, `WaterwayData`, terrain/ETOPO1 height) and `MaritimeVesselRenderer.cs` (`MultiMeshInstance3D` procedural hulls/wakes/turrets anchored to `RenderOrigin`, `ADR-0015`).
6. [x] Add `tests/IronSkies.FlightModel.Tests/MaritimeVesselTests.cs` and verify `dotnet test`, `dotnet build`, `check_file_sizes.py`, `check_licenses.py`, and `check_docs.py`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~MaritimeVesselTests"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Required test assertions:
- All 16 vessel archetypes parse cleanly with valid drafts, compartments (`1..6`), dates, AAA IDs, and hazard metadata; `MissionDate` and faction filters work.
- Grounding stops surface vessels at shallow shoals/land; submarines refuse diving where `depth < 20 m` and allow diving where `depth >= 20 m`.
- Rudder turning circles match catalog diameters within engineering tolerance; stopping inertia decelerates smoothly; zero-speed rudder produces zero yaw.
- Analytical swell scales monotonically with `WeatherPreset` wind speed, attenuates inland and underwater, and reads zero GPU state.
- Waterline rocket / skip-bomb breaches flood compartments faster than surface MG fire; heavy cruiser belts resist MG fire.
- Underwater near-miss detonations (`d <= 1.5 * damageRadiusM`, `ImpactMediumKind.Water`) damage hulls and crush submerged submarines; `d > 1.5 * damageRadiusM` deals zero shock damage.
- Submarine crash-dive spans `25–45 s` with `-12°..-18°` bow-down pitch; gun hits bounce/deal zero damage when `depth > 6 m`; pressure hull `< 60%` sets `CannotDive` and forces emergency blow.
- Progressive flooding increases draft, trim, and list until `Sinking` -> `Sunk`, emits oil slick growth, and triggers tanker/magazine `MaritimeHazardEvent` outputs.
- Bit-for-bit identical simulation state hash across repeated runs with identical inputs and `0 B` heap allocation over `10,000` ticks.

## Risks and decisions

- **Analytical hydrostatics vs voxel fluid grids ([ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md)):** Analytical compartment flooding and Pierson–Moskowitz swell keep simulation bit-exact across Linux/Windows and headless servers at `0 B/tick` with no GPU readback.
- **Channel 3 replication boundary ([ADR-0036](../adr/0036-realtime-multi-domain-ai-traffic.md)):** Wire serialization (`EntityNetProtocol` types `34..38`) lives in Spec 0068; `MaritimeVesselSim` exposes compact value structs (`MaritimeVesselNetState`) ready for `20–28 B` packing.
- **Decoupled AAA & hazard IDs ([ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md), [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md)):** Vessels reference AAA mount IDs and hazard profile IDs as data strings plus typed enums so Spec 0064 compiles standalone and wires cleanly during Wave 2 integration.
- **Bathymetry accuracy:** ETOPO1 fallback is nominal MSL at `~2 km` resolution ([ADR-0014](../adr/0014-round-earth-world.md)); `NavigableWaterQuery` prefers fine `WaterwayData` triangles and `WaterMask` cells before falling back to terrain height.

## Remaining work

- Wave 2 integration: connect `MaritimeVesselSim` + `MaritimeVesselRenderer` into `WorldTrafficDirector` / `EntityNetProtocol` (Spec 0068), embark live `AaaBatteryModel` mounts (Spec 0065), and route `MaritimeHazardEvent` into `StrategicHazardResolver` (Spec 0066) and `DetonationFxSystem` / `DetonationAudio`.
- Optional follow-up: airborne torpedoes, active ASDIC/escort smoke screens, and GPU-measured `--globe` coastal convoy showcase capture (`flock /tmp/iron-skies-gpu.lock`).

## Changelog

- 2026-12-22 — Original ADR-0015 Type VIIC U-boat GLB & showcase polish — Built `game/assets/vehicles/vessels/type-viic-uboat.glb` (`tools/blender/vehicles/build_uboat_viic.py`, 5,340 tris, 222 KB) and wired it in `vessels.json`, replaced striped `sin()` deck fire with organic 2-octave value-noise ember/soot patches (`MaritimeVesselRenderer.ModelLoader.cs`), fixed U-boat `BallastVentFoam` quad-edge falloff and bow-down crash-dive vertical pivot compensation (`MaritimeVesselRenderer.cs`), upgraded `StageShowcaseMaritimeUboat` to 5 100%-GLB ships with progressive sinking, and regenerated 1080p60 showcase clip `04-maritime-convoy-and-uboat`.
- 2026-12-21 — Merchant convoys & 9 simplified boat GLBs — Adapted 9 clean CC BY 4.0 merchant, fishing, harbour & torpedo boats (`tools/blender/vehicles/adapt_ccby_boats.py`, 68,375 tris / 3.50 MB total, 0 textures), expanded `vessels.json` (22→27), `maritime_lanes.json` (21→26, 96 cruising vessels), and `maritime_berths.json` (25→48 docked berths across 13 harbours; `check_maritime_lanes.py` 0 violations / 7,197 samples), upgraded `Main.LivingWorld.Maritime.cs` for multi-column merchant convoy formations + sibling group promotion, and added showcase scenarios (`channel-convoy`, `biscay-convoy`, `harbour-docked`).
- 2026-12-21 — Channel & Biscay traffic POC — Added 6 authored capital-ship GLBs (4 clean CC BY 4.0 adapted via `tools/blender/vehicles/adapt_ccby_ships.py` + 2 original ADR-0015 Kriegsmarine builds replacing excluded WoWS/NinjaRipper rips), expanded `vessels.json` (16→22), added `MaritimeBerthCatalog`, `MaritimeRouteAutopilot`, `maritime_berths.json` (25 docked berths across 11 harbours), `tools/check_maritime_lanes.py` (0 violations across 4,534 samples), fixed `NavigableWaterQuery` GLO-30 `0.0 m` sea depth & `WaterClass.Unknown` coastal waterway handling, added `--globe` curved-Earth placement & `MaxActiveVessels = 64` + wake shader scrolling in `MaritimeVesselRenderer`, and wired real-time Tier-0 cruising/docked traffic + 4 showcase scenarios (`channel-traffic`, `biscay-traffic`, `channel-docked`, `biscay-docked`) in `Main.LivingWorld.Maritime.cs`.
- 2026-12-21 — Wave 2 runtime-wiring — Fixed starboard `ListRollDeg > 0` sign in `MaritimeVesselRenderer.ComputeVesselBasis` (`-rollRad` in Godot right-handed space), wired `NavigableWaterQuery`/`MaritimeVesselRenderer`/blast shocks into `Main.LivingWorld.cs`, and added dive/sink/attitude verification in `--living-world-test`. GPU coastal showcase captures remain deferred.
- 2026-12-21 — initial draft — Merged accepted ADRs 0031–0037 (`c91d8a46`) and wrote Spec 0064 covering data schema, hydrostatics, damage/crash-dive formulas, budgets, and test plan.
- 2026-12-21 — Phase 2 — Aligned `deckAaaMountIds` and `hazardProfileId` to canonical kebab-case IDs (`flak-38-20mm`, `flak-37mm`, `flakvierling-20mm`, `flak-88-36`, `flak-105-39`, `qf-4in`, `oerlikon-20mm`, `bofors-40mm`; `ammo-depot`, `fuel-depot`). Implemented catalog, engine-free water/sim/damage models, Godot `NavigableWaterQuery` + `MaritimeVesselRenderer`, and `MaritimeVesselTests`.
