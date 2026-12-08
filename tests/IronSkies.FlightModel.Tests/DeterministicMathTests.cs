using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Tests;

public class DeterministicMathTests
{
    [Theory]
    [InlineData(0.0)]
    [InlineData(0.1)]
    [InlineData(-0.7)]
    [InlineData(1.5707963267948966)]
    [InlineData(3.0)]
    [InlineData(-3.1)]
    [InlineData(12.5)]
    public void SinCos_MatchPlatformMath(double x)
    {
        Assert.Equal(System.Math.Sin(x), DeterministicMath.Sin(x), 1e-9);
        Assert.Equal(System.Math.Cos(x), DeterministicMath.Cos(x), 1e-9);
    }

    [Theory]
    [InlineData(0.0, 1.0)]
    [InlineData(1.0, 1.0)]
    [InlineData(-1.0, 1.0)]
    [InlineData(1.0, -1.0)]
    [InlineData(-1.0, -1.0)]
    [InlineData(0.3, 0.9)]
    [InlineData(-0.2, 5.0)]
    [InlineData(0.0, -1.0)]
    public void Atan2_MatchesPlatformMath(double y, double x)
    {
        Assert.Equal(System.Math.Atan2(y, x), DeterministicMath.Atan2(y, x), 1e-8);
    }

    [Fact]
    public void Atan2_ZeroZero_IsZero()
    {
        Assert.Equal(0.0, DeterministicMath.Atan2(0.0, 0.0));
    }

    [Theory]
    [InlineData(-1.0)]
    [InlineData(-0.85)]
    [InlineData(-0.25)]
    [InlineData(0.0)]
    [InlineData(0.25)]
    [InlineData(0.85)]
    [InlineData(1.0)]
    public void AsinAcos_MatchPlatformMath(double x)
    {
        Assert.Equal(System.Math.Asin(x), DeterministicMath.Asin(x), 1e-8);
        Assert.Equal(System.Math.Acos(x), DeterministicMath.Acos(x), 1e-8);
    }

    [Fact]
    public void Clamp_And_Lerp_Behave()
    {
        Assert.Equal(5.0, DeterministicMath.Clamp(10.0, 0.0, 5.0));
        Assert.Equal(0.0, DeterministicMath.Clamp(-1.0, 0.0, 5.0));
        Assert.Equal(2.5, DeterministicMath.Lerp(0.0, 5.0, 0.5));
    }

    // ---- Exp / Log / Pow (spec 0012 rework: deterministic, no System.Math) ----

    private const double RelTol = 1e-13;

    private static void AssertRelative(double expected, double actual, double relTol)
    {
        double diff = System.Math.Abs(expected - actual);
        double scale = System.Math.Abs(expected);
        double rel = scale == 0.0 ? diff : diff / scale;
        Assert.True(rel <= relTol,
            $"expected {expected:R}, actual {actual:R}, relative error {rel:R}");
    }

    [Fact]
    public void Exp_MatchesPlatformMathOverDenseGrid()
    {
        // Dense grid over the range the weather profile actually uses (Exp on [-50, 5]).
        const int n = 4000;
        double maxRel = 0.0;
        for (int i = 0; i <= n; i++)
        {
            double x = -50.0 + 55.0 * i / n;
            double expected = System.Math.Exp(x);
            double actual = DeterministicMath.Exp(x);
            double rel = System.Math.Abs(expected - actual) / expected;
            maxRel = System.Math.Max(maxRel, rel);
            Assert.True(rel <= RelTol, $"Exp({x:R}) rel {rel:R}");
        }

        Assert.True(maxRel < 1e-14, $"max relative error {maxRel:R}");
    }

    [Fact]
    public void Log_MatchesPlatformMathOverDenseGrid()
    {
        // Log-spaced grid on [1e-6, 1e6], offset by half a step so 1.0 is not hit
        // (log(1) = 0 makes pure relative error undefined at that single point).
        const int n = 4000;
        double maxRel = 0.0;
        for (int i = 0; i < n; i++)
        {
            double x = System.Math.Pow(10.0, -6.0 + 12.0 * (i + 0.5) / n);
            double expected = System.Math.Log(x);
            double actual = DeterministicMath.Log(x);
            double rel = System.Math.Abs(expected - actual) / System.Math.Abs(expected);
            maxRel = System.Math.Max(maxRel, rel);
            Assert.True(rel <= RelTol, $"Log({x:R}) rel {rel:R}");
        }

        Assert.True(maxRel < 1e-14, $"max relative error {maxRel:R}");
    }

