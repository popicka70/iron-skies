# ADR-0037: Strategic property buildings and dramatic hazard destruction

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** world, structures, combat, rendering, audio, net
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0011](0011-world-structures.md) (world structures `ISST` v2),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0015](0015-open-code-protected-assets.md) (open code, protected art),
  [ADR-0016](0016-destructible-buildings-sync.md) (generic building destruction sync),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md) (weapons & payloads),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (`MissionDate` filtering),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md) (segmented landmarks),
  [ADR-0028](0028-modular-pck-world-distribution.md) (modular `.pck` packs),
  [ADR-0032](0032-continental-railway-network.md) (rail cut feedback),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md) (cargo wagon hazards),
  [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md) (tanker/magazine hazards),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) (defended complex AAA),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (regional supply impact),
  [Spec 0022](../specs/0022-destructible-buildings.md) (building destruction baseline),
  [Spec 0057](../specs/0057-realistic-bomb-explosions.md) (Hopkinson–Cranz blast FX),
  [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md) (Friedlander blast acoustics),
  and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) (WW2 bombing systems)

## Context

Generic destructible buildings ([ADR-0016](0016-destructible-buildings-sync.md), `game/assets/structures/destruction.json`) classify all structures into 22 coarse archetypes backed by a 1-byte `BuildingDamageFlags` state (`Intact`/`Light`/`Gutted`/`Rubble` + generic fire) and a strict bombs-and-rockets-only rule.

While ideal for keeping 171 million urban residences compact and cheap, that model cannot distinguish strategic WW2 industrial and military targets — ammunition factories, ammunition depots, oil refineries, POL tank farms, synthetic fuel/chemical plants, power stations, industrial warehouses, and reinforced concrete bunkers/U-boat pens — whose destruction should produce differentiated armour/weapon responses, component-level damage, sympathetic chain cook-offs, delayed BLEVE fireballs, physical secondary blasts capable of damaging nearby buildings/rails/low-flying aircraft, and towering smoke plumes visible up to `40 km`.

## Decision

1. **Zero-Rebuild Strategic Facility & Hazard Property Overlay:**
   - Keep `StructureCell.FormatVersion = 2` ([ADR-0011](0011-world-structures.md)) and the 1-byte `BuildingDamageFlags` ([ADR-0016](0016-destructible-buildings-sync.md)) completely untouched so ordinary city destruction memory/bandwidth and installed `ISST` v2 bundles do not change.
   - Define data-driven `HazardPropertyProfile` schemas in `game/assets/structures/hazard_properties.json` covering: `AmmoDepot`, `AmmoFactory`, `OilRefinery`, `FuelDepot` / `AirfieldPolDump`, `PowerStation`, `ChemicalPlant` / `SyntheticFuelPlant`, `ReinforcedBunker` / `FlakTower` / `UBoatPen`, and `IndustrialWarehouse`.
   - Attach strategic semantics through a two-tier overlay filtered by `MissionDate` ([ADR-0022](0022-continental-multi-runway-airfields.md)):
     1. **Curated historical multi-component complexes (`game/assets/structures/strategic_facilities.json`):** Authored compounds with individually targetable named child components (`Tank_01..12`, `CrackingTower`, `FillingHall`, `Magazine_01`, `TurbineHall`, `Bunker_01`) placed from historical coordinates and OSM footprints.
     2. **Optional per-region `ISSP` v1 sidecar:** Compact modular `.pck` tag table ([ADR-0028](0028-modular-pck-world-distribution.md)) mapping existing OSM-tagged `StructureCell` canonical IDs (`man_made=storage_tank`, `industrial=refinery|chemical`, `military=bunker|ammunition`, `power=plant`) to `HazardPropertyProfile` IDs without rebuilding `c_X_Y.bin`.

2. **Component-Level & Cascading Hazard Engine (`StrategicHazardResolver`):**
   - Implement as a standalone companion class alongside `StructureDamageResolver` (`src/IronSkies.FlightModel/Combat/StrategicHazardResolver.cs`, zero growth to capped `WorldDestructionState.cs` `2,893` lines) with preallocated zero-alloc state ([ADR-0007](0007-csharp-runtime.md)):
     - Per-component `Integrity01`, `ThermalHeat01`, and `Stage` (`Intact`, `Breached`, `BurningOrVenting`, `CookOffPending`, `CatastrophicDestroyed`).
     - Fixed ring/priority event queue (`MaxPendingCascades = 256`, hard **`MaxCascadeDepth = 4`**) preventing runaway chain-reaction loops or unbounded CPU spikes.
   - **Ammo & explosive sympathetic cascades:** Breached/destroyed magazines and filling halls schedule a primary sympathetic detonation (`250–15,000 kg` TNT equivalent) plus `4–24` staggered secondary cook-offs over `2–45 s`. Primary sympathetic blasts **physically feed back** into `StructureDamageResolver` to damage neighbouring structures, sever adjacent rail edges ([ADR-0032](0032-continental-railway-network.md)), destroy nearby ground vehicles/AAA ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md), [ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), and apply real blast overpressure, turbulence impulses, and shrapnel hits to low-flying aircraft.
   - **Thermal radiation spread & BLEVE:** Burning oil/refinery tanks radiate thermal flux within `2.5 × tankRadius` (modulated by active weather via `SurfaceFlammabilityModel`), heating neighbouring tanks until delayed BLEVE fireballs rupture after `20–90 s`.
   - **Targeted weapon exceptions (preserving [ADR-0016](0016-destructible-buildings-sync.md) for civil structures):** Ordinary houses, flats, and civic buildings remain strictly bombs-and-rockets-only. Specific `HazardPropertyProfile` entries explicitly opt in to:
     - `AllowCannonIncendiary`: thin-walled steel POL tanks, exposed fuel drums, and open ammo stacks ignitable by `>= 12.7 mm` AP-I/HEI cannon fire as well as rockets and bombs.
     - `MinPenetrationMm` / `MinEffectiveExplosiveKg`: reinforced bunkers, flak towers, and U-boat pens resist ordinary light GP bombs and require heavy AP, high-capacity (`HC`), or earthquake-class ordnance ([ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)) to achieve structural breach.

