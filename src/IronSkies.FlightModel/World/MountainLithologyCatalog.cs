using System;
using System.Collections.Generic;
using System.Text.Json;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Data-driven catalog of regional European and North African mountain lithology zones
/// (Spec 0165) projected into local theatre EPSG:32630 coordinates. Zero-allocation query
/// methods select up to 8 active regional zones around the camera for GPU upload in both
/// flat and <c>--globe</c> modes, and expose deterministic point sampling for tests/tools.
/// </summary>
public sealed class MountainLithologyCatalog
{
    public const int MaxActiveShaderZones = 8;

    public readonly record struct LithologyProfile(
        double BaseR,
        double BaseG,
        double BaseB,
        double CreviceR,
        double CreviceG,
        double CreviceB,
        double ScreeR,
        double ScreeG,
        double ScreeB,
        double WeightGranite,
        double WeightLimestone,
        double WeightDarkGneiss,
        double WeightAridSedimentary,
        double StrataStrength,
        double StrataDip,
        double WaterStreakIntensity,
        double SnowShedSinSlope,
        double TreelineElevMeters,
        double KrummholzSpanMeters,
        double ScreeBoost);

    public readonly record struct LithologyZone(
        string Id,
        int Priority,
        double CenterEast,
        double CenterNorth,
        double RadiusEastMeters,
        double RadiusNorthMeters,
        double CosRotation,
        double SinRotation,
        double InnerFalloffFraction,
        LithologyProfile Profile)
    {
        public double MaxRadiusMeters => DeterministicMath.Max(RadiusEastMeters, RadiusNorthMeters);
    }

    private readonly LithologyZone[] _zones;
    public LithologyProfile DefaultProfile { get; }

    private MountainLithologyCatalog(LithologyZone[] zones, LithologyProfile defaultProfile)
    {
        _zones = zones;
        DefaultProfile = defaultProfile;
    }

    public int ZoneCount => _zones.Length;

    public static LithologyProfile FallbackAlpineProfile { get; } = new(
        BaseR: SrgbToLinear(0.44),
        BaseG: SrgbToLinear(0.45),
        BaseB: SrgbToLinear(0.46),
        CreviceR: SrgbToLinear(0.17),
        CreviceG: SrgbToLinear(0.18),
        CreviceB: SrgbToLinear(0.20),
        ScreeR: SrgbToLinear(0.54),
        ScreeG: SrgbToLinear(0.54),
        ScreeB: SrgbToLinear(0.53),
        WeightGranite: 0.60,
        WeightLimestone: 0.20,
        WeightDarkGneiss: 0.20,
        WeightAridSedimentary: 0.00,
        StrataStrength: 0.12,
        StrataDip: 0.05,
        WaterStreakIntensity: 0.30,
        SnowShedSinSlope: DeterministicMath.Sin(46.0 * DeterministicMath.DegToRad),
        TreelineElevMeters: 1850.0,
        KrummholzSpanMeters: 200.0,
        ScreeBoost: 1.10);

    public static MountainLithologyCatalog FromJson(
        string json,
        double originEasting = AirfieldCatalog.DefaultEuropeOriginEasting,
        double originNorthing = AirfieldCatalog.DefaultEuropeOriginNorthing,
        string crs = "EPSG:32630")
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;

        LithologyProfile fallback = root.TryGetProperty("default", out JsonElement defEl)
            ? ReadProfile(defEl, FallbackAlpineProfile)
            : FallbackAlpineProfile;

        if (!root.TryGetProperty("zones", out JsonElement zonesEl) || zonesEl.ValueKind != JsonValueKind.Array)
            return new MountainLithologyCatalog(Array.Empty<LithologyZone>(), fallback);

