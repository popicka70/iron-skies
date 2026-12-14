# 0040 — Destructible Bridges & Dams, Reservoir Restoration, Bridge Seating & Dam-Breach Flooding

**Status:** done
**Updated:** 2026-12-14
**Area:** world, combat, net, rendering, tools

> **Related ADRs & docs:** [ADR-0011](../adr/0011-world-structures.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0016](../adr/0016-destructible-buildings-sync.md), [ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md), [Spec 0014](0014-water-and-rivers.md), [Spec 0022](0022-destructible-buildings.md).

## Goal

Fix partially sunk bridges and dry/unfilled 1944 dam reservoirs across the European theatre, replace the Spec 0022 `DeferredBridgeOrDam` immunity with a progressive, multi-section damage model for both generic OSM bridges and landmark bridges/dams (bombs and heavy ordnance only; guns do not damage structures), and model gameplay-focused dam breach cascades, reservoir drawdown, and downstream valley flood waves across single-player, `--globe`, and authoritative multiplayer.

## Current state

- **Dam audit (all 7 dams in repo):**
  - `barrage-de-vezins` (`seine-cotentin-1944`, arch, `h = 36.0 m`, demolished 2019–2020): **empty reservoir** on modern OSM (`5/260` upstream hits, only thin Sélune channel); 30 m DEM preserves the historic basin floor around `57.0 m` MSL (downstream toe `~31.9 m`, historical crest `61.0 m` MSL; DEM contour `<= 58.5 m` covers `~0.8–1.0 km²` up to ~4 km upstream).
  - `barrage-de-la-roche-qui-boit` (`seine-cotentin-1944`, arch, `h = 15.4 m`, demolished 2023): **empty reservoir** on modern OSM (`14/260` upstream hits, narrow stream at `20.8 m`); historical crest `29.22 m` MSL, normal reservoir level `~27.8 m` MSL (DEM contour `<= 27.8 m` covers `~1.3 km²` up to ~2.6 km upstream).
  - `mohne-dam` (`rhine-ruhr-1944`, gravity, `h = 40.0 m`, Möhnesee `214.1 m`), `eder-dam` (`rhine-ruhr-1944`, arch, `h = 48.0 m`, Edersee `243.1 m`), `sorpe-dam` (`rhine-ruhr-1944`, gravity, `h = 69.0 m`, Sorpesee `284.1 m`): reservoirs exist in OSM, but show a `30–80 m` dry gap immediately behind the upstream wall face, and `valleyFloor + height_m` places crests 12–30 m too high above water on averaged 30 m DEMs.
  - `ennepe-dam` (`rhine-ruhr-1944`, gravity, `h = 41.0 m`, water `313.1 m`) and `lister-dam` (`rhine-ruhr-1944`, gravity, `h = 42.0 m`, water `306.1 m`): modern DEM sees filled reservoir surfaces at `306–313 m`, so `valleyFloor + height_m` raises crests to `347.5–348.0 m` (35–42 m above the reservoir).
- **Bridge seating audit:**
  - `CarvedTerrain.HeightAt` returns `Math.Min(raw, waterSurface - 1.5)` (the carved riverbed) inside waterway polygons.
  - Generic OSM bridges (`StructureNetwork.AddBridge`) sample `CarvedTerrain.HeightAt` with no water-surface clearance: across 5 audited theatres (`normandy-1944`, `paris-1944`, `england-southeast-1944`, `rhine-ruhr-1944`, `low-countries-1944`), `53.8%–94.7%` of over-water bridges have decks sunk below the water surface.
  - Procedural landmark bridges (`LandmarkKit.Bascule`, `LandmarkKit.ArchBridge`) share the riverbed sampler (`pont-albert-louppe` `1.8 m` vs `4.1 m` water; `nijmegen-waalbrug` `8.3 m` vs `13.2 m`; `pegasus-bridge` girders submerged).
  - Authored GLB landmark bridges (`StructureStreamer.TryBuildLandmarkModel`) anchor `grade = (0,0)` on `_map.HeightAt` (`tower-bridge` `0.0 m` riverbed + `6.1 m` deck vs `11.65 m` water; `kapellbrucke` `433.5 m` vs `437.03 m`; `pont-saint-benezet` `12.0 m` vs `14.9 m`).
- **Destruction baseline (Spec 0022):** Bridges and dams are tagged `DeferredBridgeOrDam` and skipped by `StructureDamageResolver`, `ObstacleIndex`, `LandmarkKit`, and `StructureStreamer`.

## Requirements and constraints

- **Engine-free simulation core:** `BridgeGeometry`, `DamHydrology`, `SegmentedDamage`, `WorldDestructionState.Segmented`, and `StructureDamageResolver` live in `src/IronSkies.FlightModel/` using `DeterministicMath` only with zero Godot types and zero heap allocations per step/query.
- **No offline bundle rebuild (`FORMAT_VERSION` stays `2`):** Deterministic 64-bit canonical cell-bridge IDs work directly on existing `c_X_Y.bin`, `b_X_Y.bin`, `landmarks.json`, and `water-*` packs.
- **Backward-compatible wire protocol:** Legacy types `1..24` stay compatible; segmented bridge/dam state adds `TypeStructSegmented = 25` on ENet Channel 2 and an optional ack flag in `TypeStructAck` (`22`), strictly `<= 1,100 B/packet` and within the `4 KB/s` nominal / `8 KB/s` burst destruction budget.
- **File-size ratchet (`tools/check_file_sizes.py`):** All new files `<= 1,200` lines; no ratcheted file in `tools/file_size_baseline.json` grows.
- **Original art & licensing (ADR-0015):** New shaders (`flood_water.gdshader`) and procedural meshes are project-original (`LICENSE-ASSETS.md`).

