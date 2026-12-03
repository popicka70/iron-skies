using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.Combat;

/// <summary>
/// Loads the store catalogue (<c>game/assets/stores/stores.json</c>) into
/// <see cref="StoreDefinition"/> values. Engine-free: the Godot layer reads the file
/// text and passes it in, exactly like <see cref="Aircraft.AircraftLoader"/>.
/// </summary>
public static class StoreLoader
{
    /// <summary>Loads the catalogue from a real directory (tools, tests, dedicated server).</summary>
    public static StoreDefinition[] LoadFromDirectory(string directory)
    {
        string jsonPath = Path.Combine(directory, "stores.json");
        string json = File.ReadAllText(jsonPath);
        return Parse(json);
    }

    /// <summary>Parses catalogue text (a <c>{ "stores": [ … ] }</c> object or a bare array).</summary>
    public static StoreDefinition[] Parse(string json)
    {
        StoreCatalogueDto? catalogue =
            JsonSerializer.Deserialize(json, StoreJsonContext.Default.StoreCatalogueDto);
        StoreDto[]? rows = catalogue?.Stores;
        if (rows is null)
        {
            // Also accept a bare JSON array of stores.
            rows = JsonSerializer.Deserialize(json, StoreJsonContext.Default.StoreDtoArray);
        }

        if (rows is null)
        {
            throw new InvalidDataException("Store catalogue is empty.");
        }

        var stores = new StoreDefinition[rows.Length];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < rows.Length; i++)
        {
            StoreDto row = rows[i];
            string id = string.IsNullOrWhiteSpace(row.Id)
                ? throw new InvalidDataException($"stores[{i}] is missing 'id'")
                : row.Id;
            if (!seen.Add(id))
            {
                throw new InvalidDataException($"Duplicate store id '{id}'.");
            }

            StoreKind kind = ParseKind(row.Kind, id);
            var store = new StoreDefinition
            {
                Id = id,
                DisplayName = string.IsNullOrWhiteSpace(row.DisplayName) ? id : row.DisplayName,
                Kind = kind,
                MassKg = row.MassKg,
                ReferenceAreaM2 = row.ReferenceAreaM2,
                CdAttached = row.CdAttached,
                CdFreeFall = row.CdFreeFall,
                LengthM = row.LengthM,
                DiameterM = row.DiameterM,
                ExplosiveMassKg = row.ExplosiveMassKg,
                DamageRadiusM = row.DamageRadiusM,
                Fuze = string.IsNullOrWhiteSpace(row.Fuze) ? "impact" : row.Fuze,
                FuzeDelaySeconds = row.FuzeDelaySeconds,
                MotorThrustN = row.MotorThrustN,
                MotorBurnSeconds = row.MotorBurnSeconds,
                PropellantMassKg = row.PropellantMassKg,
                FuelCapacityKg = row.FuelCapacityKg,
                Source = row.Source ?? "",
            };
            store.Validate(id);
            stores[i] = store;
        }

        return stores;
    }

    private static StoreKind ParseKind(string? kind, string id)
    {
        if (string.IsNullOrWhiteSpace(kind))
        {
            return StoreKind.Bomb;
        }

        return kind.ToLowerInvariant() switch
        {
            "bomb" => StoreKind.Bomb,
            "rocket" => StoreKind.Rocket,
            "droptank" or "drop-tank" or "drop_tank" => StoreKind.DropTank,
            _ => throw new InvalidDataException($"store '{id}': unknown kind '{kind}'"),
        };
    }
}

internal sealed class StoreCatalogueDto
{
    public StoreDto[]? Stores { get; init; }
}

internal sealed class StoreDto
{
    public string? Id { get; init; }
    public string? DisplayName { get; init; }
    public string? Kind { get; init; }
    public double MassKg { get; init; }
    public double ReferenceAreaM2 { get; init; }
    public double CdAttached { get; init; } = 0.30;
    public double CdFreeFall { get; init; } = 0.70;
    public double LengthM { get; init; }
    public double DiameterM { get; init; }
    public double ExplosiveMassKg { get; init; }
    public double DamageRadiusM { get; init; }
    public string? Fuze { get; init; }
    public double FuzeDelaySeconds { get; init; }
    public double MotorThrustN { get; init; }
    public double MotorBurnSeconds { get; init; }
    public double PropellantMassKg { get; init; }
    public double FuelCapacityKg { get; init; }
    public string? Source { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(StoreCatalogueDto))]
[JsonSerializable(typeof(StoreDto[]))]
internal partial class StoreJsonContext : JsonSerializerContext
{
}