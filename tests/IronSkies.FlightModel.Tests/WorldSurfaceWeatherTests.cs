using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.FlightModel.Tests;

public sealed class WorldSurfaceWeatherTests
{
    [Fact]
    public void Compute_DryClearBaselineHasZeroSurfaceWeather()
    {
        var state = WorldSurfaceWeatherModel.Compute(0.0, 0.0, 0.0, 42.0, 120.0);

        Assert.False(state.AnyActive);
        Assert.Equal(0.0, state.Wetness);
        Assert.Equal(0.0, state.PuddleFill);
        Assert.Equal(0.0, state.SnowCover);
        Assert.Equal(0.0, state.FlowTimeSec);
        Assert.Equal(1.0, state.FoliageSssScale, 6);
    }

    [Fact]
    public void Compute_OvercastScalesDownFoliageSss()
    {
        var clear = WorldSurfaceWeatherModel.Compute(0.0, 0.0, 0.0, 42.0, 0.0);
        var overcast = WorldSurfaceWeatherModel.Compute(0.0, 0.0, 1.0, 42.0, 0.0);

        Assert.True(overcast.FoliageSssScale < clear.FoliageSssScale);
        Assert.InRange(overcast.FoliageSssScale, 0.25, 0.40);
    }

    [Fact]
    public void Compute_RainIncreasesWetnessAndPuddlesMonotonically()
    {
        var light = WorldSurfaceWeatherModel.Compute(0.15, 0.0, 0.7, 25.0, 50.0);
        var heavy = WorldSurfaceWeatherModel.Compute(0.90, 0.0, 0.9, 25.0, 50.0);

        Assert.True(light.AnyActive);
        Assert.True(heavy.AnyActive);
        Assert.True(heavy.Wetness > light.Wetness);
        Assert.True(heavy.PuddleFill > light.PuddleFill);
        Assert.Equal(50.0, heavy.FlowTimeSec, 6);
    }

    [Fact]
    public void Compute_SleetWashesSnowCoverAndWrapsFlowTime()
    {
        var pureSnow = WorldSurfaceWeatherModel.Compute(0.0, 0.8, 0.9, 10.0, 5000.0);
        var sleet = WorldSurfaceWeatherModel.Compute(0.6, 0.8, 0.9, 10.0, 5000.0);

        Assert.True(pureSnow.SnowCover > sleet.SnowCover);
        Assert.InRange(sleet.FlowTimeSec, 0.0, WorldSurfaceWeatherModel.FlowTimePeriodSec);
        Assert.Equal(5000.0 - WorldSurfaceWeatherModel.FlowTimePeriodSec, sleet.FlowTimeSec, 6);
    }

    [Fact]
    public void Compute_HandlesNonFiniteInputsWithoutNan()
    {
        var state = WorldSurfaceWeatherModel.Compute(double.NaN, double.PositiveInfinity, double.NaN, double.NaN, double.NaN);

        Assert.True(double.IsFinite(state.Wetness));
        Assert.True(double.IsFinite(state.PuddleFill));
        Assert.True(double.IsFinite(state.SnowCover));
        Assert.True(double.IsFinite(state.FlowTimeSec));
        Assert.True(double.IsFinite(state.FoliageSssScale));
    }

    [Theory]
    [InlineData(4_000.0, 3_200.0)]  // summer: only the highest peaks
    [InlineData(1_800.0, 1_000.0)]
    [InlineData(-500.0, 600.0)]     // frost alone does not make the lowlands white
    [InlineData(double.NaN, 1e6)]
    public void SnowLineFollowsTheFreezingLevel(double freezingLevelM, double expectedM) =>
        Assert.Equal(expectedM, WorldSurfaceWeatherModel.SnowLineMslM(freezingLevelM), 6);
}
