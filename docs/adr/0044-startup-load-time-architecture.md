# ADR-0044: Continental startup load-time architecture, parallel prewarm and lazy continental indexing

- **Status:** Accepted (preserves [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0011](0011-world-structures.md), [ADR-0014](0014-round-earth-world.md), [ADR-0022](0022-continental-multi-runway-airfields.md), [ADR-0023](0023-segmented-bridge-dam-destruction-and-flooding.md), [ADR-0026](0026-europe-coastal-canopy-and-baked-lod-imagery.md), [ADR-0028](0028-modular-pck-world-distribution.md), [ADR-0036](0036-realtime-multi-domain-ai-traffic.md), and [ADR-0043](0043-aerial-building-detail-and-regional-architecture.md))
- **Date:** 2026-12-23
- **Area:** world, terrain, structures, rendering, streaming, traffic, performance
- **Related:** [spec 0042](../specs/0042-turn-fight-stutter-and-runtime-verdict.md),
  [spec 0048](../specs/0048-southern-england-coastlines-sea-and-cliffs.md),
  [spec 0050](../specs/0050-southern-england-baked-lod-imagery-pilot.md),
  [spec 0072](../specs/0072-singleplayer-300km-ambient-traffic.md),
  [spec 0078](../specs/0078-regional-building-kits.md),
  [spec 0089](../specs/0089-startup-load-time-optimization.md)

## Context

As Europe grew to 49 installed structure regions (`1.077M` cells, `93k` L2 blocks, `440` landmarks),
41 hydrography packs (`87,401` `.water` tiles), 1,030 airfields, 300 km multi-domain ambient traffic,
and paged `--globe` geodetic rasters, single-player and multiplayer world startup stretched to
**37–41 s** on flat `europe-1944` and **50–66 s** on `europe-1944 --globe` (vs **8.8 s** on
`normandy-1944`).

Measured on `main` (`0c9e773a`, RX 9070 XT, 16 CPU threads, windowed via Launcher → `Main.tscn`,
`capital-london`):

| Startup stage | Europe flat | Europe `--globe` | Root cause |
| --- | ---: | ---: | --- |
| `WaterMaskLoader.CreateSeaDiscardTexture` | **20,090 ms** | **25,876 ms** | Scans `5157 × 3162` (`645 km` = `81` waterway tiles wide) row-by-row calling `CarvedTerrain.HeightAt`, overflowing `WaterwayData.CacheSize = 64` every scanline (100% LRU thrash) and paging 30 m / fine geodetic DEM tiles across the Low Countries and SE England. |
| `StructureStreamer.SetFocus(immediate: true)` | **9,158 ms** | **20,313 ms** | Runs `42` cells + `34` 8 km L2 blocks (`<= 22.5 km`) serially on 1 CPU core. On `--globe`, `AddBakedMesh` calls `CarvedTerrain(GeodeticTerrain).HeightAt` up to 24× per L2 prism (`11.2 s` in blocks alone), thrashing the 12-tile 30 m inset cache and querying `Waterways.SurfaceAt` per corner despite `Decode` already filtering `meshInWater`. |
| `SeedLivingWorldAirTrafficAfterSpawn` | **3,032 ms** | **5,301 ms** | `WarmLivingWorldAirTrafficVisuals` synchronously builds `AircraftVisual.Warm` for all `8–12` unique archetypes across the 300 km planner (`~350 ms` each = `2.9–4.3 s`), even though only 4 aircraft (`2–3` types) promote at spawn; `AirTrafficPlan.SeedAroundSpawn` also samples `ground.HeightAt` for every airfield within 300 km (`~0.85 s` on `--globe`). |
| `StructureObstacleField` landmarks | **597 ms** | **2,527 ms** | Re-parses 49 `landmarks.json` files and eagerly builds `LandmarkObstacles.Build` for all `440` continental landmarks using `ground.HeightAt`, paging geodetic & `.water` tiles from Ireland to Egypt. |
| `RiverNetwork.Build` | **17 ms** | **2,177 ms** | Samples fine `CarvedTerrain(GeodeticTerrain).HeightAt` along all 209 continental legacy river ribbons even though they only draw outside mapped `WaterwayData` packs. |
| `StructureStreamer.Build` | **1,199 ms** | **1,095 ms** | Parses 154 MB of manifest JSON (`49` regions) and sorts/packs `1.077M` cell entries twice (`cellBuilder` + `obstacleCellBuilder`); exported `.pck` builds parse all 49 manifests serially with 49 `RenderingServer.ForceDraw` calls. |
| `WaterwayData.Discover` | **400 ms** | **780 ms** | Invoked twice on `--globe` (render + collision terrain) and executes `FileAccess.FileExists` `87,401` times per call. |
| `AirfieldStreamer.SetFocus` | **413 ms** | **685 ms** | Synchronously builds all 7 RAF airfields out to `28 km` around London despite `Airfield.BuildSteps` (`1.5 ms/frame` async builder, Spec 0038 L6). |
| `DamHydrologyRenderer.Initialize` | **206 ms** | **415 ms** | Traces reservoir contours and valley flood channels for all 7 European dams regardless of spawn distance. |

