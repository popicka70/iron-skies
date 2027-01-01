using System;
using IronSkies.FlightModel.Math;
using IronSkies.FlightModel.Net;
using IronSkies.FlightModel.World;

namespace IronSkies.FlightModel.Online;

/// <summary>Dynamic Enduring-Confrontation task archetype encoded in <see cref="OnlineDynamicTaskSlot.Kind"/>.</summary>
public enum OnlineTaskKind : byte
{
    BomberStreamEscort = 1, BomberStreamIntercept = 2, FrontlineCas = 3,
    LogisticsInterdiction = 4, AerialRecon = 5, AirSuperiorityCap = 6,
}

/// <summary>Lifecycle status encoded in <see cref="OnlineDynamicTaskSlot.Status"/>.</summary>
public enum OnlineTaskStatus : byte { Inactive = 0, Active = 1, Succeeded = 2, Failed = 3, Expired = 4 }

/// <summary>Lightweight bitflags returned by <see cref="OnlineTaskGenerator.Tick"/> with zero heap allocations.</summary>
[Flags]
public enum OnlineTaskTickEvents : uint
{
    None = 0, BomberRaidRequested = 1u << 0, ConvoyRequested = 1u << 1, ReconFlightRequested = 1u << 2,
    TicketRewardAwarded = 1u << 3, GciTaskAssigned = 1u << 4, TasksUpdated = 1u << 5,
    ReconTargetRevealed = 1u << 6, SectorProgressShifted = 1u << 7,
}

/// <summary>Server-side world spawn category emitted when a dynamic task activates.</summary>
public enum OnlineTaskSpawnKind : byte { BomberRaid = 1, LogisticsConvoy = 2, ReconFlight = 3, FrontlineGroundBattle = 4, GroundAttackRaid = 5 }

/// <summary>Value-type spawn directive queued for the server's AI / TrafficWorld spawner.</summary>
public readonly record struct OnlineTaskSpawnRequest(
    uint TaskId, uint PairedTaskId, OnlineTaskSpawnKind SpawnKind, string CoalitionId, string TargetCoalitionId,
    string OriginAirfieldId, string TargetId, string SectorId,
    double OriginLat, double OriginLon, double TargetLat, double TargetLon, int UnitCount);

/// <summary>Value-type ticket drain event emitted when a coalition completes a dynamic task.</summary>
public readonly record struct OnlineTaskTicketDrain(
    uint TaskId, OnlineTaskKind Kind, string BeneficiaryCoalitionId,
    string VictimCoalitionId, int VictimCoalitionIndex, double DrainAmount);

/// <summary>Value-type GCI task-assignment callout queued for coalition-scoped delivery.</summary>
public readonly record struct OnlineTaskGciAlert(
    uint TaskId, OnlineTaskKind Kind, string CoalitionId, string TitleKey, string SectorId, double Lat, double Lon);

/// <summary>Value-type frontline sector shift queued when CAS kills move ground battle momentum.</summary>
public readonly record struct OnlineTaskSectorShift(
    uint TaskId, string SectorId, string AttackingCoalitionId, double ProgressDelta);

/// <summary>Value-type summary returned by <see cref="OnlineTaskGenerator.Tick"/> (0 B/tick).</summary>
public readonly record struct OnlineTaskTickResult(
    OnlineTaskTickEvents Events, int ActiveTaskCount, int NewlyCreatedCount, int CompletedCount,
    int FailedOrExpiredCount, double TotalTicketDrainDelta, int PendingSpawnRequests,
    int PendingTicketDrains, int PendingGciAlerts);

/// <summary>Read-only server-side metadata snapshot for one dynamic task (never broadcast raw to enemies).</summary>
public readonly record struct OnlineTaskMetadata(
    uint TaskId, uint PairedTaskId, OnlineTaskKind Kind, OnlineTaskStatus Status,
    string CoalitionId, string TargetCoalitionId, string SectorId, string TargetId, string OriginAirfieldId,
    double ExactLat, double ExactLon, double CoarseLat, double CoarseLon, double SearchRadiusM,
    byte ProgressPercent, double TimeRemainingS, int TotalUnits, int DestroyedUnits, uint TrafficGroupId);

/// <summary>
/// Authoritative engine-free Enduring-Confrontation dynamic task generator (Spec 0128 / ADR-0063).
/// Maintains 3–5 simultaneous timed tasks per coalition, pairs opposing bomber escort/intercept tasks,
/// resolves &gt;= 70% convoy interdiction, frontline CAS sector shifts, CAP air superiority, and
/// recon overfly + verified friendly RTB reveal with strict coalition isolation (zero spy leaks).
/// Steady-state <see cref="Tick"/> and telemetry updates perform strictly zero heap allocations.
/// </summary>
public sealed class OnlineTaskGenerator
{
    public const int DefaultMinTasksPerCoalition = 3;
    public const int DefaultMaxTasksPerCoalition = 5;
    public const double DefaultTaskDurationSeconds = 1800.0;
    public const double DefaultRetainFinishedSeconds = 20.0;
    public const double BlitzRetainFinishedSeconds = 4.0;
    public const double ConvoyInterdictionThreshold = 0.70;
    public const double BomberInterceptThreshold = 0.70;
    public const double ReconHorizontalRadiusMeters = 2500.0;
    public const double ReconMinAltitudeAglMeters = 800.0;
    public const double ReconMaxAltitudeAglMeters = 6500.0;
    public const double ReconPinpointRadiusMeters = 500.0;
    public const double ReconSearchRadiusMeters = 4500.0;
    public const double CapZoneRadiusMeters = 18000.0;
    public const double CapHoldTargetSeconds = 120.0;
    public const int DefaultCasTargetKills = 6;
    public const int DefaultConvoyUnitCount = 8;
    public const int DefaultBomberFlightCount = 4;
    public const double CasKillSectorProgressStep = 10.0;

    private const int MaxTrackedReconPeers = 128;
    private const int MaxEventQueue = 32;
    private const int MaxRevealedIntel = 64;

    private struct AirfieldPoint { public string AirfieldId; public int CoalitionIndex; public AirfieldTier Tier; public double Lat, Lon; }

    private struct TaskRecord
    {
        public bool Used, KeepWhenRevealed, IsGroundAttackWave;
        public uint TaskId, PairedTaskId, TrafficGroupId, RevealedCoalitionMask;
        public OnlineTaskKind Kind;
        public OnlineTaskStatus Status;
        public int CoalitionIndex, TargetCoalitionIndex, TotalUnits, DestroyedUnits, FrameFriendlyCapCount, FrameEnemyCapCount;
        public string CoalitionId, TargetCoalitionId, TitleKey, SectorId, TargetId, OriginAirfieldId;
        public double ExactLat, ExactLon, CoarseLat, CoarseLon, SearchRadiusM, TimeRemainingS, FinishedAgeS, TicketReward, CapHoldSeconds;
        public byte ProgressPercent;
    }

    private struct ReconCarrierRecord { public bool Active; public long PeerId; public int CoalitionIndex; public uint TaskId; public string TargetId; }

    private struct RevealedIntelRecord { public bool Used; public string TargetId; public double ExactLat, ExactLon; public uint CoalitionMask; }

    private readonly OperationDefinition _operation;
    private readonly OperationAiTuning _tuning;
    private readonly OnlinePlayMode _playMode;
    private readonly int _coopPlayerCoalitionIndex;
    private readonly int _minTasksPerCoalition, _maxTasksPerCoalition, _targetTasksPerCoalition;
    private readonly double _defaultDurationS, _effectiveCapHoldTargetS, _retainFinishedSeconds;
    private int _blitzWaveToggle;
    private readonly AirfieldPoint[] _airfields;
    private readonly TaskRecord[] _tasks = new TaskRecord[OnlineNetProtocol.MaxDynamicTasks];
    private readonly ReconCarrierRecord[] _reconCarriers = new ReconCarrierRecord[MaxTrackedReconPeers];
    private readonly RevealedIntelRecord[] _revealedIntel = new RevealedIntelRecord[MaxRevealedIntel];
    private readonly OnlineTaskSpawnRequest[] _spawnQueue = new OnlineTaskSpawnRequest[MaxEventQueue];
    private readonly OnlineTaskTicketDrain[] _ticketQueue = new OnlineTaskTicketDrain[MaxEventQueue];
    private readonly OnlineTaskGciAlert[] _gciQueue = new OnlineTaskGciAlert[MaxEventQueue];
    private readonly OnlineTaskSectorShift[] _sectorShiftQueue = new OnlineTaskSectorShift[MaxEventQueue];
    private readonly int[] _coalitionActiveScratch = new int[OperationDefinition.MaxCoalitions];

