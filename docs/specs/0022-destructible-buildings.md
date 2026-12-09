# 0022 — Destructible buildings with online sync

**Status:** active — Phases 1–4 merged on `main`; Phase 5 (`D5.1`–`D5.2`) implemented on `feature/0022-destruction-phase5`
**Updated:** 2026-12-09
**Area:** world, flight-model, net, rendering, tools

> **Research rationale & measurements:** [`docs/research/destructible-buildings/README.md`](../research/destructible-buildings/README.md).
> **Related ADRs & docs:** [ADR-0003](../adr/0003-maps-and-persistence.md), [ADR-0004](../adr/0004-networking.md), [ADR-0011](../adr/0011-world-structures.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0016](../adr/0016-destructible-buildings-sync.md), [`docs/architecture/structures.md`](../architecture/structures.md), [`docs/architecture/networking.md`](../architecture/networking.md).

## Goal

Make any generic building or named landmark across the European theatre destructible by bombs and rockets (guns do not damage buildings — owner decision), with deterministic single-player and authoritative online multiplayer sync. Non-default building states (light damage, gutted roofless shells, rubble mounds, fires/smoke, and razed city blocks) replicate with interest-prioritised pacing and area-load catch-up while keeping the existing 30 Hz flight protocol untouched and holding 60 FPS on a GTX 1060.

## Current state

- **Structures (specs 0009/0010, ADR-0011):** 44 installed European bundles hold 919,571 2 km cells (`171.7 M` instanced records, `1.70 M` extruded meshes), 76,546 8 km L2 merged blocks (`28.5 M` prisms, `244 k` church towers), and 264 landmarks. Records already set `FLAG_DESTRUCTIBLE` and carry stable 64-bit IDs (`structures_common.py`, `StructureCell.cs`), but nothing mutates them at runtime.
- **Obstacles (`src/IronSkies.FlightModel/World/`):** `StructureObstacleField` lazily indexes 2 km cells into a configurable LRU (default 48 cells; `SetMaxLoadedCells` / `Discover(..., maxLoadedCells)` for 256+ server cells) of 32 m uniform grids (`ObstacleIndex`), plus a 256 m landmark grid. `ObstacleBox` carries canonical `BuildingId`, `EaveZ`, `Archetype`, and `ObstacleBoxFlags`, and `ObstacleIndex`/`StructureObstacleField` support `MaxTopZ`, zero-alloc `QueryRadius`/`SegmentHitsBox`, and optional `IBuildingDamageReader` height reduction for `Gutted`/`Rubble`/razed ruins (null reader = bit-identical). Structure obstacles are not yet wired into `--globe` MP (Phase 3/6).
- **Combat (`src/IronSkies.FlightModel/Combat/`):** `StoreSystem` simulates falling bombs/rockets (`stores.json`, 25–1,360 kg HE, 3–42 m blast radii) and exposes an optional `IStructureImpactHandler` hook (implemented by `StructureDamageResolver` for OBB blast falloff and direct building impacts; null = ground contact only, bit-identical); `WeaponSystem` tests spherical targets only (guns never damage buildings).
- **Rendering (`game/scripts/World/StructureStreamer.cs`, `StructureKit.cs`, `structure.gdshader`):** Instanced buildings use `MultiMesh` with 20 floats/instance (`INSTANCE_CUSTOM.yzw` currently unused); baked extruded/L2 surfaces allocate one surface per ≤ 48,000 vertices and patch via `MeshSurfaceUpdateVertexRegion`/`AttributeRegion` (`UV2.y` currently unused).
- **Multiplayer (`game/scripts/Net/NetworkServer.cs`, `NetworkClient.cs`, `NetProtocol.cs`, `GlobeNetProtocol.cs`, `DestructionNetProtocol.cs`):** Authoritative ENet over `SceneMultiplayer` (Channel 0 reliable, Channel 1 unreliable, Channel 2 unreliable destruction sync with app-level revision acks), 240 Hz sim, 30 Hz snapshots, legacy message types `1..17` untouched, destruction types `18..24`, 64 max players (~25 KB/s/client flight baseline + ≤ 4 KB/s nominal / 8 KB/s burst destruction sync, 32 KB/s budget). Server owns `WorldDestructionState` + `StructureDamageResolver` (256-cell obstacle LRU; `GlobeStructureImpactAdapter` on `--globe`); clients apply synced state to their `WorldDestructionState` and obstacle `DamageReader` (rendering in Phases 4–5).

## Requirements and constraints

