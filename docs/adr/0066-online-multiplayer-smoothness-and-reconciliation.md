# ADR-0066: Online multiplayer smoothness, input-replayed reconciliation & bounded server/client frame pacing

- **Status:** Accepted (extends [ADR-0004](0004-networking.md), [ADR-0014](0014-round-earth-world.md), [ADR-0039](0039-online-continental-traffic-server.md), and [ADR-0063](0063-online-server-gameplay-content.md); upholds [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0022](0022-continental-multi-runway-airfields.md), and [ADR-0042](0042-photoreal-explosions-shockwaves-and-animated-destruction.md); tracked by [Spec 0136](../specs/0136-online-multiplayer-smoothness-and-reconciliation.md))
- **Date:** 2026-12-27
- **Area:** multiplayer, networking, performance, rendering, server, world
- **Related:** [ADR-0004](0004-networking.md), [ADR-0006](0006-floating-origin.md), [ADR-0007](0007-csharp-runtime.md), [ADR-0014](0014-round-earth-world.md), [ADR-0022](0022-continental-multi-runway-airfields.md), [ADR-0039](0039-online-continental-traffic-server.md), [ADR-0063](0063-online-server-gameplay-content.md), [multiplayer & globe wiki](../wiki/multiplayer-and-globe.md), [rendering & performance wiki](../wiki/rendering-and-performance.md)

## Context

Live `--globe` Theatre Operations playtesting (`normandy-breakout-1944`, `--traffic-density medium`) between a 4K 160 Hz desktop client and a 2-vCPU / 3.3 GiB dedicated Linux server produced severe, sustained stuttering, cockpit judder, and rubber-banding. Instrumentation of the live server logs, local client logs, kernel UDP counters, and a local `--globe` profiling harness confirmed that the **network link and ENet transport are healthy** (`15.2 ms` mean RTT, `0.86 ms` jitter, `0%` packet loss, `0` kernel UDP socket buffer errors, `~7–9 KB/s` outbound including `~5 KB/s` Channel 3 living-world traffic, `0` ENet drops). Instead, four distinct, compounding architectural defects drive the stuttering:

### 1. Server-side 4-tile terrain LRU thrashing (`5.5 ms -> 73.5 ms` tick collapse)

- On `--globe` servers, `GlobeGroundFactory` (`MultiplayerMain.cs`) constructs `new GeodeticTerrain(..., authoritative: true)` with **`_fine` capacity = `4`** (`1°×1°` GLO-90 height pages, `2.9 MiB` decoded) and **`_inset30` capacity = `4`** (`64 km` UTM30 height tiles, `9–16 MiB` decoded).
- All 20–24 active 6-DOF AI combat aircraft across a `200–350 km` Active Operations box (`normandy-breakout-1944` spans `48.6–51.4°N × -2.2–1.6°E`, ~12–20 `1°×1°` pages and ~9–15 UTM30 tiles) share one `_aiSharedGlobeGround` (`NetworkServer.OnlineAiCombat.cs`), querying `CarvedTerrain` -> `GeodeticTerrain.HeightAt(..., Fine, includeInset30: true)` at `240 Hz` (`8×` per `30 Hz` server tick) even at `500–6,000 m` AGL.
- In live 2-vCPU server telemetry, `avgTick` held `5.0–5.5 ms` with 20 active AI until flights spread into a 5th tile (`tick=1419`), at which point synchronous ZLib decompression + LRU eviction in `TiledDetailTerrain.SampleGlobeInset` and `GeodeticTerrain.Cache.Get` thrashed on every tick: `avgTick` jumped **`5.53 ms -> 51.87 ms -> 76.81 ms`** (`lag=15.4t`), held **`38.2 ms`** even after `OnlineAiScaler` shed CAP `12 -> 4`, and jumped back to **`73.5 ms` sustained** (`2.2×` over the `33.33 ms` tick budget — running the server at ~45% real time).
- Compounding server issues:
  - Per-player `GlobeGroundFactory` creates a separate `GeodeticTerrain` per human peer, multiplying memory usage linearly with player count against a `3 GiB` container cap.
  - `DespawnIdleCapOverBudget` skips engaged CAP (`ActiveEnemyId != 0`, leaving `cap=4/0`) and never sheds overflow non-CAP flights when `emaTickMs` exceeds `33 ms`.
  - When all humans disconnect, `NetworkServer._Process` returns early before `ServerTick`, leaving `_onlineAiEmaTickMs` frozen at `73.03 ms` and poisoning the next player's session.
  - `NetworkServer.ServerTick` calls synchronous `ecefObstacles.Prewarm(..., 1000.0)` directly on the tick thread, allocates per-tick `List<long>` / `NetPlayerState[]` / `NetSnapshot` / delta-encoder buffers, and `ReportBomberRaidProgress` sets `TasksUpdated` every `30` ticks (`1 Hz`), spamming reliable Channel 0 `TypeObjectiveUpdate` broadcasts every second.