## Plan

1. [x] Step 1 — Branch setup, Spec 0040, and ADR-0023.
2. [x] Step 2 — Unified bridge water-clearance geometry (`BridgeGeometry.cs`, `IWaterSurfaceProvider`), `StructureNetwork.Bridges.cs` split, landmark bridge & GLB seating fixes, and `DamGeometry` crest/waterline clamping.
3. [x] Step 3 — Data-driven `dams.json` + `destruction.json` `bridgesAndDams` config, engine-free `SegmentedDamage` + `WorldDestructionState.Segmented.cs`, and `DamHydrology.cs` (DEM reservoir contour BFS + downstream valley flood wave).
4. [x] Step 4 — Per-section bridge & dam `ObstacleBox`es (`BridgeObstacles.cs`, `LandmarkBridgeDamObstacles.cs`), fly-through breach/gap collision (`EffectiveTopZ(SectionStage)`), and `StructureDamageResolver` segmented + hydrostatic + flood-sweep resolution.
5. [x] Step 5 — Multiplayer Channel 2 sync (`DestructionNetProtocol.Segmented.cs` type `25`, `DestructionInterestScheduler.Segmented.cs`, `DestructionClientSync.cs`, server/client wiring).
6. [x] Step 6 — Multi-section bridge & dam rendering (`network_common.gdshaderinc` scorch, `StructureNetwork.Bridges.cs`, `StructureStreamer.SegmentedDestruction.cs`, `LandmarkKit` damaged spans & dam breaches).
7. [x] Step 7 — Restored dam reservoirs, upstream gap-sealing, breach waterfalls/spray mist, and downstream valley flood-wave rendering (`flood_water.gdshader`, `DamReservoirAndFloodRenderer.cs`, water contact integration, optional `build_waterways.py` `historical_reservoirs`).
8. [x] Step 8 — `--destruction-test` / `--bridge-dam-test` headless gates, visual proof captures, wiki delta, and full 13-check gate merge to `main`.

## Acceptance and verification

- `dotnet test tests/IronSkies.FlightModel.Tests -c Release` — 0 failures (incl. `BridgeElevationTests`, `BridgeAndDamDestructionTests`, `DamHydrologyTests`, 0-alloc probes).
- `dotnet build game/IronSkies.Game.csproj` — 0 errors.
- `python3 tools/run_python_tests.py`, `python3 tools/check_licenses.py`, `python3 tools/check_docs.py`, `python3 tools/check_file_sizes.py` — all pass.
- `godot --headless --path game scenes/Main.tscn -- --destruction-test` — `[destruction-test] PASS`.
- `godot --headless --path game scenes/Main.tscn -- --bridge-dam-test` — `[bridge-dam-test] PASS`.
- `./tools/net_destruction_test.sh 7805` — PASS.
- `tools/run_gates.sh` on merged `main` — `GATE PASSED — 13 check(s)`.

## Risks and decisions

- **Decision ([ADR-0023](../adr/0023-segmented-bridge-dam-destruction-and-flooding.md)):** Multi-section deterministic bridge/dam state (`<= 8` spans/bays × 2-bit stage + `BreachTick`) over binary bundle rebuild or PDE fluid simulation.
- **Decision:** DEM-contour runtime reservoir restoration (`dams.json`) for demolished 1944 dams (`barrage-de-vezins`, `barrage-de-la-roche-qui-boit`) and upstream gap-sealing for all 7 dams so existing users get full 1944 reservoirs without re-downloading multi-GB water packs, while also adding optional `[water] historical_reservoirs` to `build_waterways.py`.
- **Risk:** Authored bridge GLBs with custom `grade` offsets could sit slightly high if lifted naively; verify visually in captures (`tower-bridge`, `kapellbrucke`, `pont-saint-benezet`).

## Remaining work

None.

## Visual verification

- Restored 1944 reservoir flush against `barrage-de-vezins`: ![Restored Barrage de Vezins reservoir](../media/destruction/vezins_reservoir_intact.jpg)
- Breached `barrage-de-vezins` spillway waterfall & downstream valley flood wave: ![Breached Barrage de Vezins flood wave](../media/destruction/dam_breach_flood.jpg)
- Intact `pegasus-bridge` girder deck elevated cleanly over the Caen Canal: ![Intact Pegasus Bridge seating](../media/destruction/bridge_seating_intact.jpg)
- Partial multi-section span collapse on `pegasus-bridge` with standing abutment & open gap: ![Collapsed Pegasus Bridge span](../media/destruction/bridge_span_collapsed.jpg)

## Changelog

- 2026-12-14 — branch init — Created Spec 0040 and ADR-0023 from verified bridge/dam audit.
- 2026-12-14 — completed — Shipped multi-section bridge/dam destruction, water-clearance seating, 7-dam hydrology & reservoir restoration, Channel 2 segmented sync (`TypeStructSegmented = 25`), waterfall/flood-wave rendering (`flood_water.gdshader`), `--bridge-dam-test`, and GPU visual proof (`2,877` FlightModel tests, `721` Python tests, `--destruction-test` PASS, `--bridge-dam-test` PASS flat & `--globe`, `net_destruction_test.sh` PASS).
