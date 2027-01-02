using System.Globalization;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>Display and input reference clock for mission time selection.</summary>
public enum TimeReferenceMode
{
    Local = 0,
    Utc = 1,
}

/// <summary>One selectable Time-of-Day preset in the Single Mission launcher.</summary>
public readonly record struct TimeOfDayPreset(string Id, string DisplayName, double UtcHours);

/// <summary>Computed local/UTC solar schedule for one geographic location and day of year.</summary>
public readonly record struct SolarDaySchedule(
    double OffsetHours,
    double DawnLocalHours,
    double MorningLocalHours,
    double MiddayLocalHours,
    double DuskLocalHours,
    double NightLocalHours,
    bool HasSunriseSunset);

/// <summary>
/// Engine-free Time-of-Day preset catalog, local/UTC timezone conversion, solar-ephemeris
/// preset resolution, and <c>--time-of-day</c> CLI roundtrip helpers using pure
/// <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public static class TimeOfDayModel
{
    public const double DefaultUtcHours = 12.0;
    public const double MinUtcHours = 0.0;
    public const double MaxUtcHours = 24.0;
    public const double PresetMatchToleranceHours = 0.26;
    public const TimeReferenceMode DefaultReferenceMode = TimeReferenceMode.Local;
    private const double HorizonThresholdDeg = -0.5;

    public static readonly TimeOfDayPreset[] Presets =
    {
        new("midday", "Midday (12:00)", 12.0),
        new("dawn", "Dawn (05:30)", 5.5),
        new("morning", "Morning (09:00)", 9.0),
        new("dusk", "Dusk (19:30)", 19.5),
        new("night", "Night (23:30)", 23.5),
    };

    public static bool TryParseReferenceMode(string? text, out TimeReferenceMode mode)
    {
        if (string.Equals(text?.Trim(), "utc", StringComparison.OrdinalIgnoreCase))
        {
            mode = TimeReferenceMode.Utc;
            return true;
        }

        if (string.Equals(text?.Trim(), "local", StringComparison.OrdinalIgnoreCase))
        {
            mode = TimeReferenceMode.Local;
            return true;
        }

        mode = DefaultReferenceMode;
        return false;
    }

    public static string FormatReferenceMode(TimeReferenceMode mode) =>
        mode == TimeReferenceMode.Utc ? "utc" : "local";

    public static double ClampUtcHours(double utcHours) =>
        double.IsFinite(utcHours)
            ? DeterministicMath.Clamp(utcHours, MinUtcHours, MaxUtcHours)
            : DefaultUtcHours;

    public static double WrapHours24(double hours)
    {
        if (!double.IsFinite(hours))
        {
            return DefaultUtcHours;
        }

        double wrapped = hours - 24.0 * DeterministicMath.Floor(hours / 24.0);
        return wrapped >= 24.0 ? 0.0 : wrapped;
    }

    public static double RoundHalfHour(double hours) =>
        WrapHours24(DeterministicMath.Floor(WrapHours24(hours) * 2.0 + 0.5) * 0.5);

    /// <summary>
    /// Whole-hour solar timezone offset derived from longitude (<c>round(lon / 15°)</c>,
    /// clamped to <c>[-12, +12]</c>), e.g. London 0, Berlin +1, Singapore +7, Manila +8,
    /// Guadalcanal +11, Midway -12.
    /// </summary>
    public static double LocalTimeOffsetHours(double longitudeDeg)
    {
        if (!double.IsFinite(longitudeDeg))
        {
            return 0.0;
        }

        double wrapped = longitudeDeg - 360.0 * DeterministicMath.Floor((longitudeDeg + 180.0) / 360.0);
        if (wrapped >= 180.0)
        {
            wrapped -= 360.0;
        }

        return DeterministicMath.Clamp(DeterministicMath.Floor(wrapped / 15.0 + 0.5), -12.0, 12.0);
    }

    public static double LocalToUtcHours(double localHours, double offsetHours) =>
        WrapHours24(localHours - (double.IsFinite(offsetHours) ? offsetHours : 0.0));

    public static double UtcToLocalHours(double utcHours, double offsetHours) =>
        WrapHours24(utcHours + (double.IsFinite(offsetHours) ? offsetHours : 0.0));

    public static string FormatUtcOffset(double offsetHours)
    {
        int whole = (int)DeterministicMath.Floor(
            (double.IsFinite(offsetHours) ? offsetHours : 0.0) + 0.5);
        if (whole == 0)
        {
            return "UTC";
        }

        return whole > 0
            ? FormattableString.Invariant($"UTC+{whole}")
            : FormattableString.Invariant($"UTC{whole}");
    }

    public static string FormatDualTime(
        double utcHours,
        double longitudeDeg,
        TimeReferenceMode primaryMode)
    {
        double cleanUtc = WrapHours24(utcHours);
        double offset = LocalTimeOffsetHours(longitudeDeg);
        double localHours = UtcToLocalHours(cleanUtc, offset);
        string localPart = FormattableString.Invariant(
            $"{FormatHourMinute(localHours)} Local ({FormatUtcOffset(offset)})");
        string utcPart = FormattableString.Invariant($"{FormatHourMinute(cleanUtc)} UTC");
        return primaryMode == TimeReferenceMode.Utc
            ? $"{utcPart} · {localPart}"
            : $"{localPart} · {utcPart}";
    }

    /// <summary>
    /// Computes astronomical local-clock solar presets for a WGS84 location and day of year
    /// using <see cref="CelestialEphemeris"/>. Falls back to standard local solar hours during
    /// polar day or polar night when the sun never crosses the horizon.
    /// </summary>
    public static SolarDaySchedule ComputeSolarSchedule(
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear)
    {
        double offset = LocalTimeOffsetHours(longitudeDeg);
        double bestUtc = WrapHours24(12.0 - longitudeDeg / 15.0);
        double bestEl = -999.0;
        for (int i = 0; i < 96; i++)
        {
            double candidate = i * 0.25;
            double el = CelestialEphemeris.Evaluate(candidate, latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
            if (el > bestEl)
            {
                bestEl = el;
                bestUtc = candidate;
            }
        }

        double lo = bestUtc - 0.5;
        double hi = bestUtc + 0.5;
        for (int iter = 0; iter < 10; iter++)
        {
            double m1 = lo + (hi - lo) / 3.0;
            double m2 = hi - (hi - lo) / 3.0;
            double e1 = CelestialEphemeris.Evaluate(WrapHours24(m1), latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
            double e2 = CelestialEphemeris.Evaluate(WrapHours24(m2), latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
            if (e1 < e2)
            {
                lo = m1;
            }
            else
            {
                hi = m2;
            }
        }

        double noonUtc = WrapHours24(0.5 * (lo + hi));
        double noonLocal = UtcToLocalHours(noonUtc, offset);

        bool hasRise = TryFindHorizonCrossing(
            noonUtc, directionSign: -1.0, latitudeDeg, longitudeDeg, dayOfYear, out double riseUtc);
        bool hasSet = TryFindHorizonCrossing(
            noonUtc, directionSign: 1.0, latitudeDeg, longitudeDeg, dayOfYear, out double setUtc);

        if (!hasRise || !hasSet)
        {
            return new SolarDaySchedule(
                OffsetHours: offset,
                DawnLocalHours: 5.5,
                MorningLocalHours: 9.0,
                MiddayLocalHours: RoundHalfHour(noonLocal),
                DuskLocalHours: 19.5,
                NightLocalHours: RoundHalfHour(WrapHours24(noonLocal + 11.5)),
                HasSunriseSunset: false);
        }

        double riseOffset = WrapHours24(noonUtc - riseUtc);
        double riseLocal = UtcToLocalHours(riseUtc, offset);
        double setLocal = UtcToLocalHours(setUtc, offset);
        double dawnLocal = RoundHalfHour(riseLocal);
        double morningLocal = RoundHalfHour(WrapHours24(riseLocal + 0.5 * riseOffset));
        double middayLocal = RoundHalfHour(noonLocal);
        double duskLocal = RoundHalfHour(setLocal);
        double nightLocal = RoundHalfHour(WrapHours24(noonLocal + 11.5));
        return new SolarDaySchedule(offset, dawnLocal, morningLocal, middayLocal, duskLocal, nightLocal, true);
    }

    public static double ResolvePresetLocalHours(
        string? presetId,
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear)
    {
        SolarDaySchedule s = ComputeSolarSchedule(latitudeDeg, longitudeDeg, dayOfYear);
        return presetId?.Trim().ToLowerInvariant() switch
        {
            "dawn" => s.DawnLocalHours,
            "morning" => s.MorningLocalHours,
            "midday" => s.MiddayLocalHours,
            "dusk" => s.DuskLocalHours,
            "night" => s.NightLocalHours,
            _ => s.MiddayLocalHours,
        };
    }

    public static double ResolvePresetUtcHours(
        string? presetId,
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear)
    {
        SolarDaySchedule s = ComputeSolarSchedule(latitudeDeg, longitudeDeg, dayOfYear);
        double local = presetId?.Trim().ToLowerInvariant() switch
        {
            "dawn" => s.DawnLocalHours,
            "morning" => s.MorningLocalHours,
            "midday" => s.MiddayLocalHours,
            "dusk" => s.DuskLocalHours,
            "night" => s.NightLocalHours,
            _ => s.MiddayLocalHours,
        };
        return LocalToUtcHours(local, s.OffsetHours);
    }

    public static int FindLocalPresetIndex(
        double localHours,
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear = CelestialEphemeris.DefaultSolsticeDayOfYear,
        double toleranceHours = PresetMatchToleranceHours)
    {
        if (!double.IsFinite(localHours))
        {
            return -1;
        }

        double wrapped = WrapHours24(localHours);
        SolarDaySchedule s = ComputeSolarSchedule(latitudeDeg, longitudeDeg, dayOfYear);
        for (int i = 0; i < Presets.Length; i++)
        {
            double target = Presets[i].Id switch
            {
                "dawn" => s.DawnLocalHours,
                "morning" => s.MorningLocalHours,
                "midday" => s.MiddayLocalHours,
                "dusk" => s.DuskLocalHours,
                "night" => s.NightLocalHours,
                _ => s.MiddayLocalHours,
            };
            double diff = DeterministicMath.Abs(wrapped - target);
            if (diff > 12.0)
            {
                diff = 24.0 - diff;
            }

            if (diff <= toleranceHours)
            {
                return i;
            }
        }

        return -1;
    }

    private static bool TryFindHorizonCrossing(
        double noonUtc,
        double directionSign,
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear,
        out double crossingUtc)
    {
        double prevDt = 0.0;
        double prevEl = CelestialEphemeris.Evaluate(noonUtc, latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
        if (prevEl < HorizonThresholdDeg)
        {
            crossingUtc = noonUtc;
            return false;
        }

        for (int step = 1; step <= 48; step++)
        {
            double dt = step * 0.25;
            double utc = WrapHours24(noonUtc + directionSign * dt);
            double el = CelestialEphemeris.Evaluate(utc, latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
            if (el < HorizonThresholdDeg)
            {
                double aboveDt = prevDt;
                double belowDt = dt;
                for (int iter = 0; iter < 10; iter++)
                {
                    double midDt = 0.5 * (aboveDt + belowDt);
                    double midEl = CelestialEphemeris.Evaluate(
                        WrapHours24(noonUtc + directionSign * midDt), latitudeDeg, longitudeDeg, dayOfYear).SolarElevationDeg;
                    if (midEl >= HorizonThresholdDeg)
                    {
                        aboveDt = midDt;
                    }
                    else
                    {
                        belowDt = midDt;
                    }
                }

                crossingUtc = WrapHours24(noonUtc + directionSign * 0.5 * (aboveDt + belowDt));
                return true;
            }

            prevDt = dt;
            prevEl = el;
        }

        crossingUtc = noonUtc;
        return false;
    }

    public static bool TryParseUtcHours(string? text, out double utcHours)
    {
        utcHours = DefaultUtcHours;
        if (string.IsNullOrWhiteSpace(text))
        {
            return false;
        }

        if (double.TryParse(text.Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out double parsed)
            && double.IsFinite(parsed)
            && parsed >= MinUtcHours
            && parsed <= MaxUtcHours)
        {
            utcHours = parsed;
            return true;
        }

        return false;
    }

    public static string FormatCliValue(double utcHours) =>
        ClampUtcHours(utcHours).ToString("0.##", CultureInfo.InvariantCulture);

    public static string FormatHourMinute(double utcHours)
    {
        double clamped = ClampUtcHours(utcHours);
        if (clamped >= 24.0)
        {
            return "24:00";
        }

        int totalMinutes = (int)DeterministicMath.Floor(clamped * 60.0 + 0.5);
        int hours = (totalMinutes / 60) % 24;
        int minutes = totalMinutes % 60;
        return string.Create(5, (hours, minutes), static (span, hm) =>
        {
            span[0] = (char)('0' + hm.hours / 10);
            span[1] = (char)('0' + hm.hours % 10);
            span[2] = ':';
            span[3] = (char)('0' + hm.minutes / 10);
            span[4] = (char)('0' + hm.minutes % 10);
        });
    }

    public static int FindPresetIndexForHours(double utcHours, double toleranceHours = 0.05)
    {
        if (!double.IsFinite(utcHours))
        {
            return -1;
        }

        for (int i = 0; i < Presets.Length; i++)
        {
            if (DeterministicMath.Abs(Presets[i].UtcHours - utcHours) <= toleranceHours)
            {
                return i;
            }
        }

        return -1;
    }

    public static bool TryFindPresetById(string? id, out TimeOfDayPreset preset)
    {
        if (!string.IsNullOrWhiteSpace(id))
        {
            for (int i = 0; i < Presets.Length; i++)
            {
                if (string.Equals(Presets[i].Id, id.Trim(), StringComparison.OrdinalIgnoreCase))
                {
                    preset = Presets[i];
                    return true;
                }
            }
        }

        preset = Presets[0];
        return false;
    }
}
