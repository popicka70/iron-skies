using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class StructureStreamingMathTests
{
    [Fact]
    public void ComputeVisibilityRangeEndTightensLowAltitudeAndExpandsWithClimb()
    {
        float nearBuilding500 = StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, 500.0f);
        float nearRoad500 = StructureStreamingMath.ComputeVisibilityRangeEnd(5500.0f, 2000.0f, 500.0f);
        float block8000At500 = StructureStreamingMath.ComputeVisibilityRangeEnd(21000.0f, 8000.0f, 500.0f);

        Assert.InRange(nearBuilding500, 7600.0f, 7620.0f);
        Assert.InRange(nearRoad500, 7100.0f, 7120.0f);
        Assert.True(block8000At500 < 27000.0f);

        float nearBuilding8000 = StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, 8000.0f);
        Assert.True(nearBuilding8000 > nearBuilding500);
        Assert.True(nearBuilding8000 <= 12000.0f);

        // Extremely high altitude is capped at the legacy ceiling.
        float nearBuildingHigh = StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, 20000.0f);
        Assert.Equal(12000.0f, nearBuildingHigh, 3);

        // Non-finite and negative AGL are safely clamped.
        float nearBuildingZero = StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, 0.0f);
        Assert.Equal(nearBuildingZero, StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, -100.0f), 3);
        Assert.Equal(nearBuildingZero, StructureStreamingMath.ComputeVisibilityRangeEnd(6000.0f, 2000.0f, float.NaN), 3);
    }

    [Fact]
    public void SimplifyDrapedSamplesCollapsesFlatStraightRunsAndPreservesUv()
    {
        // 500 m straight flat road sampled every 25 m (21 samples).
        var samples = new List<DrapedSample>(21);
        for (int i = 0; i <= 20; i++)
        {
            double along = i * 25.0;
            samples.Add(new DrapedSample(along, 100.0, along, 42.5));
        }

        List<DrapedSample> cellSimplified = StructureStreamingMath.SimplifyDrapedSamples(
            samples,
            StructureStreamingMath.CellRoadMaxSpanMeters,
            StructureStreamingMath.RoadMaxHorizErrorMeters,
            StructureStreamingMath.CellRoadMaxVertErrorMeters);

        // 500 m with maxSpan 120 m (4 * 25 m = 100 m per span) -> 6 samples (0, 100, 200, 300, 400, 500).
        Assert.Equal(6, cellSimplified.Count);
        Assert.Equal(samples[0], cellSimplified[0]);
        Assert.Equal(samples[^1], cellSimplified[^1]);
        for (int i = 0; i < cellSimplified.Count; i++)
        {
            Assert.Equal(cellSimplified[i].East, cellSimplified[i].Along, 10);
        }

        // 8 km block tolerance (250 m max span -> 10 * 25 m = 250 m per span) -> 3 samples (0, 250, 500).
        List<DrapedSample> blockSimplified = StructureStreamingMath.SimplifyDrapedSamples(
            samples,
            StructureStreamingMath.BlockRoadMaxSpanMeters,
            StructureStreamingMath.RoadMaxHorizErrorMeters,
            StructureStreamingMath.BlockRoadMaxVertErrorMeters);
        Assert.Equal(3, blockSimplified.Count);
        Assert.Equal(0.0, blockSimplified[0].Along, 10);
        Assert.Equal(250.0, blockSimplified[1].Along, 10);
        Assert.Equal(500.0, blockSimplified[2].Along, 10);
    }

    [Fact]
    public void SimplifyDrapedSamplesPreservesCurvesAndHillyRelief()
    {
        // Curved road: lateral bend > 0.15 m every 25 m keeps all samples.
        var curved = new List<DrapedSample>();
        double along = 0.0;
        double prevE = 0.0;
        double prevN = 0.0;
        for (int i = 0; i <= 10; i++)
        {
            double angle = i * 0.12;
            double e = 150.0 * System.Math.Sin(angle);
            double n = 150.0 * (1.0 - System.Math.Cos(angle));
            if (i > 0)
            {
                along += System.Math.Sqrt((e - prevE) * (e - prevE) + (n - prevN) * (n - prevN));
            }
            curved.Add(new DrapedSample(e, n, along, 10.0));
            prevE = e;
            prevN = n;
        }

        List<DrapedSample> keptCurved = StructureStreamingMath.SimplifyDrapedSamples(curved);
        Assert.Equal(curved.Count, keptCurved.Count);

        // Straight road over rolling hills (vertical crest deviation > 0.15 m).
        var hilly = new List<DrapedSample>();
        for (int i = 0; i <= 12; i++)
        {
            double d = i * 25.0;
            double y = 10.0 + 3.0 * System.Math.Sin(i * System.Math.PI / 4.0);
            hilly.Add(new DrapedSample(d, 0.0, d, y));
        }

        List<DrapedSample> keptHilly = StructureStreamingMath.SimplifyDrapedSamples(hilly);
        Assert.True(keptHilly.Count >= 11);
        Assert.Equal(hilly[0], keptHilly[0]);
        Assert.Equal(hilly[^1], keptHilly[^1]);
    }
}
