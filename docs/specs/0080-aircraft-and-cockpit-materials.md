# 0080 — Aircraft and cockpit materials

**Status:** active (in progress)
**Updated:** 2026-12-29
**Area:** aircraft art, rendering, shaders, tools

> **Related:** [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) Pillar 4,
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P5,
> [ADR-0010](../adr/0010-blueprint-driven-aircraft.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [aircraft playbook](../aircraft-playbook.md),
> [spec 0056](0056-cockpit-geometry-and-visual-accuracy.md), [spec 0076](0076-direct-shadows-and-aircraft-light.md),
> [spec 0134](0134-cockpit-pbr-visual-overhaul.md),
> [spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md).

## Goal

Painted camouflage, bare metal, doped fabric, rubber, leather, and optical glazing look like genuinely distinct physical materials in every light across all 47 flyable aircraft — both on the exterior airframe and inside the cockpit — without modifying aircraft 3D geometry.

## Current state

- All 47 flyable aircraft ship with 4K BC7 PBR exterior textures ([Spec 0114](0114-aircraft-texture-compression.md)) and data-authored paint schemes (`scheme.json`), but intact exteriors still render through generic glTF `StandardMaterial3D` with a uniform matte/plastic specular response (`mp-combat-tracers.jpg` forensic baseline: `spitfire p99 = 0.756` vs photoreal target `0.882`), dead-flat panel normals, and no per-scheme finish differentiation or stressed-skin waviness.
- Taking battle damage swaps exterior materials at runtime onto `game/assets/shaders/airframe_damaged.gdshader` ([ADR-0038](../adr/0038-realistic-friendly-fire-and-advanced-damage.md)).
- [Spec 0134](0134-cockpit-pbr-visual-overhaul.md) landed a first fleet-wide cockpit PBR pass (ORM/ContactAO, basic bevel wear, leather grain, directional cockpit self-shadowing, and shaded `cockpit_passive_glass.gdshader`), leaving distinct cockpit material classes and refined grazing canopy/frame reflections to finish alongside the Spec 0076/0155 cloud reflection probe.

## Requirements and constraints

- **Zero geometry edits:** no aircraft `.glb` or Blender exterior/cockpit geometry changes; markings, codes, and scheme colours remain data-authored and historically verified (`<= 5%` reflectance drift under neutral white light).
- **Budgets:** at most `+0.3 ms` GPU (`High`) in cockpit view and in a 6-aircraft formation; `<= 10%` texture VRAM growth per aircraft; `0 B/frame` steady-state managed allocation and zero lazy mid-flight shader-compilation or material-swap stalls.
- **Determinism & licensing:** `AircraftMaterialFinishModel` is engine-free, `double`/value-struct deterministic, and zero-alloc ([ADR-0007](../adr/0007-csharp-runtime.md)); all exterior/cockpit shaders carry `Protected project-original shader (ADR-0015)`; all C# files stay `<= 1,200` lines (`tools/check_file_sizes.py`).

## Design

### 1. Engine-free `AircraftMaterialFinishModel` (`src/IronSkies.FlightModel/Aircraft/AircraftMaterialFinishModel.cs`)

- Pure deterministic catalog mapping every aircraft ID and surface finish class:
  - Painted satin/matte wartime service camouflage (RAF/USAAF/Luftwaffe/VVS finish roughness & grazing clear/wax sheen — service camo stays authentically satin/matte, never restored museum gloss).
  - Doped linen fabric control surfaces/fuselages (flatter roughness, subtle rib weave/scallop response).
  - Anisotropic brushed bare metal (`p51d`, `b17g`, `b24j`, `p47d`, etc.) with subtle panel-to-panel tonal and directional grain shifts.
  - Night bomber ultra-matte finishes.
- Deterministic mission-seed squadron wear presets (`New`, `Used` [default], `Worn`) controlling subtle, non-toy-like edge wear, exhaust soot, and airflow oil streaks.

### 2. Unified layered exterior PBR shader (`game/assets/shaders/airframe_damaged.gdshader`)

- Upgrade and unify `airframe_damaged.gdshader` to serve **both intact and battle-damaged exterior surfaces** across the entire 47-aircraft fleet (zero runtime shader-swap hitch when taking hits), preserving all source 4K albedo/normal/ORM textures (`roughness.g`, `metallic.b`) within `<= 5%` colour reflectance drift under neutral white light while supporting optional baked wear masks later:
  - **Layered response:** metal, primer, paint/satin sheen, fabric roughness, dirt, exhaust soot, oil streaks, and dynamic rain wetness (`ground_weather()` / aircraft precipitation darkening matte paint and raising wet specular streaks).
  - **Stressed-skin micro-waviness (oil-canning):** subtle object-space normal perturbation aligned along fuselage/wing rib and stringer spacing so grazing sky/sun highlights undulate organically across riveted aluminum instead of dead-flat CG tubes.
  - **Environmental sky/cloud Fresnel reflection:** couples `atmo_mirrored(...)` with Godot's reflection probe (receiving overhead clouds from [Spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md)) for crisp grazing specular highlights along cowlings, spines, wing fillets, and canopy frames.
  - **Full battle-damage compatibility:** preserves all existing `DetachedMask` jagged tear planes, sheared duralumin lips, bullet holes, scorching, embers, and hollow interior tint seamlessly.

### 3. Fleet-wide runtime wiring (`game/scripts/AircraftVisual*.cs`)

- Apply the unified exterior PBR material across all exterior opaque airframe surfaces (excluding glass, propellers, exhausts, lights, and emissives) during aircraft load/preload (`0 B/frame` in flight, no lazy mid-flight shader stalls).
- Wire deterministic mission-seed wear and `AircraftMaterialFinishModel` parameters consistently across Single Player, Multiplayer, AI/traffic aircraft, and the Aircraft Gallery.

### 4. Cockpit material classes & canopy micro-scratches

- Refine `cockpit_finish.gdshader`, `cockpit_rigid_pbr.gdshaderinc`, and `spitfire_cockpit_finish.gdshader` (building on [Spec 0134](0134-cockpit-pbr-visual-overhaul.md)) to cleanly separate painted cockpit metal, chipped metallic wear edges, matte leather and webbing, rubber grips, anodized instrument bezels, and glossy dial glass under the Spec 0076/0155 reflection probe and crisp own shadow.
- Refine `cockpit_glass.gdshader`, `cockpit_passive_glass.gdshader`, and `spitfire_canopy_glass.gdshader` with ultra-subtle sun-facing Perspex micro-scratches and grazing glare (visible only near the sun angle, never obstructing [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md) spotting), crisp interior frame reflections, and full rain/frost/cloud-mist compatibility ([Spec 0086](0086-precipitation-fog-and-storms.md)).

## Plan

1. [x] Baseline fleet-wide cockpit ContactAO/ORM, patina, directional self-shadowing, and shaded passive glass ([Spec 0134](0134-cockpit-pbr-visual-overhaul.md)).
2. [ ] Implement engine-free `AircraftMaterialFinishModel.cs` (finish classes & deterministic `New`/`Used`/`Worn` wear presets across the 47-aircraft fleet) with unit tests.
3. [ ] Upgrade and unify `airframe_damaged.gdshader` into the layered intact+damaged exterior PBR shader (stressed-skin oil-canning, per-scheme satin/fabric/bare-metal response, edge wear/soot/oil, rain wetness, sky/cloud Fresnel reflection, full battle damage).
4. [ ] Wire fleet-wide exterior material application and wear seeds in `AircraftVisual*.cs` (Single Player, Multiplayer, AI, and Gallery) at preload time with `0 B/frame` runtime alloc.
5. [ ] Refine cockpit material classes and sun-facing canopy micro-scratches across `cockpit_finish.gdshader`, `cockpit_rigid_pbr.gdshaderinc`, `spitfire_cockpit_finish.gdshader`, `cockpit_glass.gdshader`, `cockpit_passive_glass.gdshader`, and `spitfire_canopy_glass.gdshader`.
6. [ ] Verify exterior & cockpit before/after captures on painted (`spitfire-mk9`) and bare-metal (`p51d`) pilot aircraft, confirm `<= 5%` neutral-sky colour drift, `p99` specular highlight lift, damage parity, and `<= +0.3 ms` `High` GPU budget.
7. [ ] Optional follow-up: per-aircraft baked panel/handling wear masks (`tools/blender/` / Colab GPU offload) and update `docs/aircraft-playbook.md` once fleet review passes.

## Acceptance and verification

- "Aircraft close-up", "parked on grass", and cockpit views win the `photoreal_review` blind vote; [ADR-0009](../adr/0009-aircraft-visual-review-loop.md) gallery snapshots verified on painted (`spitfire-mk9`) and bare-metal (`p51d`) airframes.
- Under a neutral white test sky, exterior paint reflectance stays within `<= 5%` of scheme colours; Spitfire sunlit grazing specular highlights climb from baseline `p99 = 0.756` toward target `~0.88` without plastic gloss.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (including `AircraftMaterialFinishModelTests`), `dotnet build --disable-build-servers game/IronSkies.Game.csproj`.
- `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, `python3 tools/check_docs.py`.
- `tools/capture_aircraft_snapshots.sh`, `tools/cockpit_smoke_test.sh`, damage visual test, `./tools/run_gates.sh --only alloc`, `<= +0.3 ms` `High` GPU check, and full `tools/run_gates.sh`.

## Risks and decisions

- **Over-weathering / museum gloss:** heavy wear reads like a miniature toy and uniform clear-coat looks like a restored warbird; default to authentic wartime `Used` wear and per-scheme matte/satin roughness verified against period photos.
- **Spotting occlusion from canopy scratches:** keep Perspex micro-scratches strictly gated to narrow forward sun-glare angles so air-to-air spotting remains razor-clear.
- **Unified shader vs material swap:** unifying intact and damaged airframes on `airframe_damaged.gdshader` removes combat hitches while keeping intact aircraft branch-cheap when `detached_mask == 0u` and `damage_scorch == 0`.

## Remaining work

- Steps 2–6 active on `feature/0080-aircraft-and-cockpit-materials`; step 7 optional baked masks follow fleet review.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-26 — Baseline cockpit PBR, optical glass, and self-shadowing shipped in [Spec 0134](0134-cockpit-pbr-visual-overhaul.md).
- 2026-12-29 — Activated under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) with `AircraftMaterialFinishModel`, unified intact+damaged layered exterior PBR shader (`airframe_damaged.gdshader`), stressed-skin waviness, and cockpit/canopy refinements.
