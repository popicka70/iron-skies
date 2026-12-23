# 0089 — Startup load-time optimization

**Status:** active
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

Measured on `main` (`0c9e773a`, rebuilt `IronSkies.Game.dll`, RX 9070 XT, 16 CPU threads, windowed
via Launcher → `Main.tscn`, isolated `XDG_DATA_HOME`):

| Scenario | Total ready | `seaDiscardTex` | `structures` imm. | `living-world-air` | `Obstacles` | `Rivers` | `WaterwayData` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `europe-1944 --globe` (`capital-london`) | **65.5 s** | `25,876 ms` | `20,313 ms` | `5,301 ms` | `2,527 ms` | `2,177 ms` | `780 ms` |
| `europe-1944` flat (`capital-london`) | **41.3 s** | `20,090 ms` | `9,158 ms` | `3,032 ms` | `597 ms` | `17 ms` | `400 ms` |
| `europe-1944 --globe` (Normandy airfield) | **50.0 s** | `~25,900 ms` | `~4,600 ms` | `5,130 ms` | `2,602 ms` | `2,282 ms` | `780 ms` |
| `europe-1944` flat (Normandy airfield) | **37.0 s** | `~20,100 ms` | `~3,300 ms` | `4,482 ms` | `571 ms` | `14 ms` | `390 ms` |
| `normandy-1944` (airfield) | **8.8 s** | `0 ms` | `~2,800 ms` | `624 ms` | `50 ms` | `29 ms` | `0 ms` |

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

1. [ ] **P0-1 — `WaterMaskLoader.CreateSeaDiscardTexture` uncarved coarse DEM & parallel scan**
   (`WaterMaskLoader.cs`, `TerrainWorld.cs`, `CarvedTerrain.cs`, `GeodeticTerrain.cs`):
   - Expose a lightweight uncarved coarse height callback (skipping `RiverCarver`, `WaterwayData`,
     and 30 m inset tile paging) and parallelize row classification + 3×3 smoothing across cores.
   - Expected savings: `−20.0 s` flat / `−25.8 s` `--globe`.
2. [ ] **P0-2 — `StructureStreamer` parallel immediate prewarm, uncarved L2 block heights, and interactive async outer blocks**
   (`StructureStreamer.cs`, `StructureStreamer.ImmediatePrewarm.cs` *(new partial)*,
   `StructureStreamer.MeshBuild.cs`, `StructureStreamer.Worker.cs`, `Main.ResetFlight.cs`):
   - Parallelize CPU-side `Decode` + pure-C# instance/mesh/network/quadrant assembly across
     `Parallel.For` in immediate mode while committing Godot resources on the main thread in
     deterministic sorted key order.
   - Use uncarved / mid-res DEM height (`SampleBlockHeightAt`) for `Kind.Block` meshes & networks.
   - On interactive launches (not automated captures/benchmarks/tests), build cells (`<= 6.2 km`)
     and inner blocks (`<= 10.5 km`) synchronously and enqueue outer blocks (`10.5–22.5 km`) onto
     the background worker (covered seamlessly by `BakedUrbanLodCache`).
   - Expected savings: `−7.5 s` flat / `−18.5 s` `--globe`.
3. [ ] **P1-1 — Locality-scoped `WarmLivingWorldAirTrafficVisuals` + deferred approach prewarm & lazy airfield ground sampling**
   (`Main.LivingWorld.Air.cs`, `src/IronSkies.FlightModel/Traffic/AirTrafficPlan.cs`):
   - Warm only initial Tier-0 / nearby (`<= 55 km`) air-traffic archetypes synchronously at spawn;
     asynchronously prewarm approaching archetypes (`<= 65 km`, via `ResourceLoader.LoadThreadedRequest`
     before `28 km` Tier-0 promotion) with 1/sync budget so mid-flight promotions stay hitch-free.
   - Avoid eager `ground.HeightAt` calls for unselected airfields in `AirTrafficPlan.SeedAroundSpawn`.
   - Expected savings: `−2.3 s` flat / `−4.3 s` `--globe`.
4. [ ] **P1-2 — Lazy continental landmark obstacle hulls, coarse `RiverNetwork`, and single `WaterwayData.Discover`**
   (`StructureObstacleField.Landmarks.cs` *(new partial)*, `StructureObstacleField.cs`,
   `StructureStreamer.Catalog.cs`, `RiverNetwork.cs`, `WaterwayData.cs`, `Main.WorldBuild.cs`,
   `MultiplayerMain.cs`):
   - Pass pre-parsed landmark definitions from `StructureStreamer` to `StructureObstacleField` and
     build each landmark's `ObstacleBox`es lazily on first horizontal AABB/spatial hit or `Prewarm`
     (keeping `LandmarkCount`, `LandmarkPositions`, `SourcePinFingerprint`, and collision results
     bit-identical; `LandmarkMaxTopZ` computed conservatively from landmark `HeightMeters` or
     exact when materialized).
   - Sample uncarved coarse DEM in `RiverNetwork.Build` on `--globe`.
   - Reuse the single `RiverData` / `WaterwayData` across render & collision terrains on `--globe`
     and replace `87,401` per-tile `FileAccess.FileExists` calls with per-pack directory enumeration
     (or lazy validation in `.pck` exports).
   - Expected savings: `−0.9 s` flat / `−5.2 s` `--globe`.
5. [ ] **P2 — Single cell `CompactStructureCatalog`, parallel `.pck` manifest parsing, async distant airfields, and lazy distant dam hydrology**
   (`CompactStructureCatalog.cs`, `StructureStreamer.cs`, `StructureStreamer.Catalog.cs`,
   `AirfieldStreamer.cs`, `DamReservoirAndFloodRenderer.cs`, `Main.ResetFlight.cs`,
   `Main.FrameLoop.cs`):
   - Share/adapt one cell `CompactStructureCatalog` between `StructureStreamer` and
     `StructureObstacleField` instead of sorting `1.077M` entries twice.
   - Read raw `.pck` manifest bytes and deserialize in parallel (`Parallel.For`) instead of 49
     serial `LoadingScreen.Step` + `ForceDraw` calls.
   - Build airfields `> 10 km` away via `Airfield.BuildSteps` async slicer on interactive launches.
   - Defer `DamReservoirAndFloodRenderer` contour/channel tracing for dams `> 80 km` from spawn
     until approached or damaged.
   - Expected savings: `−2.0–3.2 s` dev (`−4–8 s` exported `.pck`).
6. [ ] **Verification, before/after benchmarks, and L2 wiki update**
   - Re-measure all 5 startup scenarios (`capital-london` flat/`--globe`, Normandy airfield
     flat/`--globe`, `normandy-1944`), verify coastal/polder & London visual screenshots, run full
     `./tools/run_gates.sh`, update this spec's checkboxes & changelog, and distill findings into
     `docs/wiki/rendering-and-performance.md` and `docs/wiki/pitfalls-and-gotchas.md`.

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

- Implement Steps 1–5 on a dedicated feature branch, run full gates + before/after benchmarks +
  visual verification, update checkboxes/wiki, and push.

## Changelog

- 2026-12-23 — initial spec authored alongside ADR-0044 from measured `0c9e773a` startup baselines (`41.3 s` flat / `65.5 s` `--globe` on London).
