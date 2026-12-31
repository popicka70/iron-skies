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
    /// Legacy freezing-level snowline helper retained for callers without calendar/latitude context.
    /// </summary>
    public static double SnowLineMslM(double freezingLevelMslM) =>
        double.IsFinite(freezingLevelMslM) ? DeterministicMath.Max(freezingLevelMslM - 800.0, 600.0) : 1e6;

    /// <summary>
    /// Seasonal and latitude-calibrated permanent snowpack elevation (MSL, metres) separated from
    /// instantaneous precipitation freezing level (Spec 0165). In mid-June, Alpine/Tatras/Pyrenees
    /// permanent snow lies around 2,850-3,150 m MSL and Norwegian Scandes around 1,550-1,800 m MSL,
    /// descending in winter to 600-1,100 m MSL (lower in northern Scandinavia).
    /// </summary>
    public static double ClimaticSnowLineMslM(
        int dayOfYear,
        double latitudeDeg,
        double freezingLevelMslM = double.NaN)
    {
        if (double.IsFinite(latitudeDeg) && DeterministicMath.Abs(latitudeDeg) < 23.5)
        {
            return 4_850.0;
        }

        double lat = double.IsFinite(latitudeDeg) ? Clamp(latitudeDeg, 25.0, 72.0) : 48.0;
        double doy = WrapDayOfYear(dayOfYear);

        // Peak snowpack extent lags winter solstice by ~35 days (around day 25, late January);
        // peak melt/retreat occurs around day 207 (late July).
        double seasonCos = DeterministicMath.Cos((doy - 25.0) * (2.0 * DeterministicMath.Pi / 365.0));
        double summerShare = SmoothStep(0.0, 1.0, 0.5 * (1.0 - seasonCos));

        // Summer equilibrium snowline: ~3,700 m High Atlas (31.5N), ~3,180 m Pyrenees (42.7N),
        // ~3,050 m Western Alps / Dolomites (46N), ~2,990 m Nordkette (47.3N), ~2,900 m High Tatras (49.2N),
        // ~2,175 m Scotland (56.7N), ~1,610 m Trollveggen (62.5N), ~1,080 m Lofoten (68N).
        double northExcess = DeterministicMath.Max(0.0, lat - 49.0);
        double northKnee = northExcess * SmoothStep(48.0, 53.0, lat);
        double summerSnowM = Clamp(3_050.0 - (lat - 46.0) * 45.0 - northKnee * 52.0, 950.0, 4_200.0);

        // Winter snowpack floor: ~1,080 m Alps (46N), ~960 m Tatras (49.2N), ~620 m Scotland (56.7N),
        // ~420 m Norway (62.5N), ~1,740 m High Atlas (31.5N).
        double winterSnowM = Clamp(1_100.0 - (lat - 46.0) * 44.0, 380.0, 2_100.0);

        double seasonalM = winterSnowM + (summerSnowM - winterSnowM) * summerShare;

        // Allow strong synoptic airmass anomalies to nudge the seasonal snowline gently (+/-250 m),
        // without conflating a brief summer cool airmass with permanent glacial snow cover.
        if (double.IsFinite(freezingLevelMslM))
        {
            double expectedFlM = seasonalM + 200.0;
            double anomalyM = Clamp((freezingLevelMslM - expectedFlM) * 0.12, -250.0, 250.0);
            seasonalM += anomalyM;
        }

        return DeterministicMath.Max(seasonalM, 450.0);
    }

    /// <summary>
    /// Weight in [0, 1] controlling whether seasonal <c>old_snow</c> may frost evergreen tree
    /// canopies. Strictly 0.0 during late spring through early autumn so summer spruce forests
    /// never carry white snow frosting unless snow is actively falling.
    /// </summary>
    public static double CanopyWinterSnowFactor(int dayOfYear, double latitudeDeg)
    {
        double lat = double.IsFinite(latitudeDeg) ? Clamp(latitudeDeg, 25.0, 72.0) : 48.0;
        double doy = WrapDayOfYear(dayOfYear);
        double seasonCos = DeterministicMath.Cos((doy - 25.0) * (2.0 * DeterministicMath.Pi / 365.0));
        // Higher latitudes enter canopy winter slightly earlier (~0.32 threshold at 65N vs ~0.48 at 46N).
        double latShift = Clamp((lat - 48.0) * 0.008, -0.06, 0.14);
        return SmoothStep(0.46 - latShift, 0.82 - latShift, seasonCos);
    }

    private static double WrapDayOfYear(int dayOfYear)
    {
        int m = (dayOfYear - 1) % 365;
        if (m < 0)
            m += 365;
        return m + 1;
    }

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
