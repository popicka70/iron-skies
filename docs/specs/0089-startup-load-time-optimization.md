# 0089 — Startup load-time optimization

**Status:** done
**Updated:** 2026-12-23
**Area:** world, terrain, structures, rendering, streaming, traffic, performance

> **Related:** [ADR-0044](../adr/0044-startup-load-time-architecture.md) (decision record),
> [ADR-0007](../adr/0007-csharp-runtime.md),
> [ADR-0011](../adr/0011-world-structures.md),
> [ADR-0014](../adr/0014-round-earth-world.md),
> [ADR-0026](../adr/0026-europe-coastal-canopy-and-baked-lod-imagery.md),
> [ADR-0028](../adr/0028-modular-pck-world-distribution.md),
> [spec 0042](0042-turn-fight-stutter-and-runtime-verdict.md),
> [spec 0048](0048-southern-england-coastlines-sea-and-cliffs.md),
> [spec 0072](0072-singleplayer-300km-ambient-traffic.md),
> [spec 0078](0078-regional-building-kits.md).

## Goal

Cut world startup time from Launcher/CLI to interactive flight on `europe-1944` from **37–41 s**
(flat) and **50–66 s** (`--globe`) down to **`<= 12 s` flat / `<= 14 s` `--globe`** (stretch
`<= 9–10 s`) with zero `.pck` rebuilds, zero visual regressions, zero flight-model determinism
drift, and zero mid-flight frame-pacing regressions.

## Current state

Measured on RX 9070 XT, 16 CPU threads, windowed via Launcher → `Main.tscn`, isolated
`XDG_DATA_HOME`, `DOTNET_GCgen0size=0x400000` (baseline `main` `0c9e773a` vs optimized
`feature/0089-startup-optimization` `28345784` / `575d9043`):

| Scenario | Baseline (`0c9e773a`) | Optimized (`28345784`) | Budget | Speedup | Base build | `streamers` imm. | `living-world-air` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `europe-1944 --globe` (`capital-london`) | **65.5 s** | **12.32 s** | `<= 14.0 s` | **5.3×** (`−53.2 s`) | `3.69 s` (was `33.4 s`) | `2,355 ms` (was `20,313 ms`) | `1,155 ms` (was `5,301 ms`) |
| `europe-1944` flat (`capital-london`) | **41.3 s** | **11.62 s** | `<= 12.0 s` | **3.6×** (`−29.7 s`) | `3.99 s` (was `26.2 s`) | `1,653 ms` (was `9,158 ms`) | `1,227 ms` (was `3,032 ms`) |
| `europe-1944 --globe` (Normandy airfield) | **50.0 s** | **11.28 s** | `<= 14.0 s` | **4.4×** (`−38.7 s`) | `3.71 s` | `1,080 ms` | `1,138 ms` |
| `europe-1944` flat (Normandy airfield) | **37.0 s** | **11.04 s** | `<= 12.0 s` | **3.4×** (`−26.0 s`) | `4.15 s` | `1,050 ms` | `1,151 ms` |
| `normandy-1944` (airfield) | **8.8 s** | **6.33 s** | `<= 8.0 s` | **1.4×** (`−2.5 s`) | `1.39 s` | `998 ms` | `589 ms` |

Key subsystem deltas on `europe-1944 --globe` (`capital-london`):
- `WaterMaskLoader.CreateSeaDiscardTexture` + `TerrainWorld`: `26.55 s → 1.58 s` (`16.8×`)
- `StructureStreamer` immediate prewarm (`42 cells + 13 inner blocks`): `20.31 s → 2.16 s` (`9.4×`, main-thread commit `252 ms`)
- `StructureObstacleBootstrap` (lazy `440` landmarks + shared `CompactStructureCatalog`): `2.53 s → 47 ms` (`54×`)
- `RiverNetwork.Build` (uncarved coarse DEM): `2.18 s → 45 ms` (`48×`)
- `WaterwayData.Discover` (single shared instance + parallel pack enum): `780 ms → 91 ms` (`8.6×`)
- `DamHydrologyRenderer` (lazy per-dam init): `415 ms → 24 ms` (`17×`)
- `AirfieldStreamer` (10 km sync + async distant airfields): `685 ms → 21 ms` (`33×`)

All 5 startup scenarios beat every budget; London (`--globe` & flat) and Amsterdam polder/sea-mask
visual captures confirmed zero regressions; `./tools/run_gates.sh --only alloc` passed at
`850.4 B/f` (`physics=0.0`, `combat=0.0`, `hud=0.0`, `gc0/1/2=0/0/0`); `3,748/3,748` unit tests,
`takeoffs`, `mission`, `formation`, `strike`, `gunner`, `destruction`, `net`, `licenses`, `docs`,
and `sizes` passed.

## Requirements and constraints

