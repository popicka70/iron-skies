using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;
using Xunit.Abstractions;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0082 steps 7 to 9: the shared cloud field.</summary>
public sealed class CloudFieldModelTests(ITestOutputHelper output)
{
    private const double East0 = 700_000.0, North0 = 5_450_000.0; // near Caen in the game grid

    internal static readonly CloudTypeCatalog Catalog =
        CloudTypeCatalog.LoadFromFile(Path.Combine(ShippedWeather.Root, "catalog", "cloud-types.json"));

    internal static void ToGeodetic(double east, double north, out double lat, out double lon)
    {
        GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(east, north);
        (lat, lon) = (geo.Latitude / GlobeGeodesy.Degrees, geo.Longitude / GlobeGeodesy.Degrees);
    }

    private static CloudFieldModel Field(WeatherPreset preset, ulong seed = 77UL) => new(preset, Catalog, seed, ToGeodetic);

    private static WeatherPreset Uniform(double thunder = 0.0, params CloudLayerSpec[] layers) =>
        new("uniform-test", 8.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02, cloudLayers: layers, thunderstormActivity: thunder);

    private static CloudLayerSpec Typical(CloudType type, double cover)
    {
        CloudTypeSpec spec = Catalog[type];
        return new CloudLayerSpec(
            spec.BaseM.Typical, spec.BaseM.Typical + spec.ThicknessM.Typical, cover, detail: new CloudLayerDetail(type));
    }

    private static WeatherPreset Shipped(string name) => ShippedWeather.LoadAll().Library.Resolve(name);

    private static double Depth(CloudFieldModel field, double east, double north, double time)
    {
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        int count = field.SampleColumn(east, north, time, column);
        double sum = 0.0;
        for (int i = 0; i < count; i++)
        {
            sum += column[i].OpticalDepth;
        }

        return sum;
    }

    public static TheoryData<CloudType> AllTypes => [.. Enum.GetValues<CloudType>()];

    [Theory]
    [MemberData(nameof(AllTypes))]
    public void Average_cover_over_200_km_matches_the_layer(CloudType type)
    {
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        double worst = 0.0;
        foreach (double cover in new[] { 0.1, 0.3, 0.5, 0.7, 0.9 })
        {
            for (ulong seed = 1; seed <= 3; seed++)
            {
                CloudFieldModel field = Field(Uniform(layers: Typical(type, cover)), seed);
                int hits = 0;
                for (int i = 0; i < 160 * 160; i++)
                {
                    int count = field.SampleColumn(
                        East0 + i % 160 * 1_250.0, North0 + i / 160 * 1_250.0, 900.0 + seed * 700.0, column);
                    hits += count > 0 && column[0].Slot < CloudFieldModel.Slots ? 1 : 0;
                }

                worst = System.Math.Max(worst, System.Math.Abs(hits / 25_600.0 - cover));
            }
        }

        output.WriteLine($"{type}: worst cover error {worst:F3}");
        Assert.True(worst <= 0.05, $"{type}: worst cover error {worst:F3}");
    }

    [Theory]
    [InlineData("12-alpine-christmas-blizzard")]
    [InlineData("stormy")]
    public void Point_line_and_column_agree(string name)
    {
        CloudFieldModel field = Field(Shipped(name));
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        int cloudy = 0;
        for (int i = 0; i < 400; i++)
        {
            double east = East0 + i * 3_710.0, north = North0 - i * 2_930.0, time = i * 37.0;
            int count = field.SampleColumn(east, north, time, column);
            double sum = 0.0;
            for (int l = 0; l < count; l++)
            {
                CloudColumnLayer layer = column[l];
                Assert.True(layer.TopM > layer.BaseM && layer.ExtinctionPerM > 0.0 && layer.OpticalDepth > 0.0);
                sum += layer.OpticalDepth;
                double height = layer.BaseM + 0.4 * (layer.TopM - layer.BaseM);
                double expected = 0.0;
                for (int k = 0; k < count; k++)
                {
                    expected += field.ExtinctionAt(in column[k], height);
                }

                Assert.Equal(expected, field.ExtinctionAt(new Vec3(east, north, height), time), 12);
            }

            cloudy += count > 0 ? 1 : 0;
            var ground = new Vec3(east, north, -500.0);
            double line = field.OpticalDepth(ground, new Vec3(east, north, 16_000.0), time);
            Assert.Equal(sum, line, 1e-6 * (1.0 + sum));

            // The same line in points of 5 m, which knows nothing about the integrals.
            if (i % 8 == 0)
            {
                double points = 0.0;
                for (double z = 2.5; z < 16_000.0; z += 5.0)
                {
                    points += 5.0 * field.ExtinctionAt(new Vec3(east, north, z), time);
                }

                Assert.Equal(sum, points, 0.02 * sum + 0.05);
            }
        }

        Assert.True(cloudy > 40, $"only {cloudy} cloudy columns");
    }

