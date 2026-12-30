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

    /// <summary>Chebyshev box distance (m) thresholds switching near chunks across LOD 0..3.</summary>
    public const double NearLod0MaxMeters = 4_000.0;
    public const double NearLod1MaxMeters = 6_500.0;
    public const double NearLod2MaxMeters = 8_500.0;

    /// <summary>Minimum quad relief (m) required to activate ridge-aligned diagonal flipping.</summary>
    public const float RidgeFlipMinReliefMeters = 12.0f;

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
    /// Selects the watertight near-chunk LOD index (<c>0..3</c>) from Chebyshev box distance
    /// <paramref name="dBoxMeters"/> matching <see cref="NearMorphBand"/>.
    /// </summary>
    public static int NearLodForBoxDistance(double dBoxMeters) =>
        dBoxMeters <= NearLod0MaxMeters ? 0
        : dBoxMeters <= NearLod1MaxMeters ? 1
        : dBoxMeters <= NearLod2MaxMeters ? 2
        : 3;

    /// <summary>
    /// Disjoint Chebyshev-box morph bands (metres from focus) for the four 1 km near-chunk LODs.
    /// Each band starts strictly past the previous LOD's farthest chunk edge and finishes
    /// strictly inside the next LOD's nearest chunk edge (and strictly inside Far Ring 0's
    /// minimum inner distance of 9,800 m for LOD 3), guaranteeing zero T-junctions, zero
    /// far-over-near poke-through, and zero pop when chunks switch LOD or hand off at 10 km.
    /// </summary>
    public static (double StartMeters, double EndMeters) NearMorphBand(int lod) => lod switch
    {
        0 => (2_200.0, 3_450.0), // 25 m -> 50 m (switches at d_box = 4,000 m, nearest edge 3,500 m)
        1 => (4_550.0, 5_950.0), // 50 m -> 100 m (switches at d_box = 6,500 m, nearest edge 6,000 m)
        2 => (7_050.0, 7_950.0), // 100 m -> 200 m (switches at d_box = 8,500 m, nearest edge 8,000 m)
        _ => (9_050.0, 9_750.0), // 200 m -> 400 m (finishes before Far Ring 0 inner edge >= 9,800 m)
    };

    /// <summary>
    /// True when a terrain quad should split along the SW-NE (<c>a-d</c>) diagonal instead of the
    /// default SE-NW (<c>b-c</c>) diagonal. Aligns shorelines and steep mountain ridges/arêtes
    /// (<c>maxH - minH &gt; 12 m</c>) along their crest/contour at zero extra triangles.
    /// </summary>
    public static bool ShouldFlipQuadDiagonal(float ha, float hb, float hc, float hd)
    {
        float minH = System.MathF.Min(System.MathF.Min(ha, hb), System.MathF.Min(hc, hd));
        float maxH = System.MathF.Max(System.MathF.Max(ha, hb), System.MathF.Max(hc, hd));
        if (minH <= -2.0f && maxH >= 0.5f)
            return System.MathF.Abs(ha - hd) < System.MathF.Abs(hb - hc);

        if (maxH - minH <= RidgeFlipMinReliefMeters)
            return false;

        if (System.MathF.Min(ha, hd) > System.MathF.Max(hb, hc))
            return true;
        if (System.MathF.Min(hb, hc) > System.MathF.Max(ha, hd))
            return false;

        float diffAd = System.MathF.Abs(ha - hd);
        float diffBc = System.MathF.Abs(hb - hc);
        if (diffAd < diffBc)
            return true;
        if (diffBc < diffAd)
            return false;
        return (ha + hd) > (hb + hc) + 0.5f;
    }

    public static bool ShouldFlipQuadDiagonal(double ha, double hb, double hc, double hd) =>
        ShouldFlipQuadDiagonal((float)ha, (float)hb, (float)hc, (float)hd);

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
    /// <summary>
    /// Per-vertex mountain relief attributes packed into <c>Mesh.ArrayType.Color</c>
    /// (<c>COLOR.a = 0.0</c> marks valid) for <c>terrain_rock.gdshaderinc</c> (Spec 0166).
    /// </summary>
    public readonly record struct MountainVertexAttributes(
        double PreservedSinSlope,
        double RidgeConvexity01,
        double SkyAo);

    /// <summary>Minimum hemispherical sky-view factor in deep alpine cirques/gullies.</summary>
    public const double MinSkyAo = 0.35;

    /// <summary>Fixed world-space tight slope probe half-span (30 m =&gt; 60 m baseline).</summary>
    public const double TightSlopeProbeHalfMeters = 30.0;

    /// <summary>World-space cardinal near radius for ridge convexity and near horizon sky-AO.</summary>
    public const double MountainAttrNearRadiusMeters = 100.0;

    /// <summary>World-space cardinal mid radius for broad convexity and cirque sky-AO.</summary>
    public const double MountainAttrMidRadiusMeters = 450.0;

    /// <summary>World-space diagonal radius for couloir/chute horizon sky-AO.</summary>
    public const double MountainAttrDiagRadiusMeters = 260.0;

    public static double SampleCrestAndNormal(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double stepMeters,
        out Vec3 normalEnu) =>
        SampleCrestAndNormal(heightAt, east, north, stepMeters, out normalEnu, out _, out _, out _);

    public static double SampleCrestAndNormal(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double stepMeters,
        out Vec3 normalEnu,
        out double crestEast,
        out double crestNorth,
        out double fivePointRelief)
    {
        crestEast = east;
        crestNorth = north;
        fivePointRelief = 0.0;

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

        double minFive = System.Math.Min(hc, System.Math.Min(System.Math.Min(hw, he), System.Math.Min(hs, hn)));
        double maxFive = System.Math.Max(hc, System.Math.Max(System.Math.Max(hw, he), System.Math.Max(hs, hn)));
        fivePointRelief = maxFive - minFive;

        if (stepMeters <= 100.0)
            return hc;

        double bestH = hc;
        double bestE = east;
        double bestN = north;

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

        // Fast early-out on flat lowlands / gentle rolling hills: 5 DEM calls total.
        double reliefThreshold = stepMeters <= 200.0 ? 8.0 : stepMeters <= 400.0 ? 12.0 : 16.0;
        if (fivePointRelief < reliefThreshold)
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

        crestEast = bestE;
        crestNorth = bestN;
        double w = System.Math.Min(1.0, (1.5 * prom) / diff);
        return hc + diff * w;
    }

    /// <summary>
    /// Computes preserved <c>sin(slope)</c> from a tight cardinal stencil around
    /// <paramref name="centerHeight"/>, matching exact slope on planar faces while preserving
    /// flank steepness right up to knife-edge crests where central differences cancel to zero.
    /// </summary>
    public static double ComputePreservedSinSlope(
        double centerHeight,
        double westHeight,
        double eastHeight,
        double southHeight,
        double northHeight,
        double probeHalfMeters,
        double baseNormalUp)
    {
        double baseSin = System.Math.Sqrt(System.Math.Max(0.0, 1.0 - baseNormalUp * baseNormalUp));
        if (probeHalfMeters <= 0.0)
            return System.Math.Clamp(baseSin, 0.0, 1.0);

        double invD = 1.0 / probeHalfMeters;
        double gx = System.Math.Max(
            System.Math.Abs(eastHeight - centerHeight),
            System.Math.Abs(centerHeight - westHeight)) * invD;
        double gy = System.Math.Max(
            System.Math.Abs(northHeight - centerHeight),
            System.Math.Abs(centerHeight - southHeight)) * invD;
        double g2 = gx * gx + gy * gy;
        double tightSin = System.Math.Sqrt(g2 / (g2 + 1.0));
        return System.Math.Clamp(System.Math.Max(baseSin, tightSin), 0.0, 1.0);
    }

    /// <summary>
    /// Computes normalized ridge convexity in <c>[0..1]</c> (<c>&gt; 0.5</c> convex arête/crest,
    /// <c>0.5</c> flat/planar slope, <c>&lt; 0.5</c> concave couloir/cirque) from near and mid
    /// cardinal neighbour averages.
    /// </summary>
    public static double ComputeRidgeConvexity01(
        double centerHeight,
        double avgNearHeight,
        double nearRadiusMeters,
        double avgMidHeight,
        double midRadiusMeters)
    {
        double lap = 0.65 * ((centerHeight - avgNearHeight) / nearRadiusMeters)
            + 0.35 * ((centerHeight - avgMidHeight) / midRadiusMeters);
        double norm = System.Math.Clamp(lap * 2.4, -1.0, 1.0);
        return 0.5 + 0.5 * norm;
    }

    /// <summary>
    /// Samples world-space mountain vertex attributes (<c>preserved_sin_slope</c>,
    /// <c>ridge_convexity_01</c>, and 8-direction horizon <c>sky_ao</c>) at fixed world radii
    /// so near LODs and far clipmap rings stay seamless across LOD handoffs.
    /// </summary>
    public static MountainVertexAttributes SampleMountainAttributes(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double centerHeight,
        double fineNormalUp,
        double tightProbeHalfMeters,
        double crestEast,
        double crestNorth,
        bool computeSkyAo = true)
    {
        if (centerHeight <= WaterFloorMeters)
            return new MountainVertexAttributes(0.0, 0.5, 1.0);

        static double UnsinkWater(double v) => v <= WaterFloorMeters ? 0.0 : v;

        double baseSin = System.Math.Sqrt(System.Math.Max(0.0, 1.0 - fineNormalUp * fineNormalUp));
        double preservedSin = baseSin;

        if (tightProbeHalfMeters > 0.0)
        {
            double dt = tightProbeHalfMeters;
            double tw = UnsinkWater(heightAt(east - dt, north));
            double te = UnsinkWater(heightAt(east + dt, north));
            double ts = UnsinkWater(heightAt(east, north - dt));
            double tn = UnsinkWater(heightAt(east, north + dt));
            preservedSin = ComputePreservedSinSlope(centerHeight, tw, te, ts, tn, dt, fineNormalUp);

            if (crestEast != east || crestNorth != north)
            {
                double ch = heightAt(crestEast, crestNorth);
                if (ch > WaterFloorMeters)
                {
                    double cw = UnsinkWater(heightAt(crestEast - dt, crestNorth));
                    double ce = UnsinkWater(heightAt(crestEast + dt, crestNorth));
                    double cs = UnsinkWater(heightAt(crestEast, crestNorth - dt));
                    double cn = UnsinkWater(heightAt(crestEast, crestNorth + dt));
                    double crestSin = ComputePreservedSinSlope(ch, cw, ce, cs, cn, dt, 1.0);
                    if (crestSin > preservedSin)
                        preservedSin = crestSin;
                }
            }
        }

        const double rNear = MountainAttrNearRadiusMeters;
        const double rMid = MountainAttrMidRadiusMeters;
        const double rDiag = MountainAttrDiagRadiusMeters;
        const double dDiag = rDiag * 0.7071067811865475;

        double hNearW = UnsinkWater(heightAt(east - rNear, north));
        double hNearE = UnsinkWater(heightAt(east + rNear, north));
        double hNearS = UnsinkWater(heightAt(east, north - rNear));
        double hNearN = UnsinkWater(heightAt(east, north + rNear));

        double hMidW = UnsinkWater(heightAt(east - rMid, north));
        double hMidE = UnsinkWater(heightAt(east + rMid, north));
        double hMidS = UnsinkWater(heightAt(east, north - rMid));
        double hMidN = UnsinkWater(heightAt(east, north + rMid));

        double avgNear = 0.25 * (hNearW + hNearE + hNearS + hNearN);
        double avgMid = 0.25 * (hMidW + hMidE + hMidS + hMidN);
        double convexity01 = ComputeRidgeConvexity01(centerHeight, avgNear, rNear, avgMid, rMid);

        double skyAo = 1.0;
        if (computeSkyAo)
        {
            double sW = System.Math.Max(0.0, System.Math.Max((hNearW - centerHeight) / rNear, (hMidW - centerHeight) / rMid));
            double sE = System.Math.Max(0.0, System.Math.Max((hNearE - centerHeight) / rNear, (hMidE - centerHeight) / rMid));
            double sS = System.Math.Max(0.0, System.Math.Max((hNearS - centerHeight) / rNear, (hMidS - centerHeight) / rMid));
            double sN = System.Math.Max(0.0, System.Math.Max((hNearN - centerHeight) / rNear, (hMidN - centerHeight) / rMid));

            double sNW = System.Math.Max(0.0, (UnsinkWater(heightAt(east - dDiag, north + dDiag)) - centerHeight) / rDiag);
            double sNE = System.Math.Max(0.0, (UnsinkWater(heightAt(east + dDiag, north + dDiag)) - centerHeight) / rDiag);
            double sSW = System.Math.Max(0.0, (UnsinkWater(heightAt(east - dDiag, north - dDiag)) - centerHeight) / rDiag);
            double sSE = System.Math.Max(0.0, (UnsinkWater(heightAt(east + dDiag, north - dDiag)) - centerHeight) / rDiag);

            double svf = 0.125 * (
                1.0 / (1.0 + sW * sW) +
                1.0 / (1.0 + sE * sE) +
                1.0 / (1.0 + sS * sS) +
                1.0 / (1.0 + sN * sN) +
                1.0 / (1.0 + sNW * sNW) +
                1.0 / (1.0 + sNE * sNE) +
                1.0 / (1.0 + sSW * sSW) +
                1.0 / (1.0 + sSE * sSE));
            skyAo = System.Math.Clamp(svf, MinSkyAo, 1.0);
        }

        return new MountainVertexAttributes(preservedSin, convexity01, skyAo);
    }

    /// <summary>
    /// Samples 8-direction horizon <c>sky_ao</c> and broad mid-radius average height at
    /// (<paramref name="east"/>, <paramref name="north"/>) for stride-2 sub-grid reuse on
    /// fine 25 m LOD 0 chunks.
    /// </summary>
    public static double SampleSkyAoAndMidAverage(
        Func<double, double, double> heightAt,
        double east,
        double north,
        double centerHeight,
        out double avgMidHeight)
    {
        if (centerHeight <= WaterFloorMeters)
        {
            avgMidHeight = centerHeight;
            return 1.0;
        }

        static double UnsinkWater(double v) => v <= WaterFloorMeters ? 0.0 : v;

        const double rNear = MountainAttrNearRadiusMeters;
        const double rMid = MountainAttrMidRadiusMeters;
        const double rDiag = MountainAttrDiagRadiusMeters;
        const double dDiag = rDiag * 0.7071067811865475;

        double hNearW = UnsinkWater(heightAt(east - rNear, north));
        double hNearE = UnsinkWater(heightAt(east + rNear, north));
        double hNearS = UnsinkWater(heightAt(east, north - rNear));
        double hNearN = UnsinkWater(heightAt(east, north + rNear));

        double hMidW = UnsinkWater(heightAt(east - rMid, north));
        double hMidE = UnsinkWater(heightAt(east + rMid, north));
        double hMidS = UnsinkWater(heightAt(east, north - rMid));
        double hMidN = UnsinkWater(heightAt(east, north + rMid));

        avgMidHeight = 0.25 * (hMidW + hMidE + hMidS + hMidN);

        double sW = System.Math.Max(0.0, System.Math.Max((hNearW - centerHeight) / rNear, (hMidW - centerHeight) / rMid));
        double sE = System.Math.Max(0.0, System.Math.Max((hNearE - centerHeight) / rNear, (hMidE - centerHeight) / rMid));
        double sS = System.Math.Max(0.0, System.Math.Max((hNearS - centerHeight) / rNear, (hMidS - centerHeight) / rMid));
        double sN = System.Math.Max(0.0, System.Math.Max((hNearN - centerHeight) / rNear, (hMidN - centerHeight) / rMid));

        double sNW = System.Math.Max(0.0, (UnsinkWater(heightAt(east - dDiag, north + dDiag)) - centerHeight) / rDiag);
        double sNE = System.Math.Max(0.0, (UnsinkWater(heightAt(east + dDiag, north + dDiag)) - centerHeight) / rDiag);
        double sSW = System.Math.Max(0.0, (UnsinkWater(heightAt(east - dDiag, north - dDiag)) - centerHeight) / rDiag);
        double sSE = System.Math.Max(0.0, (UnsinkWater(heightAt(east + dDiag, north - dDiag)) - centerHeight) / rDiag);

        double svf = 0.125 * (
            1.0 / (1.0 + sW * sW) +
            1.0 / (1.0 + sE * sE) +
            1.0 / (1.0 + sS * sS) +
            1.0 / (1.0 + sN * sN) +
            1.0 / (1.0 + sNW * sNW) +
            1.0 / (1.0 + sNE * sNE) +
            1.0 / (1.0 + sSW * sSW) +
            1.0 / (1.0 + sSE * sSE));
        return System.Math.Clamp(svf, MinSkyAo, 1.0);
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
