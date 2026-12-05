using System;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

// Karney's auxiliary-sphere formulation (J. Geodesy 87, 43–55, equations
// 8–10 and section 5). Integrate the two smooth corrections by fixed
// Gauss–Legendre quadrature rather than truncating a flattening series.
internal static class GlobeGeodesic
{
    private const double Pi = Math.PI;
    private const double HalfPi = Pi / 2;
    private const double R = 1 - F;
    private const double B = A * R;
    private const double Ep2 = E2 / (R * R);
    private static readonly (double Node, double Weight)[] Quadrature =
    {
        (0.1252334085114689, 0.2491470458134028),
        (0.3678314989981802, 0.2334925365383548),
        (0.5873179542866175, 0.2031674267230659),
        (0.7699026741943047, 0.1600783285433462),
        (0.9041172563704749, 0.1069393259953184),
        (0.9815606342467192, 0.0471753363865118),
    };

    // Azimuths are clockwise from true north, in radians, including the
    // forward (not reciprocal) azimuth at the destination. Height is ignored.
    internal readonly record struct Leg(double Metres, double InitialAzimuth, double FinalAzimuth);
    internal readonly record struct Destination(Geodetic Point, double FinalAzimuth);

    internal static Leg Inverse(Geodetic from, Geodetic to)
    {
        CheckPoint(from);
        CheckPoint(to);
        double delta = Wrap(to.Longitude - from.Longitude);
        if (from.Latitude == to.Latitude && (delta == 0 || Math.Abs(from.Latitude) == HalfPi))
            return new(0, 0, 0);

        // Reflect/swap into Karney's canonical domain: lat1 <= 0,
        // lat1 <= lat2 <= -lat1, 0 <= longitude difference <= pi.
        double lon = Math.Abs(delta);
        bool swap = Math.Abs(from.Latitude) < Math.Abs(to.Latitude);
        double p1 = swap ? to.Latitude : from.Latitude;
        double p2 = swap ? from.Latitude : to.Latitude;
        int latSign = p1 > 0 ? -1 : 1;
        int lonSign = (delta < 0) != swap ? -1 : 1;
        var (s1, c1) = ReducedLatitude(latSign * p1);
        var (s2, c2) = ReducedLatitude(latSign * p2);

        if (lon == 0)
        {
            double sigma1 = Atan2(s1, c1);
            double sigma2 = Atan2(s2, c2);
            return Restore(Distance(sigma1, sigma2 - sigma1, 1), 0, 0);
        }
        if (s1 == 0 && s2 == 0)
        {
            if (lon <= R * Pi)
                return Restore(A * lon, HalfPi, HalfPi);
            // Above the equatorial cut point the shortest path returns to
            // the equator after half an auxiliary revolution.
            double lo = 0, hi = 1;
            for (int i = 0; i < 54; i++)
            {
                double m = (lo + hi) / 2;
                if (LongitudeCorrection(0, Pi, m, 1 - m * m) > Pi - lon) hi = m;
                else lo = m;
            }
            double sin = (lo + hi) / 2;
            double azimuth = Atan2(sin, Math.Sqrt(1 - sin * sin));
            return Restore(Distance(0, Pi, 1 - sin * sin), azimuth, Pi - azimuth);
        }

        // Longitude is monotone in the initial azimuth on the canonical
        // shortest branch (sigma2 is northbound). Keep a bracket even in
        // the antipodal region, where Vincenty's fixed point can oscillate.
        double lower = 0, upper = Pi;
        double cosineDifference = (s1 - s2) * (s1 + s2);
        double az = 0, final = 0, start = 0, arc = 0, cosSq = 0;
        for (int i = 0; i < 55; i++)
        {
            az = (lower + upper) / 2;
            var (sa, ca) = SinCos(az);
            double sinAlpha0 = c1 * sa;
            double x1 = c1 * ca;
            double x2 = Math.Sqrt(Math.Max(0, x1 * x1 + cosineDifference));
            cosSq = s1 * s1 + x1 * x1;
            start = Atan2(s1, x1);
            arc = Atan2(Math.Max(0, s2 * x1 - s1 * x2), x1 * x2 + s1 * s2);
            final = Atan2(sinAlpha0, x2);

            // Cancel the common factor sin(alpha0) in the cross term.
            // This also avoids subtracting two near-equal atan2 results.
            double omega = Atan2(sinAlpha0 * Math.Max(0, s2 * x1 - s1 * x2),
                x1 * x2 + sinAlpha0 * sinAlpha0 * s1 * s2);
            double residual = (omega - lon) - LongitudeCorrection(start, arc, sinAlpha0, cosSq);
            if (residual == 0 || az == lower || az == upper) break;
            if (residual < 0) lower = az;
            else upper = az;
        }
        return Restore(Distance(start, arc, cosSq), az, final);

        Leg Restore(double metres, double first, double last)
        {
            if (swap) (first, last) = (last, first);
            double east = (swap ? -1 : 1) * lonSign;
            double north = (swap ? -1 : 1) * latSign;
            return new(metres, RestoreAzimuth(first), RestoreAzimuth(last));

            double RestoreAzimuth(double a) => Wrap(east * (north < 0 ? Pi - a : a));
        }
    }

