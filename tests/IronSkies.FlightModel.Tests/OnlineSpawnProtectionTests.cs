using System;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Combat;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Online;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Tests;

public sealed class OnlineSpawnProtectionTests
{
    private static AirfieldCatalog LoadShippedAirfieldCatalog()
    {
        string path = Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");
        Assert.True(File.Exists(path), $"Expected test asset at {path}");
        return AirfieldCatalog.Load(File.ReadAllText(path));
    }

    private static OperationDefinition LoadShippedOperation(string id)
    {
        string path = Path.Combine(AppContext.BaseDirectory, "online_operations", $"{id}.json");
        Assert.True(File.Exists(path), $"Expected operation file at {path}");
        return OperationDefinition.Parse(File.ReadAllText(path));
    }

    private static WeatherLibrary LoadShippedWeatherLibrary()
    {
        string weatherDir = Path.Combine(AppContext.BaseDirectory, "weather");
        WeatherLoadResult loaded = WeatherPresetLoader.EnsureFallbackPreset(
            WeatherPresetLoader.LoadFromSources(new[]
            {
                WeatherPresetSource.FromFile(Path.Combine(weatherDir, "presets.json"), allowOverride: true),
                WeatherPresetSource.FromDirectory(Path.Combine(weatherDir, "presets"), allowOverride: true),
                WeatherPresetSource.FromDirectory(Path.Combine(weatherDir, "presets", "monthly"), allowOverride: true),
            }));
        return loaded.Library;
    }

    [Fact]
    public void FriendlyAirfieldProtection_SheltersGroundedAndDepartingPilots_NotAirborneCombat()
    {
        AirfieldCatalog catalog = LoadShippedAirfieldCatalog();
        OperationDefinition op = LoadShippedOperation("el-alamein-1942");
        var planeset = new CoalitionPlaneset(op);
        AirfieldSpec lg104 = catalog.FindById("airfield-el-alamein-lg104")!;
        AirfieldSpec elDaba = catalog.FindById("el-daba")!;
        int allies = op.FindCoalitionIndex("allies");
        int axis = op.FindCoalitionIndex("axis");

        // Parked on friendly airfield: protected.
        Assert.True(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, allies, lg104.Latitude, lg104.Longitude, aglMeters: 2.0, speedMs: 0.0));