        string targetCrs = string.IsNullOrWhiteSpace(crs) ? "EPSG:32630" : crs.Trim();
        var list = new List<LithologyZone>();
        foreach (JsonElement z in zonesEl.EnumerateArray())
        {
            string zoneCrs = z.TryGetProperty("crs", out JsonElement crsEl) && crsEl.ValueKind == JsonValueKind.String
                ? (crsEl.GetString() ?? "EPSG:32630").Trim()
                : "EPSG:32630";
            if (!string.Equals(zoneCrs, targetCrs, StringComparison.OrdinalIgnoreCase))
            {
                continue;
            }

            string id = z.TryGetProperty("id", out JsonElement idEl) ? idEl.GetString() ?? "zone" : "zone";
            int priority = z.TryGetProperty("priority", out JsonElement prEl) ? prEl.GetInt32() : 5;
            double centerLon = z.TryGetProperty("centerLon", out JsonElement lonEl) ? lonEl.GetDouble() : 0.0;
            double centerLat = z.TryGetProperty("centerLat", out JsonElement latEl) ? latEl.GetDouble() : 46.0;
            double radiusEastM = DeterministicMath.Max(
                1_000.0,
                (z.TryGetProperty("radiusEastKm", out JsonElement reEl) ? reEl.GetDouble() : 50.0) * 1_000.0);
            double radiusNorthM = DeterministicMath.Max(
                1_000.0,
                (z.TryGetProperty("radiusNorthKm", out JsonElement rnEl) ? rnEl.GetDouble() : 50.0) * 1_000.0);
            double rotDeg = z.TryGetProperty("rotationDeg", out JsonElement rotEl) ? rotEl.GetDouble() : 0.0;
            double inner = Clamp(
                z.TryGetProperty("innerFalloffFraction", out JsonElement inEl) ? inEl.GetDouble() : 0.65,
                0.05, 0.98);

            (double east, double north, _) = AirfieldCatalog.ProjectToCrs(centerLat, centerLon, targetCrs);
            double centerE = east - originEasting;
            double centerN = north - originNorthing;

            double rotRad = rotDeg * DeterministicMath.DegToRad;
            double cosRot = DeterministicMath.Cos(rotRad);
            double sinRot = DeterministicMath.Sin(rotRad);

            LithologyProfile profile = ReadProfile(z, fallback);
            list.Add(new LithologyZone(
                id, priority, centerE, centerN, radiusEastM, radiusNorthM,
                cosRot, sinRot, inner, profile));
        }