### 2. Client-side `GroundClutterRing` freezes (`17.7–95.4 ms`, ~5×/sec) & physics starvation

- Live Normandy client logs recorded **236** `[stream] OSM focus update` stalls of **`17.7–95.4 ms`** in `109 s` (~`5.4` stalls/s; `1,099` stalls in an earlier Normandy sortie), breaking `FrameClockGovernor` (`smoothing=off reason=clock-drift`).
- Spec 0135 (`dfd3593dc`) raised `GroundClutterRing.MaxGrass` from `3,600` to `14,000` (`896 KB` upload) and cell density to `24 / 12 / 5` items per `16 m` cell across a `240 m` ring, while `RebuildGrid` still regenerates the **entire ring synchronously on the main thread** on every `16 m` cell crossing below `270 m` AGL (~5–7×/s during low-altitude flight).
- Each rebuild runs ~5,500–6,000+ iterations of `3× _map.HeightAt`, `IsWaterAt`, `_structures.IsRoadsideBlocked`, `globe.SurfaceAt` (full UTM → Geodetic → EGM2008 → ECEF frame), and — on airfields — `IsOnAnyAirfieldHardSurface`, which linearly scans all `1,036` `Airfield.RegisteredAirfields` (bypassing [ADR-0022](0022-continental-multi-runway-airfields.md) `AirfieldSpatialIndex`).
- Because `project.godot` runs `physics_ticks_per_second = 240` with Godot's default `max_physics_steps_per_frame = 8` (`33.33 ms` max catch-up), every `> 33.33 ms` stall drops client physics time while the server keeps advancing in real time, directly triggering client/server divergence and network snap-backs.

### 3. Network-stack reconciliation & quantization judder (`ReconcileLocal`)

- `NetSnapshot` never echoes the client's last processed input `Sequence`, and `MultiplayerMain` retains no unacknowledged input or predicted-pose ring buffer.
- At `30 Hz`, `ReconcileLocal` (`MultiplayerMain.Network.cs`) blends the client's **present-time** `_localSim.State` / `_localGlobe` by `0.25` (or hard-snaps `1.0` above `30 m`) straight toward a server pose that is `~40–70 ms` in the past (and `100–300+ ms` under stalls). At `130 m/s`, `50 ms` lag is `6.5 m`, so every `33.3 ms` the local aircraft is yanked ~`1.6 m` and `~1.5°` backwards directly inside physics state — breaking `RenderPoseTrack` (`MultiplayerMain.RenderPose.cs`) and producing visible `30 Hz` cockpit/horizon sawtooth judder on high-refresh displays.
- `GlobeNetProtocol.QuantizePosition` snaps ECEF positions to a `0.5 m` `float32` lattice (`±0.25 m`/axis) and `NetProtocol` quantizes `AngularVelocity` to `0.05 rad/s` (`2.86°/s`). Feeding that directly into `ReconcileLocal` shifts landing gear `±6–8 cm` at `30 Hz` on runways, exciting suspension bounce during taxi and takeoff.
- Companion client net defects: `NetworkClient.SendControls` resets `_sendTimer = 0.0` (instead of subtracting `1.0 / 30.0`), causing irregular 8/9-tick send spacing at `240 Hz`; `ApplySnapshot` calls `UpdateHud()` at `30 Hz` on top of `_Process`'s `10 Hz` HUD timer; `UpdateRemote` / `_remoteTargets` timestamp in `1 ms` `GetTicksMsec` while `RemotePoseClockSeconds` evaluates in `GetTicksUsec`; and `OnWelcome` performs a `> 1 s` blocking terrain/airfield prewarm (`engine-audio` skips `0 -> 878`).

### 4. Multiplayer-only client rendering, traffic & GC parity gaps

