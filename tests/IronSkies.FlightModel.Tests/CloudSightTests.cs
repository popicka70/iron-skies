using IronSkies.FlightModel.Ai;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spec 0082 steps 2 and 12: no AI observer (fighter, gunner, optically aimed flak) sees through the
/// clouds of the shared field.
/// </summary>
public sealed class CloudSightTests
{
    private const double Dt = 1.0 / 240.0;

    // Theatre origin near Caen in the game's UTM grid.
    private static readonly TerrainOrigin Origin = new() { Easting = 700_000.0, Northing = 5_450_000.0 };

    private sealed class FixedSight(bool clear) : ILineOfSightQuery
    {
        public bool Clear = clear;
        public bool IsClear(Vec3 observerPosition, Vec3 displacement) => Clear;
    }

    internal static string AssetDir(params string[] parts)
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

    private static WeatherCloudLineOfSight NewSight(ulong seed = 77UL) => new(
        preset => new CloudFieldModel(preset, CloudFieldModelTests.Catalog, seed, CloudFieldModelTests.ToGeodetic),
        Origin.Easting, Origin.Northing);

    private static WeatherPreset Overcast() => new(
        "overcast-test", 8.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02,
        cloudLayers: [new CloudLayerSpec(1_500.0, 2_500.0, 1.0, detail: new CloudLayerDetail(CloudType.Stratocumulus))]);

    [Fact]
    public void WeatherCloudSight_IsTheOpticalDepthOfTheSharedField()
    {
        WeatherPreset front = LoadMonthly("06-normandy-overlord-front");
        var field = new CloudFieldModel(
            front, CloudFieldModelTests.Catalog, 77UL, CloudFieldModelTests.ToGeodetic);
        WeatherCloudLineOfSight asked = NewSight();
        asked.SetWeather(front, 600.2); // answered for the half second 600.0
        int hidden = 0;
        int clear = 0;
        for (int pass = 0; pass < 2; pass++)
        {
            for (int i = 0; i < 400; i++)
            {
                // Whole 50 m steps, so rounding changes nothing.
                var observer = new Vec3(-200_000.0 + i * 3_500.0, 30_000.0 - i * 150.0, 100.0);
                var line = new Vec3(2_000.0, -1_000.0, 7_000.0);
                Vec3 from = observer + new Vec3(Origin.Easting, Origin.Northing, 0.0);
                bool expected = field.OpticalDepth(from, from + line, 600.0)
                    + field.RainOpticalDepth(from, from + line, front, 600.0, 10.0) < WeatherCloudLineOfSight.HiddenOpticalDepth;
                Assert.Equal(expected, asked.IsClear(observer, line));
                _ = expected ? clear++ : hidden++;
            }
        }

        Assert.True(hidden > 0 && clear > 0, $"hidden {hidden}, clear {clear}");

        asked.SetWeather(null, 0.0);
        Assert.True(asked.IsClear(Vec3.Zero, new Vec3(0.0, 0.0, 9_000.0)));
    }

    [Fact]
    public void WeatherCloudSight_AnOvercastLayerHidesTheOtherSideAndLeavesNearTargetsVisible()
    {
        WeatherCloudLineOfSight sight = NewSight();
        sight.SetWeather(Overcast(), 0.0);
        var across = new Vec3(0.0, 2_000.0, 2_400.0);
        int inside = 0;
        for (int i = 0; i < 100; i++)
        {
            var place = new Vec3(i * 900.0, i * 400.0, 0.0);
            Assert.False(sight.IsClear(place + new Vec3(0.0, 0.0, 800.0), across));
            Assert.False(sight.IsClear(place + new Vec3(0.0, 0.0, 800.0) + across, -across));
            Assert.True(sight.IsClear(place + new Vec3(0.0, 0.0, 800.0), new Vec3(0.0, 9_000.0, 0.0)));
            Assert.True(sight.IsClear(place + new Vec3(0.0, 0.0, 3_200.0), new Vec3(0.0, 9_000.0, 0.0)));
            Assert.True(sight.IsClear(place + new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 50.0, 0.0)));
            inside += sight.IsClear(place + new Vec3(0.0, 0.0, 2_000.0), new Vec3(0.0, 1_000.0, 0.0)) ? 0 : 1;
        }

        Assert.True(inside > 95, $"hidden inside the layer at 1 km: {inside} of 100");
    }

    [Fact]
    public void PilotPerception_DoesNotSpotThroughAnOvercastLayer()
    {
        WeatherCloudLineOfSight sight = NewSight();
        sight.SetWeather(Overcast(), 0.0);
        var self = new AircraftState
        {
            Position = new Vec3(0.0, 0.0, 1_100.0),
            VelocityEnu = new Vec3(0.0, 120.0, 0.0),
            Orientation = Quat.FromHeading(0.0),
            MassKg = 3000.0,
            FuelKg = 300.0,
        };
        bool Spots(ILineOfSightQuery? los)
        {
            var pilot = new PilotPerception(seed: 5);
            for (int i = 0; i < 240 * 20; i++)
            {
                pilot.Update(self, 1.0, new Vec3(0.0, 1_500.0, 1_600.0), self.VelocityEnu, Dt, null, los);
                if (pilot.Current.Visible)
                {
                    return true;
                }
            }

            return false;
        }

        Assert.True(Spots(null));
        Assert.False(Spots(sight));
    }

    [Theory]
    [InlineData(3_000.0, 1_000.0, 25_000.0)] // rain
    [InlineData(0.0, 500.0, 8_000.0)] // snow hides much sooner
    public void WeatherCloudSight_RainAndSnowBelowTheCloudHideFarTargets(double freezingLevelM, double seenM, double hiddenM)
    {
        WeatherPreset Sky(double precipitation) => new(
            "rain-test", 3.0, 250.0, 0.143, 500.0, 0.2, 200.0, 0.02, freezingLevelMslM: freezingLevelM,
            precipitationIntensity: precipitation,
            cloudLayers: [new CloudLayerSpec(1_500.0, 4_500.0, 1.0, detail: new CloudLayerDetail(CloudType.Nimbostratus))]);

        WeatherCloudLineOfSight sight = NewSight();
        var eye = new Vec3(0.0, 0.0, 600.0);
        sight.SetWeather(Sky(0.5), 60.0);
        Assert.True(sight.IsClear(eye, new Vec3(seenM, 0.0, 0.0)));
        Assert.False(sight.IsClear(eye, new Vec3(hiddenM, 0.0, 0.0)));
        sight.SetWeather(Sky(0.0), 60.0);
        Assert.True(sight.IsClear(eye, new Vec3(hiddenM, 0.0, 0.0)));
    }

    [Fact]
    public void WeatherCloudSight_DoesNotAllocate()
    {
        var sight = NewSight();
        WeatherPreset front = LoadMonthly("06-normandy-overlord-front");
        int clear = 0;
        void Ask()
        {
            for (int i = 0; i < 500; i++)
            {
                sight.SetWeather(front, i * 0.1);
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
