using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class AuroraSkyTests
{
    [Theory]
    [InlineData(49.2728, "Normandy")]
    [InlineData(51.5074, "London")]
    [InlineData(46.5197, "Alps")]
    [InlineData(30.0444, "Cairo")]
    [InlineData(31.2001, "Alexandria / North Africa")]
    [InlineData(54.999, "Just below 55N cutoff")]
    [InlineData(55.0, "Exact 55N boundary (oval == 0)")]
    [InlineData(0.0, "Equator")]
    [InlineData(-65.0, "Southern hemisphere")]
    public void BelowFiftyFiveNorth_ReturnsStrictlyInactiveDefault(
        double latitudeDeg,
        string region)
    {
        _ = region;
        AuroraSkyModel.AuroraSkyParams p = AuroraSkyModel.Compute(
            latitudeDeg: latitudeDeg,
            sunElevationDeg: -16.0f,
            overcastWeight: 0.0f,
            moonIllumination: 0.0f,
            elapsedTimeSec: 120.0);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.Strength);
        Assert.Equal(0.0f, p.OvalFactor);
        Assert.Equal(0.0f, p.MoonGlare);
        Assert.Equal(0.0f, p.TimeSec);
    }

    [Theory]
    [InlineData(-4.0f)]
    [InlineData(-3.9f)]
    [InlineData(-1.0f)]
    [InlineData(0.0f)]
    [InlineData(8.0f)]
    [InlineData(42.0f)]
    [InlineData(75.0f)]
    public void DaytimeAndBrightTwilight_AtOrAboveMinusFourDeg_ReturnsStrictlyInactiveDefault(
        float sunElevationDeg)
    {
        AuroraSkyModel.AuroraSkyParams p = AuroraSkyModel.Compute(
            latitudeDeg: 67.5,
            sunElevationDeg: sunElevationDeg,
            overcastWeight: 0.0f,
            moonIllumination: 0.0f,
            elapsedTimeSec: 60.0);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.Strength);
    }

    [Theory]
    [InlineData(0.85f)]
    [InlineData(0.86f)]
    [InlineData(0.95f)]
    [InlineData(1.00f)]
    [InlineData(1.50f)]
    public void SolidOvercast_AtOrAboveThreshold_ReturnsStrictlyInactiveDefault(
        float overcastWeight)
    {
        AuroraSkyModel.AuroraSkyParams p = AuroraSkyModel.Compute(
            latitudeDeg: 68.0,
            sunElevationDeg: -18.0f,
            overcastWeight: overcastWeight,
            moonIllumination: 0.1f,
            elapsedTimeSec: 90.0);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.Strength);
    }

    [Fact]
    public void NonFiniteInputs_ReturnStrictlyInactiveDefault()
    {
        Assert.Equal(default, AuroraSkyModel.Compute(double.NaN, -15.0f, 0.0f, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(double.PositiveInfinity, -15.0f, 0.0f, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(double.NegativeInfinity, -15.0f, 0.0f, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, float.NaN, 0.0f, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, float.NegativeInfinity, 0.0f, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, float.NaN, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, float.PositiveInfinity, 0.2f, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, 0.0f, float.NaN, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, 0.0f, float.PositiveInfinity, 10.0));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, 0.0f, 0.2f, double.NaN));
        Assert.Equal(default, AuroraSkyModel.Compute(66.0, -15.0f, 0.0f, 0.2f, double.PositiveInfinity));
    }

    [Fact]
    public void NorthernOvalRamp_MonotonicallyIncreasesAcrossFiftyFiveToSixtySixNorth()
    {
        double[] latitudes = { 56.0, 58.0, 60.2, 62.0, 64.0, 66.0 };
        float prevStrength = 0.0f;
        float prevOval = 0.0f;

        for (int i = 0; i < latitudes.Length; i++)
        {
            var p = AuroraSkyModel.Compute(
                latitudeDeg: latitudes[i],
                sunElevationDeg: -14.0f,
                overcastWeight: 0.0f,
                moonIllumination: 0.0f,
                elapsedTimeSec: 42.0);

            Assert.True(p.Active);
            Assert.True(p.Strength > prevStrength,
                $"Expected strength at {latitudes[i]}N ({p.Strength}) > previous ({prevStrength}).");
            Assert.True(p.OvalFactor > prevOval,
                $"Expected oval factor at {latitudes[i]}N ({p.OvalFactor}) > previous ({prevOval}).");
            prevStrength = p.Strength;
            prevOval = p.OvalFactor;
        }

        // Sub-auroral Helsinki (~60.2N) is clearly visible, Arctic Circle (66N+) reaches full oval peak.
        var helsinki = AuroraSkyModel.Compute(60.17, -14.0f, 0.0f, 0.0f, 42.0);
        var narvik = AuroraSkyModel.Compute(68.44, -14.0f, 0.0f, 0.0f, 42.0);
        Assert.InRange(helsinki.Strength, 0.35f, 0.60f);
        Assert.Equal(1.0f, narvik.OvalFactor);
        Assert.Equal(1.0f, narvik.Strength);
    }

    [Fact]
    public void DarknessAndOvercastTransitions_AreSmoothAndMonotonic()
    {
        var civilEnd = AuroraSkyModel.Compute(66.0, -5.0f, 0.0f, 0.0f, 10.0);
        var nautical = AuroraSkyModel.Compute(66.0, -7.5f, 0.0f, 0.0f, 10.0);
        var deepNight = AuroraSkyModel.Compute(66.0, -12.0f, 0.0f, 0.0f, 10.0);

        Assert.True(civilEnd.Active);
        Assert.True(nautical.Active);
        Assert.True(deepNight.Active);
        Assert.True(civilEnd.Strength < nautical.Strength);
        Assert.True(nautical.Strength < deepNight.Strength);
        Assert.Equal(1.0f, deepNight.Strength);

        var clear = AuroraSkyModel.Compute(66.0, -14.0f, 0.0f, 0.0f, 10.0);
        var broken = AuroraSkyModel.Compute(66.0, -14.0f, 0.40f, 0.0f, 10.0);
        var heavy = AuroraSkyModel.Compute(66.0, -14.0f, 0.72f, 0.0f, 10.0);
        var solid = AuroraSkyModel.Compute(66.0, -14.0f, 0.85f, 0.0f, 10.0);

        Assert.True(clear.Strength > broken.Strength);
        Assert.True(broken.Strength > heavy.Strength);
        Assert.True(heavy.Strength > 0.0f);
        Assert.False(solid.Active);
        Assert.Equal(0.0f, solid.Strength);
    }

    [Fact]
    public void MoonGlare_GentlyAttenuatesAuroraWithoutExtinguishingIt()
    {
        var newMoon = AuroraSkyModel.Compute(66.5, -15.0f, 0.0f, 0.0f, 25.0);
        var halfMoon = AuroraSkyModel.Compute(66.5, -15.0f, 0.0f, 0.5f, 25.0);
        var fullMoon = AuroraSkyModel.Compute(66.5, -15.0f, 0.0f, 1.0f, 25.0);

        Assert.True(newMoon.Active && halfMoon.Active && fullMoon.Active);
        Assert.True(newMoon.Strength > halfMoon.Strength);
        Assert.True(halfMoon.Strength > fullMoon.Strength);
        Assert.InRange(fullMoon.Strength, 0.65f, 0.80f);
        Assert.Equal(0.0f, newMoon.MoonGlare);
        Assert.Equal(0.5f, halfMoon.MoonGlare);
        Assert.Equal(1.0f, fullMoon.MoonGlare);
    }

    [Fact]
    public void TimeWrap_IsContinuousModuloWrapPeriod()
    {
        double period = AuroraSkyModel.TimeWrapPeriodSec;
        var before = AuroraSkyModel.Compute(66.0, -14.0f, 0.0f, 0.3f, period - 0.1);
        var after = AuroraSkyModel.Compute(66.0, -14.0f, 0.0f, 0.3f, period + 0.1);

        double delta = after.TimeSec - before.TimeSec;
        if (delta < -period * 0.5)
        {
            delta += period;
        }

        Assert.InRange(delta, 0.19, 0.21);
    }

    [Fact]
    public void AllocationProbe_ComputeIsDeterministicAndZeroBytes()
    {
        AuroraSkyModel.AuroraSkyParams first = AuroraSkyModel.Compute(65.5, -12.5f, 0.15f, 0.65f, 321.5);
        AuroraSkyModel.AuroraSkyParams second = AuroraSkyModel.Compute(65.5, -12.5f, 0.15f, 0.65f, 321.5);
        Assert.Equal(first, second);

        // Warm up JIT across active and invariant branches before probing thread allocations.
        float sink = 0.0f;
        for (int i = 0; i < 256; i++)
        {
            var arctic = AuroraSkyModel.Compute(66.0, -14.0f, 0.10f, 0.40f, i * 0.016);
            var normandy = AuroraSkyModel.Compute(49.27, -14.0f, 0.0f, 0.85f, i * 0.016);
            var day = AuroraSkyModel.Compute(66.0, 24.0f, 0.0f, 0.50f, i * 0.016);
            var overcast = AuroraSkyModel.Compute(66.0, -14.0f, 0.90f, 0.0f, i * 0.016);
            sink += arctic.Strength + arctic.TimeSec + normandy.Strength + day.Strength + overcast.Strength;
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                var arctic = AuroraSkyModel.Compute(65.5, -13.0f, 0.12f, 0.50f, i * 0.016);
                var subAuroral = AuroraSkyModel.Compute(61.5, -9.5f, 0.20f, 0.25f, i * 0.016);
                var normandy = AuroraSkyModel.Compute(49.27, -15.0f, 0.0f, 0.85f, i * 0.016);
                var day = AuroraSkyModel.Compute(66.0, 18.0f, 0.0f, 0.0f, i * 0.016);
                sink += arctic.Strength + arctic.OvalFactor + arctic.TimeSec
                    + subAuroral.Strength + normandy.Strength + day.Strength;
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
