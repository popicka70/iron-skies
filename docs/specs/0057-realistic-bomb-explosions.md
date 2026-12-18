# 0057 — Realistic bomb explosions, shockwaves, debris, plumes & secondary fires

**Status:** proposed
**Updated:** 2026-12-18
**Area:** rendering, combat, flight-model, net, audio, docs

> **Research & related docs:** [WW2 Bomb Explosion Realism Study](../research/bomb-explosions-realism.md), [Payload Reference](../research/combat-and-armament/aircraft-payloads.md), [ADR-0002](../adr/0002-flight-model.md), [ADR-0007](../adr/0007-csharp-runtime.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0015](../adr/0015-open-code-protected-assets.md), [ADR-0016](../adr/0016-destructible-buildings-sync.md), [ADR-0019](../adr/0019-weapons-ballistics-and-payloads.md), [ADR-0021](../adr/0021-combat-visuals-tracers-and-audio-sync.md), [Spec 0022](0022-destructible-buildings.md), [Spec 0054](0054-train-bombing-bombbay-and-promo-set.md), [`docs/wiki/rendering-and-performance.md`](../wiki/rendering-and-performance.md).

## Goal

Replace Iron Skies' uniform, surface-blind detonation puffs with a unified, physically scaled WW2 bomb explosion pipeline covering actinic flash, Mach-stem shockwave dust scour and humidity-gated Wilson condensation clouds, ballistic debris/ejecta with trailing dust whips, buoyant toroidal-vortex smoke plumes, hydrodynamic water columns, surface-appropriate craters, and delayed flammability-gated secondary fires across all bomb sizes, warhead/filler types, and target mediums in single-player and multiplayer (flat and `--globe`).

## Current State

- [`StoreSystem.cs`](../../src/IronSkies.FlightModel/Combat/StoreSystem.cs) emits a 3-field `DetonationEvent(Vec3 Position, double Radius, double ExplosiveKg)` with no warhead class, filler chemistry, impact medium, impact velocity, or buried/delay state; full drop tanks are treated as inert (`Inert = station.Store.IsDropTank`).
- [`StoreDefinition.cs`](../../src/IronSkies.FlightModel/Combat/StoreDefinition.cs) and [`stores.json`](../../game/assets/stores/stores.json) hold `24` stores (`16` explosive, `8` drop tanks) without `warheadType`/`explosiveType`, AP/SAP delayed-fuze bombs, or incendiary bombs.
- [`StoreVisual.cs`](../../game/scripts/StoreVisual.cs) (`1,261 / 1,300` ratchet lines) clamps `blastScale = Clamp(Radius / 15.0, 0.55, 1.8)` (crushing `1,360 kg` `uk-hc-4000` to `1.8×`), runs `2.60 s` steady-fire tongues (`structure_fire.gdshader`), emits only `12` tiny embers with zero ballistic debris/whips, zero shockwave/Wilson cloud, identical brown dirt + static `scorch.png` decals on water/concrete/snow, `+0.55` hard-coded east wind, `20 s` plume lifetime, and per-frame `MultiMesh.SetInstanceTransform` calls.
- [`StructureDamageFx.cs`](../../game/scripts/World/StructureDamageFx.cs) (`1,021` lines) duplicates remote multiplayer bursts (`5.5 s`, `12` puffs, `<= 2.0×`) from the `35 B` `TypeStructDetonation` packet ([`DestructionNetProtocol.cs`](../../src/IronSkies.FlightModel/Net/DestructionNetProtocol.cs)). [`WorldDestructionState.cs`](../../src/IronSkies.FlightModel/World/WorldDestructionState.cs) ignites buildings instantaneously with no kindling ramp, warhead incendiary factor, weather modulation, or non-building secondary fires (forests or fuel pools).

## Requirements and Constraints