## Decision

Adopt a **bounded, parallel, locality-first startup architecture** across `Main`, `MultiplayerMain`,
and the world streamers while preserving **100 % flight determinism, zero-allocation steady-state
frame pacing (`--only alloc`), ADR-0026 visual continuity, and zero `.pck` rebuilds**:

1. **Uncarved coarse-DEM sea-discard mask (`WaterMaskLoader`):**
   - `CreateSeaDiscardTexture` evaluates polder-basin height (`< 2.0 m MSL`, ADR-0026 / Spec 0048)
     strictly against the **uncarved base/coarse DEM** (`CarvedTerrain.UncarvedHeightAt`, and
     `GeodeticTerrain.HeightAt(..., GeodeticTerrain.Coarse, includeInset30: false)` on `--globe`),
     never through `RiverCarver` / `WaterwayData` or 30 m detail tiles, parallelized across rows.
   - Because polder basins are kilometre-scale negative terrain separated from coastal harbours by
     the 1-cell land erosion + 3×3 smoothing pass, uncarved coarse DEM preserves coastal harbour
     anti-staircasing identically while eliminating the 64-tile LRU thrash (`25.9 s -> < 0.08 s`).

2. **Parallel CPU-side immediate structure build + uncarved L2 block height + async outer L2 band:**
   - During `StructureStreamer.SetFocus(..., immediate: true)`, run the pure-C# phases (`Decode` +
     CPU-side vertex/instance/network/quadrant assembly) in parallel across worker threads
     (`Parallel.For`), keeping Godot `RenderingServer` / `Node3D` commits on the main thread in
     deterministic sorted key order.
   - Sample L2 `Kind.Block` building/network heights from the **uncarved mid-resolution DEM**
     (`UncarvedHeightAt` / `GeodeticTerrain.Mid` without 30 m inset or per-corner `Waterways.SurfaceAt`,
     since `Decode` already marks `meshInWater` and L2 prisms sit `4–22 km` away with a `-2.0 m` skirt).
   - For **interactive launches** (neither `--screenshot`, `--benchmark`, `--pacing-trace`,
     `--frame-dump`, nor automated test harnesses), synchronously build cells (`<= 6.2 km`) and inner
     blocks (`<= 10.5 km`) while enqueuing outer L2 blocks (`10.5–22.5 km`) onto the background worker
     thread; `BakedUrbanLodCache` (ADR-0026) seamlessly covers the `10.5–22.5 km` band during the
     brief async fill. Automated captures and tests retain full synchronous `<= 22.5 km` prewarm
     (still accelerated 5–8× by parallel decode/build and uncarved L2 height).

3. **Locality-scoped air-traffic warm-up & deferred approach prewarming:**
   - At spawn, `WarmLivingWorldAirTrafficVisuals` warms only the archetypes actually promoted to
     Tier-0 or within `55 km` of spawn (capped to active local plans).
   - Remaining regional air-traffic archetypes are warmed lazily in flight before entering the
     `28 km` Tier-0 promotion radius (`< 65 km` approach trigger, at most 1 type warmed per sync tick
     using `ResourceLoader.LoadThreadedRequest` so GLB decoding stays off the main thread), preserving
     zero mid-flight promotion hitches while cutting startup by `2.5–4.0 s`.
   - *2026-12-25 ([spec 0109](../specs/0109-aircraft-preload-stutter.md)):* decoding the GLB was the smaller
     part; mesh readback and merging still stalled the main thread for `40–157 ms`. Types near the spawn now
     finish in parallel behind the loading screen, later ones are spread over frames.
   - `AirTrafficPlan.SeedAroundSpawn` samples `ground.HeightAt` lazily only for airfields actually
     selected for a plan (or via a coarse ground callback for non-Tier-0 macro plans), avoiding ~150
     unneeded continental collision height queries on `--globe`.

