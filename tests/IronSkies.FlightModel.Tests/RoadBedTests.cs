using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0070: roads lie on the drawn terrain triangles, neither under nor over them.</summary>
public sealed class RoadBedTests
{
    private const double Lift = 0.43;       // narrowest class, spec 0030
    private const double ChunkLift = 0.35;  // terrain mesh lift

    private sealed class RoughGround : IGroundSurface
    {
        public double HeightAt(double east, double north) =>
            40.0 + 6.0 * DeterministicMath.Sin(east * 0.021) * DeterministicMath.Cos(north * 0.017)
            + 1.2 * DeterministicMath.Sin(east * 0.071 + north * 0.053);
    }

    private sealed class SideSlope : IGroundSurface
    {
        public double HeightAt(double east, double north) => 0.2 * north;
    }

    private static float[] Line(double headingRad) =>
    [
        0f, 0f,
        (float)(700.0 * DeterministicMath.Sin(headingRad)), (float)(700.0 * DeterministicMath.Cos(headingRad)),
        (float)(1_400.0 * DeterministicMath.Sin(headingRad + 0.25)), (float)(1_400.0 * DeterministicMath.Cos(headingRad + 0.25)),
    ];

    [Theory]
    [InlineData(0.0, 2.0)]
    [InlineData(0.6, 3.0)]
    [InlineData(2.2, 4.0)]
    [InlineData(-1.1, 3.0)]
    [InlineData(-0.7853981633974483, 3.0)] // along the triangle diagonals
    public void SimplifiedRoad_FollowsTheDrawnGround(double headingRad, double half)
    {
        var ground = new RoughGround();
        var samples = new List<DrapedSample>();
        RoadBed.Drape(ground, Line(headingRad), -700.0, 300.0, half, Lift, samples);
        var kept = new List<DrapedSample>();
        StructureStreamingMath.SimplifyDrapedSamples(samples, kept, maxCutM: RoadBed.MaxChordCutM);
        Assert.True(kept.Count < samples.Count);

        double lowest = double.MaxValue, highest = double.MinValue;
        for (int i = 0; i + 1 < kept.Count; i++)
        {
            DrapedSample a = kept[i], b = kept[i + 1];
            double de = b.East - a.East, dn = b.North - a.North;
            double length = DeterministicMath.Sqrt(de * de + dn * dn);
            for (double t = 0.0; t <= 1.0; t += 0.02)
            for (double side = -1.0; side <= 1.0; side += 0.5)
            {
                double y = a.Y + (b.Y - a.Y) * t + side * (a.Bank + (b.Bank - a.Bank) * t);
                double e = a.East + de * t - dn / length * half * side;
                double n = a.North + dn * t + de / length * half * side;
                double clear = y - (RoadBed.HeightAt(ground, e, n) + ChunkLift);
                lowest = DeterministicMath.Min(lowest, clear);
                highest = DeterministicMath.Max(highest, clear);
            }
        }

        Assert.True(lowest > -0.02, $"road sinks {-lowest:F3} m into the ground");
        Assert.True(highest < 0.45, $"road floats {highest:F3} m above the ground");
    }

    [Fact]
    public void RoadAcrossASlope_LeansInsteadOfFloating()
    {
        var samples = new List<DrapedSample>();
        RoadBed.Drape(new SideSlope(), [0f, 0f, 300f, 0f], 0.0, 0.0, 3.0, Lift, samples);
        foreach (DrapedSample s in samples)
        {
            Assert.Equal(Lift, s.Y, 9);
            Assert.Equal(0.6, s.Bank, 9); // left edge is uphill
        }
    }

    [Fact]
    public void Drape_AllocatesNothing_OnceTheListHasGrown()
    {
        var ground = new RoughGround();
        float[] line = Line(0.6);
        var samples = new List<DrapedSample>(2_048);
        Assert.Equal(0, AllocationProbe.MinAllocatedBytes(
            () => RoadBed.Drape(ground, line, 0.0, 0.0, 3.0, Lift, samples)));
    }

    /// <summary>A stream bed 2 m under the banks between east 97 and 105.</summary>
    private sealed class Stream : IGroundSurface, IMappedWater
    {
        public double WaterM = 9.5;

        public double HeightAt(double east, double north) => InWater(east) ? 8.0 : 10.0;

        public bool TryGetMappedWater(double east, double north, out double surface)
        {
            surface = WaterM;
            return InWater(east);
        }

        public bool MayHoldMappedWater(double minEast, double minNorth, double maxEast, double maxNorth) =>
            minEast <= 105.0 && maxEast >= 97.0;

        private static bool InWater(double east) => east is >= 97.0 and <= 105.0;
    }

    [Theory]
    [InlineData(9.5)]
    [InlineData(13.0)] // canal above the fields: the road needs ramps
    public void RoadOverAStream_StaysAboveTheWater_WithGentleRamps(double water)
    {
        var ground = new Stream { WaterM = water };
        var samples = new List<DrapedSample>();
        var crossings = new List<RoadWaterCrossing>();
        RoadBed.Drape(ground, [0f, 7f, 300f, 7f], 0.0, 0.0, 3.0, Lift, samples, crossings);

        RoadWaterCrossing crossing = Assert.Single(crossings);
        Assert.Equal(water, crossing.WaterM, 9);
        Assert.InRange(crossing.StartAlong, 97.0, 101.0);
        Assert.InRange(crossing.EndAlong, 101.0, 105.0);
        for (int i = 0; i + 1 < samples.Count; i++)
        {
            DrapedSample a = samples[i], b = samples[i + 1];
            double grade = DeterministicMath.Abs(b.Y - a.Y) / (b.Along - a.Along);
            Assert.True(grade <= RoadBed.WaterRampGrade + 1e-9, $"grade {grade:F3} at {a.Along:F0} m");
            if (a.Along is >= 97.0 and <= 105.0)
            {
                Assert.True(a.Y >= water + RoadBed.WaterClearanceM);
            }
        }

        Assert.Equal(10.0 + Lift, samples[0].Y, 9);
        Assert.Equal(10.0 + Lift, samples[^1].Y, 9);
    }

    [Fact]
    public void RailBedOverAStream_StaysAboveTheWater()
    {
        var ground = new Stream();
        for (double east = 60.0; east < 140.0; east += 0.5)
        {
            double height = new RailBed().HeightAt(ground, east, 7.0);
            Assert.True(height >= 9.5);
            Assert.Equal(height, RailBed.Around(ground, east + 4.0, 7.0, 4.0).HeightAt(ground, east, 7.0));
        }
    }
}
