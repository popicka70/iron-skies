using System;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Coarse impact surface classification used to route ballistic strikes into
/// ground soil, ocean/river water, or target armor visual families.
/// </summary>
public enum BallisticImpactSurface : byte
{
    Ground = 0,
    Water = 1,
    Armor = 2,
}

/// <summary>
/// Visual impact family encoded into <c>ballistic_impact_fx.gdshader</c> via
/// <c>INSTANCE_CUSTOM.g</c>.
/// </summary>
public enum BallisticImpactVisualKind : byte
{
    GroundDirt = 0,
    GroundHeBurst = 1,
    WaterColumn = 2,
    ArmorSparks = 3,
}

/// <summary>
/// Evaluated per-frame visual envelope for one ballistic projectile impact (value type, 0 B
/// heap allocations). When <see cref="Active"/> is <c>false</c>, all intensities, opacities,
/// and radii are strictly <c>0.0f</c>.
/// </summary>
public readonly record struct BallisticImpactSample(
    BallisticImpactVisualKind Kind,
    float AgeSeconds,
    float DurationSeconds,
    float NormalizedAge,
    float PlumeWidthMeters,
    float PlumeHeightMeters,
    float PlumeRiseMeters,
    float PlumeOpacity,
    float FlashIntensity,
    float FlashRadiusMeters,
    float RingRadiusMeters,
    float RingOpacity,
    float SparkIntensity,
    float SparkRadiusMeters,
    float NightVisibilityBoost,
    bool Active)
{
    public static readonly BallisticImpactSample Inactive = new(
        Kind: BallisticImpactVisualKind.GroundDirt,
        AgeSeconds: 0.0f,
        DurationSeconds: 0.0f,
        NormalizedAge: 1.0f,
        PlumeWidthMeters: 0.0f,
        PlumeHeightMeters: 0.0f,
        PlumeRiseMeters: 0.0f,
        PlumeOpacity: 0.0f,
        FlashIntensity: 0.0f,
        FlashRadiusMeters: 0.0f,
        RingRadiusMeters: 0.0f,
        RingOpacity: 0.0f,
        SparkIntensity: 0.0f,
        SparkRadiusMeters: 0.0f,
        NightVisibilityBoost: 1.0f,
        Active: false);
}

/// <summary>
/// Deterministic showcase impact descriptor used only when <c>--demo-strafe-impacts</c>
/// is explicitly passed for visual verification screenshots.
/// </summary>
public readonly record struct DemoStrafeImpactSpec(
    float ForwardMeters,
    float LateralMeters,
    float VerticalOffsetMeters,
    float AgeSeconds,
    float CaliberMm,
    bool Explosive,
    BallisticImpactVisualKind Kind,
    float Seed);

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation visual model for fixed cannon/MG and
/// defensive gunner ballistic impacts across soil/ground, ocean/river water, and target
/// armor/airframes.
///
/// <para>Visual-only: never alters projectile flight, hit detection, or damage.</para>
/// </summary>
public static class BallisticImpactFxModel
{
    public const float MinCaliberMm = 5.0f;
    public const float MaxCaliberMm = 50.0f;
    public const float DefaultCaliberMm = 7.7f;
    public const float HeCannonCaliberThresholdMm = 19.0f;
    public const float DefaultMiddaySunElevationDeg = 35.0f;

    /// <summary>
    /// Sanitizes an arbitrary projectile caliber (mm) to a finite bounded range.
    /// Non-finite or non-positive values fall back to <c>7.7 mm</c> (.303 / MG 17).
    /// </summary>
    public static float SanitizeCaliberMm(double caliberMm)
    {
        if (!double.IsFinite(caliberMm) || caliberMm <= 0.0)
        {
            return DefaultCaliberMm;
        }

        return Math.Clamp((float)caliberMm, MinCaliberMm, MaxCaliberMm);
    }

    /// <summary>
    /// Smooth monotonic scale multiplier derived from caliber (mm) and HE flag:
    /// <c>7.7 mm</c> ≈ <c>0.78</c>, <c>12.7 mm</c> ≈ <c>1.00</c>,
    /// <c>20 mm HE</c> ≈ <c>1.68</c>, <c>30 mm HE</c> ≈ <c>2.28</c>.
    /// </summary>
    public static float ComputeCaliberScale(float caliberMm, bool explosive)
    {
        float cal = SanitizeCaliberMm(caliberMm);
        float baseScale = MathF.Pow(cal / 12.7f, 0.56f);
        float heMult = explosive ? 1.30f : 1.00f;
        return Math.Clamp(baseScale * heMult, 0.60f, 3.00f);
    }

