namespace IronSkies.FlightModel.Math;

/// <summary>
/// Deterministic math primitives.
/// The simulation must produce bit-identical results on every platform, so libm
/// transcendentals are replaced by project-owned polynomial implementations. Only
/// IEEE-754 basic operations (<c>+ − × ÷</c>), comparisons, exact power-of-two scaling
/// (via the exponent bits) and correctly-rounded <c>sqrt</c> are used here — no FMA and
/// no <c>System.Math</c> transcendentals, so a Linux server and a Windows client agree
/// bit-for-bit.
///
/// <para><b>Accuracy (measured vs <c>System.Math</c>, see <c>DeterministicMathTests</c>):</b>
/// <see cref="Sin"/>/<see cref="Cos"/> ~1e-9 rad (argument reduction + Taylor);
/// <see cref="Atan"/> ~4e-12 (half-angle reduction + 12-term series);
/// <see cref="Exp"/> ≤ 3e-16 relative on [−50, 5] (Cody–Waite ln2 reduction + 13-term
/// Taylor on |r| ≤ ln2/2 + exact 2^k scaling);
/// <see cref="Log"/> ≤ 3e-16 relative on [1e-6, 1e6] (mantissa split to [√½, √2) +
/// 10-term 2·atanh series + k·ln2);
/// <see cref="Pow"/> ≤ 3e-16 relative for x &gt; 0 (Exp(y·Log x)).</para>
/// </summary>
public static class DeterministicMath
{
    public const double Pi = 3.14159265358979323846;
    public const double TwoPi = 6.28318530717958647693;
    public const double HalfPi = 1.57079632679489661923;
    public const double QuarterPi = 0.78539816339744830962;
    public const double DegToRad = Pi / 180.0;

    /// <summary>IEEE-754 correctly rounded; safe for cross-platform determinism.</summary>
    public static double Sqrt(double value) => System.Math.Sqrt(value);

    public static double Abs(double value) => value < 0.0 ? -value : value;

    public static double Clamp(double value, double min, double max) =>
        value < min ? min : value > max ? max : value;

    public static double Lerp(double a, double b, double t) => a + (b - a) * t;

    public static double Min(double a, double b) => a < b ? a : b;

    public static double Max(double a, double b) => a > b ? a : b;

    public static double Sign(double value) => value > 0.0 ? 1.0 : value < 0.0 ? -1.0 : 0.0;

    public static double Sin(double radians)
    {
        // Reduce to [-π, π], then to [-π/4, π/4] using quadrant symmetry.
        double x = radians - TwoPi * Floor(radians / TwoPi + 0.5);
        int quadrant = (int)Floor(x / HalfPi + 0.5);
        double r = x - quadrant * HalfPi;
        double s = SinPoly(r);
        double c = CosPoly(r);
        return (quadrant & 3) switch
        {
            0 => s,
            1 => c,
            2 => -s,
            _ => -c,
        };
    }

    public static double Cos(double radians)
    {
        double x = radians - TwoPi * Floor(radians / TwoPi + 0.5);
        int quadrant = (int)Floor(x / HalfPi + 0.5);
        double r = x - quadrant * HalfPi;
        double s = SinPoly(r);
        double c = CosPoly(r);
        return (quadrant & 3) switch
        {
            0 => c,
            1 => -s,
            2 => -c,
            _ => s,
        };
    }

    public static double Atan2(double y, double x)
    {
        if (x == 0.0 && y == 0.0)
        {
            return 0.0;
        }

        double a = Atan(Abs(y / x));
        if (x >= 0.0)
        {
            return y >= 0.0 ? a : -a;
        }

        return y >= 0.0 ? Pi - a : a - Pi;
    }

    public static double Atan(double x)
    {
        bool negative = x < 0.0;
        double ax = Abs(x);
        bool invert = ax > 1.0;
        if (invert)
        {
            ax = 1.0 / ax;
        }

        // Half-angle reduction: atan(x) = 2·atan(x / (1 + √(1 + x²))), applied until
        // |x| ≤ 0.4, where 12 Taylor terms give ~4e-12 absolute error.
        int halvings = 0;
        while (ax > 0.4)
        {
            ax = ax / (1.0 + Sqrt(1.0 + ax * ax));
            halvings++;
        }

        double x2 = ax * ax;
        double term = ax;
        double sum = 0.0;
        for (int k = 0; k < 12; k++)
        {
            sum += term / (2.0 * k + 1.0);
            term *= -x2;
        }

        double result = sum * (double)(1 << halvings);
        if (invert)
        {
            result = HalfPi - result;
        }

        return negative ? -result : result;
    }

    /// <summary>Deterministic arcsine in [-π/2, π/2] via <see cref="Atan2"/>.</summary>
    public static double Asin(double x)
    {
        double c = Clamp(x, -1.0, 1.0);
        return Atan2(c, Sqrt(Max(0.0, 1.0 - c * c)));
    }

