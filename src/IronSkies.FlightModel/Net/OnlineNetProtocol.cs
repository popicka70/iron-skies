using System;
using System.Buffers.Binary;
using System.Collections.Generic;
using System.Text;
using IronSkies.FlightModel.Online;

namespace IronSkies.FlightModel.Net;

/// <summary>Client action in <see cref="OnlineSortieRequestPacket"/> (<see cref="OnlineNetProtocol.TypeSortieRequest"/> = 49).</summary>
public enum SortieRequestAction : byte { Spawn = 0, FinishSortie = 1, ReturnToReadyRoom = 2, SelectCoalition = 3, RequestVector = 4 }

/// <summary>Result kind in <see cref="OnlineSortieResultPacket"/> (<see cref="OnlineNetProtocol.TypeSortieResult"/> = 50).</summary>
public enum SortieResultKind : byte { SpawnAccepted = 0, SpawnRejected = 1, SortieDebrief = 2 }

/// <summary>Coalition summary entry inside <see cref="OnlineBriefingPacket"/>.</summary>
public readonly record struct OnlineBriefingCoalition(
    string Id, string DisplayName, int InitialTickets, int CurrentTickets, int SectorGoal, int PlayerCount);

/// <summary>Per-airfield aircraft availability entry inside <see cref="OnlineBriefingPacket"/>.</summary>
public readonly record struct OnlineBriefingPlaneStock(
    string AircraftId, int MaxStock, int AvailableStock, int ReplenishSeconds, IReadOnlyList<string> AllowedLoadouts);

/// <summary>Airfield readiness, spawn-mode, air-gate, and planeset summary inside <see cref="OnlineBriefingPacket"/>.</summary>
public readonly record struct OnlineBriefingAirfield(
    string AirfieldId, string Coalition, AirfieldTier Tier, SpawnModeFlags SpawnModes,
    bool Operational, byte ReadinessPercent, double Lat, double Lon,
    bool HasAirSpawnGate, double AirGateLat, double AirGateLon, double AirGateAltitudeM,
    double AirGateHeadingDeg, double AirGateSpeedMs, IReadOnlyList<OnlineBriefingPlaneStock> Planeset);

/// <summary>Server → client operation briefing snapshot (<see cref="OnlineNetProtocol.TypeMissionBriefing"/> = 46).</summary>
public sealed record OnlineBriefingPacket(
    string OperationId, string Title, string TitleKey, string BriefingKey, string MissionDate,
    double UtcStartHour, double ElapsedSeconds, double DurationSeconds, bool InDebrief,
    double DebriefRemainingSeconds, string WinnerCoalition, OperationAoBounds AoBounds,
    string WeatherPreset, ulong WeatherSeed, bool WeatherEvolving,
    IReadOnlyList<OnlineBriefingCoalition> Coalitions, IReadOnlyList<OnlineBriefingAirfield> Airfields,
    OnlinePlayMode PlayMode = OnlinePlayMode.Competitive,
    OnlineMissionProfile MissionProfile = OnlineMissionProfile.TheatreOps,
    string CoopPlayerCoalition = "",
    SpawnKind PreferredDefaultSpawn = SpawnKind.RunwayThreshold,
    OnlineMissionPace? MissionPace = null,
    string TheatreId = "",
    bool AutoRespawn = false,
    double AutoRespawnDelaySeconds = 0.0,
    bool MissionAssignedAircraft = false,
    bool AutoDeployOnJoin = false,
    string AssignedAircraftId = "",
    OnlineAaaIntensity AaaIntensity = OnlineAaaIntensity.Moderate)
{
    /// <summary>Effective player-facing mission pacing tier (explicit or derived from profile &amp; duration).</summary>
    public OnlineMissionPace EffectiveMissionPace =>
        MissionPace ?? OnlineMissionModeHelpers.DefaultPaceFor(MissionProfile, DurationSeconds);

    /// <summary>Effective globe theatre ID (<c>"europe-1944"</c> when omitted by legacy v1/v2 packets).</summary>
    public string EffectiveTheatreId =>
        string.IsNullOrWhiteSpace(TheatreId) ? "europe-1944" : TheatreId;
}

/// <summary>Frontline sector entry inside <see cref="OnlineFrontlinePacket"/>.</summary>
public readonly record struct OnlineFrontlineSector(
    string Id, string Name, string OwnerCoalition, byte CaptureProgress, bool Contested,
    double Lat, double Lon, double RadiusKm);

/// <summary>Server → client frontline sector state (<see cref="OnlineNetProtocol.TypeFrontlineState"/> = 47).</summary>
public sealed record OnlineFrontlinePacket(IReadOnlyList<OnlineFrontlineSector> Sectors);

/// <summary>Coalition ticket counter inside <see cref="OnlineObjectivePacket"/>.</summary>
public readonly record struct OnlineCoalitionTickets(string CoalitionId, int Tickets, int MaxTickets);

/// <summary>Static strategic/airfield/bridge/AAA target status inside <see cref="OnlineObjectivePacket"/>.</summary>
public readonly record struct OnlineStaticTargetStatus(
    string Id, string Name, StaticTargetKind Kind, string OwnerCoalition,
    double Lat, double Lon, byte HealthPercent, bool Destroyed);

/// <summary>Dynamic EC-style task card inside <see cref="OnlineObjectivePacket"/> (ready for Spec 0128).</summary>
public readonly record struct OnlineDynamicTaskSlot(
    uint TaskId, byte Kind, string Coalition, string TitleKey, double Lat, double Lon, double RadiusM,
    byte ProgressPercent, double TimeRemainingS, bool RevealedByRecon, byte Status);

/// <summary>Server → client objective, ticket, and task update (<see cref="OnlineNetProtocol.TypeObjectiveUpdate"/> = 48).</summary>
public sealed record OnlineObjectivePacket(
    IReadOnlyList<OnlineCoalitionTickets> Coalitions,
    IReadOnlyList<OnlineStaticTargetStatus> StaticTargets,
    IReadOnlyList<OnlineDynamicTaskSlot> DynamicTasks);

/// <summary>Client → server sortie / coalition request (<see cref="OnlineNetProtocol.TypeSortieRequest"/> = 49).</summary>
public sealed record OnlineSortieRequestPacket(
    SortieRequestAction Action, string Coalition = "", string AirfieldId = "",
    SpawnKind SpawnKind = SpawnKind.RunwayThreshold, string AircraftId = "", string LoadoutName = "",
    double FuelFraction = 1.0, double ConvergenceMeters = 250.0);

/// <summary>Server → client spawn decision or sortie debrief (<see cref="OnlineNetProtocol.TypeSortieResult"/> = 50).</summary>
public sealed record OnlineSortieResultPacket(
    SortieResultKind ResultKind, SortieRejectReason RejectReason = SortieRejectReason.None,
    int AssignedSlotId = 0, double SpawnLat = 0.0, double SpawnLon = 0.0, double SpawnAltM = 0.0,
    double SpawnHeadingDeg = 0.0, double SpawnAirspeedMs = 0.0,
    SortieOutcomeKind OutcomeKind = SortieOutcomeKind.Aborted, bool RtbAirframeReturned = false,
    int AirKills = 0, int GroundKills = 0, int StrategicHits = 0, int ScoreDelta = 0, double DurationSeconds = 0.0);