    private DeterministicRandom _rng;
    private uint _nextTaskId = 1u;
    private int _spawnQueueCount, _ticketQueueCount, _gciQueueCount, _sectorShiftQueueCount, _revealedIntelCount;
    private double _lastTickTicketDrain;
    private OnlineTaskTickEvents _pendingEvents;

    public OnlineTaskGenerator(
        OperationDefinition operation, AirfieldCatalog? airfieldCatalog = null, ulong? seedOverride = null,
        int minTasksPerCoalition = DefaultMinTasksPerCoalition, int maxTasksPerCoalition = DefaultMaxTasksPerCoalition,
        double defaultTaskDurationSeconds = DefaultTaskDurationSeconds,
        OnlinePlayMode? playModeOverride = null, int coopPlayerCoalitionIndex = -1)
    {
        _operation = operation ?? throw new ArgumentNullException(nameof(operation));
        OperationDefinition.Validate(operation);
        _tuning = operation.EffectiveAiTuning;
        _playMode = playModeOverride ?? operation.DefaultPlayMode;
        _coopPlayerCoalitionIndex = _playMode == OnlinePlayMode.Coop
            ? (coopPlayerCoalitionIndex >= 0 && coopPlayerCoalitionIndex < operation.Coalitions.Length
                ? coopPlayerCoalitionIndex
                : operation.FindCoalitionIndex(operation.ResolveEffectiveCoopCoalition()))
            : -1;

        _minTasksPerCoalition = minTasksPerCoalition < 1 ? DefaultMinTasksPerCoalition : minTasksPerCoalition;
        _maxTasksPerCoalition = maxTasksPerCoalition < _minTasksPerCoalition ? _minTasksPerCoalition : maxTasksPerCoalition;
        int capPerSide = OnlineNetProtocol.MaxDynamicTasks / operation.Coalitions.Length;
        if (_maxTasksPerCoalition > capPerSide) _maxTasksPerCoalition = capPerSide;
        if (_minTasksPerCoalition > _maxTasksPerCoalition) _minTasksPerCoalition = _maxTasksPerCoalition;
        _targetTasksPerCoalition = operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            ? (_tuning.MaxConcurrentBomberWaves > 0
                ? (_tuning.MaxConcurrentBomberWaves < _maxTasksPerCoalition ? _tuning.MaxConcurrentBomberWaves : _maxTasksPerCoalition)
                : 2)
            : _maxTasksPerCoalition;
        _retainFinishedSeconds = operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            ? BlitzRetainFinishedSeconds
            : DefaultRetainFinishedSeconds;
        double tempo = _tuning.AirCombatTempoMultiplier >= OperationAiTuning.MinTempoMultiplier
            ? _tuning.AirCombatTempoMultiplier
            : 1.0;
        double baseDurationS = defaultTaskDurationSeconds > 30.0 && double.IsFinite(defaultTaskDurationSeconds)
            ? defaultTaskDurationSeconds : DefaultTaskDurationSeconds;
        _defaultDurationS = operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            ? DeterministicMath.Clamp(operation.DurationSeconds, 180.0, 420.0)
            : (tempo > 1.001
                ? DeterministicMath.Max(180.0, baseDurationS / tempo)
                : baseDurationS);
        _effectiveCapHoldTargetS = DeterministicMath.Max(30.0, CapHoldTargetSeconds / tempo);

        _rng = new DeterministicRandom(seedOverride ?? ComputeOperationSeed(operation));
        var slots = new SpawnSlotManager(operation, airfieldCatalog);
        _airfields = new AirfieldPoint[operation.Airfields.Length];
        for (int a = 0; a < operation.Airfields.Length; a++)
        {
            OperationAirfieldDef af = operation.Airfields[a];
            var (lat, lon, _) = slots.GetAirfieldCenter(a);
            _airfields[a] = new AirfieldPoint
            {
                AirfieldId = af.AirfieldId, CoalitionIndex = operation.FindCoalitionIndex(af.Coalition),
                Tier = af.Tier, Lat = lat, Lon = lon,
            };
        }

        SeedInitialTasks();
    }

    public OperationDefinition Operation => _operation;
    public int MinTasksPerCoalition => _minTasksPerCoalition;
    public int MaxTasksPerCoalition => _maxTasksPerCoalition;
    public int PendingSpawnRequestCount => _spawnQueueCount;
    public int PendingTicketDrainCount => _ticketQueueCount;
    public int PendingGciAlertCount => _gciQueueCount;
    public int PendingSectorShiftCount => _sectorShiftQueueCount;

    public static string GetTitleKey(OnlineTaskKind kind) => GetTitleKey(kind, OnlineMissionProfile.TheatreOps);

    public static string GetTitleKey(OnlineTaskKind kind, OnlineMissionProfile profile) => kind switch
    {
        OnlineTaskKind.BomberStreamEscort => "online.task.bomber_escort",
        OnlineTaskKind.BomberStreamIntercept => profile switch
        {
            OnlineMissionProfile.BlitzWaveDefense => "online.task.blitz_wave_defense",
            OnlineMissionProfile.BomberSwarmDefense => "online.task.bomber_swarm_defense",
            _ => "online.task.bomber_intercept",
        },
        OnlineTaskKind.FrontlineCas => "online.task.frontline_cas",
        OnlineTaskKind.LogisticsInterdiction => "online.task.logistics_interdiction",
        OnlineTaskKind.AerialRecon => "online.task.aerial_recon",
        _ => "online.task.air_superiority_cap",
    };

    public int GetActiveTaskCount(string? coalitionId)
    {
        int colIdx = _operation.FindCoalitionIndex(coalitionId);
        return colIdx >= 0 ? CountActiveTasksForCoalition(colIdx) : 0;
    }

    public int CopyCoalitionDynamicTasks(string? viewerCoalition, Span<OnlineDynamicTaskSlot> destination)
    {
        int viewerIdx = _operation.FindCoalitionIndex(viewerCoalition);
        if (viewerIdx < 0 || destination.IsEmpty) return 0;
        int written = 0;
        for (int i = 0; i < _tasks.Length && written < destination.Length; i++)
        {
            ref readonly TaskRecord t = ref _tasks[i];
            if (!t.Used || t.CoalitionIndex != viewerIdx) continue;
            destination[written++] = BuildTaskSlotForViewer(in t, viewerIdx);
        }

        return written;
    }

    public bool TryGetTaskMetadata(uint taskId, out OnlineTaskMetadata metadata)
    {
        int idx = FindTaskIndex(taskId);
        if (idx < 0) { metadata = default; return false; }
        ref readonly TaskRecord t = ref _tasks[idx];
        metadata = new OnlineTaskMetadata(
            t.TaskId, t.PairedTaskId, t.Kind, t.Status, t.CoalitionId, t.TargetCoalitionId,
            t.SectorId, t.TargetId, t.OriginAirfieldId, t.ExactLat, t.ExactLon, t.CoarseLat, t.CoarseLon,
            t.SearchRadiusM, t.ProgressPercent, t.TimeRemainingS, t.TotalUnits, t.DestroyedUnits, t.TrafficGroupId);
        return true;
    }

    public bool BindTrafficGroup(uint taskId, uint trafficGroupId, int totalUnits = 0)
    {
        int idx = FindTaskIndex(taskId);
        if (idx < 0) return false;
        _tasks[idx].TrafficGroupId = trafficGroupId;
        if (totalUnits > 0) _tasks[idx].TotalUnits = totalUnits;
        return true;
    }

    public bool IsPeerCarryingReconFilm(long peerId, out uint taskId)
    {
        for (int i = 0; i < _reconCarriers.Length; i++)
            if (_reconCarriers[i].Active && _reconCarriers[i].PeerId == peerId) { taskId = _reconCarriers[i].TaskId; return true; }
        taskId = 0u;
        return false;
    }

    public bool IsTargetRevealedForCoalition(string? targetId, string? viewerCoalition)
    {
        int colIdx = _operation.FindCoalitionIndex(viewerCoalition);
        if (colIdx < 0 || string.IsNullOrWhiteSpace(targetId)) return false;
        uint bit = 1u << colIdx;
        string trimmed = targetId.Trim();
        for (int i = 0; i < _revealedIntelCount; i++)
            if (_revealedIntel[i].Used && (_revealedIntel[i].CoalitionMask & bit) != 0u
                && string.Equals(_revealedIntel[i].TargetId, trimmed, StringComparison.OrdinalIgnoreCase))
                return true;
        return false;
    }

