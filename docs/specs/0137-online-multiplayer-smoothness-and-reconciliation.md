# Spec 0137: Online multiplayer smoothness, input-replayed reconciliation & bounded server/client frame pacing

- **Status:** done (implements [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md))
- **Date:** 2026-12-27
- **Area:** multiplayer, networking, performance, rendering, server, world
- **Related:** [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md), [ADR-0004](../adr/0004-networking.md), [ADR-0014](../adr/0014-round-earth-world.md), [ADR-0022](../adr/0022-continental-multi-runway-airfields.md), [ADR-0039](../adr/0039-online-continental-traffic-server.md), [ADR-0063](../adr/0063-online-server-gameplay-content.md), [Spec 0135](0135-vegetation-foliage-and-ground-clutter.md)

## Goal

Eliminate all four root causes of live `--globe` online multiplayer stuttering, cockpit judder, and server tick collapse documented in [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md) while keeping full Spec 0135 ground clutter density, ADR-0004 bandwidth budgets (`<= 16 KB/s` at 64 players), ADR-0007 zero-alloc simulation invariants, and 3 GiB server memory headroom.

## Work Items

### Pillar 1 — Shared Server Terrain, Altitude-Gated Ground Queries & Bounded Server Tick
- [x] Add engine-free `IAltitudeAwareGroundSurface` / `AltitudeGatedGroundSurface` (`<= 400 m` AGL detail threshold) in `src/IronSkies.FlightModel/World/AltitudeGatedGroundSurface.cs`.
- [x] Add shared bounded server cache mode (`_mid = 64`, `_fine = 24`, `_inset30 = 16`, `<= 250 MiB` total) and `WarmMidBounds(...)` to `GeodeticTerrain`; wire one shared server `GlobeNetworkGround` (with `AirborneSurface` + `Surface`) across humans, AI, weather, GCI, destruction sync, and `RefreshAirfieldsForMissionDate` rotations.
- [x] Support `IAltitudeAwareGroundSurface` fast airborne contact path in `GlobeContactSurface.AtEcef`.
- [x] Replace synchronous obstacle `Prewarm` in `NetworkServer.ServerTick` with async `QueuePrewarm(..., lowestZ)` + `DrainPrewarmed()`, eliminate per-tick server scratch allocations (`_rejectedPeersScratch`, `_expiredPeersScratch`, `_globeEntitiesScratch`, engine damage scratch), reset `_onlineAiEmaTickMs` when idle (`humans == 0`), add hard-overload (`> 22 ms`) AI shedding in `OnlineAiScaler` + `NetworkServer.OnlineAiCombat.cs`, and coalesce `OnlineTaskGenerator.ReportBomberRaidProgress` to `>= 5%` steps or terminal transitions.

### Pillar 2 — Sequence-Acknowledged Local Reconciliation, Sub-Centimetre Local Pose & Render-Space Error Smoothing
- [x] Add backward-compatible 15-byte self-reconciliation snapshot trailer (`AckInputSequence` + `0.5 mm` 3×`int16` position residual + `0.001 rad/s` 3×`sbyte` angular velocity residual, tracking wire-quantized self baselines across `MaskPosition == 0` / `MaskSelfAngular == 0` deltas) in `src/IronSkies.FlightModel/Net/NetProtocol.Reconciliation.cs` and wire into `GlobeNetProtocol.Encode` and `NetworkServer.Broadcast`.
- [x] Add engine-free zero-alloc `ClientPredictionBuffer` (128-entry ring), `LocalReconciliationPolicy`, and `RenderPoseErrorSmoother` (`tau = 0.12 s`) in `src/IronSkies.FlightModel/Net/ClientPredictionBuffer.cs`.
- [x] Wire predicted-history replay, deadband (`< 0.25 m` / `< 0.5°`), bounded substep replay, render-space smoothing, and legacy fallback (`AckInputSequence == 0`) in `MultiplayerMain.Reconciliation.cs` and `MultiplayerMain.RenderPose.cs`.
- [x] Fix `NetworkClient.SendControls` accumulator (`-= 1/30`), unify remote interpolation clocks onto `RemotePoseClockSeconds()`, remove 30 Hz `UpdateHud()` from `ApplySnapshot`, and make `OnWelcome` non-blocking.

