using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;

namespace IronSkies.Game.World;

/// <summary>
/// Pure C# helpers for formatting weather preset summaries, applying CLI overrides while
/// preserving regional definitions, and deduplicating external weather directories.
/// Linked into <c>IronSkies.FlightModel.Tests</c> for unit testing without Godot.
/// </summary>
public static class WeatherPresetHelper
{
    public const string EuropeTheatreId = "europe-1944";
    public const string SolomonsTheatreId = "solomons-1942";
    public const int DefaultContinentalMonth = 6; // June (1944)

    public static bool IsContinentalTheatre(string? theatreId) =>
        string.Equals(theatreId?.Trim(), EuropeTheatreId, StringComparison.OrdinalIgnoreCase)
        || string.Equals(theatreId?.Trim(), SolomonsTheatreId, StringComparison.OrdinalIgnoreCase);

    public static bool IsContinentalPreset(WeatherPreset preset)
    {
        ArgumentNullException.ThrowIfNull(preset);
        return preset.Scope == WeatherPresetScope.Continental
            || (preset.Scope == WeatherPresetScope.Any && preset.HasRegions);
    }

    public static bool IsLocalPreset(WeatherPreset preset)
    {
        ArgumentNullException.ThrowIfNull(preset);
        return preset.Scope == WeatherPresetScope.Local
            || (preset.Scope == WeatherPresetScope.Any && !preset.HasRegions);
    }

    /// <summary>
    /// Weather presets offered for a theatre and optional month (<see langword="null"/> or <c>0</c> =
    /// All Months, <c>1..12</c> = Jan..Dec). Every theatre gets the regional weather maps, ordered by
    /// month and name. Theatres smaller than <c>europe-1944</c> get the uniform presets first.
    /// </summary>
    public static WeatherPreset[] FilterForTheatre(
        IReadOnlyList<WeatherPreset> presets,
        string? theatreId,
        int? month = null)
    {
        ArgumentNullException.ThrowIfNull(presets);
        if (presets.Count == 0)
        {
            return Array.Empty<WeatherPreset>();
        }

        var offered = new List<WeatherPreset>(presets.Count);
        if (!IsContinentalTheatre(theatreId))
        {
            for (int i = 0; i < presets.Count; i++)
            {
                if (IsLocalPreset(presets[i]))
                {
                    offered.Add(presets[i]);
                }
            }
        }

        offered.AddRange(RegionalPresets(presets, month));
        if (offered.Count == 0)
        {
            offered.Add(presets[0]);
        }

        return offered.ToArray();
    }

