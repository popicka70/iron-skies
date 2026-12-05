using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class LauncherCommandLineTests
{
    [Theory]
    [InlineData("--formation-test")]
    [InlineData("--gunner-test")]
    [InlineData("--perf-box")]
    [InlineData("--structures-test")]
    [InlineData("--forests-test")]
    [InlineData("--trim-test")]
    [InlineData("--warmup-test")]
    [InlineData("--record")]
    [InlineData("--replay")]
    [InlineData("--menu-shot")]
    [InlineData("--start-location")]
    [InlineData("--spawn-east")]
    [InlineData("--spawn-north")]
    [InlineData("--quit-after")]
    public void HeadlessModesRouteToMainScene(string mode)
    {
        string[] arguments = mode is "--structures-test" or "--record" or "--replay"
            or "--menu-shot" or "--start-location" or "--spawn-east" or "--spawn-north"
            or "--quit-after"
            ? new[] { mode, "path" }
            : new[] { mode };

        Assert.True(LauncherCommandLine.StartsMainScene(arguments), mode);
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
