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

    [Fact]
    public void SimplifyDrapedSamplesReuseOverloadMatchesAndReusesDestination()
    {
        var samples = new List<DrapedSample>();
        for (int i = 0; i <= 10; i++)
        {
            samples.Add(new DrapedSample(i * 25.0, 0.0, i * 25.0, 10.0));
        }

        var reused = new List<DrapedSample> { new(999, 999, 999, 999) };
        StructureStreamingMath.SimplifyDrapedSamples(samples, reused);
        List<DrapedSample> alloc = StructureStreamingMath.SimplifyDrapedSamples(samples);
        Assert.Equal(alloc, reused);
    }

    [Fact]
    public void IsStrictlyOpaqueRespectsMarginFadeInAndVerticalCompression()
    {
        // Cell buildings: no fade-in (fadeInEnd = -1), fadeOutStart = 4000, halfDiag ~ 1414.2.
        const double cellHalfDiag = 1414.21356;
        // 2000 + 1414.21356 + 250 = 3664.21356, sqrt(3664.21^2 + (0.35*500)^2) ~ 3668.39 <= 4000 -> opaque
        Assert.True(StructureStreamingMath.IsStrictlyOpaque(2000.0, cellHalfDiag, 500.0, -1.0, 4000.0));
        // 2350 + 1414.21 + 250 = 4014.21 > 4000 -> must stay on fade shader
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(2350.0, cellHalfDiag, 500.0, -1.0, 4000.0));
        // High altitude pushes compressed d_lod past 4000 even when horizMax = 3964.21
        Assert.True(StructureStreamingMath.IsStrictlyOpaque(2300.0, cellHalfDiag, 500.0, -1.0, 4000.0));
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(2300.0, cellHalfDiag, 2000.0, -1.0, 4000.0));

        // L2 block quadrant: fadeInEnd = 6000, fadeOutStart = 14000, halfDiag ~ 2828.4.
        const double blockQuadHalfDiag = 2828.427;
        // minDist = 9200 - 2828.427 - 250 = 6121.573 >= 6000; maxDist ~ 12279.7 <= 14000 -> opaque
        Assert.True(StructureStreamingMath.IsStrictlyOpaque(9200.0, blockQuadHalfDiag, 500.0, 6000.0, 14000.0));
        // Too close to L1/L2 handover: minDist = 9000 - 2828.427 - 250 = 5921.57 < 6000 -> fade
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(9000.0, blockQuadHalfDiag, 500.0, 6000.0, 14000.0));
        // Too close to L2 far fade: maxDist = 11000 + 2828.427 + 250 = 14078.4 > 14000 -> fade
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(11000.0, blockQuadHalfDiag, 500.0, 6000.0, 14000.0));

        // Non-finite inputs safely return false.
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(double.NaN, 100.0, 500.0, -1.0, 4000.0));
        Assert.False(StructureStreamingMath.IsStrictlyOpaque(1000.0, double.PositiveInfinity, 500.0, -1.0, 4000.0));
    }

    [Fact]
    public void WallQuadWindingHandlesCcwOuterCwOuterCwHoleAndCcwHole()
    {
        // Test every edge of 4 square configurations in ENU (East, North) mapped to Godot (E, Y, -N).
        // 1) CCW outer square (area2 > 0): outward air is outside [0,10]^2.
        AssertWallRingMatchesOutward(
            new float[] { 0, 0, 10, 0, 10, 10, 0, 10 },
            isHole: false,
            expectedAreaSign: 1,
            expectedOutwardSignFromCentroid: 1);

        // 2) CW outer square (area2 < 0): outward air is still outside [0,10]^2.
        AssertWallRingMatchesOutward(
            new float[] { 0, 0, 0, 10, 10, 10, 10, 0 },
            isHole: false,
            expectedAreaSign: -1,
            expectedOutwardSignFromCentroid: 1);

        // 3) CW courtyard hole inside CCW outer (area2 < 0): outward air is INSIDE the courtyard [2,8]^2 (toward centroid).
        AssertWallRingMatchesOutward(
            new float[] { 2, 2, 2, 8, 8, 8, 8, 2 },
            isHole: true,
            expectedAreaSign: -1,
            expectedOutwardSignFromCentroid: -1);

        // 4) Unoriented CCW courtyard hole (area2 > 0): outward air is still INSIDE the courtyard (toward centroid).
        AssertWallRingMatchesOutward(
            new float[] { 2, 2, 8, 2, 8, 8, 2, 8 },
            isHole: true,
            expectedAreaSign: 1,
            expectedOutwardSignFromCentroid: -1);
    }

    [Fact]
    public void TopFacingTriangleCanonicalizesToPositiveYForGodotCullBack()
    {
        // Godot CW top-facing triangle: a=(0,0), b=(0,-1), c=(1,0) -> (c-a)x(b-a) = (1,0,0)x(0,0,-1) = +Y.
        Assert.False(StructureStreamingMath.ShouldFlipTopFacingToCw(0, 0, 0, -1, 1, 0));

        // Inverted (CCW from above): a=(0,0), b=(1,0), c=(0,-1) -> must flip!
        Assert.True(StructureStreamingMath.ShouldFlipTopFacingToCw(0, 0, 1, 0, 0, -1));
    }

    private static void AssertWallRingMatchesOutward(
        float[] ringEn,
        bool isHole,
        int expectedAreaSign,
        int expectedOutwardSignFromCentroid)
    {
        int n = ringEn.Length / 2;
        double area2 = StructureStreamingMath.ComputeRingSignedArea2(ringEn, 0, n);
        Assert.Equal(expectedAreaSign, System.Math.Sign(area2));

        float ce = 0.0f, cn = 0.0f;
        for (int i = 0; i < n; i++)
        {
            ce += ringEn[i * 2];
            cn += ringEn[i * 2 + 1];
        }
        ce /= n;
        cn /= n;

        bool flip = StructureStreamingMath.ShouldFlipWallQuadToCw(area2, isHole);
        for (int i = 0; i < n; i++)
        {
            int j = (i + 1) % n;
            float ae = ringEn[i * 2], an = ringEn[i * 2 + 1];
            float be = ringEn[j * 2], bn = ringEn[j * 2 + 1];

            // Godot coordinates: X = E, Y = up, Z = -N.
            float a0x = ae, a0y = 0.0f, a0z = -an;
            float b0x = be, b0y = 0.0f, b0z = -bn;
            float a1x = ae, a1y = 5.0f, a1z = -an;
            float b1x = be, b1y = 5.0f, b1z = -bn;

            // True outward normal points away from centroid for outer rings, toward centroid for holes.
            float midX = 0.5f * (a0x + b0x);
            float midZ = 0.5f * (a0z + b0z);
            float nx = expectedOutwardSignFromCentroid * (midX - ce);
            float nz = expectedOutwardSignFromCentroid * (midZ - (-cn));

            if (!flip)
            {
                Assert.False(StructureStreamingMath.ShouldFlipToCw(
                    a0x, a0y, a0z, b0x, b0y, b0z, b1x, b1y, b1z, nx, 0.0f, nz));
                Assert.False(StructureStreamingMath.ShouldFlipToCw(
                    a0x, a0y, a0z, b1x, b1y, b1z, a1x, a1y, a1z, nx, 0.0f, nz));
            }
            else
            {
                Assert.False(StructureStreamingMath.ShouldFlipToCw(
                    a0x, a0y, a0z, b1x, b1y, b1z, b0x, b0y, b0z, nx, 0.0f, nz));
                Assert.False(StructureStreamingMath.ShouldFlipToCw(
                    a0x, a0y, a0z, a1x, a1y, a1z, b1x, b1y, b1z, nx, 0.0f, nz));
            }
        }
    }
}
