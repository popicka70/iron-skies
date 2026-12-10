# Damage model

Iron Skies tracks both **structural health** and three component systems. A projectile is
tested against the aircraft's hit sphere; the entry point is rotated into the target's body
frame to decide which system was hit (body +X forward, +Y right, +Z down).

> **Planned replacement:** [ADR-0017](adr/0017-airframe-damage-and-ground-contact.md)
> (proposed) replaces this hit-zone model with component damage, structural limits and
> airframe ground contact. The rollout is [spec 0027](specs/0027-airframe-damage-and-ground-contact.md).
> This page describes the shipped behaviour until a phase changes it.

| Hit area | Local coordinates | Component |
| --- | --- | --- |
| Nose / engine | `X > 1.2`, `abs(Y) < 3` | engine |
| Wings | `abs(Y) > 3` | controls |
| Rear fuselage / tanks | `X < -1`, `abs(Y) < 3` | fuel |
| Everything else | — | structure only |

Component damage accumulates in `DamageTarget.EngineDamage`, `ControlDamage` and
`FuelDamage` (0…1). The server sums the hits from every attacker and applies them to the
victim's `DamageModel`; single-player does the same from its damage targets.

## Effects

- **Engine damage:** reduces available power and target RPM (down to 20% power at 100%);
  at 98% the engine **seizes**, producing no power and winding down to zero RPM.
- **Control damage:** reduces elevator/aileron/rudder authority (down to 30%) and adds a
  persistent roll bias above 35%. Surfaces progressively jam: trim at 40%, rudder at 55%,
  aileron at 70% and elevator at 85%. Jammed surfaces ignore pilot input (the elevator
  sticks at a slight nose-up deflection); the HUD names the failed surface.
- **Fuel damage:** opens a leak of up to 4 kg/s. Above 45% the tanks can **catch fire**.
  Fire grows toward its component-damage target, burns up to 6 kg/s and deals 12 HP/s of
  structural damage. Hold **X** to run the extinguisher; without suppression a fire
  slowly burns out once its ignition source is gone.
- **Structural damage:** still degrades all systems, so an aircraft at very low health is
  badly hurt even without specific zone hits. Health lost to *survivable ground contact* —
  gear overload or collapse, belly/keel/wingtip scrape, a prop strike — counts toward
  structure and smoke but not toward the engine/fuel blend, so a hard landing or a gear
  collapse cannot by itself set the tanks alight; a fatal crash still burns
  ([ADR-0018](adr/0018-inertial-translational-integration.md)).
- **Smoke/fire:** driven by the combined engine, structural and fire state.

## Networking

Snapshots carry three bytes of component damage per player. The server sends the combined
value (zone + structural); the client applies it to its predicted local aircraft and uses
the engine byte for remote smoke. Clients cannot author component damage.

## Verification

- `WeaponsTests` fires at a nose-facing and a wing-on target and asserts the correct
  component accumulates damage.
- `DamageModelTests` checks explicit component effects and health-derived fallback.
- `NetProtocolTests` round-trips component bytes through welcome, full and delta snapshots.
