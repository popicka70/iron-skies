using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Engine-free, strictly <c>double</c> + <see cref="DeterministicMath"/>, zero-allocation
/// global latitude/longitude biome, hemisphere season, ocean tropicality, and climate-band
/// gating helpers (Spec 0193). Keeps legacy Europe, Normandy, North Africa, and Solomons
/// outputs exact while preventing northern Sahara/bocage rules from bleeding into the
/// Americas, East Asia, Oceania, or high southern latitudes.
/// </summary>
public static class GlobalBiomeModel
{
    public const double TropicLatitudeDeg = 23.5;
    public const double DaysPerYear = 365.25;
    public const double HalfYearDays = 182.625;
    public const double TropicalSeaFullLatDeg = 18.0;
    public const double TropicalSeaZeroLatDeg = 28.0;

    /// <summary>Wraps any finite longitude (degrees) into <c>[-180, 180)</c>.</summary>
    public static double WrapLonDeg(double lonDeg)
    {
        if (!double.IsFinite(lonDeg))
        {
            return 0.0;
        }

        double wrapped = (lonDeg + 180.0) % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        if (wrapped >= 360.0)
        {
            wrapped = 0.0;
        }

        return wrapped - 180.0;
    }

    /// <summary>Wraps any finite longitude delta (degrees) into <c>[-180, 180]</c>.</summary>
    public static double WrapDeltaLonDeg(double dLonDeg)
    {
        if (!double.IsFinite(dLonDeg))
        {
            return 0.0;
        }

        double wrapped = (dLonDeg + 180.0) % 360.0;
        if (wrapped < 0.0)
        {
            wrapped += 360.0;
        }

        return wrapped - 180.0;
    }

    /// <summary>
    /// Computes hemisphere-adjusted 1-based day-of-year in <c>[1, 366.25)</c>:
    /// Southern Hemisphere (<c>lat &lt; -23.5°</c>) is shifted by <c>+182.625</c> days (+6 months).
    /// </summary>
    public static double ResolveEffectiveDayOfYear(double latDeg, int dayOfYear)
    {
        double zeroBased = (dayOfYear - 1) % DaysPerYear;
        if (zeroBased < 0.0)
        {
            zeroBased += DaysPerYear;
        }

        if (double.IsFinite(latDeg) && latDeg < -TropicLatitudeDeg)
        {
            zeroBased = (zeroBased + HalfYearDays) % DaysPerYear;
        }

        return zeroBased + 1.0;
    }

    /// <summary>
    /// Resolves vegetation foliage season by latitude and calendar day-of-year:
    /// evergreen tropical (<see cref="ForestSeason.Summer"/>) for <c>|lat| &lt;= 23.5°</c>,
    /// inverted +6 months for <c>lat &lt; -23.5°</c>, and northern temperate bands for
    /// <c>lat &gt; 23.5°</c>.
    /// </summary>
    public static ForestSeason ResolveSeason(double latDeg, int dayOfYear)
    {
        if (double.IsFinite(latDeg) && DeterministicMath.Abs(latDeg) <= TropicLatitudeDeg)
        {
            return ForestSeason.Summer;
        }

        double effDoy = ResolveEffectiveDayOfYear(latDeg, dayOfYear);
        if (effDoy >= 60.0 && effDoy < 260.0)
        {
            return ForestSeason.Summer;
        }

        if (effDoy >= 260.0 && effDoy < 325.0)
        {
            return ForestSeason.Autumn;
        }

        return ForestSeason.Winter;
    }

    /// <summary>
    /// Latitude-driven ocean tropicality in <c>[0, 1]</c>:
    /// <c>1.0 - SmoothStep(18.0, 28.0, |latDeg|)</c>.
    /// </summary>
    public static double TropicalSeaFactor(double latDeg)
    {
        if (!double.IsFinite(latDeg))
        {
            return 0.0;
        }

        return 1.0 - SmoothStep(TropicalSeaFullLatDeg, TropicalSeaZeroLatDeg, DeterministicMath.Abs(latDeg));
    }

    /// <summary>
    /// Equatorial rainforest / tropical land factor in <c>[0, 1]</c> matching
    /// <c>terrain_common.gdshaderinc</c> (<c>1.0</c> equatorward of <c>17.5°</c>, <c>0.0</c> poleward of <c>23.5°</c>).
    /// </summary>
    public static double TropicalLandFactor(double latDeg)
    {
        if (!double.IsFinite(latDeg))
        {
            return 0.0;
        }

        return 1.0 - SmoothStep(17.5, 23.5, DeterministicMath.Abs(latDeg));
    }

    /// <summary>
    /// Smooth gate in <c>[0, 1]</c> enabling European procedural farmland/hedgerow grids
    /// strictly inside Europe (<c>lon ∈ [-28..46°]</c>, <c>lat ∈ [35..74°]</c>), staying
    /// <c>1.0</c> across all of <c>europe-1944</c> while keeping Mongolia, Canada, Japan,
    /// China, USA, and the Southern Hemisphere clean.
    /// </summary>
    public static double EuropeanFieldZoneFactor(double lonDeg, double latDeg)
    {
        if (!double.IsFinite(lonDeg) || !double.IsFinite(latDeg))
        {
            return 0.0;
        }

        double lon = WrapLonDeg(lonDeg);
        double wLon = SmoothStep(-28.0, -25.0, lon) * (1.0 - SmoothStep(42.0, 46.0, lon));
        double wLat = SmoothStep(35.0, 36.5, latDeg) * (1.0 - SmoothStep(71.0, 74.0, latDeg));
        return wLon * wLat;
    }

