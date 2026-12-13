# ADR-0019: weapons ballistics, ammunition belts and payload presets

- **Status:** Accepted
- **Date:** 2026-12-13
- **Area:** combat, flight-model, aircraft data, net
- **Related:** [ADR-0002](0002-flight-model.md) (deterministic core),
  [ADR-0004](0004-networking.md) (authoritative server),
  [ADR-0007](0007-csharp-runtime.md) (zero-allocation step loop),
  [ADR-0017](0017-airframe-damage-and-ground-contact.md) (ammunition & component damage),
  [ADR-0020](0020-inflight-structural-failure-and-damage-model.md) (terminal ballistics & structural failure),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md) (tracers & weapon FX),
  [ballistics research](../research/combat-and-armament/weapon-ballistics-and-efficiency.md),
  [payloads research](../research/combat-and-armament/aircraft-payloads.md),
  [spec 0034](../specs/0034-combat-simulation-and-structural-damage.md)

## Context

`WeaponSystem` (`src/IronSkies.FlightModel/Combat/WeaponSystem.cs`) steps fixed-gun and gunner projectiles at 240 Hz using gravity only (`a = -g` or `ICombatFrame.Acceleration`). Because there is no aerodynamic drag, a low-velocity, bluff 30 mm MK 108 round (`540 m/s`) retains 100 % of its launch airspeed across its entire 4-second flight just like a streamlined `.50 M2` (`880 m/s`), erasing historical range limits and ballistic drop differences.

Furthermore:
1. All wing-mounted guns fire parallel to body `+X` rather than converging at a harmonized distance (`230–400 m`), causing wide-wing batteries (P-47D, Typhoon, Tempest) to straddle fighter-sized targets.
2. Ammunition is represented by a single scalar `damage` per gun rather than typed cartridges (`Ball`, `AP`, `API`, `HE`, `HEI`, `Minengeschoss`, `Tracer`, `SelfDestruct`) arranged in deterministic belts.
3. Prior to Spec 0034 Phase 0, only 13 of 26 fleet aircraft had `loadouts.json` presets, and wing-pod *Rüstsätze* (e.g. Bf 109 G-6 `R6` gondolas, Fw 190 A-8 `R1/R2/R8`) have no schema hook for gun-group swaps alongside external stores.

## Decision

1. **Deterministic quadratic aerodynamic drag:**
   - Every projectile carries a precomputed ballistic drag factor $k_d = C_d A / m$ (`DragFactorM2PerKg`) from ammunition data.
   - Each 240 Hz step integrates $\mathbf{a}_{\text{drag}} = -\frac{1}{2}\rho(h) k_d |\mathbf{v}_{\text{rel}}| \mathbf{v}_{\text{rel}}$ using `DeterministicMath.Sqrt`, where $\mathbf{v}_{\text{rel}} = \mathbf{v}_{\text{proj}} - \mathbf{v}_{\text{wind}}$ (using the sortie's deterministic `Weather` vector).
   - Kinetic penetration decays monotonically with $(\left|\mathbf{v}_{\text{rel}}\right|/V_0)^{1.4}$; HE/Minengeschoss blast energy remains invariant with velocity once a hit lands.
2. **Data-driven `ammunition.json` & deterministic belts:**
   - A shared catalogue `game/assets/weapons/ammunition.json` defines projectile mass, `DragFactorM2PerKg`, kind (`Ball`, `AP`, `API`, `HE`, `HEI`, `Minengeschoss`), RHA penetration at muzzle (mm), explosive filler mass (kg), incendiary flag, tracer color/burnout/ignition delay, and optional self-destruct time (*Zerleger*).
   - `WeaponDefinition` references a belt pattern (`beltId` or inline array) indexed deterministically by `RoundIndex % belt.Length`, preserving exact `0 B` step allocation and bit-identical replays.
   - Guns without an explicit `ammunition` entry fall back to the legacy scalar `Damage` path until their aircraft migrates.
3. **Gun harmonization & convergence:**
   - `AircraftDefinition` gains optional `convergenceDistanceM` (default `275.0 m` for wing-mounted batteries, user-adjustable `150–600 m` in mission/settings; nose/cowl guns remain boresighted or harmonized along sight datum).
   - Launch aim offsets (including static gravity drop compensation at `convergenceDistanceM`) are precomputed once at `WeaponSystem` construction (`0 B` in `Step`).
4. **Unified payload & *Rüstsatz* architecture:**
   - External/internal bombs, rockets, and drop tanks continue using `stores.json` + per-aircraft `loadouts.json` (expanded across 25/26 aircraft in Spec 0034 Phase 0; `c47` remains unarmed).
   - `LoadoutDefinition` gains an optional `weaponAdditions` / `weaponOverrides` block for future field-kit gun pods (*Rüstsätze* such as `bf109-g6/R6`, `fw190-a8/R1`), carrying attached pod mass, drag area, and extra `WeaponDefinition` slots without duplicating airframe `aircraft.json`.
   - Separate trigger bindings (`PrimaryGuns` / `SecondaryCannons` / `FireAll`) map cleanly to gun caliber groups while remaining backward-compatible with single-button `Controls.Fire`.
5. **Online multiplayer compatibility:**
   - Per-bullet positions are **never** replicated over ENet; clients and server both step local bursts from `NetControlFrame` fire bits and deterministic `RoundIndex` + `DeterministicRandom` seeds (`0 B/s` extra bullet bandwidth).
   - Authoritative hit detection runs on the server using 240 Hz `PoseHistory` view-delay rewind (`ADR-0004`).

## Alternatives considered

| Option | Why not |
| --- | --- |
| Full Mach-interpolated G1/G7 tables per projectile tick | Extra table lookups per bullet in heavy bomber-box fire for ~1–2 % difference under 1,000 m; calibrated $k_d$ matches historical 500/1,000 yd velocity within ~3 % at a fraction of the CPU cost. |
| Server-replicated projectile snapshots | Replicating hundreds of 20–30 Hz bullets per second wastes bandwidth and causes visual stutter; burst-input replication + deterministic ballistics is exact and free on the wire. |
| Duplicating `aircraft.json` per *Rüstsatz* variant | Multiplies aero/gear/validation files across variants; optional `loadouts.json` weapon overrides keep one source of truth per airframe. |

## Consequences

- **Gameplay & historical feel:** `.50 M2` and `20 mm Hispano` shoot flat out to 600–800 m; `MG 151/20` requires noticeably more lead past 400 m; `MK 108` becomes a deadly 100–350 m bomber-killer that drops steeply at long range.
- **Calibration target:** Against a B-17G target in headless validation scenarios, rounds-to-kill matches historical averages (~3–5× 30 mm `MK 108`, ~15–25× 20 mm `MG 151/20` / `Hispano`, ~35–60+× `.50 M2`).
- **Goldens & backward compatibility:** Existing `--gunner-test` and `--strike-test` goldens will be explicitly re-pinned when Phase 1/2 activates `DragFactorM2PerKg` and belts; types not yet migrated remain bit-identical.
