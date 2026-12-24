using System.Text.Json;
using System.Text.Json.Serialization;

namespace IronSkies.FlightModel.Combat;

/// <summary>Terminal ballistics category of a firearm projectile (ADR-0019 / ADR-0020).</summary>
public enum AmmunitionKind : byte
{
    Ball = 0,
    ArmorPiercing = 1,
    ArmorPiercingIncendiary = 2,
    HighExplosive = 3,
    HighExplosiveIncendiary = 4,
    Minengeschoss = 5,
    SemiArmorPiercingIncendiary = 6,
    Incendiary = 7,
}

/// <summary>Historical pyrotechnic tracer appearance (ADR-0021 / ADR-0045).</summary>
public enum TracerColorKind : byte
{
    None = 0,
    Red = 1,
    Orange = 2,
    YellowWhite = 3,
    Green = 4,
    White = 5,
    DimGlimmspur = 6,
    RedHeadlight = 7,
    DimRed = 8,
}

/// <summary>Trigger grouping for primary vs secondary fixed aircraft armament (ADR-0019).</summary>
public enum WeaponGroup : byte
{
    Primary = 0,
    Secondary = 1,
}

/// <summary>Bitmask controlling which weapon groups fire on a step.</summary>
[Flags]
public enum WeaponFireMask : byte
{
    None = 0,
    Primary = 1 << 0,
    Secondary = 1 << 1,
    All = Primary | Secondary,
}

/// <summary>One cartridge specification loaded from <c>game/assets/weapons/ammunition.json</c>.</summary>
public sealed class AmmunitionDefinition
{
    public required string Id { get; init; }
    public double CaliberMm { get; init; } = 12.7;
    public double MassKg { get; init; } = 0.046;
    public double DragFactorM2PerKg { get; init; }
    public AmmunitionKind Kind { get; init; } = AmmunitionKind.Ball;
    public double PenetrationMmRha { get; init; } = 10.0;
    public double ExplosiveMassKg { get; init; }
    public double BlastRadiusM { get; init; }
    public bool Incendiary { get; init; }
    public TracerColorKind TracerColor { get; init; } = TracerColorKind.None;
    public double TracerIgnitionDelaySeconds { get; init; }
    public double TracerBurnSeconds { get; init; } = 1.5;
    public double SelfDestructSeconds { get; init; }
    public double DamageScale { get; init; } = 1.0;
    public string Source { get; init; } = "";
}

/// <summary>Named deterministic repeating ammunition belt.</summary>
public sealed class BeltDefinition
{
    public required string Id { get; init; }
    public required AmmunitionDefinition[] Rounds { get; init; }
    public string Source { get; init; } = "";
}

/// <summary>Read-only lookup of parsed cartridges and belts.</summary>
public sealed class AmmunitionCatalogue
{
    private readonly Dictionary<string, AmmunitionDefinition> _ammo;
    private readonly Dictionary<string, BeltDefinition> _belts;

    public AmmunitionCatalogue(
        IEnumerable<AmmunitionDefinition> ammo,
        IEnumerable<BeltDefinition> belts)
    {
        _ammo = ammo.ToDictionary(a => a.Id, StringComparer.Ordinal);
        _belts = belts.ToDictionary(b => b.Id, StringComparer.Ordinal);
    }

    public int AmmunitionCount => _ammo.Count;
    public int BeltCount => _belts.Count;

    public bool TryGetAmmunition(string id, out AmmunitionDefinition definition) =>
        _ammo.TryGetValue(id, out definition!);

    public bool TryGetBelt(string id, out BeltDefinition belt) =>
        _belts.TryGetValue(id, out belt!);
}

/// <summary>Engine-free JSON loader for <c>game/assets/weapons/ammunition.json</c>.</summary>
public static class AmmunitionLoader
{
    public static AmmunitionCatalogue LoadFromDirectory(string directory)
    {
        string path = Path.Combine(directory, "ammunition.json");
        if (!File.Exists(path))
        {
            return new AmmunitionCatalogue(Array.Empty<AmmunitionDefinition>(), Array.Empty<BeltDefinition>());
        }

        return Parse(File.ReadAllText(path));
    }

