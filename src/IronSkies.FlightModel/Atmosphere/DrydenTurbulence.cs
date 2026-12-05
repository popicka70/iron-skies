using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Atmosphere;

/// <summary>MIL-F-8785C translational Dryden spectra (MIL-HDBK-1797 equivalent).</summary>
internal struct DrydenTurbulence(ulong seed)
{
    private const double MetersPerFoot = 0.3048;
    private const double Sqrt3 = 1.7320508075688773;

    // Approximate readings of MIL-F-8785C figure 7, RMS ft/s at the tabulated
    // AGL altitudes: light (10^-2), moderate (10^-3), severe (10^-5).
    private static readonly double[] AltitudeFt =
        [2000, 3750, 7500, 15000, 25000, 35000, 45000, 55000, 65000, 75000, 80000];
    private static readonly double[] Light = [7.0, 7.4, 6.7, 4.6, 2.7, 0.4, 0, 0, 0, 0, 0];
    private static readonly double[] Moderate = [9.7, 10.6, 10.1, 8, 6.6, 5, 4.2, 2.7, 0, 0, 0];
    private static readonly double[] Severe = [18.3, 23, 23.6, 22.1, 20, 16, 15.1, 12.1, 7.9, 6.2, 5.1];

    private DeterministicRandom _random = new(seed ^ 0x5DEECE66D5EEDUL);
    private AxisFilter _longitudinal;
    private AxisFilter _lateral;
    private AxisFilter _vertical;

    /// <summary>Returns gust components in the horizontal wind frame, with Z up.</summary>
    public Vec3 Step(double airspeed, double aglMeters, double intensity, double dt)
    {
        if (intensity <= 0.0)
            return Vec3.Zero;

        var (lengths, sigma) = ParametersAt(aglMeters, intensity);
        double speed = DeterministicMath.Max(airspeed, 0.5);
        var (u, v) = NormalPair();
        var (w, _) = NormalPair();
        return new Vec3(
            sigma.X * _longitudinal.Step(u, speed * dt / lengths.X, transverse: false),
            sigma.Y * _lateral.Step(v, speed * dt / lengths.Y, transverse: true),
            sigma.Z * _vertical.Step(w, speed * dt / lengths.Z, transverse: true));
    }

    internal static (Vec3 Lengths, Vec3 Sigma) ParametersAt(double aglMeters, double intensity)
    {
        double h = DeterministicMath.Max(10.0, aglMeters / MetersPerFoot);
        double lowHeight = DeterministicMath.Min(h, 1000.0);
        double heightFactor = 0.177 + 0.000823 * lowHeight;
        double lowHorizontalLength = lowHeight / DeterministicMath.Pow(heightFactor, 1.2);
        double severity = 3.0 * DeterministicMath.Clamp(intensity, 0.0, 1.0);
        // 15, 30 and 45 knots at 20 ft, with sigma_w = 0.1 W20.
        double lowVerticalSigma = 0.1 * (15.0 * 1852.0 / 3600.0) * severity;
        double lowHorizontalSigma = lowVerticalSigma / DeterministicMath.Pow(heightFactor, 0.4);
        if (h <= 1000.0)
        {
            return (new Vec3(lowHorizontalLength, lowHorizontalLength, lowHeight) * MetersPerFoot,
                new Vec3(lowHorizontalSigma, lowHorizontalSigma, lowVerticalSigma));
        }

        double blend = DeterministicMath.Min((h - 1000.0) / 1000.0, 1.0);
        double freeHeight = DeterministicMath.Max(h, 2000.0);
        double light = InterpolateRms(freeHeight, Light);
        double freeSigma = (severity <= 1.0 ? severity * light
            : severity <= 2.0 ? Lerp(light, InterpolateRms(freeHeight, Moderate), severity - 1.0)
            : Lerp(InterpolateRms(freeHeight, Moderate), InterpolateRms(freeHeight, Severe), severity - 2.0))
            * MetersPerFoot;
        // Interpolate parameters across the unspecified transition band; keep one
        // set of filter states so crossing the boundary does not restart the gust.
        double length = Lerp(1000.0, 1750.0, blend) * MetersPerFoot;
        double sigma = Lerp(lowVerticalSigma, freeSigma, blend);
        return (new Vec3(length, length, length), new Vec3(sigma, sigma, sigma));
    }

    private static double InterpolateRms(double height, double[] values)
    {
        for (int i = 1; i < AltitudeFt.Length; i++)
        {
            if (height <= AltitudeFt[i])
                return Lerp(values[i - 1], values[i],
                    (height - AltitudeFt[i - 1]) / (AltitudeFt[i] - AltitudeFt[i - 1]));
        }
        return values[^1];
    }

    private static double Lerp(double a, double b, double t) => a + (b - a) * t;

    private (double, double) NormalPair()
    {
        double radius = DeterministicMath.Sqrt(-2.0 * DeterministicMath.Log(1.0 - _random.NextDouble()));
        double angle = DeterministicMath.TwoPi * _random.NextDouble();
        return (radius * DeterministicMath.Cos(angle), radius * DeterministicMath.Sin(angle));
    }

    private struct AxisFilter
    {
        private double _noise;
        private double _pole;
        private double _doublePole;

        public double Step(double sample, double stepOverTau, bool transverse)
        {
            // Bilinear transform of P=1/(1+s*tau). The transverse filter is
            // sqrt(3)*P + (1-sqrt(3))*P^2, giving (1+sqrt(3)*s*tau)/(1+s*tau)^2.
            double k = stepOverTau * 0.5;
            double a = (1.0 - k) / (1.0 + k);
            double b = k / (1.0 + k);
            double previousPole = _pole;
            _pole = a * _pole + b * (sample + _noise);
            _noise = sample;
            double gain = DeterministicMath.Sqrt(2.0 / stepOverTau);
            if (!transverse)
                return gain * _pole;
            _doublePole = a * _doublePole + b * (_pole + previousPole);
            return gain * (Sqrt3 * _pole + (1.0 - Sqrt3) * _doublePole);
        }
    }
}
