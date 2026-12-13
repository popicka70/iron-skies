using System;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class AirfieldWeatherSurfaceTests
{
    [Theory]
    [InlineData(AirfieldSurfaceType.Concrete, 42.0f)]
    [InlineData(AirfieldSurfaceType.Tarmac, 12.0f)]
    [InlineData(AirfieldSurfaceType.Grass, -8.0f)]
    [InlineData(AirfieldSurfaceType.SommerfeldTrack, 42.0f)]
    public void CalmClearAndDryDesert_ReturnStrictlyZeroDefault(
        AirfieldSurfaceType surfaceType, float sunElevationDeg)
    {
        AirfieldWeatherSurfaceModel.AirfieldWeatherSample sample = AirfieldWeatherSurfaceModel.Compute(
            rainIntensity: 0.0f,
            snowIntensity: 0.0f,
            lightningFlash: 0.0f,
            surfaceType: surfaceType,
            sunElevationDeg: sunElevationDeg,
            elapsedTimeSec: 123.45);

        Assert.Equal(default, sample);
        Assert.False(sample.AnyActive);
        Assert.Equal(0.0f, sample.Wetness);
        Assert.Equal(0.0f, sample.PuddleFill);
        Assert.Equal(0.0f, sample.RippleStrength);
        Assert.Equal(0.0f, sample.SnowCover);
        Assert.Equal(0.0f, sample.LightningGlint);
        Assert.Equal(0.0f, sample.FlowTimeSec);
    }

    [Theory]
    [InlineData(AirfieldSurfaceType.Concrete)]
    [InlineData(AirfieldSurfaceType.Tarmac)]
    [InlineData(AirfieldSurfaceType.Grass)]
    [InlineData(AirfieldSurfaceType.SommerfeldTrack)]
    public void SubThresholdPrecipitation_RemainsStrictlyDryEvenWithLightning(AirfieldSurfaceType surfaceType)
    {
        AirfieldWeatherSurfaceModel.AirfieldWeatherSample sample = AirfieldWeatherSurfaceModel.Compute(
            rainIntensity: 0.001f,
            snowIntensity: 0.0009f,
            lightningFlash: 0.85f,
            surfaceType: surfaceType,
            sunElevationDeg: 20.0f,
            elapsedTimeSec: 55.0);

        Assert.Equal(default, sample);
        Assert.False(sample.AnyActive);
    }

    [Fact]
    public void RainResponse_DifferentiatesAllFourSurfaceTypesPhysically()
    {
        const float rain = 0.80f;
        const float flash = 0.40f;
        const float sunElev = 28.0f;
        const double timeSec = 18.5;

        var concrete = AirfieldWeatherSurfaceModel.Compute(rain, 0.0f, flash, AirfieldSurfaceType.Concrete, sunElev, timeSec);
        var tarmac = AirfieldWeatherSurfaceModel.Compute(rain, 0.0f, flash, AirfieldSurfaceType.Tarmac, sunElev, timeSec);
        var psp = AirfieldWeatherSurfaceModel.Compute(rain, 0.0f, flash, AirfieldSurfaceType.SommerfeldTrack, sunElev, timeSec);
        var grass = AirfieldWeatherSurfaceModel.Compute(rain, 0.0f, flash, AirfieldSurfaceType.Grass, sunElev, timeSec);

        Assert.True(concrete.AnyActive);
        Assert.True(tarmac.AnyActive);
        Assert.True(psp.AnyActive);
        Assert.True(grass.AnyActive);

        // Concrete & tarmac develop pronounced wetness, standing puddles and active ripples.
        Assert.InRange(concrete.Wetness, 0.75f, 1.0f);
        Assert.InRange(concrete.PuddleFill, 0.70f, 1.0f);
        Assert.InRange(concrete.RippleStrength, 0.75f, 1.0f);
        Assert.InRange(tarmac.Wetness, 0.80f, 1.0f);
        Assert.InRange(tarmac.PuddleFill, 0.80f, 1.0f);
        Assert.InRange(tarmac.RippleStrength, 0.75f, 1.0f);

        // PSP / Sommerfeld Track pools noticeably between channels, less than smooth tarmac.
        Assert.InRange(psp.Wetness, 0.65f, 0.95f);
        Assert.InRange(psp.PuddleFill, 0.50f, 0.82f);
        Assert.True(psp.PuddleFill < tarmac.PuddleFill);

        // Grass stays damp without synthetic glassy mirror puddle sheets.
        Assert.InRange(grass.Wetness, 0.55f, 0.85f);
        Assert.InRange(grass.PuddleFill, 0.01f, 0.18f);
        Assert.True(grass.PuddleFill < psp.PuddleFill * 0.35f);
        Assert.True(grass.RippleStrength < concrete.RippleStrength * 0.35f);

        // Pure rain has zero snow and preserves lightning glint + flow phase.
        Assert.Equal(0.0f, concrete.SnowCover);
        Assert.Equal(flash, concrete.LightningGlint);
        Assert.Equal((float)timeSec, concrete.FlowTimeSec);
    }

    [Fact]
    public void RainIntensityRamp_IsMonotonicAcrossAllSurfaces()
    {
        AirfieldSurfaceType[] surfaces =
        {
            AirfieldSurfaceType.Concrete,
            AirfieldSurfaceType.Tarmac,
            AirfieldSurfaceType.Grass,
            AirfieldSurfaceType.SommerfeldTrack,
            AirfieldSurfaceType.DesertSand,
            AirfieldSurfaceType.CrushedLimestone,
            AirfieldSurfaceType.CompactedEarth,
            AirfieldSurfaceType.WinterSnow,
        };

        foreach (AirfieldSurfaceType surface in surfaces)
        {
            var light = AirfieldWeatherSurfaceModel.Compute(0.20f, 0.0f, 0.0f, surface, 18.0f, 10.0);
            var moderate = AirfieldWeatherSurfaceModel.Compute(0.55f, 0.0f, 0.0f, surface, 18.0f, 10.0);
            var heavy = AirfieldWeatherSurfaceModel.Compute(0.95f, 0.0f, 0.0f, surface, 18.0f, 10.0);

            Assert.True(light.Wetness < moderate.Wetness && moderate.Wetness < heavy.Wetness);
            Assert.True(light.PuddleFill <= moderate.PuddleFill && moderate.PuddleFill <= heavy.PuddleFill);
            Assert.True(light.RippleStrength < moderate.RippleStrength && moderate.RippleStrength < heavy.RippleStrength);
        }
    }

    [Fact]
    public void Snowstorm_ProducesSmoothBoundedSnowCoverWithoutFakeRainPuddles()
    {
        var lightSnow = AirfieldWeatherSurfaceModel.Compute(
            0.0f, 0.25f, 0.0f, AirfieldSurfaceType.Tarmac, 12.0f, 40.0);
        var heavySnow = AirfieldWeatherSurfaceModel.Compute(
            0.0f, 0.90f, 0.10f, AirfieldSurfaceType.Tarmac, 12.0f, 40.0);
        var grassSnow = AirfieldWeatherSurfaceModel.Compute(
            0.0f, 0.90f, 0.10f, AirfieldSurfaceType.Grass, 12.0f, 40.0);

        Assert.True(lightSnow.AnyActive);
        Assert.True(heavySnow.AnyActive);
        Assert.True(heavySnow.SnowCover > lightSnow.SnowCover);
        Assert.InRange(heavySnow.SnowCover, 0.70f, 0.95f);
        Assert.True(grassSnow.SnowCover > heavySnow.SnowCover);

        // Pure snow does not create standing rain puddles or raindrop ripples.
        Assert.Equal(0.0f, heavySnow.Wetness);
        Assert.Equal(0.0f, heavySnow.PuddleFill);
        Assert.Equal(0.0f, heavySnow.RippleStrength);
        Assert.Equal(0.10f, heavySnow.LightningGlint);
    }

    [Fact]
    public void NonFiniteAndOutOfRangeInputs_AreSanitizedGracefully()
    {
        var nanSample = AirfieldWeatherSurfaceModel.Compute(
            float.NaN, float.PositiveInfinity, float.NegativeInfinity,
            AirfieldSurfaceType.Concrete, float.NaN, double.NaN);

        Assert.Equal(default, nanSample);
        Assert.False(nanSample.AnyActive);

        var negSample = AirfieldWeatherSurfaceModel.Compute(
            -4.0f, -2.0f, -1.0f,
            AirfieldSurfaceType.Tarmac, -200.0f, -99.0);
        Assert.Equal(default, negSample);

        var overSample = AirfieldWeatherSurfaceModel.Compute(
            5.0f, 3.0f, 9.0f,
            AirfieldSurfaceType.SommerfeldTrack, 180.0f, 1e9);

        Assert.True(overSample.AnyActive);
        Assert.InRange(overSample.Wetness, 0.0f, 1.0f);
        Assert.InRange(overSample.PuddleFill, 0.0f, 1.0f);
        Assert.InRange(overSample.RippleStrength, 0.0f, 1.0f);
        Assert.InRange(overSample.SnowCover, 0.0f, 1.0f);
        Assert.InRange(overSample.LightningGlint, 0.0f, 1.0f);
        Assert.InRange(overSample.FlowTimeSec, 0.0f, AirfieldWeatherSurfaceModel.FlowTimePeriodSec);
    }

    [Fact]
    public void AllocationProbe_ComputeIsDeterministicAndZeroBytes()
    {
        AirfieldWeatherSurfaceModel.AirfieldWeatherSample first = AirfieldWeatherSurfaceModel.Compute(
            0.82f, 0.10f, 0.35f, AirfieldSurfaceType.Concrete, 16.5f, 345.678);
        AirfieldWeatherSurfaceModel.AirfieldWeatherSample second = AirfieldWeatherSurfaceModel.Compute(
            0.82f, 0.10f, 0.35f, AirfieldSurfaceType.Concrete, 16.5f, 345.678);
        Assert.Equal(first, second);

        // Warm up all branches and tiered JIT before measuring thread allocations.
        float sink = 0.0f;
        for (int i = 0; i < 256; i++)
        {
            var s = AirfieldWeatherSurfaceModel.Compute(
                0.78f, 0.15f, 0.25f, (AirfieldSurfaceType)(i & 7), 24.0f, i * 0.016);
            var dry = AirfieldWeatherSurfaceModel.Compute(
                0.0f, 0.0f, 0.0f, (AirfieldSurfaceType)(i & 7), 42.0f, i * 0.016);
            sink += s.Wetness + s.PuddleFill + s.RippleStrength + s.SnowCover + dry.Wetness;
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            var s = AirfieldWeatherSurfaceModel.Compute(
                0.85f, 0.15f, 0.30f, (AirfieldSurfaceType)(i & 7), 14.0f, i * 0.016);
            sink += s.Wetness + s.PuddleFill + s.RippleStrength + s.SnowCover + s.FlowTimeSec;
        }
        long after = GC.GetAllocatedBytesForCurrentThread();

        Assert.Equal(0L, after - before);
        Assert.True(float.IsFinite(sink));
    }

    [Fact]
    public void ExtendedSurfaces_DesertDrainsFastAndWinterSnowRetainsCover()
    {
        var tarmacRain = AirfieldWeatherSurfaceModel.Compute(0.85f, 0.0f, 0.0f, AirfieldSurfaceType.Tarmac, 18.0f, 10.0);
        var desertRain = AirfieldWeatherSurfaceModel.Compute(0.85f, 0.0f, 0.0f, AirfieldSurfaceType.DesertSand, 18.0f, 10.0);
        var limeRain = AirfieldWeatherSurfaceModel.Compute(0.85f, 0.0f, 0.0f, AirfieldSurfaceType.CrushedLimestone, 18.0f, 10.0);
        var earthRain = AirfieldWeatherSurfaceModel.Compute(0.85f, 0.0f, 0.0f, AirfieldSurfaceType.CompactedEarth, 18.0f, 10.0);
        var winterSnow = AirfieldWeatherSurfaceModel.Compute(0.0f, 0.60f, 0.0f, AirfieldSurfaceType.WinterSnow, 18.0f, 10.0);

        Assert.True(desertRain.PuddleFill < tarmacRain.PuddleFill * 0.35f);
        Assert.True(limeRain.PuddleFill < tarmacRain.PuddleFill);
        Assert.True(earthRain.PuddleFill > desertRain.PuddleFill);
        Assert.InRange(winterSnow.SnowCover, 0.60f, 1.0f);
    }
}
