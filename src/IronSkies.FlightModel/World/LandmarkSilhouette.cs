using System;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Bounded far-LOD silhouette emphasis for authored landmarks. Keeps close-up
/// geometry strictly at 1x below <see cref="RampStartMeters"/> and caps both
/// horizontal and vertical scaling by the landmark's configured max scale and
/// global safety bounds so low castle ridges cannot balloon over adjacent spires.
/// </summary>
public static class LandmarkSilhouette
{
    public const float RampStartMeters = 3500.0f;
    public const float RampEndMeters = 7500.0f;
    public const float MinHeightPixels = 8.0f;
    public const float MinFeaturePixels = 2.2f;
    public const float MaxHorizontalScale = 4.0f;
    public const float MaxVerticalScale = 3.0f;

    public static (float Horizontal, float Vertical) ComputeScale(
        float distanceMeters,
        float focalPixels,
        float featureWidthMeters,
        float heightMeters,
        float maxScale)
    {
        if (!float.IsFinite(distanceMeters) || distanceMeters <= RampStartMeters
            || !float.IsFinite(focalPixels) || focalPixels <= 0.0f
            || !float.IsFinite(featureWidthMeters) || featureWidthMeters <= 0.0f
            || !float.IsFinite(heightMeters) || heightMeters <= 0.0f
            || !float.IsFinite(maxScale) || maxScale < 1.0f)
        {
            return (1.0f, 1.0f);
        }

        float t = System.Math.Clamp((distanceMeters - RampStartMeters) / (RampEndMeters - RampStartMeters), 0.0f, 1.0f);
        float ramp = t * t * (3.0f - 2.0f * t);
        float metresPerPixel = distanceMeters / focalPixels;
        float maxHorizontal = System.Math.Min(maxScale, MaxHorizontalScale);
        float maxVertical = System.Math.Min(maxScale, MaxVerticalScale);
        float wide = System.Math.Clamp(MinFeaturePixels * metresPerPixel / featureWidthMeters, 1.0f, maxHorizontal);
        float tall = System.Math.Clamp(MinHeightPixels * metresPerPixel / heightMeters, 1.0f, maxVertical);
        return (1.0f + (wide - 1.0f) * ramp, 1.0f + (tall - 1.0f) * ramp);
    }

    /// <summary>
    /// Gentle contrast separation for far-LOD (3-40 km) landmark materials: keeps
    /// dark slate/iron silhouettes crisp dark and lifts mid-tone weathered stone so
    /// shaded faces do not sink into distant terrain, while leaving bright limewash
    /// and pale limestone unclipped at 3 km LOD handover.
    /// </summary>
    public static (float R, float G, float B) ComputeFarContrastLinear(float r, float g, float b)
    {
        if (!float.IsFinite(r) || !float.IsFinite(g) || !float.IsFinite(b))
            return (0.0f, 0.0f, 0.0f);

        float lum = 0.2126f * r + 0.7152f * g + 0.0722f * b;
        float factor;
        if (lum < 0.24f)
        {
            float t = System.Math.Clamp((lum - 0.10f) / (0.24f - 0.10f), 0.0f, 1.0f);
            float smooth = t * t * (3.0f - 2.0f * t);
            factor = 0.85f + (1.28f - 0.85f) * smooth;
        }
        else
        {
            float t = System.Math.Clamp((lum - 0.24f) / (0.48f - 0.24f), 0.0f, 1.0f);
            float smooth = t * t * (3.0f - 2.0f * t);
            factor = 1.28f + (1.00f - 1.28f) * smooth;
        }

        return (
            System.Math.Clamp(r * factor, 0.0f, 0.90f),
            System.Math.Clamp(g * factor, 0.0f, 0.90f),
            System.Math.Clamp(b * factor, 0.0f, 0.90f));
    }
}
