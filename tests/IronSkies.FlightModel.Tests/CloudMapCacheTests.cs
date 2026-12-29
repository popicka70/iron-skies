using System.Globalization;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>Spec 0082 step 10: the drawn clouds are texels of the shared cloud field.</summary>
public sealed class CloudMapCacheTests(Xunit.Abstractions.ITestOutputHelper output)
{
    private const double East0 = 700_000.0, North0 = 5_450_000.0; // near Caen in the game grid
    private const ulong Seed = 77UL;

    private static CloudFieldModel Field(WeatherPreset preset, ulong seed) =>
        new(preset, CloudFieldModelTests.Catalog, seed, CloudFieldModelTests.ToGeodetic);

    private static CloudMapCache NewCache() => new(Field, message => throw new InvalidOperationException(message));

    private static WeatherPreset Shipped(string name) => ShippedWeather.LoadAll().Library.Resolve(name);

    private static void Load(CloudMap map)
    {
        while (map.UploadLayer >= 0)
        {
            map.StripUploaded();
        }
    }

    private static void Load(CloudMapCache cache)
    {
        Load(cache.Near!);
        Load(cache.Far!);
    }

    private static void WaitForWorker(CloudMapCache cache, CloudMap map) => Assert.True(SpinWait.SpinUntil(
        () =>
        {
            lock (cache.Gate)
            {
                return map.UploadLayer >= 0;
            }
        },
        TimeSpan.FromSeconds(30)));

    [Theory]
    [InlineData("06-normandy-overlord-front")]
    [InlineData("stormy")]
    public void Texels_are_the_clouds_of_the_shared_field(string name)
    {
        WeatherPreset preset = Shipped(name);
        CloudMapCache cache = NewCache();
        Assert.True(cache.Update(preset, Seed, East0, North0, 1_234.0));
        CloudFieldModel field = Field(preset, Seed);
        Span<CloudColumnLayer> column = stackalloc CloudColumnLayer[CloudFieldModel.MaxColumnLayers];
        int cloudy = 0, clear = 0, gaps = 0;
        foreach (CloudMap map in new[] { cache.Near!, cache.Far! })
        {
            ReadOnlySpan<Half> t0 = MemoryMarshal.Cast<byte, Half>(map.Texels0);
            ReadOnlySpan<Half> t1 = MemoryMarshal.Cast<byte, Half>(map.Texels1);
            Assert.True(map.To.TimeSec > 1_234.0 && map.To.TimeSec <= 1_234.0 + map.StepSec);
            for (int i = 0; i < 4_000; i++)
            {
                int x = i * 37 % CloudMap.Size, y = i * 101 % CloudMap.Size;
                double east = map.To.CenterEastM + ((x + 0.5) / CloudMap.Size - 0.5) * map.ExtentM;
                double north = map.To.CenterNorthM + ((y + 0.5) / CloudMap.Size - 0.5) * map.ExtentM;
                int count = field.SampleColumn(east, north, map.To.TimeSec, column);
                int o = (y * CloudMap.Size + x) * 4;
                double drawn = System.Math.Max(
                    System.Math.Max((double)t0[o], (double)t1[o]), (double)t1[o + 3]);
                double depth = 0.0;
                foreach (CloudColumnLayer layer in column[..count])
                {
                    depth += layer.OpticalDepth;
                }

                // A rim at exactly this place may round to either side.
                // Where two layers of one deck touch, the map has a small gap on purpose.
                if (drawn < -0.002 && depth > 0.0)
                {
                    gaps++;
                }
                else if (System.Math.Abs(drawn) > 0.002)
                {
                    Assert.True(depth > 0.0 == drawn > 0.0, $"{drawn} drawn, optical depth {depth} in the field");
                }

                Assert.True((float)t0[o + 2] > (float)t0[o + 1] && (float)t1[o + 2] > (float)t1[o + 1]);
                _ = count > 0 ? cloudy++ : clear++;
            }
        }

        Assert.True(cloudy > 200 && clear > 200, $"cloudy {cloudy}, clear {clear}");
        Assert.True(gaps <= cloudy / 40, $"{gaps} gaps in {cloudy} cloudy places");
        (float lowest, float highest) = cache.Bounds();
        Assert.True(cache.HasClouds && lowest >= 0.0f && highest > lowest + 100.0f);
    }

