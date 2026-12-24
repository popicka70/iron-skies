using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

public enum WeatherTrend : byte { Steady, MoreCloud, LessCloud, RainComing, StormsComing, FogClearing, RainEnding }

/// <summary>
/// What a pilot needs to know before the flight (spec 0085). Heights are above sea level; a missing
/// cloud height means no layer that covers at least a tenth of the sky below 6,000 m.
/// </summary>
public readonly record struct WeatherOutlook(
    double? CloudBaseM, double? CloudTopM, double? VisibilityKm, double WindSpeedMs, double WindFromDeg,
    double FreezingLevelM, bool Rain, bool Snow, bool Storms, WeatherTrend Trend)
{
    private const double LookAheadSec = 2.0 * 3_600.0;
    private const double MinCover = 0.1;

    public static WeatherOutlook Of(WeatherPreset preset, double latDeg, double lonDeg, double timeSec = 0.0, double groundM = 0.0)
    {
        ArgumentNullException.ThrowIfNull(preset);
        WeatherSample now = At(preset, latDeg, lonDeg, timeSec, groundM);
        double? lowest = null, highest = null;
        foreach (CloudLayerSpec layer in (ReadOnlySpan<CloudLayerSpec>)[now.LowCloud, now.MidCloud])
        {
            if (layer.IsActive && layer.Coverage >= MinCover)
            {
                lowest ??= layer.BaseMslM;
                highest = layer.TopMslM;
            }
        }

        return new WeatherOutlook(
            lowest, highest, now.VisibilityKm, now.WindSpeedMs, now.WindDirectionDeg, now.FreezingLevelMslM,
            now.RainIntensity > 0.03, now.SnowIntensity > 0.03, now.ThunderstormActivity > 0.25,
            TrendOf(preset, in now, latDeg, lonDeg, timeSec, groundM));
    }

    // The most important change within the next two hours; storms and rain come before clouds.
    private static WeatherTrend TrendOf(
        WeatherPreset preset, in WeatherSample now, double latDeg, double lonDeg, double timeSec, double groundM)
    {
        double rain = 0.0, storm = 0.0;
        WeatherSample later = now;
        for (int i = 1; i <= 4; i++)
        {
            later = At(preset, latDeg, lonDeg, timeSec + LookAheadSec * i / 4.0, groundM);
            rain = DeterministicMath.Max(rain, later.PrecipitationIntensity);
            storm = DeterministicMath.Max(storm, later.ThunderstormActivity);
        }

        double cloudier = later.TotalCloudCoverage - now.TotalCloudCoverage;
        bool fog = now.LowCloud.IsActive && now.LowCloud.BaseMslM < CloudTypeClassifier.FogBaseMaxM;
        return storm > now.ThunderstormActivity + 0.2 && storm > 0.25 ? WeatherTrend.StormsComing
            : rain > now.PrecipitationIntensity + 0.1 ? WeatherTrend.RainComing
            : fog && later.LowCloud.Coverage < now.LowCloud.Coverage - 0.2 ? WeatherTrend.FogClearing
            : now.PrecipitationIntensity > later.PrecipitationIntensity + 0.1 ? WeatherTrend.RainEnding
            : cloudier > 0.2 ? WeatherTrend.MoreCloud
            : cloudier < -0.2 ? WeatherTrend.LessCloud
            : WeatherTrend.Steady;
    }

    private static WeatherSample At(WeatherPreset preset, double latDeg, double lonDeg, double timeSec, double groundM) =>
        preset.SampleAt(latDeg, lonDeg, groundM + WeatherPreset.ReferenceHeightM, timeSec, groundM);
}

/// <summary>Decides when a change of the weather is worth a radio message. Does not allocate.</summary>
public sealed class WeatherWatch
{
    /// <summary>Shortest time between two messages.</summary>
    public const double QuietSec = 600.0;

    private WeatherSample _reported;
    private double _reportedAtSec = double.NaN;

    /// <summary>
    /// True when the weather near the ground differs clearly from that of the last message; it then
    /// counts as reported. The first call only remembers the start.
    /// </summary>
    public bool Check(in WeatherSample near, double timeSec)
    {
        if (double.IsNaN(_reportedAtSec) || timeSec < _reportedAtSec)
        {
            (_reported, _reportedAtSec) = (near, timeSec);
            return false;
        }

        if (timeSec - _reportedAtSec < QuietSec || !IsClearChange(in near))
        {
            return false;
        }

        (_reported, _reportedAtSec) = (near, timeSec);
        return true;
    }

    private bool IsClearChange(in WeatherSample now)
    {
        double seen = now.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;
        double before = _reported.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;
        return (now.WindVelocityEnu - _reported.WindVelocityEnu).Length > 5.0
            || (DeterministicMath.Min(seen, before) < 12.0 && (seen > 2.0 * before || before > 2.0 * seen))
            || DeterministicMath.Abs(now.LowCloud.Coverage - _reported.LowCloud.Coverage) > 0.4
            || now.PrecipitationIntensity > 0.1 != _reported.PrecipitationIntensity > 0.1
            || now.ThunderstormActivity > 0.3 != _reported.ThunderstormActivity > 0.3;
    }
}