/// <summary>Server → coalition radar GCI vector callout (<see cref="OnlineNetProtocol.TypeGciVector"/> = 51, Spec 0128).</summary>
public sealed record OnlineGciVectorPacket(
    uint RadioMessageId, ushort BearingDeg, ushort RangeKm, byte AltitudeAngels,
    byte HeadingOctant, byte ContactSize, string SectorId, int RadarSiteId);

/// <summary>Public player roster row inside <see cref="OnlineRosterPacket"/> (never carries raw emails).</summary>
public readonly record struct OnlineRosterEntry(
    long PeerId, string Callsign, string Coalition, string AircraftId, string AirfieldId,
    bool InFlight, int Score, int AirKills, int GroundKills, int RtbCount);

/// <summary>Server → client live player roster (<see cref="OnlineNetProtocol.TypeRosterUpdate"/> = 52).</summary>
public sealed record OnlineRosterPacket(IReadOnlyList<OnlineRosterEntry> Entries);

/// <summary>
/// Standalone Channel 0 reliable binary codec for Online Theatre Operations packets 46..52
/// (ADR-0063 / Spec 0127). Leaves <c>NetProtocol.cs</c> and <c>OidcNetProtocol.cs</c> byte-identical.
/// </summary>
public static class OnlineNetProtocol
{
    public const byte TypeMissionBriefing = 46;
    public const byte TypeFrontlineState = 47;
    public const byte TypeObjectiveUpdate = 48;
    public const byte TypeSortieRequest = 49;
    public const byte TypeSortieResult = 50;
    public const byte TypeGciVector = 51;
    public const byte TypeRosterUpdate = 52;

    public const int MaxCoalitions = OperationDefinition.MaxCoalitions;
    public const int MaxAirfields = OperationDefinition.MaxAirfields;
    public const int MaxPlanesPerAirfield = OperationDefinition.MaxPlanesPerAirfield;
    public const int MaxLoadoutsPerPlane = OperationDefinition.MaxLoadoutsPerPlane;
    public const int MaxSectors = OperationDefinition.MaxSectors;
    public const int MaxStaticTargets = OperationDefinition.MaxStaticTargets;
    public const int MaxDynamicTasks = 32;
    public const int MaxRosterEntries = 128;

    public const int MaxIdUtf8Bytes = 64;
    public const int MaxCoalitionIdUtf8Bytes = 32;
    public const int MaxNameUtf8Bytes = 128;
    public const int MaxDateUtf8Bytes = 16;
    public const int MaxCallsignUtf8Bytes = 64;

    public const int MaxBriefingPacketBytes = 131_072;
    public const int MaxFrontlinePacketBytes = 32_768;
    public const int MaxObjectivePacketBytes = 65_536;
    public const int MaxSortieRequestPacketBytes = 512;
    public const int SortieResultPacketBytes = 73;
    public const int MaxGciVectorPacketBytes = 128;
    public const int MaxRosterPacketBytes = 65_536;

    private const byte AllSpawnModeMask = (byte)(SpawnModeFlags.Apron | SpawnModeFlags.Runway | SpawnModeFlags.AirGate);
    private const byte BriefingExtMagic0 = 0xB4;
    private const byte BriefingExtMagic1 = 0x01;
    private const byte BriefingExtMagic1V2 = 0x02;
    private const byte BriefingExtMagic1V3 = 0x03;
    private static readonly UTF8Encoding StrictUtf8 = new(encoderShouldEmitUTF8Identifier: false, throwOnInvalidBytes: true);

    public static bool IsOnlineOpsPacket(byte packetType) =>
        packetType >= TypeMissionBriefing && packetType <= TypeRosterUpdate;