    [Fact]
    public void Line_stops_at_the_limit_and_is_the_same_in_both_directions()
    {
        CloudFieldModel field = Field(Shipped("stormy"));
        var a = new Vec3(East0, North0, 1_500.0);
        var b = new Vec3(East0 + 9_000.0, North0 + 6_000.0, 3_000.0);
        double full = field.OpticalDepth(a, b, 100.0);
        double stopped = field.OpticalDepth(a, b, 100.0, 3.0);
        Assert.True(stopped >= 3.0 && stopped <= full);
        Assert.Equal(full, field.OpticalDepth(b, a, 100.0), 6);
        Assert.Equal(0.0, field.OpticalDepth(a, a, 100.0));
        Assert.Equal(0.0, field.OpticalDepth(a, new Vec3(double.NaN, 0, 0), 100.0));
        Assert.Equal(0.0, field.ExtinctionAt(new Vec3(double.NaN, 0, 0), 100.0));
        Assert.Equal(0.0, field.ExtinctionAt(a, double.NaN));
    }

    [Fact]
    public void Coarse_steps_rarely_change_what_is_hidden()
    {
        CloudFieldModel field = Field(Shipped("12-alpine-christmas-blizzard"));
        var rng = new DeterministicRandom(5UL);
        foreach (double range in new[] { 6_000.0, 14_000.0 })
        {
            int wrong = 0;
            const int lines = 1_500;
            for (int i = 0; i < lines; i++)
            {
                double angle = rng.NextDouble() * DeterministicMath.TwoPi;
                var a = new Vec3(East0 + rng.NextDouble() * 9e5, North0 - rng.NextDouble() * 6e5, 300.0 + rng.NextDouble() * 5_000.0);
                Vec3 d = new(range * DeterministicMath.Cos(angle), range * DeterministicMath.Sin(angle), rng.NextDouble() * 2_000.0 - 1_000.0);
                double fine = 0.0;
                for (int k = 0; k < 40 && fine < 3.0; k++) // 40 pieces, so steps of 150 m and 175 m
                {
                    fine += field.OpticalDepth(a + d * (k / 40.0), a + d * ((k + 1) / 40.0), 50.0);
                }

                wrong += fine >= 3.0 != field.OpticalDepth(a, a + d, 50.0, 3.0) >= 3.0 ? 1 : 0;
            }

            output.WriteLine($"{range / 1_000.0:F0} km: {100.0 * wrong / lines:F1} % of answers differ from fine steps");
            Assert.True(wrong < lines * 0.04, $"{wrong} of {lines} answers differ at {range} m");
        }
    }

