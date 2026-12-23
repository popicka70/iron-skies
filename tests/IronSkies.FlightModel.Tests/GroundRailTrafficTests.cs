using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class GroundRailTrafficTests
{
    private sealed class SlopedGround : IGroundSurface
    {
        public double HeightAt(double east, double north) => 50.0 + east * 0.02 - north * 0.01;
    }

    private sealed class StubBridgeDamage : ISegmentedDamageReader
    {
        public ulong CollapsedBridgeId { get; set; }
        public uint SegmentedRevision => 1u;

        public SectionStage GetSectionStage(ulong structureId, int sectionIndex) =>
            structureId != 0UL && structureId == CollapsedBridgeId ? SectionStage.Collapsed : SectionStage.Intact;

        public bool IsPierCollapsed(ulong structureId, int pierIndex) => false;

        public bool IsDamBreached(ulong structureId, out double floodDepthMeters, out double downstreamRadiusMeters, out double elapsedSeconds)
        {
            floodDepthMeters = 0.0;
            downstreamRadiusMeters = 0.0;
            elapsedSeconds = 0.0;
            return false;
        }

        public void CopyActiveDamFloods(Span<ActiveDamFlood> destination, out int count) => count = 0;

        public bool TryGetSegmentedState(ulong structureId, out SegmentedStructureSnapshot snapshot)
        {
            if (structureId != 0UL && structureId == CollapsedBridgeId)
            {
                snapshot = new SegmentedStructureSnapshot(
                    structureId, SegmentedKind.Bridge, 2, 0b11, 0, 0, 1u, 0f, 0f, 0f);
                return true;
            }

            snapshot = default;
            return false;
        }
    }

    private static string RepoPath(params string[] parts)
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "IronSkies.sln")))
        {
            dir = dir.Parent;
        }

        Assert.NotNull(dir);
        return Path.Combine(new[] { dir!.FullName }.Concat(parts).ToArray());
    }

    private static GroundVehicleCatalog LoadCatalog() =>
        GroundVehicleCatalog.LoadMergedFiles(
            RepoPath("game", "assets", "vehicles", "ground_vehicles.json"),
            RepoPath("game", "assets", "vehicles", "trains.json"));

    private static RoadNetworkGraph BuildDiamondRoadGraph(ulong bridgeId = 0xB000_0000_0000_1234UL)
    {
        // Node 0 (0,0) -> Node 1 (2000,0) [Primary, bridge] -> Node 3 (4000,0) [Primary]
        // Node 0 (0,0) -> Node 2 (2000,1500) [Secondary] -> Node 3 (4000,0) [Secondary]
        var nodes = new[]
        {
            new RoadNode(1, 0.0, 0.0, 2),
            new RoadNode(2, 2000.0, 0.0, 1),
            new RoadNode(3, 2000.0, 1500.0, 0),
            new RoadNode(4, 4000.0, 0.0, 3),
        };
        var vertices = new[]
        {
            new RoadVertex(0.0, 0.0), new RoadVertex(2000.0, 0.0),
            new RoadVertex(2000.0, 0.0), new RoadVertex(4000.0, 0.0),
            new RoadVertex(0.0, 0.0), new RoadVertex(2000.0, 1500.0),
            new RoadVertex(2000.0, 1500.0), new RoadVertex(4000.0, 0.0),
        };
        var edges = new[]
        {
            new RoadEdge(101, 0, 1, 2_000_000, 0, 2, 800, RoadClass.Primary, RoadEdgeFlags.Bridge, bridgeId),
            new RoadEdge(102, 1, 3, 2_000_000, 2, 2, 800, RoadClass.Primary, RoadEdgeFlags.None, 0UL),
            new RoadEdge(103, 0, 2, 2_500_000, 4, 2, 650, RoadClass.Secondary, RoadEdgeFlags.None, 0UL),
            new RoadEdge(104, 2, 3, 2_500_000, 6, 2, 650, RoadClass.Secondary, RoadEdgeFlags.None, 0UL),
        };
        return new RoadNetworkGraph(nodes, edges, vertices);
    }

    private static RailNetworkGraph BuildTwoEdgeRailGraph(double segLen = 2000.0)
    {
        var nodes = new[]
        {
            new RailNode(10, 0.0, 0.0, RailNodeKind.Station, 2, 1435),
            new RailNode(11, segLen, 0.0, RailNodeKind.Switch, 2, 1435),
            new RailNode(12, segLen * 2.0, 0.0, RailNodeKind.Station, 2, 1435),
        };
        var edges = new[]
        {
            new RailEdge(201, 0, 1, 0, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, segLen, 50000.0),
            new RailEdge(202, 1, 2, 2, 2, RailTrackClass.MainlineDouble, RailEdgeFlags.DoubleTrack, 1435, 0, segLen, 50000.0),
        };
        return new RailNetworkGraph(new RailNetworkData
        {
            Nodes = nodes,
            Edges = edges,
            VertexEastM = new[] { 0.0, segLen, segLen, segLen * 2.0 },
            VertexNorthM = new[] { 0.0, 0.0, 0.0, 0.0 },
            Yards = new[]
            {
                new RailYardRecord(1, 0, 0.0, 0.0, 4, 48, RailYardKind.Station, "Alpha"),
                new RailYardRecord(2, 2, segLen * 2.0, 0.0, 4, 48, RailYardKind.Station, "Beta"),
            },
            CsrOffsets = new uint[] { 0, 1, 3, 4 },
            CsrEdgeRefs = new[]
            {
                new RailCsrEdgeRef(0, 1),
                new RailCsrEdgeRef(0, 0), new RailCsrEdgeRef(1, 2),
                new RailCsrEdgeRef(1, 1),
            },
        });
    }

    [Fact]
    public void RoadRoutePlanner_RoutesAndAvoidsCollapsedBridge_ZeroAlloc()
    {
        const ulong bridgeId = 0xB000_0000_0000_1234UL;
        RoadNetworkGraph graph = BuildDiamondRoadGraph(bridgeId);
        var planner = new RoadRoutePlanner(graph);
        var damage = new StubBridgeDamage();

        Span<int> edges = stackalloc int[16];
        Span<bool> fwd = stackalloc bool[16];

        Assert.True(planner.TryFindRoute(0, 3, damage, false, edges, fwd, out int count, out double len));
        Assert.Equal(2, count);
        Assert.Equal(0, edges[0]);
        Assert.Equal(1, edges[1]);
        Assert.Equal(4000.0, len, 1);

        // Collapse primary bridge -> must reroute cleanly via secondary detour (edges 2, 3).
        damage.CollapsedBridgeId = bridgeId;
        Assert.True(planner.TryFindRoute(0, 3, damage, false, edges, fwd, out int detourCount, out double detourLen));
        Assert.Equal(2, detourCount);
        Assert.Equal(2, edges[0]);
        Assert.Equal(3, edges[1]);
        Assert.Equal(5000.0, detourLen, 1);

        // Reverse direction works on two-way roads.
        Assert.True(planner.TryFindRoute(3, 0, damage, false, edges, fwd, out int revCount, out _));
        Assert.Equal(2, revCount);
        Assert.False(fwd[0]);
        Assert.False(fwd[1]);

        int[] edgesHeap = new int[16];
        bool[] fwdHeap = new bool[16];
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            planner.TryFindRoute(0, 3, damage, false, edgesHeap, fwdHeap, out _, out _);
        });
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void GroundVehicleSim_MultiRouteAndParkedZeroDriftAndDestructible()
    {
        GroundVehicleCatalog catalog = LoadCatalog();
        var sim = new GroundVehicleSim(catalog, Array.Empty<RoadEdgeSpan>(), maxVehicles: 32);
        var ground = new SlopedGround();

        int r0 = sim.RegisterRoute(new[]
        {
            new RoadEdgeSpan(1, 0.0, 0.0, 1000.0, 0.0, 15.0),
            new RoadEdgeSpan(2, 1000.0, 0.0, 2000.0, 0.0, 15.0),
        }, loopShuttle: true);
        int r1 = sim.RegisterRoute(new[]
        {
            new RoadEdgeSpan(3, 0.0, 500.0, 0.0, 1500.0, 12.0),
        }, loopShuttle: false);

        int v0 = sim.SpawnOnRoute(10_001UL, "opel_blitz_36", r0, 50.0, 10.0, ground: ground);
        int v1 = sim.SpawnOnRoute(10_002UL, "cckw_353", r1, 20.0, 8.0, ground: ground);
        int parked = sim.SpawnParked(10_003UL, "opel_blitz_tanker", 300.0, 200.0, 0.75, ground);

        Vec3 parkedStart = sim.GetVehicleRef(parked).WorldPosition;
        Assert.True(parkedStart.Z > 50.0); // seated on sloped ground

        for (int s = 0; s < 50; s++)
        {
            sim.StepFixed(0.1, ground);
        }

        // Moving vehicles advance on their respective independent corridors; parked vehicle has 0 drift.
        Assert.True(sim.GetVehicleRef(v0).EastM > 90.0);
        Assert.True(sim.GetVehicleRef(v1).NorthM > 550.0);
        Vec3 parkedEnd = sim.GetVehicleRef(parked).WorldPosition;
        Assert.Equal(parkedStart.X, parkedEnd.X, 9);
        Assert.Equal(parkedStart.Y, parkedEnd.Y, 9);
        Assert.Equal(parkedStart.Z, parkedEnd.Z, 9);

        // Parked vehicle is fully destructible by blast and projectile hits.
        int hits = sim.ApplyBlast(parkedEnd, 20.0, 250.0);
        Assert.True(hits >= 1);
        Assert.True(sim.GetVehicleRef(parked).Damage.Stage >= VehicleDamageStage.Burning);

        Assert.True(sim.RemoveVehicle(10_001UL));
        Assert.Equal(-1, sim.FindVehicleIndex(10_001UL));
        Assert.Equal(2, sim.Count);

        long alloc = AllocationProbe.MinAllocatedBytes(() => sim.StepFrom240Hz(ground));
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void TrafficRouteTable_AdvancesMultiEdgeDwellsHaltsOnBridgeAndIsZeroAllocDeterministic()
    {
        const ulong bridgeId = 0xB000_0000_0000_1234UL;
        RoadNetworkGraph roadGraph = BuildDiamondRoadGraph(bridgeId);
        RailNetworkGraph railGraph = BuildTwoEdgeRailGraph(2000.0);
        var director = new WorldTrafficDirector(1234UL, new MissionDate(1944, 6, 20), TrafficDensityPreset.Medium, maxActors: 64);
        var table = new TrafficRouteTable(maxHubs: 16, maxRoutes: 16, maxRouteEdges: 256, maxActors: 64);
        var damage = new StubBridgeDamage();

        int h0 = table.AddHub(new TrafficHub(1, TrafficHubKind.Station, TrafficFaction.Axis, 0.0, 0.0, 0, 0, "Alpha"));
        int h1 = table.AddHub(new TrafficHub(2, TrafficHubKind.Town, TrafficFaction.Axis, 4000.0, 0.0, 3, 2, "Beta"));
        int roadRoute = table.RegisterRoadRoute(roadGraph, new[] { 0, 1 }, new[] { true, true }, h0, h1, loopShuttle: true);
        int railRoute = table.RegisterRailRoute(railGraph, new[] { 0, 1 }, new[] { true, true }, h0, h1, loopShuttle: true);

        int roadDirIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 5001UL,
            RouteId = (uint)roadRoute,
            Domain = TrafficDomain.Road,
            Faction = TrafficFaction.Axis,
            EastMeters = 0.0,
            NorthMeters = 0.0,
            SpeedCmS = 2000,
            AliveMask = 1,
        }, 4000.0, 0.0, externalMacro: true);
        int roadSlot = table.RegisterActor(5001UL, roadDirIdx, roadRoute, TrafficDomain.Road, 3900.0, 20.0, dwellDurationSec: 15.0);

        int railDirIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 6001UL,
            RouteId = (uint)railRoute,
            Domain = TrafficDomain.Rail,
            Faction = TrafficFaction.Axis,
            EastMeters = 100.0,
            NorthMeters = 0.0,
            SpeedCmS = 1500,
            AliveMask = 0xF,
        }, 4000.0, 0.0, externalMacro: true);
        int railSlot = table.RegisterActor(6001UL, railDirIdx, railRoute, TrafficDomain.Rail, 100.0, 15.0, dwellDurationSec: 30.0);

        // Step road actor across destination hub -> enters dwell (SpeedCmS == 0), then reverses on dwell end.
        for (int t = 0; t < 10; t++)
        {
            table.StepAll(director, 1.0, roadGraph, railGraph, null, damage);
        }

        Assert.True(table.GetActor(roadSlot).TripsCompleted >= 1);
        Assert.True(table.GetActor(roadSlot).DwellRemainingSec > 0.0);
        Assert.Equal(0, director.GetActor(roadDirIdx).SpeedCmS);
        Assert.True(director.GetActor(railDirIdx).EastMeters > 200.0);

        for (int t = 0; t < 15; t++)
        {
            table.StepAll(director, 1.0, roadGraph, railGraph, null, damage);
        }

        Assert.True(table.GetActor(roadSlot).Reverse);
        Assert.True(director.GetActor(roadDirIdx).EastMeters < 4000.0);

        // Collapse bridge while road actor is on edge 0 -> halts cleanly.
        table.SyncFromTier0(roadSlot, director, 500.0, false, 500.0, 0.0, 1.57, 2000, 0.0);
        damage.CollapsedBridgeId = bridgeId;
        table.StepAll(director, 1.0, roadGraph, railGraph, null, damage);
        Assert.True(table.GetActor(roadSlot).HaltedOnBlockage);
        Assert.Equal(0, director.GetActor(roadDirIdx).SpeedCmS);

        // Zero allocations in steady state.
        damage.CollapsedBridgeId = 0UL;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
            table.StepAll(director, 0.1, roadGraph, railGraph, null, damage));
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void TrainConsistSim_DwellTurnaroundAndDamageMaskSync_ZeroAlloc()
    {
        GroundVehicleCatalog catalog = LoadCatalog();
        RailNetworkGraph railGraph = BuildTwoEdgeRailGraph(600.0);
        var sim = new TrainConsistSim(catalog, railGraph, maxConsists: 8);
        var ground = FlatGround.Instance;

        int cIdx = sim.SpawnConsist(
            901u,
            new[] { 0, 1 },
            new[] { "br52_kriegslok", "tender_br52", "boxcar_g10", "tanker_zas" },
            leadDistanceAlongRouteM: 1030.0,
            initialSpeedMs: 14.0,
            ground);
        sim.GetConsist(cIdx).ActorId = 700_001UL;
        sim.SetConsistLoopShuttle(cIdx, true);
        sim.SetConsistDwell(cIdx, dwellDurationSec: 5.0);

        // Advance into arrival trigger -> enters station dwell with SpeedMs == 0.
        for (int i = 0; i < 30; i++)
        {
            sim.StepFixed(0.1, ground);
        }

        TrainConsist consist = sim.GetConsist(cIdx);
        Assert.True(consist.IsIdlingAtStation);
        Assert.Equal(0.0, consist.SpeedMs, 6);

        // Finish dwell -> reverses route and resumes moving.
        for (int i = 0; i < 65; i++)
        {
            sim.StepFixed(0.1, ground);
        }

        Assert.False(consist.IsIdlingAtStation);
        Assert.True(consist.SpeedMs > 0.5);

        // Damage mask round-trip across demote/promote.
        consist.Cars[2].Damage.Stage = VehicleDamageStage.Wrecked;
        ushort mask = consist.ComputeAliveCarMask();
        Assert.Equal(0b1011, mask);

        Assert.True(sim.RemoveConsist(700_001UL));
        Assert.Equal(0, sim.Count);

        int c2 = sim.SpawnConsist(902u, new[] { 0, 1 }, new[] { "br52_kriegslok", "tender_br52", "boxcar_g10", "tanker_zas" }, 300.0, 12.0, ground);
        sim.ApplyAliveCarMask(c2, mask);
        Assert.Equal(VehicleDamageStage.Wrecked, sim.GetConsist(c2).Cars[2].Damage.Stage);
        Assert.Equal(VehicleDamageStage.Intact, sim.GetConsist(c2).Cars[0].Damage.Stage);

        long alloc = AllocationProbe.MinAllocatedBytes(() => sim.StepFrom240Hz(ground));
        Assert.Equal(0L, alloc);
    }

    [Fact]
    public void ExternalMacroDirector_TierLifecycleAndPermanentDeath()
    {
        RoadNetworkGraph roadGraph = BuildDiamondRoadGraph();
        var director = new WorldTrafficDirector(77UL, new MissionDate(1944, 6, 20), TrafficDensityPreset.Medium, maxActors: 32);
        var table = new TrafficRouteTable(maxHubs: 8, maxRoutes: 8, maxRouteEdges: 64, maxActors: 32);
        int route = table.RegisterRoadRoute(roadGraph, new[] { 0, 1 }, new[] { true, true }, -1, -1, true);

        int dirIdx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 8801UL,
            RouteId = (uint)route,
            Domain = TrafficDomain.Road,
            Faction = TrafficFaction.Allies,
            EastMeters = 30_000.0,
            NorthMeters = 0.0,
            SpeedCmS = 1200,
            AliveMask = 1,
        }, 4000.0, 0.0, externalMacro: true);
        table.RegisterActor(8801UL, dirIdx, route, TrafficDomain.Road, 100.0, 12.0, 30.0);

        Span<TrafficPlayerFocus> focus = stackalloc TrafficPlayerFocus[1];
        focus[0] = new TrafficPlayerFocus(0.0, 0.0, 500.0);
        director.Tick(1u, 0.1, focus);
        Assert.Equal(TrafficTier.Tier1, director.GetActor(dirIdx).Tier);

        // Move player within 15 km -> promotes to Tier 0.
        focus[0] = new TrafficPlayerFocus(25_000.0, 0.0, 500.0);
        director.Tick(2u, 0.1, focus);
        Assert.Equal(TrafficTier.Tier0, director.GetActor(dirIdx).Tier);
        Assert.True(director.GetActor(dirIdx).IsPromoted);

        // Mark dead -> permanent death prevents re-promotion.
        Assert.True(director.MarkActorDead(8801UL, 3u));
        director.Tick(4u, 0.1, focus);
        Assert.True(director.GetActor(dirIdx).IsDead);
        Assert.False(director.GetActor(dirIdx).IsPromoted);
    }

    [Fact]
    public void RoadRoutePlanner_TryWalkCorridor_AndRouteTableRecycle_ZeroAlloc()
    {
        const ulong bridgeId = 0xB000_0000_0000_1234UL;
        RoadNetworkGraph roadGraph = BuildDiamondRoadGraph(bridgeId);
        var planner = new RoadRoutePlanner(roadGraph);
        var damage = new StubBridgeDamage();

        int[] edges = new int[16];
        bool[] fwd = new bool[16];

        Assert.True(planner.TryWalkCorridor(0, 1.0, 0.0, 2000.0, 4500.0, damage, false, edges, fwd, out int count, out double len));
        Assert.Equal(2, count);
        Assert.Equal(4000.0, len, 1);

        // Collapsed primary bridge causes corridor walk to take intact secondary corridor instead.
        damage.CollapsedBridgeId = bridgeId;
        Assert.True(planner.TryWalkCorridor(0, 1.0, 0.0, 2000.0, 5500.0, damage, false, edges, fwd, out int detourCount, out double detourLen));
        Assert.Equal(2, detourCount);
        Assert.Equal(5000.0, detourLen, 1);

        long walkAlloc = AllocationProbe.MinAllocatedBytes(() =>
            planner.TryWalkCorridor(0, 1.0, 0.0, 2000.0, 5500.0, damage, false, edges, fwd, out _, out _));
        Assert.Equal(0L, walkAlloc);

        // Verify TrafficRouteTable reuses unreferenced route slices and actor slots without growing pools.
        var table = new TrafficRouteTable(maxHubs: 4, maxRoutes: 2, maxRouteEdges: 4, maxActors: 2);
        int r0 = table.RegisterOrReuseRoadRoute(roadGraph, new[] { 0, 1 }, new[] { true, true }, -1, -1, true);
        int r1 = table.RegisterOrReuseRoadRoute(roadGraph, new[] { 2, 3 }, new[] { true, true }, -1, -1, true);
        Assert.Equal(0, r0);
        Assert.Equal(1, r1);
        int slot0 = table.RegisterActor(1001UL, 0, r0, TrafficDomain.Road, 100.0, 10.0, 20.0);
        Assert.Equal(0, slot0);

        // Route r1 is unreferenced -> RegisterOrReuseRoadRoute reuses r1 even though maxRoutes=2 is full.
        int reused = table.RegisterOrReuseRoadRoute(roadGraph, new[] { 0, 1 }, new[] { true, true }, -1, -1, true);
        Assert.Equal(1, reused);
        Assert.True(table.TryReassignActor(slot0, reused, 500.0, 12.0, 15.0, reverse: true));
        Assert.Equal(reused, table.GetActor(slot0).RouteIndex);
        Assert.True(table.GetActor(slot0).Reverse);
        Assert.Equal(1, table.ActorCount);
    }

    [Fact]
    public void GroundVehicleSim_RightHandLaneOffset_SeparatesOpposingTrafficWithoutClipping()
    {
        GroundVehicleCatalog catalog = LoadCatalog();
        var sim = new GroundVehicleSim(catalog, Array.Empty<RoadEdgeSpan>(), maxVehicles: 8);
        var ground = new SlopedGround();

        // Forward (Eastbound) and opposing (Westbound) 7 m wide road routes on the same centerline.
        int fwdRoute = sim.RegisterRoute(new[]
        {
            new RoadEdgeSpan(1, 0.0, 0.0, 1000.0, 0.0, 14.0, 0UL, 7.0, 50.0, 70.0, 0.0, 0.0),
        }, loopShuttle: true);
        int revRoute = sim.RegisterRoute(new[]
        {
            new RoadEdgeSpan(2, 1000.0, 0.0, 0.0, 0.0, 14.0, 0UL, 7.0, 70.0, 50.0, 0.0, 0.0),
        }, loopShuttle: true);

        int eastbound = sim.SpawnOnRoute(90_001UL, "opel_blitz_36", fwdRoute, 400.0, 10.0, ground: ground, laneOffsetM: 1.65);
        int westbound = sim.SpawnOnRoute(90_002UL, "opel_blitz_36", revRoute, 400.0, 10.0, ground: ground, laneOffsetM: 1.65);

        // Step past the meeting point (500 m) and assert lateral separation stays >= 3.0 m throughout.
        double minSeparationM = double.PositiveInfinity;
        for (int s = 0; s < 150; s++)
        {
            sim.StepFixed(0.1, ground);
            Vec3 a = sim.GetVehicleRef(eastbound).WorldPosition;
            Vec3 b = sim.GetVehicleRef(westbound).WorldPosition;
            double d = DeterministicMath.Sqrt((a.X - b.X) * (a.X - b.X) + (a.Y - b.Y) * (a.Y - b.Y));
            if (d < minSeparationM) minSeparationM = d;
        }

        // Eastbound runs at North = -1.65 m, Westbound runs at North = +1.65 m -> >= 3.0 m lateral clearance.
        Assert.True(minSeparationM >= 3.0, $"Expected >= 3.0 m passing clearance, got {minSeparationM:F2} m");
        Assert.True(sim.GetVehicleRef(eastbound).NorthM < -1.3);
        Assert.True(sim.GetVehicleRef(westbound).NorthM > 1.3);
    }
}
