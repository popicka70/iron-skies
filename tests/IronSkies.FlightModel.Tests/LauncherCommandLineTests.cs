using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class LauncherCommandLineTests
{
    [Theory]
    [InlineData("--formation-test")]
    [InlineData("--benchmark")]
    [InlineData("--gunner-test")]
    [InlineData("--perf-box")]
    [InlineData("--structures-test")]
    [InlineData("--forests-test")]
    [InlineData("--map-editor")]
    [InlineData("--map-editor-smoke")]
    [InlineData("--editor-deltas")]
    [InlineData("--trim-test")]
    [InlineData("--warmup-test")]
    [InlineData("--record")]
    [InlineData("--replay")]
    [InlineData("--menu-shot")]
    [InlineData("--start-location")]
    [InlineData("--spawn-east")]
    [InlineData("--spawn-north")]
    [InlineData("--spawn-lat")]
    [InlineData("--spawn-lon")]
    [InlineData("--quit-after")]
    [InlineData("--scenario")]
    public void HeadlessModesRouteToMainScene(string mode)
    {
        string[] arguments = mode is "--structures-test" or "--record" or "--replay"
            or "--menu-shot" or "--start-location" or "--spawn-east" or "--spawn-north"
            or "--spawn-lat" or "--spawn-lon"
            or "--quit-after" or "--editor-deltas" or "--scenario"
            ? new[] { mode, "path" }
            : new[] { mode };

        Assert.True(LauncherCommandLine.StartsMainScene(arguments), mode);
    }

    [Theory]
    [InlineData("45.46", "9.19", true)]
    [InlineData("45.46", null, false)]
    [InlineData("45,46", "9.19", false)]
    [InlineData("91", "9.19", false)]
    [InlineData("45.46", "NaN", false)]
    public void GeodeticSpawnRequiresPairedInvariantCoordinates(string latitude, string? longitude, bool valid)
    {
        Assert.Equal(valid, LauncherCommandLine.TryGeodeticCoordinates(latitude, longitude, out _, out _));
    }

    [Fact]
    public void StartLocationAloneRoutesToMainScene()
    {
        // Regression: --start-location alone used to stay in the launcher UI, so the
        // command-line start was silently ignored in exported builds.
        Assert.True(LauncherCommandLine.StartsMainScene(
            new[] { "--start-location", "capital-london" }));
    }

    [Fact]
    public void UiOnlyArgumentsStayInLauncher()
    {
        Assert.False(LauncherCommandLine.StartsMainScene(
            new[] { "--open-settings", "--launcher-shot", "ui.png" }));
    }
}
