# 0080 — Aircraft and cockpit materials

**Status:** implemented, owner blind vote open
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

### 2. Unified layered exterior PBR shader core (`airframe_pbr_core.gdshaderinc`, `airframe_exterior_pbr.gdshader`, `airframe_damaged.gdshader`)

- Shared shader core `game/assets/shaders/airframe_pbr_core.gdshaderinc` backs both intact `airframe_exterior_pbr.gdshader` (`cull_back`, Early-Z intact LOD0 + `NextPass` hull inside) and `airframe_damaged.gdshader` (`cull_disabled` + `AIRFRAME_FRACTURE_CUTS`, pre-warmed on LOD1/2 for zero runtime shader-swap hitches when taking hits), preserving all source 4K albedo/normal/ORM textures (single-tap ORM: `roughness.g`, `metallic.b`) within `<= 5%` colour reflectance drift under neutral white light while supporting optional baked wear masks later:
  - **Layered response:** metal, primer, paint/satin sheen, fabric roughness, dirt, exhaust soot, oil streaks, bare Alclad panel breakup & brushed grain, and dynamic rain wetness (`ground_weather()` darkening matte paint and raising wet specular streaks).
  - **Stressed-skin micro-waviness (oil-canning):** subtle per-sheet object-space normal perturbation (vertex-precomputed local tangents) aligned along fuselage/wing rib and stringer spacing so grazing sky/sun highlights undulate organically across riveted aluminum instead of dead-flat CG tubes.
  - **Environmental sky/cloud Fresnel reflection:** couples `atmo_mirrored(...)` with Godot's reflection probe (receiving overhead clouds from [Spec 0155](0155-volumetric-cloud-underside-relief-silver-lining-and-skylight.md)) for crisp grazing specular highlights along cowlings, spines, wing fillets, and canopy frames.
  - **Full battle-damage compatibility:** preserves all existing `DetachedMask` jagged tear planes, sheared duralumin lips, bullet holes, scorching, embers, and hollow interior tint seamlessly.

### 3. Fleet-wide runtime wiring (`game/scripts/AircraftVisual.Materials.cs` & `AircraftVisual*.cs`)

- Cached shared `ShaderMaterial` per `(aircraft, material, textures, role)` (`0%` VRAM growth, `0 B/frame` steady-state, zero lazy mid-flight shader stalls) applied across all exterior opaque airframe surfaces (excluding glass, propellers, exhausts, lights, and emissives) with per-instance `instance_wear` and `mesh_origin`/`mesh_rotation` set post-`MergeStaticSurfaces` and cutaway override safety.
- Deterministic FNV-1a/SplitMix64 mission-seed wear (`New`/`Used`/`Worn`, defaulting to `Used` when unseeded) wired consistently across Single Player, Multiplayer, AI/traffic aircraft, and the Aircraft Gallery.

### 4. Cockpit material classes & canopy micro-scratches

- Refined `cockpit_finish.gdshader`, `cockpit_rigid_pbr.gdshaderinc`, and `spitfire_cockpit_finish.gdshader` (building on [Spec 0134](0134-cockpit-pbr-visual-overhaul.md)) to cleanly separate satin enamel cockpit metal, chipped metallic wear edges, tactile leather micro-relief, harness webbing velvet lift, rubber grips, anodized Bakelite bezels, and glossy dial glass under the Spec 0076/0155 reflection probe and crisp own shadow (zero hardware `ANISOTROPY` on procedural zero-tangent meshes).
- Refined `cockpit_glass.gdshader`, `cockpit_passive_glass.gdshader`, and `spitfire_canopy_glass.gdshader` with live `atmo_mirrored` sky/cloud reflection coupling (strictly excluding `reflector` optics so gunsight combiners stay glare-free), narrow `pow(cos, 6)` sun-facing Perspex micro-scratches (never obstructing [ADR-0024](../adr/0024-realistic-aircraft-visibility-and-spotting.md) spotting), interior coaming reflection, and exterior rain sheen ([Spec 0086](0086-precipitation-fog-and-storms.md)).

## Plan

