using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>
/// Astronomical twilight classification based on solar elevation above the geometric horizon.
/// </summary>
public enum TwilightStage
{
    Day = 0,
    CivilTwilight = 1,
    NauticalTwilight = 2,
    AstronomicalTwilight = 3,
    Night = 4,
}

/// <summary>
/// Pure, deterministic sun and moon ephemeris evaluation for a given UTC time, date, and
/// WGS84 geodetic latitude/longitude. Direction vectors use Y-up world axes
/// (<c>+X</c> east, <c>+Y</c> up, <c>-Z</c> north) and point toward each celestial body.
/// </summary>
public readonly record struct CelestialBodyState(
    double UtcHours,
    int DayOfYear,
    double LatitudeDeg,
    double LongitudeDeg,
    double SolarAzimuthDeg,
    double SolarElevationDeg,
    double SunDirX,
    double SunDirY,
    double SunDirZ,
    double LunarAzimuthDeg,
    double LunarElevationDeg,
    double MoonDirX,
    double MoonDirY,
    double MoonDirZ,
    double LunarIllumination,
    TwilightStage Twilight);

/// <summary>
/// Deterministic, zero-allocation solar and lunar ephemeris anchored to the 1944 European
/// theatre epoch (June 21, 1944 solstice default <c>dayOfYear = 172</c>). Uses
/// <see cref="DeterministicMath"/> exclusively without engine dependencies.
/// </summary>
public static class CelestialEphemeris
{
    public const int DefaultSolsticeDayOfYear = 172;
    public const double DefaultNormandyLatitudeDeg = 49.272798;
    public const double DefaultNormandyLongitudeDeg = -0.357540;

    // Julian Day of 1944-01-01 00:00 UTC (2431090.5) relative to J2000.0 (2451545.0).
    private const double DaysSinceJ2000At1944Jan1 = -20454.5;

