using System;
using System.Collections.Generic;
using Godot;

namespace IronSkies.Game;

/// <summary>
/// Godot-side reader for <see cref="AircraftCatalog"/>: discovers every flyable aircraft
/// under <c>res://assets/aircraft/&lt;id&gt;/aircraft.json</c> once and caches the sorted list.
/// </summary>
public static class AircraftRegistry
{
    private const string RootPath = "res://assets/aircraft";
    private static AircraftCatalogEntry[]? _all;

    public static IReadOnlyList<AircraftCatalogEntry> All => _all ??= LoadAll();

    public static AircraftCatalogEntry? FindById(string? id) =>
        AircraftCatalog.FindById(All, id);

    public static int IndexOf(string? id) =>
        AircraftCatalog.IndexOf(All, id);

    public static string DisplayNameFor(string? id) =>
        AircraftCatalog.DisplayNameFor(All, id);

    private static AircraftCatalogEntry[] LoadAll()
    {
        var entries = new List<AircraftCatalogEntry>();
        string[] directories = DirAccess.GetDirectoriesAt(RootPath);
        foreach (string dir in directories)
        {
            string jsonPath = $"{RootPath}/{dir}/aircraft.json";
            if (!FileAccess.FileExists(jsonPath))
            {
                continue;
            }

            try
            {
                entries.Add(AircraftCatalog.ParseEntry(FileAccess.GetFileAsString(jsonPath)));
            }
            catch (Exception error)
            {
                GD.PushError($"Could not parse aircraft metadata {jsonPath}: {error.Message}");
            }
        }

        return AircraftCatalog.Sort(entries);
    }
}