    public bool IsTaskRevealedForCoalition(uint taskId, string? viewerCoalition)
    {
        int colIdx = _operation.FindCoalitionIndex(viewerCoalition);
        int idx = FindTaskIndex(taskId);
        return colIdx >= 0 && idx >= 0 && _tasks[idx].CoalitionIndex == colIdx
            && (_tasks[idx].RevealedCoalitionMask & (1u << colIdx)) != 0u;
    }

    /// <summary>Updates recon camera overfly (&lt;= 2,500 m, 800..6,500 m AGL) and CAP zone presence (0 B/tick).</summary>
    public bool UpdatePeerTelemetry(long peerId, string? peerCoalitionId, double lat, double lon, double altitudeAglM)
    {
        if (peerId == 0 || !double.IsFinite(lat) || !double.IsFinite(lon) || !double.IsFinite(altitudeAglM)) return false;
        int peerCol = _operation.FindCoalitionIndex(peerCoalitionId);
        if (peerCol < 0) return false;

        bool capturedFilm = false;
        bool inReconAlt = altitudeAglM >= ReconMinAltitudeAglMeters && altitudeAglM <= ReconMaxAltitudeAglMeters;
        bool airborneForCap = altitudeAglM >= 100.0;

        for (int i = 0; i < _tasks.Length; i++)
        {
            ref TaskRecord t = ref _tasks[i];
            if (!t.Used || t.Status != OnlineTaskStatus.Active) continue;

            if (t.Kind == OnlineTaskKind.AerialRecon && t.CoalitionIndex == peerCol && inReconAlt
                && (t.RevealedCoalitionMask & (1u << peerCol)) == 0u)
            {
                if (SpawnSlotManager.HorizontalDistanceMeters(t.ExactLat, t.ExactLon, lat, lon) <= ReconHorizontalRadiusMeters)
                {
                    SetReconCarrier(peerId, peerCol, t.TaskId, t.TargetId);
                    if (t.ProgressPercent < 50) { t.ProgressPercent = 50; _pendingEvents |= OnlineTaskTickEvents.TasksUpdated; }
                    capturedFilm = true;
                }
            }
            else if (t.Kind == OnlineTaskKind.AirSuperiorityCap && airborneForCap
                && SpawnSlotManager.HorizontalDistanceMeters(t.ExactLat, t.ExactLon, lat, lon) <= t.SearchRadiusM)
            {
                if (t.CoalitionIndex == peerCol) t.FrameFriendlyCapCount++;
                else t.FrameEnemyCapCount++;
            }
        }

        return capturedFilm;
    }

    /// <summary>Unlocks recon target coordinates ONLY for the recon peer's coalition upon verified friendly RTB (0 B).</summary>
    public bool NotifyPeerSortieEnded(long peerId, string? peerCoalitionId, SortieOutcomeKind outcome, bool verifiedFriendlyLanding)
    {
        int carrierIdx = FindReconCarrierIndex(peerId);
        if (carrierIdx < 0) return false;

        ReconCarrierRecord carrier = _reconCarriers[carrierIdx];
        _reconCarriers[carrierIdx] = default;

        int peerCol = _operation.FindCoalitionIndex(peerCoalitionId);
        if (peerCol < 0) peerCol = carrier.CoalitionIndex;
        int taskIdx = FindTaskIndex(carrier.TaskId);
        if (taskIdx < 0) return false;

        ref TaskRecord t = ref _tasks[taskIdx];
        if (!t.Used || t.Kind != OnlineTaskKind.AerialRecon || t.CoalitionIndex != peerCol) return false;

        if (outcome == SortieOutcomeKind.Rtb && verifiedFriendlyLanding && t.Status == OnlineTaskStatus.Active)
        {
            uint bit = 1u << peerCol;
            t.RevealedCoalitionMask |= bit;
            t.KeepWhenRevealed = true;
            t.ProgressPercent = 100;
            RecordRevealedIntel(t.TargetId, t.ExactLat, t.ExactLon, bit);
            CompleteTask(ref t, OnlineTaskStatus.Succeeded);
            _pendingEvents |= OnlineTaskTickEvents.ReconTargetRevealed;
            return true;
        }

        if (t.Status == OnlineTaskStatus.Active && !AnyCarrierForTask(t.TaskId) && t.ProgressPercent > 0)
        {
            t.ProgressPercent = 0;
            _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
        }

        return false;
    }

    /// <summary>Updates paired Bomber Escort / Bomber Intercept progress and resolves win/loss (0 B).</summary>
    public bool ReportBomberRaidProgress(
        uint taskId, int totalBombers, int survivingBombers, double routeProgress01, bool bombsDelivered)
    {
        int idx = FindTaskIndex(taskId);
        if (idx < 0) return false;
        ref TaskRecord t = ref _tasks[idx];
        if (!t.Used || t.Status != OnlineTaskStatus.Active
            || (t.Kind != OnlineTaskKind.BomberStreamEscort && t.Kind != OnlineTaskKind.BomberStreamIntercept))
            return false;

        int escortIdx = t.Kind == OnlineTaskKind.BomberStreamEscort ? idx : FindTaskIndex(t.PairedTaskId);
        int interceptIdx = t.Kind == OnlineTaskKind.BomberStreamIntercept ? idx : FindTaskIndex(t.PairedTaskId);
        int safeTotal = totalBombers > 0 ? totalBombers : (t.TotalUnits > 1 ? t.TotalUnits : 1);
        int safeSurviving = survivingBombers < 0 ? 0 : (survivingBombers > safeTotal ? safeTotal : survivingBombers);
        int destroyed = safeTotal - safeSurviving;
        bool interceptMet = destroyed * 10 >= safeTotal * 7;
        double routeClamped = DeterministicMath.Clamp(double.IsFinite(routeProgress01) ? routeProgress01 : 0.0, 0.0, 1.0);

        bool broadcastChanged = false;
        if (escortIdx >= 0 && _tasks[escortIdx].Status == OnlineTaskStatus.Active)
        {
            byte prevPct = _tasks[escortIdx].ProgressPercent;
            int prevDestroyed = _tasks[escortIdx].DestroyedUnits;
            byte nextPct = (byte)DeterministicMath.Floor(routeClamped * 100.0 + 0.5);
            _tasks[escortIdx].TotalUnits = safeTotal;
            _tasks[escortIdx].DestroyedUnits = destroyed;
            _tasks[escortIdx].ProgressPercent = nextPct;
            if (destroyed != prevDestroyed
                || (nextPct / 5) != (prevPct / 5)
                || (nextPct >= 100 && prevPct < 100))
            {
                broadcastChanged = true;
            }
        }

        if (interceptIdx >= 0 && _tasks[interceptIdx].Status == OnlineTaskStatus.Active)
        {
            byte prevPct = _tasks[interceptIdx].ProgressPercent;
            int prevDestroyed = _tasks[interceptIdx].DestroyedUnits;
            byte nextPct = (byte)DeterministicMath.Floor(((double)destroyed / safeTotal) * 100.0 + 0.5);
            _tasks[interceptIdx].TotalUnits = safeTotal;
            _tasks[interceptIdx].DestroyedUnits = destroyed;
            _tasks[interceptIdx].ProgressPercent = nextPct;
            if (destroyed != prevDestroyed
                || (nextPct / 5) != (prevPct / 5)
                || (nextPct >= 100 && prevPct < 100))
            {
                broadcastChanged = true;
            }
        }

        if (interceptMet || safeSurviving == 0)
        {
            _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
            if (interceptIdx >= 0 && _tasks[interceptIdx].Status == OnlineTaskStatus.Active)
            { _tasks[interceptIdx].ProgressPercent = 100; CompleteTask(ref _tasks[interceptIdx], OnlineTaskStatus.Succeeded); }
            if (escortIdx >= 0 && _tasks[escortIdx].Status == OnlineTaskStatus.Active)
                CompleteTask(ref _tasks[escortIdx], OnlineTaskStatus.Failed);
            return true;
        }

        if (bombsDelivered && safeSurviving > 0)
        {
            _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
            if (escortIdx >= 0 && _tasks[escortIdx].Status == OnlineTaskStatus.Active)
            { _tasks[escortIdx].ProgressPercent = 100; CompleteTask(ref _tasks[escortIdx], OnlineTaskStatus.Succeeded); }
            if (interceptIdx >= 0 && _tasks[interceptIdx].Status == OnlineTaskStatus.Active)
                CompleteTask(ref _tasks[interceptIdx], OnlineTaskStatus.Failed);
            return true;
        }

        if (broadcastChanged)
        {
            _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
        }

        return true;
    }

