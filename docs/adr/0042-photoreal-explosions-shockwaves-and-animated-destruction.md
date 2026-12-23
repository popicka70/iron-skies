# ADR-0042: photoreal bomb explosions, animated shockwaves and animated target destruction

- **Status:** Proposed (extends [ADR-0040](0040-photoreal-rendering-architecture.md),
  [ADR-0041](0041-living-weather-and-cloud-light.md),
  [ADR-0016](0016-destructible-buildings-sync.md),
  [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md),
  [ADR-0033](0033-destructible-ground-vehicles-and-trains.md),
  [ADR-0034](0034-destructible-maritime-vessels-and-submarines.md),
  [ADR-0035](0035-destructible-integrated-aaa-and-radars.md) and
  [ADR-0037](0037-strategic-property-buildings-and-hazard-destruction.md))
- **Date:** 2026-12-23
- **Area:** rendering, combat, world, structures, vehicles, maritime, vegetation, atmosphere, net, assets, tools
- **Related:** [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md),
  [ADR-0014](0014-round-earth-world.md), [ADR-0015](0015-open-code-protected-assets.md),
  [ADR-0021](0021-combat-visuals-tracers-and-audio-sync.md),
  [ADR-0028](0028-modular-pck-world-distribution.md),
  [ADR-0030](0030-ww2-bombing-systems-sights-crew-and-ordnance.md),
  [spec 0057](../specs/0057-realistic-bomb-explosions.md),
  [spec 0059](../specs/0059-realistic-bomb-blast-acoustics.md),
  [spec 0074](../specs/0074-photoreal-reference-review.md),
  [spec 0075](../specs/0075-physical-atmosphere-and-exposure.md),
  [spec 0076](../specs/0076-direct-shadows-and-aircraft-light.md),
  [spec 0082](../specs/0082-weather-data-and-shared-cloud-field.md),
  [spec 0084](../specs/0084-cloud-light-and-shadows.md),
  [spec 0086](../specs/0086-precipitation-fog-and-storms.md),
  [spec 0088](../specs/0088-photoreal-explosions-shockwaves-and-animated-destruction.md)

## Context

Spec 0057 replaced uniform detonation puffs with Hopkinson–Cranz scaling (`DetonationFxModel.cs`),
unified bulk-`MultiMesh` rendering (`DetonationFxSystem.cs`), and medium-aware smoke, debris, water
and craters, and Spec 0059 added Friedlander shock-first acoustics (`DetonationAudioSynth.cs`).
Owner feedback (2026-12-23): bomb explosions still fall short of photorealism — the blast
**shockwave** does not visibly animate through air and across the ground, and struck **targets**
snap into ruins instead of visibly collapsing, tumbling, breaking apart or bending in the blast.
All of this must fit within desktop PC simulation limits alongside ADR-0040 and ADR-0041.

**What works today and stays intact**

- Engine-free Hopkinson–Cranz scaling (`DetonationFxModel.cs`), flammability kindling
  (`SurfaceFlammabilityModel.cs`), and Friedlander blast-shock audio (`DetonationAudioSynth.cs`).
- Dam drawdown, parabolic breach waterfalls and 20 Hz valley flood bores
  (`DamReservoirAndFloodRenderer.cs`).
- Analytic 30 Hz train derailment (`DerailmentSolver.cs`) and locomotive boiler steam bursts
  (`TrainRenderer.cs`).
- Progressive maritime flooding/trim/oil slicks (`MaritimeVesselSim.cs`, `MaritimeVesselRenderer.cs`)
  and 40 km wind-bent strategic plumes (`StrategicPlumeRenderer.cs`).

**Confirmed visual faults and bugs in the current codebase**

