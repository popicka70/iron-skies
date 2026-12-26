using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using IronSkies.FlightModel.Net;

namespace IronSkies.FlightModel.Tests;

public sealed class WeatherGeneratorTests
{
    private static readonly string Root = ShippedWeather.Root;
    private static readonly CloudTypeCatalog Catalog = CloudTypeCatalog.LoadFromFile(Path.Combine(Root, "catalog", "cloud-types.json"));
    internal static readonly WeatherGenerator Generator = Load();
    internal static readonly WeatherRequest Normandy = new(49.27, -0.36, WeatherRequest.MiddleOf(6), 9.0);

    private static WeatherGenerator Load() => new(
        Directory.GetFiles(Path.Combine(Root, "situations"), "*.json").Select(f => WeatherSituation.Parse(File.ReadAllText(f), f)),
        WeatherClimate.Parse(File.ReadAllText(Path.Combine(Root, "climate", "stations.json"))));

    public static TheoryData<string> Ids => new(Generator.Situations.Select(s => s.Id));

    private static double TotalCover(WeatherPreset preset, in WeatherRequest at, double timeSec) =>
        preset.SampleAt(at.LatDeg, at.LonDeg, 500.0, timeSec).TotalCloudCoverage;

    [Fact]
    public void TheSetHasTwentyFourSituations_EachPossibleInAMonthThatItNames()
    {
        Assert.Equal(24, Generator.Situations.Count);
        foreach (WeatherSituation s in Generator.Situations)
        {
            bool found = false;
            foreach ((_, double lat, double lon) in Generator.Climate.Stations)
            {
                for (int month = 1; month <= 12; month++)
                {
                    found |= s.Months[month - 1] > 0.0 && Generator.IsPossible(s, Generator.Climate.At(lat, lon, month));
                }
            }

            Assert.True(found, s.Id);
        }
    }

    [Theory]
    [MemberData(nameof(Ids))]
    public void AThousandSeedsGiveValidAndDifferentWeather(string id)
    {
        WeatherSituation situation = Generator.Situations.Single(s => s.Id == id);
        double least = 1.0, most = 0.0;
        var bases = new HashSet<double>();
        for (int seed = 0; seed < 1_000; seed++)
        {
            int month = seed % 12 + 1;
            WeatherRequest request = new(45.0 + seed % 13, seed % 25, WeatherRequest.MiddleOf(month), seed % 24);
            if (situation.Months[month - 1] <= 0.0
                || !Generator.IsPossible(situation, Generator.Climate.At(request.LatDeg, request.LonDeg, month)))
            {
                continue;
            }

            // Breaking a rule of WeatherRules, or a limit of the preset, would throw here.
            WeatherPreset p = Generator.Generate(new WeatherCode(id, (ulong)seed, false), request);
            double cover = 0.0;
            for (int hour = 0; hour < 6; hour++)
            {
                cover += TotalCover(p, in request, hour * 3_600.0) / 6.0;
            }

            least = System.Math.Min(least, cover);
            most = System.Math.Max(most, cover);
            foreach (WeatherKey key in p.Timeline?.Keys ?? [])
            {
                foreach (CloudLayerSpec layer in key.State.CloudLayers)
                {
                    bases.Add(layer.BaseMslM);
                    CloudTypeSpec type = Catalog[layer.Detail!.Type!.Value];
                    Assert.InRange(layer.TopMslM - layer.BaseMslM, 20.0, type.ThicknessM.Max * 1.3 + 700.0);
                }
            }
        }

        Assert.True(most > 0.0 || id == "clear-dry", "never any cloud");
        Assert.True(most - least > 0.03 || least > 0.85, $"cover {least:F2} to {most:F2}");
        Assert.True(bases.Count > 40, $"{bases.Count} different heights");
    }

    [Fact]
    public void TheSameSeedGivesTheSameWeather_AndSurvivesTheNetwork()
    {
        var code = new WeatherCode("squall-line", 77, false);
        WeatherPreset a = Generator.Generate(code, Normandy), b = Load().Generate(code, Normandy);
        byte[] message = WeatherNetProtocol.Encode(a, 5);
        Assert.Equal(message, WeatherNetProtocol.Encode(b, 5));
        Assert.True(message.Length < 8_000, $"{message.Length} bytes");
        Assert.True(WeatherNetProtocol.TryDecode(message, out NetWeatherMap map));
        Assert.Equal(message, WeatherNetProtocol.Encode(map.Preset, 5));
        Assert.Equal(a.SampleAt(49.5, 0.0, 800.0, 4_321.0), map.Preset.SampleAt(49.5, 0.0, 800.0, 4_321.0));
        Assert.NotEqual(message, WeatherNetProtocol.Encode(Generator.Generate(code with { Seed = 78 }, Normandy), 5));
    }

