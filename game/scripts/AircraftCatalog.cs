using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using IronSkies.FlightModel.Combat;

namespace IronSkies.Game;

/// <summary>
/// Pure (engine-free) catalog of flyable aircraft read from
/// <c>game/assets/aircraft/&lt;id&gt;/aircraft.json</c>. Both the single-player dialog
/// and the Settings screen consume the same list instead of duplicating hard-coded arrays.
/// </summary>
public sealed record AircraftCatalogEntry(
    string Id,
    string DisplayName,
    AircraftEra Era = AircraftEra.Ww2);

public static class AircraftCatalog
{
    public const string DefaultAircraftId = "spitfire-mk9";
    public const string DefaultWw1AircraftId = "fokker-dr1";

    public static string DefaultAircraftIdForEra(AircraftEra era) =>
        era == AircraftEra.Ww1 ? DefaultWw1AircraftId : DefaultAircraftId;

    public static AircraftCatalogEntry[] FilterByEra(
        IReadOnlyList<AircraftCatalogEntry> entries, AircraftEra era)
    {
        if (entries.Count == 0)
        {
            return Array.Empty<AircraftCatalogEntry>();
        }

        var filtered = new List<AircraftCatalogEntry>(entries.Count);
        for (int i = 0; i < entries.Count; i++)
        {
            if (entries[i].Era == era)
            {
                filtered.Add(entries[i]);
            }
        }

        return filtered.ToArray();
    }

    public static string ResolveAircraftForEra(
        IReadOnlyList<AircraftCatalogEntry> entries,
        AircraftEra era,
        string? preferredId)
    {
        if (!string.IsNullOrWhiteSpace(preferredId))
        {
            AircraftCatalogEntry? preferred = FindById(entries, preferredId);
            if (preferred is not null && preferred.Era == era)
            {
                return preferred.Id;
            }
        }

        string eraDefault = DefaultAircraftIdForEra(era);
        AircraftCatalogEntry? defaultEntry = FindById(entries, eraDefault);
        if (defaultEntry is not null && defaultEntry.Era == era)
        {
            return defaultEntry.Id;
        }

        for (int i = 0; i < entries.Count; i++)
        {
            if (entries[i].Era == era)
            {
                return entries[i].Id;
            }
        }

        return entries.Count > 0 ? entries[0].Id : eraDefault;
    }

    public static AircraftCatalogEntry ParseEntry(string json)
    {
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        string id = root.TryGetProperty("id", out JsonElement idEl)
            ? idEl.GetString() ?? ""
            : "";
        string displayName = root.TryGetProperty("displayName", out JsonElement nameEl)
            ? nameEl.GetString() ?? ""
            : "";
        if (string.IsNullOrWhiteSpace(id))
        {
            throw new InvalidDataException("aircraft.json is missing a non-empty 'id'.");
        }

        if (string.IsNullOrWhiteSpace(displayName))
        {
            displayName = id;
        }

        AircraftEra era = root.TryGetProperty("era", out JsonElement eraEl)
            && !string.IsNullOrWhiteSpace(eraEl.GetString())
            ? AircraftFactionResolver.ParseEra(eraEl.GetString())
            : AircraftFactionResolver.ResolveEra(id);

        return new AircraftCatalogEntry(id, displayName, era);
    }

    public static AircraftCatalogEntry[] Sort(IEnumerable<AircraftCatalogEntry> entries)
    {
        var list = new List<AircraftCatalogEntry>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (AircraftCatalogEntry entry in entries)
        {
            if (seen.Add(entry.Id))
            {
                list.Add(entry);
            }
        }

        list.Sort(static (a, b) =>
        {
            int cmp = StringComparer.OrdinalIgnoreCase.Compare(a.DisplayName, b.DisplayName);
            return cmp != 0 ? cmp : StringComparer.Ordinal.Compare(a.Id, b.Id);
        });
        return list.ToArray();
    }

    public static AircraftCatalogEntry[] LoadFromDirectory(string aircraftRootDirectory)
    {
        if (!Directory.Exists(aircraftRootDirectory))
        {
            return Array.Empty<AircraftCatalogEntry>();
        }

        var entries = new List<AircraftCatalogEntry>();
        foreach (string subdir in Directory.GetDirectories(aircraftRootDirectory))
        {
            string jsonPath = Path.Combine(subdir, "aircraft.json");
            if (!File.Exists(jsonPath))
            {
                continue;
            }

            entries.Add(ParseEntry(File.ReadAllText(jsonPath)));
        }

        return Sort(entries);
    }

    public static AircraftCatalogEntry? FindById(
        IReadOnlyList<AircraftCatalogEntry> entries, string? id)
    {
        if (string.IsNullOrWhiteSpace(id))
        {
            return null;
        }

        for (int i = 0; i < entries.Count; i++)
        {
            if (string.Equals(entries[i].Id, id, StringComparison.Ordinal))
            {
                return entries[i];
            }
        }

        return null;
    }

    public static int IndexOf(IReadOnlyList<AircraftCatalogEntry> entries, string? id)
    {
        if (entries.Count == 0)
        {
            return -1;
        }

        if (!string.IsNullOrWhiteSpace(id))
        {
            for (int i = 0; i < entries.Count; i++)
            {
                if (string.Equals(entries[i].Id, id, StringComparison.Ordinal))
                {
                    return i;
                }
            }
        }

        for (int i = 0; i < entries.Count; i++)
        {
            if (string.Equals(entries[i].Id, DefaultAircraftId, StringComparison.Ordinal))
            {
                return i;
            }
        }

        return 0;
    }

    public static string DisplayNameFor(
        IReadOnlyList<AircraftCatalogEntry> entries, string? id) =>
        FindById(entries, id)?.DisplayName ?? id ?? DefaultAircraftId;
}