        // Takeoff roll / low initial climbout within 4.5 km: protected.
        Assert.True(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, allies, lg104.Latitude + 0.01, lg104.Longitude, aglMeters: 80.0, speedMs: 65.0));

        // Climbing above 150 m AGL: no longer sheltered.
        Assert.False(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, allies, lg104.Latitude, lg104.Longitude, aglMeters: 180.0, speedMs: 70.0));

        // Fast low-level pass (>= 90 m/s): no longer sheltered.
        Assert.False(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, allies, lg104.Latitude, lg104.Longitude, aglMeters: 40.0, speedMs: 115.0));

        // Axis plane over Allied base: never sheltered.
        Assert.False(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, axis, lg104.Latitude, lg104.Longitude, aglMeters: 5.0, speedMs: 0.0));

        // Axis plane parked on Axis base: sheltered.
        Assert.True(OnlineSpawnProtection.IsProtectedOnFriendlyAirfield(
            op, planeset, catalog, axis, elDaba.Latitude, elDaba.Longitude, aglMeters: 2.0, speedMs: 0.0));
    }

    [Theory]
    [InlineData("el-alamein-1942", "allies", "el-daba-fuka", "el-daba")]
    [InlineData("el-alamein-1942", "axis", "el-alamein-line", "airfield-el-alamein-lg104")]
    [InlineData("normandy-breakout-1944", "allies", "caen-sector", "caen-carpiquet")]
    public void CapPatrolStandoff_PushesEnemyCapAwayFromForwardAirfields(
        string opId, string aiCoalitionId, string sectorId, string enemyAirfieldId)
    {
        AirfieldCatalog catalog = LoadShippedAirfieldCatalog();
        OperationDefinition op = LoadShippedOperation(opId);
        var planeset = new CoalitionPlaneset(op);
        int aiCol = op.FindCoalitionIndex(aiCoalitionId);
        int secIdx = op.FindSectorIndex(sectorId);
        Assert.True(secIdx >= 0);
        OperationSectorDef sector = op.Sectors[secIdx];
        AirfieldSpec enemyAf = catalog.FindById(enemyAirfieldId)!;

        double rawDist = SpawnSlotManager.HorizontalDistanceMeters(
            sector.Lat, sector.Lon, enemyAf.Latitude, enemyAf.Longitude);
        Assert.True(rawDist < OnlineSpawnProtection.CapEnemyAirfieldStandoffMeters,
            $"Expected raw sector distance ({rawDist:F0} m) < standoff.");

        bool adjusted = OnlineSpawnProtection.AdjustCapPatrolPointAwayFromEnemyAirfields(
            op, planeset, catalog, aiCol, sector.Lat, sector.Lon, out double safeLat, out double safeLon);

        Assert.True(adjusted);
        Assert.True(op.AoBounds.Contains(safeLat, safeLon));
        double safeDist = SpawnSlotManager.HorizontalDistanceMeters(
            safeLat, safeLon, enemyAf.Latitude, enemyAf.Longitude);
        Assert.True(safeDist >= OnlineSpawnProtection.CapEnemyAirfieldStandoffMeters - 50.0,
            $"Adjusted CAP patrol for {aiCoalitionId} in {opId} remained too close to {enemyAirfieldId}: {safeDist:F0} m");
    }

    [Fact]
    public void GroundedForAaa_ExcludesStationaryAircraftOnly()
    {
        Assert.True(OnlineSpawnProtection.IsGroundedForAaa(aglMeters: 2.0, speedMs: 0.0));
        Assert.True(OnlineSpawnProtection.IsGroundedForAaa(aglMeters: 10.0, speedMs: 12.0));
        Assert.False(OnlineSpawnProtection.IsGroundedForAaa(aglMeters: 25.0, speedMs: 5.0));
        Assert.False(OnlineSpawnProtection.IsGroundedForAaa(aglMeters: 5.0, speedMs: 40.0));
    }

    [Fact]
    public void DynamicSectorCapture_FlipsAaaBatteryFaction_AndUpdatesDirtyRevision()
    {
        AirfieldCatalog catalog = LoadShippedAirfieldCatalog();
        OperationDefinition op = LoadShippedOperation("normandy-breakout-1944");
        var director = new OnlineMissionDirector(op, catalog);

        // Before capture: caen-sector belongs to axis -> AAA site 1004 (caen-carpiquet-flak) is Axis.
        AaaFaction before = OnlineSpawnProtection.ResolveOnlineAaaSiteFaction(
            op, director.Sectors, director.Planeset, 1004, 49.1765, -0.4420, AaaFaction.Axis);
        Assert.Equal(AaaFaction.Axis, before);

        // Capture caen-sector for allies -> airfield & AAA site 1004 must flip to Allied.
        Assert.True(director.CaptureSector("caen-sector", "allies", out _));
        AaaFaction after = OnlineSpawnProtection.ResolveOnlineAaaSiteFaction(
            op, director.Sectors, director.Planeset, 1004, 49.1765, -0.4420, AaaFaction.Axis);
        Assert.Equal(AaaFaction.Allied, after);

        // Verify AaaBatteryModel.SetSiteFaction updates live faction, bumps revision, marks dirty,
        // and stops firing at newly-friendly Allied aircraft.
        var gun = new AaaEquipmentSpec
        {
            Id = "flak38-20mm",
            DisplayName = "2cm Flak 38",
            Category = AaaEquipmentCategory.LightGun,
            Faction = AaaFaction.Axis,
            MaxHp = 100.0,
            EngagementMinRangeM = 50.0,
            EngagementMaxRangeM = 2200.0,
            EngagementMinAltM = 0.0,
            EngagementMaxAltM = 2200.0,
            MuzzleVelocityMs = 900.0,
            FireRateRpm = 220.0,
            BurstRadiusLethalM = 4.0,
            BurstRadiusLightM = 8.0,
            DirectDamage = 0.25,
            TracksOptical = true,
        };
        var siteSpec = new AaaSiteSpec
        {
            Id = 1004,
            Slug = "caen-carpiquet-flak",
            Name = "Caen Flak",
            Theatre = "europe-1944",
            Faction = AaaFaction.Axis,
            Latitude = 49.1765,
            Longitude = -0.4420,
            ExactLocalEast = 0.0,
            ExactLocalNorth = 0.0,
            SectorId = "caen-sector",
            Units = new[]
            {
                new AaaSiteUnitPlacement { EquipmentId = "flak38-20mm" },
            },
        };
        var aaaCatalog = new AaaCatalog(new[] { gun }, new[] { siteSpec });
        var model = new AaaBatteryModel(new[] { siteSpec }, new[] { Vec3.Zero }, aaaCatalog);

        ushort rev0 = model.GetSiteRevision(0);
        Assert.Equal(AaaFaction.Axis, model.GetSiteFaction(0));
        Assert.False(model.SetSiteFaction(0, AaaFaction.Axis));
        Assert.True(model.SetSiteFaction(0, AaaFaction.Allied));
        Assert.Equal(AaaFaction.Allied, model.GetSiteFaction(0));
        Assert.Equal((ushort)(rev0 + 1), model.GetSiteRevision(0));
        Assert.True(model.IsSiteDirty(0));

        // After flipping to Allied, Allied aircraft right overhead must NOT draw fire.
        var alliedAircraft = new[]
        {
            new AaaAircraftTarget(1u, new Vec3(0.0, 400.0, 300.0), new Vec3(0.0, 80.0, 0.0), AaaFaction.Allied),
        };
        for (int step = 0; step < 20; step++)
        {
            model.Step(0.5, alliedAircraft, 35.0, null, Vec3.Zero);
        }
        Assert.Equal(0, model.FireEventCount);
    }

    [Fact]
    public void AllSixShippedOperations_RemainVfrFlyableAcrossThreeHourSemiDynamicEvolution()
    {
        AirfieldCatalog airfields = LoadShippedAirfieldCatalog();
        WeatherLibrary weatherLib = LoadShippedWeatherLibrary();
        string[] opIds =
        {
            "battle-of-britain-1940",
            "el-alamein-1942",
            "kursk-belgorod-1943",
            "normandy-breakout-1944",
            "ardennes-winter-1944",
            "defense-of-the-reich-1945",
        };
        double[] sampleTimesSec = { 0.0, 3600.0, 7200.0, 10800.0 };

        foreach (string opId in opIds)
        {
            OperationDefinition op = LoadShippedOperation(opId);
            Assert.True(weatherLib.TryResolve(op.Weather.Preset, out WeatherPreset basePreset),
                $"{opId}: unknown weather preset '{op.Weather.Preset}'");
            ulong seed = op.Weather.SemiDynamicSeed != 0UL ? op.Weather.SemiDynamicSeed : 1UL;
            var code = new PresetWeatherCode(basePreset.Name, seed, Constant: !op.Weather.Evolving);
            WeatherPreset generated = PresetWeatherGenerator.Generate(
                basePreset, code, op.UtcStartHour, op.AoBounds.CenterLat, op.AoBounds.CenterLon);

            foreach (OperationAirfieldDef afDef in op.Airfields)
            {
                AirfieldSpec spec = airfields.FindById(afDef.AirfieldId)!;
                foreach (double tSec in sampleTimesSec)
                {
                    WeatherSample s = generated.SampleAt(
                        spec.Latitude, spec.Longitude, 120.0, tSec, 50.0);

                    double visKm = s.VisibilityKm ?? RegionalWeatherMap.DefaultClearVisibilityKm;

                    Assert.True(visKm >= 10.0,
                        $"{opId} ({op.Weather.Preset}) at {afDef.AirfieldId} t={tSec:F0}s: low visibility {visKm:F1} km");
                    Assert.True(s.WindSpeedMs <= 14.0,
                        $"{opId} ({op.Weather.Preset}) at {afDef.AirfieldId} t={tSec:F0}s: excessive surface wind {s.WindSpeedMs:F1} m/s");
                    Assert.True(s.PrecipitationIntensity <= 0.45,
                        $"{opId} ({op.Weather.Preset}) at {afDef.AirfieldId} t={tSec:F0}s: heavy precipitation {s.PrecipitationIntensity:F2}");
                    Assert.True(s.ThunderstormActivity <= 0.25,
                        $"{opId} ({op.Weather.Preset}) at {afDef.AirfieldId} t={tSec:F0}s: thunderstorm {s.ThunderstormActivity:F2}");
                    if (s.LowCloud.Coverage >= 0.45)
                    {
                        Assert.True(s.LowCloud.BaseMslM >= 550.0,
                            $"{opId} ({op.Weather.Preset}) at {afDef.AirfieldId} t={tSec:F0}s: ground fog/low ceiling {s.LowCloud.BaseMslM:F0} m (cov {s.LowCloud.Coverage:F2})");
                    }
                }
            }
        }
    }
}
