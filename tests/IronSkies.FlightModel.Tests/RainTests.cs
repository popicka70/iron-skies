using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Rain below the clouds of the shared model (spec 0086).</summary>
public class RainTests(ITestOutputHelper output)
{
    private const double East0 = 700_000.0, North0 = 5_450_000.0;

    private static CloudFieldModel Field(WeatherPreset preset) =>
        new(preset, CloudFieldModelTests.Catalog, 77UL, CloudFieldModelTests.ToGeodetic);

    private static WeatherPreset Situation(string id, int month) => WeatherGeneratorTests.Generator.Generate(
        new WeatherCode(id, 5UL, true), new WeatherRequest(49.27, -0.36, WeatherRequest.MiddleOf(month), 12.0));

    [Theory]
    [InlineData("showers", 4, 0.02, 0.35)]
    [InlineData("scattered-thunderstorms", 6, 0.01, 0.35)]
    [InlineData("squall-line", 5, 0.02, 0.6)]
    [InlineData("steady-rain", 10, 0.6, 1.0)]
    [InlineData("steady-snowfall", 1, 0.6, 1.0)]
    [InlineData("fair-cumulus", 5, 0.0, 0.0)]
    [InlineData("cirrus-ahead", 1, 0.0, 0.0)]
    [InlineData("clear-dry", 7, 0.0, 0.0)]
    public void ItRainsOnlyUnderCloudsAndOverTheRightShareOfTheLand(string id, int month, double least, double most)
    {
        WeatherPreset preset = Situation(id, month);
        CloudFieldModel field = Field(preset);
        Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
        double freezing = preset.SampleAt(49.27, -0.36, 100.0, 0.0).FreezingLevelMslM;
        int wet = 0, dry = 0;
        double sum = 0.0, heaviest = 0.0;
        const int Side = 160;
        for (int y = 0; y < Side; y++)
        {
            for (int x = 0; x < Side; x++)
            {
                double east = East0 + x * 600.0, north = North0 + y * 600.0;
                Precipitation p = field.PrecipitationAt(new Vec3(east, north, 50.0), freezing, 600.0);
                if (p.RateMmH <= 0.05)
                {
                    dry++;
                    continue;
                }

                wet++;
                sum += p.RateMmH;
                heaviest = System.Math.Max(heaviest, p.RateMmH);
                Assert.InRange(p.SnowShare, freezing > 400.0 ? 0.0 : p.SnowShare, freezing > 400.0 ? 0.0 : 1.0);
                int count = field.SampleShapes(east, north, 600.0, shapes);
                Assert.True(count > 0, "rain without any cloud near");
            }
        }

        double share = (double)wet / (wet + dry);
        output.WriteLine($"{id}: {share:P0} of the land, mean {(wet > 0 ? sum / wet : 0.0):F1}, most {heaviest:F1} mm/h, "
            + $"freezing level {freezing:F0} m");
        Assert.InRange(share, least, most);
        Assert.InRange(heaviest, 0.0, 50.0);
    }

    [Fact]
    public void SnowMeltsBelowTheFreezingLevelAndLightRainDriesOut()
    {
        CloudFieldModel field = Field(Situation("steady-rain", 10));
        double east = East0, north = North0;
        while (!field.TryRain(east, north, 0.0, out double rate, out _) || rate < 0.5)
        {
            east += 500.0;
        }

        Assert.Equal(1.0, field.PrecipitationAt(new Vec3(east, north, 300.0), 300.0, 0.0).SnowShare);
        Assert.InRange(field.PrecipitationAt(new Vec3(east, north, 300.0), 450.0, 0.0).SnowShare, 0.45, 0.55);
        Assert.Equal(0.0, field.PrecipitationAt(new Vec3(east, north, 300.0), 700.0, 0.0).SnowShare);
        double low = field.PrecipitationAt(new Vec3(east, north, 0.0), 3_000.0, 0.0).RateMmH;
        double high = field.PrecipitationAt(new Vec3(east, north, 400.0), 3_000.0, 0.0).RateMmH;
        Assert.Equal(400.0 * CloudFieldModel.EvaporationPerM, high - low, 6);
        Assert.Equal(default, field.PrecipitationAt(new Vec3(east, north, 12_000.0), 3_000.0, 0.0));
    }