- Live flights had **`150` active online traffic actors** (`road=111, rail=8, air=31`). `MultiplayerMain.OnlineTraffic.cs`, `GroundVehicleRenderer.cs`, and `TrainRenderer.cs` still update instances via `MultiMesh.SetInstanceTransform` + `VisibleInstanceCount` every frame — triggering Godot Forward+ `_multimesh_make_local -> RD::buffer_get_data` stalls (`12–15 ms`) and `Resource::emit_changed()` spikes (banned in single-player by Spec 0088). `SyncRoadProxyToSim` and `SyncTrainProxyToSim` also execute `O(N²)` linear actor-index lookups and `~159` `_ground.HeightAt` calls per rendered frame.
- `MultiplayerMain` omits single-player's `CompactHeapForFlight()`, `GCLatencyMode.SustainedLowLatency`, and `0.5 s` post-load Gen2 sweep (`Main.PostLoadCollection.cs`).
- `MultiplayerMain._PhysicsProcess` runs `_viewRange.Tick`, `_clouds.SetOuterRange`, `_terrain.SetWind`, and `StructureObstacleField.QueuePrewarm` (including 20+ remotes without `lowestZ` or raised LRU capacity) at `240 Hz` instead of once per rendered `_Process` frame.

## Decision

Establish a four-pillar smoothness and pacing contract spanning the dedicated server, wire protocol, client prediction/reconciliation, and multiplayer world/traffic renderers.

### Pillar 1 — Shared Server Terrain, Altitude-Gated Ground Queries & Bounded Server Tick

1. **One shared server `GeodeticTerrain` with AO-sized caches:**
   - Replace per-player and 4-slot `_aiSharedGlobeGround` `authoritative: true` instances on `--globe` servers with **one shared, thread-safe server `GeodeticTerrain`** configured with bounded server cache capacities (`_mid = 64` pages ≈ `11.5 MiB`, `_fine = 24` pages ≈ `69 MiB`, `_inset30 = 16` tiles ≈ `144 MiB`, total terrain RAM strictly `<= 250 MiB` regardless of player count).
   - Warm the active operation AO's `Mid` pages once at server startup and on operation rotation (`~2–5 MiB`), keeping steady-state server memory well inside the `3 GiB` container limit.
2. **Altitude-gated ground surface (`AltitudeGatedGroundSurface`) for airborne simulation:**
   - Wrap server ground queries used by airborne 6-DOF AI (`GlobeFlight`), weather elevation lookups, GCI AGL checks, and high-altitude destruction sync behind an engine-free/world-layer `AltitudeGatedGroundSurface`:
     - First evaluate uncarved `GeodeticTerrain.Mid` (`includeInset30: false`, `64`-page cache covering an entire `800×800 km` theatre with zero misses).
     - Fall through to full `AirfieldSurface` / `CarvedTerrain` / `GeodeticTerrain.Fine` + `Inset30` **only when** the querying aircraft's altitude is within `<= 400 m` of the `Mid` ground height (or when querying an explicit ground spawn, airfield surface, ground vehicle, or store impact).
   - This eliminates `Fine`, `Inset30`, and `WaterwayData` thrashing for cruising and dogfighting AI while preserving bit-exact runway decks and low-altitude terrain contact.
3. **Async server obstacle prewarm, zero-alloc tick & closed-loop tick protection:**
   - Replace synchronous `Prewarm(...)` in `NetworkServer.ServerTick` with async `QueuePrewarm(..., lowestZ)` + `DrainPrewarmed()` (skipping structure cell loads for aircraft well above rooftop height, matching Spec 0042).
   - Eliminate per-tick heap allocations in `NetworkServer._Process`, `Broadcast`, and `NetProtocol` snapshot encoding via pre-allocated scratch lists, pooled packet/state buffers, and direct `playerId` (`0..127`) slot tables.
   - Reset `_onlineAiEmaTickMs` cleanly when `humans == 0` (and decay toward `0` while idle) so a transient spike never poisons future sessions; extend `OnlineAiScaler` hard-overload protection (`emaTickMs > 22 ms`) to shed distant/excess AI down to a safe floor even if CAP fighters are engaged, preventing `ServerTick` from ever sustaining `> 33.33 ms`.
   - Coalesce `OnlineTaskGenerator.ReportBomberRaidProgress` so `TasksUpdated` (and Channel 0 `TypeObjectiveUpdate`) fires only on `>= 5%` integer progress steps or terminal state changes (`BombsDelivered`, `alive == 0`), eliminating `1 Hz` reliable Channel 0 spam.

### Pillar 2 — Sequence-Acknowledged Local Reconciliation, Sub-Centimetre Local Pose & Render-Space Error Smoothing

