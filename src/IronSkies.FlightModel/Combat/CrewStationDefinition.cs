using System.Text.Json;
using System.Text.Json.Serialization;
using IronSkies.FlightModel.Math;

namespace IronSkies.FlightModel.Combat;

/// <summary>Functional role of a playable crew station on an aircraft (Spec 0095 / ADR-0046).</summary>
public enum CrewStationKind : byte
{
    Pilot = 0,
    Bombardier = 1,
    Gunner = 2,
    Observer = 3,
}

/// <summary>Ammunition feed architecture for a defensive gun mount (Spec 0095).</summary>
public enum GunFeedKind : byte
{
    Belt = 0,
    Drum = 1,
}

/// <summary>Physical or collimated optical gun sight installed on a defensive mount (Spec 0095).</summary>
public enum GunSightKind : byte
{
    RingAndBead = 0,
    SpiderSight = 1,
    WeathervaneRing = 2,
    IronPost = 3,
    ReflectorFixed = 4,
    ComputingGyro = 5,
}

/// <summary>AI rules of engagement for unmanned defensive mounts (Spec 0095).</summary>
public enum GunnerRoe : byte
{
    FireAtWill = 0,
    HoldFire = 1,
}

/// <summary>AI defensive opening-fire range band (Spec 0095: Close = 350 m, Normal = 650 m, Long = 1000 m).</summary>
public enum GunnerRangeBand : byte
{
    Close = 0,
    Normal = 1,
    Long = 2,
}

/// <summary>
/// Normalized top-down aircraft planform coordinate for the Crew Station Schematic UI.
/// <c>X</c> runs port (0.0) to starboard (1.0); <c>Y</c> runs nose (0.0) to tail (1.0).
/// </summary>
public readonly record struct PlanformNormPos(double X, double Y)
{
    public bool IsFinite => double.IsFinite(X) && double.IsFinite(Y);
    public bool IsInUnitSquare => IsFinite && X >= 0.0 && X <= 1.0 && Y >= 0.0 && Y <= 1.0;
}

/// <summary>
/// Immutable descriptor for one crew station (Pilot, Bombardier, Gunner, or Observer)
/// assembled into a per-aircraft <see cref="CrewManifest"/> (Spec 0095 / ADR-0046).
/// </summary>
public sealed class CrewStationDefinition
{
    /// <summary>Canonical station identifier (e.g. <c>pilot</c>, <c>bombardier</c>, <c>top</c>, <c>navigator</c>).</summary>
    public required string Id { get; init; }

    /// <summary>Station kind (<see cref="CrewStationKind"/>).</summary>
    public CrewStationKind Kind { get; init; }

    /// <summary>Alias for <see cref="Kind"/> matching ADR-0046 naming.</summary>
    public CrewStationKind StationKind => Kind;

    /// <summary>29-locale display key (e.g. <c>crew.station.pilot</c>, <c>crew.station.top</c>).</summary>
    public required string DisplayNameKey { get; init; }

    /// <summary>
    /// True when entering this station leaves the pilot seat and requires Spec 0069 level
    /// autopilot handoff while airborne; false for Pilot and single-seat pilot-operated sights.
    /// </summary>
    public bool RequiresLeavingPilotSeat { get; init; }

    /// <summary>
    /// Crewman identifier linking dual-role positions (e.g. B-17G Bombardier + Chin turret)
    /// so killing one crewman locks out every station they man.
    /// </summary>
    public required string CrewMemberId { get; init; }

    /// <summary>Dense 0-based bit index assigned by <see cref="CrewManifest"/> for O(1) bitmask queries.</summary>
    public int CrewMemberIndex { get; init; }

    /// <summary>Index into <see cref="GunnerSystem"/> mounts for <see cref="CrewStationKind.Gunner"/>, or <c>-1</c>.</summary>
    public int LinkedMountIndex { get; init; } = -1;

    /// <summary>Normalized top-down schematic position in <c>[0, 1] × [0, 1]</c>.</summary>
    public PlanformNormPos PlanformNormPos { get; init; } = new(0.5, 0.5);

    /// <summary>True for open-air / open-window stations exposed directly to slipstream wind and acoustics.</summary>
    public bool IsOpenSlipstream { get; init; }

    /// <summary>Optional body-frame eye datum (m, +X forward, +Y right, +Z down) for non-gun interior views.</summary>
    public Vec3? EyeBody { get; init; }

    /// <summary>True when an observer station reuses the aircraft's main <c>*_cockpit.glb</c> scene.</summary>
    public bool UsesSharedCockpit { get; init; }
}

/// <summary>
/// One station declaration or metadata override loaded from an optional per-aircraft <c>crew.json</c>.
/// </summary>
public sealed class CrewStationConfigEntry
{
    public required string Id { get; init; }
    public CrewStationKind? Kind { get; init; }
    public string? DisplayNameKey { get; init; }
    public string? CrewMemberId { get; init; }
    public bool? RequiresLeavingPilotSeat { get; init; }
    public PlanformNormPos? PlanformNormPos { get; init; }
    public bool? IsOpenSlipstream { get; init; }
    public Vec3? EyeBody { get; init; }
    public bool UsesSharedCockpit { get; init; }
}

/// <summary>Optional per-aircraft <c>crew.json</c> payload declaring observer seats and metadata overrides.</summary>
public sealed class CrewConfig
{
    public CrewStationConfigEntry[] Stations { get; init; } = Array.Empty<CrewStationConfigEntry>();
}

