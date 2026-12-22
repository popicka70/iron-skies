using System;
using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Traffic;

/// <summary>Operational role of a WW2 maritime port or anchorage (Spec 0072).</summary>
public enum MaritimePortKind : byte
{
    CommercialPort = 0,
    NavalBase = 1,
    FishingHarbour = 2,
    Anchorage = 3,
}

/// <summary>
/// One curated European or North African WW2 maritime port with WGS84 and shared UTM 30N
/// coordinates plus a verified open-water harbour approach point.
/// </summary>
public readonly record struct MaritimePort(
    uint PortId,
    string Id,
    string Name,
    string Region,
    MaritimePortKind Kind,
    double LatDeg,
    double LonDeg,
    double EastMeters,
    double NorthMeters,
    double ApproachLatDeg,
    double ApproachLonDeg,
    double ApproachEastMeters,
    double ApproachNorthMeters,
    double MaxDraftMeters,
    TrafficFaction DefaultFaction,
    bool FactionOverride,
    int ActiveFromPacked,
    int ActiveToPacked);

/// <summary>
/// Engine-free source-generated JSON catalog of European and North African WW2 maritime ports
/// (<c>game/assets/traffic/maritime_ports.json</c>). Zero runtime reflection; zero-alloc
/// radius queries for 300 km singleplayer spawn-centered seeding.
/// </summary>
public sealed class MaritimePortCatalog
{
    public const int SupportedVersion = 1;

    public static MaritimePortCatalog Empty { get; } = new(Array.Empty<MaritimePort>());

    private readonly MaritimePort[] _ports;
    private readonly Dictionary<uint, int> _byId;
    private readonly Dictionary<string, int> _bySlug;

    public MaritimePortCatalog(MaritimePort[] ports)
    {
        _ports = ports ?? throw new ArgumentNullException(nameof(ports));
        _byId = new Dictionary<uint, int>(_ports.Length);
        _bySlug = new Dictionary<string, int>(_ports.Length, StringComparer.Ordinal);
        for (int i = 0; i < _ports.Length; i++)
        {
            _byId[_ports[i].PortId] = i;
            _bySlug[_ports[i].Id] = i;
        }
    }

    public int Count => _ports.Length;

    public ref readonly MaritimePort GetPort(int index) => ref _ports[index];

    public bool TryGetPortIndex(uint portId, out int index) => _byId.TryGetValue(portId, out index);

    public bool TryGetPortIndexBySlug(string slug, out int index)
    {
        if (string.IsNullOrEmpty(slug))
        {
            index = -1;
            return false;
        }

        return _bySlug.TryGetValue(slug, out index);
    }

    public bool IsPortActive(int index, MissionDate date)
    {
        int packed = date.Packed;
        MaritimePort port = _ports[index];
        return (port.ActiveFromPacked == 0 || packed >= port.ActiveFromPacked)
            && (port.ActiveToPacked == 0 || packed <= port.ActiveToPacked);
    }

    /// <summary>
    /// Collects indices of all active ports whose harbour or approach point falls within
    /// <paramref name="radiusMeters"/> of (<paramref name="centerEastMeters"/>,
    /// <paramref name="centerNorthMeters"/>) in shared UTM 30N local metres. Zero allocations.
    /// </summary>
    public int QueryPortsWithinRadius(
        double centerEastMeters,
        double centerNorthMeters,
        double radiusMeters,
        MissionDate date,
        Span<int> indicesOut)
    {
        if (radiusMeters <= 0.0 || indicesOut.IsEmpty)
        {
            return 0;
        }

        double rSq = radiusMeters * radiusMeters;
        int written = 0;
        for (int i = 0; i < _ports.Length && written < indicesOut.Length; i++)
        {
            if (!IsPortActive(i, date))
            {
                continue;
            }

            ref readonly MaritimePort p = ref _ports[i];
            double de = p.EastMeters - centerEastMeters;
            double dn = p.NorthMeters - centerNorthMeters;
            if (de * de + dn * dn <= rSq)
            {
                indicesOut[written++] = i;
                continue;
            }

            double ade = p.ApproachEastMeters - centerEastMeters;
            double adn = p.ApproachNorthMeters - centerNorthMeters;
            if (ade * ade + adn * adn <= rSq)
            {
                indicesOut[written++] = i;
            }
        }

        return written;
    }

    /// <summary>
    /// Finds the nearest active port within <paramref name="maxRadiusMeters"/>, or returns <c>-1</c>.
    /// Zero allocations.
    /// </summary>
    public int FindNearestPort(
        double eastMeters,
        double northMeters,
        double maxRadiusMeters,
        MissionDate date,
        out double distanceMeters)
    {
        double bestDistSq = maxRadiusMeters * maxRadiusMeters;
        int bestIdx = -1;
        for (int i = 0; i < _ports.Length; i++)
        {
            if (!IsPortActive(i, date))
            {
                continue;
            }

            ref readonly MaritimePort p = ref _ports[i];
            double de = p.EastMeters - eastMeters;
            double dn = p.NorthMeters - northMeters;
            double dSq = de * de + dn * dn;
            if (dSq <= bestDistSq)
            {
                bestDistSq = dSq;
                bestIdx = i;
            }
        }

        distanceMeters = bestIdx >= 0 ? Math.DeterministicMath.Sqrt(bestDistSq) : double.PositiveInfinity;
        return bestIdx;
    }

