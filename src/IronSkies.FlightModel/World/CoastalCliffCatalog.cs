using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Data-driven catalog of coastal cliff lithology corridors (ADR-0026 / Spec 0048)
/// projected into local theatre EPSG:32630 coordinates. Zero-alloc query methods
/// feed both chunk rock-flagging and shader segment uniforms.
/// </summary>
public sealed class CoastalCliffCatalog
{
    public readonly record struct CliffMaterial(
        int Id,
        float BaseR,
        float BaseG,
        float BaseB,
        float StrataR,
        float StrataG,
        float StrataB,
        float TalusR,
        float TalusG,
        float TalusB);

    public readonly record struct CliffSegment(
        double AEast,
        double ANorth,
        double BEast,
        double BNorth,
        float HalfWidthMeters,
        float MaxElevMeters,
        float MinSlopeSin,
        float FullSlopeSin,
        float SeaDirEast,
        float SeaDirNorth,
        int MaterialId,
        CliffMaterial Material);

    private readonly CliffSegment[] _segments;
    private readonly double _minE;
    private readonly double _minN;
    private readonly double _maxE;
    private readonly double _maxN;

    private CoastalCliffCatalog(CliffSegment[] segments)
    {
        _segments = segments;
        if (segments.Length == 0)
        {
            _minE = _minN = _maxE = _maxN = 0.0;
            return;
        }

        double minE = double.PositiveInfinity, minN = double.PositiveInfinity;
        double maxE = double.NegativeInfinity, maxN = double.NegativeInfinity;
        for (int i = 0; i < segments.Length; i++)
        {
            CliffSegment s = segments[i];
            double pad = s.HalfWidthMeters;
            minE = System.Math.Min(minE, System.Math.Min(s.AEast, s.BEast) - pad);
            minN = System.Math.Min(minN, System.Math.Min(s.ANorth, s.BNorth) - pad);
            maxE = System.Math.Max(maxE, System.Math.Max(s.AEast, s.BEast) + pad);
            maxN = System.Math.Max(maxN, System.Math.Max(s.ANorth, s.BNorth) + pad);
        }

        _minE = minE;
        _minN = minN;
        _maxE = maxE;
        _maxN = maxN;
    }

    public int SegmentCount => _segments.Length;

    public static CoastalCliffCatalog FromJson(
        string json,
        double originEasting = AirfieldCatalog.DefaultEuropeOriginEasting,
        double originNorthing = AirfieldCatalog.DefaultEuropeOriginNorthing)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;

        var materials = new Dictionary<string, CliffMaterial>(StringComparer.OrdinalIgnoreCase);
        if (root.TryGetProperty("materials", out JsonElement matObj))
        {
            foreach (JsonProperty prop in matObj.EnumerateObject())
            {
                JsonElement m = prop.Value;
                int id = m.TryGetProperty("id", out JsonElement idEl) ? idEl.GetInt32() : 0;
                (float br, float bg, float bb) = ReadSrgbAsLinear(m, "baseAlbedoSrgb", (0.85f, 0.84f, 0.79f));
                (float sr, float sg, float sb) = ReadSrgbAsLinear(m, "strataDarkSrgb", (0.46f, 0.45f, 0.42f));
                (float tr, float tg, float tb) = ReadSrgbAsLinear(m, "talusAlbedoSrgb", (0.80f, 0.79f, 0.74f));
                materials[prop.Name] = new CliffMaterial(id, br, bg, bb, sr, sg, sb, tr, tg, tb);
            }
        }

        var defaultMat = new CliffMaterial(0, 0.69f, 0.67f, 0.59f, 0.18f, 0.17f, 0.15f, 0.61f, 0.59f, 0.51f);
        var list = new List<CliffSegment>();
        if (!root.TryGetProperty("corridors", out JsonElement corridors))
        {
            return new CoastalCliffCatalog(Array.Empty<CliffSegment>());
        }

        foreach (JsonElement c in corridors.EnumerateArray())
        {
            string matName = c.TryGetProperty("material", out JsonElement mEl)
                ? mEl.GetString() ?? "chalk_white"
                : "chalk_white";
            CliffMaterial mat = materials.TryGetValue(matName, out CliffMaterial found) ? found : defaultMat;
            float halfW = c.TryGetProperty("halfWidthMeters", out JsonElement hwEl) ? hwEl.GetSingle() : 700.0f;
            float maxElev = c.TryGetProperty("maxElevMeters", out JsonElement meEl) ? meEl.GetSingle() : 180.0f;
            float minSlope = c.TryGetProperty("minSlopeSin", out JsonElement msEl) ? msEl.GetSingle() : 0.18f;
            float fullSlope = c.TryGetProperty("fullSlopeSin", out JsonElement fsEl) ? fsEl.GetSingle() : 0.34f;

            float seaE = 0.0f, seaN = -1.0f;
            if (c.TryGetProperty("seaDirEnu", out JsonElement sdEl) && sdEl.GetArrayLength() >= 2)
            {
                float sx = sdEl[0].GetSingle();
                float sy = sdEl[1].GetSingle();
                float len = MathF.Sqrt(sx * sx + sy * sy);
                if (len > 1e-4f)
                {
                    seaE = sx / len;
                    seaN = sy / len;
                }
            }

            if (!c.TryGetProperty("pointsLonLat", out JsonElement ptsEl) || ptsEl.GetArrayLength() < 2)
                continue;

            int n = ptsEl.GetArrayLength();
            var localPts = new (double E, double N)[n];
            for (int i = 0; i < n; i++)
            {
                double lonDeg = ptsEl[i][0].GetDouble();
                double latDeg = ptsEl[i][1].GetDouble();
                AirfieldCatalog.Wgs84Projection.Utm utm = AirfieldCatalog.Wgs84Projection.Project(
                    latDeg * DeterministicMath.DegToRad,
                    lonDeg * DeterministicMath.DegToRad);
                localPts[i] = (utm.East - originEasting, utm.North - originNorthing);
            }

            for (int i = 0; i < n - 1; i++)
            {
                list.Add(new CliffSegment(
                    localPts[i].E, localPts[i].N,
                    localPts[i + 1].E, localPts[i + 1].N,
                    halfW, maxElev, minSlope, fullSlope,
                    seaE, seaN, mat.Id, mat));
            }
        }

