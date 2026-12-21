# ADR-0034: Destructible maritime vessels and submarines

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** vehicles, maritime, combat, water, rendering, net, art
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic simulation),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0006](0006-floating-origin.md) (floating origin),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0015](0015-open-code-protected-assets.md) (open code, protected art),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md) (ballistics & payloads),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (`MissionDate` filtering),
  [ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md) (smooth `30 m` coastal SDF & water masks),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) (naval AAA mounts),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (traffic director & Channel 3),
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) (tanker/magazine hazards),
  [Spec 0014](../specs/0014-water-and-rivers.md) (water & navigable rivers),
  [Spec 0057](../specs/0057-realistic-bomb-explosions.md) (water columns & blast visuals),
  [Spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md) (blast acoustics),
  and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) (water-skip bombing)

## Context

Iron Skies already ships smooth `30 m` coastal SDF sea masks ([ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md)), bank-bounded river and canal packs ([Spec 0014](../specs/0014-water-and-rivers.md)), U-boat pen landmarks (`LandmarkKit.Industrial.cs`), and water-skip ricochet bombing ([ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)). However, seas, harbours, fjords, and major rivers carry no moving barges, merchantmen, escorts, warships, or submarines.

Anti-shipping strikes and coastal U-boat hunting require distinct maritime mechanics — draft/depth grounding limits, sea-state pitch and roll, compartmentalized flooding and progressive sinking, near-miss underwater shock damage, and timed submarine crash-dives — without expensive 3D fluid grids or GPU wave readbacks.

## Decision