4. **Lazy continental obstacle landmarks, coarse legacy river ribbons, and single `WaterwayData`:**
   - `StructureObstacleField` receives pre-parsed landmark definitions from `StructureStreamer`
     (avoiding a second 49-file JSON parse) and materializes each landmark's `ObstacleBox`es lazily
     on first horizontal bounding-box overlap or explicit `Prewarm` — identical to its lazy building
     cell index — while preserving `SourcePinFingerprint`, `LandmarkCount`, and deterministic
     collision queries bit-for-bit.
   - `RiverNetwork.Build` queries uncarved coarse DEM (`GeodeticTerrain.Coarse`, `includeInset30: false`)
     for legacy fallback ribbons outside mapped `WaterwayData` packs.
   - `Main.WorldBuild` reuses the single discovered `RiverData` / `WaterwayData` instance across
     render and collision terrains on `--globe`, and `WaterwayData.Discover` validates tile files via
     per-pack directory enumeration (or lazy check on `Get(key)` in `.pck` exports) instead of
     `87,401` individual `FileAccess.FileExists` calls.

5. **Zero-duplicate catalogs, parallel `.pck` manifest parsing, and locality-first secondary init:**
   - `StructureStreamer` builds one canonical cell `CompactStructureCatalog` and shares/adapts it for
     `StructureObstacleField` rather than sorting `1.077M` entries twice.
   - For exported `.pck` structure manifests (`godotCandidates`), read raw UTF-8 bytes on the main
     thread and deserialize JSON across `Parallel.For` (stepping `LoadingScreen` once per batch
     rather than 49 full `ForceDraw` frames).
   - `AirfieldStreamer.SetFocus(..., immediate: true)` builds airfields within `10 km` synchronously
     and lets `10–28 km` airfields finish via its existing `1.5 ms/frame` `Airfield.BuildSteps`
     slicer (full sync retained for automated tests/captures).
   - `DamReservoirAndFloodRenderer` defers contour/channel terrain tracing for distant dams (`> 80 km`
     from spawn) until the player approaches within `80 km` (or a dam receives damage), avoiding
     unnecessary continental DEM scans on spawn.

## Alternatives considered

| Option | Why rejected |
| --- | --- |
| Pre-bake a new binary `manifest.bin` + sea-discard raster across all 49 `.pck` packs | Forces rebuilding and republishing multi-GiB `world-pck-*` GitHub Releases (violates ADR-0028 zero-rebuild goal); runtime coarse-DEM fixes already achieve `< 0.08 s` for `CreateSeaDiscardTexture` and `< 0.7 s` for manifests with zero pack churn. |
| Skip `StructureStreamer` / `ForestStreamer` prewarm completely at spawn | Causes visible pop-in on frame 0 and shifts large multi-second streaming/GC bursts into the first seconds of flight, regressing Spec 0038 / Spec 0042 frame pacing. |
| Disable `WarmLivingWorldAirTrafficVisuals` entirely without async pre-loading | Reintroduces `150–350 ms` GLB load stalls mid-flight when a new ambient aircraft enters the `28 km` Tier-0 bubble. |
| Move Godot `RenderingServer` / `MeshInstance3D` uploads onto worker threads | Godot 4.7 Forward+ `Safe` render-thread model requires scene-tree / `ArrayMesh` commits on the main thread (`--render-thread separate` already failed Spec 0038 L5). Parallelizing pure-C# decode/geometry assembly captures 80–90 % of the win safely. |

## Consequences

- **Target startup budgets (16-thread desktop, RX 9070 XT, `capital-london`):**
  - `europe-1944` flat: `41.3 s` → **`<= 12 s`** (stretch target `<= 9 s`).
  - `europe-1944 --globe`: `65.5 s` → **`<= 14 s`** (stretch target `<= 10 s`).
  - `normandy-1944`: stays **`<= 8 s`**.
- **Non-regression invariants:**
  - Zero change to `IronSkies.FlightModel` 6-DOF physics determinism, takeoff goldens, replay hashes,
    or `SourcePinFingerprint`.
  - Zero regression in `--only alloc` (`0 B/f` sim/combat/HUD, `<= 900 B/f` total, `0` GCs),
    frame pacing, or ADR-0026 coastal/polder/London visuals.
  - Zero growth in ratcheted files (`tools/file_size_baseline.json`); new helpers/partials keep all
    touched/new files `<= 1,200` lines.
  - Full exported `.pck` compatibility (`FileAccess` fallback preserved everywhere).
