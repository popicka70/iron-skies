using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.World;

/// <summary>
/// Selects whether the round-Earth globe operates in legacy regional Transverse Mercator
/// mode (<see cref="RegionalUtm"/>) or projection-free universal WGS84 tangent mode
/// (<see cref="UniversalTangent"/>, ADR-0076 / Spec 0191).
/// </summary>
public enum GlobeCoordinateMode
{
    RegionalUtm = 0,
    UniversalTangent = 1,
}

/// <summary>
/// Projection-free, singularity-free WGS84 ray-ellipsoid local tangent anchor (ADR-0076 / Spec 0191).
/// Pure IEEE-754 <see langword="double"/> with deterministic polynomial transcendentals: zero
/// <see cref="System.Math"/> transcendentals, zero <see langword="float"/>, zero FMA, zero
/// parallelism, and zero heap allocations.
/// </summary>
public readonly struct GlobeTangentAnchor
{
    public const double SemiMajorAxisMeters = 6_378_137.0;
    public const double Flattening = 1.0 / 298.257223563;
    public const double SemiMinorAxisMeters = SemiMajorAxisMeters * (1.0 - Flattening);
    public const double EccentricitySquared = Flattening * (2.0 - Flattening);

    private const double InvASq = 1.0 / (SemiMajorAxisMeters * SemiMajorAxisMeters);
    private const double InvBSq = 1.0 / (SemiMinorAxisMeters * SemiMinorAxisMeters);

    public const double DegToRad = DeterministicMath.DegToRad;
    public const double RadToDeg = 180.0 / DeterministicMath.Pi;

    public const double WindowHalfExtentMeters = 512_000.0;
    public const double DefaultRecenterHysteresisMeters = 320_000.0;
    public const double PoleCapLatitudeDeg = 89.99;
    public const double PoleCapLatitudeRad = PoleCapLatitudeDeg * DegToRad;

    public double LatitudeRad { get; }
    public double LongitudeRad { get; }
    public bool IsPolarCap { get; }
    public Vec3 Origin { get; }
    public Vec3 East { get; }
    public Vec3 North { get; }
    public Vec3 Up { get; }
    private readonly double _originDotUp;

    private GlobeTangentAnchor(
        double latitudeRad,
        double longitudeRad,
        bool isPolarCap,
        Vec3 origin,
        Vec3 east,
        Vec3 north,
        Vec3 up)
    {
        LatitudeRad = latitudeRad;
        LongitudeRad = longitudeRad;
        IsPolarCap = isPolarCap;
        Origin = origin;
        East = east;
        North = north;
        Up = up;
        _originDotUp = origin.Dot(up);
    }

    public double LatitudeDeg => LatitudeRad * RadToDeg;
    public double LongitudeDeg => LongitudeRad * RadToDeg;

    public static GlobeTangentAnchor FromGeodetic(double latitudeRad, double longitudeRad)
    {
        double clampedLat = DeterministicMath.Clamp(latitudeRad, -DeterministicMath.HalfPi, DeterministicMath.HalfPi);
        double wrappedLon = WrapLonRad(longitudeRad);
        TrueEnuFrame(
            clampedLat,
            wrappedLon,
            heightMeters: 0.0,
            out Vec3 origin,
            out Vec3 east,
            out Vec3 north,
            out Vec3 up,
            out bool isPolarCap);
        return new GlobeTangentAnchor(clampedLat, wrappedLon, isPolarCap, origin, east, north, up);
    }

    public static GlobeTangentAnchor FromDegrees(double latitudeDeg, double longitudeDeg) =>
        FromGeodetic(latitudeDeg * DegToRad, longitudeDeg * DegToRad);

    public static GlobeTangentAnchor FromEcef(Vec3 ecef)
    {
        FromEcefGeodetic(ecef, out double latRad, out double lonRad, out _);
        return FromGeodetic(latRad, lonRad);
    }

    /// <summary>Wraps radians into <c>(-pi, pi]</c>.</summary>
    public static double WrapLonRad(double longitudeRad)
    {
        if (!double.IsFinite(longitudeRad))
        {
            return 0.0;
        }

        double wrapped = longitudeRad - DeterministicMath.TwoPi
            * DeterministicMath.Floor((longitudeRad + DeterministicMath.Pi) / DeterministicMath.TwoPi);
        if (wrapped <= -DeterministicMath.Pi)
        {
            wrapped += DeterministicMath.TwoPi;
        }
        else if (wrapped > DeterministicMath.Pi)
        {
            wrapped -= DeterministicMath.TwoPi;
        }

        return wrapped;
    }

    /// <summary>Wraps degrees into <c>(-180, 180]</c>.</summary>
    public static double WrapLonDeg(double longitudeDeg)
    {
        if (!double.IsFinite(longitudeDeg))
        {
            return 0.0;
        }

        double wrapped = longitudeDeg - 360.0 * DeterministicMath.Floor((longitudeDeg + 180.0) / 360.0);
        if (wrapped <= -180.0)
        {
            wrapped += 360.0;
        }
        else if (wrapped > 180.0)
        {
            wrapped -= 360.0;
        }

        return wrapped;
    }

    /// <summary>
    /// Unwraps <paramref name="longitudeDeg"/> relative to this anchor's longitude so values
    /// stay continuous across the ±180° Antimeridian/Date Line.
    /// </summary>
    public double UnwrapLonDeg(double longitudeDeg)
    {
        double anchorDeg = LongitudeDeg;
        double delta = WrapLonDeg(longitudeDeg - anchorDeg);
        return anchorDeg + delta;
    }

    /// <summary>
    /// Returns true when the tangent coordinates reach or exceed the super-anchor
    /// recenter hysteresis boundary (default 320 km inside the ±512 km window).
    /// </summary>
    public bool ShouldRecenter(double x, double y, double hysteresisMeters = DefaultRecenterHysteresisMeters) =>
        DeterministicMath.Abs(x) >= hysteresisMeters || DeterministicMath.Abs(y) >= hysteresisMeters;

    /// <summary>
    /// Closed-form ray-ellipsoid unprojection from tangent metres <c>(x, y)</c> onto the WGS84
    /// ellipsoid surface <paramref name="surfaceEcef"/> (height = 0) and geodetic coordinates.
    /// </summary>
    public bool TryUnproject(
        double x,
        double y,
        out Vec3 surfaceEcef,
        out double latitudeRad,
        out double longitudeRad)
    {
        if (!TryUnprojectSurface(x, y, out surfaceEcef))
        {
            latitudeRad = 0.0;
            longitudeRad = 0.0;
            return false;
        }

        FromEcefGeodetic(surfaceEcef, out latitudeRad, out longitudeRad, out _);
        return true;
    }

    /// <summary>
    /// Closed-form ray-ellipsoid unprojection returning only the WGS84 ellipsoid point.
    /// </summary>
    public bool TryUnprojectSurface(double x, double y, out Vec3 surfaceEcef)
    {
        if (!double.IsFinite(x) || !double.IsFinite(y))
        {
            surfaceEcef = Vec3.Zero;
            return false;
        }

        Vec3 ray = Origin + East * x + North * y;
        double lenSq = ray.LengthSquared;
        if (!(lenSq > 0.0) || !double.IsFinite(lenSq))
        {
            surfaceEcef = Vec3.Zero;
            return false;
        }

        Vec3 u = ray * (1.0 / DeterministicMath.Sqrt(lenSq));
        double denom = (u.X * u.X + u.Y * u.Y) * InvASq + (u.Z * u.Z) * InvBSq;
        if (!(denom > 0.0) || !double.IsFinite(denom))
        {
            surfaceEcef = Vec3.Zero;
            return false;
        }

        double s = 1.0 / DeterministicMath.Sqrt(denom);
        surfaceEcef = u * s;
        return double.IsFinite(surfaceEcef.X) && double.IsFinite(surfaceEcef.Y) && double.IsFinite(surfaceEcef.Z);
    }

    /// <summary>
    /// Closed-form ray-ellipsoid projection from a WGS84 ECEF point onto this anchor's tangent
    /// plane (<c>x</c> East, <c>y</c> North). Rejects back-hemisphere points (<c>P0·Up &lt;= 0</c>).
    /// </summary>
    public bool TryProject(Vec3 ecef, out double x, out double y)
    {
        if (!double.IsFinite(ecef.X) || !double.IsFinite(ecef.Y) || !double.IsFinite(ecef.Z))
        {
            x = 0.0;
            y = 0.0;
            return false;
        }

        double pDotUp = ecef.Dot(Up);
        if (!(pDotUp > 0.0))
        {
            x = 0.0;
            y = 0.0;
            return false;
        }

        double t = _originDotUp / pDotUp;
        Vec3 q = ecef * t - Origin;
        x = q.Dot(East);
        y = q.Dot(North);
        if (!double.IsFinite(x) || !double.IsFinite(y))
        {
            x = 0.0;
            y = 0.0;
            return false;
        }

        return true;
    }

    /// <summary>
    /// Projects geodetic radians (on the WGS84 ellipsoid surface) onto this anchor's tangent plane.
    /// </summary>
    public bool TryProjectGeodetic(double latitudeRad, double longitudeRad, out double x, out double y) =>
        TryProject(ToEcef(latitudeRad, longitudeRad, 0.0), out x, out y);

    public Vec3 ToLocal(Vec3 ecef) => ToLocalVector(ecef - Origin);

    public Vec3 ToLocalVector(Vec3 v) => new(v.Dot(East), v.Dot(North), v.Dot(Up));

    public Vec3 ToEcef(Vec3 local) => Origin + ToEcefVector(local);

    public Vec3 ToEcefVector(Vec3 v) => East * v.X + North * v.Y + Up * v.Z;

    /// <summary>
    /// High-precision pure-polynomial WGS84 geodetic → ECEF conversion (~sub-nanometre round trip).
    /// </summary>
    public static Vec3 ToEcef(double latitudeRad, double longitudeRad, double heightMeters = 0.0)
    {
        SinCosPrecise(latitudeRad, out double sinLat, out double cosLat);
        SinCosPrecise(longitudeRad, out double sinLon, out double cosLon);
        double radius = SemiMajorAxisMeters / DeterministicMath.Sqrt(1.0 - EccentricitySquared * sinLat * sinLat);
        return new Vec3(
            (radius + heightMeters) * cosLat * cosLon,
            (radius + heightMeters) * cosLat * sinLon,
            (radius * (1.0 - EccentricitySquared) + heightMeters) * sinLat);
    }

    /// <summary>
    /// High-precision pure-polynomial WGS84 ECEF → geodetic conversion (exact at both poles).
    /// </summary>
    public static void FromEcefGeodetic(
        Vec3 p,
        out double latitudeRad,
        out double longitudeRad,
        out double heightMeters)
    {
        double horizontal = DeterministicMath.Sqrt(p.X * p.X + p.Y * p.Y);
        if (horizontal == 0.0)
        {
            if (p.Z == 0.0)
            {
                latitudeRad = 0.0;
                longitudeRad = 0.0;
                heightMeters = -SemiMinorAxisMeters;
                return;
            }

            latitudeRad = p.Z >= 0.0 ? DeterministicMath.HalfPi : -DeterministicMath.HalfPi;
            longitudeRad = 0.0;
            heightMeters = DeterministicMath.Abs(p.Z) - SemiMinorAxisMeters;
            return;
        }

        double lat = Atan2Precise(p.Z, horizontal * (1.0 - EccentricitySquared));
        for (int i = 0; i < 6; i++)
        {
            SinCosPrecise(lat, out double sin, out _);
            double radius = SemiMajorAxisMeters / DeterministicMath.Sqrt(1.0 - EccentricitySquared * sin * sin);
            lat = Atan2Precise(p.Z + EccentricitySquared * radius * sin, horizontal);
        }

        SinCosPrecise(lat, out double s, out double c);
        latitudeRad = lat;
        longitudeRad = Atan2Precise(p.Y, p.X);
        heightMeters = horizontal * c + p.Z * s
            - SemiMajorAxisMeters * DeterministicMath.Sqrt(1.0 - EccentricitySquared * s * s);
    }

    /// <summary>
    /// Orthonormal right-handed ECEF tangent basis at <paramref name="latitudeRad"/>,
    /// <paramref name="longitudeRad"/>, switching deterministically to a fixed prime-meridian
    /// basis inside the polar cap (<c>|lat| &gt; 89.99°</c>) to avoid <c>cos(lat) = 0</c> degeneracy.
    /// </summary>
    public static void TrueEnuFrame(
        double latitudeRad,
        double longitudeRad,
        double heightMeters,
        out Vec3 origin,
        out Vec3 east,
        out Vec3 north,
        out Vec3 up,
        out bool isPolarCap)
    {
        SinCosPrecise(latitudeRad, out double sinLat, out double cosLat);
        SinCosPrecise(longitudeRad, out double sinLon, out double cosLon);
        double radius = SemiMajorAxisMeters / DeterministicMath.Sqrt(1.0 - EccentricitySquared * sinLat * sinLat);
        origin = new Vec3(
            (radius + heightMeters) * cosLat * cosLon,
            (radius + heightMeters) * cosLat * sinLon,
            (radius * (1.0 - EccentricitySquared) + heightMeters) * sinLat);

        if (DeterministicMath.Abs(latitudeRad) > PoleCapLatitudeRad)
        {
            isPolarCap = true;
            if (latitudeRad >= 0.0)
            {
                east = new Vec3(0.0, 1.0, 0.0);
                north = new Vec3(-1.0, 0.0, 0.0);
                up = new Vec3(0.0, 0.0, 1.0);
            }
            else
            {
                east = new Vec3(0.0, 1.0, 0.0);
                north = new Vec3(1.0, 0.0, 0.0);
                up = new Vec3(0.0, 0.0, -1.0);
            }

            return;
        }

        isPolarCap = false;
        east = new Vec3(-sinLon, cosLon, 0.0);
        north = new Vec3(-sinLat * cosLon, -sinLat * sinLon, cosLat);
        up = new Vec3(cosLat * cosLon, cosLat * sinLon, sinLat);
    }

    // 18-term quadrant-reduced polynomial sin/cos matching GlobeGeodesy precision (~1e-16 rad)
    // using only IEEE-754 + - * / and DeterministicMath.Floor.
    public static void SinCosPrecise(double x, out double sinOut, out double cosOut)
    {
        const double halfPi = DeterministicMath.HalfPi;
        int quadrant = (int)DeterministicMath.Floor(x / halfPi + 0.5);
        double r = x - quadrant * halfPi;
        double r2 = -r * r;
        double s = r;
        double c = 1.0;
        double st = r;
        double ct = 1.0;
        for (int i = 2; i <= 18; i += 2)
        {
            ct *= r2 / (i * (i - 1));
            st *= r2 / (i * (i + 1));
            c += ct;
            s += st;
        }

        switch (quadrant & 3)
        {
            case 0:
                sinOut = s;
                cosOut = c;
                break;
            case 1:
                sinOut = c;
                cosOut = -s;
                break;
            case 2:
                sinOut = -s;
                cosOut = -c;
                break;
            default:
                sinOut = -c;
                cosOut = s;
                break;
        }
    }

    // Two half-angle reductions + 23-term arctan series matching GlobeGeodesy.PreciseAtan2 (~1e-16 rad).
    public static double Atan2Precise(double y, double x)
    {
        if (x == 0.0 && y == 0.0)
        {
            return 0.0;
        }

        double ax = DeterministicMath.Abs(x);
        double ay = DeterministicMath.Abs(y);
        bool steep = ay > ax;
        double t = steep ? ax / ay : ay / ax;
        t /= 1.0 + DeterministicMath.Sqrt(1.0 + t * t);
        t /= 1.0 + DeterministicMath.Sqrt(1.0 + t * t);
        double sum = t;
        double term = t;
        double t2 = -t * t;
        for (int i = 3; i <= 23; i += 2)
        {
            term *= t2;
            sum += term / i;
        }

        double angle = steep ? DeterministicMath.HalfPi - 4.0 * sum : 4.0 * sum;
        if (x < 0.0)
        {
            angle = DeterministicMath.Pi - angle;
        }

        return y < 0.0 ? -angle : angle;
    }
}
