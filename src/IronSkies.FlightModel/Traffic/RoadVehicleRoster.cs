using IronSkies.FlightModel.Vehicles;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>
/// Deterministic, zero-allocation road convoy and parked-hub archetype selection
/// across Axis, Western Allies, Soviet, and Neutral zones with <see cref="MissionDate"/> filtering.
/// </summary>
public static class RoadVehicleRoster
{
    public static string PickRoadArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        bool civilianSingle,
        int slotInConvoy,
        int variant)
    {
        if (civilianSingle)
        {
            return PickActive(
                catalog, date,
                "civ_sedan_1939",
                faction == TrafficFaction.Axis ? "kubelwagen_82" : "willys_mb");
        }

        if (faction == TrafficFaction.Axis)
        {
            int v = ((variant % 6) + 6) % 6;
            return (slotInConvoy, v) switch
            {
                (0, 0) => PickActive(catalog, date, "kubelwagen_82", "opel_blitz_36"),
                (0, 1) => PickActive(catalog, date, "sdkfz_222", "sdkfz_251", "opel_blitz_36"),
                (0, 2) => PickActive(catalog, date, "panzer_iv_h", "sdkfz_222", "opel_blitz_36"),
                (0, 3) => PickActive(catalog, date, "sdkfz_234", "sdkfz_222", "kubelwagen_82", "opel_blitz_36"),
                (0, 4) => PickActive(catalog, date, "tiger_i", "panzer_iv_h", "sdkfz_222", "opel_blitz_36"),
                (0, _) => PickActive(catalog, date, "sdkfz_251", "sdkfz_222", "opel_blitz_36"),
                (1, 0 or 3) => PickActive(catalog, date, "opel_blitz_36", "opel_blitz_flatbed"),
                (1, 1 or 4) => PickActive(catalog, date, "opel_blitz_flatbed", "opel_blitz_36"),
                (1, 2) => PickActive(catalog, date, "opel_blitz_tanker", "opel_blitz_36"),
                (1, _) => PickActive(catalog, date, "sdkfz_7", "opel_blitz_flatbed", "opel_blitz_36"),
                (2, 0 or 2 or 4) => PickActive(catalog, date, "opel_blitz_36", "opel_blitz_flatbed"),
                (2, _) => PickActive(catalog, date, "opel_blitz_flatbed", "opel_blitz_tanker", "opel_blitz_36"),
                (3, 0 or 3) => PickActive(catalog, date, "opel_blitz_tanker", "opel_blitz_36"),
                (3, 1 or 4) => PickActive(catalog, date, "sdkfz_222", "sdkfz_251", "opel_blitz_36"),
                (3, _) => PickActive(catalog, date, "sdkfz_251", "opel_blitz_flatbed", "opel_blitz_36"),
                (4, 0 or 2 or 4) => PickActive(catalog, date, "opel_blitz_flatbed", "sdkfz_7", "opel_blitz_36"),
                (4, _) => PickActive(catalog, date, "opel_blitz_36", "sdkfz_7"),
                (5, _) => PickActive(catalog, date, "wirbelwind", "sdkfz_251", "opel_blitz_36"),
                _ => PickActive(catalog, date, "opel_blitz_36", "opel_blitz_flatbed", "civ_sedan_1939"),
            };
        }

        if (faction == TrafficFaction.Neutral)
        {
            return PickActive(catalog, date, "civ_sedan_1939", "cckw_353", "opel_blitz_36");
        }

        if (faction == TrafficFaction.Soviet)
        {
            int v = ((variant % 4) + 4) % 4;
            return (slotInConvoy, v) switch
            {
                (0, 0) => PickActive(catalog, date, "willys_mb", "cckw_353", "civ_sedan_1939"),
                (0, 1 or 2) => PickActive(catalog, date, "kv1_e", "m3_halftrack", "cckw_353", "civ_sedan_1939"),
                (0, _) => PickActive(catalog, date, "m3_halftrack", "kv1_e", "cckw_353", "civ_sedan_1939"),
                (1, 0 or 2) => PickActive(catalog, date, "cckw_353", "civ_sedan_1939"),
                (1, 1) => PickActive(catalog, date, "bedford_bowser", "cckw_353", "civ_sedan_1939"),
                (1, _) => PickActive(catalog, date, "kv1_e", "m3_halftrack", "cckw_353", "civ_sedan_1939"),
                (2, _) => PickActive(catalog, date, "cckw_353", "bedford_bowser", "civ_sedan_1939"),
                (3, 0 or 2) => PickActive(catalog, date, "bedford_bowser", "cckw_353", "civ_sedan_1939"),
                (3, _) => PickActive(catalog, date, "kv1_e", "m3_halftrack", "cckw_353", "civ_sedan_1939"),
                (4, _) => PickActive(catalog, date, "cckw_353", "willys_mb", "civ_sedan_1939"),
                (5, _) => PickActive(catalog, date, "m16_mgmc", "m3_halftrack", "cckw_353", "civ_sedan_1939"),
                _ => PickActive(catalog, date, "cckw_353", "civ_sedan_1939"),
            };
        }

        int wv = ((variant % 4) + 4) % 4;
        return (slotInConvoy, wv) switch
        {
            (0, 0) => PickActive(catalog, date, "willys_mb", "cckw_353"),
            (0, 1) => PickActive(catalog, date, "m3_halftrack", "cckw_353"),
            (0, 2) => PickActive(catalog, date, "sherman_m4", "m3_halftrack", "cckw_353"),
            (0, _) => PickActive(catalog, date, "willys_mb", "m3_halftrack", "cckw_353"),
            (1, 0) => PickActive(catalog, date, "cckw_353"),
            (1, 1) => PickActive(catalog, date, "bedford_bowser", "cckw_353"),
            (1, 2) => PickActive(catalog, date, "m3_halftrack", "cckw_353"),
            (2, _) => PickActive(catalog, date, "cckw_353", "bedford_bowser"),
            (3, 0 or 2) => PickActive(catalog, date, "bedford_bowser", "cckw_353"),
            (3, _) => PickActive(catalog, date, "m3_halftrack", "cckw_353"),
            (4, _) => PickActive(catalog, date, "cckw_353", "willys_mb"),
            (5, _) => PickActive(catalog, date, "m16_mgmc", "m3_halftrack", "cckw_353"),
            _ => PickActive(catalog, date, "cckw_353", "civ_sedan_1939"),
        };
    }

    public static string PickParkedArchetype(
        GroundVehicleCatalog catalog,
        TrafficFaction faction,
        MissionDate date,
        TrafficHubKind kind,
        int slot)
    {
        if (faction == TrafficFaction.Neutral)
        {
            return PickActive(catalog, date, "civ_sedan_1939", "cckw_353", "opel_blitz_36");
        }

        bool isAxis = faction == TrafficFaction.Axis;
        bool isSoviet = faction == TrafficFaction.Soviet;
        int s = ((slot % 4) + 4) % 4;

        if (kind == TrafficHubKind.Airfield)
        {
            return s switch
            {
                0 => PickActive(catalog, date, isAxis ? "opel_blitz_tanker" : "bedford_bowser", isAxis ? "opel_blitz_36" : "cckw_353"),
                1 => PickActive(catalog, date, isAxis ? "opel_blitz_flatbed" : "cckw_353", isAxis ? "opel_blitz_36" : "cckw_353"),
                2 => PickActive(catalog, date, isAxis ? "sdkfz_222" : "willys_mb", isAxis ? "kubelwagen_82" : "cckw_353", isAxis ? "opel_blitz_36" : "cckw_353"),
                _ => PickActive(catalog, date, isAxis ? "wirbelwind" : "m16_mgmc", isAxis ? "sdkfz_251" : "m3_halftrack", isAxis ? "opel_blitz_36" : "cckw_353"),
            };
        }

        if (kind is TrafficHubKind.Station or TrafficHubKind.Port or TrafficHubKind.Depot)
        {
            int d = ((slot % 3) + 3) % 3;
            if (isAxis)
            {
                return d switch
                {
                    0 => PickActive(catalog, date, "opel_blitz_flatbed", "opel_blitz_36"),
                    1 => PickActive(catalog, date, "opel_blitz_tanker", "opel_blitz_36"),
                    _ => PickActive(catalog, date, "sdkfz_7", "sdkfz_222", "opel_blitz_36"),
                };
            }

            if (isSoviet)
            {
                return d switch
                {
                    0 => PickActive(catalog, date, "cckw_353"),
                    1 => PickActive(catalog, date, "kv1_e", "bedford_bowser", "cckw_353"),
                    _ => PickActive(catalog, date, "bedford_bowser", "m3_halftrack", "cckw_353"),
                };
            }

            return d switch
            {
                0 => PickActive(catalog, date, "cckw_353"),
                1 => PickActive(catalog, date, "bedford_bowser", "cckw_353"),
                _ => PickActive(catalog, date, "m3_halftrack", "cckw_353"),
            };
        }

        if ((slot & 1) == 0)
        {
            return PickActive(catalog, date, "civ_sedan_1939", isAxis ? "kubelwagen_82" : "willys_mb");
        }

        return isAxis
            ? PickActive(catalog, date, "opel_blitz_flatbed", "opel_blitz_36", "civ_sedan_1939")
            : PickActive(catalog, date, "cckw_353", "civ_sedan_1939");
    }

    private static string PickActive(GroundVehicleCatalog catalog, MissionDate date, string id0) =>
        TryActive(catalog, date, id0) ?? TryFallback(catalog, id0) ?? string.Empty;

    private static string PickActive(GroundVehicleCatalog catalog, MissionDate date, string id0, string id1) =>
        TryActive(catalog, date, id0)
        ?? TryActive(catalog, date, id1)
        ?? TryFallback(catalog, id0)
        ?? TryFallback(catalog, id1)
        ?? string.Empty;

    private static string PickActive(GroundVehicleCatalog catalog, MissionDate date, string id0, string id1, string id2) =>
        TryActive(catalog, date, id0)
        ?? TryActive(catalog, date, id1)
        ?? TryActive(catalog, date, id2)
        ?? TryFallback(catalog, id0)
        ?? TryFallback(catalog, id1)
        ?? TryFallback(catalog, id2)
        ?? string.Empty;

    private static string PickActive(GroundVehicleCatalog catalog, MissionDate date, string id0, string id1, string id2, string id3) =>
        TryActive(catalog, date, id0)
        ?? TryActive(catalog, date, id1)
        ?? TryActive(catalog, date, id2)
        ?? TryActive(catalog, date, id3)
        ?? TryFallback(catalog, id0)
        ?? TryFallback(catalog, id1)
        ?? TryFallback(catalog, id2)
        ?? TryFallback(catalog, id3)
        ?? string.Empty;

    private static string? TryActive(GroundVehicleCatalog catalog, MissionDate date, string id) =>
        catalog.TryGetById(id, out VehicleArchetype arch) && arch.IsActiveOn(date) ? id : null;

    private static string? TryFallback(GroundVehicleCatalog catalog, string id) =>
        catalog.TryGetIndex(id, out _) ? id : null;
}
