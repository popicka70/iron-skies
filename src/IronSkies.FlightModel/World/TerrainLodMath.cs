using System;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Pure math for terrain LOD stability: skyline/crest-preserving coarse height sampling,
/// world-aligned nested clipmap ring layout, and continuous CDLOD geomorphing.
/// Shared by flat and round-Earth (<c>--globe</c>) render meshes; never used by physics
/// or airfield contact queries.
/// </summary>
public static class TerrainLodMath
{
    /// <summary>Cell step (m) of the innermost far clipmap ring (2× near LOD 3's 200 m).</summary>
    public const double FarBaseStepMeters = 400.0;

    /// <summary>Number of cells from a clipmap ring's snapped centre to each outer edge.</summary>
    public const int ClipmapHalfCells = 72;

    /// <summary>Total quads per side of a clipmap ring (2 × <see cref="ClipmapHalfCells"/>).</summary>
    public const int ClipmapCellsPerSide = ClipmapHalfCells * 2;

    /// <summary>Half-width (m) of the world-snapped square near-chunk footprint (24×24 chunks).</summary>
    public const double NearHalfMeters = 12_000.0;

    /// <summary>Snap stride (m) of the near-chunk square: LCM(1000 m chunk, 400 m Ring 0).</summary>
    public const double NearSnapMeters = 2_000.0;

    /// <summary>
    /// Half-width (m) of Far Ring 0's exact rectangular inner cutout (27 × 400 m = 10,800 m),
    /// leaving a 1,200 m watertight overlap with Near LOD 3 where LOD 3 is already 100 % morphed
    /// to exact 400 m (<c>m == 1.0</c>) and keeping 400 m geometry strictly beyond 9.8 km.
    /// </summary>
    public const double FarInnerCutoutMeters = 10_800.0;

    /// <summary>
    /// Ring morph starts at this multiple of the ring's step (Chebyshev distance from focus).
    /// Strictly outside Ring 0's inner cutout (27 + 3.5 + 1 = 31.5 steps) and Ring k&gt;0's inner
    /// boundary (36 + 2 = 38 steps), leaving a 24-step (9.6..76.8 km) morph band per ring.
    /// </summary>
    public const double RingMorphStartSteps = 44.0;

    /// <summary>
    /// Ring morph finishes at this multiple of the ring's step (Chebyshev distance from focus).
    /// Strictly inside the outer boundary (72 - 7 = 65 steps) so every outer edge is guaranteed
    /// to sit at <c>morph == 1.0</c>, matching the next coarser ring with zero cracks or pops
    /// even with <c>4 * step</c> snap offsets and rebuild latency (<c>±3 * step</c>).
    /// </summary>
    public const double RingMorphEndSteps = 65.0;

    /// <summary>
    /// Minimum Chebyshev grid steps from a ring's snapped centre at which parent coarse samples
    /// are needed (must be even so all <c>InterpolateParent</c> neighbors also lie inside it).
    /// </summary>
    public const int ParentSampleMinSteps = 42;

    /// <summary>Height threshold (m) below which a mesh sample is treated as sunk water.</summary>
    public const double WaterFloorMeters = -9.5;

    /// <summary>Geometry of one world-aligned nested clipmap ring.</summary>
    public readonly record struct ClipmapRing(
        int Index,
        double StepMeters,
        double CenterEast,
        double CenterNorth,
        double MinEast,
        double MaxEast,
        double MinNorth,
        double MaxNorth,
        double InnerMinEast,
        double InnerMaxEast,
        double InnerMinNorth,
        double InnerMaxNorth,
        bool HasInnerRect,
        double MorphStartMeters,
        double MorphEndMeters)
    {
        public int CellsPerSide => ClipmapCellsPerSide;
        public int VerticesPerSide => ClipmapCellsPerSide + 1;
        public long MinGridX => (long)System.Math.Round(MinEast / StepMeters);
        public long MinGridY => (long)System.Math.Round(MinNorth / StepMeters);
    }

    /// <summary>
    /// Snaps a focus coordinate to the world-aligned near-chunk square grid
    /// (<see cref="NearSnapMeters"/> = 2,000 m = LCM(1,000 m chunk, 400 m Ring 0)).
    /// </summary>
    public static double SnapNearCenter(double focusCoord) =>
        System.Math.Round(focusCoord / NearSnapMeters) * NearSnapMeters;

    /// <summary>
    /// Disjoint Chebyshev-box morph bands (metres from focus) for the four 1 km near-chunk LODs.
    /// Each band starts strictly past the previous LOD's farthest chunk edge and finishes
    /// strictly inside the next LOD's nearest chunk edge (and strictly inside Far Ring 0's
    /// minimum inner distance of 7,400 m for LOD 3), guaranteeing zero T-junctions, zero
    /// far-over-near poke-through, and zero pop when chunks switch LOD or hand off at 10 km.
    /// </summary>
    public static (double StartMeters, double EndMeters) NearMorphBand(int lod) => lod switch
    {
        0 => (1_000.0, 1_950.0), // 25 m -> 50 m (switches at d_box = 2,500 m, nearest edge 2,000 m)
        1 => (3_050.0, 4_450.0), // 50 m -> 100 m (switches at d_box = 5,000 m, nearest edge 4,500 m)
        2 => (5_550.0, 7_450.0), // 100 m -> 200 m (switches at d_box = 8,000 m, nearest edge 7,500 m)
        _ => (8_550.0, 9_750.0), // 200 m -> 400 m (finishes before Far Ring 0 inner edge >= 9,800 m)
    };