    [Theory]
    [InlineData("12-alpine-christmas-blizzard")]
    [InlineData("stormy")]
    public void No_jump_in_time_or_space(string name)
    {
        CloudFieldModel field = Field(Shipped(name));
        var rng = new DeterministicRandom(9UL);
        double worstTime = 0.0, worstSpace = 0.0;
        for (int i = 0; i < 20_000; i++)
        {
            double east = East0 + rng.NextDouble() * 9e5, north = North0 - rng.NextDouble() * 6e5;

            // Half of the samples cross a border of the nodes, where a mistake would show.
            double time = rng.NextDouble() * 12_000.0;
            if ((i & 1) == 0)
            {
                time = DeterministicMath.Floor(time / CloudFieldModel.NodeSec) * CloudFieldModel.NodeSec - 0.005;
                east = DeterministicMath.Floor(east / CloudFieldModel.NodeM) * CloudFieldModel.NodeM - 0.05;
            }

            // Compare transmitted light: optical depth 300 and 310 look the same.
            double here = Light(field, east, north, time);
            worstTime = System.Math.Max(worstTime, System.Math.Abs(Light(field, east, north, time + 0.01) - here));
            worstSpace = System.Math.Max(worstSpace, System.Math.Abs(Light(field, east + 0.1, north, time) - here));
        }

        output.WriteLine($"{name}: largest change in 10 ms {worstTime:F4}, in 0.1 m {worstSpace:F4}");
        Assert.True(worstTime < 0.02, $"change in 10 ms: {worstTime:F3}");
        Assert.True(worstSpace < 0.02, $"change in 0.1 m: {worstSpace:F3}");
    }

    private static double Light(CloudFieldModel field, double east, double north, double time) =>
        DeterministicMath.Exp(-0.1 * Depth(field, east, north, time));

    [Fact]
    public void Answers_do_not_depend_on_earlier_questions()
    {
        WeatherPreset preset = Shipped("12-alpine-christmas-blizzard");
        CloudFieldModel used = Field(preset);
        for (int i = 0; i < 6_000; i++) // more places than the caches hold
        {
            Depth(used, East0 + i * 8_111.0 % 2e6, North0 - i * 5_333.0 % 1e6, i * 61.0);
        }

        for (int i = 0; i < 200; i++)
        {
            double east = East0 + i * 4_321.0, north = North0 - i * 1_234.0;
            Assert.Equal(Depth(Field(preset), east, north, 500.0), Depth(used, east, north, 500.0));
            i += 9;
        }
    }

    [Fact]
    public void Queries_do_not_allocate()
    {
        CloudFieldModel field = Field(Shipped("12-alpine-christmas-blizzard"));
        var storms = new StormCell[64];
        double sum = 0.0;
        long allocated = 0;
        for (int pass = 0; pass < 2; pass++) // the first pass runs static constructors
        {
            long before = GC.GetAllocatedBytesForCurrentThread();
            for (int i = 0; i < 3_000; i++)
            {
                var p = new Vec3(East0 + i * 997.0, North0 - i * 313.0, 2_000.0);
                double time = i + pass * 5_000.0;
                sum += Depth(field, p.X, p.Y, time) + field.ExtinctionAt(p, time);
                sum += field.OpticalDepth(p, p + new Vec3(3_000.0, 2_000.0, 500.0), time, 3.0);
                sum += i % 50 == 0 ? field.StormCellsNear(p, 50_000.0, time, storms) : 0;
            }

            allocated = GC.GetAllocatedBytesForCurrentThread() - before;
        }

        Assert.Equal(0, allocated);
        Assert.True(sum > 0.0);
    }

    [Fact]
    public void Layers_of_different_regions_meet_by_height_and_not_by_list_position()
    {
        var low = new CloudLayerSpec(700.0, 1_100.0, 1.0, detail: new CloudLayerDetail(CloudType.Stratus, baseVariationM: 0.0, topVariationM: 0.0));
        var high = new CloudLayerSpec(8_000.0, 9_000.0, 1.0, detail: new CloudLayerDetail(CloudType.Cirrostratus, baseVariationM: 0.0, topVariationM: 0.0));
        ToGeodetic(East0, North0, out double lat, out double lon);
        WeatherRegion Region(string name, params CloudLayerSpec[] layers) =>
            new(name, lat, lon, 50.0, 100.0, 5.0, 270.0, cloudLayers: layers);
        var preset = new WeatherPreset("two", 5, 270, 0.143, 500, 0.0, 200, 0.0,
            regions: [Region("a", high, low), Region("b", low, high)]);
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];

