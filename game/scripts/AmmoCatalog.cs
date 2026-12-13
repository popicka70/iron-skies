using System;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Lazy loader for <c>res://assets/weapons/ammunition.json</c> (ADR-0019).
/// Falls back to <c>null</c> cleanly if the file is absent in minimal builds.
/// </summary>
public static class AmmoCatalog
{
    private static bool _loaded;
    private static AmmunitionCatalogue? _catalogue;

    public static AmmunitionCatalogue? Catalogue
    {
        get
        {
            if (!_loaded)
            {
                _loaded = true;
                _catalogue = LoadCatalogue();
            }
            return _catalogue;
        }
    }

    private static AmmunitionCatalogue? LoadCatalogue()
    {
        const string path = "res://assets/weapons/ammunition.json";
        if (!FileAccess.FileExists(path))
        {
            return null;
        }

        try
        {
            string json = FileAccess.GetFileAsString(path);
            return AmmunitionLoader.Parse(json);
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load ammunition catalogue: {error.Message}");
            return null;
        }
    }
}
