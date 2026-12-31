using System;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Evaluated visual sample for one tracer streak and its trailing smoke ribbon at age
/// <c>ageS</c> (value type, 0 B heap allocations, ADR-0045 Pillar D / Spec 0093).
/// </summary>
public readonly record struct TracerVisualSample(
    bool Visible,
    float TailLengthMeters,
    float ThicknessMeters,
    float MinPixels,
    float HdrMultiplier,
    float HaloRadiusMultiplier,
    float Intensity,
    float R,
    float G,
    float B,
    float SmokeOpacity,
    float SmokeWidthMeters,
    float SmokeLengthSeconds);

/// <summary>
/// Pure, engine-free, deterministic pyrotechnic tracer &amp; smoke envelope model
/// (ADR-0021 / ADR-0045 Pillar D / Spec 0093).
///
/// <para>Scales all six visual channels monotonically across bore diameter
/// (<c>7.7 &lt; 12.7 &lt; 15 &lt; 20 &lt; 23 &lt; 30 &lt; 37 mm</c>): world core width,
/// screen-space <c>px_min</c> floor (day &amp; night), HDR emissive multiplier, halo
/// radius multiplier, smoke ribbon width, and smoke ribbon trail duration. Applies
/// <c>nightBoost</c> strictly once on CPU (never double-multiplied in shaders).</para>
/// </summary>
public static class TracerVisualModel
{
    /// <summary>Virtual shutter / retinal persistence exposure (s): ~1/24 s yields sleek, readable daylight cockpit streaks while keeping slow 30 mm MK 108 shorter and heavier.</summary>
    public const float ShutterExposureSeconds = 0.042f;
    public const float MinStreakMeters = 2.6f;
    public const float MaxStreakMeters = 38.0f;

    /// <summary>Distance taper range matching <c>tracer_streak.gdshader</c>: crisp cockpit readability across 0–220 m tapering smoothly to 0.68x at 900 m without sub-pixel collapse.</summary>
    public const float DistanceTaperNearMeters = 220.0f;
    public const float DistanceTaperFarMeters = 900.0f;
    public const float DistanceTaperFarFloor = 0.68f;

    // Monotonic caliber breakpoints grounded in tracer pellet cavity area (~ d_bore^2).
    // 1080p-normalized pixel floors + deep saturated linear RGB keep daylight cockpit tracers
    // sleek, fiery, and unmistakable for live aiming/deflection lead out to 600–900 m against
    // bright sky, pale horizon haze, clouds, and sunlit terrain under MSAA 4x + AgX without
    // turning 20/30 mm rounds into chunky blobs (Spec 0093 / 0132 / 0136).
    private static readonly float[] CaliberAnchorsMm = [7.7f, 12.7f, 15.0f, 20.0f, 23.0f, 30.0f, 37.0f];
    private static readonly float[] WorldWidthAnchorsM = [0.062f, 0.084f, 0.098f, 0.124f, 0.144f, 0.184f, 0.220f];
    private static readonly float[] PxMinDayAnchors = [2.25f, 2.70f, 2.98f, 3.45f, 3.78f, 4.55f, 5.08f];
    private static readonly float[] PxMinNightAnchors = [2.36f, 2.84f, 3.12f, 3.62f, 3.96f, 4.76f, 5.32f];
    private static readonly float[] HdrMultAnchors = [3.60f, 4.25f, 4.60f, 5.15f, 5.55f, 6.20f, 6.75f];
    private static readonly float[] HaloMultAnchors = [1.28f, 1.48f, 1.60f, 1.82f, 1.98f, 2.26f, 2.50f];
    private static readonly float[] SmokeWidthAnchorsM = [0.068f, 0.106f, 0.128f, 0.170f, 0.202f, 0.268f, 0.320f];
    private static readonly float[] SmokeDurationAnchorsS = [0.180f, 0.230f, 0.260f, 0.300f, 0.330f, 0.380f, 0.420f];

