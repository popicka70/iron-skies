using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using Godot;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Runtime weather preset discovery (spec 0024 Phase 2). Scans built-in manifests and
/// loose preset files alongside external creator directories (<c>&lt;exe_dir&gt;/weather/</c>
/// and <c>user://weather/</c>) without requiring any rebuild or repack.
/// </summary>
public static class WeatherPresetDiscovery
{
    public const string BuiltInManifestResPath = "res://assets/weather/presets.json";
    public const string BuiltInRootResDir = "res://assets/weather";
    public const string BuiltInPresetsResDir = "res://assets/weather/presets";
    public const string BuiltInMonthlyPresetsResDir = "res://assets/weather/presets/monthly";
    public const string UserWeatherResDir = "user://weather";

    public static WeatherLoadResult Load(
        string? executableDirOverride = null,
        string? userWeatherDirOverride = null,
        bool logDiagnostics = true)
    {
        var sources = new List<WeatherPresetSource>();

        if (Godot.FileAccess.FileExists(BuiltInManifestResPath))
        {
            string json = Godot.FileAccess.GetFileAsString(BuiltInManifestResPath);
            sources.Add(WeatherPresetSource.FromJson(json, BuiltInManifestResPath, allowOverride: true));
        }

        AppendResourceDirectoryJsonFiles(sources, BuiltInRootResDir, excludeFileName: "presets.json");
        AppendResourceDirectoryJsonFiles(sources, BuiltInPresetsResDir, excludeFileName: null);
        AppendResourceDirectoryJsonFiles(sources, BuiltInMonthlyPresetsResDir, excludeFileName: null);

        string? exeWeatherDir = ResolveExecutableWeatherDirectory(executableDirOverride);
        string? userWeatherDir = ResolveUserWeatherDirectory(userWeatherDirOverride);
        WeatherPresetHelper.AppendExternalDirectories(
            sources,
            new[] { exeWeatherDir, userWeatherDir });

        WeatherLoadResult result = WeatherPresetLoader.LoadFromSources(
            sources,
            WeatherPresetLoader.CreateFallbackCalmPreset());
        result = WeatherPresetLoader.EnsureFallbackPreset(
            result,
            WeatherPresetLoader.CreateFallbackCalmPreset());

        if (logDiagnostics)
        {
            for (int i = 0; i < result.Diagnostics.Count; i++)
            {
                WeatherLoadDiagnostic diag = result.Diagnostics[i];
                GD.PushWarning($"[weather] ({diag.Severity}) {diag.Source}: {diag.Message}");
            }
        }

        return result;
    }

    public static WeatherPreset ApplyCliOverrides(
        WeatherPreset preset,
        Func<string, string?> readOption)
    {
        ArgumentNullException.ThrowIfNull(preset);
        ArgumentNullException.ThrowIfNull(readOption);

        double? windSpeed = null;
        double? windDirection = null;
        double? turbulence = null;
        double? visibility = null;

        string? wind = readOption("--wind");
        if (wind is not null)
        {
            string[] parts = wind.Split('@');
            if (parts.Length == 2
                && double.TryParse(parts[0], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out double kmh)
                && double.TryParse(parts[1], NumberStyles.Float,
                    CultureInfo.InvariantCulture, out double degrees))
            {
                windSpeed = kmh / 3.6;
                windDirection = degrees;
            }
            else
            {
                GD.PushError($"Invalid --wind '{wind}' (expected <kmh>@<deg>); ignoring");
            }
        }

        if (double.TryParse(readOption("--turbulence"), NumberStyles.Float,
                CultureInfo.InvariantCulture, out double turbulenceValue))
        {
            turbulence = DeterministicMath.Clamp(turbulenceValue, 0.0, 1.0);
        }

        string? visibilityArg = readOption("--visibility");
        if (visibilityArg is not null)
        {
            if (double.TryParse(visibilityArg, NumberStyles.Float,
                    CultureInfo.InvariantCulture, out double visibilityKm)
                && visibilityKm > 0.0)
            {
                visibility = visibilityKm;
            }
            else
            {
                GD.PushError(
                    $"Invalid --visibility '{visibilityArg}' (expected a positive km); ignoring");
            }
        }

        return WeatherPresetHelper.ApplyOverrides(
            preset,
            windSpeed,
            windDirection,
            turbulence,
            visibility);
    }

