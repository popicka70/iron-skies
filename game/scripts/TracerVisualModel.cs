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
    /// <summary>Virtual shutter / eye-persistence exposure (s): ~1/42 s gives crisp fiery needles while keeping slow 30 mm MK 108 shorter and fatter.</summary>
    public const float ShutterExposureSeconds = 0.024f;
    public const float MinStreakMeters = 1.8f;
    public const float MaxStreakMeters = 22.0f;

    // Monotonic caliber breakpoints grounded in tracer pellet cavity area (~ d_bore^2).
    // 1080p-normalized pixel floors + deep saturated linear RGB keep rifle-caliber (.303 / 7.62 mm)
    // red tracers unmistakable against bright daylight sky at 1080p/1440p/4K under MSAA 4x + AgX
    // while keeping distant convergence and 30/37 mm shells sleek rather than blobby (Spec 0093 / 0132 / 0136).
    private static readonly float[] CaliberAnchorsMm = [7.7f, 12.7f, 15.0f, 20.0f, 23.0f, 30.0f, 37.0f];
    private static readonly float[] WorldWidthAnchorsM = [0.056f, 0.078f, 0.092f, 0.118f, 0.136f, 0.175f, 0.210f];
    private static readonly float[] PxMinDayAnchors = [1.92f, 2.32f, 2.55f, 2.95f, 3.22f, 3.85f, 4.35f];
    private static readonly float[] PxMinNightAnchors = [2.04f, 2.48f, 2.72f, 3.15f, 3.45f, 4.10f, 4.62f];
    private static readonly float[] HdrMultAnchors = [2.80f, 3.30f, 3.55f, 4.00f, 4.30f, 4.75f, 5.15f];
    private static readonly float[] HaloMultAnchors = [1.22f, 1.45f, 1.56f, 1.80f, 1.96f, 2.26f, 2.52f];
    private static readonly float[] SmokeWidthAnchorsM = [0.056f, 0.086f, 0.104f, 0.140f, 0.168f, 0.224f, 0.268f];
    private static readonly float[] SmokeDurationAnchorsS = [0.095f, 0.125f, 0.145f, 0.172f, 0.192f, 0.228f, 0.255f];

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
            worldWidth = MathF.Max(worldWidth, 0.098f);
            pxMinDay = MathF.Max(pxMinDay, 2.82f);
            pxMinNight = MathF.Max(pxMinNight, 3.05f);
            hdrMult = MathF.Max(hdrMult, 4.00f);
            haloMult = MathF.Max(haloMult, 1.88f);
            smokeWidth = MathF.Max(smokeWidth, 0.118f);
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
            hdrMult *= 0.62f;
            haloMult *= 0.85f;
            smokeWidth *= 0.78f;
        }

        float minPixels = pxMinDay + (pxMinNight - pxMinDay) * nightFactor;

        // Authentic national pyrotechnic linear RGB palettes (ADR-0045 Pillar D / research §3.2).
        // Ultra-pure primaries keep red vivid scarlet and orange vivid amber under AgX tonemapping
        // instead of desaturating toward peach/cream, while ceilings keep night fire glare-free.
        (float r, float g, float b, float nightHdrGain, float hdrCeiling) = color switch
        {
            // Strontium crimson-red (USAAF .50 M20 / AN/M2, RAF .303, Soviet VVS).
            TracerColorKind.Red => (1.00f, 0.05f, 0.010f, 1.16f, 6.20f),
            // USAAF M21 "Headlight" high-brilliance strontium-magnesium crimson.
            TracerColorKind.RedHeadlight => (1.00f, 0.12f, 0.025f, 1.16f, 6.00f),
            // RAF G Mk Vz muted dark-ignition night red.
            TracerColorKind.DimRed => (0.85f, 0.07f, 0.02f, 1.14f, 2.40f),
            // RAF Hispano / Luftwaffe MG 17/81 vivid golden yellow-white.
            TracerColorKind.YellowWhite => (1.00f, 0.72f, 0.14f, 1.16f, 6.20f),
            // Magnesium-barium white.
            TracerColorKind.White => (1.00f, 0.90f, 0.64f, 1.16f, 6.00f),
            // Luftwaffe sodium amber-orange (MG 131, MG 151/15, MK 108, MK 103).
            TracerColorKind.Orange => (1.00f, 0.28f, 0.015f, 1.16f, 6.20f),
            // Luftwaffe barium emerald-green L'spur (MG 151/20).
            TracerColorKind.Green => (0.12f, 1.00f, 0.06f, 1.16f, 6.20f),
            // Luftwaffe Glimmspur subdued deep ember.
            TracerColorKind.DimGlimmspur => (0.76f, 0.18f, 0.03f, 1.14f, 0.50f),
            _ => (1.00f, 0.30f, 0.02f, 1.16f, 6.20f),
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

        // Daylight smoke wisps scale monotonically with caliber without visually overpowering tracers.
        float calSmokeNorm = Math.Clamp((smokeWidth - 0.056f) / (0.268f - 0.056f), 0.0f, 1.0f);
        float daySmokeBase = color == TracerColorKind.DimGlimmspur
            ? 0.06f
            : 0.17f + 0.26f * calSmokeNorm;
        float smokeNightAtten = 1.0f - 0.84f * nightFactor;
        float smokeOpacity = Math.Clamp(daySmokeBase * igniteRamp * burnEnvelope * smokeNightAtten, 0.0f, 0.48f);

        return new TracerVisualSample(
            Visible: intensity > 0.005f,
            TailLengthMeters: length,
            ThicknessMeters: worldWidth,
            MinPixels: minPixels,
            HdrMultiplier: effectiveHdr,
            HaloRadiusMultiplier: haloMult * (1.0f + 0.22f * nightFactor),
            Intensity: intensity,
            R: r,
            G: g,
            B: b,
            SmokeOpacity: smokeOpacity,
            SmokeWidthMeters: smokeWidth,
            SmokeLengthSeconds: smokeLenSec);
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
