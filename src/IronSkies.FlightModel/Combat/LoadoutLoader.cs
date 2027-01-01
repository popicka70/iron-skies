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
                    RackStyle = string.IsNullOrWhiteSpace(station.RackStyle) ? null : station.RackStyle.Trim(),
                    BayGroup = string.IsNullOrWhiteSpace(station.BayGroup) ? null : station.BayGroup.Trim(),
                    Orientation = string.IsNullOrWhiteSpace(station.Orientation) ? null : station.Orientation.Trim(),
                };
            }

            WeaponAddition[] weaponAdditions = Array.Empty<WeaponAddition>();
            if (row.WeaponAdditions is { Length: > 0 } additionsDto)
            {
                weaponAdditions = new WeaponAddition[additionsDto.Length];
                for (int w = 0; w < additionsDto.Length; w++)
                {
                    WeaponAdditionDto wa = additionsDto[w];
                    if (wa.Weapon is null)
                    {
                        throw new InvalidDataException($"loadout '{name}' weaponAdditions[{w}] missing 'weapon'.");
                    }
                    Vec3 muzzle = wa.Weapon.Muzzle is { Length: 3 }
                        ? new Vec3(wa.Weapon.Muzzle[0], wa.Weapon.Muzzle[1], wa.Weapon.Muzzle[2])
                        : new Vec3(1.0, 0.0, 0.0);
                    weaponAdditions[w] = new WeaponAddition
                    {
                        PodMassKg = wa.PodMassKg,
                        PodDragAreaM2 = wa.PodDragAreaM2,
                        Weapon = new WeaponDefinition
                        {
                            Name = wa.Weapon.Name ?? $"pod-{w}",
                            MuzzleVelocityMs = wa.Weapon.MuzzleVelocity,
                            RoundsPerMinute = wa.Weapon.Rpm,
                            Ammo = wa.Weapon.Ammo,
                            Damage = wa.Weapon.Damage,
                            DispersionRad = wa.Weapon.Dispersion,
                            ProjectileMassKg = wa.Weapon.ProjectileMassKg,
                            RecoilGasFactor = wa.Weapon.RecoilGasFactor ?? 1.0,
                            MuzzleOffsetBody = muzzle,
                            BeltId = wa.Weapon.BeltId,
                            DragFactorM2PerKg = wa.Weapon.DragFactorM2PerKg,
                            ConvergenceDistanceM = wa.Weapon.ConvergenceDistanceM,
                            Synchronized = wa.Weapon.Synchronized,
                            Group = string.Equals(wa.Weapon.Group, "secondary", StringComparison.OrdinalIgnoreCase)
                                ? WeaponGroup.Secondary
                                : WeaponGroup.Primary,
                        },
                    };
                }
            }

            var loadout = new LoadoutDefinition
            {
                Name = name,
                Stations = stationList,
                ReleaseMode = ParseMode(row.ReleaseMode),
                ReleaseIntervalSeconds = row.ReleaseIntervalSeconds,
                WeaponAdditions = weaponAdditions,
                ReplaceFixedWeapons = row.ReplaceFixedWeapons,
                ReplacedFixedMassKg = row.ReplacedFixedMassKg,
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
            "train" or "ripple" or "stick" => ReleaseMode.Train,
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
    public double ReleaseIntervalSeconds { get; init; }
    public StationDto[]? Stations { get; init; }
    public WeaponAdditionDto[]? WeaponAdditions { get; init; }
    public bool ReplaceFixedWeapons { get; init; }
    public double ReplacedFixedMassKg { get; init; }
    public string? Source { get; init; }
}

internal sealed class WeaponAdditionDto
{
    public double PodMassKg { get; init; }
    public double PodDragAreaM2 { get; init; }
    public PodWeaponDto? Weapon { get; init; }
}

internal sealed class PodWeaponDto
{
    public string? Name { get; init; }
    public double MuzzleVelocity { get; init; } = 800.0;
    public double Rpm { get; init; } = 700.0;
    public int Ammo { get; init; } = 135;
    public double Damage { get; init; } = 10.0;
    public double Dispersion { get; init; } = 0.004;
    public double ProjectileMassKg { get; init; }
    public double? RecoilGasFactor { get; init; }
    public double[]? Muzzle { get; init; }
    public string? BeltId { get; init; }
    public double DragFactorM2PerKg { get; init; }
    public double ConvergenceDistanceM { get; init; }
    public bool Synchronized { get; init; }
    public string? Group { get; init; }
}

internal sealed class StationDto
{
    public string? Store { get; init; }
    public int Count { get; init; } = 1;
    public double[]? Position { get; init; }
    public bool Internal { get; init; }
    public string? RackStyle { get; init; }
    public string? BayGroup { get; init; }
    public string? Orientation { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(LoadoutCatalogueDto))]
[JsonSerializable(typeof(LoadoutDto[]))]
internal partial class LoadoutJsonContext : JsonSerializerContext
{
}