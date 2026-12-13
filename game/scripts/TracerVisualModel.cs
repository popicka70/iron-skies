using System;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>Evaluated visual sample for one tracer streak at age <c>ageS</c> (value type, 0 B alloc).</summary>
public readonly record struct TracerVisualSample(
    bool Visible,
    float TailLengthMeters,
    float ThicknessMeters,
    float Intensity,
    float R,
    float G,
    float B,
    float SmokeOpacity);

/// <summary>
/// Pure, engine-free, deterministic pyrotechnic tracer & smoke envelope model (ADR-0021).
/// Computes dark-flight ignition delay, velocity-proportional shutter streak length,
/// nation-accurate spectral colors (including dim night-fighter Glimmspur), and burnout fade.
/// </summary>
public static class TracerVisualModel
{
    public const float ShutterExposureSeconds = 0.022f;
    public const float MinStreakMeters = 2.5f;
    public const float MaxStreakMeters = 24.0f;

    public static TracerVisualSample Evaluate(
        TracerColorKind color,
        double ageS,
        double ignitionDelayS,
        double burnDurationS,
        double speedMs,
        float nightBoost = 1.0f,
        double caliberMm = 12.7)
    {
        if (color == TracerColorKind.None || ageS < ignitionDelayS || !double.IsFinite(ageS))
        {
            return default;
        }

        double effectiveBurn = burnDurationS > 0.05 ? burnDurationS : 1.4;
        if (ageS >= ignitionDelayS + effectiveBurn)
        {
            return default;
        }

        double burnAge = ageS - ignitionDelayS;
        double fadeOutStart = effectiveBurn * 0.80;
        float burnEnvelope = 1.0f;
        if (burnAge > fadeOutStart)
        {
            float t = (float)((burnAge - fadeOutStart) / System.Math.Max(0.05, effectiveBurn - fadeOutStart));
            burnEnvelope = MathF.Max(0.0f, 1.0f - t * t);
        }

        float igniteRamp = burnAge < 0.018
            ? (float)(burnAge / 0.018)
            : 1.0f;

        float speed = float.IsFinite((float)speedMs) ? MathF.Max(50.0f, (float)speedMs) : 750.0f;
        float length = Math.Clamp(speed * ShutterExposureSeconds, MinStreakMeters, MaxStreakMeters);
        float calNorm = Math.Clamp((float)(caliberMm / 20.0), 0.35f, 1.6f);
        float thickness = Math.Clamp(0.055f + 0.045f * calNorm, 0.05f, 0.14f);

        (float r, float g, float b, float boostCap) = color switch
        {
            TracerColorKind.Red => (1.60f, 0.26f, 0.06f, 2.4f),
            TracerColorKind.Orange => (1.65f, 0.68f, 0.14f, 2.4f),
            TracerColorKind.YellowWhite => (1.58f, 1.40f, 0.85f, 2.2f),
            TracerColorKind.White => (1.55f, 1.50f, 1.38f, 2.1f),
            TracerColorKind.Green => (0.35f, 1.55f, 0.48f, 2.2f),
            // Night-fighter Glimmspur: subdued ember glow that preserves dark adaptation.
            TracerColorKind.DimGlimmspur => (0.48f, 0.22f, 0.07f, 1.15f),
            _ => (1.50f, 0.60f, 0.12f, 2.0f),
        };

        float clampedBoost = MathF.Min(MathF.Max(1.0f, nightBoost), boostCap);
        float baseIntensity = color == TracerColorKind.DimGlimmspur ? 0.34f : 1.0f;
        float intensity = baseIntensity * igniteRamp * burnEnvelope * clampedBoost;
        float smokeOpacity = color == TracerColorKind.DimGlimmspur
            ? 0.08f * burnEnvelope
            : Math.Clamp(0.28f * igniteRamp * burnEnvelope * calNorm, 0.0f, 0.42f);

        return new TracerVisualSample(
            Visible: intensity > 0.005f,
            TailLengthMeters: length,
            ThicknessMeters: thickness,
            Intensity: intensity,
            R: r,
            G: g,
            B: b,
            SmokeOpacity: smokeOpacity);
    }

    public static float ComputeNightMuzzleFlashEnergy(float sunElevationDeg)
    {
        if (sunElevationDeg >= 6.0f)
        {
            return 0.0f;
        }
        float twilight = Math.Clamp((6.0f - sunElevationDeg) / 14.0f, 0.0f, 1.0f);
        return twilight * 4.5f;
    }
}
