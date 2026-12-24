using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Evaluated per-frame world surface weather parameters applied across terrain, roads,
/// structure roofs, foliage, and low-AGL ground clutter. Strictly uses <see cref="double"/>
/// without <c>System.Math</c> transcendentals or managed allocations.
/// </summary>
public readonly record struct WorldSurfaceWeatherState(
    double Wetness,
    double PuddleFill,
    double SnowCover,
    double FlowTimeSec,
    double FoliageSssScale,
    bool AnyActive);

/// <summary>
/// Pure, engine-free, deterministic surface wetness, puddle accumulation, dynamic snow cover,
/// and foliage subsurface modulation model matching <see cref="WorldSurfaceWeatherState"/>.
/// </summary>
public static class WorldSurfaceWeatherModel
{
    public const double PrecipitationActiveThreshold = 0.001;
    public const double FlowTimePeriodSec = 4096.0;

    /// <summary>
    /// Height above which old snow lies on the ground. Estimate: 800 m below the freezing level of the free
    /// air, but never in the lowlands, where only falling snow makes the ground white.
    /// </summary>
    public static double SnowLineMslM(double freezingLevelMslM) =>
        double.IsFinite(freezingLevelMslM) ? DeterministicMath.Max(freezingLevelMslM - 800.0, 600.0) : 1e6;

    public static WorldSurfaceWeatherState Compute(
        double rainIntensity,
        double snowIntensity,
        double overcastFactor,
        double sunElevationDeg,
        double elapsedTimeSec)
    {
        double safeOvercast = double.IsFinite(overcastFactor) ? Clamp01(overcastFactor) : 0.0;
        double foliageSssScale = Clamp(1.0 - 0.65 * safeOvercast, 0.25, 1.0);

        double safeRain = double.IsFinite(rainIntensity) ? Clamp01(rainIntensity) : 0.0;
        double safeSnow = double.IsFinite(snowIntensity) ? Clamp01(snowIntensity) : 0.0;

        if (safeRain <= PrecipitationActiveThreshold && safeSnow <= PrecipitationActiveThreshold)
        {
            return new WorldSurfaceWeatherState(
                Wetness: 0.0,
                PuddleFill: 0.0,
                SnowCover: 0.0,
                FlowTimeSec: 0.0,
                FoliageSssScale: foliageSssScale,
                AnyActive: false);
        }

        double safeSun = double.IsFinite(sunElevationDeg) ? Clamp(sunElevationDeg, -90.0, 90.0) : 42.0;
        double safeTime = double.IsFinite(elapsedTimeSec) && elapsedTimeSec > 0.0 ? elapsedTimeSec : 0.0;
        double evapFactor = 1.0 - 0.08 * SmoothStep(15.0, 60.0, safeSun);

        double wetness = 0.0;
        double puddleFill = 0.0;
        if (safeRain > PrecipitationActiveThreshold)
        {
            double rainCurve = safeRain * (1.55 - 0.55 * safeRain);
            wetness = Clamp01(rainCurve * evapFactor);
            puddleFill = Clamp01(SmoothStep(0.08, 0.86, safeRain) * evapFactor);
        }

        double snowCover = 0.0;
        if (safeSnow > PrecipitationActiveThreshold)
        {
            double snowCurve = safeSnow * (1.42 - 0.42 * safeSnow);
            double rainWash = 1.0 - 0.55 * safeRain;
            snowCover = Clamp01(snowCurve * rainWash);
        }

        bool anyActive = wetness > PrecipitationActiveThreshold || snowCover > PrecipitationActiveThreshold;
        double flowTimeSec = wetness > PrecipitationActiveThreshold ? WrapFlowTime(safeTime) : 0.0;

        return new WorldSurfaceWeatherState(
            Wetness: wetness,
            PuddleFill: puddleFill,
            SnowCover: snowCover,
            FlowTimeSec: flowTimeSec,
            FoliageSssScale: foliageSssScale,
            AnyActive: anyActive);
    }

    private static double WrapFlowTime(double timeSec)
    {
        double m = timeSec % FlowTimePeriodSec;
        if (m < 0.0)
        {
            m += FlowTimePeriodSec;
        }
        return m;
    }

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        if (edge1 <= edge0)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = Clamp01((x - edge0) / (edge1 - edge0));
        return t * t * (3.0 - 2.0 * t);
    }

    private static double Clamp01(double value) => value < 0.0 ? 0.0 : (value > 1.0 ? 1.0 : value);

    private static double Clamp(double value, double min, double max) =>
        value < min ? min : (value > max ? max : value);
}
