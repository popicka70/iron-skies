# 0034 — Combat simulation, ballistics, payloads and in-flight structural damage

**Status:** active (Phases 0–5 complete + Phase 6 runtime debris/cutout framework; per-type GLB cut-outs optional future art follow-up)
**Updated:** 2026-12-13
**Area:** flight-model, combat, net, rendering, aircraft data

## Goal

Turn Iron Skies' placeholder M0 gun/damage mechanics into a historically grounded, deterministic, 64-player-capable WW2 combat simulation covering fleet-wide armament payloads, aerodynamic gun ballistics and belts, multi-layer component damage, in-flight overspeed/over-G structural failure with part separation, and high-readability tracer/impact/debris visuals.

## Current state

- **Completed in Phase 0 (2026-12-13):**
  - Research archive published under [`docs/research/combat-and-armament/`](../research/combat-and-armament/README.md) (`aircraft-payloads.md`, `weapon-ballistics-and-efficiency.md`, `weapon-visuals-and-tracers.md`, `damage-and-structural-failure.md`).
  - [`game/assets/stores/stores.json`](../../game/assets/stores/stores.json) expanded from 16 to **24** sourced WW2 stores (adding `an-m57-250`, `an-m66-2000`, `uk-mc-250`, `sc-1000`, `wgr-21`, `tank-300l-lw`, `tank-30imp-slipper`, `tank-90imp-slipper`).
  - `loadouts.json` presets shipped across **25/26** fleet aircraft (`c47` kept unarmed as the absent-file baseline); validated by `StoreLoaderTests`, `LoadoutLoaderTests`, `MosquitoFb6LoadoutTests`, `Me262DataTests`, and `Ar234DataTests`.
  - Architectural decisions proposed in [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md), [ADR-0020](../adr/0020-inflight-structural-failure-and-damage-model.md), and [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md).
- **Pre-existing minor visual follow-up noted:** `StoreVisual.IsAxis` (`game/scripts/StoreVisual.cs`) currently checks only `bf109`, `fw190`, `ju88` — extend to `ar234`, `bf110`, `he111`, `ju52`, `me262` when Phase 5/6 updates combat presentation.

## Requirements and constraints

- **Determinism & zero allocation (`AGENTS.md`, ADR-0002, ADR-0007):** `src/IronSkies.FlightModel` stays engine-free; `AircraftSimulator.Step` allocates `0 B` and uses `DeterministicMath` only.
- **Networking (`ADR-0004`, `ADR-0020`):** `0 B/s` bullet replication; `<= 45 B` event-driven damage updates (`< 1.0 KB/s` per client in 64-player combat inside the shared `32 KB/s` budget); `<= +0.5 ms` server tick overhead; server-confirmed irreversible detaches `<= 1 RTT`.
- **Rendering (`ADR-0021`):** `<= 0.40 ms` GPU budget for tracers + smoke ribbons + muzzle flashes; `0` draw calls when idle; ADR-0015 asset licensing on all new shaders/break-pieces.

## Plan

0. [x] **Phase 0 — Research archive & fleet payload presets:** 4-part research archive, 8 new stores in `stores.json`, historical `loadouts.json` across all 25 combat/auxiliary aircraft, unit tests, and proposed ADR-0019..0021.
1. [x] **Phase 1 — Gun ballistics, convergence & ammunition belts (`ADR-0019`):**
   - Added `game/assets/weapons/ammunition.json` (22 cartridges, 9 belts) and deterministic `RoundIndex` belt cycling (`AmmunitionDefinition.cs`).
   - Added quadratic aerodynamic drag (`DeterministicMath`) + wind coupling in `WeaponSystem.Step` and per-aircraft `convergenceDistanceM` harmonization.
   - Added optional `loadouts.json` gun-pod *Rüstsätze* (`WeaponAdditions`) and primary/secondary `WeaponFireMask` triggers.
2. [x] **Phase 2 — Multi-layer hitboxes & `AirframeDamageState` (`ADR-0017` §2, `ADR-0020`):**
   - Built procedural + optional `damage.json` OBB layout (`AirframeHitboxLayout.cs`), 32-part hierarchy + cascade detachments (`AirframePartId.cs`, `AirframeDamageState.cs`), oblique AP ricochet/penetration & HE blast solver (`BallisticHitResolver.cs`), self-sealing tanks, piston thermal seizure (`EngineModel`), and `DamageModel` legacy adapter.
