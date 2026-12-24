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

    /// <summary>The air at a point, nothing in a sky without clouds.</summary>
    public LocalAir At(WeatherPreset preset, Vec3 localPoint, double groundM, double temperatureK, double timeSec)
    {
        if (!ReferenceEquals(preset, _preset))
        {
            _preset = preset;
            _field = createField(preset);
        }

        return _field is { HasClouds: true } field
            ? field.LocalAirAt(localPoint + new Vec3(originEastM, originNorthM, 0.0), groundM, temperatureK, timeSec)
            : default;
    }
}
