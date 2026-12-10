using System;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation parameter model for turbulent WWII
/// burning-ruin flames, detonation blast cores, rising ember sparks, and cohesive billowing
/// volumetric smoke columns with warm throat under-lighting.
/// </summary>
public static class TurbulentFireFxModel
{
    public const float MaxUnderGlow = 1.00f;
    public const float DayMaxUnderGlow = 0.06f;
    public const float NightMaxUnderGlow = 0.68f;
    public const float MinFlameAspectStretch = 1.15f;
    public const float MaxFlameAspectStretch = 1.95f;

    /// <summary>
    /// Evaluated per-instance flame tongue parameters (value type, 0 B heap allocations).
    /// </summary>
    public readonly record struct FlameTongueSample(
        float WidthM,
        float HeightM,
        float AspectStretch,
        float Intensity,
        float EmberDensity,
        float CenterOffsetYM,
        float BurstAgeFrac,
        float PhaseSeed,
        bool Active)
    {
        public static readonly FlameTongueSample Off = new(0.0f, 0.0f, 1.35f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f, false);
    }

    /// <summary>
    /// Evaluated per-puff smoke plume advection sample (value type, 0 B heap allocations).
    /// </summary>
    public readonly record struct SmokePuffSample(
        float RiseM,
        float DriftEastM,
        float DriftNorthM,
        float ScaleM,
        float ShaderAge,
        float Opacity,
        float UnderGlow,
        float PuffSeed);

    /// <summary>
    /// Computes warm amber throat under-lighting for billowing smoke above an active fire.
    /// Restrained at midday (<c>sunElevationDeg &gt;= +5°</c> or <c>NaN</c>) so daytime plumes
    /// stay grounded dark soot/ash, ramping smoothly across dusk into dramatic molten amber
    /// under-lighting at full night (<c>&lt;= -5°</c>). Returns strictly <c>0.0f</c> when
    /// <paramref name="fireIntensity"/> <c>&lt;= 0</c>, non-finite, or above the illuminated throat.
    /// </summary>
    public static float ComputeSmokeUnderGlow(
        float sunElevationDeg,
        float fireIntensity,
        float plumeProgress)
    {
        if (!float.IsFinite(fireIntensity) || fireIntensity <= 0.0f)
        {
            return 0.0f;
        }

        if (!float.IsFinite(plumeProgress) || plumeProgress >= 1.0f)
        {
            return 0.0f;
        }

        float fire = Math.Clamp(fireIntensity, 0.0f, 1.0f);
        float progress = Math.Clamp(plumeProgress, 0.0f, 1.0f);
        float night = CombatLightingModel.ComputeNightFactor(sunElevationDeg);

        // Throat reach extends higher into the billowing column at dusk/night while staying
        // tightly anchored right above the rubble fire by day so upper smoke stays dark soot.
        float throatReach = 0.14f + 0.16f * night;
        if (progress >= throatReach)
        {
            return 0.0f;
        }

        float u = 1.0f - (progress / throatReach);
        float falloff = u * u * u;
        // Smoothly taper very bottom edge so throat blends cleanly out of the flame tips.
        float baseSoft = progress < 0.025f ? (progress / 0.025f) * 0.25f + 0.75f : 1.0f;
        float peak = DayMaxUnderGlow + (NightMaxUnderGlow - DayMaxUnderGlow) * night;
        return Math.Clamp(peak * fire * falloff * baseSoft, 0.0f, MaxUnderGlow);
    }

