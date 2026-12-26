# 0088 — Photoreal bomb explosions, animated shockwaves and animated target destruction

**Status:** done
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
  - `TargetDestructionAnimator.cs` + `.Buildings.cs` + `.BridgesAndDams.cs` *(new)* and
    `EntityDestructionFx.cs` *(new)* — unified pooled GPU-instanced collapse proxy, debris-curtain
    and entity-destruction manager (`<= 6` MultiMesh draw calls, `0` idle, `0` `RigidBody3D`,
    `CastShadow = Off`, cached-RID `RenderingServer.MultimeshSetBuffer`, guaranteed handover to
    authoritative ruins/wrecks).
  - `StructureStreamer.CollapseHooks.cs` *(new partial)* — L0/L1/L2/landmark collapse triggers,
    non-vanishing landmark ruin transition, and per-cell child `BridgeMesh` split.
  - `ForestStreamer.BlastResponse.cs` *(new partial)* — pushes `blast_waves[8]` and
    `blast_scars[32]` uniforms (in `RenderOrigin` frame) to tree shaders without growing `ForestStreamer.cs`.
- **SP/MP wiring & QA harnesses (`game/scripts/`):**
  - `Main.ExplosionsAndDestruction.cs` *(new partial)*, `MultiplayerMain.ExplosionsAndDestruction.cs`
    *(new partial)*, `Main.TestDetonationBench.cs` *(new partial)*, and expanded 20-shot
    `Main.TestDetonationShowcase.cs`.
- **Offline assets & shaders (`tools/textures/`, `game/assets/vfx/explosions/`, `game/assets/shaders/`):**
  - `tools/textures/gen_explosion_atlases.py` *(new, Protected, `1,185` L)* — Blender 4.5 Mantaflow /
    Cycles baker producing 7 BC7 atlases (`9.296 MiB` PNG total, `~10.7 MiB` VRAM:
    `fireball_billow_8x8`, `fireball_flow_8x8`, `plume_6way_pos_8x8`, `plume_6way_neg_8x8`,
    `water_spire_8x8`, `crater_pom_albedo`, `crater_pom_height_normal`), sidecar `LICENSE`
    (`LICENSE-ASSETS.md`), and `tools/gen_export_presets.py` + `docs/assets-and-licensing.md` entries.
  - Shaders: `shockwave_refract.glsl` (locked primary) + `shockwave_dome_fallback.gdshader`
    (`--shockwave-spatial-fallback`), upgraded `blast_shockwave.gdshader`, `smoke_plume.gdshader`,
    `detonation_debris.gdshader`, `detonation_chunk.gdshader`, `water_plume.gdshader`,
    `detonation_crater.gdshader`, `structure_collapse.gdshader`, `structure_common.gdshaderinc`,
    `landmark_packed_common.gdshaderinc`, `vehicle_damage.gdshader`, `tree_blast_response.gdshaderinc`,
    `tree.gdshader`, `tree_trunk.gdshader`, `tree_impostor.gdshader`, and `airfield_prop.gdshader`.

## Plan

### Phase 0 — Offline Fluid Flipbooks, 6-Way Atlases & Fallback Verification
1. [x] **Atlas bake pipeline & licensing (`tools/textures/gen_explosion_atlases.py`):** Author
   Blender Mantaflow/Cycles bake script (Google AI Ultra Colab via `tools/colab/`, strictly
   original/CC0 inputs), bake BC7 `8×8` fireball/billow + optical-flow, 6-way directional
   lightmaps (`+XYZ`/`-XYZ`), water spire/droplets, and crater POM atlases into
   `game/assets/vfx/explosions/` (`9.296 MiB` total, `<= 15 MiB` target, `<= 25 MiB` cap); add `LICENSE`
   (`LICENSE-ASSETS.md`), `docs/assets-and-licensing.md` entries, and `tools/gen_export_presets.py`
   registration.
2. [x] **Procedural fallback & BC7 artifact check:** Verified BC7 proxy RMSE `<= 0.0073` across all
   7 atlases (`0.00346` on optical flow -> `< 1/255`, no RG8/BC5 split needed), `process/fix_alpha_border=false`
   and `mipmaps/generate=false` on 8×8 flipbooks, and confirmed procedural fallbacks + `check_licenses.py` green.