    /// <summary>
    /// Classifies the impact surface from simulation hit kind and terrain water query.
    /// Target hits always resolve to <see cref="BallisticImpactSurface.Armor"/> even when
    /// flying over water.
    /// </summary>
    public static BallisticImpactSurface ClassifySurface(
        ProjectileImpactKind hitKind,
        bool isWaterSurface)
    {
        if (hitKind == ProjectileImpactKind.Target)
        {
            return BallisticImpactSurface.Armor;
        }

        return isWaterSurface
            ? BallisticImpactSurface.Water
            : BallisticImpactSurface.Ground;
    }

    /// <summary>
    /// Classifies an observational simulation impact into one of the four visual impact
    /// families: MG ground dirt kick-up, HE cannon ground burst, water-column splash,
    /// or target/armor spark burst.
    /// </summary>
    public static BallisticImpactVisualKind ClassifyImpact(
        ProjectileImpactKind hitKind,
        bool isWaterSurface,
        double caliberMm,
        bool explosive)
    {
        if (hitKind == ProjectileImpactKind.Airburst)
        {
            return BallisticImpactVisualKind.GroundHeBurst;
        }

        BallisticImpactSurface surface = ClassifySurface(hitKind, isWaterSurface);
        return ClassifyImpact(surface, SanitizeCaliberMm(caliberMm), explosive);
    }

    /// <summary>
    /// Classifies a surface + caliber + HE flag into a visual impact family.
    /// </summary>
    public static BallisticImpactVisualKind ClassifyImpact(
        BallisticImpactSurface surface,
        float caliberMm,
        bool explosive)
    {
        if (surface == BallisticImpactSurface.Armor)
        {
            return BallisticImpactVisualKind.ArmorSparks;
        }

        if (surface == BallisticImpactSurface.Water)
        {
            return BallisticImpactVisualKind.WaterColumn;
        }

        float cal = SanitizeCaliberMm(caliberMm);
        return (explosive || cal >= HeCannonCaliberThresholdMm)
            ? BallisticImpactVisualKind.GroundHeBurst
            : BallisticImpactVisualKind.GroundDirt;
    }

    /// <summary>
    /// Computes total active lifetime (seconds) for an impact of <paramref name="kind"/>,
    /// scaled by caliber, HE flag, and deterministic per-impact variation seed.
    /// </summary>
    public static float ComputeDurationSeconds(
        BallisticImpactVisualKind kind,
        float caliberMm,
        bool explosive,
        float seed = 0.5f)
    {
        float cal = SanitizeCaliberMm(caliberMm);
        float calT = Math.Clamp((cal - DefaultCaliberMm) / (30.0f - DefaultCaliberMm), 0.0f, 1.0f);
        float s = SanitizeUnit(seed, 0.5f);
        float jitter = (s - 0.5f) * 0.24f;
        float heBonus = explosive ? 0.22f : 0.0f;

        return kind switch
        {
            BallisticImpactVisualKind.GroundDirt =>
                Math.Clamp(1.38f + 0.52f * calT + jitter, 1.05f, 2.20f),
            BallisticImpactVisualKind.GroundHeBurst =>
                Math.Clamp(2.45f + 0.85f * calT + heBonus + jitter * 1.4f, 2.00f, 3.85f),
            BallisticImpactVisualKind.WaterColumn =>
                Math.Clamp(2.10f + 1.15f * calT + heBonus * 0.9f + jitter * 1.3f, 1.75f, 3.90f),
            BallisticImpactVisualKind.ArmorSparks =>
                Math.Clamp(0.62f + 0.34f * calT + heBonus * 0.65f + jitter * 0.45f, 0.48f, 1.35f),
            _ => 1.40f,
        };
    }

