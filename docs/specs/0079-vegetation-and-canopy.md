# 0079 — Trees, 3D bocage hedges and continuous forest canopy

**Status:** active (in progress)
**Updated:** 2026-12-29
**Area:** vegetation, terrain, rendering, tools, art

> **Related:** [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) Pillar 3,
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P4,
> [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md) (`MultiMeshBulkUpload` & `AirfieldSpatialIndex`),
> [spec 0017](0017-vegetation-forests.md), [spec 0044](0044-ground-photorealism-milestone-b1.md),
> [spec 0049](0049-southern-england-satellite-fused-forests.md), [spec 0077](0077-composed-ground.md),
> [spec 0135](0135-vegetation-foliage-and-ground-clutter.md),
> [spec 0154](0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md). Needs specs 0075 and 0076.

## Goal

Woods read as one rough, deep, continuous organic canopy, single trees read as varied European species with leaf-cluster lighting rather than uniform green balls, and every *bocage* field border reads as a raised 3D hedgerow casting crisp directional shadows from low level to medium altitude with zero dither stipple.

## Current state

- [Spec 0135](0135-vegetation-foliage-and-ground-clutter.md) replaced 4×4 Bayer stipple with complementary IGN on `tree.gdshader`, `tree_impostor.gdshader`, and `ground_clutter.gdshader`, added initial multi-bough normal breakup and crown-core PBR `AO`, calibrated summer deciduous tones, and raised `GroundClutterRing` (`MaxGrass = 14,000`, incremental worker-cached under [Spec 0137](0137-online-multiplayer-smoothness-and-reconciliation.md)).
- `ForestAssets.cs` still provides only six species (beech, oak, spruce, pine, fir, birch) plus a poplar card, with limited crown silhouette variety; `ForestStreamer.Bocage.cs` places roadside hedges/oaks only, not rural field-edge *bocage* hedges.
- [Spec 0077](0077-composed-ground.md) procedural field boundaries (`terrain_fields.gdshaderinc`) draw flat 2D painted stripes on the terrain albedo (`mp-combat-tracers.jpg` forensic gap); from low and medium altitudes they lack 3D ridge relief, sunlit/shaded flanks, and real 3D hedge meshes.
- `ForestStreamer` uses pooled buffers and strict allocation limits ([Spec 0033](0033-forest-gc-and-megacity-gpu.md), [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md)). Season colours, wind, snow, and wetness already exist as shader inputs.

## Requirements and constraints

- **GPU & streaming:** at most `+0.5 ms` GPU (`High`) over Kent, Normandy, and the Ardennes (`<= 8.5 ms` High / `<= 16.0 ms` Ultra whole-frame ceilings, [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md)); `0 B/frame` steady-state managed allocation; bulk `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances` uploads only (never `SetInstanceTransform`).
- **Determinism & wrap parity:** Tier A shader hedges and Tier B CPU `MultiMesh` hedges must agree 1:1 on the `10,240 m` wrap period of `terrain_fields.gdshaderinc` (`double` + `DeterministicMath` engine-free model, identical across Linux/Windows and flat/`--globe`).
- **Ultra pre-pass discipline:** keep terrain normal perturbation distance-gated (`<= ~4 km` where pixel size `< 6 m`) so the `Ultra` normal-roughness pre-pass stays within budget.
- **Data, licensing & size:** forest outlines, density, and obstacle data stay unchanged; own ADR-0015 art or CC0/CC BY sources only; package growth `<= 40 MiB`; direction-card VRAM `<= 96 MiB`; C# files `<= 1,200` lines (`tools/check_file_sizes.py`).

## Design

- **Tier A — Shader-space 3D hedgerow relief & crop micro-detail (`terrain_fields.gdshaderinc` + `terrain_common.gdshaderinc`):**
  - Extend `field_at()` in `terrain_fields.gdshaderinc` (repeating cleanly every `10,240 m`) to return hedge ridge normal direction and lumpy bush/tree-crown height variation alongside `edge_m`, `hedge`, `tree`, and `shade`.
  - Perturb terrain `NORMAL` inside `~4 km` in `terrain_common.gdshaderinc` to form rounded, lumpy 3D hedgerow ridges (sunlit flank, shaded flank, and tree-crown dome relief for `fd.tree`), deepen directional cast shadows (`fd.shade` modulated by sun angle and ragged bush silhouettes), and sharpen matte foliage vs tilled-soil/crop-furrow micro-contrast so *bocage* reads in 3D from `300 m` to `4,000 m`.
  - Keep `terrain_common.gdshaderinc`'s final fog hook compatible with [Spec 0154](0154-photoreal-atmosphere-tonemap-bloom-and-optical-finish.md)'s shadow-aware `atmo_fog_lit(to_point, ALBEDO, sun_lit)` once integrated.
- **Tier B — Zero-alloc `MultiMesh` 3D *bocage* hedges & hedgerow trees (`FieldBocageModel.cs` + `ForestStreamer.Bocage.cs` + `ForestAssets.Bocage.cs`):**
  - Add an engine-free deterministic `FieldBocageModel` (`src/IronSkies.FlightModel/World/FieldBocageModel.cs`) mirroring `terrain_fields.gdshaderinc`'s `10,240 m` field-edge geometry on worker threads.
  - Populate continuous 3D hedge strips (with natural gaps, farm gates, and single emergent oak/elm hedgerow trees) along rural field borders within `~1.5–2.2 km`, excluding airfields/runways (`field_gap` / `AirfieldSpatialIndex`), roads, buildings, water, and woods, uploaded via pooled `RenderingServer.MultimeshSetBuffer` (`0 B/frame`).
  - Hand off seamlessly into Tier A shaded terrain hedges past `~1.8–2.2 km` with IGN distance fade and `<= 3%` luminance match.
