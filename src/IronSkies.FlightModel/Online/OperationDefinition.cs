using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.Json;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Historical airfield operational tier controlling which aircraft classes stage from it.</summary>
public enum AirfieldTier : byte { Forward = 0, Tactical = 1, Strategic = 2 }

/// <summary>Bitmask of spawn modes enabled at an operation airfield.</summary>
[Flags]
public enum SpawnModeFlags : byte { None = 0, Apron = 1 << 0, Runway = 1 << 1, AirGate = 1 << 2 }

/// <summary>Category of a static operation target tied to theatre victory tickets.</summary>
public enum StaticTargetKind : byte
{
    StrategicFacility = 0, AirfieldInfra = 1, Bridge = 2, Dam = 3, RailYard = 4, AaaRadar = 5,
}

/// <summary>Physical corridor type feeding a rear-to-front online logistics link (Spec 0129).</summary>
public enum LogisticsCorridorKind : byte
{
    Road = 0,
    Rail = 1,
    Sea = 2,
}

/// <summary>Directed rear-to-front supply link feeding one or more operation airfields (Spec 0129).</summary>
public sealed record OperationLogisticsLink(
    string Id,
    string Coalition,
    LogisticsCorridorKind CorridorKind,
    string SourceTargetId,
    string[] TargetAirfieldIds,
    string BridgeTargetId = "",
    bool RailCuttable = false,
    double NominalRatePerMinute = 4.0,
    double RepairSeconds = 900.0);

/// <summary>WGS84 bounding box for an operation's Active Operations (AO) focus zone.</summary>
public readonly record struct OperationAoBounds(double MinLat, double MaxLat, double MinLon, double MaxLon)
{
    public double CenterLat => 0.5 * (MinLat + MaxLat);
    public double CenterLon => 0.5 * (MinLon + MaxLon);
    public bool Contains(double lat, double lon) => lat >= MinLat && lat <= MaxLat && lon >= MinLon && lon <= MaxLon;
}

/// <summary>Seasonal/synoptic weather configuration bound to an operation.</summary>
public sealed record OperationWeatherConfig(string Preset, ulong SemiDynamicSeed, bool Evolving = true);

/// <summary>Coalition definition and victory parameters for an operation.</summary>
public sealed record OperationCoalitionDef(string Id, string DisplayName, int InitialTickets, int SectorGoal = 0);

/// <summary>Optional high-altitude rear ingress gate for heavy bombers / strategic flights.</summary>
public sealed record AirSpawnGateDef(double Lat, double Lon, double AltitudeM, double HeadingDeg, double SpeedMs);

/// <summary>Per-airfield aircraft eligibility, allowed loadouts, and stock/replenishment pool.</summary>
public sealed record OperationPlaneEntry(
    string AircraftId, string[] AllowedLoadouts, int MaxStock = -1, double ReplenishSeconds = 0.0)
{
    /// <summary>True for unlimited workhorse types (<see cref="MaxStock"/> == -1).</summary>
    public bool IsUnlimited => MaxStock < 0;

    /// <summary>
    /// True if <paramref name="loadoutName"/> is permitted. Empty <see cref="AllowedLoadouts"/>
    /// permits all loadouts in <c>loadouts.json</c>; non-empty restricts to listed names (<c>""</c> = clean).
    /// </summary>
    public bool IsLoadoutAllowed(string? loadoutName)
    {
        if (AllowedLoadouts.Length == 0) return true;
        string normalized = (loadoutName ?? string.Empty).Trim();
        for (int i = 0; i < AllowedLoadouts.Length; i++)
            if (string.Equals(AllowedLoadouts[i], normalized, StringComparison.OrdinalIgnoreCase)) return true;
        return false;
    }
}

/// <summary>Operation airfield assignment, spawn permissions, optional air-gate, and planeset.</summary>
public sealed record OperationAirfieldDef(
    string AirfieldId, string Coalition, AirfieldTier Tier, SpawnModeFlags SpawnModes,
    AirSpawnGateDef? AirSpawnGate, OperationPlaneEntry[] Planeset)
{
    public OperationPlaneEntry? FindPlane(string? aircraftId)
    {
        if (string.IsNullOrWhiteSpace(aircraftId)) return null;
        string trimmed = aircraftId.Trim();
        for (int i = 0; i < Planeset.Length; i++)
            if (string.Equals(Planeset[i].AircraftId, trimmed, StringComparison.OrdinalIgnoreCase)) return Planeset[i];
        return null;
    }
}

/// <summary>Frontline control sector displayed on the Ready Room / Kneeboard map.</summary>
public sealed record OperationSectorDef(
    string Id, string Name, string Owner, bool Contested,
    double Lat, double Lon, double RadiusKm, string[] AirfieldIds);

/// <summary>Static strategic, airfield, bridge, dam, railyard, or AAA/radar objective.</summary>
public sealed record OperationStaticTargetDef(
    string Id, string Name, StaticTargetKind Kind, string Coalition, int FacilityId, int AaaSiteId,
    double Lat, double Lon, int TicketValue, string SectorId = "", string AirfieldId = "", double RadiusMeters = 250.0);

