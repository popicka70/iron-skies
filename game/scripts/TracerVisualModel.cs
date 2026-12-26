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
    /// <summary>Virtual shutter exposure (s): 1/67 s so slow 30 mm MK 108 reads as short fat comets.</summary>
    public const float ShutterExposureSeconds = 0.015f;
    public const float MinStreakMeters = 1.6f;
    public const float MaxStreakMeters = 18.0f;

    // Monotonic caliber breakpoints grounded in tracer pellet cavity area (~ d_bore^2).
    // Daylight floors keep rifle-caliber (.303 / 7.62 mm) red tracers crisp above bright sky
    // under MSAA 4x + AgX while preserving strong monotonic separation up through 30/37 mm (Spec 0132).
    private static readonly float[] CaliberAnchorsMm = [7.7f, 12.7f, 15.0f, 20.0f, 23.0f, 30.0f, 37.0f];
    private static readonly float[] WorldWidthAnchorsM = [0.044f, 0.064f, 0.076f, 0.102f, 0.120f, 0.155f, 0.188f];
    private static readonly float[] PxMinDayAnchors = [1.45f, 1.80f, 1.98f, 2.35f, 2.58f, 3.15f, 3.65f];
    private static readonly float[] PxMinNightAnchors = [1.65f, 2.05f, 2.25f, 2.70f, 2.95f, 3.55f, 4.10f];
    private static readonly float[] HdrMultAnchors = [2.15f, 2.65f, 2.90f, 3.45f, 3.75f, 4.35f, 4.80f];
    private static readonly float[] HaloMultAnchors = [1.20f, 1.50f, 1.62f, 1.90f, 2.05f, 2.40f, 2.70f];
    private static readonly float[] SmokeWidthAnchorsM = [0.068f, 0.100f, 0.118f, 0.158f, 0.185f, 0.245f, 0.290f];
    private static readonly float[] SmokeDurationAnchorsS = [0.110f, 0.135f, 0.152f, 0.178f, 0.198f, 0.232f, 0.260f];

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
            worldWidth = MathF.Max(worldWidth, 0.082f);
            pxMinDay = MathF.Max(pxMinDay, 2.25f);
            pxMinNight = MathF.Max(pxMinNight, 2.60f);
            hdrMult = MathF.Max(hdrMult, 3.45f);
            haloMult = MathF.Max(haloMult, 1.90f);
            smokeWidth = MathF.Max(smokeWidth, 0.130f);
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
        // Ceilings keep 30 mm / RedHeadlight vivid and chromatic under AgX without clipping to white blobs.
        (float r, float g, float b, float nightHdrGain, float hdrCeiling) = color switch
        {
            // Strontium crimson-red (USAAF .50 M20 / AN/M2, RAF .303, Soviet VVS).
            TracerColorKind.Red => (1.00f, 0.24f, 0.09f, 1.28f, 6.40f),
            // USAAF M21 "Headlight" high-brilliance strontium-magnesium crimson.
            TracerColorKind.RedHeadlight => (1.00f, 0.30f, 0.12f, 1.24f, 5.60f),
            // RAF G Mk Vz muted dark-ignition night red.
            TracerColorKind.DimRed => (0.82f, 0.15f, 0.07f, 1.16f, 2.20f),
            // RAF Hispano / Luftwaffe MG 17/81 warm yellow-white.
            TracerColorKind.YellowWhite => (1.00f, 0.86f, 0.40f, 1.26f, 6.40f),
            // Magnesium-barium white.
            TracerColorKind.White => (1.00f, 0.93f, 0.72f, 1.25f, 6.20f),
            // Luftwaffe sodium amber-orange (MG 131, MG 151/15, MK 108, MK 103).
            TracerColorKind.Orange => (1.00f, 0.46f, 0.08f, 1.28f, 6.40f),
            // Luftwaffe barium green L'spur (MG 151/20).
            TracerColorKind.Green => (0.36f, 1.00f, 0.22f, 1.26f, 6.40f),
            // Luftwaffe Glimmspur subdued deep ember.
            TracerColorKind.DimGlimmspur => (0.76f, 0.26f, 0.07f, 1.14f, 0.50f),
            _ => (1.00f, 0.48f, 0.10f, 1.26f, 6.20f),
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

        // Daylight smoke wisps scale monotonically with caliber; dimmed cleanly at night.
        float calSmokeNorm = Math.Clamp((smokeWidth - 0.068f) / (0.290f - 0.068f), 0.0f, 1.0f);
        float daySmokeBase = color == TracerColorKind.DimGlimmspur
            ? 0.07f
            : 0.28f + 0.28f * calSmokeNorm;
        float smokeNightAtten = 1.0f - 0.84f * nightFactor;
        float smokeOpacity = Math.Clamp(daySmokeBase * igniteRamp * burnEnvelope * smokeNightAtten, 0.0f, 0.54f);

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