    [Fact]
    public void ConstantWeatherIsTheStartOfTheChangingOne()
    {
        var code = new WeatherCode("building-cumulus", 3, false);
        WeatherPreset changing = Generator.Generate(code, Normandy);
        WeatherPreset constant = Generator.Generate(code with { Constant = true }, Normandy);
        Assert.NotNull(changing.Timeline);
        Assert.Null(constant.Timeline);
        Assert.InRange(TotalCover(changing, Normandy, 0.0) - TotalCover(constant, Normandy, 0.0), -0.03, 0.03);
        Assert.Equal(TotalCover(constant, Normandy, 0.0), TotalCover(constant, Normandy, 9_000.0));
        Assert.True(TotalCover(changing, Normandy, 5.0 * 3_600.0) > TotalCover(changing, Normandy, 0.0) + 0.1);
    }

    [Fact]
    public void AFrontArrivesFromTheWestFirst()
    {
        WeatherPreset p = Generator.Generate(new WeatherCode("squall-line", 4, false), Normandy);
        WeatherTimeline t = p.Timeline!;
        Assert.InRange(t.FrontSpeedMs * 3.6, 45.0, 65.0);
        double wettestHere = 0.0, wettestEast = 0.0, best = 0.0, bestEast = 0.0;
        for (double time = 0.0; time < 6.0 * 3_600.0; time += 60.0)
        {
            double here = p.SampleAt(49.27, -0.36, 100.0, time).PrecipitationIntensity;
            double east = p.SampleAt(49.27, 0.80, 100.0, time).PrecipitationIntensity;
            (best, wettestHere) = here > best ? (here, time) : (best, wettestHere);
            (bestEast, wettestEast) = east > bestEast ? (east, time) : (bestEast, wettestEast);
        }

        Assert.True(best > 0.6);
        Assert.True(wettestEast > wettestHere + 600.0, $"{wettestHere} s here, {wettestEast} s in the east");
    }

    [Theory]
    [MemberData(nameof(Ids))]
    public void NothingJumpsWhileTheWeatherChanges(string id)
    {
        WeatherSituation situation = Generator.Situations.Single(s => s.Id == id);
        int month = Enumerable.Range(1, 12).Where(m => situation.Months[m - 1] > 0.0
            && Generator.IsPossible(situation, Generator.Climate.At(47.27, 11.4, m))).DefaultIfEmpty(6).First();
        WeatherRequest request = new(47.27, 11.4, WeatherRequest.MiddleOf(month), 8.0);
        WeatherPreset p = Generator.Generate(new WeatherCode(id, 11, false), request);
        WeatherSample before = p.SampleAt(47.27, 11.4, 1_500.0, 0.0);
        for (double time = 30.0; time < 8.0 * 3_600.0; time += 30.0)
        {
            WeatherSample now = p.SampleAt(47.27, 11.4, 1_500.0, time);
            Assert.InRange(System.Math.Abs(now.TotalCloudCoverage - before.TotalCloudCoverage), 0.0, 0.04);
            Assert.InRange((now.WindVelocityEnu - before.WindVelocityEnu).Length, 0.0, 0.8);
            Assert.InRange(System.Math.Abs(now.PrecipitationIntensity - before.PrecipitationIntensity), 0.0, 0.04);
            Assert.InRange(System.Math.Abs(now.TemperatureK - before.TemperatureK), 0.0, 0.3);
            Assert.InRange(now.VisibilityKm!.Value / before.VisibilityKm!.Value, 0.9, 1.1);
            before = now;
        }
    }

    [Fact]
    public void CloudsGrowInPlaceAndDoNotJump()
    {
        WeatherPreset p = Generator.Generate(new WeatherCode("fair-cumulus", 2, false), Normandy);
        var field = new CloudFieldModel(p, Catalog, 9, FlatMap);
        Span<CloudColumnLayer> layers = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        double growth = 0.0;
        double before = -1.0;
        for (double time = 0.0; time < 5.0 * 3_600.0; time += 20.0)
        {
            double covered = 0.0;
            for (int i = 0; i < 400; i++)
            {
                double depth = 0.0;
                int n = field.SampleColumn(i % 20 * 900.0, i / 20 * 900.0, time, layers);
                foreach (CloudColumnLayer layer in layers[..n])
                {
                    depth += layer.Type is CloudType.Cirrus ? 0.0 : layer.OpticalDepth;
                }

                covered += depth > 0.5 ? 1.0 / 400.0 : 0.0;
            }

            Assert.True(before < 0.0 || System.Math.Abs(covered - before) < 0.05, $"{before:F3} to {covered:F3} at {time} s");
            growth = System.Math.Max(growth, covered);
            before = covered;
        }

        Assert.InRange(growth, 0.2, 0.7);
    }