| # | Visible fault | Cause in the code or data |
| --- | --- | --- |
| 1 | Fireballs, plumes, dust and water read as blurry procedural blobs that separate into discrete circles. | Zero explosion, smoke, fire or crater textures exist under `game/assets/`. All 6 bomb shaders (`blast_shockwave.gdshader`, `smoke_plume.gdshader`, `detonation_debris.gdshader`, `water_plume.gdshader`, `detonation_crater.gdshader`, `structure_fire.gdshader`) evaluate 2D 3-octave value noise (`vnoise`) on flat quads with single-tap sun shading and no 6-way self-shadowing or optical-flow motion. |
| 2 | Shockwaves are barely visible and never refract air or kick up a moving ground wave. | `DetonationFxSystem.Shockwave.cs` draws one flat ground quad at `+0.42 m` (slices hills/walls, no rolling perimeter dust) and one flat 2D billboard Wilson quad suppressed below `58 %` RH (`DetonationFxModel.cs`), with zero optical refraction shell. `LastBlastImpulseLocal` fires at `t = 0` instead of wave arrival `d / 343 m/s`. |
| 3 | Flashes look pale under `AgX`, daytime fire-bounce is absent, and shaders hardcode legacy midday sun energy. | Actinic flash peaks at `~2.4–3.5` linear RGB on one quad; `DayMaxUnderGlow = 0.06` (`TurbulentFireFxModel.cs`) suppresses internal fireball scatter in daylight; `OmniLight3D[6]` casts no bounce onto unshaded plumes/debris/craters; shaders divide by `sun_energy / 1.4` instead of reading ADR-0040 `SkyAtmosphereState` physical ratios; only craters include `volumetric_cloud_overlay.gdshaderinc`. |
| 4 | Debris whips starve during bomber sticks, with no 3D solid shards or secondary impacts. | `MaxDebris = 768` (`224` Low / `448` Med) is exhausted by a single 12-bomb B-17 stick (`DetonationFxSystem.Debris.cs`). No 3D tumbling chunks exist and landing chunks emit zero dust/water puffs. |
| 5 | Water plumes read as crossed flat cards; craters pop in flat at `t = 0` and smear onto walls/trucks. | `DetonationFxSystem.Water.cs` spawns 1 base spray dome + 8 crossed vertical spire quads + 1 crown vent + 1 foam quad. `DetonationFxSystem.Craters.cs` stamps craters at full diameter and `0.92` opacity on frame 0 using a `6–16 m` tall `BoxMesh` with sine normals, no parallax depth, no ember core and no steep-surface normal rejection. |
| 6 | Buildings and landmarks pop instantaneously into ruins; landmarks vanish for 1+ frames. | `StructureStreamer.DestructionOverlays.cs` zeroes intact L0/L1 slots and snaps static `GuttedShell`/`RubbleMound` on the same frame; L2 `block_damage_mask` snaps `VERTEX.y`; `StructureStreamer.Landmarks.cs` calls `ResetLandmarkVisual` (`QueueFree`) before the ruin mesh or `*_ruin.glb` finishes loading. |
| 7 | Damaging a generic bridge evicts an entire 2 km town cell; bridge/dam spans vanish silently. | `StructureStreamer.SegmentedDestruction.cs` `QueueFree`s the entire 2 km cell / 8 km block to re-stream a damaged cell bridge; landmark bridges/dams omit collapsed spans (`LandmarkKit.BridgesAndDams.cs`) with zero falling girders/monoliths and only one generic burst at `lm.Centre` (`StructureDamageFx.cs`). |
| 8 | Road vehicles freeze bolt-upright; trains ignore bomb direction; ships vanish in shallow water and never break apart. | `GroundVehicleSim.cs` discards `LastBlastImpulse` and sets `SpeedMs = 0`; `DerailmentSolver.cs` alternates `sideSign` by car index instead of away from `blastPos`; `MaritimeVesselSim.cs` clamps roll at `±45°`, omits hull break-back and non-catastrophic fire smoke, and `MaritimeVesselRenderer.cs` stops drawing grounded `Sunk` barges instantly. |
| 9 | AAA pops into one generic box (floating in mid-air for barrage balloons); oil tanks collapse 20–90 s before their BLEVE; forests ignore bombs completely. | `AaaSiteRenderer.cs` swaps every destroyed unit — including 300 m AGL `BarrageBalloon`s — into static `_wreckBuf`; `StrategicFacilityKit.cs` swaps to ruptured meshes on `BurningOrVenting` instead of `CatastrophicDestroyed`; `ForestStreamer.cs` and `tree*.gdshader` have zero blast or crater hooks. |
| 10 | Three simulation/event bugs distort visual fidelity across mediums and heavy ordnance. | (a) AAA `HeavyAirburst` passes `ImpactMediumKind.SoilGrass` and `DetonationSurfaceClassifier.cs` ignores AGL, spawning midair water columns/craters at 4,000 m (`Main.LivingWorld.cs`); (b) `StrategicHazardResolver.cs` emits BLEVEs with `FuelMassKg = 0`, clamping them to a `120 kg` drop-tank fireball; (c) `uk-tallboy-12000` (`2,359 kg` Torpex, `0.12 s` delay) hits generic `isBuried` suppression (`shockR *= 0.35`) without an earthquake heave/geyser tier. |

