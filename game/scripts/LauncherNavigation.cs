using System.Collections.Generic;

namespace IronSkies.Game;

public enum LauncherScreen
{
    MainMenu,
    SinglePlayer,
    SinglePlayerWeather,
    SinglePlayerAircraft,
    Online,
    Missions,
    Settings,
    Keys,
    Hotas,
}

/// <summary>
/// The launcher history used for visible Back buttons and Escape navigation.
/// </summary>
public sealed class LauncherNavigation
{
    private readonly Stack<LauncherScreen> _history = new();

    public LauncherScreen Current { get; private set; } = LauncherScreen.MainMenu;

    public void Navigate(LauncherScreen target)
    {
        if (target == Current)
        {
            return;
        }

        _history.Push(Current);
        Current = target;
    }

    public bool Back()
    {
        if (_history.Count == 0)
        {
            return false;
        }

        Current = _history.Pop();
        return true;
    }

    public void Reset(LauncherScreen current = LauncherScreen.MainMenu)
    {
        _history.Clear();
        Current = current;
    }
}