- **Engine-free deterministic core (`ADR-0002`, `ADR-0007`):** Scaling, surface classification, and flammability math in `src/IronSkies.FlightModel` use `double` + `DeterministicMath` only, `0 B/step` heap allocation, bit-identical replays, and preserve existing `--strike-test`, `--gunner-test`, and `StoreReleaseTests` damage goldens until any explicitly re-pinned data step.
- **Zero-allocation rendering & GPU budget (`ADR-0021`, `rendering-and-performance.md`):** `0 B/frame` managed allocation (`./tools/run_gates.sh --only alloc`); bulk `MultiMesh.Buffer` uploads only (never per-frame `SetInstanceTransform` on populated multimeshes); `Visible = false` (`0` draw calls) when idle; total detonation VFX GPU cost **`<= 0.80 ms` at 1080p High / `<= 1.20 ms` at 4K High** during a 12-bomb heavy-bomber stick (`b17g` / `lancaster-b1`), with quality-preset budgets (`Low`/`Medium`/`High`/`Ultra`).
- **File-size ratchet (`Spec 0039`, `tools/check_file_sizes.py`):** Do **not** grow `StoreVisual.cs` (`1,261 / 1,300`) or `DestructionNetProtocol.cs` (`1,449 / 1,562`). Build focused modules (`<= 1,200` lines each): `DetonationFxModel.cs`, `SurfaceFlammabilityModel.cs`, `DetonationFxSystem.cs` (+ `.Debris.cs`, `.Water.cs`), and `DestructionNetProtocol.DetonationV2.cs` (if needed).
- **Protected assets & licensing (`ADR-0015`):** All new shaders (`blast_shockwave.gdshader`, `detonation_debris.gdshader`, `detonation_crater.gdshader`, `water_plume.gdshader`) and procedural textures are project-original (`LICENSE-ASSETS.md`); `check_licenses.py` stays green.
- **Multiplayer & `--globe` parity (`ADR-0014`, `ADR-0016`):** One unified `DetonationFxSystem` serves local stores, AI bombers, and remote `TypeStructDetonation` events identically in flat and `--globe` tangent frames, keeping `TypeStructDetonation` compact (`<= 42 B`) and destruction sync `<= 4 KB/s` per client.

## Plan

### Wave 0 — Ordnance Metadata, Enriched Events & Surface Classification (Engine-Free Core)
1. [ ] **Store warhead & filler metadata:** Add `WarheadClass` (`GeneralPurpose`, `MediumCapacity`, `HighCapacity`, `ArmorPiercing`, `SemiArmorPiercing`, `IncendiaryThermite`, `IncendiaryOil`, `RocketHe`, `FuelTank`), `ExplosiveFillerKind` (`Tnt`, `Amatol`, `RdxCompB`, `Aluminized`, `ThermiteMagnesium`, `HydrocarbonFuel`), and `ImpactMediumKind` (`SoilGrass`, `DrySand`, `Mud`, `Snow`, `ConcreteTarmac`, `UrbanStructure`, `ForestWoodland`, `Water`) to `StoreDefinition.cs` / `StoreLoader.cs`; annotate all `24` stores in `game/assets/stores/stores.json` with backward-compatible defaults + unit tests.
2. [ ] **Enriched `DetonationEvent` & surface classification:** Expand `DetonationEvent` (zero-alloc value struct with `WarheadClass`, `ExplosiveFillerKind`, `ImpactMediumKind`, `FuzeDelaySeconds`, `ImpactVelocity`, `IsBuriedOrInterior`, `FuelMassKg`); emit a `KineticImpact` puff on delayed-fuze ground/structure entry and a fuel-deflagration event for jettisoned drop tanks carrying `FuelRemainingKg > 5 kg`; classify hit medium deterministically from `ISurfaceMaterialQuery`, `IStructureImpactHandler`, and optional forest query.
3. [ ] **Historical AP/SAP & incendiary stores:** Add historically sourced new store archetypes (`uk-sap-500` or `pc-500` delayed-fuze AP/SAP, `uk-sbc-4lb` / `ab-250-inc` magnesium-thermite incendiary canisters, `an-m76-500-inc` gelled oil incendiary) to `stores.json` and select aircraft `loadouts.json` presets with handbook citations and validation tests.