Tuning Spec 0057 noise constants again cannot fix faults 1–9: photorealism requires real fluid
detail and directional light transport for explosions, an optical + physical 3D shockwave, and
pooled animated destruction across every target class without rebuilding continental `.pck` packs.

## Decision

Keep Godot 4.7 Forward+ (`Safe` render thread), the engine-free deterministic core
(`IronSkies.FlightModel`, `double` + `DeterministicMath`), `RenderOrigin` (ADR-0006), `--globe`
tangent frames (ADR-0014), and zero continental `.pck` rebuilds (ADR-0028). Upgrade explosions,
shockwaves and target destruction through four coupled architectural decisions.

### 1. Animated 3-component physical shockwave and shared shock-arrival bus

Every explosive detonation drives a physically synchronized shockwave using a near-field
Sedov–Taylor expansion law transitioning smoothly to acoustic speed (`343 m/s`, matching
`DetonationAudioSynth.cs`):

1. **Optical compression refraction shell (all weather / RH):**
   - **Primary path:** A lightweight `PostTransparent` `CompositorEffect`
     (`ShockwaveRefractionCompositorEffect.cs`) executing a single compute pass over
     `GetColorLayer(0, useMsaa)` with resolved reverse-Z depth (`AccessResolvedDepth = true`). It
     analytically intersects up to `16` active spherical blast shells and applies a Fresnel-weighted
     radial screen-space warp proportional to Friedlander peak overpressure $\Delta P(R)$, strictly
     reverse-Z depth-gated so closer cockpit frames, wings and gun barrels are never distorted.
   - Because it runs `PostTransparent`, it refracts **both** opaque terrain/buildings and
     transparent smoke/debris/water without Godot's built-in opaque-buffer mip-chain copy. It
     immediately early-outs at **zero GPU cost** when `activeWaves == 0`, skips auxiliary
     `< 256×144` `SubViewport`s (e.g. Spitfire rear-view mirror), disables itself on `Low`, and
     follows `VolumetricCloudsCompositorEffect` RD lifecycle rules (no `Texture2Drd` mutation inside
     `_RenderCallback`; 6-frame deferred RID retirement).
   - **Proven fallback:** If Phase 1 prototyping on Forward+ MSAA 4× shows driver issues or
     `> 0.35 ms` at 4K `High`, fall back to an instanced 3D geodesic hemisphere (`~180` tris)
     sampling `hint_screen_texture` (proven by `spitfire_exhaust.gdshader`), kept `Visible = false`
     when idle (`0` copy cost) and disabled on `Low`.
2. **3D vertex-displaced Mach-stem and Wilson condensation dome:**
   - Replace the flat Mode 1 billboard with an instanced 3D geodesic hemisphere (`MultiMesh`) with
     3D noise-sculpted skirt/crest, a vertical Mach-stem reflection collar at ground contact, and
     soft reverse-Z depth fades (`>= 4–10 m` dome, `>= 0.5 m` collar) to avoid MSAA 4× edge halos.
   - Condensation opacity and thickness read live humidity/wetness from `WorldSurfaceWeatherModel`
     (upgrading cleanly to ADR-0041 `CloudFieldModel` v3 vertical humidity profiles), while the base
     Mach-stem dust/air collar remains visible even in dry inland daylight.
3. **Terrain-conforming scour ring and rolling perimeter dust/spray wave:**
   - Keep a depth-projected slope- and `--globe`-conforming scour ring (`BoxMesh` decal) AND
     continuously spawn `16–32` low-altitude rolling dust-kickup puffs (or surface spray rings over
     water) along the moving perimeter $r = R_{\text{shock}}(t)$ so ground and sea visibly erupt
     outward ahead of the plume.
4. **Shared shock-arrival timing bus (`ActiveShockwaves` / `ComputeShockArrivalSec`):**
   - Exposes active blast fronts `(EpicenterAbs, FrontRadiusM, MaxRadiusM, EquivalentTntKg, TimeSec, Seed)`
     to three consumers simultaneously: (i) optional airframe aerodynamic buffet and cockpit jolt
     strictly at wave arrival $t_{\text{arrive}}$ (camera jolt strictly gated on the owner's
     `cockpit_camera_shake` setting / `GameSettings.CockpitCameraShakeEnabled`, default `false`), (ii) Spec 0059 Friedlander audio arrival, and
     (iii) wave-triggered directional target collapse and forest shockwave whip at the exact moment
     the front strikes each target.