    [Fact]
    public void ChancesFollowTheClimate()
    {
        foreach ((string id, double lat, double lon) in Generator.Climate.Stations)
        {
            for (int month = 1; month <= 12; month++)
            {
                ClimateNormal normal = Generator.Climate.At(lat, lon, month);
                double[] weights = Generator.Weights(in normal, month);
                Assert.Equal(1.0, weights.Sum(), 6);
                double cover = 0.0, wet = 0.0, storm = 0.0;
                for (int i = 0; i < weights.Length; i++)
                {
                    WeatherSituation s = Generator.Situations[i];
                    cover += weights[i] * s.MeanCover;
                    wet += weights[i] * (s.IsWet ? 1.0 : 0.0);
                    storm += weights[i] * (s.IsStormy ? 1.0 : 0.0);
                }

                string where = $"{id} {month}: cover {cover:F2}/{normal.CloudCover:F2} wet {wet:F2}/{normal.WetDays:F2} storm {storm:F2}/{normal.StormDays:F2}";
                Assert.True(System.Math.Abs(cover - normal.CloudCover) < 0.06, where);
                Assert.True(System.Math.Abs(wet - normal.WetDays) < 0.10, where);
                Assert.True(System.Math.Abs(storm - normal.StormDays) < 0.05, where);
            }
        }
    }

    [Fact]
    public void AverageCoverOfDrawnWeatherFitsTheClimate()
    {
        foreach ((string id, double lat, double lon) in Generator.Climate.Stations)
        {
            for (int month = 1; month <= 12; month += 3)
            {
                double cover = 0.0;
                const int draws = 1_000;
                for (int i = 0; i < draws; i++)
                {
                    WeatherRequest request = new(lat, lon, WeatherRequest.MiddleOf(month), i % 24);
                    WeatherPreset p = Generator.Generate(new WeatherCode(WeatherCode.Typical, (ulong)i, false), request);
                    cover += TotalCover(p, in request, i % 7 * 1_800.0) / draws;
                }

                double wanted = Generator.Climate.At(lat, lon, month).CloudCover;
                Assert.True(System.Math.Abs(cover - wanted) < 0.10, $"{id} {month}: {cover:F2} instead of {wanted:F2}");
            }
        }
    }

    [Fact]
    public void TenJuneFlightsHaveAtLeastFiveDifferentSituations()
    {
        var names = new HashSet<string>();
        for (ulong seed = 1; seed <= 10; seed++)
        {
            names.Add(Generator.Generate(new WeatherCode(WeatherCode.Typical, seed, false), Normandy).DisplayName);
        }

        Assert.True(names.Count >= 5, string.Join(", ", names));
    }

    [Fact]
    public void ImpossibleWeatherIsRefusedWithAReason()
    {
        ArgumentException snow = Assert.Throws<ArgumentException>(() =>
            Generator.Generate(new WeatherCode("steady-snowfall", 1, false), Normandy with { DayOfYear = 200 }));
        Assert.Contains("freezing level", snow.Message);
        Assert.Throws<ArgumentException>(() => Generator.Generate(new WeatherCode("no-such-thing", 1, false), Normandy));

        WeatherPreset State(double windMs, double rain, double storm, params CloudLayerSpec[] layers) => new(
            "x", windMs, 0.0, 0.14, 300.0, 0.0, 300.0, 0.0, cloudLayers: layers, precipitationIntensity: rain, thunderstormActivity: storm);
        CloudLayerSpec Layer(CloudType type) => new(0.0, 200.0, 0.8, false, new CloudLayerDetail(type));
        Assert.Contains("rain", WeatherRules.FirstProblem(State(2.0, 0.5, 0.0, Layer(CloudType.CumulusHumilis))));
        Assert.Contains("fog", WeatherRules.FirstProblem(State(12.0, 0.0, 0.0, Layer(CloudType.Fog))));
        Assert.Null(WeatherRules.FirstProblem(State(2.0, 0.5, 0.0, Layer(CloudType.Nimbostratus))));
    }