    public static AmmunitionCatalogue Parse(string json)
    {
        AmmunitionFileDto dto = JsonSerializer.Deserialize(json, AmmunitionJsonContext.Default.AmmunitionFileDto)
            ?? throw new InvalidDataException("Empty ammunition catalogue.");

        AmmunitionDto[] ammoDtos = dto.Ammunition ?? Array.Empty<AmmunitionDto>();
        BeltDto[] beltDtos = dto.Belts ?? Array.Empty<BeltDto>();

        var ammoList = new List<AmmunitionDefinition>(ammoDtos.Length);
        var ammoMap = new Dictionary<string, AmmunitionDefinition>(StringComparer.Ordinal);
        for (int i = 0; i < ammoDtos.Length; i++)
        {
            AmmunitionDto row = ammoDtos[i];
            if (string.IsNullOrWhiteSpace(row.Id))
            {
                throw new InvalidDataException($"ammunition[{i}] is missing 'id'.");
            }
            if (row.MassKg <= 0.0 || row.CaliberMm <= 0.0 || row.DragFactorM2PerKg < 0.0)
            {
                throw new InvalidDataException($"ammunition '{row.Id}' has invalid physical bounds.");
            }
            var def = new AmmunitionDefinition
            {
                Id = row.Id,
                CaliberMm = row.CaliberMm,
                MassKg = row.MassKg,
                DragFactorM2PerKg = row.DragFactorM2PerKg,
                Kind = ParseKind(row.Kind),
                PenetrationMmRha = row.PenetrationMmRha,
                ExplosiveMassKg = row.ExplosiveMassKg,
                BlastRadiusM = row.BlastRadiusM,
                Incendiary = row.Incendiary,
                TracerColor = ParseTracerColor(row.TracerColor),
                TracerIgnitionDelaySeconds = row.TracerIgnitionDelayS,
                TracerBurnSeconds = row.TracerBurnS,
                SelfDestructSeconds = row.SelfDestructS,
                DamageScale = row.DamageScale <= 0.0 ? 1.0 : row.DamageScale,
                Source = row.Source ?? "",
            };
            if (!ammoMap.TryAdd(def.Id, def))
            {
                throw new InvalidDataException($"Duplicate ammunition id '{def.Id}'.");
            }
            ammoList.Add(def);
        }

        var beltList = new List<BeltDefinition>(beltDtos.Length);
        var beltIds = new HashSet<string>(StringComparer.Ordinal);
        for (int i = 0; i < beltDtos.Length; i++)
        {
            BeltDto row = beltDtos[i];
            if (string.IsNullOrWhiteSpace(row.Id) || !beltIds.Add(row.Id))
            {
                throw new InvalidDataException($"Invalid or duplicate belt id at index {i}.");
            }
            if (row.Rounds is not { Length: > 0 })
            {
                throw new InvalidDataException($"Belt '{row.Id}' has no rounds.");
            }
            var rounds = new AmmunitionDefinition[row.Rounds.Length];
            for (int r = 0; r < row.Rounds.Length; r++)
            {
                string roundId = row.Rounds[r];
                if (!ammoMap.TryGetValue(roundId, out AmmunitionDefinition? resolved))
                {
                    throw new InvalidDataException($"Belt '{row.Id}' references unknown ammunition '{roundId}'.");
                }
                rounds[r] = resolved;
            }
            beltList.Add(new BeltDefinition
            {
                Id = row.Id,
                Rounds = rounds,
                Source = row.Source ?? "",
            });
        }

        return new AmmunitionCatalogue(ammoList, beltList);
    }

    private static AmmunitionKind ParseKind(string? kind) =>
        (kind ?? "ball").ToLowerInvariant() switch
        {
            "ball" => AmmunitionKind.Ball,
            "ap" => AmmunitionKind.ArmorPiercing,
            "api" => AmmunitionKind.ArmorPiercingIncendiary,
            "he" => AmmunitionKind.HighExplosive,
            "hei" => AmmunitionKind.HighExplosiveIncendiary,
            "minengeschoss" => AmmunitionKind.Minengeschoss,
            "sapi" => AmmunitionKind.SemiArmorPiercingIncendiary,
            "i" or "incendiary" => AmmunitionKind.Incendiary,
            _ => throw new InvalidDataException($"Unknown ammunition kind '{kind}'."),
        };

    private static TracerColorKind ParseTracerColor(string? color) =>
        (color ?? "none").ToLowerInvariant() switch
        {
            "none" => TracerColorKind.None,
            "red" => TracerColorKind.Red,
            "orange" => TracerColorKind.Orange,
            "yellow_white" => TracerColorKind.YellowWhite,
            "green" => TracerColorKind.Green,
            "white" => TracerColorKind.White,
            "dim_glimmspur" => TracerColorKind.DimGlimmspur,
            "red_headlight" => TracerColorKind.RedHeadlight,
            "dim_red" => TracerColorKind.DimRed,
            _ => throw new InvalidDataException($"Unknown tracer color '{color}'."),
        };
}

internal sealed class AmmunitionFileDto
{
    public AmmunitionDto[]? Ammunition { get; init; }
    public BeltDto[]? Belts { get; init; }
}

internal sealed class AmmunitionDto
{
    public string? Id { get; init; }
    public double CaliberMm { get; init; }
    public double MassKg { get; init; }
    public double DragFactorM2PerKg { get; init; }
    public string? Kind { get; init; }
    public double PenetrationMmRha { get; init; }
    public double ExplosiveMassKg { get; init; }
    public double BlastRadiusM { get; init; }
    public bool Incendiary { get; init; }
    public string? TracerColor { get; init; }
    public double TracerIgnitionDelayS { get; init; }
    public double TracerBurnS { get; init; }
    public double SelfDestructS { get; init; }
    public double DamageScale { get; init; } = 1.0;
    public string? Source { get; init; }
}

internal sealed class BeltDto
{
    public string? Id { get; init; }
    public string[]? Rounds { get; init; }
    public string? Source { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(AmmunitionFileDto))]
internal partial class AmmunitionJsonContext : JsonSerializerContext
{
}
