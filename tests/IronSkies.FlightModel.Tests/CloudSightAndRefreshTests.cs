using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0082 steps 1 and 2: the drawn clouds follow simulation time, and no AI observer (fighter,
/// gunner, optically aimed flak) sees through cloud.
/// </summary>
public sealed class CloudSightAndRefreshTests
{
    private const double Dt = 1.0 / 240.0;

    // Theatre origin near Caen in the game's UTM grid.
    private static readonly TerrainOrigin Origin = new() { Easting = 700_000.0, Northing = 5_450_000.0 };

    private sealed class FixedSight(bool clear) : ILineOfSightQuery
    {
        public bool Clear = clear;
        public bool IsClear(Vec3 observerPosition, Vec3 displacement) => Clear;
    }

    private static string AssetDir(params string[] parts)
    {
        string? dir = AppContext.BaseDirectory;
        while (dir is not null && !Directory.Exists(Path.Combine(dir, "game", "assets")))
        {
            dir = Path.GetDirectoryName(dir);
        }

        Assert.NotNull(dir);
        return Path.Combine([dir!, "game", "assets", .. parts]);
    }

    private static WeatherPreset LoadMonthly(string name)
    {
        string path = Path.Combine(AssetDir("weather", "presets", "monthly"), name + ".json");
        WeatherLoadResult result = WeatherPresetLoader.LoadFromSources(
            [WeatherPresetSource.FromFile(path, allowOverride: true)]);
        return result.Library.Resolve(name);
    }

    private static void ToGeodetic(double east, double north, out double lat, out double lon)
    {
        GlobeGeodesy.Geodetic geo = GlobeGeodesy.Unproject(Origin.Easting + east, Origin.Northing + north);
        lat = geo.Latitude / GlobeGeodesy.Degrees;
        lon = geo.Longitude / GlobeGeodesy.Degrees;
    }

    private static VolumetricCloudWeatherField NewField() =>
        new(message => throw new InvalidOperationException(message));

    [Fact]
    public void DrawnClouds_FollowSimulationTimeWithoutResettingTheImageHistory()
    {
        const double twoHours = 7_200.0;
        WeatherPreset preset = LoadMonthly("06-normandy-overlord-front");
        VolumetricCloudWeatherField field = NewField();
        Assert.True(field.EnsureUpdated(preset, Origin, 0.0, 0.0, 0.0));
        byte[] atStart = (byte[])field.Tex0Bytes.Clone();
        field.ClearDirty();

        // Below the refresh interval nothing happens.
        Assert.False(field.EnsureUpdated(preset, Origin, 0.0, 0.0, 10.0));
        Assert.False(field.IsDirty);

        // Two hours later a worker rebuilds the map; "false" means the image history stays valid.
        Assert.True(SpinWait.SpinUntil(
            () =>
            {
                Assert.False(field.EnsureUpdated(preset, Origin, 0.0, 0.0, twoHours));
                return field.IsDirty;
            },
            TimeSpan.FromSeconds(30)));

        VolumetricCloudWeatherField fresh = NewField();
        fresh.EnsureUpdated(preset, Origin, 0.0, 0.0, twoHours);
        Assert.NotEqual(atStart, field.Tex0Bytes);
        Assert.Equal(fresh.Tex0Bytes, field.Tex0Bytes);
        Assert.Equal(fresh.Tex1Bytes, field.Tex1Bytes);
        Assert.Equal(fresh.Tex2Bytes, field.Tex2Bytes);

        // Clouds and rain come from the same weather again: compare with the map used for rain and wind.
        double worst = 0.0;
        for (double east = -60_000.0; east <= 60_000.0; east += 20_000.0)
        {
            for (double north = -60_000.0; north <= 60_000.0; north += 20_000.0)
            {
                Assert.True(field.SampleAt(east, north, out CloudLayerSpec low, out _, out _, out _));
                ToGeodetic(east, north, out double lat, out double lon);
                WeatherSample sample = preset.SampleAt(lat, lon, 1_500.0, twoHours);
                worst = System.Math.Max(worst, System.Math.Abs(low.Coverage - sample.LowCloud.Coverage));
            }
        }

        Assert.True(worst < 0.03, $"worst low cloud difference {worst:F3}");
    }

    [Fact]
    public void DrawnClouds_WindowFollowsTheCameraFromAWorker()
    {
        WeatherPreset preset = LoadMonthly("06-normandy-overlord-front");
        VolumetricCloudWeatherField field = NewField();
        field.EnsureUpdated(preset, Origin, 0.0, 0.0, 0.0);
        field.ClearDirty();

        // The call that notices the move only starts the work: window and data stay as they were.
        Assert.False(field.EnsureUpdated(preset, Origin, 60_000.0, 0.0, 1.0));
        Assert.Equal(0.0, field.CenterEastM);
        Assert.True(SpinWait.SpinUntil(
            () => field.EnsureUpdated(preset, Origin, 60_000.0, 0.0, 1.0), TimeSpan.FromSeconds(30)));
        Assert.Equal(60_000.0, field.CenterEastM);
        Assert.True(field.IsDirty);

        VolumetricCloudWeatherField fresh = NewField();
        fresh.EnsureUpdated(preset, Origin, 60_000.0, 0.0, 1.0);
        Assert.Equal(fresh.Tex0Bytes, field.Tex0Bytes);

        // A jump out of the window cannot wait: the map is rebuilt at once.
        Assert.True(field.EnsureUpdated(preset, Origin, 400_000.0, 0.0, 2.0));
        Assert.Equal(400_000.0, field.CenterEastM);
    }

    [Fact]
    public void WeatherCloudSight_MatchesTheWeatherMapAndDoesNotDependOnEarlierQuestions()
    {
        WeatherPreset front = LoadMonthly("06-normandy-overlord-front");
        var asked = new WeatherCloudLineOfSight(ToGeodetic);
        asked.SetWeather(front, 600.0);
        int hidden = 0;
        int clear = 0;
        for (int pass = 0; pass < 2; pass++)
        {
            for (int i = 0; i < 400; i++)
            {
                var observer = new Vec3(-200_000.0 + i * 3_500.0, 30_000.0 - i * 170.0, 100.0);
                var line = new Vec3(2_000.0, -1_000.0, 7_000.0);
                var single = new WeatherCloudLineOfSight(ToGeodetic);
                single.SetWeather(front, 600.0);
                bool isClear = asked.IsClear(observer, line);
                Assert.Equal(single.IsClear(observer, line), isClear);
                _ = isClear ? clear++ : hidden++;
            }
        }

        Assert.True(hidden > 0 && clear > 0, $"hidden {hidden}, clear {clear}");

        asked.SetWeather(null, 0.0);
        Assert.True(asked.IsClear(Vec3.Zero, new Vec3(0.0, 0.0, 9_000.0)));
    }

    [Fact]
    public void WeatherCloudSight_DoesNotAllocate()
    {
        var sight = new WeatherCloudLineOfSight(ToGeodetic);
        WeatherPreset front = LoadMonthly("06-normandy-overlord-front");
        int clear = 0;
        void Ask()
        {
            for (int i = 0; i < 500; i++)
            {
                sight.SetWeather(front, i);
                clear += sight.IsClear(new Vec3(i * 700.0, 0.0, 50.0), new Vec3(0.0, 900.0, 5_000.0)) ? 1 : 0;
            }
        }

        Ask();
        long before = GC.GetAllocatedBytesForCurrentThread();
        Ask();
        Assert.Equal(0, GC.GetAllocatedBytesForCurrentThread() - before);
    }

    [Fact]
    public void Gunner_NeitherAimsNorFiresAtATargetHiddenByCloud()
    {
        var mount = new GunMountDefinition
        {
            Name = "test",
            PivotBody = Vec3.Zero,
            Gun = new WeaponDefinition
            {
                Name = ".50 M2", MuzzleVelocityMs = 800.0, RoundsPerMinute = 800, Ammo = 500,
                Damage = 4.0, ProjectileMassKg = 0.046,
            },
            GunCount = 1,
            AzimuthMinDeg = -30, AzimuthMaxDeg = 30, ElevationMinDeg = -30, ElevationMaxDeg = 30,
            TraverseRateDegPerSec = 90.0, ElevationRateDegPerSec = 90.0, Powered = true,
            CrewStationBody = Vec3.Zero,
            Source = "unit test",
        };
        var gunner = new GunnerSystem([mount], 12345);
        gunner.AddTarget(new DamageTarget
        {
            Position = new Vec3(400.0, 0.0, 0.0), Radius = 5.0, MaxHealth = 1e6, Health = 1e6,
        });
        var sight = new FixedSight(clear: false);

        void Run(double seconds)
        {
            for (int i = 0; i < (int)(seconds / Dt); i++)
            {
                gunner.SetCloudSight(sight, new Vec3(0.0, 0.0, 2_000.0));
                gunner.Step(Quat.Identity, Vec3.Zero, Vec3.Zero, FlatGround.Instance, Dt);
            }
        }

        Run(5.0);
        Assert.Equal(500, gunner.MountAmmo(0));
        Assert.Equal(-1, gunner.MountTargetIndex(0));

        sight.Clear = true;
        Run(5.0);
        int left = gunner.MountAmmo(0);
        Assert.True(left < 500, "the gunner fires once the target is visible");

        sight.Clear = false;
        Run(5.0);
        Assert.Equal(left, gunner.MountAmmo(0));
        Assert.Equal(-1, gunner.MountTargetIndex(0));
    }

    [Theory]
    [InlineData("flak-38-20mm", 1_200.0, 600.0, false)] // aimed by eye: silent, even with radar on the site
    [InlineData("flak-88-36", 3_500.0, 4_500.0, true)]  // follows the radar through cloud
    public void Flak_LightGunsStopBehindCloudAndRadarGuidedGunsContinue(
        string gun, double east, double height, bool firesThroughCloud)
    {
        AaaCatalog catalog = AaaCatalog.LoadFromDirectory(AssetDir("combat"));
        var site = new AaaSiteSpec
        {
            Id = 700, Slug = "cloud-site", Name = "Cloud Site", Theatre = "test",
            Faction = AaaFaction.Axis, SectorId = "test",
            Units =
            [
                new AaaSiteUnitPlacement { EquipmentId = "wurzburg", OffsetEastM = 0, OffsetNorthM = 0 },
                new AaaSiteUnitPlacement { EquipmentId = gun, OffsetEastM = 20, OffsetNorthM = 0 },
            ],
        };

        int Shots(bool clear)
        {
            var model = new AaaBatteryModel([site], [Vec3.Zero], catalog, seed: 7UL);
            Span<AaaFireRecord> fires = stackalloc AaaFireRecord[AaaBatteryModel.MaxFireEvents];
            AaaAircraftTarget[] targets =
                [new(1u, new Vec3(east, 0.0, height), new Vec3(-20.0, 0.0, 0.0), AaaFaction.Allied)];
            var sight = new FixedSight(clear);
            int shots = 0;
            for (int i = 0; i < 40; i++)
            {
                model.Step(0.5, targets, 30.0, sight, Vec3.Zero);
                shots += model.DrainFireEvents(fires);
            }

            return shots;
        }

        Assert.True(Shots(clear: true) > 0);
        Assert.Equal(firesThroughCloud, Shots(clear: false) > 0);
    }
}