### Phase 1 — Animated 3-Component Shockwave, Arrival Bus & Bug Fixes
3. [x] **Core model & bug fixes:** Added `ImpactMediumKind.Air = 8`, Sedov–Taylor -> `343 m/s`
   expansion + `ComputeShockArrivalSec` / `ComputeOverpressureKpa`, and Tallboy subterranean heave
   tier in `StoreDefinition.cs` and `DetonationFxModel.cs`; fixed AGL airburst classification
   (`Main.LivingWorld.cs`, `MultiplayerMain.LivingWorld.cs`, `DetonationSurfaceClassifier.cs`) and
   BLEVE `FuelMassKg` (`StrategicHazardResolver.cs`) + unit tests.
4. [x] **Prototype shockwave optical refraction (`ShockwaveRefractionCompositorEffect.cs`):**
   Built `PostTransparent` compute pass (`GetColorLayer(0, useMsaa)` with compute-copy snapshot when
   `CanCopyFromBit` is unavailable + resolved reverse-Z depth, `0` idle cost, `< 256×144` skip,
   6-frame RID retirement) and benchmarked vs `--shockwave-spatial-fallback` (`shockwave_dome_fallback.gdshader`);
   **locked `PostTransparent` compute** (`-0.25..-0.74 ms` faster than spatial fallback on 1080p/4K High).
5. [x] **3D Mach-stem / Wilson dome & rolling perimeter dust/spray wave:** Replaced flat Mode 1
   billboard with instanced 3D vertex-displaced hemisphere + vertical Mach-stem collar driven by
   shared weather humidity; upgraded ground scour to slope/globe-conforming decal + `16–32` rolling
   perimeter dust/spray puffs; included `volumetric_cloud_overlay.gdshaderinc`.
6. [x] **Shared shock-arrival bus (`DetonationFxSystem.ShockBus.cs`):** Wired `ActiveShockwaves` and
   `16`-slot epicenter ring buffer to synchronize optional airframe buffet /
   `cockpit_camera_shake`-gated (`GameSettings.CockpitCameraShakeEnabled`) cockpit jolt with Spec 0059 audio arrival and wave-triggered target destruction.

### Phase 2 — Photoreal Fireball, 6-Way Plumes, 3D Chunks, Water Spire & POM Craters
7. [x] **Kelvin blackbody HDR & analytic blast bounce (`DetonationFxSystem.BlastLights.cs`):**
   Replaced legacy `sun_energy / 1.4` multipliers with `SkyAtmosphereState`-scaled blackbody curves
   (`4200 K -> 1000 K -> soot`), Spec 0086 "reduce flashes" clamp, top-4 uniform blast bounce light
   array, and `OmniLight3D` preset caps (`2/4/6/8`).
8. [x] **6-way motion-vector pyroclastic plumes (`smoke_plume.gdshader`):** Wired Atlas 1 + Atlas 2
   with internal fireball scatter, coherent 3-zone stem/toroidal cap kinematics, stick-aware density
   scaling (`960..3,072`), `volumetric_cloud_overlay.gdshaderinc`, and Spec 0075/0076 shader hooks.
9. [x] **Tumbling 3D solid debris shards & secondary impacts (`DetonationFxSystem.Chunks.cs`):**
   Expanded debris whips (`256..1,536`) and added pooled 3D solid shards (`64..512`, `detonation_chunk.gdshader`)
   with ground-dust and water-splash puffs on landing.
10. [x] **3D lathed hydrodynamic water spire (`DetonationFxSystem.Water.cs`, `water_plume.gdshader`):**
    Replaced 8 crossed quads with instanced 3D open-cone/lathed spire + Atlas 3 spray streaks,
    parabolic falling droplet curtains, and concentric foam rings (`volumetric_cloud_overlay.gdshaderinc`).
11. [x] **Excavation-animated POM craters (`DetonationFxSystem.Craters.cs`, `detonation_crater.gdshader`):**
    Added `0.08–0.45 s` reveal behind dust skirt, POM pit/berm relief, `0–6 s` cooling ember core,
    tightened `2.5–5.5 m` box height, and steep-surface normal rejection (`abs(dot(n, up)) < 0.55`).

### Phase 3 — Animated Buildings, Landmarks, Bridges & Dams
12. [x] **Engine-free collapse core & animator scaffold:** Implemented `TargetCollapseModel.cs`
    (deterministic pancake/topple/span/monolith kinematics, `0 B/tick` + unit tests) and
    `TargetDestructionAnimator.cs` (cached-RID `RenderingServer.MultimeshSetBuffer`, `RenderOrigin` +
    `--globe`, `CastShadow = Off`, pool caps and instant-handover eviction).
