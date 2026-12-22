using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0069: the rail bed clears the terrain triangles across the whole track width.</summary>
public sealed class RailBedTests
{
    /// <summary>Broken hill country: metres of relief between neighbouring lattice points.</summary>
    private sealed class RoughGround : IGroundSurface
    {
        public double HeightAt(double east, double north) =>
            40.0 + 6.0 * DeterministicMath.Sin(east * 0.021) * DeterministicMath.Cos(north * 0.017)
            + 2.5 * DeterministicMath.Sin(east * 0.071 + north * 0.053);
    }

    private static double DrawnTerrain(IGroundSurface g, double e, double n)
    {
        const double s = 25.0;
        double x = System.Math.Floor(e / s), y = System.Math.Floor(n / s);
        double fx = e / s - x, fy = n / s - y;
        double b = g.HeightAt((x + 1) * s, y * s), c = g.HeightAt(x * s, (y + 1) * s);
        if (fx + fy <= 1.0)
        {
            double a = g.HeightAt(x * s, y * s);
            return a + (b - a) * fx + (c - a) * fy;
        }

        double d = g.HeightAt((x + 1) * s, (y + 1) * s);
        return d + (c - d) * (1.0 - fx) + (b - d) * (1.0 - fy);
    }

    [Theory]
    [InlineData(0.0)]
    [InlineData(0.6)]
    [InlineData(2.2)]
    [InlineData(-1.1)]
    public void SimplifiedTrack_NeverDropsIntoTheDrawnTerrain(double headingRad)
    {
        var ground = new RoughGround();
        var bed = new RailBed();
        double de = DeterministicMath.Sin(headingRad), dn = DeterministicMath.Cos(headingRad);
        var samples = new List<DrapedSample>();
        for (double s = 0.0; s <= 2_000.0; s += RailBed.SampleStepM)
        {
            double e = -700.0 + de * s, n = 300.0 + dn * s;
            samples.Add(new DrapedSample(e, n, s, bed.HeightAt(ground, e, n)));
        }

        var kept = new List<DrapedSample>();
        StructureStreamingMath.SimplifyDrapedSamples(samples, kept, maxCutM: RailBed.MaxChordCutM);
        Assert.True(kept.Count < samples.Count);

        double deepest = 0.0;
        for (int i = 0; i + 1 < kept.Count; i++)
        {
            DrapedSample a = kept[i], b = kept[i + 1];
            for (double t = 0.0; t <= 1.0; t += 0.02)
            {
                double y = a.Y + (b.Y - a.Y) * t;
                for (double side = -1.9; side <= 1.9; side += 0.95)
                {
                    double e = a.East + (b.East - a.East) * t + dn * side;
                    double n = a.North + (b.North - a.North) * t - de * side;
                    deepest = System.Math.Max(deepest, DrawnTerrain(ground, e, n) - y);
                }
            }
        }

        // The rails ride 0.25 m above the drawn mesh; the bed itself may be cut by less than that.
        Assert.True(deepest < 0.20, $"rail bed cut {deepest:F3} m into the terrain");
    }

    [Fact]
    public void HeightAt_IsPositionOnly_AndAllocatesNothing()
    {
        var ground = new RoughGround();
        var warm = new RailBed();
        warm.HeightAt(ground, -3_000.0, 9_000.0);
        double fromWarm = warm.HeightAt(ground, 123.4, -56.7);
        Assert.Equal(new RailBed().HeightAt(ground, 123.4, -56.7), fromWarm);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            var bed = new RailBed();
            for (int i = 0; i < 200; i++)
            {
                bed.HeightAt(ground, i * 7.0, i * 3.0);
            }
        });
        Assert.Equal(0, allocated);
    }
}
