# 0071 — Realistic friendly fire, caliber ballistics & advanced airframe damage

**Status:** active
**Updated:** 2026-12-22
**Area:** flight-model, combat, net, rendering, aircraft data, docs

## Goal

Make air combat damage, propulsion failures, fuel leakage, visual destruction, and friendly fire follow real WW2 physics end to end across single-player and multiplayer: projectiles, flak, and bombs never discriminate friend or foe once fired (while AI fire discipline still avoids aiming at or through friendlies), weapon lethality scales accurately by caliber (`7.62/7.7 mm` through `30 mm`), fires and hits progressively knock out onboard equipment and flyable handling, damaged engines overheat and seize over time rather than dying instantly, and leaking tanks drain finite fuel cleanly to zero. Intact flight and all 33 takeoff goldens remain bit-identical.

## Current state

Stage 1 (`5006b2d6`, `e8438191`, `d60b3480`, `891c8a35`) is complete and green at **`3,532 / 3,532 PASS`** (`dotnet test tests/IronSkies.FlightModel.Tests -c Release`):

- **Caliber ballistics & fleet belt wiring (`5006b2d6`):** `game/assets/weapons/ammunition.json` expanded to **`28` cartridges** (`+6`: `15mm-mg151-15-ap`, `15mm-mg151-15-heit`, `30mm-mk103-minengeschoss`, `30mm-mk103-apcr`, `762-shkas-ball`, `762-shkas-api`) and **`12` belts** (`+3`: `lw-mg17-fighter`, `lw-mg151-15`, `lw-mk103-heavy`). Historical `beltId` is wired into all **`117` fixed weapons** (`23` `aircraft.json`) and **`45` turret barrels** (`11` `gunners.json`). `BallisticHitResolver` scales structural damage, armor penetration, tank puncture area, and fluid leaks explicitly by caliber/KE/explosive mass.
- **Friendly-fire core (`5006b2d6`):** `GunnerSystem` keeps `SelectTarget` hostile-only and `FriendInLine` hold-fire, adds `AddFriendlyHitTarget(DamageTarget)` (preallocated, zero-alloc), and resolves hits through `BallisticHitResolver` when airframe hitboxes are attached. `AaaBatteryModel` keeps faction filtering during aiming (`Step`) and removes `ShooterFaction` immunity in `AdvancePendingBursts` so flak shrapnel damages any aircraft inside the burst radius.
- **Stage 1 hits-to-detach (`WingInnerL`, `CaliberAndFriendlyFireTests`):**

| Target | `7.7 mm` | `12.7 mm` | `20 mm` M-Geschoss | `30 mm` MK 108 | `30 mm` MK 103 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Spitfire Mk IX | 97 | 14 | 5 | 1 | — |
| B-17G | 309 | 42 | 14 | 4 | 4 |

  (Spitfire Mk IX `TailplaneL` `30 mm` = `1`; `AileronL` `20 mm` Hispano HEI rear = `2`.)

- **Systems, fires, thermal wear & finite leaks (`d60b3480`, `891c8a35`):**
  - `EquipmentFailureFlags : ushort` (`AirframePartId.cs`, bits `0..10`): `Electrical`, `Hydraulics`, `Instruments`, `Radio`, `GunsLeft`, `GunsRight`, `GunsNose`, `ControlCables`, `EngineControls`, `FuelTransfer`, `CockpitSmoke`.
  - `AirframeDamageState`: per-engine fires (`BurningMask` bits `3..6`), fuel-zone fires (`0..2`), active tank leaks (`8..10`), finite per-tank fuel depletion (`TankFuelFraction`, `EffectiveFuelLeakKgPerSecond`, `IsTankActivelyLeaking`), fire-heat exposure curves triggering progressive equipment failures, and unextinguished engine fire spreading to center zone `0`.
  - `NetAirframeDamage` (`NetProtocol.cs`): `42 → 44` bytes (adds `ushort EquipmentFailureMask` at bytes `42..43`, within [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md) `<= 45 B` cap).
  - `IEngineModel` adds `ThermalWear`, `OilPressurePsi`, `FuelStarved`: piston coolant/oil loss heats, accumulates irreversible wear, sputters past `0.35`, derates smoothly, and permanently seizes at `1.0` (throttling back slows heating/wear); jet oil loss raises bearing friction/EGT to seizure. Eliminated double fuel-leak drain and dry jet ghost thrust (dry piston RPM → `0`, dry jet windmill drag only); empty tanks stop leaks and starve fuel-fed zone fires.
  - `AircraftSimulator.Damage.cs`: `!AirframeDamage.IsIntact`-gated surface jam/free-float/detach aero, asymmetric wing/flap lift loss, earlier stall & wing drop, induced/exposed-hinge drag, reduced roll/pitch/yaw damping, detached propeller zeroing thrust/torque/gyro/windmill drag, equipment couplings, and `ComputeDisabledWeaponSlotsMask()` wired to `_weapons.DisabledSlotMask` (`891c8a35`).
