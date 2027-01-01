using System;
using System.Collections.Generic;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Server campaign progression mode (Spec 0129).</summary>
public enum OnlineCampaignMode : byte { Rotating = 0, Dynamic = 1 }

/// <summary>Summary returned when <see cref="OnlineMissionDirector.AdvanceDynamicCycle"/> opens the next campaign day.</summary>
public readonly record struct DynamicCycleAdvanceResult(
    int CycleNumber,
    MissionDate NewMissionDate,
    string WinnerCoalitionId,
    string[] ShiftedSectorIds,
    int FlippedAirfieldCount,
    string RetreatingCoalitionId,
    double RetreatingSupplyElasticity);

/// <summary>Condition that ended an online theatre operation.</summary>
public enum VictoryReason : byte { None = 0, TicketsDepleted = 1, SectorGoal = 2, TimeExpired = 3 }

/// <summary>Pilot sortie ending classification recorded on RTB, bailout, crash, or disconnect.</summary>
public enum SortieOutcomeKind : byte { Rtb = 0, Bailed = 1, Crashed = 2, ShotDown = 3, Aborted = 4 }

/// <summary>Mutable frontline sector runtime state held in a contiguous array.</summary>
public struct SectorControlState
{
    public string Id, Name, OwnerCoalitionId;
    public int OwnerCoalitionIndex;
    public double CaptureProgress, GarrisonStrengthPercent, Lat, Lon, RadiusKm;
    public bool Contested;
}

/// <summary>Mutable static objective runtime state held in a contiguous array.</summary>
public struct StaticTargetState
{
    public string Id, Name, OwnerCoalitionId, SectorId, AirfieldId;
    public StaticTargetKind Kind;
    public int OwnerCoalitionIndex, FacilityId, AaaSiteId, TicketValue;
    public double Lat, Lon, RadiusMeters, Health, TicketsDrained;
    public bool Destroyed;
}

/// <summary>Read-only snapshot of one pilot's stats inside <see cref="OnlineScoreboard"/>.</summary>
public readonly record struct OnlinePeerStats(
    long PeerId, string Callsign, string CoalitionId, string ActiveAircraftId, string ActiveAirfieldId,
    bool InFlight, int Score, int AirKills, int GroundKills, int StrategicHits,
    int RtbCount, int Deaths, int FriendlyFireKills);

/// <summary>
/// Per-peer and per-coalition scoreboard for an active theatre operation.
/// Friendly-fire kills never award positive score, and public roster exports never include
/// private identity keys or emails.
/// </summary>
public sealed class OnlineScoreboard
{
    public const int AirKillPoints = 100;
    public const int GroundKillPoints = 50;
    public const int StrategicHitPoints = 75;
    public const int StrategicDestroyBonusPoints = 150;
    public const int RtbBonusPoints = 50;
    public const int FriendlyFirePenalty = -100;

    private sealed class PeerRecord
    {
        public long PeerId;
        public string Callsign = string.Empty, CoalitionId = string.Empty;
        public string ActiveAircraftId = string.Empty, ActiveAirfieldId = string.Empty;
        public int CoalitionIndex = -1, Score, AirKills, GroundKills, StrategicHits, RtbCount, Deaths, FriendlyFireKills;
        public bool InFlight;
        public double SortieStartSeconds;
        public int SortieAirKills, SortieGroundKills, SortieStrategicHits, SortieScoreDelta;
    }

    private readonly Dictionary<long, PeerRecord> _peers = new();
    private readonly int[] _coalitionScores;

    public OnlineScoreboard(int coalitionCount) => _coalitionScores = new int[coalitionCount < 1 ? 2 : coalitionCount];

    public int GetCoalitionScore(int coalitionIndex) =>
        coalitionIndex >= 0 && coalitionIndex < _coalitionScores.Length ? _coalitionScores[coalitionIndex] : 0;

    public void RegisterPeer(long peerId, string callsign)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec))
        {
            rec = new PeerRecord { PeerId = peerId };
            _peers[peerId] = rec;
        }

        rec.Callsign = string.IsNullOrWhiteSpace(callsign) ? $"Pilot-{peerId}" : callsign.Trim();
    }

    public void RemovePeer(long peerId) => _peers.Remove(peerId);

    public void SetPeerCoalition(long peerId, int coalitionIndex, string coalitionId)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) return;
        rec.CoalitionIndex = coalitionIndex;
        rec.CoalitionId = coalitionId ?? string.Empty;
    }

    public bool IsPeerInFlight(long peerId) => _peers.TryGetValue(peerId, out PeerRecord? rec) && rec.InFlight;

    public void BeginSortie(long peerId, string aircraftId, string airfieldId, double nowSeconds)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) return;
        rec.InFlight = true;
        rec.ActiveAircraftId = aircraftId ?? string.Empty;
        rec.ActiveAirfieldId = airfieldId ?? string.Empty;
        rec.SortieStartSeconds = nowSeconds;
        rec.SortieAirKills = rec.SortieGroundKills = rec.SortieStrategicHits = rec.SortieScoreDelta = 0;
    }

    public void EndSortie(
        long peerId, SortieOutcomeKind outcome, double nowSeconds,
        out int airKills, out int groundKills, out int strategicHits, out int scoreDelta, out double durationSeconds)
    {
        airKills = groundKills = strategicHits = scoreDelta = 0;
        durationSeconds = 0.0;
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) return;

        if (rec.InFlight)
        {
            durationSeconds = DeterministicMath.Max(0.0, nowSeconds - rec.SortieStartSeconds);
            if (outcome == SortieOutcomeKind.Rtb) { rec.RtbCount++; AddScore(rec, RtbBonusPoints); }
            else if (outcome is SortieOutcomeKind.Crashed or SortieOutcomeKind.ShotDown) rec.Deaths++;
        }

        airKills = rec.SortieAirKills;
        groundKills = rec.SortieGroundKills;
        strategicHits = rec.SortieStrategicHits;
        scoreDelta = rec.SortieScoreDelta;
        rec.InFlight = false;
        rec.ActiveAircraftId = rec.ActiveAirfieldId = string.Empty;
        rec.SortieAirKills = rec.SortieGroundKills = rec.SortieStrategicHits = rec.SortieScoreDelta = 0;
    }

    public int RecordAirKill(long killerPeerId, long victimPeerId, bool sameCoalition)
    {
        if (!_peers.TryGetValue(killerPeerId, out PeerRecord? rec)) return 0;
        if (sameCoalition || killerPeerId == victimPeerId) { rec.FriendlyFireKills++; AddScore(rec, FriendlyFirePenalty); return FriendlyFirePenalty; }
        rec.AirKills++; rec.SortieAirKills++; AddScore(rec, AirKillPoints);
        return AirKillPoints;
    }

    public int RecordGroundKill(long peerId, bool friendlyTarget, int points = GroundKillPoints)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) return 0;
        if (friendlyTarget) { rec.FriendlyFireKills++; int pen = points > 0 ? -points : FriendlyFirePenalty; AddScore(rec, pen); return pen; }
        int awarded = points > 0 ? points : GroundKillPoints;
        rec.GroundKills++; rec.SortieGroundKills++; AddScore(rec, awarded);
        return awarded;
    }

    public int RecordStrategicDamage(long peerId, bool friendlyTarget, bool destroyedTarget, int points = StrategicHitPoints)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) return 0;
        if (friendlyTarget) { rec.FriendlyFireKills++; AddScore(rec, FriendlyFirePenalty); return FriendlyFirePenalty; }
        int awarded = (points > 0 ? points : StrategicHitPoints) + (destroyedTarget ? StrategicDestroyBonusPoints : 0);
        rec.StrategicHits++; rec.SortieStrategicHits++; AddScore(rec, awarded);
        return awarded;
    }

    /// <summary>Credits transport resupply or airborne sector-capture score to the pilot (if connected) and coalition.</summary>
    public int RecordTransportCredit(long peerId, int coalitionIndex, int points)
    {
        if (points <= 0) return 0;
        if (peerId != 0 && _peers.TryGetValue(peerId, out PeerRecord? rec))
        {
            AddScore(rec, points);
            return points;
        }

        if (coalitionIndex >= 0 && coalitionIndex < _coalitionScores.Length)
        {
            _coalitionScores[coalitionIndex] += points;
            return points;
        }

        return 0;
    }

    public bool TryGetPeerStats(long peerId, out OnlinePeerStats stats)
    {
        if (!_peers.TryGetValue(peerId, out PeerRecord? rec)) { stats = default; return false; }
        stats = new OnlinePeerStats(
            rec.PeerId, rec.Callsign, rec.CoalitionId, rec.ActiveAircraftId, rec.ActiveAirfieldId,
            rec.InFlight, rec.Score, rec.AirKills, rec.GroundKills, rec.StrategicHits,
            rec.RtbCount, rec.Deaths, rec.FriendlyFireKills);
        return true;
    }

    public OnlineRosterEntry[] BuildRosterEntries()
    {
        var list = new List<OnlineRosterEntry>(_peers.Count);
        foreach (PeerRecord rec in _peers.Values)
        {
            list.Add(new OnlineRosterEntry(
                rec.PeerId, rec.Callsign, rec.CoalitionId, rec.ActiveAircraftId, rec.ActiveAirfieldId,
                rec.InFlight, rec.Score, rec.AirKills, rec.GroundKills, rec.RtbCount));
        }

        list.Sort((a, b) => { int c = b.Score.CompareTo(a.Score); return c != 0 ? c : a.PeerId.CompareTo(b.PeerId); });
        return list.ToArray();
    }

    private void AddScore(PeerRecord rec, int delta)
    {
        rec.Score += delta;
        if (rec.InFlight) rec.SortieScoreDelta += delta;
        if (rec.CoalitionIndex >= 0 && rec.CoalitionIndex < _coalitionScores.Length)
            _coalitionScores[rec.CoalitionIndex] += delta;
    }
}