    /// <summary>
    /// Number of nested clipmap rings needed so the outermost ring reaches at least
    /// <paramref name="outerRadiusMeters"/> in every cardinal direction.
    /// </summary>
    public static int RingCountForOuter(double outerRadiusMeters)
    {
        int count = 1;
        double halfExtent = ClipmapHalfCells * FarBaseStepMeters;
        while (halfExtent < outerRadiusMeters && count < 6)
        {
            count++;
            halfExtent *= 2.0;
        }

        return count;
    }

    /// <summary>
    /// Snaps a focus coordinate to an integer multiple of <c>4 * stepMeters</c>, so the
    /// ring's outer edges (<c>center ± 72 * step</c>) always lie on exact grid lines of the
    /// parent ring (<c>2 * step</c>) while halving rebuild cadence.
    /// </summary>
    public static double SnapCenter(double focusCoord, double stepMeters)
    {
        double snap = 4.0 * stepMeters;
        return System.Math.Round(focusCoord / snap) * snap;
    }

    /// <summary>Builds the complete nested ring layout for a focus point and outer radius.</summary>
    public static ClipmapRing[] BuildClipmapRings(
        double focusEast, double focusNorth, double outerRadiusMeters)
    {
        int count = RingCountForOuter(outerRadiusMeters);
        var rings = new ClipmapRing[count];
        for (int k = 0; k < count; k++)
        {
            double step = FarBaseStepMeters * (1 << k);
            double half = ClipmapHalfCells * step;
            double ce = SnapCenter(focusEast, step);
            double cn = SnapCenter(focusNorth, step);
            double minE = ce - half;
            double maxE = ce + half;
            double minN = cn - half;
            double maxN = cn + half;

            bool hasInner = true;
            double nearCe = SnapNearCenter(focusEast);
            double nearCn = SnapNearCenter(focusNorth);
            double iMinE = k > 0 ? rings[k - 1].MinEast : nearCe - FarInnerCutoutMeters;
            double iMaxE = k > 0 ? rings[k - 1].MaxEast : nearCe + FarInnerCutoutMeters;
            double iMinN = k > 0 ? rings[k - 1].MinNorth : nearCn - FarInnerCutoutMeters;
            double iMaxN = k > 0 ? rings[k - 1].MaxNorth : nearCn + FarInnerCutoutMeters;

            bool hasParent = k < count - 1;
            double morphStart = hasParent ? RingMorphStartSteps * step : 0.0;
            double morphEnd = hasParent ? RingMorphEndSteps * step : 0.0;

            rings[k] = new ClipmapRing(
                k, step, ce, cn, minE, maxE, minN, maxN,
                iMinE, iMaxE, iMinN, iMaxN, hasInner,
                morphStart, morphEnd);
        }

        return rings;
    }

    /// <summary>C1 smoothstep matching GLSL <c>smoothstep(edge0, edge1, x)</c>.</summary>
    public static double Smoothstep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
            return x >= edge1 ? 1.0 : 0.0;
        double t = System.Math.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    /// <summary>
    /// Evaluates the GPU morph factor matching <c>terrain.gdshader</c>:
    /// positive <paramref name="signedStart"/> uses Euclidean distance, negative uses Chebyshev
    /// distance with <c>start = -signedStart</c>.
    /// </summary>
    public static double EvaluateMorph(
        double dx, double dn, double signedStart, double endMeters)
    {
        double start = System.Math.Abs(signedStart);
        if (endMeters <= start)
            return 0.0;
        double metric = signedStart < 0.0
            ? System.Math.Max(System.Math.Abs(dx), System.Math.Abs(dn))
            : System.Math.Sqrt(dx * dx + dn * dn);
        return Smoothstep(start, endMeters, metric);
    }