    [Fact]
    public void Two_layers_of_one_deck_leave_no_cone_between_their_heights()
    {
        var preset = new WeatherPreset(
            "two", 6.0, 250.0, 1.0 / 7.0, 300.0, 0.0, 150.0, 0.0, 40.0, null, cloudLayers:
            [new CloudLayerSpec(300.0, 500.0, 0.45), new CloudLayerSpec(1_500.0, 2_300.0, 0.45)]);
        CloudMapCache cache = NewCache();
        Assert.True(cache.Update(preset, Seed, East0, North0, 0.0));
        ReadOnlySpan<Half> t0 = MemoryMarshal.Cast<byte, Half>(cache.Near!.Texels0);
        int clouds = 0;
        for (int y = 0; y < CloudMap.Size; y++)
        {
            for (int x = 1; x < CloudMap.Size; x++)
            {
                int o = (y * CloudMap.Size + x) * 4;
                double inside = (double)t0[o], left = (double)t0[o - 4];
                clouds += inside > 0.0 ? 1 : 0;
                // Noise in the shader may still draw cloud a little outside of the rim.
                if (inside > -CloudMap.RimReach && left > -CloudMap.RimReach)
                {
                    Assert.True(System.Math.Abs((double)t0[o + 1] - (double)t0[o - 3]) < 400.0, $"jump at {x},{y}");
                }
            }
        }

        Assert.InRange(clouds, 20_000, CloudMap.Size * CloudMap.Size - 20_000);
    }

    [Fact]
    public void Small_clouds_do_not_cut_off_the_heads_of_a_storm()
    {
        var preset = new WeatherPreset(
            "storm", 6.0, 250.0, 1.0 / 7.0, 300.0, 0.0, 150.0, 0.0, 40.0, null,
            cloudLayers: [new CloudLayerSpec(3_800.0, 4_400.0, 0.5)], thunderstormActivity: 1.0);
        CloudMapCache cache = NewCache();
        Assert.True(cache.Update(preset, Seed, East0, North0, 3_000.0));
        CloudMap map = cache.Near!;
        CloudFieldModel field = Field(preset, Seed);
        ReadOnlySpan<Half> t0 = MemoryMarshal.Cast<byte, Half>(map.Texels0);
        Span<CloudShape> shapes = stackalloc CloudShape[CloudFieldModel.MaxColumnLayers];
        int beside = 0, cut = 0;
        for (int i = 0; i < CloudMap.Size * CloudMap.Size; i++)
        {
            int count = field.SampleShapes(
                map.To.CenterEastM + ((i % CloudMap.Size + 0.5) / CloudMap.Size - 0.5) * map.ExtentM,
                map.To.CenterNorthM + ((i / CloudMap.Size + 0.5) / CloudMap.Size - 0.5) * map.ExtentM, map.To.TimeSec, shapes);
            foreach (CloudShape shape in shapes[..count])
            {
                // Just outside of the rim, where the noise of the shader still draws heads.
                if (shape.Slot == CloudFieldModel.StormSlot && shape.Inside is > -0.3 and < 0.0)
                {
                    beside++;
                    cut += (double)t0[i * 4] < shape.Inside - 0.05 ? 1 : 0;
                }
            }
        }

        output.WriteLine($"{cut} of {beside} places cut off");
        Assert.True(beside > 500);
        Assert.InRange(cut, 0, beside / 50);
    }

    [Fact]
    public void Time_steps_follow_each_other_without_a_jump()
    {
        CloudMapCache cache = NewCache();
        WeatherPreset preset = Shipped("breezy");
        cache.Update(preset, Seed, East0, North0, 3.0);
        Load(cache);
        CloudMap map = cache.Near!;
        Assert.Equal(1.0f, map.Blend(3.0));

        // While the next step is on its way, nothing changes.
        Assert.False(cache.Update(preset, Seed, East0, North0, 4.0));
        WaitForWorker(cache, map);
        Assert.False(map.Rotate(4.0));
        Load(map);
        Assert.False(map.Rotate(9.0)); // loaded, but its turn starts at 10 s
        Assert.True(map.Rotate(10.1));
        Assert.Equal(10.0, map.From.TimeSec);
        Assert.Equal(20.0, map.To.TimeSec);
        Assert.Equal(0.0f, map.Blend(10.1));
        Assert.InRange(map.Blend(15.05), 0.49f, 0.51f);
        Assert.Equal(1.0f, map.Blend(20.0));

        // Loaded late, at 24 s: the picture stays at the last step and then starts from it.
        Assert.False(cache.Update(preset, Seed, East0, North0, 11.0));
        WaitForWorker(cache, map);
        Assert.Equal(1.0f, map.Blend(24.0));
        int shown = map.To.Layer;
        Assert.DoesNotContain(map.UploadLayer, new[] { map.From.Layer, map.To.Layer });
        Load(map);
        Assert.True(map.Rotate(24.0));
        Assert.Equal(shown, map.From.Layer);
        Assert.Equal(0.0f, map.Blend(24.0));
        Assert.Equal(1.0f, map.Blend(30.0));
    }