        Assert.Equal(2, Field(preset).SampleColumn(East0, North0, 0.0, column));
        Assert.Equal((700.0, CloudType.Stratus), (System.Math.Round(column[0].BaseM, 6), column[0].Type));
        Assert.Equal((8_000.0, CloudType.Cirrostratus), (System.Math.Round(column[1].BaseM, 6), column[1].Type));
    }

    [Fact]
    public void More_than_six_layers_keep_the_thickest()
    {
        var layers = new CloudLayerSpec[9];
        for (int i = 0; i < layers.Length; i++)
        {
            layers[i] = new CloudLayerSpec(
                500.0 + i * 1_000.0, 500.0 + i * 1_000.0 + (i % 3 == 1 ? 20.0 : 600.0), 1.0,
                detail: new CloudLayerDetail(CloudType.Stratus, baseVariationM: 0.0, topVariationM: 0.0));
        }

        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        int count = Field(Uniform(layers: layers)).SampleColumn(East0, North0, 0.0, column);
        Assert.Equal(6, count);
        for (int i = 0; i < count; i++)
        {
            Assert.NotEqual(1, (int)System.Math.Round((column[i].BaseM - 500.0) / 1_000.0) % 3);
        }
    }

    [Fact]
    public void Low_and_middle_layer_of_one_thunderstorm_stand_above_each_other()
    {
        CloudFieldModel field = Field(Uniform(layers:
        [
            new CloudLayerSpec(700.0, 3_800.0, 0.4, isStormCell: true),
            new CloudLayerSpec(3_800.0, 9_000.0, 0.3, isStormCell: true),
        ]));
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        int upper = 0, alone = 0;
        for (int i = 0; i < 10_000; i++)
        {
            int count = field.SampleColumn(East0 + i % 100 * 1_000.0, North0 + i / 100 * 1_000.0, 1_500.0, column);
            bool hasLow = false, hasUpper = false;
            for (int l = 0; l < count; l++)
            {
                hasLow |= column[l].Slot < 3;
                hasUpper |= column[l].Slot is 3 or 4;
            }

            upper += hasUpper ? 1 : 0;
            alone += hasUpper && !hasLow ? 1 : 0;
        }

        Assert.True(upper > 1_500);
        Assert.Equal(0, alone);
    }

    [Fact]
    public void Cover_follows_todays_regional_weather()
    {
        // The new field keeps layers apart, today's sample averages three bands. With one layer per
        // band both must give the same average cover.
        WeatherPreset preset = Shipped("12-alpine-christmas-blizzard");
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        double[] seen = new double[2], wanted = new double[2];
        const int seeds = 8, side = 120;
        for (int s = 0; s < seeds; s++)
        {
            CloudFieldModel field = Field(preset, 100UL + (ulong)s);
            for (int k = 0; k < side * side; k++)
            {
                double e = East0 + k % side * 8_300.0, n = North0 - k / side * 5_300.0;
                int count = field.SampleColumn(e, n, 600.0, column);
                bool low = false, middle = false;
                for (int l = 0; l < count; l++)
                {
                    low |= column[l].Slot < 3;
                    middle |= column[l].Slot is 3 or 4;
                }

                seen[0] += (low ? 1.0 : 0.0) / (seeds * side * side);
                seen[1] += (middle ? 1.0 : 0.0) / (seeds * side * side);
                if (s == 0)
                {
                    ToGeodetic(e, n, out double lat, out double lon);
                    WeatherSample today = preset.SampleAt(lat, lon, 1_500.0, 600.0);
                    wanted[0] += today.LowCloud.Coverage / (side * side);
                    wanted[1] += today.MidCloud.Coverage / (side * side);
                }
            }
        }

        for (int band = 0; band < 2; band++)
        {
            output.WriteLine($"band {band}: cover {seen[band]:F3}, today {wanted[band]:F3}");
            Assert.Equal(wanted[band], seen[band], 0.03);
        }
    }

    [Fact]
    public void A_front_does_not_end_at_the_edge_of_the_regions()
    {
        WeatherPreset preset = Shipped("12-alpine-christmas-blizzard");
        WeatherSample last = preset.SampleAt(44.0, 5.0, 1_500.0, 600.0);
        double cover = 0.0, wind = 0.0;
        for (int i = 1; i < 4_000; i++)
        {
            WeatherSample next = preset.SampleAt(44.0 + i * 0.001, 5.0 + i * 0.001, 1_500.0, 600.0);
            cover = System.Math.Max(cover, System.Math.Abs(next.MidCloud.Coverage - last.MidCloud.Coverage));
            wind = System.Math.Max(wind, (next.WindVelocityEnu - last.WindVelocityEnu).Length);
            last = next;
        }

        output.WriteLine($"largest change over about 130 m: cover {cover:F4}, wind {wind:F3} m/s");
        Assert.True(cover < 0.02 && wind < 0.1);
    }

    [Fact]
    public void The_side_of_a_storm_tower_leaves_room_for_its_slope()
    {
        // The picture leans the tower inwards by this value, in units of 1,400 m. Where it rises much
        // faster, the slope and the heads shrink to nothing and a plain wall is left.
        CloudFieldModel field = Field(Uniform(thunder: 1.0));
        var storms = new StormCell[256];
        int count = field.StormCellsNear(new Vec3(East0, North0, 0.0), 100_000.0, 3_000.0, storms);
        const double Step = 50.0;
        int places = 0, steep = 0;
        foreach (StormCell s in storms.AsSpan(0, count))
        {
            for (int i = 0; i < 1_600 && s.Strength >= 1.0; i++)
            {
                double east = s.EastM + (i % 40 - 19.5) * 0.07 * s.RadiusM, north = s.NorthM + (i / 40 - 19.5) * 0.07 * s.RadiusM;
                double here = Tower(east, north), toEast = Tower(east + Step, north), toNorth = Tower(east, north + Step);
                if (here is > 0.1 and < 1.0 && toEast > 0.0 && toNorth > 0.0)
                {
                    double slope = System.Math.Sqrt((toEast - here) * (toEast - here) + (toNorth - here) * (toNorth - here)) / Step;
                    places++;
                    steep += slope * CloudFieldModel.TowerUnitM > 1.75 ? 1 : 0;
                }
            }
        }

        output.WriteLine($"{steep} of {places} places too steep");
        Assert.True(places > 1_000);
        Assert.InRange(steep, 0, places / 20); // was 1 in 6 when every storm had plain walls

        double Tower(double east, double north)
        {
            Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
            int n = field.SampleShapes(east, north, 3_000.0, shapes);
            foreach (CloudShape shape in shapes[..n])
            {
                if (shape.Slot == CloudFieldModel.StormSlot)
                {
                    return shape.Inside;
                }
            }

            return -1.0;
        }
    }

    [Fact]
    public void Storm_cells_live_drift_and_match_the_column()
    {
        WeatherPreset preset = Uniform(thunder: 1.0);
        CloudFieldModel field = Field(preset);
        var storms = new StormCell[256];
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        var centre = new Vec3(East0, North0, 0.0);
        int count = field.StormCellsNear(centre, 100_000.0, 3_000.0, storms);
        Assert.InRange(count, 15, 80); // about 1.2 cells per 32 km square at full activity
        var stages = new HashSet<StormStage>();
        for (int i = 0; i < count; i++)
        {
            StormCell s = storms[i];
            stages.Add(s.Stage);
            Assert.InRange(s.AgeSec, 0.0, CloudFieldModel.StormLifeSec);
            Assert.Equal(s.Stage == StormStage.Mature, s.AgeSec is >= 1_200.0 and < 3_600.0);
            if (s.Strength < 0.2)
            {
                continue;
            }

            int layers = field.SampleColumn(s.EastM, s.NorthM, 3_000.0, column);
            Assert.True(layers > 0 && column[0].Slot == CloudFieldModel.StormSlot, "no tower at a storm position");
            Assert.True(s.RainRadiusM < s.RadiusM);
        }

        Assert.Equal(3, stages.Count);

        // Ten minutes later the same cells have moved with their own wind.
        var later = new StormCell[256];
        int laterCount = field.StormCellsNear(centre, 150_000.0, 3_600.0, later);
        int followed = 0;
        for (int i = 0; i < count; i++)
        {
            foreach (StormCell b in later.AsSpan(0, laterCount))
            {
                if (b.Id == storms[i].Id)
                {
                    followed++;
                    Assert.Equal(storms[i].EastM + storms[i].WindEastMs * 600.0, b.EastM, 3);
                    Assert.Equal(storms[i].NorthM + storms[i].WindNorthMs * 600.0, b.NorthM, 3);
                }
            }
        }

        Assert.True(followed > count / 2);
    }

    [Fact]
    public void Rain_falls_only_from_a_grown_storm()
    {
        CloudFieldModel field = Field(Uniform(thunder: 1.0));
        var storms = new StormCell[256];
        bool rained = false;
        for (double t = 0.0; t < 9_600.0; t += 300.0)
        {
            int count = field.StormCellsNear(new Vec3(East0, North0, 0.0), 60_000.0, t, storms);
            for (int i = 0; i < count; i++)
            {
                double age = storms[i].AgeSec / CloudFieldModel.StormLifeSec;
                Assert.True(age is > 0.2 and < 0.9 || storms[i].RainRateMmH == 0.0);
                rained |= storms[i].RainRateMmH > 2.5;
            }
        }

        Assert.True(rained);
    }

    [Fact]
    public void Calm_weather_has_no_cloud()
    {
        CloudFieldModel field = Field(Shipped("calm"));
        Assert.False(field.HasClouds);
        Assert.Equal(0.0, Depth(field, East0, North0, 0.0));
    }

    /// <summary>
    /// 1,000 points per type. A change here changes the sky of every session: server and clients of
    /// different builds would disagree, so raise <c>WeatherNetProtocol.Version</c> with it.
    /// </summary>
    [Fact]
    public void Fixed_hash_per_type()
    {
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        var actual = new List<string>();
        foreach (CloudType type in Enum.GetValues<CloudType>())
        {
            CloudFieldModel field = Field(Uniform(thunder: 0.3, layers: Typical(type, 0.6)));
            ulong hash = 14_695_981_039_346_656_037UL;
            for (int i = 0; i < 1_000; i++)
            {
                double east = East0 + i * 1_733.0, north = North0 - i * 977.0, time = i * 13.0;
                int count = field.SampleColumn(east, north, time, column);
                Mix(ref hash, count);
                for (int l = 0; l < count; l++)
                {
                    Mix(ref hash, column[l].BaseM);
                    Mix(ref hash, column[l].TopM);
                    Mix(ref hash, column[l].OpticalDepth);
                }
            }

            actual.Add($"{CloudTypes.IdOf(type)} {hash:x16}");
        }

        Assert.Equal(ExpectedHashes.ReplaceLineEndings("\n"), string.Join('\n', actual));
    }

    private static void Mix(ref ulong hash, double value) =>
        hash = unchecked((hash ^ (ulong)BitConverter.DoubleToInt64Bits(value)) * 1_099_511_628_211UL);

    private const string ExpectedHashes = """
        fog bd132e1b59abec5f
        stratus 291aa08235b7258c
        stratus-fractus ba239c0f4161d422
        stratocumulus fd0aa04cc8e12305
        stratocumulus-rolls 6aef254d0d458126
        cumulus-humilis b0251eb6c2d71b77
        cumulus-streets a12f372937ac4e99
        cumulus-mediocris 9e420bac9d2f605a
        cumulus-congestus 1db485d0bc701ce5
        cumulonimbus 8898ab8d4c364258
        cumulonimbus-incus be69d520606e6a46
        nimbostratus 84998acd415dc3bc
        altostratus 04dcef940cafed6e
        altocumulus 17fd88e7625b5e4e
        altocumulus-lenticularis cfa9de47c1efbe88
        cirrus 3aeea66bfeec3746
        cirrocumulus 4c4d066ce8bd827b
        cirrostratus 10a48e7e77496635
        """;
}
