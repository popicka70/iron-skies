using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.World;
using IronSkies.Game.World;

namespace IronSkies.Game.Net;

public sealed partial class NetworkServer
{
    private AircraftWeather? _aircraftWeather;

    /// <summary>What the weather does to aircraft; sent to the clients. Set before the start.</summary>
    public WeatherEffects WeatherEffects { get; init; } = WeatherEffects.All;

    /// <summary>
    /// Weather at the aircraft for its next step: average wind (specs 0012 and 0024) and the air of the
    /// clouds, icing and runway grip (spec 0087). Calm leaves everything at zero.
    /// </summary>
    private void ApplyWeather(AircraftSimulator sim, IGroundSurface ground, GlobeFlight? globe = null)
    {
        _aircraftWeather ??= new AircraftWeather(() => _weatherSeed, GlobeOrigin ?? DefaultWeatherOrigin)
        {
            Effects = WeatherEffects,
        };
        WeatherPresetDiscovery.ApplyWeatherToSim(
            sim, _weather, ground, GlobeOrigin ?? DefaultWeatherOrigin, _simStep / 240.0, globe, _aircraftWeather);
    }
}