    [Fact]
    public void Window_follows_the_aircraft_and_restarts_only_after_a_jump()
    {
        CloudMapCache cache = NewCache();
        WeatherPreset preset = Shipped("breezy");
        cache.Update(preset, Seed, East0, North0, 0.0);
        int restarts = cache.Generation;
        double time = 0.0;
        for (; time < 120.0; time += 5.0)
        {
            double east = East0 + 200.0 * time;
            Assert.False(cache.Update(preset, Seed, east, North0, time));
            foreach (CloudMap map in new[] { cache.Near!, cache.Far! })
            {
                Assert.True(SpinWait.SpinUntil(
                    () =>
                    {
                        lock (cache.Gate)
                        {
                            Load(map);
                            return time < map.To.TimeSec || map.Rotate(time);
                        }
                    },
                    TimeSpan.FromSeconds(30)));
                Assert.True(System.Math.Abs(map.To.CenterEastM - east) < 0.1 * map.ExtentM);
                Assert.Equal(0.0, map.To.CenterEastM % map.TexelM, 6);
            }
        }

        Assert.Equal(restarts, cache.Generation);
        Assert.True(cache.Update(preset, Seed, East0 + 150_000.0, North0, time));
        Assert.True(cache.Update(preset, Seed, East0 + 150_000.0, North0, time + 7_200.0));
        Assert.True(cache.Update(preset, Seed + 1, East0 + 150_000.0, North0, time + 7_200.0));
        Assert.Equal(restarts + 3, cache.Generation);
    }

    [Fact]
    public void Calm_weather_needs_no_map()
    {
        CloudMapCache cache = NewCache();
        cache.Update(Shipped("calm"), Seed, East0, North0, 0.0);
        Assert.Null(cache.Near);
        Assert.False(cache.HasClouds);
    }

    [Fact]
    public void Wind_direction_never_turns_the_long_way_between_two_neighbours()
    {
        CloudMapCache cache = NewCache();
        cache.Update(Shipped("06-normandy-overlord-front"), Seed, East0, North0, 0.0);
        ReadOnlySpan<Half> texels = MemoryMarshal.Cast<byte, Half>(cache.Far!.Regional);
        int jumps = 0;
        for (int i = 1; i < CloudMap.RegionalSize * CloudMap.RegionalSize; i++)
        {
            bool sameRow = i % CloudMap.RegionalSize > 0;
            jumps += sameRow && System.Math.Abs((double)texels[i * 4 + 3] - (double)texels[(i - 1) * 4 + 3]) > System.Math.PI + 0.01
                ? 1 : 0;
        }

        Assert.Equal(0, jumps);
    }

    [Fact]
    public void Detail_drifts_with_the_wind_and_ignores_a_new_render_origin()
    {
        CloudMapCache cache = NewCache();
        WeatherPreset preset = Shipped("breezy");
        cache.Update(preset, Seed, East0, North0, 0.0);
        for (int i = 1; i <= 60; i++)
        {
            cache.Update(preset, Seed, East0, North0, i);
        }

        CloudDrift drift = cache.Drift;
        double metres = System.Math.Sqrt(drift.LowEastM * drift.LowEastM + drift.LowNorthM * drift.LowNorthM);
        Assert.InRange(metres, 60.0, 60.0 * 40.0);

        const double Place = 21_000.0;
        const double Period = VolumetricCloudModel.WrapPeriodMeters;
        double before = Place - 16_000.0 + drift.RelativeTo(16_000.0, 0.0).LowEastM;
        double after = Place - 32_000.0 + drift.RelativeTo(32_000.0, 0.0).LowEastM;
        Assert.Equal(
            VolumetricCloudModel.WrapPeriod(before, Period), VolumetricCloudModel.WrapPeriod(after, Period), 6);
    }