1. **Data-Driven Maritime Vessel & Submarine Catalog (`game/assets/vehicles/vessels.json`):**
   - Parsed by engine-free `MaritimeVesselCatalog` in `src/IronSkies.FlightModel/Vehicles/` (`System.Text.Json` source-gen, `MissionDate` and faction filters per [ADR-0022](0022-continental-multi-runway-airfields.md)).
   - Archetype classes:
     - **Inland & coastal craft:** canal/river barges, harbour tugs, fishing trawlers, coastal steamers, landing craft.
     - **Fast attack & patrol:** E-boats (*Schnellboote*), MTB/MGB, armed trawlers/*Vorpostenboot*, and *Flakschiff* escort vessels mounting [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) light/heavy naval AAA.
     - **Merchant shipping:** dry-cargo freighters and oil tankers (tankers linked to [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) hydrocarbon fires and BLEVEs).
     - **Naval combatants:** corvettes, destroyers, and light/heavy cruisers (armoured decks/belts, multi-turret AAA, magazine hazard profiles).
     - **Submarines:** Type VIIC/IXC U-boats and RN S/T-class submarines with explicit surface speed, submerged speed, pressure-hull crush threshold, and crash-dive rate.

2. **Engine-Free Hydrostatic & Navigable-Water Simulation (`MaritimeVesselSim`):**
   - Pure C# under `src/IronSkies.FlightModel/Vehicles/` using `double` and `DeterministicMath` with zero heap allocations per tick ([ADR-0007](0007-csharp-runtime.md)), running at a nominal `10 Hz` deterministic step.
   - **`INavigableWaterQuery`:** Unifies `WaterMask` / `FarWaterMask` coastal SDF shoreline clearance ([ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md)), ETOPO1 bathymetry (enforcing keel clearance and gating submarine submergence strictly to water depth `>= 20 m`), and `WaterwayData` river/canal surfaces ([Spec 0014](../specs/0014-water-and-rivers.md)) so river barges follow navigable channels while deep-draft warships never run onto dry sandbanks.
   - **Maneuvering & sea state:** Length-scaled rudder turning circles, inertia-governed stopping/backing distances, analytical `WeatherPreset`-coupled wave swell pitch/roll (zero GPU readback), and parameterized Kelvin V-wake geometry rendered analytically in shader.

3. **Compartmentalized Damage, Progressive Sinking & Submarine Crash-Dive:**
   - **Multi-zone hitboxes & armour:** `Bow`, `Midships/Machinery`, `Stern/Rudder`, `Superstructure/Bridge`, and `DeckArmament`, each paired with deck/belt RHA thickness and mapped onto `1..6` watertight hull compartments (`Flood01` per compartment).
   - **Weapon calibration ([ADR-0019](0019-weapons-ballistics-and-payloads.md) / [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)):**
     - MGs and `20 mm` cannon suppress deck AAA crews, damage timber barges/MTB hulls/superstructures, and puncture submarine pressure hulls (hull integrity `< 60%` disables diving or forces an emergency blow to the surface).
     - Rockets (`RP-3`, `HVAR`) and skip-bombs ([ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)) cause severe waterline and below-waterline breaches with rapid compartment flooding.
     - Direct bomb hits penetrate decks and machinery; **near-miss underwater mining shocks** (`<= 1.5 × damageRadius` detonating in `ImpactMediumKind.Water`) transmit attenuated shock pressure to breach hulls or crush submerged submarine pressure hulls.
   - **Progressive sinking & oil slicks:** Flooded compartments deterministically increase draft, bow/stern pitch trim, and port/starboard roll list until reserve buoyancy crosses zero (`Sinking` -> `Sunk`), releasing floating wooden/metal debris and slowly spreading surface oil slicks that ignite under incendiary hits. Oil tankers and warship magazines invoke [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md) catastrophic detonation chains.
   - **Submarine submergence state machine:** Explicit `Surfaced`, `SnorkelOrPeriscope`, `CrashDiving`, `Submerged`, `Surfacing`, and `Sinking` states. On spotting hostile aircraft, an undamaged submarine executes a realistic `25–45 s` crash-dive (ballast-vent foam plumes, `-12°..-18°` bow-down pitch, deck gun silenced). Once submerged past `6 m`, gunfire ceases to penetrate while depth-charged/underwater bomb shocks remain lethal and generate rising oil slicks and air-bubble plumes on kills.

4. **Instanced Rendering & Authoritative Multiplayer Sync (Channel 3):**
   - Project-original multi-LOD hull, turret, and wake meshes protected under [ADR-0015](0015-open-code-protected-assets.md) (`LICENSE-ASSETS.md`), batched via per-archetype `MultiMeshInstance3D` anchored to `RenderOrigin` (`<= 0.5 ms` GPU budget for `48` active vessels/submarines).
   - Server-authoritative simulation across flat UTM and `--globe` WGS84 ([ADR-0004](0004-networking.md), [ADR-0014](0014-round-earth-world.md)). Replicate via [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) `EntityNetProtocol` on ENet **Channel 3** (`34..38`) in `20–28 B` per vessel at `1–2 Hz`, encoding pose, course, speed, submarine `depthM`, and packed compartment flood/list/fire bits.

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Real-time 3D buoyancy voxel / fluid-simulation grids** | Prohibitive CPU/memory cost for dozens of ships and impossible to keep bit-exact across headless Linux/Windows servers and `--globe`. |
| **Instant single-HP vessel disappearance on lethal hit** | Breaks visual believability; slow listing, burning, progressive sinking, and oil slicks are defining hallmarks of WW2 anti-shipping strikes. |
| **Instant submarine teleport underwater on alert** | Robs coastal-command patrols of the dramatic `25–45 s` race to catch a crash-diving U-boat before its hull disappears. |

## Consequences

- Opens authentic coastal convoy interdiction, river-barge strafing, skip-bombing attacks, and U-boat patrol/crash-dive gameplay seamlessly linked to existing water masks and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) water-skip bombs.
- Deterministic analytical hydrostatics avoid GPU readbacks, keep `0 B/tick` heap allocation, and fit comfortably within `<= 0.5 ms` GPU and Channel 3 bandwidth budgets.
- Shares embarked AAA ([ADR-0035](0035-destructible-integrated-aaa-and-radars.md)), catastrophic hazard detonations ([ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md)), and replication ([ADR-0036](0036-realtime-multi-domain-ai-traffic.md)) with ground systems.
- Follow-up work can add airborne torpedoes, active ASDIC/escort smoke screens, and harbour crane/lock traffic interactions.
