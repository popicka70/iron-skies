using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Loads the per-aircraft loadouts (<c>game/assets/aircraft/&lt;id&gt;/loadouts.json</c>)
/// into <see cref="LoadoutDefinition"/> values. Engine-free, like
/// <see cref="Aircraft.AircraftLoader"/>. A missing file means the aircraft carries no
/// stores (the caller passes an empty array), so the pre-S5 behaviour is byte-identical.
/// </summary>
public static class LoadoutLoader
{
    /// <summary>Loads from a real aircraft directory (tools, tests, dedicated server).</summary>
    public static LoadoutDefinition[] LoadFromDirectory(string directory)
    {
        string jsonPath = Path.Combine(directory, "loadouts.json");
        if (!File.Exists(jsonPath))
        {
            return Array.Empty<LoadoutDefinition>();
        }

        return Parse(File.ReadAllText(jsonPath));
    }

    /// <summary>Parses loadout text (a <c>{ "loadouts": [ … ] }</c> object or a bare array).</summary>
    public static LoadoutDefinition[] Parse(string json)
    {
        LoadoutCatalogueDto? catalogue =
            JsonSerializer.Deserialize(json, LoadoutJsonContext.Default.LoadoutCatalogueDto);
        LoadoutDto[]? rows = catalogue?.Loadouts;
        if (rows is null)
        {
            rows = JsonSerializer.Deserialize(json, LoadoutJsonContext.Default.LoadoutDtoArray);
        }

        if (rows is null)
        {
            throw new InvalidDataException("Loadout catalogue is empty.");
        }

        var loadouts = new LoadoutDefinition[rows.Length];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < rows.Length; i++)
        {
            LoadoutDto row = rows[i];
            string name = string.IsNullOrWhiteSpace(row.Name)
                ? throw new InvalidDataException($"loadouts[{i}] is missing 'name'")
                : row.Name;
            if (!seen.Add(name))
            {
                throw new InvalidDataException($"Duplicate loadout name '{name}'.");
            }

            StationDto[]? stations = row.Stations;
            if (stations is null)
            {
                throw new InvalidDataException($"loadout '{name}' has no stations.");
            }

            var stationList = new StoreStation[stations.Length];
            for (int s = 0; s < stations.Length; s++)
            {
                StationDto station = stations[s];
                if (station.Position is not { Length: 3 } position)
                {
                    throw new InvalidDataException(
                        $"loadout '{name}' station {s} position must be [x, y, z].");
                }

                stationList[s] = new StoreStation
                {
                    StoreId = string.IsNullOrWhiteSpace(station.Store)
                        ? throw new InvalidDataException(
                            $"loadout '{name}' station {s} is missing 'store'")
                        : station.Store,
                    Count = station.Count,
                    PositionBody = new Vec3(position[0], position[1], position[2]),
                    Internal = station.Internal,
                };
            }

            var loadout = new LoadoutDefinition
            {
                Name = name,
                Stations = stationList,
                ReleaseMode = ParseMode(row.ReleaseMode),
                Source = row.Source ?? "",
            };
            loadout.Validate();
            loadouts[i] = loadout;
        }

        return loadouts;
    }

    private static ReleaseMode ParseMode(string? mode)
    {
        if (string.IsNullOrWhiteSpace(mode))
        {
            return ReleaseMode.Single;
        }

        return mode.ToLowerInvariant() switch
        {
            "single" => ReleaseMode.Single,
            "pairs" or "pair" => ReleaseMode.Pairs,
            "salvo" => ReleaseMode.Salvo,
            _ => throw new InvalidDataException($"unknown releaseMode '{mode}'"),
        };
    }
}

internal sealed class LoadoutCatalogueDto
{
    public LoadoutDto[]? Loadouts { get; init; }
}

internal sealed class LoadoutDto
{
    public string? Name { get; init; }
    public string? ReleaseMode { get; init; }
    public StationDto[]? Stations { get; init; }
    public string? Source { get; init; }
}

internal sealed class StationDto
{
    public string? Store { get; init; }
    public int Count { get; init; } = 1;
    public double[]? Position { get; init; }
    public bool Internal { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(LoadoutCatalogueDto))]
[JsonSerializable(typeof(LoadoutDto[]))]
internal partial class LoadoutJsonContext : JsonSerializerContext
{
}