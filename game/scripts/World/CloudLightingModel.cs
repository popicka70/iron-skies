using System;

namespace IronSkies.Game.World;

/// <summary>
/// Pure, engine-free cloud scattering and sky-ambient model mirrored by
/// <c>cloud_billboard.gdshader</c>. Combines a dual-lobe Henyey-Greenstein forward-scattering
/// phase function (broad forward glow + thin-edge silver lining) with azimuthal sky-dome
/// ambient so backlit cumulus billboards glow against a bright dawn/dusk horizon while
/// midday clouds remain visually invariant.
/// </summary>
public static class CloudLightingModel
{
    public const float BroadAsymmetryG = 0.45f;
    public const float PeakAsymmetryG = 0.78f;
    public const float PeakSoftCompression = 0.16f;

    /// <summary>
    /// Normalized Henyey-Greenstein phase function
    /// <c>P(mu, g) = (1 - g^2) / (4 * pi * (1 + g^2 - 2*g*mu)^(3/2))</c>,
    /// where <paramref name="cosTheta"/> = <c>dot(view_dir_to_cloud, dir_to_sun)</c>
    /// (+1 when looking directly into the sun / backlit, -1 when front-lit).
    /// Integrates to 1 over the unit sphere.
    /// </summary>
    public static float HenyeyGreenstein(float cosTheta, float g)
    {
        float mu = Math.Clamp(cosTheta, -1.0f, 1.0f);
        float gc = Math.Clamp(g, -0.95f, 0.95f);
        float g2 = gc * gc;
        float denom = MathF.Max(1.0f + g2 - 2.0f * gc * mu, 1e-4f);
        return (1.0f - g2) / (4.0f * MathF.PI * denom * MathF.Sqrt(denom));
    }

    /// <summary>
    /// Thin-edge transmittance factor in [0, 1] for silver-lining modulation: optically thin
    /// cloud rims (low alpha/density) transmit more forward-scattered sunlight than dense cores.
    /// </summary>
    public static float EdgeTransmittance(float cloudDensity)
    {
        float d = Math.Clamp(cloudDensity, 0.0f, 1.0f);
        float t = Math.Clamp((d - 0.18f) / (0.88f - 0.18f), 0.0f, 1.0f);
        float smooth = t * t * (3.0f - 2.0f * t);
        return 1.0f - smooth;
    }

    /// <summary>
    /// Dual-lobe forward-scattering phase gain (broad forward lobe + soft-compressed
    /// silver-lining rim peak). Equals ~0.08 when front-lit (<c>cosTheta = -1</c>), rises
    /// smoothly through side-lit angles, and peaks strongly on thin backlit cloud edges.
    /// </summary>
    public static float ForwardScatterGain(float cosTheta, float cloudDensity)
    {
        float pBroad = 4.0f * MathF.PI * HenyeyGreenstein(cosTheta, BroadAsymmetryG);
        float pPeakRaw = 4.0f * MathF.PI * HenyeyGreenstein(cosTheta, PeakAsymmetryG);
        float pPeak = pPeakRaw / (1.0f + PeakSoftCompression * pPeakRaw);
        float edge = EdgeTransmittance(cloudDensity);
        float edgeBoost = 0.48f + 0.92f * edge;
        return 0.22f * pBroad + 0.28f * pPeak * edgeBoost;
    }

    /// <summary>
    /// Weight scaling forward scattering by solar elevation: active across dawn/dusk
    /// (<paramref name="lowSunWeight"/> &gt; 0) and gently activated near the solar disc even at
    /// midday (<c>cosTheta &gt; 0.60</c>) while remaining zero on front-lit/side-lit midday poses.
    /// </summary>
    public static float ForwardScatterWeight(float cosTheta, float lowSunWeight)
    {
        float low = Math.Clamp(lowSunWeight, 0.0f, 1.0f);
        float mu = Math.Clamp(cosTheta, -1.0f, 1.0f);
        float t = Math.Clamp((mu - 0.60f) / (0.96f - 0.60f), 0.0f, 1.0f);
        float middayNearSun = t * t * (3.0f - 2.0f * t) * 0.24f;
        return middayNearSun + (0.78f - middayNearSun) * low;
    }

    /// <summary>
    /// Lifts darkened storm/frontal cloud core tint on backlit rims and sky-wrapped undersides
    /// when <paramref name="lowSunWeight"/> &gt; 0 so dawn backlit decks glow naturally instead
    /// of collapsing to black silhouettes, while preserving <paramref name="coreTint"/> identically
    /// at midday (<paramref name="lowSunWeight"/> == 0).
    /// </summary>
    public static float BacklitWrapTint(float coreTint, float cosTheta, float lowSunWeight)
    {
        float core = Math.Clamp(coreTint, 0.0f, 1.0f);
        float low = Math.Clamp(lowSunWeight, 0.0f, 1.0f);
        if (low <= 0.0f)
        {
            return core;
        }

        float mu = Math.Clamp(cosTheta, -1.0f, 1.0f);
        float bt = Math.Clamp((mu - (-0.25f)) / (0.65f - (-0.25f)), 0.0f, 1.0f);
        float backlit = bt * bt * (3.0f - 2.0f * bt);
        float liftFloor = MathF.Max(core, 0.60f);
        float blend = low * (0.48f + 0.38f * backlit);
        return core + (liftFloor - core) * blend;
    }
}
