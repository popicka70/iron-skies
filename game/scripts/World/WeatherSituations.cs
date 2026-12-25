using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Godot;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Control;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

/// <summary>
/// Loads the weather situations (spec 0085) and makes the weather of a session from the launcher's
/// choice or the options <c>--weather-situation</c>, <c>--weather-seed</c> and <c>--weather-constant</c>.
/// Players can add own files in <c>user://weather/situations</c> or beside the program.
/// </summary>
internal static class WeatherSituations
{
    private const string SituationsDir = "res://assets/weather/situations";
    private const string ClimatePath = "res://assets/weather/climate/stations.json";
    private static WeatherGenerator? _generator;

    public static WeatherGenerator Generator => _generator ??= Load();

    /// <summary>A new seed for the player; short, so it can be read out and typed.</summary>
    public static ulong NewSeed() => (ulong)Random.Shared.Next(1, 100_000);

    /// <summary>The same with the start time and day from the options.</summary>
    public static bool TryMake(
        Func<string, string?> option,
        (double LatDeg, double LonDeg) place,
        out WeatherPreset preset,
        out ulong cloudSeed,
        WeatherLibrary? library = null)
    {
        double? hours = TimeOfDayModel.TryParseUtcHours(option("--time-of-day"), out double given)
            ? given
            : LaunchConfig.TimeOfDayUtcHours;
        int? day = int.TryParse(option("--month-day"), NumberStyles.Integer, CultureInfo.InvariantCulture, out int d)
            && d is >= 1 and <= 365 ? d : null;
        return TryMake(option, place.LatDeg, place.LonDeg, hours, day, out preset, out cloudSeed, library);
    }

    /// <summary>
    /// The weather that the options or the launcher ask for (generated situation or semi-dynamic
    /// predefined preset; specs 0085 &amp; 0117). False when they name a plain fixed preset.
    /// </summary>
    public static bool TryMake(
        Func<string, string?> option,
        double latDeg,
        double lonDeg,
        double? startUtcHours,
        int? dayOfYear,
        out WeatherPreset preset,
        out ulong cloudSeed,
        WeatherLibrary? library = null)
    {
        (preset, cloudSeed) = (null!, 0UL);
        double resolvedHours = startUtcHours ?? TimeOfDayModel.DefaultUtcHours;

        if (TryReadPresetChoice(option, out PresetWeatherCode presetCode))
        {
            WeatherLibrary activeLibrary = library ?? WeatherPresetDiscovery.Load().Library;
            if (!activeLibrary.TryResolve(presetCode.PresetId, out WeatherPreset basePreset))
            {
                GD.PushError($"[weather] Unknown base preset '{presetCode.PresetId}'; using {activeLibrary.Default.Name}.");
                basePreset = activeLibrary.Default;
                presetCode = presetCode with { PresetId = basePreset.Name };
            }

            preset = PresetWeatherGenerator.Generate(basePreset, presetCode, resolvedHours, latDeg, lonDeg);
            cloudSeed = PresetWeatherGenerator.CloudSeed(presetCode);
            if (Number(option("--weather-elapsed")) is { } presetElapsedSec && presetElapsedSec > 0.0)
            {
                preset = PresetWeatherGenerator.SnapshotAt(preset, presetElapsedSec, latDeg, lonDeg);
            }

            GD.Print(FormattableString.Invariant(
                $"[weather] {preset.Name} at {latDeg:F2},{lonDeg:F2} start={resolvedHours:F1}h regions={preset.Regions.Count} dyn={preset.Dynamics.IsActive} keys={preset.Timeline?.Keys.Count ?? 1}"));
            return true;
        }

        if (!TryReadChoice(option, out WeatherCode code))
        {
            return false;
        }

        var request = new WeatherRequest(
            latDeg, lonDeg, dayOfYear ?? CelestialEphemeris.DefaultSolsticeDayOfYear,
            resolvedHours);
        try
        {
            preset = Generator.Generate(code, request);
        }
        catch (ArgumentException error)
        {
            GD.PushError($"[weather] {error.Message} Using the typical weather of the month.");
            code = code with { Situation = WeatherCode.Typical };
            preset = Generator.Generate(code, request);
        }

        cloudSeed = WeatherGenerator.CloudSeed(code);
        if (preset.Timeline is { } timeline && Number(option("--weather-elapsed")) is { } elapsedSec)
        {
            // For pictures and tests: the weather as it is after so many seconds, without further change.
            preset = timeline.StateAt(timeline.LocalTimeSec(latDeg, lonDeg, elapsedSec), preset.Name, preset.DisplayName, preset.Summary);
        }

        GD.Print(FormattableString.Invariant(
            $"[weather] {preset.Name} at {latDeg:F2},{lonDeg:F2} start={request.StartUtcHours:F1}h keys={preset.Timeline?.Keys.Count ?? 1}"));
        return true;
    }

    /// <summary>Day in the middle of the month of a generated weather, so that the sun fits to it.</summary>
    public static int? DayFor(WeatherPreset preset)
    {
        if (WeatherCode.TryParse(preset.Name, out WeatherCode code) && code.Month > 0)
        {
            return WeatherRequest.MiddleOf(code.Month);
        }

        if (PresetWeatherCode.IsCode(preset.Name) && preset.Month is >= 1 and <= 12)
        {
            return WeatherRequest.MiddleOf(preset.Month.Value);
        }

        return null;
    }

