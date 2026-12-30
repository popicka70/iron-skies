# ADR-0038: always-on physical friendly fire, caliber ballistics & advanced airframe damage

- **Status:** Accepted (extends [ADR-0020](0020-inflight-structural-failure-and-damage-model.md); §3–5 refined and extended by [ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md))
- **Date:** 2026-12-22
- **Area:** flight-model, combat, net, rendering, aircraft data, art
- **Related:** [ADR-0002](0002-flight-model.md), [ADR-0007](0007-csharp-runtime.md),
  [ADR-0012](0012-multi-engine-propulsion.md),
  [ADR-0015](0015-open-code-protected-assets.md),
  [ADR-0017](0017-airframe-damage-and-ground-contact.md),
  [ADR-0019](0019-weapons-ballistics-and-payloads.md),
  [ADR-0020](0020-inflight-structural-failure-and-damage-model.md),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
  [spec 0071](../specs/0071-advanced-damage-and-friendly-fire.md)

## Context

[ADR-0020](0020-inflight-structural-failure-and-damage-model.md) established the 32-part hierarchy, hitbox layouts, structural load limits, and `<= 45 B` event-driven multiplayer sync (`42 B` initial layout). Combat testing revealed four remaining realism gaps:

1. Friendly aircraft and flak bursts were filtered out at impact time (`ShooterFaction` checks in `AaaBatteryModel.AdvancePendingBursts`, unlinked friendly targets in `GunnerSystem` and SP wingmen), creating artificial invulnerability to stray fire.
2. Several WW2 calibers/belts (`lw-mg17-fighter`, `lw-mg151-15`, `lw-mk103-heavy`, `7.62 mm` ShKAS) were missing or unwired in fleet `aircraft.json` / `gunners.json`, and terminal lethality did not separate rifle-caliber, heavy MG, `15/20 mm`, and `30 mm` *Minengeschoss* effects strongly enough.
3. Engine coolant/oil hits did not progress cleanly through gradual thermal wear, sputtering, and seizure controllable by throttling back; fuel leaks suffered a double-drain bug when `!IsIntact` and did not terminate per tank when empty; dry jets could still emit ghost thrust.
4. Equipment failures (electrics, hydraulics, instruments, radio, gun banks, control cables, engine controls, fuel transfer, cockpit smoke), per-engine fires, active tank-leak mist, jagged structural fracture seams, and exposed spar/rib break stubs had no unified simulation-to-shader contract.

## Decision

### 1. Physical friendly fire is always ON (fire discipline stays separate)
- **No impact-time faction immunity:** Once fired, bullets, turret rounds, flak airbursts, and bombs hit any aircraft in their physical path or blast radius regardless of faction. There is no arcade friendly-fire-off mode.
- **Safety lives in aiming/trigger discipline:** AI wingmen, bomber turret gunners (`SelectTarget` + `FriendInLine`), and AAA batteries (`AaaBatteryModel.Step`) still avoid targeting or opening fire through friendly aircraft.

### 2. Caliber-accurate terminal ballistics across the fleet
- `game/assets/weapons/ammunition.json` defines `28` cartridges and `12` belts, wired via `beltId` onto all `117` fixed weapons (`23` `aircraft.json`) and `45` turret barrels (`11` `gunners.json`).
- `BallisticHitResolver` scales kinetic structural damage, armor penetration, tank puncture area, and engine fluid leak rate explicitly by projectile caliber, kinetic energy, and explosive filler mass so `7.62/7.7 mm << 12.7/13 mm << 15/20 mm << 30 mm` (verified on Spitfire Mk IX and B-17G `WingInnerL` detach counts in [spec 0071](../specs/0071-advanced-damage-and-friendly-fire.md)).

### 3. Progressive `EquipmentFailureFlags` & `44 B` wire frame
- `AirframePartId.cs` adds `[Flags] EquipmentFailureFlags : ushort` (`Electrical`, `Hydraulics`, `Instruments`, `Radio`, `GunsLeft`, `GunsRight`, `GunsNose`, `ControlCables`, `EngineControls`, `FuelTransfer`, `CockpitSmoke` — bits `0..10`).
- `AirframeDamageState.BurningMask` (`uint`) reserves bits `0..2` for fuel-zone fires (`Main`/`WingL`/`WingR`), bits `3..6` for per-engine fires (`Engine0..3`), and bits `8..10` for active tank leaks. Persistent zone/engine fire exposure progressively triggers equipment failures and spreads unextinguished engine fire to center zone `0`.
- `NetAirframeDamage` (`NetProtocol.cs`, message type `29`) grows from `42` to **`44` bytes** (`ushort EquipmentFailureMask` at bytes `42..43`), staying within ADR-0020's `<= 45 B` budget and `< 1 KB/s` in 64-player combat.