- **Engine-free simulation core:** `WorldDestructionState`, canonical ID mapping, blast/cannon damage resolver, wire codec, and collision-height filtering live in `src/IronSkies.FlightModel/` with zero Godot dependencies.
- **Determinism:** Pure `double` / integer HP and `DeterministicMath` only; zero per-step heap allocations in `StoreSystem.Step` and `WeaponSystem.Step`; existing take-off goldens (`check_takeoffs.py`), `--strike-test`, `--formation-test`, and `--gunner-test` stay bit-identical when no building is hit.
- **Zero offline bundle rebuild:** Works with existing v2 `c_X_Y.bin`, `b_X_Y.bin`, and `landmarks.json` bundles (no `FORMAT_VERSION` bump required). Must tolerate pop9 vs local build differences (~1 in 300k fit variations) cleanly via canonical whole-building IDs.
- **Backward-compatible wire protocol:** Existing message types `1..17` stay byte-identical. New messages use types `18..23` on ENet Channel 2 (unreliable with app-level revision acks) plus `24` (`TypeStructCompat`) on Channel 0 reliable, MTU-safe ≤ 1,100 bytes/packet.
- **Per-area caps:** Max **1,024** individually tracked non-default buildings per 2 km cell (owner decision; 16×16 = 32 B razed-sector bitmap of 125 m sub-sectors absorbs saturation; a full capped cell is ~2.2–2.8 KB, 2–3 packets), max 65,536 server-wide, max 24 active smoke emitters per 2 km cell, all 264 landmarks exempt from caps.
- **Budgets:**
  - Network: destruction sync paced ≤ **4 KB/s nominal** (8 KB/s burst) per client; total 64-client downstream stays ≤ **32 KB/s per client**.
  - Server CPU: blast/cannon resolution + sync scheduling adds ≤ **1.0 ms** to the 64-client 30 Hz tick.
  - Client rendering (GTX 1060, 1080p): streaming/mutation stays inside existing **≤ 1.5 ms avg** (gate ≤ 1.8 ms), **≤ 4 ms worst**, **0 hitches > 50 ms**, **≤ 400 draw calls**, **≤ 200 MB RAM**, **≤ 256 MB VRAM**, and L2 handover `band_dE ≤ 2.2` on intact scenes.
- **Licences & ADR-0015:** New damaged kit meshes/shaders/configs are project-original (protected assets under `LICENSE-ASSETS.md`, MIT code); no third-party assets required.

## Plan

Work is organised into **6 phases** (plus an optional Phase 7 follow-on for persistence and bridges/dams). Each sub-task is sized for a single feature branch / worker lane with explicit file ownership and unit/gate verification.

### Phase 1 — Engine-free Identity, State Store & Caps (`IronSkies.FlightModel`)
Establish canonical IDs, sparse per-cell state storage, razed-sector saturation, and deterministic archetype hardness data — testable without Godot.

### Phase 2 — Deterministic Damage Resolution & Ruin Collision (`IronSkies.FlightModel`)
Attach `BuildingId`/`EaveZ`/`Archetype` to `ObstacleBox`, wire bomb/rocket impact + OBB blast resolution into `StoreSystem` (`WeaponSystem` is not touched — guns do not damage buildings), and lower collision bounds for `Gutted`/`Rubble` buildings.

### Phase 3 — Wire Protocol, Compatibility Handshake & Interest Scheduler (`IronSkies.FlightModel.Net` + `game/scripts/Net`)
Implement delta-varint cell codecs (types `18..23`), pop9-tolerant source-pin handshake, Channel 2 revision-acked sync scheduler with 4 KB/s pacing, and server/client integration (flat + `--globe`).

### Phase 4 — L0/L1 Damaged Kit Meshes, Shader Scorching & Cell Overlay (`game/scripts/World` + shaders)
Add `GuttedShell`, `RubbleMound`, and `RuinedTower` to `StructureKit.cs`, `INSTANCE_CUSTOM.y` scorching in `structure.gdshader`, resident cell ID→slot lookup, extruded mesh vertex-slice hiding, and budgeted `DamageOverlay` commits in `StructureStreamer.cs`.

### Phase 5 — L2 Merged Block Mask, Landmarks & WWII Smoke/Fire FX (`game/scripts/World` + VFX)
Add lazy per-8km-block `256×256 R8` damage masks in `structure.gdshader`, L2 church-tower hiding, procedural `LandmarkKit` damaged states (+ optional `<id>_ruin.glb` override), and pooled/coalesced smoke/fire plumes.

### Phase 6 — Integration, Single-Player Wiring, Headless Gates & Stress Soak
Wire single-player (`Main.cs`), multiplayer (`MultiplayerMain.cs`), `--globe` ECEF→UTM impact bridge, automated `--destruction-test` / `--net-destruction-test` gates, LOD handover check, and 64-client carpet-bomb load benchmark.

### Worker Sub-Task Table