    [Fact]
    public void Pow_MatchesPlatformMathOverGrid()
    {
        // Bases 0..1e3 (the weather shear argument range), exponents 0..1.
        const int nb = 200;
        const int ne = 40;
        double maxRel = 0.0;
        for (int i = 0; i <= nb; i++)
        {
            double b = 1000.0 * i / nb;
            for (int j = 0; j <= ne; j++)
            {
                double e = (double)j / ne;
                if (b == 0.0)
                {
                    // 0^0 = 1, 0^(>0) = 0 — exact by definition; checked separately.
                    continue;
                }

                double expected = System.Math.Pow(b, e);
                double actual = DeterministicMath.Pow(b, e);
                double rel = System.Math.Abs(expected - actual) / expected;
                maxRel = System.Math.Max(maxRel, rel);
                Assert.True(rel <= RelTol, $"Pow({b:R},{e:R}) rel {rel:R}");
            }
        }

        Assert.True(maxRel < 1e-14, $"max relative error {maxRel:R}");
    }

    [Fact]
    public void Exp_SpecialValues()
    {
        Assert.Equal(1.0, DeterministicMath.Exp(0.0), 15);
        // Large negative underflows to 0 (no NaN).
        Assert.Equal(0.0, DeterministicMath.Exp(-1000.0), 0);
        Assert.False(double.IsNaN(DeterministicMath.Exp(-1000.0)));
        // Large positive overflows to +∞.
        Assert.True(double.IsPositiveInfinity(DeterministicMath.Exp(1000.0)));
    }

    [Fact]
    public void Log_SpecialValues()
    {
        Assert.Equal(0.0, DeterministicMath.Log(1.0), 15);
        Assert.True(double.IsNegativeInfinity(DeterministicMath.Log(0.0)));
        Assert.True(double.IsNaN(DeterministicMath.Log(-1.0)));
    }

    [Fact]
    public void Pow_SpecialValues()
    {
        Assert.Equal(1.0, DeterministicMath.Pow(0.0, 0.0), 0);
        Assert.Equal(0.0, DeterministicMath.Pow(0.0, 0.5), 0);
        Assert.Equal(1.0, DeterministicMath.Pow(7.0, 0.0), 15);
        Assert.True(double.IsPositiveInfinity(DeterministicMath.Pow(0.0, -1.0)));
    }

    [Fact]
    public void ExpLogPow_AreDeterministic()
    {
        // Same input ⇒ same bits across two calls (and across a loop).
        for (int i = 0; i < 500; i++)
        {
            double x = -50.0 + 55.0 * i / 500.0;
            double e1 = DeterministicMath.Exp(x);
            double e2 = DeterministicMath.Exp(x);
            Assert.Equal(System.BitConverter.DoubleToInt64Bits(e1),
                System.BitConverter.DoubleToInt64Bits(e2));

            double l1 = DeterministicMath.Log(x + 60.0);
            double l2 = DeterministicMath.Log(x + 60.0);
            Assert.Equal(System.BitConverter.DoubleToInt64Bits(l1),
                System.BitConverter.DoubleToInt64Bits(l2));

            double p1 = DeterministicMath.Pow(x + 60.0, 0.142857);
            double p2 = DeterministicMath.Pow(x + 60.0, 0.142857);
            Assert.Equal(System.BitConverter.DoubleToInt64Bits(p1),
                System.BitConverter.DoubleToInt64Bits(p2));
        }
    }

    [Fact]
    public void ExpLogPow_DoNotAllocate()
    {
        // The functions are pure static double→double; a tight loop must not allocate.
        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            sink = 0.0;
            for (int i = 0; i < 100_000; i++)
            {
                double x = -50.0 + 55.0 * i / 100_000.0;
                sink += DeterministicMath.Exp(x);
                sink += DeterministicMath.Log(x + 60.0);
                sink += DeterministicMath.Pow(x + 60.0, 0.142857);
            }
        });

        Assert.Equal(0, allocated);
        Assert.True(sink > 0.0);
    }

    [Fact]
    public void Tanh_MatchesPlatformMathOverDenseGrid()
    {
        const int n = 4000;
        double maxAbs = 0.0;
        for (int i = 0; i <= n; i++)
        {
            double x = -25.0 + 50.0 * i / n;
            double expected = System.Math.Tanh(x);
            double actual = DeterministicMath.Tanh(x);
            double err = System.Math.Abs(expected - actual);
            maxAbs = System.Math.Max(maxAbs, err);
            Assert.True(err <= 1e-12, $"Tanh({x:R}) abs err {err:R}");
        }

        Assert.True(maxAbs < 1e-13, $"max abs error {maxAbs:R}");
        Assert.Equal(0.0, DeterministicMath.Tanh(0.0), 15);
        Assert.Equal(1.0, DeterministicMath.Tanh(25.0), 15);
        Assert.Equal(-1.0, DeterministicMath.Tanh(-25.0), 15);
        Assert.Equal(System.Math.Tanh(1e-5), DeterministicMath.Tanh(1e-5), 15);
        Assert.Equal(System.Math.Tanh(-1e-5), DeterministicMath.Tanh(-1e-5), 15);
    }
}