    [Theory]
    [InlineData("situation:fair-cumulus:seed=12", "fair-cumulus", 12UL, false)]
    [InlineData("situation:typical:seed=9:constant", "typical", 9UL, true)]
    [InlineData("situation:showers", "showers", 1UL, false)]
    public void CodesCanBeRead(string text, string id, ulong seed, bool constant)
    {
        Assert.True(WeatherCode.TryParse(text, out WeatherCode code));
        Assert.Equal(new WeatherCode(id, seed, constant), code);
        Assert.True(WeatherCode.TryParse(code.ToString(), out WeatherCode again));
        Assert.Equal(code, again);
    }

    [Theory]
    [InlineData("calm")]
    [InlineData("situation:showers:seed=-1")]
    [InlineData("situation:showers:sed=1")]
    [InlineData(null)]
    public void OtherTextIsNotACode(string? text) => Assert.False(WeatherCode.TryParse(text, out _));

    [Theory]
    [InlineData("\"month\": []", "month")]
    [InlineData("\"clock\": \"night\"", "clock")]
    [InlineData("\"windFactor\": [2, 1]", "windFactor")]
    public void AWrongFileIsRefusedWithTheField(string extra, string field)
    {
        string json = "{\"version\": 1, \"id\": \"mine\", \"clock\": \"day\", \"months\": [1,1,1,1,1,1,1,1,1,1,1,1], "
            + "\"steps\": [{\"at\": 0, \"visibilityKm\": [20, 30], \"layers\": []}], " + extra + "}";
        InvalidDataException error = Assert.Throws<InvalidDataException>(() => WeatherSituation.Parse(json, "mine.json"));
        Assert.Contains(field, error.Message);
    }

    [Fact]
    public void TheExampleInTheGuideWorks()
    {
        string guide = File.ReadAllText(Path.Combine(CloudSightTests.AssetDir("weather"), "..", "..", "..", "docs", "weather-presets.md"));
        int start = guide.LastIndexOf("```json", guide.IndexOf("\"my-morning-haze\"", StringComparison.Ordinal), StringComparison.Ordinal) + 7;
        WeatherSituation own = WeatherSituation.Parse(guide[start..guide.IndexOf("```", start, StringComparison.Ordinal)], "guide");
        var generator = new WeatherGenerator([own], Generator.Climate);
        WeatherPreset preset = generator.Generate(new WeatherCode(own.Id, 1, false, 7), Normandy);
        Assert.NotNull(preset.Timeline);
    }

    [Fact]
    public void ATimelineSampleDoesNotAllocate()
    {
        WeatherPreset p = Generator.Generate(new WeatherCode("showers", 1, false), Normandy);
        p.SampleAt(49.0, 0.0, 500.0, 10.0);
        long before = GC.GetAllocatedBytesForCurrentThread();
        for (int i = 0; i < 1_000; i++)
        {
            p.SampleAt(49.0, 0.0, 500.0, i * 10.0);
        }

        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
    }

    [Fact]
    public void TheMonthInACodeDecides()
    {
        Assert.True(WeatherCode.TryParse("situation:steady-snowfall:seed=5:month=1", out WeatherCode code));
        Assert.Equal(new WeatherCode("steady-snowfall", 5, false, 1), code);
        WeatherPreset p = Generator.Generate(code, new WeatherRequest(52.5, 13.4, 200, 9.0));
        Assert.Equal(1, p.Month);
        Assert.EndsWith("seed=5:month=1", p.Name);
        Assert.False(WeatherCode.TryParse("situation:steady-snowfall:month=13", out _));
    }

    [Fact]
    public void TheNameOfAWeatherMakesItAgain()
    {
        for (ulong seed = 1; seed <= 20; seed++)
        {
            WeatherPreset first = Generator.Generate(new WeatherCode(WeatherCode.Typical, seed), Normandy);
            Assert.True(WeatherCode.TryParse(first.Name, out WeatherCode code));
            WeatherPreset again = Generator.Generate(code, Normandy);
            Assert.Equal(first.Name, again.Name);
            Assert.Equal(first.SampleAt(49.0, 0.0, 300.0, 4_000.0), again.SampleAt(49.0, 0.0, 300.0, 4_000.0));
        }
    }

