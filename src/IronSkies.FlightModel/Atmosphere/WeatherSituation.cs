using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>What the times of a situation mean.</summary>
public enum WeatherClock : byte
{
    /// <summary>0 is sunrise, 1 sunset, 2 the next sunrise, −1 the sunset before.</summary>
    Day,

    /// <summary>Minutes before (negative) and after the passage of a front.</summary>
    Front,
}

public readonly record struct WeatherRange(double Min, double Max)
{
    public double Middle => 0.5 * (Min + Max);
    public double At(double share) => Min + (Max - Min) * share;
}

/// <summary>A cloud layer of one step. Heights are above the ground of the area.</summary>
public sealed record SituationLayer(
    string Id, CloudType Type, WeatherRange Cover, WeatherRange BaseM, WeatherRange DepthM, WeatherRange? Density);

/// <summary>The weather at one time of a situation, with ranges instead of values.</summary>
public sealed record SituationStep(
    double At, WeatherRange VisibilityKm, WeatherRange Rain, WeatherRange Storm, WeatherRange Turbulence,
    double WindFactor, double VeerDeg, double TemperatureC, SituationLayer[] Layers);

/// <summary>
/// A kind of weather with ranges and a course over time (spec 0085), read from
/// <c>assets/weather/situations/&lt;id&gt;.json</c>. <see cref="WeatherGenerator"/> draws a weather from it.
/// </summary>
public sealed class WeatherSituation
{
    public const int SupportedVersion = 1;
    public const int MaxSteps = 8;

    public required string Id { get; init; }
    public required string DisplayName { get; init; }
    public required string Group { get; init; }
    public required WeatherClock Clock { get; init; }

    /// <summary>How common it is from January to December; 0 means not in this month.</summary>
    public required double[] Months { get; init; }

    /// <summary>Climate zones where it occurs with a factor; empty means everywhere.</summary>
    public required IReadOnlyDictionary<string, double> Zones { get; init; }

    /// <summary>Minutes from the start of the flight until the front reaches the area.</summary>
    public required WeatherRange PassageMin { get; init; }
    public required WeatherRange FrontSpeedKmh { get; init; }

    /// <summary>Surface wind as a factor on the average of the place and month.</summary>
    public required WeatherRange WindFactor { get; init; }

    /// <summary>Direction the wind blows from; without it the usual direction of the place applies.</summary>
    public required WeatherRange? WindFromDeg { get; init; }

    /// <summary>Wind at the height of the jet stream.</summary>
    public required WeatherRange JetMs { get; init; }

    /// <summary>Warmer (+) or colder than the average of the month.</summary>
    public required WeatherRange TemperatureC { get; init; }

    /// <summary>Height and strength of a temperature inversion.</summary>
    public required WeatherRange? InversionM { get; init; }
    public required WeatherRange InversionC { get; init; }
    public required WeatherRange? HazeTopM { get; init; }

    /// <summary>Freezing levels between which the situation makes sense.</summary>
    public required WeatherRange FreezingLevelM { get; init; }
    public required SituationStep[] Steps { get; init; }

    /// <summary>Average total cloud cover, for the choice by climate.</summary>
    public double MeanCover { get; private set; }

    /// <summary>True when rain or snow falls at some time.</summary>
    public bool IsWet { get; private set; }

    /// <summary>True when thunderstorms are its main feature.</summary>
    public bool IsStormy { get; private set; }

