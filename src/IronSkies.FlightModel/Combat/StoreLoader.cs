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
            WarheadClass warhead = ParseWarheadClass(row.WarheadType, kind, id);
            ExplosiveFillerKind filler = ParseExplosiveFiller(row.ExplosiveType, kind, id);
            double cdAttached = row.CdAttached ?? (kind is StoreKind.Cargo or StoreKind.Paratroop ? 0.0 : 0.30);
            var store = new StoreDefinition
            {
                Id = id,
                DisplayName = string.IsNullOrWhiteSpace(row.DisplayName) ? id : row.DisplayName,
                Kind = kind,
                MassKg = row.MassKg,
                ReferenceAreaM2 = row.ReferenceAreaM2,
                CdAttached = cdAttached,
                CdFreeFall = row.CdFreeFall,
                LengthM = row.LengthM,
                DiameterM = row.DiameterM,
                VisualLengthM = row.VisualLengthM,
                VisualBodyLengthM = row.VisualBodyLengthM,
                VisualDiameterM = row.VisualDiameterM,
                VisualWarheadDiameterM = row.VisualWarheadDiameterM,
                VisualFinSpanM = row.VisualFinSpanM,
                VisualKopfringM = row.VisualKopfringM,
                VisualLugSpacingM = row.VisualLugSpacingM,
                VisualProfile = string.IsNullOrWhiteSpace(row.VisualProfile) ? null : row.VisualProfile.Trim(),
                VisualPaintScheme = string.IsNullOrWhiteSpace(row.VisualPaintScheme) ? null : row.VisualPaintScheme.Trim(),
                SkipCapable = row.SkipCapable,
                ArmingVaneMinSeconds = row.ArmingVaneMinSeconds,
                ExplosiveMassKg = row.ExplosiveMassKg,
                WarheadClass = warhead,
                ExplosiveFiller = filler,
                DamageRadiusM = row.DamageRadiusM,
                Fuze = string.IsNullOrWhiteSpace(row.Fuze) ? "impact" : row.Fuze,
                FuzeDelaySeconds = row.FuzeDelaySeconds,
                MotorThrustN = row.MotorThrustN,
                MotorBurnSeconds = row.MotorBurnSeconds,
                PropellantMassKg = row.PropellantMassKg,
                FuelCapacityKg = row.FuelCapacityKg,
                TorpedoRunSpeedMs = row.TorpedoRunSpeedMs,
                TorpedoRunDepthM = row.TorpedoRunDepthM,
                TorpedoMaxRangeM = row.TorpedoMaxRangeM,
                TorpedoArmingDistanceM = row.TorpedoArmingDistanceM,
                TorpedoMaxDropSpeedMs = row.TorpedoMaxDropSpeedMs,
                TorpedoMaxDropAltitudeM = row.TorpedoMaxDropAltitudeM,
                TorpedoMaxEntryPitchDeg = row.TorpedoMaxEntryPitchDeg,
                TorpedoMaxDropBankDeg = row.TorpedoMaxDropBankDeg,
                TorpedoProximityRadiusM = row.TorpedoProximityRadiusM,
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
            "cargo" => StoreKind.Cargo,
            "paratroop" or "paratroops" => StoreKind.Paratroop,
            "torpedo" => StoreKind.Torpedo,
            _ => throw new InvalidDataException($"store '{id}': unknown kind '{kind}'"),
        };
    }

    private static string NormalizeEnumKey(string raw) =>
        raw.Trim().ToLowerInvariant().Replace("_", "").Replace("-", "").Replace(" ", "");

    private static WarheadClass ParseWarheadClass(string? raw, StoreKind kind, string id)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return kind switch
            {
                StoreKind.DropTank => WarheadClass.FuelTank,
                StoreKind.Rocket => WarheadClass.RocketHe,
                StoreKind.Torpedo => WarheadClass.Torpedo,
                _ => WarheadClass.GeneralPurpose,
            };
        }

        return NormalizeEnumKey(raw) switch
        {
            "generalpurpose" or "gp" => WarheadClass.GeneralPurpose,
            "mediumcapacity" or "mc" => WarheadClass.MediumCapacity,
            "highcapacity" or "hc" => WarheadClass.HighCapacity,
            "armorpiercing" or "armourpiercing" or "ap" => WarheadClass.ArmorPiercing,
            "semiarmorpiercing" or "semiarmourpiercing" or "sap" => WarheadClass.SemiArmorPiercing,
            "incendiarythermite" or "thermite" => WarheadClass.IncendiaryThermite,
            "incendiaryoil" or "oilincendiary" => WarheadClass.IncendiaryOil,
            "rockethe" or "rocket" => WarheadClass.RocketHe,
            "fueltank" or "droptank" => WarheadClass.FuelTank,
            "torpedo" => WarheadClass.Torpedo,
            _ => throw new InvalidDataException($"store '{id}': unknown warheadType '{raw}'"),
        };
    }

    private static ExplosiveFillerKind ParseExplosiveFiller(string? raw, StoreKind kind, string id)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return kind switch
            {
                StoreKind.DropTank => ExplosiveFillerKind.HydrocarbonFuel,
                _ => ExplosiveFillerKind.Tnt,
            };
        }

        return NormalizeEnumKey(raw) switch
        {
            "tnt" => ExplosiveFillerKind.Tnt,
            "amatol" => ExplosiveFillerKind.Amatol,
            "rdxcompb" or "rdx" or "compb" or "compositionb" => ExplosiveFillerKind.RdxCompB,
            "aluminized" or "torpex" or "trialen" or "tritonal" => ExplosiveFillerKind.Aluminized,
            "thermitemagnesium" or "thermite" or "magnesium" => ExplosiveFillerKind.ThermiteMagnesium,
            "hydrocarbonfuel" or "oil" or "fuel" or "avgas" => ExplosiveFillerKind.HydrocarbonFuel,
            _ => throw new InvalidDataException($"store '{id}': unknown explosiveType '{raw}'"),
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
    public double? CdAttached { get; init; }
    public double CdFreeFall { get; init; } = 0.70;
    public double LengthM { get; init; }
    public double DiameterM { get; init; }
    public double? VisualLengthM { get; init; }
    public double? VisualBodyLengthM { get; init; }
    public double? VisualDiameterM { get; init; }
    public double? VisualWarheadDiameterM { get; init; }
    public double? VisualFinSpanM { get; init; }
    public double? VisualKopfringM { get; init; }
    public double? VisualLugSpacingM { get; init; }
    public string? VisualProfile { get; init; }
    public string? VisualPaintScheme { get; init; }
    public bool? SkipCapable { get; init; }
    public double ArmingVaneMinSeconds { get; init; }
    public double ExplosiveMassKg { get; init; }
    public string? WarheadType { get; init; }
    public string? ExplosiveType { get; init; }
    public double DamageRadiusM { get; init; }
    public string? Fuze { get; init; }
    public double FuzeDelaySeconds { get; init; }
    public double MotorThrustN { get; init; }
    public double MotorBurnSeconds { get; init; }
    public double PropellantMassKg { get; init; }
    public double FuelCapacityKg { get; init; }
    public double TorpedoRunSpeedMs { get; init; }
    public double TorpedoRunDepthM { get; init; }
    public double TorpedoMaxRangeM { get; init; }
    public double TorpedoArmingDistanceM { get; init; }
    public double TorpedoMaxDropSpeedMs { get; init; }
    public double TorpedoMaxDropAltitudeM { get; init; }
    public double TorpedoMaxEntryPitchDeg { get; init; }
    public double TorpedoMaxDropBankDeg { get; init; }
    public double TorpedoProximityRadiusM { get; init; }
    public string? Source { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(StoreCatalogueDto))]
[JsonSerializable(typeof(StoreDto[]))]
internal partial class StoreJsonContext : JsonSerializerContext
{
}