/// <summary>
/// Engine-free source-generated JSON loader for optional per-aircraft <c>crew.json</c> files.
/// </summary>
public static class CrewConfigLoader
{
    /// <summary>Loads <c>crew.json</c> from an aircraft directory; returns <see langword="null"/> if absent.</summary>
    public static CrewConfig? LoadFromDirectory(string directory)
    {
        string path = Path.Combine(directory, "crew.json");
        if (!File.Exists(path))
        {
            return null;
        }

        return Parse(File.ReadAllText(path));
    }

    /// <summary>Parses a <c>crew.json</c> payload into a validated <see cref="CrewConfig"/>.</summary>
    public static CrewConfig Parse(string json)
    {
        CrewConfigDto? dto = JsonSerializer.Deserialize(json, CrewConfigJsonContext.Default.CrewConfigDto)
            ?? throw new InvalidDataException("crew.json is empty.");

        int stationCount = dto.Stations?.Length ?? 0;
        int observerCount = dto.Observers?.Length ?? 0;
        if (stationCount + observerCount == 0)
        {
            return new CrewConfig();
        }

        var entries = new CrewStationConfigEntry[stationCount + observerCount];
        var seen = new HashSet<string>(StringComparer.Ordinal);
        int cursor = 0;

        if (dto.Stations is not null)
        {
            for (int i = 0; i < dto.Stations.Length; i++)
            {
                entries[cursor++] = ConvertEntry(dto.Stations[i], i, defaultKind: null, seen);
            }
        }

        if (dto.Observers is not null)
        {
            for (int i = 0; i < dto.Observers.Length; i++)
            {
                entries[cursor++] = ConvertEntry(dto.Observers[i], i, defaultKind: CrewStationKind.Observer, seen);
            }
        }

        return new CrewConfig { Stations = entries };
    }

    private static CrewStationConfigEntry ConvertEntry(
        CrewStationDto row,
        int index,
        CrewStationKind? defaultKind,
        HashSet<string> seen)
    {
        if (string.IsNullOrWhiteSpace(row.Id))
        {
            throw new InvalidDataException($"crew.json station[{index}] is missing 'id'.");
        }

        string id = row.Id.Trim();
        if (!seen.Add(id))
        {
            throw new InvalidDataException($"crew.json contains duplicate station id '{id}'.");
        }

        CrewStationKind? kind = string.IsNullOrWhiteSpace(row.Kind)
            ? defaultKind
            : ParseKind(row.Kind);

        PlanformNormPos? pos = null;
        if (row.PlanformNormPos is not null)
        {
            if (row.PlanformNormPos.Length != 2)
            {
                throw new InvalidDataException($"crew.json station '{id}' planformNormPos must be [x, y].");
            }

            var candidate = new PlanformNormPos(row.PlanformNormPos[0], row.PlanformNormPos[1]);
            if (!candidate.IsInUnitSquare)
            {
                throw new InvalidDataException($"crew.json station '{id}' planformNormPos must be finite in [0, 1].");
            }

            pos = candidate;
        }

        Vec3? eyeBody = null;
        if (row.EyeBody is not null)
        {
            if (row.EyeBody.Length != 3)
            {
                throw new InvalidDataException($"crew.json station '{id}' eyeBody must be [x, y, z].");
            }

            var v = new Vec3(row.EyeBody[0], row.EyeBody[1], row.EyeBody[2]);
            if (!v.IsFinite)
            {
                throw new InvalidDataException($"crew.json station '{id}' eyeBody must be finite.");
            }

            eyeBody = v;
        }

        return new CrewStationConfigEntry
        {
            Id = id,
            Kind = kind,
            DisplayNameKey = string.IsNullOrWhiteSpace(row.DisplayNameKey) ? null : row.DisplayNameKey.Trim(),
            CrewMemberId = string.IsNullOrWhiteSpace(row.CrewMemberId) ? null : row.CrewMemberId.Trim(),
            RequiresLeavingPilotSeat = row.RequiresLeavingPilotSeat,
            PlanformNormPos = pos,
            IsOpenSlipstream = row.IsOpenSlipstream,
            EyeBody = eyeBody,
            UsesSharedCockpit = row.UsesSharedCockpit,
        };
    }

    private static CrewStationKind ParseKind(string raw)
    {
        string normalized = raw.Trim().ToLowerInvariant().Replace("-", "").Replace("_", "").Replace(" ", "");
        return normalized switch
        {
            "pilot" => CrewStationKind.Pilot,
            "bombardier" or "bombaimer" => CrewStationKind.Bombardier,
            "gunner" => CrewStationKind.Gunner,
            "observer" or "navigator" or "copilot" or "radar" or "radarop" or "astrodome" => CrewStationKind.Observer,
            _ => throw new InvalidDataException($"crew.json: unknown station kind '{raw}'."),
        };
    }
}

internal sealed class CrewConfigDto
{
    public CrewStationDto[]? Stations { get; init; }
    public CrewStationDto[]? Observers { get; init; }
}

internal sealed class CrewStationDto
{
    public string? Id { get; init; }
    public string? Kind { get; init; }
    public string? DisplayNameKey { get; init; }
    public string? CrewMemberId { get; init; }
    public bool? RequiresLeavingPilotSeat { get; init; }
    public double[]? PlanformNormPos { get; init; }
    public bool? IsOpenSlipstream { get; init; }
    public double[]? EyeBody { get; init; }
    public bool UsesSharedCockpit { get; init; }
}

[JsonSourceGenerationOptions(PropertyNameCaseInsensitive = true)]
[JsonSerializable(typeof(CrewConfigDto))]
internal partial class CrewConfigJsonContext : JsonSerializerContext
{
}
