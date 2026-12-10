using System;
using IronSkies.Game;
using Xunit;

namespace IronSkies.FlightModel.Tests;

public sealed class FlakAndSearchlightTests
{
    [Theory]
    [InlineData(3.0f)]
    [InlineData(3.01f)]
    [InlineData(15.0f)]
    [InlineData(45.0f)]
    [InlineData(89.0f)]
    [InlineData(float.NaN)]
    [InlineData(float.PositiveInfinity)]
    [InlineData(float.NegativeInfinity)]
    public void SearchlightFactor_MiddayAndNonFinite_IsStrictlyZero(float sunElevationDeg)
    {
        Assert.Equal(0.0f, FlakAndSearchlightModel.ComputeSearchlightFactor(sunElevationDeg));
    }

    [Fact]
    public void SearchlightFactor_DuskToNight_RampsSmoothlyMonotonically()
    {
        float prev = 0.0f;
        for (float deg = 3.0f; deg >= -8.0f; deg -= 0.5f)
        {
            float factor = FlakAndSearchlightModel.ComputeSearchlightFactor(deg);
            Assert.True(float.IsFinite(factor));
            Assert.InRange(factor, 0.0f, 1.0f);
            Assert.True(factor >= prev - 1e-6f, $"Expected monotonic ramp at {deg} deg");
            prev = factor;
        }

        Assert.Equal(0.5f, FlakAndSearchlightModel.ComputeSearchlightFactor(-1.0f), precision: 4);
        Assert.Equal(1.0f, FlakAndSearchlightModel.ComputeSearchlightFactor(-5.0f));
        Assert.Equal(1.0f, FlakAndSearchlightModel.ComputeSearchlightFactor(-18.0f));
    }

    [Fact]
    public void FlakLifecycle_FlashHighAt20Ms_ZeroBy300Ms_AndClearsOutsideWindow()
    {
        FlakAndSearchlightModel.FlakLifecycleSample early =
            FlakAndSearchlightModel.EvaluateFlakLifecycle(0.02f, 0.42f, 5.0f, -2.5f);
        Assert.True(early.Active);
        Assert.True(early.FlashIntensity > 0.5f, $"Expected high flash at 0.02 s, got {early.FlashIntensity}");
        Assert.True(float.IsFinite(early.RadiusM) && early.RadiusM >= 3.4f);

        FlakAndSearchlightModel.FlakLifecycleSample afterFlash =
            FlakAndSearchlightModel.EvaluateFlakLifecycle(0.30f, 0.42f, 5.0f, -2.5f);
        Assert.True(afterFlash.Active);
        Assert.Equal(0.0f, afterFlash.FlashIntensity);
        Assert.True(afterFlash.RadiusM > early.RadiusM);
        Assert.Equal(1.5f, afterFlash.DriftEastM, precision: 3);
        Assert.Equal(-0.75f, afterFlash.DriftNorthM, precision: 3);
        Assert.True(afterFlash.ThermalRiseM > 0.0f);

        FlakAndSearchlightModel.FlakLifecycleSample late =
            FlakAndSearchlightModel.EvaluateFlakLifecycle(14.5f, 0.42f, 5.0f, -2.5f);
        Assert.True(late.Active);
        Assert.Equal(0.0f, late.FlashIntensity);
        Assert.True(late.RadiusM > afterFlash.RadiusM);
        Assert.True(late.Opacity < afterFlash.Opacity);

        FlakAndSearchlightModel.FlakLifecycleSample expired =
            FlakAndSearchlightModel.EvaluateFlakLifecycle(FlakAndSearchlightModel.FlakLifetimeSeconds, 0.42f, 5.0f, -2.5f);
        Assert.False(expired.Active);
        Assert.Equal(0.0f, expired.FlashIntensity);
        Assert.Equal(0.0f, expired.Opacity);

        Assert.False(FlakAndSearchlightModel.EvaluateFlakLifecycle(-0.1f, 0.5f, 2.0f, 2.0f).Active);
        Assert.False(FlakAndSearchlightModel.EvaluateFlakLifecycle(float.NaN, 0.5f, 2.0f, 2.0f).Active);
        Assert.False(FlakAndSearchlightModel.EvaluateFlakLifecycle(float.PositiveInfinity, 0.5f, 2.0f, 2.0f).Active);
    }

