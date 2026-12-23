# 0088 — Photoreal bomb explosions, animated shockwaves and animated target destruction

**Status:** active
**Updated:** 2026-12-23
**Area:** rendering, combat, world, structures, vehicles, maritime, vegetation, net, assets, tools

> **Related:** [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md)
> (decision record), [ADR-0040](../adr/0040-photoreal-rendering-architecture.md),
> [ADR-0041](../adr/0041-living-weather-and-cloud-light.md),
> [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [spec 0057](0057-realistic-bomb-explosions.md),
> [spec 0059](0059-realistic-bomb-blast-acoustics.md),
> [spec 0074](0074-photoreal-reference-review.md),
> [spec 0075](0075-physical-atmosphere-and-exposure.md),
> [spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [spec 0082](0082-weather-data-and-shared-cloud-field.md),
> [spec 0084](0084-cloud-light-and-shadows.md),
> [spec 0086](0086-precipitation-fog-and-storms.md).

## Goal

Upgrade Iron Skies' bomb explosions and target destruction from procedural flat-quad puffs and
single-frame ruin swaps to photorealistic, physically synchronized detonations — with an animated
3-component blast shockwave, 6-way lit pyroclastic fireballs/plumes, 3D debris and water spires,
and zero-rebuild animated destruction across all 7 destructible target classes — inside strict PC
frame-time, memory and determinism budgets.

## Current state

- **Explosion core & audio:** `DetonationFxModel.cs` (`582` L), `SurfaceFlammabilityModel.cs`
  (`158` L), `StoreSystem.cs` (`981` L) / `.Bombing.cs` (`359` L), `stores.json` (`39` stores,
  `0.52 kg` to `2,359 kg` `uk-tallboy-12000`), `DestructionNetProtocol.DetonationV2.cs` (`195` L,
  `35/42 B` `TypeStructDetonation`), and Spec 0059 `DetonationAudioSynth.cs` (`615` L, `44.1 kHz`
  Friedlander shock + rolling thunder).
- **Explosion renderer (`game/scripts/World/`):** `DetonationFxSystem.cs` (`1,164 / 1,200` L;
  `MaxActiveSlots = 32`, `MaxPlumes = 2,048`, `MaxCoreFlashQuads = 128`, `MaxFlashLights = 6`),
  `.Shockwave.cs` (`129` L, `64` flat quads), `.Debris.cs` (`315` L, `768` whips), `.Water.cs`
  (`211` L, `256` quads — 8 crossed flat cards/hit), `.Craters.cs` (`184` L, `128` `BoxMesh`
  decals), `.SecondaryFires.cs` (`188` L, `32` fires), `DetonationSurfaceClassifier.cs` (`203` L).
  Zero explosion/smoke/fire/crater textures exist on disk; all 6 bomb shaders use 2D `vnoise`
  and legacy `sun_energy / 1.4` shading; only `detonation_crater.gdshader` includes
  `volumetric_cloud_overlay.gdshaderinc`.
- **Target destruction across all 7 classes:**
  1. *Buildings & landmarks:* `StructureStreamer.DestructionOverlays.cs` (`656` L) &
     `.DestructionSync.cs` (`895` L) snap L0/L1/L2 into ruins in 1 frame (`INSTANCE_CUSTOM.zw` is
     unused `0.0f`); `.Landmarks.cs` (`709` L) calls `ResetLandmarkVisual` (`QueueFree`) before
     ruin meshes/`*_ruin.glb` finish loading.
  2. *Bridges & dams:* `StructureStreamer.SegmentedDestruction.cs` (`223` L) evicts entire 2 km
     cells/8 km blocks for generic cell bridges; landmark bridges/dams omit spans without falling
     proxies (`LandmarkKit.BridgesAndDams.cs`, `838` L). `DamReservoirAndFloodRenderer.cs` (`701` L)
     already animates drawdown, waterfalls and flood waves.
  3. *Ground vehicles & trains:* `GroundVehicleSim.cs` (`903` L) discards `LastBlastImpulse` and
     freezes hits upright; `DerailmentSolver.cs` (`283` L) alternates derail side without `blastPos`;
     `RailDamageVisual.cs` (`593` L) pops rail cuts; GLBs darken via `StandardMaterial3D` tint.
  4. *Maritime & subs:* `MaritimeVesselSim.cs` (`711` L) clamps roll at `±45°`, omits hull break-back
     and non-catastrophic fire smoke; `MaritimeVesselRenderer.cs` (`682` L) instantly hides shallow-water
     grounded `Sunk` craft.
  5. *AAA/radars/searchlights:* `AaaSiteRenderer.cs` (`548` L) swaps all destroyed units — including
     300 m AGL `BarrageBalloon`s — into static `_wreckBuf` boxes; revetments stay pristine.
  6. *Strategic facilities:* `StrategicFacilityKit.cs` (`367` L) swaps to ruptured meshes on
     `BurningOrVenting` (20–90 s before BLEVE). `StrategicPlumeRenderer.cs` (`264` L) animates 40 km plumes.
  7. *Forests & craters:* `ForestStreamer.cs` (`2,415` L) & `tree*.gdshader` have zero blast/crater
     response; craters stamp full-size at `t = 0` and project onto steep walls/vehicles.
- **Confirmed bugs to fix in-scope:** airburst misclassification at 4,000 m (`Main.LivingWorld.cs`
  + `DetonationSurfaceClassifier.cs`), BLEVE `FuelMassKg = 0` clamp (`StrategicHazardResolver.cs`),
  Tallboy `isBuried` over-suppression (`DetonationFxModel.cs`), landmark vanish-before-load,
  cell-bridge 2 km eviction, shallow-water `Sunk` vanish, floating `BarrageBalloon` wreck, and
  premature strategic ruin swap.

## Requirements and constraints

- **PC GPU / CPU / memory / disk budgets (ADR-0042 §4):**
  - Idle: **`0.00 ms` GPU, `0` draw calls, `0` screen copies, `0 B/frame` CPU**.
  - Single bomb close-up GPU delta: `<= 0.35 ms` Low (1080p), `<= 0.60 ms` Med (1080p),
    `<= 0.85 ms` High (1080p) / `<= 1.25 ms` High (4K), `<= 1.60 ms` Ultra (4K).
  - 12–40 bomb B-17 carpet stick GPU delta: `<= 0.70 ms` Low (1080p), `<= 1.10 ms` Med (1080p),
    `<= 1.35 ms` High (1080p) / `<= 1.85 ms` High (4K: shockwaves `<= 0.45`, fireball/plume
    `<= 0.75`, destruction `<= 0.50`, craters/lights/water `<= 0.15`), `<= 2.40 ms` Ultra (4K).
  - Total batched draw calls across all explosion + destruction pools: `<= 16` (`0` idle).
  - VRAM (`Low/Med/High/Ultra`): `<= 16 / 32 / 64 / 96 MiB`. Compressed disk/export growth:
    `<= 25 MiB` (target `<= 15 MiB`).
  - Sim core: `0 B/tick`, `<= 0.05 ms/tick`, bit-exact `double` + `DeterministicMath` (ADR-0007).
  - Main-thread `_Process`: `<= 0.40 ms/frame` during carpet sticks, `0 B/frame` steady-state GC
    (`--only alloc`: `0` Gen0/1/2 GCs, `phys_vis_ms = 0.000 ms`, single-pass render-time update).
- **File-size ratchet (`tools/check_file_sizes.py`, `tools/file_size_baseline.json`):** Every new
  C# and Python file stays `<= 1,200` lines. **Zero growth** in `WorldDestructionState.cs` (`2,893`),
  `ForestStreamer.cs` (`2,415`), `CombatVisual.cs` (`1,561`), `StructureObstacleField.cs` (`1,417`),
  `DestructionNetProtocol.cs` (`1,394`), `VolumetricCloudsCompositorEffect.cs` (`1,390`), and
  `DestructionInterestScheduler.cs` (`1,344`). Keep `DetonationFxSystem.cs` (`1,164`) `<= 1,200`.
- **Zero `.pck` rebuilds & protocol compatibility:** Zero changes to continental terrain/structure/
  forest/water `.pck` packs (ADR-0028), Channel 1–3 packet types, or `42 B` `TypeStructDetonation`
  size (`ImpactMediumKind.Air = 8` fits existing 4-bit field; `EntityEventKind.HullBreak = 6`
  fits the existing `byte` kind in `21 B` Channel 3 `TypeEntityEvent = 37`).
- **ADR-0015 licensing:** Offline-baked flipbooks, 6-way lightmaps, crater/debris assets, generator
  script (`tools/textures/gen_explosion_atlases.py`), and project-original VFX shaders are
  **Protected (`LICENSE-ASSETS.md`)**, never CC BY, built strictly from original/CC0/PD/MIT/Apache/BSD
  inputs (Colab via `tools/colab/` with isolated `--config` and VM teardown), with deterministic
  procedural fallbacks so clean MIT clones build and test cleanly.
- **ADR-0040 / ADR-0041 / `--globe` / Owner rules:** Work under Off/FXAA/SMAA/MSAA 2×/4×/TAA/FSR2,
  `Safe` render thread, `RenderOrigin` (`16 km`), and `--globe` tangent frames. Include
  `volumetric_cloud_overlay.gdshaderinc` in all transparent explosion/water/crater shaders; hook
  `SkyAtmosphereState`, `WorldSurfaceWeatherModel` (upgradeable to Spec 0082 `CloudFieldModel`),
  Spec 0076 `direct_sun.gdshaderinc`, Spec 0075 aerial perspective, and Spec 0086 "reduce flashes"
  clamp. Camera blast jolt strictly respects `cockpit_camera_shake`
  (`GameSettings.CockpitCameraShakeEnabled`, default `false`). Nothing hangs or vanishes
  in mid-air.

## Design (module plan)

All new runtime logic lives in dedicated `<= 1,200`-line modules or `partial` classes so no
ratcheted file grows:

- **Engine-free core (`src/IronSkies.FlightModel/`):**
  - `Combat/TargetCollapseModel.cs` *(new)* — deterministic collapse modes, fracture timings,
    hinged span/dam-block trajectories, shock-arrival kinematics (`ComputeShockArrivalSec`,
    Sedov–Taylor -> `343 m/s`), `0 B/tick`.
  - `Vehicles/AnalyticTumbleSolver.cs` *(new)* — shared zero-alloc 30 Hz ground-vehicle blast
    throw, hop, yaw spin and `90°/180°` rollover solver.
  - Additive updates in non-ratcheted files: `StoreDefinition.cs` (`ImpactMediumKind.Air = 8`),
    `DetonationFxModel.cs` (`Air`, Sedov–Taylor front, Tallboy subterranean heave),
    `StrategicHazardResolver.cs` (BLEVE `FuelMassKg`), `GroundVehicleSim.cs`, `DerailmentSolver.cs`,
    `MaritimeVesselSim.cs` (`IsHullBroken` + `EntityEventKind.HullBreak = 6` in `EntityNetProtocol.cs`).
- **Explosion & shockwave renderer (`game/scripts/World/`):**
  - `ShockwaveRefractionCompositorEffect.cs` *(new)* — `PostTransparent` compute pass over
    `GetColorLayer(0, useMsaa)` + resolved reverse-Z depth (`0` idle cost, skips `< 256×144`
    auxiliary `SubViewport`s, 6-frame deferred RID retirement) with spatial `hint_screen_texture`
    dome fallback switch.
  - `DetonationFxSystem.ShockBus.cs` *(new partial)* — `ActiveShockwaves` + `16`-slot detonation
    epicenter ring buffer synchronizing buffet (`cockpit_camera_shake` / `GameSettings.CockpitCameraShakeEnabled` gated), Spec 0059 audio and wave-triggered destruction.
  - `DetonationFxSystem.BlastLights.cs` *(new partial)* — Kelvin blackbody HDR ratios against
    `SkyAtmosphereState` + top-4 analytic blast bounce light uniform array.
  - `DetonationFxSystem.Chunks.cs` *(new partial)* — pooled tumbling 3D solid shards (`MultiMesh`)
    + secondary ground/water impact puffs.
  - Existing partials updated cleanly: `DetonationFxSystem.Shockwave.cs`, `.Debris.cs`,
    `.Water.cs`, `.Craters.cs`, `DetonationSurfaceClassifier.cs`.
- **Animated target destruction (`game/scripts/World/`):**
  - `TargetDestructionAnimator.cs` + `.Buildings.cs` + `.BridgesAndDams.cs` +
    `.VehiclesAndMaritime.cs` + `.AaaAndStrategic.cs` *(new)* — unified pooled GPU-instanced
    collapse proxy & debris-curtain manager (`<= 6` MultiMesh draw calls, `0` idle, `0` `RigidBody3D`,
    guaranteed handover to authoritative ruins/wrecks).
  - `StructureStreamer.CollapseHooks.cs` *(new partial)* — L0/L1/L2/landmark collapse triggers,
    non-vanishing landmark ruin transition, and per-cell child `BridgeMesh` split.
  - `ForestStreamer.BlastResponse.cs` *(new partial)* — pushes `blast_waves[8]` and
    `blast_scars[32]` uniforms (in `RenderOrigin` frame) to tree shaders without growing `ForestStreamer.cs`.
- **Offline assets & shaders (`tools/textures/`, `game/assets/vfx/explosions/`, `game/assets/shaders/`):**
  - `tools/textures/gen_explosion_atlases.py` *(new, Protected)* — Blender Mantaflow / Cycles
    Colab bake script producing BC7 `8×8` atlases (`fireball_billow`, `plume_6way_pos/neg`,
    `water_spire`, `crater_pom`), sidecar `LICENSE` (`LICENSE-ASSETS.md`), and
    `tools/gen_export_presets.py` + `docs/assets-and-licensing.md` entries.
  - Shaders: `shockwave_refract.glsl` (or fallback `shockwave_dome.gdshader`), upgraded
    `blast_shockwave.gdshader`, `smoke_plume.gdshader`, `detonation_debris.gdshader`,
    `detonation_chunk.gdshader`, `water_plume.gdshader`, `detonation_crater.gdshader`,
    `structure_collapse.gdshader` / `structure_common.gdshaderinc`,
    `landmark_packed_common.gdshaderinc`, `vehicle_damage.gdshader`, `tree.gdshader`,
    `tree_trunk.gdshader`, `tree_impostor.gdshader`, and `airfield_prop.gdshader`.

## Plan

### Phase 0 — Offline Fluid Flipbooks, 6-Way Atlases & Fallback Verification
1. [ ] **Atlas bake pipeline & licensing (`tools/textures/gen_explosion_atlases.py`):** Author
   Blender Mantaflow/Cycles bake script (Google AI Ultra Colab via `tools/colab/`, strictly
   original/CC0 inputs), bake BC7 `8×8` fireball/billow + optical-flow, 6-way directional
   lightmaps (`+XYZ`/`-XYZ`), water spire/droplets, and crater POM atlases into
   `game/assets/vfx/explosions/` (`<= 15 MiB` target, `<= 25 MiB` cap); add `LICENSE`
   (`LICENSE-ASSETS.md`), `docs/assets-and-licensing.md` entries, and `tools/gen_export_presets.py`
   registration.
2. [ ] **Procedural fallback & BC7 artifact check:** Verify BC7 vs RG8/BC5 optical-flow/6-way
   quality under `AgX` and confirm clean MIT-clone fallback shaders compile and render with atlases
   removed (`check_licenses.py` green).

### Phase 1 — Animated 3-Component Shockwave, Arrival Bus & Bug Fixes
3. [ ] **Core model & bug fixes:** Add `ImpactMediumKind.Air = 8`, Sedov–Taylor -> `343 m/s`
   expansion + `ComputeShockArrivalSec`, and Tallboy subterranean heave tier in `StoreDefinition.cs`
   and `DetonationFxModel.cs`; fix AGL airburst classification (`Main.LivingWorld.cs`,
   `DetonationSurfaceClassifier.cs`) and BLEVE `FuelMassKg` (`StrategicHazardResolver.cs`) + unit
   tests.
4. [ ] **Prototype shockwave optical refraction (`ShockwaveRefractionCompositorEffect.cs`):**
   Build `PostTransparent` compute pass (`GetColorLayer(0, useMsaa)` + resolved reverse-Z depth,
   `0` idle cost, `< 256×144` skip, 6-frame RID retirement) and benchmark vs spatial
   `hint_screen_texture` dome on 4K `High` MSAA 4× (`<= 0.35 ms` gate); lock the winner per ADR-0042.
5. [ ] **3D Mach-stem / Wilson dome & rolling perimeter dust/spray wave:** Replace flat Mode 1
   billboard with instanced 3D vertex-displaced hemisphere + vertical Mach-stem collar driven by
   shared weather humidity; upgrade ground scour to slope/globe-conforming decal + `16–32` rolling
   perimeter dust/spray puffs; include `volumetric_cloud_overlay.gdshaderinc`.
6. [ ] **Shared shock-arrival bus (`DetonationFxSystem.ShockBus.cs`):** Wire `ActiveShockwaves` and
   `16`-slot epicenter ring buffer to synchronize optional airframe buffet /
   `cockpit_camera_shake`-gated (`GameSettings.CockpitCameraShakeEnabled`) cockpit jolt with Spec 0059 audio arrival and wave-triggered target destruction.

### Phase 2 — Photoreal Fireball, 6-Way Plumes, 3D Chunks, Water Spire & POM Craters
7. [ ] **Kelvin blackbody HDR & analytic blast bounce (`DetonationFxSystem.BlastLights.cs`):**
   Replace legacy `sun_energy / 1.4` multipliers with `SkyAtmosphereState`-scaled blackbody curves
   (`4200 K -> 1000 K -> soot`), Spec 0086 "reduce flashes" clamp, top-4 uniform blast bounce light
   array, and `OmniLight3D` preset caps (`2/4/6/8`).
8. [ ] **6-way motion-vector pyroclastic plumes (`smoke_plume.gdshader`):** Wire Atlas 1 + Atlas 2
   with internal fireball scatter, coherent 3-zone stem/toroidal cap kinematics, stick-aware density
   scaling (`960..3,072`), `volumetric_cloud_overlay.gdshaderinc`, and Spec 0075/0076 shader hooks.
9. [ ] **Tumbling 3D solid debris shards & secondary impacts (`DetonationFxSystem.Chunks.cs`):**
   Expand debris whips (`256..1,536`) and add pooled 3D solid shards (`64..512`, `detonation_chunk.gdshader`)
   with ground-dust and water-splash puffs on landing.
10. [ ] **3D lathed hydrodynamic water spire (`DetonationFxSystem.Water.cs`, `water_plume.gdshader`):**
    Replace 8 crossed quads with instanced 3D open-cone/lathed spire + Atlas 3 spray streaks,
    parabolic falling droplet curtains, and concentric foam rings (`volumetric_cloud_overlay.gdshaderinc`).
11. [ ] **Excavation-animated POM craters (`DetonationFxSystem.Craters.cs`, `detonation_crater.gdshader`):**
    Add `0.08–0.45 s` reveal behind dust skirt, POM pit/berm relief, `0–6 s` cooling ember core,
    tightened `2.5–5.5 m` box height, and steep-surface normal rejection (`abs(dot(n, up)) < 0.55`).

### Phase 3 — Animated Buildings, Landmarks, Bridges & Dams
12. [ ] **Engine-free collapse core & animator scaffold:** Implement `TargetCollapseModel.cs`
    (deterministic pancake/topple/span/monolith kinematics, `0 B/tick` + unit tests) and
    `TargetDestructionAnimator.cs` (bulk `MultiMesh.Buffer`, `RenderOrigin` + `--globe`, pool caps
    and instant-handover eviction).
13. [ ] **L0/L1/L2 building animated collapse (`StructureStreamer.CollapseHooks.cs`, `.Buildings.cs`):**
    Hook L0/L1 instanced/extruded transitions using unused `INSTANCE_CUSTOM.zw`, pooled intact
    collapse proxies (pancake/topple + shearing roof slabs + masonry chunks + tinted dust veil),
    and smooth `1.2 s` L2 `block_damage_mask` blending + falling spire proxies.
14. [ ] **Landmark non-vanishing collapse transition:** Keep intact landmark alive until procedural
    ruin / `*_ruin.glb` finishes loading; animate `collapse_progress` + `blast_origin_local` in
    `landmark_packed_common.gdshaderinc` and swap atomically under peak dust curtain.
15. [ ] **Eliminate cell-bridge 2 km eviction (`StructureStreamer.SegmentedDestruction.cs`, `StructureNetwork.Bridges.cs`):**
    Split generic cell bridges into per-cell child `MeshInstance3D` rebuilt in `< 0.5 ms` without
    evicting surrounding town cells.
16. [ ] **Animated bridge span buckling & dam bay calving (`.BridgesAndDams.cs`):** Spawn 2 hinged
    half-span proxies (`0° -> 75°` buckle + plunge + linear `IWaterSurfaceProvider` splash or dry
    boil) and downstream dam monolith blocks (`v ∝ sqrt(2 g head)`) + exact-bay whitewater blowout
    for both bomb breaches and hydrostatic flank erosion.

### Phase 4 — Animated Vehicles, Trains, Maritime, AAA, Strategic Facilities & Forests
17. [ ] **Engine-free vehicle blast tumble & directional train derailment (`AnalyticTumbleSolver.cs`):**
    Wire `GroundVehicleSim` `LastBlastImpulse` into 30 Hz directional hop/skid/rollover and pass
    `blastPos` into `DerailmentSolver.BeginDerailment` (+ parked-car rollover); add deterministic
    sim unit tests.
18. [ ] **Vehicle turret pop-off, GLB damage shader & rail-cut bursts (`.VehiclesAndMaritime.cs`):**
    Launch spinning tank turret + hatch jet-flame on `AmmoCookoff`/lethal blast; upgrade vehicle &
    train GLBs to shared `vehicle_damage.gdshader` (soot, ember cracks, sag); emit rail-cut
    sleeper/gravel/steel bursts.
19. [ ] **Maritime capsize, hull break-back & shallow-water fix (`MaritimeVesselSim.cs`, `MaritimeVesselRenderer.cs`):**
    Extend sinking roll (`±110°–165°`) & pitch (`±48°`), track `IsHullBroken` and replicate via
    `EntityEventKind.HullBreak = 6` (`TypeEntityEvent = 37`, `21 B`) for two hinged breaking-keel halves + magazine flash + deck turret launch + active fire smoke +
    submerging waterline froth; fix shallow-water grounded `Sunk` vanish bug.
20. [ ] **AAA, radar, searchlight & barrage balloon destruction (`AaaSiteRenderer.cs`, `.AaaAndStrategic.cs`):**
    Remove `BarrageBalloon` from `_wreckBuf` (hydrogen fireball + crumpling flaming envelope fall);
    animate `80°` radar topple, gun/director tumble + cook-off sparks, searchlight arc shatter, and
    sandbag revetment charring/breach (`airfield_prop.gdshader`).
21. [ ] **Strategic facility collapse & premature-swap fix (`StrategicFacilityKit.cs`, `.AaaAndStrategic.cs`):**
    Hold intact/scorched mesh through `Breached`/`BurningOrVenting`; animate tank-lid skyward
    launch + wall buckle on `BleveFireball`, cracking-tower topple (`2.2–3.5 s`), sawtooth roof-sheet
    flutter, and bunker spall fountains on `CatastrophicDestroyed`/`CookOffPending`.
22. [ ] **Zero-rebuild GPU forest shockwave & blast scars (`ForestStreamer.BlastResponse.cs`, `tree*.gdshader`):**
    Push `blast_waves[8]` (radial crown whip `+3.5–7.0 m` + elastic rebound + torn leaf/splinter
    burst) and `blast_scars[32]` (crater-core radial trunk snapping/flattening; blast-fringe
    defoliation, `15°–35°` lean & bark char) across all tree LODs & `--globe`.

### Phase 5 — Carpet-Bombing Stress/LOD, Calibration, GPU Visual QA & Full Gate
23. [ ] **Carpet-stick LOD, preset calibration & telemetry:** Tune `Low`/`Medium`/`High`/`Ultra`
    caps, distance LOD (`1.5 / 4 / 5 km`), saturation eviction, and `0.5 s` fallback handover under
    a 12–40 bomb B-17 stick in `--detonation-bench` (`<= 1.35 ms` 1080p High / `<= 1.85 ms` 4K High,
    `0.00 ms` idle, `<= 16` draws, `0` GCs).
24. [ ] **Expanded GPU visual QA suite (`Main.TestDetonationShowcase.cs`):** Reimport assets
    (`godot --headless --path game --import`), run `flock /tmp/iron-skies-gpu.lock` showcase across
    yields (`sc-50`, `an-m64-500`, `sc-1000`, `uk-hc-4000`, `uk-tallboy-12000`, incendiary, drop tank,
    airburst flak), mediums (soil, urban, forest, concrete, sand, snow, water, air), times
    (midday, dusk, night), all 7 target classes, and a 24-bomb carpet stick; compare against WW2
    reference footage/photos in `reference-photos/`.
25. [ ] **Full 14-check gate, MP verification & wiki delta:** Run full `tools/run_gates.sh`,
    `--bombing-test`, `--living-world-test`, and `net_smoke_test.sh`; update L2 wiki pages
    (`rendering-and-performance.md`, `structures-and-landmarks.md`, `camera-and-hud.md`,
    `multiplayer-and-globe.md`).

## Acceptance and verification

```bash
# Engine-free deterministic & model tests
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj

# Static, licensing, doc & file-size ratchet checks
python3 tools/check_docs.py
python3 tools/check_licenses.py
python3 tools/check_file_sizes.py
python3 tools/check_takeoffs.py

# Headless combat, destruction, living-world & multiplayer suites
godot --headless --path game -- --destruction-test
godot --headless --path game -- --strike-test
godot --headless --path game -- --bombing-test
godot --headless --path game -- --living-world-test
./tools/net_smoke_test.sh 7801

# Allocation & full 14-check release gate on merged main
./tools/run_gates.sh --only alloc
./tools/run_gates.sh
```

**GPU visual & performance verification (reimport first under isolated `XDG_DATA_HOME`, wrapped in `flock /tmp/iron-skies-gpu.lock`):**
- Reimport: `godot --headless --path game --import` (revert stray `game/default_bus_layout.tres` / `game/assets/terrain/*.import`).
- Showcase matrix: `--detonation-showcase <dir>` inspected at downscaled `<= 1200 px` covering
  (a) shockwave optical refraction + 3D Mach-stem/Wilson dome + rolling ground scour at `t = 0.05..2.0 s`,
  (b) 6-way fireball/plume & internal bounce at midday/dusk/night, (c) 3D water spire & POM crater
  reveal/embers with zero wall/vehicle projection, (d) animated destruction frames across all 7
  target classes (confirming zero vanish-before-load, zero 2 km bridge eviction, zero floating
  balloon wreck, zero shallow-water vanish, zero premature oil-tank pop), and (e) 12–40 bomb B-17 stick.
- Performance bench: `--detonation-bench` at 1080p `High`, 4K `High`, and 4K `Ultra` verifying
  `0.00 ms` idle delta, `<= 1.35 ms` / `<= 1.85 ms` / `<= 2.40 ms` stick GPU delta, `<= 16` draws,
  `<= 0.40 ms/f` CPU, `0 B/f` steady-state VFX GC (`0` GCs), and `<= 25 MiB` compressed pack growth.

## Risks and decisions

Architectural choices, alternatives and owner decisions are recorded in
[ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md). Key execution
risks tracked by early phase prototypes:

- **`PostTransparent` MSAA 4× refraction latency/artifacts (Phase 1 step 4):** Prototype first; fall
  back to depth-gated spatial `hint_screen_texture` dome if 4K `High` exceeds `0.35 ms`.
- **BC7 optical-flow / 6-way compression under `AgX` (Phase 0 step 2):** Validate before locking
  atlas layout; split motion vectors to RG8/BC5 within the `25 MiB` budget if banding appears.
- **Collapse-to-ruin handover seams (Phase 3 steps 13–16):** Mask every handover with material-matched
  dust curtains + `INSTANCE_CUSTOM.z` reveal ramp and test from steep bombsight angles.
- **ADR-0040 / ADR-0041 coordination:** Keep `SkyAtmosphereState`, `WorldSurfaceWeatherModel` and
  single shader include hooks clean so Spec 0075 dynamic exposure and Spec 0082/0084 cloud lighting
  plug in without re-authoring explosion shaders.

## Remaining work

Owner sign-off on [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md)
is complete (2026-12-23); ready to start Phase 0 (offline fluid flipbooks & 6-way atlases, steps
1–2) and Phase 1 (core model/bug fixes & shockwave refraction prototype, steps 3–6) in parallel.

## Changelog

- 2026-12-23 — Proposed alongside [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md).
- 2026-12-23 — Accepted [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md) (all 3 owner decisions approved) and activated Spec 0088.