1. [x] Baseline fleet-wide cockpit ContactAO/ORM, patina, directional self-shadowing, and shaded passive glass ([Spec 0134](0134-cockpit-pbr-visual-overhaul.md)).
2. [x] Implement engine-free `AircraftMaterialFinishModel.cs` (7 `AirframeFinishClass` archetypes across all 47 aircraft + deterministic FNV-1a/SplitMix64 `New`/`Used`/`Worn` wear presets) with `AircraftMaterialFinishModelTests.cs`.
3. [x] Implement unified exterior PBR core `airframe_pbr_core.gdshaderinc` shared by `airframe_exterior_pbr.gdshader` (Early-Z `cull_back` LOD0) and `airframe_damaged.gdshader` (pre-warmed fracture/scorch LOD1/2).
4. [x] Wire fleet-wide cached `ShaderMaterial` exterior materials and wear seeds in `AircraftVisual.Materials.cs` / `AircraftVisual*.cs` (Single Player, Multiplayer, AI, and Gallery) at preload time with `0%` VRAM growth and `0 B/frame` runtime alloc.
5. [x] Refine cockpit material classes and sun-facing canopy micro-scratches across `cockpit_finish.gdshader`, `cockpit_rigid_pbr.gdshaderinc`, `spitfire_cockpit_finish.gdshader`, `cockpit_glass.gdshader`, `cockpit_passive_glass.gdshader`, and `spitfire_canopy_glass.gdshader`.
6. [x] Verify exterior & cockpit before/after captures on painted (`spitfire-mk9`), bare-metal (`p51d`), night matte (`lancaster-b1`), and doped fabric (`po2`), confirm `< 5%` neutral-sky colour drift, `p99` specular highlight lift, damage parity, and `<= +0.3 ms` `High` GPU budget (PR #210 `c388a635d`).
7. [ ] Optional follow-up: per-aircraft baked panel/handling wear masks (`tools/blender/` / Colab GPU offload) and update `docs/aircraft-playbook.md` after owner review.

## Results (2026-12-29, PR #210 & integrated `c388a635d`)

- **Tests, VRAM & alloc gates:** `dotnet test` `5,076 / 5,076` passed (incl. `AircraftMaterialFinishModelTests` & `FleetEnvelopeTests.Category7` zero-`float` determinism), `dotnet build` 0 warnings/0 errors, `check_licenses.py` / `check_file_sizes.py` / `check_docs.py` 0 issues; `./tools/run_gates.sh --only alloc` PASS (`57.4 B/f`, `0 B/f` added); `0%` texture VRAM growth (`<= 10%` cap).
- **Standalone & integrated verification (`High`/`Ultra` `1920×1080` + Gallery `1600×900` vs baseline `1cb65c526`):**
  - `aircraft-closeup` (`spitfire-mk9`): masked diffuse drift **`+2.91%`** (`< 5%` cap; full masked mean `+4.81%` even with specular highlights), `ac p99 0.723 -> 0.818` (`p95 0.627 -> 0.724`), crisp satin cowling/spine/wing-fillet sheen & subtle wear, GPU `4.17 -> 4.27 ms` (`+0.10 ms` standalone; `4.33 ms` integrated).
  - `p51d-closeup`: distinct bare Alclad aluminum sheets, brushed grain, gleaming wing-root fillet, matte anti-glare panel, `p99 0.928 -> 0.957` (flight), GPU `4.16 ms` (`+0.08..+0.14 ms`).
  - `caen-cockpit`: satin exterior wing reflection visible from cockpit, crisp enamel frames/Bakelite bezels, glare-free Mk II* combiner, GPU `4.40 -> 4.55 ms` (`+0.15 ms`).
  - `formation6-high` (6 Spitfires, `High`): GPU `4.48 -> 4.55 ms` (`+0.07 ms`, well under `+0.3 ms` ceiling); `lancaster-b1` night matte and `po2` doped fabric visually verified.
- **Integrated 4K GPU check (`c388a635d`, `3616×2034` London sideways):** clear `High` `gpu50 = 4.90 ms`, `Ultra` `8.88 ms`, `gc0/1/2 = 1/0/0`.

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

- Owner blind vote across the integrated captures (if desired under ADR-0040 §1):
  `python3 tools/photoreal_review.py vote --set L --old ~/.cache/iron-skies/photoreal-leap/baseline --new ~/.cache/iron-skies/photoreal-leap/integrated --out build/review/vote080-L`.
- Optional step 7: per-aircraft baked wear masks and `docs/aircraft-playbook.md` recipe update after owner review.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-26 — Baseline cockpit PBR, optical glass, and self-shadowing shipped in [Spec 0134](0134-cockpit-pbr-visual-overhaul.md).
- 2026-12-29 — Activated under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) (PR #206).
- 2026-12-29 — Implemented and merged in PR #210 (`c388a635d`) with `AircraftMaterialFinishModel`, unified `airframe_pbr_core.gdshaderinc` (`airframe_exterior_pbr`/`airframe_damaged`), fleet `AircraftVisual.Materials.cs`, and cockpit/canopy refinements; verified integrated on `c388a635d`.
