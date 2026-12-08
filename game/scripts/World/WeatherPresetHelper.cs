using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Pure C# helpers for formatting weather preset summaries, applying CLI overrides while
/// preserving regional definitions, and deduplicating external weather directories.
/// Linked into <c>IronSkies.FlightModel.Tests</c> for unit testing without Godot.
/// </summary>
public static class WeatherPresetHelper
{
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

        double surfaceTurbulence = turbulence ?? preset.SurfaceTurbulence;
        double floor = DeterministicMath.Min(preset.TurbulenceFloor, surfaceTurbulence);

        CloudLayerSpec[]? cloudLayers = preset.CloudLayers.Count == 0
            ? null
            : CopyToArray(preset.CloudLayers);
        WeatherRegion[]? regions = preset.Regions.Count == 0
            ? null
            : CopyToArray(preset.Regions);

        return new WeatherPreset(
            preset.Name,
            windSpeedMs ?? preset.SurfaceWindSpeedMs,
            windDirectionDeg ?? preset.SurfaceWindDirectionDeg,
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
            regions);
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
