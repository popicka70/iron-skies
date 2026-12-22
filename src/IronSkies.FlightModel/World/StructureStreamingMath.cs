using System;
using System.Collections.Generic;

namespace IronSkies.FlightModel.World;

/// <summary>
/// One terrain-draped network sample along a road or railway polyline.
/// </summary>
public readonly record struct DrapedSample(
    double East,
    double North,
    double Along,
    double Y,
    double Bank = 0.0);

/// <summary>
/// Pure, engine-free math helpers for structure visibility bounds and adaptive
/// road/railway polyline decimation (spec 0030 Step 2).
/// </summary>
public static class StructureStreamingMath
{
    public const float CellHalfDiagonalFactor = 0.72f;
    public const float CellMarginMeters = 150.0f;
    public const float FallbackHalfDiagonalFactor = 0.75f;
    public const float FallbackHeadroomMeters = 4500.0f;
    public const float VerticalLodCompression = 0.35f;

    public const double CellRoadMaxSpanMeters = 120.0;
    public const double BlockRoadMaxSpanMeters = 250.0;
    public const double RoadMaxHorizErrorMeters = 0.15;
    public const double CellRoadMaxVertErrorMeters = 0.15;
    public const double BlockRoadMaxVertErrorMeters = 0.35;

    /// <summary>
    /// Computes the tight 3D <c>VisibilityRangeEnd</c> for a structure cell/block node
    /// whose shader cross-fade uses <c>d_lod = length(vec3(dx, dy * 0.35, dz))</c>.
    /// </summary>
    public static float ComputeVisibilityRangeEnd(float fadeEnd, float size, float aglMeters)
    {
        float safeFadeEnd = float.IsFinite(fadeEnd) ? MathF.Max(0.0f, fadeEnd) : 0.0f;
        float safeSize = float.IsFinite(size) ? MathF.Max(0.0f, size) : 0.0f;
        float agl = float.IsFinite(aglMeters) ? MathF.Max(0.0f, aglMeters) : 0.0f;

        float compressedY = VerticalLodCompression * agl;
        float maxHorizSq = MathF.Max(0.0f, safeFadeEnd * safeFadeEnd - compressedY * compressedY);
        float max3d = MathF.Sqrt(maxHorizSq + agl * agl);
        float tight = max3d + safeSize * CellHalfDiagonalFactor + CellMarginMeters;
        float ceiling = safeFadeEnd + safeSize * FallbackHalfDiagonalFactor + FallbackHeadroomMeters;
        return MathF.Min(tight, ceiling);
    }

    /// <summary>
    /// Returns true when every point inside a geometry node of bounding half-diagonal
    /// <paramref name="halfDiag"/> around horizontal distance <paramref name="horizDist"/>
    /// (plus <paramref name="margin"/> travel headroom) lies strictly inside the opaque
    /// band <c>[fadeInEnd, fadeOutStart]</c> of the shader's <c>d_lod</c> metric, so no
    /// fragment can ever discard and an opaque no-discard shader can replace the dither pass.
    /// </summary>
    public static bool IsStrictlyOpaque(
        double horizDist,
        double halfDiag,
        double agl,
        double fadeInEnd,
        double fadeOutStart,
        double margin = 250.0)
    {
        if (!double.IsFinite(horizDist) || !double.IsFinite(halfDiag) || !double.IsFinite(agl)
            || !double.IsFinite(fadeInEnd) || !double.IsFinite(fadeOutStart) || !double.IsFinite(margin))
        {
            return false;
        }

        double safeHoriz = System.Math.Max(0.0, horizDist);
        double safeHalfDiag = System.Math.Max(0.0, halfDiag);
        double safeMargin = System.Math.Max(0.0, margin);
        double safeAgl = System.Math.Max(0.0, agl);

        double minDist = System.Math.Max(0.0, safeHoriz - safeHalfDiag - safeMargin);
        double maxHoriz = safeHoriz + safeHalfDiag + safeMargin;
        double compressedY = VerticalLodCompression * safeAgl;
        double maxDist = System.Math.Sqrt(maxHoriz * maxHoriz + compressedY * compressedY);

        return minDist >= fadeInEnd && maxDist <= fadeOutStart;
    }

    /// <summary>
    /// Computes twice the signed 2D area of a closed ring in ENU <c>(east, north)</c>
    /// coordinates. Positive means counter-clockwise in ENU; negative means clockwise.
    /// </summary>
    public static double ComputeRingSignedArea2(
        ReadOnlySpan<float> points,
        int ringStart,
        int ringSize)
    {
        if (ringSize < 3 || ringStart < 0 || (ringStart + ringSize) * 2 > points.Length)
        {
            return 0.0;
        }

        double area2 = 0.0;
        for (int i = 0; i < ringSize; i++)
        {
            int a = (ringStart + i) * 2;
            int b = (ringStart + ((i + 1) % ringSize)) * 2;
            double ae = points[a];
            double an = points[a + 1];
            double be = points[b];
            double bn = points[b + 1];
            area2 += ae * bn - be * an;
        }

        return area2;
    }

    /// <summary>
    /// Returns true when an unflipped wall quad <c>(a0, b0, b1, a1)</c> emitted along ring
    /// edge <c>a -&gt; b</c> in Godot local coordinates <c>(X = E, Y = up, Z = -N)</c> faces
    /// inward and must flip to <c>(a0, b1, b0)</c> / <c>(a0, a1, b1)</c> for Godot 4
    /// clockwise front-face <c>cull_back</c>.
    /// </summary>
    public static bool ShouldFlipWallQuadToCw(double ringArea2, bool isHole) =>
        isHole ? ringArea2 < 0.0 : ringArea2 > 0.0;

