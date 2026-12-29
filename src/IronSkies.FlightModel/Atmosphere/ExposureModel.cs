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
    /// Picture brightness follows light to this power: a tenth of the light looks 69 % as bright, so
    /// evenings are darker than noon.
    /// </summary>
    public const double BrightnessPower = 0.16;

    /// <summary>
    /// The same below <see cref="NightLight"/>, where the eye adapts to the dark: a full moon shows the
    /// ground at 23 % and starlight at 17 % of midday brightness, dark but readable.
    /// </summary>
    public const double NightBrightnessPower = 0.06;

    /// <summary>Light relative to midday at which night vision takes over, late in twilight.</summary>
    public const double NightLight = 1.0e-3;

    /// <summary>Share of colour lost when only starlight is left.</summary>
    public const double MaxNightVision = 0.75;

    /// <summary>Light below this share of midday light is not brightened further: a moonless night.</summary>
    public const double MinRelativeLight = 6.0e-9;

    public const double MaxCorrectionStops = 1.0;
    public const double AdaptationSeconds = 2.0;

    /// <summary>Share of the difference in brightness that the correction removes in a dark view.</summary>
    public const double CorrectionStrength = 0.45;

    /// <summary>The same in a bright view: against the sun the eye narrows cleanly without crushing foreground terrain.</summary>
    public const double GlareStrength = 0.55;

    private const double MinMeterSample = 1.0e-6;

    /// <summary>Factor for all natural light, given the light on the scene relative to midday.</summary>
    public static double BaseExposure(double relativeLight)
    {
        double light = DeterministicMath.Clamp(relativeLight, MinRelativeLight, 4.0);
        double dark = DeterministicMath.Min(light / NightLight, 1.0);
        return DeterministicMath.Exp(
            BrightnessPower * DeterministicMath.Log(DeterministicMath.Max(light, NightLight))
            + NightBrightnessPower * DeterministicMath.Log(dark)
            - DeterministicMath.Log(light));
    }

    /// <summary>Share of colour that the eye loses in the dark, 0 by day.</summary>
    public static double NightVision(double relativeLight)
    {
        double decades = DeterministicMath.Log(
            NightLight / DeterministicMath.Max(relativeLight, 1.0e-12)) / DeterministicMath.Log(10.0);
        double t = DeterministicMath.Clamp(decades / 2.5, 0.0, 1.0);
        return MaxNightVision * t * t * (3.0 - 2.0 * t);
    }

    /// <summary>Correction in stops for a view of mean brightness, given the wanted brightness.</summary>
    public static double TargetStops(double viewBrightness, double wantedBrightness)
    {
        if (viewBrightness <= 0.0 || wantedBrightness <= 0.0)
        {
            return 0.0;
        }

        double stops = DeterministicMath.Log(wantedBrightness / viewBrightness) / DeterministicMath.Log(2.0);
        return DeterministicMath.Clamp(
            stops * (stops < 0.0 ? GlareStrength : CorrectionStrength), -MaxCorrectionStops, MaxCorrectionStops);
    }

    /// <summary>Moves the correction towards its target; most of the way in two seconds.</summary>
    public static double Adapt(double currentStops, double targetStops, double deltaSeconds)
    {
        double t = 1.0 - DeterministicMath.Exp(-2.0 * DeterministicMath.Max(deltaSeconds, 0.0) / AdaptationSeconds);
        return currentStops + (targetStops - currentStops) * t;
    }

    /// <summary>
    /// Center/ground-weighted geometric (log-average) luminance across metered sky/ground samples
    /// (Spec 0154). Prevents a few bright sky or cloud sun-break corners from over-darkening
    /// foreground terrain while preserving full glare adaptation when looking straight at the sun.
    /// Zero allocations, double-only deterministic math.
    /// </summary>
    public static double MeterViewLuminance(
        ReadOnlySpan<double> samples, ReadOnlySpan<double> weights, double cap)
    {
        int count = samples.Length < weights.Length ? samples.Length : weights.Length;
        if (count <= 0)
        {
            return 0.0;
        }

        double maxLum = cap > MinMeterSample ? cap : MinMeterSample;
        double logSum = 0.0;
        double weightSum = 0.0;
        for (int i = 0; i < count; i++)
        {
            double w = weights[i];
            if (w <= 0.0 || !double.IsFinite(w))
            {
                continue;
            }

            double lum = samples[i];
            if (!double.IsFinite(lum))
            {
                lum = MinMeterSample;
            }

            double clamped = DeterministicMath.Clamp(lum, MinMeterSample, maxLum);
            logSum += w * DeterministicMath.Log(clamped);
            weightSum += w;
        }

        return weightSum > 0.0 ? DeterministicMath.Exp(logSum / weightSum) : 0.0;
    }

    public static double Factor(double stops) => DeterministicMath.Exp(stops * 0.69314718055994531);
}
