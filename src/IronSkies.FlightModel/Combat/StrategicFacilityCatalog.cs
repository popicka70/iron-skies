using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Combat;

/// <summary>Named, individually targetable child component inside a strategic complex (Spec 0066).</summary>
public sealed class StrategicComponentSpec
{
    public required string Name { get; init; }
    public required string ProfileId { get; init; }
    public double OffsetEastM { get; init; }
    public double OffsetNorthM { get; init; }
    public double RadiusM { get; init; }
    public double HeightM { get; init; }
    public required string ShapeKind { get; init; }
    public double OutputWeight { get; init; }
}

/// <summary>Curated historical multi-component strategic complex filtered by <see cref="MissionDate"/>.</summary>
public sealed class StrategicFacilitySpec
{
    public uint Id { get; init; }
    public required string Slug { get; init; }
    public required string Name { get; init; }
    public required string Theatre { get; init; }
    public required string Faction { get; init; }
    public double Latitude { get; init; }
    public double Longitude { get; init; }
    public MissionDate ActiveFrom { get; init; } = MissionDate.MinWW2;
    public MissionDate ActiveTo { get; init; } = MissionDate.MaxWW2;
    public required StrategicComponentSpec[] Components { get; init; }

    public bool IsActiveOn(MissionDate date) => date >= ActiveFrom && date <= ActiveTo;
}

/// <summary>
/// Engine-free source-generated catalog for curated multi-component strategic facilities.
/// </summary>
public sealed class StrategicFacilityCatalog
{
    private readonly StrategicFacilitySpec[] _facilities;

    public StrategicFacilityCatalog(StrategicFacilitySpec[] facilities)
    {
        ArgumentNullException.ThrowIfNull(facilities);
        _facilities = facilities;
    }

    public int Count => _facilities.Length;
    public ReadOnlySpan<StrategicFacilitySpec> Facilities => _facilities;

    public int GetActiveFacilities(MissionDate date, List<StrategicFacilitySpec> destination)
    {
        ArgumentNullException.ThrowIfNull(destination);
        destination.Clear();
        for (int i = 0; i < _facilities.Length; i++)
        {
            if (_facilities[i].IsActiveOn(date))
            {
                destination.Add(_facilities[i]);
            }
        }

        return destination.Count;
    }

    public static StrategicFacilityCatalog LoadFromFile(string path, HazardPropertyCatalog hazards) =>
        Parse(File.ReadAllText(path), hazards);

    public static StrategicFacilityCatalog Parse(string json, HazardPropertyCatalog hazards)
    {
        ArgumentNullException.ThrowIfNull(hazards);
        StrategicFacilityCatalogDto? dto =
            JsonSerializer.Deserialize(json, StrategicFacilityJsonContext.Default.StrategicFacilityCatalogDto);
        if (dto?.Facilities is null)
        {
            throw new InvalidDataException("Strategic facilities catalog is null.");
        }

        var seenIds = new HashSet<uint>();
        var result = new StrategicFacilitySpec[dto.Facilities.Length];
        for (int i = 0; i < dto.Facilities.Length; i++)
        {
            StrategicFacilityDto row = dto.Facilities[i];
            if (row.Id == 0 || !seenIds.Add(row.Id))
            {
                throw new InvalidDataException($"facilities[{i}]: invalid or duplicate id '{row.Id}'.");
            }
            if (string.IsNullOrWhiteSpace(row.Slug))
            {
                throw new InvalidDataException($"facilities[{i}]: missing slug.");
            }
            if (row.Components is null || row.Components.Length == 0)
            {
                throw new InvalidDataException($"facility '{row.Slug}': must contain at least one component.");
            }

            var components = new StrategicComponentSpec[row.Components.Length];
            for (int c = 0; c < row.Components.Length; c++)
            {
                StrategicComponentDto cd = row.Components[c];
                if (string.IsNullOrWhiteSpace(cd.Name))
                {
                    throw new InvalidDataException($"facility '{row.Slug}' component[{c}]: missing name.");
                }
                if (string.IsNullOrWhiteSpace(cd.ProfileId) || !hazards.TryGetProfile(cd.ProfileId, out _))
                {
                    throw new InvalidDataException(
                        $"facility '{row.Slug}' component '{cd.Name}': unknown profileId '{cd.ProfileId}'.");
                }

                components[c] = new StrategicComponentSpec
                {
                    Name = cd.Name,
                    ProfileId = cd.ProfileId,
                    OffsetEastM = cd.OffsetEastM,
                    OffsetNorthM = cd.OffsetNorthM,
                    RadiusM = cd.RadiusM > 0.0 ? cd.RadiusM : 10.0,
                    HeightM = cd.HeightM > 0.0 ? cd.HeightM : 10.0,
                    ShapeKind = string.IsNullOrWhiteSpace(cd.ShapeKind) ? "sawtooth_hall" : cd.ShapeKind,
                    OutputWeight = cd.OutputWeight > 0.0 ? cd.OutputWeight : 1.0,
                };
            }

            result[i] = new StrategicFacilitySpec
            {
                Id = row.Id,
                Slug = row.Slug,
                Name = string.IsNullOrWhiteSpace(row.Name) ? row.Slug : row.Name,
                Theatre = row.Theatre ?? "",
                Faction = row.Faction ?? "neutral",
                Latitude = row.Latitude,
                Longitude = row.Longitude,
                ActiveFrom = MissionDate.TryParseRangeBound(row.ActiveFrom, false, out MissionDate from)
                    ? from
                    : MissionDate.MinWW2,
                ActiveTo = MissionDate.TryParseRangeBound(row.ActiveTo, true, out MissionDate to)
                    ? to
                    : MissionDate.MaxWW2,
                Components = components,
            };
        }

        return new StrategicFacilityCatalog(result);
    }
}

internal sealed class StrategicFacilityCatalogDto
{
    public int Version { get; init; }
    public StrategicFacilityDto[]? Facilities { get; init; }
}

internal sealed class StrategicFacilityDto
{
    public uint Id { get; init; }
    public string? Slug { get; init; }
    public string? Name { get; init; }
    public string? Theatre { get; init; }
    public string? Faction { get; init; }
    public double Latitude { get; init; }
    public double Longitude { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
    public StrategicComponentDto[]? Components { get; init; }
}

internal sealed class StrategicComponentDto
{
    public string? Name { get; init; }
    public string? ProfileId { get; init; }
    public double OffsetEastM { get; init; }
    public double OffsetNorthM { get; init; }
    public double RadiusM { get; init; }
    public double HeightM { get; init; }
    public string? ShapeKind { get; init; }
    public double OutputWeight { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(StrategicFacilityCatalogDto))]
internal partial class StrategicFacilityJsonContext : JsonSerializerContext
{
}
