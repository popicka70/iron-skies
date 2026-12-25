using System;
using System.IO;
using System.Linq;
using IronSkies.FlightModel.Aircraft;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;
using IronSkies.Game;
using IronSkies.Game.World;

namespace IronSkies.FlightModel.Tests;

public sealed class SingleMissionScenarioTests
{
    private static string AirfieldsJsonPath =>
        Path.Combine(AppContext.BaseDirectory, "airfields", "airfields.json");

    private static string StartLocationsJsonPath =>
        Path.Combine(AppContext.BaseDirectory, "starts", "start_locations.json");

    private static string AircraftRootDir =>
        Path.Combine(AppContext.BaseDirectory, "aircraft");

    [Fact]
    public void AllSevenScenariosAreDefinedWithDefaultFreeFlight()
    {
        Assert.Equal(7, SingleMissionScenarioModel.All.Length);
        Assert.Equal(SingleMissionScenarioId.FreeFlight, SingleMissionScenarioModel.Default.Id);
        Assert.Equal("free-flight", SingleMissionScenarioModel.Default.Key);
        Assert.Equal("", SingleMissionScenarioModel.Default.LaunchMission);

        string[] expectedKeys =
        {
            "free-flight",
            "takeoff",
            "approach",
            "bomber-intercept",
            "fighter-sweep",
            "duel",
            "strike",
        };
        Assert.Equal(expectedKeys, SingleMissionScenarioModel.All.Select(s => s.Key).ToArray());

        foreach (SingleMissionScenarioSpec spec in SingleMissionScenarioModel.All)
        {
            Assert.False(string.IsNullOrWhiteSpace(spec.DisplayName));
            Assert.False(string.IsNullOrWhiteSpace(spec.Summary));
            Assert.NotEmpty(spec.Alternatives);
            Assert.True(SingleMissionScenarioModel.TryParse(spec.Key, out SingleMissionScenarioSpec parsed));
            Assert.Equal(spec.Id, parsed.Id);
            Assert.Equal(spec.Id, SingleMissionScenarioModel.Get(spec.Id).Id);
        }
    }

    [Theory]
    [InlineData("free-flight", SingleMissionScenarioId.FreeFlight)]
    [InlineData("FREE-FLIGHT", SingleMissionScenarioId.FreeFlight)]
    [InlineData("takeoff", SingleMissionScenarioId.Takeoff)]
    [InlineData("take-off", SingleMissionScenarioId.Takeoff)]
    [InlineData("approach", SingleMissionScenarioId.Approach)]
    [InlineData("final-approach", SingleMissionScenarioId.Approach)]
    [InlineData("bomber-intercept", SingleMissionScenarioId.BomberIntercept)]
    [InlineData("fighter-sweep", SingleMissionScenarioId.FighterSweep)]
    [InlineData("duel", SingleMissionScenarioId.Duel)]
    [InlineData("strike", SingleMissionScenarioId.Strike)]
    public void ScenarioKeysAndAliasesParseCleanly(string input, SingleMissionScenarioId expected)
    {
        Assert.True(SingleMissionScenarioModel.TryParse(input, out SingleMissionScenarioSpec spec));
        Assert.Equal(expected, spec.Id);
        Assert.Equal(expected, SingleMissionScenarioModel.Resolve(input).Id);
    }

    [Fact]
    public void UnknownOrMissingScenarioFallsBackToFreeFlight()
    {
        Assert.False(SingleMissionScenarioModel.TryParse(null, out SingleMissionScenarioSpec emptySpec));
        Assert.Equal(SingleMissionScenarioId.FreeFlight, emptySpec.Id);

        Assert.False(SingleMissionScenarioModel.TryParse("nonexistent-mode", out SingleMissionScenarioSpec badSpec));
        Assert.Equal(SingleMissionScenarioId.FreeFlight, badSpec.Id);
        Assert.Equal(SingleMissionScenarioId.FreeFlight, SingleMissionScenarioModel.Resolve("nonexistent-mode").Id);

        Assert.Null(SingleMissionScenarioModel.ParseCliScenario(new[] { "--aircraft", "spitfire-mk9" }));
        Assert.Equal("approach", SingleMissionScenarioModel.ParseCliScenario(new[] { "--scenario", "approach" }));
        Assert.Equal("bomber-intercept", SingleMissionScenarioModel.ParseCliScenario(new[] { "--scenario=bomber-intercept" }));
    }

