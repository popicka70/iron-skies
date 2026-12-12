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
    double Y);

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
        int count = samples.Count;
        var result = new List<DrapedSample>(count);
        if (count == 0)
        {
            return result;
        }

        if (count <= 2)
        {
            for (int i = 0; i < count; i++)
            {
                result.Add(samples[i]);
            }

            return result;
        }

        double maxHorizSq = maxHorizErrM * maxHorizErrM;
        double maxSpanSq = maxSpanM * maxSpanM;

        int anchor = 0;
        result.Add(samples[0]);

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
                    if (chordLenSq < 1e-12)
                    {
                        horizSq = px * px + pn * pn;
                        interpY = a.Y;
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
                    }

                    if (horizSq > maxHorizSq || System.Math.Abs(p.Y - interpY) > maxVertErrM)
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

            result.Add(samples[bestEnd]);
            anchor = bestEnd;
        }

        return result;
    }
}
