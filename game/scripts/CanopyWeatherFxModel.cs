using System;

namespace IronSkies.Game;

/// <summary>
/// Pure, engine-free, deterministic, zero-allocation model computing cockpit canopy
/// raindrop bead density, aerodynamic slipstream streak stretching, cold-altitude /
/// snowstorm peripheral frost rime strength, lightning rim glint, and continuous
/// flow phase across all 26 hero cockpits.
/// </summary>
public static class CanopyWeatherFxModel
{
    /// <summary>Precipitation threshold below which rain/snow is treated as strictly dry.</summary>
    public const float PrecipitationActiveThreshold = 0.001f;

    /// <summary>Snow intensity onset threshold for peripheral canopy frost rime.</summary>
    public const float SnowFrostStartIntensity = 0.05f;

    /// <summary>Snow intensity reaching maximum snowstorm frost rime.</summary>
    public const float SnowFrostFullIntensity = 0.95f;

    /// <summary>Altitude MSL (meters) where freezing upper-atmosphere canopy frost begins.</summary>
    public const double HighAltitudeFrostStartMeters = 5_500.0;

    /// <summary>Altitude MSL (meters) where high-altitude frost reaches its safe ceiling.</summary>
    public const double HighAltitudeFrostFullMeters = 9_000.0;

    /// <summary>Upper ceiling for snowstorm frost rime (keeps aiming/landing sightline safe).</summary>
    public const float MaxSnowFrostStrength = 0.64f;

    /// <summary>Upper ceiling for clear high-altitude cold frost rime.</summary>
    public const float MaxAltitudeFrostStrength = 0.54f;

    /// <summary>Hard upper safety cap on total frost rime strength even in extreme storms.</summary>
    public const float MaxFrostRimeStrength = 0.68f;

    /// <summary>Indicated airspeed (m/s) at the top of the stationary / slow-taxi bead regime.</summary>
    public const double SlowRollAirspeedMs = 15.0;

    /// <summary>Indicated airspeed (m/s) where slipstream streak stretching saturates at 1.0.</summary>
    public const double FullStretchAirspeedMs = 135.0;

    /// <summary>Upper bound for wrapping continuous shader flow phase (seconds-equivalent).</summary>
    public const float FlowPhasePeriod = 4_096.0f;

    /// <summary>In-cloud immersion threshold below which canopy cloud mist stays strictly 0.0.</summary>
    public const float CloudMistActiveThreshold = 0.02f;

    /// <summary>Upper ceiling for peripheral in-cloud canopy condensation mist (keeps reflector sight crystal clear).</summary>
    public const float MaxCloudMistStrength = 0.55f;

    /// <summary>
    /// Evaluated per-frame cockpit canopy weather state. Value type with zero allocations.
    /// </summary>
    public readonly record struct CanopyWeatherSample(
        float RainStrength,
        float SlipstreamStretch,
        float FrostRimeStrength,
        float LightningGlint,
        float FlowTime,
        bool AnyActive,
        float CloudMistStrength = 0.0f);

