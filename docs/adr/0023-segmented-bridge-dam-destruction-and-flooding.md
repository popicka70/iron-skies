# ADR-0023: segmented bridge/dam destruction, runtime reservoir restoration, and analytic valley flooding

- **Status:** Accepted
- **Date:** 2026-12-14
- **Related:** [ADR-0011](0011-world-structures.md), [ADR-0014](0014-round-earth-world.md), [ADR-0016](0016-destructible-buildings-sync.md), [Spec 0014](../specs/0014-water-and-rivers.md), [Spec 0022](../specs/0022-destructible-buildings.md), [Spec 0040](../specs/0040-destructible-bridges-dams-and-flooding.md)

## Context

Spec 0022 introduced destructible buildings and named landmarks while deferring bridges and dams (`ObstacleBoxFlags.DeferredBridgeOrDam`) because:

1. Bridges and dams are large multi-span/multi-bay civil engineering structures (`30–2,400 m` long) that do not collapse monolithically into a single rubble mound — bombing one span or pier must sever only that section (and overload adjacent spans when a pier fails), and breaching a dam requires heavy ordnance with progressive partial-to-full bay failure amplified by upstream hydrostatic water pressure.
2. Auditing the 7 dams and installed bridges revealed that modern OSM extracts lack 1944 reservoirs for post-war demolished dams (`barrage-de-vezins`, `barrage-de-la-roche-qui-boit`), leave 30–80 m dry gaps behind existing dams, and seat bridge decks on `CarvedTerrain.HeightAt` (the carved riverbed) rather than clearing the river water surface.
3. Breaching a dam should release an unmistakable downstream flood wave and lower the upstream reservoir while keeping 240 Hz simulation deterministic, zero-allocation, `--globe` compatible, and free of multi-hour offline bundle rebuilds.

## Decision

1. **Zero-rebuild deterministic canonical cell-bridge IDs:** Key generic OSM bridges by a deterministic 64-bit FNV-1a hash (`0xB000_0000_0000_0000UL` prefix) computed from `(cellX, cellY, Kind, Bridge, pointCount, quantized endpoints)` in `BridgeGeometry.ComputeCellBridgeId`, keeping `FORMAT_VERSION = 2` on `c_X_Y.bin` and requiring no offline structure bundle rebuild.
2. **Dedicated segmented state & Channel 2 wire sync (`TypeStructSegmented = 25`):** Store damaged bridges and dams in an uncapped sparse table (`WorldDestructionState.Segmented`) carrying `StructureId`, `Kind` (`CellBridge`, `LandmarkBridge`, `LandmarkDam`), `SectionCount` (`1..8`), packed 2-bit `SectionStage`s (`Intact`, `Damaged`, `Heavy`, `Collapsed`), `SegmentedStructureFlags`, `BreachTick`, and `(CellX, CellY)`. Replicate via chunked message type `25` (`<= 1,100 B/packet`) on ENet Channel 2 with an optional `FlagHasSegmentedRev` bit in `TypeStructAck` (`22`), leaving legacy messages `1..24` backward-compatible.
3. **Analytic DEM-contour reservoir restoration & valley flood wave (`DamHydrology`, `dams.json`):** Drive reservoir restoration, crest altitude clamping, upstream gap-sealing, breach waterfalls, reservoir drawdown, and downstream valley flood waves from data-authored `game/assets/structures/dams.json` combined with runtime 30 m DEM BFS contour fills and greedy valley thalweg tracing (`DamHydrology`) — avoiding expensive 2D shallow-water PDE grids in the 240 Hz physics loop and avoiding mandatory re-generation of existing `water-*` terrain packs (while still offering opt-in `[water] historical_reservoirs` in `tools/mapgen/build_waterways.py`).
4. **Shared water-surface clearance (`IWaterSurfaceProvider` + `BridgeGeometry`):** Expose river/lake surface elevation separately from carved riverbed terrain height so generic bridges, procedural landmark bridges, and authored GLB bridge anchors clear navigable water surfaces while keeping piers and abutments grounded in the riverbed.

## Alternatives considered

| Option | Why not |
| --- | --- |
| **Bump `FORMAT_VERSION` to 3 and add explicit bridge IDs to `c_X_Y.bin`** | Invalidates all 44 installed European and North African structure bundles (`>100 GB` local/release artifacts) when `(cellX, cellY, quantized endpoints)` already uniquely identifies bridges. |
| **Grid-based 2D shallow-water PDE fluid simulation** | High CPU/memory overhead per dam, numerical stability/determinism hazards across `--globe` and flat frames, and unnecessary when an analytic terrain-conforming flood corridor driven by `(simTick - BreachTick)` is bit-exact and zero-alloc. |
| **Require rebuilding `water-seine-cotentin-1944` and `water-rhine-ruhr-1944` for reservoir fixes** | Forces every player to re-download packs and cannot animate dynamic reservoir drawdown or downstream flood waves at runtime. |

## Consequences

- Existing `c_X_Y.bin`, `b_X_Y.bin`, `landmarks.json`, and `water-*` packs work immediately with zero rebuilds.
- Bridge decks and GLB bridge anchors sit cleanly above water while piers stay grounded on the riverbed.
- Server and every multiplayer client deterministically compute identical bridge/dam section collapses, dam breach fly-through gaps, reservoir drawdown, and flood-wave positions from `BreachTick`.