3. **Physics-Grounded Dramatic Visuals, Acoustics & Protected Art:**
   - Route every primary/secondary blast, BLEVE, and cook-off strictly through `DetonationFxModel` ([Spec 0057](../specs/0057-realistic-bomb-explosions.md): Hopkinson–Cranz actinic flash, Mach-stem ground scour, humidity-gated Wilson dome, ballistic burning-ordnance streaks, toroidal smoke cap) and `DetonationAudio` ([Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md): Friedlander shockwave + `-24 dB/oct` thunder + canopy filter).
   - Add a dedicated pooled **`StrategicPlumeRenderer`** (`<= 32` simultaneous towering oily-black hydrocarbon / white steam-power / grey cordite plumes visible up to `40 km`, `<= 0.45 ms` GPU budget, wind-bent via active weather vector) so strategic hits act as unmistakable aerial navigation beacons for returning bombers and escort fighters.
   - Author project-original facility and ruin meshes in `StrategicFacilityKit.cs` (ruptured/buckled storage tanks, torn sawtooth roof trusses, spalled concrete bunker roofs) protected under [ADR-0015](0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`).

4. **Authoritative Multiplayer Sync (`HazardNetProtocol` on Channel 2):**
   - Keep `NetProtocol.cs` and `DestructionNetProtocol.cs` untouched at their baseline caps via standalone `src/IronSkies.FlightModel/Net/HazardNetProtocol.cs`:
     - **`TypeStrategicState = 39`** (ENet **Channel 2**, unreliable, revision-acked): sparse dirty facility/component states (`Stage`, quantized heat/fire timer, `<= 1,100 B/packet`).
     - **`TypeStrategicCascadeEvent = 40`** (ENet **Channel 2**, unreliable, `<= 48 B`): `(FacilityId, ComponentIndex, CascadeKind, EquivalentTntKg, Position, FrameFlag, Seed)` enabling every client inside the `42 km` landmark ring to reconstruct identical sympathetic blasts, secondary cook-off streaks, BLEVE fireballs, acoustics, and `40 km` plumes at `< 0.5 KB/s`.
   - Operate identically in flat UTM and `--globe` WGS84 ([ADR-0014](0014-round-earth-world.md)).

5. **Cross-System Synergy:**
   - **Shared hazard curves:** Munition wagons and fuel tank cars ([ADR-0033](0033-destructible-ground-vehicles-and-trains.md)) plus oil tankers and warship magazines ([ADR-0034](0034-destructible-maritime-vessels-and-submarines.md)) invoke the exact same `HazardPropertyProfile` detonation/BLEVE curves as static depots and refineries.
   - **Integrated defence & logistics:** Strategic complexes automatically pair with curated [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) flak/radar belts and expose regional `outputMultiplier` scalars consumed by [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) supply dispatching.

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Bump `ISST` v2 to v3 to embed hazard flags on all buildings** | Invalidates `>100 GiB` of installed continental structure packs when only a small fraction of industrial/military structures carry strategic hazards. |
| **Expand `BuildingDamageFlags` from 1 byte to 4 bytes globally** | Triples/quadruples memory and Channel 2 wire payloads across tens of thousands of ordinary city buildings with zero hazard properties. |
| **Cosmetic-only client-side secondary cook-offs** | Breaks realism when low-flying bombers/strafers fly cleanly through a `10 t` ammo-depot blast and prevents chain destruction of adjacent rails, buildings, and vehicles. |
| **Unbounded recursive chain-explosion evaluation** | Risks stack overflows, deterministic-tick spikes, and server hitching on dense tank farms or marshalling yards. |

## Consequences

- Transforms industrial and military bombing/strafing targets into high-impact, multi-stage WW2 spectacles with physically real blast hazards, weapon-specific penetration/ignition rules, and `40 km` visible strategic smoke plumes.
- Preserves [ADR-0016](0016-destructible-buildings-sync.md) unchanged for ordinary civilian buildings, zero rebuilds of `ISST` v2 packs, and `< 0.5 KB/s` Channel 2 wire overhead.
- Bounds worst-case CPU via `MaxPendingCascades = 256` and `MaxCascadeDepth = 4`, GPU via `<= 0.45 ms` plume pooling, and allocates `0 B/tick`.
- Cleanly supports future dynamic-campaign economic attrition via each facility's surviving `outputMultiplier`.