| ID | Phase | Task (1 commit / lane) | Files Owned | Dependencies | Model Tier | Verification Gate |
| --- | :---: | --- | --- | --- | :---: | --- |
| **D1.1** | 1 | `StructureIdentity` canonical ID helper + `BuildingDamageFlags` 1-byte bitfield + `destruction.json` schema & loader *(done)* | `src/IronSkies.FlightModel/World/StructureIdentity.cs`, `BuildingDamage.cs`, `game/assets/structures/destruction.json`, `tests/.../BuildingDamageTests.cs`, `tests/python/test_structure_identity.py` | none | Small / Fast | `dotnet test` (ID invariants: OSM multipart collapse, tower `\|7`, procedural bit-63, JSON validation) |
| **D1.2** | 1 | `WorldDestructionState`: sparse per-2km-cell state map, monotonic cell revisions, 64-entry delta ring, 1,024/cell cap + 16×16 razed-sector promotion, separate landmark map, deterministic fire burn-down *(done)* | `src/IronSkies.FlightModel/World/WorldDestructionState.cs`, `tests/.../WorldDestructionStateTests.cs` | D1.1 | Medium | `dotnet test` (cap saturation, razed promotion, zero repair on saturation, fire timer determinism, state hash) |
| **D2.1** | 2 | Extend `ObstacleBox` (`BuildingId`, `EaveZ`, `Archetype`) & `ObstacleIndex` (`MaxTopZ`, radius/OBB query, `IBuildingDamageReader` height reduction for `Gutted`/`Rubble`); raise server LRU option *(done)* | `src/IronSkies.FlightModel/World/StructureObstacles.cs`, `StructureObstacleField.cs`, `LandmarkObstacles.cs`, `BuildingDamage.cs`, `tests/.../StructureObstacleTests.cs` | D1.1 | Medium | `dotnet test` + `check_takeoffs.py` (null reader = bit-identical; ruined spire passes swept flight segment) |
| **D2.2** | 2 | `StructureDamageResolver`: OBB shortest-distance blast falloff + direct bomb/rocket hits wired as optional hook in `StoreSystem` (zero-alloc in `Step`; no gun damage) *(done)* | `src/IronSkies.FlightModel/Combat/StructureDamageResolver.cs`, `StoreSystem.cs`, `tests/.../StructureDamageResolverTests.cs` | D1.2, D2.1 | Medium | `dotnet test` + `--strike-test` (unchanged when resolver null; deterministic bomb/rocket transitions + GC alloc = 0) |
| **D3.1** | 3 | `DestructionNetProtocol`: types `18..24` (`CellDelta`, `CellFull` chunked, `BlockSummary`, `Landmarks` chunked, `Ack`, `Detonation`, `Compat`) with sorted delta-varint codec & MTU ≤ 1,100 B guard *(done)* | `src/IronSkies.FlightModel/Net/DestructionNetProtocol.cs`, `WorldDestructionState.cs`, `tests/.../DestructionNetProtocolTests.cs`, `docs/adr/0016-destructible-buildings-sync.md` | D1.2 | Small / Fast | `dotnet test` (14 tests: round-trip, out-of-order chunk reassembly, MTU cap, legacy `1..17` byte-identical, 5,000-packet fuzz, source-pin fingerprint) |
| **D3.2** | 3 | `DestructionInterestScheduler` & `DestructionClientSync` (engine-free): per-peer ack map, 0–3 / 3–8 / 8–24 / 0–42 km rings, velocity lookahead, altitude weighting, 4 KB/s nominal / 8 KB/s burst token bucket, cell eviction & delta caching *(done)* | `src/IronSkies.FlightModel/Net/DestructionInterestScheduler.cs`, `DestructionClientSync.cs`, `tests/.../DestructionInterestSchedulerTests.cs` | D3.1 | Medium | `dotnet test` (8 tests: rings, priority, altitude, 4 KB/s cap, hysteresis eviction + re-entry full sync, 95.2% cache hit, 64-peer 1,000 bldgs/s bench) |
| **D3.3** | 3 | Server & client ENet Channel 2 wiring + pop9-tolerant source-pin compat check + `--globe` ECEF→UTM impact bridge *(done)* | `game/scripts/Net/NetworkServer.cs`, `NetworkClient.cs`, `game/scripts/MultiplayerMain.cs`, `game/scripts/World/GlobeStructureImpactAdapter.cs`, `StructureObstacleField.cs`, `tools/net_destruction_test.sh` | D2.2, D3.2 | Medium | `./tools/net_destruction_test.sh`, `./tools/net_smoke_test.sh`, `tools/net_globe_smoke_test.sh` |
| **D4.1** | 4 | Procedural damaged kit meshes (`GuttedShell`, `RubbleMound`, `RuinedTower`) in `StructureKit.cs` + `INSTANCE_CUSTOM.y` `Light` scorching/broken-window pass in `structure.gdshader` *(done)* | `game/scripts/World/StructureKit.cs`, `game/assets/shaders/structure.gdshader` | D1.1 | Medium | Visual gallery/pose review + `check_lod_continuity.py` (intact scene `band_dE` unchanged) |
| **D4.2** | 4 | `StructureStreamer` L0/L1 mutation path: compact resident `(CanonicalId → Roof, Slot)` sorted index, extruded mesh vertex-slice hiding, lazy per-cell `DamageOverlay` MultiMesh, budgeted mutation queue *(done)* | `game/scripts/World/StructureStreamer.cs`, `src/IronSkies.FlightModel/World/StructureCellDamageIndex.cs`, `game/scripts/MultiplayerMain.cs`, `tests/.../StructureCellDamageIndexTests.cs` | D1.2, D4.1 | Large / Senior | `--structures-test` budget gate (≤ 1.8 ms avg, ≤ 4 ms worst, 0 hitches, ≤ 200 MB RAM) + visual capture |
| **D5.1** | 5 | L2 8 km merged block `256×256 R8` damage mask texture + shader lowering/clip + L2 church-tower hiding *(done)* | `game/scripts/World/StructureStreamer.cs`, `game/assets/shaders/structure.gdshader`, `src/IronSkies.FlightModel/World/StructurePhase5Helpers.cs`, `tests/.../StructurePhase5Tests.cs` | D4.2 | Medium | `check_lod_continuity.py` low + high sets (intact unchanged; bombed city L0/L1 ↔ L2 continuity verified) |
| **D5.2** | 5 | Procedural `LandmarkKit` damaged states (`Light`/`Gutted`/`Rubble`) + optional `<id>_ruin.glb` override loader + pooled/coalesced smoke & fire plumes *(done)* | `game/scripts/World/LandmarkKit.cs`, `StructureStreamer.cs`, `game/scripts/World/StructureDamageFx.cs`, `game/assets/shaders/smoke_plume.gdshader`, `game/scripts/MultiplayerMain.cs`, `src/IronSkies.FlightModel/World/StructurePhase5Helpers.cs`, `tests/.../StructurePhase5Tests.cs` | D4.2 | Medium | Landmark damage visual captures (Caen castle/abbey + 1 authored GLB) + particle/draw-call budget check |
| **D6.1** | 6 | Single-player `Main.cs` wiring + `--destruction-test` headless gate (bomb Caen, verify state hash, ruin fly-through collision, replay parity) | `game/scripts/Main.cs`, `tools/run_gates.sh` | D2.2, D4.2, D5.2 | Medium | `--destruction-test` PASS (deterministic hash) + full `tools/run_gates.sh` |
| **D6.2** | 6 | Multiplayer destruction smoke + 64-client stress load test (`tools/net_destruction_test.sh`: live bombing, late-joiner sync, area-load catch-up, bandwidth ≤ 32 KB/s/client) | `tools/net_destruction_test.sh`, `docs/multiplayer.md`, `docs/architecture/structures.md` | D3.3, D6.1 | Medium | 2-client live + late-join PASS; 64-client raid outbound & tick budgets PASS |