    [Fact]
    public void Coarse_map_carries_extinction_depth_and_cell_size()
    {
        WeatherPreset preset = Shipped("06-normandy-overlord-front");
        CloudMapCache cache = NewCache();
        Assert.True(cache.Update(preset, Seed, East0, North0, 0.0));
        CloudMap far = cache.Far!;
        ReadOnlySpan<Half> texels = MemoryMarshal.Cast<byte, Half>(far.RegionalMatter.AsSpan());
        for (int i = 0; i < texels.Length; i += 4)
        {
            // Catalogue values: haze-thin to dense cloud per metre, optical depth, cells of 0.2 to 60 km.
            Assert.InRange((float)texels[i], 0.001f, 0.2f);
            Assert.InRange((float)texels[i + 1], 0.001f, 0.2f);
            Assert.InRange((float)texels[i + 2], 0.0f, 10.0f);
            Assert.InRange((float)texels[i + 3], 200.0f, 60_000.0f);
        }
    }

    [Fact]
    public void Shaders_use_the_same_numbers()
    {
        static double Constant(string file, string name) => double.Parse(
            Regex.Match(
                File.ReadAllText(Path.Combine(CloudSightTests.AssetDir("shaders"), file)),
                $@"const float {name} = ([0-9.]+);").Groups[1].Value,
            CultureInfo.InvariantCulture);

        const string Density = "volumetric_clouds_density.glslinc";
        Assert.Equal(CloudMapCache.NearExtentM, Constant(Density, "VC_NEAR_EXTENT_M"));
        Assert.Equal(CloudMapCache.FarExtentM, Constant(Density, "VC_FAR_EXTENT_M"));
        Assert.Equal(CloudFieldModel.HeapReach, Constant(Density, "VC_HEAP_REACH"));
        Assert.Equal(CloudFieldModel.TowerRim, Constant(Density, "VC_TOWER_RIM"));
        Assert.Equal(CloudFieldModel.TowerReach, Constant(Density, "VC_TOWER_REACH"));
        Assert.Equal(CloudFieldModel.TowerUnitM, Constant(Density, "VC_TOWER_UNIT_M"));
        Assert.Equal(CloudMap.RimReach, Constant(Density, "VC_RIM_REACH"));
        Assert.Equal(VolumetricCloudModel.ShadowNearExtentM, Constant(Density, "VC_SHADOW_NEAR_M"));
        Assert.Equal(VolumetricCloudModel.ShadowFarExtentM, Constant(Density, "VC_SHADOW_FAR_M"));
        Assert.Equal(VolumetricCloudModel.ShadowNearExtentM, Constant("cloud_shadow_map.gdshaderinc", "CLOUD_SHADOW_NEAR_M"));
        Assert.Equal(VolumetricCloudModel.ShadowFarExtentM, Constant("cloud_shadow_map.gdshaderinc", "CLOUD_SHADOW_FAR_M"));
        Assert.Equal(CloudMapCache.NearExtentM, Constant("cloud_shadow_map.gdshaderinc", "CLOUD_SKYLIGHT_EXTENT_M"));

        int skylightDim = int.Parse(
            Regex.Match(
                File.ReadAllText(Path.Combine(CloudSightTests.AssetDir("shaders"), "volumetric_clouds_shadow.glsl")),
                @"const int VC_SKYLIGHT_DIM = (\d+);").Groups[1].Value,
            CultureInfo.InvariantCulture);
        Assert.Equal(128, skylightDim);
    }

    [Fact]
    public void Silver_lining_dual_lobe_phase_peaks_near_sun_and_vanishes_wide_or_deep()
    {
        static double Hg(double cosTheta, double g)
        {
            double d = System.Math.Max(1.0 + g * g - 2.0 * g * cosTheta, 1e-4);
            return (1.0 - g * g) / (4.0 * System.Math.PI * d * System.Math.Sqrt(d));
        }

        static double SmoothStep(double e0, double e1, double x)
        {
            double t = System.Math.Clamp((x - e0) / (e1 - e0), 0.0, 1.0);
            return t * t * (3.0 - 2.0 * t);
        }

        static double SilverPhase(double cosTheta)
        {
            double cone = SmoothStep(0.76, 0.96, cosTheta);
            double silver = System.Math.Min(Hg(cosTheta, 0.91), 13.0) * cone;
            return System.Math.PI * 0.72 * silver;
        }

        static double SilverTerm(double cosTheta, double depthTo) =>
            SilverPhase(cosTheta) * System.Math.Exp(-depthTo * 1.12);

        // Zero beyond ~40 deg from the sun (preserving wide-angle Monte Carlo scattering parity).
        Assert.Equal(0.0, SilverPhase(-1.0));
        Assert.Equal(0.0, SilverPhase(0.0));
        Assert.Equal(0.0, SilverPhase(0.72));

        // Strong, finite, bounded forward peak at 0..8 deg for thin edges (depth_to <= 1.0),
        // dropping cleanly near zero inside opaque backlit cores (depth_to >= 6).
        double thin0 = SilverTerm(1.0, 0.35);
        double thin8 = SilverTerm(System.Math.Cos(8.0 * System.Math.PI / 180.0), 0.45);
        double thickCore = SilverTerm(1.0, 6.0);
        Assert.True(double.IsFinite(thin0) && thin0 is > 14.0 and < 26.0);
        Assert.True(double.IsFinite(thin8) && thin8 > 4.0);
        Assert.True(thickCore < 0.04, $"Opaque backlit cloud cores must stay deeply shaded, got {thickCore}");
    }

