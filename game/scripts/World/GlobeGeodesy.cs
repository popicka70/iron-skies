using System;
using System.Runtime.CompilerServices;
using System.Threading;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.Game.World;

// Angular API in radians, distances and ellipsoidal heights in metres.
internal static class GlobeGeodesy
{
    internal const double Degrees = Math.PI / 180;
    internal const double A = 6378137;
    internal const double F = 1 / 298.257223563;
    internal const double E2 = F * (2 - F);
    private const double N = F / (2 - F);
    private const double N2 = N * N, N3 = N2 * N, N4 = N3 * N, N5 = N4 * N, N6 = N5 * N;
    internal readonly record struct Projection(
        string Crs,
        double CentralMeridianDeg,
        double FalseEasting,
        double FalseNorthing)
    {
        internal double MeridianRad => CentralMeridianDeg * Degrees;
    }

    internal static readonly Projection EuropeUtm30N = new("EPSG:32630", -3.0, 500000.0, 0.0);
    internal static readonly Projection SolomonsUtm57S = new("EPSG:32757", 159.0, 500000.0, 10000000.0);

    private static Projection _activeProjection = EuropeUtm30N;
    private static GlobeCoordinateMode _coordinateMode = GlobeCoordinateMode.RegionalUtm;
    private static long _universalModeUtmCalls;
    private static double _meridian = -3 * Degrees;
    private static double _falseEast = 500000;
    private static double _falseNorth = 0;
    private static double _sinMeridian = Math.Sin(-3 * Degrees);
    private static double _cosMeridian = Math.Cos(-3 * Degrees);

    internal static Projection ActiveProjection => _activeProjection;
    internal static GlobeCoordinateMode CoordinateMode => _coordinateMode;
    internal static long UniversalModeUtmCalls => Interlocked.Read(ref _universalModeUtmCalls);

    internal static void SetCoordinateMode(GlobeCoordinateMode mode)
    {
        _coordinateMode = mode;
        if (mode == GlobeCoordinateMode.UniversalTangent)
        {
            Interlocked.Exchange(ref _universalModeUtmCalls, 0);
        }
    }

    internal static void ResetUniversalUtmCallCounter() =>
        Interlocked.Exchange(ref _universalModeUtmCalls, 0);

    internal static double WrapLongitudeDeg(double lonDeg) => GlobeTangentAnchor.WrapLonDeg(lonDeg);

    internal static Frame AnchorTangent(Geodetic p)
    {
        GlobeTangentAnchor.TrueEnuFrame(
            p.Latitude, p.Longitude, p.Height,
            out Vec3 origin, out Vec3 east, out Vec3 north, out Vec3 up, out _);
        return new Frame(origin, east, north, up);
    }

    internal static Projection ProjectionForCrs(string? crs)
    {
        if (!string.IsNullOrWhiteSpace(crs))
        {
            string trimmed = crs.Trim();
            if (trimmed.StartsWith("EPSG:", StringComparison.OrdinalIgnoreCase)
                && int.TryParse(trimmed.AsSpan(5), out int epsg))
            {
                if (epsg == 32630) return EuropeUtm30N;
                if (epsg == 32757) return SolomonsUtm57S;
                if (epsg is >= 32601 and <= 32660)
                {
                    int zone = epsg - 32600;
                    return new Projection($"EPSG:{epsg}", (zone - 1) * 6.0 - 177.0, 500000.0, 0.0);
                }

                if (epsg is >= 32701 and <= 32760)
                {
                    int zone = epsg - 32700;
                    return new Projection($"EPSG:{epsg}", (zone - 1) * 6.0 - 177.0, 500000.0, 10000000.0);
                }
            }
        }

        return EuropeUtm30N;
    }

    internal static void SetActiveCrs(string? crs) => SetActiveProjection(ProjectionForCrs(crs));

    internal static void SetActiveProjection(Projection projection)
    {
        _activeProjection = projection;
        _meridian = projection.MeridianRad;
        _falseEast = projection.FalseEasting;
        _falseNorth = projection.FalseNorthing;
        _sinMeridian = Math.Sin(_meridian);
        _cosMeridian = Math.Cos(_meridian);
    }