### Phase 7 — Follow-Ons (separate spec after v1 ships; owner: bridges later, persistence session-only for v1)
- **P7.1 — SQLite WAL persistence (ADR-0003):** Append-only `destruction_journal` + compacted cell checkpoints for 24/7 campaign servers.
- **P7.2 — Destructible bridges & dams:** Span-collapse geometry in `StructureNetwork` / `LandmarkKit`, severed bridge collision gaps, and mission-target integration.
- **P7.3 — Authored hero landmark ruins:** Optional `<id>_ruin.glb` assets for key mission targets.

## Acceptance and verification

Every PR runs the standard gates (`tools/run_gates.sh`), plus new phase gates:

```bash
# Core engine-free unit tests (Phases 1-3)
dotnet test
dotnet build game/IronSkies.Game.csproj
python3 tools/check_licenses.py

# Existing regression goldens must stay bit-identical
python3 tools/check_takeoffs.py
godot --headless --path game scenes/Main.tscn -- --strike-test
./tools/net_smoke_test.sh 7801

# New destruction gates (Phase 6)
godot --headless --path game scenes/Main.tscn -- --destruction-test
# Expected: deterministic destruction state hash, 1+ building Light/Gutted/Rubble transitions,
#           swept fly-through above 2.2 m rubble passes without crash, impact below 2.2 m crashes.

./tools/net_destruction_test.sh 7805
# Expected: client A bombs target cell -> client B (nearby) receives matching cell rev within 500 ms;
#           client C joins late & flies into bombed cell -> receives matching full-cell state + razed mask;
#           0 legacy protocol regressions; per-client destruction rate <= 8 KB/s burst / 4 KB/s sustained.

# Visual & streaming performance gates (Phases 4-5, GTX 1060 budgets)
python3 tools/structures_flight_paths.py --theatre normandy-1944 > /tmp/paths.json
godot --headless --path game scenes/Main.tscn -- --structures-test /tmp/paths.json > /tmp/struct.log 2>&1
python3 tools/check_telemetry.py /tmp/struct.log --budget structures --agl 150
python3 tools/check_lod_continuity.py capture --out ~/.cache/iron-skies/destruct-lod/low --set low --analyse --reference
```

