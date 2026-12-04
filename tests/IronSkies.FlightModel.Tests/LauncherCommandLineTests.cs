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
    [InlineData("--warmup-test")]
    [InlineData("--record")]
    [InlineData("--replay")]
    [InlineData("--menu-shot")]
    public void HeadlessModesRouteToMainScene(string mode)
    {
        string[] arguments = mode is "--structures-test" or "--record" or "--replay" or "--menu-shot"
            ? new[] { mode, "path" }
            : new[] { mode };

        Assert.True(LauncherCommandLine.StartsMainScene(arguments), mode);
    }

    [Fact]
    public void UiOnlyArgumentsStayInLauncher()
    {
        Assert.False(LauncherCommandLine.StartsMainScene(
            new[] { "--open-settings", "--launcher-shot", "ui.png" }));
    }
}