    private const double K0 = 0.9996;
    private const double GridRadius = K0 * A / (1 + N) * (1 + N2 / 4 + N4 / 64 + N6 / 256);
    private static readonly double E = Math.Sqrt(E2);
    private const double MaxLatitudeTangent = 11.430052302761348;
    private const double MaxLongitudeTangent = 1.4281480067421144;

    // Sixth-order Krüger series (Karney, Transverse Mercator).
    private static readonly double[] Alpha =
    {
        N/2 - 2*N2/3 + 5*N3/16 + 41*N4/180 - 127*N5/288 + 7891*N6/37800,
        13*N2/48 - 3*N3/5 + 557*N4/1440 + 281*N5/630 - 1983433*N6/1935360,
        61*N3/240 - 103*N4/140 + 15061*N5/26880 + 167603*N6/181440,
        49561*N4/161280 - 179*N5/168 + 6601661*N6/7257600,
        34729*N5/80640 - 3418889*N6/1995840,
        212378941*N6/319334400,
    };
    private static readonly double[] Beta =
    {
        N/2 - 2*N2/3 + 37*N3/96 - N4/360 - 81*N5/512 + 96199*N6/604800,
        N2/48 + N3/15 - 437*N4/1440 + 46*N5/105 - 1118711*N6/3870720,
        17*N3/480 - 37*N4/840 - 209*N5/4480 + 5569*N6/90720,
        4397*N4/161280 - 11*N5/504 - 830251*N6/7257600,
        4583*N5/161280 - 108847*N6/3991680,
        20648693*N6/638668800,
    };

    internal readonly record struct Geodetic(double Latitude, double Longitude, double Height)
    {
        internal static Geodetic FromDegrees(double latitude, double longitude, double height = 0) =>
            new(latitude * Degrees, longitude * Degrees, height);
    }

    internal readonly record struct Utm(double East, double North, double Scale, double Convergence);

    internal readonly record struct Frame(Vec3 Origin, Vec3 East, Vec3 North, Vec3 Up)
    {
        internal Vec3 ToLocal(Vec3 ecef) => ToLocalVector(ecef - Origin);
        internal Vec3 ToLocalVector(Vec3 v) => new(v.Dot(East), v.Dot(North), v.Dot(Up));
        internal Vec3 ToEcef(Vec3 local) => Origin + ToEcefVector(local);
        internal Vec3 ToEcefVector(Vec3 v) => East * v.X + North * v.Y + Up * v.Z;
    }

    internal static Vec3 ToEcef(Geodetic p)
    {
        var (sin, cos) = SinCos(p.Latitude);
        var (sinLon, cosLon) = SinCos(p.Longitude);
        double radius = A / Math.Sqrt(1 - E2 * sin * sin);
        return new((radius + p.Height) * cos * cosLon,
            (radius + p.Height) * cos * sinLon, (radius * (1 - E2) + p.Height) * sin);
    }

    internal static Geodetic FromEcef(Vec3 p)
    {
        double horizontal = Math.Sqrt(p.X * p.X + p.Y * p.Y);
        if (horizontal == 0)
        {
            if (p.Z == 0) throw new ArgumentOutOfRangeException(nameof(p), "ECEF centre has no local frame.");
            return new(Math.CopySign(Math.PI / 2, p.Z), 0, Math.Abs(p.Z) - A * (1 - F));
        }
        double latitude = Atan2(p.Z, horizontal * (1 - E2));
        for (int i = 0; i < 6; i++)
        {
            double sin = SinCos(latitude).Sin;
            double radius = A / Math.Sqrt(1 - E2 * sin * sin);
            latitude = Atan2(p.Z + E2 * radius * sin, horizontal);
        }
        var (s, c) = SinCos(latitude);
        double height = horizontal * c + p.Z * s - A * Math.Sqrt(1 - E2 * s * s);
        return new(latitude, Atan2(p.Y, p.X), height);
    }