    [Fact]
    public void EveryCuratedAlternativeExistsInAirfieldsAndStartLocationCatalogs()
    {
        Assert.True(File.Exists(AirfieldsJsonPath), $"Missing {AirfieldsJsonPath}");
        Assert.True(File.Exists(StartLocationsJsonPath), $"Missing {StartLocationsJsonPath}");

        AirfieldCatalog airfieldCatalog = AirfieldCatalog.Load(File.ReadAllText(AirfieldsJsonPath));
        StartLocationEntry[] startEntries = StartLocationCatalog.Merge(
            StartLocationCatalog.FromAirfieldCatalog(airfieldCatalog),
            StartLocationCatalog.ParseFile(File.ReadAllText(StartLocationsJsonPath)));
        AirfieldPlacementSpec[] resolvedAirfields = airfieldCatalog.ResolveAll();

        Assert.True(airfieldCatalog.Specs.Count >= 950);

        foreach (SingleMissionScenarioSpec scenario in SingleMissionScenarioModel.All)
        {
            foreach (ScenarioAlternative alt in scenario.Alternatives)
            {
                AirfieldSpec? airfield = airfieldCatalog.FindById(alt.StartLocationId);
                Assert.True(
                    airfield is not null,
                    $"Scenario '{scenario.Key}' alternative '{alt.StartLocationId}' missing from airfields.json");

                StartLocationEntry? start = StartLocationCatalog.FindById(startEntries, alt.StartLocationId);
                Assert.True(
                    start is not null,
                    $"Scenario '{scenario.Key}' alternative '{alt.StartLocationId}' missing from start_locations.json");
                Assert.Equal(StartLocationKind.Airfield, start!.Kind);
                Assert.Equal(alt.RequiresGlobe, start.GlobeOnly);

                Assert.True(
                    SingleMissionScenarioModel.TryResolveApproachAirfield(
                        resolvedAirfields, alt.StartLocationId, 0.0, 0.0, out AirfieldPlacementSpec placement));
                Assert.Equal(alt.StartLocationId, placement.Id);
            }
        }
    }

    [Fact]
    public void ComputeApproachSpeedMsIsSafeAndAboveStallAcrossAll26Aircraft()
    {
        Assert.True(Directory.Exists(AircraftRootDir), $"Missing {AircraftRootDir}");
        string[] aircraftFiles = Directory.GetFiles(AircraftRootDir, "aircraft.json", SearchOption.AllDirectories)
            .OrderBy(p => p, StringComparer.Ordinal)
            .ToArray();
        Assert.Equal(47, aircraftFiles.Length);

        foreach (string file in aircraftFiles)
        {
            AircraftDefinition def = AircraftLoader.LoadFromDirectory(Path.GetDirectoryName(file)!);
            double stallMs = SingleMissionScenarioModel.ComputeFlappedStallSpeedMs(def);
            double approachMs = SingleMissionScenarioModel.ComputeApproachSpeedMs(def);

            Assert.True(double.IsFinite(stallMs) && stallMs > 14.0,
                $"{def.Id}: invalid stall speed {stallMs}");
            Assert.True(double.IsFinite(approachMs),
                $"{def.Id}: non-finite approach speed");
            double minApproach = def.VneIasMs < 80.0
                ? SingleMissionScenarioModel.MinLightAircraftApproachSpeedMs
                : SingleMissionScenarioModel.MinApproachSpeedMs;
            Assert.InRange(approachMs, minApproach, 76.0);
            Assert.True(approachMs > stallMs,
                $"{def.Id}: approach speed {approachMs:F2} must exceed flapped stall speed {stallMs:F2}");
            Assert.True(approachMs >= stallMs * 1.15,
                $"{def.Id}: approach speed {approachMs:F2} lacks safe margin above stall {stallMs:F2}");
        }
    }

    [Theory]
    [InlineData(0.0)]
    [InlineData(45.0)]
    [InlineData(90.0)]
    [InlineData(180.0)]
    [InlineData(270.0)]
    [InlineData(315.0)]
    public void ComputeFinalApproachSpawnAlignsHeadingDistanceAndElevationForAllBearings(double headingDeg)
    {
        const double thresholdEast = 12_345.0;
        const double thresholdNorth = -6_789.0;
        const double groundMeters = 84.5;
        const double approachSpeed = 52.0;

        double headingRad = headingDeg * DeterministicMath.DegToRad;
        FinalApproachSpawn spawn = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
            thresholdEast,
            thresholdNorth,
            headingRad,
            groundMeters,
            approachSpeed);

