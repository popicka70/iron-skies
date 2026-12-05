using System.Collections.Generic;

namespace IronSkies.Game;

public static class LauncherCommandLine
{
    private static readonly HashSet<string> MainSceneFlags = new()
    {
        "--air-start",
        "--autofire",
        "--bomber-test",
        "--bombers",
        "--damage-test",
        "--duel",
        "--formation-test",
        "--forests-test",
        "--gunner-no-visuals",
        "--gunner-test",
        "--hunt",
        "--hunt-test",
        "--mission-test",
        "--perf-box",
        "--strike",
        "--strike-test",
        "--takeoff-test",
        "--trim-test",
        "--warmup-test",
    };

    private static readonly HashSet<string> MainSceneOptions = new()
    {
        "--aircraft",
        "--formation",
        "--forests-test",
        "--gunner-shots",
        "--loadout",
        "--menu-shot",
        "--quit-after",
        "--record",
        "--replay",
        "--screenshot",
        "--spawn-east",
        "--spawn-north",
        "--start-location",
        "--strike-shots",
        "--structures-test",
        "--theatre",
    };

    public static bool StartsMainScene(IReadOnlyList<string> arguments)
    {
        for (int i = 0; i < arguments.Count; i++)
        {
            string argument = arguments[i];
            if (MainSceneFlags.Contains(argument)
                || MainSceneOptions.Contains(argument)
                    && i + 1 < arguments.Count)
            {
                return true;
            }
        }

        return false;
    }
}
