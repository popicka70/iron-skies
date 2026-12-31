using System;
using System.IO;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Deterministic xUnit coverage for ADR-0066 / Spec 0136 across all four pillars:
/// Pillar 1 (AltitudeGatedGroundSurface, OnlineAiScaler hard-overload shedding, ReportBomberRaidProgress coalescing),
/// Pillar 2 (15-byte sub-cm self-reconciliation wire trailer, ClientPredictionBuffer, LocalReconciliationPolicy, RenderPoseErrorSmoother),
/// Pillar 3 (AirfieldSpatialIndex O(1) hard-surface parity, GroundClutterCellCache incremental hits &amp; bilinear/slope math),
/// Pillar 4 (O(1) GroundVehicleSim/TrainConsistSim actor index maps after removals).
/// </summary>
public sealed class OnlineSmoothnessAndReconciliationTests
{
    private sealed class CountingSurface(double value, GroundSurfaceKind kind = GroundSurfaceKind.Tarmac, double? waterSurface = null)
        : IGroundSurface, ISurfaceMaterialQuery, IWaterSurfaceProvider
    {
        public int Calls;

        public double HeightAt(double eastMeters, double northMeters)
        {
            Calls++;
            return value;
        }

        public SurfaceSample SurfaceAt(double eastMeters, double northMeters) => new(kind);

        public bool TryGetWaterSurface(double eastMeters, double northMeters, out double waterSurfaceMeters)
        {
            if (waterSurface.HasValue)
            {
                waterSurfaceMeters = waterSurface.Value;
                return true;
            }
            waterSurfaceMeters = 0.0;
            return false;
        }
    }

    // -------------------------------------------------------------------------
    // Pillar 1: AltitudeGatedGroundSurface, OnlineAiScaler, ReportBomberRaidProgress
    // -------------------------------------------------------------------------

    [Fact]
    public void AltitudeGatedGroundSurface_UsesMidAboveThresholdAndDetailedBelow()
    {
        var mid = new CountingSurface(120.0);
        var fine = new CountingSurface(123.5, GroundSurfaceKind.Concrete, waterSurface: 10.0);
        var gated = new AltitudeGatedGroundSurface(mid, fine, detailThresholdAglMeters: 400.0);

        // Above threshold (1000 - 120 = 880 m > 400 m): never touches fine.
        Assert.Equal(120.0, gated.HeightAtForAltitude(100.0, 200.0, 1000.0));
        Assert.Equal(1, mid.Calls);
        Assert.Equal(0, fine.Calls);

        // Exactly at threshold (520 - 120 = 400 m <= 400 m): falls through to fine.
        Assert.Equal(123.5, gated.HeightAtForAltitude(100.0, 200.0, 520.0));
        Assert.Equal(2, mid.Calls);
        Assert.Equal(1, fine.Calls);

        // Explicit HeightAt (ground spawns, vehicles, impacts): always detailed.
        Assert.Equal(123.5, gated.HeightAt(100.0, 200.0));
        Assert.Equal(2, mid.Calls);
        Assert.Equal(2, fine.Calls);

        // Surface materials and water delegate cleanly to detailed surface.
        Assert.Equal(GroundSurfaceKind.Concrete, gated.SurfaceAt(100.0, 200.0).Kind);
        Assert.True(gated.TryGetWaterSurface(100.0, 200.0, out double ws));
        Assert.Equal(10.0, ws);
    }