        double dx = thresholdEast - spawn.EastMeters;
        double dy = thresholdNorth - spawn.NorthMeters;
        double distance = System.Math.Sqrt(dx * dx + dy * dy);
        Assert.InRange(distance, 6499.9, 6500.1);
        Assert.Equal(groundMeters + 430.0, spawn.AltitudeMeters, precision: 6);
        Assert.Equal(1.0, spawn.GearDown, precision: 6);
        Assert.Equal(0.5, spawn.Flaps, precision: 6);

        // Verify AircraftState forward vector (+X body rotated into ENU) points straight at threshold.
        Quat orientation = Quat.FromHeading(spawn.HeadingRad);
        Vec3 forwardEnu = orientation.Rotate(Vec3.UnitX);
        Vec3 toThreshold = new Vec3(dx / distance, dy / distance, 0.0);
        double dot = forwardEnu.X * toThreshold.X + forwardEnu.Y * toThreshold.Y;
        Assert.True(dot > 0.9999,
            $"Heading {headingDeg}°: forward ({forwardEnu.X:F5},{forwardEnu.Y:F5}) vs toThreshold ({toThreshold.X:F5},{toThreshold.Y:F5}) dot={dot:F6}");
    }

    [Fact]
    public void ComputeFinalApproachSpawnWorksForEveryAirfieldInAirfieldsJson()
    {
        AirfieldCatalog catalog = AirfieldCatalog.Load(File.ReadAllText(AirfieldsJsonPath));
        AirfieldPlacementSpec[] resolved = catalog.ResolveAll();
        AircraftDefinition spitfire = AircraftLoader.LoadFromDirectory(
            Path.Combine(AircraftRootDir, "spitfire-mk9"));

        for (int i = 0; i < resolved.Length; i++)
        {
            FinalApproachSpawn spawn = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
                in resolved[i],
                groundHeightMeters: 50.0,
                spitfire);

            double dx = spawn.ThresholdEastMeters - spawn.EastMeters;
            double dy = spawn.ThresholdNorthMeters - spawn.NorthMeters;
            double distance = System.Math.Sqrt(dx * dx + dy * dy);
            Assert.InRange(distance, 6499.9, 6500.1);
            Assert.Equal(480.0, spawn.AltitudeMeters, precision: 6);

            Vec3 fwd = Quat.FromHeading(spawn.HeadingRad).Rotate(Vec3.UnitX);
            double dot = fwd.X * (dx / distance) + fwd.Y * (dy / distance);
            Assert.True(dot > 0.9999, $"Airfield '{resolved[i].Id}' dot={dot:F6}");
        }
    }

    [Fact]
    public void ApproachSpawnAndSpeedCalculationsAllocateZeroBytes()
    {
        AircraftDefinition spitfire = AircraftLoader.LoadFromDirectory(
            Path.Combine(AircraftRootDir, "spitfire-mk9"));
        AirfieldPlacementSpec airfield = AirfieldCatalog.DefaultNormandyPlacement;
        AirfieldPlacementSpec[] registered = { airfield };

        // Warm up JIT cleanly before AllocationProbe.
        double speedWarm = SingleMissionScenarioModel.ComputeApproachSpeedMs(spitfire);
        FinalApproachSpawn spawnWarm = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
            in airfield, 60.0, spitfire);
        SingleMissionScenarioModel.TryResolveApproachAirfield(registered, "airfield", 0.0, 0.0, out _);
        Assert.True(speedWarm > 40.0 && spawnWarm.AltitudeMeters > 200.0);

        double sink = 0.0;
        long allocated = AllocationProbe.MinAllocatedBytes(() =>
        {
            double v = SingleMissionScenarioModel.ComputeApproachSpeedMs(spitfire);
            SingleMissionScenarioModel.TryResolveApproachAirfield(
                registered, "airfield", 700.0, 5420.0, out AirfieldPlacementSpec resolved);
            FinalApproachSpawn spawn = SingleMissionScenarioModel.ComputeFinalApproachSpawn(
                in resolved, 60.0, spitfire);
            sink += v + spawn.EastMeters + spawn.NorthMeters + spawn.AltitudeMeters;
        });

        Assert.Equal(0L, allocated);
        Assert.True(double.IsFinite(sink));
    }
}