/// <summary>
/// Immutable data-driven Theatre Operation definition (ADR-0063 / Spec 0127).
/// Pure engine-free schema validated on load.
/// </summary>
public sealed record OperationDefinition(
    int Version, string Id, string Title, string TitleKey, string BriefingKey, string Theatre,
    MissionDate MissionDate, double UtcStartHour, double DurationSeconds, double DebriefSeconds,
    OperationAoBounds AoBounds, OperationWeatherConfig Weather, OperationCoalitionDef[] Coalitions,
    OperationAirfieldDef[] Airfields, OperationSectorDef[] Sectors, OperationStaticTargetDef[] StaticTargets,
    IReadOnlyList<OperationLogisticsLink>? LogisticsLinks = null,
    OnlineMissionProfile MissionProfile = OnlineMissionProfile.TheatreOps,
    OnlinePlayMode DefaultPlayMode = OnlinePlayMode.Competitive,
    string DefaultCoopCoalition = "",
    OperationAiTuning? AiTuning = null,
    OnlineMissionPace? MissionPace = null)
{
    public const int CurrentSchemaVersion = 1;
    public const int MaxCoalitions = 4;
    public const int MaxAirfields = 64;
    public const int MaxPlanesPerAirfield = 48;
    public const int MaxLoadoutsPerPlane = 24;
    public const int MaxSectors = 64;
    public const int MaxStaticTargets = 128;
    public const int MaxLogisticsLinks = 128;
    public const double MinLogisticsRepairSeconds = 60.0;
    public const double DefaultLogisticsNominalRatePerMinute = 4.0;
    public const double DefaultLogisticsRepairSeconds = 900.0;

    /// <summary>Effective AI/wave/spawn tuning, falling back to canonical defaults for <see cref="MissionProfile"/>.</summary>
    public OperationAiTuning EffectiveAiTuning => AiTuning ?? OperationAiTuning.DefaultsFor(MissionProfile);

    /// <summary>Effective player-facing pace tier (explicit <see cref="MissionPace"/> or derived from profile &amp; duration).</summary>
    public OnlineMissionPace EffectiveMissionPace =>
        MissionPace ?? OnlineMissionModeHelpers.DefaultPaceFor(MissionProfile, DurationSeconds);

    /// <summary>Resolves the human coalition ID for Co-op mode (requested override -> op default -> first coalition).</summary>
    public string ResolveEffectiveCoopCoalition(string? requested = null)
    {
        if (!string.IsNullOrWhiteSpace(requested))
        {
            int reqIdx = FindCoalitionIndex(requested);
            if (reqIdx >= 0) return Coalitions[reqIdx].Id;
        }

        if (!string.IsNullOrWhiteSpace(DefaultCoopCoalition))
        {
            int defIdx = FindCoalitionIndex(DefaultCoopCoalition);
            if (defIdx >= 0) return Coalitions[defIdx].Id;
        }

        return Coalitions.Length > 0 ? Coalitions[0].Id : string.Empty;
    }

    /// <summary>
    /// Deterministically resolves the mission-assigned sortie (airfield, aircraft, loadout, spawn kind)
    /// for <paramref name="coalitionId"/> in Blitz / assigned-aircraft operations (Spec 0185).
    /// </summary>
    public bool TryResolveAssignedSortie(
        string? coalitionId,
        out string airfieldId,
        out string aircraftId,
        out string loadoutName,
        out SpawnKind spawnKind)
    {
        airfieldId = string.Empty;
        aircraftId = string.Empty;
        loadoutName = string.Empty;
        spawnKind = EffectiveAiTuning.PreferredDefaultSpawn;

        int colIdx = FindCoalitionIndex(coalitionId);
        if (colIdx < 0) return false;
        string canonical = Coalitions[colIdx].Id;

        OperationAirfieldDef? best = null;
        for (int i = 0; i < Airfields.Length; i++)
        {
            OperationAirfieldDef af = Airfields[i];
            if (!string.Equals(af.Coalition, canonical, StringComparison.OrdinalIgnoreCase) || af.Planeset.Length == 0)
                continue;
            bool hasGate = (af.SpawnModes & SpawnModeFlags.AirGate) != 0 && af.AirSpawnGate is not null;
            if (best is null
                || (hasGate && ((best.SpawnModes & SpawnModeFlags.AirGate) == 0 || best.AirSpawnGate is null))
                || (hasGate == ((best.SpawnModes & SpawnModeFlags.AirGate) != 0 && best.AirSpawnGate is not null) && af.Tier < best.Tier))
            {
                best = af;
            }
        }

        if (best is null) return false;
        OperationPlaneEntry plane = best.Planeset[0];
        airfieldId = best.AirfieldId;
        aircraftId = plane.AircraftId;
        loadoutName = plane.AllowedLoadouts.Length == 0 || plane.IsLoadoutAllowed(string.Empty)
            ? string.Empty
            : plane.AllowedLoadouts[0];
        if (spawnKind == SpawnKind.AirSpawnGate && ((best.SpawnModes & SpawnModeFlags.AirGate) == 0 || best.AirSpawnGate is null))
            spawnKind = (best.SpawnModes & SpawnModeFlags.Runway) != 0 ? SpawnKind.RunwayThreshold : SpawnKind.ApronPad;
        return true;
    }

    /// <summary>
    /// Computes the minimum flight time (seconds) from a coalition's airborne <c>airSpawnGate</c>
    /// to its nearest defended static target (used to enforce the Blitz &lt;= 40 s proximity invariant).
    /// </summary>
    public bool TryComputeMinSpawnToTargetSeconds(string? defenderCoalitionId, out double minSeconds)
    {
        minSeconds = double.PositiveInfinity;
        int colIdx = FindCoalitionIndex(defenderCoalitionId);
        if (colIdx < 0) return false;
        string canonical = Coalitions[colIdx].Id;

        for (int a = 0; a < Airfields.Length; a++)
        {
            OperationAirfieldDef af = Airfields[a];
            if (!string.Equals(af.Coalition, canonical, StringComparison.OrdinalIgnoreCase)
                || (af.SpawnModes & SpawnModeFlags.AirGate) == 0
                || af.AirSpawnGate is not { } gate
                || gate.SpeedMs <= 1.0)
                continue;

            for (int t = 0; t < StaticTargets.Length; t++)
            {
                OperationStaticTargetDef st = StaticTargets[t];
                if (!string.Equals(st.Coalition, canonical, StringComparison.OrdinalIgnoreCase)) continue;
                double distM = SpawnSlotManager.HorizontalDistanceMeters(gate.Lat, gate.Lon, st.Lat, st.Lon);
                double sec = distM / gate.SpeedMs;
                if (sec < minSeconds) minSeconds = sec;
            }
        }

        return double.IsFinite(minSeconds);
    }

    public int FindCoalitionIndex(string? coalitionId)
    {
        if (string.IsNullOrWhiteSpace(coalitionId)) return -1;
        string trimmed = coalitionId.Trim();
        for (int i = 0; i < Coalitions.Length; i++)
            if (string.Equals(Coalitions[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    public int FindAirfieldIndex(string? airfieldId)
    {
        if (string.IsNullOrWhiteSpace(airfieldId)) return -1;
        string trimmed = airfieldId.Trim();
        for (int i = 0; i < Airfields.Length; i++)
            if (string.Equals(Airfields[i].AirfieldId, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    public OperationAirfieldDef? FindAirfield(string? airfieldId)
    {
        int idx = FindAirfieldIndex(airfieldId);
        return idx >= 0 ? Airfields[idx] : null;
    }

    public int FindSectorIndex(string? sectorId)
    {
        if (string.IsNullOrWhiteSpace(sectorId)) return -1;
        string trimmed = sectorId.Trim();
        for (int i = 0; i < Sectors.Length; i++)
            if (string.Equals(Sectors[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    public int FindStaticTargetIndex(string? targetId)
    {
        if (string.IsNullOrWhiteSpace(targetId)) return -1;
        string trimmed = targetId.Trim();
        for (int i = 0; i < StaticTargets.Length; i++)
            if (string.Equals(StaticTargets[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    public static bool TryParseCorridorKind(string? raw, out LogisticsCorridorKind kind)
    {
        kind = LogisticsCorridorKind.Road;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "road": kind = LogisticsCorridorKind.Road; return true;
            case "rail": kind = LogisticsCorridorKind.Rail; return true;
            case "sea": kind = LogisticsCorridorKind.Sea; return true;
            default: return false;
        }
    }

    public static string FormatCorridorKind(LogisticsCorridorKind kind) => kind switch
    {
        LogisticsCorridorKind.Rail => "rail",
        LogisticsCorridorKind.Sea => "sea",
        _ => "road",
    };

    /// <summary>
    /// Returns explicit <see cref="LogisticsLinks"/> when configured, or deterministically synthesizes
    /// rear-to-forward supply links per coalition for backward compatibility with legacy operation JSONs.
    /// </summary>
    public static IReadOnlyList<OperationLogisticsLink> ResolveLogisticsLinks(OperationDefinition op)
    {
        ArgumentNullException.ThrowIfNull(op);
        if (op.LogisticsLinks is { Count: > 0 } explicitLinks) return explicitLinks;
        return SynthesizeDefaultLogisticsLinks(op.Coalitions, op.Airfields, op.StaticTargets);
    }

    public static bool TryParseTier(string? raw, out AirfieldTier tier)
    {
        tier = AirfieldTier.Forward;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "forward": tier = AirfieldTier.Forward; return true;
            case "tactical": tier = AirfieldTier.Tactical; return true;
            case "strategic": tier = AirfieldTier.Strategic; return true;
            default: return false;
        }
    }

    public static string FormatTier(AirfieldTier tier) => tier switch
    {
        AirfieldTier.Tactical => "tactical",
        AirfieldTier.Strategic => "strategic",
        _ => "forward",
    };

    public static bool TryParseSpawnMode(string? raw, out SpawnModeFlags flag)
    {
        flag = SpawnModeFlags.None;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "apron": case "apron_pad": flag = SpawnModeFlags.Apron; return true;
            case "runway": case "runway_threshold": flag = SpawnModeFlags.Runway; return true;
            case "air_gate": case "air_spawn_gate": flag = SpawnModeFlags.AirGate; return true;
            default: return false;
        }
    }

    public static bool TryParseStaticTargetKind(string? raw, out StaticTargetKind kind)
    {
        kind = StaticTargetKind.StrategicFacility;
        if (string.IsNullOrWhiteSpace(raw)) return false;
        switch (raw.Trim().ToLowerInvariant())
        {
            case "strategic_facility": kind = StaticTargetKind.StrategicFacility; return true;
            case "airfield_infra": kind = StaticTargetKind.AirfieldInfra; return true;
            case "bridge": kind = StaticTargetKind.Bridge; return true;
            case "dam": kind = StaticTargetKind.Dam; return true;
            case "rail_yard": kind = StaticTargetKind.RailYard; return true;
            case "aaa_radar": kind = StaticTargetKind.AaaRadar; return true;
            default: return false;
        }
    }

    public static string FormatStaticTargetKind(StaticTargetKind kind) => kind switch
    {
        StaticTargetKind.AirfieldInfra => "airfield_infra",
        StaticTargetKind.Bridge => "bridge",
        StaticTargetKind.Dam => "dam",
        StaticTargetKind.RailYard => "rail_yard",
        StaticTargetKind.AaaRadar => "aaa_radar",
        _ => "strategic_facility",
    };

    public static bool TryParse(string json, out OperationDefinition? definition, out string error)
    {
        try { definition = Parse(json); error = string.Empty; return true; }
        catch (Exception ex) when (ex is JsonException or FormatException or InvalidOperationException or ArgumentException)
        {
            definition = null;
            error = ex.Message;
            return false;
        }
    }

    public static OperationDefinition Parse(string json)
    {
        if (string.IsNullOrWhiteSpace(json)) throw new JsonException("Operation JSON is empty.");
        using JsonDocument doc = JsonDocument.Parse(json);
        JsonElement root = doc.RootElement;
        if (root.ValueKind != JsonValueKind.Object) throw new JsonException("Operation root must be a JSON object.");

        int version = RequireInt(root, "version");
        if (version != CurrentSchemaVersion)
            throw new JsonException($"Unsupported operation schema version {version} (expected {CurrentSchemaVersion}).");

        string id = RequireSlug(root, "id", 64);
        string title = RequireString(root, "title", 128);
        string titleKey = OptionalString(root, "titleKey", 128);
        string briefingKey = OptionalString(root, "briefingKey", 128);
        string theatre = RequireString(root, "theatre", 64);

        string dateRaw = RequireString(root, "missionDate", 16);
        if (dateRaw.Length != 10 || !MissionDate.TryParse(dateRaw, out MissionDate missionDate))
            throw new JsonException($"Operation '{id}' has invalid ISO missionDate '{dateRaw}' (expected YYYY-MM-DD).");

        double utcStartHour = RequireFiniteDouble(root, "utcStartHour");
        if (utcStartHour < 0.0 || utcStartHour >= 24.0)
            throw new JsonException($"Operation '{id}' utcStartHour {utcStartHour} out of range [0, 24).");

        double durationSeconds = RequireFiniteDouble(root, "durationSeconds");
        if (durationSeconds <= 0.0 || durationSeconds > 604_800.0)
            throw new JsonException($"Operation '{id}' durationSeconds {durationSeconds} must be in (0, 604800].");

        double debriefSeconds = root.TryGetProperty("debriefSeconds", out JsonElement debEl)
            ? ReadFiniteDouble(debEl, "debriefSeconds") : 60.0;
        if (debriefSeconds < 0.0 || debriefSeconds > 3600.0)
            throw new JsonException($"Operation '{id}' debriefSeconds {debriefSeconds} must be in [0, 3600].");

        OperationAoBounds aoBounds = ParseAoBounds(id, root);
        OperationWeatherConfig weather = ParseWeather(id, root);
        OperationCoalitionDef[] coalitions = ParseCoalitions(id, root, out HashSet<string> coalitionIds);
        OperationAirfieldDef[] airfields = ParseAirfields(id, root, coalitionIds, out HashSet<string> airfieldIds);
        OperationSectorDef[] sectors = ParseSectors(id, root, coalitionIds, airfieldIds, out HashSet<string> sectorIds);
        OperationStaticTargetDef[] staticTargets = ParseStaticTargets(id, root, coalitionIds, sectorIds, airfieldIds);
        OperationLogisticsLink[] logisticsLinks = ParseLogisticsLinks(id, root, coalitions, coalitionIds, airfields, staticTargets);
        OnlineMissionProfile missionProfile = ParseMissionProfile(id, root);
        OnlinePlayMode defaultPlayMode = ParseDefaultPlayMode(id, root);
        string defaultCoopCoalition = OptionalString(root, "defaultCoopCoalition", 32);
        if (defaultCoopCoalition.Length > 0 && !coalitionIds.Contains(defaultCoopCoalition))
            throw new JsonException($"Operation '{id}' defaultCoopCoalition '{defaultCoopCoalition}' references unknown coalition.");
        OperationAiTuning? aiTuning = ParseAiTuning(id, root, missionProfile, coalitionIds);
        OnlineMissionPace? missionPace = ParseMissionPace(id, root);

        var op = new OperationDefinition(
            version, id, title, titleKey, briefingKey, theatre, missionDate,
            utcStartHour, durationSeconds, debriefSeconds, aoBounds, weather,
            coalitions, airfields, sectors, staticTargets, logisticsLinks,
            missionProfile, defaultPlayMode, defaultCoopCoalition, aiTuning, missionPace);
        Validate(op);
        return op;
    }

    public static void Validate(OperationDefinition op)
    {
        ArgumentNullException.ThrowIfNull(op);
        if (op.Coalitions.Length < 2 || op.Coalitions.Length > MaxCoalitions)
            throw new JsonException($"Operation '{op.Id}' must define 2..{MaxCoalitions} coalitions.");

        var afCount = new int[op.Coalitions.Length];
        var unlimitedCount = new int[op.Coalitions.Length];
        for (int i = 0; i < op.Airfields.Length; i++)
        {
            OperationAirfieldDef af = op.Airfields[i];
            int cIdx = op.FindCoalitionIndex(af.Coalition);
            if (cIdx < 0)
                throw new JsonException($"Operation '{op.Id}' airfield '{af.AirfieldId}' references unknown coalition '{af.Coalition}'.");
            afCount[cIdx]++;
            for (int p = 0; p < af.Planeset.Length; p++)
                if (af.Planeset[p].IsUnlimited) unlimitedCount[cIdx]++;
        }

        for (int c = 0; c < op.Coalitions.Length; c++)
        {
            OperationCoalitionDef col = op.Coalitions[c];
            if (afCount[c] < 1)
                throw new JsonException($"Operation '{op.Id}' coalition '{col.Id}' has no assigned airfields.");
            if (unlimitedCount[c] < 1)
                throw new JsonException($"Operation '{op.Id}' coalition '{col.Id}' must have at least one unlimited (maxStock = -1) aircraft.");
            if (col.SectorGoal > 0 && col.SectorGoal > op.Sectors.Length)
                throw new JsonException($"Operation '{op.Id}' coalition '{col.Id}' sectorGoal ({col.SectorGoal}) exceeds sector count ({op.Sectors.Length}).");
        }

        if (op.LogisticsLinks is { Count: > 0 } links)
        {
            if (links.Count > MaxLogisticsLinks)
                throw new JsonException($"Operation '{op.Id}' logisticsLinks exceeds {MaxLogisticsLinks}.");
            var seenLinkIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < links.Count; i++)
            {
                OperationLogisticsLink link = links[i];
                if (string.IsNullOrWhiteSpace(link.Id) || !seenLinkIds.Add(link.Id))
                    throw new JsonException($"Operation '{op.Id}' invalid or duplicate logistics link id '{link.Id}'.");
                int linkCol = op.FindCoalitionIndex(link.Coalition);
                if (linkCol < 0)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' unknown coalition '{link.Coalition}'.");
                if (link.SourceTargetId.Length > 0 && op.FindStaticTargetIndex(link.SourceTargetId) < 0)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' unknown sourceTargetId '{link.SourceTargetId}'.");
                if (link.BridgeTargetId.Length > 0 && op.FindStaticTargetIndex(link.BridgeTargetId) < 0)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' unknown bridgeTargetId '{link.BridgeTargetId}'.");
                if (link.TargetAirfieldIds is null || link.TargetAirfieldIds.Length == 0)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' must reference at least one target airfield.");
                for (int a = 0; a < link.TargetAirfieldIds.Length; a++)
                {
                    OperationAirfieldDef? af = op.FindAirfield(link.TargetAirfieldIds[a]);
                    if (af is null)
                        throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' unknown airfield '{link.TargetAirfieldIds[a]}'.");
                    if (op.FindCoalitionIndex(af.Coalition) != linkCol)
                        throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' airfield '{af.AirfieldId}' belongs to '{af.Coalition}', not '{link.Coalition}'.");
                }
                if (!double.IsFinite(link.NominalRatePerMinute) || link.NominalRatePerMinute <= 0.0)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' nominalRatePerMinute must be > 0.");
                if (!double.IsFinite(link.RepairSeconds) || link.RepairSeconds < MinLogisticsRepairSeconds)
                    throw new JsonException($"Operation '{op.Id}' logistics link '{link.Id}' repairSeconds must be >= {MinLogisticsRepairSeconds}.");
            }
        }

        if ((byte)op.MissionProfile > (byte)OnlineMissionProfile.BlitzWaveDefense)
            throw new JsonException($"Operation '{op.Id}' invalid missionProfile '{op.MissionProfile}'.");
        if (op.MissionPace is OnlineMissionPace paceVal && (byte)paceVal > (byte)OnlineMissionPace.Blitz)
            throw new JsonException($"Operation '{op.Id}' invalid missionPace '{paceVal}'.");
        if ((byte)op.DefaultPlayMode > (byte)OnlinePlayMode.Coop)
            throw new JsonException($"Operation '{op.Id}' invalid defaultPlayMode '{op.DefaultPlayMode}'.");
        if (!string.IsNullOrWhiteSpace(op.DefaultCoopCoalition) && op.FindCoalitionIndex(op.DefaultCoopCoalition) < 0)
            throw new JsonException($"Operation '{op.Id}' defaultCoopCoalition '{op.DefaultCoopCoalition}' references unknown coalition.");
        if (op.AiTuning is { } tuning)
        {
            if (tuning.BomberWaveSize < OperationAiTuning.MinBomberWaveSize || tuning.BomberWaveSize > OperationAiTuning.MaxBomberWaveSize)
                throw new JsonException($"Operation '{op.Id}' aiTuning.bomberWaveSize out of range.");
            if (tuning.MaxConcurrentBomberWaves < OperationAiTuning.MinConcurrentBomberWaves
                || tuning.MaxConcurrentBomberWaves > OperationAiTuning.MaxAllowedConcurrentBomberWaves)
                throw new JsonException($"Operation '{op.Id}' aiTuning.maxConcurrentBomberWaves out of range.");
            if (tuning.MaxConcurrentBomberWaves > 0 && tuning.BomberWaveSize < 1)
                throw new JsonException($"Operation '{op.Id}' aiTuning.bomberWaveSize must be >= 1 when maxConcurrentBomberWaves > 0.");
            if (!string.IsNullOrWhiteSpace(tuning.BomberAttackerCoalition) && op.FindCoalitionIndex(tuning.BomberAttackerCoalition) < 0)
                throw new JsonException($"Operation '{op.Id}' aiTuning.bomberAttackerCoalition '{tuning.BomberAttackerCoalition}' references unknown coalition.");
            if (!double.IsFinite(tuning.AirCombatTempoMultiplier)
                || tuning.AirCombatTempoMultiplier < OperationAiTuning.MinTempoMultiplier
                || tuning.AirCombatTempoMultiplier > OperationAiTuning.MaxTempoMultiplier)
                throw new JsonException($"Operation '{op.Id}' aiTuning.airCombatTempoMultiplier out of range.");
            if (tuning.AirKillTicketDrain < 0 || tuning.AirKillTicketDrain > OperationAiTuning.MaxAirKillTicketDrain)
                throw new JsonException($"Operation '{op.Id}' aiTuning.airKillTicketDrain out of range.");
            if ((byte)tuning.PreferredDefaultSpawn > (byte)SpawnKind.AirSpawnGate)
                throw new JsonException($"Operation '{op.Id}' aiTuning.preferredDefaultSpawn invalid.");
            if ((byte)tuning.AaaIntensity > (byte)OnlineAaaIntensity.Heavy)
                throw new JsonException($"Operation '{op.Id}' aiTuning.aaaIntensity invalid.");
            if (!double.IsFinite(tuning.AutoRespawnDelaySeconds) || tuning.AutoRespawnDelaySeconds < 0.0
                || tuning.AutoRespawnDelaySeconds > OperationAiTuning.MaxAllowedAutoRespawnDelaySeconds)
                throw new JsonException($"Operation '{op.Id}' aiTuning.autoRespawnDelaySeconds out of range.");
            if (!double.IsFinite(tuning.MaxSpawnToTargetSeconds) || tuning.MaxSpawnToTargetSeconds < 0.0
                || tuning.MaxSpawnToTargetSeconds > OperationAiTuning.MaxAllowedSpawnToTargetSeconds)
                throw new JsonException($"Operation '{op.Id}' aiTuning.maxSpawnToTargetSeconds out of range.");
        }
    }

    private static OperationAoBounds ParseAoBounds(string opId, JsonElement root)
    {
        if (!root.TryGetProperty("aoBounds", out JsonElement el) || el.ValueKind != JsonValueKind.Object)
            throw new JsonException($"Operation '{opId}' missing aoBounds object.");
        double minLat = RequireFiniteDouble(el, "minLat"), maxLat = RequireFiniteDouble(el, "maxLat");
        double minLon = RequireFiniteDouble(el, "minLon"), maxLon = RequireFiniteDouble(el, "maxLon");
        if (minLat < -90.0 || maxLat > 90.0 || minLat >= maxLat)
            throw new JsonException($"Operation '{opId}' invalid aoBounds latitude [{minLat}, {maxLat}].");
        if (minLon < -180.0 || maxLon > 180.0 || minLon >= maxLon)
            throw new JsonException($"Operation '{opId}' invalid aoBounds longitude [{minLon}, {maxLon}].");
        return new OperationAoBounds(minLat, maxLat, minLon, maxLon);
    }

    private static OperationWeatherConfig ParseWeather(string opId, JsonElement root)
    {
        if (!root.TryGetProperty("weather", out JsonElement el) || el.ValueKind != JsonValueKind.Object)
            throw new JsonException($"Operation '{opId}' missing weather object.");
        string preset = RequireString(el, "preset", 64);
        ulong seed = 0;
        if (el.TryGetProperty("semiDynamicSeed", out JsonElement seedEl) && seedEl.ValueKind != JsonValueKind.Null)
        {
            if (seedEl.ValueKind != JsonValueKind.Number || !seedEl.TryGetUInt64(out seed))
                throw new JsonException($"Operation '{opId}' weather.semiDynamicSeed must be a non-negative integer.");
        }

        bool evolving = !el.TryGetProperty("evolving", out JsonElement evEl) || evEl.GetBoolean();
        return new OperationWeatherConfig(preset, seed, evolving);
    }

    private static OperationCoalitionDef[] ParseCoalitions(string opId, JsonElement root, out HashSet<string> coalitionIds)
    {
        if (!root.TryGetProperty("coalitions", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
            throw new JsonException($"Operation '{opId}' missing coalitions array.");
        int count = arr.GetArrayLength();
        if (count < 2 || count > MaxCoalitions)
            throw new JsonException($"Operation '{opId}' coalitions count {count} must be in [2, {MaxCoalitions}].");

        coalitionIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var result = new OperationCoalitionDef[count];
        int i = 0;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) throw new JsonException($"Operation '{opId}' coalition[{i}] must be an object.");
            string cid = RequireSlug(item, "id", 32);
            if (!coalitionIds.Add(cid)) throw new JsonException($"Operation '{opId}' duplicate coalition id '{cid}'.");
            string displayName = RequireString(item, "displayName", 64);
            int initialTickets = RequireInt(item, "initialTickets");
            if (initialTickets <= 0 || initialTickets > 1_000_000)
                throw new JsonException($"Operation '{opId}' coalition '{cid}' initialTickets out of range.");
            int sectorGoal = item.TryGetProperty("sectorGoal", out JsonElement sgEl) && sgEl.ValueKind != JsonValueKind.Null
                ? ReadInt(sgEl, "sectorGoal") : 0;
            if (sectorGoal < 0 || sectorGoal > MaxSectors)
                throw new JsonException($"Operation '{opId}' coalition '{cid}' sectorGoal out of range.");
            result[i++] = new OperationCoalitionDef(cid, displayName, initialTickets, sectorGoal);
        }

        return result;
    }

    private static OperationAirfieldDef[] ParseAirfields(
        string opId, JsonElement root, HashSet<string> coalitionIds, out HashSet<string> airfieldIds)
    {
        if (!root.TryGetProperty("airfields", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
            throw new JsonException($"Operation '{opId}' missing airfields array.");
        int count = arr.GetArrayLength();
        if (count < 2 || count > MaxAirfields)
            throw new JsonException($"Operation '{opId}' airfields count {count} must be in [2, {MaxAirfields}].");

        airfieldIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var result = new OperationAirfieldDef[count];
        int i = 0;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) throw new JsonException($"Operation '{opId}' airfields[{i}] must be an object.");
            string afId = RequireSlug(item, "airfieldId", 64);
            if (!airfieldIds.Add(afId)) throw new JsonException($"Operation '{opId}' duplicate airfieldId '{afId}'.");
            string coalition = RequireSlug(item, "coalition", 32);
            if (!coalitionIds.Contains(coalition))
                throw new JsonException($"Operation '{opId}' airfield '{afId}' references unknown coalition '{coalition}'.");
            string tierRaw = RequireString(item, "tier", 24);
            if (!TryParseTier(tierRaw, out AirfieldTier tier))
                throw new JsonException($"Operation '{opId}' airfield '{afId}' invalid tier '{tierRaw}'.");

            SpawnModeFlags spawnModes = ParseSpawnModes(opId, afId, item);
            AirSpawnGateDef? gate = ParseAirSpawnGate(opId, afId, item);
            if ((spawnModes & SpawnModeFlags.AirGate) != 0 && gate is null)
                throw new JsonException($"Operation '{opId}' airfield '{afId}' enables air_gate without airSpawnGate.");
            result[i++] = new OperationAirfieldDef(afId, coalition, tier, spawnModes, gate, ParsePlaneset(opId, afId, item));
        }

        return result;
    }

    private static SpawnModeFlags ParseSpawnModes(string opId, string afId, JsonElement item)
    {
        if (!item.TryGetProperty("spawnModes", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' missing spawnModes array.");
        SpawnModeFlags flags = SpawnModeFlags.None;
        foreach (JsonElement modeEl in arr.EnumerateArray())
        {
            string? raw = modeEl.ValueKind == JsonValueKind.String ? modeEl.GetString() : null;
            if (!TryParseSpawnMode(raw, out SpawnModeFlags flag))
                throw new JsonException($"Operation '{opId}' airfield '{afId}' invalid spawn mode '{raw}'.");
            flags |= flag;
        }

        if (flags == SpawnModeFlags.None)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' must enable at least one spawn mode.");
        return flags;
    }

    private static AirSpawnGateDef? ParseAirSpawnGate(string opId, string afId, JsonElement item)
    {
        if (!item.TryGetProperty("airSpawnGate", out JsonElement el) || el.ValueKind == JsonValueKind.Null) return null;
        if (el.ValueKind != JsonValueKind.Object)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' airSpawnGate must be an object or null.");
        double lat = RequireFiniteDouble(el, "lat"), lon = RequireFiniteDouble(el, "lon");
        ValidateLatLon($"airSpawnGate on '{afId}'", lat, lon);
        double altM = RequireFiniteDouble(el, "altitudeM");
        if (altM <= 0.0 || altM > 20_000.0)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' airSpawnGate altitudeM out of range.");
        double hdg = NormalizeDegrees(RequireFiniteDouble(el, "headingDeg"));
        double speedMs = RequireFiniteDouble(el, "speedMs");
        if (speedMs < 20.0 || speedMs > 400.0)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' airSpawnGate speedMs out of range.");
        return new AirSpawnGateDef(lat, lon, altM, hdg, speedMs);
    }

    private static OperationPlaneEntry[] ParsePlaneset(string opId, string afId, JsonElement item)
    {
        if (!item.TryGetProperty("planeset", out JsonElement arr) || arr.ValueKind != JsonValueKind.Array)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' missing planeset array.");
        int count = arr.GetArrayLength();
        if (count < 1 || count > MaxPlanesPerAirfield)
            throw new JsonException($"Operation '{opId}' airfield '{afId}' planeset count {count} out of range.");

        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var entries = new OperationPlaneEntry[count];
        int i = 0;
        foreach (JsonElement pEl in arr.EnumerateArray())
        {
            if (pEl.ValueKind != JsonValueKind.Object) throw new JsonException($"Operation '{opId}' airfield '{afId}' planeset[{i}] must be an object.");
            string acId = RequireSlug(pEl, "aircraftId", 64);
            if (!seen.Add(acId)) throw new JsonException($"Operation '{opId}' airfield '{afId}' duplicate planeset '{acId}'.");
            string[] loadouts = ParseStringArray(pEl, "allowedLoadouts", MaxLoadoutsPerPlane, 64, allowEmptyItem: true);
            int maxStock = pEl.TryGetProperty("maxStock", out JsonElement msEl) && msEl.ValueKind != JsonValueKind.Null
                ? ReadInt(msEl, "maxStock") : -1;
            if (maxStock != -1 && (maxStock < 1 || maxStock > 10_000))
                throw new JsonException($"Operation '{opId}' airfield '{afId}' plane '{acId}' maxStock {maxStock} invalid.");
            double repS = pEl.TryGetProperty("replenishSeconds", out JsonElement repEl) && repEl.ValueKind != JsonValueKind.Null
                ? ReadFiniteDouble(repEl, "replenishSeconds") : 0.0;
            if (repS < 0.0 || repS > 86_400.0)
                throw new JsonException($"Operation '{opId}' airfield '{afId}' plane '{acId}' replenishSeconds invalid.");
            entries[i++] = new OperationPlaneEntry(acId, loadouts, maxStock, repS);
        }

        return entries;
    }

    private static OperationSectorDef[] ParseSectors(
        string opId, JsonElement root, HashSet<string> coalitionIds, HashSet<string> airfieldIds, out HashSet<string> sectorIds)
    {
        sectorIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        if (!root.TryGetProperty("sectors", out JsonElement arr) || arr.ValueKind == JsonValueKind.Null)
            return Array.Empty<OperationSectorDef>();
        if (arr.ValueKind != JsonValueKind.Array) throw new JsonException($"Operation '{opId}' sectors must be an array.");
        int count = arr.GetArrayLength();
        if (count > MaxSectors) throw new JsonException($"Operation '{opId}' sectors count {count} exceeds {MaxSectors}.");

        var result = new OperationSectorDef[count];
        int i = 0;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) throw new JsonException($"Operation '{opId}' sectors[{i}] must be an object.");
            string sid = RequireSlug(item, "id", 64);
            if (!sectorIds.Add(sid)) throw new JsonException($"Operation '{opId}' duplicate sector id '{sid}'.");
            string name = RequireString(item, "name", 96);
            string owner = OptionalString(item, "owner", 32);
            if (owner.Length > 0 && !coalitionIds.Contains(owner))
                throw new JsonException($"Operation '{opId}' sector '{sid}' unknown owner coalition '{owner}'.");
            bool contested = item.TryGetProperty("contested", out JsonElement cEl) && cEl.GetBoolean();
            double lat = RequireFiniteDouble(item, "lat"), lon = RequireFiniteDouble(item, "lon");
            ValidateLatLon($"sector '{sid}'", lat, lon);
            double radiusKm = RequireFiniteDouble(item, "radiusKm");
            if (radiusKm <= 0.0 || radiusKm > 500.0) throw new JsonException($"Operation '{opId}' sector '{sid}' radiusKm invalid.");
            string[] secAfs = ParseStringArray(item, "airfieldIds", MaxAirfields, 64, allowEmptyItem: false);
            for (int a = 0; a < secAfs.Length; a++)
                if (!airfieldIds.Contains(secAfs[a]))
                    throw new JsonException($"Operation '{opId}' sector '{sid}' airfield '{secAfs[a]}' not in operation airfields.");
            result[i++] = new OperationSectorDef(sid, name, owner, contested, lat, lon, radiusKm, secAfs);
        }

        return result;
    }

    private static OperationStaticTargetDef[] ParseStaticTargets(
        string opId, JsonElement root, HashSet<string> coalitionIds, HashSet<string> sectorIds, HashSet<string> airfieldIds)
    {
        if (!root.TryGetProperty("staticTargets", out JsonElement arr) || arr.ValueKind == JsonValueKind.Null)
            return Array.Empty<OperationStaticTargetDef>();
        if (arr.ValueKind != JsonValueKind.Array) throw new JsonException($"Operation '{opId}' staticTargets must be an array.");
        int count = arr.GetArrayLength();
        if (count > MaxStaticTargets) throw new JsonException($"Operation '{opId}' staticTargets exceeds {MaxStaticTargets}.");

        var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var result = new OperationStaticTargetDef[count];
        int i = 0;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object) throw new JsonException($"Operation '{opId}' staticTargets[{i}] must be an object.");
            string tid = RequireSlug(item, "id", 64);
            if (!seen.Add(tid)) throw new JsonException($"Operation '{opId}' duplicate static target id '{tid}'.");
            string name = RequireString(item, "name", 96);
            string kindRaw = RequireString(item, "kind", 32);
            if (!TryParseStaticTargetKind(kindRaw, out StaticTargetKind kind))
                throw new JsonException($"Operation '{opId}' target '{tid}' invalid kind '{kindRaw}'.");
            string coalition = RequireSlug(item, "coalition", 32);
            if (!coalitionIds.Contains(coalition))
                throw new JsonException($"Operation '{opId}' target '{tid}' unknown coalition '{coalition}'.");
            int facilityId = OptionalNonNegativeInt(item, "facilityId");
            int aaaSiteId = OptionalNonNegativeInt(item, "aaaSiteId");
            double lat = RequireFiniteDouble(item, "lat"), lon = RequireFiniteDouble(item, "lon");
            ValidateLatLon($"staticTarget '{tid}'", lat, lon);
            int ticketValue = RequireInt(item, "ticketValue");
            if (ticketValue < 0 || ticketValue > 100_000) throw new JsonException($"Operation '{opId}' target '{tid}' ticketValue out of range.");
            string sectorId = OptionalString(item, "sectorId", 64);
            if (sectorId.Length > 0 && !sectorIds.Contains(sectorId))
                throw new JsonException($"Operation '{opId}' target '{tid}' unknown sectorId '{sectorId}'.");
            string airfieldId = OptionalString(item, "airfieldId", 64);
            if (airfieldId.Length > 0 && !airfieldIds.Contains(airfieldId))
                throw new JsonException($"Operation '{opId}' target '{tid}' unknown airfieldId '{airfieldId}'.");
            double radiusM = item.TryGetProperty("radiusMeters", out JsonElement rEl) && rEl.ValueKind != JsonValueKind.Null
                ? ReadFiniteDouble(rEl, "radiusMeters") : 250.0;
            if (radiusM <= 0.0 || radiusM > 5000.0) throw new JsonException($"Operation '{opId}' target '{tid}' radiusMeters out of range.");
            result[i++] = new OperationStaticTargetDef(tid, name, kind, coalition, facilityId, aaaSiteId, lat, lon, ticketValue, sectorId, airfieldId, radiusM);
        }

        return result;
    }

    private static OperationLogisticsLink[] ParseLogisticsLinks(
        string opId, JsonElement root, OperationCoalitionDef[] coalitions, HashSet<string> coalitionIds,
        OperationAirfieldDef[] airfields, OperationStaticTargetDef[] staticTargets)
    {
        if (!root.TryGetProperty("logisticsLinks", out JsonElement arr) || arr.ValueKind == JsonValueKind.Null)
            return SynthesizeDefaultLogisticsLinks(coalitions, airfields, staticTargets);
        if (arr.ValueKind != JsonValueKind.Array)
            throw new JsonException($"Operation '{opId}' logisticsLinks must be an array.");
        int count = arr.GetArrayLength();
        if (count < 1 || count > MaxLogisticsLinks)
            throw new JsonException($"Operation '{opId}' logisticsLinks count {count} must be in [1, {MaxLogisticsLinks}].");

        var airfieldCoalition = new Dictionary<string, string>(airfields.Length, StringComparer.OrdinalIgnoreCase);
        for (int a = 0; a < airfields.Length; a++) airfieldCoalition[airfields[a].AirfieldId] = airfields[a].Coalition;
        var targetIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        for (int t = 0; t < staticTargets.Length; t++) targetIds.Add(staticTargets[t].Id);

        var seenIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var linksPerCoalition = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase);
        for (int c = 0; c < coalitions.Length; c++) linksPerCoalition[coalitions[c].Id] = 0;

        var result = new OperationLogisticsLink[count];
        int i = 0;
        foreach (JsonElement item in arr.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.Object)
                throw new JsonException($"Operation '{opId}' logisticsLinks[{i}] must be an object.");
            string lid = RequireSlug(item, "id", 64);
            if (!seenIds.Add(lid))
                throw new JsonException($"Operation '{opId}' duplicate logistics link id '{lid}'.");
            string coalition = RequireSlug(item, "coalition", 32);
            if (!coalitionIds.Contains(coalition))
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' unknown coalition '{coalition}'.");
            string kindRaw = RequireString(item, "corridorKind", 16);
            if (!TryParseCorridorKind(kindRaw, out LogisticsCorridorKind corridorKind))
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' invalid corridorKind '{kindRaw}'.");

            string sourceTargetId = OptionalString(item, "sourceTargetId", 64);
            if (sourceTargetId.Length > 0 && !targetIds.Contains(sourceTargetId))
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' unknown sourceTargetId '{sourceTargetId}'.");

            string[] targetAirfields = ParseStringArray(item, "targetAirfieldIds", MaxAirfields, 64, allowEmptyItem: false);
            if (targetAirfields.Length == 0)
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' targetAirfieldIds must not be empty.");
            var seenLinkAfs = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            for (int a = 0; a < targetAirfields.Length; a++)
            {
                if (!seenLinkAfs.Add(targetAirfields[a]))
                    throw new JsonException($"Operation '{opId}' logistics link '{lid}' duplicate target airfield '{targetAirfields[a]}'.");
                if (!airfieldCoalition.TryGetValue(targetAirfields[a], out string? afCol))
                    throw new JsonException($"Operation '{opId}' logistics link '{lid}' unknown airfield '{targetAirfields[a]}'.");
                if (!string.Equals(afCol, coalition, StringComparison.OrdinalIgnoreCase))
                    throw new JsonException($"Operation '{opId}' logistics link '{lid}' airfield '{targetAirfields[a]}' belongs to '{afCol}', not '{coalition}'.");
            }

            string bridgeTargetId = OptionalString(item, "bridgeTargetId", 64);
            if (bridgeTargetId.Length > 0 && !targetIds.Contains(bridgeTargetId))
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' unknown bridgeTargetId '{bridgeTargetId}'.");

            bool railCuttable = false;
            if (item.TryGetProperty("railCuttable", out JsonElement rcEl) && rcEl.ValueKind != JsonValueKind.Null)
            {
                if (rcEl.ValueKind != JsonValueKind.True && rcEl.ValueKind != JsonValueKind.False)
                    throw new JsonException($"Operation '{opId}' logistics link '{lid}' railCuttable must be a boolean.");
                railCuttable = rcEl.GetBoolean();
            }

            double nominalRate = RequireFiniteDouble(item, "nominalRatePerMinute");
            if (nominalRate <= 0.0 || nominalRate > 1000.0)
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' nominalRatePerMinute {nominalRate} must be in (0, 1000].");

            double repairSeconds = RequireFiniteDouble(item, "repairSeconds");
            if (repairSeconds < MinLogisticsRepairSeconds || repairSeconds > 86_400.0)
                throw new JsonException($"Operation '{opId}' logistics link '{lid}' repairSeconds {repairSeconds} must be in [{MinLogisticsRepairSeconds}, 86400].");

            linksPerCoalition[coalition] = linksPerCoalition[coalition] + 1;
            result[i++] = new OperationLogisticsLink(
                lid, coalition, corridorKind, sourceTargetId, targetAirfields,
                bridgeTargetId, railCuttable, nominalRate, repairSeconds);
        }

        for (int c = 0; c < coalitions.Length; c++)
        {
            if (linksPerCoalition[coalitions[c].Id] < 1)
                throw new JsonException($"Operation '{opId}' logisticsLinks must define at least one link for coalition '{coalitions[c].Id}'.");
        }

        return result;
    }

    private static OnlineMissionProfile ParseMissionProfile(string opId, JsonElement root)
    {
        string raw = OptionalString(root, "missionProfile", 32);
        if (raw.Length == 0) return OnlineMissionProfile.TheatreOps;
        if (!OnlineMissionModeHelpers.TryParseMissionProfile(raw, out OnlineMissionProfile profile))
            throw new JsonException($"Operation '{opId}' invalid missionProfile '{raw}'.");
        return profile;
    }

    private static OnlineMissionPace? ParseMissionPace(string opId, JsonElement root)
    {
        string raw = OptionalString(root, "missionPace", 24);
        if (raw.Length == 0) return null;
        if (!OnlineMissionModeHelpers.TryParseMissionPace(raw, out OnlineMissionPace pace))
            throw new JsonException($"Operation '{opId}' invalid missionPace '{raw}'.");
        return pace;
    }

    private static OnlinePlayMode ParseDefaultPlayMode(string opId, JsonElement root)
    {
        string raw = OptionalString(root, "defaultPlayMode", 24);
        if (raw.Length == 0) return OnlinePlayMode.Competitive;
        if (!OnlineMissionModeHelpers.TryParsePlayMode(raw, out OnlinePlayMode mode))
            throw new JsonException($"Operation '{opId}' invalid defaultPlayMode '{raw}'.");
        return mode;
    }

    private static OperationAiTuning? ParseAiTuning(
        string opId, JsonElement root, OnlineMissionProfile profile, HashSet<string> coalitionIds)
    {
        if (!root.TryGetProperty("aiTuning", out JsonElement el) || el.ValueKind == JsonValueKind.Null) return null;
        if (el.ValueKind != JsonValueKind.Object)
            throw new JsonException($"Operation '{opId}' aiTuning must be an object.");

        OperationAiTuning d = OperationAiTuning.DefaultsFor(profile);
        int waveSize = el.TryGetProperty("bomberWaveSize", out JsonElement wsEl) && wsEl.ValueKind != JsonValueKind.Null
            ? ReadInt(wsEl, "bomberWaveSize") : d.BomberWaveSize;
        int maxWaves = el.TryGetProperty("maxConcurrentBomberWaves", out JsonElement mwEl) && mwEl.ValueKind != JsonValueKind.Null
            ? ReadInt(mwEl, "maxConcurrentBomberWaves") : d.MaxConcurrentBomberWaves;
        string attackerCol = OptionalString(el, "bomberAttackerCoalition", 32);
        if (attackerCol.Length > 0 && !coalitionIds.Contains(attackerCol))
            throw new JsonException($"Operation '{opId}' aiTuning.bomberAttackerCoalition '{attackerCol}' references unknown coalition.");
        double tempo = el.TryGetProperty("airCombatTempoMultiplier", out JsonElement tmEl) && tmEl.ValueKind != JsonValueKind.Null
            ? ReadFiniteDouble(tmEl, "airCombatTempoMultiplier") : d.AirCombatTempoMultiplier;
        int killDrain = el.TryGetProperty("airKillTicketDrain", out JsonElement kdEl) && kdEl.ValueKind != JsonValueKind.Null
            ? ReadInt(kdEl, "airKillTicketDrain") : d.AirKillTicketDrain;
        SpawnKind prefSpawn = d.PreferredDefaultSpawn;
        string spawnRaw = OptionalString(el, "preferredDefaultSpawn", 24);
        if (spawnRaw.Length > 0 && !OnlineMissionModeHelpers.TryParseSpawnKind(spawnRaw, out prefSpawn))
            throw new JsonException($"Operation '{opId}' aiTuning.preferredDefaultSpawn invalid '{spawnRaw}'.");

        OnlineAaaIntensity aaaIntensity = d.AaaIntensity;
        string aaaRaw = OptionalString(el, "aaaIntensity", 24);
        if (aaaRaw.Length > 0 && !OnlineMissionModeHelpers.TryParseAaaIntensity(aaaRaw, out aaaIntensity))
            throw new JsonException($"Operation '{opId}' aiTuning.aaaIntensity invalid '{aaaRaw}'.");

        bool autoRespawn = el.TryGetProperty("autoRespawn", out JsonElement arEl) && arEl.ValueKind != JsonValueKind.Null
            ? ReadBool(arEl, "autoRespawn") : d.AutoRespawn;
        double autoRespawnDelay = el.TryGetProperty("autoRespawnDelaySeconds", out JsonElement ardEl) && ardEl.ValueKind != JsonValueKind.Null
            ? ReadFiniteDouble(ardEl, "autoRespawnDelaySeconds") : d.AutoRespawnDelaySeconds;
        bool missionAssigned = el.TryGetProperty("missionAssignedAircraft", out JsonElement maEl) && maEl.ValueKind != JsonValueKind.Null
            ? ReadBool(maEl, "missionAssignedAircraft") : d.MissionAssignedAircraft;
        bool autoDeploy = el.TryGetProperty("autoDeployOnJoin", out JsonElement adEl) && adEl.ValueKind != JsonValueKind.Null
            ? ReadBool(adEl, "autoDeployOnJoin") : d.AutoDeployOnJoin;
        double maxSpawnSec = el.TryGetProperty("maxSpawnToTargetSeconds", out JsonElement msEl) && msEl.ValueKind != JsonValueKind.Null
            ? ReadFiniteDouble(msEl, "maxSpawnToTargetSeconds") : d.MaxSpawnToTargetSeconds;

        return new OperationAiTuning(
            waveSize, maxWaves, attackerCol, tempo, killDrain, prefSpawn,
            aaaIntensity, autoRespawn, autoRespawnDelay, missionAssigned, autoDeploy, maxSpawnSec);
    }

    private static bool ReadBool(JsonElement el, string prop) =>
        el.ValueKind == JsonValueKind.True ? true
        : el.ValueKind == JsonValueKind.False ? false
        : throw new JsonException($"Property '{prop}' must be a boolean.");

    internal static OperationLogisticsLink[] SynthesizeDefaultLogisticsLinks(
        OperationCoalitionDef[] coalitions, OperationAirfieldDef[] airfields, OperationStaticTargetDef[] staticTargets)
    {
        if (coalitions.Length == 0 || airfields.Length == 0) return Array.Empty<OperationLogisticsLink>();

        var synthesized = new List<OperationLogisticsLink>(coalitions.Length);
        for (int c = 0; c < coalitions.Length; c++)
        {
            string cid = coalitions[c].Id;
            var afList = new List<string>();
            for (int tierPass = 0; tierPass < 3; tierPass++)
            {
                AirfieldTier wanted = (AirfieldTier)tierPass;
                for (int a = 0; a < airfields.Length; a++)
                    if (airfields[a].Tier == wanted && string.Equals(airfields[a].Coalition, cid, StringComparison.OrdinalIgnoreCase))
                        afList.Add(airfields[a].AirfieldId);
            }

            if (afList.Count == 0) continue;

            string sourceId = string.Empty;
            string bridgeId = string.Empty;
            LogisticsCorridorKind corridor = LogisticsCorridorKind.Road;
            for (int t = 0; t < staticTargets.Length; t++)
            {
                OperationStaticTargetDef st = staticTargets[t];
                if (!string.Equals(st.Coalition, cid, StringComparison.OrdinalIgnoreCase)) continue;
                if (sourceId.Length == 0 && (st.Kind == StaticTargetKind.StrategicFacility || st.Kind == StaticTargetKind.RailYard))
                {
                    sourceId = st.Id;
                    if (st.Kind == StaticTargetKind.RailYard) corridor = LogisticsCorridorKind.Rail;
                }
                if (bridgeId.Length == 0 && st.Kind == StaticTargetKind.Bridge) bridgeId = st.Id;
            }

            synthesized.Add(new OperationLogisticsLink(
                Id: $"auto-{cid}-supply",
                Coalition: cid,
                CorridorKind: corridor,
                SourceTargetId: sourceId,
                TargetAirfieldIds: afList.ToArray(),
                BridgeTargetId: bridgeId,
                RailCuttable: corridor == LogisticsCorridorKind.Rail,
                NominalRatePerMinute: DefaultLogisticsNominalRatePerMinute,
                RepairSeconds: DefaultLogisticsRepairSeconds));
        }

        return synthesized.ToArray();
    }

    internal static double NormalizeDegrees(double deg)
    {
        double w = deg - 360.0 * DeterministicMath.Floor(deg / 360.0);
        return w >= 360.0 ? 0.0 : w;
    }

    private static void ValidateLatLon(string ctx, double lat, double lon)
    {
        if (lat < -90.0 || lat > 90.0 || lon < -180.0 || lon > 180.0)
            throw new JsonException($"{ctx} has out-of-range coordinates ({lat}, {lon}).");
    }

    private static int RequireInt(JsonElement obj, string prop) =>
        obj.TryGetProperty(prop, out JsonElement el) ? ReadInt(el, prop) : throw new JsonException($"Missing required integer '{prop}'.");

    private static int ReadInt(JsonElement el, string prop) =>
        el.ValueKind == JsonValueKind.Number && el.TryGetInt32(out int v) ? v : throw new JsonException($"Property '{prop}' must be an int32.");

    private static int OptionalNonNegativeInt(JsonElement obj, string prop)
    {
        if (!obj.TryGetProperty(prop, out JsonElement el) || el.ValueKind == JsonValueKind.Null) return 0;
        int v = ReadInt(el, prop);
        return v >= 0 ? v : throw new JsonException($"Property '{prop}' must be >= 0.");
    }

    private static double RequireFiniteDouble(JsonElement obj, string prop) =>
        obj.TryGetProperty(prop, out JsonElement el) ? ReadFiniteDouble(el, prop) : throw new JsonException($"Missing required number '{prop}'.");

    private static double ReadFiniteDouble(JsonElement el, string prop) =>
        el.ValueKind == JsonValueKind.Number && el.TryGetDouble(out double v) && double.IsFinite(v)
            ? v : throw new JsonException($"Property '{prop}' must be a finite number.");

    private static string RequireString(JsonElement obj, string prop, int maxUtf8Bytes)
    {
        if (!obj.TryGetProperty(prop, out JsonElement el) || el.ValueKind != JsonValueKind.String)
            throw new JsonException($"Missing required string '{prop}'.");
        string val = (el.GetString() ?? string.Empty).Trim();
        if (val.Length == 0 || Encoding.UTF8.GetByteCount(val) > maxUtf8Bytes)
            throw new JsonException($"Property '{prop}' must be non-empty and <= {maxUtf8Bytes} UTF-8 bytes.");
        return val;
    }

    private static string OptionalString(JsonElement obj, string prop, int maxUtf8Bytes)
    {
        if (!obj.TryGetProperty(prop, out JsonElement el) || el.ValueKind == JsonValueKind.Null) return string.Empty;
        if (el.ValueKind != JsonValueKind.String) throw new JsonException($"Property '{prop}' must be a string.");
        string val = (el.GetString() ?? string.Empty).Trim();
        if (Encoding.UTF8.GetByteCount(val) > maxUtf8Bytes)
            throw new JsonException($"Property '{prop}' exceeds {maxUtf8Bytes} UTF-8 bytes.");
        return val;
    }

    private static string RequireSlug(JsonElement obj, string prop, int maxUtf8Bytes)
    {
        string val = RequireString(obj, prop, maxUtf8Bytes);
        for (int i = 0; i < val.Length; i++)
        {
            char c = val[i];
            if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-' || c == '_'))
                throw new JsonException($"Property '{prop}' value '{val}' contains illegal character '{c}'.");
        }

        return val;
    }

    private static string[] ParseStringArray(JsonElement obj, string prop, int maxCount, int maxItemBytes, bool allowEmptyItem)
    {
        if (!obj.TryGetProperty(prop, out JsonElement el) || el.ValueKind == JsonValueKind.Null) return Array.Empty<string>();
        if (el.ValueKind != JsonValueKind.Array) throw new JsonException($"Property '{prop}' must be an array.");
        int len = el.GetArrayLength();
        if (len > maxCount) throw new JsonException($"Property '{prop}' exceeds max length ({maxCount}).");
        if (len == 0) return Array.Empty<string>();
        var result = new string[len];
        int i = 0;
        foreach (JsonElement item in el.EnumerateArray())
        {
            if (item.ValueKind != JsonValueKind.String) throw new JsonException($"Property '{prop}[{i}]' must be a string.");
            string s = (item.GetString() ?? string.Empty).Trim();
            if ((!allowEmptyItem && s.Length == 0) || Encoding.UTF8.GetByteCount(s) > maxItemBytes)
                throw new JsonException($"Property '{prop}[{i}]' invalid length.");
            result[i++] = s;
        }

        return result;
    }
}

/// <summary>
/// Loads Theatre Operations from <c>game/assets/online_operations/*.json</c> and optional
/// operator drop-in directories (<c>--operations-dir</c>), plus resolves playlists.
/// </summary>
public sealed class OperationCatalog
{
    private readonly OperationDefinition[] _operations;
    private readonly Dictionary<string, int> _indexById;

    public OperationCatalog(IEnumerable<OperationDefinition> operations, bool allowOverride = false)
    {
        ArgumentNullException.ThrowIfNull(operations);
        var byId = new Dictionary<string, OperationDefinition>(StringComparer.OrdinalIgnoreCase);
        foreach (OperationDefinition op in operations)
        {
            OperationDefinition.Validate(op);
            if (!allowOverride && byId.ContainsKey(op.Id)) throw new JsonException($"Duplicate operation id '{op.Id}'.");
            byId[op.Id] = op;
        }

        var sorted = new List<OperationDefinition>(byId.Values);
        sorted.Sort((a, b) => string.Compare(a.Id, b.Id, StringComparison.OrdinalIgnoreCase));
        _operations = sorted.ToArray();
        _indexById = new Dictionary<string, int>(_operations.Length, StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < _operations.Length; i++) _indexById[_operations[i].Id] = i;
    }

    public IReadOnlyList<OperationDefinition> Operations => _operations;

    public OperationDefinition? FindById(string? id) =>
        !string.IsNullOrWhiteSpace(id) && _indexById.TryGetValue(id.Trim(), out int idx) ? _operations[idx] : null;

    public OperationDefinition LoadByIdOrPath(string idOrPath)
    {
        if (string.IsNullOrWhiteSpace(idOrPath)) throw new ArgumentException("Operation id or path must not be empty.", nameof(idOrPath));
        string trimmed = idOrPath.Trim();
        if (FindById(trimmed) is { } found) return found;
        if (File.Exists(trimmed)) return OperationDefinition.Parse(File.ReadAllText(trimmed, Encoding.UTF8));
        throw new FileNotFoundException($"Operation '{trimmed}' not found in catalog or on disk.", trimmed);
    }

    public IReadOnlyList<OperationDefinition> ResolvePlaylist(OperationPlaylist playlist)
    {
        ArgumentNullException.ThrowIfNull(playlist);
        var resolved = new OperationDefinition[playlist.Operations.Length];
        for (int i = 0; i < playlist.Operations.Length; i++) resolved[i] = LoadByIdOrPath(playlist.Operations[i]);
        return resolved;
    }

    public static OperationCatalog LoadFromDirectories(string? builtInDir, string? overlayDir = null)
    {
        var loaded = new List<OperationDefinition>();
        LoadDirectoryInto(builtInDir, loaded);
        LoadDirectoryInto(overlayDir, loaded);
        return new OperationCatalog(loaded, allowOverride: true);
    }

    private static void LoadDirectoryInto(string? directory, List<OperationDefinition> destination)
    {
        if (string.IsNullOrWhiteSpace(directory) || !Directory.Exists(directory)) return;
        string[] files = Directory.GetFiles(directory, "*.json", SearchOption.TopDirectoryOnly);
        Array.Sort(files, StringComparer.OrdinalIgnoreCase);
        for (int i = 0; i < files.Length; i++)
        {
            if (OperationPlaylist.IsPlaylistFileName(files[i])) continue;
            try { destination.Add(OperationDefinition.Parse(File.ReadAllText(files[i], Encoding.UTF8))); }
            catch (JsonException ex)
            {
                throw new JsonException($"Failed to load operation '{Path.GetFileName(files[i])}': {ex.Message}", ex);
            }
        }
    }
}