    /// <summary>The name without seed and month, for lists where only an identifier fits.</summary>
    public static string ShortName(string presetName)
    {
        string shortId = WeatherCode.TryParse(presetName, out WeatherCode code)
            ? code.Situation
            : PresetWeatherCode.TryParse(presetName, out PresetWeatherCode presetCode)
                ? presetCode.PresetId
                : presetName;
        return shortId.Length <= ServerRegistryModel.MaxWeatherPresetLength
            ? shortId
            : shortId[..ServerRegistryModel.MaxWeatherPresetLength];
    }

    /// <summary>Where the flight starts, as far as the options and the launcher say it.</summary>
    public static (double LatDeg, double LonDeg) StartPlace(Func<string, string?> option)
    {
        if (Number(option("--spawn-lat")) is { } lat && Number(option("--spawn-lon")) is { } lon)
        {
            return (lat, lon);
        }

        if (Number(option("--spawn-east")) is { } east && Number(option("--spawn-north")) is { } north)
        {
            return AirfieldCatalog.LocalGridToGeodeticDegrees(east, north);
        }

        string id = option("--start-location") ?? LaunchConfig.CurrentStartLocation;
        return TheatreCatalog.FindStartLocation(id) is { } start
            ? (start.Latitude, start.Longitude)
            : (CelestialEphemeris.DefaultNormandyLatitudeDeg, CelestialEphemeris.DefaultNormandyLongitudeDeg);
    }

    private static bool TryReadPresetChoice(Func<string, string?> option, out PresetWeatherCode code)
    {
        code = default;
        if (option("--weather-situation") is not null)
        {
            return false;
        }

        string name = option("--weather") ?? LaunchConfig.Weather;
        if (PresetWeatherCode.IsCode(name))
        {
            if (!PresetWeatherCode.TryParse(name, out code))
            {
                GD.PushError($"[weather] '{name}' is not a valid preset weather code; using calm.");
                code = new PresetWeatherCode("calm", 1);
            }
        }
        else if (!WeatherCode.IsCode(name)
            && !string.IsNullOrWhiteSpace(name)
            && Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-dynamic") >= 0)
        {
            code = new PresetWeatherCode(name.Trim(), NewSeed());
        }
        else
        {
            return false;
        }

        if (option("--weather-seed") is { } text)
        {
            if (ulong.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out ulong seed))
            {
                code = code with { Seed = seed };
            }
            else
            {
                GD.PushError($"--weather-seed '{text}' is not a whole number; ignoring");
            }
        }

        if (Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-constant") >= 0)
        {
            code = code with { Constant = true };
        }

        return true;
    }

    private static bool TryReadChoice(Func<string, string?> option, out WeatherCode code)
    {
        if (option("--weather-situation") is { } situation)
        {
            // Without a seed every start of a server is different; the log shows the one that was used.
            code = new WeatherCode(situation.Trim(), NewSeed());
        }
        else
        {
            string name = option("--weather") ?? LaunchConfig.Weather;
            if (!WeatherCode.TryParse(name, out code))
            {
                if (WeatherCode.IsCode(name))
                {
                    GD.PushError($"[weather] '{name}' is not a valid weather code; using the typical weather.");
                    code = new WeatherCode(WeatherCode.Typical, 1);
                    return true;
                }

                return false;
            }
        }

        if (option("--weather-seed") is { } text)
        {
            if (ulong.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out ulong seed))
            {
                code = code with { Seed = seed };
            }
            else
            {
                GD.PushError($"--weather-seed '{text}' is not a whole number; ignoring");
            }
        }

        if (Array.IndexOf(OS.GetCmdlineUserArgs(), "--weather-constant") >= 0)
        {
            code = code with { Constant = true };
        }

        return true;
    }

    private static double? Number(string? text) =>
        double.TryParse(text, NumberStyles.Float, CultureInfo.InvariantCulture, out double value) ? value : null;

    private static WeatherGenerator Load()
    {
        var found = new Dictionary<string, WeatherSituation>(StringComparer.Ordinal);
        foreach (string file in DirAccess.GetFilesAt(SituationsDir).Where(f => f.EndsWith(".json", StringComparison.Ordinal)))
        {
            Add(found, $"{SituationsDir}/{file}", Godot.FileAccess.GetFileAsString($"{SituationsDir}/{file}"));
        }

        string? exeDir = Path.GetDirectoryName(OS.GetExecutablePath());
        foreach (string dir in new[]
                 {
                     string.IsNullOrEmpty(exeDir) ? "" : Path.Combine(exeDir, "weather", "situations"),
                     ProjectSettings.GlobalizePath("user://weather/situations"),
                 })
        {
            if (!Directory.Exists(dir))
            {
                continue;
            }

            foreach (string path in Directory.GetFiles(dir, "*.json").Order(StringComparer.Ordinal))
            {
                try
                {
                    Add(found, path, File.ReadAllText(path));
                }
                catch (Exception error) when (error is IOException or UnauthorizedAccessException)
                {
                    GD.PushWarning($"[weather] {path}: {error.Message}");
                }
            }
        }

        return new WeatherGenerator(found.Values, WeatherClimate.Parse(Godot.FileAccess.GetFileAsString(ClimatePath)));
    }

    // A file of the player with the same id replaces the one of the game.
    private static void Add(Dictionary<string, WeatherSituation> found, string source, string json)
    {
        try
        {
            WeatherSituation situation = WeatherSituation.Parse(json, source);
            if (situation.Id == WeatherCode.Typical)
            {
                GD.PushWarning($"[weather] {source}: the id '{WeatherCode.Typical}' is reserved.");
                return;
            }

            found[situation.Id] = situation;
        }
        catch (InvalidDataException error)
        {
            GD.PushWarning($"[weather] {error.Message}");
        }
    }
}
