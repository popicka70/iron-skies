using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>One height of a <see cref="WeatherProfile"/>. The wind direction is where it blows from.</summary>
public readonly record struct WeatherProfileLevel(
    double HeightMslM,
    double TemperatureC,
    double HumidityPercent,
    double WindSpeedMs,
    double WindDirectionDeg);

/// <summary>Values of a <see cref="WeatherProfile"/> at one height; the wind is an ENU velocity.</summary>
public readonly record struct WeatherProfileSample(
    double TemperatureC,
    double HumidityPercent,
    Vec3 WindVelocityEnu);

/// <summary>
/// Temperature, humidity and wind over height, as measured by a balloon (spec 0082, schema
/// version 3). Values between two levels are linear; the wind is interpolated as a vector, so a
/// turn from 350° to 10° goes through north. Below the first and above the last level the
/// nearest level applies. Deterministic and free of allocation after construction.
/// </summary>
public sealed class WeatherProfile
{
    public const int MinLevels = 2;

    /// <summary>The message size limit of spec 0082 was measured with eight levels.</summary>
    public const int MaxLevels = 8;

    public const double MaxHeightM = 20_000.0;
    public const double MinTemperatureC = -100.0;
    public const double MaxTemperatureC = 60.0;
    public const double MaxWindSpeedMs = 150.0;

    private readonly WeatherProfileLevel[] _levels;
    private readonly Vec3[] _wind;

    public WeatherProfile(ReadOnlySpan<WeatherProfileLevel> levels)
    {
        if (levels.Length is < MinLevels or > MaxLevels)
        {
            throw new ArgumentException(
                $"A profile needs {MinLevels} to {MaxLevels} levels (got {levels.Length}).", nameof(levels));
        }

        _levels = levels.ToArray();
        _wind = new Vec3[levels.Length];
        for (int i = 0; i < _levels.Length; i++)
        {
            WeatherProfileLevel level = _levels[i];
            Check(level.HeightMslM, 0.0, MaxHeightM, i, "heightMslM");
            Check(level.TemperatureC, MinTemperatureC, MaxTemperatureC, i, "temperatureC");
            Check(level.HumidityPercent, 0.0, 100.0, i, "humidityPercent");
            Check(level.WindSpeedMs, 0.0, MaxWindSpeedMs, i, "windSpeedMs");
            Check(level.WindDirectionDeg, 0.0, 360.0, i, "windDirectionDeg");
            if (i > 0 && level.HeightMslM <= _levels[i - 1].HeightMslM)
            {
                throw new ArgumentException(
                    $"Profile level #{i}: heightMslM must be above the level before it.", nameof(levels));
            }

            double direction = level.WindDirectionDeg * DeterministicMath.DegToRad;
            _wind[i] = new Vec3(
                -level.WindSpeedMs * DeterministicMath.Sin(direction),
                -level.WindSpeedMs * DeterministicMath.Cos(direction),
                0.0);
        }
    }

    public IReadOnlyList<WeatherProfileLevel> Levels => _levels;

    public WeatherProfileSample SampleAt(double heightMslM)
    {
        int last = _levels.Length - 1;
        if (!(heightMslM > _levels[0].HeightMslM))
        {
            return At(0);
        }

        if (heightMslM >= _levels[last].HeightMslM)
        {
            return At(last);
        }

        int upper = 1;
        while (_levels[upper].HeightMslM < heightMslM)
        {
            upper++;
        }

        WeatherProfileLevel a = _levels[upper - 1];
        WeatherProfileLevel b = _levels[upper];
        double t = (heightMslM - a.HeightMslM) / (b.HeightMslM - a.HeightMslM);
        return new WeatherProfileSample(
            a.TemperatureC + (b.TemperatureC - a.TemperatureC) * t,
            a.HumidityPercent + (b.HumidityPercent - a.HumidityPercent) * t,
            _wind[upper - 1] + (_wind[upper] - _wind[upper - 1]) * t);
    }

    private WeatherProfileSample At(int index) =>
        new(_levels[index].TemperatureC, _levels[index].HumidityPercent, _wind[index]);

    private static void Check(double value, double min, double max, int index, string field)
    {
        if (!(value >= min && value <= max))
        {
            throw new ArgumentException($"Profile level #{index}: {field} must be in [{min}, {max}].");
        }
    }
}