### 4. Delayed thermal/oil engine failures & finite single-drain fuel leaks
- `IEngineModel` adds `ThermalWear` (`0..1`), `OilPressurePsi`, and `FuelStarved` across piston, jet, and rocket models.
- Piston coolant/oil loss heats the engine, accumulates irreversible wear, misfires/sputters deterministically (`DeterministicMath.Sin`) past `0.35`, derates smoothly, and permanently seizes at `1.0` (throttling back reduces heat and wear rate). Jet oil loss raises bearing friction/EGT to seizure.
- Tank leaks drain **once** via `AirframeDamage.EffectiveFuelLeakKgPerSecond(State.FuelKg)` when `!IsIntact` (removing the double-leak path). Per-tank finite depletion stops that tank's leak and starves fuel-fed zone fires when emptied; dry pistons spin down (`RPM → 0`), and dry jets produce windmill drag only (zero ghost thrust).

### 5. Intact fast-path & geometric `!IsIntact` envelope degradation
- `AircraftSimulator.Damage.cs` evaluates per-surface jam/free-float/detach forces, asymmetric wing/flap lift loss, earlier stall and asymmetric wing drop, induced/exposed-hinge drag, reduced roll/pitch/yaw damping, detached-propeller zeroing (thrust, torque, gyro, P-factor, swirl, propwash, windmill drag), equipment couplings, and `WeaponSystem.DisabledSlotMask` **only** when `!AirframeDamage.IsIntact`. Intact aircraft and all 33 takeoff goldens remain bit-identical.

### 6. Fleet fracture shading, fuel-leak ribbons & licensing boundary
- Exterior battle-damage rendering uses a single fleet-wide spatial shader (`game/assets/shaders/airframe_damaged.gdshader`, **Protected, ADR-0015**, all rights reserved under `LICENSE-ASSETS.md`) swapped lazily only onto damaged opaque exterior meshes, paired with `game/assets/shaders/spitfire_condensation.gdshader` `kind == 4` atomized fuel-leak mist ribbons (kinds `0..3` preserved) and engine-free pure-math `game/scripts/AirframeDamageVisualModel.cs` (**MIT**, `LICENSE`).

## Alternatives considered

| Option | Why not |
| --- | --- |
| Optional friendly-fire toggle | Creates divergent combat rules between SP/MP and allows spray-and-pray through friendly formations/flak; solving fratricide in AI aiming preserves historical realism. |
| Instant RNG engine death or infinite fuel leaks | Violates engineering-grade limp-home gameplay where pilots can throttle back, nurse a wounded radiator home, or run a punctured tank dry to starve a fire. |
| Per-aircraft baked damaged GLBs (`27×` variants) | Inflates repository and package size massively for a fixed set of breaks; a single ADR-0015 fracture shader + procedural spar/rib stubs supports every aircraft and arbitrary break combinations at near-zero size. |
| Adding a second damage message or exceeding `45 B` | Breaks ADR-0020's single event-driven `<= 45 B` wire contract; packing `EquipmentFailureFlags` (`ushort`) fits at `44 B` with zero extra packet framing. |

## Consequences

- **Higher tactical realism:** Players must watch crossing lines of fire, avoid friendly flak boxes, throttle back leaking engines, manage gun-bank/system failures, and fight asymmetric handling on wounded airframes.
- **Zero regression on intact flight:** All intact aircraft, legacy `Health`-only damage tests, and all 33 takeoff goldens remain bit-identical.
- **Wire protocol bump:** `NetAirframeDamage` changes from `42` to `44` bytes; multiplayer clients and servers must match the updated layout.
- **Explicit ADR-0015 separation:** `airframe_damaged.gdshader` is registered as Protected (all rights reserved) while `AirframeDamageVisualModel.cs` and simulation code remain MIT.

## Note (2026-12-30): §3–5 refined by ADR-0068

[ADR-0068](0068-damage-coupled-flight-dynamics-systems-and-fire.md) (Specs [`0156`](../specs/0156-damage-coupled-aerodynamics-and-mass-properties.md)–[`0160`](../specs/0160-damage-multiplayer-sync-blasts-visuals-audio-and-ai.md)) preserves §1–2 (always-on friendly fire and caliber-scaled ballistics), §6 (ADR-0015 protected fracture shader separation), and the `44 B` `TypeAirframeDamage = 29` base frame while refining §3–5 with explicit `coolingType`/prop-governor/radial/jet/rocket thermodynamics, orifice fuel leaks and real tank topology, physical multi-zone fire and thermal spar burn-through, finite historical extinguishers, decomposed strip-delta aerodynamics, and additive `TypeAirframeDamageExt = 56` / `TypeInputSystems = 57` sync.