    /// <summary>Updates convoy interdiction destruction; &gt;= 70% destroyed succeeds and awards tickets (0 B).</summary>
    public bool ReportConvoyDamage(uint taskId, int destroyedUnits, int totalUnits = 0)
    {
        int idx = FindTaskIndex(taskId);
        if (idx < 0) return false;
        ref TaskRecord t = ref _tasks[idx];
        if (!t.Used || t.Status != OnlineTaskStatus.Active || t.Kind != OnlineTaskKind.LogisticsInterdiction) return false;

        int safeTotal = totalUnits > 0 ? totalUnits : (t.TotalUnits > 1 ? t.TotalUnits : 1);
        int safeDestroyed = destroyedUnits < 0 ? 0 : (destroyedUnits > safeTotal ? safeTotal : destroyedUnits);
        t.TotalUnits = safeTotal; t.DestroyedUnits = safeDestroyed;
        t.ProgressPercent = (byte)DeterministicMath.Floor(((double)safeDestroyed / safeTotal) * 100.0 + 0.5);
        _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
        if (safeDestroyed * 10 >= safeTotal * 7) CompleteTask(ref t, OnlineTaskStatus.Succeeded);
        return true;
    }

    public bool RecordConvoyUnitDestroyed(uint taskId, int destroyedDelta = 1)
    {
        int idx = destroyedDelta > 0 ? FindTaskIndex(taskId) : -1;
        return idx >= 0 && ReportConvoyDamage(taskId, _tasks[idx].DestroyedUnits + destroyedDelta, _tasks[idx].TotalUnits);
    }

    public bool ReportConvoyArrived(uint taskId)
    {
        int idx = FindTaskIndex(taskId);
        if (idx < 0) return false;
        ref TaskRecord t = ref _tasks[idx];
        if (!t.Used || t.Status != OnlineTaskStatus.Active || t.Kind != OnlineTaskKind.LogisticsInterdiction) return false;
        CompleteTask(ref t, t.TotalUnits > 0 && t.DestroyedUnits * 10 >= t.TotalUnits * 7 ? OnlineTaskStatus.Succeeded : OnlineTaskStatus.Failed);
        return true;
    }

    /// <summary>Records frontline CAS kills, shifting contested sector progress and advancing task completion (0 B).</summary>
    public bool RecordFrontlineCasKill(
        string? attackingCoalitionId, string? sectorId, int kills = 1, OnlineMissionDirector? director = null)
    {
        if (kills <= 0) return false;
        int colIdx = _operation.FindCoalitionIndex(attackingCoalitionId);
        if (colIdx < 0) return false;

        int matchIdx = -1;
        for (int i = 0; i < _tasks.Length; i++)
        {
            ref readonly TaskRecord cand = ref _tasks[i];
            if (!cand.Used || cand.Status != OnlineTaskStatus.Active || cand.Kind != OnlineTaskKind.FrontlineCas || cand.CoalitionIndex != colIdx)
                continue;
            if (string.IsNullOrWhiteSpace(sectorId) || string.Equals(cand.SectorId, sectorId.Trim(), StringComparison.OrdinalIgnoreCase))
            { matchIdx = i; break; }
        }

        if (matchIdx < 0) return false;
        ref TaskRecord t = ref _tasks[matchIdx];
        t.DestroyedUnits += kills;
        int targetKills = t.TotalUnits > 1 ? t.TotalUnits : 1;
        t.ProgressPercent = (byte)DeterministicMath.Floor(DeterministicMath.Clamp((double)t.DestroyedUnits / targetKills, 0.0, 1.0) * 100.0 + 0.5);

        double shiftDelta = kills * CasKillSectorProgressStep;
        if (_sectorShiftQueueCount < _sectorShiftQueue.Length)
            _sectorShiftQueue[_sectorShiftQueueCount++] = new OnlineTaskSectorShift(t.TaskId, t.SectorId, t.CoalitionId, shiftDelta);
        _pendingEvents |= OnlineTaskTickEvents.SectorProgressShifted | OnlineTaskTickEvents.TasksUpdated;
        if (director is not null && t.SectorId.Length > 0) ApplySectorShiftToDirector(director, t.SectorId, t.CoalitionId, shiftDelta);
        if (t.DestroyedUnits >= targetKills) CompleteTask(ref t, OnlineTaskStatus.Succeeded);
        return true;
    }

    /// <summary>Records an air kill inside an active Air Superiority CAP zone (0 B).</summary>
    public bool RecordCapAirKill(string? killerCoalitionId, double lat, double lon)
    {
        int colIdx = _operation.FindCoalitionIndex(killerCoalitionId);
        if (colIdx < 0 || !double.IsFinite(lat) || !double.IsFinite(lon)) return false;

        bool matched = false;
        for (int i = 0; i < _tasks.Length; i++)
        {
            ref TaskRecord t = ref _tasks[i];
            if (!t.Used || t.Status != OnlineTaskStatus.Active || t.Kind != OnlineTaskKind.AirSuperiorityCap || t.CoalitionIndex != colIdx)
                continue;
            if (SpawnSlotManager.HorizontalDistanceMeters(t.ExactLat, t.ExactLon, lat, lon) > t.SearchRadiusM) continue;

            t.CapHoldSeconds += _effectiveCapHoldTargetS * 0.25;
            t.ProgressPercent = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(t.CapHoldSeconds / _effectiveCapHoldTargetS, 0.0, 1.0) * 100.0 + 0.5);
            _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
            if (t.CapHoldSeconds >= _effectiveCapHoldTargetS) CompleteTask(ref t, OnlineTaskStatus.Succeeded);
            matched = true;
        }