- **Shaders & pure-math visual model (`e8438191`):** Protected [ADR-0015](../adr/0015-open-code-protected-assets.md) `game/assets/shaders/airframe_damaged.gdshader` (`292` lines; jagged metal-tear `discard`, curled soot/ember rims, interior cavity tint, oil streaks), `game/assets/shaders/spitfire_condensation.gdshader` `kind == 4` atomized fuel-leak mist ribbons (kinds `0..3` unchanged), and engine-free zero-alloc `game/scripts/AirframeDamageVisualModel.cs` (`341` lines; fracture bounds, break-stub caps, control-surface droop/flutter, tank/engine/zone anchors).

## Requirements and constraints

- **Determinism & zero allocation:** `DeterministicMath` only, fixed `1/240 s` step, no `float`/FMA/transcendentals in `src/IronSkies.FlightModel`, `0 B` heap allocation in `AircraftSimulator.Step` and per-frame visual loops ([ADR-0007](../adr/0007-csharp-runtime.md)).
- **Bit-identical intact flight:** All 33 takeoff goldens and intact `AirframeDamage.IsIntact` paths must stay unchanged.
- **Networking budget:** `NetAirframeDamage` stays `<= 45 B` (`44 B`, `< 1 KB/s` in 64-player combat) on existing message type `29`.
- **Licensing ([ADR-0015](../adr/0015-open-code-protected-assets.md)):** `game/assets/shaders/airframe_damaged.gdshader` and `spitfire_condensation.gdshader` are project-original protected assets (all rights reserved, `LICENSE-ASSETS.md`); C# runtime code (`src/`, `game/scripts/`) is MIT (`LICENSE`).
- **File size ratchet:** New/non-baselined files `<= 1,200` lines; baselined files (`AircraftSimulator.cs`, `NetProtocol.cs`, `NetworkServer.cs`, `SpitfireCombatFx.cs`) stay within `tools/file_size_baseline.json`.
- **Package size:** Negligible delta (two compact text shaders and C# partial modules; zero new binary textures or meshes).

## Plan

### Stage 1 — Simulation core, ammo data, shaders & visual model (`891c8a35`)

1. [x] Expand `ammunition.json` (`28` cartridges, `12` belts), wire `beltId` across `117` fixed weapons (`23` `aircraft.json`) and `45` turret barrels (`11` `gunners.json`), add caliber-scaled terminal ballistics, `WeaponSystem.DisabledSlotMask`, and friendly-hit non-discrimination in `GunnerSystem` and `AaaBatteryModel` (`5006b2d6`).
2. [x] Add `EquipmentFailureFlags`, per-engine fires, active tank-leak bits, finite per-tank fuel depletion, delayed thermal/oil engine wear & seizure, zero-fuel fixes, `!IsIntact` envelope degradation, and 44-byte `NetAirframeDamage` (`d60b3480`).
3. [x] Author protected ADR-0015 `airframe_damaged.gdshader`, add `kind == 4` atomized fuel-leak mist ribbons to `spitfire_condensation.gdshader`, and add engine-free `AirframeDamageVisualModel.cs` + unit tests (`e8438191`).
4. [x] Wire `DisabledSlotMask`, `IgniteEngine`, and `FailEquipment` across Stage 1 (`891c8a35`); verify `3,532 / 3,532` unit tests pass.

### Stage 2 — Game/MP wiring, FX & cockpit/HUD UX

5. [ ] Wire SP/MP universal physical friendly fire (`Wingman` `DamageTarget`, cross-aircraft target wiring, AI hold-fire cone, `GunnerSystem` `AmmoCatalog` & `AddFriendlyHitTarget`, living-world wingmen AAA targets, `LivingWorldCatalogs.ApplyAirframeHazard`), equipment-failure HUD/cockpit/radio UX, 44-byte `NetAirframeDamage` broadcast/remote application, and `--damage-showcase-dir` verification harness (`game-combat-mp`).
6. [ ] Wire detached/jammed/free-floating control surface rigs, per-part `AirframeDebrisModel` chunks, lazy `airframe_damaged.gdshader` exterior swap, pooled internal spar/rib break stubs, `kind == 4` fuel-leak vapor ribbons, per-engine smoke/steam/fire plumes (`SpitfireCombatFx.DamagePlumes.cs`), and electrical/instrument failure visuals (`visuals-fx`).

### Stage 3 — Verification, GPU QA & merge gate

7. [ ] Run `--damage-showcase-dir` GPU QA captures (fuel leak + smoke, blazing engine/wing fire + dead cockpit instruments/status tags, severed wing/surfaces + spar stubs + tumbling debris) and verify runtime assertions (friendly hit, `7.7 mm` vs `30 mm` delta, delayed seizure, finite leak stop).
8. [ ] Run full 13-check `tools/run_gates.sh` on merged `main` (and flip spec status to `done`).

## Acceptance and verification

```bash
dotnet test tests/IronSkies.FlightModel.Tests -c Release   # Stage 1: 3,532 / 3,532 PASS
dotnet build game/IronSkies.Game.csproj
python3 tools/check_docs.py
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
python3 tools/check_takeoffs.py                          # all 33 takeoff goldens unchanged
# Stage 3 GPU QA (wrapped in flock /tmp/iron-skies-gpu.lock):
#   godot --path game -- ... --damage-showcase-dir <dir>
./tools/run_gates.sh                                     # full 13-check gate on merged main
```

## Risks and decisions

- Architectural contract recorded in [ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md), extending [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md) and [ADR-0017 §2](../adr/0017-airframe-damage-and-ground-contact.md).
- **Wire bump:** `NetAirframeDamage` grows from `42` to `44` bytes (still `<= 45 B` ADR-0020 ceiling); client and server must ship the same protocol build.
- **No arcade friendly-fire toggle:** Projectiles/flak/bombs are strictly physical once released; avoiding fratricide is the job of player/AI/gunner/AAA fire discipline.
- **Intact fast path:** Legacy `Health`-only damage leaves `AirframeDamage.IsIntact == true`, keeping existing tests and takeoff goldens bit-identical while full 32-part hits use single-drain finite leaks and per-surface aero.
- **Shader fallback:** `AircraftVisual.DamageFracture.cs` switches only damaged exterior opaque meshes onto `airframe_damaged.gdshader` and guards against missing shaders so intact aircraft keep zero extra draw/material overhead.

## Remaining work

- Finish and merge Stage 2 branches (`game-combat-mp` and `visuals-fx`).
- Execute Stage 3 `--damage-showcase-dir` GPU QA captures, inspect screenshots, confirm runtime assertions, and run full 13-check `tools/run_gates.sh` on merged `main`.
- Flip status from `active` to `done` after Stage 3 passes.

## Changelog

- 2026-12-22 — `5006b2d6` — Expanded `ammunition.json` (`28`/`12`), wired `beltId` (`117` fixed + `45` turret barrels), caliber terminal ballistics, `DisabledSlotMask`, and friendly-fire core.
- 2026-12-22 — `e8438191` — Added protected ADR-0015 `airframe_damaged.gdshader`, `spitfire_condensation.gdshader` `kind == 4` fuel-leak mist ribbon, and `AirframeDamageVisualModel.cs`.
- 2026-12-22 — `d60b3480` — Added `EquipmentFailureFlags`, per-engine fires, finite per-tank leaks, delayed thermal/oil engine wear & seizure, `!IsIntact` envelope degradation, and 44-byte `NetAirframeDamage`.
- 2026-12-22 — `891c8a35` — Wired `DisabledSlotMask`, `IgniteEngine`, and `FailEquipment` across Stage 1 (`3,532 / 3,532 PASS`).
