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
/// Visual impact family routed into <c>ballistic_impact_fx.gdshader</c> (ADR-0045 Pillar C / Spec 0093).
/// </summary>
public enum BallisticImpactVisualKind : byte
{
    GroundDirt = 0,
    GroundHeBurst = 1,
    WaterColumn = 2,
    ArmorSparks = 3,

    /// <summary>Incendiary (I / API / API-T: De Wilde / M23 / B-Patrone): bright white-blue/amber flash + crisp white tuft.</summary>
    IncendiaryFlash = 4,

    /// <summary>13/15/20 mm HE / HEI / SAPI airframe detonation: orange-yellow flash core + dark explosive smoke burst.</summary>
    ArmorHeBurst = 5,

    /// <summary>20/30 mm Minengeschoss airframe detonation: high-energy orange-white flash + 2.8–4.0 m dark blast cloud.</summary>
    MinengeschossBlast = 6,

    /// <summary>Zerleger mid-air self-destruct: spherical grey-white cottony smoke puff (1.2–2.2 m) + millisecond flash.</summary>
    AirburstPuff = 7,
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
/// defensive gunner ballistic impacts across soil/ground, ocean/river water, target armor,
/// incendiary hits, HE/Minengeschoss airframe blasts, and mid-air Zerleger airbursts
/// (ADR-0045 Pillars C &amp; D, Spec 0093).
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
    /// Legacy 4-argument classifier kept for existing callers/tests, with <see cref="ProjectileImpactKind.Airburst"/>
    /// fixed to route to <see cref="BallisticImpactVisualKind.AirburstPuff"/> (never ground dirt!).
    /// </summary>
    public static BallisticImpactVisualKind ClassifyImpact(
        ProjectileImpactKind hitKind,
        bool isWaterSurface,
        double caliberMm,
        bool explosive)
    {
        if (hitKind == ProjectileImpactKind.Airburst)
        {
            return BallisticImpactVisualKind.AirburstPuff;
        }

        BallisticImpactSurface surface = ClassifySurface(hitKind, isWaterSurface);
        return ClassifyImpact(surface, SanitizeCaliberMm(caliberMm), explosive);
    }

    /// <summary>
    /// Classifies a surface + caliber + HE flag into a legacy visual impact family.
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
    /// Classifies a Spec 0092 payload-typed <see cref="ProjectileImpactEvent"/> into the five
    /// distinct payload visual modes (AP/Ball, Incendiary, HE/HEI/SAPI, Minengeschoss, Zerleger Airburst)
    /// across airframe, ground, and water impacts (Spec 0093 Step 3).
    /// </summary>
    public static BallisticImpactVisualKind ClassifyImpact(
        in ProjectileImpactEvent evt,
        bool isWaterSurface) =>
        ClassifyPayloadImpact(
            evt.Kind,
            isWaterSurface,
            evt.CaliberMm,
            evt.Explosive,
            evt.RoundKind,
            evt.Incendiary,
            evt.ExplosiveMassKg);