    /// <summary>
    /// Computes the dusk/night visibility boost for incandescent impact cores and armor
    /// sparks. Strictly <c>1.0f</c> at midday (<paramref name="sunElevationDeg"/>
    /// <c>&gt;= +5°</c> or non-finite) and for non-emissive dirt/water splashes.
    /// </summary>
    public static float ComputeNightVisibilityBoost(
        BallisticImpactVisualKind kind,
        float sunElevationDeg)
    {
        float night = CombatLightingModel.ComputeNightFactor(sunElevationDeg);
        if (night <= 0.0f)
        {
            return 1.0f;
        }

        return kind switch
        {
            BallisticImpactVisualKind.ArmorSparks => 1.0f + 0.85f * night,
            BallisticImpactVisualKind.GroundHeBurst => 1.0f + 0.55f * night,
            _ => 1.0f,
        };
    }

    /// <summary>
    /// Advances an impact's age by <paramref name="deltaSeconds"/> with full non-finite
    /// sanitization and reports whether the impact remains active.
    /// </summary>
    public static float AdvanceAge(
        float ageSeconds,
        float deltaSeconds,
        float durationSeconds,
        out bool active)
    {
        if (!float.IsFinite(ageSeconds) || !float.IsFinite(durationSeconds) || durationSeconds <= 0.0f)
        {
            active = false;
            return 0.0f;
        }

        float dt = float.IsFinite(deltaSeconds) && deltaSeconds > 0.0f
            ? Math.Min(deltaSeconds, 0.25f)
            : 0.0f;

        float next = ageSeconds + dt;
        if (next < 0.0f || next >= durationSeconds)
        {
            active = false;
            return durationSeconds;
        }

        active = true;
        return next;
    }

    /// <summary>
    /// Deterministic [0, 1] per-impact variation hash from world coordinates and sequence.
    /// Zero heap allocations.
    /// </summary>
    public static float HashSeed(double x, double y, double z, long sequence)
    {
        unchecked
        {
            ulong h = 0x9E3779B97F4A7C15UL ^ (ulong)sequence;
            long qx = double.IsFinite(x) ? (long)Math.Round(x * 10.0) : 0L;
            long qy = double.IsFinite(y) ? (long)Math.Round(y * 10.0) : 0L;
            long qz = double.IsFinite(z) ? (long)Math.Round(z * 10.0) : 0L;
            h = Mix64(h ^ (ulong)qx);
            h = Mix64(h ^ (ulong)qy);
            h = Mix64(h ^ (ulong)qz);
            return (float)((h & 0xFFFFFFUL) / (double)0x1000000UL);
        }
    }