    internal static Frame Tangent(Geodetic p, double convergence = 0)
    {
        var (s, c) = SinCos(p.Latitude);
        var (sl, cl) = SinCos(p.Longitude);
        Vec3 east = new(-sl, cl, 0);
        Vec3 north = new(-s * cl, -s * sl, c);
        var (sg, cg) = SinCos(convergence);
        return new(ToEcef(p), east * cg - north * sg, east * sg + north * cg, new(c * cl, c * sl, s));
    }

    internal static Utm Project(Geodetic p) => Project(p, _activeProjection);

    internal static Utm Project(Geodetic p, Projection projection)
    {
        if (!TryProject(p, projection, out Utm utm))
        {
            double lam = p.Longitude - projection.MeridianRad;
            lam -= 2 * Math.PI * DeterministicMath.Floor(lam / (2 * Math.PI) + 0.5);
            CheckGridLatitudeLongitude(p.Latitude, lam);
            throw new ArgumentOutOfRangeException(nameof(p), $"Outside supported extended {projection.Crs} grid.");
        }

        return utm;
    }

    internal static bool TryProject(Geodetic p, out Utm utm) => TryProject(p, _activeProjection, out utm);

    internal static bool TryProject(Geodetic p, Projection projection, out Utm utm) =>
        TryProjectCore(p, projection, countAsUniversalLeak: true, out utm);

    internal static bool TryProjectRegionalZone(Geodetic p, Projection projection, out Utm utm) =>
        TryProjectCore(p, projection, countAsUniversalLeak: false, out utm);

    private static bool TryProjectCore(Geodetic p, Projection projection, bool countAsUniversalLeak, out Utm utm)
    {
        if (countAsUniversalLeak && _coordinateMode == GlobeCoordinateMode.UniversalTangent)
            Interlocked.Increment(ref _universalModeUtmCalls);
        if (!double.IsFinite(p.Latitude) || !double.IsFinite(p.Longitude))
        {
            utm = default;
            return false;
        }

        double lam = p.Longitude - projection.MeridianRad;
        lam -= 2 * Math.PI * DeterministicMath.Floor(lam / (2 * Math.PI) + 0.5);
        if (!(Math.Abs(p.Latitude) <= 85 * Degrees && Math.Abs(lam) <= 55 * Degrees))
        {
            utm = default;
            return false;
        }

        var (sl, cl) = SinCos(lam);
        var (sin, cos) = SinCos(p.Latitude);
        double tau = sin / cos;
        double taup = InverseConformalTangent(tau);
        double den = Math.Sqrt(taup * taup + cl * cl);
        double xi0 = Atan2(taup, cl);
        double t = sl / den;
        double eta0 = DeterministicMath.Sign(t) *
            DeterministicMath.Log(DeterministicMath.Abs(t) + Math.Sqrt(1 + t * t));
        double xi = xi0, eta = eta0, real = 1, imag = 0;
        var (s2, c2) = SinCos(2 * xi0);
        var (sh2, ch2) = SinhCosh(2 * eta0);
        double s = s2, c = c2, sh = sh2, ch = ch2;
        for (int i = 0; i < Alpha.Length; i++)
        {
            int j = 2 * (i + 1);
            xi += Alpha[i] * s * ch;
            eta += Alpha[i] * c * sh;
            real += j * Alpha[i] * c * ch;
            imag += j * Alpha[i] * s * sh;
            (s, c) = (s * c2 + c * s2, c * c2 - s * s2);
            (sh, ch) = (sh * ch2 + ch * sh2, ch * ch2 + sh * sh2);
        }
        double scale = GridRadius / A * Math.Sqrt((1 - E2 * sin * sin) * (1 + tau * tau))
            / den * Math.Sqrt(real * real + imag * imag);
        double gamma = Atan2(sl * taup, cl * Math.Sqrt(1 + taup * taup)) + Atan2(imag, real);
        utm = new(projection.FalseEasting + GridRadius * eta, projection.FalseNorthing + GridRadius * xi, scale, gamma);
        return true;
    }

