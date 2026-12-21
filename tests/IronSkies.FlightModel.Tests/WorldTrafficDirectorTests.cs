using System.Diagnostics;
using System.Runtime.InteropServices;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class WorldTrafficDirectorTests
{
    private static string RepoRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "AGENTS.md")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return dir!.FullName;
    }

    [Fact]
    public void TrafficActorRecord_IsExactly64Bytes()
    {
        Assert.Equal(64, Marshal.SizeOf<TrafficActorRecord>());
    }

    [Fact]
    public void Director_PromotesHysteresisDemotesWithWriteBackAndPermanentDeath()
    {
        var director = new WorldTrafficDirector(
            sessionSeed: 42UL,
            new MissionDate(1944, 6, 6),
            TrafficDensityPreset.Medium,
            maxActors: 64,
            tickRateHz: 10);

        var rec = new TrafficActorRecord
        {
            ActorId = 1001UL,
            RouteId = 1u,
            EastMeters = 50_000.0,
            NorthMeters = 0.0,
            SpeedCmS = 0,
            AliveMask = 0x00FF,
            DamageSummary = 0,
            Domain = TrafficDomain.Road,
            Faction = TrafficFaction.Axis,
        };
        rec.SetCargoKind(TrafficCargoKind.Fuel);
        int idx = director.RegisterActor(in rec);
        Assert.Equal(TrafficCargoKind.Fuel, director.GetActor(idx).CargoKind);

        TrafficPlayerFocus[] farPlayer = [new(0, 0, 1000)];
        director.Tick(1, 0.1, farPlayer);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(idx).Tier);

        // Move into Tier 1 (30 km).
        TrafficPlayerFocus[] midPlayer = [new(20_000, 0, 1000)];
        director.Tick(2, 0.1, midPlayer);
        Assert.Equal(TrafficTier.Tier1, director.GetActor(idx).Tier);

        // Move into Tier 0 (14 km <= 15 km).
        TrafficPlayerFocus[] nearPlayer = [new(36_000, 0, 1000)];
        director.Tick(3, 0.1, nearPlayer);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(idx).Tier);
        Assert.Equal(1, director.ActiveTier0Road);

        // Damage actor and mark combat at tick 10.
        Assert.True(director.WriteBackActorState(1001UL, aliveMask: 0x003F, damageSummary: 77, simTick: 10, inCombat: true));

        // Leave to 17 km (inside +3 km hysteresis -> MUST stay promoted!).
        TrafficPlayerFocus[] hystPlayer = [new(33_000, 0, 1000)];
        director.Tick(11, 0.1, hystPlayer);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(idx).Tier);

        // Clear active combat flag and jump beyond 18 km, but < 30 s since tick 10 -> MUST stay Tier 0!
        Assert.True(director.WriteBackActorState(1001UL, aliveMask: 0x003F, damageSummary: 77, simTick: 10, inCombat: false));
        TrafficPlayerFocus[] exitPlayer = [new(25_000, 0, 1000)];
        director.Tick(200, 0.1, exitPlayer); // 19 s < 30 s
        Assert.Equal(TrafficTier.Tier0, director.GetActor(idx).Tier);

        // At tick 310 (30 s elapsed combat-free): demotes cleanly and keeps surviving masks!
        director.Tick(310, 0.1, exitPlayer);
        Assert.Equal(TrafficTier.Tier1, director.GetActor(idx).Tier);
        Assert.Equal(0, director.ActiveTier0Road);
        Assert.Equal((ushort)0x003F, director.GetActor(idx).AliveMask);
        Assert.Equal((ushort)77, director.GetActor(idx).DamageSummary);

        // Permanent death never promotes again even when player sits on top of actor.
        Assert.True(director.MarkActorDead(1001UL, simTick: 320));
        director.Tick(321, 0.1, nearPlayer);
        Assert.True(director.GetActor(idx).IsDead);
        Assert.Equal(0, director.ActiveTier0Road);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(idx).Tier);
    }

    [Theory]
    [InlineData(TrafficDensityPreset.Off, 0, 0, 0, 0)]
    [InlineData(TrafficDensityPreset.Low, 24, 96, 4, 16)]
    [InlineData(TrafficDensityPreset.Medium, 48, 192, 8, 32)]
    [InlineData(TrafficDensityPreset.High, 72, 320, 12, 48)]
    public void Director_EnforcesExactDensityPoolCaps(
        TrafficDensityPreset preset,
        int airCap,
        int roadCap,
        int trainCap,
        int seaCap)
    {
        var director = new WorldTrafficDirector(7UL, new MissionDate(1944, 6, 6), preset, maxActors: 1024);
        ulong nextId = 1UL;
        void AddMany(TrafficDomain domain, int count)
        {
            for (int i = 0; i < count; i++)
            {
                director.RegisterActor(new TrafficActorRecord
                {
                    ActorId = nextId++,
                    EastMeters = i * 5.0,
                    NorthMeters = 0.0,
                    Domain = domain,
                    AliveMask = 1,
                });
            }
        }

        AddMany(TrafficDomain.Air, 90);
        AddMany(TrafficDomain.Road, 360);
        AddMany(TrafficDomain.Rail, 20);
        AddMany(TrafficDomain.Sea, 60);

        TrafficPlayerFocus[] player = [new(0, 0, 1000)];
        director.Tick(1, 0.1, player);

        Assert.Equal(airCap, director.ActiveTier0Air);
        Assert.Equal(roadCap, director.ActiveTier0Road);
        Assert.Equal(trainCap, director.ActiveTier0Rail);
        Assert.Equal(seaCap, director.ActiveTier0Sea);
    }

    [Fact]
    public void FrontlineCatalog_ResolvesHistoricalFactionsZeroAlloc()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "traffic", "frontlines.json");
        FrontlineCatalog catalog = FrontlineCatalog.Load(path);
        Assert.Equal(22, catalog.SnapshotCount);

        // Paris: Allies (1940-Q1) -> Axis (1940-Q3) -> Allies (1944-Q3)
        Assert.Equal(TrafficFaction.Allies, catalog.ResolveFaction(new MissionDate(1940, 2, 1), 2.35, 48.85));
        Assert.Equal(TrafficFaction.Axis, catalog.ResolveFaction(new MissionDate(1940, 8, 15), 2.35, 48.85));
        Assert.Equal(TrafficFaction.Allies, catalog.ResolveFaction(new MissionDate(1944, 9, 1), 2.35, 48.85));

        // El Alamein / Egypt stays Allies; Berlin 1944 Axis; Moscow East Soviet.
        Assert.Equal(TrafficFaction.Axis, catalog.ResolveFaction(new MissionDate(1944, 6, 6), 13.4, 52.5));
        Assert.Equal(TrafficFaction.Soviet, catalog.ResolveFaction(new MissionDate(1944, 6, 6), 37.6, 55.7));
        Assert.Equal(TrafficFaction.Allies, catalog.ResolveFaction(new MissionDate(1942, 11, 1), 29.0, 30.8));

        var d = new MissionDate(1944, 6, 6);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 5_000; i++)
            {
                _ = catalog.ResolveFaction(d, 2.35, 48.85);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void RoadNetworkGraph_RoundTripsIsrdAndHaltsOnCollapsedBridge()
    {
        var bridgeLine = new StructureCell.Line
        {
            Kind = StructureCell.LineKind.Primary,
            Bridge = StructureCell.Bridge.StoneArch,
            Flags = 0,
            Width = 7.5f,
            Points = [500.0f, 0.0f, 620.0f, 0.0f],
        };
        ulong bridgeId = BridgeGeometry.ComputeCellBridgeId(0, 0, bridgeLine);

        RoadNode[] nodes =
        [
            new(1UL, 0.0, 0.0, 0),
            new(2UL, 500.0, 0.0, 1),
            new(3UL, 620.0, 0.0, 1),
        ];
        RoadEdge[] edges =
        [
            new(10UL, 0, 1, 500_000, 0, 2, 750, RoadClass.Primary, RoadEdgeFlags.None, 0UL),
            new(11UL, 1, 2, 120_000, 2, 2, 750, RoadClass.Primary, RoadEdgeFlags.Bridge, bridgeId),
        ];
        RoadVertex[] verts =
        [
            new(0.0, 0.0), new(500.0, 0.0),
            new(500.0, 0.0), new(620.0, 0.0),
        ];

        var graph = new RoadNetworkGraph(nodes, edges, verts);
        byte[] compressed = graph.ToBinary(compress: true);
        byte[] raw = graph.ToBinary(compress: false);
        Assert.Equal(2, RoadNetworkGraph.FromBinary(compressed).EdgeCount);
        RoadNetworkGraph loaded = RoadNetworkGraph.FromBinary(raw);
        Assert.True(loaded.IsEdgePassable(1));
        Assert.Equal(1, loaded.SetBridgeCollapsed(bridgeId, collapsed: true));
        Assert.False(loaded.IsEdgePassable(1));

        // Verify road convoy halts on collapsed bridge edge.
        var director = new WorldTrafficDirector(1UL, new MissionDate(1944, 6, 6), TrafficDensityPreset.Low, roadGraph: loaded);
        int idx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 77UL,
            RouteId = 1u,
            ProgressMeters = 20.0,
            EastMeters = 520.0,
            NorthMeters = 0.0,
            SpeedCmS = 1500,
            Domain = TrafficDomain.Road,
            AliveMask = 1,
        });
        TrafficPlayerFocus[] player = [new(520.0, 0.0, 100.0)];
        director.Tick(1, 1.0, player);
        Assert.Equal(20.0, director.GetActor(idx).ProgressMeters, 6);

        // Cross-language check: load ISRD v1 generated by Python build_road_network.py!
        string tempFile = Path.Combine(Path.GetTempPath(), $"isrd_interop_{Guid.NewGuid():N}.isrd");
        try
        {
            string script = Path.Combine(RepoRoot(), "tools", "mapgen", "build_road_network.py");
            var psi = new ProcessStartInfo("python3")
            {
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            psi.ArgumentList.Add(script);
            psi.ArgumentList.Add("--self-test");
            psi.ArgumentList.Add("--output");
            psi.ArgumentList.Add(tempFile);
            using Process proc = Process.Start(psi)!;
            proc.WaitForExit();
            Assert.Equal(0, proc.ExitCode);

            RoadNetworkGraph fromPy = RoadNetworkGraph.LoadFromFile(tempFile);
            Assert.Equal(3, fromPy.EdgeCount);
            Assert.Equal(bridgeId, fromPy.GetEdge(1).BridgeStructureId);
        }
        finally
        {
            if (File.Exists(tempFile)) File.Delete(tempFile);
        }
    }

    [Fact]
    public void MaritimeLaneCatalog_LoadsJsonAndRoundTripsIsmlV1()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "traffic", "maritime_lanes.json");
        MaritimeLaneCatalog catalog = MaritimeLaneCatalog.LoadJson(path);
        Assert.True(catalog.LaneCount >= 10);

        byte[] binary = catalog.ToBinary();
        MaritimeLaneCatalog roundTrip = MaritimeLaneCatalog.FromBinary(binary);
        Assert.Equal(catalog.LaneCount, roundTrip.LaneCount);
        Assert.Equal(catalog.WaypointCount, roundTrip.WaypointCount);
        Assert.True(roundTrip.IsLaneActive(0, new MissionDate(1944, 6, 6)));

        roundTrip.SampleLane(0, 50_000.0, out double e, out double n, out double course, out double speed);
        Assert.True(double.IsFinite(e) && double.IsFinite(n) && double.IsFinite(course) && speed > 0.0);
    }

    [Fact]
    public void Director_IsDeterministicAndZeroAlloc()
    {
        WorldTrafficDirector CreatePopulated()
        {
            var d = new WorldTrafficDirector(999UL, new MissionDate(1944, 6, 6), TrafficDensityPreset.Medium, maxActors: 256);
            for (int i = 0; i < 120; i++)
            {
                d.RegisterActor(new TrafficActorRecord
                {
                    ActorId = (ulong)(i + 1),
                    EastMeters = i * 500.0,
                    NorthMeters = (i % 7) * 400.0,
                    SpeedCmS = 2500,
                    Domain = (TrafficDomain)(i % 4),
                    AliveMask = 1,
                });
            }

            return d;
        }

        WorldTrafficDirector a = CreatePopulated();
        WorldTrafficDirector b = CreatePopulated();
        TrafficPlayerFocus[] players = [new(15_000, 1_000, 2_000)];
        for (uint t = 1; t <= 100; t++)
        {
            a.Tick(t, 0.1, players);
            b.Tick(t, 0.1, players);
        }

        for (int i = 0; i < a.ActorCount; i++)
        {
            Assert.Equal(a.GetActor(i), b.GetActor(i));
        }

        WorldTrafficDirector perf = CreatePopulated();
        for (uint t = 1; t <= 20; t++) perf.Tick(t, 0.1, players);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (uint t = 21; t <= 1_020; t++)
            {
                perf.Tick(t, 0.1, players);
            }
        });
        Assert.Equal(0, alloc);
    }
}
