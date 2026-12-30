# ADR-0020: in-flight structural failure, partial disintegration and detailed damage model

- **Status:** Accepted (extends [ADR-0017 §2 Battle Damage](0017-airframe-damage-and-ground-contact.md); §3–5 refined and extended by [ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md))
- **Date:** 2026-12-13
- **Area:** flight-model, combat, net, aircraft data, art
- **Related:** [ADR-0002](0002-flight-model.md), [ADR-0004](0004-networking.md),
  [ADR-0007](0007-csharp-runtime.md), [ADR-0016](0016-destructible-buildings-sync.md),
  [ADR-0017](0017-airframe-damage-and-ground-contact.md),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
  [structural damage study](../research/combat-and-armament/damage-and-structural-failure.md),
  [spec 0034](../specs/0034-combat-simulation-and-structural-damage.md)

## Context

[ADR-0017](0017-airframe-damage-and-ground-contact.md) §1 (Ground Contact) and [ADR-0018](0018-inertial-translational-integration.md) fixed terrain/runway contact physics, while ADR-0017 §2 (Battle Damage) remained Proposed. Today in flight:
1. Aircraft have no enforced structural load limits ($+n_{\text{limit}} / -n_{\text{limit}}$) or overspeed limits ($V_{\text{ne}}, V_{\text{fe}}, V_{\text{le}}, M_{\text{crit}}$) — a 15 g pull-out or a supersonic vertical dive causes zero structural damage or flutter.
2. Battle damage still resolves against a single call-site hit sphere (`6–10 m`), three coarse metre-threshold zones, and a scalar HP pool (`1,000–8,000`) with global control scaling and fixed-order surface jams.
3. No aircraft part can separate in flight, mass/CoG/inertia never change when structure is lost, and combat damage cannot weaken spars so a wounded wing snaps under high-g maneuvering.

This ADR specifies the deterministic, online-feasible engineering contract for ADR-0017 §2 plus in-flight structural failure and partial airframe disintegration.

## Decision

### 1. Canonical 32-part hierarchy & `AirframeDamageState`
- **Single simulation-owned writer:** `AirframeDamageState` lives in `src/IronSkies.FlightModel` (allocated once at `AircraftSimulator` construction, `0 B` in `Step`). It stores per-part integrity (`float`/`double[32]`, `0..1`), `uint` bitmasks (`detachedMask`, `jammedMask`, `freeMask`, `burningMask`), jammed deflections, per-engine coolant/oil mass, tank leak areas, overstress/flutter fatigue accumulators, gear state, and pilot state (`Ok`, `Wounded`, `Killed`).
- **Parent-child cascade:** Detaching a parent (`WingInnerL/R` → `WingOuterL/R`, `AileronL/R`, `FlapL/R`, outboard `Engine*`, `FuelTankWing*`; `FuselageRear` → `Fin`, `Rudder`, `TailplaneL/R`, `ElevatorL/R`) detaches all child parts deterministically in the same step.
- **Derived legacy adapter:** `DamageModel` (`Health`, `EngineDamage`, `ControlDamage`, `FuelDamage`, `Fire`, `Smoke`) becomes a read-only projection from `AirframeDamageState` so existing HUD/FX/legacy snapshot bytes remain compatible during rollout.

### 2. Multi-layer `damage.json` hitboxes & terminal ballistics
- **Generated geometry + reviewed overrides:** An offline tool generates `game/assets/aircraft/<id>/damage.json` from each aircraft's accepted blueprint loft (`profiles.json`, `IoU >= 0.93`, ADR-0010; or measured exterior mesh for Tempest V / Typhoon Ib) plus engine/tank/gear positions. A reviewed overrides file records sourced armor plates (`mm` RHA), self-sealing fuel tanks, and structural break stations.
- **Broad & narrow phase:** Per-type `BoundingRadiusM` replaces hardcoded call-site spheres. Narrow-phase segment tests intersect oriented boxes/capsules in fixed array order:
  - **Kinetic / AP / API:** Spend penetration budget $P(v_{\text{rel}})$ across skins, spars, and armor plates ($t / \cos\theta$, ricochet above $\sim 72^\circ$ grazing angle).
  - **HE / HEI / *Minengeschoss*:** Detonate on skin (or short delay for SAPHE) and apply a deterministic blast + fragment kernel (`DeterministicRandom`) to parts within `blastRadiusM`.
  - **Fire & leaks:** Tank punctures leak proportionally to hole area (self-sealing tanks decay minor punctures over `8–15 s`); incendiary/API hits and severe engine oil/fuel leaks ignite per-zone fires that burn adjacent spars.

### 3. In-flight structural failure: overspeed, flutter & over-G
- **Dynamic-pressure & Mach limits (`aircraft.json`):** Each aircraft carries sourced `vneIasMs`, `criticalMachLimit`, `limitLoadPositiveG`, `limitLoadNegativeG`, `vfeFlapsMs`, and `vleGearMs` (defaulting to non-breaking legacy path when omitted).
- **3-stage overspeed / flutter:**
  1. **Buffet & fatigue** ($\bar{q} \in [1.00, 1.12]\,\bar{q}_{\text{ne}}$ or $M > M_{\text{crit}}$): high-frequency airframe vibration impulse, Mach tuck/stiffening, and hinge fatigue accumulation $\propto (\bar{q}/\bar{q}_{\text{ne}} - 1)^2 \Delta t$.
  2. **Flap/gear tear-off & control flutter** ($\bar{q} > \bar{q}_{\text{fe}}$, $\bar{q} > \bar{q}_{\text{le}}$, or $\bar{q} \in [1.12, 1.25]\,\bar{q}_{\text{ne}}$ / fatigue $\ge 1.0$): extended flaps jam or shear off (asymmetric failure induces roll kick); extended gear jams/collapses; individual control surfaces (`AileronL/R`, `ElevatorL/R`, `Rudder`) go **free-floating** (zero pilot authority) or **detach**.
  3. **Torsional airframe breakup** ($\bar{q} > 1.25\,\bar{q}_{\text{ne}} \cdot I_{\text{panel}}$): snaps the weakest `WingOuterL/R` or `TailplaneL/R`.