    /// <summary>Reads one file. Throws <see cref="InvalidDataException"/> with a readable reason.</summary>
    public static WeatherSituation Parse(string json, string source)
    {
        SituationDto dto;
        try
        {
            dto = JsonSerializer.Deserialize(json, SituationJsonContext.Default.SituationDto)
                ?? throw new InvalidDataException($"{source}: the file is empty.");
        }
        catch (JsonException ex)
        {
            throw new InvalidDataException($"{source}: {ex.Message}", ex);
        }

        void Require(bool ok, string message)
        {
            if (!ok)
            {
                throw new InvalidDataException($"{source}: {message}");
            }
        }

        WeatherRange Range(double[]? v, string name, double min, double max, double[]? otherwise = null)
        {
            v ??= otherwise;
            Require(v is { Length: 2 } && v[0] >= min && v[1] >= v[0] && v[1] <= max,
                $"'{name}' needs two rising numbers in [{min}, {max}].");
            return new WeatherRange(v![0], v[1]);
        }

        Require(dto.Version == SupportedVersion, $"version must be {SupportedVersion}.");
        Require(IsId(dto.Id), "'id' may contain only small letters, digits and hyphens.");
        Require(dto.Months is { Length: 12 } && dto.Months.All(m => m is >= 0.0 and <= 10.0) && dto.Months.Any(m => m > 0.0),
            "'months' needs twelve numbers from 0 to 10, not all 0.");
        Require(dto.Steps is { Length: >= 1 and <= MaxSteps }, $"'steps' needs 1 to {MaxSteps} entries.");
        bool front = string.Equals(dto.Clock, "front", StringComparison.Ordinal);
        Require(front || string.Equals(dto.Clock, "day", StringComparison.Ordinal), "'clock' must be \"day\" or \"front\".");
        Require(dto.Zones is null || dto.Zones.Values.All(z => z is >= 0.0 and <= 10.0), "'zones' needs numbers from 0 to 10.");

        var steps = new SituationStep[dto.Steps!.Length];
        for (int i = 0; i < steps.Length; i++)
        {
            SituationStepDto s = dto.Steps[i];
            string at = $"step #{i}";
            Require(double.IsFinite(s.At) && (front ? s.At is >= -720.0 and <= 720.0 : s.At is >= -1.0 and < 2.0),
                $"{at}: 'at' is outside its limits.");
            Require(i == 0 || s.At > steps[i - 1].At, $"{at}: the times must rise.");
            Require(front || s.At < steps[0]?.At + 2.0 || i == 0, $"{at}: a day has only two units.");
            Require(s.WindFactor is null or (>= 0.0 and <= 5.0), $"{at}: 'windFactor' must be in [0, 5].");
            Require(s.VeerDeg is null or (>= -180.0 and <= 180.0), $"{at}: 'veerDeg' must be in [-180, 180].");
            Require(s.TemperatureC is null or (>= -20.0 and <= 20.0), $"{at}: 'temperatureC' must be in [-20, 20].");
            var layers = new SituationLayer[s.Layers?.Length ?? 0];
            Require(layers.Length <= WeatherPresetLoader.MaxLayersPerPlace, $"{at}: too many layers.");
            var ids = new HashSet<string>(StringComparer.Ordinal);
            for (int k = 0; k < layers.Length; k++)
            {
                SituationLayerDto l = s.Layers![k];
                Require(CloudTypes.TryParse(l.Type, out CloudType type), $"{at}: unknown cloud type '{l.Type}'.");
                string id = l.Id ?? CloudTypes.IdOf(type);
                Require(ids.Add(id), $"{at}: layer '{id}' appears twice; give one of them an 'id'.");
                layers[k] = new SituationLayer(
                    id, type, Range(l.Cover, $"{id}.cover", 0.0, 1.0), Range(l.BaseM, $"{id}.baseM", 0.0, 13_000.0),
                    Range(l.DepthM, $"{id}.depthM", 20.0, 12_000.0),
                    l.Density is null ? null : Range(l.Density, $"{id}.density", 0.05, CloudLayerDetail.MaxDensity));
            }

            steps[i] = new SituationStep(
                s.At, Range(s.VisibilityKm, "visibilityKm", 0.2, 150.0), Range(s.Rain, "rain", 0.0, 1.0, [0.0, 0.0]),
                Range(s.Storm, "storm", 0.0, 1.0, [0.0, 0.0]), Range(s.Turbulence, "turbulence", 0.0, 1.0, [0.02, 0.08]),
                s.WindFactor ?? 1.0, s.VeerDeg ?? 0.0, s.TemperatureC ?? 0.0, layers);
        }

        var result = new WeatherSituation
        {
            Id = dto.Id!,
            DisplayName = string.IsNullOrWhiteSpace(dto.DisplayName) ? dto.Id! : dto.DisplayName.Trim(),
            Group = string.IsNullOrWhiteSpace(dto.Group) ? "own" : dto.Group.Trim(),
            Clock = front ? WeatherClock.Front : WeatherClock.Day,
            Months = dto.Months!,
            Zones = dto.Zones ?? [],
            PassageMin = Range(dto.PassageMin, "passageMin", -600.0, 600.0, [20.0, 90.0]),
            FrontSpeedKmh = Range(dto.FrontSpeedKmh, "frontSpeedKmh", 0.0, 140.0, front ? [30.0, 45.0] : [0.0, 0.0]),
            WindFactor = Range(dto.WindFactor, "windFactor", 0.0, 5.0, [0.6, 1.3]),
            WindFromDeg = dto.WindFromDeg is null ? null : Range(dto.WindFromDeg, "windFromDeg", -360.0, 720.0),
            JetMs = Range(dto.JetMs, "jetMs", 0.0, 80.0, [8.0, 22.0]),
            TemperatureC = Range(dto.TemperatureC, "temperatureC", -20.0, 20.0, [-2.0, 2.0]),
            InversionM = dto.InversionM is null ? null : Range(dto.InversionM, "inversionM", 100.0, 3_000.0),
            InversionC = Range(dto.InversionC, "inversionC", 0.0, 12.0, [2.0, 5.0]),
            HazeTopM = dto.HazeTopM is null ? null : Range(dto.HazeTopM, "hazeTopM", 50.0, 6_000.0),
            FreezingLevelM = Range(dto.FreezingLevelM, "freezingLevelM", 0.0, 9_000.0, [0.0, 9_000.0]),
            Steps = steps,
        };
        foreach (SituationStep step in steps)
        {
            double clear = 1.0;
            foreach (SituationLayer layer in step.Layers)
            {
                clear *= 1.0 - layer.Cover.Middle;
            }

            result.MeanCover += (1.0 - clear) / steps.Length;
            result.IsWet |= step.Rain.Middle >= 0.05 || step.Storm.Middle >= 0.1;
            result.IsStormy |= step.Storm.Middle >= 0.3;
        }

        return result;
    }