## Risks and decisions

- **Decision (accepted — [ADR-0016](../adr/0016-destructible-buildings-sync.md)):** Cell-versioned sparse state sync with razed-sector saturation (Option A in [`README.md`](README.md)) over deterministic detonation replay (Option B) or 30 Hz snapshot piggybacking (Option C).
- **Decision:** Whole-building canonical IDs (`record.Id & ~7UL`, church towers `| 7UL`, procedural fill bit-63 intact, landmarks separate) to guarantee 100% compatibility across pop9 and local bundle builds (~1 in 300k fit differences).
- **Risk — Godot 4 `MultiMesh` partial update performance:** Benchmark `MultiMesh.SetInstanceTransform` vs dirty-cell `Buffer` upload on a 12,000-instance London cell in D4.2 before committing to one mutation path.
- **Risk — `StructureObstacleField` LRU size on 64-player servers:** Raise server LRU from 48 to 256+ cells in D2.1 and guard against high-altitude cell loads via `MaxTopZ`.
- **Owner decisions (2026-12-07):** (1) **1,024** individually tracked buildings per 2 km cell, 125 m razed sub-sectors; (2) **bridges and dams later** (Phase 7); (3) **session-only** state in v1 — in memory, reset on mission/server restart, no SQLite journal; (4) **bombs and rockets only** damage buildings — no gun or cannon damage, so `WeaponSystem` and the gunner gate are untouched and strafing causes no destruction traffic.
- **Phase 1 implementation notes (`D1.1` + `D1.2`):** (a) `destruction.json` uses a JSON array of entries with `JsonUnmappedMemberHandling.Disallow`, catching duplicate IDs and forbidding gun/cannon fields; entries for `bridge_arch`, `bridge_bascule`, and `dam` are included so all 13 `LANDMARK_KINDS` validate uniformly even though span/breach geometry waits for Phase 7. (b) Sub-threshold HP scratches (`> 90%` HP, `Intact` stage) accumulate server-side without bumping cell revision or delta ring, are evicted first before `Light`-only entries, and never trigger razed-sector promotion on an already ruin-saturated cell. (c) `WorldDestructionState` exposes `IBuildingDamageReader` and `Prewarm`/`Reset` pooling so Phase 2/3/4 consume it with 0 B/step allocations.
- **Decision (bridges & dams skipped in v1 — orchestrator decision under owner's "bridges later"):** Bridges (`bridge_arch`, `bridge_bascule`, cell `LineBridge`) and dams (`dam`) are tagged `ObstacleBoxFlags.DeferredBridgeOrDam` and **skipped completely** by `StructureDamageResolver` — zero HP loss, zero scorch, zero `WorldDestructionState` entries — until Phase 7. Physically they remain solid obstacles so bombs still detonate on contact and can damage nearby non-bridge buildings or vehicles.
- **Phase 2 implementation notes (`D2.1` + `D2.2`) & notes for Phase 3:**
  - (a) `DestructionConfig` assigns contiguous byte indices `0..28` covering all 22 cell archetypes plus the 7 extra landmark kinds (`works`, `bridge_bascule`, `dam`, `tower`, `belfry`, `bridge_arch`, `pen`), so `GetHardness(byte)` and `IBuildingDamageReader.GetRubbleHeightM(byte)` resolve both cell buildings and landmarks in O(1) with 0 B allocation.
  - (b) Elevated multi-box landmark parts (church spire slices in `AddSpire`, upper lattice-tower shaft/lantern/mast in `Tower`) carry `ObstacleBoxFlags.UpperPart` so they disappear cleanly on `Gutted`/`Rubble` instead of leaving floating collision boxes in mid-air.
  - (c) `StructureDamageResolver` deduplicates multi-part buildings and multi-box landmarks by taking the closest box once in canonical sorted `(IsLandmark, CellX, CellY, BuildingId)` order using an in-place heapsort over a preallocated scratch array (default 1,024 boxes, 0 B/detonation).
  - (d) **Notes for Phase 3 (`D3.3`) and Phase 6 (`D6.1`):** Wire `StructureObstacleField.DamageReader = worldDestructionState` and `sim.Stores.StructureImpactHandler = resolver`; raise the dedicated server obstacle LRU via `obstacleField.SetMaxLoadedCells(256)` (client default remains `48`); set `resolver.CurrentTick = (uint)simStep` once per tick and step `worldDestructionState.StepFire((uint)simStep)`; for `--globe` MP (`D3.3`), wrap `StructureDamageResolver` in a thin `IStructureImpactHandler` adapter that maps ECEF impact segments/positions into theatre-local ENU/UTM once via `GlobeGeodesy`.
- **Phase 3 implementation notes (`D3.1`–`D3.3`) & notes for Phase 4:**
  - (a) `DestructionNetProtocol` allocates message types `18..24` (protocol version `1`, every packet strictly ≤ `1,100 B`): `18` `TypeStructCellDelta`, `19` `TypeStructCellFull` (chunked), `20` `TypeStructBlockSummary` (`16×16` default or `8×8` coarse grid + destroyed church towers), `21` `TypeStructLandmarks` (chunked), `22` `TypeStructAck`, `23` `TypeStructDetonation` (35 B frame-tagged cosmetic event), and `24` `TypeStructCompat` (14 B reliable Channel 0 handshake). Legacy `1..17` are byte-identical.
  - (b) `StructureObstacleField.SourcePinFingerprint` computes a pop9-tolerant 64-bit FNV-1a fingerprint solely from installed regions' `manifest.json` source pins (`era`, `year`, OSM PBF / GHSL tile SHA-256s) and sorted landmark keys — excluding binary cell/block digests. Protocol version mismatch rejects the peer with `AuthFailed` reason `5`; fingerprint mismatch logs a warning and continues, ignoring unknown building IDs.
  - (c) **Notes for Phase 4 (`D4.1`–`D4.2`) & Phase 5 (`D5.1`–`D5.2`):** Client `WorldDestructionState` (`MultiplayerMain._clientDestructionState`) already exposes `CellUpdated(int cellX, int cellY, uint rev)`, `LandmarksUpdated(uint rev)`, `GetBuildingFlags`, `GetRazedMask`, and `CopyCellWireEntries`; `DestructionClientSync` exposes `CellSynced`, `BlockSummaries` (`IReadOnlyDictionary<long, NetStructureBlockSummary>`), `BlockSummarySynced`, and `DetonationReceived` — Phase 4/5 renderers and VFX can subscribe directly with zero wire or protocol changes.

- **Phase 4 implementation notes (`D4.1`–`D4.2`) & notes for Phase 5:**
  - (a) `StructureKit.BuildDamagedAll()` builds `GuttedShell` (stepped brick-course hollow masonry shell `<= 0.84` height with `+Z` breach and `-UV2.x` charred interior), `RubbleMound` (low multi-faceted rubble mound with ash skirt and integrated corner wall stubs), and `RuinedTower` (truncated stepped masonry tower stub `<= 0.56` height). All intact kit meshes and `INSTANCE_CUSTOM.y == 0.0` / `UV2.y == 0.0` shader paths remain bit-identical.
  - (b) `structure.gdshader` reads `INSTANCE_CUSTOM.y` (instanced) or `UV2.y` (baked extruded) as a `[0..1]` scorch factor and `-UV2.x` as an interior-char factor, applying two-octave procedural soot mottling, eave/ground charring, darkened broken non-specular windows with rising soot streaks, and low specular on ruins with zero extra draw calls.
  - (c) `StructureCellDamageIndex` (engine-free, zero-alloc queries) maps canonical IDs (`id & ~7`, church towers `| 7`, bit-63 procedural fills) and 125 m sub-sectors lazily only when a resident cell receives non-default damage. `StructureStreamer` updates `Light` via `SetInstanceCustomData` / `MeshSurfaceUpdateAttributeRegion`, collapses `Gutted`/`Rubble` via `SetInstanceTransform` (switching to `MultiMesh.Buffer` when `>= 48` slots in one roof change) + `MeshSurfaceUpdateVertexRegion` zeroing for extruded slices, and commits lazy per-cell `DamageOverlay` `MultiMesh` layers with O(1) swap-remove on `Gutted -> Rubble`, all frame-budgeted inside `StreamBudget.Clamp(1.5 ms)`.
  - (d) `MultiplayerMain.BuildWorld()` instantiates `StructureStreamer` and binds `SetDestructionState(_clientDestructionState)` for graphical MP clients (headless clients skip `BuildWorld()` with zero overhead); `Main.cs` single-player wiring remains for Phase 6.

- **Phase 5 implementation notes (`D5.1`–`D5.2`) & notes for Phase 6:**
  - (a) `StructureBlockDamageMask` (`src/IronSkies.FlightModel/World/StructurePhase5Helpers.cs`) converts 2 km cell coordinates to 8 km blocks via Euclidean floor division and rasterizes a lazy `256×256 R8` block damage mask from both `DestructionClientSync.BlockSummaries` (`8×8`/`16×16` grid bilinear upsampling) and local `WorldDestructionState` cells (`RazedSectorMask`, sub-sector building samples, and resident block building records), while `StructureStreamer` keeps intact blocks on the shared palette material (`has_damage_mask = false`, zero `ImageTexture` allocations, `check_lod_continuity.py` Caen `band_dE = 2.86` unchanged) and hides destroyed L2 church towers (`DestroyedChurchTowers` / `| 7UL` razed states). `structure.gdshader` samples `block_damage_mask` in both flat UTM (`block_mask_uv`) and `--globe` projections to scorch, lower gutted structures, and drop razed sectors to scorched rubble matching L0/L1.
  - (b) `LandmarkKit.Build` adds `DamageStage` (`Light` scorch tint, `Gutted` roofless/crenellation-free/breached masonry shell + interior charred floor, `Rubble` low collapsed plinth matching `DestructionConfig.GetRubbleHeightM`) while skipping bridges and dams (`DeferredBridgeOrDam`). `StructureStreamer` subscribes to `WorldDestructionState.LandmarksUpdated` and `DestructionClientSync.BlockSummarySynced` and supports optional `res://assets/landmarks/<id>_ruin.glb` overrides for authored GLB landmarks with scorched-material fallback (`Light`/`Gutted`) and rubble plinth fallback (`Rubble`).
  - (c) `StructureDamageFx.cs` + `StructureDamageFxPlanner` (engine-free, `AllocationProbe == 0L`) coalesce damaged/burning structures (`ActiveFire`/`Smouldering`) into `<= 24` active emitters per 2 km cell plus cosmetic `DetonationReceived` flashes/bursts across 2 pooled `MultiMeshInstance3D` draw calls (`StructureSmokePlumes` + `StructureFireFlashes`, zero per-frame `MultiMesh.Buffer` marshaling), fixing RADV Vulkan `smoothstep(hi, lo)`/`pow(0)` evaluation in `smoke_plume.gdshader` while keeping `StoreVisual` behavior unchanged.
  - (d) `MultiplayerMain.BuildWorld()` binds `StructureStreamer` and `StructureDamageFx` to `_clientDestructionSync` and `_clientDestructionState`; `Main.cs` single-player wiring remains for Phase 6 (`D6.1`).

## Remaining work

1. Next: Phase 6 (`D6.1`, `D6.2`) single-player `Main.cs` wiring, `--destruction-test` headless gate, and 64-client stress load test (`tools/net_destruction_test.sh`).
2. Revisit the per-cell cap with real raid captures after Phase 6.

## Changelog

- 2026-12-07 — `research/destructible-buildings` — Initial research report and draft spec created (no game code).
- 2026-12-07 — main — owner decisions recorded (1,024/cell, bridges later, session-only, bombs and rockets only); promoted to spec 0022.
- 2026-12-07 — `feature/0022-destruction-phase1` — D1.1: `StructureIdentity`, 1-byte `BuildingDamageFlags`, blast-only `destruction.json` + loader (29 archetypes/landmark kinds, unmapped fields disallowed), 12 C# + 2 Python tests; real-bundle ID verification passed with 0 collisions across 22 cells (53,256 records, 578 meshes) and 296 landmarks.
- 2026-12-07 — `feature/0022-destruction-phase1` — D1.2: `WorldDestructionState` (sparse 2 km cells, monotonic revisions, 64-entry delta ring, 1,024/cell cap + 16×16 32 B `RazedSectorMask` promotion, 65,536 server-wide soft cap, uncapped landmark table, integer-tick fire burn-down, order-independent `StateHash`, `IBuildingDamageReader`, session-only `Reset` + `Prewarm`), 15 C# tests including 0 B allocation probe.
- 2026-12-07 — `feature/0022-destruction-phase2` — D2.1: `ObstacleBox` canonical `BuildingId`/`EaveZ`/`Archetype`/`ObstacleBoxFlags`/`EffectiveTopZ`/`DistanceTo`, `ObstacleIndex` `MaxTopZ` + zero-alloc `QueryRadius`/`SegmentHitsBox` (`IDestructibleObstacleField`), `StructureObstacleField` optional `IBuildingDamageReader` ruin height reduction (`Gutted` eave×0.85, `Rubble` base+rubbleHeightM, `UpperPart` spire clearing, razed sub-sectors) and configurable LRU (default 48 preserved), 8 new C# tests (null reader bit-identical, 0 B/query probe, ruin fly-through).
- 2026-12-07 — `feature/0022-destruction-phase2` — D2.2: `StructureDamageResolver` + `IStructureImpactHandler` optional hook on `StoreSystem` (research §3.4 OBB blast falloff, `StoreSystem.DamagePerKgExplosive = 12.0`, closest-part dedup in canonical sorted order, bridges/dams skipped completely until Phase 7, direct bomb/rocket impact at contact point, `WeaponSystem` untouched), 13 C# unit & headless scenario tests (0 B/step probe, order-independent `StateHash`, scripted bomb stick + ruin fly-through).
- 2026-12-07 — `feature/0022-destruction-phase3` — D3.1 + ADR-0016: `DestructionNetProtocol` (types `18..24`, sorted OSM delta-varint + 1 B state, chunked `CellFull`/`Landmarks`, `BlockSummary`, `Ack`, cosmetic `Detonation`, `Compat`, strictly ≤ 1,100 B/packet, `CellFullReassembler`/`LandmarkFullReassembler`), `WorldDestructionState` wire-apply/block-summary/`WireStateHash` helpers, ADR-0016, 14 unit tests incl. 5,000-packet fuzz.
- 2026-12-07 — `feature/0022-destruction-phase3` — D3.2: `DestructionInterestScheduler` & `DestructionClientSync` (0–3/3–8/8–24/0–42 km rings, velocity look-ahead, altitude weighting, 4 KB/s nominal / 8 KB/s burst token bucket, hysteresis cell/block eviction, cross-peer delta/chunk cache), 8 unit tests + 64-peer 1,000 bldgs/s synthetic bench (avg 4.94 KB/s/peer incl. initial burst, 0.275–0.335 ms amortised/30 Hz tick, 95.2% cache hit).
- 2026-12-07 — `feature/0022-destruction-phase3` — D3.3: server/client ENet Channel 2 wiring (`NetworkServer`, `NetworkClient`, `MultiplayerMain`), 256-cell server obstacle LRU, pop9-tolerant `SourcePinFingerprint` compat handshake, `GlobeStructureImpactAdapter` (`--globe` ECEF→UTM bridge), and `tools/net_destruction_test.sh` (live bomb sync 45 ms, late-join L2 block + full cell + razed mask hash match, `--globe` combat smoke PASS).
- 2026-12-09 — `feature/0022-destruction-phase4` — D4.1 + D4.2: procedural `GuttedShell`/`RubbleMound`/`RuinedTower` kit meshes (`StructureKit.cs`), `INSTANCE_CUSTOM.y`/`UV2.y` scorching & broken-window pass (`structure.gdshader`), engine-free lazy `StructureCellDamageIndex` + zero-alloc mapping helpers (5 new C# unit tests incl. 0 B probe), budgeted L0/L1 mutation + extruded vertex-slice hiding + lazy `DamageOverlay` MultiMesh in `StructureStreamer.cs`, `MultiplayerMain` client wiring, visual proof captures (`docs/media/destruction/phase4-damage-{states,closeup}.jpg`), `run_gates.sh --only build,unittest,python,licenses` (1925 C# + 629 Python PASS), `net_destruction_test.sh` PASS, `net_smoke_test.sh` PASS.
- 2026-12-09 — `feature/0022-destruction-phase5` — D5.1 + D5.2: lazy 8 km `256×256 R8` L2 block damage masks (`StructureBlockDamageMask` + `structure.gdshader` UTM/`--globe` sampling) and L2 church-tower hiding, procedural `LandmarkKit` damage states (`Light`/`Gutted`/`Rubble`) + optional `<id>_ruin.glb` / scorched authored GLB support, pooled/coalesced `StructureDamageFx` + zero-alloc `StructureDamageFxPlanner` (`<= 24`/cell) + `smoke_plume.gdshader` RADV fix (`steady_plume`), `MultiplayerMain` sync binding, 6 new C# unit tests (`AllocationProbe == 0L`), visual proof captures (`docs/media/destruction/phase5-{landmark-and-smoke,l2-bombed-city}.jpg`), `check_lod_continuity.py` (`band_dE = 2.86`), active `--structures-test` budgets (`structCommitAvgMs = 1.5`, `worst = 4.0`, `hitches = 0`, `structMb = 196.8` max), `run_gates.sh --only build,unittest,python,licenses` (`1932` C# + `629` Python PASS), and `net_destruction_test.sh` PASS (`sync=46ms`, `hash=0DBE1FE4EF828D7D`).
