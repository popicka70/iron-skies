using System;
using System.Runtime.CompilerServices;
using IronSkies.FlightModel.Math;

namespace IronSkies.Game.World;

// Angular API in radians, distances and ellipsoidal heights in metres.
internal static class GlobeGeodesy
{
    internal const double Degrees = Math.PI / 180;
    internal const double A = 6378137;
    private const double F = 1 / 298.257223563;
    private const double E2 = F * (2 - F);
    private const double N = F / (2 - F);
    private const double N2 = N * N, N3 = N2 * N, N4 = N3 * N, N5 = N4 * N, N6 = N5 * N;
    private const double K0 = 0.9996;
    private const double Meridian = -3 * Degrees;
    private const double FalseEast = 500000;
    private const double GridRadius = K0 * A / (1 + N) * (1 + N2 / 4 + N4 / 64 + N6 / 256);
    private static readonly double E = Math.Sqrt(E2);
    private static readonly double SinMeridian = Math.Sin(Meridian), CosMeridian = Math.Cos(Meridian);
    private static readonly double MaxLatitudeTangent = Math.Tan(85 * Degrees);
    private static readonly double MaxLongitudeTangent = Math.Tan(55 * Degrees);

    // Sixth-order Krüger series (Karney, Transverse Mercator with an accuracy of a few nanometers).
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
        var (sin, cos) = Math.SinCos(p.Latitude);
        var (sinLon, cosLon) = Math.SinCos(p.Longitude);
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
        double latitude = Math.Atan2(p.Z, horizontal * (1 - E2));
        for (int i = 0; i < 6; i++)
        {
            double sin = Math.Sin(latitude);
            double radius = A / Math.Sqrt(1 - E2 * sin * sin);
            latitude = Math.Atan2(p.Z + E2 * radius * sin, horizontal);
        }
        var (s, c) = Math.SinCos(latitude);
        double height = horizontal * c + p.Z * s - A * Math.Sqrt(1 - E2 * s * s);
        return new(latitude, Math.Atan2(p.Y, p.X), height);
    }

    internal static Frame Tangent(Geodetic p, double convergence = 0)
    {
        var (s, c) = Math.SinCos(p.Latitude);
        var (sl, cl) = Math.SinCos(p.Longitude);
        Vec3 east = new(-sl, cl, 0);
        Vec3 north = new(-s * cl, -s * sl, c);
        var (sg, cg) = Math.SinCos(convergence);
        return new(ToEcef(p), east * cg - north * sg, east * sg + north * cg, new(c * cl, c * sl, s));
    }

    internal static Utm Project(Geodetic p)
    {
        double lam = Math.IEEERemainder(p.Longitude - Meridian, 2 * Math.PI);
        CheckGridLatitudeLongitude(p.Latitude, lam);
        var (sl, cl) = Math.SinCos(lam);
        double tau = Math.Tan(p.Latitude);
        double taup = ConformalTangent(tau);
        double den = Math.Sqrt(taup * taup + cl * cl);
        double xi0 = Math.Atan2(taup, cl);
        double eta0 = Math.Asinh(sl / den);
        double xi = xi0, eta = eta0, real = 1, imag = 0;
        for (int i = 0; i < Alpha.Length; i++)
        {
            int j = 2 * (i + 1);
            var (s, c) = Math.SinCos(j * xi0);
            double sh = Math.Sinh(j * eta0), ch = Math.Cosh(j * eta0);
            xi += Alpha[i] * s * ch;
            eta += Alpha[i] * c * sh;
            real += j * Alpha[i] * c * ch;
            imag += j * Alpha[i] * s * sh;
        }
        double sin = Math.Sin(p.Latitude);
        double scale = GridRadius / A * Math.Sqrt((1 - E2 * sin * sin) * (1 + tau * tau))
            / den * Math.Sqrt(real * real + imag * imag);
        double gamma = Math.Atan2(sl * taup, cl * Math.Sqrt(1 + taup * taup)) + Math.Atan2(imag, real);
        return new(FalseEast + GridRadius * eta, GridRadius * xi, scale, gamma);
    }

    internal static Geodetic Unproject(double east, double north, double height = 0)
    {
        var (tau, sh, cx, _, _) = Inverse(east, north, false);
        return new(Math.Atan(tau), Meridian + Math.Atan2(sh, cx), height);
    }

    // The inverse series derivative gives grid convergence without a forward
    // projection. Return its sine/cosine directly for mesh tangent frames.
    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    internal static Frame GridSurface(double east, double north)
    {
        var (tau, sh, cx, sg, cg) = Inverse(east, north, true);
        double c = 1 / Math.Sqrt(1 + tau * tau), s = tau * c;
        double invLon = 1 / Math.Sqrt(sh * sh + cx * cx);
        double sl = (sh * CosMeridian + cx * SinMeridian) * invLon;
        double cl = (cx * CosMeridian - sh * SinMeridian) * invLon;
        double r = A / Math.Sqrt(1 - E2 * s * s);
        Vec3 up = new(c * cl, c * sl, s);
        Vec3 trueEast = new(-sl, cl, 0), trueNorth = new(-s * cl, -s * sl, c);
        return new(new(r * c * cl, r * c * sl, r * (1 - E2) * s),
            trueEast * cg - trueNorth * sg, trueEast * sg + trueNorth * cg, up);
    }

    [MethodImpl(MethodImplOptions.AggressiveOptimization)]
    private static (double Tau, double Sh, double Cx, double SinGamma, double CosGamma)
        Inverse(double east, double north, bool tangent)
    {
        double xi = north / GridRadius, eta = (east - FalseEast) / GridRadius;
        if (!double.IsFinite(xi) || !double.IsFinite(eta) || Math.Abs(xi) > Math.PI / 2 || Math.Abs(eta) > 1)
            throw new ArgumentOutOfRangeException(nameof(east), "Outside extended EPSG:32630 prototype domain.");
        double xi0 = xi, eta0 = eta;
        var (sin2Xi, cos2Xi) = Math.SinCos(2 * xi);
        double sinh2Eta = Math.Sinh(2 * eta), cosh2Eta = Math.Sqrt(1 + sinh2Eta * sinh2Eta);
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
        var (sx, cx) = Math.SinCos(xi0);
        sh = Math.Sinh(eta0);
        double taup = sx / Math.Sqrt(sh * sh + cx * cx);
        double tau = taup / (1 - E2);
        for (int i = 0; i < 4; i++)
        {
            double estimate = InverseConformalTangent(tau);
            double correction = (taup - estimate) * (1 + (1 - E2) * tau * tau)
                / ((1 - E2) * Math.Sqrt(1 + tau * tau) * Math.Sqrt(1 + estimate * estimate));
            tau += correction;
            if (Math.Abs(correction) <= 2e-15 * Math.Max(1, Math.Abs(tau)))
                break;
        }
        if (!(Math.Abs(tau) <= MaxLatitudeTangent && cx > 0 && Math.Abs(sh) <= cx * MaxLongitudeTangent))
            throw new ArgumentOutOfRangeException(nameof(east), "Outside extended EPSG:32630 prototype domain.");
        if (!tangent)
            return (tau, sh, cx, 0, 1);
        double x = cx * Math.Sqrt(1 + sh * sh), y = sx * sh;
        double invLength = 1 / Math.Sqrt((x * x + y * y) * (real * real + imag * imag));
        return (tau, sh, cx, (y * real + x * imag) * invLength, (x * real - y * imag) * invLength);
    }

    private static double ConformalTangent(double tau)
    {
        double hypot = Math.Sqrt(1 + tau * tau);
        double sigma = Math.Sinh(E * Math.Atanh(E * tau / hypot));
        return tau * Math.Sqrt(1 + sigma * sigma) - sigma * hypot;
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

    private static void CheckGridLatitudeLongitude(double latitude, double deltaLongitude)
    {
        if (!(Math.Abs(latitude) <= 85 * Degrees && Math.Abs(deltaLongitude) <= 55 * Degrees))
            throw new ArgumentOutOfRangeException(nameof(deltaLongitude), "Outside extended EPSG:32630 prototype domain.");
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
