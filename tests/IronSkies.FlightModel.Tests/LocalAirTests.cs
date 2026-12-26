using System.Diagnostics;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0087: what clouds do to the air. Limits from docs/research/weather-flight-effects.md.</summary>
[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class LocalAirTests(ITestOutputHelper output)
{
    private const double East0 = 700_000.0, North0 = 5_450_000.0;
    private const double Warm = 283.15, Cold = 268.15;

    private static CloudFieldModel Field(WeatherPreset preset, ulong seed = 77UL) =>
        new(preset, CloudFieldModelTests.Catalog, seed, CloudFieldModelTests.ToGeodetic);

    private static CloudLayerSpec Layer(CloudType type, double cover)
    {
        CloudTypeSpec t = CloudFieldModelTests.Catalog[type];
        return new CloudLayerSpec(
            t.BaseM.Typical, t.BaseM.Typical + t.ThicknessM.Typical, cover, detail: new CloudLayerDetail(type));
    }

    private static WeatherPreset Sky(double storms = 0.0, params CloudLayerSpec[] layers) =>
        new("local-air-test", 8.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02, cloudLayers: layers, thunderstormActivity: storms);

    private sealed class Spread
    {
        private readonly List<double> _values = [];
        public void Add(double v) => _values.Add(v);
        public int Count => _values.Count;
        public double Mean => _values.Average();
        public double At(double share) { _values.Sort(); return _values[(int)(share * (_values.Count - 1))]; }
        public override string ToString() => $"n {Count} mean {Mean:F2} p5 {At(0.05):F2} p25 {At(0.25):F2} p50 {At(0.5):F2} p75 {At(0.75):F2} p95 {At(0.95):F2} max {At(1.0):F2}";
    }

    [Theory]
    [InlineData(CloudType.CumulusHumilis)]
    [InlineData(CloudType.CumulusStreets)]
    [InlineData(CloudType.CumulusMediocris)]
    [InlineData(CloudType.CumulusCongestus)]
    public void HeapsLiftInsideAndSinkAtTheRim(CloudType type)
    {
        CloudTypeSpec spec = CloudFieldModelTests.Catalog[type];
        CloudFieldModel field = Field(Sky(0.0, Layer(type, 0.3)));
        Spread inside = new(), rim = new(), below = new(), far = new(), turbulence = new();
        Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
        double middle = spec.BaseM.Typical + 0.3 * spec.ThicknessM.Typical;
        for (int i = 0; i < 40_000; i++)
        {
            double east = East0 + i % 200 * 130.0, north = North0 + i / 200 * 130.0;
            double x = field.SampleShapes(east, north, 60.0, shapes) > 0 ? shapes[0].Inside : -1.0;
            LocalAir air = field.LocalAirAt(new Vec3(east, north, middle), 0.0, Warm, 60.0);
            Assert.Equal(0.0, air.WindEnu.X);
            if (field.ExtinctionAt(new Vec3(east, north, middle), 60.0) > 0.0)
            {
                inside.Add(air.WindEnu.Z);
                turbulence.Add(air.Turbulence);
                below.Add(field.LocalAirAt(new Vec3(east, north, 0.5 * spec.BaseM.Typical), 0.0, Warm, 60.0).WindEnu.Z);
            }
            else if (x > -0.5 && x < 0.0)
            {
                rim.Add(air.WindEnu.Z);
            }
            else if (x < -0.5)
            {
                far.Add(air.WindEnu.Z);
            }
        }

        output.WriteLine($"{type}: inside {inside}\n  rim {rim}\n  below {below}\n  turbulence {turbulence}");
        Assert.InRange(inside.At(1.0), spec.UpdraughtMs.Min, spec.UpdraughtMs.Max);
        Assert.InRange(inside.Mean, 0.15 * spec.UpdraughtMs.Typical, 0.6 * spec.UpdraughtMs.Typical);
        Assert.True(inside.At(0.1) < 0.0); // also sinking air inside, as measured in Mallaun et al. 2019
        Assert.True(rim.Mean < 0.0);
        Assert.InRange(rim.Mean, -1.8, -0.1);
        Assert.InRange(rim.At(0.0), -3.0, -0.4);
        Assert.True(below.Mean > 0.0 && below.Mean < inside.Mean);
        Assert.Equal(0.0, far.At(0.0));
        Assert.Equal(0.0, far.At(1.0));
        Assert.InRange(turbulence.At(1.0), 0.5 * spec.Turbulence, spec.Turbulence);
    }

    [Fact]
    public void ACalmSkyHasNoLocalAir()
    {
        CloudFieldModel field = Field(ShippedWeather.LoadAll().Library.Resolve("calm"));
        Assert.Equal(default, field.LocalAirAt(new Vec3(East0, North0, 900.0), 0.0, Cold, 0.0));
    }

    [Theory]
    [InlineData(CloudType.Stratus)]
    [InlineData(CloudType.Nimbostratus)]
    [InlineData(CloudType.Altostratus)]
    public void SheetsAreSmoothAndHoldWater(CloudType type)
    {
        CloudTypeSpec spec = CloudFieldModelTests.Catalog[type];
        CloudFieldModel field = Field(Sky(0.0, Layer(type, 0.95)));
        var point = new Vec3(East0, North0, spec.BaseM.Typical + 0.5 * spec.ThicknessM.Typical);
        LocalAir air = field.LocalAirAt(point, 0.0, Cold, 60.0);
        Assert.Equal(Vec3.Zero, air.WindEnu);
        Assert.InRange(air.Turbulence, 0.0, 0.1);
        Assert.InRange(air.LiquidWaterGm3, 0.3 * spec.WaterContentGm3, spec.WaterContentGm3);
        Assert.Equal(2.0 * spec.EffectiveRadiusUm, air.DropDiameterUm, 6);
        Assert.Equal(0.0, field.LocalAirAt(point, 0.0, 240.0, 60.0).LiquidWaterGm3); // all ice
        Assert.Equal(0.0, field.LocalAirAt(new Vec3(East0, North0, 20.0), 0.0, Cold, 60.0).LiquidWaterGm3);
    }

    [Fact]
    public void StormsHaveStrongDraughtsAndAGustFront()
    {
        CloudFieldModel field = Field(Sky(1.0));
        Span<StormCell> cells = stackalloc StormCell[32];
        Spread up = new(), down = new(), gust = new(), atGround = new();
        for (int minute = 0; minute < 240; minute += 5)
        {
            double time = minute * 60.0;
            int count = field.StormCellsNear(new Vec3(East0, North0, 0.0), 80_000.0, time, cells);
            foreach (StormCell cell in cells[..count])
            {
                for (int i = 0; i < 400; i++)
                {
                    double east = cell.EastM + (i % 20 - 9.5) * 0.2 * cell.RadiusM, north = cell.NorthM + (i / 20 - 9.5) * 0.2 * cell.RadiusM;
                    double w = field.LocalAirAt(new Vec3(east, north, 0.5 * (cell.BaseM + cell.TopM)), 0.0, Cold, time).WindEnu.Z;
                    (w > 1.0 ? up : w < -1.0 ? down : new Spread()).Add(w);
                    Vec3 low = field.LocalAirAt(new Vec3(east, north, 100.0), 0.0, Warm, time).WindEnu;
                    gust.Add(DeterministicMath.Sqrt(low.X * low.X + low.Y * low.Y));
                    atGround.Add(DeterministicMath.Abs(field.LocalAirAt(new Vec3(east, north, 1.0), 0.0, Warm, time).WindEnu.Z));
                }
            }
        }

        output.WriteLine($"up {up}\ndown {down}\ngust {gust}\nground {atGround}");
        Assert.InRange(up.Mean, 3.0, 9.0);          // Technical Paper 7: means of 5.2 to 7.6 m/s
        Assert.InRange(-down.Mean, 3.0, 8.0);       // 5.2 to 6.7 m/s
        Assert.InRange(up.At(1.0), 12.0, 30.3);     // largest 30 m/s
        Assert.InRange(-down.At(0.0), 8.0, 25.0);
        Assert.InRange(gust.At(1.0), 6.0, 20.0);
        Assert.InRange(atGround.At(1.0), 0.0, 0.1); // nothing pushes an aircraft into the ground
    }

    [Fact]
    public void AirRisesOnTheWindwardSideOfAWaveCloud()
    {
        CloudTypeSpec spec = CloudFieldModelTests.Catalog[CloudType.AltocumulusLenticularis];
        CloudFieldModel field = Field(Sky(0.0, Layer(CloudType.AltocumulusLenticularis, 0.4)));
        Spread all = new();
        for (int i = 0; i < 20_000; i++)
        {
            all.Add(field.LocalAirAt(
                new Vec3(East0 + i % 200 * 200.0, North0 + i / 200 * 400.0, spec.BaseM.Typical), 0.0, Cold, 60.0).WindEnu.Z);
        }

        output.WriteLine(all.ToString());
        Assert.InRange(all.At(1.0), 1.0, spec.UpdraughtMs.Max);
        Assert.InRange(-all.At(0.0), 1.0, spec.UpdraughtMs.Max);
        Assert.InRange(all.Mean, -0.3, 0.3);
    }

    [Fact]
    public void TheAirHasNoJumpsAlongAFlight()
    {
        CloudFieldModel field = Field(Sky(0.8, Layer(CloudType.CumulusMediocris, 0.4), Layer(CloudType.AltocumulusLenticularis, 0.3)));
        Vec3 before = field.LocalAirAt(new Vec3(East0, North0, 1_500.0), 0.0, Cold, 0.0).WindEnu;
        double largest = 0.0;
        for (int i = 1; i < 200_000; i++)
        {
            // 100 m/s, 240 questions a second.
            Vec3 now = field.LocalAirAt(new Vec3(East0 + i * 100.0 / 240.0, North0 + i * 0.05, 1_500.0), 0.0, Cold, i / 240.0).WindEnu;
            largest = System.Math.Max(largest, (now - before).Length);
            before = now;
        }

        output.WriteLine($"largest change in one step {largest:F3} m/s");
        Assert.InRange(largest, 0.0, 0.35);
    }

    [Fact]
    public void AQuestionIsCheapAndDoesNotAllocate()
    {
        var sampler = new LocalAirSampler(p => Field(p), East0, North0);
        WeatherPreset sky = Sky(0.8, Layer(CloudType.CumulusMediocris, 0.4), Layer(CloudType.Stratus, 0.4),
            Layer(CloudType.AltocumulusLenticularis, 0.3), Layer(CloudType.Cirrus, 0.3));
        double sum = 0.0;
        void Fly(int from, int to)
        {
            for (int i = from; i < to; i++)
            {
                sum += sampler.At(sky, new Vec3(i * 0.42, 0.0, 1_500.0), 0.0, Cold, i / 240.0).WindEnu.Z;
            }
        }

        Fly(0, 50_000);
        long bytes = GC.GetAllocatedBytesForCurrentThread();
        double us = double.MaxValue;
        for (int i = 50_000; i < 150_000; i += 5_000)
        {
            long start = Stopwatch.GetTimestamp();
            Fly(i, i + 5_000);
            // The fastest part: other programs on a busy machine only ever make it slower.
            us = System.Math.Min(us, Stopwatch.GetElapsedTime(start).TotalMicroseconds / 5_000.0);
        }

        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - bytes);
        output.WriteLine($"{us:F2} us per question, sum {sum:F1}");
        Assert.InRange(us, 0.0, 15.0); // the budget is 5 us; test machines are slower and shared
    }

    /// <summary>A flight at 100 m/s and 1,500 m through every situation, with all that the game asks per step.</summary>
    [Fact]
    public void EverySituationIsFlyableAndInTheTimeBudget()
    {
        foreach (WeatherSituation situation in WeatherGeneratorTests.Generator.Situations)
        {
            WeatherGenerator generator = WeatherGeneratorTests.Generator;
            int month = Enumerable.Range(1, 12).OrderByDescending(m => situation.Months[m - 1]).First(
                m => generator.IsPossible(situation, generator.Climate.At(49.27, -0.36, m)));
            var request = new WeatherRequest(49.27, -0.36, WeatherRequest.MiddleOf(month), 12.0);
            WeatherPreset preset = generator.Generate(
                new WeatherCode(situation.Id, 5UL, true), request);
            var sampler = new LocalAirSampler(p => Field(p), East0, North0);
            double up = 0.0, down = 0.0, rough = 0.0, water = 0.0;
            const int Steps = 40_000;
            const int Part = 2_000;
            double us = double.MaxValue;
            long start = Stopwatch.GetTimestamp();
            for (int i = 0; i < Steps; i++)
            {
                double x = i * 2.5;
                WeatherSample sample = preset.SampleAt(49.27, -0.36 + x / 72_600.0, 1_500.0, i / 40.0, 50.0);
                LocalAir air = sampler.At(preset, new Vec3(x, 0.0, 1_500.0), 50.0, sample.TemperatureK, i / 40.0);
                up = System.Math.Max(up, air.WindEnu.Z);
                down = System.Math.Min(down, air.WindEnu.Z);
                rough = System.Math.Max(rough, air.Turbulence);
                water = System.Math.Max(water, air.LiquidWaterGm3);
                if (i % Part == Part - 1)
                {
                    us = System.Math.Min(us, Stopwatch.GetElapsedTime(start).TotalMicroseconds / Part);
                    start = Stopwatch.GetTimestamp();
                }
            }

            output.WriteLine($"{situation.Id,-26} month {month,2}: up {up,5:F1} down {down,6:F1} m/s, rough {rough:F2}, "
                + $"water {water:F2} g/m3, {us:F2} us");
            Assert.InRange(up, 0.0, 30.0);
            Assert.InRange(down, -20.0, 0.0);
            Assert.InRange(rough, 0.0, 1.0);
            Assert.InRange(us, 0.0, 15.0); // the budget is 5 us; test machines are slower and shared
        }
    }
}