    /// <summary>
    /// Sets wind, turbulence, icing and runway grip of one aircraft for its next step. Without
    /// <paramref name="effects"/> it sets only the average wind and turbulence of the weather.
    /// </summary>
    internal static void ApplyWeatherToSim(
        AircraftSimulator sim,
        WeatherPreset preset,
        IGroundSurface ground,
        TerrainOrigin origin,
        double simTimeSec,
        GlobeFlight? globe = null,
        AircraftWeather? effects = null)
    {
        sim.Icing = default;
        sim.Runway = RunwayCondition.Dry;
        sim.IcingEnabled = effects is not null && (effects.Effects & WeatherEffects.Icing) != 0;
        bool local = effects is not null && effects.Matters(preset);
        if (!preset.Varies)
        {
            ApplyUniformWind(sim, preset, ground, globe);
        }

        if (!preset.Varies && !local)
        {
            return;
        }

        (double latDeg, double lonDeg, double altMslM, double groundHeightM) =
            ResolveSampleCoords(sim, ground, origin, globe);
        WeatherSample sample = preset.SampleAt(latDeg, lonDeg, altMslM, simTimeSec, groundHeightM);
        if (preset.Varies)
        {
            sim.WindVelocityEnu = globe is not null
                ? globe.TrueEnuToLocal(sample.WindVelocityEnu)
                : sample.WindVelocityEnu;
            sim.TurbulenceIntensity = sample.TurbulenceIntensity;
        }

        if (local)
        {
            effects!.Apply(sim, preset, in sample, groundHeightM, simTimeSec, globe);
        }
    }

    private static void ApplyUniformWind(
        AircraftSimulator sim, WeatherPreset preset, IGroundSurface ground, GlobeFlight? globe)
    {
        if (preset.Profile is null
            && preset.SurfaceWindSpeedMs <= 0.0
            && preset.SurfaceTurbulence <= 0.0
            && preset.TurbulenceFloor <= 0.0)
        {
            sim.WindVelocityEnu = Vec3.Zero;
            sim.TurbulenceIntensity = 0.0;
            return;
        }

        double agl = globe is not null
            ? globe.HeightAboveGround
            : WeatherPreset.WindAltitudeAgl(
                sim.State.AltitudeMeters,
                ground.HeightAt(sim.State.Position.X, sim.State.Position.Y));
        Vec3 wind = preset.WindAt(agl, globe?.PositionMsl.Height ?? sim.State.AltitudeMeters);
        sim.WindVelocityEnu = globe is not null
            ? globe.TrueEnuToLocal(wind)
            : wind;
        sim.TurbulenceIntensity = preset.TurbulenceAt(agl);
    }

    internal static (double SpeedMs, double DirectionDeg) SampleSurfaceWind(
        WeatherPreset preset,
        AircraftSimulator? sim,
        IGroundSurface ground,
        TerrainOrigin origin,
        double simTimeSec,
        GlobeFlight? globe = null)
    {
        if (!preset.Varies || sim is null)
        {
            return (preset.SurfaceWindSpeedMs, preset.SurfaceWindDirectionDeg);
        }

        (double latDeg, double lonDeg, _, double groundHeightM) =
            ResolveSampleCoords(sim, ground, origin, globe);
        WeatherSample sample = preset.SampleAt(
            latDeg,
            lonDeg,
            groundHeightM + WeatherPreset.ReferenceHeightM,
            simTimeSec,
            groundHeightM);
        return (sample.WindSpeedMs, sample.WindDirectionDeg);
    }

