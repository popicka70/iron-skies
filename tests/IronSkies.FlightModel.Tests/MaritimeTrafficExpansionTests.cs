using System;
using System.IO;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Traffic;
using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class MaritimeTrafficExpansionTests
{
    private sealed class ConstantDepthWaterQuery(double depthM) : INavigableWaterQuery
    {
        public void SampleWater(double eastMeters, double northMeters, out WaterSample sample) =>
            sample = new WaterSample(
                IsWater: true,
                SurfaceElevationM: 0.0,
                BedElevationM: -depthM,
                WaterDepthM: depthM,
                ShoreClearanceM: 5000.0,
                IsInlandWaterway: false);
    }

    private static string RepoRoot()
    {
        string? dir = AppContext.BaseDirectory;
        while (!string.IsNullOrEmpty(dir))
        {
            if (File.Exists(Path.Combine(dir, "AGENTS.md")))
            {
                return dir;
            }

            dir = Directory.GetParent(dir)?.FullName;
        }

        throw new DirectoryNotFoundException("Could not locate Iron Skies repo root.");
    }

    [Fact]
    public void MaritimePortCatalog_LoadsJsonQueries300KmZeroAllocAndValidatesSchema()
    {
        string path = Path.Combine(RepoRoot(), "game", "assets", "traffic", "maritime_ports.json");
        MaritimePortCatalog ports = MaritimePortCatalog.LoadJson(path);
        Assert.True(ports.Count >= 65, $"Expected >= 65 continental ports, got {ports.Count}");
        Assert.Equal(0, MaritimePortCatalog.Empty.Count);

        Assert.True(ports.TryGetPortIndexBySlug("dover", out int doverIdx));
        ref readonly MaritimePort dover = ref ports.GetPort(doverIdx);
        Assert.True(ports.TryGetPortIndex(dover.PortId, out int byIdIdx));
        Assert.Equal(doverIdx, byIdIdx);

        // Verify major regions all have ports within 300 km of representative hubs.
        var date = new MissionDate(1944, 6, 6);
        string[] regionalHubs = ["dover", "rotterdam", "danzig", "naples", "valletta", "alexandria", "sevastopol", "bergen", "liverpool"];
        Span<int> hits = stackalloc int[64];
        foreach (string slug in regionalHubs)
        {
            Assert.True(ports.TryGetPortIndexBySlug(slug, out int hubIdx), $"Missing port '{slug}'");
            ref readonly MaritimePort hub = ref ports.GetPort(hubIdx);
            int count = ports.QueryPortsWithinRadius(hub.EastMeters, hub.NorthMeters, 300_000.0, date, hits);
            Assert.True(count >= 2, $"Expected >= 2 ports within 300 km of '{slug}', got {count}");
        }

        // Zero-allocation radius query check.
        int[] scratch = new int[64];
        int warmup = ports.QueryPortsWithinRadius(dover.EastMeters, dover.NorthMeters, 300_000.0, date, scratch);
        Assert.True(warmup >= 5);
        double doverE = dover.EastMeters;
        double doverN = dover.NorthMeters;
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                _ = ports.QueryPortsWithinRadius(doverE, doverN, 300_000.0, date, scratch);
            }
        });
        Assert.Equal(0, alloc);

        Assert.Throws<InvalidDataException>(() => MaritimePortCatalog.ParseJson("""{"version":2,"ports":[]}"""));
        Assert.Throws<InvalidDataException>(() => MaritimePortCatalog.ParseJson("""
        {
          "version": 1,
          "ports": [
            { "portId": 1, "id": "a", "lat": 50, "lon": 0, "eastMeters": 0, "northMeters": 0, "approachLat": 50, "approachLon": 0, "approachEastMeters": 100, "approachNorthMeters": 0, "maxDraftM": 10 },
            { "portId": 1, "id": "b", "lat": 51, "lon": 0, "eastMeters": 0, "northMeters": 1000, "approachLat": 51, "approachLon": 0, "approachEastMeters": 100, "approachNorthMeters": 1000, "maxDraftM": 10 }
          ]
        }
        """));
    }

    [Fact]
    public void MaritimeLaneCatalog_HasPortLinksPatrolKindsAndValidGlbVessels()
    {
        string root = RepoRoot();
        MaritimePortCatalog ports = MaritimePortCatalog.LoadJson(Path.Combine(root, "game", "assets", "traffic", "maritime_ports.json"));
        MaritimeLaneCatalog lanes = MaritimeLaneCatalog.LoadJson(Path.Combine(root, "game", "assets", "traffic", "maritime_lanes.json"));
        MaritimeVesselCatalog vessels = MaritimeVesselCatalog.LoadFromFile(Path.Combine(root, "game", "assets", "vehicles", "vessels.json"));

        Assert.True(lanes.LaneCount >= 70, $"Expected >= 70 continental lanes, got {lanes.LaneCount}");

        int portToPortCount = 0;
        int picketLoops = 0;
        int coastalSweeps = 0;
        int subZones = 0;
        int fishingCircuits = 0;
        int riverBarges = 0;

        for (int i = 0; i < lanes.LaneCount; i++)
        {
            uint orig = lanes.GetLaneOriginPortId(i);
            uint dest = lanes.GetLaneDestPortId(i);
            if (orig != 0) Assert.True(ports.TryGetPortIndex(orig, out _), $"Lane[{i}] unknown originPortId {orig}");
            if (dest != 0) Assert.True(ports.TryGetPortIndex(dest, out _), $"Lane[{i}] unknown destPortId {dest}");
            if (orig != 0 && dest != 0) portToPortCount++;

            switch (lanes.GetLanePatrolKind(i))
            {
                case MaritimePatrolKind.PicketLoop: picketLoops++; break;
                case MaritimePatrolKind.CoastalSweep: coastalSweeps++; break;
                case MaritimePatrolKind.SubmarineZone: subZones++; break;
                case MaritimePatrolKind.FishingCircuit: fishingCircuits++; break;
                case MaritimePatrolKind.RiverBarge: riverBarges++; break;
            }

            foreach (string vid in lanes.GetLaneVesselIds(i))
            {
                Assert.True(vessels.TryGetById(vid, out MaritimeVesselSpec spec), $"Unknown lane vessel '{vid}'");
                Assert.False(string.IsNullOrWhiteSpace(spec.ModelPath), $"Vessel '{vid}' missing modelPath GLB");
            }
        }

        Assert.True(portToPortCount >= 40, $"Expected >= 40 port-to-port lanes, got {portToPortCount}");
        Assert.True(picketLoops >= 12, $"Expected >= 12 naval picket loops, got {picketLoops}");
        Assert.True(coastalSweeps >= 4, $"Expected >= 4 coastal MTB/E-boat sweeps, got {coastalSweeps}");
        Assert.True(subZones >= 6, $"Expected >= 6 submarine patrol zones, got {subZones}");
        Assert.True(fishingCircuits >= 4, $"Expected >= 4 fishing circuits, got {fishingCircuits}");
        Assert.True(riverBarges >= 4, $"Expected >= 4 river barge corridors, got {riverBarges}");

        // Verify all 27 vessels in vessels.json map to real GLB files on disk.
        Assert.Equal(27, vessels.Count);
        foreach (MaritimeVesselSpec spec in vessels.All)
        {
            Assert.False(string.IsNullOrWhiteSpace(spec.ModelPath), $"vessels.json '{spec.Id}' missing modelPath");
            Assert.StartsWith("res://", spec.ModelPath, StringComparison.Ordinal);
            string relPath = spec.ModelPath["res://".Length..].Replace('/', Path.DirectorySeparatorChar);
            Assert.True(File.Exists(Path.Combine(root, "game", relPath)), $"Missing GLB on disk: {spec.ModelPath}");
        }
    }

    [Fact]
    public void MaritimeRouteAutopilot_PortTurnaroundDwellStopsAndResumesZeroAlloc()
    {
        MaritimeVesselCatalog vessels = MaritimeVesselCatalog.LoadFromFile(
            Path.Combine(RepoRoot(), "game", "assets", "vehicles", "vessels.json"));
        MaritimeVesselSpec coaster = vessels.GetRequired("coastal-steamer");

        MaritimeLane[] lanes = [new(10u, 0u, 2, 12, MaritimeLaneKind.CoastalConvoy, TrafficFaction.Allies, 0, 0, 10UL)];
        MaritimeWaypoint[] wps = [new(0.0, 0.0, 600, 2000), new(0.0, 2500.0, 600, 2000)];
        var catalog = new MaritimeLaneCatalog(
            lanes, wps, [1], [["coastal-steamer"]], [false],
            [101u], [102u], [MaritimePatrolKind.Transit], [30.0]);

        var ocean = new ConstantDepthWaterQuery(40.0);
        var ship = new MaritimeVesselSim(1u, coaster, 0.0, 1800.0, headingRad: 0.0);
        var state = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 1800.0, TargetSpeedMs = 5.5 };

        bool enteredDwell = false;
        bool exitedDwellAndReversed = false;
        double minDwellSpeed = double.PositiveInfinity;

        for (int tick = 0; tick < 3500; tick++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(ship, catalog, ref state, ocean, 0.1, false);
            ship.Step(in helm, ocean, 0.0, 0.0, 0.1);
            if (state.DwellRemainingSec > 1.0)
            {
                enteredDwell = true;
                minDwellSpeed = DeterministicMath.Min(minDwellSpeed, ship.SpeedMs);
            }
            else if (enteredDwell && state.Reverse && ship.SpeedMs > 2.0)
            {
                exitedDwellAndReversed = true;
                break;
            }
        }

        Assert.True(enteredDwell, "Vessel never entered port turnaround dwell");
        Assert.True(minDwellSpeed < 0.5, $"Vessel failed to slow/stop during dwell (minSpeed={minDwellSpeed:F2})");
        Assert.True(exitedDwellAndReversed, "Vessel never departed on return leg after dwell");
        Assert.False(ship.IsGrounded);

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 4000; i++)
            {
                MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(ship, catalog, ref state, ocean, 0.1, false);
                ship.Step(in h, ocean, 0.0, 0.0, 0.1);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void MaritimeRouteAutopilot_SubmarineCrashDivesInDeepWaterRefusesShallowAndResurfaces()
    {
        MaritimeVesselCatalog vessels = MaritimeVesselCatalog.LoadFromFile(
            Path.Combine(RepoRoot(), "game", "assets", "vehicles", "vessels.json"));
        MaritimeVesselSpec uboatSpec = vessels.GetRequired("type-viic-uboat");

        MaritimeLane[] lanes = [new(20u, 0u, 3, 40, MaritimeLaneKind.UBoatPatrol, TrafficFaction.Axis, 0, 0, 20UL)];
        MaritimeWaypoint[] wps = [new(0.0, 0.0, 750, 5000), new(5000.0, 0.0, 750, 5000), new(2500.0, 4000.0, 750, 5000)];
        var catalog = new MaritimeLaneCatalog(
            lanes, wps, [1], [["type-viic-uboat"]], [true],
            [0u], [0u], [MaritimePatrolKind.SubmarineZone], [0.0]);

        // 1. Deep water (60 m): hostile aircraft triggers crash dive -> submerged -> resurface once clear.
        var deepWater = new ConstantDepthWaterQuery(60.0);
        var sub = new MaritimeVesselSim(2u, uboatSpec, 0.0, 0.0, 1.57);
        var state = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 0.0, TargetSpeedMs = 7.0 };

        for (int i = 0; i < 400; i++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(sub, catalog, ref state, deepWater, 0.1, hostileAircraftNearby: true);
            sub.Step(in helm, deepWater, 0.0, 0.0, 0.1);
        }

        Assert.Equal(SubmarineState.Submerged, sub.State);
        Assert.True(sub.DepthM >= 20.0, $"Expected submerged depth >= 20 m, got {sub.DepthM:F1}");

        // Clear threat and step past cooldown + surfacing time.
        for (int i = 0; i < 1200; i++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(sub, catalog, ref state, deepWater, 0.1, hostileAircraftNearby: false);
            sub.Step(in helm, deepWater, 0.0, 0.0, 0.1);
        }

        Assert.Equal(SubmarineState.Surfaced, sub.State);
        Assert.Equal(0.0, sub.DepthM, 1e-3);

        // 2. Shallow water (12 m < 20 m minimum dive depth): refuses dive despite alert.
        var shallowWater = new ConstantDepthWaterQuery(12.0);
        var shallowSub = new MaritimeVesselSim(3u, uboatSpec, 0.0, 0.0, 1.57);
        var shallowState = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 0.0, TargetSpeedMs = 7.0 };
        for (int i = 0; i < 100; i++)
        {
            MaritimeControlInput helm = MaritimeRouteAutopilot.ComputeHelm(shallowSub, catalog, ref shallowState, shallowWater, 0.1, hostileAircraftNearby: true);
            shallowSub.Step(in helm, shallowWater, 0.0, 0.0, 0.1);
        }

        Assert.Equal(SubmarineState.Surfaced, shallowSub.State);
        Assert.False(shallowSub.CanDive);

        // 3. Determinism & 0 B/tick allocation check.
        static ulong RunSubDeterminism(MaritimeVesselSpec spec, MaritimeLaneCatalog cat, INavigableWaterQuery wq)
        {
            var s = new MaritimeVesselSim(4u, spec, 0.0, 0.0, 1.0);
            var st = new MaritimeRouteFollowerState { LaneIndex = 0, ProgressMeters = 0.0, TargetSpeedMs = 7.0 };
            for (int i = 0; i < 300; i++)
            {
                MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(s, cat, ref st, wq, 0.1, hostileAircraftNearby: i < 150);
                s.Step(in h, wq, 0.0, 0.0, 0.1);
            }

            return s.StateHash();
        }

        Assert.Equal(
            RunSubDeterminism(uboatSpec, catalog, deepWater),
            RunSubDeterminism(uboatSpec, catalog, deepWater));

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 2000; i++)
            {
                MaritimeControlInput h = MaritimeRouteAutopilot.ComputeHelm(sub, catalog, ref state, deepWater, 0.1, hostileAircraftNearby: false);
                sub.Step(in h, deepWater, 0.0, 0.0, 0.1);
            }
        });
        Assert.Equal(0, alloc);
    }

    [Fact]
    public void WorldTrafficDirector_MaritimeWriteBackPreservesContinuityAndFrontlineShifts()
    {
        string root = RepoRoot();
        FrontlineCatalog frontlines = FrontlineCatalog.Load(Path.Combine(root, "game", "assets", "traffic", "frontlines.json"));

        // Verify FrontlineCatalog resolves historical shifts at key European maritime ports.
        Assert.Equal(TrafficFaction.Axis, frontlines.ResolveFaction(new MissionDate(1942, 6, 15), -1.62, 49.65)); // Cherbourg 1942
        Assert.Equal(TrafficFaction.Allies, frontlines.ResolveFaction(new MissionDate(1944, 8, 15), -1.62, 49.65)); // Cherbourg late 1944
        Assert.Equal(TrafficFaction.Axis, frontlines.ResolveFaction(new MissionDate(1942, 6, 15), 14.22, 40.78)); // Naples 1942
        Assert.Equal(TrafficFaction.Allies, frontlines.ResolveFaction(new MissionDate(1944, 6, 6), 14.22, 40.78)); // Naples 1944
        Assert.Equal(TrafficFaction.Allies, frontlines.ResolveFaction(new MissionDate(1944, 6, 6), 9.96, 37.33)); // Bizerte 1944

        // Verify WorldTrafficDirector ExternalMacro + TrySetActorRouteState lossless demotion continuity.
        MaritimeLane[] lanes = [new(1u, 0u, 2, 20, MaritimeLaneKind.NavalPatrol, TrafficFaction.Allies, 0, 0, 1UL)];
        MaritimeWaypoint[] wps = [new(0.0, 0.0, 800, 4000), new(0.0, 20_000.0, 800, 4000)];
        var laneCatalog = new MaritimeLaneCatalog(lanes, wps, [1], [["destroyer"]], [false]);
        var director = new WorldTrafficDirector(99UL, new MissionDate(1944, 6, 6), TrafficDensityPreset.Medium, 16, 10, maritimeLanes: laneCatalog);

        int idx = director.RegisterActor(new TrafficActorRecord
        {
            ActorId = 777UL,
            RouteId = 0u,
            ProgressMeters = 1000.0,
            EastMeters = 0.0,
            NorthMeters = 1000.0,
            SpeedCmS = 800,
            Domain = TrafficDomain.Sea,
            Faction = TrafficFaction.Allies,
            AliveMask = 1,
        }, routeLengthMeters: 20_000.0, headingRad: 0.0, externalMacro: true);

        TrafficPlayerFocus[] focus = [new(0.0, 50_000.0, 500.0)];
        director.Tick(100u, 10.0, focus);
        // ExternalMacro prevented director drift while promoted.
        Assert.Equal(1000.0, director.GetActor(idx).NorthMeters, 1e-6);

        // Simulate demotion write-back at (120, 4200) reversing with damage.
        Assert.True(director.TrySetActorRouteState(idx, 0u, 4200.0, reverse: true, 120.0, 4200.0, 0, DeterministicMath.Pi, 800));
        Assert.True(director.TrySyncActorDamage(idx, 1, 12345, inCombat: false, 100u));
        Assert.True(director.TrySetExternalMacro(idx, false));

        director.Tick(200u, 10.0, focus);
        ref readonly TrafficActorRecord afterMacro = ref director.GetActor(idx);
        Assert.True(director.IsActorReversing(idx));
        Assert.Equal(4200.0 - 80.0, afterMacro.ProgressMeters, 1e-3);
        Assert.Equal(12345, afterMacro.DamageSummary);
    }
}