- **Over-G & combat-weakened spar snap:** Pulling beyond $n_{\text{limit}}$ accumulates permanent structural `overstress` $\in [0, 1]$; effective ultimate load degrades as $n_{\text{ult,eff}} = 1.5\,n_{\text{limit}} \cdot \max(0.20, I_{\text{spar}} \cdot (1 - 0.5\,\text{overstress}))$. Exceeding $n_{\text{ult,eff}}$ snaps the weaker wing panel (deterministic tie-break: higher rolling-wing load, then left).

### 4. Aerodynamic & mass-properties consequences
- **Geometric panel aero:** `WingInnerL/R` and `WingOuterL/R` apply their lift loss ($k_L(1 - I)$) and drag growth at their body centroids — asymmetric wing damage or outer-wing loss creates real roll/yaw moments and spin departures from physics rather than artificial global multipliers. `TailplaneL/R` scales pitch stability/damping ($C_{m_\alpha}, C_{m_q}, C_{m_{\delta_e}}$); `Fin`/`Rudder` scales directional stability/damping ($C_{n_\beta}, C_{n_r}, C_{n_{\delta_r}}, C_{y_\beta}$).
- **Event-driven mass & inertia (`AirframeMassProperties`):** On part detachment events only (never per `Step`), subtract detached part mass, shift CoG, and update $I_{xx}, I_{yy}, I_{zz}$ via the parallel-axis theorem.

### 5. Online multiplayer & determinism guarantees
- **Determinism:** `DeterministicMath` only, fixed iteration order, `0 B` heap allocation inside `AircraftSimulator.Step`.
- **Server authority & bandwidth:** Headless server runs hit resolution against 240 Hz `PoseHistory` rewind (`<= +0.5 ms` CPU budget in 64-player load test). Event-driven wire message type `29` (plus full/late-join snapshot block) packs masks (`16 B`), 4-bit part integrity (`16 B`), and engine/gear/pilot state into **`<= 45 B` per changed aircraft** (`< 1.0 KB/s` per client in 64-player combat, inside the `32 KB/s` budget shared with ADR-0016).
- **Prediction:** Clients predict reversible buffet/audio locally, while **irreversible state transitions** (`detach`, `collapse`, `kill`) wait for the server's authoritative message (`<= 1 RTT`) so reconciliation never re-attaches a wing.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Keep global HP + fixed zones (`WeaponSystem.ApplyZoneDamage`) | Cannot model wing/tail separation, asymmetric aerodynamics, armor penetration, or structural overspeed/over-G failure. |
| Godot/Jolt rigid-body fracture in simulation | Uses `float32`, non-deterministic across OSes (ADR-0002), and unavailable in engine-free headless server core. Used strictly for client-side visual debris. |
| Replicating every detached part as a networked entity | Unbounded ENet entity traffic in multi-aircraft furballs; deterministic `uint` masks + client-side debris deliver identical visuals at zero debris bandwidth. |

## Consequences

- **Real tactical & flying discipline:** Pilots must respect dive placards ($V_{\text{ne}} / M_{\text{crit}}$), flap/gear limits ($V_{\text{fe}} / V_{\text{le}}$), and G limits — especially when nursing a shot-up wing home.
- **Limp-home survivability:** Losing an outer wing panel, one engine, or an elevator/aileron produces dramatic, readable asymmetry where skilled pilots can recover or ditch rather than exploding on an arbitrary HP threshold.
- **Protocol & golden bump:** Enabling message `29` bumps the multiplayer protocol version when Phase 4 ships; per-aircraft migration updates `FleetEnvelopeTests` and combat goldens intentionally with sourced numbers.

## Amendment 2026-12-26: several volumes per part (spec 0122)

- **Decision:** `damage.json` may repeat a `partId`. The first row replaces the generic volume, each further
  row (centre and half extents required) is one more volume of the same part, stored right behind it. A round
  spends armour on the part and damages it once; a blast counts its nearest volume.
- **Why:** one axis-aligned box around twin fins, two tail booms, two wings or a bent wing is mostly air.
- **Rejected:** new part ids for each piece (changes the 32-bit masks and the wire format); rotated boxes (a new
  intersection test, and they still do not hold two fins).
- **Consequence:** the file only says where a round hits. The mass of a lost part keeps its generic station
  (`MassParts`), so flight and its goldens do not depend on it.

## Note (2026-12-30): §3–5 refined by ADR-0068

[ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md) (Specs [`0156`](../specs/0156-damage-coupled-aerodynamics-and-mass-properties.md)–[`0160`](../specs/0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)) keeps §1–2 (32-part hierarchy, `damage.json` OBB hitboxes, and the `<= 45 B` `TypeAirframeDamage = 29` base contract) intact while extending and refining §3–5 with hybrid strip-delta damaged aerodynamics and decomposed empennage stability, unified 47-aircraft CoG/SPD-inertia updates, archetype-typed bending-torsion-fatigue-flutter failure, coupled fluid/thermal/fire ODEs, and additive `TypeAirframeDamageExt = 56` / `TypeInputSystems = 57` off Channel 0 HoL.
