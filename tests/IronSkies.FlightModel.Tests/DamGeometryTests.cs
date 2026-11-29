using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Dam plan geometry on a synthetic V valley (spec 0009 step 14). The same pure
/// helper feeds LandmarkKit and LandmarkObstacles, so these tests pin the crest
/// level, the abutment cut-off, the arch bow and the obstacle coverage.
/// </summary>
public class DamGeometryTests
{
    private const double CrestWidth = 12.0;
    private const double Length = 200.0;

    /// <summary>V valley running north; the crest runs east-west at north 0.</summary>
    private static double VValley(double east, double north) =>
        0.25 * System.Math.Abs(east) + 0.0 * north;

    /// <summary>Counter-clockwise rectangle: crest length × crest width.</summary>
    private static double[] Ring() => new[]
    {
        -Length * 0.5, -CrestWidth * 0.5,
        Length * 0.5, -CrestWidth * 0.5,
        Length * 0.5, CrestWidth * 0.5,
        -Length * 0.5, CrestWidth * 0.5,
    };

    private sealed class TestGround : IGroundSurface
    {
        private readonly Func<double, double, double> _height;

        public TestGround(Func<double, double, double> height)
        {
            _height = height;
        }

        public double HeightAt(double east, double north) => _height(east, north);
    }

    [Fact]
    public void GravityCrestIsLevelAndWallAtValleyFloorIsHeightPlusFooting()
    {
        DamGeometry.Plan plan = DamGeometry.Compute(Ring(), VValley, 30.0, arch: false,
            upstreamDegrees: 0.0);

        Assert.Equal(25, plan.Segments.Count);   // 200 m / 8 m
        Assert.Equal(0.0, plan.ValleyFloor, 9);
        Assert.Equal(30.0, plan.CrestY, 9);

        foreach (DamGeometry.Segment segment in plan.Segments)
        {
            Assert.Equal(30.0, segment.CrestY, 9);
            Assert.Equal(segment.Notched ? 28.5 : 30.0, segment.TopY, 9);
            Assert.True(segment.BaseY < segment.CrestY);
            Assert.True(segment.GroundMin < plan.CrestY);
        }

        DamGeometry.Segment deepest = plan.Segments[plan.DeepestIndex];
        Assert.Equal(-DamGeometry.Footing, deepest.BaseY, 9);
        Assert.Equal(30.0 + DamGeometry.Footing, deepest.CrestY - deepest.BaseY, 9);

        // The notch is 12 % of the crest and is cut into the deepest segment.
        Assert.True(plan.Segments[plan.DeepestIndex].Notched);
        Assert.Equal(Length * DamGeometry.NotchFraction, plan.NotchWidth, 9);
        Assert.Contains(plan.Segments, segment => segment.Notched);
    }

    [Fact]
    public void GravitySkipsSegmentsWhoseGroundReachesTheCrest()
    {
        // Crest at 20 m on a 0.25 slope: the wall only exists for |east| < 80 m.
        DamGeometry.Plan plan = DamGeometry.Compute(Ring(), VValley, 20.0, arch: false,
            upstreamDegrees: 0.0);

        Assert.NotEmpty(plan.Segments);
        Assert.All(plan.Segments,
            segment => Assert.True(segment.GroundMin < plan.CrestY));
        Assert.True(plan.Segments[0].StartEast > -88.0);
        Assert.True(plan.Segments[^1].EndEast < 88.0);
        Assert.True(plan.Segments.Count < 25);
    }

    [Fact]
    public void ArchBowsTowardTheReservoir()
    {
        DamGeometry.Plan north = DamGeometry.Compute(Ring(), VValley, 30.0, arch: true,
            upstreamDegrees: 0.0);
        DamGeometry.Plan south = DamGeometry.Compute(Ring(), VValley, 30.0, arch: true,
            upstreamDegrees: 180.0);

        Assert.True(north.Arch);
        Assert.Equal(Length * DamGeometry.ArchRiseFraction, north.ArcRise, 6);
        Assert.True(north.UpstreamNorth > 0.99);
        Assert.True(south.UpstreamNorth < -0.99);

        double northCrown = north.Segments.Max(segment =>
            (segment.StartNorth + segment.EndNorth) * 0.5);
        double southCrown = south.Segments.Min(segment =>
            (segment.StartNorth + segment.EndNorth) * 0.5);
        Assert.InRange(northCrown, north.ArcRise - 0.2, north.ArcRise + 0.05);
        Assert.InRange(southCrown, -south.ArcRise - 0.05, -south.ArcRise + 0.2);

        // Constant thickness = crest + 0.12 × local height at the crown.
        DamGeometry.Segment crown = north.Segments.OrderBy(segment =>
            System.Math.Abs((segment.StartEast + segment.EndEast) * 0.5)).First();
        Assert.Equal(CrestWidth + DamGeometry.ArchThicknessFraction * 30.0,
            crown.BaseHalfWidth * 2.0, 6);
        Assert.Equal(crown.CrestHalfWidth, crown.BaseHalfWidth, 9);
    }

    [Fact]
    public void HeuristicPicksTheLowerSideAsUpstream()
    {
        // Flat across the crest, but the south side is 10 m lower at 60 m out.
        double Ground(double east, double north) => VValley(east, north)
            + 0.1 * System.Math.Max(north, 0.0);
        DamGeometry.Plan plan = DamGeometry.Compute(Ring(), Ground, 30.0, arch: false,
            upstreamDegrees: null);
        Assert.True(plan.UpstreamNorth < -0.99);
    }

    [Fact]
    public void ObstacleBoxesCoverTheWallTopAndTheValveHouse()
    {
        var landmark = new LandmarkDefinition
        {
            Key = 0xF000000000000014UL,
            Id = "test-dam",
            Kind = "dam",
            Style = "gravity",
            HeightMeters = 30.0,
            UpstreamDegrees = 0.0,
            CentreEast = 0.0,
            CentreNorth = 0.0,
            Ring = Ring(),
        };

        var ground = new TestGround(VValley);
        ObstacleBox[] boxes = LandmarkObstacles.Build(landmark, ground);
        DamGeometry.Plan plan = DamGeometry.Compute(Ring(), VValley, 30.0,
            arch: false, upstreamDegrees: 0.0);

        // Wall boxes come first, one per segment, then the valve house.
        Assert.Equal(plan.Segments.Count + 1, boxes.Length);
        for (int i = 0; i < plan.Segments.Count; i++)
        {
            DamGeometry.Segment segment = plan.Segments[i];
            ObstacleBox box = boxes[i];
            Assert.True(box.TopZ >= segment.TopY - 1e-9);
            Assert.True(box.BaseZ <= segment.BaseY + 1e-9);

            double upEast = segment.UpstreamEast, upNorth = segment.UpstreamNorth;
            foreach ((double east, double north) in new[]
                     {
                         (segment.StartEast, segment.StartNorth),
                         (segment.EndEast, segment.EndNorth),
                     })
            {
                var upstreamTop = new Vec3(east + upEast * segment.CrestHalfWidth,
                    north + upNorth * segment.CrestHalfWidth, segment.TopY);
                var downstreamTop = new Vec3(east - upEast * segment.CrestHalfWidth,
                    north - upNorth * segment.CrestHalfWidth, segment.TopY);
                Assert.True(box.Contains(upstreamTop));
                Assert.True(box.Contains(downstreamTop));
            }
        }

        Assert.True(boxes[^1].TopZ > plan.CrestY);
    }
}
