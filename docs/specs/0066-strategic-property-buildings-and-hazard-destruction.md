# 0066 — Strategic Property Buildings & Dramatic Hazard Destruction

**Status:** active
**Updated:** 2026-12-21
**Area:** world, structures, combat, rendering, audio, net

> **Related:** [ADR-0037](../adr/0037-strategic-property-buildings-and-hazard-destruction.md),
> [ADR-0001](../adr/0001-engine-and-language.md),
> [ADR-0004](../adr/0004-networking.md),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0016](../adr/0016-destructible-buildings-sync.md),
> [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md),
> [ADR-0022](../adr/0022-continental-multi-runway-airfields.md),
> [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [ADR-0030](../adr/0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
> [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md),
> [Spec 0022](0022-destructible-buildings.md),
> [Spec 0057](0057-realistic-bomb-explosions.md),
> [Spec 0059](0059-realistic-bomb-blast-acoustics.md).

## Goal

Layer authentic strategic industrial and military hazard semantics over existing `ISST` v2
structures without rebuilding continental packs or inflating ordinary city destruction bytes:
multi-component depots/refineries/factories/bunkers, weapon-specific ignition and penetration
exceptions (keeping ordinary civil buildings strictly bombs-and-rockets-only), bounded
sympathetic ammo cook-offs, thermal BLEVE fireballs, physical secondary blasts, regional
`outputMultiplier` attrition, and wind-bent plumes visible out to `40 km`.

## Current state

- `src/IronSkies.FlightModel/World/StructureCell.cs` uses `FormatVersion = 2` (`ISST` v2) and
  `src/IronSkies.FlightModel/World/StructureIdentity.cs` defines canonical 64-bit building IDs.
- `game/assets/structures/destruction.json` and `StructureDamageResolver.cs` model 22 coarse
  archetypes with 1-byte `BuildingDamageFlags` and a strict bombs-and-rockets-only rule.
- `src/IronSkies.FlightModel/Combat/SurfaceFlammabilityModel.cs` gates secondary fires by
  weather (`surfaceWetness01`, `rainIntensity01`, `snowCover01`), and `DetonationFxModel.cs`
  computes Hopkinson–Cranz detonation envelopes (`DetonationEvent`).
- `WorldDestructionState.cs`, `DestructionNetProtocol.cs`, and `NetProtocol.cs` are capped
  at grandfathered baselines and remain untouched.

## Requirements and constraints

- **Zero rebuild of `ISST` v2:** `StructureCell.FormatVersion = 2` and 1-byte
  `BuildingDamageFlags` remain completely unchanged. Strategic tags load via curated JSON and
  the compact `ISSP` v1 sidecar codec (`StrategicSidecarCodec.cs`).
- **Civilian rule preserved (ADR-0016):** Ordinary houses, apartments, and civic buildings
  never receive `AllowCannonIncendiary` and remain strictly bombs-and-rockets-only.
- **Engine-free & deterministic:** All `src/IronSkies.FlightModel/` code uses `double` and
  `DeterministicMath` only (zero `System.Math` transcendentals, zero `float`, zero per-tick
  allocations). Queue is fixed-capacity (`MaxPendingCascades = 256`, hard `MaxCascadeDepth = 4`).
- **GPU & visual budgets:** `StrategicFacilityKit.cs` builds procedural multi-stage facility
  and ruin meshes (`ADR-0015`); `StrategicPlumeRenderer.cs` pools `<= 32` towering wind-bent
  plumes visible to **`40 km`** within **`<= 0.45 ms`** GPU target (`RenderOrigin` + `--globe`).
- **File sizes:** Every new C# file `<= 1,200` lines (`tools/check_file_sizes.py`).

## Owned files and architecture

- `src/IronSkies.FlightModel/Combat/HazardPropertyCatalog.cs` — `System.Text.Json` source-gen
  catalog for `HazardPropertyProfile` definitions and shared vehicle/maritime hazard curves.
- `src/IronSkies.FlightModel/Combat/StrategicFacilityCatalog.cs` — `System.Text.Json` source-gen
  catalog for curated multi-component complexes with `MissionDate` filtering.
- `src/IronSkies.FlightModel/Combat/StrategicSidecarCodec.cs` — binary **`ISSP` v1** sidecar
  encoder/decoder mapping canonical `StructureCell` `ulong` IDs to `ushort` profile IDs.
- `src/IronSkies.FlightModel/Combat/StrategicHazardResolver.cs` — standalone companion engine
  managing per-component `Integrity01`, `ThermalHeat01`, `Stage`, fixed ring queue
  (`MaxPendingCascades = 256`, `MaxCascadeDepth = 4`), sympathetic ammo cook-offs, thermal
  radiation spread + BLEVE delays, weapon exceptions, `DetonationEvent` + low-flying aircraft
  blast hazard outputs, and facility `outputMultiplier`.
- `src/IronSkies.FlightModel/Net/HazardNetProtocol.cs` — standalone wire codec:
  - `TypeStrategicState = 39` (ENet **Channel 2**, unreliable, revision-acked, `<= 1,100 B/packet`,
    header `12 B` + up to `90 × 12 B` sparse dirty component entries).
  - `TypeStrategicCascadeEvent = 40` (ENet **Channel 2**, unreliable, exact **`48 B`**:
    type `1 B` + version `1 B` + frameFlag `1 B` + cascadeKind `1 B` + `FacilityId 4 B` +
    `ComponentIndex 2 B` + `Seed 4 B` + `EquivalentTntKg 8 B` + `PosX/Y/Z 24 B` + `DurationDs 2 B`).
- `game/assets/structures/hazard_properties.json` — 12 kebab-case JSON profiles (`AmmoDepot`..`IndustrialWarehouse`
  in C# enum/prose): `ammo-depot`, `ammo-factory`, `oil-refinery`, `fuel-depot`,
  `airfield-pol-dump`, `power-station`, `chemical-plant`, `synthetic-fuel-plant`,
  `reinforced-bunker`, `flak-tower`, `u-boat-pen`, `industrial-warehouse`.
- `game/assets/structures/strategic_facilities.json` — curated historical compounds with named
  child components (`Tank_01..12`, `CrackingTower`, `FillingHall`, `Magazine_01`, `TurbineHall`,
  `Bunker_01`, etc.) across Normandy, Ruhr, Channel coast, and Atlantic ports.
- `game/scripts/World/StrategicFacilityKit.cs` — procedural `ArrayMesh`/`MultiMeshInstance3D`
  intact & damaged/ruined facility shapes (cylindrical tanks, buckled shells, cracking towers,
  sawtooth halls, reinforced bunkers, ADR-0015).
- `game/scripts/World/StrategicPlumeRenderer.cs` — pooled `<= 32` towering oily-black/white/grey
  wind-bent plumes visible out to `40 km` using `smoke_plume.gdshader` (`<= 0.45 ms` GPU target).
- `tests/IronSkies.FlightModel.Tests/StrategicHazardTests.cs` — unit, determinism, and `0 B/tick` tests.

## Schemas and hazard physics

### `ISSP` v1 binary sidecar layout

| Offset | Size | Field | Description |
| --- | --- | --- | --- |
| `0` | `4 B` | Magic | ASCII `"ISSP"` (`0x49 0x53 0x53 0x50`) |
| `4` | `2 B` | Version | `ushort = 1` (little-endian) |
| `6` | `2 B` | Flags | Reserved `0` |
| `8` | `4 B` | RegionHash | CRC32 / deterministic region key |
| `12` | `4 B` | EntryCount | Number of `(CanonicalId, ProfileIndex, VariantFlags)` rows |
| `16` | `4 B` | PayloadCrc32 | IEEE CRC32 over entries |
| `20 + 12*i` | `12 B` | Entry | `ulong CanonicalId` + `ushort ProfileIndex` + `ushort Flags` |

Entries are sorted ascending by `CanonicalId` on encode for `O(log N)` zero-alloc binary search.

### Weapon exceptions & damage rules

- **Ordinary civil structures:** no `HazardPropertyProfile` -> cannon/MG rejected strictly.
- **`AllowCannonIncendiary`:** `true` on `FuelDepot`, `AirfieldPolDump`, and exposed
  `AmmoDepot` stacks; accepts `>= 12.7 mm` AP-I/HEI rounds (`caliberMm >= 12.7 && incendiary`).
- **`MinPenetrationMm` / `MinEffectiveExplosiveKg`:** `ReinforcedBunker`, `FlakTower`, and
  `UBoatPen` attenuate light GP blasts below thresholds to minor surface spalling (`<= 0.08`
  multiplier) while heavy AP, HC, or earthquake-class bombs breach normally.

### Sympathetic cascades, thermal spread & BLEVE

1. **Component stages:** `Intact (0)` -> `Breached (1)` -> `BurningOrVenting (2)` ->
   `CookOffPending (3)` -> `CatastrophicDestroyed (4)`.
2. **Ammo/explosive cascades:** Breached/destroyed magazines or filling halls enqueue one
   primary sympathetic blast (`250–15,000 kg` TNT equivalent) plus `4–24` staggered secondary
   cook-offs spread over `2–45 s`, incrementing `depth = parentDepth + 1` (dropped if
   `depth > MaxCascadeDepth = 4` or queue holds `MaxPendingCascades = 256`).
3. **Thermal radiation & BLEVE:** Burning hydrocarbon/chemical components radiate flux within
   `2.5 × radiusM`, scaled by `(1 - d / (2.5 R))^2` and `SurfaceFlammabilityModel` weather
   attenuation (`wetness`, `rain`, `snow`). When neighbour `ThermalHeat01 >= 1.0`, it schedules
   a delayed BLEVE fireball (`20–90 s`, deterministic per component seed).
4. **Physical feedback outputs (zero-alloc fixed rings):**
   - `DetonationEvent` records routed to Spec 0057/0059 blast visuals & acoustics.
   - `StrategicBlastImpulse` records for nearby buildings, rail cuts ([ADR-0032](../adr/0032-continental-railway-network.md)),
     vehicles/AAA ([ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md),
     [ADR-0035](../adr/0035-destructible-integrated-aaa-and-radars.md)), and low-flying aircraft
     (overpressure, turbulence impulse, shrapnel damage via Hopkinson–Cranz scaled distance `Z`).
5. **Facility output:** `outputMultiplier = sum(weight_i * (Stage_i == Intact ? 1.0 : Stage_i == Breached ? 0.5 : 0.0)) / sum(weight_i)`.

## Plan

1. [x] Write Spec 0066 aligned with accepted ADR-0037.
2. [x] Author `game/assets/structures/hazard_properties.json` and `strategic_facilities.json`.
3. [x] Implement `HazardPropertyCatalog.cs`, `StrategicFacilityCatalog.cs`, `StrategicSidecarCodec.cs`,
   `StrategicHazardResolver.cs`, and `HazardNetProtocol.cs`.
4. [x] Implement `StrategicFacilityKit.cs` and `StrategicPlumeRenderer.cs` (`<= 32` plumes, `40 km`).
5. [x] Write `tests/IronSkies.FlightModel.Tests/StrategicHazardTests.cs` covering ammo cascades,
   depth-4 cap, queue-256 cap, thermal spread & BLEVE delay, weather attenuation, cannon-vs-bunker
   exceptions, `ISSP` v1 round-trip & binary lookup, protocol round-trips, `outputMultiplier`,
   bit-for-bit determinism, and `0 B/tick` alloc.
6. [x] Run targeted verification suite and hand off to `@verifier`.

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter "FullyQualifiedName~StrategicHazardTests"
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_file_sizes.py
python3 tools/check_licenses.py
python3 tools/check_docs.py
```

Expected: all tests pass, `0` warnings/errors, all new files `<= 1,200` lines, `0` unregistered
assets, and `0` broken-link/cap issues in Spec 0066 (`orphan-spec` clears when `@integrator`
indexes `0066` in `docs/specs/README.md`).

## Risks and decisions

- **Standalone engine-free wave:** Wave 1 delivers catalogs, codec, resolver, protocol,
  procedural kits/plumes, and unit tests without modifying `WorldDestructionState.cs`,
  `StructureDamageResolver.cs`, `DestructionNetProtocol.cs`, or `NetProtocol.cs`.
- **Shared vehicle/vessel hazard curves:** `HazardPropertyCatalog` exposes pure lookup and
  detonation-curve helpers so [ADR-0033](../adr/0033-destructible-ground-vehicles-and-trains.md)
  munition wagons/tankers and [ADR-0034](../adr/0034-destructible-maritime-vessels-and-submarines.md)
  oil tankers/magazines reuse identical profiles.

## Remaining work

- Wave 2 integration: couple `StrategicHazardResolver` blast outputs directly into
  `StructureDamageResolver`, `RailNetworkState`, `AaaBatteryModel`, and aircraft damage ticks;
  mount regional `ISSP` v1 sidecars via modular `.pck` discovery; wire `StrategicPlumeRenderer`
  and `HazardNetProtocol` into `Main` / `MultiplayerMain` / `NetworkServer`.

## Changelog

- 2026-12-21 — Wave 2 runtime-wiring — Wired `StrategicHazardResolver`, `StrategicFacilityKit`, `StrategicPlumeRenderer`, detonation/blast coupling (AAA/vehicles/rail/airframes), Channel 2 `HazardNetProtocol` (39/40), and `--living-world-test` ammo depot cascade verification (`depth <= 4`). Regional `ISSP` `.pck` sidecars and GPU showcase captures remain deferred.
- 2026-12-21 — Phase 2 — Implemented kebab-case `hazard_properties.json` (`12` profiles), `strategic_facilities.json`, `HazardPropertyCatalog`, `StrategicFacilityCatalog`, `StrategicSidecarCodec`, `StrategicHazardResolver`, `HazardNetProtocol`, `StrategicFacilityKit`, `StrategicPlumeRenderer`, and `StrategicHazardTests`.
- 2026-12-21 — initial draft — Spec 0066 written aligned with accepted ADR-0037.
