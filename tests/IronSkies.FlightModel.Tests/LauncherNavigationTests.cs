using IronSkies.Game;

namespace IronSkies.FlightModel.Tests;

public sealed class LauncherNavigationTests
{
    [Fact]
    public void RootScreensReturnToMainMenu()
    {
        foreach (LauncherScreen screen in new[]
                 {
                     LauncherScreen.SinglePlayer,
                     LauncherScreen.Online,
                     LauncherScreen.Missions,
                     LauncherScreen.Settings,
                 })
        {
            var navigation = new LauncherNavigation();
            navigation.Navigate(screen);
            Assert.True(navigation.Back());
            Assert.Equal(LauncherScreen.MainMenu, navigation.Current);
            Assert.False(navigation.Back());
        }
    }

    [Fact]
    public void SettingsChildrenReturnToSettings()
    {
        foreach (LauncherScreen screen in new[]
                 {
                     LauncherScreen.Keys,
                     LauncherScreen.Hotas,
                 })
        {
            var navigation = new LauncherNavigation();
            navigation.Navigate(LauncherScreen.Settings);
            navigation.Navigate(screen);
            Assert.True(navigation.Back());
            Assert.Equal(LauncherScreen.Settings, navigation.Current);
            Assert.True(navigation.Back());
            Assert.Equal(LauncherScreen.MainMenu, navigation.Current);
        }
    }

    [Fact]
    public void SinglePlayerSettingsReturnToSinglePlayerSetup()
    {
        var navigation = new LauncherNavigation();
        navigation.Navigate(LauncherScreen.SinglePlayer);
        navigation.Navigate(LauncherScreen.Settings);
        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.SinglePlayer, navigation.Current);
    }

    [Fact]
    public void SinglePlayerNestedDialogsReturnToSinglePlayerSetup()
    {
        foreach (LauncherScreen child in new[]
                 {
                     LauncherScreen.SinglePlayerWeather,
                     LauncherScreen.SinglePlayerAircraft,
                 })
        {
            var navigation = new LauncherNavigation();
            navigation.Navigate(LauncherScreen.SinglePlayer);
            navigation.Navigate(child);
            Assert.Equal(child, navigation.Current);
            Assert.True(navigation.Back());
            Assert.Equal(LauncherScreen.SinglePlayer, navigation.Current);
            Assert.True(navigation.Back());
            Assert.Equal(LauncherScreen.MainMenu, navigation.Current);
            Assert.False(navigation.Back());
        }
    }

    [Fact]
    public void SinglePlayerNestedRoundTripsPreserveHistory()
    {
        var navigation = new LauncherNavigation();
        navigation.Navigate(LauncherScreen.SinglePlayer);
        navigation.Navigate(LauncherScreen.SinglePlayerAircraft);
        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.SinglePlayer, navigation.Current);

        navigation.Navigate(LauncherScreen.SinglePlayerWeather);
        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.SinglePlayer, navigation.Current);

        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.MainMenu, navigation.Current);
    }

    [Fact]
    public void OnlineSettingsReturnToOnlineDialog()
    {
        var navigation = new LauncherNavigation();
        navigation.Navigate(LauncherScreen.Online);
        navigation.Navigate(LauncherScreen.Settings);
        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.Online, navigation.Current);
        Assert.True(navigation.Back());
        Assert.Equal(LauncherScreen.MainMenu, navigation.Current);
    }
}