/// <summary>
/// Authoritative engine-free Theatre Operation director (ADR-0063 / Spec 0127): owns
/// <see cref="OperationDefinition"/>, <see cref="CoalitionPlaneset"/>, <see cref="SpawnSlotManager"/>,
/// sector control, static target health &amp; ticket drain, scoreboard, mission clock, victory
/// conditions, 60 s debrief countdown, and playlist rotation. <see cref="Tick"/> performs
/// strictly zero heap allocations in steady state.
/// </summary>
public sealed partial class OnlineMissionDirector
{
    public const double MinFuelFraction = 0.30;
    public const double MaxFuelFraction = 1.00;
    public const double MaxConvergenceMeters = 1000.0;
    private const double DestroyedHealthThreshold = 0.05;

    private sealed class ConnectedPeerMeta
    {
        public string Callsign = string.Empty, IdentityKey = string.Empty;
        public string ActiveOriginAirfieldId = string.Empty, ActiveAircraftId = string.Empty;
    }

    private readonly IReadOnlyList<OperationDefinition> _playlist;
    private readonly AirfieldCatalog? _airfieldCatalog;
    private readonly int _maxImbalance;
    private readonly double _sideSwitchCooldownSeconds;
    private readonly Dictionary<long, ConnectedPeerMeta> _connectedPeers = new();
    private readonly OnlineDynamicTaskSlot[] _dynamicTasks = new OnlineDynamicTaskSlot[OnlineNetProtocol.MaxDynamicTasks];
    private int _dynamicTaskCount;

    private OperationDefinition _operation = null!;
    private CoalitionPlaneset _planeset = null!;
    private SpawnSlotManager _spawnSlots = null!;
    private OnlineScoreboard _scoreboard = null!;
    private SectorControlState[] _sectors = Array.Empty<SectorControlState>();
    private StaticTargetState[] _targets = Array.Empty<StaticTargetState>();
    private double[] _coalitionTickets = Array.Empty<double>();
    private double[] _coalitionSupplyElasticity = Array.Empty<double>();

    private int _playlistIndex, _rotationCount, _cycleNumber = 1, _winnerCoalitionIndex = -1;
    private double _elapsedSeconds, _durationSeconds, _debriefRemainingSeconds;
    private bool _inDebrief, _rotationPending;
    private VictoryReason _victoryReason;
    private string _winnerCoalitionId = string.Empty;
    private MissionDate _currentMissionDate;
    private ulong _currentWeatherSeed;

    public OnlineMissionDirector(
        OperationDefinition operation, AirfieldCatalog? airfieldCatalog = null,
        int maxCoalitionImbalance = CoalitionPlaneset.DefaultMaxImbalance,
        double sideSwitchCooldownSeconds = CoalitionPlaneset.DefaultSideSwitchCooldownSeconds,
        OnlinePlayMode? playModeOverride = null, string? coopCoalitionOverride = null)
        : this(new[] { operation ?? throw new ArgumentNullException(nameof(operation)) },
            loopPlaylist: true, airfieldCatalog, maxCoalitionImbalance, sideSwitchCooldownSeconds,
            playModeOverride, coopCoalitionOverride) { }

    public OnlineMissionDirector(
        IReadOnlyList<OperationDefinition> playlist, bool loopPlaylist = true, AirfieldCatalog? airfieldCatalog = null,
        int maxCoalitionImbalance = CoalitionPlaneset.DefaultMaxImbalance,
        double sideSwitchCooldownSeconds = CoalitionPlaneset.DefaultSideSwitchCooldownSeconds,
        OnlinePlayMode? playModeOverride = null, string? coopCoalitionOverride = null)
    {
        if (playlist is null || playlist.Count == 0)
            throw new ArgumentException("Operation playlist must contain at least one operation.", nameof(playlist));
        _playlist = playlist; LoopPlaylist = loopPlaylist; _airfieldCatalog = airfieldCatalog;
        _maxImbalance = maxCoalitionImbalance; _sideSwitchCooldownSeconds = sideSwitchCooldownSeconds;
        _playModeOverride = playModeOverride;
        _coopCoalitionOverride = string.IsNullOrWhiteSpace(coopCoalitionOverride) ? null : coopCoalitionOverride.Trim();
        LoadOperationAt(0);
    }

    public OperationDefinition Operation => _operation;
    public CoalitionPlaneset Planeset => _planeset;
    public SpawnSlotManager SpawnSlots => _spawnSlots;
    public OnlineScoreboard Scoreboard => _scoreboard;
    public IReadOnlyList<OperationDefinition> Playlist => _playlist;
    public int PlaylistIndex => _playlistIndex;
    public bool LoopPlaylist { get; }
    public int RotationCount => _rotationCount;
    public OnlineCampaignMode CampaignMode { get; set; } = OnlineCampaignMode.Rotating;
    public int CycleNumber => _cycleNumber;
    public MissionDate CurrentMissionDate => _currentMissionDate;
    public ulong CurrentWeatherSeed => _currentWeatherSeed;
    public double ElapsedSeconds => _elapsedSeconds;
    public double DurationSeconds => _durationSeconds;
    public double RemainingSeconds => DeterministicMath.Max(0.0, _durationSeconds - _elapsedSeconds);
    public double CurrentUtcHour => (_operation.UtcStartHour + _elapsedSeconds / 3600.0) % 24.0;
    public bool InDebrief => _inDebrief;
    public double DebriefRemainingSeconds => _debriefRemainingSeconds;
    public bool RotationPending => _rotationPending;
    public VictoryReason VictoryReason => _victoryReason;
    public int WinnerCoalitionIndex => _winnerCoalitionIndex;
    public string WinnerCoalitionId => _winnerCoalitionId;
    public ReadOnlySpan<SectorControlState> Sectors => _sectors;
    public ReadOnlySpan<StaticTargetState> StaticTargets => _targets;
    public ReadOnlySpan<OnlineDynamicTaskSlot> DynamicTasks => _dynamicTasks.AsSpan(0, _dynamicTaskCount);
    public bool BriefingDirty { get; private set; }
    public bool FrontlineDirty { get; private set; }
    public bool ObjectivesDirty { get; private set; }
    public bool RosterDirty { get; private set; }