    internal static Destination Direct(Geodetic from, double azimuth, double metres)
    {
        CheckPoint(from);
        if (!double.IsFinite(azimuth) || !double.IsFinite(metres) || metres < 0)
            throw new ArgumentOutOfRangeException(nameof(metres), "Expected finite azimuth and nonnegative distance.");
        azimuth = Wrap(azimuth);
        if (metres == 0)
            return new(from, azimuth);

        var (sb, cb) = ReducedLatitude(from.Latitude);
        var (sa, ca) = SinCos(azimuth);
        double sinAlpha0 = cb * sa, x1 = cb * ca;
        double cosSq = sb * sb + x1 * x1;
        double cosAlpha0 = Math.Sqrt(cosSq);
        double start = Atan2(sb, x1);
        double whole = Distance(0, Pi, cosSq);
        double revolutions = Math.Floor(metres / whole);
        double scaled = (metres % whole) / B, arc = scaled;
        for (int i = 0; i < 7; i++)
            arc += scaled - Distance(start, arc, cosSq) / B;

        var (s2, c2) = SinCos(start + arc + (revolutions % 2) * Pi);
        double x2 = cosAlpha0 * c2;
        double latitude = Atan2(cosAlpha0 * s2, R * Math.Sqrt(sinAlpha0 * sinAlpha0 + x2 * x2));
        double omega = Atan2(sinAlpha0 * s2, c2) - Atan2(sinAlpha0 * sb, x1);
        double correction = LongitudeCorrection(start, arc, sinAlpha0, cosSq)
            + revolutions * LongitudeCorrection(0, Pi, sinAlpha0, cosSq);
        return new(new Geodetic(latitude, Wrap(from.Longitude + omega - correction), from.Height),
            Atan2(sinAlpha0, x2));
    }

    internal static double Wrap(double angle)
    {
        angle %= 2 * Pi;
        return angle > Pi ? angle - 2 * Pi : angle < -Pi ? angle + 2 * Pi : angle;
    }

    private static (double Sin, double Cos) ReducedLatitude(double latitude)
    {
        var (s, c) = SinCos(latitude);
        c = Math.Max(1e-30, c); // Preserve the limiting meridian at either pole.
        s *= R;
        double length = Math.Sqrt(s * s + c * c);
        return (s / length, c / length);
    }

    private static double Distance(double start, double arc, double cosSq) =>
        B * Integrate(start, arc, cosSq, longitude: false);

    private static double LongitudeCorrection(double start, double arc, double sinAlpha0, double cosSq) =>
        E2 * sinAlpha0 * Integrate(start, arc, cosSq, longitude: true);

    private static double Integrate(double start, double arc, double cosSq, bool longitude)
    {
        double half = arc / 2, middle = start + half, sum = 0;
        foreach (var (node, weight) in Quadrature)
        {
            double d = node * half;
            sum += weight * (Sample(middle - d) + Sample(middle + d));
        }
        return half * sum;

        double Sample(double sigma)
        {
            double s = SinCos(sigma).Sin;
            double v = cosSq * s * s;
            // Rationalized difference (omega - lambda) has no polar singularity.
            return longitude ? 1 / (1 + Math.Sqrt(1 - E2 * (1 - v))) : Math.Sqrt(1 + Ep2 * v);
        }
    }

    private static void CheckPoint(Geodetic point)
    {
        if (!double.IsFinite(point.Latitude) || Math.Abs(point.Latitude) > HalfPi
            || !double.IsFinite(point.Longitude) || Math.Abs(point.Longitude) > Pi)
            throw new ArgumentOutOfRangeException(nameof(point), "Expected WGS84 latitude and longitude in radians.");
    }
}