    internal static Geodetic Unproject(double east, double north, double height = 0) =>
        Unproject(east, north, _activeProjection, height);

    internal static Geodetic Unproject(double east, double north, Projection projection, double height = 0)
    {
        var (tau, sh, cx, _, _) = Inverse(east, north, false, projection);
        return new(Atan2(tau, 1), projection.MeridianRad + Atan2(sh, cx), height);
    }

    internal static bool TryUnproject(double east, double north, out Geodetic result, double height = 0) =>
        TryUnproject(east, north, _activeProjection, out result, height);

    internal static bool TryUnproject(double east, double north, Projection projection, out Geodetic result, double height = 0)
    {
        if (!TryInverse(east, north, false, projection, out var inv, countAsUniversalLeak: true))
        {
            result = default;
            return false;
        }

        result = new(Atan2(inv.Tau, 1), projection.MeridianRad + Atan2(inv.Sh, inv.Cx), height);
        return true;
    }

    internal static bool TryUnprojectRegionalZone(double east, double north, Projection projection, out Geodetic result, double height = 0)
    {
        if (!TryInverse(east, north, false, projection, out var inv, countAsUniversalLeak: false))
        {
            result = default;
            return false;
        }

        result = new(Atan2(inv.Tau, 1), projection.MeridianRad + Atan2(inv.Sh, inv.Cx), height);
        return true;
    }

    internal static Unit AnchorRegionalZone(double east, double north, Projection projection, GlobeDatum? datum = null)
    {
        if (!TryUnprojectRegionalZone(east, north, projection, out Geodetic geo)
            || !TryProjectRegionalZone(geo, projection, out Utm u))
        {
            throw new ArgumentOutOfRangeException(nameof(east), $"Outside regional zone {projection.Crs} bounds.");
        }

        double h = datum?.Undulation(geo.Latitude, geo.Longitude, renderEdge: true) ?? 0.0;
        Frame frame = Tangent(geo with { Height = h }, u.Convergence);
        return new(frame, 1.0 / u.Scale);
    }

    internal static Unit AnchorRegionalZone(double east, double north, Projection projection, GlobeDatum? datum,
        out double latitudeRad, out double longitudeRad)
    {
        if (!TryUnprojectRegionalZone(east, north, projection, out Geodetic geo)
            || !TryProjectRegionalZone(geo, projection, out Utm u))
        {
            throw new ArgumentOutOfRangeException(nameof(east), $"Outside regional zone {projection.Crs} bounds.");
        }

        latitudeRad = geo.Latitude;
        longitudeRad = geo.Longitude;
        double h = datum?.Undulation(geo.Latitude, geo.Longitude, renderEdge: true) ?? 0.0;
        Frame frame = Tangent(geo with { Height = h }, u.Convergence);
        return new(frame, 1.0 / u.Scale);
    }

    internal static Frame GridSurface(double east, double north, GlobeDatum? datum = null) =>
        GridSurface(east, north, datum, out _, out _);