    /// <summary>
    /// Pure payload-typed impact classifier:
    /// <list type="bullet">
    ///   <item><see cref="ProjectileImpactKind.Airburst"/> always routes to <see cref="BallisticImpactVisualKind.AirburstPuff"/>.</item>
    ///   <item>Water hits route to <see cref="BallisticImpactVisualKind.WaterColumn"/>.</item>
    ///   <item>Airframe/Target hits separate AP/Ball (<see cref="BallisticImpactVisualKind.ArmorSparks"/>),
    ///     Incendiary/API (<see cref="BallisticImpactVisualKind.IncendiaryFlash"/>),
    ///     HE/HEI/SAPI (<see cref="BallisticImpactVisualKind.ArmorHeBurst"/>), and
    ///     Minengeschoss (<see cref="BallisticImpactVisualKind.MinengeschossBlast"/>).</item>
    ///   <item>Ground hits separate non-explosive AP/Ball/APCR (<see cref="BallisticImpactVisualKind.GroundDirt"/> — even
    ///     for 20 mm AP-T and 30 mm APCR!), Incendiary (<see cref="BallisticImpactVisualKind.IncendiaryFlash"/> for pure I
    ///     or <see cref="BallisticImpactVisualKind.GroundDirt"/> with incendiary accent), and explosive HE/HEI/SAPI/Minengeschoss
    ///     (<see cref="BallisticImpactVisualKind.GroundHeBurst"/> — including 13/15 mm HEI-T!).</item>
    /// </list>
    /// </summary>
    public static BallisticImpactVisualKind ClassifyPayloadImpact(
        ProjectileImpactKind hitKind,
        bool isWaterSurface,
        double caliberMm,
        bool explosive,
        AmmunitionKind ammoKind,
        bool incendiary,
        double explosiveMassKg)
    {
        if (hitKind == ProjectileImpactKind.Airburst)
        {
            return BallisticImpactVisualKind.AirburstPuff;
        }

        float cal = SanitizeCaliberMm(caliberMm);
        bool hasExplosiveFiller = explosive
            || (double.IsFinite(explosiveMassKg) && explosiveMassKg > 1e-4)
            || ammoKind == AmmunitionKind.HighExplosive
            || ammoKind == AmmunitionKind.HighExplosiveIncendiary
            || ammoKind == AmmunitionKind.Minengeschoss
            || ammoKind == AmmunitionKind.SemiArmorPiercingIncendiary;

        bool isMinengeschoss = ammoKind == AmmunitionKind.Minengeschoss
            || (hasExplosiveFiller && cal >= 28.0f && explosiveMassKg >= 0.040);

        bool isIncendiaryPayload = incendiary
            || ammoKind == AmmunitionKind.Incendiary
            || ammoKind == AmmunitionKind.ArmorPiercingIncendiary;

        if (hitKind == ProjectileImpactKind.Target)
        {
            if (isMinengeschoss)
            {
                return BallisticImpactVisualKind.MinengeschossBlast;
            }

            if (hasExplosiveFiller)
            {
                return BallisticImpactVisualKind.ArmorHeBurst;
            }

            if (isIncendiaryPayload)
            {
                return BallisticImpactVisualKind.IncendiaryFlash;
            }

            return BallisticImpactVisualKind.ArmorSparks;
        }

        if (isWaterSurface)
        {
            return BallisticImpactVisualKind.WaterColumn;
        }

        // Ground impact: payload-driven (20 mm AP-T / 30 mm APCR stay GroundDirt; 13/15 mm HEI-T become GroundHeBurst).
        if (hasExplosiveFiller)
        {
            return BallisticImpactVisualKind.GroundHeBurst;
        }

        return BallisticImpactVisualKind.GroundDirt;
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
                Math.Clamp(0.54f + 0.28f * calT + jitter * 0.35f, 0.40f, 1.10f),
            BallisticImpactVisualKind.IncendiaryFlash =>
                Math.Clamp(0.42f + 0.26f * calT + jitter * 0.25f, 0.34f, 0.85f),
            BallisticImpactVisualKind.ArmorHeBurst =>
                Math.Clamp(1.15f + 0.55f * calT + heBonus * 0.6f + jitter * 0.55f, 0.90f, 2.15f),
            BallisticImpactVisualKind.MinengeschossBlast =>
                Math.Clamp(1.85f + 0.85f * calT + jitter * 0.70f, 1.50f, 3.10f),
            BallisticImpactVisualKind.AirburstPuff =>
                Math.Clamp(1.75f + 0.80f * calT + jitter * 0.75f, 1.35f, 2.95f),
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
            BallisticImpactVisualKind.IncendiaryFlash => 1.0f + 0.95f * night,
            BallisticImpactVisualKind.ArmorHeBurst => 1.0f + 0.75f * night,
            BallisticImpactVisualKind.MinengeschossBlast => 1.0f + 0.80f * night,
            BallisticImpactVisualKind.GroundHeBurst => 1.0f + 0.55f * night,
            BallisticImpactVisualKind.AirburstPuff => 1.0f + 0.65f * night,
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
        float calT = Math.Clamp((cal - DefaultCaliberMm) / (30.0f - DefaultCaliberMm), 0.0f, 1.0f);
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
                // AP / Ball / APCR: crisp metallic white-yellow sparks + tiny metallic dust; zero HE fireball.
                float sparkDur = 0.24f + 0.08f * calScale;
                float sparkIntensity = 0.0f;
                float sparkRadius = 0.0f;
                if (ageSeconds < sparkDur)
                {
                    float st = Math.Clamp(ageSeconds / sparkDur, 0.0f, 1.0f);
                    float sparkRise = SmoothStep(0.0f, 0.010f, ageSeconds + 0.008f);
                    float sparkDecay = 1.0f - SmoothStep(0.10f, 1.0f, st);
                    sparkIntensity = Math.Clamp(sparkRise * sparkDecay, 0.0f, 1.0f);
                    sparkRadius = (0.70f + 0.55f * calScale) * sizeVar * (0.42f + 0.72f * MathF.Pow(st, 0.44f));
                }

                float smokeDiam = (0.75f + 0.50f * calScale) * sizeVar * (0.45f + 0.85f * MathF.Pow(u, 0.52f));
                float smokeRise = (0.28f + 0.22f * calScale) * u;
                float smokeOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.055f, u) * (1.0f - SmoothStep(0.28f, 1.0f, u)) * 0.56f,
                    0.0f,
                    0.68f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: smokeDiam,
                    PlumeHeightMeters: smokeDiam,
                    PlumeRiseMeters: smokeRise,
                    PlumeOpacity: smokeOpacity,
                    FlashIntensity: 0.0f,
                    FlashRadiusMeters: 0.0f,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: sparkIntensity,
                    SparkRadiusMeters: sparkRadius,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.IncendiaryFlash:
            {
                // Incendiary (De Wilde / M23 / B-Patrone / API): bright white-blue/amber hit flash
                // (0.40-0.90 m diameter, 40-80 ms) + crisp tiny white smoke tuft.
                float flashDur = Lerp(0.045f, 0.080f, calT);
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < flashDur)
                {
                    float ft = Math.Clamp(ageSeconds / flashDur, 0.0f, 1.0f);
                    float decay = (1.0f - ft) * (1.0f - ft);
                    flashIntensity = Math.Clamp(decay * 1.15f, 0.0f, 1.0f);
                    // Radius = 0.20..0.45 m -> diameter 0.40..0.90 m.
                    flashRadius = Lerp(0.22f, 0.45f, calT) * sizeVar * (0.65f + 0.35f * MathF.Sqrt(ft));
                }