    public static MaritimePortCatalog LoadJson(string path) => ParseJson(File.ReadAllText(path));

    public static MaritimePortCatalog ParseJson(string json)
    {
        MaritimePortFile? file = JsonSerializer.Deserialize(json, MaritimePortJsonContext.Default.MaritimePortFile);
        if (file is null || file.Version != SupportedVersion || file.Ports is null)
        {
            throw new InvalidDataException("Invalid maritime_ports.json catalog.");
        }

        if (file.Ports.Length == 0)
        {
            return Empty;
        }

        var seenIds = new HashSet<uint>(file.Ports.Length);
        var seenSlugs = new HashSet<string>(file.Ports.Length, StringComparer.Ordinal);
        var ports = new MaritimePort[file.Ports.Length];

        for (int i = 0; i < file.Ports.Length; i++)
        {
            MaritimePortDto dto = file.Ports[i];
            if (dto.PortId == 0)
            {
                throw new InvalidDataException($"maritime_ports.json ports[{i}].portId must be > 0.");
            }

            if (string.IsNullOrWhiteSpace(dto.Id))
            {
                throw new InvalidDataException($"maritime_ports.json ports[{i}].id is required.");
            }

            string slug = dto.Id.Trim();
            if (!seenIds.Add(dto.PortId))
            {
                throw new InvalidDataException($"maritime_ports.json duplicate portId {dto.PortId}.");
            }

            if (!seenSlugs.Add(slug))
            {
                throw new InvalidDataException($"maritime_ports.json duplicate id '{slug}'.");
            }

            if (!double.IsFinite(dto.Lat) || !double.IsFinite(dto.Lon)
                || !double.IsFinite(dto.EastMeters) || !double.IsFinite(dto.NorthMeters)
                || !double.IsFinite(dto.ApproachLat) || !double.IsFinite(dto.ApproachLon)
                || !double.IsFinite(dto.ApproachEastMeters) || !double.IsFinite(dto.ApproachNorthMeters))
            {
                throw new InvalidDataException($"maritime_ports.json port '{slug}' has non-finite coordinates.");
            }

            if (!double.IsFinite(dto.MaxDraftM) || dto.MaxDraftM <= 0.0)
            {
                throw new InvalidDataException($"maritime_ports.json port '{slug}' maxDraftM must be > 0.");
            }

            int fromPacked = MissionDate.TryParseRangeBound(dto.ActiveFrom, false, out MissionDate fromDate) ? fromDate.Packed : 0;
            int toPacked = MissionDate.TryParseRangeBound(dto.ActiveTo, true, out MissionDate toDate) ? toDate.Packed : 0;

            ports[i] = new MaritimePort(
                PortId: dto.PortId,
                Id: slug,
                Name: string.IsNullOrWhiteSpace(dto.Name) ? slug : dto.Name.Trim(),
                Region: string.IsNullOrWhiteSpace(dto.Region) ? "europe" : dto.Region.Trim(),
                Kind: ParsePortKind(dto.Kind, slug),
                LatDeg: dto.Lat,
                LonDeg: dto.Lon,
                EastMeters: dto.EastMeters,
                NorthMeters: dto.NorthMeters,
                ApproachLatDeg: dto.ApproachLat,
                ApproachLonDeg: dto.ApproachLon,
                ApproachEastMeters: dto.ApproachEastMeters,
                ApproachNorthMeters: dto.ApproachNorthMeters,
                MaxDraftMeters: dto.MaxDraftM,
                DefaultFaction: MaritimeLaneCatalog.ParseFaction(dto.Faction),
                FactionOverride: dto.FactionOverride,
                ActiveFromPacked: fromPacked,
                ActiveToPacked: toPacked);
        }

        return new MaritimePortCatalog(ports);
    }

    private static MaritimePortKind ParsePortKind(string? kind, string slug) =>
        (kind ?? string.Empty).Trim().ToLowerInvariant() switch
        {
            "commercialport" or "commercial" or "" => MaritimePortKind.CommercialPort,
            "navalbase" or "naval" => MaritimePortKind.NavalBase,
            "fishingharbour" or "fishing" => MaritimePortKind.FishingHarbour,
            "anchorage" => MaritimePortKind.Anchorage,
            _ => throw new InvalidDataException($"maritime_ports.json port '{slug}' has unknown kind '{kind}'."),
        };
}

internal sealed class MaritimePortFile
{
    public int Version { get; init; }
    public MaritimePortDto[]? Ports { get; init; }
}

internal sealed class MaritimePortDto
{
    public uint PortId { get; init; }
    public string? Id { get; init; }
    public string? Name { get; init; }
    public string? Region { get; init; }
    public string? Kind { get; init; }
    public double Lat { get; init; }
    public double Lon { get; init; }
    public double EastMeters { get; init; }
    public double NorthMeters { get; init; }
    public double ApproachLat { get; init; }
    public double ApproachLon { get; init; }
    public double ApproachEastMeters { get; init; }
    public double ApproachNorthMeters { get; init; }
    public double MaxDraftM { get; init; } = 10.0;
    public string? Faction { get; init; }
    public bool FactionOverride { get; init; }
    public string? ActiveFrom { get; init; }
    public string? ActiveTo { get; init; }
}

[JsonSerializable(typeof(MaritimePortFile))]
[JsonSourceGenerationOptions(
    PropertyNameCaseInsensitive = true,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true)]
internal sealed partial class MaritimePortJsonContext : JsonSerializerContext;