    /// <summary>
    /// Evaluates solar and lunar azimuth, elevation, world-space unit direction vectors,
    /// lunar illumination fraction in <c>[0, 1]</c>, and <see cref="TwilightStage"/>.
    /// </summary>
    public static CelestialBodyState Evaluate(
        double utcHours,
        double latitudeDeg,
        double longitudeDeg,
        int dayOfYear = DefaultSolsticeDayOfYear)
    {
        double cleanUtc = SanitizeHours(utcHours);
        int cleanDay = SanitizeDayOfYear(dayOfYear);
        double cleanLat = double.IsFinite(latitudeDeg)
            ? DeterministicMath.Clamp(latitudeDeg, -89.99, 89.99)
            : DefaultNormandyLatitudeDeg;
        double cleanLon = double.IsFinite(longitudeDeg)
            ? WrapLongitude(longitudeDeg)
            : DefaultNormandyLongitudeDeg;

        double daysFromJ2000 = DaysSinceJ2000At1944Jan1 + (cleanDay - 1) + cleanUtc / 24.0;
        double obliquityRad = (23.4393 - 0.0000004 * daysFromJ2000) * DeterministicMath.DegToRad;
        double cosObl = DeterministicMath.Cos(obliquityRad);
        double sinObl = DeterministicMath.Sin(obliquityRad);

        double gmstDeg = WrapDegrees(280.46061837 + 360.98564736629 * daysFromJ2000);
        double lstRad = (gmstDeg + cleanLon) * DeterministicMath.DegToRad;

        double latRad = cleanLat * DeterministicMath.DegToRad;
        double sinLat = DeterministicMath.Sin(latRad);
        double cosLat = DeterministicMath.Cos(latRad);

        // Solar low-precision ecliptic -> equatorial coordinates (USNO).
        double sunMeanLonDeg = WrapDegrees(280.460 + 0.9856474 * daysFromJ2000);
        double sunMeanAnomRad = WrapDegrees(357.528 + 0.9856003 * daysFromJ2000) * DeterministicMath.DegToRad;
        double sunEclLonRad = (sunMeanLonDeg
            + 1.915 * DeterministicMath.Sin(sunMeanAnomRad)
            + 0.020 * DeterministicMath.Sin(2.0 * sunMeanAnomRad)) * DeterministicMath.DegToRad;
        double sinSunLon = DeterministicMath.Sin(sunEclLonRad);
        double cosSunLon = DeterministicMath.Cos(sunEclLonRad);
        double sunRaRad = DeterministicMath.Atan2(cosObl * sinSunLon, cosSunLon);
        double sunDecRad = DeterministicMath.Asin(sinObl * sinSunLon);

        EquatorialToHorizontal(
            sunRaRad, sunDecRad, lstRad, sinLat, cosLat,
            out double sunAzDeg, out double sunElDeg,
            out double sunX, out double sunY, out double sunZ);

        // Lunar low-precision ecliptic -> equatorial coordinates (Meeus / USNO).
        double moonMeanLonDeg = WrapDegrees(218.316 + 13.176396 * daysFromJ2000);
        double moonMeanAnomRad = WrapDegrees(134.963 + 13.064993 * daysFromJ2000) * DeterministicMath.DegToRad;
        double moonArgLatRad = WrapDegrees(93.272 + 13.229350 * daysFromJ2000) * DeterministicMath.DegToRad;
        double moonEclLonRad = (moonMeanLonDeg + 6.289 * DeterministicMath.Sin(moonMeanAnomRad))
            * DeterministicMath.DegToRad;
        double moonEclLatRad = (5.128 * DeterministicMath.Sin(moonArgLatRad))
            * DeterministicMath.DegToRad;

        double cosMoonLat = DeterministicMath.Cos(moonEclLatRad);
        double sinMoonLat = DeterministicMath.Sin(moonEclLatRad);
        double cosMoonLon = DeterministicMath.Cos(moonEclLonRad);
        double sinMoonLon = DeterministicMath.Sin(moonEclLonRad);

        double xEq = cosMoonLat * cosMoonLon;
        double yEq = cosObl * cosMoonLat * sinMoonLon - sinObl * sinMoonLat;
        double zEq = sinObl * cosMoonLat * sinMoonLon + cosObl * sinMoonLat;

        double moonRaRad = DeterministicMath.Atan2(yEq, xEq);
        double moonDecRad = DeterministicMath.Asin(zEq);

        EquatorialToHorizontal(
            moonRaRad, moonDecRad, lstRad, sinLat, cosLat,
            out double moonAzDeg, out double moonElDeg,
            out double moonX, out double moonY, out double moonZ);

        double cosElongation = DeterministicMath.Clamp(
            sunX * moonX + sunY * moonY + sunZ * moonZ, -1.0, 1.0);
        double lunarIllum = DeterministicMath.Clamp(0.5 * (1.0 - cosElongation), 0.0, 1.0);

        TwilightStage twilight = ClassifyTwilight(sunElDeg);

        return new CelestialBodyState(
            UtcHours: cleanUtc,
            DayOfYear: cleanDay,
            LatitudeDeg: cleanLat,
            LongitudeDeg: cleanLon,
            SolarAzimuthDeg: sunAzDeg,
            SolarElevationDeg: sunElDeg,
            SunDirX: sunX,
            SunDirY: sunY,
            SunDirZ: sunZ,
            LunarAzimuthDeg: moonAzDeg,
            LunarElevationDeg: moonElDeg,
            MoonDirX: moonX,
            MoonDirY: moonY,
            MoonDirZ: moonZ,
            LunarIllumination: lunarIllum,
            Twilight: twilight);
    }