    /// <summary>
    /// Normandy bocage density factor wrapped across <c>±180°</c> and matching
    /// <see cref="FieldBocageModel.ComputeBocageSmallFactor"/> bit-for-bit inside Normandy.
    /// </summary>
    public static double NormandyBocageFactor(double lonDeg, double latDeg)
    {
        if (!double.IsFinite(lonDeg) || !double.IsFinite(latDeg))
        {
            return 0.0;
        }

        return FieldBocageModel.ComputeBocageSmallFactor(WrapLonDeg(lonDeg), latDeg);
    }

    /// <summary>
    /// Longitude- and latitude-gated dry Mediterranean factor matching <c>terrain_common.gdshaderinc</c>.
    /// Preserves <c>europe-1944</c> Mediterranean (<c>lon ∈ [-9.5..38°]</c>, <c>lat ∈ [29..43.2°]</c>)
    /// while excluding Florida, Japan, Okinawa, and eastern China.
    /// </summary>
    public static double MediterraneanClimateFactor(double lonDeg, double latDeg)
    {
        if (!double.IsFinite(lonDeg) || !double.IsFinite(latDeg))
        {
            return 0.0;
        }

        double lon = WrapLonDeg(lonDeg);
        double medLon = SmoothStep(-11.0, -9.5, lon) * (1.0 - SmoothStep(38.0, 43.0, lon));
        double medLat = (1.0 - SmoothStep(43.2, 45.6, latDeg)) * SmoothStep(23.5, 29.0, latDeg);
        return medLat * medLon;
    }

    /// <summary>
    /// Longitude- and latitude-gated arid desert factor matching <c>terrain_common.gdshaderinc</c>.
    /// Preserves the Sahara/North Africa/Arabia belt (<c>lon ∈ [-17..58°]</c>, <c>lat ∈ [22..36.8°]</c>)
    /// and includes major Southern Hemisphere deserts (Outback, Namib/Kalahari, Atacama) strictly
    /// south of <c>-18°</c> while keeping Florida, Japan, Okinawa, China, and Solomons at <c>0.0</c>.
    /// </summary>
    public static double AridClimateFactor(double lonDeg, double latDeg)
    {
        if (!double.IsFinite(lonDeg) || !double.IsFinite(latDeg))
        {
            return 0.0;
        }

        double lon = WrapLonDeg(lonDeg);
        double saharaLon = SmoothStep(-20.0, -17.0, lon) * (1.0 - SmoothStep(58.0, 64.0, lon));
        double aridNorth = (1.0 - SmoothStep(36.8, 37.6, latDeg)) * SmoothStep(16.0, 22.0, latDeg) * saharaLon;

        double shLat = SmoothStep(18.0, 21.5, -latDeg) * (1.0 - SmoothStep(30.0, 34.0, -latDeg));
        double auLon = SmoothStep(114.0, 118.0, lon) * (1.0 - SmoothStep(140.0, 144.0, lon));
        double afLon = SmoothStep(11.0, 14.0, lon) * (1.0 - SmoothStep(24.0, 27.0, lon));
        double saLon = SmoothStep(-73.0, -70.5, lon) * (1.0 - SmoothStep(-67.5, -65.5, lon));
        double aridSouth = shLat * DeterministicMath.Max(auLon, DeterministicMath.Max(afLon, saLon));

        return DeterministicMath.Max(aridNorth, aridSouth);
    }

    /// <summary>
    /// Ground-clutter arid-desert mask used by <c>GroundClutterRing</c>. Preserves North Africa's
    /// legacy <c>16° &lt;= lat &lt; 35.5°</c> rock-only rule strictly within Sahara/Arabia longitudes
    /// (<c>-18°..60° E</c>) and suppresses temperate grass across Southern Hemisphere deserts.
    /// </summary>
    public static bool IsAridGroundClutter(double lonDeg, double latDeg)
    {
        if (!double.IsFinite(lonDeg) || !double.IsFinite(latDeg))
        {
            return false;
        }

        double lon = WrapLonDeg(lonDeg);
        if (latDeg >= 16.0 && latDeg < 35.5 && lon >= -18.0 && lon <= 60.0)
        {
            return true;
        }

        return latDeg < -18.0 && AridClimateFactor(lon, latDeg) >= 0.5;
    }

    private static double SmoothStep(double edge0, double edge1, double x)
    {
        double span = edge1 - edge0;
        if (span <= 0.0)
        {
            return x >= edge1 ? 1.0 : 0.0;
        }

        double t = DeterministicMath.Clamp((x - edge0) / span, 0.0, 1.0);
        return t * t * (3.0 - 2.0 * t);
    }
}
