using System.Globalization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Control;

/// <summary>One selectable Time-of-Day preset in the Single Mission launcher.</summary>
public readonly record struct TimeOfDayPreset(string Id, string DisplayName, double UtcHours);

/// <summary>
/// Engine-free Time-of-Day preset catalog and <c>--time-of-day</c> CLI roundtrip helpers
/// using pure <c>double</c> and <see cref="DeterministicMath"/> only.
/// </summary>
public static class TimeOfDayModel
{
    public const double DefaultUtcHours = 12.0;
    public const double MinUtcHours = 0.0;
    public const double MaxUtcHours = 24.0;

    public static readonly TimeOfDayPreset[] Presets =
    {
        new("midday", "Midday (12:00)", 12.0),
        new("dawn", "Dawn (05:30)", 5.5),
        new("morning", "Morning (09:00)", 9.0),
        new("dusk", "Dusk (19:30)", 19.5),
        new("night", "Night (23:30)", 23.5),
    };

    public static double ClampUtcHours(double utcHours) =>
        double.IsFinite(utcHours)
            ? DeterministicMath.Clamp(utcHours, MinUtcHours, MaxUtcHours)
            : DefaultUtcHours;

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