    /// <summary>
    /// Converts clockwise-from-north azimuth and above-horizon elevation (in degrees) into
    /// a unit vector in Y-up world space (<c>+X</c> east, <c>+Y</c> up, <c>-Z</c> north).
    /// </summary>
    public static (double X, double Y, double Z) DirectionFromAzimuthElevation(
        double azimuthDeg, double elevationDeg)
    {
        double azRad = WrapDegrees(double.IsFinite(azimuthDeg) ? azimuthDeg : 0.0)
            * DeterministicMath.DegToRad;
        double elRad = (double.IsFinite(elevationDeg)
            ? DeterministicMath.Clamp(elevationDeg, -90.0, 90.0)
            : 0.0) * DeterministicMath.DegToRad;

        double cosEl = DeterministicMath.Cos(elRad);
        double x = cosEl * DeterministicMath.Sin(azRad);
        double y = DeterministicMath.Sin(elRad);
        double z = -cosEl * DeterministicMath.Cos(azRad);
        Normalize(ref x, ref y, ref z);
        return (x, y, z);
    }

    /// <summary>Classifies solar elevation into standard astronomical twilight bands.</summary>
    public static TwilightStage ClassifyTwilight(double solarElevationDeg)
    {
        if (solarElevationDeg >= 0.0)
        {
            return TwilightStage.Day;
        }

        if (solarElevationDeg >= -6.0)
        {
            return TwilightStage.CivilTwilight;
        }

        if (solarElevationDeg >= -12.0)
        {
            return TwilightStage.NauticalTwilight;
        }

        if (solarElevationDeg >= -18.0)
        {
            return TwilightStage.AstronomicalTwilight;
        }

        return TwilightStage.Night;
    }

    private static void EquatorialToHorizontal(
        double raRad,
        double decRad,
        double lstRad,
        double sinLat,
        double cosLat,
        out double azimuthDeg,
        out double elevationDeg,
        out double dirX,
        out double dirY,
        out double dirZ)
    {
        double hourAngleRad = lstRad - raRad;
        double sinDec = DeterministicMath.Sin(decRad);
        double cosDec = DeterministicMath.Cos(decRad);
        double sinHa = DeterministicMath.Sin(hourAngleRad);
        double cosHa = DeterministicMath.Cos(hourAngleRad);

        double up = sinLat * sinDec + cosLat * cosDec * cosHa;
        double north = cosLat * sinDec - sinLat * cosDec * cosHa;
        double east = -cosDec * sinHa;

        elevationDeg = DeterministicMath.Asin(DeterministicMath.Clamp(up, -1.0, 1.0))
            / DeterministicMath.DegToRad;
        azimuthDeg = WrapDegrees(DeterministicMath.Atan2(east, north) / DeterministicMath.DegToRad);

        dirX = east;
        dirY = up;
        dirZ = -north;
        Normalize(ref dirX, ref dirY, ref dirZ);
    }

    private static void Normalize(ref double x, ref double y, ref double z)
    {
        double lenSq = x * x + y * y + z * z;
        if (lenSq <= 1e-18)
        {
            x = 0.0;
            y = 1.0;
            z = 0.0;
            return;
        }

        double inv = 1.0 / DeterministicMath.Sqrt(lenSq);
        x *= inv;
        y *= inv;
        z *= inv;
    }

    private static double SanitizeHours(double utcHours)
    {
        if (!double.IsFinite(utcHours))
        {
            return 12.0;
        }

        double wrapped = utcHours - 24.0 * DeterministicMath.Floor(utcHours / 24.0);
        return wrapped >= 24.0 ? 0.0 : wrapped;
    }

    private static int SanitizeDayOfYear(int dayOfYear)
    {
        int zeroBased = dayOfYear - 1;
        int mod = zeroBased % 365;
        if (mod < 0)
        {
            mod += 365;
        }

        return mod + 1;
    }

    private static double WrapDegrees(double deg)
    {
        double wrapped = deg - 360.0 * DeterministicMath.Floor(deg / 360.0);
        return wrapped >= 360.0 ? 0.0 : wrapped;
    }

    private static double WrapLongitude(double lonDeg)
    {
        double wrapped = WrapDegrees(lonDeg + 180.0) - 180.0;
        return wrapped <= -180.0 ? 180.0 : wrapped;
    }
}