- **Expanded species (11) & crown forms (`ForestAssets.cs`):**
  - Oak, beech, birch, ash, elm, lime, poplar, Scots pine, spruce, fir, and orchard apple, each with multiple distinct crown forms and regional species mix tables (England, Normandy, Rhineland/Central Europe, Alps) plus spring, summer, autumn, winter branch, and snow-load states. Elm is essential for 1940s England and Normandy.
- **Leaf-cluster lighting & depth-shaded impostors (`tree.gdshader`, `tree_impostor.gdshader`, `tree_trunk.gdshader`, `tree_shadow.gdshader`):**
  - Multi-cluster normal perturbation, crown-depth self-shadowing (dark interior core, sunlit outer boughs), view/sun backlit subsurface scattering (SSS), and multi-angle depth/normal card shading on mid-distance impostors so rotation and lighting match near meshes without sphere-like uniformity.
- **Continuous mid/far forest canopy surface (`ForestStreamer.Canopy.cs` + `terrain_common.gdshaderinc`):**
  - From `~1.5 km` outward, render a bumpy height/crown-dome canopy surface with matching species colour, dark inter-crown crevices/gaps, and edge-tree continuity, retiring sparse far cards inside woods.

## Plan

1. [x] Baseline IGN LOD transitions, initial leaf-cluster normal/crown-core AO, and tiered meadow/airfield 3D grass ([Spec 0135](0135-vegetation-foliage-and-ground-clutter.md)).
2. [ ] Tier A shader 3D hedgerow ridge normals, lumpy crown relief, ragged directional shadows, and crop-furrow contrast in `terrain_fields.gdshaderinc` & `terrain_common.gdshaderinc`.
3. [ ] Engine-free deterministic `FieldBocageModel.cs` (with unit tests matching `terrain_fields.gdshaderinc` `10,240 m` wrap math) + Tier B worker-threaded `MultiMesh` 3D *bocage* hedge strips & emergent trees in `ForestStreamer.Bocage.cs` / `ForestAssets.Bocage.cs` with IGN Tier B→A handover.
4. [ ] Expand `ForestAssets.cs` to 11 European species with multiple crown shapes, regional mix tables (England, Normandy, Central Europe, Alps), and seasonal/snow palettes.
5. [ ] Upgrade leaf-cluster normal/crown-depth AO/backlit SSS lighting and multi-angle depth/normal impostor shading in `tree.gdshader`, `tree_impostor.gdshader`, `tree_trunk.gdshader`, and `tree_shadow.gdshader`.
6. [ ] Upgrade the continuous mid/far forest canopy surface (`ForestStreamer.Canopy.cs` + `terrain_common.gdshaderinc`) with crown-dome normal relief, dark crevices, and edge-tree continuity.
7. [ ] Verify before/after Normandy *bocage*, Kent fields, and forested hill captures, LOD transitions, zero allocations, and `+0.5 ms` `High` GPU budget.

## Acceptance and verification

- Views "Kent fields", "Normandy bocage", and "Tyrol valley" win the `photoreal_review` blind vote ([Spec 0074](0074-photoreal-reference-review.md)).
- Tier B→A hedgerow and mesh→impostor luminance delta `<= 3%` at handover distances, with zero visible dither stipple or popping.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` (including `FieldBocageModelTests` wrap & airfield/road exclusion tests), `dotnet build --disable-build-servers game/IronSkies.Game.csproj`.
- `python3 tools/check_licenses.py`, `python3 tools/check_file_sizes.py`, `python3 tools/check_docs.py`.
- `tools/mapgen/review_lod_transitions.py`, `review_forests_from_altitude.py`, `tools/pacing_bench.sh` (zero new GC peaks, `<= +0.5 ms` `High` GPU), `./tools/run_gates.sh --only alloc`, and full `tools/run_gates.sh`.

## Risks and decisions

- **CPU/GPU field-edge drift:** any divergence between `FieldBocageModel.cs` and `terrain_fields.gdshaderinc` causes 3D hedges to float beside painted field borders; lock both to the exact same `10,240 m` periodic hash/warp equations and verify with unit tests.
- **Impostor memory & shimmer:** cap direction-card texture VRAM at `96 MiB` compressed and band-limit fine leaf gaps by pixel footprint to prevent horizon shimmer.
- **Wire-up with Spec 0154:** keep `terrain_common.gdshaderinc` calling `atmo_fog(...)` until Spec 0154 lands on `main`, then switch to `atmo_fog_lit(...)` cleanly during integration.

## Remaining work

- Steps 2–7 active on `feature/0079-bocage-hedges-and-vegetation-canopy`.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-26 — Baseline IGN transitions, crown-core AO, and 3D meadow/airfield grass shipped in [Spec 0135](0135-vegetation-foliage-and-ground-clutter.md).
- 2026-12-29 — Activated under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) with two-tier 3D *bocage* hedgerow relief (`terrain_fields`/`terrain_common` + `FieldBocageModel` `MultiMesh`), 11-species crown/impostor lighting, and continuous canopy relief.