### 2. Photoreal fireball, 6-way pyroclastic plume, 3D ejecta, water spire and POM craters

- **Project-original offline fluid flipbooks + 6-way directional lightmaps (ADR-0015 Protected):**
  Bake 3 compact BC7 `8×8` atlases (`1024²–2048²`, `~16–24 MiB` VRAM, target `<= 15 MiB` compressed
  disk) offline via Blender Mantaflow / OpenVDB / Cycles on Google AI Ultra Colab (`tools/colab/`):
  1. *Atlas 1 (Fireball & Pyroclastic Billow):* Alpha, normalized blackbody temperature, and 2D
     optical-flow motion vectors for smooth sub-frame interpolation at 60–160+ fps.
  2. *Atlas 2 (6-Way Directional Lightmap, `+X/+Y/+Z` & `-X/-Y/-Z`):* Per-lobe 3D sun relief,
     self-shadowed crevices, and **internal blast-core illumination** (`dot(dirToFireball, 6-way)`)
     in 2 texture taps — sharper and faster than 4-octave fragment `vnoise`.
  3. *Atlas 3 (Water Spire / Spray Curtain & Crater POM Atlas):* Hydrodynamic spray streaks,
     falling droplet sheets, and crater albedo/normal/height relief.
  - All baked textures, debris meshes and original VFX shaders are **Protected (`LICENSE-ASSETS.md`)**,
    built strictly from original/CC0/PD/MIT/Apache/BSD inputs (zero GPL/CC BY-SA/NC/ND packs or
    weights). Every shader preserves a deterministic procedural fallback when Protected atlases are
    absent so clean MIT clones build and pass tests (ADR-0015).
- **Kelvin blackbody HDR radiance & ADR-0040 / ADR-0041 light contract:**
  - Replace hand-tuned fire tints and hardcoded `sun_energy / 1.4` multipliers with a Kelvin
    blackbody curve (`4200 K -> 1000 K -> soot`) scaled to `SkyAtmosphereState` physical HDR ratios
    so explosions survive Spec 0075 dynamic exposure and `AgX` cleanly across midday, dusk, storm
    and night, clamped when Spec 0086's "reduce flashes" option is active.
  - Add a uniform array of the top `4` active blast core lights `(pos, radius, color, energy)` to
    plume, debris, crater and shockwave shaders so fireballs brightly light surrounding soot, dust
    and ground by day and night (lifting `DayMaxUnderGlow = 0.06`), complementing shadowless pooled
    `OmniLight3D` (`2/4/6/8` by preset) on opaque world meshes.
  - Every transparent explosion, shockwave, water and crater shader includes
    `volumetric_cloud_overlay.gdshaderinc` (with its `(1,1,1,1)` fallback guard) so clouds above
    occlude explosions, keeps `RenderPriority` strictly ordered (`0` water -> `1` craters -> `2`
    plumes -> `3` shockwaves/debris/water-columns/fire -> `4` core flash), and prepares single
    include hooks for Spec 0076/0084 `direct_sun.gdshaderinc` (blocking direct sun only) and
    Spec 0075 per-object aerial perspective.
- **Structured 3-zone plumes, tumbling 3D debris shards and 3D lathed water columns:**
  - Upgrade pyroclastic plumes with coherent stem entrainment, rolling toroidal cap vortex, and
    stick-aware density scaling (`960 / 1,440 / 2,048 / 3,072` billboards across `Low..Ultra`).
  - Expand ejecta whip pools (`256 / 512 / 1,024 / 1,536`) and add a dedicated `MultiMesh` pool of
    `256–512` tumbling 3D solid shards (soil clods, masonry, timber, glowing steel) that emit
    secondary impact dust or water-splash puffs on ground/water contact.
  - Replace 8 crossed flat water quads with an instanced 3D open-cone/lathed spire mesh with
    vertex-animated radius/height + Atlas 3 spray streaks, parabolic droplet curtains and
    concentric surface foam rings (zero fire, soot or crater on water).