- **Startup time budgets (`capital-london`, windowed via Launcher → `Main.tscn`):**
  - `europe-1944` flat: **`<= 12.0 s`** (target `<= 9.5 s`; `seaDiscardTex <= 100 ms`, `structures <= 2,500 ms`).
  - `europe-1944 --globe`: **`<= 14.0 s`** (target `<= 10.5 s`; `seaDiscardTex <= 100 ms`, `structures <= 3,500 ms`, `Obstacles <= 150 ms`, `Rivers <= 150 ms`).
  - `normandy-1944`: **`<= 8.0 s`**.
- **Zero-regression invariants:**
  - Exact flight-model determinism (`dotnet test tests/IronSkies.FlightModel.Tests -c Release`,
    `check_takeoffs.py`, globe replay/combat checks, `SourcePinFingerprint`).
  - Zero-allocation steady-state hot path (`./tools/run_gates.sh --only alloc`: `0 B/f`
    sim/combat/HUD, `<= 900 B/f` total, `0` GCs).
  - Visual parity: Portsmouth/Solent/IJsselmeer polder sea mask (Spec 0048), London skyline &
    baked urban LOD continuity (Spec 0050 / Spec 0078), `--globe` rivers & landmarks.
  - File-size ratchet (`tools/check_file_sizes.py`): zero growth in ratcheted files (notably
    `StructureObstacleField.cs` at `1,417` lines — extract new lazy-landmark logic into a new
    `partial` file `StructureObstacleField.Landmarks.cs`).
  - Exported `.pck` compatibility (ADR-0028): all loaders preserve `Godot.FileAccess` fallback.

## Plan

1. [x] **P0-1 — `WaterMaskLoader.CreateSeaDiscardTexture` uncarved coarse DEM & parallel scan** (`01f1b7af`)
   (`WaterMaskLoader.cs`, `WaterMask.cs`, `CarvedTerrain.cs`, `MountainPatchManager.cs`):
   - Unwrap `CarvedTerrain` and `MountainPatchManager` to sample uncarved `GeodeticTerrain.Mid`
     (`includeInset30: false`) and parallelize `CreateTexture` + `CreateSeaDiscardTexture` row scans.
2. [x] **P0-2 — `StructureStreamer` parallel immediate prewarm, uncarved L2 block heights, parallel globe projection/surface encoding, and interactive async outer blocks** (`798698dc`, `28345784`, `575d9043`)
   (`StructureStreamer.cs`, `StructureStreamer.ImmediatePrewarm.cs`, `StructureStreamer.Types.cs`,
   `StructureStreamer.CommitAndPools.cs`, `StructureStreamer.MeshBuild.cs`,
   `StructureStreamer.NearDetail.cs`, `StructureStreamer.Worker.cs`, `Main.ResetFlight.cs`):
   - Parallelize CPU-side `Decode`, instance/mesh/network/quadrant assembly, chunked `Globe.ProjectMesh`,
     `SurfaceBounds`, and vertex/attribute byte encoding (`ImmediateSurfaceData`) across worker threads,
     committing on the main thread in deterministic sorted key order via single `MeshAddSurface` calls
     while pre-allocating `_zeroBytes`/`_zeroVertexBytes`/`_zeroAttributeBytes` + slice pool buffers
     in `InitSurfaceLayout()` for zero-alloc streaming.
   - Sample uncarved `GeodeticTerrain.Mid` (`includeInset30: false`) for `Kind.Block` heights.
   - On interactive launches, build cells (`<= 6.2 km`) and inner blocks (`<= 10.5 km`) synchronously
     and stream outer blocks (`10.5–22.5 km`) asynchronously (covered seamlessly by `BakedUrbanLodCache`).
3. [x] **P1-1 — Locality-scoped `WarmLivingWorldAirTrafficVisuals` + async approach prewarm & lazy airfield ground sampling** (`1d40a867`, `28345784`)
   (`Main.LivingWorld.Air.cs`, `Main.LivingWorld.cs`, `AircraftVisual.LoadingAndLods.cs`,
   `src/IronSkies.FlightModel/Traffic/AirTrafficPlan.cs`):
   - Warm only the up-to-4 initial Tier-0 plans within `AirBubblePromoteRadiusM` (`25 km`) synchronously,
     launch non-blocking `ResourceLoader.LoadThreadedRequest` preloads for other plans within `65 km`,
     use lazy `SampleGroundZ` in `AirTrafficPlan.SeedAroundSpawn`, and unwrap `CarvedTerrain` +
     `MountainPatchManager` to coarse `GeodeticTerrain.Mid` for `--globe` macro air seeding.