    private static bool IsId(string? id) =>
        id is { Length: >= 2 and <= 40 } && id.All(c => c is (>= 'a' and <= 'z') or (>= '0' and <= '9') or '-');
}

internal sealed class SituationDto
{
    public int Version { get; init; }
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public string? Group { get; init; }
    public string? Clock { get; init; }
    public double[]? Months { get; init; }
    public Dictionary<string, double>? Zones { get; init; }
    public double[]? PassageMin { get; init; }
    public double[]? FrontSpeedKmh { get; init; }
    public double[]? WindFactor { get; init; }
    public double[]? WindFromDeg { get; init; }
    public double[]? JetMs { get; init; }
    public double[]? TemperatureC { get; init; }
    public double[]? InversionM { get; init; }
    public double[]? InversionC { get; init; }
    public double[]? HazeTopM { get; init; }
    public double[]? FreezingLevelM { get; init; }
    public SituationStepDto[]? Steps { get; init; }
}

internal sealed class SituationStepDto
{
    public double At { get; init; }
    public double[]? VisibilityKm { get; init; }
    public double[]? Rain { get; init; }
    public double[]? Storm { get; init; }
    public double[]? Turbulence { get; init; }
    public double? WindFactor { get; init; }
    public double? VeerDeg { get; init; }
    public double? TemperatureC { get; init; }
    public SituationLayerDto[]? Layers { get; init; }
}

internal sealed class SituationLayerDto
{
    public string? Id { get; init; }
    public string? Type { get; init; }
    public double[]? Cover { get; init; }
    public double[]? BaseM { get; init; }
    public double[]? DepthM { get; init; }
    public double[]? Density { get; init; }
}

[JsonSerializable(typeof(SituationDto))]
[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase,
    UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow)] // a misspelt name must not pass silently
internal partial class SituationJsonContext : JsonSerializerContext;
