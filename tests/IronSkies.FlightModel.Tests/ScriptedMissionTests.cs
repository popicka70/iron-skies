using System;
using System.Collections.Generic;
using System.IO;
using IronSkies.FlightModel.Atmosphere;
using IronSkies.FlightModel.Mission;

namespace IronSkies.FlightModel.Tests;

public sealed class ScriptedMissionTests
{
    private static string MissionsDir => Path.Combine(AppContext.BaseDirectory, "missions");
    private static string AircraftDir => Path.Combine(AppContext.BaseDirectory, "aircraft");
    private static string WeatherDir => Path.Combine(AppContext.BaseDirectory, "weather");

    private static HashSet<string> DiscoverValidAircraftIds()
    {
        var ids = new HashSet<string>(StringComparer.Ordinal);
        foreach (string dir in Directory.GetDirectories(AircraftDir))
        {
            if (File.Exists(Path.Combine(dir, "aircraft.json")))
            {
                ids.Add(Path.GetFileName(dir));
            }
        }

        return ids;
    }

    private static HashSet<string> DiscoverValidWeatherIds()
    {
        var sources = new List<WeatherPresetSource>();
        string manifest = Path.Combine(WeatherDir, "presets.json");
        if (File.Exists(manifest))
        {
            sources.Add(WeatherPresetSource.FromFile(manifest, allowOverride: true));
        }

        string presetsDir = Path.Combine(WeatherDir, "presets");
        if (Directory.Exists(presetsDir))
        {
            sources.Add(WeatherPresetSource.FromDirectory(presetsDir, allowOverride: true));
        }

        WeatherLoadResult loaded = WeatherPresetLoader.LoadFromSources(
            sources, WeatherPresetLoader.CreateFallbackCalmPreset());
        var ids = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < loaded.Library.Presets.Count; i++)
        {
            ids.Add(loaded.Library.Presets[i].Name);
        }