    internal static WeatherSample SampleAtObserver(
        WeatherPreset preset,
        AircraftSimulator? sim,
        IGroundSurface ground,
        TerrainOrigin origin,
        double simTimeSec,
        GlobeFlight? globe = null)
    {
        if (sim is null)
        {
            GlobeGeodesy.Geodetic originGeo = GlobeGeodesy.Unproject(origin.Easting, origin.Northing);
            return preset.SampleAt(
                originGeo.Latitude / GlobeGeodesy.Degrees,
                originGeo.Longitude / GlobeGeodesy.Degrees,
                0.0,
                simTimeSec,
                0.0);
        }

        (double latDeg, double lonDeg, double altMslM, double groundHeightM) =
            ResolveSampleCoords(sim, ground, origin, globe);
        return preset.SampleAt(latDeg, lonDeg, altMslM, simTimeSec, groundHeightM);
    }

    internal static void LocalToGeodetic(
        TerrainOrigin origin, double eastM, double northM, out double latDeg, out double lonDeg)
    {
        GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(origin.Easting + eastM, origin.Northing + northM);
        latDeg = geo.Latitude / GlobeGeodesy.Degrees;
        lonDeg = geo.Longitude / GlobeGeodesy.Degrees;
    }

    private static (double LatDeg, double LonDeg, double AltMslM, double GroundHeightM) ResolveSampleCoords(
        AircraftSimulator sim,
        IGroundSurface ground,
        TerrainOrigin origin,
        GlobeFlight? globe)
    {
        if (globe is not null)
        {
            double latDeg = globe.GeodeticPosition.Latitude / GlobeGeodesy.Degrees;
            double lonDeg = globe.GeodeticPosition.Longitude / GlobeGeodesy.Degrees;
            double altMslM = globe.PositionMsl.Height;
            double groundHeightM = altMslM - globe.HeightAboveGround;
            return (latDeg, lonDeg, altMslM, groundHeightM);
        }

        LocalToGeodetic(
            origin, sim.State.Position.X, sim.State.Position.Y, out double localLatDeg, out double localLonDeg);
        return (
            localLatDeg,
            localLonDeg,
            sim.State.AltitudeMeters,
            ground.HeightAt(sim.State.Position.X, sim.State.Position.Y));
    }

    private static void AppendResourceDirectoryJsonFiles(
        List<WeatherPresetSource> sources,
        string resDir,
        string? excludeFileName)
    {
        using DirAccess? dir = DirAccess.Open(resDir);
        if (dir is null)
        {
            return;
        }

        var files = new List<string>();
        dir.ListDirBegin();
        try
        {
            while (true)
            {
                string entry = dir.GetNext();
                if (string.IsNullOrEmpty(entry))
                {
                    break;
                }

                if (dir.CurrentIsDir()
                    || entry.StartsWith(".", StringComparison.Ordinal)
                    || !entry.EndsWith(".json", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                if (excludeFileName is not null
                    && string.Equals(entry, excludeFileName, StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }

                files.Add(entry);
            }
        }
        finally
        {
            dir.ListDirEnd();
        }

        files.Sort(StringComparer.Ordinal);
        for (int i = 0; i < files.Count; i++)
        {
            string resPath = $"{resDir}/{files[i]}";
            if (!Godot.FileAccess.FileExists(resPath))
            {
                continue;
            }

            string json = Godot.FileAccess.GetFileAsString(resPath);
            sources.Add(WeatherPresetSource.FromJson(json, resPath, allowOverride: true));
        }
    }

    private static string? ResolveExecutableWeatherDirectory(string? executableDirOverride)
    {
        string? exeDir = executableDirOverride;
        if (string.IsNullOrWhiteSpace(exeDir))
        {
            string exePath = OS.GetExecutablePath();
            exeDir = string.IsNullOrWhiteSpace(exePath) ? null : Path.GetDirectoryName(exePath);
        }

        return string.IsNullOrWhiteSpace(exeDir)
            ? null
            : Path.Combine(exeDir, "weather");
    }

    private static string? ResolveUserWeatherDirectory(string? userWeatherDirOverride)
    {
        if (!string.IsNullOrWhiteSpace(userWeatherDirOverride))
        {
            return userWeatherDirOverride;
        }

        string globalized = ProjectSettings.GlobalizePath(UserWeatherResDir);
        return string.IsNullOrWhiteSpace(globalized) ? null : globalized;
    }
}