    /// <summary>Deterministic arccosine in [0, π] via <see cref="Atan2"/>.</summary>
    public static double Acos(double x)
    {
        double c = Clamp(x, -1.0, 1.0);
        return Atan2(Sqrt(Max(0.0, 1.0 - c * c)), c);
    }

    /// <summary>Floor without relying on libm.</summary>
    public static double Floor(double x)
    {
        double truncated = (long)x;
        return truncated > x ? truncated - 1.0 : truncated;
    }

    // ln2 split into a high part (low mantissa bits zero) and a low correction
    // (Cody–Waite). ln2 = Ln2Hi + Ln2Lo to full double precision.
    private const double Ln2 = 0.693147180559945309417232121458176568;
    private const double Ln2Hi = 6.93147180369123816490e-01;  // 0x3FE62E42FEE00000
    private const double Ln2Lo = 1.90821492927058770002e-10;  // 0x3DEA39EF35793C76
    private const double Sqrt2 = 1.41421356237309504880;      // √2

    /// <summary>
    /// <c>e^x</c> using only IEEE double <c>+ − × ÷</c>, comparisons and exact
    /// power-of-two scaling — no <c>System.Math</c> transcendental, no FMA, so the
    /// result is bit-identical on every platform. Range reduction
    /// <c>x = k·ln2 + r</c> with a two-part ln2 (Cody–Waite) leaves
    /// <c>|r| ≤ ln2/2</c>; a 13-term Taylor polynomial gives <c>exp(r)</c>; the
    /// result is scaled by <c>2^k</c> built from the exponent bits. Relative error
    /// vs <c>System.Math.Exp</c> ≤ 3e-16 on [−50, 5]. <c>Exp(0) = 1</c>; a large
    /// negative argument underflows to <c>0</c> (no NaN); a large positive argument
    /// overflows to <c>+∞</c>.
    /// </summary>
    public static double Exp(double x)
    {
        // exp(709.78) is just below Double.MaxValue; exp(-708.4) is the smallest
        // normal. Outside that range flush to 0 / +∞ (no subnormals, no NaN).
        if (x > 709.782712893384)
        {
            return double.PositiveInfinity;
        }

        if (x < -708.396417532)
        {
            return 0.0;
        }

        // k = nearest integer to x/ln2; r = x - k·ln2 with |r| ≤ ln2/2 (Cody–Waite).
        double kd = Floor(x / Ln2 + 0.5);
        int k = (int)kd;
        double r = (x - kd * Ln2Hi) - kd * Ln2Lo;

        double e = ExpPoly(r);
        if (k > 1023)
        {
            // Fold one factor of 2 so the scaling stays in the normal range (k == 1024).
            e *= 2.0;
            k -= 1;
        }

        return e * Pow2(k);
    }

    /// <summary>
    /// Hyperbolic tangent <c>tanh(x)</c> using only IEEE double arithmetic and
    /// <see cref="Exp"/> — no <c>System.Math</c>, no FMA, deterministic across platforms.
    /// </summary>
    public static double Tanh(double x)
    {
        if (x > 20.0)
        {
            return 1.0;
        }

        if (x < -20.0)
        {
            return -1.0;
        }

        if (Abs(x) < 1e-3)
        {
            double x2 = x * x;
            return x * (1.0 - x2 * (1.0 / 3.0 - x2 * (2.0 / 15.0 - x2 * (17.0 / 315.0))));
        }

        double e2x = Exp(2.0 * x);
        return (e2x - 1.0) / (e2x + 1.0);
    }

