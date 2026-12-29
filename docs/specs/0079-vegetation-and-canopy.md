# 0079 — Trees, 3D bocage hedges and continuous forest canopy

**Status:** implemented, owner blind vote open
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
2. [x] Tier A shader 3D hedgerow ridge normals, lumpy crown relief (`< 3.6 km`, pixel `< 5.5 m`), ragged directional `direct_sun.x` shadows, farm gates, crop-furrow contrast, `--globe` `gd_lat`/`field_photo` sign fix, and Spec 0154 `atmo_fog_lit` wire-up in `terrain_fields.gdshaderinc` & `terrain_common.gdshaderinc`.
3. [x] Engine-free deterministic `FieldBocageModel.cs` (exact `10,240 m` wrap + analytic Newton preimage + farm gates + emergent trees; `FieldBocageModelTests.cs` using `AllocationProbe.MinAllocatedBytes`) + Tier B worker-threaded `MultiMesh` 3D *bocage* hedge strips, Split-0 shadow proxies & emergent Oak/Elm/Ash/Apple/Lime trees in `ForestStreamer.FieldBocage.cs` / `ForestStreamer.Bocage.cs` / `ForestAssets.Bocage.cs` with IGN Tier B→A handover (`1.55–1.95 km`) and cached-RID `RenderingServer.MultimeshSetBuffer` uploads.
4. [x] Expand `ForestSpeciesCatalog.cs` / `ForestAssets.Species.cs` / `ForestStreamer.Species.cs` to 11 European species × 3 crown shapes, regional mix tables (England, Normandy, Central Europe, Alps), and seasonal/snow palettes (`ForestSpeciesCatalogTests.cs`).
5. [x] Upgrade leaf-cluster normal/crown-depth AO/`direct_sun.x` self-occlusion/backlit SSS lighting, unscaled `INSTANCE_CUSTOM.w` height normalization, `atmo_fog_lit`, and IGN trunk fade in `tree.gdshader`, `tree_impostor.gdshader`, `tree_trunk.gdshader`, `tree_shadow.gdshader`, and `ground_clutter.gdshader`.
6. [x] Upgrade the continuous mid/far forest canopy surface (`terrain_common.gdshaderinc` + deep-interior mid-billboard thinning `> 3.2 km`) with 2-octave crown-dome normal relief, dark crevices, and edge-tree continuity.
7. [x] Verify before/after Normandy *bocage*, Kent fields, Tyrol valley, and `stratocumulus-broken` captures, zero allocations, and GPU budget (PR #209 `23c1eeacf`; integrated verification on `c388a635d`).

## Results (2026-12-29, PR #209 & integrated `c388a635d`)

- **Tests, size & alloc gates:** `dotnet test` `5,055 / 5,055` passed (`FieldBocageModelTests` 6/6 `0 B` steady-state, `ForestSpeciesCatalogTests`), `dotnet build` 0 warnings/0 errors, `check_licenses.py` / `check_file_sizes.py` (`ForestStreamer.cs` shrank `2,381 -> 2,203`, `ForestAssets.cs` `1,171 -> 1,144`) / `check_docs.py` 0 issues; `./tools/run_gates.sh --only alloc` PASS (`avg_b_per_frame = 57.4`, `living = 57.4`, `0` GCs).
- **Standalone & integrated verification (Ultra `1920×1080` vs baseline `1cb65c526`):**
  - `normandy-bocage-200`: full `p1 0.084 -> 0.070` (`0.069` integrated), `std 0.143 -> 0.163` (`0.164` integrated), `gfg_grad +17.5%` (`+18%` integrated), GPU **`4.66 -> 4.01 ms`** (`4.12 ms` integrated, **`-0.54 ms`** faster than baseline!), `0%` crush/clip.
  - `kent-fields-300` (`std 0.168`, `gfg_grad 0.03489`, GPU `4.22 ms`) and `tyrol-valley` (`std 0.162`, `gfg_grad 0.02853`, GPU `4.23 ms`): 11-species crowns, 3D field hedges, and continuous alpine/lowland canopy verified with `0%` crush/clip.
  - `stratocumulus-broken` (with `atmo_fog_lit` wired across terrain & foliage): foreground shadowed ground blue veil `B-R` dropped `-87%` standalone and `-> -0.0392` (`gfg grad +61%`) integrated, `p1 0.184 -> 0.122`.
- **Integrated 4K GPU check (`c388a635d`, `3616×2034` London sideways):** clear `High` `gpu50 = 4.90 ms` (`180.7 fps`), `Ultra` `8.88 ms` (`105.6 fps`), `gc0/1/2 = 1/0/0`.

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

- Owner blind vote across the integrated captures (if desired under ADR-0040 §1):
  `python3 tools/photoreal_review.py vote --set L --old ~/.cache/iron-skies/photoreal-leap/baseline --new ~/.cache/iron-skies/photoreal-leap/integrated --out build/review/vote079-L`.

## Changelog

- 2026-12-23 — Proposed.
- 2026-12-26 — Baseline IGN transitions, crown-core AO, and 3D meadow/airfield grass shipped in [Spec 0135](0135-vegetation-foliage-and-ground-clutter.md).
- 2026-12-29 — Activated under [ADR-0067](../adr/0067-photoreal-finish-atmosphere-clouds-bocage-and-materials.md) (PR #206).
- 2026-12-29 — Implemented and merged in PR #209 (`23c1eeacf`, including Spec 0154 `atmo_fog_lit` terrain/foliage wire-up) and verified integrated on `c388a635d`.