        return ids;
    }

    [Fact]
    public void AllHistoricalMissionsLoadAndValidateAgainstRealAssets()
    {
        HashSet<string> aircraftIds = DiscoverValidAircraftIds();
        HashSet<string> weatherIds = DiscoverValidWeatherIds();

        ScriptedMissionDefinition[] missions = ScriptedMissionCatalog.LoadFromDirectory(
            MissionsDir, aircraftIds, weatherIds);

        Assert.Equal(14, missions.Length);
        Assert.Equal("01-normandy-patrol", missions[0].Id);
        Assert.Equal("10-rhine-interception", missions[9].Id);
        Assert.Equal("11-cherbourg-ammo-depot", missions[10].Id);
        Assert.Equal("12-normandy-fuel-train", missions[11].Id);
        Assert.Equal("13-gelsenkirchen-refinery-raid", missions[12].Id);
        Assert.Equal("14-channel-torpedo-strike", missions[13].Id);

        Assert.Equal("ammo_depot", missions[10].StrategicTargetKind);
        Assert.Equal(2002, missions[10].StrategicFacilityId);
        Assert.Equal("fuel_train", missions[11].StrategicTargetKind);
        Assert.Equal("oil_refinery", missions[12].StrategicTargetKind);
        Assert.Equal(2004, missions[12].StrategicFacilityId);

        for (int i = 0; i < missions.Length; i++)
        {
            MissionValidationResult validation = ScriptedMissionCatalog.Validate(
                missions[i], aircraftIds, weatherIds);
            Assert.True(validation.IsValid, string.Join("; ", validation.Errors));
        }
    }

    [Fact]
    public void ValidateRejectsUnknownStrategicTargetKind()
    {
        ScriptedMissionDefinition bad = new()
        {
            Id = "bad-strategic-kind",
            Title = "Bad Strategic Kind",
            Theatre = "normandy-1944",
            Aircraft = "spitfire-mk9",
            Weather = "clear-summer",
            SpawnLat = 49.25,
            SpawnLon = -0.35,
            AltitudeM = 1200.0,
            HeadingDeg = 90.0,
            Briefing = "Test.",
            StrategicTargetKind = "nuclear_silo",
            Objectives = new List<ScriptedObjectiveKind> { ScriptedObjectiveKind.StrikeDump },
        };

        MissionValidationResult result = ScriptedMissionCatalog.Validate(bad);
        Assert.False(result.IsValid);
        Assert.Contains(result.Errors, e => e.Contains("strategic_target_kind", StringComparison.Ordinal));
    }

    [Fact]
    public void ValidateRejectsNonFiniteCoordinatesAndInvalidReferences()
    {
        var validAircraft = new HashSet<string>(StringComparer.Ordinal) { "spitfire-mk9" };
        var validWeather = new HashSet<string>(StringComparer.Ordinal) { "clear-summer" };

        ScriptedMissionDefinition bad = new()
        {
            Id = "../escape",
            Title = "",
            Theatre = "pacific-1944",
            Aircraft = "unknown-plane",
            Weather = "unknown-weather",
            SpawnLat = double.NaN,
            SpawnLon = double.PositiveInfinity,
            AltitudeM = -50.0,
            HeadingDeg = 720.0,
            Bandits = 12,
            Escorts = 8,
            TimeLimitS = -10.0,
            Briefing = "",
            Objectives = new List<ScriptedObjectiveKind>(),
        };

        MissionValidationResult result = ScriptedMissionCatalog.Validate(
            bad, validAircraft, validWeather);

        Assert.False(result.IsValid);
        Assert.True(result.Errors.Count >= 10);
    }

    [Fact]
    public void ClampBoundsCountsAndNormalizesHeading()
    {
        ScriptedMissionDefinition raw = new()
        {
            Id = "  custom-test  ",
            Title = "  Custom Sortie  ",
            Theatre = "normandy-1944",
            Aircraft = "spitfire-mk9",
            Weather = "clear-summer",
            SpawnLat = 49.25,
            SpawnLon = -0.35,
            AltitudeM = 50000.0,
            HeadingDeg = -45.0,
            Bandits = 99,
            Escorts = -3,
            BomberCount = 40,
            StrikeTargets = 25,
            TimeLimitS = -5.0,
            Briefing = "Test briefing.",
            Objectives = new List<ScriptedObjectiveKind> { ScriptedObjectiveKind.AirCombat },
        };

        ScriptedMissionDefinition clamped = ScriptedMissionCatalog.Clamp(raw);

        Assert.Equal("custom-test", clamped.Id);
        Assert.Equal("Custom Sortie", clamped.Title);
        Assert.Equal(ScriptedMissionCatalog.MaxBandits, clamped.Bandits);
        Assert.Equal(0, clamped.Escorts);
        Assert.Equal(ScriptedMissionCatalog.MaxBombers, clamped.BomberCount);
        Assert.Equal(ScriptedMissionCatalog.MaxStrikeTargets, clamped.StrikeTargets);
        Assert.Equal(ScriptedMissionCatalog.MaxAltitudeMeters, clamped.AltitudeM);
        Assert.Equal(315.0, clamped.HeadingDeg, 1e-9);
        Assert.Equal(0.0, clamped.TimeLimitS, 1e-9);
        Assert.True(ScriptedMissionCatalog.Validate(clamped).IsValid);
    }

    [Fact]
    public void CustomMissionJsonRoundTripsDeterministically()
    {
        ScriptedMissionDefinition original = new()
        {
            Id = "custom-caen-sweep",
            Title = "Custom Caen Sweep",
            Theatre = "normandy-1944",
            Aircraft = "p51d-25",
            Weather = "breezy",
            SpawnLat = 49.268483,
            SpawnLon = -0.357798,
            AltitudeM = 1800.0,
            HeadingDeg = 90.0,
            Bandits = 4,
            Escorts = 2,
            BomberCount = 3,
            StrikeTargets = 2,
            TimeLimitS = 1000.0,
            Briefing = "User-authored combined arms sortie over Normandy.",
            Objectives = new List<ScriptedObjectiveKind>
            {
                ScriptedObjectiveKind.InterceptBombers,
                ScriptedObjectiveKind.AirCombat,
                ScriptedObjectiveKind.StrikeDump,
                ScriptedObjectiveKind.ReturnToBase,
            },
        };

        string json1 = ScriptedMissionCatalog.Serialize(original);
        ScriptedMissionDefinition parsed = ScriptedMissionCatalog.Parse(json1);
        string json2 = ScriptedMissionCatalog.Serialize(parsed);

        Assert.Equal(json1, json2);
        Assert.Equal(original.Id, parsed.Id);
        Assert.Equal(original.Objectives, parsed.Objectives);
        Assert.Equal(original.SpawnLat, parsed.SpawnLat, 1e-9);
        Assert.Equal(original.SpawnLon, parsed.SpawnLon, 1e-9);
        Assert.True(ScriptedMissionCatalog.Validate(parsed).IsValid);
    }

    [Fact]
    public void CampaignProgressModelTransitionsAndNeverRegressesBestRecords()
    {
        ScriptedMissionDefinition mission = new()
        {
            Id = "01-normandy-patrol",
            Title = "Normandy Dawn Patrol",
            Theatre = "normandy-1944",
            Aircraft = "spitfire-mk9",
            Weather = "clear-summer",
            SpawnLat = 49.268483,
            SpawnLon = -0.357798,
            AltitudeM = 1200.0,
            HeadingDeg = 350.0,
            Bandits = 2,
            Escorts = 1,
            TimeLimitS = 900.0,
            Briefing = "Patrol",
            Objectives = new List<ScriptedObjectiveKind>
            {
                ScriptedObjectiveKind.AirCombat,
                ScriptedObjectiveKind.ReturnToBase,
            },
        };

        var campaign = new CampaignProgressModel();
        CampaignAttemptOutcome failed = campaign.RecordAttempt(
            mission, completed: false, elapsedSeconds: 180.0, playerHealthFraction: 0.0,
            banditsDown: 1, bombersDown: 0, targetsDestroyed: 0);

        Assert.False(failed.Completed);
        Assert.Equal(CampaignGrade.F, failed.Grade);
        Assert.False(campaign.IsCompleted(mission.Id));

        CampaignAttemptOutcome slowWin = campaign.RecordAttempt(
            mission, completed: true, elapsedSeconds: 700.0, playerHealthFraction: 0.60,
            banditsDown: 2, bombersDown: 0, targetsDestroyed: 0);
        Assert.True(slowWin.Completed);
        Assert.True(campaign.IsCompleted(mission.Id));
        Assert.True(campaign.TryGetRecord(mission.Id, out MissionCompletionRecord rec1));
        Assert.Equal(700.0, rec1.BestTimeSeconds, 1e-9);
        Assert.Equal(2, rec1.Attempts);
        Assert.Equal(1, rec1.Completions);

        CampaignAttemptOutcome fastWin = campaign.RecordAttempt(
            mission, completed: true, elapsedSeconds: 220.0, playerHealthFraction: 0.96,
            banditsDown: 2, bombersDown: 0, targetsDestroyed: 0);
        Assert.Equal(CampaignGrade.S, fastWin.Grade);
        Assert.True(campaign.TryGetRecord(mission.Id, out MissionCompletionRecord rec2));
        Assert.Equal(220.0, rec2.BestTimeSeconds, 1e-9);
        Assert.Equal(CampaignGrade.S, rec2.BestGrade);
        Assert.Equal(fastWin.Score, rec2.BestScore);

        // Subsequent failure must not erase completion or best time/score/grade.
        campaign.RecordAttempt(
            mission, completed: false, elapsedSeconds: 95.0, playerHealthFraction: 0.0,
            banditsDown: 0, bombersDown: 0, targetsDestroyed: 0);
        Assert.True(campaign.TryGetRecord(mission.Id, out MissionCompletionRecord rec3));
        Assert.True(rec3.Completed);
        Assert.Equal(220.0, rec3.BestTimeSeconds, 1e-9);
        Assert.Equal(CampaignGrade.S, rec3.BestGrade);
        Assert.Equal(fastWin.Score, rec3.BestScore);
        Assert.Equal(4, rec3.Attempts);
        Assert.Equal(2, rec3.Completions);

        string json1 = campaign.ToJson();
        CampaignProgressModel roundTripped = CampaignProgressModel.FromJson(json1);
        Assert.Equal(json1, roundTripped.ToJson());
    }

    [Fact]
    public void PerTickMissionSessionUpdateDoesNotAllocate()
    {
        ScriptedMissionDefinition mission = new()
        {
            Id = "alloc-test",
            Title = "Allocation Probe",
            Theatre = "normandy-1944",
            Aircraft = "spitfire-mk9",
            Weather = "clear-summer",
            SpawnLat = 49.268483,
            SpawnLon = -0.357798,
            AltitudeM = 1200.0,
            HeadingDeg = 0.0,
            Bandits = 3,
            Escorts = 2,
            BomberCount = 2,
            StrikeTargets = 2,
            TimeLimitS = 900.0,
            Briefing = "Zero-allocation update verification.",
            Objectives = new List<ScriptedObjectiveKind>
            {
                ScriptedObjectiveKind.AirCombat,
                ScriptedObjectiveKind.InterceptBombers,
                ScriptedObjectiveKind.StrikeDump,
                ScriptedObjectiveKind.ReturnToBase,
            },
        };

        var session = new ScriptedMissionSession(mission);
        session.Update(1.0 / 240.0, 1, 1, 1, false, false);

        long allocated = AllocationProbe.MinAllocatedBytes(
            beforeAttempt: () => session = new ScriptedMissionSession(mission),
            body: () =>
            {
                for (int i = 0; i < 1000; i++)
                {
                    session.Update(1.0 / 240.0, 2, 1, 2, false, false);
                }
            });

        Assert.Equal(0L, allocated);
    }
}
