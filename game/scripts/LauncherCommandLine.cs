using System.Collections.Generic;
using System.Globalization;

namespace IronSkies.Game;

public static class LauncherCommandLine
{
    private static readonly HashSet<string> MainSceneFlags = new()
    {
        "--ai-tactical",
        "--air-start",
        "--autofire",
        "--benchmark",
        "--bomber-test",
        "--bombers",
        "--classic-ai",
        "--damage-test",
        "--duel",
        "--formation-test",
        "--forests-test",
        "--gunner-no-visuals",
        "--gunner-test",
        "--globe",
        "--globe-formation-replay-hash",
        "--globe-formation-route-test",
        "--hunt",
        "--hunt-test",
        "--learned-ai",
        "--map-editor",
        "--map-editor-showcase",
        "--map-editor-smoke",
        "--mission-test",
        "--perf-box",
        "--player-learned-ai",
        "--spawn-lat",
        "--spawn-lon",
        "--strike",
        "--strike-test",
        "--takeoff-test",
        "--trim-test",
        "--warmup-test",
    };

    private static readonly HashSet<string> MainSceneOptions = new()
    {
        "--aircraft",
        "--ai-personality",
        "--ai-skill",
        "--editor-deltas",
        "--formation",
        "--forests-test",
        "--gunner-shots",
        "--learned-ai-policy",
        "--loadout",
        "--menu-shot",
        "--mission-date",
        "--mission-id",
        "--player-ai-personality",
        "--quit-after",
        "--record",
        "--replay",
        "--scenario",
        "--screenshot",
        "--spawn-east",
        "--spawn-north",
        "--start-location",
        "--strike-shots",
        "--structures-test",
        "--theatre",
    };

    internal static bool TryGeodeticCoordinates(string? lat, string? lon,
        out double latitude, out double longitude)
    {
        longitude = 0;
        return double.TryParse(lat, NumberStyles.Float, CultureInfo.InvariantCulture, out latitude)
            && latitude is >= -90 and <= 90
            && double.TryParse(lon, NumberStyles.Float, CultureInfo.InvariantCulture, out longitude)
            && longitude is >= -180 and <= 180;
    }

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