    // The inverse series derivative gives grid convergence without a forward projection.
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    internal static Frame GridSurface(double east, double north, GlobeDatum? datum,
        out double latitude, out double longitude)
    {
        var (tau, sh, cx, sg, cg) = Inverse(east, north, true, _activeProjection);
        double c = 1 / Math.Sqrt(1 + tau * tau), s = tau * c;
        double invLon = 1 / Math.Sqrt(sh * sh + cx * cx);
        double sl = (sh * _cosMeridian + cx * _sinMeridian) * invLon;
        double cl = (cx * _cosMeridian - sh * _sinMeridian) * invLon;
        double r = A / Math.Sqrt(1 - E2 * s * s);
        Vec3 up = new(c * cl, c * sl, s);
        Vec3 trueEast = new(-sl, cl, 0), trueNorth = new(-s * cl, -s * sl, c);
        latitude = Math.Atan(tau);
        longitude = _meridian + Math.Atan2(sh, cx);
        double h = datum?.Undulation(latitude, longitude, renderEdge: true) ?? 0;
        return new(new((r + h) * c * cl, (r + h) * c * sl, (r * (1 - E2) + h) * s),
            trueEast * cg - trueNorth * sg, trueEast * sg + trueNorth * cg, up);
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static (double Tau, double Sh, double Cx, double SinGamma, double CosGamma)
        Inverse(double east, double north, bool tangent, Projection projection)
    {
        if (!TryInverse(east, north, tangent, projection, out var result))
            throw new ArgumentOutOfRangeException(nameof(east), $"Outside supported extended {projection.Crs} grid.");
        return result;
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static bool TryInverse(
        double east, double north, bool tangent, Projection projection,
        out (double Tau, double Sh, double Cx, double SinGamma, double CosGamma) result,
        bool countAsUniversalLeak = true)
    {
        if (countAsUniversalLeak && _coordinateMode == GlobeCoordinateMode.UniversalTangent)
            Interlocked.Increment(ref _universalModeUtmCalls);
        double xi = (north - projection.FalseNorthing) / GridRadius;
        double eta = (east - projection.FalseEasting) / GridRadius;
        if (!double.IsFinite(xi) || !double.IsFinite(eta) || Math.Abs(xi) > Math.PI / 2 || Math.Abs(eta) > 1)
        {
            result = default;
            return false;
        }
        double xi0 = xi, eta0 = eta;
        var (sin2Xi, cos2Xi) = tangent ? Math.SinCos(2 * xi) : SinCos(2 * xi);
        double sinh2Eta, cosh2Eta;
        if (tangent)
        {
            sinh2Eta = Math.Sinh(2 * eta);
            cosh2Eta = Math.Sqrt(1 + sinh2Eta * sinh2Eta);
        }
        else
        {
            (sinh2Eta, cosh2Eta) = SinhCosh(2 * eta);
        }
        double s = sin2Xi, c = cos2Xi, sh = sinh2Eta, ch = cosh2Eta;
        double real = 1, imag = 0;
        for (int i = 0; i < Beta.Length; i++)
        {
            double b = Beta[i];
            xi0 -= b * s * ch;
            eta0 -= b * c * sh;
            if (tangent)
            {
                double derivative = 2 * (i + 1) * b;
                real -= derivative * c * ch;
                imag += derivative * s * sh;
            }
            (s, c) = (s * cos2Xi + c * sin2Xi, c * cos2Xi - s * sin2Xi);
            (sh, ch) = (sh * cosh2Eta + ch * sinh2Eta, ch * cosh2Eta + sh * sinh2Eta);
        }
        var (sx, cx) = tangent ? Math.SinCos(xi0) : SinCos(xi0);
        sh = tangent ? Math.Sinh(eta0) : SinhCosh(eta0).Sinh;
        double taup = sx / Math.Sqrt(sh * sh + cx * cx);
        double tau = taup / (1 - E2);
        for (int i = 0; i < 4; i++)
        {
            double estimate = InverseConformalTangent(tau);
            double correction = (taup - estimate) * (1 + (1 - E2) * tau * tau)
                / ((1 - E2) * Math.Sqrt(1 + tau * tau) * Math.Sqrt(1 + estimate * estimate));
            tau += correction;
            if (tangent && Math.Abs(correction) <= 2e-15 * Math.Max(1, Math.Abs(tau)))
                break;
        }
        if (!(Math.Abs(tau) <= MaxLatitudeTangent && cx > 0 && Math.Abs(sh) <= cx * MaxLongitudeTangent))
        {
            result = default;
            return false;
        }
        if (!tangent)
        {
            result = (tau, sh, cx, 0, 1);
            return true;
        }
        double x = cx * Math.Sqrt(1 + sh * sh), y = sx * sh;
        double invLength = 1 / Math.Sqrt((x * x + y * y) * (real * real + imag * imag));
        result = (tau, sh, cx, (y * real + x * imag) * invLength, (x * real - y * imag) * invLength);
        return true;
    }

    internal static (double Sin, double Cos) SinCos(double x)
    {
        // Geodesy needs sub-micrometre Earth-radius round trips. Reduce to
        // [-pi/4, pi/4] before the fixed-order sine and cosine series.
        const double halfPi = Math.PI / 2;
        int quadrant = (int)DeterministicMath.Floor(x / halfPi + 0.5);
        double r = x - quadrant * halfPi, r2 = -r * r;
        double s = r, c = 1, st = r, ct = 1;
        for (int i = 2; i <= 18; i += 2)
        {
            ct *= r2 / (i * (i - 1));
            st *= r2 / (i * (i + 1));
            c += ct;
            s += st;
        }
        return (quadrant & 3) switch
        {
            0 => (s, c),
            1 => (c, -s),
            2 => (-s, -c),
            _ => (-c, s),
        };
    }

    private static (double Sinh, double Cosh) SinhCosh(double x)
    {
        double s = x, c = 1, st = x, ct = 1, x2 = x * x;
        for (int i = 2; i <= 24; i += 2)
        {
            ct *= x2 / (i * (i - 1));
            st *= x2 / (i * (i + 1));
            c += ct;
            s += st;
        }
        return (s, c);
    }

    internal static double PreciseAtan2(double y, double x) => Atan2(y, x);

    private static double Atan2(double y, double x)
    {
        if (x == 0 && y == 0) return 0;
        double ax = Math.Abs(x), ay = Math.Abs(y);
        bool steep = ay > ax;
        double t = steep ? ax / ay : ay / ax;
        // Two half-angle reductions bound t by tan(pi/16).
        t /= 1 + Math.Sqrt(1 + t * t);
        t /= 1 + Math.Sqrt(1 + t * t);
        double sum = t, term = t, t2 = -t * t;
        for (int i = 3; i <= 23; i += 2)
        {
            term *= t2;
            sum += term / i;
        }
        double angle = steep ? Math.PI / 2 - 4 * sum : 4 * sum;
        if (x < 0) angle = Math.PI - angle;
        return y < 0 ? -angle : angle;
    }

    private static double InverseConformalTangent(double tau)
    {
        double hypot = Math.Sqrt(1 + tau * tau);
        double x = E * tau / hypot, x2 = x * x;
        // For WGS84 |x| <= 0.082 and |y| <= 0.007. The omitted terms
        // of atanh(x) and sinh(y) are below double precision for sigma.
        double y = E * x * (1 + x2 * (1.0 / 3 + x2 * (1.0 / 5 + x2 * (1.0 / 7
            + x2 * (1.0 / 9 + x2 * (1.0 / 11 + x2 / 13))))));
        double y2 = y * y;
        double sigma = y * (1 + y2 * (1.0 / 6 + y2 * (1.0 / 120 + y2 / 5040)));
        return tau * Math.Sqrt(1 + sigma * sigma) - sigma * hypot;
    }

    internal static bool IsWithinProjection(double latDeg, double lonDeg, Projection? projection = null)
    {
        if (Math.Abs(latDeg) > 85.0)
            return false;
        double dLon = (lonDeg - (projection ?? ActiveProjection).CentralMeridianDeg + 540.0) % 360.0 - 180.0;
        return Math.Abs(dLon) <= 55.0;
    }

    private static void CheckGridLatitudeLongitude(double latitude, double deltaLongitude)
    {
        if (!(Math.Abs(latitude) <= 85 * Degrees && Math.Abs(deltaLongitude) <= 55 * Degrees))
            throw new ArgumentOutOfRangeException(nameof(deltaLongitude), "Outside supported extended UTM grid.");
    }

    internal readonly record struct Unit(Frame Basis, double MetresPerGridMetre)
    {
        internal Vec3 Place(double eastOffset, double northOffset, double height) =>
            Basis.ToEcef(new(eastOffset * MetresPerGridMetre, northOffset * MetresPerGridMetre, height));
    }

    internal static Unit Anchor(double east, double north)
    {
        Geodetic p = Unproject(east, north);
        Utm u = Project(p);
        return new(Tangent(p, u.Convergence), 1 / u.Scale);
    }
}