    [Fact]
    public void FlakBarrage_IsDeterministic_Bounded_RespectsClearanceAndFloor()
    {
        Span<FlakAndSearchlightModel.FlakAnchor> anchors =
        [
            new FlakAndSearchlightModel.FlakAnchor(1200.0, 5400.0, 1800.0, 0.0, 0.0, 0.0, 1.0f, 101u),
            new FlakAndSearchlightModel.FlakAnchor(1450.0, 5450.0, 1820.0, 0.0, 0.0, 0.0, 1.0f, 202u),
        ];

        var first = new FlakAndSearchlightModel.FlakBurstSample[FlakAndSearchlightModel.MaxActiveFlakPuffs];
        var second = new FlakAndSearchlightModel.FlakBurstSample[FlakAndSearchlightModel.MaxActiveFlakPuffs];

        int count1 = FlakAndSearchlightModel.EvaluateFlakBarrage(anchors, 4.25, 0.0f, 0.0f, 120.0, first);
        int count2 = FlakAndSearchlightModel.EvaluateFlakBarrage(anchors, 4.25, 0.0f, 0.0f, 120.0, second);

        Assert.InRange(count1, 1, FlakAndSearchlightModel.MaxActiveFlakPuffs);
        Assert.Equal(count1, count2);

        for (int i = 0; i < count1; i++)
        {
            Assert.Equal(first[i], second[i]);
            var s = first[i];
            Assert.True(s.Active);
            Assert.True(double.IsFinite(s.EastM) && double.IsFinite(s.NorthM) && double.IsFinite(s.AltitudeM));
            Assert.True(s.AltitudeM >= 120.0);
            Assert.InRange(s.AgeNorm, 0.0f, 1.0f);
            Assert.InRange(s.FlashIntensity, 0.0f, 1.0f);
            Assert.InRange(s.Opacity, 0.0f, 1.0f);

            // Verify clearance against the closest stationary anchor (zero wind, zero velocity).
            double minDist = double.MaxValue;
            for (int a = 0; a < anchors.Length; a++)
            {
                double de = s.EastM - anchors[a].EastM;
                double dn = s.NorthM - anchors[a].NorthM;
                double d = System.Math.Sqrt(de * de + dn * dn);
                if (d < minDist) minDist = d;
            }
            Assert.True(minDist <= FlakAndSearchlightModel.FlakMaxClearanceM + 1.0);
        }
    }

    [Fact]
    public void SearchlightBeam_AlwaysPointsUpward_NeverUnderground_AndHidesAtMidday()
    {
        var anchor = new FlakAndSearchlightModel.SearchlightAnchor(3400.0, -1800.0, 68.0, 0x12345678u);

        // Strictly inactive at midday or NaN.
        Assert.False(FlakAndSearchlightModel.EvaluateSearchlightBeam(anchor, 12.0, 3.0f).Active);
        Assert.False(FlakAndSearchlightModel.EvaluateSearchlightBeam(anchor, 12.0, 28.0f).Active);
        Assert.False(FlakAndSearchlightModel.EvaluateSearchlightBeam(anchor, 12.0, float.NaN).Active);

        // Sweeping at night across many timestamps and target positions must stay finite and upward.
        for (int i = 0; i < 64; i++)
        {
            double t = i * 3.7;
            bool hasTarget = (i & 1) == 0;
            FlakAndSearchlightModel.SearchlightBeamSample beam = FlakAndSearchlightModel.EvaluateSearchlightBeam(
                in anchor,
                t,
                sunElevationDeg: -14.0f,
                hasTarget: hasTarget,
                targetEastM: anchor.EastM + 1600.0 * System.Math.Cos(i * 0.3),
                targetNorthM: anchor.NorthM + 1600.0 * System.Math.Sin(i * 0.3),
                targetAltitudeM: 1900.0);

            Assert.True(beam.Active);
            Assert.True(float.IsFinite(beam.DirEast) && float.IsFinite(beam.DirNorth) && float.IsFinite(beam.DirUp));
            Assert.True(beam.DirUp > 0.35f, $"Beam pointed too low: dirUp={beam.DirUp}");
            float norm = MathF.Sqrt(beam.DirEast * beam.DirEast + beam.DirNorth * beam.DirNorth + beam.DirUp * beam.DirUp);
            Assert.InRange(norm, 0.999f, 1.001f);
            Assert.InRange(beam.LengthM, FlakAndSearchlightModel.SearchlightMinLengthM, FlakAndSearchlightModel.SearchlightMaxLengthM);
            Assert.True(beam.TipRadiusM > beam.BaseRadiusM && float.IsFinite(beam.TipRadiusM));
            Assert.True(beam.BaseAltitudeM > anchor.GroundAltitudeM);
            Assert.InRange(beam.Intensity, 0.5f, 1.0f);
        }
    }

    [Fact]
    public void EvaluationLoops_ZeroHeapAllocations()
    {
        var anchors = new[]
        {
            new FlakAndSearchlightModel.FlakAnchor(1000.0, 2000.0, 1600.0, 80.0, -45.0, 0.0, 1.0f, 17u),
            new FlakAndSearchlightModel.FlakAnchor(1200.0, 2100.0, 1650.0, 80.0, -45.0, 0.0, 1.0f, 31u),
        };
        var flakOut = new FlakAndSearchlightModel.FlakBurstSample[FlakAndSearchlightModel.MaxActiveFlakPuffs];
        var site = new FlakAndSearchlightModel.SearchlightAnchor(1500.0, 2200.0, 72.0, 0xBEEF1234u);

        void RunPass()
        {
            float accum = 0.0f;
            for (int step = 0; step < 1200; step++)
            {
                double t = step * 0.05;
                int n = FlakAndSearchlightModel.EvaluateFlakBarrage(anchors, t, 4.5f, 1.8f, 90.0, flakOut);
                if (n > 0)
                {
                    accum += flakOut[0].RadiusM;
                }

                FlakAndSearchlightModel.SearchlightBeamSample beam = FlakAndSearchlightModel.EvaluateSearchlightBeam(
                    in site, t, -12.0f, true, 2400.0, 3100.0, 1800.0);
                accum += beam.DirUp;
            }

            if (accum < -1e9f)
            {
                throw new InvalidOperationException();
            }
        }

        // Warm up JIT cleanly before probing.
        RunPass();

        long allocated = AllocationProbe.MinAllocatedBytes(RunPass);
        Assert.Equal(0L, allocated);
    }
}
