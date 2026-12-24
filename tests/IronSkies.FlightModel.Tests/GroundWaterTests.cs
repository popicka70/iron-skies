using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0086 step 8: the ground remembers rain and snow.</summary>
public sealed class GroundWaterTests(ITestOutputHelper output)
{
    private const double East0 = 700_000.0, North0 = 5_450_000.0;

    private static WeatherPreset Sky(CloudType type, double cover, double precipitation) =>
        new("ground-test", 10.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02,
            cloudLayers: [new CloudLayerSpec(900.0, 5_000.0, cover, detail: new CloudLayerDetail(type))],
            precipitationIntensity: precipitation);

    private static CloudFieldModel Field(CloudType type, double cover, double precipitation) => new(
        Sky(type, cover, precipitation), CloudFieldModelTests.Catalog, 5UL, CloudFieldModelTests.ToGeodetic);

    [Fact]
    public void ShowerLeavesAPathThatDries()
    {
        CloudFieldModel field = Field(CloudType.CumulusCongestus, 0.1, 0.6);
        int raining = 0, wetWithoutRain = 0, dry = 0;
        for (int i = 0; i < 1_600; i++)
        {
            double east = East0 + i % 40 * 1_000.0, north = North0 + i / 40 * 1_000.0;
            GroundWater water = field.GroundAt(east, north, 0.0, 7_200.0);
            Assert.InRange(water.Wetness, 0.0, 1.0);
            Assert.True(water.FilmMm <= water.FallenMm);
            if (water.RainNowMmH > 0.0)
            {
                raining++;
            }
            else if (water.Wetness > 0.4)
            {
                wetWithoutRain++;
            }
            else if (water.Wetness < 0.05)
            {
                dry++;
            }
        }

        output.WriteLine($"rain {raining}, wet path {wetWithoutRain}, dry {dry} of 1600");
        Assert.True(raining > 20 && wetWithoutRain > raining / 2 && dry > 300);
    }

    [Fact]
    public void AfterTwentyMinutesOfRainTheGroundDriesWithinTwoHours()
    {
        CloudFieldModel field = Field(CloudType.CumulusCongestus, 0.1, 0.6);
        for (int i = 0; i < 2_000; i++)
        {
            double east = East0 + i * 700.0;
            GroundWater then = field.GroundAt(east, North0, 0.0, 6_000.0);
            if (then.RainNowMmH < 0.8)
            {
                continue;
            }

            bool later = false;
            for (double t = 6_000.0; t < 13_200.0; t += 240.0)
            {
                later |= t > 7_200.0 && field.TryRain(east, North0, t, out _, out _);
            }

            if (!later)
            {
                Assert.True(field.GroundAt(east, North0, 0.0, 13_200.0).FilmMm < 0.12 * then.FilmMm + 0.05);
                return;
            }
        }

        Assert.Fail("no shower found");
    }

    [Fact]
    public void SnowStaysAboveTheMeltingLevelOnly()
    {
        CloudFieldModel field = Field(CloudType.Nimbostratus, 1.0, 0.5);
        GroundWater water = field.GroundAt(East0, North0, 0.0, 600.0);
        Assert.True(water.SnowCover > 0.8, $"{water}");
        Assert.Equal(0.0, GroundWater.ColdShare(200.0, 900.0));
        Assert.Equal(1.0, GroundWater.ColdShare(900.0, 900.0));
    }

    [Fact]
    public void RunwayIsSlipperyAfterTheShower()
    {
        CloudFieldModel field = Field(CloudType.CumulusCongestus, 0.1, 0.6);
        WeatherPreset preset = Sky(CloudType.CumulusCongestus, 0.1, 0.6);
        var air = new LocalAirSampler(_ => field, 0.0, 0.0);
        WeatherSample warm = preset.SampleAt(49.0, 5.0, 100.0, 6_000.0) with { FreezingLevelMslM = 2_500.0, TemperatureK = 285.0 };
        WeatherSample frost = warm with { FreezingLevelMslM = -500.0, TemperatureK = 268.0 };
        bool wet = false, dry = false, white = false;
        for (int i = 0; i < 1_000; i++)
        {
            var place = new Vec3(East0 + i * 250.0, North0, 0.0);
            if (field.TryRain(place.X, place.Y, 6_000.0, out _, out _))
            {
                continue;
            }

            wet |= air.RunwayAt(preset, place, 0.0, in warm, 6_000.0).Braking < 0.85;
            dry |= air.RunwayAt(preset, place, 0.0, in warm, 6_000.0).Braking > 0.99;
            white |= air.RunwayAt(preset, place, 0.0, in frost, 6_000.0).AddedRolling > 0.02;
        }

        Assert.True(wet && dry && white, $"{wet} {dry} {white}");
    }

    [Fact]
    public void SameAnswerFromAnotherModelWithoutAllocation()
    {
        CloudFieldModel a = Field(CloudType.CumulusCongestus, 0.3, 0.6), b = Field(CloudType.CumulusCongestus, 0.3, 0.6);
        _ = b.GroundAt(East0 + 90_000.0, North0, 0.0, 12_345.0); // another past must not matter
        for (int i = 0; i < 50; i++)
        {
            Assert.Equal(a.GroundAt(East0 + i * 900.0, North0, 0.0, 3_000.0), b.GroundAt(East0 + i * 900.0, North0, 0.0, 3_000.0));
        }

        double sink = 0.0;
        Assert.Equal(0L, AllocationProbe.MinAllocatedBytes(() => sink += a.GroundAt(East0, North0, 0.0, 3_000.0).FilmMm));

        var clock = System.Diagnostics.Stopwatch.StartNew();
        var map = new GroundWater[128 * 128];
        for (int moment = 0; moment < CloudFieldModel.GroundMoments; moment++)
        {
            for (int i = 0; i < map.Length; i++)
            {
                a.AddPast(moment, East0 + i % 128 * 1_000.0, North0 + i / 128 * 1_000.0, 0.0, 3_000.0, ref map[i]);
            }
        }

        output.WriteLine($"map of 128 x 128: {clock.ElapsedMilliseconds} ms");
    }
}