    public void ClearBroadcastDirtyFlags() => BriefingDirty = FrontlineDirty = ObjectivesDirty = RosterDirty = false;

    public void RegisterPeer(long peerId, string callsign, string? identityKey = null)
    {
        string cs = string.IsNullOrWhiteSpace(callsign) ? $"Pilot-{peerId}" : callsign.Trim();
        string key = string.IsNullOrWhiteSpace(identityKey) ? $"peer:{peerId}" : identityKey.Trim();
        _connectedPeers[peerId] = new ConnectedPeerMeta { Callsign = cs, IdentityKey = key };
        _scoreboard.RegisterPeer(peerId, cs); RosterDirty = true;
    }

    public void SetPeerCallsign(long peerId, string callsign)
    {
        if (string.IsNullOrWhiteSpace(callsign) || !_connectedPeers.TryGetValue(peerId, out ConnectedPeerMeta? meta)) return;
        meta.Callsign = callsign.Trim(); _scoreboard.RegisterPeer(peerId, meta.Callsign); RosterDirty = true;
    }

    public void UnregisterPeer(long peerId)
    {
        _spawnSlots.ReleasePeerSlots(peerId); _planeset.RemovePeer(peerId);
        _scoreboard.RemovePeer(peerId); _connectedPeers.Remove(peerId); RosterDirty = BriefingDirty = true;
    }

    public bool SelectCoalition(long peerId, string coalitionId, out SortieRejectReason rejectReason, out double cooldownRemainingSeconds)
    {
        if (!_connectedPeers.TryGetValue(peerId, out ConnectedPeerMeta? meta)) { RegisterPeer(peerId, $"Pilot-{peerId}"); meta = _connectedPeers[peerId]; }
        if (_scoreboard.IsPeerInFlight(peerId)) { cooldownRemainingSeconds = 0.0; rejectReason = SortieRejectReason.AlreadyInFlight; return false; }
        if (!_planeset.SelectCoalition(peerId, meta.IdentityKey, coalitionId, out rejectReason, out cooldownRemainingSeconds)) return false;
        int colIdx = _planeset.GetPeerCoalitionIndex(peerId);
        _scoreboard.SetPeerCoalition(peerId, colIdx, _operation.Coalitions[colIdx].Id);
        RosterDirty = BriefingDirty = true;
        return true;
    }

    public bool RequestSortie(
        long peerId, OnlineSortieRequestPacket request, out OnlineSortieResultPacket result, out SpawnSlotAssignment assignment,
        bool verifiedFriendlyRtb = false, string? verifiedLandingAirfieldId = null)
    {
        ArgumentNullException.ThrowIfNull(request); assignment = default;
        if (!_connectedPeers.TryGetValue(peerId, out ConnectedPeerMeta? meta)) { RegisterPeer(peerId, $"Pilot-{peerId}"); meta = _connectedPeers[peerId]; }
        switch (request.Action)
        {
            case SortieRequestAction.SelectCoalition:
                if (SelectCoalition(peerId, request.Coalition, out SortieRejectReason colReject, out _)) { result = new(SortieResultKind.SpawnAccepted); return true; }
                result = new(SortieResultKind.SpawnRejected, colReject); return false;
            case SortieRequestAction.FinishSortie:
                FinishSortie(peerId, verifiedFriendlyRtb ? SortieOutcomeKind.Rtb : SortieOutcomeKind.Aborted,
                    verifiedFriendlyRtb ? verifiedLandingAirfieldId : null, out result);
                return true;
            case SortieRequestAction.ReturnToReadyRoom: FinishSortie(peerId, SortieOutcomeKind.Aborted, landingAirfieldId: null, out result); return true;
            case SortieRequestAction.Spawn: return HandleSpawnRequest(peerId, meta, request, out result, out assignment);
            default: result = new(SortieResultKind.SpawnRejected, SortieRejectReason.InvalidRequest); return false;
        }
    }

    public void FinishSortie(
        long peerId, SortieOutcomeKind outcome, string? landingAirfieldId, out OnlineSortieResultPacket debriefResult)
    {
        _spawnSlots.ReleasePeerSlots(peerId);
        bool rtbReturned = false;
        if (_connectedPeers.TryGetValue(peerId, out ConnectedPeerMeta? meta))
        {
            if (outcome == SortieOutcomeKind.Rtb && _scoreboard.IsPeerInFlight(peerId)
                && meta.ActiveOriginAirfieldId.Length > 0 && meta.ActiveAircraftId.Length > 0)
            {
                rtbReturned = _planeset.CreditRtbAirframe(meta.ActiveOriginAirfieldId, meta.ActiveAircraftId, landingAirfieldId);
                if (rtbReturned) BriefingDirty = true;
            }

            meta.ActiveOriginAirfieldId = meta.ActiveAircraftId = string.Empty;
        }

        _scoreboard.EndSortie(
            peerId, outcome, _elapsedSeconds,
            out int airKills, out int groundKills, out int stratHits, out int scoreDelta, out double durationS);
        RosterDirty = true;

        debriefResult = new OnlineSortieResultPacket(
            SortieResultKind.SortieDebrief, SortieRejectReason.None, 0, 0.0, 0.0, 0.0, 0.0, 0.0,
            outcome, rtbReturned, airKills, groundKills, stratHits, scoreDelta, durationS);
    }

    public int UpdatePeerPosition(long peerId, double currentLat, double currentLon) =>
        _spawnSlots.UpdatePeerPosition(peerId, currentLat, currentLon);

    /// <summary>Finds the nearest friendly operational airfield within <paramref name="maxDistanceMeters"/> (zero allocations).</summary>
    public bool TryFindNearbyFriendlyAirfield(
        long peerId, double lat, double lon, double maxDistanceMeters, out string airfieldId)
    {
        airfieldId = string.Empty;
        int peerCol = _planeset.GetPeerCoalitionIndex(peerId);
        if (peerCol < 0 || maxDistanceMeters <= 0.0) return false;
        double bestDist = maxDistanceMeters;
        for (int a = 0; a < _operation.Airfields.Length; a++)
        {
            if (_planeset.GetAirfieldCoalitionIndex(a) != peerCol) continue;
            var (afLat, afLon, _) = _spawnSlots.GetAirfieldCenter(a);
            double dist = SpawnSlotManager.HorizontalDistanceMeters(afLat, afLon, lat, lon);
            if (dist <= bestDist) { bestDist = dist; airfieldId = _operation.Airfields[a].AirfieldId; }
        }

        return airfieldId.Length > 0;
    }

    public bool TryGetAirfieldCenter(string airfieldId, out double lat, out double lon)
    {
        int idx = _operation.FindAirfieldIndex(airfieldId);
        if (idx < 0) { lat = lon = 0.0; return false; }
        (lat, lon, _) = _spawnSlots.GetAirfieldCenter(idx);
        return true;
    }

    public double GetCoalitionSupplyElasticity(int coalitionIndex) =>
        coalitionIndex >= 0 && coalitionIndex < _coalitionSupplyElasticity.Length ? _coalitionSupplyElasticity[coalitionIndex] : 1.0;

    public double GetCoalitionSupplyElasticity(string coalitionId) =>
        GetCoalitionSupplyElasticity(_operation.FindCoalitionIndex(coalitionId));