    [Fact]
    public void Octahedral_cloud_dome_mapping_round_trips_whole_sphere_and_wraps_border()
    {
        static (double X, double Y) Encode(double dx, double dy, double dz)
        {
            double sum = System.Math.Max(System.Math.Abs(dx) + System.Math.Abs(dy) + System.Math.Abs(dz), 1e-6);
            double nx = dx / sum, ny = dy / sum, nz = dz / sum;
            double ex = nx, ez = nz;
            if (ny < 0.0)
            {
                double ox = ex, oz = ez;
                ex = (1.0 - System.Math.Abs(oz)) * (ox >= 0.0 ? 1.0 : -1.0);
                ez = (1.0 - System.Math.Abs(ox)) * (oz >= 0.0 ? 1.0 : -1.0);
            }

            return (ex, ez);
        }

        static (double X, double Y, double Z) Decode(double ex, double ez)
        {
            if (System.Math.Abs(ex) > 1.0)
            {
                ex = System.Math.Sign(ex) * (2.0 - System.Math.Abs(ex));
                ez = -ez;
            }

            if (System.Math.Abs(ez) > 1.0)
            {
                ez = System.Math.Sign(ez) * (2.0 - System.Math.Abs(ez));
                ex = -ex;
            }

            double vx = ex, vy = 1.0 - System.Math.Abs(ex) - System.Math.Abs(ez), vz = ez;
            if (vy < 0.0)
            {
                double ox = vx, oz = vz;
                vx = (1.0 - System.Math.Abs(oz)) * (ox >= 0.0 ? 1.0 : -1.0);
                vz = (1.0 - System.Math.Abs(ox)) * (oz >= 0.0 ? 1.0 : -1.0);
            }

            double len = System.Math.Sqrt(vx * vx + vy * vy + vz * vz);
            return (vx / len, vy / len, vz / len);
        }

        // Round-trip directions across upper and lower hemispheres.
        foreach (double elDeg in new[] { -85.0, -30.0, -2.0, 0.0, 5.0, 35.0, 88.0 })
        {
            foreach (double azDeg in new[] { 0.0, 45.0, 127.0, 215.0, 310.0 })
            {
                double el = elDeg * System.Math.PI / 180.0;
                double az = azDeg * System.Math.PI / 180.0;
                double dx = System.Math.Cos(el) * System.Math.Cos(az);
                double dy = System.Math.Sin(el);
                double dz = System.Math.Cos(el) * System.Math.Sin(az);
                (double ex, double ez) = Encode(dx, dy, dz);
                Assert.InRange(ex, -1.0001, 1.0001);
                Assert.InRange(ez, -1.0001, 1.0001);
                (double rx, double ry, double rz) = Decode(ex, ez);
                double dot = dx * rx + dy * ry + dz * rz;
                Assert.True(dot > 0.999999, $"Round-trip error at az={azDeg}, el={elDeg}: dot={dot}");
            }
        }

        // Verify 1-texel border wrap continuity across octahedral edge x = +1.
        (double ax, double ay, double az0) = Decode(1.0 - 0.5 / 126.0, 0.35);
        (double bx, double by, double bz0) = Decode(1.0 + 0.5 / 126.0, 0.35);
        double seamDot = ax * bx + ay * by + az0 * bz0;
        Assert.True(seamDot > 0.999, $"Octahedral border wrap discontinuity: dot={seamDot}");
    }
}
