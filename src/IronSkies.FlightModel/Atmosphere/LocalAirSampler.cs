using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Air of the clouds for every aircraft of one process (spec 0087). It asks the same
/// <see cref="CloudFieldModel"/> as the picture and the AI. Positions are theatre-local grid metres.
/// No allocation after a weather change. Not thread-safe.
/// </summary>
/// <param name="createField">Creates the cloud model of a preset with the seed of the session.</param>
/// <param name="originEastM">Grid easting of the theatre origin.</param>
/// <param name="originNorthM">Grid northing of the theatre origin.</param>
public sealed class LocalAirSampler(
    Func<WeatherPreset, CloudFieldModel> createField, double originEastM, double originNorthM)
{
    private WeatherPreset? _preset;
    private CloudFieldModel? _field;

    // The ground changes slowly. The steps are fixed in space and time, so that all computers agree.
    private const double GroundStepSec = 10.0, GroundCellM = 250.0;
    private (double East, double North, double Slot) _groundKey = (double.NaN, 0.0, 0.0);
    private GroundWater _groundWater;

    /// <summary>The air at a point, nothing in a sky without clouds.</summary>
    public LocalAir At(WeatherPreset preset, Vec3 localPoint, double groundM, double temperatureK, double timeSec)
    {
        return FieldOf(preset) is { HasClouds: true } field
            ? field.LocalAirAt(localPoint + new Vec3(originEastM, originNorthM, 0.0), groundM, temperatureK, timeSec)
            : default;
    }

    /// <summary>Grip of the ground below a point, wet or white also after the rain has passed (spec 0086).</summary>
    public RunwayCondition RunwayAt(
        WeatherPreset preset, Vec3 localPoint, double groundM, in WeatherSample sample, double timeSec)
    {
        double temperatureC = sample.TemperatureK - 273.15;
        if (FieldOf(preset) is not { HasClouds: true } field)
        {
            return RunwayCondition.From(sample.RainIntensity, sample.SnowIntensity, temperatureC);
        }

        (double East, double North, double Slot) key = (
            DeterministicMath.Floor((localPoint.X + originEastM) / GroundCellM),
            DeterministicMath.Floor((localPoint.Y + originNorthM) / GroundCellM),
            DeterministicMath.Floor(timeSec / GroundStepSec));
        if (key != _groundKey)
        {
            _groundKey = key;
            _groundWater = field.GroundAt(
                (key.East + 0.5) * GroundCellM, (key.North + 0.5) * GroundCellM, groundM, key.Slot * GroundStepSec);
        }

        double cold = GroundWater.ColdShare(groundM, sample.FreezingLevelMslM);
        return RunwayCondition.OnGround(
            _groundWater.Wetness * (1.0 - cold), _groundWater.SnowCover * cold, temperatureC);
    }

    private CloudFieldModel FieldOf(WeatherPreset preset)
    {
        if (!ReferenceEquals(preset, _preset))
        {
            (_preset, _field) = (preset, createField(preset));
            _groundKey = (double.NaN, 0.0, 0.0);
        }

        return _field!;
    }
}