Extend [ADR-0004](0004-networking.md) with true predicted-history reconciliation while preserving wire compatibility for legacy test harnesses and ADR-0004's `<= 16 KB/s` 64-player bandwidth budget:

1. **Additive per-recipient self-reconciliation extension (backward-compatible):**
   - Server echoes the recipient's `AckInputSequence` (`uint`, `4 B` — already tracked as `player.LastSequence`) alongside each snapshot.
   - For the **recipient's own aircraft only**, include sub-centimetre local ECEF precision (exact `int16` millimetre residual relative to the `0.5 m` quantized anchor — `6 B`, `0.5 mm` resolution across `±16 m` — or `double` local position `+12 B`) and `16`-bit local angular velocity (`0.002 rad/s` resolution, `+3 B`). Total overhead is `<= 16 B/snapshot` (`<= 0.48 KB/s` per human client), while remote aircraft keep the existing compact `float32`/`sbyte` encoding so 64-player bandwidth stays within budget.
   - Legacy decoders and packets without the extension continue to decode cleanly (`AckInputSequence == 0`).
2. **Engine-free `ClientPredictionBuffer` + bounded replay + render-space error smoothing:**
   - Add an engine-free, zero-allocation ring buffer (`128` entries ≈ `4.2 s` at `30 Hz` input cadence) in `src/IronSkies.FlightModel/Net/` storing `(Sequence, Controls, SimTick, PredictedPosition, PredictedVelocity, PredictedOrientation, PredictedAngularVelocity)`.
   - On receiving an authoritative snapshot with `AckInputSequence > 0`:
     1. Look up the client's **historical predicted pose** at `AckInputSequence` and compute `(posErr, angErr)` against the authoritative server pose. Because client and server share the deterministic 6-DOF FDM ([ADR-0002](0002-flight-model.md)), steady-state error during normal flight approaches **`0 mm`** regardless of RTT (`15–150 ms`).
     2. **Deadband (`posErr < 0.25 m` and `angErr < 0.5°`):** leave physics state untouched so `RenderPoseTrack` runs at full refresh cadence with zero `30 Hz` disturbance.
     3. **Bounded replay (`0.25 m <= posErr <= 30 m`):** rewind `_localSim` / `_localGlobe` to the authoritative pose at `AckInputSequence` and replay buffered unacknowledged inputs (`seq > AckInputSequence`, capped at a bounded substep ceiling per frame so a burst cannot cause a replay spiral). Capture the pose delta `(oldVisualPos - newVisualPos, oldVisualOri * inv(newVisualOri))` into a **visual smoothing offset** applied in `MultiplayerMain.RenderPose.cs` that decays exponentially (`tau = 0.12 s`) in render space — never jumping the cockpit in a single frame.
     4. **Hard snap (`posErr > 30 m`, respawn, or sequence outside buffer):** snap cleanly and reset `RenderPoseTrack` (`BeginTick`/`EndTick`) plus zero the visual offset so extrapolation never overshoots across a teleport.
   - **Legacy server fallback (`AckInputSequence == 0`):** forward-project the server pose by estimated one-way latency (`server.Pos + server.Vel * estOneWayLat`) and apply corrections through the same deadband + render-space visual smoother rather than raw `0.25` backwards physics snaps.
3. **Client network cadence & clock hygiene:**
   - Fix `NetworkClient.SendControls` accumulator to `_sendTimer -= 1.0 / 30.0` (clamped to `<= 2 / 30.0`) so inputs emit at exact `30.0 Hz` (`8` physics ticks/frame) with zero beat drift.
   - Unify all remote interpolation timestamps (`ApplySnapshot`, `UpdateRemote`, `_PhysicsProcess` target evaluation, `UpdateRemotes`) onto `RemotePoseClockSeconds()` (microsecond monotonic clock).
   - Remove per-snapshot `UpdateHud()` from `ApplySnapshot` (rely on the existing `10 Hz` HUD timer plus explicit dirty-flag refreshes on damage/respawn/sortie transitions).
   - Keep `OnWelcome` non-blocking by pacing initial terrain/airfield/OSM warm-up cleanly instead of stalling the main thread for `> 1 s`.

### Pillar 3 — Zero-Stall `GroundClutterRing` (Preserving Full Spec 0135 Density)

Keep Spec 0135's full `MaxGrass = 14,000` density, airfield verge grass, height tapering, and IGN fade while bounding main-thread cost to **`<= 1.0 ms` p99** during low-altitude flight:

