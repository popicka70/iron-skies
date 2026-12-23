# 0078 — Aerial building detail and regional architectural kits

**Status:** done
**Updated:** 2026-12-23
**Area:** structures, art, rendering, tools

> **Related:** [ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md),
> [ADR-0040](../adr/0040-photoreal-rendering-architecture.md) step P3,
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [ADR-0042](../adr/0042-photoreal-explosions-shockwaves-and-animated-destruction.md),
> [structures playbook](../structures-playbook.md),
> [spec 0009](0009-world-structures-normandy.md), [spec 0010](0010-europe-structures.md),
> [spec 0022](0022-destructible-buildings.md).

## Goal

Ordinary buildings across all 49 Europe and North Africa regions read cleanly and authentically
from flight-sim altitudes (`100–4,000 m` AGL) without rebuilding continental `.pck` packs or
over-engineering street-level micro-geometry: metric roof overhangs/parapets, rooftop chimneys,
dormers, party walls, and industrial monitors inside `1.6 km`, true pitched/parapeted extruded
courtyard roofs, coherent terraces and multi-part buildings, calibrated regional PBR materials,
and depth-cued reflective aerial facades.

## Implemented state & visual proof

- **Baseline:** [`building-detail-baseline-2026-12-23.jpg`](../media/structures/building-detail-baseline-2026-12-23.jpg)
- **After:** [`building-detail-after-2026-12-23.jpg`](../media/structures/building-detail-after-2026-12-23.jpg)
- **Zero `.pck` rebuilds:** `StructureCell.FormatVersion = 2` unchanged; all 49 Europe/North Africa
  structure bundles benefit immediately via worker-thread enrichment.
- **Regional kits & PBR atlases:** 8 regional architectural kit JSONs (`game/assets/structures/kits/*.json`)
  mapped across all 40 regional palettes (`"kit"`, `"wallMaterials"`, `"roofMaterials"`); 12 metric-calibrated
  seamless `512²` ADR-0015 PBR slices (`struct_0..11`, total texture folder `11 MiB`, `+2.4 MiB` growth vs `25 MiB` cap).
- **Engine-free worker geometry:** `BuildingDetailModel.cs`, `TerraceClusterer.cs` (multi-part `id >> 3`
  unification + `O(N)` terrace union-find), and `ExtrudedRoofBuilder.cs` (bounded mitered inset-ridge
  pitched courtyard roofs + `0.65 m` parapeted flat decks with OBB-aligned skylight monitors).
- **Two-tier L0a near kit & rooftop furniture:** `StructureKit.NearDetail.cs` (`TexUV` metric-offset
  overhanging eaves/soffits, gable verges, and flat parapets) + 4 cell-local `MultiMesh` furniture layers
  (`NearChimneys`, `NearDormers`, `NearPartyWalls`, `NearRoofMonitors`, `CastShadow = Off`) active strictly
  within `<= 1.6 km` (`<= 1.0 km` `Medium`, off `Low`) with destruction parity (`HideFurnitureForDestroyedRecord`).
- **Aerial facade & roof shader:** `structure_common.gdshaderinc` adds metric-offset `vertex()` displacement,
  explicit 12-slice PBR lookup, integer corner-safe window bay snapping + quoins, ground-floor plinths &
  shopfronts, storey string-courses, single-storey gable attic windows, 1-step interior-parallax recessed
  windows with Fresnel sky reflection, and ridge-cap/eave/soot roof weathering (`0 discard` on opaque).

## Plan

1. [x] Commit [ADR-0043](../adr/0043-aerial-building-detail-and-regional-architecture.md) and update this spec.
2. [x] Author 8 regional kit profiles, annotate all 40 palette JSONs, and expand `gen_structure_and_network_textures.py` to 12 metric-calibrated PBR slices (`--self-test` pass).
3. [x] Implement engine-free `BuildingDetailModel`, `TerraceClusterer`, and `ExtrudedRoofBuilder` + `BuildingDetailTests`.
4. [x] Build metric-offset L0a near kit and rooftop furniture meshes (`StructureKit.NearDetail.cs`).
5. [x] Wire two-tier L0a streaming, furniture pools, extruded pitched roofs, and destruction parity (`StructureStreamer.NearDetail.cs`).
6. [x] Upgrade `structure_common.gdshaderinc` with aerial facade grammar, reflective parallax windows, and explicit 12-slice PBR lookup.
7. [x] Verify visuals across London City, London Suburb, Caen, and Prague (`building-detail-after-2026-12-23.jpg`), allocation gate, destruction sync, and London sideways perf.
8. [x] Update wiki/playbook, run merge gates, and merge to `main`.

## Verification results (2026-12-23)

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release`: **3,746 / 3,746 passed** (incl. `BuildingDetailTests` 4/4).
- `dotnet build game/IronSkies.Game.csproj`: **0 warnings, 0 errors**.
- `python3 tools/textures/gen_structure_and_network_textures.py --self-test`: **16/16 slices OK**, deterministic.
- `python3 -m unittest discover -s tests/python -p "test_structures.py"`: **298 / 298 passed**.
- `./tools/run_gates.sh --only alloc`: **PASS** (`avg_b_per_frame = 863.0`, `<= 900 B/f`).
- `./tools/net_destruction_test.sh 7805`: **PASS** (incl. 64-client stress `destructTick = 0.115 ms`).
- London sideways `1920×1080` `High` (`--benchmark --perf-trace`): steady `main = 0.19–1.43 ms`, `draws = 1,167`, `struct = 1.46–1.78 ms` during streaming, zero hitches.
- `check_docs.py`: `0 issues`; `check_licenses.py`: `All assets are registered`; `check_file_sizes.py`: `1,198 files checked, 0 violations`.

## Remaining work

None for ADR-0043 rollout. Final albedo/glint tuning will be re-checked naturally once ADR-0040 P1 physical atmosphere lands.

## Changelog

- 2026-12-23 — Proposed as ADR-0040 P3 sketch.
- 2026-12-23 — Activated under accepted ADR-0043 (`7ac98225`).
- 2026-12-23 — Completed steps 2–8 (`5e8ccc3b`, `8e687d5d`, `37dcda5f`, `2fcacbd1`, `45dfe349`) with 4-city visual proof, alloc/destruction/perf verification, and docs/wiki sync.
