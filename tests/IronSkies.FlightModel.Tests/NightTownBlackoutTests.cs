using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class NightTownBlackoutTests
{
    [Fact]
    public void MiddayAndAboveThreeDegrees_StrictlyZeroInvariance()
    {
        float[] daylightElevations =
        [
            3.0f,
            3.0001f,
            4.5f,
            10.0f,
            24.0f,
            42.0f,
            75.0f,
            90.0f,
            float.NaN,
            float.PositiveInfinity,
        ];

        foreach (float elevation in daylightElevations)
        {
            Assert.Equal(0.0f, SkyAtmosphereModel.ComputeBlackoutLightFactor(elevation));
        }
    }

    [Fact]
    public void TwilightToNightRamp_IsSmoothAndMonotonicFromPlusThreeToMinusSixDegrees()
    {
        float prev = 0.0f;
        for (float elev = 3.0f; elev >= -6.0f; elev -= 0.25f)
        {
            float factor = SkyAtmosphereModel.ComputeBlackoutLightFactor(elev);
            Assert.True(float.IsFinite(factor), $"Non-finite blackout factor at {elev} deg: {factor}");
            Assert.InRange(factor, 0.0f, 1.0f);
            Assert.True(
                factor >= prev - 1e-6f,
                $"Blackout factor regressed at {elev} deg: {factor} < {prev}");

            if (elev < 2.9f && elev > -4.9f)
            {
                Assert.True(
                    factor > prev,
                    $"Expected strictly rising blackout factor across twilight at {elev} deg.");
            }

            prev = factor;
        }

        Assert.Equal(0.0f, SkyAtmosphereModel.ComputeBlackoutLightFactor(3.0f));
        Assert.Equal(0.5f, SkyAtmosphereModel.ComputeBlackoutLightFactor(-1.0f), precision: 4);
        Assert.Equal(1.0f, SkyAtmosphereModel.ComputeBlackoutLightFactor(-5.0f));
        Assert.Equal(1.0f, SkyAtmosphereModel.ComputeBlackoutLightFactor(-6.0f));
        Assert.Equal(1.0f, SkyAtmosphereModel.ComputeBlackoutLightFactor(-12.0f));
    }

    [Fact]
    public void Output_IsAlwaysFiniteAndBoundedInUnitInterval()
    {
        float[] probes =
        [
            float.NegativeInfinity,
            -1e6f,
            -90.0f,
            -7.0f,
            -5.0f,
            -2.5f,
            0.0f,
            1.5f,
            2.999f,
            3.0f,
            42.0f,
            1e6f,
            float.PositiveInfinity,
            float.NaN,
        ];

        foreach (float elevation in probes)
        {
            float factor = SkyAtmosphereModel.ComputeBlackoutLightFactor(elevation);
            Assert.True(float.IsFinite(factor), $"Non-finite blackout factor for {elevation}: {factor}");
            Assert.InRange(factor, 0.0f, 1.0f);
        }
    }

    [Fact]
    public void SteadyStateEvaluation_AllocatesZeroBytes()
    {
        // Warm up JIT before probing allocations.
        _ = SkyAtmosphereModel.ComputeBlackoutLightFactor(-7.0f);
        _ = SkyAtmosphereModel.ComputeBlackoutLightFactor(42.0f);

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            float accum = 0.0f;
            for (int i = 0; i < 4000; i++)
            {
                float elev = 12.0f - (i % 24);
                accum += SkyAtmosphereModel.ComputeBlackoutLightFactor(elev);
            }

            if (accum < -1.0f)
            {
                throw new InvalidOperationException();
            }
        });

        Assert.Equal(0L, allocated);
    }
}