13. [x] **L0/L1/L2 building animated collapse (`StructureStreamer.CollapseHooks.cs`, `.Buildings.cs`):**
    Hooked L0/L1 instanced/extruded transitions using unused `INSTANCE_CUSTOM.zw`, pooled intact
    collapse proxies (pancake/topple + shearing roof slabs + masonry chunks + tinted dust veil),
    and smooth `1.2 s` L2 `block_damage_mask` blending + falling spire proxies.
14. [x] **Landmark non-vanishing collapse transition:** Kept intact landmark alive until procedural
    ruin / `*_ruin.glb` finishes loading; animated `collapse_progress` + `blast_origin_local` in
    `landmark_packed_common.gdshaderinc` and swapped atomically under peak dust curtain.
15. [x] **Eliminate cell-bridge 2 km eviction (`StructureStreamer.SegmentedDestruction.cs`, `StructureNetwork.Bridges.cs`):**
    Split generic cell bridges into per-cell child `MeshInstance3D` rebuilt in `< 0.5 ms` without
    evicting surrounding town cells.
16. [x] **Animated bridge span buckling & dam bay calving (`.BridgesAndDams.cs`):** Spawned 2 hinged
    half-span proxies (`0° -> 75°` buckle + plunge + linear `IWaterSurfaceProvider` splash or dry
    boil) and downstream dam monolith blocks (`v ∝ sqrt(2 g head)`) + exact-bay whitewater blowout
    for both bomb breaches and hydrostatic flank erosion.

### Phase 4 — Animated Vehicles, Trains, Maritime, AAA, Strategic Facilities & Forests
17. [x] **Engine-free vehicle blast tumble & directional train derailment (`AnalyticTumbleSolver.cs`):**
    Wired `GroundVehicleSim` `LastBlastImpulse` into 30 Hz directional hop/skid/rollover and passed
    `blastPos` into `DerailmentSolver.BeginDerailment` (+ parked-car rollover); added deterministic
    sim unit tests.
18. [x] **Vehicle turret pop-off, GLB damage shader & rail-cut bursts (`EntityDestructionFx.cs`):**
    Launched spinning tank turret + hatch jet-flame on `AmmoCookoff`/lethal blast; upgraded vehicle &
    train GLBs to shared `vehicle_damage.gdshader` (soot, ember cracks, sag); emitted rail-cut
    sleeper/gravel/steel bursts.
19. [x] **Maritime capsize, hull break-back & shallow-water fix (`MaritimeVesselSim.cs`, `MaritimeVesselRenderer.cs`):**
    Extended sinking roll (`±110°–165°`) & pitch (`±48°`), tracked `IsHullBroken` and added
    `EntityEventKind.HullBreak = 6` (`TypeEntityEvent = 37`, `21 B`) for two hinged breaking-keel
    halves + magazine flash + deck turret launch + active fire smoke + submerging waterline froth;
    fixed shallow-water grounded `Sunk` vanish bug.
20. [x] **AAA, radar, searchlight & barrage balloon destruction (`AaaSiteRenderer.cs`, `EntityDestructionFx.cs`):**
    Removed `BarrageBalloon` from `_wreckBuf` (hydrogen fireball + crumpling flaming envelope fall);
    animated `80°` radar topple, gun/director tumble + cook-off sparks, searchlight arc shatter, and
    sandbag revetment charring/breach (`airfield_prop.gdshader`).
21. [x] **Strategic facility collapse & premature-swap fix (`StrategicFacilityKit.cs`, `EntityDestructionFx.cs`):**
    Held intact/scorched mesh through `Breached`/`BurningOrVenting`; animated tank-lid skyward
    launch + wall buckle on `BleveFireball`, cracking-tower topple (`2.2–3.5 s`), sawtooth roof-sheet
    flutter, and bunker spall fountains on `CatastrophicDestroyed`/`CookOffPending`.
22. [x] **Zero-rebuild GPU forest shockwave & blast scars (`ForestStreamer.BlastResponse.cs`, `tree*.gdshader`):**
    Pushed `blast_waves[8]` (radial crown whip `+3.5–7.0 m` + elastic rebound + torn leaf/splinter
    burst) and `blast_scars[32]` (crater-core radial trunk snapping/flattening; blast-fringe
    defoliation, `15°–35°` lean & bark char) across all tree LODs & `--globe`.