    public static TracerVisualSample Evaluate(
        TracerColorKind color,
        double ageS,
        double ignitionDelayS,
        double burnDurationS,
        double speedMs,
        float nightBoost = 1.0f,
        double caliberMm = 12.7)
    {
        if (color == TracerColorKind.None || !double.IsFinite(ageS) || ageS < ignitionDelayS)
        {
            return default;
        }

        double effectiveBurn = double.IsFinite(burnDurationS) && burnDurationS > 0.05 ? burnDurationS : 1.4;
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

        // Smooth pyrotechnic ignition ramp (18 ms).
        float igniteRamp = burnAge < 0.018
            ? (float)(burnAge / 0.018)
            : 1.0f;

        float cal = double.IsFinite(caliberMm) && caliberMm > 0.0
            ? Math.Clamp((float)caliberMm, 5.0f, 50.0f)
            : 12.7f;

        // Derive normalized night factor [0..1] from single-entry nightBoost [1.0..1.65+].
        float safeBoost = float.IsFinite(nightBoost) ? MathF.Max(1.0f, nightBoost) : 1.0f;
        float nightFactor = Math.Clamp((safeBoost - 1.0f) / 0.65f, 0.0f, 1.0f);

        float worldWidth = SampleCaliberCurve(cal, WorldWidthAnchorsM);
        float pxMinDay = SampleCaliberCurve(cal, PxMinDayAnchors);
        float pxMinNight = SampleCaliberCurve(cal, PxMinNightAnchors);
        float hdrMult = SampleCaliberCurve(cal, HdrMultAnchors);
        float haloMult = SampleCaliberCurve(cal, HaloMultAnchors);
        float smokeWidth = SampleCaliberCurve(cal, SmokeWidthAnchorsM);
        float smokeLenSec = SampleCaliberCurve(cal, SmokeDurationAnchorsS);

        // Special pyrotechnic chemistry overrides (USAAF M21 Headlight, LW Glimmspur, RAF Dim-Red).
        if (color == TracerColorKind.RedHeadlight)
        {
            worldWidth = MathF.Max(worldWidth, 0.108f);
            pxMinDay = MathF.Max(pxMinDay, 3.30f);
            pxMinNight = MathF.Max(pxMinNight, 3.48f);
            hdrMult = MathF.Max(hdrMult, 5.15f);
            haloMult = MathF.Max(haloMult, 1.95f);
            smokeWidth = MathF.Max(smokeWidth, 0.136f);
        }
        else if (color == TracerColorKind.DimGlimmspur)
        {
            // Deliberately muted smoldering night-fighter glow tracer (0.35x HDR, zero cockpit glare).
            float calRatio = Math.Clamp(cal / 20.0f, 0.7f, 1.35f);
            worldWidth = 0.055f * calRatio;
            pxMinDay = 0.95f * MathF.Sqrt(calRatio);
            pxMinNight = 1.15f * MathF.Sqrt(calRatio);
            hdrMult = 0.35f * MathF.Sqrt(calRatio);
            haloMult = 0.75f;
            smokeWidth = 0.060f * calRatio;
            smokeLenSec = 0.070f;
        }
        else if (color == TracerColorKind.DimRed)
        {
            // RAF Bomber Command G Mk Vz dark-ignition night tracer.
            hdrMult *= 0.58f;
            haloMult *= 0.85f;
            smokeWidth *= 0.78f;
        }

        float minPixels = pxMinDay + (pxMinNight - pxMinDay) * nightFactor;

        // Authentic national pyrotechnic linear RGB palettes (ADR-0045 Pillar D / research §3.2).
        // Ultra-pure primaries keep red vivid crimson, orange blazing amber, yellow-white rich gold,
        // and green electric emerald in AgX's peak-saturation band against bright daylight sky/haze/clouds,
        // while ceilings keep night fire glare-free.
        (float r, float g, float b, float nightHdrGain, float hdrCeiling) = color switch
        {
            // Strontium crimson-red (USAAF .50 M20 / AN/M2, RAF .303, Soviet VVS).
            TracerColorKind.Red => (1.00f, 0.04f, 0.008f, 1.14f, 9.20f),
            // USAAF M21 "Headlight" high-brilliance strontium-magnesium crimson.
            TracerColorKind.RedHeadlight => (1.00f, 0.10f, 0.018f, 1.14f, 9.00f),
            // RAF G Mk Vz muted dark-ignition night red.
            TracerColorKind.DimRed => (0.85f, 0.06f, 0.015f, 1.12f, 3.00f),
            // RAF Hispano / Luftwaffe MG 17/81 rich golden yellow-white (saturated gold outer jacket + white-hot core).
            TracerColorKind.YellowWhite => (1.00f, 0.62f, 0.060f, 1.14f, 9.20f),
            // Magnesium-barium warm white.
            TracerColorKind.White => (1.00f, 0.86f, 0.500f, 1.14f, 9.00f),
            // Luftwaffe sodium amber-orange (MG 131, MG 151/15, MK 108, MK 103).
            TracerColorKind.Orange => (1.00f, 0.24f, 0.010f, 1.14f, 9.20f),
            // Luftwaffe barium emerald-green L'spur (MG 151/20).
            TracerColorKind.Green => (0.06f, 1.00f, 0.035f, 1.14f, 9.20f),
            // Luftwaffe Glimmspur subdued deep ember.
            TracerColorKind.DimGlimmspur => (0.76f, 0.18f, 0.030f, 1.14f, 0.50f),
            _ => (1.00f, 0.26f, 0.015f, 1.14f, 9.20f),
        };

        // Single-applied night boost: smooth ramp into night with AgX glare ceiling while preserving
        // strict monotonic caliber ordering across 7.7 < 12.7 < 15 < 20 < 30 < 37 mm.
        float singleNightMult = 1.0f + (nightHdrGain - 1.0f) * nightFactor;
        float effectiveHdr = MathF.Min(hdrMult * singleNightMult, hdrCeiling);

        float speed = double.IsFinite(speedMs) ? MathF.Max(50.0f, (float)speedMs) : 750.0f;
        float length = Math.Clamp(speed * ShutterExposureSeconds, MinStreakMeters, MaxStreakMeters);

        float baseAlpha = color == TracerColorKind.DimGlimmspur
            ? 0.58f
            : color == TracerColorKind.DimRed ? 0.78f : 1.0f;
        float intensity = Math.Clamp(baseAlpha * igniteRamp * burnEnvelope, 0.0f, 1.0f);

        // Daylight smoke wisps scale monotonically with caliber and bridge successive tracer bolts
        // into a clear ballistic trajectory cue without visually overpowering the glowing dart.
        float calSmokeNorm = Math.Clamp((smokeWidth - 0.068f) / (0.320f - 0.068f), 0.0f, 1.0f);
        float daySmokeBase = color == TracerColorKind.DimGlimmspur
            ? 0.06f
            : 0.26f + 0.26f * calSmokeNorm;
        float smokeNightAtten = 1.0f - 0.86f * nightFactor;
        float smokeOpacity = Math.Clamp(daySmokeBase * igniteRamp * burnEnvelope * smokeNightAtten, 0.0f, 0.56f);

        return new TracerVisualSample(
            Visible: intensity > 0.005f,
            TailLengthMeters: length,
            ThicknessMeters: worldWidth,
            MinPixels: minPixels,
            HdrMultiplier: effectiveHdr,
            HaloRadiusMultiplier: haloMult * (1.0f + 0.18f * nightFactor),
            Intensity: intensity,
            R: r,
            G: g,
            B: b,
            SmokeOpacity: smokeOpacity,
            SmokeWidthMeters: smokeWidth,
            SmokeLengthSeconds: smokeLenSec);
    }

