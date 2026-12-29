using System;
using System.Collections.Generic;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class FieldBocageModelTests
{
    [Fact]
    public void InvertDeformRecoversExactPreimageAcrossWrapPeriod()
    {
        double maxErr = 0.0;
        for (int iy = -2; iy <= 4; iy++)
        {
            for (int ix = -2; ix <= 4; ix++)
            {
                double x = ix * 1733.5 + 412.25;
                double y = iy * 1911.75 - 821.5;
                (double px, double py) = FieldBocageModel.Deform(x, y);
                (double rx, double ry) = FieldBocageModel.InvertDeform(px, py);
                double err = System.Math.Sqrt((rx - x) * (rx - x) + (ry - y) * (ry - y));
                if (err > maxErr) maxErr = err;
            }
        }

        Assert.True(maxErr < 0.05, $"InvertDeform max residual {maxErr:F4} m exceeded 0.05 m");
    }

    [Fact]
    public void EvaluateFieldAndCandidatesWrapExactlyEvery10240Meters()
    {
        const double period = FieldBocageModel.WrapPeriodMeters;
        double e0 = -41250.0;
        double n0 = -10320.0;

        FieldBorderSample s0 = FieldBocageModel.EvaluateField(e0, -n0, small: 1.0);
        FieldBorderSample s1 = FieldBocageModel.EvaluateField(e0 + period, -(n0 - period), small: 1.0);
        FieldBorderSample s2 = FieldBocageModel.EvaluateField(e0 - 2.0 * period, -(n0 + 3.0 * period), small: 1.0);

        Assert.Equal(s0.HasHedge, s1.HasHedge);
        Assert.Equal(s0.HasHedge, s2.HasHedge);
        Assert.Equal(s0.Turned, s1.Turned);
        Assert.Equal(s0.BlockX, s1.BlockX);
        Assert.Equal(s0.BlockY, s1.BlockY);
        Assert.InRange(System.Math.Abs(s0.EdgeMeters - s1.EdgeMeters), 0.0, 1e-6);
        Assert.InRange(System.Math.Abs(s0.EdgeMeters - s2.EdgeMeters), 0.0, 1e-6);
        Assert.InRange(System.Math.Abs(s0.GateStrength - s1.GateStrength), 0.0, 1e-6);

        var list0 = new List<FieldBocageCandidate>(1024);
        var list1 = new List<FieldBocageCandidate>(1024);
        FieldBocageModel.GenerateCandidates(e0, n0, 600.0, small: 1.0, lonDeg: -0.95, latDeg: 49.08, approxElevMeters: 100.0, list0);
        FieldBocageModel.GenerateCandidates(e0 + period, n0 + period, 600.0, small: 1.0, lonDeg: -0.95, latDeg: 49.08, approxElevMeters: 100.0, list1);

        Assert.True(list0.Count > 100, $"Expected rich bocage candidates in Normandy, got {list0.Count}");
        Assert.Equal(list0.Count, list1.Count);
        for (int i = 0; i < list0.Count; i++)
        {
            Assert.Equal(list0[i].Kind, list1[i].Kind);
            Assert.Equal(list0[i].SpeciesIndex, list1[i].SpeciesIndex);
            Assert.InRange(System.Math.Abs((list1[i].East - period) - list0[i].East), 0.0, 1e-3);
            Assert.InRange(System.Math.Abs((list1[i].North - period) - list0[i].North), 0.0, 1e-3);
        }
    }

    [Theory]
    [InlineData(-42000.0, -10000.0, 1.0, -0.95, 49.08)] // Normandy bocage
    [InlineData(81000.0, 225000.0, 0.0, 0.75, 51.20)]   // Kent open fields
    public void GeneratedHedgesAndTreesAlignToShaderFieldEdges(
        double focusEast, double focusNorth, double small, double lonDeg, double latDeg)
    {
        var list = new List<FieldBocageCandidate>(2048);
        FieldBocageModel.GenerateCandidates(focusEast, focusNorth, 750.0, small, lonDeg, latDeg, 100.0, list);

        int hedgeCount = 0;
        int treeCount = 0;
        int alignedHedges = 0;
        int alignedTrees = 0;

        foreach (FieldBocageCandidate c in list)
        {
            double dist = System.Math.Sqrt((c.East - focusEast) * (c.East - focusEast) + (c.North - focusNorth) * (c.North - focusNorth));
            Assert.True(dist <= 750.001, $"Candidate outside radius: {dist}");

            FieldBorderSample sample = FieldBocageModel.EvaluateField(c.East, -c.North, small);
            if (c.Kind == FieldBocageKind.HedgeSegment)
            {
                hedgeCount++;
                // Hedge segments sit directly on a hedged border (within +-0.42 m natural bank wobble) and outside farm gates.
                if (sample.EdgeMeters < 0.65 && sample.HasHedge && sample.GateStrength <= 0.35)
                {
                    alignedHedges++;
                }
            }
            else
            {
                treeCount++;
                // Emergent hedgerow trees sit directly on the border and strictly inside the shader tree crown!
                if (sample.EdgeMeters < 0.25 && sample.HasHedge && sample.TreeSignedDistanceMeters < 0.0)
                {
                    alignedTrees++;
                }
            }
        }

        Assert.True(hedgeCount > 80, $"Too few hedge segments: {hedgeCount}");
        Assert.True(treeCount > 15, $"Too few hedgerow trees: {treeCount}");
        // Allow tiny <1% corner/intersection tie tolerance where an adjacent unhedged edge is equally close.
        Assert.True(alignedHedges >= (int)(hedgeCount * 0.97),
            $"Only {alignedHedges}/{hedgeCount} hedges aligned to shader field borders");
        Assert.True(alignedTrees >= (int)(treeCount * 0.95),
            $"Only {alignedTrees}/{treeCount} trees aligned inside shader tree crowns");
    }

    [Fact]
    public void RegionalBocageFactorDistinguishesNormandyFromKent()
    {
        Assert.Equal(1.0, FieldBocageModel.ComputeBocageSmallFactor(-0.95, 49.08), 3); // Normandy bocage
        Assert.Equal(1.0, FieldBocageModel.ComputeBocageSmallFactor(-0.40, 49.205), 3); // Caen
        Assert.Equal(0.0, FieldBocageModel.ComputeBocageSmallFactor(0.75, 51.20), 3);  // Kent
        Assert.Equal(0.0, FieldBocageModel.ComputeBocageSmallFactor(11.32, 47.26), 3); // Tyrol
    }

    [Fact]
    public void GenerateCandidatesReusesCallerListWithZeroSteadyStateAllocation()
    {
        var list = new List<FieldBocageCandidate>(8192);
        FieldBocageModel.GenerateCandidates(-42000.0, -10000.0, 900.0, 1.0, -0.95, 49.08, 100.0, list);
        int capAfterWarmup = list.Capacity;

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
            FieldBocageModel.GenerateCandidates(-41800.0, -9850.0, 900.0, 1.0, -0.95, 49.08, 100.0, list));

        Assert.Equal(capAfterWarmup, list.Capacity);
        Assert.Equal(0L, allocated);
    }

    [Theory]
    [InlineData(3196675.0, -1593090.0, 31.1342, 29.9566)] // Giza Plateau, Egypt
    [InlineData(3207912.0, -1582472.0, 31.2615, 30.0073)] // Cairo Citadel, Egypt
    [InlineData(1329983.0, -1696868.0, 13.1804, 32.8736)] // Tripoli, Libya
    [InlineData(349063.0, -1367177.0, 3.0552, 36.7616)]   // Algiers, Algeria
    public void NorthAfricaCoordinatesSuppressEuropeanBocageWithZeroAllocation(
        double focusEast, double focusNorth, double lonDeg, double latDeg)
    {
        var list = new List<FieldBocageCandidate>(256);
        FieldBocageModel.GenerateCandidates(focusEast, focusNorth, 900.0, 0.0, lonDeg, latDeg, 65.0, list);
        Assert.Empty(list);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
            FieldBocageModel.GenerateCandidates(focusEast, focusNorth, 900.0, 0.0, lonDeg, latDeg, 65.0, list));
        Assert.Equal(0L, allocated);
        Assert.Empty(list);
    }
}
