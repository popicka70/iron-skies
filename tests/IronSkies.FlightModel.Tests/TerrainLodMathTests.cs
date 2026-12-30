using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class TerrainLodMathTests
{
    [Fact]
    public void CrestFilter_ZeroChangeOnFlatLowlands()
    {
        double h = TerrainLodMath.SampleCrestAndNormal((_, _) => 65.0, 1200.0, -3400.0, 800.0, out Vec3 n);
        Assert.Equal(65.0, h, 9);
        Assert.Equal(0.0, n.X, 9);
        Assert.Equal(0.0, n.Y, 9);
        Assert.Equal(1.0, n.Z, 9);
    }

    [Fact]
    public void CrestFilter_ZeroBloatOnSteepPlanarSlope()
    {
        // 35-degree uniform slope tilted diagonally — must NOT lift!
        static double Slope(double e, double n) => 1000.0 + 0.5 * e + 0.4 * n;
        foreach (double step in new[] { 200.0, 400.0, 800.0, 1600.0 })
        {
            double h = TerrainLodMath.SampleCrestAndNormal(Slope, 4000.0, -2400.0, step, out Vec3 nrm);
            Assert.Equal(Slope(4000.0, -2400.0), h, 6);
            double len = System.Math.Sqrt(0.5 * 0.5 + 0.4 * 0.4 + 1.0);
            Vec3 expected = new Vec3(-0.5 / len, -0.4 / len, 1.0 / len);
            Assert.InRange(nrm.Dot(expected), 0.999999, 1.000001);
        }
    }

    [Fact]
    public void CrestFilter_ZeroChangeInValleyAndWater()
    {
        static double Valley(double e, double n) => 500.0 + 0.6 * System.Math.Abs(e);
        double hv = TerrainLodMath.SampleCrestAndNormal(Valley, 0.0, 0.0, 800.0, out _);
        Assert.Equal(500.0, hv, 6);

        // Offshore water vertex near a sheer cliff stays sunk at -10 m.
        static double Coast(double e, double _) => e > 100.0 ? 400.0 : -10.0;
        double hw = TerrainLodMath.SampleCrestAndNormal(Coast, 0.0, 0.0, 800.0, out Vec3 nw);
        Assert.Equal(-10.0, hw, 9);
        Assert.Equal(1.0, nw.Z, 9);
    }

    [Fact]
    public void CrestFilter_PreservesSharpOffGridPeakAndDiagonalRidge()
    {
        // Sharp 4,300 m pyramid whose summit sits 280 m off the 800 m grid post.
        static double Peak(double e, double n) =>
            System.Math.Max(1500.0, 4300.0 - 1.2 * System.Math.Sqrt((e - 280.0) * (e - 280.0) + (n + 160.0) * (n + 160.0)));
        double raw = Peak(0.0, 0.0);
        double preserved = TerrainLodMath.SampleCrestAndNormal(Peak, 0.0, 0.0, 800.0, out _);
        Assert.True(raw < 3950.0, $"Expected raw point sample to miss summit, got {raw}");
        Assert.True(preserved > 4150.0, $"Expected crest filter to preserve summit > 4150 m, got {preserved}");

        // Knife-edge diagonal ridge running NE-SW, offset 200 m from grid post.
        static double Ridge(double e, double n)
        {
            double perp = (e - n - 200.0) * 0.70710678;
            return System.Math.Max(1000.0, 3200.0 - 1.5 * System.Math.Abs(perp));
        }
        double rawRidge = Ridge(0.0, 0.0);
        double preservedRidge = TerrainLodMath.SampleCrestAndNormal(Ridge, 0.0, 0.0, 800.0, out _);
        Assert.True(preservedRidge > rawRidge + 100.0);
        Assert.True(preservedRidge > 3100.0);
    }

    [Fact]
    public void ClipmapRings_ExactParentGridAlignmentAndWatertightMorphBoundaries()
    {
        var rng = new Random(42);
        foreach (double outerRange in new[] { 150_000.0, 200_000.0 })
        {
            for (int trial = 0; trial < 25; trial++)
            {
                double fe = (rng.NextDouble() - 0.5) * 2_000_000.0;
                double fn = (rng.NextDouble() - 0.5) * 2_000_000.0;
                var rings = TerrainLodMath.BuildClipmapRings(fe, fn, outerRange);
                Assert.Equal(TerrainLodMath.RingCountForOuter(outerRange), rings.Length);
                Assert.True(rings[^1].MaxEast - rings[^1].CenterEast >= outerRange);

                for (int k = 0; k < rings.Length - 1; k++)
                {
                    var r = rings[k];
                    var parent = rings[k + 1];
                    Assert.Equal(r.StepMeters * 2.0, parent.StepMeters);

                    // Ring k's outer edges must be exact integer multiples of parent's step
                    // and strictly inside parent's outer square.
                    Assert.Equal(0.0, System.Math.Abs(r.MinEast % parent.StepMeters), 6);
                    Assert.Equal(0.0, System.Math.Abs(r.MaxEast % parent.StepMeters), 6);
                    Assert.Equal(0.0, System.Math.Abs(r.MinNorth % parent.StepMeters), 6);
                    Assert.Equal(0.0, System.Math.Abs(r.MaxNorth % parent.StepMeters), 6);
                    Assert.True(r.MinEast > parent.MinEast && r.MaxEast < parent.MaxEast);
                    Assert.True(r.MinNorth > parent.MinNorth && r.MaxNorth < parent.MaxNorth);

                    // Center snaps to 4 * step cadence (within ±2 * step of focus).
                    double snap = 4.0 * r.StepMeters;
                    Assert.Equal(0.0, System.Math.Abs(r.CenterEast % snap), 6);
                    Assert.Equal(0.0, System.Math.Abs(r.CenterNorth % snap), 6);
                    Assert.True(System.Math.Abs(r.CenterEast - fe) <= 2.0 * r.StepMeters + 1e-6);
                    Assert.True(System.Math.Abs(r.CenterNorth - fn) <= 2.0 * r.StepMeters + 1e-6);

                    // Even with maximum snap + move offset (±3 * step), every outer perimeter point
                    // must have morph == 1.0 and every inner perimeter point must have morph == 0.0.
                    double maxOffset = 3.0 * r.StepMeters;
                    double outerMinDist = (TerrainLodMath.ClipmapHalfCells * r.StepMeters) - maxOffset;
                    double outerMorph = TerrainLodMath.EvaluateMorph(outerMinDist, 0.0, -r.MorphStartMeters, r.MorphEndMeters);
                    Assert.Equal(1.0, outerMorph, 9);

                    if (r.HasInnerRect)
                    {
                        double innerMaxDist = System.Math.Max(
                            System.Math.Abs(r.InnerMaxEast - fe),
                            System.Math.Abs(r.InnerMinEast - fe)) + r.StepMeters;
                        double innerMorph = TerrainLodMath.EvaluateMorph(innerMaxDist, 0.0, -r.MorphStartMeters, r.MorphEndMeters);
                        Assert.Equal(0.0, innerMorph, 9);
                    }
                }
            }
        }
    }

    [Fact]
    public void ParentSampleMinSteps_CoversMorphZoneAndAllInterpolationNeighbors()
    {
        Assert.Equal(0, TerrainLodMath.ParentSampleMinSteps % 2);
        Assert.True(TerrainLodMath.ParentSampleMinSteps <= TerrainLodMath.RingMorphStartSteps - 2.0);
        Assert.True(TerrainLodMath.RingMorphEndSteps <= TerrainLodMath.ClipmapHalfCells - 2.0);

        // Verify every vertex in the morph zone (boxSteps >= ParentSampleMinSteps) has all
        // InterpolateParent even-even neighbours also within >= ParentSampleMinSteps.
        int half = TerrainLodMath.ClipmapHalfCells;
        int side = TerrainLodMath.ClipmapCellsPerSide + 1;
        int minSteps = TerrainLodMath.ParentSampleMinSteps;
        for (int j = 0; j < side; j++)
        {
            for (int i = 0; i < side; i++)
            {
                int di = i - half;
                int dj = j - half;
                int box = System.Math.Max(System.Math.Abs(di), System.Math.Abs(dj));
                if (box < minSteps)
                    continue;
                bool oddX = (i & 1) != 0;
                bool oddY = (j & 1) != 0;
                if (!oddX && !oddY)
                {
                    Assert.True(box >= minSteps);
                }
                else if (oddX && !oddY)
                {
                    Assert.True(System.Math.Max(System.Math.Abs(di - 1), System.Math.Abs(dj)) >= minSteps);
                    Assert.True(System.Math.Max(System.Math.Abs(di + 1), System.Math.Abs(dj)) >= minSteps);
                }
                else if (!oddX && oddY)
                {
                    Assert.True(System.Math.Max(System.Math.Abs(di), System.Math.Abs(dj - 1)) >= minSteps);
                    Assert.True(System.Math.Max(System.Math.Abs(di), System.Math.Abs(dj + 1)) >= minSteps);
                }
                else
                {
                    // All 4 parent quad corners must lie in the parent-sampled band for diagonal-flip interpolation.
                    Assert.True(System.Math.Max(System.Math.Abs(di - 1), System.Math.Abs(dj - 1)) >= minSteps);
                    Assert.True(System.Math.Max(System.Math.Abs(di + 1), System.Math.Abs(dj - 1)) >= minSteps);
                    Assert.True(System.Math.Max(System.Math.Abs(di - 1), System.Math.Abs(dj + 1)) >= minSteps);
                    Assert.True(System.Math.Max(System.Math.Abs(di + 1), System.Math.Abs(dj + 1)) >= minSteps);
                }
            }
        }
    }

    [Fact]
    public void SteadyStateLodMath_ZeroManagedAllocations()
    {
        static double Mountain(double e, double n) =>
            1200.0 + 900.0 * DeterministicMath.Sin(e * 0.001) * DeterministicMath.Cos(n * 0.001);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            double se = TerrainLodMath.SnapCenter(892_017.0, TerrainLodMath.FarBaseStepMeters);
            double ne = TerrainLodMath.SnapNearCenter(-20_180.0);
            double m = TerrainLodMath.EvaluateMorph(55_000.0, 12_000.0, -22_400.0, 36_000.0);
            double bias = TerrainLodMath.InnerOverlapBias(8_400.0, 8.0);
            bool flip = TerrainLodMath.ShouldFlipQuadDiagonal(2500f, 2470f, 2470f, 2500f);
            double h = TerrainLodMath.SampleCrestAndNormal(Mountain, se, ne, 1600.0, out Vec3 nrm, out double ce, out double cn, out double rel);
            TerrainLodMath.MountainVertexAttributes attr = TerrainLodMath.SampleMountainAttributes(
                Mountain, se, ne, h, nrm.Z, TerrainLodMath.TightSlopeProbeHalfMeters, ce, cn);
            Assert.True(flip && double.IsFinite(h) && double.IsFinite(nrm.Z) && double.IsFinite(m)
                && double.IsFinite(bias) && double.IsFinite(rel) && double.IsFinite(attr.SkyAo));
        });
        Assert.Equal(0L, allocated);
    }

    [Fact]
    public void NearMorphBands_AreStrictlyDisjointAcrossChunkSwitchRadii()
    {
        double[] switchBox =
        {
            TerrainLodMath.NearLod0MaxMeters,
            TerrainLodMath.NearLod1MaxMeters,
            TerrainLodMath.NearLod2MaxMeters,
            TerrainLodMath.NearHalfMeters,
        };
        Assert.Equal(4_000.0, switchBox[0]);
        Assert.Equal(6_500.0, switchBox[1]);
        Assert.Equal(8_500.0, switchBox[2]);
        Assert.Equal(12_000.0, switchBox[3]);

        Assert.Equal(0, TerrainLodMath.NearLodForBoxDistance(4_000.0));
        Assert.Equal(1, TerrainLodMath.NearLodForBoxDistance(4_001.0));
        Assert.Equal(1, TerrainLodMath.NearLodForBoxDistance(6_500.0));
        Assert.Equal(2, TerrainLodMath.NearLodForBoxDistance(6_501.0));
        Assert.Equal(2, TerrainLodMath.NearLodForBoxDistance(8_500.0));
        Assert.Equal(3, TerrainLodMath.NearLodForBoxDistance(8_501.0));

        const double chunkHalf = 500.0;
        for (int lod = 0; lod < 4; lod++)
        {
            var (start, end) = TerrainLodMath.NearMorphBand(lod);
            Assert.True(end > start);
            if (lod < 3)
            {
                Assert.True(end < switchBox[lod] - chunkHalf,
                    $"LOD {lod} morph end {end} must finish before nearest switching edge {switchBox[lod] - chunkHalf}");
                var (nextStart, _) = TerrainLodMath.NearMorphBand(lod + 1);
                Assert.True(nextStart > switchBox[lod] + chunkHalf,
                    $"LOD {lod + 1} morph start {nextStart} must begin past previous LOD farthest edge {switchBox[lod] + chunkHalf}");
            }
            else
            {
                // LOD 3 must finish morphing to 400 m strictly inside Far Ring 0's minimum inner distance.
                double minFarInner = TerrainLodMath.FarInnerCutoutMeters - TerrainLodMath.NearSnapMeters * 0.5;
                Assert.True(end < minFarInner,
                    $"LOD 3 morph end {end} must finish before Far Ring 0 min inner edge {minFarInner}");
            }
        }
    }

    [Fact]
    public void ShouldFlipQuadDiagonal_AlignsShorelinesAndDiagonalMountainCrests()
    {
        // Flat lowland: never flips.
        Assert.False(TerrainLodMath.ShouldFlipQuadDiagonal(50f, 52f, 51f, 54f));

        // Coastal shoreline aligned along SW-NE (a-d): flips.
        Assert.True(TerrainLodMath.ShouldFlipQuadDiagonal(-10f, 8f, -10f, -10f));
        // Coastal shoreline aligned along SE-NW (b-c): keeps default.
        Assert.False(TerrainLodMath.ShouldFlipQuadDiagonal(8f, -10f, -10f, -10f));

        // Symmetric SW-NE knife-edge mountain ridge (a & d on crest): flips to preserve crest.
        Assert.True(TerrainLodMath.ShouldFlipQuadDiagonal(2500f, 2470f, 2470f, 2500f));
        // Tilted SW-NE mountain ridge even when |ha-hd| > |hb-hc|: still flips to preserve crest.
        Assert.True(TerrainLodMath.ShouldFlipQuadDiagonal(2510f, 2470f, 2472f, 2495f));
        // Symmetric NW-SE knife-edge mountain ridge (b & c on crest): keeps b-c.
        Assert.False(TerrainLodMath.ShouldFlipQuadDiagonal(2470f, 2500f, 2500f, 2470f));
        // SW-NE contour wall (>12 m relief): aligns along equal-height diagonal a-d.
        Assert.True(TerrainLodMath.ShouldFlipQuadDiagonal(2485f, 2510f, 2460f, 2485f));
        // Gentle <12 m relief: never flips.
        Assert.False(TerrainLodMath.ShouldFlipQuadDiagonal(510f, 500f, 500f, 510f));
    }

    [Fact]
    public void MountainAttributes_PreserveSteepnessConvexityAndCirqueSkyAo()
    {
        // Flat lowland: 0 slope, neutral convexity (0.5), full sky visibility (1.0).
        var flat = TerrainLodMath.SampleMountainAttributes(
            (_, _) => 80.0, 0.0, 0.0, 80.0, 1.0, TerrainLodMath.TightSlopeProbeHalfMeters, 0.0, 0.0);
        Assert.Equal(0.0, flat.PreservedSinSlope, 6);
        Assert.Equal(0.5, flat.RidgeConvexity01, 6);
        Assert.Equal(1.0, flat.SkyAo, 6);

        // Uniform 45-degree slope (h = 1000 + e): exact sin(45 deg), neutral convexity (0.5).
        static double Planar45(double e, double _) => 1000.0 + e;
        var planar = TerrainLodMath.SampleMountainAttributes(
            Planar45, 500.0, 500.0, 1500.0, 0.99, TerrainLodMath.TightSlopeProbeHalfMeters, 500.0, 500.0);
        Assert.InRange(planar.PreservedSinSlope, 0.706, 0.708);
        Assert.Equal(0.5, planar.RidgeConvexity01, 6);

        // Sharp 60-degree pyramidal summit: coarse normal collapsed to flat (fineNormalUp=1.0),
        // yet preserved_sin_slope recovers true ~60-degree steepness (sin 60 = 0.866),
        // ridge_convexity_01 > 0.85, and exposed crest has sky_ao == 1.0.
        static double Spire(double e, double n) =>
            System.Math.Max(1000.0, 3000.0 - 1.7320508 * System.Math.Sqrt(e * e + n * n));
        var crest = TerrainLodMath.SampleMountainAttributes(
            Spire, 0.0, 0.0, 3000.0, 1.0, TerrainLodMath.TightSlopeProbeHalfMeters, 0.0, 0.0);
        Assert.InRange(crest.PreservedSinSlope, 0.86, 0.96);
        Assert.True(crest.RidgeConvexity01 > 0.85, $"Expected convex crest > 0.85, got {crest.RidgeConvexity01}");
        Assert.Equal(1.0, crest.SkyAo, 6);

        // Deep alpine cirque / bowl surrounded by 55-degree walls: concave convexity < 0.25,
        // occluded sky_ao in [0.35..0.60].
        static double Cirque(double e, double n) =>
            1500.0 + 1.4 * System.Math.Sqrt(e * e + n * n);
        var bowl = TerrainLodMath.SampleMountainAttributes(
            Cirque, 0.0, 0.0, 1500.0, 1.0, TerrainLodMath.TightSlopeProbeHalfMeters, 0.0, 0.0);
        Assert.True(bowl.RidgeConvexity01 < 0.25, $"Expected concave cirque < 0.25, got {bowl.RidgeConvexity01}");
        Assert.InRange(bowl.SkyAo, 0.35, 0.60);

        // Flat +1 m coastal beach adjacent to sunk -10 m ocean must NOT produce a spurious cliff spike.
        static double FlatBeach(double e, double _) => e < 0.0 ? -10.0 : 1.0;
        var beach = TerrainLodMath.SampleMountainAttributes(
            FlatBeach, 5.0, 0.0, 1.0, 1.0, TerrainLodMath.TightSlopeProbeHalfMeters, 5.0, 0.0);
        Assert.True(beach.PreservedSinSlope < 0.05, $"Expected flat beach slope < 0.05, got {beach.PreservedSinSlope}");
        Assert.InRange(beach.RidgeConvexity01, 0.48, 0.52);
        Assert.Equal(1.0, beach.SkyAo, 6);
    }

    [Fact]
    public void SnapCenter_UsesFourStepCadenceAndPreservesParentAlignment()
    {
        double step = TerrainLodMath.FarBaseStepMeters;
        double stride = 4.0 * step; // 1,600 m on Ring 0
        Assert.Equal(0.0, TerrainLodMath.SnapCenter(799.0, step));
        Assert.Equal(0.0, TerrainLodMath.SnapCenter(-799.0, step));
        Assert.Equal(stride, TerrainLodMath.SnapCenter(801.0, step));
        Assert.Equal(-stride, TerrainLodMath.SnapCenter(-801.0, step));

        // Moving 1,500 m across the snap origin stays on a single snap center;
        // outer edges stay exact multiples of parent step (2 * step) for every ring.
        var ringsA = TerrainLodMath.BuildClipmapRings(-700.0, 500.0, 150_000.0);
        var ringsB = TerrainLodMath.BuildClipmapRings(700.0, -500.0, 150_000.0);
        for (int k = 0; k < ringsA.Length; k++)
        {
            Assert.Equal(ringsA[k].CenterEast, ringsB[k].CenterEast);
            Assert.Equal(ringsA[k].CenterNorth, ringsB[k].CenterNorth);
            if (k < ringsA.Length - 1)
            {
                double parentStep = ringsA[k + 1].StepMeters;
                Assert.Equal(0.0, System.Math.Abs(ringsA[k].MinEast % parentStep), 6);
                Assert.Equal(0.0, System.Math.Abs(ringsA[k].MaxEast % parentStep), 6);
                Assert.Equal(0.0, System.Math.Abs(ringsA[k].MinNorth % parentStep), 6);
                Assert.Equal(0.0, System.Math.Abs(ringsA[k].MaxNorth % parentStep), 6);
            }
        }
    }
}
