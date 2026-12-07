using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

/// <summary>
/// Spawn precedence: --spawn-* &gt; --start-location (command line) &gt; launcher
/// selection &gt; saved default; and the theatre rules that make a capital/mountain
/// start apply (raised default theatre) or drop loudly (explicit --theatre).
/// </summary>
public sealed class StartLocationResolverTests
{
    [Fact]
    public void CommandLineStartLocationBeatsLauncherAndSaved()
    {
        StartLocationResolver.StartSelection selection =
            StartLocationResolver.SelectStartId(
                "capital-paris", "capital-london", "capital-berlin", "airfield");

        Assert.Equal("capital-paris", selection.Id);
        Assert.Equal(StartLocationResolver.Source.CommandLine, selection.Source);
    }

    [Fact]
    public void LauncherSelectionBeatsSavedDefault()
    {
        StartLocationResolver.StartSelection selection =
            StartLocationResolver.SelectStartId(
                null, "capital-london", "capital-berlin", "airfield");

        Assert.Equal("capital-london", selection.Id);
        Assert.Equal(StartLocationResolver.Source.Launcher, selection.Source);
    }

    [Fact]
    public void SavedDefaultBeatsFallback()
    {
        StartLocationResolver.StartSelection selection =
            StartLocationResolver.SelectStartId(
                null, null, "capital-berlin", "airfield");

        Assert.Equal("capital-berlin", selection.Id);
        Assert.Equal(StartLocationResolver.Source.Saved, selection.Source);
    }

    [Fact]
    public void EmptyRequestsFallThroughToFallback()
    {
        StartLocationResolver.StartSelection selection =
            StartLocationResolver.SelectStartId("  ", "", null, "airfield");

        Assert.Equal("airfield", selection.Id);
        Assert.Equal(StartLocationResolver.Source.Fallback, selection.Source);
    }

    [Fact]
    public void ExplicitSpawnBeatsStartLocation()
    {
        StartLocationResolver.CoordinateSelection spawn =
            StartLocationResolver.SelectCoordinates(
                spawnSet: true, spawnEast: 1234.0, spawnNorth: 5678.0,
                startApplicable: true, startEast: 7810.0, startNorth: 248922.0,
                fallbackEast: 700.0, fallbackNorth: 5420.0);

        Assert.Equal(1234.0, spawn.East);
        Assert.Equal(5678.0, spawn.North);
        Assert.Equal(
            StartLocationResolver.CoordinateSource.Spawn, spawn.Source);
    }

    [Fact]
    public void ApplicableStartBeatsSortieFallback()
    {
        StartLocationResolver.CoordinateSelection spawn =
            StartLocationResolver.SelectCoordinates(
                spawnSet: false, spawnEast: 0.0, spawnNorth: 0.0,
                startApplicable: true, startEast: 7810.0, startNorth: 248922.0,
                fallbackEast: 700.0, fallbackNorth: 5420.0);

        Assert.Equal(7810.0, spawn.East);
        Assert.Equal(248922.0, spawn.North);
        Assert.Equal(
            StartLocationResolver.CoordinateSource.StartLocation, spawn.Source);
    }

    [Fact]
    public void InapplicableStartFallsBackToSortieCoordinates()
    {
        StartLocationResolver.CoordinateSelection spawn =
            StartLocationResolver.SelectCoordinates(
                spawnSet: false, spawnEast: 0.0, spawnNorth: 0.0,
                startApplicable: false, startEast: 7810.0, startNorth: 248922.0,
                fallbackEast: 700.0, fallbackNorth: 5420.0);

        Assert.Equal(700.0, spawn.East);
        Assert.Equal(5420.0, spawn.North);
        Assert.Equal(
            StartLocationResolver.CoordinateSource.Fallback, spawn.Source);
    }

    [Fact]
    public void CapitalStartRaisesDefaultTheatreToEurope()
    {
        StartLocationResolver.TheatreSelection theatre =
            StartLocationResolver.SelectTheatre(
                commandLineTheatre: null,
                defaultTheatre: "normandy-1944",
                startRequiresEurope: true,
                europeTheatre: "europe-1944");

        Assert.Equal("europe-1944", theatre.Theatre);
        Assert.False(theatre.StartDropped);
        Assert.NotNull(theatre.Note);
    }

