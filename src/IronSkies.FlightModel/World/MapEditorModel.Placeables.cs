using System;

namespace IronSkies.FlightModel.World;

public sealed partial class MapEditorModel
{
    public static double DefaultFootprintRadius(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.RafJHangar => 39.0,
        EditorPlaceableKind.Revetment => 22.0,
        EditorPlaceableKind.TreeCluster => 7.5,
        EditorPlaceableKind.CasemateBunker => 5.5,
        EditorPlaceableKind.FrenchHouse => 5.0,
        EditorPlaceableKind.SandbagPit => 5.0,
        EditorPlaceableKind.Barricade => 4.5,
        EditorPlaceableKind.Flak88 => 4.2,
        EditorPlaceableKind.CrateStack => 3.5,
        EditorPlaceableKind.Bowser => 3.0,
        EditorPlaceableKind.FuelDrums => 3.0,
        EditorPlaceableKind.MarkerPost => 2.5,
        _ => 4.0,
    };

    public static string DisplayName(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => "E-Pen Revetment",
        EditorPlaceableKind.FuelDrums => "Fuel Drum Stack",
        EditorPlaceableKind.Bowser => "Refuel Bowser",
        EditorPlaceableKind.SandbagPit => "Sandbag AA Pit",
        EditorPlaceableKind.CrateStack => "Supply Crates",
        EditorPlaceableKind.MarkerPost => "Perimeter Marker",
        EditorPlaceableKind.TreeCluster => "Tree Cluster",
        EditorPlaceableKind.Barricade => "Road Barricade",
        EditorPlaceableKind.RafJHangar => "RAF Type J Hangar",
        EditorPlaceableKind.CasemateBunker => "Casemate Bunker",
        EditorPlaceableKind.FrenchHouse => "Norman Farmhouse",
        EditorPlaceableKind.Flak88 => "8.8 cm Flak 18",
        _ => "Prop",
    };

    public static string KindToken(EditorPlaceableKind kind) => kind switch
    {
        EditorPlaceableKind.Revetment => "revetment",
        EditorPlaceableKind.FuelDrums => "fuel_drums",
        EditorPlaceableKind.Bowser => "bowser",
        EditorPlaceableKind.SandbagPit => "sandbag_pit",
        EditorPlaceableKind.CrateStack => "crate_stack",
        EditorPlaceableKind.MarkerPost => "marker_post",
        EditorPlaceableKind.TreeCluster => "tree_cluster",
        EditorPlaceableKind.Barricade => "barricade",
        EditorPlaceableKind.RafJHangar => "raf_j_hangar",
        EditorPlaceableKind.CasemateBunker => "casemate_bunker",
        EditorPlaceableKind.FrenchHouse => "french_house",
        EditorPlaceableKind.Flak88 => "flak_88",
        _ => "revetment",
    };

    public static bool TryParsePlaceableKind(string? token, out EditorPlaceableKind kind)
    {
        kind = EditorPlaceableKind.Revetment;
        if (string.IsNullOrWhiteSpace(token))
        {
            return false;
        }

        string normalized = token.Trim();
        if (string.Equals(normalized, "revetment", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Revetment;
            return true;
        }
        if (string.Equals(normalized, "fuel_drums", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "fueldrums", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.FuelDrums;
            return true;
        }
        if (string.Equals(normalized, "bowser", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Bowser;
            return true;
        }
        if (string.Equals(normalized, "sandbag_pit", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "sandbagpit", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.SandbagPit;
            return true;
        }
        if (string.Equals(normalized, "crate_stack", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "cratestack", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.CrateStack;
            return true;
        }
        if (string.Equals(normalized, "marker_post", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "markerpost", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.MarkerPost;
            return true;
        }
        if (string.Equals(normalized, "tree_cluster", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "treecluster", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.TreeCluster;
            return true;
        }
        if (string.Equals(normalized, "barricade", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Barricade;
            return true;
        }
        if (string.Equals(normalized, "raf_j_hangar", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "rafjhangar", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.RafJHangar;
            return true;
        }
        if (string.Equals(normalized, "casemate_bunker", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "casematebunker", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.CasemateBunker;
            return true;
        }
        if (string.Equals(normalized, "french_house", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "frenchhouse", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.FrenchHouse;
            return true;
        }
        if (string.Equals(normalized, "flak_88", StringComparison.OrdinalIgnoreCase)
            || string.Equals(normalized, "flak88", StringComparison.OrdinalIgnoreCase))
        {
            kind = EditorPlaceableKind.Flak88;
            return true;
        }

        return false;
    }
}