    [Theory]
    [InlineData("squall-line", 6, WeatherTrend.StormsComing)]
    [InlineData("clear-dry", 6, WeatherTrend.Steady)]
    [InlineData("valley-fog", 9, WeatherTrend.FogClearing)]
    public void TheOutlookNamesWhatComesNext(string id, int month, WeatherTrend expected)
    {
        int hits = 0;
        for (ulong seed = 1; seed <= 10; seed++)
        {
            var at = new WeatherRequest(48.1, 11.6, WeatherRequest.MiddleOf(month), id == "valley-fog" ? 7.0 : 10.0);
            WeatherPreset p = Generator.Generate(new WeatherCode(id, seed), at);
            WeatherOutlook outlook = WeatherOutlook.Of(p, at.LatDeg, at.LonDeg);
            Assert.True(outlook.CloudTopM is null || outlook.CloudTopM > outlook.CloudBaseM);
            hits += outlook.Trend == expected ? 1 : 0;
        }

        Assert.True(hits >= 7, $"{id}: {expected} in {hits} of 10");
    }

    [Fact]
    public void TheRadioReportsAFrontButNotSteadyWeather()
    {
        Assert.Equal(0, Reports("clear-dry", constant: false));
        Assert.Equal(0, Reports("squall-line", constant: true));
        Assert.InRange(Reports("squall-line", constant: false), 1, 8);
    }

    private static int Reports(string id, bool constant)
    {
        WeatherPreset p = Generator.Generate(new WeatherCode(id, 4, constant), Normandy);
        var watch = new WeatherWatch();
        int reports = 0;
        for (double t = 0.0; t < 3.0 * 3_600.0; t += 5.0)
        {
            WeatherSample near = p.SampleAt(Normandy.LatDeg, Normandy.LonDeg, WeatherPreset.ReferenceHeightM, t);
            reports += watch.Check(in near, t) ? 1 : 0;
        }

        return reports;
    }

    private static void FlatMap(double eastM, double northM, out double latDeg, out double lonDeg) =>
        (latDeg, lonDeg) = (49.27 + northM / 111_195.0, -0.36 + eastM / 72_500.0);

    /// <summary>Altostratus that lowers into rain cloud must not open the sky in between.</summary>
    [Theory]
    [InlineData("steady-rain", 10)]
    [InlineData("steady-snowfall", 1)]
    public void ClosedLayersStayClosedWhileTheyChange(string id, int month)
    {
        Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
        GlobeGeodesy.Utm middle = GlobeGeodesy.Project(
            new GlobeGeodesy.Geodetic(51.2 * GlobeGeodesy.Degrees, 0.4 * GlobeGeodesy.Degrees, 0.0));
        foreach (bool constant in new[] { true, false })
        {
            for (ulong seed = 1; seed <= 6; seed++)
            {
                WeatherPreset preset = Generator.Generate(
                    new WeatherCode(id, seed, constant), new WeatherRequest(51.2, 0.4, WeatherRequest.MiddleOf(month), 12.0));
                var field = new CloudFieldModel(preset, CloudFieldModelTests.Catalog, seed, CloudFieldModelTests.ToGeodetic);
                int open = 0;
                for (int i = 0; i < 900; i++)
                {
                    int count = field.SampleShapes(
                        middle.East + (i % 30 - 15) * 700.0, middle.North + (i / 30 - 15) * 700.0, 60.0, shapes);
                    bool covered = false;
                    foreach (CloudShape shape in shapes[..count])
                    {
                        covered |= shape.Inside > 0.0;
                    }

                    open += covered ? 0 : 1;
                }

                Assert.True(open < 45, $"{id} seed {seed} constant {constant}: {open} of 900 places open");
            }
        }
    }
}

/// <summary>The time limit of the generator, apart from its slow tests so that those stay parallel.</summary>
[Collection(WallClockCollection.Name)]
[Trait("Category", WallClockCollection.Name)]
public sealed class WeatherGeneratorTimingTests
{
    [Fact]
    public void MakingAWeatherIsFast()
    {
        WeatherGeneratorTests.Generator.Generate(new WeatherCode(WeatherCode.Typical, 1, false), WeatherGeneratorTests.Normandy);
        var clock = System.Diagnostics.Stopwatch.StartNew();
        for (ulong seed = 0; seed < 100; seed++)
        {
            WeatherGeneratorTests.Generator.Generate(new WeatherCode(WeatherCode.Typical, seed, false), WeatherGeneratorTests.Normandy);
        }

        Assert.True(clock.Elapsed.TotalMilliseconds / 100.0 < 50.0, $"{clock.Elapsed.TotalMilliseconds / 100.0:F1} ms");
    }
}