### Wave 1 — Scaling Model, Unified Renderer, Actinic Flash, Shockwave & Wilson Cloud
4. [ ] **Engine-free `DetonationFxModel.cs`:** Implement deterministic Hopkinson–Cranz ($W_{\text{eq}}^{1/3}$) scaling across all `WarheadClass` × `ExplosiveFillerKind` × `ImpactMediumKind` combinations (flash peak, fireball diameter & duration, buried/delay suppression, shockwave expansion curve & Mach-stem scour radius, humidity-gated Wilson condensation envelope, ejecta/water column height, crater diameter, stabilized plume height & lifetime) + comprehensive unit tests.
5. [ ] **Unified `DetonationFxSystem` & Layer 1 (Actinic Flash + Core):** Replace split detonation bursts in `StoreVisual.cs` and `StructureDamageFx.cs` with one pooled, bulk-`MultiMesh.Buffer` renderer wired in `Main` and `MultiplayerMain` (flat + `--globe` tangent frames, distance-adaptive LOD, pooled `OmniLight3D` flash bounce calibrated for `AgX` day/dusk/night).
6. [ ] **Layer 2 (`blast_shockwave.gdshader`) — Mach-Stem Dust Ring & Wilson Cloud:** Render the expanding ground dust scour ring (tinted by `ImpactMediumKind`) racing ahead of the plume, plus the ephemeral translucent white Wilson condensation dome gated by ambient humidity/weather (`>= ~60%` RH / overcast / rain / maritime; suppressed in `desert-clear`), and optional close-range airframe blast buffet.

### Wave 2 — Ballistic Debris, Ejecta Curtain & Trailing Dust Whips
7. [ ] **Layer 3 (`detonation_debris.gdshader` + `DetonationFxSystem.Debris.cs`):** Simulate zero-alloc parabolic trajectories for soil clods, masonry chunks, timber splinters, snow chunks, and white-hot steel/aluminum fragments shaped by warhead/fuze cone angle (`45–65°` GP, `30–50°` HC, `75–88°` delayed AP/SAP geyser), paired with velocity-aligned tapered trailing dust/smoke "whips" and incendiary spark cascades.

### Wave 3 — Toroidal-Vortex Smoke Plumes & Water Column Hydrodynamics
8. [ ] **Layer 4 (`smoke_plume.gdshader` upgrade) — Buoyant Stem & Mushroom Cap:** Implement true Hopkinson–Cranz plume scale and `15–150 s` lifetime with distance LOD, filler-accurate palettes (black TNT soot, brownish-grey Amatol, white-streaked aluminized Torpex/Trialen, pitch-black hydrocarbon oil), real mission `Weather` wind advection & shear, toroidal vortex roll-over cap, and surface-tinted base dust skirt.
9. [ ] **Layer 5 (`water_plume.gdshader` + `DetonationFxSystem.Water.cs`) — Water Detonations:** Implement Cole/Glasstone surface/shallow water plume hydrodynamics: translucent base spray dome, hollow aerated white water column (`12–20 · W_eq^(1/3)` m) with brief dark gas vent at crown, gravity rain-down collapse, and persistent concentric white surface foam ring (zero fire, zero soot column, zero crater decal).

### Wave 4 — Surface-Aware Craters & Flammability-Gated Delayed Secondary Fires
10. [ ] **Layer 6a (`detonation_crater.gdshader` + pooled ring buffer):** Replace the 16-slot unshaded `scorch.png` quad with a depth-blended, yield- and medium-scaled crater ring (`<= 128` active craters: rimmed dark pit on soil/grass/sand, shallow pale spall mark on concrete/tarmac, dark ring on snow, none on water).
11. [ ] **Layer 6b (`SurfaceFlammabilityModel.cs` + delayed secondary fires):** Add `2.5–15 s` blast-snuff kindling ramp on `WorldDestructionState` / `StructureDamageFx` building fires; apply warhead incendiary multiplier (`Incendiary` > `Aluminized`/`HC` > `GP` > `AP`) modulated by `WorldSurfaceWeatherModel` wetness, rain, and snow; add non-building secondary fire emitters for dry woodland/forests (`ForestStreamer.CanopyHeightAt`) and burning fuel/oil pools (oil incendiaries & full drop tanks), with strictly zero persistent fire on water, concrete, wet mud, or snow.