    [Fact]
    public void AltitudeGatedGroundSurface_AllocatesZeroBytesSteadyState()
    {
        var mid = new CountingSurface(50.0);
        var fine = new CountingSurface(52.0);
        var gated = new AltitudeGatedGroundSurface(mid, fine);

        double sink = 0.0;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                sink += gated.HeightAtForAltitude(i * 10.0, i * 5.0, 1500.0);
                sink += gated.HeightAtForAltitude(i * 10.0, i * 5.0, 150.0);
            }
        });
        Assert.True(double.IsFinite(sink));
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void OnlineAiScaler_HardOverloadAndZeroHumansShedCleanly()
    {
        // Zero humans -> zero budget across all roles.
        OnlineAiBudget idle = OnlineAiScaler.ComputeBudget(0, 73.0);
        Assert.Equal(0, idle.TotalCombatCap);
        Assert.Equal(0, idle.MaxCapFighters);

        // Normal healthy tick (<= 10 ms) keeps full low-pop budget (12 CAP, 6 bombers, 4 escorts, 2 recon).
        OnlineAiBudget healthy = OnlineAiScaler.ComputeBudget(2, 6.5);
        Assert.Equal(12, healthy.MaxCapFighters);
        Assert.Equal(24, healthy.TotalCombatCap);

        // Hard overload (> 22 ms): CAP=0, escorts=0, bombers<=2, recon<=1.
        OnlineAiBudget hard = OnlineAiScaler.ComputeBudget(2, 24.0);
        Assert.Equal(0, hard.MaxCapFighters);
        Assert.Equal(0, hard.MaxEscortFighters);
        Assert.Equal(2, hard.MaxBomberRaidAircraft);
        Assert.Equal(1, hard.MaxReconAircraft);
        Assert.Equal(3, hard.TotalCombatCap);

        // Severe overload (> 28 ms): sheds down to 0 so server recovers below 33.33 ms.
        OnlineAiBudget severe = OnlineAiScaler.ComputeBudget(2, 31.0);
        Assert.Equal(0, severe.TotalCombatCap);
    }

    [Fact]
    public void ReportBomberRaidProgress_CoalescesSmallStepsAndFiresOnFivePercentOrTerminal()
    {
        OperationDefinition op = LoadNormandyOperation();
        var gen = new OnlineTaskGenerator(op, seedOverride: 0x0066_1234UL);
        // Drain initial task events.
        gen.Tick(0.0);

        uint bomberTaskId = 0;
        var spawns = new OnlineTaskSpawnRequest[16];
        int spawnCount = gen.DrainSpawnRequests(spawns);
        for (int i = 0; i < spawnCount; i++)
        {
            if (spawns[i].SpawnKind == OnlineTaskSpawnKind.BomberRaid)
            {
                bomberTaskId = spawns[i].TaskId;
                break;
            }
        }
        Assert.NotEqual(0u, bomberTaskId);

        // Initial 1% -> 4% updates stay within bucket 0 (0..4%) so TasksUpdated is NOT spammed.
        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 4, 0.01, bombsDelivered: false));
        Assert.Equal(OnlineTaskTickEvents.None, gen.Tick(0.0).Events);

        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 4, 0.04, bombsDelivered: false));
        Assert.Equal(OnlineTaskTickEvents.None, gen.Tick(0.0).Events);

        // Crossing 5% bucket triggers TasksUpdated once.
        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 4, 0.06, bombsDelivered: false));
        Assert.NotEqual(OnlineTaskTickEvents.None, gen.Tick(0.0).Events & OnlineTaskTickEvents.TasksUpdated);

        // Another tiny move inside 5..9% does NOT trigger.
        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 4, 0.08, bombsDelivered: false));
        Assert.Equal(OnlineTaskTickEvents.None, gen.Tick(0.0).Events);

        // Losing a bomber immediately triggers TasksUpdated even within the same 5% bucket.
        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 3, 0.08, bombsDelivered: false));
        Assert.NotEqual(OnlineTaskTickEvents.None, gen.Tick(0.0).Events & OnlineTaskTickEvents.TasksUpdated);

        // Delivering bombs immediately triggers TasksUpdated and completes the task.
        Assert.True(gen.ReportBomberRaidProgress(bomberTaskId, 4, 3, 0.99, bombsDelivered: true));
        Assert.NotEqual(OnlineTaskTickEvents.None, gen.Tick(0.0).Events & OnlineTaskTickEvents.TasksUpdated);
    }

    // -------------------------------------------------------------------------
    // Pillar 2: Sub-cm Reconciliation Wire Trailer, ClientPredictionBuffer, Smoother
    // -------------------------------------------------------------------------

    [Fact]
    public void SelfReconcileTrailer_PreservesSubMillimetreEcefAndBackwardCompatibility()
    {
        Vec3 exactEcef = new(4_182_804.3827, 12_345.1284, 4_796_815.7741);
        Vec3 quantizedAnchor = GlobeNetProtocol.QuantizePosition(exactEcef);
        Vec3 exactAngVel = new(0.1234, -0.4567, 0.0892);
        Vec3 remotePos = quantizedAnchor + new Vec3(400.0, -1.5, 3350.0);

        var snap1 = new NetSnapshot
        {
            Tick = 10,
            SelfId = 1,
            Anchor = quantizedAnchor,
            AckInputSequence = 42,
            HasHighPrecisionSelfPose = true,
            SelfExactPosition = exactEcef,
            SelfExactAngularVelocity = exactAngVel,
            Players =
            [
                new NetPlayerState
                {
                    PlayerId = 1,
                    AircraftType = 0,
                    Health = 1000,
                    Position = quantizedAnchor,
                    Orientation = new Quat(0.5, 0.5, -0.5, 0.5),
                    Velocity = new Vec3(125.3, -12.4, 3.1),
                    AngularVelocity = exactAngVel,
                    Rpm = 2650,
                    Gear = 1.0,
                },
                new NetPlayerState { PlayerId = 2, AircraftType = 1, Health = 900, Position = remotePos },
            ],
        };

        // Overhead is strictly 15 B <= 16 B/snapshot.
        byte[] legacyKey = NetProtocol.EncodeSnapshot(snap1);
        byte[] fullKey = NetProtocol.EncodeSnapshotWithReconciliation(snap1);
        Assert.Equal(NetProtocol.SelfReconcileTrailerSize, fullKey.Length - legacyKey.Length);
        Assert.True(NetProtocol.SelfReconcileTrailerSize <= 16);

        // Legacy decoder still reads extended packet cleanly (forward compatible).
        Assert.True(NetProtocol.TryDecodeSnapshot(fullKey, out NetSnapshot legacyRead));
        Assert.Equal(2, legacyRead.Players.Length);

        // New decoder reads legacy packet cleanly with AckInputSequence == 0.
        Assert.True(NetProtocol.TryDecodeSnapshotWithReconciliation(legacyKey, out NetSnapshot fromLegacy));
        Assert.Equal(0u, fromLegacy.AckInputSequence);
        Assert.False(fromLegacy.HasHighPrecisionSelfPose);

        // Full GlobeNetProtocol keyframe + delta round-trip (including stationary runway MaskPosition == 0!).
        byte[] globeKey = GlobeNetProtocol.Encode(snap1, null, []);
        Assert.True(GlobeNetProtocol.TryUnwrap(globeKey, out byte[] innerKey));
        Assert.True(NetProtocol.TryDecodeSnapshotWithReconciliation(innerKey, out NetSnapshot decoded1));
        Assert.Equal(42u, decoded1.AckInputSequence);
        Assert.True(decoded1.HasHighPrecisionSelfPose);
        Assert.True((decoded1.SelfExactPosition - exactEcef).Length < 0.001);
        Assert.True((decoded1.SelfExactAngularVelocity - exactAngVel).Length < 0.002);

        // Stationary micro-motion on runway (< 0.25 m -> MaskPosition == 0 in delta) still recovers exact sub-mm pose!
        Vec3 exactEcef2 = exactEcef + new Vec3(0.063, -0.041, 0.019);
        Vec3 exactAngVel2 = exactAngVel + new Vec3(0.011, -0.008, 0.004);
        var snap2 = new NetSnapshot
        {
            Tick = 11,
            SelfId = 1,
            Anchor = quantizedAnchor,
            AckInputSequence = 43,
            HasHighPrecisionSelfPose = true,
            SelfExactPosition = exactEcef2,
            SelfExactAngularVelocity = exactAngVel2,
            Players =
            [
                new NetPlayerState
                {
                    PlayerId = 1,
                    AircraftType = 0,
                    Health = 1000,
                    Position = quantizedAnchor,
                    Orientation = new Quat(0.5, 0.5, -0.5, 0.5),
                    Velocity = new Vec3(125.3, -12.4, 3.1),
                    AngularVelocity = exactAngVel2,
                    Rpm = 2650,
                    Gear = 1.0,
                },
                new NetPlayerState { PlayerId = 2, AircraftType = 1, Health = 900, Position = remotePos },
            ],
        };

        byte[] globeDelta = GlobeNetProtocol.Encode(snap2, snap1, []);
        Assert.True(GlobeNetProtocol.TryUnwrap(globeDelta, out byte[] innerDelta));
        Assert.True(NetProtocol.TryDecodeSnapshotDeltaWithReconciliation(innerDelta, decoded1, out NetSnapshot decoded2));
        Assert.Equal(43u, decoded2.AckInputSequence);
        Assert.True(decoded2.HasHighPrecisionSelfPose);
        Assert.True((decoded2.SelfExactPosition - exactEcef2).Length < 0.001);
        Assert.True((decoded2.SelfExactAngularVelocity - exactAngVel2).Length < 0.002);

        // Corrupt trailer magic is rejected.
        innerDelta[^NetProtocol.SelfReconcileTrailerSize] ^= 0xFF;
        Assert.False(NetProtocol.TryDecodeSnapshotDeltaWithReconciliation(innerDelta, decoded1, out _));
    }

    [Fact]
    public void ClientPredictionBuffer_RingWraparoundReplayAndZeroAllocSteadyState()
    {
        var buffer = new ClientPredictionBuffer();
        for (uint seq = 1; seq <= 200; seq++)
        {
            buffer.Record(new PredictedFrameEntry
            {
                Sequence = seq,
                Controls = new Controls(Throttle: 0.7, Fire: true, Release: true),
                SimTick = seq * 8,
                SubSteps = 8,
                Position = new Vec3(seq * 10.0, 0.0, 1000.0),
                Orientation = Quat.Identity,
                SentTimeSeconds = seq / 30.0,
            });
        }

        // Oldest entries outside 128-entry window were overwritten cleanly.
        Assert.False(buffer.TryGet(1, out _));
        Assert.True(buffer.TryGet(195, out PredictedFrameEntry e195));
        Assert.Equal(1950.0, e195.Position.X);

        Span<PredictedFrameEntry> unacked = new PredictedFrameEntry[ClientPredictionBuffer.Capacity];
        int count = buffer.CopyUnacknowledged(195, unacked);
        Assert.Equal(5, count);
        Assert.Equal(196u, unacked[0].Sequence);
        Assert.Equal(200u, unacked[4].Sequence);

        // StripCombatSideEffects strips one-shot weapon triggers before rewind replay.
        Controls e195Controls = e195.Controls;
        Controls stripped = LocalReconciliationPolicy.StripCombatSideEffects(in e195Controls);
        Assert.Equal(0.7, stripped.Throttle);
        Assert.False(stripped.Fire);
        Assert.False(stripped.Release);
        Assert.False(stripped.Jettison);

        // Acknowledge up to 197 leaves 198, 199, 200.
        buffer.AcknowledgeUpTo(197);
        Assert.Equal(3, buffer.Count);
        Assert.False(buffer.TryGet(197, out _));
        Assert.True(buffer.TryGet(198, out _));

        // Zero allocation on steady-state record/ack/copy.
        PredictedFrameEntry[] scratch = new PredictedFrameEntry[ClientPredictionBuffer.Capacity];
        uint nextSeq = 201;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 64; i++)
            {
                uint s = nextSeq++;
                buffer.Record(new PredictedFrameEntry
                {
                    Sequence = s,
                    SubSteps = 8,
                    Position = new Vec3(s, 0.0, 500.0),
                    Orientation = Quat.Identity,
                });
                buffer.CopyUnacknowledged(s - 3, scratch);
                buffer.AcknowledgeUpTo(s - 3);
            }
        });
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void LocalReconciliationPolicy_AndRenderPoseErrorSmoother_VerifyDeadbandReplaySnapAndDecay()
    {
        // Within deadband (< 0.25 m, < 0.5 deg) -> DeadbandIgnore.
        Assert.Equal(ReconciliationAction.DeadbandIgnore, LocalReconciliationPolicy.Evaluate(
            new Vec3(10.0, 20.0, 100.0), Quat.Identity,
            new Vec3(10.10, 20.0, 100.0), Quat.Identity,
            hasAcknowledgedHistory: true, out _, out _));

        // Moderate divergence (2.5 m) with history -> ReplayAndSmooth; without -> LegacySmooth.
        Assert.Equal(ReconciliationAction.ReplayAndSmooth, LocalReconciliationPolicy.Evaluate(
            new Vec3(10.0, 20.0, 100.0), Quat.Identity,
            new Vec3(12.5, 20.0, 100.0), Quat.Identity,
            hasAcknowledgedHistory: true, out _, out _));
        Assert.Equal(ReconciliationAction.LegacySmooth, LocalReconciliationPolicy.Evaluate(
            new Vec3(10.0, 20.0, 100.0), Quat.Identity,
            new Vec3(12.5, 20.0, 100.0), Quat.Identity,
            hasAcknowledgedHistory: false, out _, out _));

        // Large divergence (> 30 m) -> HardSnap.
        Assert.Equal(ReconciliationAction.HardSnap, LocalReconciliationPolicy.Evaluate(
            new Vec3(0.0, 0.0, 100.0), Quat.Identity,
            new Vec3(50.0, 0.0, 100.0), Quat.Identity,
            hasAcknowledgedHistory: true, out _, out _));

        // RenderPoseErrorSmoother preserves exact C0 visual continuity on capture and decays smoothly.
        var smoother = new RenderPoseErrorSmoother();
        Vec3 oldVis = new(100.0, 200.0, 300.0);
        Vec3 newPhys = new(98.0, 200.0, 300.0);
        smoother.CaptureCorrection(oldVis, Quat.Identity, newPhys, Quat.Identity);
        smoother.Apply(newPhys, Quat.Identity, out Vec3 immediateVis, out _);
        Assert.True((immediateVis - oldVis).Length < 1e-9);

        // After 1 * tau (0.12 s), offset shrinks by e^-1 (~0.368).
        smoother.Decay(LocalReconciliationPolicy.SmoothingTauSeconds);
        Assert.InRange(smoother.PositionOffset.X, 2.0 * 0.35, 2.0 * 0.39);

        // After 2.5 s, decays cleanly to exact zero.
        for (int i = 0; i < 150; i++) smoother.Decay(1.0 / 60.0);
        Assert.False(smoother.HasActiveOffset);
        Assert.Equal(Vec3.Zero, smoother.PositionOffset);
    }

    // -------------------------------------------------------------------------
    // Pillar 3: AirfieldSpatialIndex O(1) Hard Surface & GroundClutterCellCache
    // -------------------------------------------------------------------------

    [Fact]
    public void AirfieldSpatialIndex_IsOnAnyAirfieldHardSurface_MatchesLinearScanZeroAlloc()
    {
        AirfieldPlacementSpec af = AirfieldCatalog.DefaultNormandyPlacement;
        var index = new AirfieldSpatialIndex([af]);
        double halfL = af.LengthMeters * 0.5;
        double alongSpawn = AirfieldPlacementSpec.SpawnAlongMeters - halfL;

        double rwyE = af.CenterEast + af.FwdE * alongSpawn;
        double rwyN = af.CenterNorth + af.FwdN * alongSpawn;
        double vergeE = rwyE + af.RightE * 42.0;
        double vergeN = rwyN + af.RightN * 42.0;
        double farE = af.CenterEast + 50_000.0;
        double farN = af.CenterNorth + 50_000.0;

        Assert.True(index.IsOnAnyAirfieldHardSurface(rwyE, rwyN));
        Assert.False(index.IsOnAnyAirfieldHardSurface(vergeE, vergeN));
        Assert.False(index.IsOnAnyAirfieldHardSurface(farE, farN));
        Assert.True(index.TryFindClearZoneAirfieldIndex(vergeE, vergeN, 24.0, out int foundIdx));
        Assert.Equal(0, foundIdx);

        bool acc = false;
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                acc ^= index.IsOnAnyAirfieldHardSurface(rwyE, rwyN);
                acc ^= index.IsOnAnyAirfieldHardSurface(vergeE, vergeN);
            }
        });
        Assert.Equal(0L, bytes);
    }

    [Fact]
    public void GroundClutterCellCache_SingleCellStepReusesOver93PercentOfRingZeroAlloc()
    {
        var cache = new GroundClutterCellCache();
        const int r = GroundClutterModel.GridRadiusCells;
        const double grid = GroundClutterModel.GridSizeMeters;
        const double outerSq = (GroundClutterModel.RingRadiusMeters + 16.0) * (GroundClutterModel.RingRadiusMeters + 16.0);

        void SweepRing(int cx, int cy)
        {
            double focusE = cx * grid + grid * 0.5;
            double focusN = cy * grid + grid * 0.5;
            for (int dy = -r; dy <= r; dy++)
            for (int dx = -r; dx <= r; dx++)
            {
                int gx = cx + dx, gy = cy + dy;
                double ce = gx * grid + grid * 0.5;
                double cn = gy * grid + grid * 0.5;
                double de = ce - focusE, dn = cn - focusN;
                if (de * de + dn * dn > outerSq) continue;
                if (!cache.TryGetCell(gx, gy, revision: 1, out int slot))
                {
                    cache.CommitCell(slot, gx, gy, revision: 1, isWaterCell: false,
                        inForest: false, inAirfieldClear: false, ce, cn, itemCount: 5);
                }
            }
        }

        // First ring populates all cells.
        SweepRing(100, -50);
        cache.ResetStats();

        // Crossing 16 m (+1 cell in X) should hit > 93% of cells (only ~31 rim misses vs ~750 total).
        SweepRing(101, -50);
        long total = cache.HitCount + cache.MissCount;
        double hitRate = (double)cache.HitCount / total;
        Assert.True(hitRate > 0.93, $"Expected > 93% cache hit rate on 1-cell step, got {hitRate:P1} ({cache.HitCount}/{total}, misses={cache.MissCount})");
        Assert.InRange(cache.MissCount, 25, 40);

        // Zero allocations across repeated boundary crossings.
        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int step = 0; step < 8; step++) SweepRing(102 + step, -50);
        });
        Assert.Equal(0L, bytes);

        // Corner slope & bilinear height math sanity.
        Assert.Equal(15.0, GroundClutterCellCache.BilinearHeight(10.0, 20.0, 10.0, 20.0, 0.5, 0.5), 6);
        double slope45 = GroundClutterCellCache.EstimateCellSlopeSin(0.0, 16.0, 0.0, 16.0, 16.0);
        Assert.InRange(slope45, 0.706, 0.708);
    }

    // -------------------------------------------------------------------------
    // Pillar 4: O(1) Actor Index Maps in GroundVehicleSim and TrainConsistSim
    // -------------------------------------------------------------------------

    [Fact]
    public void GroundVehicleSim_AndTrainConsistSim_MaintainConsistentIndexMapAfterRemovals()
    {
        GroundVehicleCatalog roadCatalog = GroundVehicleCatalog.LoadFromFile(
            Path.Combine(RepoRoot(), "game", "assets", "vehicles", "ground_vehicles.json"));
        string roadId = roadCatalog.GetAt(0).Id;
        var roadSim = new GroundVehicleSim(roadCatalog, Array.Empty<RoadEdgeSpan>(), maxVehicles: 32);

        roadSim.SpawnParked(1001UL, roadId, 0.0, 0.0, 0.0, FlatGround.Instance);
        roadSim.SpawnParked(1002UL, roadId, 20.0, 0.0, 0.0, FlatGround.Instance);
        roadSim.SpawnParked(1003UL, roadId, 40.0, 0.0, 0.0, FlatGround.Instance);
        Assert.Equal(0, roadSim.FindVehicleIndex(1001UL));
        Assert.Equal(1, roadSim.FindVehicleIndex(1002UL));
        Assert.Equal(2, roadSim.FindVehicleIndex(1003UL));

        // Remove middle vehicle -> indices shift cleanly.
        Assert.True(roadSim.RemoveVehicle(1002UL));
        Assert.Equal(-1, roadSim.FindVehicleIndex(1002UL));
        Assert.Equal(0, roadSim.FindVehicleIndex(1001UL));
        Assert.Equal(1, roadSim.FindVehicleIndex(1003UL));

        GroundVehicleCatalog trainCatalog = GroundVehicleCatalog.LoadFromFile(
            Path.Combine(RepoRoot(), "game", "assets", "vehicles", "trains.json"));
        string locoId = trainCatalog.GetAt(0).Id;
        string carId = trainCatalog.Count > 1 ? trainCatalog.GetAt(1).Id : locoId;
        var railGraph = new RailNetworkGraph(new RailNetworkData
        {
            Nodes = [new RailNode(1UL, 0, 0, RailNodeKind.Endpoint, 1, 1435), new RailNode(2UL, 500, 0, RailNodeKind.Endpoint, 1, 1435)],
            Edges = [new RailEdge(1UL, 0, 1, 0, 2, RailTrackClass.MainlineSingle, RailEdgeFlags.None, 1435, 0, 500, 500)],
            VertexEastM = [0.0, 500.0], VertexNorthM = [0.0, 0.0], Yards = Array.Empty<RailYardRecord>(),
            CsrOffsets = [0u, 1u, 2u], CsrEdgeRefs = [new RailCsrEdgeRef(0, 1), new RailCsrEdgeRef(0, 0)],
            SourcePinFingerprint = 0UL,
        });
        var trainSim = new TrainConsistSim(trainCatalog, railGraph, maxConsists: 8);
        int t0 = trainSim.SpawnConsist(10u, [0], [locoId, carId], 50.0, 5.0, FlatGround.Instance);
        int t1 = trainSim.SpawnConsist(20u, [0], [locoId, carId], 150.0, 5.0, FlatGround.Instance);
        trainSim.SetConsistActorId(t0, 50010UL);
        trainSim.SetConsistActorId(t1, 50020UL);
        Assert.Equal(0, trainSim.FindConsistIndex(50010UL));
        Assert.Equal(1, trainSim.FindConsistIndex(50020UL));

        Assert.True(trainSim.RemoveConsist(50010UL));
        Assert.Equal(-1, trainSim.FindConsistIndex(50010UL));
        Assert.Equal(0, trainSim.FindConsistIndex(50020UL));
    }

    // -------------------------------------------------------------------------
    // Online Ops Fuel/CG Parity, Pre-Input Handshake & Engine RPM Sync
    // -------------------------------------------------------------------------

    [Fact]
    public void OnlineOpsInitialFuelAndMass_EliminatesP47DAndFleetPitchSawtooth()
    {
        // Regression test for owner-reported online P-47D rapid nose-up / nose-down pitch
        // oscillation: Online Ops Ready Room defaults to 80% fuel (and allows 30%..100%),
        // shifting P-47D-25's CG +5.1 cm forward via its -2.5 m aft auxiliary tank. Hardcoding
        // 100% fuel on the client caused ~2.2 Hz 0.5° pitch-replay sawtooth oscillations.
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftDefinition p47 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "p47d-25"));
        const double dt = 1.0 / 240.0;
        var cruise = new Controls(Throttle: 0.75, GearDown: 0.0, Radiator: 0.5, Mixture: 0.9);

        foreach (double fuelFraction in new[] { 0.80, 0.50 })
        {
            AircraftState serverState = AircraftState.CreateAirborne(p47, 1500.0, 130.0);
            serverState.FuelKg = p47.FuelMassKg * fuelFraction;
            serverState.MassKg = p47.ZeroFuelMassKg + serverState.FuelKg;
            var serverSim = new AircraftSimulator(p47, serverState);

            // Fixed client: resolves initial fuel and mass identically to Online Ops server.
            LocalReconciliationPolicy.ResolveInitialFuelAndMass(
                p47, isOnlineOpsSession: true, fuelFraction, out double fixedFuelKg, out double fixedMassKg);
            AircraftState fixedState = AircraftState.CreateAirborne(p47, 1500.0, 130.0);
            fixedState.FuelKg = fixedFuelKg;
            fixedState.MassKg = fixedMassKg;
            var fixedClient = new AircraftSimulator(p47, fixedState);

            // Control (old buggy client): hardcoded 100% fuel despite server's partial fuel load.
            AircraftState buggyState = AircraftState.CreateAirborne(p47, 1500.0, 130.0);
            var buggyClient = new AircraftSimulator(p47, buggyState);

            int fixedReplays = 0;
            int buggyReplays = 0;
            double maxFixedAngDeg = 0.0;
            for (int tick = 0; tick < 150; tick++) // 5 seconds @ 30 Hz
            {
                for (int s = 0; s < 8; s++)
                {
                    serverSim.Step(cruise, dt);
                    fixedClient.Step(cruise, dt);
                    buggyClient.Step(cruise, dt);
                }

                ReconciliationAction fixedAct = LocalReconciliationPolicy.Evaluate(
                    fixedClient.State.Position, fixedClient.State.Orientation,
                    serverSim.State.Position, serverSim.State.Orientation,
                    hasAcknowledgedHistory: true, out _, out double fixedAngRad);
                maxFixedAngDeg = System.Math.Max(maxFixedAngDeg, fixedAngRad * (180.0 / System.Math.PI));
                if (fixedAct != ReconciliationAction.DeadbandIgnore)
                {
                    fixedReplays++;
                }

                ReconciliationAction buggyAct = LocalReconciliationPolicy.Evaluate(
                    buggyClient.State.Position, buggyClient.State.Orientation,
                    serverSim.State.Position, serverSim.State.Orientation,
                    hasAcknowledgedHistory: true, out _, out _);
                if (buggyAct != ReconciliationAction.DeadbandIgnore)
                {
                    buggyReplays++;
                    // Simulate client replay snapping physics pose back to server while keeping 100% fuel.
                    buggyClient.State.Position = serverSim.State.Position;
                    buggyClient.State.VelocityEnu = serverSim.State.VelocityEnu;
                    buggyClient.State.Orientation = serverSim.State.Orientation;
                    buggyClient.State.AngularVelocityBody = serverSim.State.AngularVelocityBody;
                }
            }

            // Old state MUST fail: mismatched fuel produces continuous pitch-oscillation replays.
            Assert.True(buggyReplays >= 4,
                $"Expected >= 4 pitch-sawtooth replays on old 100%-fuel client at {fuelFraction:P0} server fuel, got {buggyReplays}.");
            // Fixed state MUST have zero replays and near-zero angle divergence.
            Assert.Equal(0, fixedReplays);
            Assert.True(maxFixedAngDeg < 1e-4, $"Expected < 1e-4 deg drift at {fuelFraction:P0} fuel, got {maxFixedAngDeg:F6} deg.");
        }

        // Fleet-wide check across every installed aircraft: Online Ops fuel clamps cleanly and
        // non-OnlineOps keeps full fuel.
        foreach (string dir in Directory.GetDirectories(aircraftRoot))
        {
            if (!File.Exists(Path.Combine(dir, "aircraft.json"))) continue;
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(dir);
            LocalReconciliationPolicy.ResolveInitialFuelAndMass(
                def, isOnlineOpsSession: true, 0.80, out double f80, out double m80);
            Assert.Equal(def.FuelMassKg * 0.80, f80, 9);
            Assert.Equal(def.ZeroFuelMassKg + f80, m80, 9);

            LocalReconciliationPolicy.ResolveInitialFuelAndMass(
                def, isOnlineOpsSession: true, 0.05, out double fMin, out _);
            Assert.Equal(def.FuelMassKg * OnlineMissionDirector.MinFuelFraction, fMin, 9);

            LocalReconciliationPolicy.ResolveInitialFuelAndMass(
                def, isOnlineOpsSession: true, double.NaN, out double fNan, out _);
            Assert.Equal(def.FuelMassKg, fNan, 9);

            LocalReconciliationPolicy.ResolveInitialFuelAndMass(
                def, isOnlineOpsSession: false, 0.50, out double fLegacy, out double mLegacy);
            Assert.Equal(def.FuelMassKg, fLegacy, 9);
            Assert.Equal(def.MassKg, mLegacy, 9);
        }
    }

    [Fact]
    public void ClassifyPreInputSnapshot_DistinguishesModernWarmupFromLegacyServer()
    {
        // Modern server before client sent any input -> adopt pose directly (no LegacySmooth storm).
        Assert.Equal(PreInputReconciliationAction.AdoptAuthoritativePose,
            LocalReconciliationPolicy.ClassifyPreInputSnapshot(
                ackInputSequence: 0, hasHighPrecisionSelfPose: true,
                lastProcessedAckSequence: 0, bufferedPredictionCount: 0));

        // Modern server while seq=1..N are in flight -> wait for first ack (no backward LegacySmooth blend).
        Assert.Equal(PreInputReconciliationAction.WaitForFirstAck,
            LocalReconciliationPolicy.ClassifyPreInputSnapshot(
                ackInputSequence: 0, hasHighPrecisionSelfPose: true,
                lastProcessedAckSequence: 0, bufferedPredictionCount: 3));

        // Genuine legacy server (no trailer) -> Normal (retains LegacySmooth fallback).
        Assert.Equal(PreInputReconciliationAction.Normal,
            LocalReconciliationPolicy.ClassifyPreInputSnapshot(
                ackInputSequence: 0, hasHighPrecisionSelfPose: false,
                lastProcessedAckSequence: 0, bufferedPredictionCount: 0));

        // Once acknowledged sequences arrive -> Normal.
        Assert.Equal(PreInputReconciliationAction.Normal,
            LocalReconciliationPolicy.ClassifyPreInputSnapshot(
                ackInputSequence: 1, hasHighPrecisionSelfPose: true,
                lastProcessedAckSequence: 0, bufferedPredictionCount: 2));
        Assert.Equal(PreInputReconciliationAction.Normal,
            LocalReconciliationPolicy.ClassifyPreInputSnapshot(
                ackInputSequence: 0, hasHighPrecisionSelfPose: true,
                lastProcessedAckSequence: 5, bufferedPredictionCount: 0));
    }

    [Fact]
    public void SyncNetworkEngineRpm_AlignsPistonAndJetZeroAlloc()
    {
        string aircraftRoot = Path.Combine(AppContext.BaseDirectory, "aircraft");
        AircraftDefinition p47 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "p47d-25"));
        var p47Sim = new AircraftSimulator(p47, AircraftState.CreateAirborne(p47, 1500.0, 125.0));
        p47Sim.SyncNetworkEngineRpm(2450.0);
        Assert.Equal(2450.0, p47Sim.EngineRpm, 6);
        p47Sim.SyncNetworkEngineRpm(double.NaN);
        Assert.Equal(2450.0, p47Sim.EngineRpm, 6);

        AircraftDefinition me262 = AircraftLoader.LoadFromDirectory(Path.Combine(aircraftRoot, "me262-a1a"));
        var jetSim = new AircraftSimulator(me262, AircraftState.CreateAirborne(me262, 2000.0, 175.0));
        double[] perEngine = [8100.0, 7900.0];
        jetSim.SyncNetworkEngineRpm(8000.0, perEngine);
        Assert.Equal(8100.0, jetSim.EngineRpmAt(0), 6);
        Assert.Equal(7900.0, jetSim.EngineRpmAt(1), 6);

        long bytes = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 64; i++)
            {
                p47Sim.SyncNetworkEngineRpm(2400.0);
                jetSim.SyncNetworkEngineRpm(8000.0, perEngine);
            }
        });
        Assert.Equal(0L, bytes);
    }

    private static OperationDefinition LoadNormandyOperation()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "online_operations", "normandy-breakout-1944.json");
        return OperationDefinition.Parse(File.ReadAllText(path));
    }

    private static string RepoRoot()
    {
        string dir = AppContext.BaseDirectory;
        for (int i = 0; i < 8; i++)
        {
            if (File.Exists(Path.Combine(dir, "AGENTS.md"))) return dir;
            dir = Path.GetDirectoryName(dir) ?? dir;
        }
        throw new DirectoryNotFoundException("Could not locate Iron Skies repo root.");
    }
}
