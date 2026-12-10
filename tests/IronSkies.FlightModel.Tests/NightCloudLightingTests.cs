using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class NightCloudLightingTests
{
    [Theory]
    [InlineData(1.0f)]
    [InlineData(1.01f)]
    [InlineData(4.5f)]
    [InlineData(12.0f)]
    [InlineData(24.0f)]
    [InlineData(42.0f)]
    [InlineData(85.0f)]
    public void DaytimeAtOrAboveOneDegree_ReturnsStrictlyInactiveDefault(float sunElevationDeg)
    {
        CloudLightingModel.NightCloudLightingParams p =
            CloudLightingModel.EvaluateNightCloudLighting(
                sunElevationDeg: sunElevationDeg,
                moonDirection: (0.35f, 0.45f, -0.82f),
                moonIllumination: 1.0f,
                auroraStrength: 1.0f,
                overcastWeight: 0.25f,
                lightningFlash: 0.95f);

        Assert.Equal(default, p);
        Assert.False(p.Active);
        Assert.Equal(0.0f, p.NightWeight);
        Assert.Equal(0.0f, p.MoonSilverStrength);
        Assert.Equal(0.0f, p.AuroraCloudGlow);
        Assert.Equal(0.0f, p.LightningCoreGlow);
    }

    [Fact]
    public void NonFiniteInputs_ReturnStrictlyInactiveDefault()
    {
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(float.NaN, (0.3f, 0.4f, -0.8f), 0.9f, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(float.NegativeInfinity, (0.3f, 0.4f, -0.8f), 0.9f, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (float.NaN, 0.4f, -0.8f), 0.9f, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, float.PositiveInfinity, -0.8f), 0.9f, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, float.NegativeInfinity), 0.9f, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), float.NaN, 0.5f, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.9f, float.NaN, 0.1f, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.9f, 0.5f, float.NaN, 0.4f));
        Assert.Equal(default, CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.9f, 0.5f, 0.1f, float.PositiveInfinity));

        Assert.Equal(0.0f, CloudLightingModel.MoonSilverScatterGain(float.NaN, 0.3f));
        Assert.Equal(0.0f, CloudLightingModel.MoonSilverScatterGain(0.9f, float.NaN));
    }

    [Fact]
    public void OutOfRangeInputs_ClampSafelyAndZeroMoonVectorFallsBackBelowHorizon()
    {
        var clamped = CloudLightingModel.EvaluateNightCloudLighting(
            sunElevationDeg: -20.0f,
            moonDirection: (0.0f, 0.0f, 0.0f),
            moonIllumination: 2.5f,
            auroraStrength: 3.0f,
            overcastWeight: -0.5f,
            lightningFlash: 5.0f);

        Assert.True(clamped.Active);
        Assert.Equal(1.0f, clamped.NightWeight);
        Assert.Equal(-1.0f, clamped.MoonDirY);
        Assert.Equal(0.0f, clamped.MoonSilverStrength);
        Assert.Equal(1.0f, clamped.MoonIllumination);
        Assert.Equal(1.0f, clamped.AuroraCloudGlow);
        Assert.InRange(clamped.LightningCoreGlow, 0.5f, 1.0f);
    }

    [Fact]
    public void NightWeight_RampsSmoothlyFromCivilTwilightIntoDeepNight()
    {
        var dusk = CloudLightingModel.EvaluateNightCloudLighting(-0.5f, (0.3f, 0.4f, -0.8f), 0.9f, 0.0f, 0.0f, 0.0f);
        var nautical = CloudLightingModel.EvaluateNightCloudLighting(-3.0f, (0.3f, 0.4f, -0.8f), 0.9f, 0.0f, 0.0f, 0.0f);
        var deepNight = CloudLightingModel.EvaluateNightCloudLighting(-12.0f, (0.3f, 0.4f, -0.8f), 0.9f, 0.0f, 0.0f, 0.0f);

        Assert.True(dusk.Active && nautical.Active && deepNight.Active);
        Assert.True(dusk.NightWeight > 0.0f && dusk.NightWeight < nautical.NightWeight);
        Assert.True(nautical.NightWeight < deepNight.NightWeight);
        Assert.Equal(1.0f, deepNight.NightWeight);
    }

    [Fact]
    public void LunarSilverLining_ScalesWithMoonIlluminationHorizonAndBacklitPhaseAngle()
    {
        var moonDirUp = (0.35f, 0.42f, -0.84f);
        var moonDirBelow = (0.35f, -0.25f, -0.90f);

        var newMoon = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, moonDirUp, 0.0f, 0.0f, 0.0f, 0.0f);
        var crescent = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, moonDirUp, 0.25f, 0.0f, 0.0f, 0.0f);
        var halfMoon = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, moonDirUp, 0.55f, 0.0f, 0.0f, 0.0f);
        var fullMoon = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, moonDirUp, 1.0f, 0.0f, 0.0f, 0.0f);
        var moonDown = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, moonDirBelow, 1.0f, 0.0f, 0.0f, 0.0f);

        Assert.Equal(0.0f, newMoon.MoonSilverStrength);
        Assert.Equal(0.0f, moonDown.MoonSilverStrength);
        Assert.True(crescent.MoonSilverStrength > 0.0f);
        Assert.True(crescent.MoonSilverStrength < halfMoon.MoonSilverStrength);
        Assert.True(halfMoon.MoonSilverStrength < fullMoon.MoonSilverStrength);
        Assert.Equal(1.0f, fullMoon.MoonSilverStrength, 4);

        // Normalized moon direction is preserved unit-length.
        float len = MathF.Sqrt(
            fullMoon.MoonDirX * fullMoon.MoonDirX
            + fullMoon.MoonDirY * fullMoon.MoonDirY
            + fullMoon.MoonDirZ * fullMoon.MoonDirZ);
        Assert.InRange(len, 0.9999f, 1.0001f);

        // Dual-lobe Henyey-Greenstein lunar scatter peaks sharply on thin backlit cloud edges.
        float frontCore = CloudLightingModel.MoonSilverScatterGain(-0.80f, 0.85f);
        float sideCore = CloudLightingModel.MoonSilverScatterGain(0.00f, 0.85f);
        float backCore = CloudLightingModel.MoonSilverScatterGain(0.92f, 0.85f);
        float backRim = CloudLightingModel.MoonSilverScatterGain(0.92f, 0.22f);

        Assert.True(frontCore < sideCore && sideCore < backCore);
        Assert.True(backRim > backCore * 2.0f,
            $"Expected moonlit thin edge ({backRim}) > 2x backlit core ({backCore}).");
    }

    [Fact]
    public void AuroraCloudBounce_IsStrictlyZeroBelowFiftyFiveNorthAndRisesSmoothlyWithStrength()
    {
        var normandyAurora = AuroraSkyModel.Compute(49.27, -14.0f, 0.15f, 0.3f, 60.0);
        var londonAurora = AuroraSkyModel.Compute(51.51, -14.0f, 0.15f, 0.3f, 60.0);
        Assert.Equal(0.0f, normandyAurora.Strength);
        Assert.Equal(0.0f, londonAurora.Strength);

        var normandyClouds = CloudLightingModel.EvaluateNightCloudLighting(
            -14.0f, (0.35f, 0.40f, -0.84f), 0.3f, normandyAurora.Strength, 0.15f, 0.0f);
        var londonClouds = CloudLightingModel.EvaluateNightCloudLighting(
            -14.0f, (0.35f, 0.40f, -0.84f), 0.3f, londonAurora.Strength, 0.15f, 0.0f);
        Assert.Equal(0.0f, normandyClouds.AuroraCloudGlow);
        Assert.Equal(0.0f, londonClouds.AuroraCloudGlow);

        var southNorway = AuroraSkyModel.Compute(58.5, -14.0f, 0.15f, 0.2f, 60.0);
        var midNorway = AuroraSkyModel.Compute(62.5, -14.0f, 0.15f, 0.2f, 60.0);
        var arcticNorway = AuroraSkyModel.Compute(66.5, -14.0f, 0.15f, 0.2f, 60.0);

        var cSouth = CloudLightingModel.EvaluateNightCloudLighting(
            -14.0f, (0.35f, 0.40f, -0.84f), 0.2f, southNorway.Strength, 0.15f, 0.0f);
        var cMid = CloudLightingModel.EvaluateNightCloudLighting(
            -14.0f, (0.35f, 0.40f, -0.84f), 0.2f, midNorway.Strength, 0.15f, 0.0f);
        var cArctic = CloudLightingModel.EvaluateNightCloudLighting(
            -14.0f, (0.35f, 0.40f, -0.84f), 0.2f, arcticNorway.Strength, 0.15f, 0.0f);

        Assert.True(cSouth.AuroraCloudGlow > 0.0f);
        Assert.True(cSouth.AuroraCloudGlow < cMid.AuroraCloudGlow);
        Assert.True(cMid.AuroraCloudGlow < cArctic.AuroraCloudGlow);
    }

    [Fact]
    public void StormLightningCoreGlow_IsZeroAtOrBelowThresholdAndScalesMonotonically()
    {
        var none = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.5f, 0.0f, 0.7f, 0.0f);
        var threshold = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.5f, 0.0f, 0.7f, 0.01f);
        var weak = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.5f, 0.0f, 0.7f, 0.15f);
        var medium = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.5f, 0.0f, 0.7f, 0.50f);
        var peak = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.3f, 0.4f, -0.8f), 0.5f, 0.0f, 0.7f, 1.00f);

        Assert.Equal(0.0f, none.LightningCoreGlow);
        Assert.Equal(0.0f, threshold.LightningCoreGlow);
        Assert.True(weak.LightningCoreGlow > 0.0f);
        Assert.True(weak.LightningCoreGlow < medium.LightningCoreGlow);
        Assert.True(medium.LightningCoreGlow < peak.LightningCoreGlow);
        Assert.InRange(peak.LightningCoreGlow, 0.85f, 1.0f);
    }

    [Fact]
    public void AllocationProbe_EvaluationIsDeterministicAndZeroBytes()
    {
        var first = CloudLightingModel.EvaluateNightCloudLighting(
            -12.5f, (0.35f, 0.41f, -0.84f), 0.85f, 0.65f, 0.25f, 0.55f);
        var second = CloudLightingModel.EvaluateNightCloudLighting(
            -12.5f, (0.35f, 0.41f, -0.84f), 0.85f, 0.65f, 0.25f, 0.55f);
        Assert.Equal(first, second);

        float sink = 0.0f;
        for (int i = 0; i < 256; i++)
        {
            var n = CloudLightingModel.EvaluateNightCloudLighting(-14.0f, (0.35f, 0.41f, -0.84f), 0.85f, 0.5f, 0.2f, 0.4f);
            var d = CloudLightingModel.EvaluateNightCloudLighting(42.0f, (0.35f, 0.41f, -0.84f), 0.85f, 0.5f, 0.2f, 0.4f);
            sink += n.MoonSilverStrength + n.AuroraCloudGlow + n.LightningCoreGlow
                + d.NightWeight + CloudLightingModel.MoonSilverScatterGain(0.92f, 0.25f);
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                var moonlit = CloudLightingModel.EvaluateNightCloudLighting(
                    -14.0f, (0.35f, 0.41f, -0.84f), 0.85f, 0.0f, 0.15f, 0.0f);
                var aurora = CloudLightingModel.EvaluateNightCloudLighting(
                    -14.0f, (0.20f, 0.30f, -0.93f), 0.35f, 0.82f, 0.20f, 0.0f);
                var storm = CloudLightingModel.EvaluateNightCloudLighting(
                    -16.0f, (0.35f, 0.41f, -0.84f), 0.40f, 0.0f, 0.85f, 0.72f);
                var midday = CloudLightingModel.EvaluateNightCloudLighting(
                    42.0f, (0.35f, 0.41f, -0.84f), 0.85f, 0.0f, 0.0f, 0.0f);
                sink += moonlit.MoonSilverStrength + aurora.AuroraCloudGlow + storm.LightningCoreGlow
                    + midday.NightWeight + CloudLightingModel.MoonSilverScatterGain(0.88f, 0.24f);
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