### Wave 5 — Multiplayer Sync, Acoustic Delay Audio & Visual Verification
12. [ ] **Net protocol, speed-of-sound audio & visual test harness:** Extend `TypeStructDetonation` (`<= 42 B`, protocol version bump or flag extension in `DestructionNetProtocol`) so remote clients match all warhead/filler/medium/delay cues; add `d / 343 m/s` acoustic arrival delay & yield/medium-keyed audio cues; build multi-size/multi-type/multi-surface visual capture verification across `t = 0.05..60 s` (day & dusk/night), verify `run_gates.sh`, `--only alloc`, London/Normandy GPU budgets, and update L2 wiki pages.

## Acceptance and Verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (all existing tests + new `DetonationFxModel`, `SurfaceFlammabilityModel`, `StoreSystem` medium/drop-tank/AP-delay, and `DestructionNetProtocol` tests green).
- `dotnet build game/IronSkies.Game.csproj`
- `python3 tools/check_docs.py && python3 tools/check_file_sizes.py && python3 tools/check_licenses.py`
- `./tools/run_gates.sh --only alloc` (`0 B/f` sim/combat/HUD, `0` GCs) and full `./tools/run_gates.sh` on merged `main`.
- `./tools/net_smoke_test.sh 7801` (multiplayer sync & bandwidth within `<= 4 KB/s` destruction cap).
- Reimported (`godot --headless --path game --import`) visual verification matrix inspected across `sc-50`, `an-m64-500`, `sc-500`, `uk-hc-4000`, `uk-sap-500`, incendiary, and full drop-tank drops over soil, urban buildings, forest, concrete runway, desert sand, snow, and water in clear, humid/rainy, and night conditions, plus London `High`/`Ultra` GPU pacing confirming `<= 0.80 ms` (1080p) / `<= 1.20 ms` (4K) detonation VFX budget.

## Risks and Decisions

- **Unified `DetonationFxSystem` vs keeping split `StoreVisual`/`StructureDamageFx` bursts:** Unifying into one bulk-uploaded `MultiMesh.Buffer` system eliminates duplicate shader/C# tuning, fixes `StoreVisual.cs`'s `1,261/1,300` size ceiling, and removes per-frame `SetInstanceTransform` stalls.
- **Procedural `MultiMesh.Buffer` vs Godot `GPUParticles3D`:** CPU-stepped value structs uploaded via `MultiMesh.Buffer` preserve exact determinism, instant `RenderOrigin` 16 km rebasing, and `--globe` ellipsoidal tangent frames without `GPUParticles3D` origin-rebase pops.
- **Ambient humidity proxy for Wilson condensation cloud:** Derive relative humidity deterministically from active `Weather` preset wetness/rain/cloud-cover/coastal proximity (`WorldSurfaceWeatherModel` + `SkyAtmosphereModel`) rather than adding a new ERA5 atmospheric humidity dataset.
- **Existing `stores.json` `an-m64-500` `68 kg` filler:** Keep existing `explosiveMassKg` and `damageRadiusM` intact in Wave 0 so `--strike-test` and `StoreReleaseTests` remain bit-identical unless separately re-pinned.

## Remaining Work

All Wave 0–5 implementation steps (`[ ]`) above.

## Changelog

- 2026-12-18 — Initial proposed spec authored from real-world WW2 bomb explosion physics and visual research ([`bomb-explosions-realism.md`](../research/bomb-explosions-realism.md)).