    public static byte[] EncodeBriefing(OnlineBriefingPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        ValidateBriefingRanges(packet);
        IReadOnlyList<OnlineBriefingCoalition> coalitions = packet.Coalitions ?? Array.Empty<OnlineBriefingCoalition>();
        IReadOnlyList<OnlineBriefingAirfield> airfields = packet.Airfields ?? Array.Empty<OnlineBriefingAirfield>();
        if (coalitions.Count > MaxCoalitions) throw new ArgumentException($"Coalition count exceeds {MaxCoalitions}.", nameof(packet));
        if (airfields.Count > MaxAirfields) throw new ArgumentException($"Airfield count exceeds {MaxAirfields}.", nameof(packet));

        var buf = new List<byte>(1024) { TypeMissionBriefing };
        WriteString(buf, packet.OperationId, MaxIdUtf8Bytes, nameof(packet));
        WriteString(buf, packet.Title, MaxNameUtf8Bytes, nameof(packet));
        WriteString(buf, packet.TitleKey, MaxNameUtf8Bytes, nameof(packet));
        WriteString(buf, packet.BriefingKey, MaxNameUtf8Bytes, nameof(packet));
        WriteString(buf, packet.MissionDate, MaxDateUtf8Bytes, nameof(packet));
        WriteDouble(buf, packet.UtcStartHour);
        WriteDouble(buf, packet.ElapsedSeconds);
        WriteDouble(buf, packet.DurationSeconds);
        buf.Add(packet.InDebrief ? (byte)1 : (byte)0);
        WriteDouble(buf, packet.DebriefRemainingSeconds);
        WriteString(buf, packet.WinnerCoalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
        WriteDouble(buf, packet.AoBounds.MinLat);
        WriteDouble(buf, packet.AoBounds.MaxLat);
        WriteDouble(buf, packet.AoBounds.MinLon);
        WriteDouble(buf, packet.AoBounds.MaxLon);
        WriteString(buf, packet.WeatherPreset, MaxIdUtf8Bytes, nameof(packet));
        WriteUInt64(buf, packet.WeatherSeed);
        buf.Add(packet.WeatherEvolving ? (byte)1 : (byte)0);

        buf.Add((byte)coalitions.Count);
        for (int i = 0; i < coalitions.Count; i++)
        {
            OnlineBriefingCoalition c = coalitions[i];
            WriteString(buf, c.Id, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteString(buf, c.DisplayName, MaxNameUtf8Bytes, nameof(packet));
            WriteInt32(buf, c.InitialTickets);
            WriteInt32(buf, c.CurrentTickets);
            WriteInt32(buf, c.SectorGoal);
            WriteInt32(buf, c.PlayerCount);
        }

        buf.Add((byte)airfields.Count);
        for (int i = 0; i < airfields.Count; i++)
        {
            OnlineBriefingAirfield af = airfields[i];
            if ((byte)af.Tier > (byte)AirfieldTier.Strategic || ((byte)af.SpawnModes & ~AllSpawnModeMask) != 0 || af.ReadinessPercent > 100)
                throw new ArgumentOutOfRangeException(nameof(packet), "Invalid airfield tier, spawn modes, or readiness.");
            ValidateLatLon(af.Lat, af.Lon, nameof(packet));
            IReadOnlyList<OnlineBriefingPlaneStock> planes = af.Planeset ?? Array.Empty<OnlineBriefingPlaneStock>();
            if (planes.Count > MaxPlanesPerAirfield) throw new ArgumentException($"Planeset exceeds {MaxPlanesPerAirfield}.", nameof(packet));

            WriteString(buf, af.AirfieldId, MaxIdUtf8Bytes, nameof(packet));
            WriteString(buf, af.Coalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
            buf.Add((byte)af.Tier);
            buf.Add((byte)af.SpawnModes);
            buf.Add(af.Operational ? (byte)1 : (byte)0);
            buf.Add(af.ReadinessPercent);
            WriteDouble(buf, af.Lat);
            WriteDouble(buf, af.Lon);
            buf.Add(af.HasAirSpawnGate ? (byte)1 : (byte)0);
            if (af.HasAirSpawnGate)
            {
                ValidateLatLon(af.AirGateLat, af.AirGateLon, nameof(packet));
                WriteDouble(buf, af.AirGateLat); WriteDouble(buf, af.AirGateLon);
                WriteDouble(buf, af.AirGateAltitudeM); WriteDouble(buf, af.AirGateHeadingDeg); WriteDouble(buf, af.AirGateSpeedMs);
            }

            buf.Add((byte)planes.Count);
            for (int p = 0; p < planes.Count; p++)
            {
                OnlineBriefingPlaneStock ps = planes[p];
                IReadOnlyList<string> loadouts = ps.AllowedLoadouts ?? Array.Empty<string>();
                if (loadouts.Count > MaxLoadoutsPerPlane) throw new ArgumentException($"AllowedLoadouts exceeds {MaxLoadoutsPerPlane}.", nameof(packet));
                WriteString(buf, ps.AircraftId, MaxIdUtf8Bytes, nameof(packet));
                WriteInt32(buf, ps.MaxStock); WriteInt32(buf, ps.AvailableStock); WriteInt32(buf, ps.ReplenishSeconds);
                buf.Add((byte)loadouts.Count);
                for (int l = 0; l < loadouts.Count; l++) WriteString(buf, loadouts[l], MaxIdUtf8Bytes, nameof(packet));
            }
        }

        if ((byte)packet.PlayMode > (byte)OnlinePlayMode.Coop
            || (byte)packet.MissionProfile > (byte)OnlineMissionProfile.BlitzWaveDefense
            || (byte)packet.PreferredDefaultSpawn > (byte)SpawnKind.AirSpawnGate
            || (byte)packet.AaaIntensity > (byte)OnlineAaaIntensity.Heavy
            || !double.IsFinite(packet.AutoRespawnDelaySeconds) || packet.AutoRespawnDelaySeconds < 0.0 || packet.AutoRespawnDelaySeconds > 60.0
            || (packet.MissionPace is OnlineMissionPace pVal && (byte)pVal > (byte)OnlineMissionPace.Blitz))
            throw new ArgumentOutOfRangeException(nameof(packet), "Invalid briefing playMode, missionProfile, missionPace, aaaIntensity, or preferredDefaultSpawn.");

        string coopCol = packet.CoopPlayerCoalition ?? string.Empty;
        string theatreId = packet.TheatreId ?? string.Empty;
        string assignedAc = packet.AssignedAircraftId ?? string.Empty;
        OnlineMissionPace defaultPace = OnlineMissionModeHelpers.DefaultPaceFor(packet.MissionProfile, packet.DurationSeconds);
        OnlineMissionPace effectivePace = packet.EffectiveMissionPace;
        bool hasPaceOverride = effectivePace != defaultPace;
        bool needsV3 = theatreId.Length > 0
            || packet.AutoRespawn
            || packet.AutoRespawnDelaySeconds > 0.0
            || packet.MissionAssignedAircraft
            || packet.AutoDeployOnJoin
            || assignedAc.Length > 0
            || packet.AaaIntensity != OnlineAaaIntensity.Moderate
            || packet.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            || effectivePace == OnlineMissionPace.Blitz;
        if (needsV3)
        {
            buf.Add(BriefingExtMagic0);
            buf.Add(BriefingExtMagic1V3);
            buf.Add((byte)packet.PlayMode);
            buf.Add((byte)packet.MissionProfile);
            buf.Add((byte)packet.PreferredDefaultSpawn);
            buf.Add((byte)effectivePace);
            WriteString(buf, coopCol, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteString(buf, theatreId, MaxIdUtf8Bytes, nameof(packet));
            byte blitzFlags = (byte)(
                (packet.AutoRespawn ? 1 : 0)
                | (packet.MissionAssignedAircraft ? 2 : 0)
                | (packet.AutoDeployOnJoin ? 4 : 0));
            buf.Add(blitzFlags);
            buf.Add((byte)packet.AaaIntensity);
            WriteDouble(buf, packet.AutoRespawnDelaySeconds);
            WriteString(buf, assignedAc, MaxIdUtf8Bytes, nameof(packet));
        }
        else if (packet.PlayMode != OnlinePlayMode.Competitive
            || packet.MissionProfile != OnlineMissionProfile.TheatreOps
            || coopCol.Length > 0
            || packet.PreferredDefaultSpawn != SpawnKind.RunwayThreshold
            || hasPaceOverride)
        {
            buf.Add(BriefingExtMagic0);
            buf.Add(hasPaceOverride ? BriefingExtMagic1V2 : BriefingExtMagic1);
            buf.Add((byte)packet.PlayMode);
            buf.Add((byte)packet.MissionProfile);
            buf.Add((byte)packet.PreferredDefaultSpawn);
            if (hasPaceOverride) buf.Add((byte)effectivePace);
            WriteString(buf, coopCol, MaxCoalitionIdUtf8Bytes, nameof(packet));
        }

        if (buf.Count > MaxBriefingPacketBytes) throw new ArgumentException($"Briefing packet exceeds {MaxBriefingPacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeBriefing(ReadOnlySpan<byte> data, out OnlineBriefingPacket? packet)
    {
        packet = null;
        if (data.Length < 80 || data.Length > MaxBriefingPacketBytes || data[0] != TypeMissionBriefing) return false;
        int off = 1;
        if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out string opId)
            || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string title)
            || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string titleKey)
            || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string briefingKey)
            || !TryReadString(data, ref off, MaxDateUtf8Bytes, out string missionDate)
            || !TryReadDouble(data, ref off, 0.0, 24.0, out double utcStartHour) || utcStartHour >= 24.0
            || !TryReadDouble(data, ref off, 0.0, 1e9, out double elapsedS)
            || !TryReadDouble(data, ref off, 1e-6, 1e9, out double durationS)
            || !TryReadBool(data, ref off, out bool inDebrief)
            || !TryReadDouble(data, ref off, 0.0, 86_400.0, out double debriefRemS)
            || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string winner)
            || !TryReadDouble(data, ref off, -90.0, 90.0, out double minLat)
            || !TryReadDouble(data, ref off, -90.0, 90.0, out double maxLat)
            || !TryReadDouble(data, ref off, -180.0, 180.0, out double minLon)
            || !TryReadDouble(data, ref off, -180.0, 180.0, out double maxLon)
            || minLat >= maxLat || minLon >= maxLon
            || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string weatherPreset)
            || !TryReadUInt64(data, ref off, out ulong weatherSeed)
            || !TryReadBool(data, ref off, out bool weatherEvolving)
            || !TryReadByte(data, ref off, out byte colCount) || colCount > MaxCoalitions || data.Length - off < colCount * 20)
            return false;

