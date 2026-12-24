using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Pure, deterministic, allocation-free visual and audio driving parameters derived
/// from a local <see cref="WeatherSample"/>, session seed, and simulation time.
/// Uses <see cref="DeterministicMath"/> exclusively so both Linux/Windows and
/// client/server evaluations remain deterministic and allocation-free.
/// </summary>
public readonly record struct WeatherVisualParams(
    double OvercastFactor,
    double SunDimmingFactor,
    double LowFogBankOpacity,
    double SnowWhiteoutFactor,
    double EffectiveVisibilityKm,
    bool HasExplicitVisibility,
    double TotalCloudCoverage,
    double LowCloudCoverage,
    double MidCloudCoverage,
    double HighCloudCoverage,
    bool HasStormCell,
    PrecipitationKind PrecipitationKind,
    double PrecipitationIntensity,
    double RainIntensity,
    double SnowIntensity,
    double ThunderstormActivity,
    double LightningFlash,
    double WindSpeedMs,
    double WindDirectionDeg,
    Vec3 WindVelocityEnu,
    double FreezingLevelMslM,
    double TemperatureK,
    double HailIntensity = 0.0)
{
    public const double LightningWindowSeconds = 4.5;

    /// <summary>
    /// True when the sampled point has zero overcast, fog-bank, precipitation, and
    /// thunderstorm effects (e.g., <c>calm</c> baseline), preserving bit-identical rendering.
    /// </summary>
    public bool IsClearCalmBaseline =>
        OvercastFactor <= 1e-6
        && LowFogBankOpacity <= 1e-6
        && SnowWhiteoutFactor <= 1e-6
        && PrecipitationIntensity <= 1e-6
        && ThunderstormActivity <= 1e-6
        && LightningFlash <= 1e-6;

    /// <summary>
    /// Evaluates visual parameters from a regional/global <see cref="WeatherSample"/>.
    /// </summary>
    public static WeatherVisualParams Compute(
        in WeatherSample sample,
        ulong sessionSeed,
        double simTimeSec)
    {
        double overcast = 0.0;
        if (sample.TotalCloudCoverage > 1e-6
            || sample.PrecipitationIntensity > 1e-6
            || sample.ThunderstormActivity > 1e-6
            || sample.HasStormCell)
        {
            double cloudTerm = SmoothStep(0.22, 0.98, sample.TotalCloudCoverage) * 0.85;
            double stormBoost = 0.14 * sample.PrecipitationIntensity
                + 0.16 * sample.ThunderstormActivity
                + (sample.HasStormCell ? 0.10 : 0.0);
            overcast = DeterministicMath.Clamp(cloudTerm + stormBoost, 0.0, 1.0);

            if (sample.HighestCloudTopMslM > 0.0 && sample.AltitudeMslM > sample.HighestCloudTopMslM)
            {
                double aboveM = sample.AltitudeMslM - sample.HighestCloudTopMslM;
                double underDeck = 1.0 - SmoothStep(50.0, 650.0, aboveM);
                overcast *= underDeck;
            }
        }

        double sunDimming = 1.0 - 0.72 * overcast;

        double? maybeVis = sample.EffectiveVisibilityKm();
        bool hasExplicitVis = maybeVis.HasValue;
        double effVisKm = maybeVis ?? RegionalWeatherMap.DefaultClearVisibilityKm;

        double lowFogBank = 0.0;
        if (hasExplicitVis && effVisKm < 8.5)
        {
            double fogHoriz = 1.0 - SmoothStep(1.2, 8.5, effVisKm);
            double? effectiveFogTopMsl = sample.FogTopMslM;
            if (effectiveFogTopMsl is null && sample.HighestCloudTopMslM > 0.0)
            {
                effectiveFogTopMsl = sample.LowCloud.TopMslM > 0.0
                    ? sample.LowCloud.TopMslM
                    : sample.HighestCloudTopMslM;
            }

            if (effectiveFogTopMsl is double fogTopMsl)
            {
                double aboveFogM = sample.AltitudeMslM - fogTopMsl;
                double vert = aboveFogM <= 0.0
                    ? 1.0
                    : 1.0 - SmoothStep(0.0, 500.0, aboveFogM);
                fogHoriz *= vert;
            }

            lowFogBank = DeterministicMath.Clamp(fogHoriz, 0.0, 1.0);
        }

        double snowWhiteout = sample.SnowIntensity > 1e-6
            ? DeterministicMath.Clamp(
                sample.SnowIntensity * (0.45 + 0.55 * lowFogBank), 0.0, 1.0)
            : 0.0;

        double lightningFlash = ComputeLightningFlash(
            sessionSeed, simTimeSec, sample.ThunderstormActivity);

        return new WeatherVisualParams(
            OvercastFactor: overcast,
            SunDimmingFactor: sunDimming,
            LowFogBankOpacity: lowFogBank,
            SnowWhiteoutFactor: snowWhiteout,
            EffectiveVisibilityKm: effVisKm,
            HasExplicitVisibility: hasExplicitVis,
            TotalCloudCoverage: sample.TotalCloudCoverage,
            LowCloudCoverage: sample.LowCloud.Coverage,
            MidCloudCoverage: sample.MidCloud.Coverage,
            HighCloudCoverage: sample.HighCloud.Coverage,
            HasStormCell: sample.HasStormCell,
            PrecipitationKind: sample.PrecipitationKind,
            PrecipitationIntensity: sample.PrecipitationIntensity,
            RainIntensity: sample.RainIntensity,
            SnowIntensity: sample.SnowIntensity,
            ThunderstormActivity: sample.ThunderstormActivity,
            LightningFlash: lightningFlash,
            WindSpeedMs: sample.WindSpeedMs,
            WindDirectionDeg: sample.WindDirectionDeg,
            WindVelocityEnu: sample.WindVelocityEnu,
            FreezingLevelMslM: sample.FreezingLevelMslM,
            TemperatureK: sample.TemperatureK);
    }

    /// <summary>
    /// Deterministic, non-strobing occasional lightning flash envelope in [0, 1]
    /// derived from <paramref name="sessionSeed"/>, <paramref name="simTimeSec"/>, and
    /// <paramref name="thunderstormActivity"/>.
    /// </summary>
    public static double ComputeLightningFlash(
        ulong sessionSeed,
        double simTimeSec,
        double thunderstormActivity)
    {
        if (thunderstormActivity <= 0.005 || !double.IsFinite(simTimeSec) || simTimeSec < 0.0)
        {
            return 0.0;
        }

        double activity = DeterministicMath.Clamp(thunderstormActivity, 0.0, 1.0);
        long windowIdx = (long)DeterministicMath.Floor(simTimeSec / LightningWindowSeconds);
        double peak = 0.0;

        for (long w = windowIdx - 1; w <= windowIdx; w++)
        {
            if (w < 0)
            {
                continue;
            }

            ulong h = SplitMix64(sessionSeed ^ unchecked((ulong)w * 0x9E3779B97F4A7C15UL));
            double uFire = NextUnit(ref h);
            double pFire = 0.18 + 0.67 * activity;
            if (uFire >= pFire)
            {
                continue;
            }

            double offset = 0.35 + NextUnit(ref h) * (LightningWindowSeconds - 0.90);
            double dt = simTimeSec - (w * LightningWindowSeconds + offset);
            if (dt < 0.0 || dt >= 0.45)
            {
                continue;
            }

            double rise = DeterministicMath.Clamp(dt / 0.020, 0.0, 1.0);
            double primary = rise * DeterministicMath.Exp(-dt / 0.070);

            double secondary = 0.0;
            double uSecond = NextUnit(ref h);
            double dt2 = dt - 0.14;
            if (dt2 >= 0.0 && uSecond < 0.65)
            {
                double r2 = DeterministicMath.Clamp(dt2 / 0.015, 0.0, 1.0);
                secondary = 0.58 * r2 * DeterministicMath.Exp(-dt2 / 0.055);
            }

            double amp = (0.35 + 0.65 * activity) * (0.75 + 0.25 * NextUnit(ref h));
            double candidate = DeterministicMath.Max(primary, secondary) * amp;
            if (candidate > peak)
            {
                peak = candidate;
            }
        }

        return DeterministicMath.Clamp(peak, 0.0, 1.0);
    }

    /// <summary>
    /// Computes per-cloud tint multiplier, alpha multiplier, and size multiplier from a
    /// local <see cref="WeatherSample"/> and cloud layer so regional cloud decks darken
    /// and thicken smoothly across weather fronts without tile seams.
    /// </summary>
    public static void ComputeCloudAppearance(
        in WeatherSample sample,
        in CloudLayerSpec layer,
        double slotThreshold,
        out double tintR,
        out double tintG,
        out double tintB,
        out double alphaScale,
        out double sizeScale)
    {
        if (layer.Coverage <= 1e-4)
        {
            tintR = 1.0;
            tintG = 1.0;
            tintB = 1.0;
            alphaScale = 0.0;
            sizeScale = 1.0;
            return;
        }

        double t = SmoothStep(slotThreshold * 0.85, slotThreshold * 0.85 + 0.15, layer.Coverage);
        double stormDark = DeterministicMath.Clamp(
            0.50 * sample.TotalCloudCoverage
            + 0.35 * sample.ThunderstormActivity
            + (layer.IsStormCell ? 0.25 : 0.0)
            + 0.20 * sample.PrecipitationIntensity,
            0.0,
            1.0);

        double snowBias = sample.SnowIntensity > sample.RainIntensity
            ? DeterministicMath.Clamp(sample.SnowIntensity, 0.0, 1.0)
            : 0.0;

        // Clear/broken clouds stay bright white (1.0); rainstorm/cumulonimbus cells darken to
        // deep slate-indigo (0.26..0.42); winter snow clouds stay pale silver-grey (0.76).
        double stormCellDepth = layer.IsStormCell ? 0.16 : 0.0;
        double baseDarkR = 0.44 - stormCellDepth;
        double baseDarkG = 0.47 - stormCellDepth;
        double baseDarkB = 0.53 - stormCellDepth * 0.85;

        double darkR = baseDarkR + (0.76 - baseDarkR) * snowBias;
        double darkG = baseDarkG + (0.79 - baseDarkG) * snowBias;
        double darkB = baseDarkB + (0.84 - baseDarkB) * snowBias;

        tintR = 1.0 + (darkR - 1.0) * stormDark;
        tintG = 1.0 + (darkG - 1.0) * stormDark;
        tintB = 1.0 + (darkB - 1.0) * stormDark;

        double baseAlpha = 0.86 + 0.12 * stormDark;
        alphaScale = DeterministicMath.Clamp(t * baseAlpha, 0.0, 1.0);
        sizeScale = 1.0 + 1.10 * stormDark;
    }

    /// <summary>
    /// Mean share of the direct sun that reaches the ground through all cloud layers. Low cloud blocks
    /// nearly everything, ice cloud lets most of it pass. <see cref="SunDimmingFactor"/> is larger,
    /// because effects that use it have no light of their own from the sky.
    /// </summary>
    public static double DirectSunShare(in WeatherSample sample) =>
        (1.0 - 0.97 * sample.LowCloud.Coverage)
        * (1.0 - 0.88 * sample.MidCloud.Coverage)
        * (1.0 - 0.30 * sample.HighCloud.Coverage);

    public static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }

    private static ulong SplitMix64(ulong x)
    {
        x += 0x9E3779B97F4A7C15UL;
        x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9UL;
        x = (x ^ (x >> 27)) * 0x94D049BB133111EBUL;
        return x ^ (x >> 31);
    }

    private static double NextUnit(ref ulong state)
    {
        state = SplitMix64(state);
        return (state >> 11) * (1.0 / (1UL << 53));
    }
}
