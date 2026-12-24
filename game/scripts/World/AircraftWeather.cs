using System;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

/// <summary>
/// Air of clouds, icing and wet ground for the aircraft of one process (spec 0087). The server, the
/// predicted aircraft of a client and the solo game each have one. Not thread-safe.
/// </summary>
internal sealed class AircraftWeather(Func<ulong> sessionSeed, TerrainOrigin origin)
{
    private const double GroundContactAglM = 30.0;

    private readonly LocalAirSampler _air = new(
        preset => CloudFields.Create(preset, sessionSeed()), origin.Easting, origin.Northing);

    /// <summary>The choice of the server or of the recording.</summary>
    public WeatherEffects Effects { get; set; } = WeatherEffects.All;

    /// <summary>Effects that the settings of this computer ask for.</summary>
    public static WeatherEffects FromSettings() =>
        GameSettings.IcingEnabled ? WeatherEffects.All : WeatherEffects.LocalAir;

    /// <summary>Message for the player, null for no news.</summary>
    public static string? Text(IceNotice notice) => notice switch
    {
        IceNotice.Forming => LocalizationService.Tr("hud.icing.forming"),
        IceNotice.Heavy => LocalizationService.Tr("hud.icing.heavy"),
        IceNotice.Gone => LocalizationService.Tr("hud.icing.gone"),
        _ => null,
    };

    /// <summary>False for weather without cloud and rain, which then costs nothing.</summary>
    public bool Matters(WeatherPreset preset) => Effects != WeatherEffects.None
        && (preset.Varies || preset.CloudLayers.Count > 0 || preset.PrecipitationIntensity > 0.0);

    /// <summary>Adds the effects to the wind and turbulence that the aircraft already has.</summary>
    public void Apply(
        AircraftSimulator sim, WeatherPreset preset, in WeatherSample sample, double groundM, double timeSec,
        GlobeFlight? globe)
    {
        LocalAir air = _air.At(preset, sim.State.Position, groundM, sample.TemperatureK, timeSec);
        if ((Effects & WeatherEffects.LocalAir) != 0)
        {
            sim.WindVelocityEnu += globe is null ? air.WindEnu : globe.TrueEnuToLocal(air.WindEnu);
            sim.TurbulenceIntensity = DeterministicMath.Max(sim.TurbulenceIntensity, air.Turbulence);
            if (sample.AltitudeMslM - groundM < GroundContactAglM)
            {
                sim.Runway = RunwayCondition.From(
                    sample.RainIntensity, sample.SnowIntensity, sample.TemperatureK - 273.15);
            }
        }

        if ((Effects & WeatherEffects.Icing) != 0)
        {
            sim.Icing = new IcingConditions(air.LiquidWaterGm3, air.DropDiameterUm, sample.TemperatureK - 273.15);
        }
    }
}