    public int FindSectorIndex(string? sectorId)
    {
        if (string.IsNullOrWhiteSpace(sectorId)) return -1;
        string trimmed = sectorId.Trim();
        for (int i = 0; i < _sectors.Length; i++)
            if (string.Equals(_sectors[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    /// <summary>Finds the closest frontline sector containing (<paramref name="lat"/>, <paramref name="lon"/>) within its radius (0 allocations).</summary>
    public int FindSectorAtPosition(double lat, double lon)
    {
        if (!double.IsFinite(lat) || !double.IsFinite(lon)) return -1;
        int bestIdx = -1;
        double bestDist = double.MaxValue;
        for (int i = 0; i < _sectors.Length; i++)
        {
            ref readonly SectorControlState s = ref _sectors[i];
            double distM = SpawnSlotManager.HorizontalDistanceMeters(s.Lat, s.Lon, lat, lon);
            if (distM <= s.RadiusKm * 1000.0 && distM < bestDist) { bestDist = distM; bestIdx = i; }
        }

        return bestIdx;
    }

    public double GetSectorGarrisonStrength(int sectorIndex) =>
        sectorIndex >= 0 && sectorIndex < _sectors.Length ? _sectors[sectorIndex].GarrisonStrengthPercent : 0.0;

    public double GetSectorGarrisonStrength(string sectorId) =>
        GetSectorGarrisonStrength(FindSectorIndex(sectorId));

    public bool SetSectorGarrisonStrength(string sectorId, double garrisonPercent)
    {
        int idx = FindSectorIndex(sectorId);
        if (idx < 0 || !double.IsFinite(garrisonPercent)) return false;
        _sectors[idx].GarrisonStrengthPercent = DeterministicMath.Clamp(garrisonPercent, 0.0, 100.0);
        FrontlineDirty = true;
        return true;
    }

    public bool DamageSectorGarrison(string sectorId, double deltaPercent)
    {
        int idx = FindSectorIndex(sectorId);
        if (idx < 0 || !double.IsFinite(deltaPercent) || deltaPercent <= 0.0) return false;
        _sectors[idx].GarrisonStrengthPercent = DeterministicMath.Clamp(_sectors[idx].GarrisonStrengthPercent - deltaPercent, 0.0, 100.0);
        FrontlineDirty = true;
        return true;
    }

    /// <summary>Transfers a single airfield to <paramref name="newOwnerCoalitionId"/> and marks briefing dirty.</summary>
    public bool CaptureAirfield(string airfieldId, string newOwnerCoalitionId)
    {
        if (!_planeset.SetAirfieldCoalition(airfieldId, newOwnerCoalitionId)) return false;
        int newIdx = _operation.FindCoalitionIndex(newOwnerCoalitionId);
        string canonical = _operation.Coalitions[newIdx].Id;
        for (int t = 0; t < _targets.Length; t++)
        {
            if (string.Equals(_targets[t].AirfieldId, airfieldId, StringComparison.OrdinalIgnoreCase))
            {
                _targets[t].OwnerCoalitionIndex = newIdx;
                _targets[t].OwnerCoalitionId = canonical;
            }
        }
        BriefingDirty = ObjectivesDirty = true;
        return true;
    }

    /// <summary>
    /// Flips sector ownership to <paramref name="newOwnerCoalitionId"/> and transfers every airfield
    /// located inside that sector to the capturing coalition (Spec 0129).
    /// </summary>
    public bool CaptureSector(
        string sectorId, string newOwnerCoalitionId, out int flippedAirfieldCount,
        double captureProgress = 100.0, double postCaptureGarrisonPercent = 60.0, bool contested = true)
    {
        flippedAirfieldCount = 0;
        int sIdx = FindSectorIndex(sectorId);
        int ownerIdx = _operation.FindCoalitionIndex(newOwnerCoalitionId);
        if (sIdx < 0 || ownerIdx < 0) return false;

        string canonicalOwner = _operation.Coalitions[ownerIdx].Id;
        _sectors[sIdx].OwnerCoalitionIndex = ownerIdx;
        _sectors[sIdx].OwnerCoalitionId = canonicalOwner;
        _sectors[sIdx].CaptureProgress = DeterministicMath.Clamp(captureProgress, 0.0, 100.0);
        _sectors[sIdx].GarrisonStrengthPercent = DeterministicMath.Clamp(postCaptureGarrisonPercent, 0.0, 100.0);
        _sectors[sIdx].Contested = contested;

        string[] sectorAirfields = _operation.Sectors[sIdx].AirfieldIds;
        for (int a = 0; a < sectorAirfields.Length; a++)
        {
            if (CaptureAirfield(sectorAirfields[a], canonicalOwner)) flippedAirfieldCount++;
        }

        FrontlineDirty = BriefingDirty = ObjectivesDirty = true;
        EvaluateVictoryConditions();
        return true;
    }

    public int RecordTransportCredit(long peerId, string coalitionId, int points)
    {
        int colIdx = _operation.FindCoalitionIndex(coalitionId);
        int awarded = _scoreboard.RecordTransportCredit(peerId, colIdx, points);
        if (awarded > 0) RosterDirty = true;
        return awarded;
    }

    /// <summary>Advances a calendar <see cref="MissionDate"/> by <paramref name="days"/> cleanly across month/year/leap boundaries.</summary>
    public static MissionDate AddDays(MissionDate date, int days)
    {
        int year = date.Year, month = date.Month, day = date.Day;
        if (!MissionDate.IsValid(year, month, day)) return date;
        int rem = days;
        while (rem > 0)
        {
            int dim = MissionDate.DaysInMonth(year, month);
            if (day + rem <= dim) { day += rem; rem = 0; }
            else
            {
                rem -= dim - day + 1;
                day = 1;
                if (++month > 12) { month = 1; year++; }
            }
        }
        while (rem < 0)
        {
            if (day + rem >= 1) { day += rem; rem = 0; }
            else
            {
                rem += day;
                if (--month < 1) { month = 12; year = year > 1 ? year - 1 : 1; }
                day = MissionDate.DaysInMonth(year, month);
            }
        }
        return new MissionDate(year, month, day);
    }

    /// <summary>
    /// Closes the completed dynamic campaign cycle, shifts at most <paramref name="maxSectorShiftsPerCycle"/>
    /// adjacent contested frontline sector(s) toward the winning coalition, grants shortened rear supply
    /// elasticity to the retreating coalition, advances <see cref="CurrentMissionDate"/> by +1 day, and opens
    /// the next cycle while preserving persistent world/airfield ownership (Spec 0129).
    /// </summary>
    public DynamicCycleAdvanceResult AdvanceDynamicCycle(int maxSectorShiftsPerCycle = 1)
    {
        int shiftCap = maxSectorShiftsPerCycle < 0 ? 0 : maxSectorShiftsPerCycle;
        int winnerIdx = _winnerCoalitionIndex >= 0 ? _winnerCoalitionIndex : ResolveTimeExpiredWinner();
        string winnerId = winnerIdx >= 0 && winnerIdx < _operation.Coalitions.Length ? _operation.Coalitions[winnerIdx].Id : string.Empty;

        var shifted = new List<string>();
        int flippedAirfields = 0;

        if (winnerIdx >= 0 && shiftCap > 0 && _sectors.Length > 0)
        {
            // Collect adjacent contested enemy sectors so a cycle never leaps past the frontline.
            var candidates = new List<(int SectorIndex, double Score, double MinDistM)>();
            for (int i = 0; i < _sectors.Length; i++)
            {
                ref readonly SectorControlState s = ref _sectors[i];
                if (s.OwnerCoalitionIndex == winnerIdx || !s.Contested) continue;
                if (!IsAdjacentToCoalition(i, winnerIdx, out double minDistM)) continue;

                // Prevent total map wipe of a defender's sole remaining sector if no sector goal forces it.
                if (s.OwnerCoalitionIndex >= 0 && CountCoalitionSectors(s.OwnerCoalitionIndex) <= 1) continue;

                // Lower owner control + lower garrison = higher priority to fall first.
                double priorityScore = (100.0 - s.CaptureProgress) + (100.0 - s.GarrisonStrengthPercent);
                candidates.Add((i, priorityScore, minDistM));
            }

            candidates.Sort((a, b) =>
            {
                int sc = b.Score.CompareTo(a.Score);
                if (sc != 0) return sc;
                int dc = a.MinDistM.CompareTo(b.MinDistM);
                return dc != 0 ? dc : a.SectorIndex.CompareTo(b.SectorIndex);
            });

            int toFlip = candidates.Count < shiftCap ? candidates.Count : shiftCap;
            for (int k = 0; k < toFlip; k++)
            {
                int sIdx = candidates[k].SectorIndex;
                if (CaptureSector(_sectors[sIdx].Id, winnerId, out int afFlipped, captureProgress: 75.0, postCaptureGarrisonPercent: 60.0, contested: true))
                {
                    shifted.Add(_sectors[sIdx].Id);
                    flippedAirfields += afFlipped;
                }
            }
        }

        RecomputeContestedFrontlineFlags();

        // Grant retreating/outnumbered coalition shortened rear supply elasticity (1.15..1.35x).
        int maxSectorsOwned = 0;
        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            int owned = CountCoalitionSectors(c);
            if (owned > maxSectorsOwned) maxSectorsOwned = owned;
        }

        string retreatingId = string.Empty;
        double retreatingElasticity = 1.0;
        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            int deficit = maxSectorsOwned - CountCoalitionSectors(c);
            bool isLoser = winnerIdx >= 0 && c != winnerIdx;
            double elasticity = 1.0;
            if (deficit > 0 || isLoser)
            {
                int effectiveSteps = deficit > 0 ? deficit : 1;
                elasticity = DeterministicMath.Clamp(1.0 + 0.15 * effectiveSteps, 1.15, 1.35);
            }

            _coalitionSupplyElasticity[c] = elasticity;
            if (elasticity > retreatingElasticity)
            {
                retreatingElasticity = elasticity;
                retreatingId = _operation.Coalitions[c].Id;
            }
        }

        _cycleNumber++;
        _currentMissionDate = AddDays(_currentMissionDate, 1);
        _currentWeatherSeed++;

        // Start fresh cycle clock & tickets while keeping persistent sector/airfield/target/stock state.
        for (int c = 0; c < _operation.Coalitions.Length; c++) _coalitionTickets[c] = _operation.Coalitions[c].InitialTickets;
        for (int s = 0; s < _sectors.Length; s++)
            _sectors[s].GarrisonStrengthPercent = DeterministicMath.Clamp(_sectors[s].GarrisonStrengthPercent + 25.0, 40.0, 100.0);

        _elapsedSeconds = 0.0;
        _durationSeconds = _operation.DurationSeconds;
        _inDebrief = _rotationPending = false;
        _debriefRemainingSeconds = 0.0;
        _victoryReason = VictoryReason.None;
        _winnerCoalitionIndex = -1;
        _winnerCoalitionId = string.Empty;
        BriefingDirty = FrontlineDirty = ObjectivesDirty = RosterDirty = true;

        return new DynamicCycleAdvanceResult(
            _cycleNumber, _currentMissionDate, winnerId, shifted.ToArray(),
            flippedAirfields, retreatingId, retreatingElasticity);
    }

    public void RestoreCampaignMeta(
        OnlineCampaignMode mode, int cycleNumber, MissionDate missionDate,
        ReadOnlySpan<double> coalitionTickets, ulong weatherSeed, ReadOnlySpan<double> coalitionElasticities = default)
    {
        CampaignMode = mode;
        _cycleNumber = cycleNumber < 1 ? 1 : cycleNumber;
        if (MissionDate.IsValid(missionDate.Year, missionDate.Month, missionDate.Day)) _currentMissionDate = missionDate;
        _currentWeatherSeed = weatherSeed;

        int tCount = coalitionTickets.Length < _coalitionTickets.Length ? coalitionTickets.Length : _coalitionTickets.Length;
        for (int c = 0; c < tCount; c++)
            if (double.IsFinite(coalitionTickets[c]))
                _coalitionTickets[c] = DeterministicMath.Clamp(coalitionTickets[c], 0.0, 1_000_000.0);

        int eCount = coalitionElasticities.Length < _coalitionSupplyElasticity.Length ? coalitionElasticities.Length : _coalitionSupplyElasticity.Length;
        for (int c = 0; c < eCount; c++)
            if (double.IsFinite(coalitionElasticities[c]))
                _coalitionSupplyElasticity[c] = DeterministicMath.Clamp(coalitionElasticities[c], 0.5, 2.0);

        BriefingDirty = ObjectivesDirty = true;
    }

    public bool RestoreSectorState(
        string sectorId, string ownerCoalitionId, double captureProgress, double garrisonStrengthPercent, bool contested)
    {
        int idx = FindSectorIndex(sectorId);
        if (idx < 0) return false;
        int ownerIdx = string.IsNullOrWhiteSpace(ownerCoalitionId) ? -1 : _operation.FindCoalitionIndex(ownerCoalitionId);
        if (!string.IsNullOrWhiteSpace(ownerCoalitionId) && ownerIdx < 0) return false;
        _sectors[idx].OwnerCoalitionIndex = ownerIdx;
        _sectors[idx].OwnerCoalitionId = ownerIdx >= 0 ? _operation.Coalitions[ownerIdx].Id : string.Empty;
        _sectors[idx].CaptureProgress = double.IsFinite(captureProgress) ? DeterministicMath.Clamp(captureProgress, 0.0, 100.0) : 0.0;
        _sectors[idx].GarrisonStrengthPercent = double.IsFinite(garrisonStrengthPercent) ? DeterministicMath.Clamp(garrisonStrengthPercent, 0.0, 100.0) : 100.0;
        _sectors[idx].Contested = contested;
        FrontlineDirty = true;
        return true;
    }

    public bool RestoreStaticTargetState(string targetId, double health01, bool destroyed)
    {
        int idx = FindStaticTargetIndex(targetId);
        if (idx < 0 || !double.IsFinite(health01)) return false;
        double clamped = DeterministicMath.Clamp(health01, 0.0, 1.0);
        _targets[idx].Health = destroyed ? 0.0 : clamped;
        _targets[idx].Destroyed = destroyed || clamped <= DestroyedHealthThreshold;
        _targets[idx].TicketsDrained = _targets[idx].TicketValue * (1.0 - _targets[idx].Health);
        ObjectivesDirty = true;
        return true;
    }

    public double GetCoalitionTickets(int coalitionIndex) =>
        coalitionIndex >= 0 && coalitionIndex < _coalitionTickets.Length ? _coalitionTickets[coalitionIndex] : 0.0;
    public double GetCoalitionTickets(string coalitionId) => GetCoalitionTickets(_operation.FindCoalitionIndex(coalitionId));

    public void DrainCoalitionTickets(int coalitionIndex, double amount)
    {
        if (_inDebrief || amount <= 0.0 || !double.IsFinite(amount) || coalitionIndex < 0 || coalitionIndex >= _coalitionTickets.Length) return;
        _coalitionTickets[coalitionIndex] = DeterministicMath.Max(0.0, _coalitionTickets[coalitionIndex] - amount);
        ObjectivesDirty = BriefingDirty = true;
        EvaluateVictoryConditions();
    }

    public bool ApplyStaticTargetHealth(string targetId, double newHealth01, long attackerPeerId = 0) =>
        FindStaticTargetIndex(targetId) is int idx && idx >= 0 && ApplyStaticTargetHealthByIndex(idx, newHealth01, attackerPeerId);

    public bool ApplyStaticTargetDamage(string targetId, double damageDelta01, long attackerPeerId = 0) =>
        FindStaticTargetIndex(targetId) is int idx && idx >= 0 && damageDelta01 > 0.0 && double.IsFinite(damageDelta01)
        && ApplyStaticTargetHealthByIndex(idx, _targets[idx].Health - damageDelta01, attackerPeerId);

    public bool ApplyFacilityHealth(int facilityId, double newHealth01, long attackerPeerId = 0)
    {
        if (facilityId <= 0) return false;
        bool any = false;
        for (int i = 0; i < _targets.Length; i++) if (_targets[i].FacilityId == facilityId) any |= ApplyStaticTargetHealthByIndex(i, newHealth01, attackerPeerId);
        return any;
    }

    public bool ApplyAaaSiteHealth(int aaaSiteId, double newHealth01, long attackerPeerId = 0)
    {
        if (aaaSiteId <= 0) return false;
        bool any = false;
        for (int i = 0; i < _targets.Length; i++)
            if (_targets[i].Kind == StaticTargetKind.AaaRadar && _targets[i].AaaSiteId == aaaSiteId)
                any |= ApplyStaticTargetHealthByIndex(i, newHealth01, attackerPeerId);
        return any;
    }

    public bool ApplyAreaTargetDamage(double lat, double lon, double damageDelta01, long attackerPeerId = 0)
    {
        if (damageDelta01 <= 0.0 || !double.IsFinite(damageDelta01)) return false;
        int bestIdx = -1;
        double bestDist = double.MaxValue;
        for (int i = 0; i < _targets.Length; i++)
        {
            ref readonly StaticTargetState t = ref _targets[i];
            if (t.Destroyed) continue;
            double dist = SpawnSlotManager.HorizontalDistanceMeters(t.Lat, t.Lon, lat, lon);
            if (dist <= t.RadiusMeters && dist < bestDist) { bestDist = dist; bestIdx = i; }
        }

        return bestIdx >= 0 && ApplyStaticTargetHealthByIndex(bestIdx, _targets[bestIdx].Health - damageDelta01, attackerPeerId);
    }

    public bool SetSectorState(string sectorId, string ownerCoalitionId, double captureProgress, bool contested)
    {
        for (int i = 0; i < _sectors.Length; i++)
        {
            if (!string.Equals(_sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase)) continue;
            int ownerIdx = string.IsNullOrWhiteSpace(ownerCoalitionId) ? -1 : _operation.FindCoalitionIndex(ownerCoalitionId);
            if (!string.IsNullOrWhiteSpace(ownerCoalitionId) && ownerIdx < 0) return false;
            _sectors[i].OwnerCoalitionIndex = ownerIdx;
            _sectors[i].OwnerCoalitionId = ownerIdx >= 0 ? _operation.Coalitions[ownerIdx].Id : string.Empty;
            _sectors[i].CaptureProgress = DeterministicMath.Clamp(captureProgress, 0.0, 100.0);
            _sectors[i].Contested = contested;
            FrontlineDirty = true;
            EvaluateVictoryConditions();
            return true;
        }

        return false;
    }

    public int RecordAirKill(long killerPeerId, long victimPeerId)
    {
        int kCol = _planeset.GetPeerCoalitionIndex(killerPeerId);
        int vCol = _planeset.GetPeerCoalitionIndex(victimPeerId);
        bool sameCoalition = kCol >= 0 && kCol == vCol;
        int delta = _scoreboard.RecordAirKill(killerPeerId, victimPeerId, sameCoalition);
        if (!sameCoalition && killerPeerId != victimPeerId && vCol >= 0) ApplyAirKillTicketDrain(vCol);
        RosterDirty = true;
        return delta;
    }

    public int RecordGroundKill(long peerId, string targetCoalitionId, int points = OnlineScoreboard.GroundKillPoints)
    {
        int pCol = _planeset.GetPeerCoalitionIndex(peerId);
        int tCol = _operation.FindCoalitionIndex(targetCoalitionId);
        int delta = _scoreboard.RecordGroundKill(peerId, pCol >= 0 && tCol >= 0 && pCol == tCol, points);
        RosterDirty = true;
        return delta;
    }

    public void SetDynamicTasks(ReadOnlySpan<OnlineDynamicTaskSlot> tasks)
    {
        int count = tasks.Length > _dynamicTasks.Length ? _dynamicTasks.Length : tasks.Length;
        for (int i = 0; i < count; i++) _dynamicTasks[i] = tasks[i];
        _dynamicTaskCount = count;
        ObjectivesDirty = true;
    }

    /// <summary>Advances mission clock, stock replenishment, slot timeouts, and debrief countdown (0 B/tick).</summary>
    public void Tick(double dt)
    {
        if (dt <= 0.0 || !double.IsFinite(dt)) return;
        if (!_inDebrief)
        {
            _elapsedSeconds += dt;
            _planeset.Tick(dt);
            _spawnSlots.Tick(dt);
            if (_elapsedSeconds >= _durationSeconds)
            { _elapsedSeconds = _durationSeconds; TriggerVictory(ResolveTimeExpiredWinner(), VictoryReason.TimeExpired); }
            return;
        }

        if (_debriefRemainingSeconds > 0.0)
        {
            _debriefRemainingSeconds -= dt;
            if (_debriefRemainingSeconds <= 0.0) { _debriefRemainingSeconds = 0.0; _rotationPending = true; }
        }
    }

    /// <summary>Rotates to the next operation in the playlist and resets live operation state.</summary>
    public OperationDefinition RotateToNextOperation()
    {
        int nextIndex = _playlistIndex + 1;
        if (nextIndex >= _playlist.Count) nextIndex = LoopPlaylist ? 0 : _playlist.Count - 1;
        _rotationCount++;
        LoadOperationAt(nextIndex);
        return _operation;
    }

    public OnlineBriefingPacket BuildBriefingPacket()
    {
        var coalitions = new OnlineBriefingCoalition[_operation.Coalitions.Length];
        for (int i = 0; i < _operation.Coalitions.Length; i++)
        {
            OperationCoalitionDef c = _operation.Coalitions[i];
            coalitions[i] = new OnlineBriefingCoalition(
                c.Id, c.DisplayName, c.InitialTickets,
                (int)DeterministicMath.Floor(_coalitionTickets[i] + 0.5),
                c.SectorGoal, _planeset.GetCoalitionPlayerCount(i));
        }

        var airfields = new OnlineBriefingAirfield[_operation.Airfields.Length];
        for (int a = 0; a < _operation.Airfields.Length; a++)
        {
            OperationAirfieldDef af = _operation.Airfields[a];
            var (lat, lon, _) = _spawnSlots.GetAirfieldCenter(a);
            var planes = new OnlineBriefingPlaneStock[af.Planeset.Length];
            for (int p = 0; p < af.Planeset.Length; p++)
            {
                PlaneStockSnapshot stock = _planeset.GetPlaneStock(a, p);
                planes[p] = new OnlineBriefingPlaneStock(
                    stock.AircraftId, stock.MaxStock, stock.AvailableStock,
                    (int)DeterministicMath.Floor(stock.ReplenishSeconds + 0.5), af.Planeset[p].AllowedLoadouts);
            }

            AirSpawnGateDef? g = af.AirSpawnGate;
            airfields[a] = new OnlineBriefingAirfield(
                af.AirfieldId, _planeset.GetAirfieldCoalitionId(a), af.Tier, af.SpawnModes,
                _planeset.IsAirfieldOperational(a), _planeset.GetAirfieldReadinessPercent(a), lat, lon,
                g is not null, g?.Lat ?? 0.0, g?.Lon ?? 0.0, g?.AltitudeM ?? 0.0, g?.HeadingDeg ?? 0.0, g?.SpeedMs ?? 0.0, planes);
        }

        OperationAiTuning tuning = _operation.EffectiveAiTuning;
        string briefingTheatre = string.Equals(_operation.Theatre, "europe-1944", StringComparison.OrdinalIgnoreCase)
            ? string.Empty : _operation.Theatre;
        string assignedAc = tuning.MissionAssignedAircraft ? ResolveDefaultAssignedAircraftId() : string.Empty;
        return new OnlineBriefingPacket(
            _operation.Id, _operation.Title, _operation.TitleKey, _operation.BriefingKey,
            _currentMissionDate.ToIsoString(), _operation.UtcStartHour,
            _elapsedSeconds, _durationSeconds, _inDebrief, _debriefRemainingSeconds,
            _winnerCoalitionId, _operation.AoBounds,
            _operation.Weather.Preset, _currentWeatherSeed, _operation.Weather.Evolving,
            coalitions, airfields,
            PlayMode, _operation.MissionProfile, CoopPlayerCoalition,
            tuning.PreferredDefaultSpawn, _operation.MissionPace,
            briefingTheatre, tuning.AutoRespawn, tuning.AutoRespawnDelaySeconds,
            tuning.MissionAssignedAircraft, tuning.AutoDeployOnJoin, assignedAc, tuning.AaaIntensity);
    }

    public OnlineFrontlinePacket BuildFrontlinePacket()
    {
        var sectors = new OnlineFrontlineSector[_sectors.Length];
        for (int i = 0; i < _sectors.Length; i++)
        {
            ref readonly SectorControlState s = ref _sectors[i];
            byte prog = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(s.CaptureProgress, 0.0, 100.0) + 0.5);
            sectors[i] = new OnlineFrontlineSector(s.Id, s.Name, s.OwnerCoalitionId, prog, s.Contested, s.Lat, s.Lon, s.RadiusKm);
        }

        return new OnlineFrontlinePacket(sectors);
    }

    public OnlineObjectivePacket BuildObjectivePacket()
    {
        var coalitions = new OnlineCoalitionTickets[_operation.Coalitions.Length];
        for (int i = 0; i < _operation.Coalitions.Length; i++)
            coalitions[i] = new OnlineCoalitionTickets(
                _operation.Coalitions[i].Id, (int)DeterministicMath.Floor(_coalitionTickets[i] + 0.5), _operation.Coalitions[i].InitialTickets);

        var targets = new OnlineStaticTargetStatus[_targets.Length];
        for (int i = 0; i < _targets.Length; i++)
        {
            ref readonly StaticTargetState t = ref _targets[i];
            byte hp = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(t.Health, 0.0, 1.0) * 100.0 + 0.5);
            targets[i] = new OnlineStaticTargetStatus(t.Id, t.Name, t.Kind, t.OwnerCoalitionId, t.Lat, t.Lon, hp, t.Destroyed);
        }

        OnlineDynamicTaskSlot[] tasks = _dynamicTaskCount == 0
            ? Array.Empty<OnlineDynamicTaskSlot>()
            : _dynamicTasks.AsSpan(0, _dynamicTaskCount).ToArray();
        return new OnlineObjectivePacket(coalitions, targets, tasks);
    }