    [Fact]
    public void DefaultTheatreAlreadyEuropeIsUnchanged()
    {
        StartLocationResolver.TheatreSelection theatre =
            StartLocationResolver.SelectTheatre(
                commandLineTheatre: null,
                defaultTheatre: "europe-1944",
                startRequiresEurope: true,
                europeTheatre: "europe-1944");

        Assert.Equal("europe-1944", theatre.Theatre);
        Assert.False(theatre.StartDropped);
        Assert.Null(theatre.Note);
    }

    [Fact]
    public void ExplicitTheatreWinsAndDropsTheStart()
    {
        StartLocationResolver.TheatreSelection theatre =
            StartLocationResolver.SelectTheatre(
                commandLineTheatre: "normandy-1944",
                defaultTheatre: "europe-1944",
                startRequiresEurope: true,
                europeTheatre: "europe-1944");

        Assert.Equal("normandy-1944", theatre.Theatre);
        Assert.True(theatre.StartDropped);
        Assert.NotNull(theatre.Note);
    }

    [Fact]
    public void AirfieldStartNeverRaisesTheatre()
    {
        StartLocationResolver.TheatreSelection theatre =
            StartLocationResolver.SelectTheatre(
                commandLineTheatre: null,
                defaultTheatre: "normandy-1944",
                startRequiresEurope: false,
                europeTheatre: "europe-1944");

        Assert.Equal("normandy-1944", theatre.Theatre);
        Assert.False(theatre.StartDropped);
        Assert.Null(theatre.Note);
    }

    [Fact]
    public void ExplicitTheatreIsUsedWhenNoStartRequiresEurope()
    {
        StartLocationResolver.TheatreSelection theatre =
            StartLocationResolver.SelectTheatre(
                commandLineTheatre: "france-northwest-1944",
                defaultTheatre: "normandy-1944",
                startRequiresEurope: false,
                europeTheatre: "europe-1944");

        Assert.Equal("france-northwest-1944", theatre.Theatre);
        Assert.False(theatre.StartDropped);
        Assert.Null(theatre.Note);
    }

    [Fact]
    public void GlobeOnlyStartAutomaticallyEnablesGlobeMode()
    {
        StartLocationResolver.GlobeSelection globe =
            StartLocationResolver.SelectGlobeMode(
                commandLineGlobe: false,
                launcherGlobe: false,
                replayHasGlobe: false,
                startIsGlobeOnly: true,
                startDropped: false);

        Assert.True(globe.Globe);
        Assert.True(globe.AutoEnabled);
        Assert.NotNull(globe.Note);
    }

    [Fact]
    public void DroppedGlobeOnlyStartDoesNotEnableGlobeMode()
    {
        StartLocationResolver.GlobeSelection globe =
            StartLocationResolver.SelectGlobeMode(
                commandLineGlobe: false,
                launcherGlobe: false,
                replayHasGlobe: false,
                startIsGlobeOnly: true,
                startDropped: true);

        Assert.False(globe.Globe);
        Assert.False(globe.AutoEnabled);
        Assert.Null(globe.Note);
    }

    [Fact]
    public void ExplicitGlobeFlagOrLauncherGlobeEnablesGlobeWithoutAutoNote()
    {
        StartLocationResolver.GlobeSelection cli =
            StartLocationResolver.SelectGlobeMode(
                commandLineGlobe: true,
                launcherGlobe: false,
                replayHasGlobe: false,
                startIsGlobeOnly: false,
                startDropped: false);
        Assert.True(cli.Globe);
        Assert.False(cli.AutoEnabled);

        StartLocationResolver.GlobeSelection launcher =
            StartLocationResolver.SelectGlobeMode(
                commandLineGlobe: false,
                launcherGlobe: true,
                replayHasGlobe: false,
                startIsGlobeOnly: false,
                startDropped: false);
        Assert.True(launcher.Globe);
        Assert.False(launcher.AutoEnabled);
    }
}