- **Excavation-animated POM craters and confirmed bug fixes:**
  - Reveal craters smoothly behind the lifting dust skirt (`0.08–0.45 s`), add parallax occlusion
    depth + raised berm lip + cooling incandescent ember core (`0–6 s`, dusk/night), clamp `boxH`
    to `2.5–5.5 m` and reject steep surfaces (`abs(dot(sceneNormal, v_up)) < 0.55` via screen-space
    derivatives) so craters never project onto vehicles or building walls.
  - Add `ImpactMediumKind.Air = 8` (fits the existing 4-bit field `0..15` in `42 B`
    `TypeStructDetonation` with zero wire-size growth), fix `StrategicHazardResolver.cs` BLEVE
    `FuelMassKg` propagation, and add a Tallboy/earthquake subterranean heave & rock-geyser tier
    (`ExplosiveKg >= 1500` + buried).

### 3. Zero-rebuild animated target destruction across all 7 target classes

Authoritative permanent ruin/wreck states stay unchanged in `WorldDestructionState`,
`GroundVehicleSim`, `TrainConsistSim`, `MaritimeVesselSim`, `AaaBatteryModel` and
`StrategicHazardResolver`. Animated collapse is a **transient visual bridge (`0.8–3.5 s`)** plus
two small deterministic sim upgrades (road blast tumble and directional train derailment),
implemented via an engine-free `TargetCollapseModel.cs` (`double` + `DeterministicMath`, `0 B/tick`)
and a single pooled client renderer `TargetDestructionAnimator` (bulk `MultiMesh.Buffer`, `0` Godot
`RigidBody3D`, `0` `.pck` rebuilds, `0` new network wire types).

A shared `16`-slot detonation epicenter ring buffer (fed from local `StoreSystem`,
`StrategicCascadeRecord`, and MP `TypeStructDetonation = 23` / `TypeStrategicCascadeEvent = 40`)
supplies exact blast direction and shock arrival to any target transitioning within `2.5 s` and
`2.5 R`. Transitions without a recent epicenter (late-join, area stream-in, distance `> 3.5 km`)
render straight into their authoritative ruin/wreck state (zero replay storms). Every collapsing
piece falls to ground or water and hands over cleanly to its permanent ruin/wreck — nothing hangs
or vanishes in mid-air.

