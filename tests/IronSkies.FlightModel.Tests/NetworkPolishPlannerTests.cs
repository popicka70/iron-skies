using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class NetworkPolishPlannerTests
{
    private static StructureCell.Data MakeData(params StructureCell.Line[] lines) => new()
    {
        X = 0,
        Y = 0,
        Lines = lines,
    };

    private static StructureCell.Line MakeLine(
        StructureCell.LineKind kind,
        float width,
        float[] points,
        byte flags = 0,
        StructureCell.Bridge bridge = StructureCell.Bridge.None) => new()
    {
        Kind = kind,
        Width = width,
        Points = points,
        Flags = flags,
        Bridge = bridge,
    };

    [Fact]
    public void JunctionCaps_EndpointToEndpointThreeWayTJunction_EmitsCapWithHighestClass()
    {
        // Primary road split at (500, 500) met by a Tertiary stem heading North.
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 300f, 500f, 500f, 500f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 500f, 500f, 700f, 500f }),
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new[] { 500f, 500f, 500f, 650f }));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data, 1000.0, 2000.0);

        JunctionCapPlan cap = Assert.Single(plan.JunctionCaps);
        Assert.Equal(1500.0, cap.East, 6);
        Assert.Equal(2500.0, cap.North, 6);
        Assert.Equal(StructureCell.LineKind.Primary, cap.HighestKind);
        Assert.Equal(
            NetworkPolishPlanner.LineLift(StructureCell.LineKind.Primary) - NetworkPolishPlanner.CapEpsilonMeters,
            cap.SurfaceLift, 6);
        Assert.True(cap.Radius >= 3.75);
    }

    [Fact]
    public void JunctionCaps_EndpointToSegmentTJunction_DetectsInteriorJoin()
    {
        // Through Secondary road (0, 500) -> (400, 500); Minor stem terminates 0.4 m off its centerline.
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 0f, 500f, 400f, 500f }),
            MakeLine(StructureCell.LineKind.Minor, 4.5f, new[] { 200f, 500.4f, 200f, 650f }));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data);

        JunctionCapPlan cap = Assert.Single(plan.JunctionCaps);
        Assert.Equal(200.0, cap.East, 3);
        Assert.Equal(500.0, cap.North, 3);
        Assert.Equal(StructureCell.LineKind.Secondary, cap.HighestKind);
        Assert.True(cap.SurfaceLift < NetworkPolishPlanner.LineLift(StructureCell.LineKind.Secondary));
        Assert.True(cap.SurfaceLift > NetworkPolishPlanner.LineLift(StructureCell.LineKind.Minor));
    }

    [Fact]
    public void JunctionCaps_FourWayCrossroads_EmitsSingleCapWithHighestSurface()
    {
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 0f, 100f, 100f, 100f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 100f, 100f, 200f, 100f }),
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 100f, 0f, 100f, 100f }),
            MakeLine(StructureCell.LineKind.Minor, 4.5f, new[] { 100f, 100f, 100f, 200f }));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data);

        JunctionCapPlan cap = Assert.Single(plan.JunctionCaps);
        Assert.Equal(100.0, cap.East, 6);
        Assert.Equal(100.0, cap.North, 6);
        Assert.Equal(StructureCell.LineKind.Primary, cap.HighestKind);
    }

    [Fact]
    public void JunctionCaps_CollinearChunkSplitProducesZeroCaps_SharpBendProducesCap()
    {
        var straightSplit = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 0f, 0f, 500f, 0f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 500f, 0f, 1000f, 0f }));
        Assert.Empty(NetworkPolishPlanner.Plan(straightSplit).JunctionCaps);

        var sharpBend = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 0f, 0f, 500f, 0f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 500f, 0f, 700f, 200f }));
        Assert.Single(NetworkPolishPlanner.Plan(sharpBend).JunctionCaps);
    }

    [Fact]
    public void LevelCrossings_SkewedRoadRailIntersection_EmitsSkewedDeckAndOppositePosts()
    {
        // Road runs East-West at North=500; Rail runs NE-SW at 45 deg passing through (500, 500).
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 300f, 500f, 700f, 500f }),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 400f, 400f, 600f, 600f }));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data);

        Assert.Empty(plan.JunctionCaps);
        LevelCrossingPlan lc = Assert.Single(plan.LevelCrossings);
        Assert.Equal(500.0, lc.CenterEast, 4);
        Assert.Equal(500.0, lc.CenterNorth, 4);
        Assert.True(lc.DeckLift > lc.RailLift);
        Assert.True(lc.RailLift > lc.RoadLift);

        // Skew factor for 45 deg is sqrt(2) ~= 1.4142: deck extends wider along both axes.
        double expectedSkew = DeterministicMath.Sqrt(2.0);
        Assert.Equal(NetworkPolishPlanner.StandardRailDeckHalfMeters * expectedSkew, lc.StepAlongRoad, 3);
        Assert.Equal((6.5 * 0.5 + NetworkPolishPlanner.CrossingDeckMarginAlongRoadMeters) * expectedSkew,
            lc.StepAlongRail, 3);

        // Posts sit on opposite sides of both the road and the railway.
        Assert.True(lc.Post1East < 500.0 && lc.Post1North < 500.0);
        Assert.True(lc.Post2East > 500.0 && lc.Post2North > 500.0);
        Assert.Equal(0.0, (lc.Post1East + lc.Post2East) * 0.5 - 500.0, 4);
        Assert.Equal(0.0, (lc.Post1North + lc.Post2North) * 0.5 - 500.0, 4);

        // Posts stay well outside the rail corridor and road corridor.
        double distPost1ToRail = DeterministicMath.Abs(lc.Post1East - lc.Post1North) / DeterministicMath.Sqrt(2.0);
        Assert.True(distPost1ToRail > 1.9 + 1.0);
        Assert.True(DeterministicMath.Abs(lc.Post1North - 500.0) > 3.25 + 0.5);
    }

    [Fact]
    public void BridgeExclusions_BridgesProduceNoCapsCrossingsOrEmbankments()
    {
        var data = MakeData(
            // Road bridge crossing a ground rail, plus rail bridge crossing a ground road.
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 100f, 200f, 300f, 200f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.StoneArch),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 200f, 100f, 200f, 300f }),
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 500f, 100f, 500f, 300f }),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 400f, 200f, 600f, 200f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.Truss),
            // Two road bridges meeting at (800, 200) must not get a ground junction cap.
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 700f, 200f, 800f, 200f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.Girder),
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 800f, 200f, 800f, 300f },
                flags: StructureCell.LineBridge, bridge: StructureCell.Bridge.Girder));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data);

        Assert.Empty(plan.JunctionCaps);
        Assert.Empty(plan.LevelCrossings);
        // Only the one non-bridge rail line gets an embankment run.
        RailEmbankmentRun emb = Assert.Single(plan.Embankments);
        Assert.Equal(200.0, plan.EmbankmentNodes[emb.StartNode].East, 4);
    }

    [Fact]
    public void RailEmbankments_NonBridgeRailGetsDensifiedSlopedShoulders()
    {
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 0f, 0f, 100f, 0f, 100f, 50f }));

        NetworkPolishPlan plan = NetworkPolishPlanner.Plan(data);

        RailEmbankmentRun run = Assert.Single(plan.Embankments);
        Assert.Equal(1.9, run.HalfTop, 6);
        Assert.Equal(1.9 + NetworkPolishPlanner.EmbankmentShoulderMeters, run.HalfFoot, 6);
        Assert.Equal(NetworkPolishPlanner.LineLift(StructureCell.LineKind.Rail), run.Lift, 6);
        // 100 m / 6.25 m = 16 steps + 50 m / 6.25 m = 8 steps => 25 nodes (same points as the ribbon).
        Assert.Equal(25, run.NodeCount);
        // First node points West->East so left normal is (0, +1).
        RailEmbankmentNode first = plan.EmbankmentNodes[run.StartNode];
        Assert.Equal(0.0, first.NormalEast, 6);
        Assert.Equal(1.0, first.NormalNorth, 6);
        // Bend at (100, 0) has mitred normal scaled by <= 2x.
        RailEmbankmentNode bend = plan.EmbankmentNodes[run.StartNode + 16];
        Assert.Equal(100.0, bend.East, 6);
        Assert.Equal(0.0, bend.North, 6);
        Assert.True(bend.NormalEast < -0.5);
        Assert.True(bend.NormalNorth > 0.5);
    }

    [Fact]
    public void Plan_FlatAndGlobeOriginParity_AndPolylineReversalDeterminism()
    {
        var forward = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 100f, 200f, 300f, 200f }),
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new[] { 200f, 200f, 200f, 350f }),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 150f, 100f, 150f, 300f }));

        var reversed = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 300f, 200f, 100f, 200f }),
            MakeLine(StructureCell.LineKind.Tertiary, 5.5f, new[] { 200f, 350f, 200f, 200f }),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 150f, 300f, 150f, 100f }));

        const double originE = -8000.0;
        const double originN = 16000.0;

        NetworkPolishPlan flatPlan = NetworkPolishPlanner.Plan(forward, 0.0, 0.0);
        NetworkPolishPlan shiftedPlan = NetworkPolishPlanner.Plan(forward, originE, originN);
        NetworkPolishPlan reversedPlan = NetworkPolishPlanner.Plan(reversed, 0.0, 0.0);

        // Origin shift translates all planned coordinates identically (flat vs globe anchor origin).
        Assert.Equal(flatPlan.JunctionCaps.Count, shiftedPlan.JunctionCaps.Count);
        Assert.Equal(flatPlan.JunctionCaps[0].East + originE, shiftedPlan.JunctionCaps[0].East, 6);
        Assert.Equal(flatPlan.JunctionCaps[0].North + originN, shiftedPlan.JunctionCaps[0].North, 6);
        Assert.Equal(flatPlan.JunctionCaps[0].SurfaceLift, shiftedPlan.JunctionCaps[0].SurfaceLift, 6);

        Assert.Equal(flatPlan.LevelCrossings.Count, shiftedPlan.LevelCrossings.Count);
        Assert.Equal(flatPlan.LevelCrossings[0].CenterEast + originE, shiftedPlan.LevelCrossings[0].CenterEast, 6);
        Assert.Equal(flatPlan.LevelCrossings[0].Post1East + originE, shiftedPlan.LevelCrossings[0].Post1East, 6);
        Assert.Equal(flatPlan.LevelCrossings[0].Post2North + originN, shiftedPlan.LevelCrossings[0].Post2North, 6);

        // Reversing polyline vertex order preserves crossing & cap geometry bit-for-bit.
        Assert.Equal(flatPlan.JunctionCaps, reversedPlan.JunctionCaps);
        Assert.Equal(flatPlan.LevelCrossings, reversedPlan.LevelCrossings);
        Assert.Equal(flatPlan.Embankments.Count, reversedPlan.Embankments.Count);
    }

    [Fact]
    public void Plan_SteadyStateWithReusableWorkspace_DoesNotAllocate()
    {
        var data = MakeData(
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 0f, 500f, 500f, 500f }),
            MakeLine(StructureCell.LineKind.Primary, 7.5f, new[] { 500f, 500f, 1000f, 500f }),
            MakeLine(StructureCell.LineKind.Secondary, 6.5f, new[] { 500f, 500f, 500f, 900f }),
            MakeLine(StructureCell.LineKind.Minor, 4.5f, new[] { 250f, 500f, 250f, 750f }),
            MakeLine(StructureCell.LineKind.Rail, 3.8f, new[] { 750f, 100f, 750f, 900f }));

        var plan = new NetworkPolishPlan();
        var workspace = new NetworkPolishWorkspace();
        for (int i = 0; i < 64; i++)
        {
            NetworkPolishPlanner.Plan(data, 0.0, 0.0, plan, workspace);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 200; i++)
            {
                NetworkPolishPlanner.Plan(data, 0.0, 0.0, plan, workspace);
            }
        });

        Assert.Equal(0L, allocated);
    }
}
