using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// How bright the picture is for a given amount of light. The base value follows the light that falls on
/// the scene and is applied to sun, sky and haze, so that lamps, tracers and fire keep their tuned
/// strength. A small correction follows the picture itself; it comes from the calculated sky and ground
/// in the direction of view, never from the cockpit, so a dark cockpit cannot brighten the world.
/// </summary>
public static class ExposureModel
{
    /// <summary>
    /// Picture brightness follows light to this power: a tenth of the light looks 63 % as bright. It
    /// keeps evenings darker than noon and moonlight dark, but readable.
    /// </summary>
    public const double BrightnessPower = 0.20;

    /// <summary>Light below this share of midday light is not brightened further: a moonless night.</summary>
    public const double MinRelativeLight = 6.0e-9;

    public const double MaxCorrectionStops = 1.0;
    public const double AdaptationSeconds = 2.0;

    /// <summary>Share of the difference in brightness that the correction removes.</summary>
    public const double CorrectionStrength = 0.45;

    /// <summary>Factor for all natural light, given the light on the scene relative to midday.</summary>
    public static double BaseExposure(double relativeLight) => DeterministicMath.Exp(
        (BrightnessPower - 1.0)
        * DeterministicMath.Log(DeterministicMath.Clamp(relativeLight, MinRelativeLight, 4.0)));

    /// <summary>Correction in stops for a view of mean brightness, given the wanted brightness.</summary>
    public static double TargetStops(double viewBrightness, double wantedBrightness)
    {
        if (viewBrightness <= 0.0 || wantedBrightness <= 0.0)
        {
            return 0.0;
        }

        double stops = DeterministicMath.Log(wantedBrightness / viewBrightness) / DeterministicMath.Log(2.0);
        return DeterministicMath.Clamp(stops * CorrectionStrength, -MaxCorrectionStops, MaxCorrectionStops);
    }

    /// <summary>Moves the correction towards its target; most of the way in two seconds.</summary>
    public static double Adapt(double currentStops, double targetStops, double deltaSeconds)
    {
        double t = 1.0 - DeterministicMath.Exp(-2.0 * DeterministicMath.Max(deltaSeconds, 0.0) / AdaptationSeconds);
        return currentStops + (targetStops - currentStops) * t;
    }

    public static double Factor(double stops) => DeterministicMath.Exp(stops * 0.69314718055994531);
}