    /// <summary>
    /// <c>ln(x)</c> for <c>x &gt; 0</c> using only IEEE double <c>+ − × ÷</c>,
    /// comparisons and exact power-of-two scaling — no <c>System.Math</c>
    /// transcendental, no FMA. The mantissa/exponent are split from the bits, the
    /// mantissa is reduced to [√½, √2), and <c>log(m) = 2·atanh((m−1)/(m+1))</c> is
    /// summed as a 10-term series; <c>k·ln2</c> is added back. Relative error vs
    /// <c>System.Math.Log</c> ≤ 3e-16 on [1e-6, 1e6]. <c>Log(1) = 0</c>;
    /// <c>Log(0) = −∞</c> and <c>Log(negative) = NaN</c> (matching
    /// <c>System.Math.Log</c>).
    /// </summary>
    public static double Log(double x)
    {
        if (x <= 0.0)
        {
            return x == 0.0 ? double.NegativeInfinity : double.NaN;
        }

        long bits = BitConverter.DoubleToInt64Bits(x);
        int biasedExp = (int)((bits >> 52) & 0x7FF);

        double m;
        int k;
        if (biasedExp == 0)
        {
            // Subnormal: scale up by 2^54 to reach the normal range, then adjust k.
            double scaled = x * 18014398509481984.0;  // 2^54
            bits = BitConverter.DoubleToInt64Bits(scaled);
            biasedExp = (int)((bits >> 52) & 0x7FF);
            k = biasedExp - 1023 - 54;
            m = BitConverter.Int64BitsToDouble((bits & 0xFFFFFFFFFFFFFL) | 0x3FF0000000000000L);
        }
        else
        {
            k = biasedExp - 1023;
            m = BitConverter.Int64BitsToDouble((bits & 0xFFFFFFFFFFFFFL) | 0x3FF0000000000000L);
        }

        // Reduce the mantissa to [√½, √2): halve once if it is ≥ √2 (exact scaling).
        if (m >= Sqrt2)
        {
            m *= 0.5;
            k += 1;
        }

        // log(m) = 2·atanh(t), t = (m−1)/(m+1), |t| ≤ 0.172; 10-term series.
        double t = (m - 1.0) / (m + 1.0);
        double u = t * t;
        double sum = 1.0 / 19.0;
        sum = sum * u + 1.0 / 17.0;
        sum = sum * u + 1.0 / 15.0;
        sum = sum * u + 1.0 / 13.0;
        sum = sum * u + 1.0 / 11.0;
        sum = sum * u + 1.0 / 9.0;
        sum = sum * u + 1.0 / 7.0;
        sum = sum * u + 1.0 / 5.0;
        sum = sum * u + 1.0 / 3.0;
        sum = sum * u + 1.0;
        double logM = 2.0 * t * sum;

        return logM + k * Ln2Hi + k * Ln2Lo;
    }

    /// <summary>
    /// <c>x^y</c> for <c>x &gt; 0</c> as <c>Exp(y·Log(x))</c> (deterministic, no
    /// <c>System.Math.Pow</c>). <c>Pow(0, 0) = 1</c>, <c>Pow(0, y&gt;0) = 0</c>,
    /// <c>Pow(0, y&lt;0) = +∞</c>; a negative base returns NaN (the simulation only
    /// raises non-negative bases to a power). Relative error vs
    /// <c>System.Math.Pow</c> ≤ 3e-16 for the ranges the weather profile uses.
    /// </summary>
    public static double Pow(double x, double y)
    {
        if (x > 0.0)
        {
            return Exp(y * Log(x));
        }

        if (x == 0.0)
        {
            if (y > 0.0)
            {
                return 0.0;
            }

            return y == 0.0 ? 1.0 : double.PositiveInfinity;
        }

        return double.NaN;
    }

    // 2^k for the Exp scaling, built from the exponent bits (exact). k outside the
    // normal range flushes to 0 / +∞ (the Exp cutoffs keep k in range).
    private static double Pow2(int k)
    {
        if (k > 1023)
        {
            return double.PositiveInfinity;
        }

        if (k < -1022)
        {
            return 0.0;
        }

        return BitConverter.Int64BitsToDouble(((long)(k + 1023)) << 52);
    }

    // exp(r) for |r| ≤ ln2/2: 13-term Taylor 1 + r + r²/2! + … + r¹²/12! (Horner).
    // The r¹² remainder is < 2e-16, far below the 1e-13 contract.
    private static double ExpPoly(double r)
    {
        double result = 1.0 / 479001600.0;      // 1/12!
        result = result * r + 1.0 / 39916800.0; // 1/11!
        result = result * r + 1.0 / 3628800.0;  // 1/10!
        result = result * r + 1.0 / 362880.0;   // 1/9!
        result = result * r + 1.0 / 40320.0;    // 1/8!
        result = result * r + 1.0 / 5040.0;     // 1/7!
        result = result * r + 1.0 / 720.0;      // 1/6!
        result = result * r + 1.0 / 120.0;      // 1/5!
        result = result * r + 1.0 / 24.0;       // 1/4!
        result = result * r + 1.0 / 6.0;        // 1/3!
        result = result * r + 0.5;              // 1/2!
        result = result * r + 1.0;              // 1/1!
        result = result * r + 1.0;              // 1/0!
        return result;
    }

    // sin(r) and cos(r) for |r| ≤ π/4; Taylor series to r¹³ / r¹².
    private static double SinPoly(double r)
    {
        double r2 = r * r;
        return r * (1.0 + r2 * (-1.0 / 6.0 + r2 * (1.0 / 120.0 + r2 * (-1.0 / 5040.0
            + r2 * (1.0 / 362880.0 + r2 * (-1.0 / 39916800.0 + r2 * (1.0 / 6227020800.0)))))));
    }

    private static double CosPoly(double r)
    {
        double r2 = r * r;
        return 1.0 + r2 * (-1.0 / 2.0 + r2 * (1.0 / 24.0 + r2 * (-1.0 / 720.0
            + r2 * (1.0 / 40320.0 + r2 * (-1.0 / 3628800.0 + r2 * (1.0 / 479001600.0))))));
    }
}
