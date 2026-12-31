using System;
using System.Globalization;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Relative altitude relationship between reported enemy raid and pilot aircraft.</summary>
public enum RadioAltitudeRelation : byte
{
    Unknown = 0,
    Level = 1,
    Higher = 2,
    Lower = 3,
}

/// <summary>Structured entry recorded for the Large Map's <c>Radio &amp; Ops</c> history drawer.</summary>
public readonly record struct NavRadioLogEntry(
    double SimTimeSeconds,
    string Tag,
    string Text,
    OnlineGciCalloutKind CalloutKind,
    string SectorId,
    string SectorName,
    double FocusLatDeg,
    double FocusLonDeg,
    bool HasFocusGeo,
    ushort BearingDeg,
    ushort RangeKm);

/// <summary>
/// Pure, engine-free, deterministic helpers for unambiguous player-relative WW2 tactical
/// radio callouts (Spec 0172 / ADR-0071): computes pilot-relative clock position (1..12),
/// metric altitude with relative high/co-alt/low relation, and static reported-zone
/// coordinates derived strictly from quantized radio packets (zero enemy GPS tracking).
/// </summary>
public static class OnlineRadioGuidanceFormatter
{
    public const double RelativeAltitudeDeadbandMeters = 400.0;
    private const double MetersPerDegLat = 111_132.92;
    private const double MetersPerAngel = 304.8;

    /// <summary>Computes clock position (1..12, where 12 = dead ahead) relative to pilot heading.</summary>
    public static int ComputeRelativeClock(double pilotHeadingDeg, double targetBearingDeg) =>
        NavigationChartViewportModel.ComputeRelativeClock(pilotHeadingDeg, targetBearingDeg);

    /// <summary>
    /// Converts quantized GCI angels (thousands of feet) to rounded metric altitude (nearest 100 m)
    /// and classifies whether the raid is higher, co-altitude, or lower than the pilot.
    /// </summary>
    public static int AngelsToRoundedMeters(byte angels)
    {
        if (angels == 0) return 0;
        double meters = angels * MetersPerAngel;
        return (int)(DeterministicMath.Floor(meters / 100.0 + 0.5) * 100.0);
    }

    public static RadioAltitudeRelation ClassifyAltitudeRelation(
        byte targetAngels,
        double pilotAltitudeMslM,
        bool hasLivePilot)
    {
        if (!hasLivePilot || targetAngels == 0 || !double.IsFinite(pilotAltitudeMslM))
            return RadioAltitudeRelation.Unknown;

        double targetM = AngelsToRoundedMeters(targetAngels);
        double delta = targetM - pilotAltitudeMslM;
        if (delta >= RelativeAltitudeDeadbandMeters) return RadioAltitudeRelation.Higher;
        if (delta <= -RelativeAltitudeDeadbandMeters) return RadioAltitudeRelation.Lower;
        return RadioAltitudeRelation.Level;
    }

    /// <summary>
    /// Formats the pilot steer vector token inserted into localized radio templates, e.g.
    /// <c>175° (2 o'clock)</c> when airborne or <c>175°</c> in Ready Room.
    /// </summary>
    public static string FormatSteerToken(
        ushort bearingDeg,
        double pilotHeadingDeg,
        bool hasLivePilot,
        Func<string, object?[], string> tr)
    {
        ArgumentNullException.ThrowIfNull(tr);
        string brgStr = string.Create(CultureInfo.InvariantCulture, $"{bearingDeg % 360:000}");
        if (!hasLivePilot)
            return string.Create(CultureInfo.InvariantCulture, $"{brgStr}°");

        int clock = ComputeRelativeClock(pilotHeadingDeg, bearingDeg);
        return tr("online.gci.steer_clock", [brgStr, clock]);
    }

    /// <summary>
    /// Formats raid altitude clearly in metres with optional high/co-alt/low relation,
    /// e.g. <c>3,000 m (higher)</c> so pilots flying both metric and imperial aircraft read it instantly.
    /// </summary>
    public static string FormatAltitudeToken(
        byte targetAngels,
        double pilotAltitudeMslM,
        bool hasLivePilot,
        Func<string, object?[], string> tr)
    {
        ArgumentNullException.ThrowIfNull(tr);
        int meters = AngelsToRoundedMeters(targetAngels);
        string mStr = meters.ToString("N0", CultureInfo.InvariantCulture);
        RadioAltitudeRelation rel = ClassifyAltitudeRelation(targetAngels, pilotAltitudeMslM, hasLivePilot);
        return rel switch
        {
            RadioAltitudeRelation.Higher => tr("online.gci.alt_higher", [mStr]),
            RadioAltitudeRelation.Lower => tr("online.gci.alt_lower", [mStr]),
            RadioAltitudeRelation.Level => tr("online.gci.alt_level", [mStr]),
            _ => tr("online.gci.alt_plain", [mStr]),
        };
    }

    /// <summary>
    /// Computes a static client-side coarse reported zone centre from the pilot's coordinates
    /// at reception time plus the already-quantized radio packet bearing and range
    /// (WW2 grease-pencil map plot; zero live enemy tracking or extra server data).
    /// </summary>
    public static bool TryProjectReportedPoint(
        double pilotLatDeg,
        double pilotLonDeg,
        ushort bearingDeg,
        ushort rangeKm,
        out double reportedLatDeg,
        out double reportedLonDeg)
    {
        reportedLatDeg = pilotLatDeg;
        reportedLonDeg = pilotLonDeg;
        if (!double.IsFinite(pilotLatDeg) || !double.IsFinite(pilotLonDeg) || rangeKm == 0 || rangeKm > 600)
            return false;

        double rad = (bearingDeg % 360) * DeterministicMath.DegToRad;
        double distM = rangeKm * 1000.0;
        double dNorth = distM * DeterministicMath.Cos(rad);
        double dEast = distM * DeterministicMath.Sin(rad);
        double cosLat = DeterministicMath.Max(0.10, DeterministicMath.Cos(pilotLatDeg * DeterministicMath.DegToRad));

        reportedLatDeg = DeterministicMath.Clamp(pilotLatDeg + dNorth / MetersPerDegLat, -89.0, 89.0);
        reportedLonDeg = NavigationChartViewportModel.WrapLon(pilotLonDeg + dEast / (MetersPerDegLat * cosLat));
        return true;
    }
}