    [Fact]
    public void RainThatLeansIsFoundBehindItsCloud()
    {
        CloudFieldModel field = Field(Situation("showers", 4));
        int wet = 0;
        for (int i = 0; i < 10_000; i++)
        {
            double east = East0 + i % 100 * 700.0, north = North0 + i / 100 * 700.0;
            if (!field.TryRain(east, north, 0.0, out double rate, out double baseM) || rate < 0.5)
            {
                continue;
            }

            wet++;
            double fall = baseM - 200.0;
            Precipitation p = field.PrecipitationAt(new Vec3(east - 0.3 * fall, north, 200.0), 3_000.0, 0.0, 0.3);
            Assert.InRange(p.RateMmH, 0.5 * (rate - fall * CloudFieldModel.EvaporationPerM), 1.5 * rate);
        }

        Assert.True(wet > 100);
    }

    [Fact]
    public void RainAndSnowHideThingsAsMeasured()
    {
        double Visibility(double rate, double snow) =>
            3.912 / new Precipitation(rate, snow, 1_000.0).ExtinctionPerM / 1_000.0;
        output.WriteLine($"visibility: rain 2 mm/h {Visibility(2.0, 0.0):F1} km, 15 mm/h {Visibility(15.0, 0.0):F1} km, "
            + $"snow 1 mm/h {Visibility(1.0, 1.0):F1} km, 5 mm/h {Visibility(5.0, 1.0):F1} km");
        Assert.InRange(Visibility(2.0, 0.0), 8.0, 12.0);
        Assert.InRange(Visibility(15.0, 0.0), 2.0, 4.0);
        Assert.InRange(Visibility(1.0, 1.0), 2.0, 5.0);
        Assert.InRange(Visibility(5.0, 1.0), 0.5, 2.0);
        Assert.Equal(0.5, new Precipitation(2.0, 0.0, 0.0).Intensity, 6);
        Assert.Equal(0.0, default(Precipitation).Intensity);
    }

    [Fact]
    public void OldWeatherFilesKeepTheirRain()
    {
        foreach (WeatherPreset preset in ShippedWeather.LoadAll().Library.Presets.Where(p => p.PrecipitationIntensity > 0.1))
        {
            CloudFieldModel field = Field(preset);
            int wet = 0;
            for (int i = 0; i < 2_500; i++)
            {
                wet += field.TryRain(East0 + i % 50 * 2_000.0, North0 + i / 50 * 2_000.0, 0.0, out double rate, out _)
                    && rate > 0.05 ? 1 : 0;
            }

            output.WriteLine($"{preset.Name}: precipitation {preset.PrecipitationIntensity:F2}, wet {wet / 2_500.0:P0}");
            Assert.True(wet > 0, preset.Name);
        }
    }

    [Fact]
    public void HailFallsInTheCoreOfStrongStormsOnly()
    {
        CloudFieldModel storms = Field(Situation("severe-storms", 7)), layer = Field(Situation("steady-rain", 10));
        int rain = 0, hail = 0, melted = 0;
        double heaviest = 0.0;
        for (int i = 0; i < 40_000; i++)
        {
            double east = East0 + i % 200 * 1_000.0, north = North0 + i / 200 * 1_000.0;
            Assert.Equal(0.0, layer.PrecipitationAt(new Vec3(east, north, 100.0), 2_000.0, 600.0).Hail);
            Precipitation p = storms.PrecipitationAt(new Vec3(east, north, 100.0), 3_000.0, 600.0);
            rain += p.RateMmH > 1.0 ? 1 : 0;
            heaviest = System.Math.Max(heaviest, p.RateMmH);
            hail += p.Hail > 0.5 ? 1 : 0;
            melted += storms.PrecipitationAt(new Vec3(east, north, 100.0), 5_000.0, 600.0).Hail > 0.0 ? 1 : 0;
            Assert.True(p.Hail == 0.0 || p.RateMmH > 6.0);
        }

        output.WriteLine($"rain {rain}, hail {hail} of 40000, heaviest {heaviest:F0} mm/h");
        Assert.InRange(hail, 20, rain / 4);
        Assert.Equal(0, melted);
    }

    [Fact]
    public void LayersRainEvenlyAndShowersDoNot()
    {
        Assert.True(MeanSteady("steady-rain", 10) > 0.9);
        Assert.True(MeanSteady("showers", 4) < 0.1);

        double MeanSteady(string id, int month)
        {
            CloudFieldModel field = Field(Situation(id, month));
            double sum = 0.0, count = 0.0;
            for (int i = 0; i < 2_500; i++)
            {
                if (field.TryRain(East0 + i % 50 * 900.0, North0 + i / 50 * 900.0, 0.0, out RainFall fall))
                {
                    sum += fall.Steady;
                    count++;
                }
            }

            return sum / count;
        }
    }
}