    /// <summary>
    /// Samples a skyline-preserving height and a bounded-scale normal (ENU: X east, Y north, Z up)
    /// at world coordinate (<paramref name="east"/>, <paramref name="north"/>) for a grid of
    /// spacing <paramref name="stepMeters"/>.
    ///
    /// <para>Uses a strictly interior Voronoi sub-grid so no two adjacent grid vertices can
    /// claim the same sub-cell peak, and applies a 4-axis true-crest prominence test
    /// (<c>min(h - h_neg, h - h_pos) &gt; 0</c>) so uniform planar slopes, convex shoulders,
    /// valleys, lowlands and water receive zero elevation bloat while sharp summits and
    /// knife-edge ridges keep their true skyline height.</para>
    ///
    /// <para>The normal reuses the cardinal samples from the sub-grid (zero extra DEM calls on
    /// both flat and mountainous terrain).</para>
    /// </summary>
    public static double SampleCrestAndNormal(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double stepMeters,
        out Vec3 normalEnu)
    {
        double hc = heightAt(east, north);
        if (hc <= WaterFloorMeters)
        {
            normalEnu = Vec3.UnitZ;
            return hc;
        }

        // Strictly interior 3x3 Voronoi offset: serves both the relief early-out and the
        // scale-consistent normal (only 5 DEM calls on flat terrain, 9 on mountain relief).
        double d = stepMeters <= 400.0 ? stepMeters * 0.30 : stepMeters * 0.33;
        double hw = heightAt(east - d, north);
        double he = heightAt(east + d, north);
        double hs = heightAt(east, north - d);
        double hn = heightAt(east, north + d);

        double gx = (he - hw) / (2.0 * d);
        double gy = (hn - hs) / (2.0 * d);
        double invLen = 1.0 / System.Math.Sqrt(gx * gx + gy * gy + 1.0);
        normalEnu = new Vec3(-gx * invLen, -gy * invLen, invLen);

        if (stepMeters <= 100.0)
            return hc;

        double bestH = hc;
        double bestE = east;
        double bestN = north;
        double minFive = hc;
        double maxFive = hc;

        void Consider(double h, double e, double n)
        {
            if (h > bestH)
            {
                bestH = h;
                bestE = e;
                bestN = n;
            }
        }

        Consider(hw, east - d, north);
        Consider(he, east + d, north);
        Consider(hs, east, north - d);
        Consider(hn, east, north + d);

        minFive = System.Math.Min(minFive, System.Math.Min(System.Math.Min(hw, he), System.Math.Min(hs, hn)));
        maxFive = System.Math.Max(maxFive, System.Math.Max(System.Math.Max(hw, he), System.Math.Max(hs, hn)));

        // Fast early-out on flat lowlands / gentle rolling hills: 5 DEM calls total.
        double reliefThreshold = stepMeters <= 200.0 ? 8.0 : stepMeters <= 400.0 ? 12.0 : 16.0;
        if (maxFive - minFive < reliefThreshold)
            return hc;

        // Complete the strictly interior Voronoi sub-grid: 3x3 for <= 800 m (fast) and
        // 5x5 for >= 1,600 m (preserves narrow alpine spires like the Matterhorn at 40-60 km).
        if (stepMeters <= 800.0)
        {
            Consider(heightAt(east - d, north - d), east - d, north - d);
            Consider(heightAt(east + d, north - d), east + d, north - d);
            Consider(heightAt(east - d, north + d), east - d, north + d);
            Consider(heightAt(east + d, north + d), east + d, north + d);
        }
        else
        {
            double s1 = stepMeters * 0.20;
            double s2 = stepMeters * 0.40;
            ReadOnlySpan<double> offs = stackalloc double[] { -s2, -s1, 0.0, s1, s2 };
            for (int j = 0; j < 5; j++)
            {
                double dy = offs[j];
                for (int i = 0; i < 5; i++)
                {
                    double dx = offs[i];
                    if (i == 2 && j == 2)
                        continue;
                    Consider(heightAt(east + dx, north + dy), east + dx, north + dy);
                }
            }
        }

        double diff = bestH - hc;
        if (diff <= 1.0)
            return hc;

        // True ridge/peak prominence: must drop off on BOTH sides along at least one axis.
        double r = 0.5 * stepMeters;
        double rd = r * 0.7071067811865475;
        double prom = 0.0;
        prom = System.Math.Max(prom, System.Math.Min(
            bestH - heightAt(bestE - r, bestN),
            bestH - heightAt(bestE + r, bestN)));
        prom = System.Math.Max(prom, System.Math.Min(
            bestH - heightAt(bestE, bestN - r),
            bestH - heightAt(bestE, bestN + r)));
        prom = System.Math.Max(prom, System.Math.Min(
            bestH - heightAt(bestE - rd, bestN - rd),
            bestH - heightAt(bestE + rd, bestN + rd)));
        prom = System.Math.Max(prom, System.Math.Min(
            bestH - heightAt(bestE - rd, bestN + rd),
            bestH - heightAt(bestE + rd, bestN - rd)));

        if (prom <= 0.0)
            return hc;

        double w = System.Math.Min(1.0, (1.5 * prom) / diff);
        return hc + diff * w;
    }

    /// <summary>
    /// Computes the exact height bias (downward metres) inside the near/far overlap so the
    /// far clipmap stays strictly below near chunks inside 9 km (zero z-fighting) and reaches
    /// exactly 0.0 m before the 10 km near-chunk boundary.
    /// </summary>
    public static double InnerOverlapBias(double radiusMeters, double maxBiasMeters)
    {
        const double biasStart = 7_400.0;
        const double biasEnd = 9_500.0;
        double t = Smoothstep(biasStart, biasEnd, radiusMeters);
        return maxBiasMeters * (1.0 - t);
    }
}