    /// <summary>
    /// Evaluates grounded, vertically stretched turbulent flame tongue dimensions and shader
    /// intensity for a steady burning ruined building (<paramref name="isDetonation"/> = false)
    /// or a transient ordnance detonation blast core (<paramref name="isDetonation"/> = true).
    /// </summary>
    public static FlameTongueSample ComputeFlameTongue(
        float emitterScale,
        float buildingTopHeightM,
        float sunElevationDeg,
        float seed01,
        double timeSec,
        bool isDetonation = false,
        float detonationAgeFrac = 0.0f,
        int tongueLayer = 0)
    {
        if (!float.IsFinite(emitterScale) || emitterScale <= 0.01f)
        {
            return FlameTongueSample.Off;
        }

        float scale = Math.Clamp(emitterScale, 0.35f, 3.2f);
        float topH = float.IsFinite(buildingTopHeightM)
            ? Math.Clamp(buildingTopHeightM, 0.0f, 60.0f)
            : 4.0f;
        float seed = WrapUnit(seed01);
        float layerSeed = WrapUnit(seed + tongueLayer * 0.3719f);
        float t = WrapTimeSec(timeSec);
        float night = CombatLightingModel.ComputeNightFactor(sunElevationDeg);

        // Organic dual-harmonic turbulence flicker (per-seed decorrelated).
        float flicker = 0.84f
            + 0.10f * MathF.Sin(t * (7.8f + layerSeed * 4.6f) + layerSeed * 6.2831853f)
            + 0.06f * MathF.Sin(t * (16.4f + layerSeed * 7.2f) + seed * 19.37f);

        if (isDetonation)
        {
            if (!float.IsFinite(detonationAgeFrac) || detonationAgeFrac >= 1.0f)
            {
                return FlameTongueSample.Off;
            }

            float age = Math.Clamp(detonationAgeFrac, 0.0f, 1.0f);
            float expand = MathF.Sqrt(Math.Clamp(age * 1.45f, 0.04f, 1.0f));
            float fade = 1.0f - SmoothStep01(0.22f, 1.0f, age);
            if (fade <= 0.005f)
            {
                return FlameTongueSample.Off;
            }

            float layerScale = tongueLayer == 0 ? 1.0f : (tongueLayer == 1 ? 0.78f : 0.64f);
            float width = Math.Clamp((8.0f + 13.5f * expand) * scale * layerScale, 3.5f, 44.0f);
            float aspect = Math.Clamp(1.18f + 0.34f * age + layerSeed * 0.18f, MinFlameAspectStretch, MaxFlameAspectStretch);
            float height = width * aspect;
            // Grounded at blast base, rising cleanly as the fireball billows upward.
            float centerOffsetY = height * (0.36f + 0.16f * age);
            float intensity = Math.Clamp((1.15f + 0.25f * night) * fade * flicker, 0.0f, 1.50f);
            float embers = Math.Clamp(0.95f * fade, 0.0f, 1.25f);

            return new FlameTongueSample(
                width, height, aspect, intensity, embers, centerOffsetY,
                Math.Clamp(age, 0.01f, 1.0f), layerSeed, true);
        }
        else
        {
            float layerWidthMult = tongueLayer == 0 ? 1.0f : (tongueLayer == 1 ? 0.74f : 0.62f);
            float layerHeightMult = tongueLayer == 0 ? 1.0f : (tongueLayer == 1 ? 0.80f : 0.68f);

            // Grounded inside the ruined walls/rubble footprint (never a floating orb).
            float anchorH = Math.Clamp(topH * 0.24f, 0.6f, 3.2f);
            float width = Math.Clamp(7.6f * scale * layerWidthMult * (0.94f + 0.12f * flicker), 3.6f, 22.0f);
            float aspect = Math.Clamp(
                (1.38f + layerSeed * 0.34f) * (layerHeightMult / layerWidthMult),
                MinFlameAspectStretch,
                MaxFlameAspectStretch);
            float height = Math.Clamp(width * aspect, 4.5f, 34.0f);
            float centerOffsetY = anchorH + height * 0.40f;

            // Vivid at dusk/night, crisp saturated orange-gold by day.
            float baseIntensity = 0.88f + 0.34f * night;
            float intensity = Math.Clamp(baseIntensity * flicker * (tongueLayer == 0 ? 1.0f : 0.88f), 0.25f, 1.40f);
            float embers = Math.Clamp((0.72f + 0.38f * night) * (tongueLayer == 0 ? 1.0f : 0.70f), 0.0f, 1.25f);

            return new FlameTongueSample(
                width, height, aspect, intensity, embers, centerOffsetY,
                0.0f, layerSeed, true);
        }
    }

