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
    /// Solar elevation (degrees) at or above which night cloud scattering stays strictly
    /// inactive (<see cref="NightCloudLightingParams.Active"/> == <c>false</c>,
    /// <see cref="NightCloudLightingParams.NightWeight"/> == <c>0.0f</c>), guaranteeing
    /// 100% bit-identical daytime/midday cloud renders with zero extra shader ALU.
    /// </summary>
    public const float NightActiveSunThresholdDeg = 1.0f;

    /// <summary>
    /// Solar elevation (degrees) at or below which nocturnal cloud lighting reaches full weight.
    /// </summary>
    public const float NightFullSunElevationDeg = -6.0f;

    /// <summary>Minimum active weight below which night cloud lighting snaps cleanly to inactive.</summary>
    public const float MinActiveWeight = 0.001f;

    /// <summary>Lightning flash threshold at or below which nocturnal volumetric core lift stays zero.</summary>
    public const float LightningActiveThreshold = 0.01f;

    /// <summary>Broad forward-scattering asymmetry for lunar cloud aureole.</summary>
    public const float MoonBroadAsymmetryG = 0.50f;

    /// <summary>Tight forward-scattering asymmetry for crisp lunar silver-lining rims.</summary>
    public const float MoonPeakAsymmetryG = 0.82f;

    /// <summary>Soft-knee compression keeping lunar silver rims luminous without harsh blowout.</summary>
    public const float MoonPeakSoftCompression = 0.14f;

    /// <summary>
    /// Immutable, zero-allocation nocturnal cloud scattering uniforms mirrored by
    /// <c>cloud_billboard.gdshader</c>.
    /// </summary>
    public readonly record struct NightCloudLightingParams(
        bool Active,
        float NightWeight,
        float MoonDirX,
        float MoonDirY,
        float MoonDirZ,
        float MoonIllumination,
        float MoonSilverStrength,
        float AuroraCloudGlow,
        float LightningCoreGlow);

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

    /// <summary>
    /// Dual-lobe Henyey-Greenstein lunar forward-scattering gain coupled to
    /// <see cref="EdgeTransmittance"/> so thin cumulus rims backlit by the moon glow with
    /// crisp silver-blue edges while dense cores retain nocturnal depth.
    /// </summary>
    public static float MoonSilverScatterGain(float cosThetaMoon, float cloudDensity)
    {
        if (!float.IsFinite(cosThetaMoon) || !float.IsFinite(cloudDensity))
        {
            return 0.0f;
        }

        float pBroad = 4.0f * MathF.PI * HenyeyGreenstein(cosThetaMoon, MoonBroadAsymmetryG);
        float pPeakRaw = 4.0f * MathF.PI * HenyeyGreenstein(cosThetaMoon, MoonPeakAsymmetryG);
        float pPeak = pPeakRaw / (1.0f + MoonPeakSoftCompression * pPeakRaw);
        float edge = EdgeTransmittance(cloudDensity);
        float rimBoost = 0.28f + 1.35f * edge;
        return 0.16f * pBroad * (0.55f + 0.45f * edge) + 0.34f * pPeak * rimBoost;
    }

    /// <summary>
    /// Evaluates deterministic, zero-allocation night/twilight cloud scattering parameters
    /// from solar elevation, lunar direction &amp; illumination, live aurora strength
    /// (<see cref="AuroraSkyModel.Current"/>), local overcast weight, and storm lightning flash.
    /// Strictly returns <c>default</c> (<c>Active == false</c>, <c>NightWeight == 0.0f</c>)
    /// whenever any input is non-finite or <paramref name="sunElevationDeg"/> &gt;= +1.0 deg so
    /// daytime and midday clouds stay 100% bit-identical with zero extra shader ALU.
    /// </summary>
    public static NightCloudLightingParams EvaluateNightCloudLighting(
        float sunElevationDeg,
        (float X, float Y, float Z) moonDirection,
        float moonIllumination,
        float auroraStrength,
        float overcastWeight,
        float lightningFlash) =>
        EvaluateNightCloudLighting(
            sunElevationDeg,
            moonDirection.X,
            moonDirection.Y,
            moonDirection.Z,
            moonIllumination,
            auroraStrength,
            overcastWeight,
            lightningFlash);

    /// <summary>
    /// Scalar overload of <see cref="EvaluateNightCloudLighting(float, ValueTuple{float, float, float}, float, float, float, float)"/>.
    /// </summary>
    public static NightCloudLightingParams EvaluateNightCloudLighting(
        float sunElevationDeg,
        float moonDirX,
        float moonDirY,
        float moonDirZ,
        float moonIllumination,
        float auroraStrength,
        float overcastWeight,
        float lightningFlash)
    {
        if (!float.IsFinite(sunElevationDeg)
            || !float.IsFinite(moonDirX)
            || !float.IsFinite(moonDirY)
            || !float.IsFinite(moonDirZ)
            || !float.IsFinite(moonIllumination)
            || !float.IsFinite(auroraStrength)
            || !float.IsFinite(overcastWeight)
            || !float.IsFinite(lightningFlash))
        {
            return default;
        }

        if (sunElevationDeg >= NightActiveSunThresholdDeg)
        {
            return default;
        }

        float nightWeight = SmoothStepDescending(
            NightActiveSunThresholdDeg,
            NightFullSunElevationDeg,
            sunElevationDeg);
        if (nightWeight <= MinActiveWeight)
        {
            return default;
        }

        float mx;
        float my;
        float mz;
        float lenSq = moonDirX * moonDirX + moonDirY * moonDirY + moonDirZ * moonDirZ;
        if (lenSq > 1e-8f)
        {
            float invLen = 1.0f / MathF.Sqrt(lenSq);
            mx = moonDirX * invLen;
            my = moonDirY * invLen;
            mz = moonDirZ * invLen;
        }
        else
        {
            mx = 0.0f;
            my = -1.0f;
            mz = 0.0f;
        }

        float clampedMoon = Math.Clamp(moonIllumination, 0.0f, 1.0f);
        float clampedAurora = Math.Clamp(auroraStrength, 0.0f, 1.0f);
        float clampedOvercast = Math.Clamp(overcastWeight, 0.0f, 1.0f);
        float clampedFlash = Math.Clamp(lightningFlash, 0.0f, 1.0f);

        // Lunar silver lining: couples lunar phase illumination and horizon clearance with
        // gentle attenuation under thick overcast decks.
        float moonAbove = SmoothStep(-0.04f, 0.08f, my);
        float moonPhase = clampedMoon > MinActiveWeight ? MathF.Pow(clampedMoon, 0.85f) : 0.0f;
        float moonVeil = 1.0f - 0.55f * clampedOvercast;
        float moonSilver = Math.Clamp(nightWeight * moonAbove * moonPhase * moonVeil, 0.0f, 1.0f);
        if (moonSilver <= MinActiveWeight)
        {
            moonSilver = 0.0f;
        }

        // High-latitude aurora sky-ambient bounce: strictly zero whenever auroraStrength <= 0.001
        // (including everywhere below 55 deg N).
        float auroraGlow = clampedAurora > AuroraSkyModel.MinActiveStrength
            ? Math.Clamp(nightWeight * clampedAurora, 0.0f, 1.0f)
            : 0.0f;
        if (auroraGlow <= MinActiveWeight)
        {
            auroraGlow = 0.0f;
        }

        // Volumetric storm sheet-lightning core lift: strictly zero at or below 0.01 flash.
        float lightningCore = 0.0f;
        if (clampedFlash > LightningActiveThreshold)
        {
            float flashNorm = Math.Clamp(
                (clampedFlash - LightningActiveThreshold) / (1.0f - LightningActiveThreshold),
                0.0f,
                1.0f);
            lightningCore = Math.Clamp(
                nightWeight * MathF.Pow(flashNorm, 0.78f) * (0.72f + 0.28f * clampedOvercast),
                0.0f,
                1.0f);
            if (lightningCore <= MinActiveWeight)
            {
                lightningCore = 0.0f;
            }
        }

        return new NightCloudLightingParams(
            Active: true,
            NightWeight: nightWeight,
            MoonDirX: mx,
            MoonDirY: my,
            MoonDirZ: mz,
            MoonIllumination: clampedMoon,
            MoonSilverStrength: moonSilver,
            AuroraCloudGlow: auroraGlow,
            LightningCoreGlow: lightningCore);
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

    private static float SmoothStepDescending(float startHigh, float fullLow, float x)
    {
        if (x >= startHigh)
        {
            return 0.0f;
        }

        if (x <= fullLow)
        {
            return 1.0f;
        }

        float t = Math.Clamp((startHigh - x) / (startHigh - fullLow), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