        return new MountainLithologyCatalog(list.ToArray(), fallback);
    }

    /// <summary>
    /// Zero-allocation selection of up to <paramref name="output"/>.Length active mountain
    /// lithology zones overlapping a camera view radius <paramref name="viewRadiusMeters"/>.
    /// Zones are ranked by edge clearance (active/nearest first, then highest priority).
    /// </summary>
    public int SelectActiveZones(
        double focusEast,
        double focusNorth,
        double viewRadiusMeters,
        Span<LithologyZone> output)
    {
        if (_zones.Length == 0 || output.IsEmpty)
            return 0;

        Span<double> bestScore = stackalloc double[output.Length];
        int count = 0;

        for (int i = 0; i < _zones.Length; i++)
        {
            ref readonly LithologyZone z = ref _zones[i];
            double dx = focusEast - z.CenterEast;
            double dy = focusNorth - z.CenterNorth;
            double dist = DeterministicMath.Sqrt(dx * dx + dy * dy);
            double reach = viewRadiusMeters + z.MaxRadiusMeters;
            if (dist > reach)
                continue;

            // Normalized ellipsoid distance at focus; zones containing the camera sort first,
            // broken by priority so inner high-priority massifs (e.g. High Tatras) are never
            // evicted by wider neighbouring ranges.
            double u = dx * z.CosRotation + dy * z.SinRotation;
            double v = -dx * z.SinRotation + dy * z.CosRotation;
            double normDist = DeterministicMath.Sqrt(
                (u / z.RadiusEastMeters) * (u / z.RadiusEastMeters)
                + (v / z.RadiusNorthMeters) * (v / z.RadiusNorthMeters));
            double score = normDist <= 1.0
                ? -100.0 - z.Priority + normDist
                : (dist - z.MaxRadiusMeters) / DeterministicMath.Max(viewRadiusMeters, 1.0) - z.Priority * 0.01;

            if (count < output.Length)
            {
                int pos = count++;
                while (pos > 0 && bestScore[pos - 1] > score)
                {
                    bestScore[pos] = bestScore[pos - 1];
                    output[pos] = output[pos - 1];
                    pos--;
                }
                bestScore[pos] = score;
                output[pos] = z;
            }
            else if (score < bestScore[count - 1])
            {
                int pos = count - 1;
                while (pos > 0 && bestScore[pos - 1] > score)
                {
                    bestScore[pos] = bestScore[pos - 1];
                    output[pos] = output[pos - 1];
                    pos--;
                }
                bestScore[pos] = score;
                output[pos] = z;
            }
        }

        return count;
    }

    /// <summary>
    /// Deterministic zero-allocation point evaluation matching the GPU shader's priority-aware
    /// smooth blending across active mountain lithology zones.
    /// </summary>
    public LithologyProfile SampleAtLocal(double east, double north)
    {
        if (_zones.Length == 0)
            return DefaultProfile;

        double remainUncovered = 1.0;
        double sumPrioW = 0.0;

        double baseR = 0.0, baseG = 0.0, baseB = 0.0;
        double crevR = 0.0, crevG = 0.0, crevB = 0.0;
        double screeR = 0.0, screeG = 0.0, screeB = 0.0;
        double w0 = 0.0, w1 = 0.0, w2 = 0.0, w3 = 0.0;
        double strata = 0.0, dip = 0.0, streak = 0.0;
        double snowSin = 0.0, treeline = 0.0, krumm = 0.0, screeBoost = 0.0;

        for (int i = 0; i < _zones.Length; i++)
        {
            ref readonly LithologyZone z = ref _zones[i];
            double rawW = EvaluateZoneWeight(in z, east, north);
            if (rawW <= 1e-6)
                continue;

            remainUncovered *= (1.0 - rawW);
            double prioW = rawW * PriorityWeight(z.Priority);
            sumPrioW += prioW;

            LithologyProfile p = z.Profile;
            baseR += p.BaseR * prioW;
            baseG += p.BaseG * prioW;
            baseB += p.BaseB * prioW;
            crevR += p.CreviceR * prioW;
            crevG += p.CreviceG * prioW;
            crevB += p.CreviceB * prioW;
            screeR += p.ScreeR * prioW;
            screeG += p.ScreeG * prioW;
            screeB += p.ScreeB * prioW;
            w0 += p.WeightGranite * prioW;
            w1 += p.WeightLimestone * prioW;
            w2 += p.WeightDarkGneiss * prioW;
            w3 += p.WeightAridSedimentary * prioW;
            strata += p.StrataStrength * prioW;
            dip += p.StrataDip * prioW;
            streak += p.WaterStreakIntensity * prioW;
            snowSin += p.SnowShedSinSlope * prioW;
            treeline += p.TreelineElevMeters * prioW;
            krumm += p.KrummholzSpanMeters * prioW;
            screeBoost += p.ScreeBoost * prioW;
        }

        if (sumPrioW <= 1e-9)
            return DefaultProfile;

        double cover = Clamp(1.0 - remainUncovered, 0.0, 1.0);
        double invW = 1.0 / sumPrioW;
        LithologyProfile d = DefaultProfile;

        double nw0 = Lerp(d.WeightGranite, w0 * invW, cover);
        double nw1 = Lerp(d.WeightLimestone, w1 * invW, cover);
        double nw2 = Lerp(d.WeightDarkGneiss, w2 * invW, cover);
        double nw3 = Lerp(d.WeightAridSedimentary, w3 * invW, cover);
        double archSum = nw0 + nw1 + nw2 + nw3;
        if (archSum > 1e-9)
        {
            double invArch = 1.0 / archSum;
            nw0 *= invArch;
            nw1 *= invArch;
            nw2 *= invArch;
            nw3 *= invArch;
        }

        return new LithologyProfile(
            BaseR: Lerp(d.BaseR, baseR * invW, cover),
            BaseG: Lerp(d.BaseG, baseG * invW, cover),
            BaseB: Lerp(d.BaseB, baseB * invW, cover),
            CreviceR: Lerp(d.CreviceR, crevR * invW, cover),
            CreviceG: Lerp(d.CreviceG, crevG * invW, cover),
            CreviceB: Lerp(d.CreviceB, crevB * invW, cover),
            ScreeR: Lerp(d.ScreeR, screeR * invW, cover),
            ScreeG: Lerp(d.ScreeG, screeG * invW, cover),
            ScreeB: Lerp(d.ScreeB, screeB * invW, cover),
            WeightGranite: nw0,
            WeightLimestone: nw1,
            WeightDarkGneiss: nw2,
            WeightAridSedimentary: nw3,
            StrataStrength: Lerp(d.StrataStrength, strata * invW, cover),
            StrataDip: Lerp(d.StrataDip, dip * invW, cover),
            WaterStreakIntensity: Lerp(d.WaterStreakIntensity, streak * invW, cover),
            SnowShedSinSlope: Lerp(d.SnowShedSinSlope, snowSin * invW, cover),
            TreelineElevMeters: Lerp(d.TreelineElevMeters, treeline * invW, cover),
            KrummholzSpanMeters: Lerp(d.KrummholzSpanMeters, krumm * invW, cover),
            ScreeBoost: Lerp(d.ScreeBoost, screeBoost * invW, cover));
    }

    public LithologyProfile SampleAtLonLat(
        double lonDeg,
        double latDeg,
        double originEasting = AirfieldCatalog.DefaultEuropeOriginEasting,
        double originNorthing = AirfieldCatalog.DefaultEuropeOriginNorthing)
    {
        AirfieldCatalog.Wgs84Projection.Utm utm = AirfieldCatalog.Wgs84Projection.Project(
            latDeg * DeterministicMath.DegToRad,
            lonDeg * DeterministicMath.DegToRad);
        return SampleAtLocal(utm.East - originEasting, utm.North - originNorthing);
    }

    public static double EvaluateZoneWeight(in LithologyZone zone, double east, double north)
    {
        double dx = east - zone.CenterEast;
        double dy = north - zone.CenterNorth;
        double u = dx * zone.CosRotation + dy * zone.SinRotation;
        double v = -dx * zone.SinRotation + dy * zone.CosRotation;
        double rx = u / zone.RadiusEastMeters;
        double ry = v / zone.RadiusNorthMeters;
        double dSq = rx * rx + ry * ry;
        if (dSq >= 1.0)
            return 0.0;
        double d = DeterministicMath.Sqrt(dSq);
        return 1.0 - SmoothStep(zone.InnerFalloffFraction, 1.0, d);
    }

    public static double PriorityWeight(int priority)
    {
        double exponent = Clamp(priority - 5.0, -4.0, 5.0) * 1.5;
        return DeterministicMath.Pow(2.0, exponent);
    }

    private static LithologyProfile ReadProfile(JsonElement el, LithologyProfile fallback)
    {
        (double br, double bg, double bb) = ReadSrgbAsLinear(
            el, "baseAlbedoSrgb", (fallback.BaseR, fallback.BaseG, fallback.BaseB));
        (double cr, double cg, double cb) = ReadSrgbAsLinear(
            el, "creviceAlbedoSrgb", (fallback.CreviceR, fallback.CreviceG, fallback.CreviceB));
        (double sr, double sg, double sb) = ReadSrgbAsLinear(
            el, "screeAlbedoSrgb", (fallback.ScreeR, fallback.ScreeG, fallback.ScreeB));

        double w0 = fallback.WeightGranite;
        double w1 = fallback.WeightLimestone;
        double w2 = fallback.WeightDarkGneiss;
        double w3 = fallback.WeightAridSedimentary;
        if (el.TryGetProperty("archetypeWeights", out JsonElement aw) && aw.GetArrayLength() >= 4)
        {
            w0 = DeterministicMath.Max(0.0, aw[0].GetDouble());
            w1 = DeterministicMath.Max(0.0, aw[1].GetDouble());
            w2 = DeterministicMath.Max(0.0, aw[2].GetDouble());
            w3 = DeterministicMath.Max(0.0, aw[3].GetDouble());
            double sum = w0 + w1 + w2 + w3;
            if (sum > 1e-9)
            {
                double inv = 1.0 / sum;
                w0 *= inv;
                w1 *= inv;
                w2 *= inv;
                w3 *= inv;
            }
            else
            {
                w0 = 1.0;
                w1 = w2 = w3 = 0.0;
            }
        }

        double strata = Clamp(
            el.TryGetProperty("strataStrength", out JsonElement stEl) ? stEl.GetDouble() : fallback.StrataStrength,
            0.0, 1.0);
        double dip = Clamp(
            el.TryGetProperty("strataDip", out JsonElement dipEl) ? dipEl.GetDouble() : fallback.StrataDip,
            -0.45, 0.45);
        double streak = Clamp(
            el.TryGetProperty("waterStreakIntensity", out JsonElement wsEl)
                ? wsEl.GetDouble()
                : fallback.WaterStreakIntensity,
            0.0, 1.0);

        double snowSin = fallback.SnowShedSinSlope;
        if (el.TryGetProperty("snowShedAngleDeg", out JsonElement saEl))
        {
            double deg = Clamp(saEl.GetDouble(), 30.0, 68.0);
            snowSin = DeterministicMath.Sin(deg * DeterministicMath.DegToRad);
        }

        double treeline = Clamp(
            el.TryGetProperty("treelineElevMeters", out JsonElement tlEl)
                ? tlEl.GetDouble()
                : fallback.TreelineElevMeters,
            0.0, 3500.0);
        double krumm = Clamp(
            el.TryGetProperty("krummholzSpanMeters", out JsonElement krEl)
                ? krEl.GetDouble()
                : fallback.KrummholzSpanMeters,
            50.0, 600.0);
        double screeBoost = Clamp(
            el.TryGetProperty("screeBoost", out JsonElement sbEl) ? sbEl.GetDouble() : fallback.ScreeBoost,
            0.25, 2.0);

        return new LithologyProfile(
            br, bg, bb, cr, cg, cb, sr, sg, sb,
            w0, w1, w2, w3,
            strata, dip, streak, snowSin, treeline, krumm, screeBoost);
    }

    private static (double R, double G, double B) ReadSrgbAsLinear(
        JsonElement element,
        string property,
        (double R, double G, double B) fallbackLinear)
    {
        if (!element.TryGetProperty(property, out JsonElement arr) || arr.GetArrayLength() < 3)
            return fallbackLinear;

        return (
            SrgbToLinear(Clamp(arr[0].GetDouble(), 0.0, 1.0)),
            SrgbToLinear(Clamp(arr[1].GetDouble(), 0.0, 1.0)),
            SrgbToLinear(Clamp(arr[2].GetDouble(), 0.0, 1.0)));
    }

    public static double SrgbToLinear(double c) =>
        c <= 0.04045 ? c / 12.92 : DeterministicMath.Pow((c + 0.055) / 1.055, 2.4);

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
            return x >= edge1 ? 1.0 : 0.0;
        double t = Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static double Lerp(double a, double b, double t) => a + (b - a) * t;

    private static double Clamp(double value, double min, double max) =>
        value < min ? min : (value > max ? max : value);
}