    public OnlineRosterPacket BuildRosterPacket() => new(_scoreboard.BuildRosterEntries());

    private bool HandleSpawnRequest(
        long peerId, ConnectedPeerMeta meta, OnlineSortieRequestPacket req,
        out OnlineSortieResultPacket result, out SpawnSlotAssignment assignment)
    {
        assignment = default;
        if (_inDebrief) { result = new(SortieResultKind.SpawnRejected, SortieRejectReason.MissionInDebrief); return false; }
        if (_scoreboard.IsPeerInFlight(peerId)) { result = new(SortieResultKind.SpawnRejected, SortieRejectReason.AlreadyInFlight); return false; }
        if (!double.IsFinite(req.FuelFraction) || req.FuelFraction < MinFuelFraction || req.FuelFraction > MaxFuelFraction
            || !double.IsFinite(req.ConvergenceMeters) || req.ConvergenceMeters < 0.0 || req.ConvergenceMeters > MaxConvergenceMeters)
        { result = new(SortieResultKind.SpawnRejected, SortieRejectReason.InvalidFuelOrConvergence); return false; }

        if (_planeset.GetPeerCoalitionIndex(peerId) < 0 && !string.IsNullOrWhiteSpace(req.Coalition)
            && !SelectCoalition(peerId, req.Coalition, out SortieRejectReason colReject, out _))
        { result = new(SortieResultKind.SpawnRejected, colReject); return false; }

        SortieRejectReason check = _planeset.ValidateSortie(
            peerId, req.AirfieldId, req.SpawnKind, req.AircraftId, req.LoadoutName, out int afIdx, out int stockIdx);
        if (check != SortieRejectReason.None) { result = new(SortieResultKind.SpawnRejected, check); return false; }
        if (!_spawnSlots.TryReserveSlot(afIdx, req.SpawnKind, peerId, out assignment))
        { result = new(SortieResultKind.SpawnRejected, SortieRejectReason.NoSpawnSlotAvailable); return false; }
        if (!_planeset.TryConsumeStock(stockIdx))
        { _spawnSlots.ReleaseSlot(assignment.SlotId); assignment = default; result = new(SortieResultKind.SpawnRejected, SortieRejectReason.OutOfStock); return false; }

        meta.ActiveOriginAirfieldId = _operation.Airfields[afIdx].AirfieldId;
        meta.ActiveAircraftId = req.AircraftId.Trim();
        _scoreboard.BeginSortie(peerId, meta.ActiveAircraftId, meta.ActiveOriginAirfieldId, _elapsedSeconds);
        BriefingDirty = RosterDirty = true;
        result = new OnlineSortieResultPacket(
            SortieResultKind.SpawnAccepted, SortieRejectReason.None, assignment.SlotId,
            assignment.Lat, assignment.Lon, assignment.AltitudeM, assignment.HeadingDeg, assignment.AirspeedMs);
        return true;
    }

