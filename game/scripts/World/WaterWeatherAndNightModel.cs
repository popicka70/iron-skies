using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model computing night moonlight glitter
/// and storm rain/wind/lightning surface parameters shared by open-sea
/// (<c>water_plane.gdshader</c>) and inland river/lake (<c>river.gdshader</c>) water surfaces.
/// </summary>
public static class WaterWeatherAndNightModel
{
    /// <summary>Solar elevation (degrees) at or above which moonlight glitter stays strictly zero.</summary>
    public const float MoonActiveSunThresholdDeg = 2.0f;

    /// <summary>Lunar illumination threshold at or below which moonlight glitter stays strictly zero.</summary>
    public const float MoonIlluminationThreshold = 0.01f;

    /// <summary>Rain intensity threshold at or below which rain surface dimpling stays strictly zero.</summary>
    public const float RainActiveThreshold = 0.001f;

    /// <summary>Lightning flash threshold at or below which water flash glint stays strictly zero.</summary>
    public const float LightningActiveThreshold = 0.001f;

    /// <summary>Surface wind speed (m/s) at which storm sea-albedo darkening begins.</summary>
    public const float StormWindStartMs = 10.0f;

    /// <summary>Surface wind speed (m/s) at which wind-driven storm sea darkening saturates.</summary>
    public const float StormWindFullMs = 18.0f;

    /// <summary>Wrap period (seconds) for continuous shader raindrop ripple phase.</summary>
    public const float RippleTimePeriodSec = 4_096.0f;

    /// <summary>
    /// Evaluated per-frame night/weather water shading parameters. Value type with zero allocations.
    /// </summary>
    public readonly record struct WaterWeatherNightSample(
        float MoonGlintGain,
        float MoonElevationFactor,
        float RainDimpleStrength,
        float StormDarkening,
        float LightningFlashGain,
        float RippleTimeSec,
        bool AnyActive);

    /// <summary>
    /// Computes deterministic night moonlight glitter and storm rain/chop/lightning parameters
    /// for sea and river water shaders. Strictly returns <c>default</c> (<c>AnyActive == false</c>,
    /// all zeros) in calm clear midday conditions (<c>sunElevationDeg &gt;= +2 deg</c>,
    /// <c>rainIntensity &lt;= 0.001</c>, <c>lightningFlash &lt;= 0.001</c>, and non-storm wind
    /// <c>&lt; 10 m/s</c>) so midday baseline water pixels remain 100% invariant.
    /// </summary>
    public static WaterWeatherNightSample Compute(
        float sunElevationDeg,
        float moonElevationDeg,
        float moonIllumination,
        float rainIntensity,
        float lightningFlash,
        float windSpeedMs,
        float overcastFactor,
        double elapsedTimeSec)
    {
        float safeSunElev = float.IsFinite(sunElevationDeg)
            ? Math.Clamp(sunElevationDeg, -90.0f, 90.0f)
            : 42.0f;
        float safeMoonElev = float.IsFinite(moonElevationDeg)
            ? Math.Clamp(moonElevationDeg, -90.0f, 90.0f)
            : -24.0f;
        float safeMoonIllum = float.IsFinite(moonIllumination)
            ? Math.Clamp(moonIllumination, 0.0f, 1.0f)
            : 0.0f;
        float safeRain = float.IsFinite(rainIntensity)
            ? Math.Clamp(rainIntensity, 0.0f, 1.0f)
            : 0.0f;
        float safeFlash = float.IsFinite(lightningFlash)
            ? Math.Clamp(lightningFlash, 0.0f, 1.0f)
            : 0.0f;
        float safeWind = float.IsFinite(windSpeedMs)
            ? Math.Clamp(windSpeedMs, 0.0f, 60.0f)
            : 0.0f;
        float safeOvercast = float.IsFinite(overcastFactor)
            ? Math.Clamp(overcastFactor, 0.0f, 1.0f)
            : 0.0f;

        bool moonCandidate = safeSunElev < MoonActiveSunThresholdDeg
            && safeMoonIllum > MoonIlluminationThreshold
            && safeMoonElev > 0.0f;
        bool rainActive = safeRain > RainActiveThreshold;
        bool flashActive = safeFlash > LightningActiveThreshold;
        bool stormWindActive = safeWind >= StormWindStartMs;

        if (!moonCandidate && !rainActive && !flashActive && !stormWindActive)
        {
            return default;
        }

        float moonElevationFactor = 0.0f;
        float moonGlintGain = 0.0f;
        if (moonCandidate)
        {
            // Ramps C1-smoothly from 0 at +2 deg civil twilight to 1 at -5 deg nautical night.
            float twilightToNight = 1.0f - SmoothStep(-5.0f, MoonActiveSunThresholdDeg, safeSunElev);

            // Rises cleanly as the moon clears the horizon; gently tapers at near-zenith
            // where grazing water Fresnel reflection narrows.
            float horizonRise = SmoothStep(0.0f, 7.0f, safeMoonElev);
            float zenithTaper = 1.0f - 0.30f * SmoothStep(48.0f, 86.0f, safeMoonElev);
            moonElevationFactor = Math.Clamp(horizonRise * zenithTaper, 0.0f, 1.0f);

            float phaseScale = MathF.Pow(safeMoonIllum, 0.85f);
            float cloudVeil = 1.0f - 0.86f * safeOvercast;
            moonGlintGain = Math.Clamp(
                twilightToNight * moonElevationFactor * phaseScale * cloudVeil,
                0.0f,
                1.0f);

            if (moonGlintGain <= 0.001f)
            {
                moonGlintGain = 0.0f;
                moonElevationFactor = 0.0f;
            }
        }

        float rainDimpleStrength = rainActive
            ? Math.Clamp(MathF.Pow(safeRain, 0.72f), 0.0f, 1.0f)
            : 0.0f;

        float stormDarkening = 0.0f;
        if (stormWindActive || rainActive)
        {
            float windStorm = stormWindActive
                ? SmoothStep(StormWindStartMs, StormWindFullMs, safeWind)
                : 0.0f;
            float rainStorm = rainActive
                ? SmoothStep(0.02f, 0.85f, safeRain) * (0.72f + 0.28f * safeOvercast)
                : 0.0f;
            stormDarkening = Math.Clamp(MathF.Max(windStorm * 0.88f, rainStorm), 0.0f, 1.0f);
        }

        float lightningFlashGain = flashActive ? safeFlash : 0.0f;

        bool anyActive = moonGlintGain > 0.001f
            || rainDimpleStrength > 0.001f
            || stormDarkening > 0.001f
            || lightningFlashGain > 0.001f;
        if (!anyActive)
        {
            return default;
        }

        float rippleTimeSec = rainDimpleStrength > 0.001f
            ? WrapRippleTime(elapsedTimeSec)
            : 0.0f;

        return new WaterWeatherNightSample(
            MoonGlintGain: moonGlintGain,
            MoonElevationFactor: moonElevationFactor,
            RainDimpleStrength: rainDimpleStrength,
            StormDarkening: stormDarkening,
            LightningFlashGain: lightningFlashGain,
            RippleTimeSec: rippleTimeSec,
            AnyActive: true);
    }

    private static float WrapRippleTime(double timeSec)
    {
        if (!double.IsFinite(timeSec) || timeSec <= 0.0)
        {
            return 0.0f;
        }

        double m = timeSec % RippleTimePeriodSec;
        if (m < 0.0)
        {
            m += RippleTimePeriodSec;
        }

        return (float)m;
    }

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
