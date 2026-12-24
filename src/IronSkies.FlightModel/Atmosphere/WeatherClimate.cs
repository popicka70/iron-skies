using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>Average weather of a place in one month.</summary>
public readonly record struct ClimateNormal(
    string Zone, double ElevationM, double SeaLevelTempC, double WindSpeedMs, double WindFromDeg,
    double CloudCover, double WetDays, double StormDays, double Humidity)
{
    public double FreezingLevelMslM => WeatherRegion.DeriveFreezingLevelMslM(SeaLevelTempC - 15.0);
}

/// <summary>
/// Monthly averages at 16 stations (ERA5 through Open-Meteo, CC BY 4.0), written by
/// <c>tools/build_weather_climate.py</c> to <c>assets/weather/climate/stations.json</c>.
/// </summary>
public sealed class WeatherClimate
{
    private const int Neighbours = 3;
    private readonly ClimateStationDto[] _stations;

    private WeatherClimate(ClimateStationDto[] stations) => _stations = stations;

    public IEnumerable<(string Id, double LatDeg, double LonDeg)> Stations =>
        _stations.Select(s => (s.Id, s.LatDeg, s.LonDeg));

    public static WeatherClimate Parse(string json)
    {
        ClimateDto dto;
        try
        {
            dto = JsonSerializer.Deserialize(json, ClimateJsonContext.Default.ClimateDto)
                ?? throw new InvalidDataException("The climate file is empty.");
        }
        catch (JsonException ex)
        {
            throw new InvalidDataException($"Climate file: {ex.Message}", ex);
        }

        foreach (ClimateStationDto s in dto.Stations)
        {
            double[][] all =
                [s.SeaLevelTempC, s.WindSpeedMs, s.WindFromDeg, s.CloudCover, s.WetDays, s.StormDays, s.Humidity];
            if (all.Any(v => v.Length != 12 || !v.All(double.IsFinite)))
            {
                throw new InvalidDataException($"Climate station '{s.Id}' needs twelve values of each kind.");
            }
        }

        return dto.Stations.Length >= 1
            ? new WeatherClimate(dto.Stations)
            : throw new InvalidDataException("The climate file has no stations.");
    }

    /// <summary>The nearest stations, weighted by distance; the zone is that of the nearest one.</summary>
    public ClimateNormal At(double latDeg, double lonDeg, int month)
    {
        if (month is < 1 or > 12)
        {
            throw new ArgumentOutOfRangeException(nameof(month));
        }

        (double Km, ClimateStationDto Station)[] near =
        [
            .. _stations
                .Select(s => (Km: RegionalWeatherMap.GreatCircleDistanceKm(latDeg, lonDeg, s.LatDeg, s.LonDeg), Station: s))
                .OrderBy(s => s.Km).ThenBy(s => s.Station.Id, StringComparer.Ordinal).Take(Neighbours),
        ];
        double total = 0.0, windE = 0.0, windN = 0.0;
        double elevation = 0.0, temp = 0.0, wind = 0.0, cover = 0.0, wet = 0.0, storm = 0.0, humidity = 0.0;
        int m = month - 1;
        foreach ((double km, ClimateStationDto s) in near)
        {
            double w = 1.0 / ((km + 20.0) * (km + 20.0));
            total += w;
            elevation += w * s.ElevationM;
            temp += w * s.SeaLevelTempC[m];
            wind += w * s.WindSpeedMs[m];
            cover += w * s.CloudCover[m];
            wet += w * s.WetDays[m];
            storm += w * s.StormDays[m];
            humidity += w * s.Humidity[m];
            windE += w * DeterministicMath.Sin(s.WindFromDeg[m] * DeterministicMath.DegToRad);
            windN += w * DeterministicMath.Cos(s.WindFromDeg[m] * DeterministicMath.DegToRad);
        }

        double inv = 1.0 / total;
        return new ClimateNormal(
            near[0].Station.Zone, elevation * inv, temp * inv, wind * inv,
            WeatherRegion.NormalizeDirection(DeterministicMath.Atan2(windE, windN) / DeterministicMath.DegToRad),
            cover * inv, wet * inv, storm * inv, humidity * inv);
    }
}

internal sealed class ClimateDto
{
    public required string Source { get; init; }
    public required ClimateStationDto[] Stations { get; init; }
}

internal sealed class ClimateStationDto
{
    public required string Id { get; init; }
    public required string Zone { get; init; }
    public required double LatDeg { get; init; }
    public required double LonDeg { get; init; }
    public required double ElevationM { get; init; }
    public required double[] SeaLevelTempC { get; init; }
    public required double[] WindSpeedMs { get; init; }
    public required double[] WindFromDeg { get; init; }
    public required double[] CloudCover { get; init; }

    /// <summary>Share of days with rain or snow.</summary>
    public required double[] WetDays { get; init; }
    public required double[] StormDays { get; init; }
    public required double[] Humidity { get; init; }
}

[JsonSerializable(typeof(ClimateDto))]
[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase)]
internal partial class ClimateJsonContext : JsonSerializerContext;
