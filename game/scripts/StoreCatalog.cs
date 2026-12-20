using System;
using System.Collections.Generic;
using Godot;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Godot-side reader for the store catalogue (<c>res://assets/stores/stores.json</c>)
/// and the per-aircraft loadouts (<c>res://assets/aircraft/&lt;id&gt;/loadouts.json</c>)
/// (spec 0011 S5b goal 1). The engine-free <see cref="StoreLoader"/> and
/// <see cref="LoadoutLoader"/> parse the text; this class only reads the files and
/// caches the catalogue. An absent loadout file means the aircraft carries no stores,
/// so the pre-S5 behaviour is byte-identical.
/// </summary>
public static class StoreCatalog
{
    private static IReadOnlyDictionary<string, StoreDefinition>? _catalogue;
    private static readonly Dictionary<string, BombingSpec?> _bombingSpecs = new(StringComparer.Ordinal);

    /// <summary>The store catalogue keyed by id (loaded once; empty on failure).</summary>
    public static IReadOnlyDictionary<string, StoreDefinition> Catalogue =>
        _catalogue ??= LoadCatalogue();

    private static IReadOnlyDictionary<string, StoreDefinition> LoadCatalogue()
    {
        try
        {
            string json = FileAccess.GetFileAsString("res://assets/stores/stores.json");
            StoreDefinition[] stores = StoreLoader.Parse(json);
            var map = new Dictionary<string, StoreDefinition>(StringComparer.Ordinal);
            foreach (StoreDefinition store in stores)
            {
                map[store.Id] = store;
            }

            return map;
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load store catalogue: {error.Message}");
            return new Dictionary<string, StoreDefinition>();
        }
    }

    /// <summary>Loads every loadout for an aircraft (empty when the file is absent).</summary>
    public static LoadoutDefinition[] LoadFor(string aircraftId)
    {
        try
        {
            string path = $"res://assets/aircraft/{aircraftId}/loadouts.json";
            if (!FileAccess.FileExists(path))
            {
                return Array.Empty<LoadoutDefinition>();
            }

            return LoadoutLoader.Parse(FileAccess.GetFileAsString(path));
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load loadouts for {aircraftId}: {error.Message}");
            return Array.Empty<LoadoutDefinition>();
        }
    }

    /// <summary>Finds a named loadout for an aircraft, or null when absent/unknown.</summary>
    public static LoadoutDefinition? Find(string aircraftId, string? name)
    {
        if (string.IsNullOrWhiteSpace(name))
        {
            return null;
        }

        foreach (LoadoutDefinition loadout in LoadFor(aircraftId))
        {
            if (loadout.Name == name)
            {
                return loadout;
            }
        }

        return null;
    }

    /// <summary>
    /// Loads and caches the optional per-aircraft bombing specification
    /// (<c>res://assets/aircraft/&lt;id&gt;/bombing.json</c>). Returns <see langword="null"/> when absent.
    /// </summary>
    public static BombingSpec? LoadBombingSpec(string aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId))
        {
            return null;
        }

        if (_bombingSpecs.TryGetValue(aircraftId, out BombingSpec? cached))
        {
            return cached;
        }

        BombingSpec? spec = null;
        try
        {
            string path = $"res://assets/aircraft/{aircraftId}/bombing.json";
            if (FileAccess.FileExists(path))
            {
                spec = BombingSpecLoader.Parse(FileAccess.GetFileAsString(path));
            }
        }
        catch (Exception error)
        {
            GD.PushError($"Could not load bombing spec for {aircraftId}: {error.Message}");
            spec = null;
        }

        _bombingSpecs[aircraftId] = spec;
        return spec;
    }
}