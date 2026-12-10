using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class WaterWeatherAndNightTests
{
    [Theory]
    [InlineData(42.0f, 24.0f, 0.95f, 0.0f)]
    [InlineData(24.0f, 18.0f, 0.85f, 2.5f)]
    [InlineData(2.0f, 15.0f, 1.0f, 5.0f)]
    [InlineData(65.0f, -20.0f, 0.0f, 9.5f)]
    public void MiddayCalmClear_ReturnsStrictlyZeroDefault(
        float sunElevationDeg,
        float moonElevationDeg,
        float moonIllumination,
        float windSpeedMs)
    {
        WaterWeatherAndNightModel.WaterWeatherNightSample sample = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: sunElevationDeg,
            moonElevationDeg: moonElevationDeg,
            moonIllumination: moonIllumination,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: windSpeedMs,
            overcastFactor: 0.0f,
            elapsedTimeSec: 123.45);

        Assert.Equal(default, sample);
        Assert.False(sample.AnyActive);
        Assert.Equal(0.0f, sample.MoonGlintGain);
        Assert.Equal(0.0f, sample.MoonElevationFactor);
        Assert.Equal(0.0f, sample.RainDimpleStrength);
        Assert.Equal(0.0f, sample.StormDarkening);
        Assert.Equal(0.0f, sample.LightningFlashGain);
        Assert.Equal(0.0f, sample.RippleTimeSec);
    }

    [Fact]
    public void SubThresholdRainAndLightningAtMidday_RemainStrictlyInactive()
    {
        WaterWeatherAndNightModel.WaterWeatherNightSample sample = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: 2.0f,
            moonElevationDeg: 22.0f,
            moonIllumination: 0.90f,
            rainIntensity: 0.001f,
            lightningFlash: 0.001f,
            windSpeedMs: 9.9f,
            overcastFactor: 0.80f,
            elapsedTimeSec: 42.0);

        Assert.Equal(default, sample);
        Assert.False(sample.AnyActive);
    }

    [Fact]
    public void ClearMoonlitNight_RampsMoonGlintMonotonicallyWithoutRainOrStorm()
    {
        var dusk = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: 0.5f,
            moonElevationDeg: 20.0f,
            moonIllumination: 0.85f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 3.0f,
            overcastFactor: 0.0f,
            elapsedTimeSec: 60.0);

        var twilight = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: -2.0f,
            moonElevationDeg: 20.0f,
            moonIllumination: 0.85f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 3.0f,
            overcastFactor: 0.0f,
            elapsedTimeSec: 60.0);

        var deepNight = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: -12.0f,
            moonElevationDeg: 20.0f,
            moonIllumination: 0.85f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 3.0f,
            overcastFactor: 0.0f,
            elapsedTimeSec: 60.0);

        Assert.True(dusk.AnyActive);
        Assert.True(twilight.AnyActive);
        Assert.True(deepNight.AnyActive);
        Assert.True(dusk.MoonGlintGain > 0.0f);
        Assert.True(dusk.MoonGlintGain < twilight.MoonGlintGain);
        Assert.True(twilight.MoonGlintGain < deepNight.MoonGlintGain);
        Assert.InRange(deepNight.MoonGlintGain, 0.75f, 0.95f);
        Assert.Equal(1.0f, deepNight.MoonElevationFactor);

        // Dry calm night keeps rain, storm darkening, lightning, and ripple time strictly zero.
        Assert.Equal(0.0f, deepNight.RainDimpleStrength);
        Assert.Equal(0.0f, deepNight.StormDarkening);
        Assert.Equal(0.0f, deepNight.LightningFlashGain);
        Assert.Equal(0.0f, deepNight.RippleTimeSec);
    }

    [Fact]
    public void MoonBelowHorizonOrNewMoon_SuppressesMoonGlint()
    {
        var belowHorizon = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: -14.0f,
            moonElevationDeg: -4.0f,
            moonIllumination: 1.0f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 2.0f,
            overcastFactor: 0.0f,
            elapsedTimeSec: 10.0);

        var newMoon = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: -14.0f,
            moonElevationDeg: 24.0f,
            moonIllumination: 0.01f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 2.0f,
            overcastFactor: 0.0f,
            elapsedTimeSec: 10.0);

        Assert.Equal(default, belowHorizon);
        Assert.Equal(default, newMoon);
    }

    [Fact]
    public void OvercastVeilsMoonlightGlint()
    {
        var clear = WaterWeatherAndNightModel.Compute(
            -10.0f, 22.0f, 0.90f, 0.0f, 0.0f, 3.0f, 0.0f, 15.0);
        var overcast = WaterWeatherAndNightModel.Compute(
            -10.0f, 22.0f, 0.90f, 0.0f, 0.0f, 3.0f, 0.95f, 15.0);

        Assert.True(overcast.MoonGlintGain < clear.MoonGlintGain * 0.25f);
    }

    [Fact]
    public void RainyChannelStorm_ActivatesDimplesStormDarkeningAndLightning()
    {
        var lightRain = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: 32.0f,
            moonElevationDeg: -15.0f,
            moonIllumination: 0.0f,
            rainIntensity: 0.25f,
            lightningFlash: 0.0f,
            windSpeedMs: 8.0f,
            overcastFactor: 0.70f,
            elapsedTimeSec: 12.5);

        var heavyStorm = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: 32.0f,
            moonElevationDeg: -15.0f,
            moonIllumination: 0.0f,
            rainIntensity: 0.88f,
            lightningFlash: 0.65f,
            windSpeedMs: 17.0f,
            overcastFactor: 0.96f,
            elapsedTimeSec: 45.25);

        Assert.True(lightRain.AnyActive);
        Assert.True(heavyStorm.AnyActive);
        Assert.Equal(0.0f, heavyStorm.MoonGlintGain);
        Assert.True(heavyStorm.RainDimpleStrength > lightRain.RainDimpleStrength);
        Assert.InRange(heavyStorm.RainDimpleStrength, 0.85f, 1.0f);
        Assert.True(heavyStorm.StormDarkening > lightRain.StormDarkening);
        Assert.InRange(heavyStorm.StormDarkening, 0.80f, 1.0f);
        Assert.Equal(0.65f, heavyStorm.LightningFlashGain);
        Assert.Equal(45.25f, heavyStorm.RippleTimeSec);
    }

    [Fact]
    public void DryGaleWindAboveThreshold_DarkensSeaWithoutFakeRainDimples()
    {
        var gale = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: 35.0f,
            moonElevationDeg: -10.0f,
            moonIllumination: 0.0f,
            rainIntensity: 0.0f,
            lightningFlash: 0.0f,
            windSpeedMs: 16.0f,
            overcastFactor: 0.60f,
            elapsedTimeSec: 80.0);

        Assert.True(gale.AnyActive);
        Assert.InRange(gale.StormDarkening, 0.60f, 0.90f);
        Assert.Equal(0.0f, gale.RainDimpleStrength);
        Assert.Equal(0.0f, gale.MoonGlintGain);
        Assert.Equal(0.0f, gale.LightningFlashGain);
        Assert.Equal(0.0f, gale.RippleTimeSec);
    }

    [Fact]
    public void NonFiniteAndOutOfRangeInputs_AreSanitizedGracefully()
    {
        var nanSample = WaterWeatherAndNightModel.Compute(
            float.NaN, float.PositiveInfinity, float.NaN,
            float.NaN, float.NegativeInfinity, float.NaN,
            float.PositiveInfinity, double.NaN);

        Assert.Equal(default, nanSample);
        Assert.False(nanSample.AnyActive);

        var negSample = WaterWeatherAndNightModel.Compute(
            20.0f, -180.0f, -5.0f,
            -2.0f, -3.0f, -12.0f,
            -1.0f, -500.0);

        Assert.Equal(default, negSample);

        var extreme = WaterWeatherAndNightModel.Compute(
            sunElevationDeg: -45.0f,
            moonElevationDeg: 30.0f,
            moonIllumination: 5.0f,
            rainIntensity: 4.0f,
            lightningFlash: 3.0f,
            windSpeedMs: 120.0f,
            overcastFactor: 0.2f,
            elapsedTimeSec: 1e9);

        Assert.True(extreme.AnyActive);
        Assert.InRange(extreme.MoonGlintGain, 0.0f, 1.0f);
        Assert.InRange(extreme.MoonElevationFactor, 0.0f, 1.0f);
        Assert.InRange(extreme.RainDimpleStrength, 0.0f, 1.0f);
        Assert.InRange(extreme.StormDarkening, 0.0f, 1.0f);
        Assert.InRange(extreme.LightningFlashGain, 0.0f, 1.0f);
        Assert.InRange(extreme.RippleTimeSec, 0.0f, WaterWeatherAndNightModel.RippleTimePeriodSec);
    }

    [Fact]
    public void AllocationProbe_ComputeIsDeterministicAndZeroBytes()
    {
        WaterWeatherAndNightModel.WaterWeatherNightSample first = WaterWeatherAndNightModel.Compute(
            -8.5f, 22.0f, 0.88f, 0.72f, 0.35f, 14.5f, 0.45f, 345.678);
        WaterWeatherAndNightModel.WaterWeatherNightSample second = WaterWeatherAndNightModel.Compute(
            -8.5f, 22.0f, 0.88f, 0.72f, 0.35f, 14.5f, 0.45f, 345.678);
        Assert.Equal(first, second);

        // Warm up all branches and tiered JIT before measuring thread allocations.
        float sink = 0.0f;
        for (int i = 0; i < 256; i++)
        {
            var active = WaterWeatherAndNightModel.Compute(
                -10.0f, 20.0f, 0.85f, 0.75f, 0.25f, 15.0f, 0.30f, i * 0.016);
            var calm = WaterWeatherAndNightModel.Compute(
                42.0f, 24.0f, 0.85f, 0.0f, 0.0f, 2.5f, 0.0f, i * 0.016);
            sink += active.MoonGlintGain + active.RainDimpleStrength + active.StormDarkening + calm.MoonGlintGain;
        }

        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            for (int i = 0; i < 10_000; i++)
            {
                var s = WaterWeatherAndNightModel.Compute(
                    -9.0f, 24.0f, 0.85f, 0.80f, 0.40f, 16.0f, 0.40f, i * 0.016);
                var dry = WaterWeatherAndNightModel.Compute(
                    42.0f, 24.0f, 0.85f, 0.0f, 0.0f, 2.5f, 0.0f, i * 0.016);
                sink += s.MoonGlintGain + s.RainDimpleStrength + s.StormDarkening
                    + s.LightningFlashGain + s.RippleTimeSec + dry.MoonGlintGain;
            }
        });

        Assert.Equal(0L, allocated);
        Assert.True(float.IsFinite(sink));
    }
}