    /// <summary>
    /// Smooth distance taper matching <c>tracer_streak.gdshader</c> (<c>1.0</c> through
    /// <see cref="DistanceTaperNearMeters"/> tapering to <see cref="DistanceTaperFarFloor"/> at
    /// <see cref="DistanceTaperFarMeters"/>).
    /// </summary>
    public static float ComputeDistanceTaper(float distanceMeters)
    {
        if (!float.IsFinite(distanceMeters) || distanceMeters <= DistanceTaperNearMeters)
        {
            return 1.0f;
        }

        if (distanceMeters >= DistanceTaperFarMeters)
        {
            return DistanceTaperFarFloor;
        }

        float t = (distanceMeters - DistanceTaperNearMeters)
            / (DistanceTaperFarMeters - DistanceTaperNearMeters);
        float s = t * t * (3.0f - 2.0f * t);
        return 1.0f + (DistanceTaperFarFloor - 1.0f) * s;
    }

    /// <summary>
    /// Effective 1080p screen-space core diameter (px) guaranteed by the vertex shader floor at
    /// <paramref name="distanceMeters"/>.
    /// </summary>
    public static float EvaluateEffectiveCorePixels1080p(in TracerVisualSample sample, float distanceMeters) =>
        sample.Visible ? sample.MinPixels * ComputeDistanceTaper(distanceMeters) : 0.0f;

    public static float ComputeNightMuzzleFlashEnergy(float sunElevationDeg)
    {
        if (sunElevationDeg >= 6.0f)
        {
            return 0.0f;
        }
        float twilight = Math.Clamp((6.0f - sunElevationDeg) / 14.0f, 0.0f, 1.0f);
        return twilight * 4.5f;
    }

    private static float SampleCaliberCurve(float calMm, float[] values)
    {
        if (calMm <= CaliberAnchorsMm[0])
        {
            return values[0];
        }

        int last = CaliberAnchorsMm.Length - 1;
        if (calMm >= CaliberAnchorsMm[last])
        {
            return values[last];
        }

        for (int i = 0; i < last; i++)
        {
            float c0 = CaliberAnchorsMm[i];
            float c1 = CaliberAnchorsMm[i + 1];
            if (calMm <= c1)
            {
                float t = (calMm - c0) / MathF.Max(1e-4f, c1 - c0);
                return values[i] + (values[i + 1] - values[i]) * t;
            }
        }

        return values[last];
    }
}