    private bool ApplyStaticTargetHealthByIndex(int idx, double newHealth01, long attackerPeerId)
    {
        if (_inDebrief || !double.IsFinite(newHealth01)) return false;
        ref StaticTargetState t = ref _targets[idx];
        double clamped = DeterministicMath.Clamp(newHealth01, 0.0, 1.0);
        if (clamped >= t.Health) return false;

        bool wasDestroyed = t.Destroyed;
        t.Health = clamped <= DestroyedHealthThreshold ? 0.0 : clamped;
        if (t.Health <= 0.0) t.Destroyed = true;

        double expectedDrain = t.TicketValue * (1.0 - t.Health);
        double drainDelta = expectedDrain - t.TicketsDrained;
        if (drainDelta > 0.0 && t.OwnerCoalitionIndex >= 0)
        {
            t.TicketsDrained = expectedDrain;
            _coalitionTickets[t.OwnerCoalitionIndex] = DeterministicMath.Max(0.0, _coalitionTickets[t.OwnerCoalitionIndex] - drainDelta);
            BriefingDirty = true;
        }
        if (t.Kind == StaticTargetKind.AirfieldInfra && t.AirfieldId.Length > 0)
        { _planeset.SetAirfieldDamage(t.AirfieldId, 1.0 - t.Health); BriefingDirty = true; }
        if (attackerPeerId != 0)
        {
            int atkCol = _planeset.GetPeerCoalitionIndex(attackerPeerId);
            _scoreboard.RecordStrategicDamage(attackerPeerId, atkCol >= 0 && atkCol == t.OwnerCoalitionIndex, !wasDestroyed && t.Destroyed);
            RosterDirty = true;
        }
        ObjectivesDirty = true;
        EvaluateVictoryConditions();
        return true;
    }