    /// <summary>
    /// Computes cockpit glazing weather parameters from active precipitation, lightning,
    /// indicated airspeed, altitude MSL, elapsed time, and optional volumetric in-cloud
    /// optical immersion factor (<c>[0, 1]</c>).
    /// Strictly returns all zeros (<c>AnyActive == false</c>) in calm/clear conditions below
    /// <see cref="HighAltitudeFrostStartMeters"/> so clear/midday and Gallery views stay
    /// bit-for-bit untouched.
    /// </summary>
    public static CanopyWeatherSample Compute(
        float rainIntensity,
        float snowIntensity,
        float lightningFlash,
        double indicatedAirspeedMs,
        double altitudeMeters,
        double elapsedTimeSec,
        float cloudImmersion = 0.0f)
    {
        float safeRain = float.IsFinite(rainIntensity)
            ? Math.Clamp(rainIntensity, 0.0f, 1.0f)
            : 0.0f;
        float safeSnow = float.IsFinite(snowIntensity)
            ? Math.Clamp(snowIntensity, 0.0f, 1.0f)
            : 0.0f;
        float safeFlash = float.IsFinite(lightningFlash)
            ? Math.Clamp(lightningFlash, 0.0f, 1.0f)
            : 0.0f;
        double safeIas = double.IsFinite(indicatedAirspeedMs)
            ? Math.Max(0.0, indicatedAirspeedMs)
            : 0.0;
        double safeAlt = double.IsFinite(altitudeMeters)
            ? Math.Max(0.0, altitudeMeters)
            : 0.0;
        double safeTime = double.IsFinite(elapsedTimeSec)
            ? Math.Max(0.0, elapsedTimeSec)
            : 0.0;
        float safeCloud = float.IsFinite(cloudImmersion)
            ? Math.Clamp(cloudImmersion, 0.0f, 1.0f)
            : 0.0f;

        if (safeRain <= PrecipitationActiveThreshold
            && safeSnow <= PrecipitationActiveThreshold
            && safeAlt < HighAltitudeFrostStartMeters
            && safeCloud <= CloudMistActiveThreshold)
        {
            return default;
        }

        float rainStrength = safeRain > PrecipitationActiveThreshold
            ? Math.Clamp(MathF.Pow(safeRain, 0.72f), 0.0f, 1.0f)
            : 0.0f;

        float snowFrost = safeSnow > SnowFrostStartIntensity
            ? SmoothStep(SnowFrostStartIntensity, SnowFrostFullIntensity, safeSnow) * MaxSnowFrostStrength
            : 0.0f;

        float altFrost = safeAlt > HighAltitudeFrostStartMeters
            ? SmoothStep((float)HighAltitudeFrostStartMeters, (float)HighAltitudeFrostFullMeters, (float)safeAlt)
                * MaxAltitudeFrostStrength
            : 0.0f;

        float combinedFrost = MathF.Max(snowFrost, altFrost) + 0.12f * MathF.Min(snowFrost, altFrost);
        float frostStrength = Math.Clamp(combinedFrost, 0.0f, MaxFrostRimeStrength);

        float slipstreamStretch = ComputeSlipstreamStretch(safeIas);

        float cloudMistStrength = safeCloud > CloudMistActiveThreshold
            ? Math.Clamp(
                SmoothStep(CloudMistActiveThreshold, 0.85f, safeCloud)
                * MaxCloudMistStrength
                * (1.0f - 0.18f * slipstreamStretch),
                0.0f,
                MaxCloudMistStrength)
            : 0.0f;

        bool anyActive = rainStrength > PrecipitationActiveThreshold
            || frostStrength > PrecipitationActiveThreshold
            || cloudMistStrength > PrecipitationActiveThreshold;
        if (!anyActive)
        {
            return default;
        }

        float lightningGlint = safeFlash;
        float flowTime = rainStrength > PrecipitationActiveThreshold
            ? WrapFlowPhase(safeTime * ComputeFlowRate(slipstreamStretch))
            : 0.0f;

        return new CanopyWeatherSample(
            RainStrength: rainStrength,
            SlipstreamStretch: slipstreamStretch,
            FrostRimeStrength: frostStrength,
            LightningGlint: lightningGlint,
            FlowTime: flowTime,
            AnyActive: true,
            CloudMistStrength: cloudMistStrength);
    }