        return new CoastalCliffCatalog(list.ToArray());
    }

    public bool IntersectsBox(double minE, double minN, double maxE, double maxN)
    {
        if (_segments.Length == 0 || maxE < _minE || minE > _maxE || maxN < _minN || minN > _maxN)
            return false;

        for (int i = 0; i < _segments.Length; i++)
        {
            CliffSegment s = _segments[i];
            double pad = s.HalfWidthMeters;
            double sMinE = System.Math.Min(s.AEast, s.BEast) - pad;
            double sMaxE = System.Math.Max(s.AEast, s.BEast) + pad;
            if (maxE < sMinE || minE > sMaxE)
                continue;
            double sMinN = System.Math.Min(s.ANorth, s.BNorth) - pad;
            double sMaxN = System.Math.Max(s.ANorth, s.BNorth) + pad;
            if (maxN < sMinN || minN > sMaxN)
                continue;

            double cx = 0.5 * (minE + maxE);
            double cy = 0.5 * (minN + maxN);
            double boxDiag = 0.5 * System.Math.Sqrt((maxE - minE) * (maxE - minE) + (maxN - minN) * (maxN - minN));
            if (PointToSegmentDistanceSq(cx, cy, s) <= (pad + boxDiag) * (pad + boxDiag))
                return true;
        }

        return false;
    }

    public int SelectNearestSegments(
        double focusE, double focusN, double maxRadiusMeters, Span<CliffSegment> output)
    {
        if (_segments.Length == 0 || output.IsEmpty)
            return 0;

        double limitSq = maxRadiusMeters * maxRadiusMeters;
        Span<double> bestDistSq = stackalloc double[output.Length];
        int count = 0;

        for (int i = 0; i < _segments.Length; i++)
        {
            CliffSegment s = _segments[i];
            double maxReach = maxRadiusMeters + s.HalfWidthMeters;
            double dSq = PointToSegmentDistanceSq(focusE, focusN, s);
            if (dSq > maxReach * maxReach && dSq > limitSq)
                continue;

            if (count < output.Length)
            {
                int pos = count++;
                while (pos > 0 && bestDistSq[pos - 1] > dSq)
                {
                    bestDistSq[pos] = bestDistSq[pos - 1];
                    output[pos] = output[pos - 1];
                    pos--;
                }
                bestDistSq[pos] = dSq;
                output[pos] = s;
            }
            else if (dSq < bestDistSq[count - 1])
            {
                int pos = count - 1;
                while (pos > 0 && bestDistSq[pos - 1] > dSq)
                {
                    bestDistSq[pos] = bestDistSq[pos - 1];
                    output[pos] = output[pos - 1];
                    pos--;
                }
                bestDistSq[pos] = dSq;
                output[pos] = s;
            }
        }

        return count;
    }

    private static double PointToSegmentDistanceSq(double px, double py, in CliffSegment s)
    {
        double vx = s.BEast - s.AEast;
        double vy = s.BNorth - s.ANorth;
        double wx = px - s.AEast;
        double wy = py - s.ANorth;
        double lenSq = vx * vx + vy * vy;
        double t = lenSq > 1e-6 ? System.Math.Clamp((wx * vx + wy * vy) / lenSq, 0.0, 1.0) : 0.0;
        double dx = wx - t * vx;
        double dy = wy - t * vy;
        return dx * dx + dy * dy;
    }

    private static (float R, float G, float B) ReadSrgbAsLinear(
        JsonElement element, string property, (float R, float G, float B) fallbackSrgb)
    {
        float r = fallbackSrgb.R, g = fallbackSrgb.G, b = fallbackSrgb.B;
        if (element.TryGetProperty(property, out JsonElement arr) && arr.GetArrayLength() >= 3)
        {
            r = arr[0].GetSingle();
            g = arr[1].GetSingle();
            b = arr[2].GetSingle();
        }
        return (SrgbToLinear(r), SrgbToLinear(g), SrgbToLinear(b));
    }

    private static float SrgbToLinear(float c) =>
        c <= 0.04045f ? c / 12.92f : MathF.Pow((c + 0.055f) / 1.055f, 2.4f);
}
