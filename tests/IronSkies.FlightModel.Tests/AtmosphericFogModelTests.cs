using IronSkies.FlightModel.Atmosphere;

namespace IronSkies.FlightModel.Tests;

public sealed class AtmosphericFogModelTests
{
    [Fact]
    public void ClearAndCalmStartsHazeWithinFifteenHundredMeters()
    {
        FogBandParams calm = AtmosphericFogModel.Compute(100_000.0, double.NaN, double.NaN);
        Assert.Equal(1_500.0, calm.BeginMeters, 6);
        Assert.Equal(100_000.0, calm.EndMeters, 6);
        Assert.Equal(AtmosphericFogModel.ClearCurve, calm.Curve, 6);
        Assert.Equal(1.0, calm.Density, 6);
        Assert.True(calm.AerialPerspective >= 0.75);

        double sigma = WeatherVisibility.ExtinctionPerMeter(80.0);
        FogBandParams clear80 = AtmosphericFogModel.Compute(120_000.0, sigma, 80.0);
        Assert.InRange(clear80.BeginMeters, 500.0, 1_500.0);
        Assert.Equal(120_000.0, clear80.EndMeters, 6);
        Assert.InRange(clear80.Density, 0.90, 1.0);
        Assert.Equal(AtmosphericFogModel.ClearAerialPerspective, clear80.AerialPerspective, 6);
    }

    [Fact]
    public void DenseFogBankPullsFogEndInwardMonotonically()
    {
        double outer = 60_000.0;
        double sigma5 = WeatherVisibility.ExtinctionPerMeter(5.0);
        double sigma2 = WeatherVisibility.ExtinctionPerMeter(2.0);
        FogBandParams bank5 = AtmosphericFogModel.Compute(outer, sigma5, 5.0);
        FogBandParams bank2 = AtmosphericFogModel.Compute(outer, sigma2, 2.0);

        Assert.True(bank5.EndMeters < outer);
        Assert.True(bank2.EndMeters < bank5.EndMeters);
        Assert.True(bank2.BeginMeters < bank5.BeginMeters);
        Assert.True(bank2.SkyAffect > bank5.SkyAffect);
        Assert.True(bank2.AerialPerspective < bank5.AerialPerspective);
        Assert.InRange(bank2.Density, 0.92, 1.0);
    }

    [Fact]
    public void ComputeAllocatesZeroBytes()
    {
        double sigma = WeatherVisibility.ExtinctionPerMeter(45.0);
        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            _ = AtmosphericFogModel.Compute(100_000.0, double.NaN, double.NaN);
            _ = AtmosphericFogModel.Compute(100_000.0, sigma, 45.0);
            _ = AtmosphericFogModel.Compute(60_000.0, WeatherVisibility.ExtinctionPerMeter(2.5), 2.5);
        });
        Assert.Equal(0L, alloc);
    }
}