### Pillar 3 — Zero-Stall `GroundClutterRing` (Preserving Full Spec 0135 Density)
- [x] Add O(1) `IsOnAnyAirfieldHardSurface` to `AirfieldSpatialIndex` and engine-free `GroundClutterCellCache` in `src/IronSkies.FlightModel/World/GroundClutterCellCache.cs`.
- [x] Refactor `GroundClutterRing.cs` to cache 16 m cell slices (generating only ~31 newly entered rim cells), compute per-cell corner heights/slope and per-cell `--globe` tangent basis, run generation + double-buffered staging on a background worker with `RoadsideExclusionSnapshot`, and commit via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances`.

### Pillar 4 — Multiplayer Client Rendering, Online Traffic & GC Parity
- [x] Convert `MultiplayerMain.OnlineTraffic.cs` (`_mpOnlineAirMultiMesh`), `GroundVehicleRenderer.cs` (+ `.ModelLoader.cs`), and `TrainRenderer.cs` (+ `.ModelLoader.cs`) to pre-allocated `float[]` buffers uploaded via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances`.
- [x] Add O(1) `Dictionary<ulong, int>` actor-index maps in `GroundVehicleSim` and `TrainConsistSim`, and cache per-actor `_ground.HeightAt` (`>= 4 m` horizontal hysteresis) in `MultiplayerMain.OnlineTraffic.cs`.
- [x] Add `CompactHeapForFlight()`, `GCLatencyMode.SustainedLowLatency`, `0.5 s` post-load Gen2 sweep, and `--pacing-trace` telemetry in `MultiplayerMain.FramePacing.cs`; move `_viewRange.Tick`, `_clouds.SetOuterRange`, `_terrain.SetWind`, and `StructureObstacleField` prewarm from 240 Hz `_PhysicsProcess` to once-per-frame `_Process`; size/order client obstacle prewarm (`128` cells, `lowestZ`, `< 15 km`/`< 400 m` AGL remotes, local player queued last); cache `ResolveCatalogForDate` by `MissionDate` and defer hidden `ReadyRoomPanel` tab rebuilds until `Open()` (eliminating periodic 5 s `75 ms` / `2.95 MB` briefing hitches in flight).

### Verification & Deployment
- [x] Deterministic xUnit tests covering Pillars 1–4 (`OnlineSmoothnessAndReconciliationTests`, `4,903 / 4,903` passed).
- [x] Full 15-check `./tools/run_gates.sh` (`GATE PASSED`, `alloc` `135.2 B/f` / `living 70.6 B/f`) + all multiplayer smoke/ops/AI/traffic/campaign/playlist/wreck/OIDC tests (`10 / 10` passed, `net_online_ai_test` `medTick=3.97 ms`).
- [x] Local low-altitude `--globe` Normandy Breakout multiplayer pacing benchmark (`1920x1080` High): `osmStalls=0` (`236 -> 0`), `GroundClutterRing` `p50=0.003 ms` / `p99=0.005–0.009 ms` / `max=0.503 ms`, `0` sync obstacle loads, `0` Gen2 pauses, VSync-off flight `max_ms=8.55–10.22 ms` (`judder_rms=0.313 ms`), VSync-on runway `100.0%` VSync lock (`ticks/frame 4:100%`, `max_ms=18.49 ms`), SP 120 m AGL Kent clutter flight `291.3 fps` (`max_ms=9.72 ms`), server `emaTickMs=2.69–3.27 ms` (`0.00 ms` idle).
- [x] Merge PR to `main`, rebuild local checkout, and deploy updated dedicated server build.

## Changelog

- **2026-12-27:** Created Spec 0137 (renumbered from 0136 after PR #112) from accepted [ADR-0066](../adr/0066-online-multiplayer-smoothness-and-reconciliation.md).
- **2026-12-27:** Implemented Pillars 1–4 plus `ResolveCatalogForDate` caching and hidden `ReadyRoomPanel` refresh deferral uncovered by `--pacing-trace`; verified across unit tests (`4,903/4,903`), full 15-check merge gate, 10 MP integration suites, and Normandy `--globe` pacing traces.
