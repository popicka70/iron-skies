# ADR-0031: Realistic AI-controlled tactical flight formations

- **Status:** Accepted
- **Date:** 2026-12-20
- **Area:** flight-model (AI), combat, net, audio/comms
- **Related:** [ADR-0001](0001-engine-and-language.md) (engine-free core),
  [ADR-0002](0002-flight-model.md) (deterministic 6-DOF),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0012](0012-multi-engine-propulsion.md) (multi-engine propulsion),
  [ADR-0014](0014-round-earth-world.md) (round-Earth `--globe`),
  [ADR-0020](0020-inflight-structural-failure-and-damage-model.md) (32-part structural damage),
  [ADR-0022](0022-continental-multi-runway-airfields.md) (continental airfields & `MissionDate`),
  [ADR-0027](0027-learned-ai-policy-inference-and-format.md) (learned RL pilots),
  [ADR-0029](0029-multilingual-localization-and-radio-comms.md) (29-locale radio comms),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) (integrated AAA & radar),
  [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) (multi-domain AI traffic),
  [Spec 0013](../specs/0013-formation-ai.md) (baseline formation AI),
  [Spec 0036](../specs/0036-learned-ai-pilots.md) (human-like `PilotPerception`),
  [owner preferences](../wiki/owner-preferences.md),
  and [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) (WW2 bombing systems)

## Context

[Spec 0013](../specs/0013-formation-ai.md) established an engine-free deterministic formation core (`src/IronSkies.FlightModel/Ai/Formation.cs`, `FormationGeometry.cs`, `FormationLeaderPilot.cs`, `FormationSlotPilot.cs`) backed by `game/assets/ai/formations.json` (`version: 1`) with flat leader-relative offsets for `combat-box`, `stream`, `vic`, and `echelon`.

That baseline solves level bomber routes and leader succession, but falls short of authentic 1940–1945 aerial formation tactics across four axes:

1. **Historical doctrine breadth:** Fighter units require period-authentic formations (*Rotte* / *Schwarm* / *Staffel*, Finger-Four, Fluid Four, 1940 RAF Vic, Lufbery defensive circle, echelon left/right, line-astern trail, dive-bomber peel-off echelon), while bombers need multi-box combat wings, staggered altitude stacks, and night bomber streams.
2. **Flat leader tree limitations:** In a single-level offset tree, outer wingmen inherit the group leader's entire lateral offset during turns, producing severe inside/outside throttle whip-crack on large formations and preventing a 2-ship or 4-ship element from detaching independently to intercept or defend.
3. **Dynamic tactical transitions:** Real formations do not spawn permanently in cruise and follow rigid waypoints; they execute staggered runway takeoffs and join-ups, cross-over tactical turns (`90°`/`180°` side swaps), formation-shape transitions, flak-evasion jinks, escorted weaving, synchronized bomb runs, element detach/rejoin engagements, and overhead breaks to land.
4. **Human-like imperfections & integration:** AI pilots must obey the exact same 6-DOF flight, damage, and G-physiology rules as players (`owner-preferences.md`), exhibit believable skill-scaled station breathing and reaction lag, drop out cleanly when battle-damaged, and coordinate with bombing ([ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md)), heavy AAA salvos (`ADR-0035`), defensive gunners, and radio calls (`ADR-0029`).

## Decision

