# 0050 — Southern England Pilot: World-Baked Distant-LOD Imagery & Evaluation Gate

**Status:** proposed
**Updated:** 2026-12-15
**Area:** terrain, rendering, structures, tools, docs

> **Related ADRs & docs:** [ADR-0006](../adr/0006-floating-origin.md), [ADR-0008](../adr/0008-ortho-imagery-source.md),
> [ADR-0011](../adr/0011-world-structures.md), [ADR-0015](../adr/0015-open-code-protected-assets.md),
> [ADR-0025](../adr/0025-ground-photorealism-pipeline.md), [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [Spec 0045](0045-ground-photorealism-milestone-b2.md), [Spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md),
> [Spec 0049](0049-southern-england-satellite-fused-forests.md).

## Goal

Eliminate the abrupt London high-altitude building LOD circle (and blurred `119.8 m/px` countryside ortho) across Southern England using the two-tier sun-neutral world-baked distant-LOD pipeline ([ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md)), then execute a **mandatory owner evaluation gate** comparing all six Southern England reference viewpoints before authorizing Europe-wide rollout Specs `0051`–`0053`.

## Current State

- `game/assets/terrain/europe-30m-tiles-1944/ortho/tile_31_35.jpg.bin` (London) and surrounding SE England tiles (`tile_30_35`, `tile_31_34`, `tile_32_35`) are `535×535` (`119.8 m/px`, `~96 KiB`).
- `StructureStreamer` fades L0/L1 3D buildings at `4–6 km`, L2 blocks at `14–21 km` (`StructureDetailScale`), and `TerrainGroundMaskCache` fades at `4.2–7.2 km`. Beyond that radius, high-altitude flights over London show a sharp circular boundary between crisp 3D blocks and murky `120 m/px` Sentinel-2 ground.

## Requirements and Constraints

- **No extra 3D buildings:** Distant city continuity must come from baked terrain textures (`<= +0.15 ms` GPU), not raising `StructureStreamer` draw distances.
- **Sun-neutral albedo + sky-hemisphere AO only:** Never bake directional sun shadows so dawn, dusk, midday, night, and `VolumetricCloudsCompositorEffect` shadows remain physically accurate.
- **Zero-alloc steady state:** `BakedUrbanLodCache` must follow `TerrainGroundMaskCache`'s pattern (`5×5` pre-allocated `Texture2DArray` of `1024×1024` mipmapped `RGBA8` / `DXT1`, `~33 MiB` VRAM, worker decoding, `0 B/frame` steady state).
- **Flat & `--globe` parity:** Both `europe-1944` `64 km` tiles and `europe-geodetic-detail-1944/rgb3600` (`0.5°`) consume Tier 1; `BakedUrbanLodCache` maps identically in both coordinate spaces.
- **Mandatory Owner Evaluation Gate:** Do **not** begin Specs `0051`–`0053` until the owner signs off on the Southern England pilot captures and frame pacing.

## Plan

1. [ ] **Step 1 — In-engine `--ortho-capture` mode (`Main.cs`, `TerrainLodCapture.cs`):** Add a headless/windowed top-down orthographic sun-neutral capture utility rendering `2–8 km` world cells at `4–8 m/px` (buildings, landmarks, roads, forests, ground masks, with directional sun shadows off and sky-hemisphere fill on) for London hero super-tiles and baker colour calibration.
2. [ ] **Step 2 — Deterministic offline world baker (`tools/build_baked_lod_ortho.py` + `tests/python/test_build_baked_lod_ortho.py`):** Composite Sentinel-2 `10 m` S2GM base with 1944 `StructureCell` building footprints (using `game/assets/structures/palettes/england.json` roof/wall tones + street-canyon AO), road/rail networks, Spec 0049 fused forests, Spec 0048 smooth coastlines/chalk cliffs, and airfield aprons; calibrate against `--ortho-capture` (`ΔE <= 3`); emit Southern England **Tier 1** (`30 m/px` `2136²`, `~14–16` tiles, `~18 MiB`) and **Tier 2** (`8–10 m/px` for tiles with `>= 2%` built footprint, `~40–60 MiB`), plus `--self-test`.
3. [ ] **Step 3 — Runtime `BakedUrbanLodCache` & shader blend (`BakedUrbanLodCache.cs`, `TerrainWorld*.cs`, `terrain_common.gdshaderinc`):** Stream Tier 2 urban baked tiles in a zero-alloc `5×5` sliding `Texture2DArray` (`16 km` @ `10 m/px` or `8 km` @ `8 m/px`), blending smoothly from `3.8 km` across the `StructureStreamer` fade band out to `40–64 km` (skipping completely in rural/sea tiles where lookup is `0`).
4. [ ] **Step 4 — Southern England Integrated Evaluation Gate:** Run the full pilot stack (Specs `0048` + `0049` + `0050`), capture matched high-res screenshots (`<= 1200 px`) of all 6 owner viewpoints (London high-alt `289°`, Portsmouth/Solent `267°`, sea views `293°`/`268°`, Dover Cliffs `045°`/`061°`), plus low-sun dawn/dusk and thunderstorm cloud-shadow checks, run near-4K London `High` & `Ultra` `pacing_bench.sh`, and submit to the owner for go/no-go approval before Europe rollout.

## Acceptance and Verification

- `python3 tools/build_baked_lod_ortho.py --self-test && python3 -m unittest tests/python/test_build_baked_lod_ortho.py` -> PASS.
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` and `./tools/run_gates.sh --only alloc` -> PASS (`0 B/frame` steady-state world allocations, `0` GCs).
- Colour calibration check (`--ortho-capture` vs CPU baker at `4–14 km` London fade ring): mean `ΔE <= 3.0` (no visible LOD circle or brightness step).
- Near-4K London `High` sideways `tools/pacing_bench.sh` -> `gpu50 <= 8.0 ms` (`<= +0.15 ms` delta), `p99 <= 9.5 ms`, `0` Gen1/Gen2 GCs.
- **Owner Sign-Off Gate:** Owner reviews Southern England pilot captures (`build/se-pilot-eval/`) and explicitly approves proceeding to Spec `0051`.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §5.
- **London `rgb3600` + flat tile parity:** Both `europe-30m-tiles-1944/ortho` and `europe-geodetic-detail-1944/rgb3600` must receive Tier 1 `30 m/px` baked outputs over Southern England so flat and `--globe` flights match identically.

## Remaining Work

- Steps 1–4 + mandatory owner evaluation gate before opening Spec `0051`.

## Changelog

- 2026-12-15 — init — Created Spec 0050 defining the Southern England world-baked distant-LOD pilot and owner evaluation gate.