    /// <summary>
    /// Returns true when a triangle <c>(a, b, c)</c> in Godot coordinates has
    /// <c>(c - a) x (b - a)</c> pointing opposite to <paramref name="nx"/>,
    /// <paramref name="ny"/>, <paramref name="nz"/>, meaning <c>b</c> and <c>c</c> must
    /// swap so the triangle is Godot 4 clockwise front-facing.
    /// </summary>
    public static bool ShouldFlipToCw(
        float ax, float ay, float az,
        float bx, float by, float bz,
        float cx, float cy, float cz,
        float nx, float ny, float nz)
    {
        float ux = cx - ax, uy = cy - ay, uz = cz - az;
        float vx = bx - ax, vy = by - ay, vz = bz - az;
        float crossX = uy * vz - uz * vy;
        float crossY = uz * vx - ux * vz;
        float crossZ = ux * vy - uy * vx;
        return crossX * nx + crossY * ny + crossZ * nz < 0.0f;
    }

    /// <summary>
    /// Returns true when a top-facing triangle <c>(a, b, c)</c> in Godot coordinates has
    /// negative Y component in <c>(c - a) x (b - a)</c> and must swap <c>(b, c)</c> to face +Y.
    /// </summary>
    public static bool ShouldFlipTopFacingToCw(
        float ax, float az,
        float bx, float bz,
        float cx, float cz)
    {
        float ux = cx - ax, uz = cz - az;
        float vx = bx - ax, vz = bz - az;
        float crossY = uz * vx - ux * vz;
        return crossY < 0.0f;
    }

    /// <summary>
    /// Simplifies a densified, terrain-draped non-bridge road/railway sample list by
    /// collapsing straight, flat runs into longer chords while preserving endpoints,
    /// curves (horizontal XZ error &gt; <paramref name="maxHorizErrM"/>), and terrain
    /// relief (vertical Y deviation &gt; <paramref name="maxVertErrM"/>). Cumulative
    /// <see cref="DrapedSample.Along"/> UV distances are preserved verbatim on kept samples.
    /// </summary>
    public static List<DrapedSample> SimplifyDrapedSamples(
        IReadOnlyList<DrapedSample> samples,
        double maxSpanM = CellRoadMaxSpanMeters,
        double maxHorizErrM = RoadMaxHorizErrorMeters,
        double maxVertErrM = CellRoadMaxVertErrorMeters)
    {
        var result = new List<DrapedSample>(samples.Count);
        SimplifyDrapedSamples(samples, result, maxSpanM, maxHorizErrM, maxVertErrM);
        return result;
    }

    /// <summary>
    /// Zero-allocation overload of <see cref="SimplifyDrapedSamples"/> that writes kept
    /// samples into <paramref name="dest"/> after clearing it.
    /// <paramref name="maxCutM"/> separately limits how far a chord may drop below a sample.
    /// </summary>
    public static void SimplifyDrapedSamples(
        IReadOnlyList<DrapedSample> samples,
        List<DrapedSample> dest,
        double maxSpanM = CellRoadMaxSpanMeters,
        double maxHorizErrM = RoadMaxHorizErrorMeters,
        double maxVertErrM = CellRoadMaxVertErrorMeters,
        double maxCutM = double.PositiveInfinity)
    {
        dest.Clear();
        int count = samples.Count;
        if (count == 0)
        {
            return;
        }

        if (dest.Capacity < count)
        {
            dest.Capacity = count;
        }

        if (count <= 2)
        {
            for (int i = 0; i < count; i++)
            {
                dest.Add(samples[i]);
            }

            return;
        }

        double maxHorizSq = maxHorizErrM * maxHorizErrM;
        double maxSpanSq = maxSpanM * maxSpanM;

        int anchor = 0;
        dest.Add(samples[0]);

        while (anchor < count - 1)
        {
            int bestEnd = anchor + 1;
            DrapedSample a = samples[anchor];

            for (int end = anchor + 2; end < count; end++)
            {
                DrapedSample b = samples[end];
                double dx = b.East - a.East;
                double dn = b.North - a.North;
                double chordLenSq = dx * dx + dn * dn;
                if (chordLenSq > maxSpanSq)
                {
                    break;
                }

                bool valid = true;
                double dy = b.Y - a.Y;
                for (int k = anchor + 1; k < end; k++)
                {
                    DrapedSample p = samples[k];
                    double px = p.East - a.East;
                    double pn = p.North - a.North;

                    double horizSq;
                    double interpY;
                    double interpBank;
                    if (chordLenSq < 1e-12)
                    {
                        horizSq = px * px + pn * pn;
                        interpY = a.Y;
                        interpBank = a.Bank;
                    }
                    else
                    {
                        double t = (px * dx + pn * dn) / chordLenSq;
                        if (t < -1e-6 || t > 1.0 + 1e-6)
                        {
                            valid = false;
                            break;
                        }

                        double tc = t < 0.0 ? 0.0 : (t > 1.0 ? 1.0 : t);
                        double rx = px - tc * dx;
                        double rn = pn - tc * dn;
                        horizSq = rx * rx + rn * rn;
                        interpY = a.Y + dy * tc;
                        interpBank = a.Bank + (b.Bank - a.Bank) * tc;
                    }

                    // Error at the worse edge of a leaning section.
                    double middle = p.Y - interpY;
                    double lean = System.Math.Abs(p.Bank - interpBank);
                    if (horizSq > maxHorizSq || System.Math.Abs(middle) + lean > maxVertErrM
                        || middle + lean > maxCutM)
                    {
                        valid = false;
                        break;
                    }
                }

                if (!valid)
                {
                    break;
                }

                bestEnd = end;
            }

            dest.Add(samples[bestEnd]);
            anchor = bestEnd;
        }
    }
}
