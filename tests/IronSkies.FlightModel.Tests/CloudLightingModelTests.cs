using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class CloudLightingModelTests
{
    [Theory]
    [InlineData(-1.0f)]
    [InlineData(0.0f)]
    [InlineData(0.5f)]
    [InlineData(1.0f)]
    public void HenyeyGreensteinIsIsotropicAtZeroG(float cosTheta)
    {
        float p = CloudLightingModel.HenyeyGreenstein(cosTheta, 0.0f);
        Assert.Equal(1.0f / (4.0f * MathF.PI), p, 5);
    }

    [Theory]
    [InlineData(0.0f)]
    [InlineData(0.45f)]
    [InlineData(0.78f)]
    public void HenyeyGreensteinIntegratesToUnityOverUnitSphere(float g)
    {
        // Numerical midpoint integration of 2*pi * integral_{-1}^{1} P(mu, g) dmu.
        const int steps = 4096;
        double dmu = 2.0 / steps;
        double sum = 0.0;
        for (int i = 0; i < steps; i++)
        {
            float mu = (float)(-1.0 + (i + 0.5) * dmu);
            sum += CloudLightingModel.HenyeyGreenstein(mu, g) * dmu;
        }

        double integral = 2.0 * System.Math.PI * sum;
        Assert.InRange(integral, 0.999, 1.001);
    }

    [Fact]
    public void ForwardScatterPeaksForBacklitThinCloudEdges()
    {
        float frontCore = CloudLightingModel.ForwardScatterGain(-0.8f, 0.85f);
        float sideCore = CloudLightingModel.ForwardScatterGain(0.0f, 0.85f);
        float backCore = CloudLightingModel.ForwardScatterGain(0.9f, 0.85f);
        float backRim = CloudLightingModel.ForwardScatterGain(0.9f, 0.20f);

        Assert.True(frontCore < sideCore && sideCore < backCore);
        Assert.True(backRim > backCore * 1.4f, $"Silver-lining rim ({backRim}) must glow brighter than core ({backCore})");
    }

    [Fact]
    public void MiddayFrontLitForwardScatterWeightIsZeroWhileLowSunIsActive()
    {
        // Front-lit & side-lit midday poses get zero forward-scatter shift (midday invariance).
        Assert.Equal(0.0f, CloudLightingModel.ForwardScatterWeight(-0.8f, 0.0f));
        Assert.Equal(0.0f, CloudLightingModel.ForwardScatterWeight(0.0f, 0.0f));
        Assert.Equal(0.0f, CloudLightingModel.ForwardScatterWeight(0.55f, 0.0f));

        // Directly looking into the sun at midday gets mild silver-lining lift.
        Assert.InRange(CloudLightingModel.ForwardScatterWeight(0.96f, 0.0f), 0.15f, 0.30f);

        // Dawn/dusk low sun activates strong forward scattering across backlit angles.
        float dawn = SkyAtmosphereModel.Evaluate(4.5f).LowSunFactor;
        Assert.InRange(CloudLightingModel.ForwardScatterWeight(0.85f, dawn), 0.60f, 0.80f);
    }

    [Fact]
    public void BacklitWrapTintLiftsDarkFrontalCloudsAtDawnWhileStayingMiddayInvariant()
    {
        // Midday (lowSunWeight == 0): exact core tint preservation.
        Assert.Equal(0.32f, CloudLightingModel.BacklitWrapTint(0.32f, 0.90f, 0.0f));
        Assert.Equal(0.95f, CloudLightingModel.BacklitWrapTint(0.95f, -0.50f, 0.0f));

        // Dawn (4.5 deg): darkened frontal clouds get lifted toward natural backlit glow.
        float dawn = SkyAtmosphereModel.Evaluate(4.5f).LowSunFactor;
        float lifted = CloudLightingModel.BacklitWrapTint(0.32f, 0.85f, dawn);
        Assert.True(lifted > 0.50f, $"Expected dawn backlit wrap lift > 0.50, got {lifted}");
    }
}
