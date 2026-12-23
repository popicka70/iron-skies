using System.Diagnostics;
using System.Runtime.InteropServices;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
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
        Assert.True(catalog.LaneCount >= 26);
        Assert.True(catalog.GetLaneVesselCount(0) >= 6);
        Assert.NotEmpty(catalog.GetLaneVesselIds(0));
        Assert.False(catalog.IsLaneLooping(0));

        int merchantConvoyCount = 0;
        bool sawNewMerchant = false;
        for (int i = 0; i < catalog.LaneCount; i++)
        {
            if (catalog.GetLane(i).Kind == MaritimeLaneKind.CoastalConvoy && catalog.GetLaneVesselCount(i) >= 6)
            {
                merchantConvoyCount++;
                string[] ids = catalog.GetLaneVesselIds(i);
                if (Array.IndexOf(ids, "merchant-coaster-hh") >= 0 && Array.IndexOf(ids, "freighter") >= 0)
                {
                    sawNewMerchant = true;
                }
            }
        }

        Assert.True(merchantConvoyCount >= 6, $"Expected >= 6 enriched CoastalConvoy lanes, got {merchantConvoyCount}");
        Assert.True(sawNewMerchant);

        catalog.SampleLanePosition(0, 50_000.0, reverse: false, out double fe, out double fn, out double fCourse, out double fSpeed);
        catalog.SampleLanePosition(0, 50_000.0, reverse: true, out double re, out double rn, out double rCourse, out double rSpeed);
        Assert.Equal(fe, re, 1e-6);
        Assert.Equal(fn, rn, 1e-6);
        Assert.Equal(fSpeed, rSpeed, 1e-6);
        double courseDiff = DeterministicMath.Abs(fCourse - rCourse);
        if (courseDiff > DeterministicMath.Pi) courseDiff = DeterministicMath.TwoPi - courseDiff;
        Assert.InRange(courseDiff, DeterministicMath.Pi - 1e-6, DeterministicMath.Pi + 1e-6);

        byte[] binary = catalog.ToBinary();
        MaritimeLaneCatalog roundTrip = MaritimeLaneCatalog.FromBinary(binary);
        Assert.Equal(catalog.LaneCount, roundTrip.LaneCount);
        Assert.Equal(catalog.WaypointCount, roundTrip.WaypointCount);
        Assert.True(roundTrip.IsLaneActive(0, new MissionDate(1944, 6, 6)));

        roundTrip.SampleLane(0, 50_000.0, out double e, out double n, out double course, out double speed);
        Assert.True(double.IsFinite(e) && double.IsFinite(n) && double.IsFinite(course) && speed > 0.0);
    }

    [Fact]
    public void MaritimeBerthCatalog_LoadsBerthsValidatesVesselsAndDateFiltering()
    {
        string berthsPath = Path.Combine(RepoRoot(), "game", "assets", "traffic", "maritime_berths.json");
        string vesselsPath = Path.Combine(RepoRoot(), "game", "assets", "vehicles", "vessels.json");
        MaritimeBerthCatalog berths = MaritimeBerthCatalog.LoadJson(berthsPath);
        MaritimeVesselCatalog vessels = MaritimeVesselCatalog.LoadFromFile(vesselsPath);
        Assert.Equal(0, MaritimeBerthCatalog.Empty.Count);
        Assert.True(berths.Count >= 250, $"Expected >= 250 continental berths, got {berths.Count}");

        var dDay = new MissionDate(1944, 6, 6);
        var postVe = new MissionDate(1945, 6, 1);
        int activeDDay = 0;
        bool sawAxisInactivePostVe = false;
        var seenVesselTypes = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < berths.Count; i++)
        {
            ref readonly MaritimeBerth b = ref berths.GetBerth(i);
            Assert.True(vessels.TryGetById(b.VesselId, out _), $"Unknown berth vessel '{b.VesselId}'");
            seenVesselTypes.Add(b.VesselId);
            if (berths.IsBerthActive(i, dDay)) activeDDay++;
            if (b.Faction == TrafficFaction.Axis && !berths.IsBerthActive(i, postVe)) sawAxisInactivePostVe = true;
        }

        Assert.Contains("freighter", seenVesselTypes);
        Assert.Contains("coastal-steamer", seenVesselTypes);
        Assert.Contains("fishing-trawler", seenVesselTypes);
        Assert.Contains("trawler-rita", seenVesselTypes);
        Assert.Contains("harbour-tug", seenVesselTypes);
        Assert.Contains("torpedo-boat", seenVesselTypes);

        Assert.Equal(berths.Count, activeDDay);
        Assert.True(sawAxisInactivePostVe);
        Assert.Throws<InvalidDataException>(() => MaritimeBerthCatalog.ParseJson("""{"version":2,"berths":[]}"""));
        Assert.Throws<InvalidDataException>(() => MaritimeBerthCatalog.ParseJson("""
        {
          "version": 1,
          "berths": [
            { "berthId": 1, "id": "a", "harbour": "H", "eastMeters": 0, "northMeters": 0, "headingRad": 0, "vesselId": "destroyer", "faction": "Allies" },
            { "berthId": 1, "id": "b", "harbour": "H", "eastMeters": 100, "northMeters": 0, "headingRad": 0, "vesselId": "destroyer", "faction": "Allies" }
          ]
        }
        """));
    }

    [Fact]
    public void MaritimeRouteAutopilot_TracksTurnsAvoidsLandAndIsZeroAlloc()
    {
        string vesselsPath = Path.Combine(RepoRoot(), "game", "assets", "vehicles", "vessels.json");
        MaritimeVesselSpec destroyer = MaritimeVesselCatalog.LoadFromFile(vesselsPath).GetRequired("destroyer");

        MaritimeLane[] lanes =
        [
            new(1u, 0u, 3, 20, MaritimeLaneKind.NavalPatrol, TrafficFaction.Allies, 0, 0, 1UL),
            new(2u, 3u, 3, 20, MaritimeLaneKind.NavalPatrol, TrafficFaction.Allies, 0, 0, 2UL),
        ];
        MaritimeWaypoint[] waypoints =
        [
            // Lane 0: straight ping-pong leg going North -> East
            new(0.0, 0.0, 1000, 3000),
            new(0.0, 3000.0, 1000, 3000),
            new(2500.0, 3000.0, 1000, 3000),
            // Lane 1: looping triangle
            new(0.0, 0.0, 900, 3000),
            new(2000.0, 0.0, 900, 3000),
            new(1000.0, 2000.0, 900, 3000),
        ];
        var catalog = new MaritimeLaneCatalog(lanes, waypoints, [1, 1], [["destroyer"], ["destroyer"]], [false, true]);
        Assert.True(catalog.IsLaneLooping(1));
        double totalLoopLen = catalog.LaneLengthMeters(1);
        Assert.True(totalLoopLen > 6000.0);

        // 1. Docked hold produces zero helm.
        var dockedSim = new MaritimeVesselSim(1, destroyer, 0.0, 0.0, 0.0);
        var dockedState = new MaritimeRouteFollowerState { LaneIndex = 0, IsDocked = true, TargetSpeedMs = 8.0 };
        MaritimeControlInput dockedHelm = MaritimeRouteAutopilot.ComputeHelm(dockedSim, catalog, ref dockedState, ConstantWaterQuery.OpenOcean);
        Assert.Equal(0.0, dockedHelm.Throttle);
        Assert.Equal(0.0, dockedHelm.Rudder);

        // 2. Multi-waypoint ping-pong turnaround reverses cleanly at endpoint.
        var simA = new MaritimeVesselSim(2, destroyer, 0.0, 0.0, 0.0);
        var stateA = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 0.0, TargetSpeedMs = 10.0 };
        bool sawReverse = false;
        for (int i = 0; i < 8000; i++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(simA, catalog, ref stateA, ConstantWaterQuery.OpenOcean);
            simA.Step(helm, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            if (stateA.Reverse) sawReverse = true;
        }

        Assert.True(sawReverse);
        Assert.False(simA.IsGrounded);

        // 3. Whiskers steer away from land located ahead and to port.
        var wallQuery = new LandNorthWaterQuery(landNorthThresholdM: 600.0, landWestThresholdM: -300.0);
        var avoidSim = new MaritimeVesselSim(3, destroyer, 0.0, 200.0, headingRad: 0.0);
        var avoidState = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 200.0, TargetSpeedMs = 8.0 };
        MaritimeControlInput avoidHelm = MaritimeRouteAutopilot.ComputeHelm(avoidSim, catalog, ref avoidState, wallQuery);
        Assert.True(avoidHelm.Rudder > 0.5, $"Expected starboard avoidance rudder, got {avoidHelm.Rudder}");

        // 4. Determinism + zero heap allocation over 10,000 ticks.
        static ulong RunAuto(MaritimeVesselSpec spec, MaritimeLaneCatalog cat)
        {
            var s = new MaritimeVesselSim(10, spec, 0.0, 0.0, 1.57);
            var st = new MaritimeRouteFollowerState { LaneIndex = 1, ProgressMeters = 0.0, TargetSpeedMs = 9.0 };
            for (int i = 0; i < 1000; i++)
            {
                MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(s, cat, ref st, ConstantWaterQuery.OpenOcean);
                s.Step(h, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            }

            return s.StateHash();
        }

        Assert.Equal(RunAuto(destroyer, catalog), RunAuto(destroyer, catalog));

        var perfSim = new MaritimeVesselSim(11, destroyer, 0.0, 0.0, 1.57);
        var perfState = new MaritimeRouteFollowerState { LaneIndex = 1, ProgressMeters = 0.0, TargetSpeedMs = 9.0 };
        for (int i = 0; i < 50; i++)
        {
            MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(perfSim, catalog, ref perfState, ConstantWaterQuery.OpenOcean);
            perfSim.Step(h, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(perfSim, catalog, ref perfState, ConstantWaterQuery.OpenOcean);
                perfSim.Step(h, ConstantWaterQuery.OpenOcean, 0.0, 0.0, 0.1);
            }
        });
        Assert.Equal(0, allocated);
    }

    [Fact]
    public void Director_AdvancesCruisingSeaLanesAndHoldsDockedBerthsZeroAlloc()
    {
        MaritimeLane[] lanes =
        [
            new(10u, 0u, 2, 20, MaritimeLaneKind.NavalPatrol, TrafficFaction.Allies, 0, 0, 10UL),
            new(20u, 2u, 3, 20, MaritimeLaneKind.CoastalConvoy, TrafficFaction.Axis, 0, 0, 20UL),
        ];
        MaritimeWaypoint[] waypoints =
        [
            new(0.0, 0.0, 1000, 3000),
            new(1000.0, 0.0, 1000, 3000),
            new(0.0, 0.0, 1000, 3000),
            new(500.0, 0.0, 1000, 3000),
            new(500.0, 500.0, 1000, 3000),
        ];
        var laneCatalog = new MaritimeLaneCatalog(lanes, waypoints, [2, 1], [["hms-tiger"], ["battleship-bismarck"]], [false, true]);
        var director = new WorldTrafficDirector(
            sessionSeed: 55UL,
            new MissionDate(1944, 6, 6),
            TrafficDensityPreset.Medium,
            maxActors: 32,
            tickRateHz: 10,
            maritimeLanes: laneCatalog);

        int cruiserIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 5001UL,
            RouteId = 0u,
            ProgressMeters = 900.0,
            EastMeters = 900.0,
            NorthMeters = 0.0,
            SpeedCmS = 1000, // 10 m/s
            Domain = TrafficDomain.Sea,
            Faction = TrafficFaction.Allies,
            AliveMask = 1,
        });
        int loopIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 5002UL,
            RouteId = 1u,
            ProgressMeters = laneCatalog.LaneLengthMeters(1) - 50.0,
            EastMeters = 0.0,
            NorthMeters = 0.0,
            SpeedCmS = 1000,
            Domain = TrafficDomain.Sea,
            Faction = TrafficFaction.Axis,
            AliveMask = 1,
        });
        int dockedIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 5003UL,
            RouteId = 0u,
            ProgressMeters = 0.0,
            EastMeters = 250.0,
            NorthMeters = 100.0,
            SpeedCmS = 0,
            Domain = TrafficDomain.Sea,
            Faction = TrafficFaction.Allies,
            AliveMask = 1,
        }, headingRad: 1.25);

        TrafficPlayerFocus[] player = [new(500.0, 0.0, 1000.0)];
        for (uint t = 1; t <= 20; t++)
        {
            director.Tick(t, 1.0, player);
        }

        // Ping-pong cruiser crossed 1000 m and bounced westward.
        Assert.True(director.IsActorReversing(cruiserIdx));
        Assert.InRange(director.GetActor(cruiserIdx).ProgressMeters, 890.0, 910.0);
        Assert.InRange(director.GetActor(cruiserIdx).EastMeters, 890.0, 910.0);
        Assert.True(director.GetActorHeadingRad(cruiserIdx) < -1.0);

        // Looping ship wrapped cleanly back onto the triangle.
        Assert.False(director.IsActorReversing(loopIdx));
        Assert.InRange(director.GetActor(loopIdx).ProgressMeters, 0.0, laneCatalog.LaneLengthMeters(1));

        // Docked ship stayed completely stationary.
        Assert.Equal(250.0, director.GetActor(dockedIdx).EastMeters, 1e-9);
        Assert.Equal(100.0, director.GetActor(dockedIdx).NorthMeters, 1e-9);
        Assert.Equal(1.25, director.GetActorHeadingRad(dockedIdx), 1e-9);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (uint t = 21; t <= 1_020; t++)
            {
                director.Tick(t, 0.1, player);
            }
        });
        Assert.Equal(0, alloc);
    }

    private sealed class LandNorthWaterQuery(double landNorthThresholdM, double landWestThresholdM) : INavigableWaterQuery
    {
        public void SampleWater(double eastMeters, double northMeters, out WaterSample sample)
        {
            bool isLand = northMeters >= landNorthThresholdM || eastMeters <= landWestThresholdM;
            sample = isLand
                ? new WaterSample(false, 0.0, 10.0, 0.0, -50.0, false)
                : new WaterSample(true, 0.0, -40.0, 40.0, 500.0, false);
        }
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

    [Fact]
    public void TrafficActorRecord_ExternalMacroAndParkedFlagsPreserveSizeAndMasks()
    {
        Assert.Equal(64, Marshal.SizeOf<TrafficActorRecord>());
        Assert.Equal((byte)128, (byte)TrafficActorFlags.ExternalMacro);

        var rec = new TrafficActorRecord
        {
            ActorId = 42UL,
            SpeedCmS = 0,
            Domain = TrafficDomain.Rail,
            Faction = TrafficFaction.Allies,
        };
        Assert.True(rec.IsParked);
        Assert.False(rec.IsExternalMacro);

        rec.SetFlag(TrafficActorFlags.ExternalMacro, true);
        rec.SetCargoKind(TrafficCargoKind.Ammunition);
        Assert.True(rec.IsExternalMacro);
        Assert.Equal(TrafficCargoKind.Ammunition, rec.CargoKind);
        Assert.False(rec.IsDead);
        Assert.False(rec.IsInCombat);
        Assert.False(rec.IsPromoted);

        rec.SpeedCmS = 1200;
        Assert.False(rec.IsParked);
    }

    [Fact]
    public void ExternalMacro_SkipsStraightLineDriftWhilePreservingLifecycleAndEviction()
    {
        var director = new WorldTrafficDirector(
            sessionSeed: 123UL,
            new MissionDate(1944, 6, 6),
            TrafficDensityPreset.Low, // AirCap=24, RoadCap=96, TrainCap=4, SeaCap=16
            maxActors: 64,
            tickRateHz: 10);

        // Register via externalMacro parameter AND via pre-set flag on TrafficActorRecord.
        int extAir = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 9001UL,
            RouteId = 7u,
            EastMeters = 50_000.0,
            NorthMeters = 10_000.0,
            AltitudeMeters = 1200,
            SpeedCmS = 7500, // 75 m/s — would drift 750 m per 10 s if not ExternalMacro!
            Domain = TrafficDomain.Air,
            Faction = TrafficFaction.Allies,
            AliveMask = 0x0001,
        }, headingRad: 0.5, externalMacro: true);

        var railRec = new TrafficActorRecord
        {
            ActorId = 9002UL,
            RouteId = 12u,
            EastMeters = 1000.0,
            NorthMeters = 0.0,
            SpeedCmS = 2000,
            Domain = TrafficDomain.Rail,
            Faction = TrafficFaction.Axis,
            AliveMask = 0x00FF,
        };
        railRec.SetFlag(TrafficActorFlags.ExternalMacro, true);
        int extRail = director.RegisterActor(in railRec, headingRad: 1.0);

        Assert.True(director.GetActor(extAir).IsExternalMacro);
        Assert.True(director.GetActor(extRail).IsExternalMacro);

        // Tier 2 step (10 s): ExternalMacro MUST NOT drift along heading.
        TrafficPlayerFocus[] farPlayer = [new(200_000.0, 0.0, 1000.0)];
        director.Tick(1, 10.0, farPlayer);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(extAir).Tier);
        Assert.Equal(50_000.0, director.GetActor(extAir).EastMeters, 1e-9);
        Assert.Equal(10_000.0, director.GetActor(extAir).NorthMeters, 1e-9);
        Assert.Equal(1000.0, director.GetActor(extRail).EastMeters, 1e-9);

        // Move player near extAir (within 25 km Tier 0 air radius): promotes and still does not drift!
        TrafficPlayerFocus[] nearAir = [new(40_000.0, 10_000.0, 1000.0)];
        director.Tick(2, 1.0, nearAir);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(extAir).Tier);
        Assert.True(director.GetActor(extAir).IsPromoted);
        Assert.Equal(1, director.ActiveTier0Air);
        Assert.Equal(50_000.0, director.GetActor(extAir).EastMeters, 1e-9);
        Assert.Equal(10_000.0, director.GetActor(extAir).NorthMeters, 1e-9);

        // Mark combat via TrySyncActorDamage and move player outside 25 km + 3 km hysteresis.
        Assert.True(director.TrySyncActorDamage(extAir, aliveMask: 0x0001, damageSummary: 42, inCombat: true, simTick: 10));
        TrafficPlayerFocus[] exitAir = [new(10_000.0, 10_000.0, 1000.0)]; // 40 km > 28 km
        director.Tick(20, 1.0, exitAir);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(extAir).Tier); // still InCombat

        // Clear InCombat, but < 30 s elapsed -> stays promoted.
        Assert.True(director.TrySyncActorDamage(extAir, aliveMask: 0x0001, damageSummary: 42, inCombat: false, simTick: 10));
        director.Tick(200, 1.0, exitAir); // 19 s < 30 s
        Assert.Equal(TrafficTier.Tier0, director.GetActor(extAir).Tier);

        // >= 30 s elapsed combat-free -> demotes to Tier 1 cleanly, preserving damage.
        director.Tick(310, 1.0, exitAir);
        Assert.Equal(TrafficTier.Tier1, director.GetActor(extAir).Tier);
        Assert.Equal(0, director.ActiveTier0Air);
        Assert.Equal((ushort)42, director.GetActor(extAir).DamageSummary);

        // Eviction test on Rail (Low TrainCap = 4): register 4 closer rail actors to evict a distant promoted one.
        for (int i = 0; i < 4; i++)
        {
            director.RegisterActor(new TrafficActorRecord
            {
                ActorId = 9100UL + (ulong)i,
                EastMeters = 10_000.0 - i * 100.0,
                NorthMeters = 0.0,
                SpeedCmS = 1500,
                Domain = TrafficDomain.Rail,
                AliveMask = 0x000F,
            }, externalMacro: true);
        }

        // First promote extRail (at 1 km) + 3 others while player is at 2 km (dist 1 km vs 8 km).
        TrafficPlayerFocus[] railPlayer = [new(10_000.0, 0.0, 500.0)];
        director.Tick(320, 0.1, railPlayer);
        Assert.Equal(4, director.ActiveTier0Rail);
        // The 4 actors near 10 km are all closer than extRail (9 km away), so extRail is evicted/not promoted.
        Assert.False(director.GetActor(extRail).IsPromoted);

        // Permanent death on ExternalMacro actor prevents re-promotion and rejects pose/damage mutations.
        Assert.True(director.MarkActorDead(9001UL, simTick: 330));
        director.Tick(331, 0.1, nearAir);
        Assert.True(director.GetActor(extAir).IsDead);
        Assert.False(director.GetActor(extAir).IsPromoted);
        Assert.Equal(TrafficTier.Tier2, director.GetActor(extAir).Tier);
        Assert.False(director.TrySetActorPose(extAir, 1.0, 2.0, 100, 0.0, 100));
        Assert.False(director.TrySetActorRouteState(extAir, 1u, 0.0, false, 1.0, 2.0, 100, 0.0, 100));
        Assert.False(director.TrySyncActorDamage(extAir, 1, 1, true, 332));
        Assert.False(director.TrySetExternalMacro(extAir, false));
    }

    [Fact]
    public void RouteStatePoseSyncLookupAndAccessors_PreserveContinuityAndZeroAlloc()
    {
        var director = new WorldTrafficDirector(
            sessionSeed: 777UL,
            new MissionDate(1944, 6, 6),
            TrafficDensityPreset.Medium,
            maxActors: 128,
            tickRateHz: 10);

        // Verify ActorId == 0 and non-zero IDs both resolve via O(1) lookup.
        int zeroIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 0UL,
            EastMeters = 100.0,
            NorthMeters = 200.0,
            Domain = TrafficDomain.Road,
            AliveMask = 1,
        }, externalMacro: true);

        int shipIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 0xCAFE_0001UL,
            RouteId = 3u,
            ProgressMeters = 1250.0,
            EastMeters = 5000.0,
            NorthMeters = 6000.0,
            AltitudeMeters = 0,
            SpeedCmS = 900,
            Domain = TrafficDomain.Sea,
            Faction = TrafficFaction.Allies,
            AliveMask = 0x00FF,
        }, headingRad: 0.75, externalMacro: true);

        Assert.Equal(zeroIdx, director.GetActorIndexById(0UL));
        Assert.Equal(shipIdx, director.GetActorIndexById(0xCAFE_0001UL));
        Assert.Equal(-1, director.GetActorIndexById(0xDEAD_BEEFUL));

        // Out-of-bounds accessors return false cleanly.
        Assert.False(director.TryGetActorHeadingRad(-1, out _));
        Assert.False(director.TryGetActorHeadingRad(99, out _));
        Assert.False(director.TryGetActorReverse(-1, out _));
        Assert.False(director.TryGetActorReverse(99, out _));
        Assert.False(director.TrySetActorPose(shipIdx, double.NaN, 0.0, 0, 0.0, 0));
        Assert.False(director.TrySetActorRouteState(shipIdx, 1u, double.PositiveInfinity, false, 0.0, 0.0, 0, 0.0, 0));

        // Update pose + route state (e.g. multi-edge transition or Tier-0 demotion write-back).
        Assert.True(director.TrySetActorPose(zeroIdx, 1234.5, -567.25, 45, 1.57, 1450));
        ref readonly TrafficActorRecord z = ref director.GetActor(zeroIdx);
        Assert.Equal(1234.5, z.EastMeters, 1e-9);
        Assert.Equal(-567.25, z.NorthMeters, 1e-9);
        Assert.Equal(45, z.AltitudeMeters);
        Assert.Equal(1450, z.SpeedCmS);
        Assert.True(director.TryGetActorHeadingRad(zeroIdx, out double zHdg));
        Assert.Equal(1.57, zHdg, 1e-9);

        Assert.True(director.TrySetActorRouteState(
            shipIdx,
            routeId: 9u,
            progressM: 4321.5,
            reverse: true,
            eastM: 8100.0,
            northM: 9200.0,
            altitudeM: -18,
            headingRad: -2.1,
            speedCmS: 650));

        ref readonly TrafficActorRecord s = ref director.GetActor(shipIdx);
        Assert.Equal(9u, s.RouteId);
        Assert.Equal(4321.5, s.ProgressMeters, 1e-9);
        Assert.Equal(8100.0, s.EastMeters, 1e-9);
        Assert.Equal(9200.0, s.NorthMeters, 1e-9);
        Assert.Equal(-18, s.AltitudeMeters);
        Assert.Equal(650, s.SpeedCmS);
        Assert.True(director.TryGetActorHeadingRad(shipIdx, out double sHdg));
        Assert.Equal(-2.1, sHdg, 1e-9);
        Assert.True(director.TryGetActorReverse(shipIdx, out bool sRev));
        Assert.True(sRev);

        // Toggle ExternalMacro off and back on.
        Assert.True(director.TrySetExternalMacro(shipIdx, false));
        Assert.False(director.GetActor(shipIdx).IsExternalMacro);
        Assert.True(director.TrySetExternalMacro(shipIdx, true));
        Assert.True(director.GetActor(shipIdx).IsExternalMacro);

        // Zero-allocation verification across all new mutation/lookup APIs + Tick.
        TrafficPlayerFocus[] players = [new(8000.0, 9000.0, 500.0)];
        for (uint t = 1; t <= 10; t++)
        {
            director.TrySetActorPose(zeroIdx, 1200.0 + t, -500.0, 40, 1.5, 1000);
            director.TrySetActorRouteState(shipIdx, 9u, 4000.0 + t * 5.0, true, 8100.0, 9200.0, -18, -2.1, 650);
            director.TrySyncActorDamage(shipIdx, 0x007F, 12, false, t);
            director.Tick(t, 0.1, players);
        }

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (uint t = 11; t <= 1_010; t++)
            {
                int idx = director.GetActorIndexById(0xCAFE_0001UL);
                director.TrySetActorPose(zeroIdx, 1200.0 + t, -500.0, 40, 1.5, 1000);
                director.TrySetActorRouteState(idx, 9u, 4000.0 + t * 5.0, true, 8100.0 + t, 9200.0, -18, -2.1, 650);
                director.TrySyncActorDamage(idx, 0x007F, 12, false, t);
                director.TryGetActorHeadingRad(idx, out _);
                director.TryGetActorReverse(idx, out _);
                director.Tick(t, 0.1, players);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void Director_EvaluateTiersNow_ParkedRoadReserveCap_AndTryReassignActor_ZeroAlloc()
    {
        var director = new WorldTrafficDirector(99UL, new MissionDate(1944, 6, 20), TrafficDensityPreset.Medium, maxActors: 512);

        // Register 150 parked road actors (RouteId == uint.MaxValue) and 150 moving road actors all inside 15 km.
        for (int i = 0; i < 150; i++)
        {
            director.RegisterActor(new TrafficActorRecord
            {
                ActorId = 300_000UL + (ulong)i,
                RouteId = uint.MaxValue,
                EastMeters = 100.0 + i * 5.0,
                NorthMeters = 0.0,
                SpeedCmS = 0,
                Domain = TrafficDomain.Road,
                Faction = TrafficFaction.Axis,
                AliveMask = 1,
            }, routeLengthMeters: 0.0, externalMacro: true);
        }

        for (int i = 0; i < 150; i++)
        {
            director.RegisterActor(new TrafficActorRecord
            {
                ActorId = 200_000UL + (ulong)i,
                RouteId = (uint)i,
                EastMeters = 1000.0 + i * 5.0,
                NorthMeters = 0.0,
                SpeedCmS = 1100,
                Domain = TrafficDomain.Road,
                Faction = TrafficFaction.Axis,
                AliveMask = 1,
            }, routeLengthMeters: 5000.0, externalMacro: true);
        }

        // EvaluateTiersNow promotes immediately on load handoff without stepping motion.
        TrafficPlayerFocus[] player = [new(0.0, 0.0, 100.0)];
        director.EvaluateTiersNow(0u, player);

        // Medium RoadCap=192: parked capped at 40% (76), leaving >= 60% (116) for moving convoys.
        Assert.Equal(192, director.ActiveTier0Road);
        Assert.Equal(76, director.ActiveTier0ParkedRoad);
        Assert.Equal(116, director.ActiveTier0MovingRoad);

        // Verify TryReassignActor recycles a distant Tier-2 actor without growing ActorCount,
        // and rejects promoted / dead actors.
        int farIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 250_000UL,
            RouteId = 7u,
            EastMeters = 80_000.0,
            NorthMeters = 0.0,
            SpeedCmS = 1000,
            Domain = TrafficDomain.Road,
            Faction = TrafficFaction.Axis,
            AliveMask = 1,
        }, routeLengthMeters: 5000.0, externalMacro: true);
        int countBefore = director.ActorCount;

        Assert.False(director.TryReassignActor(0, 1u, 3000.0, 100.0, false, 500.0, 500.0, 0, 0.5, 1000, TrafficFaction.Soviet));
        Assert.True(director.TryReassignActor(farIdx, 12u, 6000.0, 250.0, true, 1200.0, -400.0, 0, 1.2, 1080, TrafficFaction.Soviet));
        Assert.Equal(countBefore, director.ActorCount);
        Assert.Equal(TrafficFaction.Soviet, director.GetActor(farIdx).Faction);
        Assert.Equal(12u, director.GetActor(farIdx).RouteId);
        Assert.Equal(1200.0, director.GetActor(farIdx).EastMeters, 1e-9);

        // ForceDemoteActor cleanly releases Tier-0 pool count before zone rescope.
        Assert.True(director.ForceDemoteActor(0));
        Assert.Equal(191, director.ActiveTier0Road);
        Assert.Equal(75, director.ActiveTier0ParkedRoad);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            director.EvaluateTiersNow(1u, player);
            director.TryReassignActor(farIdx, 13u, 6000.0, 300.0, false, 90_000.0, 0.0, 0, 0.2, 1080, TrafficFaction.Axis);
        });
        Assert.Equal(0L, alloc);
    }
}