        var coalitions = new OnlineBriefingCoalition[colCount];
        for (int i = 0; i < colCount; i++)
        {
            if (!TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string cid)
                || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string dname)
                || !TryReadInt32(data, ref off, out int initT) || initT < 0
                || !TryReadInt32(data, ref off, out int curT) || curT < 0
                || !TryReadInt32(data, ref off, out int secGoal) || secGoal < 0 || secGoal > MaxSectors
                || !TryReadInt32(data, ref off, out int pCount) || pCount < 0 || pCount > MaxRosterEntries)
                return false;
            coalitions[i] = new OnlineBriefingCoalition(cid, dname, initT, curT, secGoal, pCount);
        }

        if (!TryReadByte(data, ref off, out byte afCount) || afCount > MaxAirfields || data.Length - off < afCount * 26)
            return false;
        var airfields = new OnlineBriefingAirfield[afCount];
        for (int i = 0; i < afCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out string afId)
                || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string afCol)
                || !TryReadByte(data, ref off, out byte tierByte) || tierByte > (byte)AirfieldTier.Strategic
                || !TryReadByte(data, ref off, out byte modeByte) || (modeByte & ~AllSpawnModeMask) != 0
                || !TryReadBool(data, ref off, out bool operational)
                || !TryReadByte(data, ref off, out byte readiness) || readiness > 100
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double lat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double lon)
                || !TryReadBool(data, ref off, out bool hasGate))
                return false;

            double gLat = 0.0, gLon = 0.0, gAlt = 0.0, gHdg = 0.0, gSpd = 0.0;
            if (hasGate && (!TryReadDouble(data, ref off, -90.0, 90.0, out gLat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out gLon)
                || !TryReadDouble(data, ref off, 0.0, 25_000.0, out gAlt)
                || !TryReadDouble(data, ref off, 0.0, 360.0, out gHdg)
                || !TryReadDouble(data, ref off, 0.0, 500.0, out gSpd)))
                return false;

            if (!TryReadByte(data, ref off, out byte pCount) || pCount > MaxPlanesPerAirfield || data.Length - off < pCount * 15)
                return false;
            var planes = new OnlineBriefingPlaneStock[pCount];
            for (int p = 0; p < pCount; p++)
            {
                if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out string acId)
                    || !TryReadInt32(data, ref off, out int maxStock)
                    || !TryReadInt32(data, ref off, out int availStock)
                    || !TryReadInt32(data, ref off, out int repSec) || repSec < 0 || repSec > 86_400
                    || !TryReadByte(data, ref off, out byte loCount) || loCount > MaxLoadoutsPerPlane || data.Length - off < loCount * 2)
                    return false;
                if (maxStock != -1 && (maxStock < 1 || maxStock > 10_000)) return false;
                if (maxStock == -1 ? availStock != -1 : (availStock < 0 || availStock > maxStock)) return false;
                var loadouts = loCount == 0 ? Array.Empty<string>() : new string[loCount];
                for (int l = 0; l < loCount; l++) if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out loadouts[l])) return false;
                planes[p] = new OnlineBriefingPlaneStock(acId, maxStock, availStock, repSec, loadouts);
            }

            airfields[i] = new OnlineBriefingAirfield(
                afId, afCol, (AirfieldTier)tierByte, (SpawnModeFlags)modeByte, operational, readiness,
                lat, lon, hasGate, gLat, gLon, gAlt, gHdg, gSpd, planes);
        }

        OnlinePlayMode playMode = OnlinePlayMode.Competitive;
        OnlineMissionProfile missionProfile = OnlineMissionProfile.TheatreOps;
        SpawnKind preferredDefaultSpawn = SpawnKind.RunwayThreshold;
        string coopPlayerCoalition = string.Empty;
        OnlineMissionPace? missionPace = null;
        string theatreId = string.Empty;
        bool autoRespawn = false;
        double autoRespawnDelaySeconds = 0.0;
        bool missionAssignedAircraft = false;
        bool autoDeployOnJoin = false;
        string assignedAircraftId = string.Empty;
        OnlineAaaIntensity aaaIntensity = OnlineAaaIntensity.Moderate;
        if (off < data.Length)
        {
            if (data.Length - off < 7 || data[off] != BriefingExtMagic0)
                return false;
            byte extVer = data[off + 1];
            if (extVer != BriefingExtMagic1 && extVer != BriefingExtMagic1V2 && extVer != BriefingExtMagic1V3)
                return false;
            off += 2;
            if (!TryReadByte(data, ref off, out byte pmByte) || pmByte > (byte)OnlinePlayMode.Coop
                || !TryReadByte(data, ref off, out byte mpByte) || mpByte > (byte)OnlineMissionProfile.BlitzWaveDefense
                || !TryReadByte(data, ref off, out byte spByte) || spByte > (byte)SpawnKind.AirSpawnGate)
                return false;
            if (extVer == BriefingExtMagic1V2 || extVer == BriefingExtMagic1V3)
            {
                if (!TryReadByte(data, ref off, out byte paceByte) || paceByte > (byte)OnlineMissionPace.Blitz)
                    return false;
                missionPace = (OnlineMissionPace)paceByte;
            }
            if (!TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out coopPlayerCoalition))
                return false;
            if (extVer == BriefingExtMagic1V3)
            {
                if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out theatreId)
                    || !TryReadByte(data, ref off, out byte blitzFlags) || (blitzFlags & ~0x07) != 0
                    || !TryReadByte(data, ref off, out byte aaaByte) || aaaByte > (byte)OnlineAaaIntensity.Heavy
                    || !TryReadDouble(data, ref off, 0.0, 60.0, out autoRespawnDelaySeconds)
                    || !TryReadString(data, ref off, MaxIdUtf8Bytes, out assignedAircraftId))
                    return false;
                autoRespawn = (blitzFlags & 1) != 0;
                missionAssignedAircraft = (blitzFlags & 2) != 0;
                autoDeployOnJoin = (blitzFlags & 4) != 0;
                aaaIntensity = (OnlineAaaIntensity)aaaByte;
            }
            playMode = (OnlinePlayMode)pmByte;
            missionProfile = (OnlineMissionProfile)mpByte;
            preferredDefaultSpawn = (SpawnKind)spByte;
        }

        if (off != data.Length) return false;
        packet = new OnlineBriefingPacket(
            opId, title, titleKey, briefingKey, missionDate, utcStartHour, elapsedS, durationS,
            inDebrief, debriefRemS, winner, new OperationAoBounds(minLat, maxLat, minLon, maxLon),
            weatherPreset, weatherSeed, weatherEvolving, coalitions, airfields,
            playMode, missionProfile, coopPlayerCoalition, preferredDefaultSpawn, missionPace,
            theatreId, autoRespawn, autoRespawnDelaySeconds, missionAssignedAircraft, autoDeployOnJoin,
            assignedAircraftId, aaaIntensity);
        return true;
    }

    public static byte[] EncodeFrontline(OnlineFrontlinePacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        IReadOnlyList<OnlineFrontlineSector> sectors = packet.Sectors ?? Array.Empty<OnlineFrontlineSector>();
        if (sectors.Count > MaxSectors) throw new ArgumentException($"Sector count exceeds {MaxSectors}.", nameof(packet));

        var buf = new List<byte>(64 + sectors.Count * 64) { TypeFrontlineState, (byte)sectors.Count };
        for (int i = 0; i < sectors.Count; i++)
        {
            OnlineFrontlineSector s = sectors[i];
            if (s.CaptureProgress > 100 || !double.IsFinite(s.RadiusKm) || s.RadiusKm <= 0.0 || s.RadiusKm > 1000.0)
                throw new ArgumentOutOfRangeException(nameof(packet), "Invalid sector progress or radius.");
            ValidateLatLon(s.Lat, s.Lon, nameof(packet));
            WriteString(buf, s.Id, MaxIdUtf8Bytes, nameof(packet));
            WriteString(buf, s.Name, MaxNameUtf8Bytes, nameof(packet));
            WriteString(buf, s.OwnerCoalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
            buf.Add(s.CaptureProgress);
            buf.Add(s.Contested ? (byte)1 : (byte)0);
            WriteDouble(buf, s.Lat); WriteDouble(buf, s.Lon); WriteDouble(buf, s.RadiusKm);
        }

        if (buf.Count > MaxFrontlinePacketBytes) throw new ArgumentException($"Frontline packet exceeds {MaxFrontlinePacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeFrontline(ReadOnlySpan<byte> data, out OnlineFrontlinePacket? packet)
    {
        packet = null;
        if (data.Length < 2 || data.Length > MaxFrontlinePacketBytes || data[0] != TypeFrontlineState) return false;
        int off = 1;
        if (!TryReadByte(data, ref off, out byte count) || count > MaxSectors || data.Length - off < count * 32) return false;

        var sectors = count == 0 ? Array.Empty<OnlineFrontlineSector>() : new OnlineFrontlineSector[count];
        for (int i = 0; i < count; i++)
        {
            if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out string id)
                || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string name)
                || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string owner)
                || !TryReadByte(data, ref off, out byte progress) || progress > 100
                || !TryReadBool(data, ref off, out bool contested)
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double lat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double lon)
                || !TryReadDouble(data, ref off, 1e-6, 1000.0, out double radiusKm))
                return false;
            sectors[i] = new OnlineFrontlineSector(id, name, owner, progress, contested, lat, lon, radiusKm);
        }

        if (off != data.Length) return false;
        packet = new OnlineFrontlinePacket(sectors);
        return true;
    }

    public static byte[] EncodeObjectives(OnlineObjectivePacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        IReadOnlyList<OnlineCoalitionTickets> coalitions = packet.Coalitions ?? Array.Empty<OnlineCoalitionTickets>();
        IReadOnlyList<OnlineStaticTargetStatus> targets = packet.StaticTargets ?? Array.Empty<OnlineStaticTargetStatus>();
        IReadOnlyList<OnlineDynamicTaskSlot> tasks = packet.DynamicTasks ?? Array.Empty<OnlineDynamicTaskSlot>();
        if (coalitions.Count > MaxCoalitions || targets.Count > MaxStaticTargets || tasks.Count > MaxDynamicTasks)
            throw new ArgumentException("Objective packet collection exceeds maximum bounds.", nameof(packet));

        var buf = new List<byte>(256) { TypeObjectiveUpdate, (byte)coalitions.Count };
        for (int i = 0; i < coalitions.Count; i++)
        {
            WriteString(buf, coalitions[i].CoalitionId, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteInt32(buf, coalitions[i].Tickets); WriteInt32(buf, coalitions[i].MaxTickets);
        }

        WriteUInt16(buf, (ushort)targets.Count);
        for (int i = 0; i < targets.Count; i++)
        {
            OnlineStaticTargetStatus t = targets[i];
            if ((byte)t.Kind > (byte)StaticTargetKind.AaaRadar || t.HealthPercent > 100)
                throw new ArgumentOutOfRangeException(nameof(packet), "Invalid static target kind or health.");
            ValidateLatLon(t.Lat, t.Lon, nameof(packet));
            WriteString(buf, t.Id, MaxIdUtf8Bytes, nameof(packet));
            WriteString(buf, t.Name, MaxNameUtf8Bytes, nameof(packet));
            buf.Add((byte)t.Kind);
            WriteString(buf, t.OwnerCoalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteDouble(buf, t.Lat); WriteDouble(buf, t.Lon);
            buf.Add(t.HealthPercent); buf.Add(t.Destroyed ? (byte)1 : (byte)0);
        }

        buf.Add((byte)tasks.Count);
        for (int i = 0; i < tasks.Count; i++)
        {
            OnlineDynamicTaskSlot d = tasks[i];
            if (d.ProgressPercent > 100 || !double.IsFinite(d.RadiusM) || d.RadiusM < 0.0 || d.RadiusM > 500_000.0
                || !double.IsFinite(d.TimeRemainingS) || d.TimeRemainingS < 0.0)
                throw new ArgumentOutOfRangeException(nameof(packet), "Invalid dynamic task bounds.");
            ValidateLatLon(d.Lat, d.Lon, nameof(packet));
            WriteUInt32(buf, d.TaskId); buf.Add(d.Kind);
            WriteString(buf, d.Coalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteString(buf, d.TitleKey, MaxNameUtf8Bytes, nameof(packet));
            WriteDouble(buf, d.Lat); WriteDouble(buf, d.Lon); WriteDouble(buf, d.RadiusM);
            buf.Add(d.ProgressPercent); WriteDouble(buf, d.TimeRemainingS);
            buf.Add(d.RevealedByRecon ? (byte)1 : (byte)0); buf.Add(d.Status);
        }

        if (buf.Count > MaxObjectivePacketBytes) throw new ArgumentException($"Objective packet exceeds {MaxObjectivePacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeObjectives(ReadOnlySpan<byte> data, out OnlineObjectivePacket? packet)
    {
        packet = null;
        if (data.Length < 5 || data.Length > MaxObjectivePacketBytes || data[0] != TypeObjectiveUpdate) return false;
        int off = 1;
        if (!TryReadByte(data, ref off, out byte colCount) || colCount > MaxCoalitions || data.Length - off < colCount * 10)
            return false;

        var coalitions = colCount == 0 ? Array.Empty<OnlineCoalitionTickets>() : new OnlineCoalitionTickets[colCount];
        for (int i = 0; i < colCount; i++)
        {
            if (!TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string cid)
                || !TryReadInt32(data, ref off, out int tickets) || tickets < 0
                || !TryReadInt32(data, ref off, out int maxT) || maxT < 0) return false;
            coalitions[i] = new OnlineCoalitionTickets(cid, tickets, maxT);
        }

        if (!TryReadUInt16(data, ref off, out ushort tCount) || tCount > MaxStaticTargets || data.Length - off < tCount * 25)
            return false;
        var targets = tCount == 0 ? Array.Empty<OnlineStaticTargetStatus>() : new OnlineStaticTargetStatus[tCount];
        for (int i = 0; i < tCount; i++)
        {
            if (!TryReadString(data, ref off, MaxIdUtf8Bytes, out string tid)
                || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string tname)
                || !TryReadByte(data, ref off, out byte kindByte) || kindByte > (byte)StaticTargetKind.AaaRadar
                || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string owner)
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double lat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double lon)
                || !TryReadByte(data, ref off, out byte hp) || hp > 100
                || !TryReadBool(data, ref off, out bool destroyed)) return false;
            targets[i] = new OnlineStaticTargetStatus(tid, tname, (StaticTargetKind)kindByte, owner, lat, lon, hp, destroyed);
        }

        if (!TryReadByte(data, ref off, out byte taskCount) || taskCount > MaxDynamicTasks || data.Length - off < taskCount * 44)
            return false;
        var tasks = taskCount == 0 ? Array.Empty<OnlineDynamicTaskSlot>() : new OnlineDynamicTaskSlot[taskCount];
        for (int i = 0; i < taskCount; i++)
        {
            if (!TryReadUInt32(data, ref off, out uint taskId)
                || !TryReadByte(data, ref off, out byte kind)
                || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string col)
                || !TryReadString(data, ref off, MaxNameUtf8Bytes, out string titleKey)
                || !TryReadDouble(data, ref off, -90.0, 90.0, out double lat)
                || !TryReadDouble(data, ref off, -180.0, 180.0, out double lon)
                || !TryReadDouble(data, ref off, 0.0, 500_000.0, out double radiusM)
                || !TryReadByte(data, ref off, out byte progress) || progress > 100
                || !TryReadDouble(data, ref off, 0.0, 1e9, out double timeRemS)
                || !TryReadBool(data, ref off, out bool revealed)
                || !TryReadByte(data, ref off, out byte status)) return false;
            tasks[i] = new OnlineDynamicTaskSlot(taskId, kind, col, titleKey, lat, lon, radiusM, progress, timeRemS, revealed, status);
        }

        if (off != data.Length) return false;
        packet = new OnlineObjectivePacket(coalitions, targets, tasks);
        return true;
    }

    public static byte[] EncodeSortieRequest(OnlineSortieRequestPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        if ((byte)packet.Action > (byte)SortieRequestAction.RequestVector || (byte)packet.SpawnKind > (byte)SpawnKind.AirSpawnGate
            || !double.IsFinite(packet.FuelFraction) || packet.FuelFraction < 0.0 || packet.FuelFraction > 1.0
            || !double.IsFinite(packet.ConvergenceMeters) || packet.ConvergenceMeters < 0.0 || packet.ConvergenceMeters > 2000.0)
            throw new ArgumentOutOfRangeException(nameof(packet), "Invalid SortieRequest field.");

        var buf = new List<byte>(128) { TypeSortieRequest, (byte)packet.Action, (byte)packet.SpawnKind };
        WriteString(buf, packet.Coalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
        WriteString(buf, packet.AirfieldId, MaxIdUtf8Bytes, nameof(packet));
        WriteString(buf, packet.AircraftId, MaxIdUtf8Bytes, nameof(packet));
        WriteString(buf, packet.LoadoutName, MaxIdUtf8Bytes, nameof(packet));
        WriteDouble(buf, packet.FuelFraction); WriteDouble(buf, packet.ConvergenceMeters);
        if (buf.Count > MaxSortieRequestPacketBytes) throw new ArgumentException($"SortieRequest exceeds {MaxSortieRequestPacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeSortieRequest(ReadOnlySpan<byte> data, out OnlineSortieRequestPacket? packet)
    {
        packet = null;
        if (data.Length < 27 || data.Length > MaxSortieRequestPacketBytes || data[0] != TypeSortieRequest) return false;
        int off = 1;
        if (!TryReadByte(data, ref off, out byte act) || act > (byte)SortieRequestAction.RequestVector
            || !TryReadByte(data, ref off, out byte sk) || sk > (byte)SpawnKind.AirSpawnGate
            || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string col)
            || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string afId)
            || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string acId)
            || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string loadout)
            || !TryReadDouble(data, ref off, 0.0, 1.0, out double fuel)
            || !TryReadDouble(data, ref off, 0.0, 2000.0, out double conv) || off != data.Length)
            return false;
        packet = new OnlineSortieRequestPacket((SortieRequestAction)act, col, afId, (SpawnKind)sk, acId, loadout, fuel, conv);
        return true;
    }

    public static byte[] EncodeSortieResult(OnlineSortieResultPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        if ((byte)packet.ResultKind > (byte)SortieResultKind.SortieDebrief
            || (byte)packet.RejectReason > (byte)SortieRejectReason.CoalitionAiOnly
            || (byte)packet.OutcomeKind > (byte)SortieOutcomeKind.Aborted
            || packet.AssignedSlotId < 0 || packet.AirKills < 0 || packet.GroundKills < 0 || packet.StrategicHits < 0
            || !double.IsFinite(packet.SpawnAltM) || packet.SpawnAltM < -1000.0 || packet.SpawnAltM > 30_000.0
            || !double.IsFinite(packet.SpawnHeadingDeg) || packet.SpawnHeadingDeg < 0.0 || packet.SpawnHeadingDeg > 360.0
            || !double.IsFinite(packet.SpawnAirspeedMs) || packet.SpawnAirspeedMs < 0.0 || packet.SpawnAirspeedMs > 500.0
            || !double.IsFinite(packet.DurationSeconds) || packet.DurationSeconds < 0.0)
            throw new ArgumentOutOfRangeException(nameof(packet), "Invalid SortieResult field.");
        ValidateLatLon(packet.SpawnLat, packet.SpawnLon, nameof(packet));

        byte[] buf = new byte[SortieResultPacketBytes];
        Span<byte> s = buf;
        int off = 0;
        s[off++] = TypeSortieResult; s[off++] = (byte)packet.ResultKind; s[off++] = (byte)packet.RejectReason;
        BinaryPrimitives.WriteInt32LittleEndian(s.Slice(off, 4), packet.AssignedSlotId); off += 4;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.SpawnLat); off += 8;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.SpawnLon); off += 8;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.SpawnAltM); off += 8;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.SpawnHeadingDeg); off += 8;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.SpawnAirspeedMs); off += 8;
        s[off++] = (byte)packet.OutcomeKind; s[off++] = packet.RtbAirframeReturned ? (byte)1 : (byte)0;
        BinaryPrimitives.WriteInt32LittleEndian(s.Slice(off, 4), packet.AirKills); off += 4;
        BinaryPrimitives.WriteInt32LittleEndian(s.Slice(off, 4), packet.GroundKills); off += 4;
        BinaryPrimitives.WriteInt32LittleEndian(s.Slice(off, 4), packet.StrategicHits); off += 4;
        BinaryPrimitives.WriteInt32LittleEndian(s.Slice(off, 4), packet.ScoreDelta); off += 4;
        BinaryPrimitives.WriteDoubleLittleEndian(s.Slice(off, 8), packet.DurationSeconds);
        return buf;
    }

    public static bool TryDecodeSortieResult(ReadOnlySpan<byte> data, out OnlineSortieResultPacket? packet)
    {
        packet = null;
        if (data.Length != SortieResultPacketBytes || data[0] != TypeSortieResult) return false;
        int off = 1;
        if (!TryReadByte(data, ref off, out byte kind) || kind > (byte)SortieResultKind.SortieDebrief
            || !TryReadByte(data, ref off, out byte rej) || rej > (byte)SortieRejectReason.CoalitionAiOnly
            || !TryReadInt32(data, ref off, out int slotId) || slotId < 0
            || !TryReadDouble(data, ref off, -90.0, 90.0, out double lat)
            || !TryReadDouble(data, ref off, -180.0, 180.0, out double lon)
            || !TryReadDouble(data, ref off, -1000.0, 30_000.0, out double alt)
            || !TryReadDouble(data, ref off, 0.0, 360.0, out double hdg)
            || !TryReadDouble(data, ref off, 0.0, 500.0, out double spd)
            || !TryReadByte(data, ref off, out byte outcome) || outcome > (byte)SortieOutcomeKind.Aborted
            || !TryReadBool(data, ref off, out bool rtbRet)
            || !TryReadInt32(data, ref off, out int ak) || ak < 0
            || !TryReadInt32(data, ref off, out int gk) || gk < 0
            || !TryReadInt32(data, ref off, out int sh) || sh < 0
            || !TryReadInt32(data, ref off, out int scoreDelta)
            || !TryReadDouble(data, ref off, 0.0, 1e9, out double dur) || off != data.Length)
            return false;
        packet = new OnlineSortieResultPacket(
            (SortieResultKind)kind, (SortieRejectReason)rej, slotId, lat, lon, alt, hdg, spd,
            (SortieOutcomeKind)outcome, rtbRet, ak, gk, sh, scoreDelta, dur);
        return true;
    }

    public static byte[] EncodeGciVector(OnlineGciVectorPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        if (packet.BearingDeg > 360 || packet.RangeKm > 2000 || packet.AltitudeAngels > 100
            || packet.HeadingOctant > 7 || packet.RadarSiteId < 0)
            throw new ArgumentOutOfRangeException(nameof(packet), "GciVector field out of range.");

        var buf = new List<byte>(48) { TypeGciVector };
        WriteUInt32(buf, packet.RadioMessageId);
        WriteUInt16(buf, packet.BearingDeg); WriteUInt16(buf, packet.RangeKm);
        buf.Add(packet.AltitudeAngels); buf.Add(packet.HeadingOctant); buf.Add(packet.ContactSize);
        WriteString(buf, packet.SectorId, MaxIdUtf8Bytes, nameof(packet));
        WriteInt32(buf, packet.RadarSiteId);
        if (buf.Count > MaxGciVectorPacketBytes) throw new ArgumentException($"GciVector exceeds {MaxGciVectorPacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeGciVector(ReadOnlySpan<byte> data, out OnlineGciVectorPacket? packet)
    {
        packet = null;
        if (data.Length < 18 || data.Length > MaxGciVectorPacketBytes || data[0] != TypeGciVector) return false;
        int off = 1;
        if (!TryReadUInt32(data, ref off, out uint msgId)
            || !TryReadUInt16(data, ref off, out ushort brg) || brg > 360
            || !TryReadUInt16(data, ref off, out ushort rng) || rng > 2000
            || !TryReadByte(data, ref off, out byte ang) || ang > 100
            || !TryReadByte(data, ref off, out byte oct) || oct > 7
            || !TryReadByte(data, ref off, out byte sz)
            || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string secId)
            || !TryReadInt32(data, ref off, out int radarId) || radarId < 0 || off != data.Length)
            return false;
        packet = new OnlineGciVectorPacket(msgId, brg, rng, ang, oct, sz, secId, radarId);
        return true;
    }

    public static byte[] EncodeRoster(OnlineRosterPacket packet)
    {
        ArgumentNullException.ThrowIfNull(packet);
        IReadOnlyList<OnlineRosterEntry> entries = packet.Entries ?? Array.Empty<OnlineRosterEntry>();
        if (entries.Count > MaxRosterEntries) throw new ArgumentException($"Roster exceeds {MaxRosterEntries}.", nameof(packet));

        var buf = new List<byte>(64 + entries.Count * 64) { TypeRosterUpdate };
        WriteUInt16(buf, (ushort)entries.Count);
        for (int i = 0; i < entries.Count; i++)
        {
            OnlineRosterEntry e = entries[i];
            if (e.AirKills < 0 || e.GroundKills < 0 || e.RtbCount < 0)
                throw new ArgumentOutOfRangeException(nameof(packet), "Roster kill and RTB counts must be >= 0.");
            WriteInt64(buf, e.PeerId);
            WriteString(buf, e.Callsign, MaxCallsignUtf8Bytes, nameof(packet));
            WriteString(buf, e.Coalition, MaxCoalitionIdUtf8Bytes, nameof(packet));
            WriteString(buf, e.AircraftId, MaxIdUtf8Bytes, nameof(packet));
            WriteString(buf, e.AirfieldId, MaxIdUtf8Bytes, nameof(packet));
            buf.Add(e.InFlight ? (byte)1 : (byte)0);
            WriteInt32(buf, e.Score); WriteInt32(buf, e.AirKills); WriteInt32(buf, e.GroundKills); WriteInt32(buf, e.RtbCount);
        }

        if (buf.Count > MaxRosterPacketBytes) throw new ArgumentException($"Roster packet exceeds {MaxRosterPacketBytes} B.", nameof(packet));
        return buf.ToArray();
    }

    public static bool TryDecodeRoster(ReadOnlySpan<byte> data, out OnlineRosterPacket? packet)
    {
        packet = null;
        if (data.Length < 3 || data.Length > MaxRosterPacketBytes || data[0] != TypeRosterUpdate) return false;
        int off = 1;
        if (!TryReadUInt16(data, ref off, out ushort count) || count > MaxRosterEntries || data.Length - off < count * 33)
            return false;

        var entries = count == 0 ? Array.Empty<OnlineRosterEntry>() : new OnlineRosterEntry[count];
        for (int i = 0; i < count; i++)
        {
            if (!TryReadInt64(data, ref off, out long peerId)
                || !TryReadString(data, ref off, MaxCallsignUtf8Bytes, out string cs)
                || !TryReadString(data, ref off, MaxCoalitionIdUtf8Bytes, out string col)
                || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string acId)
                || !TryReadString(data, ref off, MaxIdUtf8Bytes, out string afId)
                || !TryReadBool(data, ref off, out bool inFlight)
                || !TryReadInt32(data, ref off, out int score)
                || !TryReadInt32(data, ref off, out int ak) || ak < 0
                || !TryReadInt32(data, ref off, out int gk) || gk < 0
                || !TryReadInt32(data, ref off, out int rtb) || rtb < 0)
                return false;
            entries[i] = new OnlineRosterEntry(peerId, cs, col, acId, afId, inFlight, score, ak, gk, rtb);
        }

        if (off != data.Length) return false;
        packet = new OnlineRosterPacket(entries);
        return true;
    }

    private static void ValidateBriefingRanges(OnlineBriefingPacket p)
    {
        if (!double.IsFinite(p.UtcStartHour) || p.UtcStartHour < 0.0 || p.UtcStartHour >= 24.0
            || !double.IsFinite(p.ElapsedSeconds) || p.ElapsedSeconds < 0.0
            || !double.IsFinite(p.DurationSeconds) || p.DurationSeconds <= 0.0
            || !double.IsFinite(p.DebriefRemainingSeconds) || p.DebriefRemainingSeconds < 0.0)
            throw new ArgumentOutOfRangeException(nameof(p), "Briefing timing values out of range.");
        if (!double.IsFinite(p.AoBounds.MinLat) || !double.IsFinite(p.AoBounds.MaxLat)
            || !double.IsFinite(p.AoBounds.MinLon) || !double.IsFinite(p.AoBounds.MaxLon)
            || p.AoBounds.MinLat < -90.0 || p.AoBounds.MaxLat > 90.0 || p.AoBounds.MinLat >= p.AoBounds.MaxLat
            || p.AoBounds.MinLon < -180.0 || p.AoBounds.MaxLon > 180.0 || p.AoBounds.MinLon >= p.AoBounds.MaxLon)
            throw new ArgumentOutOfRangeException(nameof(p), "Briefing AoBounds out of range.");
    }

    private static void ValidateLatLon(double lat, double lon, string paramName)
    {
        if (!double.IsFinite(lat) || !double.IsFinite(lon) || lat < -90.0 || lat > 90.0 || lon < -180.0 || lon > 180.0)
            throw new ArgumentOutOfRangeException(paramName, "Coordinates out of WGS84 range.");
    }

    private static void WriteString(List<byte> buf, string? value, int maxUtf8Bytes, string paramName)
    {
        byte[] utf8 = StrictUtf8.GetBytes(value ?? string.Empty);
        if (utf8.Length > maxUtf8Bytes) throw new ArgumentException($"String exceeds {maxUtf8Bytes} UTF-8 bytes.", paramName);
        WriteUInt16(buf, (ushort)utf8.Length);
        if (utf8.Length > 0) buf.AddRange(utf8);
    }

    private static void WriteUInt16(List<byte> buf, ushort v) { buf.Add((byte)(v & 0xFF)); buf.Add((byte)((v >> 8) & 0xFF)); }

    private static void WriteInt32(List<byte> buf, int v)
    {
        Span<byte> t = stackalloc byte[4]; BinaryPrimitives.WriteInt32LittleEndian(t, v);
        for (int i = 0; i < 4; i++) buf.Add(t[i]);
    }

    private static void WriteUInt32(List<byte> buf, uint v)
    {
        Span<byte> t = stackalloc byte[4]; BinaryPrimitives.WriteUInt32LittleEndian(t, v);
        for (int i = 0; i < 4; i++) buf.Add(t[i]);
    }

    private static void WriteInt64(List<byte> buf, long v)
    {
        Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteInt64LittleEndian(t, v);
        for (int i = 0; i < 8; i++) buf.Add(t[i]);
    }

    private static void WriteUInt64(List<byte> buf, ulong v)
    {
        Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteUInt64LittleEndian(t, v);
        for (int i = 0; i < 8; i++) buf.Add(t[i]);
    }

    private static void WriteDouble(List<byte> buf, double v)
    {
        Span<byte> t = stackalloc byte[8]; BinaryPrimitives.WriteDoubleLittleEndian(t, v);
        for (int i = 0; i < 8; i++) buf.Add(t[i]);
    }

    private static bool TryReadByte(ReadOnlySpan<byte> d, ref int o, out byte v) { v = 0; if (o >= d.Length) return false; v = d[o++]; return true; }
    private static bool TryReadBool(ReadOnlySpan<byte> d, ref int o, out bool v) { v = false; if (o >= d.Length || d[o] > 1) return false; v = d[o++] == 1; return true; }
    private static bool TryReadUInt16(ReadOnlySpan<byte> d, ref int o, out ushort v) { v = 0; if (d.Length - o < 2) return false; v = BinaryPrimitives.ReadUInt16LittleEndian(d.Slice(o, 2)); o += 2; return true; }
    private static bool TryReadInt32(ReadOnlySpan<byte> d, ref int o, out int v) { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }
    private static bool TryReadUInt32(ReadOnlySpan<byte> d, ref int o, out uint v) { v = 0; if (d.Length - o < 4) return false; v = BinaryPrimitives.ReadUInt32LittleEndian(d.Slice(o, 4)); o += 4; return true; }
    private static bool TryReadInt64(ReadOnlySpan<byte> d, ref int o, out long v) { v = 0; if (d.Length - o < 8) return false; v = BinaryPrimitives.ReadInt64LittleEndian(d.Slice(o, 8)); o += 8; return true; }
    private static bool TryReadUInt64(ReadOnlySpan<byte> d, ref int o, out ulong v) { v = 0; if (d.Length - o < 8) return false; v = BinaryPrimitives.ReadUInt64LittleEndian(d.Slice(o, 8)); o += 8; return true; }

    private static bool TryReadDouble(ReadOnlySpan<byte> d, ref int o, double min, double max, out double v)
    {
        v = 0.0;
        if (d.Length - o < 8) return false;
        double raw = BinaryPrimitives.ReadDoubleLittleEndian(d.Slice(o, 8));
        if (!double.IsFinite(raw) || raw < min || raw > max) return false;
        v = raw; o += 8; return true;
    }

    private static bool TryReadString(ReadOnlySpan<byte> d, ref int o, int maxUtf8Bytes, out string v)
    {
        v = string.Empty;
        if (!TryReadUInt16(d, ref o, out ushort len) || len > maxUtf8Bytes || d.Length - o < len) return false;
        if (len == 0) return true;
        try { v = StrictUtf8.GetString(d.Slice(o, len)); o += len; return true; }
        catch (DecoderFallbackException) { return false; }
    }
}