1. **Spatial-index airfield culling:** replace the `O(1,036)` linear `IsOnAnyAirfieldHardSurface` loop with an `O(1)` lookup via [ADR-0022](0022-continental-multi-runway-airfields.md) `AirfieldSpatialIndex` (returning the active `AirfieldPlacementSpec` directly from the clear-zone query).
2. **Incremental cell cache + background worker generation:**
   - Partition clutter generation into cached `16 m × 16 m` cell slices keyed by `(gx, gy)` so crossing a `16 m` boundary generates only newly entered rim cells (~`31` cells instead of ~`750` cells, a **~24× work reduction**), and run rim-cell generation off the main thread into a double-buffered `float[]` staging array.
   - Upload completed buffers on the main thread strictly via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances` (never `MultiMesh.Buffer = ...` or `VisibleInstanceCount = ...` property churn).
3. **Per-cell `--globe` tangent basis & reduced height queries:**
   - Compute `globe.SurfaceAt` once per `16 m` cell (angular curvature across `16 m` on WGS84 is `< 0.00014°`, visually identical) instead of `5,500+` full UTM → Geodetic → EGM2008 → ECEF evaluations per rebuild.
   - Estimate local cell slope from cell corner/grid height samples rather than `3× _map.HeightAt` per tuft.

### Pillar 4 — Multiplayer Client Rendering, Online Traffic & GC Parity

Bring `MultiplayerMain` up to the single-player Spec 0038 / 0042 / 0088 frame-pacing standard:

1. **Zero-stall `RenderingServer` MultiMesh updates for online traffic:**
   - Convert `MultiplayerMain.OnlineTraffic.cs` (`_mpOnlineAirMultiMesh`), `GroundVehicleRenderer.cs`, and `TrainRenderer.cs` from per-instance `SetInstanceTransform` / `SetInstanceColor` / `VisibleInstanceCount` to pre-allocated `float[]` buffers uploaded via cached-RID `RenderingServer.MultimeshSetBuffer` + `RenderingServer.MultimeshSetVisibleInstances` (`0 B/frame`, zero Forward+ GPU readback stalls).
   - Replace `O(N)` `FindVehicleIndex` / `FindConsistIndex` scans inside the per-actor proxy loop with `O(1)` `Dictionary<ulong, int>` index maps, and cache per-actor `_ground.HeightAt` until horizontal motion exceeds `>= 4 m` (cutting ~159 per-frame globe terrain lookups to `< 5`/frame).
2. **GC hygiene & once-per-frame visuals in `MultiplayerMain`:**
   - Run `CompactHeapForFlight()`, set `GCSettings.LatencyMode = GCLatencyMode.SustainedLowLatency`, and trigger the `0.5 s` post-load Gen2 sweep after `OnWelcome` / sortie spawn finishes (matching `Main.cs` / `Main.PostLoadCollection.cs`).
   - Move `_viewRange.Tick`, `_clouds.SetOuterRange`, `_terrain.SetWind` (out of `ApplyLocalWeather`), and `StructureObstacleField` `DrainPrewarmed`/`QueuePrewarm` out of `240 Hz` `_PhysicsProcess` into once-per-rendered-frame `_Process`.
   - Size the client `StructureObstacleField` LRU cap for multiplayer remotes, pass `lowestZ` to `QueuePrewarm`, only prewarm nearby low-AGL remotes (`< 15 km` and `< 400 m` AGL), and always queue the local player **last** so remote AI cannot evict the player's cells.

## Alternatives Considered

| Decision | Rejected Alternative | Why Rejected |
| --- | --- | --- |
| Sequence-acknowledged prediction buffer + bounded replay + render-space smoothing | Keep stateless `ReconcileLocal` and merely reduce `blend` from `0.25` to `0.05` | Still continuously pulls local physics backwards against RTT (`6.5 m` lag offset), leaves `0.5 m` runway lattice bounce intact, and diverges during high-G combat maneuvers. |
| Sub-centimetre ECEF residual + `AckInputSequence` for receiver's own pose only (`<= 16 B/snapshot`) | Send full `double` ECEF positions for all 64 players in every snapshot | Adds `+768 B/snapshot` (`+23 KB/s`) at 64 players, exceeding [ADR-0004](0004-networking.md)'s `16 KB/s` target; remote aircraft interpolation does not need sub-centimetre precision. |
| One shared server `GeodeticTerrain` + `AltitudeGatedGroundSurface` (`Mid` above `400 m` AGL) | Keep per-player `GeodeticTerrain` instances and raise `authoritative` capacity from `4` to `24` | Multiplies terrain RAM linearly with player count (`~200 MiB × N`), breaching the `3 GiB` container cap around 12–15 players; shared terrain + altitude gating caps terrain RAM at `<= 250 MiB` for 64 players. |
| Fix terrain LRU thrashing so 20+ AI run at `<= 10 ms` tick | Permanently slash online AI flight counts to `<= 4` | Live server telemetry proved 20 AI ran cleanly at `5.5 ms` before crossing the 5th tile, and even 12 AI collapsed to `38–73 ms` once thrashing began; cutting AI alone cannot fix 4-tile LRU thrashing. |
| Incremental cell-cached / worker-generated `GroundClutterRing` + `AirfieldSpatialIndex` + `RenderingServer.MultimeshSetBuffer` | Disable ground clutter in multiplayer or revert Spec 0135 density back to `3,600` | Breaks SP/MP visual parity and discards Spec 0135 ground photorealism when incremental rim caching + spatial indexing achieves `<= 1.0 ms` at full `14,000` density. |

## Verification & Acceptance Targets

Before marking this architecture complete and deployed, all four verification tiers must pass with measured numbers:

1. **Unit & protocol tests (`dotnet test -c Release`):** deterministic xUnit suites covering `AltitudeGatedGroundSurface`, `OnlineAiScaler` idle reset & hard-overload shedding, `ReportBomberRaidProgress` coalescing, `ClientPredictionBuffer` replay & deadband/smoothing & legacy fallback, sub-centimetre self-pose encode/decode compatibility, and `GroundClutterModel` spatial-index / incremental cell cache (`0 B/tick` steady state).
2. **Full repository & multiplayer gates:** `./tools/run_gates.sh` (all 15 checks green, including `alloc`, `net_smoke_test`, `timing`) plus `./tools/net_globe_smoke_test.sh`, `./tools/net_online_ops_test.sh`, `./tools/net_online_ai_test.sh`, `./tools/net_traffic_test.sh`, `./tools/net_online_campaign_test.sh`, `./tools/net_online_playlist_test.sh`, and `./tools/net_wreck_test.sh`.
3. **Local low-altitude `--globe` multiplayer pacing benchmark** (`normandy-breakout-1944`, `< 270 m` AGL across airfield & Caen with ~150 online traffic actors + 20 AI):
   - `[stream] OSM focus update > 16 ms` stalls: **`236 -> 0`** (`GroundClutterRing` update `<= 1.0 ms` p99).
   - Zero `> 25 ms` flight hitches, `0` Gen2 GC pauses in flight, `0` synchronous obstacle loads, `FrameClockGovernor` stays locked, zero `30 Hz` cockpit/runway reconciliation judder.
4. **Live 2-vCPU dedicated server verification (post-deploy):**
   - `avgTick <= 10 ms` steady-state (strictly `< 16 ms` p99, zero `> 33 ms` tick collapse) with 20+ AI spanning the full Normandy Breakout AO, `lag <= 2.5t`, RSS strictly within `3 GiB` limit, zero `1 Hz` `objectives_sent` spam, and verified smooth live flight on the updated server and rebuilt local client.

## Consequences

- **Server scalability & stability:** One shared server terrain plus altitude-gated `Mid` queries eliminates the `5.5 -> 73.5 ms` tick collapse and bounds server terrain RAM at `<= 250 MiB` regardless of player count.
- **Bandwidth impact:** Adds `<= 16 B/snapshot` (`<= 0.48 KB/s`) per human recipient for `AckInputSequence` and sub-centimetre self-pose precision, staying comfortably inside [ADR-0004](0004-networking.md)'s `16 KB/s` budget while eliminating `30 Hz` lag-pull judder and runway suspension bounce.
- **SP/MP parity:** Both Single-Player and Multiplayer benefit from `<= 1.0 ms` `GroundClutterRing` updates and Forward+-safe `GroundVehicleRenderer` / `TrainRenderer` `RenderingServer` bulk MultiMesh uploads, while `MultiplayerMain` matches Single-Player GC and once-per-frame visual pacing invariants.
- **Implementation scope:** Touches server terrain/AI/network code, engine-free `IronSkies.FlightModel` net/prediction primitives, `GroundClutterRing`, traffic renderers, and `MultiplayerMain`; requires full 15-check gate validation, PR merge to `main`, local client rebuild, and server image redeploy.