3. [x] **Phase 3 — In-flight structural failure & aerodynamic/mass coupling (`ADR-0020`):**
   - Populated sourced `vneIasMs`, `criticalMachLimit`, `limitLoadPositiveG`, `limitLoadNegativeG`, `vfeFlapsMs`, `vleGearMs` across all 26 `aircraft.json` files.
   - Implemented 3-stage overspeed/flutter, `V_FE`/`V_LE` flap/gear tear-off, combat-weakened over-G spar snapping, panel lift/drag/stability scaling, and event-driven `AirframeMassProperties` CoG/inertia updates (`StructuralEnvelopeEnabled` separates synthetic wind-tunnel aero probes).
4. [x] **Phase 4 — Multiplayer damage protocol & SP/MP sync (`ADR-0020`):**
   - Added 42-byte event-driven `TypeAirframeDamage = 29` codec in `NetProtocol.cs`, SP/MP `DamageTarget` hitbox/state binding (`Main.cs`, `NetworkServer.cs`), and client `AllowIrreversibleStructuralFailure = false` enforcement (`MultiplayerMain.cs`, `NetworkClient.cs`).
5. [x] **Phase 5 — Tracer shader, smoke ribbons, *Zerleger* airburst & `StoreVisual.IsAxis` (`ADR-0021`):**
   - Added `TracerVisualModel.cs`, protected `tracer_streak.gdshader` & `tracer_smoke.gdshader` (screen-space floor, ignition delay, burnout, dim *Glimmspur*), `Airburst` puffs (`BallisticImpactFxModel.cs`), player twilight/night muzzle flash light (`CombatVisual.cs`), and all-8 Axis prefixes in `StoreVisual.IsAxis`.
6. [~] **Phase 6 — Break-piece runtime & pooled debris (`ADR-0021`, gated per type per ADR-0009):**
   - Implemented pooled 96-piece client debris kinematics (`AirframeDebrisModel.cs`) and `Part_*`/`Stub_*` node visibility switching in `AircraftVisual.cs`; individual Blender split-mesh `Part_*`/`Stub_*` cut-outs remain optional per-type art waves.

## Acceptance and verification

```bash
# Phase 0 (active now)
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj
python3 tools/check_docs.py
python3 tools/check_licenses.py
tools/run_gates.sh --jobs 2

# Phases 1–4 targets (once ADRs accepted)
# - AllocationTests: 0 B inside AircraftSimulator.Step across combat, overspeed, over-G, and detachment
# - Headless B-17G lethality calibration: ~3-5 MK 108, ~15-25 20mm, ~35-60+ .50 M2 hits
# - Spitfire outer-wing detachment: full opposite aileron cannot arrest roll divergence
# - 64-client combat soak: <= +0.5 ms/tick CPU, < 1.0 KB/s damage wire traffic per client
```

## Risks and decisions

- **ADR sign-off gate:** Phases 1–6 do not touch `src/IronSkies.FlightModel` or `NetProtocol` until the owner accepts ADR-0017 §2 and ADR-0019..0021.
- **Golden re-pinning:** Adding projectile drag (Phase 1) and structural limits/component damage (Phases 2–3) intentionally updates `--gunner-test` and combat test goldens; all 27 takeoff goldens and `--mission-test` remain invariant unless an aircraft's unladen aero/mass changes.

## Remaining work

1. Optional follow-on art waves: split named `Part_*` / `Stub_*` sub-meshes inside hero `.glb` Blender builders (`ADR-0009`) and optional 64-client stress test automation for peak combat burst wire measurement.

## Changelog

- 2026-12-13 — `5e39a9ff`..`ac99de00` — Implemented Spec 0034 Phases 1–5 + Phase 6 debris/node-switch runtime (`ammunition.json`, quadratic ballistics & belts, 32-part OBB damage & systems, sourced 26-aircraft structural limits, 42-byte `TypeAirframeDamage`, tracer/smoke shaders, airburst puffs, pooled debris, all-8 Axis `StoreVisual.IsAxis`); re-pinned `--gunner-test` gate golden (`rounds=9788 hits=17` -> `rounds=6828 hits=21 deterministic`).
- 2026-12-13 — `feature/combat-simulation-research-and-adrs` — Phase 0 complete: 4-part combat research archive, 8 new stores in `stores.json`, fleet `loadouts.json` presets across 25/26 aircraft, and proposed ADR-0019..0021 + Spec 0034.