    /// <summary>
    /// Evaluates the complete visual envelope for a single ballistic impact at
    /// <paramref name="ageSeconds"/>. Returns <see cref="BallisticImpactSample.Inactive"/>
    /// (with <c>Active == false</c>) whenever age is negative, non-finite, or
    /// <c>&gt;= DurationSeconds</c>.
    /// </summary>
    public static BallisticImpactSample Evaluate(
        BallisticImpactVisualKind kind,
        float ageSeconds,
        float caliberMm,
        bool explosive,
        float sunElevationDeg = DefaultMiddaySunElevationDeg,
        float seed = 0.5f)
    {
        if (!float.IsFinite(ageSeconds) || ageSeconds < 0.0f)
        {
            return BallisticImpactSample.Inactive;
        }

        float cal = SanitizeCaliberMm(caliberMm);
        float s = SanitizeUnit(seed, 0.5f);
        float sunElev = float.IsFinite(sunElevationDeg) ? sunElevationDeg : DefaultMiddaySunElevationDeg;
        float duration = ComputeDurationSeconds(kind, cal, explosive, s);

        if (ageSeconds >= duration)
        {
            return new BallisticImpactSample(
                Kind: kind,
                AgeSeconds: duration,
                DurationSeconds: duration,
                NormalizedAge: 1.0f,
                PlumeWidthMeters: 0.0f,
                PlumeHeightMeters: 0.0f,
                PlumeRiseMeters: 0.0f,
                PlumeOpacity: 0.0f,
                FlashIntensity: 0.0f,
                FlashRadiusMeters: 0.0f,
                RingRadiusMeters: 0.0f,
                RingOpacity: 0.0f,
                SparkIntensity: 0.0f,
                SparkRadiusMeters: 0.0f,
                NightVisibilityBoost: ComputeNightVisibilityBoost(kind, sunElev),
                Active: false);
        }

        float u = Math.Clamp(ageSeconds / duration, 0.0f, 1.0f);
        float calScale = ComputeCaliberScale(cal, explosive);
        float nightBoost = ComputeNightVisibilityBoost(kind, sunElev);
        float sizeVar = 0.88f + 0.24f * s;

        switch (kind)
        {
            case BallisticImpactVisualKind.GroundDirt:
            {
                float riseCurve = MathF.Pow(1.0f - MathF.Exp(-u * 6.8f), 0.80f);
                float height = (4.1f + 2.55f * calScale) * sizeVar * (0.30f + 0.76f * riseCurve);
                float width = (2.15f + 1.30f * calScale) * sizeVar * (0.45f + 1.15f * MathF.Pow(u, 0.58f));
                float rise = (0.45f + 0.45f * calScale) * u;
                float fadeIn = SmoothStep(0.0f, 0.04f, u);
                float fadeOut = 1.0f - SmoothStep(0.32f, 1.0f, u);
                float opacity = Math.Clamp(fadeIn * fadeOut * (0.84f + 0.08f * calScale), 0.0f, 0.94f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: width,
                    PlumeHeightMeters: height,
                    PlumeRiseMeters: rise,
                    PlumeOpacity: opacity,
                    FlashIntensity: 0.0f,
                    FlashRadiusMeters: 0.0f,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: 0.0f,
                    SparkRadiusMeters: 0.0f,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.GroundHeBurst:
            {
                float riseCurve = 1.0f - MathF.Exp(-u * 5.4f);
                float height = (6.6f + 3.85f * calScale) * sizeVar * (0.30f + 0.80f * riseCurve);
                float width = (3.40f + 2.15f * calScale) * sizeVar * (0.42f + 1.08f * MathF.Pow(u, 0.54f));
                float rise = (1.15f + 0.80f * calScale) * MathF.Pow(u, 0.80f);
                float fadeIn = SmoothStep(0.0f, 0.025f, u);
                float fadeOut = 1.0f - SmoothStep(0.38f, 1.0f, u);
                float opacity = Math.Clamp(fadeIn * fadeOut * 0.95f, 0.0f, 0.96f);

                float flashDur = 0.21f + 0.055f * Math.Clamp(calScale - 1.0f, 0.0f, 1.5f);
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < flashDur)
                {
                    float ft = Math.Clamp(ageSeconds / flashDur, 0.0f, 1.0f);
                    float flashRise = SmoothStep(0.0f, 0.014f, ageSeconds + 0.008f);
                    float flashDecay = 1.0f - SmoothStep(0.08f, 1.0f, ft);
                    flashIntensity = Math.Clamp(flashRise * flashDecay, 0.0f, 1.0f);
                    flashRadius = (2.85f + 1.65f * calScale) * sizeVar * (0.56f + 0.60f * MathF.Sqrt(ft));
                }

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: width,
                    PlumeHeightMeters: height,
                    PlumeRiseMeters: rise,
                    PlumeOpacity: opacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: 0.0f,
                    SparkRadiusMeters: 0.0f,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.WaterColumn:
            {
                float jetRise = SmoothStep(0.0f, 0.24f, u);
                float jetCollapse = 1.0f - 0.34f * SmoothStep(0.42f, 1.0f, u);
                float peakHeight = (5.4f + 5.2f * calScale) * sizeVar;
                float height = peakHeight * (0.26f + 0.74f * jetRise) * jetCollapse;
                float width = (1.75f + 1.25f * calScale) * sizeVar * (0.50f + 0.72f * MathF.Pow(u, 0.52f));
                float fadeIn = SmoothStep(0.0f, 0.032f, u);
                float fadeOut = 1.0f - SmoothStep(0.40f, 1.0f, u);
                float opacity = Math.Clamp(fadeIn * fadeOut * 0.93f, 0.0f, 0.94f);

                float ringStart = (1.65f + 1.15f * calScale) * sizeVar;
                float ringEnd = (5.40f + 3.95f * calScale) * sizeVar;
                float ringRadius = Lerp(ringStart, ringEnd, MathF.Pow(u, 0.60f));
                float ringOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.035f, u) * (1.0f - SmoothStep(0.28f, 1.0f, u)) * 0.90f,
                    0.0f,
                    0.92f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: width,
                    PlumeHeightMeters: height,
                    PlumeRiseMeters: 0.0f,
                    PlumeOpacity: opacity,
                    FlashIntensity: 0.0f,
                    FlashRadiusMeters: 0.0f,
                    RingRadiusMeters: ringRadius,
                    RingOpacity: ringOpacity,
                    SparkIntensity: 0.0f,
                    SparkRadiusMeters: 0.0f,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.ArmorSparks:
            {
                float sparkDur = 0.28f + 0.085f * calScale;
                float sparkIntensity = 0.0f;
                float sparkRadius = 0.0f;
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < sparkDur)
                {
                    float st = Math.Clamp(ageSeconds / sparkDur, 0.0f, 1.0f);
                    float sparkRise = SmoothStep(0.0f, 0.010f, ageSeconds + 0.008f);
                    float sparkDecay = 1.0f - SmoothStep(0.10f, 1.0f, st);
                    sparkIntensity = Math.Clamp(sparkRise * sparkDecay, 0.0f, 1.0f);
                    sparkRadius = (1.05f + 0.68f * calScale) * sizeVar * (0.42f + 0.72f * MathF.Pow(st, 0.44f));
                    flashIntensity = Math.Clamp(sparkIntensity * (explosive ? 0.96f : 0.68f), 0.0f, 1.0f);
                    flashRadius = (0.65f + 0.48f * calScale) * sizeVar * (0.58f + 0.42f * (1.0f - st));
                }

                float smokeDiam = (1.10f + 0.82f * calScale) * sizeVar * (0.48f + 0.92f * MathF.Pow(u, 0.52f));
                float smokeRise = (0.45f + 0.35f * calScale) * u;
                float smokeOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.055f, u) * (1.0f - SmoothStep(0.30f, 1.0f, u)) * (explosive ? 0.86f : 0.70f),
                    0.0f,
                    0.88f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: smokeDiam,
                    PlumeHeightMeters: smokeDiam,
                    PlumeRiseMeters: smokeRise,
                    PlumeOpacity: smokeOpacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: sparkIntensity,
                    SparkRadiusMeters: sparkRadius,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            default:
                return BallisticImpactSample.Inactive;
        }
    }

    /// <summary>
    /// Writes a deterministic showcase pattern for <c>--demo-strafe-impacts &lt;mode&gt;</c>
    /// into caller-provided <paramref name="destination"/> (zero heap allocations).
    /// Returns the number of descriptors written (0 for unknown or idle modes).
    /// </summary>
    public static int FillDemoPattern(string? mode, Span<DemoStrafeImpactSpec> destination)
    {
        if (string.IsNullOrWhiteSpace(mode) || destination.Length == 0)
        {
            return 0;
        }

        if (string.Equals(mode, "ground", StringComparison.OrdinalIgnoreCase))
        {
            int n = Math.Min(destination.Length, 14);
            // Walking strafing salvo: brisk MG dirt kick-ups interleaved with 20 mm HE flash & earth plumes.
            ReadOnlySpan<DemoStrafeImpactSpec> pattern =
            [
                new(46f,  -6.5f, 0f, 0.032f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.17f),
                new(53f,  -1.8f, 0f, 0.140f, 12.7f, false, BallisticImpactVisualKind.GroundDirt,    0.63f),
                new(60f,   4.8f, 0f, 0.048f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.42f),
                new(67f,  -8.2f, 0f, 0.240f,  7.7f, false, BallisticImpactVisualKind.GroundDirt,    0.81f),
                new(74f,   1.2f, 0f, 0.195f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.29f),
                new(82f,   7.5f, 0f, 0.290f, 12.7f, false, BallisticImpactVisualKind.GroundDirt,    0.55f),
                new(90f,  -4.5f, 0f, 0.360f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.74f),
                new(98f,   3.0f, 0f, 0.440f,  7.7f, false, BallisticImpactVisualKind.GroundDirt,    0.11f),
                new(106f, -9.0f, 0f, 0.520f, 12.7f, false, BallisticImpactVisualKind.GroundDirt,    0.92f),
                new(112f,  6.8f, 0f, 0.042f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.36f),
                new(122f, -2.0f, 0f, 0.680f, 12.7f, false, BallisticImpactVisualKind.GroundDirt,    0.47f),
                new(130f,  4.2f, 0f, 0.790f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.68f),
                new(140f, -5.2f, 0f, 0.920f, 12.7f, false, BallisticImpactVisualKind.GroundDirt,    0.23f),
                new(148f,  1.6f, 0f, 1.060f, 20.0f, true,  BallisticImpactVisualKind.GroundHeBurst, 0.85f),
            ];
            pattern.Slice(0, n).CopyTo(destination);
            return n;
        }

        if (string.Equals(mode, "water", StringComparison.OrdinalIgnoreCase))
        {
            int n = Math.Min(destination.Length, 12);
            // Channel strafing salvo: tall crisp white ballistic water columns + concentric foam splash rings.
            ReadOnlySpan<DemoStrafeImpactSpec> pattern =
            [
                new(64f,  -7.5f, 0f, 0.16f, 12.7f, false, BallisticImpactVisualKind.WaterColumn, 0.19f),
                new(74f,   1.8f, 0f, 0.24f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.52f),
                new(82f,  -3.2f, 0f, 0.36f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.83f),
                new(92f,   6.4f, 0f, 0.31f, 12.7f, false, BallisticImpactVisualKind.WaterColumn, 0.34f),
                new(102f, -5.8f, 0f, 0.48f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.67f),
                new(112f,  0.5f, 0f, 0.58f, 12.7f, false, BallisticImpactVisualKind.WaterColumn, 0.12f),
                new(122f,  8.2f, 0f, 0.66f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.45f),
                new(132f, -2.4f, 0f, 0.78f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.91f),
                new(144f,  4.1f, 0f, 0.92f, 12.7f, false, BallisticImpactVisualKind.WaterColumn, 0.28f),
                new(156f, -6.1f, 0f, 1.08f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.73f),
                new(168f,  2.6f, 0f, 1.24f, 12.7f, false, BallisticImpactVisualKind.WaterColumn, 0.59f),
                new(180f, -1.0f, 0f, 1.40f, 20.0f, true,  BallisticImpactVisualKind.WaterColumn, 0.41f),
            ];
            pattern.Slice(0, n).CopyTo(destination);
            return n;
        }

        if (string.Equals(mode, "armor", StringComparison.OrdinalIgnoreCase))
        {
            int n = Math.Min(destination.Length, 6);
            // Tight cannon & MG armor hits clustered across a target airframe/vehicle hull:
            // fresh incandescent white-amber spark bursts paired with brief metallic smoke puffs.
            ReadOnlySpan<DemoStrafeImpactSpec> pattern =
            [
                new( 2.1f, -0.45f,  0.10f, 0.024f, 20.0f, true,  BallisticImpactVisualKind.ArmorSparks, 0.18f),
                new( 0.4f,  2.35f,  0.08f, 0.045f, 20.0f, true,  BallisticImpactVisualKind.ArmorSparks, 0.62f),
                new(-0.3f, -2.55f,  0.05f, 0.078f, 12.7f, false, BallisticImpactVisualKind.ArmorSparks, 0.39f),
                new(-1.5f,  0.35f,  0.28f, 0.210f, 20.0f, true,  BallisticImpactVisualKind.ArmorSparks, 0.51f),
                new( 0.1f,  3.50f, -0.05f, 0.310f, 12.7f, false, BallisticImpactVisualKind.ArmorSparks, 0.27f),
                new(-2.8f, -0.20f,  0.30f, 0.420f, 20.0f, true,  BallisticImpactVisualKind.ArmorSparks, 0.76f),
            ];
            pattern.Slice(0, n).CopyTo(destination);
            return n;
        }

        return 0;
    }

    private static ulong Mix64(ulong z)
    {
        unchecked
        {
            z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9UL;
            z = (z ^ (z >> 27)) * 0x94D049BB133111EBUL;
            return z ^ (z >> 31);
        }
    }

    private static float SanitizeUnit(float value, float fallback)
    {
        if (!float.IsFinite(value))
        {
            return fallback;
        }

        return Math.Clamp(value, 0.0f, 1.0f);
    }

    private static float Lerp(float a, float b, float t) =>
        a + (b - a) * Math.Clamp(t, 0.0f, 1.0f);

    private static float SmoothStep(float edge0, float edge1, float x)
    {
        float denom = MathF.Max(edge1 - edge0, 1e-6f);
        float t = Math.Clamp((x - edge0) / denom, 0.0f, 1.0f);
        return t * t * (3.0f - 2.0f * t);
    }
}