    /// <summary>
    /// Computes the aerodynamic slipstream stretch factor in [0, 1] from indicated airspeed (m/s):
    /// 0.0..0.10 across stationary / slow-taxi (0..15 m/s) for round beads and slow gravity drips,
    /// rising smoothly to 1.0 by 135 m/s cruise for sleek aft-swept rivulets.
    /// </summary>
    public static float ComputeSlipstreamStretch(double indicatedAirspeedMs)
    {
        if (!double.IsFinite(indicatedAirspeedMs) || indicatedAirspeedMs <= 0.0)
        {
            return 0.0f;
        }

        if (indicatedAirspeedMs <= SlowRollAirspeedMs)
        {
            float u = (float)(indicatedAirspeedMs / SlowRollAirspeedMs);
            return 0.10f * MathF.Pow(u, 1.4f);
        }

        float t = Math.Clamp(
            (float)((indicatedAirspeedMs - SlowRollAirspeedMs) / (FullStretchAirspeedMs - SlowRollAirspeedMs)),
            0.0f,
            1.0f);
        float smooth = t * t * (3.0f - 2.0f * t);
        return Math.Clamp(0.10f + 0.90f * smooth, 0.0f, 1.0f);
    }

    /// <summary>
    /// Integrates the continuous shader flow phase without discontinuities as airspeed changes.
    /// Zero allocations; wraps cleanly within [0, <see cref="FlowPhasePeriod"/>).
    /// </summary>
    public static float AdvanceFlowPhase(
        float currentPhase,
        double deltaSec,
        double indicatedAirspeedMs,
        float rainStrength)
    {
        float safePhase = float.IsFinite(currentPhase) ? WrapFlowPhase(currentPhase) : 0.0f;
        if (!double.IsFinite(deltaSec) || deltaSec <= 0.0
            || !float.IsFinite(rainStrength) || rainStrength <= PrecipitationActiveThreshold)
        {
            return safePhase;
        }

        double dt = Math.Min(deltaSec, 0.1);
        float stretch = ComputeSlipstreamStretch(indicatedAirspeedMs);
        double rate = ComputeFlowRate(stretch);
        return WrapFlowPhase(safePhase + dt * rate);
    }

    /// <summary>Seconds in which the glass gets as wet as the rain makes it.</summary>
    public const double WettingSec = 1.5;

    /// <summary>Seconds in which drops on the glass of a parked aircraft dry (estimate).</summary>
    public const double DryingSec = 120.0;

    /// <summary>Seconds in which the air flow at full stretch blows the water off the glass (estimate).</summary>
    public const double BlowOffSec = 5.0;

    /// <summary>
    /// Water on the glass, [0, 1]: it follows the rain within seconds. After the rain the air flow drives it
    /// back, quickly in flight and hardly at all at a stand, so drops outlast a shower on the ground.
    /// </summary>
    public static float AdvanceWater(float water, double deltaSec, float rainStrength, double indicatedAirspeedMs)
    {
        double from = float.IsFinite(water) ? Math.Clamp(water, 0.0f, 1.0f) : 0.0;
        double to = float.IsFinite(rainStrength) ? Math.Clamp(rainStrength, 0.0f, 1.0f) : 0.0;
        if (!double.IsFinite(deltaSec) || deltaSec <= 0.0)
        {
            return (float)from;
        }

        double stretch = ComputeSlipstreamStretch(indicatedAirspeedMs);
        double seconds = to > from ? WettingSec : 1.0 / (1.0 / DryingSec + stretch / BlowOffSec);
        double next = to + (from - to) * Math.Exp(-Math.Min(deltaSec, 0.1) / seconds);
        return to <= 0.0 && next < 0.01 ? 0.0f : (float)next;
    }

    private static double ComputeFlowRate(float slipstreamStretch)
    {
        // Gentle gravity bead motion at standstill (~0.35), rising smoothly to brisk
        // aerodynamic slipstream streaks (~3.4) at cruise speed.
        float s = Math.Clamp(slipstreamStretch, 0.0f, 1.0f);
        return 0.35 + 3.05 * s;
    }

    private static float WrapFlowPhase(double value)
    {
        if (!double.IsFinite(value))
        {
            return 0.0f;
        }

        double m = value % FlowPhasePeriod;
        if (m < 0.0)
        {
            m += FlowPhasePeriod;
        }

        return (float)m;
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
}