    private static List<WeatherPreset> RegionalPresets(IReadOnlyList<WeatherPreset> presets, int? month)
    {
        int? targetMonth = month is int m && m >= 1 && m <= 12 ? m : null;
        var regional = new List<WeatherPreset>(presets.Count);
        for (int i = 0; i < presets.Count; i++)
        {
            WeatherPreset p = presets[i];
            if (IsContinentalPreset(p) && (targetMonth is null || p.Month == targetMonth))
            {
                regional.Add(p);
            }
        }

        if (regional.Count == 0 && targetMonth is not null)
        {
            return RegionalPresets(presets, month: null); // no map for this month: offer all
        }

        regional.Sort(static (a, b) =>
        {
            int cmp = (a.Month ?? 99).CompareTo(b.Month ?? 99);
            return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Name, b.Name);
        });
        return regional;
    }

    public static WeatherPreset ResolveValidForTheatre(
        IReadOnlyList<WeatherPreset> presets,
        string? theatreId,
        int? month,
        string? preferredPresetName)
    {
        WeatherPreset[] filtered = FilterForTheatre(presets, theatreId, month);
        if (!string.IsNullOrWhiteSpace(preferredPresetName))
        {
            for (int i = 0; i < filtered.Length; i++)
            {
                if (string.Equals(filtered[i].Name, preferredPresetName, StringComparison.Ordinal))
                {
                    return filtered[i];
                }
            }
        }

        if (!IsContinentalTheatre(theatreId))
        {
            for (int i = 0; i < filtered.Length; i++)
            {
                if (string.Equals(filtered[i].Name, "calm", StringComparison.Ordinal))
                {
                    return filtered[i];
                }
            }
        }

        return filtered[0];
    }

    public static int ClampMonthSetting(int month) =>
        month >= 0 && month <= 12 ? month : DefaultContinentalMonth;

    public static string MonthEnglishName(int month) => month switch
    {
        0 => "All Months",
        1 => "January",
        2 => "February",
        3 => "March",
        4 => "April",
        5 => "May",
        6 => "June",
        7 => "July",
        8 => "August",
        9 => "September",
        10 => "October",
        11 => "November",
        12 => "December",
        _ => "All Months",
    };

    public static string FormatSummary(WeatherPreset preset)
    {
        ArgumentNullException.ThrowIfNull(preset);

        var parts = new List<string>(5);

        double minWindKmh = preset.SurfaceWindSpeedMs * 3.6;
        double maxWindKmh = minWindKmh;
        double? minVisKm = preset.VisibilityKm;
        double? maxVisKm = preset.VisibilityKm;
        bool hasRain = preset.PrecipitationKind == PrecipitationKind.Rain && preset.PrecipitationIntensity > 0.0;
        bool hasSnow = preset.PrecipitationKind == PrecipitationKind.Snow && preset.PrecipitationIntensity > 0.0;
        bool hasStorm = preset.ThunderstormActivity > 0.0;

        for (int i = 0; i < preset.Regions.Count; i++)
        {
            WeatherRegion r = preset.Regions[i];
            double wKmh = r.SurfaceWindSpeedMs * 3.6;
            if (wKmh < minWindKmh) minWindKmh = wKmh;
            if (wKmh > maxWindKmh) maxWindKmh = wKmh;

            if (r.VisibilityKm is double rv)
            {
                minVisKm = minVisKm is double curMin ? DeterministicMath.Min(curMin, rv) : rv;
                maxVisKm = maxVisKm is double curMax ? DeterministicMath.Max(curMax, rv) : rv;
            }

            if (r.PrecipitationIntensity > 0.0)
            {
                if (r.ExplicitPrecipitationKind == PrecipitationKind.Snow
                    || (r.ExplicitPrecipitationKind is null && r.EffectiveFreezingLevelMslM <= 0.0))
                {
                    hasSnow = true;
                }
                else
                {
                    hasRain = true;
                }
            }

            if (r.ThunderstormActivity > 0.0)
            {
                hasStorm = true;
            }
        }

        if (maxWindKmh <= 0.05)
        {
            parts.Add("calm");
        }
        else if (DeterministicMath.Abs(maxWindKmh - minWindKmh) < 1.0)
        {
            parts.Add(string.Format(
                CultureInfo.InvariantCulture,
                "{0:F0} km/h {1}",
                maxWindKmh,
                CompassLabel(preset.SurfaceWindDirectionDeg)));
        }
        else
        {
            parts.Add(string.Format(
                CultureInfo.InvariantCulture,
                "{0:F0}-{1:F0} km/h wind",
                minWindKmh,
                maxWindKmh));
        }

        if (minVisKm is double vMin && maxVisKm is double vMax)
        {
            if (DeterministicMath.Abs(vMax - vMin) < 0.5)
            {
                parts.Add(string.Format(CultureInfo.InvariantCulture, "vis {0:0.#} km", vMin));
            }
            else
            {
                parts.Add(string.Format(CultureInfo.InvariantCulture, "vis {0:0.#}-{1:0.#} km", vMin, vMax));
            }
        }
        else
        {
            parts.Add("vis alt");
        }

        if (hasRain && hasSnow)
        {
            parts.Add("rain/snow");
        }
        else if (hasSnow)
        {
            parts.Add("snow");
        }
        else if (hasRain)
        {
            parts.Add("rain");
        }

        if (hasStorm)
        {
            parts.Add("storms");
        }

        if (preset.Regions.Count > 0)
        {
            parts.Add(preset.Regions.Count == 1
                ? "1 region"
                : string.Format(CultureInfo.InvariantCulture, "{0} regions", preset.Regions.Count));
        }

        return string.Join(" · ", parts);
    }

    public static string FormatTooltip(WeatherPreset preset, string? sourcePath = null)
    {
        ArgumentNullException.ThrowIfNull(preset);

        var sb = new StringBuilder();
        sb.Append(preset.DisplayName);
        if (!string.Equals(preset.DisplayName, preset.Name, StringComparison.Ordinal))
        {
            sb.Append(" (").Append(preset.Name).Append(')');
        }

        if (!string.IsNullOrWhiteSpace(preset.Summary))
        {
            sb.AppendLine().Append(preset.Summary);
        }

        sb.AppendLine().Append(FormatSummary(preset));
        if (!string.IsNullOrWhiteSpace(preset.Season))
        {
            sb.Append(" · season: ").Append(preset.Season);
        }

        if (!string.IsNullOrWhiteSpace(sourcePath))
        {
            sb.AppendLine().Append("Source: ").Append(sourcePath);
        }

        return sb.ToString();
    }

    public static WeatherPreset ApplyOverrides(
        WeatherPreset preset,
        double? windSpeedMs,
        double? windDirectionDeg,
        double? turbulence,
        double? visibilityKm)
    {
        ArgumentNullException.ThrowIfNull(preset);

        if (windSpeedMs is null && windDirectionDeg is null && turbulence is null && visibilityKm is null)
        {
            return preset;
        }

        return WeatherNetProtocol.Canonical(Overridden(preset, windSpeedMs, windDirectionDeg, turbulence, visibilityKm));
    }

    private static WeatherPreset Overridden(
        WeatherPreset preset, double? windSpeedMs, double? windDirectionDeg, double? turbulence, double? visibilityKm)
    {
        double surfaceTurbulence = turbulence ?? preset.SurfaceTurbulence;
        double floor = DeterministicMath.Min(preset.TurbulenceFloor, surfaceTurbulence);

        CloudLayerSpec[]? cloudLayers = preset.CloudLayers.Count == 0
            ? null
            : CopyToArray(preset.CloudLayers);
        WeatherRegion[]? regions = preset.Regions.Count == 0
            ? null
            : CopyToArray(preset.Regions);

        // A wind given by the user holds at all heights: the profile keeps its temperature and humidity,
        // and its wind follows the usual increase with height. Regions keep their own weather.
        double windSpeed = windSpeedMs ?? preset.SurfaceWindSpeedMs;
        double windDirection = windDirectionDeg ?? preset.SurfaceWindDirectionDeg;
        WeatherProfile? profile = windSpeedMs is null && windDirectionDeg is null
            ? preset.Profile
            : preset.Profile?.WithWind(h => WeatherRegion.EvaluateWindAt(
                windSpeed, windDirection, preset.ShearExponent, preset.GradientHeightM, h));

        // A value given by the user holds during the whole flight.
        WeatherTimeline? timeline = null;
        if (preset.Timeline is { } changing)
        {
            var keys = new WeatherKey[changing.Keys.Count];
            for (int i = 0; i < keys.Length; i++)
            {
                WeatherKey key = changing.Keys[i];
                keys[i] = key with { State = Overridden(key.State, windSpeedMs, windDirectionDeg, turbulence, visibilityKm) };
            }

            timeline = new WeatherTimeline(
                keys, changing.FrontSpeedMs, changing.FrontTowardDeg, changing.RefLatDeg, changing.RefLonDeg);
        }

        return new WeatherPreset(
            preset.Name,
            windSpeed,
            windDirection,
            preset.ShearExponent,
            preset.GradientHeightM,
            surfaceTurbulence,
            preset.TurbulenceScaleHeightM,
            floor,
            visibilityKm ?? preset.VisibilityKm,
            preset.HazeTopM,
            preset.Season,
            preset.DisplayName,
            preset.Summary,
            preset.SurfaceTemperatureOffsetC,
            preset.FreezingLevelMslM,
            cloudLayers,
            preset.ExplicitPrecipitationKind,
            preset.PrecipitationIntensity,
            preset.ThunderstormActivity,
            regions,
            preset.Month,
            preset.Scope,
            profile,
            timeline,
            preset.Dynamics);
    }

    public static void AppendExternalDirectories(
        ICollection<WeatherPresetSource> sources,
        IEnumerable<string?> directories,
        ISet<string>? seenNormalizedPaths = null)
    {
        ArgumentNullException.ThrowIfNull(sources);
        ArgumentNullException.ThrowIfNull(directories);

        StringComparer pathComparer = OperatingSystem.IsWindows()
            ? StringComparer.OrdinalIgnoreCase
            : StringComparer.Ordinal;
        seenNormalizedPaths ??= new HashSet<string>(pathComparer);

        foreach (string? rawDir in directories)
        {
            if (string.IsNullOrWhiteSpace(rawDir))
            {
                continue;
            }

            string normalized;
            try
            {
                normalized = Path.GetFullPath(rawDir)
                    .TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
            }
            catch (Exception)
            {
                continue;
            }

            if (!seenNormalizedPaths.Add(normalized))
            {
                continue;
            }

            if (Directory.Exists(normalized))
            {
                sources.Add(WeatherPresetSource.FromDirectory(normalized, allowOverride: true));
            }
        }
    }

    private static T[] CopyToArray<T>(IReadOnlyList<T> list)
    {
        var copy = new T[list.Count];
        for (int i = 0; i < list.Count; i++)
        {
            copy[i] = list[i];
        }

        return copy;
    }

    private static string CompassLabel(double degrees)
    {
        double wrapped = ((degrees % 360.0) + 360.0) % 360.0;
        string[] sectors = { "N", "NE", "E", "SE", "S", "SW", "W", "NW" };
        int index = (int)DeterministicMath.Floor((wrapped + 22.5) / 45.0) & 7;
        return sectors[index];
    }
}
