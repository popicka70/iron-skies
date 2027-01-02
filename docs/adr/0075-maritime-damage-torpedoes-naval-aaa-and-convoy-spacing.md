# ADR-0075 — Multi-Zone Maritime Damage, Aerial Torpedoes, Naval AAA, and Realistic Convoy Spacing

**Status:** Accepted
**Date:** 2027-01-02
**Extends:** [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md), [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md), [ADR-0019](0019-weapons-ballistics-and-payloads.md), [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md), [ADR-0036](0036-realtime-multi-domain-ai-traffic.md), [ADR-0039](0039-online-continental-traffic-server.md), [ADR-0069](0069-realistic-ww2-aaa-fire-control-and-ballistics.md)

## Context

In Iron Skies prior to this decision, maritime vessels were simulated hydrostatically (`MaritimeVesselSim`, `MaritimeDamageModel`) and rendered with animated destruction (`EntityDestructionFx`), but attacking them from aircraft lacked flight-simulator realism:

1. **No cannon/MG strafing or direct bomb/rocket 3D hits:** `Main.LivingWorld.Roads.cs` did not forward gun projectiles to `_vessels`, and `StoreSystem` only hit ships via blast radius from flat center distance with hardcoded `Superstructure`/`DirectBomb` or `MaritimeBlastShock` assumptions.
2. **Misclassified water impacts under `--globe`:** `StoreSystem.ClassifyGroundMedium` only queried `ISurfaceMaterialQuery` when `frame is null`, turning open-ocean hits into `SoilGrass` on the round-Earth world.
3. **No aerial torpedoes:** `StoreKind` had no torpedo variant, no torpedo ordnance existed in `stores.json` or aircraft loadouts, and there were no underwater running physics, drop-envelope checks, or bubble-wake visuals.
4. **Limited damage variety:** Ships lacked oriented multi-zone hitboxes, vital internal modules (Magazine, Machinery, FuelBunker, SteeringGear, Bridge), obliquity/ricochet armor rejection, rudder jams, bilge-pump stabilization, firefighting vs self-sustaining fuel fires, delayed magazine cook-offs, two-regime slow vs rapid sinking, and per-mount AAA tracking.
5. **No burning-ship Major Burning Targets:** Burning vessels emitted only short local puffs rather than promoting into the `60 km` developing wind-advected `StrategicPlumeSimulation` pipeline (`PlumeCategoryShip`), and MP plumes stayed frozen at initial event coordinates.
6. **Missing/misaligned naval AAA:** `NetworkServer.LivingWorld.cs` passed `vessels: null` to `AaaMobileMountManager.StepMobileMounts`; SP naval AAA read static `Spec.Faction` instead of frontline-resolved faction; submarine proximity checks assumed the player was Allied.
7. **Unrealistic convoy spacing:** Convoys spawned ships ~1.7 ship lengths apart (`230 m` columns, `400 m` rows, showcase `~84 m` apart), and `MaritimeRouteAutopilot` had shore whiskers only with zero ship-to-ship or disabled-ship collision avoidance.

## Decision

1. **Oriented 3D vessel hit geometry & vital internal modules (`MaritimeHitGeometry`, `MaritimeDamageModel.Modules.cs`):**
   - Replace flat center-distance hit assumptions with zero-allocation oriented-box hit detection in vessel-local `(alongM, acrossM, upM)` coordinates across tapered hull, class-positioned superstructure/bridge, deck AAA mount boxes aligned exactly to `AaaMobileMountManager`, and five vital internal modules (`Magazine`, `Machinery`, `FuelBunker`, `SteeringGear`, `Bridge`).
   - Support realistic outcome variety via `VesselDamageOutcome` and `VesselOperationalStatus`: glancing ricochet/no-effect, superficial topside damage, individual AAA mount destruction/suppression, machinery slowdown/dead-in-water, steering jam with circular turn bias, controlled flooding stabilized by bilge pumps, self-sustaining fuel/cargo fires, slow intact-keel sinking (45–180 s scaled by displacement), catastrophic keel-break plunge (10–16 s surface), delayed thermal magazine cook-off (8–35 s), and instant magazine detonation.
   - Maintain backward compatibility with existing `ApplyProjectileHit` callers (including `DeckMountIndex = -1` legacy suppression across all mounts) and preserve strict `0 B/tick` determinism with all new fields mixed into `MixStateHash`.

2. **Per-mount naval AAA & frontline-resolved faction parity:**
   - Track per-mount integrity and suppression up to `MaxDeckAaaMounts = 8` so damaging one gun does not silence undamaged guns on the opposite side, while high list (`|ListRollDeg| > 24°`), raging fire (`FireIntensity01 > 0.80`), or sinking disables mounts naturally.
   - Store `RuntimeFaction` on `MaritimeVesselSim` (falling back to `Spec.Faction`), propagate frontline faction in SP/MP, and resolve hostile aircraft via `AircraftFactionResolver`.
   - Mirror Tier-0 `MaritimeVesselSim` instances on the authoritative server (`NetworkServer.MaritimeCombat.cs`, `<= 48` vessels) and pass them into `_lwAaa.StepMobileMounts` so online ships defend themselves identically to SP.

