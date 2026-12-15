# 0050 — Southern England Pilot: World-Baked Distant-LOD Imagery & Evaluation Gate

**Status:** done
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

1. [x] **Step 1 — In-engine `--ortho-capture` mode (`OrthoCapture.cs`, `Main.Bootstrap.cs`, `Main.KneeboardAndDebrief.cs`):** Top-down sun-neutral orthographic capture utility rendering `2–16 km` world cells with directional sun shadows off and sky-hemisphere fill on for London colour calibration.
2. [x] **Step 2 — Deterministic offline world baker (`tools/build_baked_lod_ortho.py` + `tests/python/test_build_baked_lod_ortho.py`):** Composites Sentinel-2 `10 m` S2GM base with 1944 `StructureCell` building footprints (using `game/assets/structures/palettes/england.json` roof/wall tones + symmetric street-canyon AO), road/rail networks, Spec 0049 fused forests, Spec 0048 water/harbour polygons, and `linear(1.14, 1.13, 1.04)` shader tonal calibration; emitted Southern England **Tier 1** (`20` `2137²` flat tiles + `29` `1800²` `rgb3600` geodetic tiles) and **Tier 2** (`265` `8 km` `1024²` urban blocks = `37.0 MiB` on disk in `game/assets/terrain/baked-lod-1944/`).
3. [x] **Step 3 — Runtime `BakedUrbanLodCache` & shader blend (`BakedUrbanLodCache.cs`, `TerrainWorld*.cs`, `terrain_common.gdshaderinc`):** Zero-alloc sliding `5×5` `DXT1` `Texture2DArray` (`8 km` @ `7.8 m/px`, `~17 MiB` VRAM, worker JPEG decode + `S3Tc` compression + `1/frame` upload + `Prewarm()` worker sync), blending across `3.8–9.5 km` out to `32–50 km` with north-south UV orientation verified and zero runtime allocation impact.
4. [x] **Step 4 — Southern England Integrated Evaluation Gate:** Captured `london_16km_ortho.png` + `01..09` evaluation views (`build/se-pilot-eval/`): London high-alt `289°`, Portsmouth/Solent `267°`, Channel sea `293°`/`268°`, Dover Cliffs far/close `045°`/`061°`, Kent Weald forests, London dawn (`10°` sun), and November storm clouds; ran near-4K `High` & `Ultra` London `pacing_bench.sh` and `--only alloc`. Now **awaiting owner review/go-no-go** before opening Specs `0051`–`0053`.

## Acceptance and Verification

- `python3 tools/build_baked_lod_ortho.py --self-test && python3 -m unittest tests/python/test_build_baked_lod_ortho.py` -> PASS (`3` tests `OK`).
- `dotnet test tests/IronSkies.FlightModel.Tests -c Release --disable-build-servers` (`2952/2952` passed) and `./tools/run_gates.sh --only alloc` -> PASS (`avg_b_per_frame=745.1`).
- In-engine `--ortho-capture` colour calibration on `london_16km_ortho.png` (`r <= 2.5 km` vs `4.5 <= r <= 7.5 km`): **all pixels CIE76 `ΔE = 1.65`**, **urban-filtered CIE76 `ΔE = 2.78`** (both `<= 3.0`, seamless 3D-to-baked boundary in `01_london_high_289.png` and `08_london_dawn_lowsun.png`).
- Near-4K (`3608×2030`) `tools/pacing_bench.sh --scenario spit-side-london-clear --vsync off --no-repeat`:
  - **`High`**: `frames=3568 p50=7.00 ms gpu50=6.68 ms (+0.02 ms) p95=7.37 ms p99=7.88 ms fps=142.7 gc0/1/2=1/1/0`.
  - **`Ultra`**: `frames=1572 p50=15.92 ms gpu50=15.59 ms p95=16.42 ms p99=17.09 ms fps=62.9 gc0/1/2=1/0/0`.
- **Owner Sign-Off Gate:** Pending owner review of `build/se-pilot-eval/` (`london_16km_ortho.png` + `01..09`) before opening Specs `0051`–`0053`.

## Risks and Decisions

- **Link to ADR:** [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md) §5.
- **London `rgb3600` + flat tile parity:** Both `europe-30m-tiles-1944/ortho` and `europe-geodetic-detail-1944/rgb3600` must receive Tier 1 `30 m/px` baked outputs over Southern England so flat and `--globe` flights match identically.

## Remaining Work

- Owner evaluation & sign-off on Southern England pilot (`build/se-pilot-eval/`) prior to starting Specs `0051`–`0053`.

## Changelog

- 2026-12-15 — done — Implemented `--ortho-capture`, `build_baked_lod_ortho.py`, SE Tier 1 (`20` flat + `29` geodetic tiles) & Tier 2 (`265` `8 km` blocks = `37.0 MiB`), and zero-alloc `BakedUrbanLodCache` (`DXT1` `5×5`); calibrated `ΔE76 = 1.65` (all) / `2.78` (urban), verified London `High gpu50 = 6.68 ms` / `Ultra gpu50 = 15.59 ms` and `alloc = 745.1 B/f`, and captured `build/se-pilot-eval/` for owner gate.
- 2026-12-15 — init — Created Spec 0050 defining the Southern England world-baked distant-LOD pilot and owner evaluation gate.