    /// <summary>
    /// Computes cohesive vertical puff spacing, overlapping scale, 2-octave turbulent curl
    /// advection, and warm throat under-glow for one puff in a steady WWII burning/smouldering
    /// structure smoke column.
    /// </summary>
    public static SmokePuffSample ComputeSteadySmokePuff(
        int puffIndex,
        int totalPuffs,
        float emitterScale,
        float baseHeightM,
        float columnHeightM,
        float seed01,
        double timeSec,
        float windEastMs,
        float windNorthMs,
        bool activeFire,
        bool isRichPlume,
        float sunElevationDeg)
    {
        int count = Math.Max(1, totalPuffs);
        int k = Math.Clamp(puffIndex, 0, count - 1);
        float scale = float.IsFinite(emitterScale) ? Math.Clamp(emitterScale, 0.4f, 3.2f) : 1.0f;
        float baseH = float.IsFinite(baseHeightM) ? Math.Clamp(baseHeightM, 0.5f, 80.0f) : 2.0f;
        float colH = float.IsFinite(columnHeightM) ? Math.Clamp(columnHeightM, 20.0f, 400.0f) : 100.0f;
        float seed = WrapUnit(seed01);
        float tSec = WrapTimeSec(timeSec);
        float wE = float.IsFinite(windEastMs) ? Math.Clamp(windEastMs, -25.0f, 25.0f) : 0.0f;
        float wN = float.IsFinite(windNorthMs) ? Math.Clamp(windNorthMs, -25.0f, 25.0f) : 0.0f;

        float period = 9.5f + seed * 3.5f;
        float rawPhase = (tSec / period) + seed * 3.17f + (float)k / count;
        float progress = rawPhase - MathF.Floor(rawPhase);

        // Super-linear rise curve (t^1.18) packs puffs densely in the lower throat right above
        // the flames so overlapping billowing lobes fuse into a continuous column with zero gaps.
        float rise = baseH + colH * MathF.Pow(progress, 1.18f);

        // Smooth wind bending + 2-octave turbulent eddy advection.
        float windFactor = MathF.Pow(progress, 1.42f) * 8.2f * scale;
        float driftE = wE * windFactor;
        float driftN = wN * windFactor;

        float puffSeed = WrapUnit(seed * 13.37f + k * 0.61803399f);
        float swirl1 = progress * 6.4f + seed * 6.2831853f + k * 1.17f;
        float swirl2 = progress * 13.7f - seed * 11.4f + puffSeed * 6.2831853f;
        float amp1 = (1.1f + progress * 5.8f) * scale;
        float amp2 = (0.45f + progress * 2.4f) * scale;

        driftE += MathF.Cos(swirl1) * amp1 + MathF.Sin(swirl2) * amp2;
        driftN += MathF.Sin(swirl1) * amp1 + MathF.Cos(swirl2) * amp2;

        // Generous overlapping diameters from throat to billowing canopy.
        float startScale = (activeFire ? 11.5f : 7.4f) * scale;
        float endScale = (activeFire ? 42.0f : 27.0f) * scale;
        float puffScale = startScale + (endScale - startScale) * MathF.Pow(progress, 0.62f);

        float shaderAge = activeFire ? progress : 0.22f + progress * 0.76f;
        float opacity = activeFire
            ? (isRichPlume ? 0.92f : 0.85f)
            : 0.56f;

        float underGlow = activeFire
            ? ComputeSmokeUnderGlow(sunElevationDeg, isRichPlume ? 1.0f : 0.88f, progress)
            : 0.0f;

        return new SmokePuffSample(
            rise, driftE, driftN, puffScale, shaderAge, opacity, underGlow, puffSeed);
    }

    /// <summary>
    /// Computes warm throat under-glow for a transient ordnance detonation smoke column
    /// (fades smoothly over the first ~4 s as the impact fireball cools into dark soot).
    /// </summary>
    public static float ComputeDetonationSmokeUnderGlow(
        float sunElevationDeg,
        float effectAgeSec,
        float puffNormAge)
    {
        if (!float.IsFinite(effectAgeSec) || effectAgeSec < 0.0f || effectAgeSec >= 4.5f)
        {
            return 0.0f;
        }

        float fireDecay = 1.0f - SmoothStep01(0.45f, 4.5f, effectAgeSec);
        return ComputeSmokeUnderGlow(sunElevationDeg, fireDecay, puffNormAge);
    }

    private static float SmoothStep01(float edge0, float edge1, float x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0f : 0.0f;
        }

        float t = Math.Clamp((x - edge0) / (edge1 - edge0), 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }

    private static float WrapUnit(float v)
    {
        if (!float.IsFinite(v))
        {
            return 0.0f;
        }

        float f = v - MathF.Floor(v);
        return f < 0.0f ? f + 1.0f : f;
    }

    private static float WrapTimeSec(double timeSec)
    {
        if (!double.IsFinite(timeSec))
        {
            return 0.0f;
        }

        double wrapped = timeSec % 1000.0;
        if (wrapped < 0.0)
        {
            wrapped += 1000.0;
        }

        return (float)wrapped;
    }
}