3. **Aerial torpedoes & `--globe` water surface classification:**
   - Extend `ICombatFrame` with optional default surface-material and local-ENU conversion hooks so `GlobeCombatFrame` classifies ocean impacts as water cleanly.
   - Add `StoreKind.Torpedo = 5` and `WarheadClass.Torpedo = 9` with five historically sourced WW2 aerial torpedoes (`lt-f5b`, `uk-mk12-torp`, `us-mk13-torp`, `vvs-45-36an`, `ijn-type91-mod2`) attached via `releaseMode: "single"` loadouts on capable fleet bombers/attackers.
   - Simulate torpedo release envelope validation (speed, altitude, pitch/roll), plunge and depth-keeping, arming run distance, straight underwater run, shoal/shore/range expiry, and direct 3D hull impact in `StoreSystem.Torpedo.cs` (`0 B/tick`, deterministic `double`). Prevent double-damage when a direct bomb/rocket/torpedo hits a vessel hull.
   - Render procedural ADR-0015 torpedo meshes, textures, racks, and `MultiMeshInstance3D` bubble-wake trails (`TorpedoWakeVisual.cs`) in both flat and `--globe` worlds.

4. **Major Burning Ship Targets (`PlumeCategoryShip`):**
   - Expose `IsMajorBurningTarget` when fire intensity/fuel/cargo burn crosses the sustained-conflagration threshold.
   - Promote burning ships in both SP (`PlumeCategoryShip = 3u`) and MP (`MpPlumeCategoryShip = 12u`) into `StrategicPlumeSimulation` so columns of rising wind-advected smoke and fire are visible up to `60 km` and dynamically follow drifting or maneuvering burning hulls.

5. **Length-scaled convoy formations & runtime COLREGs collision avoidance:**
   - Replace hardcoded tight spacings with length-scaled merchant/escort/patrol spacing helpers (`MaritimeConvoyFormation`), reducing column count automatically in narrow waterways so ships retain safe maneuvering room.
   - Add a zero-allocation COLREGs Rule 14/15 CPA solver (`MaritimeCollisionAvoidance`) inside `MaritimeRouteAutopilot` with shore-whisker guarding, emergency braking, and an extra `+140 m` stand-off margin around burning, sinking, dead-in-water, or rudder-jammed vessels.

## Alternatives Considered

- **Single spherical hull hitbox + random critical-hit dice:** Rejected because it violates the realism goal, misrepresents long narrow ships vs broad tankers, breaks cannon strafing of bridges/flak mounts, and creates opaque RNG outcomes instead of physical geometry and armor obliquity.
- **Full CFD buoyancy / multi-body rigid physics for ship collisions:** Rejected as too expensive and nondeterministic for large continental traffic bubbles; length-scaled formation seeding plus a zero-alloc COLREGs CPA solver captures authentic convoy maneuvering within `0 B/tick`.
- **Fake cosmetic torpedo wakes or hitscan underwater rays:** Rejected to maintain physical ballistics parity with ADR-0019/0030/0069; torpedoes fly through air using store physics, splash down, arm, run underwater at catalog speed, and detonate against real ship OBBs or terrain shoals.
- **Adding new Channel 3 wire types for every internal ship module:** Rejected to keep online traffic within the `<= 6 KB/s` Channel 3 budget (ADR-0036/0039); server-side simulation drives existing `FireStart`/`HullBreak`/`Kill`/health deltas and plumes without bloating packet rates.

## Consequences

- **Positive:** Strafing, dive/skip bombing, rockets, and aerial torpedo runs each yield distinct tactical experiences across the full damage spectrum from ricochets to catastrophic magazine detonations; burning ships act as dramatic 60 km visual landmarks; convoys sail at realistic WW2 separations and steer around cripples; SP and MP share the same naval AAA and vessel combat logic.
- **Constraints:** All new `src/IronSkies.FlightModel` code must remain strictly engine-free, `double`-only, deterministic, and `0 B/tick`. Files approaching the 1,200-line cap (`Main.LivingWorld.Roads.cs`, `Main.LivingWorld.cs`, `StoreSystem.cs`, `Main.LivingWorldShowcase.cs`, `NetworkServer.LivingWorld.cs`) delegate new logic to dedicated partial/helper files. All procedural meshes, textures, and shaders remain project-original under [ADR-0015](0015-open-code-protected-assets.md).
- **Testing & compatibility:** Existing maritime, hull-break, tanker BLEVE, AAA, store loader, and mission assertions stay green (counts updated strictly where 5 torpedoes and 1 new mission are added). Adds `MaritimeDamageVarietyTests`, `MaritimeConvoyAndAvoidanceTests`, `TorpedoSimulationTests`, mission `14-channel-torpedo-strike.json`, showcase `naval-torpedo-strike`, and extended `--living-world-test` coverage.