| # | Target class | Zero-rebuild animated destruction & handover |
| --- | --- | --- |
| **1** | **Buildings & landmarks** | **L0/L1 instanced:** read intact transform/roof kit before zeroing intact slot; spawn pooled collapsing intact proxy (`structure_common.gdshaderinc` collapse mode via unused `INSTANCE_CUSTOM.zw`: pancake/implode or directional topple + `2–4` shearing roof slabs + `6–14` masonry/timber chunks + material-tinted dust veil) while permanent ruin emerges via `INSTANCE_CUSTOM.z` reveal progress. **L0/L1 extruded:** spawn `Flat`/`Gable` proxy from `ResidentExtrudedSlice` OBB. **L2 8 km blocks:** smooth `1.2 s` CPU interpolation of `block_damage_mask` + falling spire proxies. **Landmarks:** never `QueueFree()` intact mesh before ruin mesh/`*_ruin.glb` is ready; drive `collapse_progress` + `blast_origin_local` in `landmark_packed_common.gdshaderinc` and swap atomically under peak dust curtain. |
| **2** | **Bridges & dams** | Split generic cell bridges into per-cell child `MeshInstance3D` (eliminating full-2km-cell eviction pops; rebuild only the bridge in `< 0.5 ms`). Diff `prevStages` vs `StageBits` to spawn 2 hinged half-span girder/arch/deck proxies that buckle (`0° -> 75°`), shear free and plunge under gravity, triggering a linear `IWaterSurfaceProvider` splash curtain or dry dust boil. Dam bays (initial breach + hydrostatic flank erosion) calve `6–10` downstream monolith blocks (`v ∝ sqrt(2 g head)`) + exact-bay whitewater blowout feeding `DamReservoirAndFloodRenderer`. |
| **3** | **Ground vehicles & trains** | Engine-free `AnalyticTumbleSolver` (`0 B/tick`, 30 Hz `CombatSubTicks`) converts `LastBlastImpulse` into directional skid, hop, yaw spin and `90°/180°` rollover on terrain slope; tank `AmmoCookoff`/lethal hits launch a spinning turret proxy + hatch jet-flame; authored GLBs switch from flat tinting to a shared damage `ShaderMaterial` (soot, ember cracks, sag). `DerailmentSolver.BeginDerailment` takes `blastPos` for directional push + parked-car rollover; rail cuts burst sleepers/gravel/steel before `RailDamageVisual`. |
| **4** | **Maritime vessels & subs** | Extend `MaritimeVesselSim.StepSinking` roll to `±110°–165°` (capsize) and pitch to `±48°`; track `bool IsHullBroken` in `MaritimeVesselSim`/`MaritimeDamageModel` and replicate it via `EntityEventKind.HullBreak = 6` on Channel 3 `TypeEntityEvent = 37` (`21 B`, zero wire growth) for two hinged breaking-keel halves + superstructure chunks + magazine flash on `MagazineDetonation`/`TankerBleve`; launch deck turret proxies at `DeckArmamentIntegrity01 <= 0.05`; emit oily smoke whenever `FireIntensity01 > 0.15`; add waterline froth/steam collar on submerging decks; fix shallow-water `Sunk` vanish bug by only culling when superstructure submerges below `WaterSurfaceM - 1.0`. |
| **5** | **AAA, radars & searchlights** | Never write `BarrageBalloon` into `_wreckBuf` (fixes 300 m floating wreck): spawn hydrogen fireball + crumpling flaming envelope falling to ground. Radars halt spin, spark and topple `80°` into a collapsed-dish wreck mesh; guns/directors/projectors kick/tumble with cook-off sparks + searchlight arc-flash shatter; sandbag revetments char/breach via `INSTANCE_CUSTOM` in `airfield_prop.gdshader`. |
| **6** | **Strategic facilities** | Keep intact (increasingly scorched/venting) meshes during `Breached` and `BurningOrVenting`; trigger collapse on `CatastrophicDestroyed`/`CookOffPending` synced to `StrategicCascadeRecord`: oil-tank roof blasts skyward (`25–45 m/s`) while walls peel/buckle; cracking towers hinge/topple (`2.2–3.5 s`) with pipe sparks/steam; sawtooth factory roofs flutter off as spinning corrugated sheets; bunkers eject concrete spall fountains. |
| **7** | **Forests / trees & craters** | Zero-rebuild GPU forest response (`ForestStreamer.BlastResponse.cs`) pushing `uniform vec4 blast_waves[8]` (radial crown whip `+3.5–7.0 m`, damped elastic rebound `1.5–2.5 s`, torn leaf/splinter burst) and `uniform vec4 blast_scars[32]` (permanent radial trunk snapping/flattening inside crater core; defoliation via `ALPHA_SCISSOR_THRESHOLD`, `15°–35°` outward lean and charred bark in blast fringe) across `tree.gdshader`, `tree_trunk.gdshader` and `tree_impostor.gdshader` (`<= 32` dot tests/vertex, all LODs & `--globe`). |

### 4. PC simulation budgets, file-size compliance, licensing and review gate

**Performance and resource budgets (RX 9060 XT @ 3608×2030 & 1080p baseline, ADR-0040 context):**
Idle cost MUST be strictly **`0.00 ms` GPU, `0` draw calls, `0` screen copies, `0 B/frame` CPU**.
Sim core: **`0 B/tick`**, `<= 0.05 ms/tick`. Main-thread `_Process` (single-pass render-time update,
`SetProcess(false)` on children, `phys_vis_ms = 0.000 ms`): **`0 B/frame` steady-state GC** (`0`
Gen0/1/2 GCs in `--only alloc`), `<= 0.40 ms/frame` CPU during a 12–40 bomb stick. Total batched
draw calls across all explosion + destruction pools: **`<= 16`** (`0` idle). Compressed disk/pack
growth across Minimal + Full exports: **`<= 25 MiB`** (target **`<= 15 MiB`**).

