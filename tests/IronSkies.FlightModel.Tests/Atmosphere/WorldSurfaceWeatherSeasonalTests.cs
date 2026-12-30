using IronSkies.FlightModel.Atmosphere;
using Xunit;

namespace IronSkies.FlightModel.Tests.Atmosphere;

public sealed class WorldSurfaceWeatherSeasonalTests
{
    [Fact]
    public void ClimaticSnowLine_JuneTargetsMatchVerifiedEuropeanRanges()
    {
        // June 20 (day 172) under review-clear ISA+3C freezing level (~2,761 m)
        const int june20 = 172;
        const double reviewClearFl = 2_761.0;

        double tatras = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 49.18, reviewClearFl);
        double nordkette = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 47.27, reviewClearFl);
        double dolomites = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 46.55, reviewClearFl);
        double matterhorn = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 45.98, reviewClearFl);
        double pyrenees = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 42.74, reviewClearFl);
        double scotland = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 56.67, reviewClearFl);
        double norway = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(june20, 62.51, reviewClearFl);

        // June Alps/Tatras/Pyrenees permanent snowline ~2,800-3,150 m; Norway ~1,550-1,800 m.
        Assert.InRange(tatras, 2_780.0, 2_980.0);
        Assert.InRange(nordkette, 2_850.0, 3_050.0);
        Assert.InRange(dolomites, 2_880.0, 3_100.0);
        Assert.InRange(matterhorn, 2_900.0, 3_120.0);
        Assert.InRange(pyrenees, 3_020.0, 3_250.0);
        Assert.InRange(scotland, 2_000.0, 2_350.0);
        Assert.InRange(norway, 1_550.0, 1_800.0);
        Assert.True(pyrenees > matterhorn && matterhorn > tatras && tatras > scotland && scotland > norway);
    }

    [Fact]
    public void ClimaticSnowLine_WinterDescendsToRealisticEuropeanAltitude()
    {
        const int jan20 = 20;
        double alpsWinter = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(jan20, 47.0, 800.0);
        double tatrasWinter = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(jan20, 49.2, 600.0);
        double norwayWinter = WorldSurfaceWeatherModel.ClimaticSnowLineMslM(jan20, 62.5, 200.0);

        Assert.InRange(alpsWinter, 850.0, 1_150.0);
        Assert.InRange(tatrasWinter, 750.0, 1_050.0);
        Assert.InRange(norwayWinter, 450.0, 650.0);
    }

    [Fact]
    public void CanopyWinterSnowFactor_StrictlyZeroInSummerAndActiveInWinter()
    {
        Assert.Equal(0.0, WorldSurfaceWeatherModel.CanopyWinterSnowFactor(172, 46.55), 6);
        Assert.Equal(0.0, WorldSurfaceWeatherModel.CanopyWinterSnowFactor(172, 49.18), 6);
        Assert.Equal(0.0, WorldSurfaceWeatherModel.CanopyWinterSnowFactor(172, 62.51), 6);
        Assert.Equal(0.0, WorldSurfaceWeatherModel.CanopyWinterSnowFactor(210, 47.27), 6);

        Assert.True(WorldSurfaceWeatherModel.CanopyWinterSnowFactor(20, 46.55) > 0.90);
        Assert.True(WorldSurfaceWeatherModel.CanopyWinterSnowFactor(20, 62.51) > 0.95);
    }

    [Fact]
    public void ClimaticSnowLineAndCanopyFactor_ZeroAllocAndFinite()
    {
        Assert.True(double.IsFinite(WorldSurfaceWeatherModel.ClimaticSnowLineMslM(172, double.NaN, double.NaN)));
        Assert.True(double.IsFinite(WorldSurfaceWeatherModel.CanopyWinterSnowFactor(-10, double.PositiveInfinity)));

        long alloc = AllocationProbe.MinAllocatedBytes(() =>
        {
            double acc = 0.0;
            for (int d = 1; d <= 365; d += 5)
            {
                acc += WorldSurfaceWeatherModel.ClimaticSnowLineMslM(d, 47.0, 2500.0);
                acc += WorldSurfaceWeatherModel.CanopyWinterSnowFactor(d, 47.0);
            }
            if (acc < 0.0)
                throw new System.InvalidOperationException();
        });

        Assert.Equal(0L, alloc);
    }
}