4. [x] **P1-2 — Lazy continental landmark obstacle hulls, coarse `RiverNetwork`, and single `WaterwayData.Discover`** (`ce93f152`, `28345784`)
   (`StructureObstacleField.Landmarks.cs`, `StructureObstacleField.cs`,
   `StructureObstacleReaderTests.cs`, `StructureStreamer.Catalog.cs`, `RiverNetwork.cs`,
   `WaterwayData.cs`, `Main.WorldBuild.cs`, `MultiplayerMain.cs`):
   - Build landmark `ObstacleBox`es lazily via a `4 km` spatial grid using absolute `Ring` bounds
     with zero-alloc hot-path queries and background prewarm; keep `LandmarkCount`, `LandmarkPositions`,
     and `SourcePinFingerprint` bit-identical (`FarFromOriginLandmark` unit test added).
   - Sample uncarved `GeodeticTerrain.Coarse` (`includeInset30: false`) in `RiverNetwork.Build` on `--globe`.
   - Reuse one `RiverData` / `WaterwayData` across render & collision terrains on `--globe` and
     parallelize pack parsing + `Directory.EnumerateFiles` instead of `87,401` `FileAccess.FileExists` calls.
5. [x] **P2 — Single cell `CompactStructureCatalog`, parallel `.pck` manifest parsing, async distant airfields, and lazy distant dam hydrology** (`49e6a1f7`)
   (`StructureStreamer.cs`, `StructureStreamer.Catalog.cs`, `StructureStreamer.RailBedCheck.cs`,
   `StructureStreamer.RoadRoute.cs`, `AirfieldStreamer.cs`, `DamReservoirAndFloodRenderer.cs`,
   `Main.ResetFlight.cs`, `Main.FrameLoop.cs`):
   - Share `_cellCatalog` (keyed by `StructureObstacleField.MakeKey`) directly with `StructureObstacleField`.
   - Parallelize `.pck` `godotCandidates` manifest JSON deserialization.
   - Defer airfields `> 10 km` away to `Airfield.BuildSteps` async slicer on interactive launches.
   - Lazily build `DamReservoirAndFloodRenderer` volumes/channels via `EnsureNear(..., 80 km)` and on-demand queries.
6. [x] **Verification, before/after benchmarks, and L2 wiki update**
   - Verified all 5 startup scenarios, London (`--globe` & flat) + Amsterdam polder/sea-mask GPU
     screenshots, `--only alloc` (`850.4 B/f`, `0` GCs), `3,748/3,748` unit tests, all 13/14 gate
     checks (pre-existing `test_structures_fixture.py` manifest hash from `main` `868657da` untouched),
     and updated `docs/wiki/rendering-and-performance.md` & `docs/wiki/pitfalls-and-gotchas.md`.

## Acceptance and verification

```bash
# Unit tests & build
dotnet test tests/IronSkies.FlightModel.Tests -c Release
dotnet build game/IronSkies.Game.csproj --disable-build-servers

# Full release gate suite (required for Main*.cs, World, and Obstacles changes)
./tools/run_gates.sh

# Allocation & frame-pacing regression check
./tools/run_gates.sh --only alloc

# Startup benchmark (windowed via Launcher -> Main.tscn, isolated XDG_DATA_HOME, GPU lock)
# Verify:
#   europe-1944 flat (capital-london):      <= 12.0 s
#   europe-1944 --globe (capital-london):   <= 14.0 s
#   normandy-1944 (airfield):               <= 8.0 s
```

## Risks and decisions

- **Thread safety during parallel immediate structure build:** `StructureStreamer.ImmediatePrewarm`
  must only call thread-safe terrain/water/airfield queries (`_map.HeightAt`, `_waterways.Get`,
  `Airfield.IsInClearZone`, `Precincts.Contains`) and allocate per-job scratch lists (no shared
  `_extrudedRoofScratch` or shared `List<T>` pools across concurrent threads without locks).
- **Determinism of `StructureObstacleField` lazy landmarks:** `SourcePinFingerprint` depends only
  on sorted region metadata + sorted landmark keys (never `ground.HeightAt`), and lazy box
  materialization produces the exact same `ObstacleBox`es on first query inside a landmark's AABB
  as eager startup building.
- **Sea-discard visual accuracy (Spec 0048):** Verify via GPU capture over Portsmouth/Solent and
  Netherlands polders that coarse-DEM sea discard keeps coastal harbours crisp and dry polders
  unflooded.
- **ADR:** [ADR-0044](../adr/0044-startup-load-time-architecture.md).

## Remaining work

- None; branch `feature/0089-startup-optimization` is ready for owner review/merge.

## Changelog

- 2026-12-23 — `e02f012a` — initial spec authored alongside ADR-0044 from measured `0c9e773a` startup baselines (`41.3 s` flat / `65.5 s` `--globe` on London).
- 2026-12-23 — `01f1b7af`, `798698dc`, `1d40a867`, `ce93f152`, `49e6a1f7`, `28345784`, `575d9043` — implemented P0–P2 on `feature/0089-startup-optimization`: London `--globe` `65.5 s → 12.32 s` (`5.3×`), London flat `41.3 s → 11.62 s` (`3.6×`), Normandy airfield `8.8 s → 6.33 s`; visual checks & `alloc` (`850.4 B/f`, `0` GCs) green.
