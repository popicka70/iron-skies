# 0078 — Aerial building detail and regional architectural kits

**Status:** done
**Updated:** 2026-12-27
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
- **Pass 2 before/after (2026-12-27):** [`building-realism-before-after-2026-12-27.jpg`](../media/structures/building-realism-before-after-2026-12-27.jpg)
- **Zero `.pck` rebuilds:** `StructureCell.FormatVersion = 2` unchanged; all 49 Europe/North Africa
  structure bundles benefit immediately via worker-thread enrichment (`BuildingRoofEnricher`,
  `ExtrudedRoofBuilder`, `BuildingPaletteResolver`).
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

## Pass 2 aerial realism & defect remediation (2026-12-27)

Post-ADR-0040 P1 visual audit across London City, London Suburb, Caen, Prague, Paris, Munich, and Rome
found and resolved five remaining causes of simplified/flat/same-colour buildings without `.pck` rebuilds
or GPU regression:

1. **Near-kit gable/shed apex collapse (`StructureKit.NearDetail.cs`):** `NearBuilder.Emit` / `Preview`
   preserved `v.Rise` only when `IsRoof == true`, leaving flush gable-end and shed walls collapsed at
   eave height and hiding gable attic windows; fixed so vertical gable/shed apex vertices lift cleanly
   with downward-facing bargeboard soffits.
2. **Excessive flat roofs across European cities (`BuildingRoofEnricher`, `ExtrudedRoofBuilder`, `kits/*.json`):**
   - `BuildingRoofEnricher.EnrichRecordRoofs` deterministically upgrades European residential `Roof.Flat`
     records (keyed by footprint `Id >> 3` so multi-part wings stay identical) according to regional
     `residentialFlatKeepRatio`, `defaultPitchedRoof`, and `defaultPitchDeg` while keeping industrial/fort/shed
     and North African (`0.90`) flat roofs intact.
   - `ExtrudedRoofBuilder` replaces the fragile edge-offset builder (32–40% `edge_flip` fallbacks on
     micro-edge historic polygons plus flat-tagged apartment courtyards) with a pooled, zero-alloc
     watertight **medial-subdivision pitched roof** over `mesh.Triangles` with eave-parallel horizontal
     tile UVs, covering apartment courtyards and historic multi-courtyard civic palaces (`RingSizes.Length >= 2`).
   - `BuildingRoofFurniturePlanner.PlanForExtrudedMesh` adds verified inside-footprint ridge chimneys on
     pitched extruded courtyard wings.
3. **Wall-vs-roof same-colour collisions & `FlatRoofColours` fix (`BuildingPaletteResolver`):**
   - Replaced Normandy-hardcoded `FlatRoofColours = {0, 1, 5}` (which painted orange clay tile onto flat
     roofs in 33/40 palettes) with per-palette `ResolveFlatRoofIndices` / `ResolvePitchedRoofIndices`
     so European flat roofs never inherit clay tile and pitched roofs never inherit black tarred felt.
   - Calibrated over-bright European grey/zinc roofs under physical zenith lighting (`CalibrateRoofSrgb`)
     and resolved colliding `(wall, roof)` pairs in `LoadPaletteSet` across all 40 palettes (keeping all
     `palettes/*.json` byte-identical).
4. **Aerial facade & window variety (`structure_common.gdshaderinc`, `StructureStreamer.MeshBuild.cs`):**
   - Added per-edge integer-bay UV snapping and narrow-jog blank masonry sentinels on extruded cell walls
     (eliminating corner-sliced windows on courtyard blocks).
   - Replaced identical punch-card dots and solid-green shutter stickers with four per-building urban
     facade variants (classic tall, paired double-bay, arched historic, wide Georgian/sash), *piano nobile*
     / attic storey hierarchy, taller industrial 3×2 steel-sash bays, flanking muted shutters, narrow
     gable-end restraint, crisp `fwidth`-anti-aliased light painted/stone surrounds & sills, grazing Fresnel
     glass reflection, glazed dormers & roof monitors, and building-aligned flat-roof seams (removing
     world-rotated diagonal skylights on residential roofs).
5. **Lazy L0a furniture streaming & zero-alloc hygiene (`StructureStreamer.{NearDetail,Worker,CommitAndPools,Catalog}.cs`, `StructureKit.NearDetail.cs`):**
   - Materialize `NearChimneys`/`NearDormers`/`NearPartyWalls`/`NearRoofMonitors` `MultiMeshInstance3D`
     layers strictly inside `<= 1.6 km` (releasing past `1.8 km` hysteresis) while keeping destruction
     buffer parity when outside near range; pooled worker `RoofFurniturePlacement` lists; slimmed chimney
     mesh from 40 to 20 tris; pre-warmed main-thread `ExtrudedRoofWorkspace` in `WarmUp()` and exact `6x`
     pitched-roof vertex pre-sizing.

### Pass 2 verification results (2026-12-27)

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --filter BuildingDetailTests`: **7 / 7 passed**.
- `dotnet build game/IronSkies.Game.csproj`: **0 warnings, 0 errors**.
- `./tools/run_gates.sh --only alloc`: **PASS** (`avg_b_per_frame = 85.4 B/f`, `living = 85.4 B/f`, `0` GCs vs `300 B/f` cap).
- `./tools/net_destruction_test.sh 7805`: **PASS** (hash `C54A3DB3487204F4`, 64-client stress `destructTick = 0.224 ms`).
- Normandy `--structures-test` (4 paths, `150 m` AGL, `DOTNET_GCgen0size=0x400000`): lazy L0a furniture cut peak `structTris` `7.04M -> 4.36M` (`<= 6.0M` PASS), `structGeoms` `1,141 -> 992` (`-149` vs `v1.4.1`), `structCommitWorstMs = 2.7 ms` (`<= 4.0 ms` PASS), `structCommitAvgMs = 1.5 ms` (`<= 1.8 ms` PASS), `0` hitches.
- 7-city `1280×720 High` GPU p50 (90 frames, baseline `v1.4.1` -> Pass 2): London City `6.95 -> 6.84 ms`, London Suburb `7.47 -> 7.50 ms`, Caen `5.41 -> 5.33 ms`, Prague `5.72 -> 5.65 ms`, Paris `9.35 -> 8.97 ms`, Munich `5.86 -> 5.84 ms`, Rome `5.45 -> 5.40 ms` (faster on 6/7 cities).

## Remaining work

None.

## Changelog

- 2026-12-23 — Proposed as ADR-0040 P3 sketch.
- 2026-12-23 — Activated under accepted ADR-0043 (`7ac98225`).
- 2026-12-23 — Completed steps 2–8 (`5e8ccc3b`, `8e687d5d`, `37dcda5f`, `2fcacbd1`, `45dfe349`) with 4-city visual proof, alloc/destruction/perf verification, and docs/wiki sync.
- 2026-12-27 — Pass 2 aerial realism upgrade (lifted near-kit gables/sheds, `BuildingRoofEnricher`, watertight medial-subdivision extruded courtyard roofs, `BuildingPaletteResolver` flat/pitched roof contrast across 40 palettes, and `fwidth`-AA varied aerial facade windows).