                float sparkDur = 0.14f + 0.05f * calT;
                float sparkIntensity = ageSeconds < sparkDur
                    ? Math.Clamp(1.0f - ageSeconds / sparkDur, 0.0f, 1.0f) * 0.72f
                    : 0.0f;
                float sparkRadius = Lerp(0.35f, 0.72f, calT) * sizeVar;

                // Crisp tiny white smoke tuft lingering 0.35-0.80 s.
                float tuftDiam = Lerp(0.55f, 1.15f, calT) * sizeVar * (0.45f + 0.75f * MathF.Pow(u, 0.55f));
                float tuftOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.06f, u) * (1.0f - SmoothStep(0.30f, 1.0f, u)) * 0.78f,
                    0.0f,
                    0.84f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: tuftDiam,
                    PlumeHeightMeters: tuftDiam,
                    PlumeRiseMeters: 0.25f * u,
                    PlumeOpacity: tuftOpacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: sparkIntensity,
                    SparkRadiusMeters: sparkRadius,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.ArmorHeBurst:
            {
                // 13/15/20 mm HE / HEI / SAPI airframe hit: orange-yellow detonation flash (0.9-1.6 m)
                // + dense dark grey-black explosive smoke burst + fragment sparks.
                float flashDur = Lerp(0.075f, 0.145f, calT);
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < flashDur)
                {
                    float ft = Math.Clamp(ageSeconds / flashDur, 0.0f, 1.0f);
                    float flashDecay = 1.0f - SmoothStep(0.06f, 1.0f, ft);
                    flashIntensity = Math.Clamp(flashDecay, 0.0f, 1.0f);
                    flashRadius = Lerp(0.45f, 0.85f, calT) * sizeVar * (0.58f + 0.52f * MathF.Sqrt(ft));
                }

                float sparkDur = 0.24f + 0.08f * calT;
                float sparkIntensity = ageSeconds < sparkDur
                    ? Math.Clamp((1.0f - ageSeconds / sparkDur) * 0.90f, 0.0f, 1.0f)
                    : 0.0f;
                float sparkRadius = Lerp(0.85f, 1.65f, calT) * sizeVar * (0.50f + 0.55f * u);

                float burstDiam = Lerp(1.10f, 2.05f, calT) * sizeVar * (0.45f + 0.78f * MathF.Pow(u, 0.48f));
                float burstOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.04f, u) * (1.0f - SmoothStep(0.32f, 1.0f, u)) * 0.90f,
                    0.0f,
                    0.92f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: burstDiam,
                    PlumeHeightMeters: burstDiam,
                    PlumeRiseMeters: (0.40f + 0.35f * calT) * u,
                    PlumeOpacity: burstOpacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: sparkIntensity,
                    SparkRadiusMeters: sparkRadius,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.MinengeschossBlast:
            {
                // 20/30 mm Minengeschoss: violent orange-white flash + huge 2.8-4.0 m dark blast cloud + debris.
                float flashDur = Lerp(0.12f, 0.20f, calT);
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < flashDur)
                {
                    float ft = Math.Clamp(ageSeconds / flashDur, 0.0f, 1.0f);
                    float flashDecay = 1.0f - SmoothStep(0.08f, 1.0f, ft);
                    flashIntensity = Math.Clamp(flashDecay, 0.0f, 1.0f);
                    flashRadius = Lerp(0.95f, 1.75f, calT) * sizeVar * (0.55f + 0.58f * MathF.Sqrt(ft));
                }

                float sparkDur = 0.34f + 0.10f * calT;
                float sparkIntensity = ageSeconds < sparkDur
                    ? Math.Clamp((1.0f - ageSeconds / sparkDur) * 0.95f, 0.0f, 1.0f)
                    : 0.0f;
                float sparkRadius = Lerp(1.50f, 2.75f, calT) * sizeVar * (0.45f + 0.65f * MathF.Pow(u, 0.5f));

                // 20 mm M-Geschoss ~1.8-2.4 m; 30 mm MK 108/103 ~2.8-4.0 m spherical dark blast cloud.
                float cloudDiam = Lerp(2.00f, 3.65f, calT) * sizeVar * (0.42f + 0.72f * MathF.Pow(u, 0.45f));
                float cloudOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.03f, u) * (1.0f - SmoothStep(0.36f, 1.0f, u)) * 0.94f,
                    0.0f,
                    0.96f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: cloudDiam,
                    PlumeHeightMeters: cloudDiam,
                    PlumeRiseMeters: (0.65f + 0.55f * calT) * u,
                    PlumeOpacity: cloudOpacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: sparkIntensity,
                    SparkRadiusMeters: sparkRadius,
                    NightVisibilityBoost: nightBoost,
                    Active: true);
            }

            case BallisticImpactVisualKind.AirburstPuff:
            {
                // Zerleger mid-air self-destruct: compact spherical grey-white cottony puff (1.2-2.2 m)
                // + brief millisecond flash; PlumeWidthMeters == PlumeHeightMeters (never upright dirt column!).
                float flashDur = 0.040f + 0.020f * calT;
                float flashIntensity = 0.0f;
                float flashRadius = 0.0f;
                if (ageSeconds < flashDur)
                {
                    float ft = Math.Clamp(ageSeconds / flashDur, 0.0f, 1.0f);
                    flashIntensity = Math.Clamp((1.0f - ft) * (1.0f - ft), 0.0f, 1.0f);
                    flashRadius = Lerp(0.38f, 0.72f, calT) * sizeVar * (0.60f + 0.45f * ft);
                }

                float puffDiam = Lerp(1.25f, 2.15f, calT) * sizeVar * (0.50f + 0.62f * MathF.Pow(u, 0.46f));
                float puffOpacity = Math.Clamp(
                    SmoothStep(0.0f, 0.045f, u) * (1.0f - SmoothStep(0.32f, 1.0f, u)) * 0.84f,
                    0.0f,
                    0.88f);

                return new BallisticImpactSample(
                    Kind: kind,
                    AgeSeconds: ageSeconds,
                    DurationSeconds: duration,
                    NormalizedAge: u,
                    PlumeWidthMeters: puffDiam,
                    PlumeHeightMeters: puffDiam,
                    PlumeRiseMeters: 0.18f * u,
                    PlumeOpacity: puffOpacity,
                    FlashIntensity: flashIntensity,
                    FlashRadiusMeters: flashRadius,
                    RingRadiusMeters: 0.0f,
                    RingOpacity: 0.0f,
                    SparkIntensity: 0.0f,
                    SparkRadiusMeters: 0.0f,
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
            ReadOnlySpan<DemoStrafeImpactSpec> pattern =
            [
                new( 2.1f, -0.45f,  0.10f, 0.024f, 30.0f, true,  BallisticImpactVisualKind.MinengeschossBlast, 0.18f),
                new( 0.4f,  2.35f,  0.08f, 0.045f, 20.0f, true,  BallisticImpactVisualKind.ArmorHeBurst,       0.62f),
                new(-0.3f, -2.55f,  0.05f, 0.028f, 12.7f, false, BallisticImpactVisualKind.IncendiaryFlash,    0.39f),
                new(-1.5f,  0.35f,  0.28f, 0.075f, 12.7f, false, BallisticImpactVisualKind.ArmorSparks,        0.51f),
                new( 0.1f,  3.50f, -0.05f, 0.310f, 20.0f, true,  BallisticImpactVisualKind.AirburstPuff,       0.27f),
                new(-2.8f, -0.20f,  0.30f, 0.420f, 20.0f, true,  BallisticImpactVisualKind.ArmorHeBurst,       0.76f),
            ];
            pattern.Slice(0, n).CopyTo(destination);
            return n;
        }

        if (string.Equals(mode, "airburst", StringComparison.OrdinalIgnoreCase))
        {
            int n = Math.Min(destination.Length, 6);
            ReadOnlySpan<DemoStrafeImpactSpec> pattern =
            [
                new(65f,  -8.0f, 6.0f, 0.018f, 20.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.14f),
                new(82f,   4.5f, 9.0f, 0.140f, 20.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.47f),
                new(98f,  -3.2f, 4.0f, 0.320f, 30.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.72f),
                new(115f,  7.0f, 11.0f, 0.560f, 20.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.29f),
                new(132f, -6.5f, 8.0f, 0.850f, 30.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.84f),
                new(150f,  1.5f, 5.0f, 1.150f, 20.0f, true, BallisticImpactVisualKind.AirburstPuff, 0.58f),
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
