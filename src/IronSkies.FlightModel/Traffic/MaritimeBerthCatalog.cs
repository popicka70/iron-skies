using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>One moored/docked maritime vessel berth in theatre-local UTM 30N metres.</summary>
public readonly record struct MaritimeBerth(
    uint BerthId,
    string Id,
    string Harbour,
    double EastMeters,
    double NorthMeters,
    double HeadingRad,
    string VesselId,
    TrafficFaction Faction,
    int ActiveFromPacked,
    int ActiveToPacked);

/// <summary>
/// Engine-free catalog of docked/moored harbour berths (Spec 0064 / Spec 0068).
/// Uses <see cref="System.Text.Json"/> source generation (zero reflection).
/// </summary>
public sealed class MaritimeBerthCatalog
{
    public const int SupportedVersion = 1;

    public static MaritimeBerthCatalog Empty { get; } = new(Array.Empty<MaritimeBerth>());

    private readonly MaritimeBerth[] _berths;

    public MaritimeBerthCatalog(MaritimeBerth[] berths)
    {
        _berths = berths ?? throw new ArgumentNullException(nameof(berths));
    }

    public int Count => _berths.Length;

    public ref readonly MaritimeBerth GetBerth(int index) => ref _berths[index];

    public bool IsBerthActive(int index, MissionDate date)
    {
        int packed = date.Packed;
        MaritimeBerth berth = _berths[index];
        return (berth.ActiveFromPacked == 0 || packed >= berth.ActiveFromPacked)
            && (berth.ActiveToPacked == 0 || packed <= berth.ActiveToPacked);
    }

    public static MaritimeBerthCatalog LoadJson(string path) => ParseJson(File.ReadAllText(path));

    public static MaritimeBerthCatalog ParseJson(string json)
    {
        MaritimeBerthFile? file = JsonSerializer.Deserialize(json, MaritimeBerthJsonContext.Default.MaritimeBerthFile);
        if (file is null || file.Version != SupportedVersion || file.Berths is null)
        {
            throw new InvalidDataException("Invalid maritime_berths.json catalog.");
        }

        if (file.Berths.Length == 0)
        {
            return Empty;
        }

        var seenIds = new HashSet<uint>(file.Berths.Length);
        var seenNames = new HashSet<string>(file.Berths.Length, StringComparer.Ordinal);
        var berths = new MaritimeBerth[file.Berths.Length];

        for (int i = 0; i < file.Berths.Length; i++)
        {
            MaritimeBerthDto dto = file.Berths[i];
            if (string.IsNullOrWhiteSpace(dto.Id))
            {
                throw new InvalidDataException($"maritime_berths.json berths[{i}].id is required.");
            }

            if (string.IsNullOrWhiteSpace(dto.VesselId))
            {
                throw new InvalidDataException($"maritime_berths.json berth '{dto.Id}' requires vesselId.");
            }

            string id = dto.Id.Trim();
            if (!seenIds.Add(dto.BerthId))
            {
                throw new InvalidDataException($"maritime_berths.json duplicate berthId {dto.BerthId}.");
            }

            if (!seenNames.Add(id))
            {
                throw new InvalidDataException($"maritime_berths.json duplicate id '{id}'.");
            }

            if (!double.IsFinite(dto.EastMeters) || !double.IsFinite(dto.NorthMeters) || !double.IsFinite(dto.HeadingRad))
            {
                throw new InvalidDataException($"maritime_berths.json berth '{id}' has non-finite coordinates.");
            }

            int fromPacked = MissionDate.TryParseRangeBound(dto.ActiveFrom, false, out MissionDate fromDate) ? fromDate.Packed : 0;
            int toPacked = MissionDate.TryParseRangeBound(dto.ActiveTo, true, out MissionDate toDate) ? toDate.Packed : 0;

            berths[i] = new MaritimeBerth(
                BerthId: dto.BerthId,
                Id: id,
                Harbour: dto.Harbour?.Trim() ?? string.Empty,
                EastMeters: dto.EastMeters,
                NorthMeters: dto.NorthMeters,
                HeadingRad: dto.HeadingRad,
                VesselId: dto.VesselId.Trim(),
                Faction: MaritimeLaneCatalog.ParseFaction(dto.Faction),
                ActiveFromPacked: fromPacked,
                ActiveToPacked: toPacked);
        }

        return new MaritimeBerthCatalog(berths);
    }
}

internal sealed class MaritimeBerthFile
{
    public int Version { get; init; }
    public MaritimeBerthDto[]? Berths { get; init; }
}

internal sealed class MaritimeBerthDto
{
    public uint BerthId { get; init; }
    public string? Id { get; init; }
    public string? Harbour { get; init; }
    public double EastMeters { get; init; }
    public double NorthMeters { get; init; }
    public double HeadingRad { get; init; }
    public string? VesselId { get; init; }
    public string? Faction { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
}

[JsonSerializable(typeof(MaritimeBerthFile))]
[JsonSourceGenerationOptions(
    PropertyNameCaseInsensitive = true,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true)]
internal sealed partial class MaritimeBerthJsonContext : JsonSerializerContext;