    private void EvaluateVictoryConditions()
    {
        if (_inDebrief) return;
        for (int c = 0; c < _coalitionTickets.Length; c++)
        {
            if (_coalitionTickets[c] > 0.0) continue;
            int bestCol = -1; double bestT = 0.0;
            for (int k = 0; k < _coalitionTickets.Length; k++)
                if (_coalitionTickets[k] > bestT) { bestT = _coalitionTickets[k]; bestCol = k; }
            TriggerVictory(bestCol, VictoryReason.TicketsDepleted);
            return;
        }
        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            int goal = _operation.Coalitions[c].SectorGoal;
            if (goal <= 0) continue;
            int owned = 0;
            for (int s = 0; s < _sectors.Length; s++) if (_sectors[s].OwnerCoalitionIndex == c) owned++;
            if (owned >= goal) { TriggerVictory(c, VictoryReason.SectorGoal); return; }
        }
    }

    private int ResolveTimeExpiredWinner()
    {
        if (TryResolveBlitzDefenderWinner(out int blitzWinner)) return blitzWinner;
        int bestCol = -1, bestSec = -1, bestScore = int.MinValue; double bestTickets = -1.0; bool tied = false;
        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            double t = _coalitionTickets[c];
            int sec = 0;
            for (int s = 0; s < _sectors.Length; s++) if (_sectors[s].OwnerCoalitionIndex == c) sec++;
            int sc = _scoreboard.GetCoalitionScore(c);
            if (bestCol < 0 || t > bestTickets || (t == bestTickets && sec > bestSec) || (t == bestTickets && sec == bestSec && sc > bestScore))
            { bestCol = c; bestTickets = t; bestSec = sec; bestScore = sc; tied = false; }
            else if (t == bestTickets && sec == bestSec && sc == bestScore) tied = true;
        }
        return tied ? -1 : bestCol;
    }

    private void TriggerVictory(int winnerCoalitionIndex, VictoryReason reason)
    {
        _inDebrief = true; _victoryReason = reason; _winnerCoalitionIndex = winnerCoalitionIndex;
        _winnerCoalitionId = winnerCoalitionIndex >= 0 && winnerCoalitionIndex < _operation.Coalitions.Length
            ? _operation.Coalitions[winnerCoalitionIndex].Id : string.Empty;
        _debriefRemainingSeconds = _operation.DebriefSeconds;
        _rotationPending = _debriefRemainingSeconds <= 0.0;
        BriefingDirty = ObjectivesDirty = true;
    }

    private int FindStaticTargetIndex(string? targetId)
    {
        if (string.IsNullOrWhiteSpace(targetId)) return -1;
        string trimmed = targetId.Trim();
        for (int i = 0; i < _targets.Length; i++)
            if (string.Equals(_targets[i].Id, trimmed, StringComparison.OrdinalIgnoreCase)) return i;
        return -1;
    }

    private int CountCoalitionSectors(int coalitionIndex)
    {
        int count = 0;
        for (int i = 0; i < _sectors.Length; i++)
            if (_sectors[i].OwnerCoalitionIndex == coalitionIndex) count++;
        return count;
    }

    private bool IsAdjacentToCoalition(int sectorIndex, int coalitionIndex, out double minDistMeters)
    {
        minDistMeters = double.MaxValue;
        ref readonly SectorControlState target = ref _sectors[sectorIndex];
        bool anyFriendly = false;
        for (int i = 0; i < _sectors.Length; i++)
        {
            if (i == sectorIndex || _sectors[i].OwnerCoalitionIndex != coalitionIndex) continue;
            anyFriendly = true;
            double distM = SpawnSlotManager.HorizontalDistanceMeters(target.Lat, target.Lon, _sectors[i].Lat, _sectors[i].Lon);
            double adjacencyLimitM = (target.RadiusKm + _sectors[i].RadiusKm) * 1000.0 * 1.65;
            if (distM <= adjacencyLimitM && distM < minDistMeters) minDistMeters = distM;
        }

        if (minDistMeters < double.MaxValue) return true;
        if (!anyFriendly) return false;

        // If radii are widely spaced on a sparse map, allow only the single closest contested sector to count as adjacent.
        int closestOverall = -1;
        double closestOverallDist = double.MaxValue;
        for (int i = 0; i < _sectors.Length; i++)
        {
            if (_sectors[i].OwnerCoalitionIndex == coalitionIndex || !_sectors[i].Contested) continue;
            for (int f = 0; f < _sectors.Length; f++)
            {
                if (_sectors[f].OwnerCoalitionIndex != coalitionIndex) continue;
                double d = SpawnSlotManager.HorizontalDistanceMeters(_sectors[i].Lat, _sectors[i].Lon, _sectors[f].Lat, _sectors[f].Lon);
                if (d < closestOverallDist) { closestOverallDist = d; closestOverall = i; }
            }
        }

        if (closestOverall == sectorIndex) { minDistMeters = closestOverallDist; return true; }
        return false;
    }

    private void RecomputeContestedFrontlineFlags()
    {
        for (int i = 0; i < _sectors.Length; i++)
        {
            int owner = _sectors[i].OwnerCoalitionIndex;
            if (owner < 0) { _sectors[i].Contested = true; continue; }
            bool bordersEnemy = false;
            for (int j = 0; j < _sectors.Length; j++)
            {
                if (i == j || _sectors[j].OwnerCoalitionIndex == owner) continue;
                double distM = SpawnSlotManager.HorizontalDistanceMeters(_sectors[i].Lat, _sectors[i].Lon, _sectors[j].Lat, _sectors[j].Lon);
                double limitM = (_sectors[i].RadiusKm + _sectors[j].RadiusKm) * 1000.0 * 1.65;
                if (distM <= limitM) { bordersEnemy = true; break; }
            }

            _sectors[i].Contested = bordersEnemy;
        }
    }

    private void LoadOperationAt(int index)
    {
        _playlistIndex = index; _operation = _playlist[index];
        OperationDefinition.Validate(_operation);
        ResolvePlayModeForOperation(_operation, out OnlinePlayMode resolvedMode, out string resolvedCoop);
        _planeset = new CoalitionPlaneset(_operation, _maxImbalance, _sideSwitchCooldownSeconds, resolvedMode, resolvedCoop);
        _spawnSlots = new SpawnSlotManager(_operation, _airfieldCatalog);
        _scoreboard = new OnlineScoreboard(_operation.Coalitions.Length);
        foreach (KeyValuePair<long, ConnectedPeerMeta> kv in _connectedPeers)
        { kv.Value.ActiveOriginAirfieldId = kv.Value.ActiveAircraftId = string.Empty; _scoreboard.RegisterPeer(kv.Key, kv.Value.Callsign); }
        _coalitionTickets = new double[_operation.Coalitions.Length];
        _coalitionSupplyElasticity = new double[_operation.Coalitions.Length];
        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            _coalitionTickets[c] = _operation.Coalitions[c].InitialTickets;
            _coalitionSupplyElasticity[c] = 1.0;
        }
        _sectors = new SectorControlState[_operation.Sectors.Length];
        for (int s = 0; s < _operation.Sectors.Length; s++)
        {
            OperationSectorDef d = _operation.Sectors[s];
            int oIdx = string.IsNullOrWhiteSpace(d.Owner) ? -1 : _operation.FindCoalitionIndex(d.Owner);
            _sectors[s] = new SectorControlState
            {
                Id = d.Id, Name = d.Name, OwnerCoalitionIndex = oIdx,
                OwnerCoalitionId = oIdx >= 0 ? _operation.Coalitions[oIdx].Id : string.Empty,
                CaptureProgress = oIdx >= 0 ? 100.0 : 0.0, GarrisonStrengthPercent = 100.0,
                Contested = d.Contested, Lat = d.Lat, Lon = d.Lon, RadiusKm = d.RadiusKm,
            };
        }
        _targets = new StaticTargetState[_operation.StaticTargets.Length];
        for (int t = 0; t < _operation.StaticTargets.Length; t++)
        {
            OperationStaticTargetDef d = _operation.StaticTargets[t];
            int oIdx = _operation.FindCoalitionIndex(d.Coalition);
            _targets[t] = new StaticTargetState
            {
                Id = d.Id, Name = d.Name, Kind = d.Kind, OwnerCoalitionIndex = oIdx,
                OwnerCoalitionId = oIdx >= 0 ? _operation.Coalitions[oIdx].Id : d.Coalition,
                FacilityId = d.FacilityId, AaaSiteId = d.AaaSiteId, SectorId = d.SectorId,
                AirfieldId = d.AirfieldId, Lat = d.Lat, Lon = d.Lon, RadiusMeters = d.RadiusMeters,
                TicketValue = d.TicketValue, Health = 1.0, TicketsDrained = 0.0, Destroyed = false,
            };
        }
        _cycleNumber = 1;
        _currentMissionDate = _operation.MissionDate;
        _currentWeatherSeed = _operation.Weather.SemiDynamicSeed;
        _dynamicTaskCount = 0; _elapsedSeconds = 0.0; _durationSeconds = _operation.DurationSeconds;
        _inDebrief = _rotationPending = false; _debriefRemainingSeconds = 0.0;
        _victoryReason = VictoryReason.None; _winnerCoalitionIndex = -1; _winnerCoalitionId = string.Empty;
        BriefingDirty = FrontlineDirty = ObjectivesDirty = RosterDirty = true;
    }
}