| Metric | Low | Medium | High | Ultra |
| --- | --- | --- | --- | --- |
| **GPU delta — single bomb (close)** | `<= 0.35 ms` (1080p) | `<= 0.60 ms` (1080p) | `<= 0.85 ms` (1080p) / `<= 1.25 ms` (4K) | `<= 1.60 ms` (4K) |
| **GPU delta — 12–40 bomb stick** | `<= 0.70 ms` (1080p) | `<= 1.10 ms` (1080p) | `<= 1.35 ms` (1080p) / `<= 1.85 ms` (4K) | `<= 2.40 ms` (4K) |
| **VRAM (atlases + pools + meshes)** | `<= 16 MiB` | `<= 32 MiB` | `<= 64 MiB` | `<= 96 MiB` |
| **Active detonation slots** | `16` | `24` | `32` | `48` |
| **Animated shockwaves (refraction + dome)** | `4` (scour ring only) | `8` (`<= 4` refr. `< 2.5 km`) | `12` (`< 4.0 km`) | `16` (`< 6.0 km`) |
| **Plume / fireball billboards** | `960` | `1,440` | `2,048` | `3,072` |
| **Ballistic debris whips / 3D chunks** | `256` / `64` | `512` / `160` | `1,024` / `320` | `1,536` / `512` |
| **Pooled `OmniLight3D` (shadowless)** | `2` | `4` | `6` | `8` |
| **Concurrent collapsing buildings / bridges** | `8` | `16` | `28` | `48` |
| **Concurrent animated wrecked veh/trains/ships/AAA** | `8` | `16` | `24` | `32` |
| **Concurrent blast-bent/snapping trees** | `0` (instant clear) | `64` (`< 1.5 km`) | `192` (`< 2.0 km`) | `384` (`< 2.5 km`) |
| **Pooled craters** | `64` | `96` | `128` | `192` |

4K `High` 12–40 bomb stick sub-budget (`<= 1.85 ms`): shockwaves `<= 0.45 ms`, pyroclastic
fireball/plume `<= 0.75 ms`, animated target destruction `<= 0.50 ms`, craters/lights/water
`<= 0.15 ms`. Distance LOD scales emission (`1.0× < 1.5 km`, `0.6× 1.5–4 km`, `0.3× > 4 km`),
skips 6-way/motion-vector taps beyond `5 km`, skips refraction outside frustum/range, evicts
oldest/farthest slots on carpet-stick saturation, and degrades saturated or `> 3.5 km` collapses
into a fast `0.5 s` sink + dust curtain handover.

**File-size ratchet and modularity (`check_file_sizes.py`):** Every new C# and Python file stays
`<= 1,200` lines. Zero growth is permitted in ratcheted files (`WorldDestructionState.cs` `2,893`,
`ForestStreamer.cs` `2,415`, `CombatVisual.cs` `1,561`, `StructureObstacleField.cs` `1,417`,
`DestructionNetProtocol.cs` `1,394`, `VolumetricCloudsCompositorEffect.cs` `1,390`,
`DestructionInterestScheduler.cs` `1,344`), and `DetonationFxSystem.cs` (`1,164 / 1,200`) must not
exceed `1,200` — all new systems live in dedicated classes or `partial` files.

**Review and exit rule:** Every phase is verified against historical WW2 gun-camera, strike-camera
and demolition reference photographs/footage (kept in git-ignored `reference-photos/`, never
committed) across yield tiers, mediums, day/dusk/night, all 7 target classes and a 12–40 bomb
carpet stick on `High` and `Ultra`. If the `PostTransparent` shockwave refraction prototype exceeds
`0.35 ms` at 4K `High` or exhibits MSAA 4× artifacts, switch to the spatial `hint_screen_texture`
geodesic dome fallback before Phase 2.

## Alternatives considered

| Option | Why not |
| --- | --- |
| Real-time 3D Eulerian fluid / smoke simulation on GPU | Exceeds the `<= 1.85 ms` 4K budget for a single heavy bomb and collapses completely during a 12–40 bomb B-17 carpet stick; also breaks cross-GPU consistency and adds tens of megabytes of 3D grid VRAM per blast. |
| Real-time Voronoi fracture + Godot `RigidBody3D` per building, vehicle and tree | Spawning hundreds of `RigidBody3D` bodies per stick violates the `0 B/frame` GC gate, stalls the 240 Hz physics loop, breaks floating-origin rebasing (`16 km`) and `--globe` curved gravity, and diverges between Linux and Windows clients. |
| Pre-fracturing buildings/trees offline and rebuilding continental `.pck` bundles | Multi-day continental rebuild and multi-gigabyte release-pack churn (ADR-0028) for transient `1–3 s` collapse motions that pooled runtime proxies and GPU vertex shaders already cover with `0 MiB` world-pack growth. |
| Tuning Spec 0057 procedural 2D `vnoise` shaders without offline fluid flipbooks | Keeps blurry procedural silhouettes, flat single-tap shading, and discrete puff separation; 6-way directional lightmaps + optical-flow flipbooks deliver higher visual fidelity at lower fragment-shader ALU cost. |
| Spatial `hint_screen_texture` dome as the sole refraction mechanism | Triggers Godot's opaque-buffer copy + mip chain (`~0.3–0.6 ms` at 4K) and cannot refract transparent smoke, water or debris; retained as the proven fallback if `PostTransparent` MSAA 4× compute shows issues. |
| Post-process neural/AI frame upscaling or blast synthesis | Temporally unstable across fast cockpit turns, GPU-vendor dependent, and risks hallucinating or hiding aircraft (same rejection as ADR-0040). |