        return matched;
    }

    /// <summary>Advances timers, CAP hold progress, retention, and replenishment into 3–5 active tasks/coalition (0 B/tick).</summary>
    public OnlineTaskTickResult Tick(double dt)
    {
        if (!double.IsFinite(dt) || dt < 0.0)
            return new OnlineTaskTickResult(OnlineTaskTickEvents.None, CountTotalActiveTasks(), 0, 0, 0, 0.0, _spawnQueueCount, _ticketQueueCount, _gciQueueCount);

        OnlineTaskTickEvents events = _pendingEvents;
        _pendingEvents = OnlineTaskTickEvents.None;
        double ticketDrainDelta = _lastTickTicketDrain;
        _lastTickTicketDrain = 0.0;
        int newlyCreated = 0, completed = 0, expiredOrFailed = 0;

        for (int i = 0; i < _tasks.Length; i++)
        {
            ref TaskRecord t = ref _tasks[i];
            if (!t.Used) continue;
            if (t.Status == OnlineTaskStatus.Active)
            {
                if (t.Kind == OnlineTaskKind.AirSuperiorityCap && dt > 0.0)
                {
                    int advantage = t.FrameFriendlyCapCount - t.FrameEnemyCapCount;
                    t.FrameFriendlyCapCount = t.FrameEnemyCapCount = 0;
                    if (advantage > 0)
                    {
                        t.CapHoldSeconds += dt * (advantage > 2 ? 2.0 : advantage);
                        byte nextProg = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(t.CapHoldSeconds / _effectiveCapHoldTargetS, 0.0, 1.0) * 100.0 + 0.5);
                        if (nextProg != t.ProgressPercent) { t.ProgressPercent = nextProg; events |= OnlineTaskTickEvents.TasksUpdated; }
                        if (t.CapHoldSeconds >= _effectiveCapHoldTargetS) { CompleteTask(ref t, OnlineTaskStatus.Succeeded); completed++; continue; }
                    }
                }

                if (dt > 0.0)
                {
                    t.TimeRemainingS = DeterministicMath.Max(0.0, t.TimeRemainingS - dt);
                    if (t.TimeRemainingS <= 0.0) { ClearCarriersForTask(t.TaskId); CompleteTask(ref t, OnlineTaskStatus.Expired); expiredOrFailed++; }
                }
            }
            else if (dt > 0.0)
            {
                t.FinishedAgeS += dt;
                if (!t.KeepWhenRevealed && t.FinishedAgeS >= _retainFinishedSeconds) { t = default; events |= OnlineTaskTickEvents.TasksUpdated; }
            }
        }

        for (int c = 0; c < _operation.Coalitions.Length; c++) _coalitionActiveScratch[c] = CountActiveTasksForCoalition(c);
        int desiredBomberPairs = _tuning.MaxConcurrentBomberWaves;
        if (_operation.Coalitions.Length >= 2 && desiredBomberPairs > 0)
        {
            int activePairs = CountActiveBomberPairs();
            while (activePairs < desiredBomberPairs)
            {
                int attacker = ResolveBomberAttackerCoalition();
                int defender = (attacker + 1) % _operation.Coalitions.Length;
                if (_coalitionActiveScratch[attacker] >= _maxTasksPerCoalition || _coalitionActiveScratch[defender] >= _maxTasksPerCoalition)
                    break;
                if (!TryCreatePairedBomberTasks(attacker, defender)) break;
                _coalitionActiveScratch[attacker]++; _coalitionActiveScratch[defender]++; newlyCreated += 2;
                activePairs++;
            }
        }

        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            while (_coalitionActiveScratch[c] < _targetTasksPerCoalition && TryCreateSingleTask(c, PickNextTaskKindForCoalition(c)))
            { _coalitionActiveScratch[c]++; newlyCreated++; }
        }

        events |= _pendingEvents; _pendingEvents = OnlineTaskTickEvents.None;
        ticketDrainDelta += _lastTickTicketDrain; _lastTickTicketDrain = 0.0;
        return new OnlineTaskTickResult(events, CountTotalActiveTasks(), newlyCreated, completed, expiredOrFailed,
            ticketDrainDelta, _spawnQueueCount, _ticketQueueCount, _gciQueueCount);
    }

    public int DrainSpawnRequests(Span<OnlineTaskSpawnRequest> destination) => DrainArray(_spawnQueue, ref _spawnQueueCount, destination);

    /// <summary>
    /// Re-queues spawn directives for currently active air tasks (<see cref="OnlineTaskKind.BomberStreamEscort"/>
    /// and <see cref="OnlineTaskKind.AerialRecon"/>) that are not already pending in the spawn queue.
    /// Used when an idle server sheds airborne AI at 0 humans so the next joining player immediately
    /// receives fresh bomber swarms and recon flights instead of waiting out the task timer (0 B).
    /// </summary>
    public int RequeueActiveAirTaskSpawns()
    {
        int added = 0;
        for (int i = 0; i < _tasks.Length; i++)
        {
            ref readonly TaskRecord t = ref _tasks[i];
            if (!t.Used || t.Status != OnlineTaskStatus.Active) continue;
            OnlineTaskSpawnKind spawnKind;
            if (t.Kind == OnlineTaskKind.BomberStreamEscort)
                spawnKind = t.IsGroundAttackWave ? OnlineTaskSpawnKind.GroundAttackRaid : OnlineTaskSpawnKind.BomberRaid;
            else if (t.Kind == OnlineTaskKind.AerialRecon) spawnKind = OnlineTaskSpawnKind.ReconFlight;
            else continue;

            bool alreadyQueued = false;
            for (int q = 0; q < _spawnQueueCount; q++)
            {
                if (_spawnQueue[q].TaskId == t.TaskId && _spawnQueue[q].SpawnKind == spawnKind)
                {
                    alreadyQueued = true;
                    break;
                }
            }
            if (alreadyQueued) continue;

            double oLat = t.ExactLat, oLon = t.ExactLon;
            for (int a = 0; a < _airfields.Length; a++)
            {
                if (string.Equals(_airfields[a].AirfieldId, t.OriginAirfieldId, StringComparison.OrdinalIgnoreCase))
                {
                    oLat = _airfields[a].Lat;
                    oLon = _airfields[a].Lon;
                    break;
                }
            }

            EnqueueSpawn(new OnlineTaskSpawnRequest(
                t.TaskId, t.PairedTaskId, spawnKind, t.CoalitionId, t.TargetCoalitionId,
                t.OriginAirfieldId, t.TargetId, t.SectorId, oLat, oLon, t.ExactLat, t.ExactLon,
                t.TotalUnits > 0 ? t.TotalUnits : DefaultBomberFlightCount));
            added++;
        }
        return added;
    }
    public int DrainTicketDrains(Span<OnlineTaskTicketDrain> destination) => DrainArray(_ticketQueue, ref _ticketQueueCount, destination);
    public int DrainGciAlerts(Span<OnlineTaskGciAlert> destination) => DrainArray(_gciQueue, ref _gciQueueCount, destination);
    public int DrainSectorShifts(Span<OnlineTaskSectorShift> destination) => DrainArray(_sectorShiftQueue, ref _sectorShiftQueueCount, destination);

    public double ApplyPendingTicketDrains(OnlineMissionDirector director)
    {
        ArgumentNullException.ThrowIfNull(director);
        double total = 0.0;
        for (int i = 0; i < _ticketQueueCount; i++) { director.DrainCoalitionTickets(_ticketQueue[i].VictimCoalitionIndex, _ticketQueue[i].DrainAmount); total += _ticketQueue[i].DrainAmount; }
        _ticketQueueCount = 0;
        return total;
    }

    /// <summary>
    /// Builds a strictly coalition-filtered <see cref="OnlineObjectivePacket"/> (zero spy leaks!):
    /// returns ONLY dynamic tasks visible to <paramref name="viewerCoalition"/> and ONLY
    /// <see cref="OnlineDynamicTaskSlot.RevealedByRecon"/> coordinates unlocked by <paramref name="viewerCoalition"/>.
    /// </summary>
    public OnlineObjectivePacket BuildCoalitionObjectivePacket(OnlineMissionDirector director, string? viewerCoalition)
    {
        ArgumentNullException.ThrowIfNull(director);
        OperationDefinition op = director.Operation;

        var coalitions = new OnlineCoalitionTickets[op.Coalitions.Length];
        for (int i = 0; i < op.Coalitions.Length; i++)
            coalitions[i] = new OnlineCoalitionTickets(op.Coalitions[i].Id, (int)DeterministicMath.Floor(director.GetCoalitionTickets(i) + 0.5), op.Coalitions[i].InitialTickets);

        ReadOnlySpan<StaticTargetState> staticSpan = director.StaticTargets;
        var targets = new OnlineStaticTargetStatus[staticSpan.Length];
        for (int i = 0; i < staticSpan.Length; i++)
        {
            ref readonly StaticTargetState t = ref staticSpan[i];
            byte hp = (byte)DeterministicMath.Floor(DeterministicMath.Clamp(t.Health, 0.0, 1.0) * 100.0 + 0.5);
            targets[i] = new OnlineStaticTargetStatus(t.Id, t.Name, t.Kind, t.OwnerCoalitionId, t.Lat, t.Lon, hp, t.Destroyed);
        }

        int viewerIdx = op.FindCoalitionIndex(viewerCoalition);
        if (viewerIdx < 0) return new OnlineObjectivePacket(coalitions, targets, Array.Empty<OnlineDynamicTaskSlot>());

        int visibleCount = 0;
        for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Used && _tasks[i].CoalitionIndex == viewerIdx) visibleCount++;
        if (visibleCount == 0) return new OnlineObjectivePacket(coalitions, targets, Array.Empty<OnlineDynamicTaskSlot>());

        var dynamicTasks = new OnlineDynamicTaskSlot[visibleCount];
        int write = 0;
        for (int i = 0; i < _tasks.Length && write < visibleCount; i++)
            if (_tasks[i].Used && _tasks[i].CoalitionIndex == viewerIdx)
                dynamicTasks[write++] = BuildTaskSlotForViewer(in _tasks[i], viewerIdx);
        return new OnlineObjectivePacket(coalitions, targets, dynamicTasks);
    }

    private void SeedInitialTasks()
    {
        int desiredBomberPairs = _tuning.MaxConcurrentBomberWaves;
        if (_operation.Coalitions.Length >= 2 && desiredBomberPairs > 0)
        {
            int created = 0;
            while (created < desiredBomberPairs && created < _maxTasksPerCoalition)
            {
                int attacker = ResolveBomberAttackerCoalition();
                int defender = (attacker + 1) % _operation.Coalitions.Length;
                if (!TryCreatePairedBomberTasks(attacker, defender)) break;
                created++;
            }
        }

        for (int c = 0; c < _operation.Coalitions.Length; c++)
        {
            int active = CountActiveTasksForCoalition(c);
            while (active < _targetTasksPerCoalition && TryCreateSingleTask(c, PickNextTaskKindForCoalition(c))) active++;
        }
    }

    private int ResolveBomberAttackerCoalition()
    {
        int forced = _tuning.BomberAttackerCoalition.Length > 0
            ? _operation.FindCoalitionIndex(_tuning.BomberAttackerCoalition)
            : -1;

        if ((_operation.MissionProfile == OnlineMissionProfile.BomberSwarmDefense
                || _operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense)
            && _playMode == OnlinePlayMode.Coop
            && _coopPlayerCoalitionIndex >= 0
            && _operation.Coalitions.Length >= 2)
        {
            if (forced >= 0 && forced != _coopPlayerCoalitionIndex) return forced;
            return (_coopPlayerCoalitionIndex + 1) % _operation.Coalitions.Length;
        }

        if (forced >= 0) return forced;
        return NextRngInt(_operation.Coalitions.Length);
    }

    private bool TryCreatePairedBomberTasks(int attackerCol, int defenderCol)
    {
        int escortSlot = FindFreeTaskSlot();
        if (escortSlot < 0) return false;
        _tasks[escortSlot].Used = true;
        int interceptSlot = FindFreeTaskSlot();
        if (interceptSlot < 0) { _tasks[escortSlot] = default; return false; }

        bool avoidActiveTargets = CountActiveBomberPairs() > 0;
        PickEnemyTarget(attackerCol, out string targetId, out string sectorId, out double targetLat, out double targetLon, avoidActiveTargets);
        PickOriginAirfield(attackerCol, preferStrategic: true, out string originAf, out double originLat, out double originLon);
        uint escortId = _nextTaskId++, interceptId = _nextTaskId++;
        string attackerId = _operation.Coalitions[attackerCol].Id, defenderId = _operation.Coalitions[defenderCol].Id;
        int bomberUnits = _tuning.BomberWaveSize > 0 ? _tuning.BomberWaveSize : DefaultBomberFlightCount;
        bool isBlitzGroundAttack = _operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense
            && ((_blitzWaveToggle++ & 1) == 0);
        OnlineTaskSpawnKind spawnKind = isBlitzGroundAttack ? OnlineTaskSpawnKind.GroundAttackRaid : OnlineTaskSpawnKind.BomberRaid;
        double interceptReward = _operation.MissionProfile is OnlineMissionProfile.BomberSwarmDefense or OnlineMissionProfile.BlitzWaveDefense ? 120.0 : 80.0;
        double escortReward = _operation.MissionProfile == OnlineMissionProfile.LongRangeBomber ? 120.0 : 90.0;

        _tasks[escortSlot] = new TaskRecord
        {
            Used = true, IsGroundAttackWave = isBlitzGroundAttack, TaskId = escortId, PairedTaskId = interceptId, Kind = OnlineTaskKind.BomberStreamEscort,
            Status = OnlineTaskStatus.Active, CoalitionIndex = attackerCol, TargetCoalitionIndex = defenderCol,
            CoalitionId = attackerId, TargetCoalitionId = defenderId, TitleKey = GetTitleKey(OnlineTaskKind.BomberStreamEscort, _operation.MissionProfile),
            SectorId = sectorId, TargetId = targetId, OriginAirfieldId = originAf,
            ExactLat = targetLat, ExactLon = targetLon, CoarseLat = targetLat, CoarseLon = targetLon,
            SearchRadiusM = 8000.0, TimeRemainingS = _defaultDurationS, TicketReward = escortReward, TotalUnits = bomberUnits,
        };
        _tasks[interceptSlot] = new TaskRecord
        {
            Used = true, IsGroundAttackWave = isBlitzGroundAttack, TaskId = interceptId, PairedTaskId = escortId, Kind = OnlineTaskKind.BomberStreamIntercept,
            Status = OnlineTaskStatus.Active, CoalitionIndex = defenderCol, TargetCoalitionIndex = attackerCol,
            CoalitionId = defenderId, TargetCoalitionId = attackerId, TitleKey = GetTitleKey(OnlineTaskKind.BomberStreamIntercept, _operation.MissionProfile),
            SectorId = sectorId, TargetId = targetId, OriginAirfieldId = originAf,
            ExactLat = targetLat, ExactLon = targetLon, CoarseLat = targetLat, CoarseLon = targetLon,
            SearchRadiusM = 12000.0, TimeRemainingS = _defaultDurationS, TicketReward = interceptReward, TotalUnits = bomberUnits,
        };

        EnqueueSpawn(new OnlineTaskSpawnRequest(escortId, interceptId, spawnKind, attackerId, defenderId,
            originAf, targetId, sectorId, originLat, originLon, targetLat, targetLon, bomberUnits));
        EnqueueGciAlert(new OnlineTaskGciAlert(escortId, OnlineTaskKind.BomberStreamEscort, attackerId, _tasks[escortSlot].TitleKey, sectorId, targetLat, targetLon));
        EnqueueGciAlert(new OnlineTaskGciAlert(interceptId, OnlineTaskKind.BomberStreamIntercept, defenderId, _tasks[interceptSlot].TitleKey, sectorId, targetLat, targetLon));
        _pendingEvents |= OnlineTaskTickEvents.BomberRaidRequested | OnlineTaskTickEvents.GciTaskAssigned | OnlineTaskTickEvents.TasksUpdated;
        return true;
    }

    private bool TryCreateSingleTask(int coalitionIndex, OnlineTaskKind kind)
    {
        int slot = FindFreeTaskSlot();
        if (slot < 0) return false;
        int enemyCol = (coalitionIndex + 1) % _operation.Coalitions.Length;
        string colId = _operation.Coalitions[coalitionIndex].Id, enemyId = _operation.Coalitions[enemyCol].Id;
        uint id = _nextTaskId++;
        string sectorId, targetId = string.Empty, originAf = string.Empty;
        double exactLat, exactLon, coarseLat, coarseLon, radiusM, reward;
        int totalUnits = 0;

        switch (kind)
        {
            case OnlineTaskKind.FrontlineCas:
                PickContestedSector(out sectorId, out exactLat, out exactLon, out double secRadKm);
                coarseLat = exactLat; coarseLon = exactLon; radiusM = DeterministicMath.Clamp(secRadKm * 400.0, 4000.0, 12000.0);
                reward = 75.0; totalUnits = DefaultCasTargetKills;
                EnqueueSpawn(new OnlineTaskSpawnRequest(id, 0u, OnlineTaskSpawnKind.FrontlineGroundBattle, colId, enemyId, string.Empty, string.Empty, sectorId, exactLat, exactLon, exactLat, exactLon, totalUnits));
                break;
            case OnlineTaskKind.LogisticsInterdiction:
                PickEnemyTarget(coalitionIndex, out targetId, out sectorId, out double destLat, out double destLon);
                PickOriginAirfield(enemyCol, preferStrategic: true, out originAf, out double sLat, out double sLon);
                exactLat = coarseLat = 0.5 * (sLat + destLat); exactLon = coarseLon = 0.5 * (sLon + destLon);
                radiusM = 8000.0; reward = 70.0; totalUnits = DefaultConvoyUnitCount;
                EnqueueSpawn(new OnlineTaskSpawnRequest(id, 0u, OnlineTaskSpawnKind.LogisticsConvoy, enemyId, colId, originAf, targetId, sectorId, sLat, sLon, destLat, destLon, totalUnits));
                _pendingEvents |= OnlineTaskTickEvents.ConvoyRequested;
                break;
            case OnlineTaskKind.AerialRecon:
                PickEnemyTarget(coalitionIndex, out targetId, out sectorId, out exactLat, out exactLon);
                PickOriginAirfield(coalitionIndex, preferStrategic: false, out originAf, out double rLat, out double rLon);
                ComputeCoarseOffset(exactLat, exactLon, out coarseLat, out coarseLon);
                radiusM = ReconSearchRadiusMeters; reward = 60.0; totalUnits = 1;
                EnqueueSpawn(new OnlineTaskSpawnRequest(id, 0u, OnlineTaskSpawnKind.ReconFlight, colId, enemyId, originAf, targetId, sectorId, rLat, rLon, exactLat, exactLon, 1));
                _pendingEvents |= OnlineTaskTickEvents.ReconFlightRequested;
                break;
            default:
                kind = OnlineTaskKind.AirSuperiorityCap;
                PickContestedSector(out sectorId, out exactLat, out exactLon, out _);
                coarseLat = exactLat; coarseLon = exactLon; radiusM = CapZoneRadiusMeters; reward = 65.0;
                break;
        }

        _tasks[slot] = new TaskRecord
        {
            Used = true, TaskId = id, Kind = kind, Status = OnlineTaskStatus.Active,
            CoalitionIndex = coalitionIndex, TargetCoalitionIndex = enemyCol, CoalitionId = colId, TargetCoalitionId = enemyId,
            TitleKey = GetTitleKey(kind), SectorId = sectorId, TargetId = targetId, OriginAirfieldId = originAf,
            ExactLat = exactLat, ExactLon = exactLon, CoarseLat = coarseLat, CoarseLon = coarseLon,
            SearchRadiusM = radiusM, TimeRemainingS = _defaultDurationS, TicketReward = reward, TotalUnits = totalUnits,
        };
        EnqueueGciAlert(new OnlineTaskGciAlert(id, kind, colId, _tasks[slot].TitleKey, sectorId, coarseLat, coarseLon));
        _pendingEvents |= OnlineTaskTickEvents.GciTaskAssigned | OnlineTaskTickEvents.TasksUpdated;
        return true;
    }

    private void CompleteTask(ref TaskRecord t, OnlineTaskStatus newStatus)
    {
        if (t.Status != OnlineTaskStatus.Active) return;
        t.Status = newStatus; t.FinishedAgeS = 0.0;
        if (newStatus == OnlineTaskStatus.Expired) t.TimeRemainingS = 0.0;
        if (newStatus == OnlineTaskStatus.Succeeded && t.TicketReward > 0.0 && t.TargetCoalitionIndex >= 0)
        {
            if (_ticketQueueCount < _ticketQueue.Length)
                _ticketQueue[_ticketQueueCount++] = new OnlineTaskTicketDrain(t.TaskId, t.Kind, t.CoalitionId, t.TargetCoalitionId, t.TargetCoalitionIndex, t.TicketReward);
            _lastTickTicketDrain += t.TicketReward;
            _pendingEvents |= OnlineTaskTickEvents.TicketRewardAwarded;
        }

        _pendingEvents |= OnlineTaskTickEvents.TasksUpdated;
    }

    private static OnlineDynamicTaskSlot BuildTaskSlotForViewer(in TaskRecord t, int viewerCoalitionIndex)
    {
        bool revealed = (t.RevealedCoalitionMask & (1u << viewerCoalitionIndex)) != 0u;
        double lat = t.Kind == OnlineTaskKind.AerialRecon && !revealed ? t.CoarseLat : t.ExactLat;
        double lon = t.Kind == OnlineTaskKind.AerialRecon && !revealed ? t.CoarseLon : t.ExactLon;
        double radiusM = t.Kind == OnlineTaskKind.AerialRecon && revealed ? ReconPinpointRadiusMeters : t.SearchRadiusM;
        return new OnlineDynamicTaskSlot(t.TaskId, (byte)t.Kind, t.CoalitionId, t.TitleKey, lat, lon, radiusM, t.ProgressPercent, t.TimeRemainingS, revealed, (byte)t.Status);
    }

    private OnlineTaskKind PickNextTaskKindForCoalition(int c)
    {
        if (_operation.MissionProfile == OnlineMissionProfile.FastAirCombat)
        {
            if (!HasActiveKind(c, OnlineTaskKind.AirSuperiorityCap)) return OnlineTaskKind.AirSuperiorityCap;
            if (!HasActiveKind(c, OnlineTaskKind.AerialRecon) && _operation.StaticTargets.Length > 0)
                return OnlineTaskKind.AerialRecon;
            return OnlineTaskKind.AirSuperiorityCap;
        }

        if (_operation.MissionProfile == OnlineMissionProfile.BlitzWaveDefense)
        {
            return OnlineTaskKind.AirSuperiorityCap;
        }

        if (_operation.MissionProfile == OnlineMissionProfile.BomberSwarmDefense)
        {
            if (!HasActiveKind(c, OnlineTaskKind.AirSuperiorityCap)) return OnlineTaskKind.AirSuperiorityCap;
            if (!HasActiveKind(c, OnlineTaskKind.AerialRecon)) return OnlineTaskKind.AerialRecon;
            return NextRngInt(2) == 0 ? OnlineTaskKind.AirSuperiorityCap : OnlineTaskKind.AerialRecon;
        }

        if (!HasActiveKind(c, OnlineTaskKind.FrontlineCas)) return OnlineTaskKind.FrontlineCas;
        if (!HasActiveKind(c, OnlineTaskKind.LogisticsInterdiction)) return OnlineTaskKind.LogisticsInterdiction;
        if (!HasActiveKind(c, OnlineTaskKind.AerialRecon)) return OnlineTaskKind.AerialRecon;
        if (!HasActiveKind(c, OnlineTaskKind.AirSuperiorityCap)) return OnlineTaskKind.AirSuperiorityCap;
        return NextRngInt(4) switch { 0 => OnlineTaskKind.FrontlineCas, 1 => OnlineTaskKind.LogisticsInterdiction, 2 => OnlineTaskKind.AerialRecon, _ => OnlineTaskKind.AirSuperiorityCap };
    }

    private bool HasActiveKind(int c, OnlineTaskKind kind)
    {
        for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Used && _tasks[i].Status == OnlineTaskStatus.Active && _tasks[i].CoalitionIndex == c && _tasks[i].Kind == kind) return true;
        return false;
    }

    private int CountActiveBomberPairs()
    {
        int escorts = 0, intercepts = 0;
        for (int i = 0; i < _tasks.Length; i++)
        {
            if (!_tasks[i].Used || _tasks[i].Status != OnlineTaskStatus.Active) continue;
            if (_tasks[i].Kind == OnlineTaskKind.BomberStreamEscort) escorts++;
            else if (_tasks[i].Kind == OnlineTaskKind.BomberStreamIntercept) intercepts++;
        }

        return escorts > intercepts ? escorts : intercepts;
    }

    private bool IsTargetUsedByActiveBomber(string targetId)
    {
        if (string.IsNullOrEmpty(targetId)) return false;
        for (int i = 0; i < _tasks.Length; i++)
        {
            ref readonly TaskRecord t = ref _tasks[i];
            if (t.Used && t.Status == OnlineTaskStatus.Active
                && (t.Kind == OnlineTaskKind.BomberStreamEscort || t.Kind == OnlineTaskKind.BomberStreamIntercept)
                && string.Equals(t.TargetId, targetId, StringComparison.OrdinalIgnoreCase))
                return true;
        }

        return false;
    }

    private int CountActiveTasksForCoalition(int c) { int n = 0; for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Used && _tasks[i].Status == OnlineTaskStatus.Active && _tasks[i].CoalitionIndex == c) n++; return n; }
    private int CountTotalActiveTasks() { int n = 0; for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Used && _tasks[i].Status == OnlineTaskStatus.Active) n++; return n; }
    private int FindTaskIndex(uint taskId) { if (taskId == 0u) return -1; for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Used && _tasks[i].TaskId == taskId) return i; return -1; }
    private int FindReconCarrierIndex(long peerId) { for (int i = 0; i < _reconCarriers.Length; i++) if (_reconCarriers[i].Active && _reconCarriers[i].PeerId == peerId) return i; return -1; }
    private bool AnyCarrierForTask(uint taskId) { for (int i = 0; i < _reconCarriers.Length; i++) if (_reconCarriers[i].Active && _reconCarriers[i].TaskId == taskId) return true; return false; }
    private void ClearCarriersForTask(uint taskId) { for (int i = 0; i < _reconCarriers.Length; i++) if (_reconCarriers[i].Active && _reconCarriers[i].TaskId == taskId) _reconCarriers[i] = default; }

    private int FindFreeTaskSlot()
    {
        for (int i = 0; i < _tasks.Length; i++) if (!_tasks[i].Used) return i;
        int best = -1; double oldest = -1.0;
        for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Status != OnlineTaskStatus.Active && !_tasks[i].KeepWhenRevealed && _tasks[i].FinishedAgeS > oldest) { oldest = _tasks[i].FinishedAgeS; best = i; }
        if (best >= 0) return best;
        for (int i = 0; i < _tasks.Length; i++) if (_tasks[i].Status != OnlineTaskStatus.Active && _tasks[i].FinishedAgeS > oldest) { oldest = _tasks[i].FinishedAgeS; best = i; }
        return best;
    }

    private void PickContestedSector(out string sectorId, out double lat, out double lon, out double radiusKm)
    {
        int contestedCount = 0;
        for (int i = 0; i < _operation.Sectors.Length; i++) if (_operation.Sectors[i].Contested) contestedCount++;
        if (contestedCount > 0)
        {
            int pick = NextRngInt(contestedCount);
            for (int i = 0; i < _operation.Sectors.Length; i++)
                if (_operation.Sectors[i].Contested && pick-- == 0)
                { OperationSectorDef s = _operation.Sectors[i]; sectorId = s.Id; lat = s.Lat; lon = s.Lon; radiusKm = s.RadiusKm; return; }
        }

        if (_operation.Sectors.Length > 0)
        { OperationSectorDef s = _operation.Sectors[NextRngInt(_operation.Sectors.Length)]; sectorId = s.Id; lat = s.Lat; lon = s.Lon; radiusKm = s.RadiusKm; return; }
        sectorId = string.Empty; lat = _operation.AoBounds.CenterLat; lon = _operation.AoBounds.CenterLon; radiusKm = 25.0;
    }

    private void PickEnemyTarget(int attackingCol, out string targetId, out string sectorId, out double lat, out double lon, bool avoidActiveBomberTargets = false)
    {
        if (avoidActiveBomberTargets)
        {
            int unusedCount = 0;
            for (int i = 0; i < _operation.StaticTargets.Length; i++)
            {
                int o = _operation.FindCoalitionIndex(_operation.StaticTargets[i].Coalition);
                if (o >= 0 && o != attackingCol && !IsTargetUsedByActiveBomber(_operation.StaticTargets[i].Id)) unusedCount++;
            }

            if (unusedCount > 0)
            {
                int pick = NextRngInt(unusedCount);
                for (int i = 0; i < _operation.StaticTargets.Length; i++)
                {
                    int o = _operation.FindCoalitionIndex(_operation.StaticTargets[i].Coalition);
                    if (o >= 0 && o != attackingCol && !IsTargetUsedByActiveBomber(_operation.StaticTargets[i].Id) && pick-- == 0)
                    { OperationStaticTargetDef t = _operation.StaticTargets[i]; targetId = t.Id; sectorId = t.SectorId; lat = t.Lat; lon = t.Lon; return; }
                }
            }
        }

        int count = 0;
        for (int i = 0; i < _operation.StaticTargets.Length; i++)
        { int o = _operation.FindCoalitionIndex(_operation.StaticTargets[i].Coalition); if (o >= 0 && o != attackingCol) count++; }
        if (count > 0)
        {
            int pick = NextRngInt(count);
            for (int i = 0; i < _operation.StaticTargets.Length; i++)
            {
                int o = _operation.FindCoalitionIndex(_operation.StaticTargets[i].Coalition);
                if (o >= 0 && o != attackingCol && pick-- == 0)
                { OperationStaticTargetDef t = _operation.StaticTargets[i]; targetId = t.Id; sectorId = t.SectorId; lat = t.Lat; lon = t.Lon; return; }
            }
        }

        for (int i = 0; i < _airfields.Length; i++)
            if (_airfields[i].CoalitionIndex != attackingCol)
            { targetId = _airfields[i].AirfieldId; sectorId = string.Empty; lat = _airfields[i].Lat; lon = _airfields[i].Lon; return; }
        targetId = string.Empty; PickContestedSector(out sectorId, out lat, out lon, out _);
    }

    private void PickOriginAirfield(int col, bool preferStrategic, out string airfieldId, out double lat, out double lon)
    {
        int best = -1;
        for (int i = 0; i < _airfields.Length; i++)
            if (_airfields[i].CoalitionIndex == col && (best < 0 || (preferStrategic && _airfields[i].Tier > _airfields[best].Tier))) best = i;
        if (best >= 0) { airfieldId = _airfields[best].AirfieldId; lat = _airfields[best].Lat; lon = _airfields[best].Lon; return; }
        airfieldId = string.Empty; lat = _operation.AoBounds.CenterLat; lon = _operation.AoBounds.CenterLon;
    }

    private void ComputeCoarseOffset(double exactLat, double exactLon, out double coarseLat, out double coarseLon)
    {
        double angle = _rng.NextDouble() * DeterministicMath.TwoPi;
        double dLat = (1500.0 * DeterministicMath.Cos(angle)) / 111_320.0;
        double dLon = (1500.0 * DeterministicMath.Sin(angle)) / (111_320.0 * DeterministicMath.Max(0.2, DeterministicMath.Cos(exactLat * DeterministicMath.DegToRad)));
        coarseLat = DeterministicMath.Clamp(exactLat + dLat, _operation.AoBounds.MinLat, _operation.AoBounds.MaxLat);
        coarseLon = DeterministicMath.Clamp(exactLon + dLon, _operation.AoBounds.MinLon, _operation.AoBounds.MaxLon);
    }

    private void SetReconCarrier(long peerId, int col, uint taskId, string targetId)
    {
        int free = -1;
        for (int i = 0; i < _reconCarriers.Length; i++)
        {
            if (_reconCarriers[i].Active && _reconCarriers[i].PeerId == peerId)
            { _reconCarriers[i].CoalitionIndex = col; _reconCarriers[i].TaskId = taskId; _reconCarriers[i].TargetId = targetId; return; }
            if (free < 0 && !_reconCarriers[i].Active) free = i;
        }

        if (free >= 0) _reconCarriers[free] = new ReconCarrierRecord { Active = true, PeerId = peerId, CoalitionIndex = col, TaskId = taskId, TargetId = targetId };
    }

    private void RecordRevealedIntel(string targetId, double exactLat, double exactLon, uint colBit)
    {
        if (string.IsNullOrEmpty(targetId)) return;
        for (int i = 0; i < _revealedIntelCount; i++)
            if (_revealedIntel[i].Used && string.Equals(_revealedIntel[i].TargetId, targetId, StringComparison.OrdinalIgnoreCase))
            { _revealedIntel[i].CoalitionMask |= colBit; return; }
        if (_revealedIntelCount < _revealedIntel.Length)
            _revealedIntel[_revealedIntelCount++] = new RevealedIntelRecord { Used = true, TargetId = targetId, ExactLat = exactLat, ExactLon = exactLon, CoalitionMask = colBit };
    }

    private static void ApplySectorShiftToDirector(OnlineMissionDirector director, string sectorId, string attackerCol, double delta)
    {
        ReadOnlySpan<SectorControlState> sectors = director.Sectors;
        for (int i = 0; i < sectors.Length; i++)
        {
            if (!string.Equals(sectors[i].Id, sectorId, StringComparison.OrdinalIgnoreCase)) continue;
            ref readonly SectorControlState s = ref sectors[i];
            if (string.Equals(s.OwnerCoalitionId, attackerCol, StringComparison.OrdinalIgnoreCase))
            { double next = DeterministicMath.Clamp(s.CaptureProgress + delta, 0.0, 100.0); director.SetSectorState(s.Id, s.OwnerCoalitionId, next, contested: next < 100.0); }
            else
            {
                double rem = s.CaptureProgress - delta;
                if (rem <= 0.0) director.SetSectorState(s.Id, attackerCol, DeterministicMath.Clamp(-rem + 25.0, 25.0, 100.0), contested: true);
                else director.SetSectorState(s.Id, s.OwnerCoalitionId, rem, contested: true);
            }

            return;
        }
    }

    private static int DrainArray<T>(T[] source, ref int count, Span<T> destination)
    {
        int n = count < destination.Length ? count : destination.Length;
        if (n <= 0) return 0;
        for (int i = 0; i < n; i++) destination[i] = source[i];
        int rem = count - n;
        for (int i = 0; i < rem; i++) source[i] = source[n + i];
        Array.Clear(source, rem, n);
        count = rem;
        return n;
    }

    private void EnqueueSpawn(in OnlineTaskSpawnRequest req) { if (_spawnQueueCount < _spawnQueue.Length) _spawnQueue[_spawnQueueCount++] = req; }
    private void EnqueueGciAlert(in OnlineTaskGciAlert alert) { if (_gciQueueCount < _gciQueue.Length) _gciQueue[_gciQueueCount++] = alert; }
    private int NextRngInt(int max) => max <= 1 ? 0 : (int)(_rng.NextUInt64() % (ulong)max);

    private static ulong ComputeOperationSeed(OperationDefinition op)
    {
        ulong hash = 14695981039346656037UL ^ op.Weather.SemiDynamicSeed;
        for (int i = 0; i < op.Id.Length; i++) { hash ^= op.Id[i]; hash *= 1099511628211UL; }
        hash ^= (ulong)(op.MissionDate.Year * 10000 + op.MissionDate.Month * 100 + op.MissionDate.Day);
        hash *= 1099511628211UL;
        return hash == 0UL ? 0x0128_7A5CUL : hash;
    }
}
