using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model computing weather-reactive
/// airfield surface parameters (wetness, puddle fill, raindrop ripple strength, winter
/// snow dusting, lightning glint, and continuous ripple phase) across all four 1944
/// airfield surface types (<see cref="AirfieldSurfaceType"/>).
/// </summary>
public static class AirfieldWeatherSurfaceModel
{
    /// <summary>Precipitation threshold at or below which surfaces stay strictly dry.</summary>
    public const float PrecipitationActiveThreshold = 0.001f;

    /// <summary>Wrap period (seconds) for continuous shader ripple phase.</summary>
    public const float FlowTimePeriodSec = 4_096.0f;

    /// <summary>
    /// Evaluated per-frame airfield weather surface state. Value type with zero heap allocations.
    /// </summary>
    public readonly record struct AirfieldWeatherSample(
        float Wetness,
        float PuddleFill,
        float RippleStrength,
        float SnowCover,
        float LightningGlint,
        float FlowTimeSec,
        bool AnyActive);

    /// <summary>
    /// Computes deterministic surface weather parameters for a given 1944 airfield surface
    /// type, active precipitation, lightning flash, solar elevation, and elapsed time.
    /// Strictly returns <c>default</c> (<c>AnyActive == false</c>, all zeros) whenever
    /// <paramref name="rainIntensity"/> &lt;= 0.001 and <paramref name="snowIntensity"/> &lt;= 0.001
    /// so calm/clear/desert baselines remain bit-identical.
    /// </summary>
    public static AirfieldWeatherSample Compute(
        float rainIntensity,
        float snowIntensity,
        float lightningFlash,
        AirfieldSurfaceType surfaceType,
        float sunElevationDeg,
        double elapsedTimeSec)
    {
        float safeRain = float.IsFinite(rainIntensity)
            ? Math.Clamp(rainIntensity, 0.0f, 1.0f)
            : 0.0f;
        float safeSnow = float.IsFinite(snowIntensity)
            ? Math.Clamp(snowIntensity, 0.0f, 1.0f)
            : 0.0f;

        if (safeRain <= PrecipitationActiveThreshold && safeSnow <= PrecipitationActiveThreshold)
        {
            return default;
        }

        float safeFlash = float.IsFinite(lightningFlash)
            ? Math.Clamp(lightningFlash, 0.0f, 1.0f)
            : 0.0f;
        float safeSunElev = float.IsFinite(sunElevationDeg)
            ? Math.Clamp(sunElevationDeg, -90.0f, 90.0f)
            : 42.0f;
        double safeTime = double.IsFinite(elapsedTimeSec) && elapsedTimeSec > 0.0
            ? elapsedTimeSec
            : 0.0;

        // High midday sun causes slight surface evaporation compared to overcast low-sun/night.
        float evapFactor = 1.0f - 0.08f * SmoothStep(15.0f, 60.0f, safeSunElev);

        float wetness = 0.0f;
        float puddleFill = 0.0f;
        float rippleStrength = 0.0f;

        if (safeRain > PrecipitationActiveThreshold)
        {
            float rainCurve = MathF.Pow(safeRain, 0.68f);

            switch (surfaceType)
            {
                case AirfieldSurfaceType.Concrete:
                    wetness = Math.Clamp(rainCurve * 1.00f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.08f, 0.88f, safeRain) * 0.94f * evapFactor, 0.0f, 1.0f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.75f) * 1.00f, 0.0f, 1.0f);
                    break;

                case AirfieldSurfaceType.Tarmac:
                    wetness = Math.Clamp(rainCurve * 1.04f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.06f, 0.84f, safeRain) * 1.00f * evapFactor, 0.0f, 1.0f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.75f) * 1.00f, 0.0f, 1.0f);
                    break;

                case AirfieldSurfaceType.Grass:
                    // Damp darkened turf & muddy wheel ruts only — tightly muted puddles so grass
                    // never renders as a synthetic glassy/chrome sheet.
                    wetness = Math.Clamp(rainCurve * 0.78f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.24f, 0.96f, safeRain) * 0.16f * evapFactor, 0.0f, 0.18f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.85f) * 0.24f, 0.0f, 0.26f);
                    break;

                case AirfieldSurfaceType.DesertSand:
                    wetness = Math.Clamp(rainCurve * 0.58f * evapFactor, 0.0f, 0.70f);
                    puddleFill = Math.Clamp(SmoothStep(0.35f, 0.98f, safeRain) * 0.12f * evapFactor, 0.0f, 0.12f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.88f) * 0.15f, 0.0f, 0.15f);
                    break;

                case AirfieldSurfaceType.CrushedLimestone:
                    wetness = Math.Clamp(rainCurve * 0.85f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.18f, 0.92f, safeRain) * 0.45f * evapFactor, 0.0f, 0.45f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.82f) * 0.55f, 0.0f, 0.55f);
                    break;

                case AirfieldSurfaceType.CompactedEarth:
                    wetness = Math.Clamp(rainCurve * 0.90f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.14f, 0.90f, safeRain) * 0.65f * evapFactor, 0.0f, 0.65f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.80f) * 0.72f, 0.0f, 0.72f);
                    break;

                case AirfieldSurfaceType.WinterSnow:
                    wetness = Math.Clamp(rainCurve * 0.45f * evapFactor, 0.0f, 0.55f);
                    puddleFill = Math.Clamp(SmoothStep(0.28f, 0.96f, safeRain) * 0.20f * evapFactor, 0.0f, 0.20f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.85f) * 0.24f, 0.0f, 0.25f);
                    break;

                case AirfieldSurfaceType.SommerfeldTrack:
                default:
                    // Rain saturates the underlying Normandy clay/earth to muddy wet brown-slate
                    // while shallow puddles gleam between perforated PSP channels.
                    wetness = Math.Clamp(rainCurve * 0.92f * evapFactor, 0.0f, 1.0f);
                    puddleFill = Math.Clamp(SmoothStep(0.10f, 0.88f, safeRain) * 0.76f * evapFactor, 0.0f, 1.0f);
                    rippleStrength = Math.Clamp(MathF.Pow(safeRain, 0.78f) * 0.84f, 0.0f, 1.0f);
                    break;
            }
        }

        float snowCover = 0.0f;
        if (safeSnow > PrecipitationActiveThreshold)
        {
            float snowCurve = MathF.Pow(safeSnow, 0.74f);
            float surfaceSnowScale = surfaceType switch
            {
                AirfieldSurfaceType.Grass => 1.00f,
                AirfieldSurfaceType.WinterSnow => 1.00f,
                AirfieldSurfaceType.CompactedEarth => 0.98f,
                AirfieldSurfaceType.SommerfeldTrack => 0.94f,
                AirfieldSurfaceType.Concrete => 0.90f,
                AirfieldSurfaceType.Tarmac => 0.88f,
                AirfieldSurfaceType.CrushedLimestone => 0.88f,
                AirfieldSurfaceType.DesertSand => 0.78f,
                _ => 0.92f,
            };

            // Simultaneous rain (sleet) washes back loose snow accumulation.
            float rainWash = 1.0f - 0.55f * safeRain;
            snowCover = Math.Clamp(snowCurve * surfaceSnowScale * rainWash, 0.0f, 1.0f);
        }

        bool anyActive = wetness > PrecipitationActiveThreshold
            || snowCover > PrecipitationActiveThreshold;
        if (!anyActive)
        {
            return default;
        }

        float flowTimeSec = wetness > PrecipitationActiveThreshold
            ? WrapFlowTime(safeTime)
            : 0.0f;

        return new AirfieldWeatherSample(
            Wetness: wetness,
            PuddleFill: puddleFill,
            RippleStrength: rippleStrength,
            SnowCover: snowCover,
            LightningGlint: safeFlash,
            FlowTimeSec: flowTimeSec,
            AnyActive: true);
    }

    private static float WrapFlowTime(double timeSec)
    {
        if (!double.IsFinite(timeSec) || timeSec <= 0.0)
        {
            return 0.0f;
        }

        double m = timeSec % FlowTimePeriodSec;
        if (m < 0.0)
        {
            m += FlowTimePeriodSec;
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