1. **Hierarchical Command Tree (`FormationHierarchy` & `formations.json` v2):**
   - Extend `game/assets/ai/formations.json` to backward-compatible `version: 2`, retaining full loading support for existing `version: 1` definitions (`combat-box`, `stream`, `vic`, `echelon`) so [Spec 0013](../specs/0013-formation-ai.md) acceptance goldens remain valid.
   - Add a static parent-slot tree (`parentSlot[]`, max depth `4`: Group -> Squadron -> Flight/*Staffel* -> Element/*Rotte* -> Wingman) with per-formation role metadata (`Fighter`, `HeavyBomber`, `MediumBomber`, `DiveBomber`, `Transport`, `Escort`), historical `MissionDate` availability tags, and wing-span scaling.
   - Station-keeping applies **cascade-damped feed-forward** bounded to `<= 2` ancestor hops (combining local element leader attitude/speed with attenuated group turn-rate prediction) to eliminate outer-wing whip-crack while preserving crisp element cohesion.
   - Include doctrine templates for `rotte`, `schwarm`, `staffel`, `finger-four`, `fluid-four`, `vic-1940`, `lufbery`, `echelon-left`, `echelon-right`, `trail`, `dive-echelon`, `combat-box`, and `stream`.

2. **Deterministic Tactical State Machine (`FormationTacticsState`):**
   - Implement a zero-allocation, engine-free tactical state machine in `src/IronSkies.FlightModel/Ai/` (`FormationTacticsController.cs`, keeping `Formation.cs` well under the `1,200`-line cap) with states:
     - `Assembling`, `Ingress`, `Cruise`, `TacTurn`, `EvadingFlak`, `BombRun`, `EscortWeave`, `EngagedSplit`, `Reforming`, `BreakToLand`, and `Egress`.
   - **Cross-over tactical turns:** Execute `90°` and `180°` fighter turns by swapping outer/inner element positions across the turn axis rather than dragging the outer wingman through a wide excess-speed arc or restricting fighters to bomber bank limits.
   - **Airfield takeoff, join-up & overhead break:** Drive staggered pair/element departures using [ADR-0022](0022-continental-multi-runway-airfields.md) runway headings and `RunwayGradeProfile` geometry; execute shallow climbing join-ups (`Assembling`) and standard overhead break-to-land spacing (`BreakToLand`) on return.
   - **Per-element detach/rejoin leases:** Allow an element or *Rotte*/*Schwarm* to detach into `EngagedSplit` under an explicit time/range lease, handing individual aircraft control to `PursuitPilot` or `LearnedPilot` ([ADR-0027](0027-learned-ai-policy-inference-and-format.md)) while the parent formation continues its route uninterrupted. Upon threat clearance, bingo fuel, or lease expiry, surviving members transition to `Reforming` and rejoin via compacted lane-stable slots.
   - **Escort weaving:** Escort flights execute deterministic sinusoidal/scissor weaves above and offset from a linked bomber formation's track to maintain energy advantage and visual coverage without violating separation guards.

3. **Full 6-DOF Fidelity & Human-Like Station-Keeping:**
   - Inside the [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) Tier-0 tactical bubble (`<= 25 km` from any live player), every formation aircraft runs the full `AircraftSimulator`, `AirframeDamageState` ([ADR-0020](0020-inflight-structural-failure-and-damage-model.md)), `PilotGPhysiology`, and `PilotPerception` ([Spec 0036](../specs/0036-learned-ai-pilots.md)), actuated **exclusively via `Controls`**. No kinematic rails, state overrides, or teleportation are permitted.
   - Add deterministic, seeded (`SplitMix64`) low-frequency pilot micro-wander representing human reaction lag (`0.15–0.45 s`) and station breathing (`±2–6 m` scaled by `AiPilotProfile` skill), keeping flights visibly alive rather than rigidly glued together.
   - Preserve deterministic pairwise collision avoidance (`>= minimumSeparationM`) plus gentle altitude/lateral wake-turbulence step bias for trailing aircraft.
   - **Battle-damage straggler logic:** When an aircraft's available thrust-minus-drag margin drops below `85%` of the formation cruise airspeed (engine failure, heavy structural drag, or fuel/control damage), automatically detach it as a straggler flying a degraded direct egress route rather than stalling the entire formation to match it.

4. **Combat, Bombing, Flak & Radio Integration:**
   - **Synchronized lead-cue bombing:** Bomber formations integrate with [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md) (`BombsightModel`, `BombBayState`, and `BombingAutopilot`): the lead aircraft opens bays and solves the wind-aware drop solution; wingmen mirror bay open/close and release `0.3–0.9 s` (seeded per slot) after receiving the lead's drop cue to produce realistic pattern coverage.
   - **Flak-evasion weaving:** Active heavy AAA salvos from [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) transition vulnerable formations into `EvadingFlak` (periodic bounded course/altitude jinks of `±10–25°` / `±80–200 m` outside `BombRun`, and disciplined steady hold inside the final bomb-run leg when required by bombsight accuracy).
   - **Coordinated defensive fire:** Bomber `GunnerSystem` units prioritize approaching threats inside non-overlapping sector arcs relative to the formation frame to avoid redundant tracer dumping onto a single fighter while leaving blind arcs exposed.
   - **Structured radio comms:** State transitions (`TacTurn`, `EvadingFlak`, `BombRun`, `EngagedSplit`, leader succession, straggler calls) emit typed `RadioCommsModel` events mirroring all 29 European locales ([ADR-0029](0029-multilingual-localization-and-radio-comms.md)) with zero new hardcoded strings.

5. **Authoritative Server, Coordinate Agnosticism & Wire Parity:**
   - Formation tactics run solely on the authoritative server ([ADR-0004](0004-networking.md)) in `double` + `DeterministicMath` with zero per-tick heap allocations ([ADR-0007](0007-csharp-runtime.md)) and operate identically across flat UTM and `--globe` WGS84 frames via `IFlightNavigation` ([ADR-0014](0014-round-earth-world.md)).
   - **Zero new aircraft wire message types:** Tier-0 formation aircraft continue replicating via existing `NetProtocol` snapshots (`1..17` byte-identical, zero growth to capped `NetProtocol.cs`). Tier-1 distant formations (`15–45 km` / `25–45 km`) replicate as compact formation proxies on ENet Channel 3 via [ADR-0036](0036-realtime-multi-domain-ai-traffic.md) `EntityNetProtocol` (`34..38`).

## Alternatives Considered

| Option | Why Not |
| --- | --- |
| **Boids / Reynolds flocking steering** | Produces swirling, organic bird-like clusters that do not match disciplined WW2 *Schwarm*, Finger-Four, or combat-box geometry and complicates leader succession and defensive arcs. |
| **Kinematic slot welding / rail-locked formation offsets** | Violates 6-DOF fidelity ([ADR-0002](0002-flight-model.md)) and owner AI invariants; battle damage, G-loads, wake, and overspeed would not affect wingmen authentically. |
| **Retaining a flat single-leader tree for large wings & escorts** | Causes severe outer-wing throttle whip-crack on `> 7`-aircraft turns and blocks clean 2-ship/4-ship detach/rejoin engagements. |
| **LLM-driven tactical formation commander** | Non-deterministic, high-latency, allocation-heavy, and incompatible with offline headless 240 Hz dedicated servers and bit-exact replays. |

## Consequences

- Fighters, escorts, dive bombers, and heavy bombers behave according to authentic 1940–1945 tactical doctrine while sharing the player's full 6-DOF flight, damage, and perception models.
- Existing `version: 1` `formations.json` missions and [Spec 0013](../specs/0013-formation-ai.md) acceptance checks remain compatible with zero regressions.
- Zero changes to `NetProtocol.cs` (`2,397`-line baseline) or Channel 1 snapshot layout; new code lands in small engine-free classes under `src/IronSkies.FlightModel/Ai/` (`<= 1,200` lines each).
- Package impact is negligible (`< 50 KiB` JSON doctrine templates + compiled C#; zero binary assets).
- Cleanly defers future player-commanded wingman voice/hotkey UI, carrier deck operations, and multi-group night pathfinder target-marking doctrine to subsequent specs layered onto `FormationTacticsState`.
