using System;
using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class CanopyWeatherFxTests
{
    [Theory]
    [InlineData(0.0, 0.0)]
    [InlineData(0.0, 3_000.0)]
    [InlineData(120.0, 0.0)]
    [InlineData(110.0, 3_000.0)]
    [InlineData(140.0, 5_499.0)]
    public void CalmClearBelowFrostAltitude_ReturnsStrictlyZero(double iasMs, double altitudeMeters)
    {
        CanopyWeatherFxModel.CanopyWeatherSample sample = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f,
            snowIntensity: 0.0f,
            lightningFlash: 0.0f,
            indicatedAirspeedMs: iasMs,
            altitudeMeters: altitudeMeters,
            elapsedTimeSec: 42.5);

        Assert.False(sample.AnyActive);
        Assert.Equal(0.0f, sample.RainStrength);
        Assert.Equal(0.0f, sample.SlipstreamStretch);
        Assert.Equal(0.0f, sample.FrostRimeStrength);
        Assert.Equal(0.0f, sample.LightningGlint);
        Assert.Equal(0.0f, sample.FlowTime);
    }

    [Fact]
    public void SubThresholdPrecipitation_ReturnsStrictlyZero()
    {
        CanopyWeatherFxModel.CanopyWeatherSample sample = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0005f,
            snowIntensity: 0.0008f,
            lightningFlash: 0.5f,
            indicatedAirspeedMs: 80.0,
            altitudeMeters: 1_500.0,
            elapsedTimeSec: 12.0);

        Assert.False(sample.AnyActive);
        Assert.Equal(0.0f, sample.RainStrength);
        Assert.Equal(0.0f, sample.FrostRimeStrength);
    }

    [Fact]
    public void StationaryRain_ProducesBeadsWithZeroStretch()
    {
        CanopyWeatherFxModel.CanopyWeatherSample parked = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.85f,
            snowIntensity: 0.0f,
            lightningFlash: 0.25f,
            indicatedAirspeedMs: 0.0,
            altitudeMeters: 50.0,
            elapsedTimeSec: 5.0);

        Assert.True(parked.AnyActive);
        Assert.InRange(parked.RainStrength, 0.70f, 1.0f);
        Assert.Equal(0.0f, parked.SlipstreamStretch);
        Assert.Equal(0.0f, parked.FrostRimeStrength);
        Assert.Equal(0.25f, parked.LightningGlint);
        Assert.True(parked.FlowTime > 0.0f);

        CanopyWeatherFxModel.CanopyWeatherSample slowTaxi = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.85f,
            snowIntensity: 0.0f,
            lightningFlash: 0.0f,
            indicatedAirspeedMs: 15.0,
            altitudeMeters: 50.0,
            elapsedTimeSec: 5.0);

        Assert.InRange(slowTaxi.SlipstreamStretch, 0.01f, 0.15f);
    }

    [Fact]
    public void HighSpeedCruiseInRain_ProducesStrongMonotonicBoundedStretch()
    {
        CanopyWeatherFxModel.CanopyWeatherSample takeoffRoll = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.80f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 35.0, altitudeMeters: 100.0, elapsedTimeSec: 10.0);
        CanopyWeatherFxModel.CanopyWeatherSample climb = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.80f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 75.0, altitudeMeters: 1_000.0, elapsedTimeSec: 10.0);
        CanopyWeatherFxModel.CanopyWeatherSample cruise = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.80f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 110.0, altitudeMeters: 2_000.0, elapsedTimeSec: 10.0);
        CanopyWeatherFxModel.CanopyWeatherSample dive = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.80f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 190.0, altitudeMeters: 2_000.0, elapsedTimeSec: 10.0);

        Assert.True(cruise.AnyActive);
        Assert.True(takeoffRoll.SlipstreamStretch < climb.SlipstreamStretch);
        Assert.True(climb.SlipstreamStretch < cruise.SlipstreamStretch);
        Assert.InRange(cruise.SlipstreamStretch, 0.75f, 1.0f);
        Assert.Equal(1.0f, dive.SlipstreamStretch);
    }

    [Fact]
    public void SnowstormAndHighAltitudeFrost_OnsetMonotonicAndSafelyCapped()
    {
        CanopyWeatherFxModel.CanopyWeatherSample snowTrace = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 0.04f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 90.0, altitudeMeters: 1_500.0, elapsedTimeSec: 4.0);
        Assert.False(snowTrace.AnyActive);
        Assert.Equal(0.0f, snowTrace.FrostRimeStrength);

        CanopyWeatherFxModel.CanopyWeatherSample lightSnow = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 0.35f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 90.0, altitudeMeters: 1_500.0, elapsedTimeSec: 4.0);
        CanopyWeatherFxModel.CanopyWeatherSample heavySnow = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 0.92f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 90.0, altitudeMeters: 1_500.0, elapsedTimeSec: 4.0);

        Assert.True(lightSnow.AnyActive);
        Assert.True(heavySnow.AnyActive);
        Assert.Equal(0.0f, heavySnow.RainStrength);
        Assert.True(lightSnow.FrostRimeStrength > 0.05f);
        Assert.True(heavySnow.FrostRimeStrength > lightSnow.FrostRimeStrength);
        Assert.InRange(heavySnow.FrostRimeStrength, 0.45f, 0.70f);

        // Clear freezing high altitude (8,000 m and extreme 14,000 m)
        CanopyWeatherFxModel.CanopyWeatherSample alt6500 = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 110.0, altitudeMeters: 6_500.0, elapsedTimeSec: 20.0);
        CanopyWeatherFxModel.CanopyWeatherSample alt8000 = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 0.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 110.0, altitudeMeters: 8_000.0, elapsedTimeSec: 20.0);
        CanopyWeatherFxModel.CanopyWeatherSample alt14000Blizzard = CanopyWeatherFxModel.Compute(
            rainIntensity: 0.0f, snowIntensity: 1.0f, lightningFlash: 0.0f,
            indicatedAirspeedMs: 110.0, altitudeMeters: 14_000.0, elapsedTimeSec: 20.0);

        Assert.True(alt6500.AnyActive);
        Assert.True(alt8000.AnyActive);
        Assert.True(alt6500.FrostRimeStrength > 0.0f);
        Assert.True(alt8000.FrostRimeStrength > alt6500.FrostRimeStrength);
        Assert.True(alt14000Blizzard.FrostRimeStrength >= alt8000.FrostRimeStrength);
        Assert.InRange(alt14000Blizzard.FrostRimeStrength, 0.50f, CanopyWeatherFxModel.MaxFrostRimeStrength);
    }

    [Theory]
    [InlineData(0.0, 60.0, 0.4, 0.9)]
    [InlineData(135.0, 15.0, 0.0, 0.05)]
    public void WaterOutlastsTheRainAtAStandAndIsBlownOffInFlight(double iasMs, double seconds, double least, double most)
    {
        float water = 0.0f;
        for (int i = 0; i < 600; i++)
        {
            water = CanopyWeatherFxModel.AdvanceWater(water, 1.0 / 60.0, 0.9f, iasMs);
        }

        Assert.InRange(water, 0.88f, 0.9f);
        for (int i = 0; i < (int)(seconds * 60.0); i++)
        {
            water = CanopyWeatherFxModel.AdvanceWater(water, 1.0 / 60.0, 0.0f, iasMs);
        }

        Assert.InRange(water, (float)least, (float)most);
    }

    [Fact]
    public void AdvanceFlowPhase_IsContinuousAndBoundedAcrossAirspeedRamp()
    {
        float phase = 0.0f;
        for (int step = 0; step < 300; step++)
        {
            double ias = step * 0.5; // smooth ramp 0 -> 150 m/s
            float next = CanopyWeatherFxModel.AdvanceFlowPhase(phase, 1.0 / 60.0, ias, rainStrength: 0.8f);
            float delta = next - phase;
            Assert.True(delta >= 0.0f && delta < 0.25f,
                $"Unexpected phase jump {delta} at step {step} (ias={ias})");
            phase = next;
        }

        // Wrapping across FlowPhasePeriod remains bounded in [0, FlowPhasePeriod).
        float nearWrap = CanopyWeatherFxModel.FlowPhasePeriod - 0.01f;
        float wrapped = CanopyWeatherFxModel.AdvanceFlowPhase(nearWrap, 0.05, 120.0, rainStrength: 1.0f);
        Assert.InRange(wrapped, 0.0f, CanopyWeatherFxModel.FlowPhasePeriod);
    }

    [Fact]
    public void NonFiniteAndNegativeInputs_AreSanitizedGracefully()
    {
        CanopyWeatherFxModel.CanopyWeatherSample nanSample = CanopyWeatherFxModel.Compute(
            float.NaN, float.PositiveInfinity, float.NegativeInfinity,
            double.NaN, double.PositiveInfinity, double.NegativeInfinity);

        Assert.False(nanSample.AnyActive);
        Assert.True(float.IsFinite(nanSample.RainStrength));
        Assert.True(float.IsFinite(nanSample.SlipstreamStretch));
        Assert.True(float.IsFinite(nanSample.FrostRimeStrength));
        Assert.True(float.IsFinite(nanSample.LightningGlint));
        Assert.True(float.IsFinite(nanSample.FlowTime));

        CanopyWeatherFxModel.CanopyWeatherSample negSample = CanopyWeatherFxModel.Compute(
            -5.0f, -2.0f, -1.0f, -100.0, -500.0, -30.0);
        Assert.False(negSample.AnyActive);

        CanopyWeatherFxModel.CanopyWeatherSample overSample = CanopyWeatherFxModel.Compute(
            5.0f, 3.0f, 9.0f, 500.0, 20_000.0, 1e9);
        Assert.True(overSample.AnyActive);
        Assert.InRange(overSample.RainStrength, 0.0f, 1.0f);
        Assert.InRange(overSample.SlipstreamStretch, 0.0f, 1.0f);
        Assert.InRange(overSample.FrostRimeStrength, 0.0f, CanopyWeatherFxModel.MaxFrostRimeStrength);
        Assert.InRange(overSample.LightningGlint, 0.0f, 1.0f);
        Assert.InRange(overSample.FlowTime, 0.0f, CanopyWeatherFxModel.FlowPhasePeriod);

        float sanitizedPhase = CanopyWeatherFxModel.AdvanceFlowPhase(float.NaN, double.NaN, double.NaN, float.NaN);
        Assert.Equal(0.0f, sanitizedPhase);
    }

    [Fact]
    public void Compute_IsDeterministicAndZeroAllocation()
    {
        CanopyWeatherFxModel.CanopyWeatherSample first = CanopyWeatherFxModel.Compute(
            0.78f, 0.22f, 0.45f, 98.4, 6_850.0, 123.456);
        CanopyWeatherFxModel.CanopyWeatherSample second = CanopyWeatherFxModel.Compute(
            0.78f, 0.22f, 0.45f, 98.4, 6_850.0, 123.456);
        Assert.Equal(first, second);

        // Warm up JIT (including TieredJIT promotion) before measuring allocations.
        float sink = 0.0f;
        for (int i = 0; i < 1024; i++)
        {
            var s = CanopyWeatherFxModel.Compute(0.75f, 0.15f, 0.2f, 85.0, 6_200.0, i * 0.016);
            sink += s.RainStrength + CanopyWeatherFxModel.AdvanceFlowPhase(sink, 0.016, 85.0, s.RainStrength);
        }

        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 10_000; i++)
        {
            var s = CanopyWeatherFxModel.Compute(0.88f, 0.10f, 0.3f, 110.0, 7_200.0, i * 0.016);
            sink += s.FrostRimeStrength + CanopyWeatherFxModel.AdvanceFlowPhase(s.FlowTime, 0.016, 110.0, s.RainStrength);
        }
        long after = GC.GetAllocatedBytesForCurrentThread();

        Assert.Equal(0L, after - before);
        Assert.True(float.IsFinite(sink));
    }
}