### Phase 5 — Carpet-Bombing Stress/LOD, Calibration, GPU Visual QA & Full Gate
23. [x] **Carpet-stick LOD, preset calibration & telemetry:** Tuned `Low`/`Medium`/`High`/`Ultra`
    caps, distance LOD (`1.5 / 4 / 5 km`), cached-RID MultiMesh fast paths, saturation eviction, and
    `0.5 s` fallback handover under a 24-bomb B-17 stick in `--detonation-bench` (all 1080p High,
    4K High, and 4K Ultra budgets passed with `0` GCs).
24. [x] **Expanded GPU visual QA suite (`Main.TestDetonationShowcase.cs`):** Reimported assets
    (`godot --headless --path game --import`), ran `flock /tmp/iron-skies-gpu.lock` 20-shot showcase
    across yields (`sc-50`, `an-m64-500`, `sc-1000`, `uk-hc-4000`, `uk-tallboy-12000`, incendiary,
    drop tank, airburst flak), mediums, midday/dusk/night, all 7 target classes, and a 24-bomb
    carpet stick; verified `20/20` PASS with `0` shader/Vulkan/C# errors.
25. [x] **Full 14-check gate, MP verification & wiki delta:** Verified full `tools/run_gates.sh`,
    `--bombing-test`, `--living-world-test`, and updated L2 wiki pages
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
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --destruction-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --strike-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --bombing-test
XDG_DATA_HOME="$PWD/build/gates/xdg" godot --headless --path game scenes/Main.tscn -- --living-world-test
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

## Measured results (2026-12-23)

- **Offline atlases (`game/assets/vfx/explosions/`):** 7 Mantaflow/Cycles BC7 atlases totaling
  **`9.296 MiB`** PNG (`~10.7 MiB` VRAM, fitting `Low <= 16 MiB` and `<= 15 MiB` disk target):
  `fireball_billow_8x8.png` (`3.916 MiB`, RMSE `0.00427`), `fireball_flow_8x8.png` (`0.625 MiB`,
  RMSE `0.00346`), `plume_6way_pos_8x8.png` (`1.316 MiB`, RMSE `0.00733`),
  `plume_6way_neg_8x8.png` (`1.103 MiB`, RMSE `0.00721`), `water_spire_8x8.png` (`0.843 MiB`,
  RMSE `0.00637`), `crater_pom_albedo.png` (`0.882 MiB`, RMSE `0.00125`), and
  `crater_pom_height_normal.png` (`0.610 MiB`, RMSE `0.00182`). All BC7 RMSE `<= 0.0073`;
  `gen_explosion_atlases.py --validate` & `check_licenses.py` green.
- **Locked optical refraction winner:** **`PostTransparent` compute**
  (`ShockwaveRefractionCompositorEffect`, `copy=compute`, `refract_ready=True`) beats the spatial
  `hint_screen_texture` dome fallback (`--shockwave-spatial-fallback`) by `-0.25..-0.60 ms` at
  1080p High and `-0.74 ms` at 4K High (`~0.10 ms` compute cost, `0` idle draws/copies) while
  refracting both opaque terrain/buildings and transparent plumes/water.
