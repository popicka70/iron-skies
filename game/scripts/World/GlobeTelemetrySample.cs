using System.Collections.Generic;
using System.Text.Json;
using static IronSkies.Game.World.GlobeGeodesy;

namespace IronSkies.Game.World;

internal static class GlobeTelemetrySample
{
    internal static void AddTo(Dictionary<string, object> sample, GlobeFlight flight, long originEpoch)
    {
        sample["worldFrame"] = "WGS84/ECEF";
        sample["verticalDatum"] = "EGM2008";
        sample["geoidSha256"] = GlobeDatum.PayloadHash;
        sample["originEpoch"] = originEpoch;
        sample["latitudeDeg"] = flight.PositionMsl.Latitude / Degrees;
        sample["longitudeDeg"] = flight.PositionMsl.Longitude / Degrees;
        sample["altitudeMslM"] = flight.PositionMsl.Height;
        sample["trueHeadingDeg"] = (flight.TrueHeading / Degrees + 360) % 360;
    }

    internal static string Json(GlobeFlight flight, long tick, byte player, long originEpoch = 0)
    {
        var sample = new Dictionary<string, object> { ["tick"] = tick, ["player"] = player };
        AddTo(sample, flight, originEpoch);
        return JsonSerializer.Serialize(sample);
    }
}