## Consequences

- `DetonationFxSystem` public APIs (`CaptureStores`, `EnqueueEvent`, `EnqueueNetDetonation`,
  `UpdateFx`, `SetWeatherState`, `SetWind`, `SetQualityPreset`, `SetVolumetricCloudBuffer`),
  Channel 1/2/3 wire types, `42 B` `TypeStructDetonation`, and all continental `.pck` world packs
  remain backward compatible (`ImpactMediumKind.Air = 8` uses existing 4-bit encoding;
  `EntityEventKind.HullBreak = 6` uses the existing `byte` event kind in `21 B` `TypeEntityEvent = 37`).
- New baked flipbooks, 6-way atlases, crater/debris assets and project-original shaders add
  `~15 MiB` (`<= 25 MiB`) to exports, registered in `tools/gen_export_presets.py` and
  `docs/assets-and-licensing.md` under `LICENSE-ASSETS.md` (Protected), with clean procedural
  fallbacks for MIT clones.
- Road-vehicle blast tumble and directional train derailment alter post-hit vehicle/car resting
  poses; existing vehicle/train unit tests must be updated alongside the new deterministic tests,
  while aircraft flight physics and take-off goldens remain bit-identical.
- Existing `--detonation-showcase` baselines are superseded and expanded into a multi-class
  explosion + destruction QA suite.
- When ADR-0040 P1 (Spec 0075 dynamic exposure) and ADR-0041 W1–W3 (Specs 0082/0084 cloud field
  and direct-sun shadows) land, blackbody HDR ratios, humidity hooks and `direct_sun.gdshaderinc`
  connect through single prepared hook points instead of requiring a second VFX rewrite.

**Not yet proven**

- `PostTransparent` `CompositorEffect` compute refraction over MSAA 4× color + resolved reverse-Z
  depth staying `<= 0.35 ms` at `3608×2030` without sub-pixel silhouette leaks around cockpit frames.
- BC7 compression quality on 2D optical-flow motion vectors and 6-way directional lightmaps for
  dark soot plumes under `AgX` (may require split RG8/BC5 motion-vector storage inside the `25 MiB`
  cap).
- Sustained `<= 1.85 ms` 4K `High` GPU cost during a 40-bomb B-17 carpet stick combining active
  shockwaves, 6-way plumes, and 28 concurrent building collapses.
- Seamless visual handover of L0/L1/landmark/bridge proxies into permanent ruins across all camera
  angles (including steep top-down bombsight views) without double-draw flicker or floating rubble.

Phases 0, 1 and 3 of [Spec 0088](../specs/0088-photoreal-explosions-shockwaves-and-animated-destruction.md)
each start with a focused measurement prototype of these items.

## Owner decisions (pending sign-off)

1. **Offline fluid flipbooks & 6-way lightmaps (Colab / ADR-0015 Protected):** Confirm baking 3
   compact BC7 `8×8` atlases via Blender Mantaflow on Google AI Ultra Colab (target `<= 15 MiB`
   compressed disk, hard cap `<= 25 MiB`, procedural fallback retained for clean MIT clones) rather
   than staying 100 % procedural.
2. **Shockwave optical refraction mechanism:** Confirm prototyping the `PostTransparent`
   `CompositorEffect` first (refracts opaque world + transparent plumes/water, zero idle cost,
   skipped on rear-view mirror and `Low`) with automatic fallback to a depth-gated spatial
   `hint_screen_texture` dome if the Phase 1 4K MSAA 4× prototype exceeds `0.35 ms`.
3. **PC quality-tier budgets & camera-shake default:** Confirm the preset GPU/VRAM/concurrency
   caps above (`<= 1.35 ms` 1080p High / `<= 1.85 ms` 4K High / `<= 2.40 ms` 4K Ultra on 12–40 bomb
   sticks; `0.00 ms` idle) and keeping shockwave cockpit camera jolt strictly gated on the existing
   `cockpit_camera_shake` setting (`GameSettings.CockpitCameraShakeEnabled`, default `false`).