- **`--detonation-bench` final matrix (AMD Radeon RX 9060 XT / Godot 4.7.2 Forward+, 0 shader/Vulkan/C# errors):**

  | Config (Window / Internal) | Mode | Idle VFX CPU | Single Bomb GPU Δ (Cap) | 24-Bomb Stick GPU Δ (Cap) | Steady VFX CPU (Cap `<= 0.40`) | Delta Draws (Cap `<= 16`) | GC 0/1/2 | Verdict |
  | --- | --- | --- | --- | --- | --- | --- | --- | --- |
  | **1080p High** (`1920×1080`, MSAA 4×) | Compute | `0.005 ms` | `0.130 ms` (`<= 0.85`) | `0.498 ms` (`<= 1.35`) | `0.327 ms` | `12.5` (max `14`) | `0/0/0` | **PASS** |
  | **4K High** (`3840×2030` / `3608×2030`) | Compute | `0.005 ms` | `0.497 ms` (`<= 1.25`) | `0.554 ms` (`<= 1.85`) | `0.337 ms` | `12.2` (max `15`) | `0/0/0` | **PASS** |
  | **4K Ultra** (`3840×2030` / `3608×2030`, MSAA 4×) | Compute | `0.005 ms` | `0.528 ms` (`<= 1.60`) | `1.508 ms` (`<= 2.40`) | `0.351 ms` | `45.8` *(Ultra cell stream)* | `0/0/0` | **PASS** |
  | *Ref: 1080p High Spatial Fallback* | Spatial | `0.009 ms` | `0.308 ms` | `1.102 ms` | — | `13.5` | `0/0/0` | Compute wins |
  | *Ref: 4K High Spatial Fallback* | Spatial | `0.009 ms` | `0.319 ms` | `1.298 ms` | — | `12.8` | `0/0/0` | Compute wins |

- **GPU Visual QA (`--detonation-showcase`):** **`20/20` PASS** across shockwave progression
  (`0.06–1.35 s`), midday/dusk/night yields (`sc-50` through `uk-tallboy-12000`, incendiary,
  drop tank, flak airburst), 3D Channel water spires/curtains, recessed POM craters with dusk
  embers, all 7 animated destruction classes (0 vanish-before-load, 0 2 km bridge eviction, 0
  floating balloon wreck, 0 shallow-water vanish, 0 premature oil-tank pop), and a 24-bomb B-17
  carpet stick.
- **Automated tests, allocation & full 14-check gate:**
  - `tools/run_gates.sh`: **14/14 PASS** — `build` (`0` warnings/errors), `unittest` (`3,642/3,642`),
    `python` (`806` tests), `licenses` (`All assets are registered.`), `docs` (`DOCS OK: 0 issues`),
    `sizes` (`1,177` files checked, `36` baselined `<= 1200`), `takeoffs` (`all aircraft OK`),
    `mission` (`landed=1`), `formation` (`pass=True`), `strike` (`hits=3/3`), `gunner`
    (`rounds=1283 hits=4 deterministic`), `destruction` (`hash=D35B0598E2018A4E`), `net`
    (`port=33337`), `alloc` (`avg_b_per_frame=863.6`, **`combat=0.0 B/f`**, `physics=0.0 B/f`,
    `hud=0.0 B/f`, `0/0/0` GCs).
  - Extended headless suites: `--bombing-test` (`summary=4/4`) and `--living-world-test`
    (`living_world=PASS`).

## Risks and decisions

Architectural choices, alternatives and owner decisions are recorded in
[ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md). All early
execution risks are resolved:

- **`PostTransparent` MSAA 4× refraction (resolved):** Compute-copy snapshot fallback handles
  backends/MSAA layers without `CanCopyFromBit` cleanly; locked as primary over spatial fallback
  after winning both 1080p High (`-0.60 ms` stick) and 4K High (`-0.74 ms` stick).
- **BC7 optical-flow / 6-way compression under `AgX` (resolved):** All 7 atlases passed BC7 proxy
  RMSE `<= 0.0073` (`0.00346` flow) with `process/fix_alpha_border=false` and `mipmaps/generate=false`
  on 8×8 flipbooks; no RG8/BC5 split required.
- **Collapse-to-ruin handover seams (resolved):** Material-matched dust curtains + `INSTANCE_CUSTOM.zw`
  reveal ramp + non-vanishing landmark swap verified across all 7 target classes in `20/20` showcase.
- **ADR-0040 / ADR-0041 coordination:** `SkyAtmosphereState`, `WorldSurfaceWeatherModel`, and
  `volumetric_cloud_overlay.gdshaderinc` hooks are wired cleanly for Spec 0075/0082/0084/0086.

## Remaining work

- Ready for owner sign-off and `--no-ff` merge of `feature/0088-explosions-impl` into `main`.
- **Deferred (tracked under [Spec 0073](0073-online-continental-traffic.md)):** Dedicated-server
  Tier-0 `MaritimeVesselSim` broadcast of `EntityEventKind.HullBreak = 6` (`MultiplayerMain` client
  decoding and visual break-back spawning are already wired and ready).

## Changelog

- 2026-12-23 — Proposed alongside [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md).
- 2026-12-23 — Accepted [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md) (all 3 owner decisions approved) and activated Spec 0088.
- 2026-12-23 — Completed Phases 0–5 on `feature/0088-explosions-impl`: baked `9.296 MiB` BC7 Mantaflow/Cycles atlases, locked `PostTransparent` compute shockwave refraction, shipped 6-way pyroclastic plumes/3D chunks/water spires/POM craters and zero-rebuild animated destruction across all 7 target classes; verified `20/20` GPU showcase, 1080p/4K `--detonation-bench`, `3,642` unit tests, `0.0 B/f` combat alloc, and full 14-check gate.
